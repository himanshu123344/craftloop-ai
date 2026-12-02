import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app


@pytest.mark.asyncio
async def test_agent_studio_crud_and_reset():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/v1/agents")
        assert res.status_code == 200
        agents = res.json()
        assert len(agents) == 10
        assert agents[-1]["max_tokens"] == 800

        upd = await client.put(
            "/api/v1/agents/10_executive_summarizer",
            json={
                "role_title": "Chief Agency Director",
                "system_prompt": "Compile a concise executive summary with clear action items.",
                "max_tokens": 900,
                "is_active": True,
            },
        )
        assert upd.status_code == 200

        res2 = await client.get("/api/v1/agents")
        assert res2.json()[-1]["max_tokens"] == 900

        rst = await client.post("/api/v1/agents/reset")
        assert rst.status_code == 200
