import uuid
import pytest
from unittest.mock import AsyncMock, patch
from httpx import ASGITransport, AsyncClient
from app.main import app
from app.workflows.orchestrator import run_agent_pipeline


@pytest.mark.asyncio
async def test_brand_memory_web_search_and_export():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Create Brand Profile
        b_res = await client.post(
            "/api/v1/tasks/brands",
            json={
                "name": f"Craftloop Digital Test {uuid.uuid4().hex[:6]}",
                "industry": "Web & AI Agency",
                "target_audience": "Startup founders",
                "brand_voice": "Sharp and modern",
                "core_offerings": "Web design and AI automation",
            },
        )
        assert b_res.status_code == 201
        brand_id = b_res.json()["id"]

        # 2. Create Task linked to Brand
        t_res = await client.post(
            "/api/v1/tasks",
            json={
                "title": "Q4 Agency Growth Plan",
                "description": "Build full outbound and inbound growth funnel.",
                "brand_id": brand_id,
            },
        )
        assert t_res.status_code == 201
        task_id = t_res.json()["id"]

        # 3. Run pipeline with mocked Ollama & Web Search
        with (
            patch("app.workflows.orchestrator.ollama_service.generate", new=AsyncMock(return_value="Agent deliverable")),
            patch("app.workflows.orchestrator.search_web_snippets", new=AsyncMock(return_value="- Live trend snippet")),
        ):
            await run_agent_pipeline(task_id)

        # 4. Export Markdown report
        exp_res = await client.get(f"/api/v1/tasks/{task_id}/export")
        assert exp_res.status_code == 200
        assert "Q4 Agency Growth Plan" in exp_res.text

        # 5. Cleanup test task
        del_res = await client.delete(f"/api/v1/tasks/{task_id}")
        assert del_res.status_code == 204

