from datetime import datetime, timezone
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.session import get_db
from app.models.domain import Task, Approval
from app.schemas.task import TaskCreate, TaskRead, TaskDetailRead, ApprovalRead, ApprovalDecision
from app.workflows.orchestrator import run_agent_pipeline

router = APIRouter(prefix="/tasks", tags=["Tasks & Approvals"])


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
async def create_task(payload: TaskCreate, db: AsyncSession = Depends(get_db)):
    task = Task(title=payload.title, description=payload.description, status="pending")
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
async def list_tasks(limit: int = 20, db: AsyncSession = Depends(get_db)):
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
