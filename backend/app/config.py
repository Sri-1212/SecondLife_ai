"""Application configuration loaded from backend/.env."""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

# Always resolve backend/.env regardless of the current working directory.
ENV_PATH = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    """Runtime settings read from environment variables or backend/.env."""

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    EMBED_MODEL: str = "gemini-embedding-001"
    MOCK_LLM: bool = False

    model_config = SettingsConfigDict(
        env_file=ENV_PATH,
        env_file_encoding="utf-8-sig",
        extra="ignore",
    )


settings = Settings()
