"""Application settings, read from environment variables (and `.env` in development).

Every variable is documented in `.env.example` at the repository root.
"""

from functools import lru_cache
from urllib.parse import parse_qsl, urlencode

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _asyncpg_query(url: str) -> str:
    """asyncpg takes ``ssl=`` where libpq URLs (Neon, Supabase…) say ``sslmode=``, and it
    rejects libpq-only options such as ``channel_binding``."""
    base, _, query = url.partition("?")
    params = []
    for key, value in parse_qsl(query, keep_blank_values=True):
        if key == "sslmode":
            params.append(("ssl", value))
        elif key not in ("channel_binding", "options"):
            params.append((key, value))
    return f"{base}?{urlencode(params)}" if params else base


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
    # Reset the seeded users' passwords to the values above on every start (demo sites).
    seed_reset_passwords: bool = False
    frontend_origin: str = "http://localhost:3000"

    demo_mode: bool = True
    log_level: str = "INFO"
    # Requests slower than this are logged as warnings ("slow request").
    slow_request_ms: int = 1000

    # Auth: short-lived access token, rotating refresh token (both httpOnly cookies).
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    cookie_secure: bool | None = Field(
        default=None, description="Secure cookies; defaults to true in production"
    )
    cookie_domain: str | None = None
    allow_registration: bool = True
    # "Continue as guest": a shared, read-only viewer session without an account.
    allow_guest: bool = True

    # Rate limits (slowapi). Storage defaults to REDIS_URL; "memory://" for tests.
    rate_limit_storage: str | None = None
    rate_limit_auth: str = "10/minute"
    rate_limit_whatif: str = "20/minute"

    # Redis response cache for heavy GETs (invalidated on publish / promote).
    cache_ttl_seconds: int = 600
    cache_backend: str = Field(default="redis", description="redis | memory | none")

    # Optional email for alerts (disabled by default).
    smtp_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "foodguard@localhost"
    smtp_starttls: bool = True

    @property
    def is_production(self) -> bool:
        """True when running in production (enables stricter security defaults)."""
        return self.environment == "production"

    @field_validator("cookie_secure", "cookie_domain", "rate_limit_storage", mode="before")
    @classmethod
    def _empty_is_unset(cls, value: object) -> object:
        """`COOKIE_SECURE=` (empty, as in .env.example) means "use the default"."""
        return None if value == "" else value

    @field_validator("database_url", mode="after")
    @classmethod
    def _async_driver(cls, value: str) -> str:
        """Accept the plain URLs hosting platforms give (``postgres://``, ``postgresql://``)."""
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                value = "postgresql+asyncpg://" + value[len(prefix) :]
        if value.startswith("postgresql+asyncpg://") and "?" in value:
            value = _asyncpg_query(value)
        return value

    @property
    def secure_cookies(self) -> bool:
        """Cookies carry the Secure flag (always in production unless overridden)."""
        return self.is_production if self.cookie_secure is None else self.cookie_secure


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings object (cached)."""
    return Settings()
