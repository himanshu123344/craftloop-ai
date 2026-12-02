from datetime import datetime, timezone
import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select
from app.database.session import AsyncSessionLocal
from app.models.domain import ScheduledMission, Task

scheduler = AsyncIOScheduler()


async def dispatch_webhook(webhook_url: str, payload: dict) -> None:
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(webhook_url, json=payload)
    except Exception:
        pass


async def check_and_run_scheduled_missions() -> None:
    from app.workflows.orchestrator import run_agent_pipeline

    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(ScheduledMission).where(ScheduledMission.is_active.is_(True)))
        missions = list(result.scalars().all())

        for m in missions:
            due = m.last_run_at is None or (now - m.last_run_at).total_seconds() >= (m.interval_hours * 3600)
            if not due:
                continue

            new_task = Task(
                brand_id=m.brand_id,
                title=f"[Auto] {m.title}",
                description=m.description,
                webhook_url=m.webhook_url,
                status="queued",
            )
            db.add(new_task)
            m.last_run_at = now
            await db.commit()
            await db.refresh(new_task)

            await run_agent_pipeline(new_task.id)


def start_scheduler() -> None:
    if not scheduler.running:
        scheduler.add_job(check_and_run_scheduled_missions, "interval", minutes=1, id="craftloop_cron_poller", replace_existing=True)
        scheduler.start()


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
