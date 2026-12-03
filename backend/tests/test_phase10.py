import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app


@pytest.mark.asyncio
async def test_phase10_analytics_and_whitelabel_report():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        a_res = await client.get("/api/v1/analytics")
        assert a_res.status_code == 200
        body = a_res.json()
        assert "completion_rate_pct" in body
        assert "agents" in body

        t_res = await client.post(
            "/api/v1/tasks",
            json={"title": "Phase 10 White-Label Test", "description": "Check custom brand parameters"},
        )
        tid = t_res.json()["id"]

        r_res = await client.get(
            f"/api/v1/tasks/{tid}/report",
            params={"agency_name": "Acme Growth Studio", "accent": "#D4AC40"},
        )
        assert r_res.status_code == 200
        assert "Acme Growth Studio" in r_res.text
        assert "#D4AC40" in r_res.text

        await client.delete(f"/api/v1/tasks/{tid}")
