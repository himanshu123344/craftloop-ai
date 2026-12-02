import html
import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.database.session import get_db
from app.models.domain import AgentExecution, BrandProfile, Task
from app.services.ollama_service import ollama_service

router = APIRouter(tags=["Client Delivery & Models"])


class ModelSelectPayload(BaseModel):
    model: str


@router.get("/models")
async def list_ollama_models():
    available = [ollama_service.model]
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            res = await client.get(f"{ollama_service.base_url}/api/tags")
            if res.status_code == 200:
                names = [m.get("name") for m in res.json().get("models", []) if m.get("name")]
                if names:
                    available = names
    except Exception:
        pass
    return {"active_model": ollama_service.model, "available_models": available}


@router.post("/models/select")
async def select_ollama_model(payload: ModelSelectPayload):
    model_name = payload.model.strip()
    if not model_name:
        raise HTTPException(status_code=400, detail="Model name required")
    ollama_service.model = model_name
    return {"status": "updated", "active_model": ollama_service.model}


@router.get("/tasks/{task_id}/report", response_class=HTMLResponse)
async def render_client_report(task_id: str, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Task).where(Task.id == task_id))
    task = res.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Mission not found")

    brand_name = "Craftloop Digital"
    if task.brand_id:
        b_res = await db.execute(select(BrandProfile).where(BrandProfile.id == task.brand_id))
        brand = b_res.scalar_one_or_none()
        if brand:
            brand_name = brand.name

    ex_res = await db.execute(
        select(AgentExecution)
        .where(AgentExecution.task_id == task.id, AgentExecution.status == "completed")
        .order_by(AgentExecution.step_order)
    )
    executions = list(ex_res.scalars().all())

    sections_html = ""
    for ex in executions:
        role = html.escape((ex.output_payload or {}).get("role", ex.agent_name))
        body = html.escape((ex.output_payload or {}).get("response", ""))
        sections_html += f"""
        <section class="card">
          <div class="badge">STEP {ex.step_order:02d}</div>
          <h3>{role}</h3>
          <pre>{body}</pre>
        </section>"""

    final_exec = html.escape(task.final_output or "Pending final executive approval.")
    safe_title = html.escape(task.title)
    safe_desc = html.escape(task.description)
    safe_brand = html.escape(brand_name)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>{safe_title} — {safe_brand} Executive Report</title>
  <style>
    body {{ font-family: 'Segoe UI', system-ui, sans-serif; background: #f8fafc; color: #0f172a; margin: 0; padding: 32px; }}
    .container {{ max-width: 900px; margin: 0 auto; background: #ffffff; padding: 40px; border-radius: 16px; box-shadow: 0 10px 30px rgba(15,23,42,0.08); }}
    .topbar {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid #e2e8f0; padding-bottom: 20px; margin-bottom: 28px; }}
    .brand {{ font-size: 13px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: #6d5dfc; }}
    h1 {{ font-size: 26px; margin: 6px 0; }}
    .meta {{ color: #475569; font-size: 14px; }}
    .print-btn {{ background: #6d5dfc; color: #fff; border: none; padding: 10px 18px; border-radius: 8px; font-weight: 600; cursor: pointer; }}
    .exec-box {{ background: #f1f5f9; border-left: 4px solid #6d5dfc; padding: 20px; border-radius: 10px; margin-bottom: 30px; }}
    .card {{ border: 1px solid #e2e8f0; border-radius: 12px; padding: 18px 20px; margin-bottom: 16px; page-break-inside: avoid; }}
    .badge {{ font-size: 11px; font-weight: 700; color: #6d5dfc; }}
    h3 {{ margin: 4px 0 10px; font-size: 16px; }}
    pre {{ white-space: pre-wrap; font-family: inherit; font-size: 13.5px; line-height: 1.6; margin: 0; color: #1e293b; }}
    @media print {{ .print-btn {{ display: none; }} body {{ background: #fff; padding: 0; }} .container {{ box-shadow: none; padding: 0; }} }}
  </style>
</head>
<body>
  <div class="container">
    <div class="topbar">
      <div>
        <div class="brand">{safe_brand} • Autonomous Strategy Dossier</div>
        <h1>{safe_title}</h1>
        <div class="meta">{safe_desc}</div>
      </div>
      <button class="print-btn" onclick="window.print()">Save as PDF</button>
    </div>
    <div class="exec-box">
      <div class="badge">EXECUTIVE SUMMARY</div>
      <h3>Final Deliverable</h3>
      <pre>{final_exec}</pre>
    </div>
    <h2>Full 10-Agent Execution Appendix</h2>
    {sections_html}
  </div>
</body>
</html>"""
