"""Application settings, read from environment variables (and `.env` in development).

Every variable is documented in `.env.example` at the repository root.
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed settings for the API and the Celery workers."""

    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    app_name: str = "FoodGuard AI"
    app_version: str = "0.1.0"
    environment: str = Field(default="development", description="development | test | production")
    git_sha: str = Field(default="unknown", description="Build commit, injected by CI/Docker")

    database_url: str = "postgresql+asyncpg://foodguard:foodguard@localhost:5432/foodguard"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = "change-me"
    admin_email: str = "admin@foodguard.local"
    admin_password: str = ""
    analyst_password: str = ""
    viewer_password: str = ""
    frontend_origin: str = "http://localhost:3000"

    demo_mode: bool = True
    log_level: str = "INFO"

    @property
    def is_production(self) -> bool:
        """True when running in production (enables stricter security defaults)."""
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings object (cached)."""
    return Settings()
