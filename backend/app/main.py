from fastapi import FastAPI
from app.core.config import settings
from app.api.health import router as health_router
from app.api.tasks import router as tasks_router

app = FastAPI(
    title=settings.APP_NAME,
    version="0.2.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.include_router(health_router, prefix=settings.API_V1_PREFIX)
app.include_router(tasks_router, prefix=settings.API_V1_PREFIX)


@app.get("/")
async def root():
    return {
        "message": f"Welcome to {settings.APP_NAME}",
        "app": settings.APP_NAME,
        "version": "0.2.0",
        "docs": "/docs",
    }
