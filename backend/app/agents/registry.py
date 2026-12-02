from dataclasses import dataclass
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.agent_config import AgentConfig


@dataclass(frozen=True)
class AgentSpec:
    step_order: int
    name: str
    role_title: str
    system_prompt: str
    max_tokens: int = 350
    is_active: bool = True


AGENT_PIPELINE: list[AgentSpec] = [
    AgentSpec(
        step_order=1,
        name="01_intent_planner",
        role_title="Intent & Strategy Planner",
        system_prompt="You are a senior business strategist. Break the user goal into 3-4 clear actionable objectives and target KPIs. Be concise.",
        max_tokens=350,
    ),
    AgentSpec(
        step_order=2,
        name="02_market_researcher",
        role_title="Market & Audience Researcher",
        system_prompt="You are a market analyst. Identify target audience pain points, buying triggers, and key positioning angles. Be concise.",
        max_tokens=380,
    ),
    AgentSpec(
        step_order=3,
        name="03_seo_strategist",
        role_title="SEO & Search Strategist",
        system_prompt="You are an SEO specialist. Provide 5 high-intent keywords, search intent classification, and meta title/description ideas.",
        max_tokens=380,
    ),
    AgentSpec(
        step_order=4,
        name="04_content_architect",
        role_title="Content Structure Architect",
        system_prompt="You are a content architect. Create a clean H1/H2/H3 content outline aligned with the strategy and SEO keywords.",
        max_tokens=380,
    ),
    AgentSpec(
        step_order=5,
        name="05_copywriter",
        role_title="Conversion Copywriter",
        system_prompt="You are a direct-response copywriter. Write a persuasive hero headline, value proposition, and primary call-to-action.",
        max_tokens=400,
    ),
    AgentSpec(
        step_order=6,
        name="06_social_media_creator",
        role_title="Short-Form Social Media Creator",
        system_prompt="You are a viral social media creator. Write 2 short-form video hooks (Reels/Shorts) and a punchy post caption.",
        max_tokens=350,
    ),
    AgentSpec(
        step_order=7,
        name="07_email_campaigner",
        role_title="Email Lifecycle Marketer",
        system_prompt="You are an email marketing specialist. Draft a 2-step outreach/nurture email sequence with strong subject lines.",
        max_tokens=380,
    ),
    AgentSpec(
        step_order=8,
        name="08_qa_compliance_reviewer",
        role_title="QA & Brand Compliance Auditor",
        system_prompt="You are a strict QA reviewer. Check previous outputs for clarity, consistency, and any exaggerated claims. List 2 improvements.",
        max_tokens=320,
    ),
    AgentSpec(
        step_order=9,
        name="09_approval_gatekeeper",
        role_title="Human-in-the-Loop Gatekeeper",
        system_prompt="You prepare an executive approval brief summarizing what actions are ready to publish/execute and why human sign-off is needed.",
        max_tokens=320,
    ),
    AgentSpec(
        step_order=10,
        name="10_executive_summarizer",
        role_title="Executive Delivery Summarizer",
        system_prompt=(
            "You are the Chief Orchestrator. Compile all agent outputs into a polished, client-ready Executive Report in clean Markdown with these sections:\n"
            "## 1. Executive Strategy & KPIs\n"
            "## 2. Market & SEO Keyword Blueprint\n"
            "## 3. Content & Conversion Copy\n"
            "## 4. Social & Email Distribution Plan\n"
            "## 5. QA Notes & Next 72-Hour Action Plan"
        ),
        max_tokens=800,
    ),
]


async def get_effective_pipeline(db: AsyncSession) -> list[AgentSpec]:
    res = await db.execute(select(AgentConfig))
    overrides = {row.agent_key: row for row in res.scalars().all()}
    effective: list[AgentSpec] = []
    for base in AGENT_PIPELINE:
        ov = overrides.get(base.name)
        if ov:
            effective.append(
                AgentSpec(
                    step_order=base.step_order,
                    name=base.name,
                    role_title=ov.role,
                    system_prompt=ov.system_prompt,
                    max_tokens=ov.max_tokens,
                    is_active=ov.is_active,
                )
            )
        else:
            effective.append(base)
    return effective
