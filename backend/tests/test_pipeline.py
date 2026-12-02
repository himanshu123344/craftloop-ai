import pytest
from unittest.mock import AsyncMock, patch
from httpx import ASGITransport, AsyncClient
from app.main import app
from app.workflows.orchestrator import run_agent_pipeline


@pytest.mark.asyncio
async def test_10_agent_pipeline_and_approval_flow():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/v1/tasks",
            json={
                "title": "Craftloop Agency Launch",
                "description": "Create full digital marketing and web agency launch assets.",
            },
        )
        assert res.status_code == 201
        task_id = res.json()["id"]

        with patch("app.workflows.orchestrator.ollama_service.generate", new=AsyncMock(return_value="Mocked agent deliverable")):
            await run_agent_pipeline(task_id)

        detail_res = await client.get(f"/api/v1/tasks/{task_id}")
        detail = detail_res.json()
        assert detail["status"] == "awaiting_approval"
        assert len(detail["executions"]) == 9
        assert len(detail["approvals"]) == 1
