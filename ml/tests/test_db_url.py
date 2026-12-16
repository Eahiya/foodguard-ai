"""The ML package accepts every database URL form the app and hosting platforms use."""

import pytest

from foodguard_ml.db import sync_database_url


@pytest.mark.parametrize(
    "given",
    [
        "postgresql+asyncpg://u:p@h:5432/d",
        "postgresql://u:p@h:5432/d",
        "postgres://u:p@h:5432/d",
    ],
)
def test_sync_url_uses_psycopg(given: str) -> None:
    assert sync_database_url(given) == "postgresql+psycopg://u:p@h:5432/d"
