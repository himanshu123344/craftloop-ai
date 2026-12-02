import pytest
from httpx import ASGITransport, AsyncClient
from app.main import app


@pytest.mark.asyncio
async def test_create_and_fetch_task():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Create a task
        create_res = await client.post(
            "/api/v1/tasks",
            json={
                "title": "Launch SEO & Social Campaign",
                "description": "Research keywords, draft blog outline, and prepare Instagram reels plan.",
            },
        )
        assert create_res.status_code == 201
        created = create_res.json()
        assert created["title"] == "Launch SEO & Social Campaign"
        assert created["status"] == "pending"
        task_id = created["id"]

        # 2. Fetch task details
        detail_res = await client.get(f"/api/v1/tasks/{task_id}")
        assert detail_res.status_code == 200
        detail = detail_res.json()
        assert detail["id"] == task_id
        assert detail["executions"] == []
        assert detail["approvals"] == []
