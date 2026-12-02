import httpx
from fastapi import APIRouter
from app.core.config import settings
from app.database.session import check_db_connection

router = APIRouter(tags=["System Health"])


async def check_ollama_status() -> dict:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(f"{settings.OLLAMA_BASE_URL}/api/tags")
            if response.status_code == 200:
                data = response.json()
                models = [m.get("name") for m in data.get("models", [])]
                model_ready = any(settings.OLLAMA_MODEL in m for m in models)
                return {
                    "connected": True,
                    "configured_model": settings.OLLAMA_MODEL,
                    "model_installed": model_ready,
                    "available_models": models,
                }
            return {"connected": False, "error": f"HTTP {response.status_code}"}
    except Exception as exc:
        return {"connected": False, "error": str(exc)}


@router.get("/health")
async def health_check():
    db_ok = await check_db_connection()
    ollama_info = await check_ollama_status()

    overall_status = "healthy" if (db_ok and ollama_info.get("connected")) else "degraded"

    return {
        "status": overall_status,
        "app_name": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "services": {
            "api": "online",
            "postgresql": "connected" if db_ok else "disconnected",
            "ollama": ollama_info,
        },
    }
