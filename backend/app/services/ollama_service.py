import asyncio
import os
import re
import httpx
from app.core.config import settings

ROLE_BOUNDARIES = {
    "01_intent_planner": "Stay strictly within campaign goals, positioning, and deliverables. Do NOT write final copy or keyword lists.",
    "02_market_researcher": "Focus ONLY on target audience personas, pain points, and buying triggers. Do NOT generate SEO keyword lists or content calendars.",
    "03_seo_strategist": "Focus ONLY on search intent, primary/secondary keywords, and on-page SEO structure. Do NOT write social posts or emails.",
    "04_content_architect": "Focus ONLY on content pillars, funnel structure, and outline mapping.",
    "05_conversion_copywriter": "Focus ONLY on landing page headlines, value propositions, and CTA copy.",
    "06_social_creator": "Focus ONLY on short-form social hooks, post captions, and visual concepts.",
    "07_email_marketer": "Focus ONLY on email subject lines, preview text, and email body sequences.",
    "08_qa_auditor": "Audit outputs for brand alignment and factual accuracy. Flag any unverified claims.",
}


class OllamaService:
    def __init__(self) -> None:
        self.base_url = settings.OLLAMA_BASE_URL.rstrip("/")
        self.model = settings.OLLAMA_MODEL
        self.timeout = settings.OLLAMA_TIMEOUT
        self.openrouter_api_key = os.getenv("OPENROUTER_API_KEY", "").strip()

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 500,
        agent_key: str = "",
    ) -> str:
        role_rule = ROLE_BOUNDARIES.get(agent_key, "Stay strictly within your assigned agent role.")
        clean_system = (
            f"{system_prompt}\n\n"
            "STRICT RULES:\n"
            f"1. ROLE BOUNDARY: {role_rule}\n"
            "2. ZERO HALLUCINATION: Use ONLY facts from the user brief or [VERIFIED WEBSITE DATA]. "
            "NEVER invent fake customer quotes, testimonials, revenue numbers, or brand case studies. "
            "If a metric is missing, write '[Insert Verified Metric]'.\n"
            "3. FORMATTING: Return ONLY the final polished output. Never include internal thinking. "
            "Do NOT use Markdown pipe tables (|---|); use clean headings (##) and bullet points (-) instead."
        )

        if self.openrouter_api_key:
            headers = {
                "Authorization": f"Bearer {self.openrouter_api_key}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": "openrouter/free",
                "messages": [
                    {"role": "system", "content": clean_system},
                    {"role": "user", "content": user_prompt},
                ],
                "max_tokens": max(max_tokens, 600),
                "temperature": 0.3,
            }

            async with httpx.AsyncClient(timeout=self.timeout) as client:
                for attempt in range(4):
                    response = await client.post(
                        "https://openrouter.ai/api/v1/chat/completions",
                        headers=headers,
                        json=payload,
                    )
                    if response.status_code == 429 and attempt < 3:
                        retry_after = int(response.headers.get("Retry-After", 0))
                        wait_sec = max(retry_after, 6 * (attempt + 1))
                        await asyncio.sleep(wait_sec)
                        continue

                    response.raise_for_status()
                    data = response.json()
                    message = data.get("choices", [{}])[0].get("message", {})
                    content = message.get("content") or ""
                    content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
                    return content or "Deliverable generated."

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": clean_system},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "options": {"temperature": 0.3, "num_ctx": 2048, "num_predict": max_tokens},
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(f"{self.base_url}/api/chat", json=payload)
            response.raise_for_status()
            data = response.json()
            content = data.get("message", {}).get("content") or ""
            content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
            return content or "Deliverable generated."


ollama_service = OllamaService()
