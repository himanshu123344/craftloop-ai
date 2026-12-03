from typing import Optional
from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel, Field
from app.services.web_builder_service import generate_website_project, build_zip_bytes

router = APIRouter(prefix="/web-builder", tags=["Autonomous Web Builder"])


class WebBuildRequest(BaseModel):
    prompt: str = Field(..., min_length=2, max_length=25000)
    brand_name: str = Field(default="Craftloop Studio", max_length=150)
    accent: str = Field(default="#10b981", max_length=30)
    source_url: Optional[str] = Field(default=None, max_length=500)


@router.post("/generate")
async def create_website_files(payload: WebBuildRequest):
    files = await generate_website_project(
        prompt=payload.prompt,
        brand_name=payload.brand_name,
        accent=payload.accent,
        source_url=payload.source_url,
    )
    return {"brand_name": payload.brand_name, "files": files}


@router.post("/download-zip")
async def download_website_zip(payload: WebBuildRequest):
    files = await generate_website_project(
        prompt=payload.prompt,
        brand_name=payload.brand_name,
        accent=payload.accent,
        source_url=payload.source_url,
    )
    zip_data = build_zip_bytes(files)
    return Response(
        content=zip_data,
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=craftloop-website-project.zip"},
    )
