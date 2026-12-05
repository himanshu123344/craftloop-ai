import asyncio
import logging
import os
import re

import httpx

from app.core.config import settings
from app.services.markdown_lite import normalize_output

logger = logging.getLogger("craftloop.llm")

OUTPUT_RULES = (
    "OUTPUT RULES:\n"
    "- Write like an experienced human consultant talking to a client: clear, warm, direct. No robotic filler.\n"
    "- Return ONLY the final deliverable. Never show your thinking, drafts, scratchpad or character counts.\n"
    "- Use short headings and bullet points. NEVER use tables or the | character for layout.\n"
    "- Be specific (concrete examples and next steps) instead of generic advice.\n"
    "- NEVER invent facts: no made-up customer quotes, testimonials, statistics, search volumes, prices, "
    "competitor numbers or company details. If you do not have data, label it clearly as an "
    "'estimate' or 'needs verification'.\n"
    "- Describe a website or company ONLY using the 'Website Content' provided. If none was provided or it "
    "could not be read, say so instead of guessing."
)

THINK_RE = re.compile(r"<think>.*?</think>", flags=re.DOTALL | re.IGNORECASE)
RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}


def trim_incomplete(text: str) -> str:
    """When the model hit its token limit it stops mid-sentence. Drop the broken last line."""
    lines = text.rstrip().split("\n")
    while len(lines) > 1:
        last = lines[-1].strip()
        if not last or last.endswith((".", "!", "?", ":", ")", '"', "'", "”", "*", "`")) and not last.endswith('**"'):
            break
        lines.pop()
    return "\n".join(lines).rstrip()


class LLMEmptyOutputError(RuntimeError):
    """Model kept returning empty content after all retries."""


def _clean(text: str | None) -> str:
    text = text or ""
    text = THINK_RE.sub("", text)
    # unclosed <think> (model cut off while thinking)
    text = re.sub(r"<think>.*", "", text, flags=re.DOTALL | re.IGNORECASE)
    return text.strip()


class OllamaService:
    """Hybrid LLM client: OpenRouter in production, local Ollama in development.

    Class name kept as-is so existing imports keep working.
    """

    def __init__(self) -> None:
        self.base_url = settings.OLLAMA_BASE_URL.rstrip("/")
        self.model = settings.OLLAMA_MODEL
        self.timeout = settings.OLLAMA_TIMEOUT
        self.openrouter_api_key = (
            settings.OPENROUTER_API_KEY or os.getenv("OPENROUTER_API_KEY", "")
        ).strip()
        self.openrouter_model = settings.OPENROUTER_MODEL
        self.max_retries = max(1, settings.LLM_MAX_RETRIES)

    async def generate(self, system_prompt: str, user_prompt: str, max_tokens: int = 450) -> str:
        system = f"{system_prompt}\n\n{OUTPUT_RULES}"
        last_error: Exception | None = None
        rate_wait = 0.0
        max_attempts = self.max_retries + 2  # extra patience for rate limits

        for attempt in range(1, max_attempts + 1):
            rate_wait = 0.0
            if attempt > self.max_retries and not (
                isinstance(last_error, httpx.HTTPStatusError) and last_error.response.status_code == 429
            ):
                break
            try:
                if self.openrouter_api_key:
                    text = await self._openrouter(system, user_prompt, max_tokens, attempt)
                else:
                    text = await self._ollama(system, user_prompt, max_tokens)
                if text:
                    return normalize_output(text)
                last_error = LLMEmptyOutputError("Model returned empty output")
                logger.warning("Empty LLM output (attempt %s/%s)", attempt, self.max_retries)
            except httpx.HTTPStatusError as exc:
                last_error = exc
                if exc.response.status_code not in RETRY_STATUS:
                    raise
                logger.warning("LLM HTTP %s (attempt %s/%s)", exc.response.status_code, attempt, max_attempts)
                if exc.response.status_code == 429:
                    try:
                        rate_wait = float(exc.response.headers.get("retry-after", ""))
                    except ValueError:
                        rate_wait = 0.0
                    rate_wait = min(max(rate_wait, 15.0 * attempt), 60.0)  # free models: wait 15s, 30s, 45s...
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                logger.warning("LLM network error %r (attempt %s/%s)", exc, attempt, self.max_retries)

            if attempt < max_attempts:
                await asyncio.sleep(rate_wait or min(2 ** attempt, 10))  # 2s, 4s, 8s... (longer for rate limits)

        if isinstance(last_error, LLMEmptyOutputError):
            raise LLMEmptyOutputError(
                "The AI model returned empty output several times. "
                "Click Run / Resume to retry, or pick a different model."
            )
        if isinstance(last_error, httpx.HTTPStatusError) and last_error.response.status_code == 429:
            raise RuntimeError(
                "The free AI model is busy or today's free limit is used up (rate limit). "
                "Wait a minute and press Resume. For steady use, add a few credits on OpenRouter "
                "or set a different OPENROUTER_MODEL."
            )
        raise RuntimeError(f"The AI model is not responding right now ({last_error}). Click Run / Resume to retry.")

    async def _openrouter(self, system: str, user: str, max_tokens: int, attempt: int) -> str:
        headers = {
            "Authorization": f"Bearer {self.openrouter_api_key}",
            "Content-Type": "application/json",
            "X-Title": settings.APP_NAME,
        }
        payload = {
            "model": self.openrouter_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            # reasoning models spend tokens on thinking first (and then return EMPTY text if they run out),
            # so leave generous room
            "max_tokens": max(max_tokens, 2500),
            "temperature": 0.5,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                "https://openrouter.ai/api/v1/chat/completions", headers=headers, json=payload
            )
            response.raise_for_status()
            data = response.json()
        if data.get("error"):  # OpenRouter sometimes returns 200 + error body
            raise httpx.TransportError(str(data["error"])[:200])
        choices = data.get("choices") or [{}]
        message = (choices[0] or {}).get("message") or {}
        text = _clean(message.get("content"))
        if text and (choices[0] or {}).get("finish_reason") == "length":
            logger.warning("LLM output hit the token limit; trimming the unfinished last line")
            text = trim_incomplete(text)
        return text

    async def _ollama(self, system: str, user: str, max_tokens: int) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "options": {"temperature": 0.5, "num_ctx": 4096, "num_predict": max_tokens},
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(f"{self.base_url}/api/chat", json=payload)
            response.raise_for_status()
            data = response.json()
        return _clean((data.get("message") or {}).get("content"))


ollama_service = OllamaService()
