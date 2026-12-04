import os
import httpx
from google import genai
from google.genai import types
from app.core.config import settings


class OllamaService:
    def __init__(self) -> None:
        self.base_url = settings.OLLAMA_BASE_URL.rstrip("/")
        self.model = settings.OLLAMA_MODEL
        self.timeout = settings.OLLAMA_TIMEOUT
        self.gemini_api_key = os.getenv("GEMINI_API_KEY", "AQ.Ab8RN6KP82McF3qNEdEXREwikj9FgB7pQnIi_YWNBNkNyWfZng")

    async def generate(self, system_prompt: str, user_prompt: str, max_tokens: int = 350) -> str:
        # Render / Cloud par GEMINI_API_KEY set hone par Gemini use karega
        if self.gemini_api_key:
            client = genai.Client(vertexai=True, api_key=self.gemini_api_key)
            response = await client.aio.models.generate_content(
                model="gemini-2.5-flash",
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    max_output_tokens=max_tokens,
                    temperature=0.4,
                ),
            )
            return (response.text or "").strip()

        # Local machine par purana Ollama fallback
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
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
            return data.get("message", {}).get("content", "").strip()


ollama_service = OllamaService()
