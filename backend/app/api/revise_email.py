import os

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.registry import apply_detail, get_effective_pipeline
from app.database.session import get_db
from app.models.domain import AgentExecution, Task
from app.services.ollama_service import ollama_service

router = APIRouter(tags=["Revise & Email"])


class ReviseIn(BaseModel):
    step: int = Field(ge=1, le=10)
    feedback: str = Field(min_length=3, max_length=800)


@router.post("/tasks/{task_id}/revise")
async def revise_output(task_id: str, payload: ReviseIn, db: AsyncSession = Depends(get_db)):
    task = (await db.execute(select(Task).where(Task.id == task_id))).scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Mission not found")
    if task.status in ("running", "queued", "approved_to_finalize"):
        raise HTTPException(status_code=409, detail="This mission is still running. Wait until it finishes.")
    ex = (await db.execute(
        select(AgentExecution).where(
            AgentExecution.task_id == task_id, AgentExecution.step_order == payload.step,
            AgentExecution.status == "completed",
        )
    )).scalars().first()
    current = ((ex.output_payload or {}).get("response") if ex else None) or (task.final_output if payload.step == 10 else None)
    if not current:
        raise HTTPException(status_code=404, detail="That step has no output yet.")
    spec = next((s for s in await get_effective_pipeline(db) if s.step_order == payload.step), None)
    base_prompt = apply_detail(spec.system_prompt, task.detail_level) if spec else "You are a marketing specialist."
    system = (
        base_prompt
        + "\n\nREVISION MODE: you are given your previous output and the client's change request. Rewrite the FULL "
        "deliverable applying the requested changes. Keep the same structure and format, keep what was good, do not "
        "invent facts or numbers, and do not mention the revision or these instructions."
    )
    user = (
        f"PROJECT BRIEF:\n{task.description}\n\nYOUR PREVIOUS OUTPUT:\n{current[:9000]}\n\n"
        f"CHANGE REQUEST:\n{payload.feedback}\n\nRewritten deliverable:"
    )
    try:
        new_text = await ollama_service.generate(system, user, max_tokens=max(spec.max_tokens if spec else 700, 1800))
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)[:300])
    if ex:
        data = dict(ex.output_payload or {})
        data["response"] = new_text
        data["revised"] = int(data.get("revised", 0)) + 1
        ex.output_payload = data
    if payload.step == 10:
        task.final_output = new_text
    await db.commit()
    stale_final = False
    if payload.step != 10:
        stale_final = (await db.execute(
            select(AgentExecution.id).where(AgentExecution.task_id == task_id, AgentExecution.step_order == 10,
                                            AgentExecution.status == "completed")
        )).first() is not None
    return {"status": "revised", "final_report_may_be_outdated": stale_final}


class EmailIn(BaseModel):
    to: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    agency_name: str = Field(default="Craftloop Digital", max_length=120)
    accent: str = Field(default="#6D5DFC", max_length=9)
    footer_note: str = Field(default="Prepared by Craftloop AI", max_length=200)
    message: str = Field(default="", max_length=1000)


@router.post("/tasks/{task_id}/email")
async def email_report(task_id: str, payload: EmailIn, db: AsyncSession = Depends(get_db)):
    api_key = os.getenv("BREVO_API_KEY", "").strip()
    sender = os.getenv("MAIL_FROM", "").strip()
    if not api_key or not sender:
        raise HTTPException(
            status_code=400,
            detail="Email is not set up yet. Add BREVO_API_KEY and MAIL_FROM (your verified sender email) in Render, "
                   "or use 'Client Report / PDF' and send the PDF yourself.",
        )
    task = (await db.execute(select(Task).where(Task.id == task_id))).scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Mission not found")
    from app.api.studio_extras import render_client_report
    import html as _h
    report_html = await render_client_report(
        task_id, agency_name=payload.agency_name, accent=payload.accent, footer_note=payload.footer_note,
        include_internal=0, db=db,
    )
    note = f"<p style=\"font-family:sans-serif\">{_h.escape(payload.message)}</p>" if payload.message.strip() else ""
    body = {
        "sender": {"email": sender, "name": payload.agency_name},
        "to": [{"email": payload.to}],
        "subject": f"{task.title} - {payload.agency_name}",
        "htmlContent": note + report_html,
    }
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.post("https://api.brevo.com/v3/smtp/email", json=body,
                                  headers={"api-key": api_key, "accept": "application/json"})
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Could not reach the email service. Try again.")
    if r.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"Email service said: {r.text[:200]}")
    return {"status": "sent", "to": payload.to}
