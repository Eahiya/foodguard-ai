"""Settings parsing that deployment platforms depend on."""

import pytest

from app.core.config import Settings


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgres://u:p@h:5432/d", "postgresql+asyncpg://u:p@h:5432/d"),
        ("postgresql://u:p@h:5432/d", "postgresql+asyncpg://u:p@h:5432/d"),
        ("postgresql+asyncpg://u:p@h:5432/d", "postgresql+asyncpg://u:p@h:5432/d"),
    ],
)
def test_platform_database_urls_get_the_async_driver(given: str, expected: str) -> None:
    assert Settings(database_url=given, _env_file=None).database_url == expected


def test_secure_cookies_default_on_in_production_only() -> None:
    assert Settings(environment="production", _env_file=None).secure_cookies is True
    assert Settings(environment="development", _env_file=None).secure_cookies is False
    assert Settings(environment="production", cookie_secure="", _env_file=None).secure_cookies
