from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Craftloop AI"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    DATABASE_URL: str
    SYNC_DATABASE_URL: str
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen3:1.7b"
    OLLAMA_TIMEOUT: int = 180
    AGENCY_ACCESS_PIN: str = ""
    GEMINI_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_MODEL: str = "openrouter/free"
    # Bring your own provider: any OpenAI-compatible API (Groq, Gemini, OpenAI, DeepSeek, Together, ...)
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = ""      # e.g. https://api.groq.com/openai/v1
    LLM_MODEL: str = ""         # e.g. llama-3.3-70b-versatile
    LLM_MAX_RETRIES: int = 3

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
