import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import delete, select, text

from app.core.config import settings
from app.api.health import router as health_router
from app.api.tasks import router as tasks_router
from app.api.agents import router as agents_router
from app.api.studio_extras import router as extras_router
from app.api.web_builder import router as web_builder_router
from app.services.scheduler_service import start_scheduler, stop_scheduler
from app.database.session import AsyncSessionLocal
from app.models.domain import AgentExecution, Task

logger = logging.getLogger("craftloop.startup")


async def ensure_schema_updates() -> None:
    """Safely adds new columns like selected_agents without breaking existing DBs."""
    try:
        async with AsyncSessionLocal() as db:
            await db.execute(text("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS selected_agents JSON;"))
            await db.commit()
    except Exception:
        logger.exception("Schema update check skipped or already applied")


async def recover_interrupted_missions() -> None:
    """Missions left 'running'/'queued' by a restart/redeploy would show as running forever.
    Mark them failed (completed steps are kept) so the user can click Run / Resume."""
    try:
        async with AsyncSessionLocal() as db:
            res = await db.execute(select(Task).where(Task.status.in_(["running", "queued"])))
            stuck = list(res.scalars().all())
            for task in stuck:
                await db.execute(
                    delete(AgentExecution).where(
                        AgentExecution.task_id == task.id, AgentExecution.status == "running"
                    )
                )
                task.status = "failed"
                task.final_output = (
                    "This mission was interrupted by a server restart. "
                    "Your completed steps are saved - click 'Run / Resume' to continue."
                )
            if stuck:
                await db.commit()
                logger.warning("Recovered %s interrupted mission(s)", len(stuck))
    except Exception:
        logger.exception("Could not recover interrupted missions (continuing startup)")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await ensure_schema_updates()
    await recover_interrupted_missions()
    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(
    title=settings.APP_NAME,
    version="1.4.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def agency_pin_guard(request: Request, call_next):
    configured_pin = (settings.AGENCY_ACCESS_PIN or "").strip()
    path = request.url.path

    # Protect /api/v1 routes except /health and /auth/verify when AGENCY_ACCESS_PIN is set
    if configured_pin and path.startswith(settings.API_V1_PREFIX):
        open_paths = (
            f"{settings.API_V1_PREFIX}/health",
            f"{settings.API_V1_PREFIX}/auth/verify",
        )
        if path not in open_paths and request.method != "OPTIONS":
            provided = (request.headers.get("X-Agency-Pin") or request.query_params.get("pin") or "").strip()
            if not provided or not secrets.compare_digest(provided, configured_pin):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Agency PIN required", "pin_required": True},
                )
    return await call_next(request)


class PinVerifyPayload(BaseModel):
    pin: str


@app.post(f"{settings.API_V1_PREFIX}/auth/verify", tags=["Security"])
async def verify_agency_pin(payload: PinVerifyPayload):
    configured_pin = (settings.AGENCY_ACCESS_PIN or "").strip()
    if configured_pin:
        if secrets.compare_digest(payload.pin.strip(), configured_pin):
            return {"authenticated": True, "pin_enabled": True}
        return JSONResponse(status_code=401, content={"authenticated": False, "detail": "Invalid Agency PIN"})
    return {"authenticated": True, "pin_enabled": False}


app.include_router(health_router, prefix=settings.API_V1_PREFIX)
app.include_router(tasks_router, prefix=settings.API_V1_PREFIX)
app.include_router(agents_router, prefix=settings.API_V1_PREFIX)
app.include_router(extras_router, prefix=settings.API_V1_PREFIX)
app.include_router(web_builder_router, prefix=settings.API_V1_PREFIX)

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
FRONTEND_INDEX = FRONTEND_DIR / "index.html"
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/")
async def root():
    return {
        "message": f"Welcome to {settings.APP_NAME}",
        "app": settings.APP_NAME,
        "version": "1.4.0",
        "dashboard": "/dashboard",
        "docs": "/docs",
    }


@app.get("/dashboard", include_in_schema=False)
async def serve_dashboard():
    return FileResponse(FRONTEND_INDEX)
