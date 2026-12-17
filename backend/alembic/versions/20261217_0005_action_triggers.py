"""anticipatory-action triggers

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-17 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "action_triggers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("iso3", sa.String(length=3), nullable=False),
        sa.Column("commodity", sa.String(length=32), nullable=False),
        sa.Column("horizon", sa.SmallInteger(), nullable=False),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("watch_threshold", sa.Float(), nullable=True),
        sa.Column("consecutive", sa.SmallInteger(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "threshold BETWEEN 0 AND 1", name=op.f("ck_action_triggers_threshold_range")
        ),
        sa.CheckConstraint(
            "watch_threshold IS NULL OR (watch_threshold >= 0 AND watch_threshold <= threshold)",
            name=op.f("ck_action_triggers_watch_range"),
        ),
        sa.CheckConstraint("horizon IN (1, 3)", name=op.f("ck_action_triggers_horizon_valid")),
        sa.CheckConstraint(
            "consecutive BETWEEN 1 AND 6", name=op.f("ck_action_triggers_consecutive_range")
        ),
        sa.ForeignKeyConstraint(
            ["commodity"],
            ["commodities.code"],
            name=op.f("fk_action_triggers_commodity_commodities"),
        ),
        sa.ForeignKeyConstraint(
            ["iso3"], ["countries.iso3"], name=op.f("fk_action_triggers_iso3_countries")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_action_triggers_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_action_triggers")),
    )
    op.create_index(op.f("ix_action_triggers_iso3"), "action_triggers", ["iso3"])


def downgrade() -> None:
    op.drop_index(op.f("ix_action_triggers_iso3"), table_name="action_triggers")
    op.drop_table("action_triggers")
