import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app


@pytest.mark.asyncio
async def test_models_and_client_report_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        m_res = await client.get("/api/v1/models")
        assert m_res.status_code == 200
        assert "active_model" in m_res.json()

        t_res = await client.post(
            "/api/v1/tasks",
            json={"title": "Phase 8 Report Test", "description": "Verify HTML/PDF client dossier"},
        )
        tid = t_res.json()["id"]

        r_res = await client.get(f"/api/v1/tasks/{tid}/report")
        assert r_res.status_code == 200
        assert "Autonomous Strategy Dossier" in r_res.text

        await client.delete(f"/api/v1/tasks/{tid}")
