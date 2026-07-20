"""Application configuration.

All settings are read from environment variables (or a local `.env` file)
using pydantic-settings. This is the single source of truth for config so
that no module reaches into `os.environ` directly.
"""
from __future__ import annotations

from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings loaded from the environment."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---- Database ----
    use_sqlite: bool = Field(default=True, alias="USE_SQLITE")
    database_url: str = Field(
        default="postgresql+psycopg2://postgres:postgres@localhost:5432/planpilot",
        alias="DATABASE_URL",
    )
    sqlite_path: str = Field(default="planpilot.db", alias="SQLITE_PATH")

    # ---- Auth / JWT ----
    jwt_secret_key: str = Field(default="dev-insecure-secret-change-me", alias="JWT_SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    access_token_expire_minutes: int = Field(default=30, alias="ACCESS_TOKEN_EXPIRE_MINUTES")
    refresh_token_expire_days: int = Field(default=7, alias="REFRESH_TOKEN_EXPIRE_DAYS")

    # ---- Gemini ----
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-2.0-flash", alias="GEMINI_MODEL")

    # ---- CORS ----
    # Stored as a raw comma-separated string so pydantic-settings does not try
    # to JSON-decode it from the .env file. Use `cors_origins` for the list.
    cors_origins_raw: str = Field(default="http://localhost:3000", alias="CORS_ORIGINS")

    @property
    def cors_origins(self) -> List[str]:
        """Allowed CORS origins parsed from the comma-separated string."""
        return [o.strip() for o in self.cors_origins_raw.split(",") if o.strip()]

    @property
    def sqlalchemy_database_uri(self) -> str:
        """Resolve the effective database URI based on the USE_SQLITE flag."""
        if self.use_sqlite:
            return f"sqlite:///{self.sqlite_path}"
        return self.database_url

    @property
    def gemini_enabled(self) -> bool:
        """Whether a real Gemini key is configured (otherwise we mock)."""
        return bool(self.gemini_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()


settings = get_settings()
