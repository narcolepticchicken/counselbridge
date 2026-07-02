"""CounselBridge application configuration."""

from __future__ import annotations

from typing import Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    All settings follow Pydantic v2 patterns with validation.
    Sensitive values are loaded from .env in development.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_NAME: str = "CounselBridge"
    ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    # Database
    DATABASE_URL: str = (
        "postgresql+asyncpg://postgres:postgres@db:5432/counselbridge"
    )
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 10
    DATABASE_POOL_TIMEOUT: int = 30
    DATABASE_POOL_RECYCLE: int = 1800

    # Redis
    REDIS_URL: str = "redis://redis:6379/0"

    # OpenAI
    OPENAI_API_KEY: str
    EMBEDDING_MODEL: str = "text-embedding-3-large"
    EMBEDDING_DIMENSIONS: int = 3072
    LLM_MODEL: str = "gpt-4o"
    LLM_TEMPERATURE: float = 0.1
    LLM_MAX_TOKENS: int = 4096

    # JWT
    JWT_SECRET: str
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_HOURS: int = 24
    JWT_REFRESH_EXPIRATION_HOURS: int = 168

    # File Upload
    MAX_UPLOAD_SIZE_MB: int = 50
    UPLOAD_DIR: str = "/app/uploads"

    # Vector Store
    VECTOR_TABLE: str = "document_chunks"

    # Celery
    CELERY_BROKER_URL: Optional[str] = None
    CELERY_RESULT_BACKEND: Optional[str] = None

    @field_validator("CELERY_BROKER_URL", mode="before")
    @classmethod
    def _default_celery_broker(cls, v: Optional[str], info) -> str:
        """Default CELERY_BROKER_URL to REDIS_URL if not set."""
        if v is not None:
            return v
        values = info.data
        return values.get("REDIS_URL", "redis://redis:6379/0")

    @field_validator("CELERY_RESULT_BACKEND", mode="before")
    @classmethod
    def _default_celery_backend(cls, v: Optional[str], info) -> str:
        """Default CELERY_RESULT_BACKEND to REDIS_URL if not set."""
        if v is not None:
            return v
        values = info.data
        return values.get("REDIS_URL", "redis://redis:6379/0")

    @field_validator("DEBUG", mode="before")
    @classmethod
    def _debug_from_env(cls, v: bool, info) -> bool:
        """Enable DEBUG mode in development environment."""
        if v:
            return v
        values = info.data
        env = values.get("ENV", "development")
        return env == "development"

    @property
    def database_url(self) -> str:
        """Return the database URL for SQLAlchemy."""
        return self.DATABASE_URL

    @property
    def async_database_url(self) -> str:
        """Ensure the database URL uses asyncpg driver."""
        url = self.DATABASE_URL
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return url

    @property
    def sync_database_url(self) -> str:
        """Return a synchronous database URL for Alembic."""
        url = self.DATABASE_URL
        if url.startswith("postgresql+asyncpg://"):
            url = url.replace("postgresql+asyncpg://", "postgresql://", 1)
        elif url.startswith("postgresql+psycopg2://"):
            url = url.replace("postgresql+psycopg2://", "postgresql://", 1)
        return url


# Global settings instance - loaded once at startup
_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """Return the global Settings instance, creating it if necessary.

    This function follows the singleton pattern to ensure settings
    are loaded only once per application lifecycle.
    """
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reload_settings() -> Settings:
    """Force reload settings from environment.

    Useful in testing scenarios where environment variables change.
    """
    global _settings
    _settings = Settings()
    return _settings
