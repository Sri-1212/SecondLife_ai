"""Application configuration loaded from backend/.env."""

import logging
from pathlib import Path
import secrets

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("secondlife.config")

# Always resolve backend/.env regardless of the current working directory.
ENV_PATH = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    """Runtime settings read from environment variables or backend/.env."""

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    EMBED_MODEL: str = "gemini-embedding-001"
    MOCK_LLM: bool = False
    JWT_SECRET: str = ""
    JWT_EXPIRE_HOURS: int = 24
    CORS_ORIGINS: str = "http://localhost:5173"
    FRONTEND_URL: str = "http://localhost:5173"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    RATE_LIMIT_READ_PER_MIN: int = Field(default=300, ge=1)
    RATE_LIMIT_WRITE_PER_MIN: int = Field(default=30, ge=1)

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins from env with localhost fallback."""
        origins = [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
        return origins or ["http://localhost:5173"]

    model_config = SettingsConfigDict(
        env_file=ENV_PATH,
        env_file_encoding="utf-8-sig",
        extra="ignore",
    )

    @model_validator(mode="after")
    def _ensure_jwt_secret(self) -> "Settings":
        """Generate a random ephemeral JWT secret if none is configured."""
        if not self.JWT_SECRET or not self.JWT_SECRET.strip():
            self.JWT_SECRET = secrets.token_urlsafe(32)
            logger.warning(
                "JWT_SECRET is missing; generated a random secret at startup. "
                "Existing tokens will reset on server restart."
            )
        else:
            self.JWT_SECRET = self.JWT_SECRET.strip()
        return self


settings = Settings()
