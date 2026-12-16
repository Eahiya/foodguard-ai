"""crisis replay episodes

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-16 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "replay_episodes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("iso3", sa.String(length=3), nullable=False),
        sa.Column("commodity", sa.String(length=32), nullable=False),
        sa.Column("onset_month", sa.Date(), nullable=False),
        sa.Column("end_month", sa.Date(), nullable=False),
        sa.Column("duration_months", sa.SmallInteger(), nullable=False),
        sa.Column("peak_band", sa.String(length=8), nullable=False),
        sa.Column("warned", sa.Boolean(), nullable=False),
        sa.Column("lead_months", sa.SmallInteger(), nullable=False),
        sa.Column("max_prob_before", sa.Float(), nullable=False),
        sa.Column("path", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("shocks", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("data_hash", sa.String(length=64), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "lead_months BETWEEN 0 AND 3", name=op.f("ck_replay_episodes_lead_months_range")
        ),
        sa.CheckConstraint(
            "max_prob_before BETWEEN 0 AND 1",
            name=op.f("ck_replay_episodes_max_prob_before_range"),
        ),
        sa.ForeignKeyConstraint(
            ["commodity"],
            ["commodities.code"],
            name=op.f("fk_replay_episodes_commodity_commodities"),
        ),
        sa.ForeignKeyConstraint(
            ["iso3"], ["countries.iso3"], name=op.f("fk_replay_episodes_iso3_countries")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_replay_episodes")),
    )
    op.create_index(
        op.f("ix_replay_episodes_is_demo"),
        "replay_episodes",
        ["is_demo", "onset_month"],
    )
    op.create_index(op.f("ix_replay_episodes_iso3"), "replay_episodes", ["iso3", "commodity"])


def downgrade() -> None:
    op.drop_index(op.f("ix_replay_episodes_iso3"), table_name="replay_episodes")
    op.drop_index(op.f("ix_replay_episodes_is_demo"), table_name="replay_episodes")
    op.drop_table("replay_episodes")
