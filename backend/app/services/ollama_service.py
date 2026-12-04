import os
import re
import httpx
from app.core.config import settings


class OllamaService:
    def __init__(self) -> None:
        self.base_url = settings.OLLAMA_BASE_URL.rstrip("/")
        self.model = settings.OLLAMA_MODEL
        self.timeout = settings.OLLAMA_TIMEOUT
        self.openrouter_api_key = os.getenv("OPENROUTER_API_KEY", "").strip()

    async def generate(self, system_prompt: str, user_prompt: str, max_tokens: int = 500) -> str:
        clean_system = (
            f"{system_prompt}\n\n"
            "OUTPUT RULES: Return ONLY the final polished deliverable. "
            "Never include internal thinking, scratchpad notes, or character counting. "
            "Do NOT use ASCII/Markdown pipe tables (|---|); use clean headings and bullet points instead."
        )

        if self.openrouter_api_key:
            headers = {
                "Authorization": f"Bearer {self.openrouter_api_key}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": "meta-llama/llama-3.3-70b-instruct:free",
                "messages": [
                    {"role": "system", "content": clean_system},
                    {"role": "user", "content": user_prompt},
                ],
                "max_tokens": max(max_tokens, 800),
                "temperature": 0.4,
            }
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
                message = data.get("choices", [{}])[0].get("message", {})
                content = message.get("content") or ""
                # Strip any <think>...</think> blocks if a model emits them
                content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
                return content or "Deliverable generated."

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": clean_system},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "options": {
                "temperature": 0.4,
                "num_ctx": 2048,
                "num_predict": max_tokens,
            },
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(f"{self.base_url}/api/chat", json=payload)
            response.raise_for_status()
            data = response.json()
            content = data.get("message", {}).get("content") or ""
            content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
            return content or "Deliverable generated."


ollama_service = OllamaService()
