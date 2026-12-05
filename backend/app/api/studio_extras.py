import html
import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.models.domain import AgentExecution, BrandProfile, Task
from app.services.ollama_service import ollama_service
from app.services.markdown_lite import render_markdown

router = APIRouter(tags=["Client Delivery, Analytics & Models"])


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


@router.get("/analytics")
async def get_pipeline_analytics(db: AsyncSession = Depends(get_db)):
    total_tasks_res = await db.execute(select(func.count(Task.id)))
    total_tasks = total_tasks_res.scalar() or 0

    completed_tasks_res = await db.execute(
        select(func.count(Task.id)).where(Task.status == "completed")
    )
    completed_tasks = completed_tasks_res.scalar() or 0

    exec_stats_res = await db.execute(
        select(
            AgentExecution.step_order,
            AgentExecution.agent_name,
            func.count(AgentExecution.id).label("runs"),
            func.avg(AgentExecution.duration_ms).label("avg_ms"),
        )
        .where(AgentExecution.status == "completed")
        .group_by(AgentExecution.step_order, AgentExecution.agent_name)
        .order_by(AgentExecution.step_order)
    )

    agent_breakdown = []
    total_runs = 0
    total_ms = 0.0
    for row in exec_stats_res.all():
        runs = int(row.runs or 0)
        avg_ms = float(row.avg_ms or 0.0)
        total_runs += runs
        total_ms += avg_ms * runs
        agent_breakdown.append(
            {
                "step_order": row.step_order,
                "agent_name": row.agent_name,
                "runs": runs,
                "avg_seconds": round(avg_ms / 1000, 2),
            }
        )

    success_rate = round((completed_tasks / total_tasks) * 100, 1) if total_tasks > 0 else 0.0
    avg_step_seconds = round((total_ms / total_runs) / 1000, 2) if total_runs > 0 else 0.0

    return {
        "total_missions": total_tasks,
        "completed_missions": completed_tasks,
        "completion_rate_pct": success_rate,
        "total_agent_runs": total_runs,
        "avg_step_seconds": avg_step_seconds,
        "agents": agent_breakdown,
    }


@router.get("/tasks/{task_id}/report", response_class=HTMLResponse)
async def render_client_report(
    task_id: str,
    agency_name: str = Query(default="Craftloop Digital"),
    accent: str = Query(default="#6D5DFC"),
    footer_note: str = Query(default="Prepared autonomously by Craftloop AI Command Center"),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(Task).where(Task.id == task_id))
    task = res.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Mission not found")

    brand_name = agency_name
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
        body = render_markdown((ex.output_payload or {}).get("response", ""))
        dur = f"{(ex.duration_ms / 1000):.1f}s" if ex.duration_ms else "—"
        sections_html += f"""
        <section class="card">
          <div class="badge">STEP {ex.step_order:02d} • {dur}</div>
          <h3>{role}</h3>
          <div class="md">{body}</div>
        </section>"""

    final_exec = render_markdown(task.final_output or "Pending final executive approval.")
    safe_title = html.escape(task.title)
    safe_desc = html.escape(task.description)
    safe_brand = html.escape(brand_name)
    safe_footer = html.escape(footer_note)
    safe_accent = html.escape(accent if accent.startswith("#") and len(accent) in (4, 7) else "#6D5DFC")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>{safe_title} — {safe_brand} Executive Report</title>
  <style>
    body {{ font-family: 'Segoe UI', system-ui, sans-serif; background: #f8fafc; color: #0f172a; margin: 0; padding: 32px; }}
    .container {{ max-width: 900px; margin: 0 auto; background: #ffffff; padding: 40px; border-radius: 16px; box-shadow: 0 10px 30px rgba(15,23,42,0.08); }}
    .topbar {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid #e2e8f0; padding-bottom: 20px; margin-bottom: 28px; }}
    .brand {{ font-size: 13px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: {safe_accent}; }}
    h1 {{ font-size: 26px; margin: 6px 0; }}
    .meta {{ color: #475569; font-size: 14px; }}
    .print-btn {{ background: {safe_accent}; color: #fff; border: none; padding: 10px 18px; border-radius: 8px; font-weight: 600; cursor: pointer; }}
    .exec-box {{ background: #f1f5f9; border-left: 4px solid {safe_accent}; padding: 20px; border-radius: 10px; margin-bottom: 30px; }}
    .card {{ border: 1px solid #e2e8f0; border-radius: 12px; padding: 18px 20px; margin-bottom: 16px; page-break-inside: avoid; }}
    .badge {{ font-size: 11px; font-weight: 700; color: {safe_accent}; }}
    h3 {{ margin: 4px 0 10px; font-size: 16px; }}
    .md {{ font-size: 14px; line-height: 1.65; color: #1e293b; }}
    .md h2, .md h3, .md h4, .md h5 {{ margin: 16px 0 6px; color: #0f172a; }}
    .md h2 {{ font-size: 17px; }} .md h3 {{ font-size: 15.5px; }} .md h4, .md h5 {{ font-size: 14px; }}
    .md p {{ margin: 6px 0; }} .md ul, .md ol {{ margin: 6px 0 10px; padding-left: 22px; }} .md li {{ margin: 3px 0; }}
    .md hr {{ border: none; border-top: 1px solid #e2e8f0; margin: 14px 0; }}
    .md blockquote {{ margin: 8px 0; padding: 6px 12px; border-left: 3px solid #cbd5e1; color: #475569; }}
    .md code {{ background: #f1f5f9; padding: 1px 5px; border-radius: 4px; font-size: 12.5px; }}
    .footer {{ margin-top: 32px; padding-top: 16px; border-top: 1px solid #e2e8f0; font-size: 12px; color: #64748b; text-align: center; }}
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
      <div class="md">{final_exec}</div>
    </div>
    <h2>Detailed Agent Outputs</h2>
    {sections_html}
    <div class="footer">{safe_footer}</div>
  </div>
</body>
</html>"""
