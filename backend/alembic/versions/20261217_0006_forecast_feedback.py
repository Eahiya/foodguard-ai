"""forecast feedback

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-17 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

VERDICTS = "('useful', 'too_high', 'too_low', 'missing_context', 'data_problem')"


def upgrade() -> None:
    op.create_table(
        "forecast_feedback",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("forecast_id", sa.Integer(), nullable=True),
        sa.Column("iso3", sa.String(length=3), nullable=False),
        sa.Column("commodity", sa.String(length=32), nullable=False),
        sa.Column("origin_month", sa.Date(), nullable=False),
        sa.Column("horizon", sa.SmallInteger(), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("p50", sa.Float(), nullable=False),
        sa.Column("spike_prob", sa.Float(), nullable=False),
        sa.Column("verdict", sa.String(length=16), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("resolved", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            f"verdict IN {VERDICTS}", name=op.f("ck_forecast_feedback_verdict_valid")
        ),
        sa.CheckConstraint("horizon IN (1, 3)", name=op.f("ck_forecast_feedback_horizon_valid")),
        sa.ForeignKeyConstraint(
            ["forecast_id"],
            ["forecasts.id"],
            name=op.f("fk_forecast_feedback_forecast_id_forecasts"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["iso3"], ["countries.iso3"], name=op.f("fk_forecast_feedback_iso3_countries")
        ),
        sa.ForeignKeyConstraint(
            ["commodity"],
            ["commodities.code"],
            name=op.f("fk_forecast_feedback_commodity_commodities"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_forecast_feedback_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_forecast_feedback")),
    )
    op.create_index(op.f("ix_forecast_feedback_iso3"), "forecast_feedback", ["iso3"])


def downgrade() -> None:
    op.drop_index(op.f("ix_forecast_feedback_iso3"), table_name="forecast_feedback")
    op.drop_table("forecast_feedback")
