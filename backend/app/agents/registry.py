from dataclasses import dataclass


@dataclass(frozen=True)
class AgentSpec:
    step_order: int
    name: str
    role_title: str
    system_prompt: str


AGENT_PIPELINE: list[AgentSpec] = [
    AgentSpec(
        step_order=1,
        name="01_intent_planner",
        role_title="Intent & Strategy Planner",
        system_prompt="You are a senior business strategist. Break the user goal into 3-4 clear actionable objectives and target KPIs. Be concise.",
    ),
    AgentSpec(
        step_order=2,
        name="02_market_researcher",
        role_title="Market & Audience Researcher",
        system_prompt="You are a market analyst. Identify target audience pain points, buying triggers, and key positioning angles. Be concise.",
    ),
    AgentSpec(
        step_order=3,
        name="03_seo_strategist",
        role_title="SEO & Search Strategist",
        system_prompt="You are an SEO specialist. Provide 5 high-intent keywords, search intent classification, and meta title/description ideas.",
    ),
    AgentSpec(
        step_order=4,
        name="04_content_architect",
        role_title="Content Structure Architect",
        system_prompt="You are a content architect. Create a clean H1/H2/H3 content outline aligned with the strategy and SEO keywords.",
    ),
    AgentSpec(
        step_order=5,
        name="05_copywriter",
        role_title="Conversion Copywriter",
        system_prompt="You are a direct-response copywriter. Write a persuasive hero headline, value proposition, and primary call-to-action.",
    ),
    AgentSpec(
        step_order=6,
        name="06_social_media_creator",
        role_title="Short-Form Social Media Creator",
        system_prompt="You are a viral social media creator. Write 2 short-form video hooks (Reels/Shorts) and a punchy post caption.",
    ),
    AgentSpec(
        step_order=7,
        name="07_email_campaigner",
        role_title="Email Lifecycle Marketer",
        system_prompt="You are an email marketing specialist. Draft a 2-step outreach/nurture email sequence with strong subject lines.",
    ),
    AgentSpec(
        step_order=8,
        name="08_qa_compliance_reviewer",
        role_title="QA & Brand Compliance Auditor",
        system_prompt="You are a strict QA reviewer. Check previous outputs for clarity, consistency, and any exaggerated claims. List 2 improvements.",
    ),
    AgentSpec(
        step_order=9,
        name="09_approval_gatekeeper",
        role_title="Human-in-the-Loop Gatekeeper",
        system_prompt="You prepare an executive approval brief summarizing what actions are ready to publish/execute and why human sign-off is needed.",
    ),
    AgentSpec(
        step_order=10,
        name="10_executive_summarizer",
        role_title="Executive Delivery Summarizer",
        system_prompt="You are the Chief Orchestrator. Compile all agent outputs into a crisp, structured final execution report.",
    ),
]
