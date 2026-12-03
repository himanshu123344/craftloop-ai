import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app


@pytest.mark.asyncio
async def test_web_builder_agent_generate_and_zip():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/v1/web-builder/generate",
            json={"prompt": "Modern fitness coaching landing page", "brand_name": "FitPulse", "accent": "#10b981"},
        )
        assert res.status_code == 200
        files = res.json()["files"]
        assert "index.html" in files
        assert "style.css" in files
        assert "<svg" in files["index.html"]
        assert "<img" in files["index.html"]

        z_res = await client.post(
            "/api/v1/web-builder/download-zip",
            json={"prompt": "Modern fitness coaching landing page", "brand_name": "FitPulse"},
        )
        assert z_res.status_code == 200
        assert z_res.headers["content-type"] == "application/zip"
