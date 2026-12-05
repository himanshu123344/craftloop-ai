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


REPORT_TITLES = {
    1: "Strategy & Goals",
    2: "Customer & Market Research",
    3: "SEO & Keywords",
    4: "Page Structure",
    5: "Website Copy",
    6: "Social Media Content",
    7: "Email Sequence",
    8: "Quality Check (internal)",
    9: "Approval Review (internal)",
}


@router.get("/tasks/{task_id}/report", response_class=HTMLResponse)
async def render_client_report(
    task_id: str,
    agency_name: str = Query(default="Craftloop Digital"),
    accent: str = Query(default="#6D5DFC"),
    footer_note: str = Query(default="Prepared autonomously by Craftloop AI Command Center"),
    include_internal: int = Query(default=0),
    db: AsyncSession = Depends(get_db),
):
    from datetime import datetime

    res = await db.execute(select(Task).where(Task.id == task_id))
    task = res.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Mission not found")

    client_name = None
    if task.brand_id:
        b_res = await db.execute(select(BrandProfile).where(BrandProfile.id == task.brand_id))
        brand = b_res.scalar_one_or_none()
        if brand:
            client_name = brand.name

    ex_res = await db.execute(
        select(AgentExecution)
        .where(AgentExecution.task_id == task.id, AgentExecution.status == "completed")
        .order_by(AgentExecution.step_order)
    )
    executions = [e for e in ex_res.scalars().all() if (e.output_payload or {}).get("response")]
    has_step10 = any(e.step_order == 10 for e in executions)
    detail = [
        e for e in executions
        if e.step_order != 10 and (include_internal or e.step_order not in (8, 9))
    ]

    toc = []
    body = ""
    if task.final_output and task.status != "failed":
        toc.append(("summary", "Executive Summary & Plan"))
        body += f"""
    <section class="block" id="summary">
      <div class="eyebrow">Executive Summary</div>
      <h2>Your plan at a glance</h2>
      <div class="md">{render_markdown(task.final_output)}</div>
    </section>"""
    if detail:
        body += '<div class="part-title">Supporting detail</div>'
    for n, e in enumerate(detail, 1):
        title = REPORT_TITLES.get(e.step_order, (e.output_payload or {}).get("role", e.agent_name))
        anchor = f"s{e.step_order}"
        toc.append((anchor, title))
        body += f"""
    <section class="block" id="{anchor}">
      <div class="eyebrow">Appendix {n:02d}</div>
      <h2>{html.escape(title)}</h2>
      <div class="md">{render_markdown(e.output_payload.get("response", ""))}</div>
    </section>"""
    if not body:
        body = '<section class="block"><h2>Report in progress</h2><p>The work for this project is still being prepared.</p></section>'

    toc_html = "".join(
        f'<li><a href="#{a}">{html.escape(t)}</a></li>' for a, t in toc
    )
    safe_title = html.escape(task.title)
    safe_desc = html.escape(task.description or "")
    safe_agency = html.escape(agency_name)
    safe_client = html.escape(client_name) if client_name else ""
    safe_footer = html.escape(footer_note)
    safe_accent = html.escape(accent if accent.startswith("#") and len(accent) in (4, 7) else "#6D5DFC")
    today = datetime.utcnow().strftime("%d %B %Y")
    prepared_for = f'<div><span>Prepared for</span><b>{safe_client}</b></div>' if safe_client else ""
    stage = "Final report" if has_step10 else "Working draft"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{safe_title} — {safe_agency}</title>
  <style>
    :root {{ --accent: {safe_accent}; }}
    * {{ box-sizing: border-box; }}
    body {{ font-family: 'Segoe UI', system-ui, sans-serif; background: #f1f5f9; color: #0f172a; margin: 0; padding: 28px 16px; }}
    .page {{ max-width: 860px; margin: 0 auto; background: #fff; border-radius: 16px; box-shadow: 0 10px 30px rgba(15,23,42,.08); overflow: hidden; }}
    .cover {{ padding: 48px 48px 36px; border-top: 8px solid var(--accent); border-bottom: 1px solid #e2e8f0; }}
    .brand {{ font-size: 12.5px; font-weight: 700; letter-spacing: .1em; text-transform: uppercase; color: var(--accent); }}
    .cover h1 {{ font-size: 32px; line-height: 1.2; margin: 14px 0 10px; }}
    .cover .brief {{ color: #475569; font-size: 15px; line-height: 1.6; max-width: 680px; }}
    .facts {{ display: flex; gap: 32px; flex-wrap: wrap; margin-top: 26px; font-size: 13px; }}
    .facts span {{ display: block; color: #64748b; font-size: 11px; text-transform: uppercase; letter-spacing: .06em; }}
    .facts b {{ font-size: 14px; }}
    .print-btn {{ float: right; background: var(--accent); color: #fff; border: none; padding: 10px 18px; border-radius: 8px; font-weight: 600; cursor: pointer; }}
    .toc {{ padding: 22px 48px; background: #f8fafc; border-bottom: 1px solid #e2e8f0; }}
    .toc h4 {{ margin: 0 0 8px; font-size: 12px; text-transform: uppercase; letter-spacing: .08em; color: #64748b; }}
    .toc ol {{ margin: 0; padding-left: 20px; columns: 2; font-size: 14px; line-height: 1.9; }}
    .toc a {{ color: #0f172a; text-decoration: none; }} .toc a:hover {{ color: var(--accent); }}
    .content {{ padding: 8px 48px 36px; }}
    .block {{ padding: 26px 0; border-bottom: 1px solid #e2e8f0; }}
    .block:last-child {{ border-bottom: none; }}
    .eyebrow {{ font-size: 11px; font-weight: 700; letter-spacing: .1em; text-transform: uppercase; color: var(--accent); }}
    .block h2 {{ font-size: 22px; margin: 6px 0 12px; }}
    .part-title {{ margin: 26px 0 0; padding-top: 18px; font-size: 13px; font-weight: 700; letter-spacing: .1em; text-transform: uppercase; color: #64748b; page-break-before: always; }}
    .md {{ font-size: 14.5px; line-height: 1.7; color: #1e293b; }}
    .md h2, .md h3, .md h4, .md h5 {{ margin: 18px 0 6px; color: #0f172a; }}
    .md h2 {{ font-size: 18px; }} .md h3 {{ font-size: 16px; }} .md h4, .md h5 {{ font-size: 14.5px; }}
    .md p {{ margin: 6px 0; }} .md ul, .md ol {{ margin: 6px 0 10px; padding-left: 22px; }} .md li {{ margin: 3px 0; }}
    .md hr {{ border: none; border-top: 1px solid #e2e8f0; margin: 14px 0; }}
    .md blockquote {{ margin: 8px 0; padding: 6px 12px; border-left: 3px solid var(--accent); background: #f8fafc; color: #475569; }}
    .md code {{ background: #f1f5f9; padding: 1px 5px; border-radius: 4px; font-size: 13px; }}
    .footer {{ padding: 18px 48px; border-top: 1px solid #e2e8f0; font-size: 12px; color: #64748b; text-align: center; }}
    @media (max-width: 640px) {{ .cover, .toc, .content, .footer {{ padding-left: 20px; padding-right: 20px; }} .toc ol {{ columns: 1; }} .cover h1 {{ font-size: 24px; }} }}
    @media print {{ .print-btn {{ display: none; }} body {{ background: #fff; padding: 0; }} .page {{ box-shadow: none; border-radius: 0; }} .block {{ page-break-inside: avoid; }} }}
  </style>
</head>
<body>
  <div class="page">
    <header class="cover">
      <button class="print-btn" onclick="window.print()">Save as PDF</button>
      <div class="brand">{safe_agency} • Autonomous Strategy Dossier</div>
      <h1>{safe_title}</h1>
      <div class="brief">{safe_desc}</div>
      <div class="facts">
        {prepared_for}
        <div><span>Prepared by</span><b>{safe_agency}</b></div>
        <div><span>Date</span><b>{today}</b></div>
        <div><span>Status</span><b>{stage}</b></div>
      </div>
    </header>
    <nav class="toc"><h4>Contents</h4><ol>{toc_html}</ol></nav>
    <main class="content">{body}</main>
    <div class="footer">{safe_footer}</div>
  </div>
</body>
</html>"""
