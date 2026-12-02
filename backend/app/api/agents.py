from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.registry import AGENT_PIPELINE, get_effective_pipeline
from app.database.session import get_db
from app.models.agent_config import AgentConfig

router = APIRouter(prefix="/agents", tags=["Agent Studio"])


class AgentUpdatePayload(BaseModel):
    role_title: str = Field(..., min_length=2, max_length=120)
    system_prompt: str = Field(..., min_length=10)
    max_tokens: int = Field(default=350, ge=150, le=1200)
    is_active: bool = True


@router.get("")
async def list_agents(db: AsyncSession = Depends(get_db)):
    specs = await get_effective_pipeline(db)
    return [
        {
            "step_order": s.step_order,
            "name": s.name,
            "role_title": s.role_title,
            "system_prompt": s.system_prompt,
            "max_tokens": s.max_tokens,
            "is_active": s.is_active,
        }
        for s in specs
    ]


@router.put("/{agent_name}")
async def update_agent(
    agent_name: str, payload: AgentUpdatePayload, db: AsyncSession = Depends(get_db)
):
    base = next((a for a in AGENT_PIPELINE if a.name == agent_name), None)
    if not base:
        raise HTTPException(status_code=404, detail="Agent not found")

    res = await db.execute(select(AgentConfig).where(AgentConfig.agent_key == agent_name))
    cfg = res.scalar_one_or_none()
    if not cfg:
        cfg = AgentConfig(
            agent_key=agent_name,
            name=agent_name,
            role=payload.role_title,
            step_order=base.step_order,
            system_prompt=payload.system_prompt,
            max_tokens=payload.max_tokens,
            is_active=payload.is_active,
        )
        db.add(cfg)
    else:
        cfg.role = payload.role_title
        cfg.system_prompt = payload.system_prompt
        cfg.max_tokens = payload.max_tokens
        cfg.is_active = payload.is_active

    await db.commit()
    return {"status": "updated", "name": agent_name}


@router.post("/reset")
async def reset_agents(db: AsyncSession = Depends(get_db)):
    await db.execute(delete(AgentConfig))
    await db.commit()
    return {"status": "reset_to_defaults"}
