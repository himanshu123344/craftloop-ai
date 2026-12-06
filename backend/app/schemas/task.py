from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field, field_validator


class BrandProfileCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    industry: str = Field(..., min_length=2, max_length=150)
    target_audience: str = Field(..., min_length=3)
    brand_voice: str = Field(default="Professional, modern, and conversion-focused", max_length=255)
    core_offerings: str = Field(..., min_length=3)


class BrandProfileRead(BrandProfileCreate):
    id: str
    created_at: datetime
    model_config = {"from_attributes": True}


class ScheduledMissionCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    description: str = Field(..., min_length=5)
    brand_id: str | None = None
    interval_hours: int = Field(default=24, ge=1, le=720)
    webhook_url: str | None = None


class ScheduledMissionRead(ScheduledMissionCreate):
    id: str
    is_active: bool
    last_run_at: datetime | None = None
    created_at: datetime
    model_config = {"from_attributes": True}


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    description: str = Field(..., min_length=5)
    brand_id: str | None = None
    webhook_url: str | None = None
    # Which agents (1-10) should work on this mission. None / empty = full pipeline.
    agents: list[int] | None = None
    # "quick" = short summaries, "detailed" = in-depth like a senior consultant
    detail: str | None = Field(default=None, pattern="^(quick|detailed)$")

    @field_validator("agents")
    @classmethod
    def _valid_agents(cls, v):
        if not v:
            return None
        if any((not isinstance(a, int)) or a < 1 or a > 10 for a in v):
            raise ValueError("agents must be numbers between 1 and 10")
        return sorted(set(v))


class AgentExecutionRead(BaseModel):
    id: str
    task_id: str
    agent_name: str
    step_order: int
    status: str
    duration_ms: int | None = None
    input_payload: dict[str, Any] | None = None
    output_payload: dict[str, Any] | None = None
    error_message: str | None = None
    created_at: datetime
    model_config = {"from_attributes": True}


class ApprovalRead(BaseModel):
    id: str
    task_id: str
    agent_name: str
    action_summary: str
    proposed_data: dict[str, Any] | None = None
    status: str
    reviewer_notes: str | None = None
    created_at: datetime
    resolved_at: datetime | None = None
    model_config = {"from_attributes": True}


class ApprovalDecision(BaseModel):
    decision: str = Field(..., pattern="^(approved|rejected)$")
    reviewer_notes: str | None = None


class TaskRead(BaseModel):
    id: str
    brand_id: str | None = None
    title: str
    description: str
    status: str
    webhook_url: str | None = None
    final_output: str | None = None
    selected_agents: str | None = None
    detail_level: str | None = None
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}


class TaskDetailRead(TaskRead):
    executions: list[AgentExecutionRead] = []
    approvals: list[ApprovalRead] = []
