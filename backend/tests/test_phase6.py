import pytest
from httpx import ASGITransport, AsyncClient
from app.main import app


@pytest.mark.asyncio
async def test_autopilot_schedule_lifecycle():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/v1/tasks/schedules",
            json={
                "title": "Weekly Client Growth Brief",
                "description": "Generate SEO & Reels strategy every week.",
                "interval_hours": 168,
            },
        )
        assert res.status_code == 201
        sched_id = res.json()["id"]

        list_res = await client.get("/api/v1/tasks/schedules")
        assert any(s["id"] == sched_id for s in list_res.json())

        del_res = await client.delete(f"/api/v1/tasks/schedules/{sched_id}")
        assert del_res.status_code == 204
