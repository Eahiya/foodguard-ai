"""forecast archive (append-only record of every published forecast)

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-16 17:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "forecast_archive",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("iso3", sa.String(length=3), nullable=False),
        sa.Column("commodity", sa.String(length=32), nullable=False),
        sa.Column("origin_month", sa.Date(), nullable=False),
        sa.Column("horizon", sa.SmallInteger(), nullable=False),
        sa.Column("target_month", sa.Date(), nullable=False),
        sa.Column("p10", sa.Float(), nullable=False),
        sa.Column("p50", sa.Float(), nullable=False),
        sa.Column("p90", sa.Float(), nullable=False),
        sa.Column("spike_prob", sa.Float(), nullable=False),
        sa.Column("alps_band", sa.String(length=8), nullable=False),
        sa.Column("price_basis", sa.String(length=8), nullable=False),
        sa.Column("data_as_of", sa.Date(), nullable=False),
        sa.Column(
            "published_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("horizon IN (1, 3)", name=op.f("ck_forecast_archive_horizon_valid")),
        sa.CheckConstraint(
            "spike_prob BETWEEN 0 AND 1", name=op.f("ck_forecast_archive_spike_prob_range")
        ),
        sa.CheckConstraint(
            "p10 <= p50 AND p50 <= p90", name=op.f("ck_forecast_archive_interval_ordered")
        ),
        sa.CheckConstraint(
            "price_basis IN ('local', 'usd')", name=op.f("ck_forecast_archive_price_basis_valid")
        ),
        sa.ForeignKeyConstraint(
            ["commodity"],
            ["commodities.code"],
            name=op.f("fk_forecast_archive_commodity_commodities"),
        ),
        sa.ForeignKeyConstraint(
            ["iso3"], ["countries.iso3"], name=op.f("fk_forecast_archive_iso3_countries")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_forecast_archive")),
        sa.UniqueConstraint(
            "model_version",
            "iso3",
            "commodity",
            "origin_month",
            "horizon",
            name="uq_forecast_archive_series",
        ),
    )
    op.create_index(
        op.f("ix_forecast_archive_is_demo"), "forecast_archive", ["is_demo", "target_month"]
    )
    # Keep what is already published: the current forecasts become the first archive rows.
    op.execute("""
        INSERT INTO forecast_archive (model_version, is_demo, iso3, commodity, origin_month,
            horizon, target_month, p10, p50, p90, spike_prob, alps_band, price_basis,
            data_as_of, published_at)
        SELECT mv.version, mv.is_demo, f.iso3, f.commodity, f.origin_month, f.horizon,
            (f.origin_month + make_interval(months => f.horizon))::date,
            f.p10, f.p50, f.p90, f.spike_prob, f.alps_band,
            COALESCE(mv.config ->> 'price_currency', 'local'), f.data_as_of, f.created_at
        FROM forecasts f JOIN model_versions mv ON mv.id = f.model_version_id
        ON CONFLICT DO NOTHING
        """)


def downgrade() -> None:
    op.drop_index(op.f("ix_forecast_archive_is_demo"), table_name="forecast_archive")
    op.drop_table("forecast_archive")
