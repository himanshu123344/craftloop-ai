import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.core.config import settings


@pytest.mark.asyncio
async def test_phase12_agency_pin_guard(monkeypatch):
    monkeypatch.setattr(settings, "AGENCY_ACCESS_PIN", "9876")
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Unauthenticated request should fail with 401
        unauth = await client.get("/api/v1/tasks")
        assert unauth.status_code == 401

        # 2. Wrong PIN verify should return 401
        bad_verify = await client.post("/api/v1/auth/verify", json={"pin": "0000"})
        assert bad_verify.status_code == 401

        # 3. Valid PIN header should succeed with 200
        ok = await client.get("/api/v1/tasks", headers={"X-Agency-Pin": "9876"})
        assert ok.status_code == 200
