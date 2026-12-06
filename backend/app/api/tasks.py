from datetime import datetime, timezone
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.session import get_db
from app.models.domain import BrandProfile, ScheduledMission, Task, Approval
from app.schemas.task import (
    BrandProfileCreate,
    BrandProfileRead,
    ScheduledMissionCreate,
    ScheduledMissionRead,
    TaskCreate,
    TaskRead,
    TaskDetailRead,
    ApprovalRead,
    ApprovalDecision,
)
from app.workflows.orchestrator import run_agent_pipeline

router = APIRouter(prefix="/tasks", tags=["Tasks, Brands & Schedules"])


# --- Brand Vault Memory ---
@router.post("/brands", response_model=BrandProfileRead, status_code=status.HTTP_201_CREATED)
async def create_brand_profile(payload: BrandProfileCreate, db: AsyncSession = Depends(get_db)):
    brand = BrandProfile(**payload.model_dump())
    db.add(brand)
    await db.commit()
    await db.refresh(brand)
    return brand


@router.get("/brands", response_model=list[BrandProfileRead])
async def list_brand_profiles(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(BrandProfile).order_by(BrandProfile.created_at.desc()))
    return list(result.scalars().all())


# --- Autonomous Recurring Schedules ---
@router.post("/schedules", response_model=ScheduledMissionRead, status_code=status.HTTP_201_CREATED)
async def create_scheduled_mission(payload: ScheduledMissionCreate, db: AsyncSession = Depends(get_db)):
    data = payload.model_dump()
    data["brand_id"] = data["brand_id"] or None
    data["webhook_url"] = data["webhook_url"] or None
    sched = ScheduledMission(**data)
    db.add(sched)
    await db.commit()
    await db.refresh(sched)
    return sched


@router.get("/schedules", response_model=list[ScheduledMissionRead])
async def list_scheduled_missions(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ScheduledMission).order_by(ScheduledMission.created_at.desc()))
    return list(result.scalars().all())


@router.delete("/schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_scheduled_mission(schedule_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ScheduledMission).where(ScheduledMission.id == schedule_id))
    sched = result.scalar_one_or_none()
    if not sched:
        raise HTTPException(status_code=404, detail="Schedule not found")
    await db.delete(sched)
    await db.commit()


# --- Tasks & Orchestration ---
@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
async def create_task(payload: TaskCreate, db: AsyncSession = Depends(get_db)):
    task = Task(
        title=payload.title,
        description=payload.description,
        brand_id=payload.brand_id or None,
        webhook_url=payload.webhook_url or None,
        detail_level=payload.detail,
        selected_agents=",".join(str(a) for a in payload.agents) if payload.agents else None,
        status="pending",
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)
    return task


@router.post("/{task_id}/run", response_model=TaskRead)
async def trigger_task_pipeline(
    task_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.status == "running":
        raise HTTPException(status_code=400, detail="Task pipeline is already running")

    background_tasks.add_task(run_agent_pipeline, task.id)
    task.status = "queued"
    await db.commit()
    await db.refresh(task)
    return task


@router.get("", response_model=list[TaskRead])
async def list_tasks(limit: int = 50, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Task).order_by(Task.created_at.desc()).limit(limit))
    return list(result.scalars().all())


@router.get("/{task_id}", response_model=TaskDetailRead)
async def get_task(task_id: str, db: AsyncSession = Depends(get_db)):
    stmt = (
        select(Task)
        .where(Task.id == task_id)
        .options(selectinload(Task.executions), selectinload(Task.approvals))
    )
    result = await db.execute(stmt)
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.get("/{task_id}/export", response_class=PlainTextResponse)
async def export_task_markdown(task_id: str, db: AsyncSession = Depends(get_db)):
    stmt = (
        select(Task)
        .where(Task.id == task_id)
        .options(selectinload(Task.executions))
    )
    result = await db.execute(stmt)
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    lines = [
        f"# {task.title}",
        f"**Status:** `{task.status}` | **Mission ID:** `{task.id}`",
        "",
        "## Objective & Brief",
        task.description,
        "",
    ]
    if task.final_output:
        lines.extend(["## Executive Summary (Agent 10)", task.final_output, ""])

    lines.append("## Sequential Agent Deliverables")
    for ex in sorted(task.executions, key=lambda x: x.step_order):
        role = (ex.output_payload or {}).get("role", ex.agent_name)
        resp = (ex.output_payload or {}).get("response", "_Pending_")
        ms = f" ({ex.duration_ms} ms)" if ex.duration_ms is not None else ""
        lines.extend([f"### Step {ex.step_order}: {role}{ms}", resp, ""])

    filename = f"craftloop-mission-{task.id[:8]}.md"
    return PlainTextResponse(
        content="\n".join(lines),
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(task_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    await db.delete(task)
    await db.commit()


@router.post("/approvals/{approval_id}/resolve", response_model=ApprovalRead)
async def resolve_approval(
    approval_id: str,
    payload: ApprovalDecision,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Approval).where(Approval.id == approval_id))
    approval = result.scalar_one_or_none()
    if not approval:
        raise HTTPException(status_code=404, detail="Approval request not found")
    if approval.status != "pending":
        raise HTTPException(status_code=400, detail=f"Approval already resolved as '{approval.status}'")

    approval.status = payload.decision
    approval.reviewer_notes = payload.reviewer_notes
    approval.resolved_at = datetime.now(timezone.utc)

    task_res = await db.execute(select(Task).where(Task.id == approval.task_id))
    task = task_res.scalar_one_or_none()
    if task:
        if payload.decision == "approved":
            task.status = "approved_to_finalize"
            background_tasks.add_task(run_agent_pipeline, task.id)
        else:
            task.status = "rejected"

    await db.commit()
    await db.refresh(approval)
    return approval
