"""refresh tokens; alert de-duplication and details

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-16 08:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "refresh_tokens",
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_refresh_tokens_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("jti", name=op.f("pk_refresh_tokens")),
    )
    op.create_index(op.f("ix_refresh_tokens_user_id"), "refresh_tokens", ["user_id"], unique=False)

    op.add_column("alerts", sa.Column("dedup_key", sa.String(length=96), nullable=False))
    op.add_column(
        "alerts",
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.create_unique_constraint(
        op.f("uq_alerts_rule_id_dedup_key"), "alerts", ["rule_id", "dedup_key"]
    )
    op.alter_column("alerts", "forecast_id", existing_type=sa.Integer(), nullable=True)
    op.drop_constraint("fk_alerts_forecast_id_forecasts", "alerts", type_="foreignkey")
    op.create_foreign_key(
        op.f("fk_alerts_forecast_id_forecasts"),
        "alerts",
        "forecasts",
        ["forecast_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_alerts_forecast_id_forecasts", "alerts", type_="foreignkey")
    op.execute("DELETE FROM alerts WHERE forecast_id IS NULL")
    op.create_foreign_key(
        op.f("fk_alerts_forecast_id_forecasts"),
        "alerts",
        "forecasts",
        ["forecast_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.alter_column("alerts", "forecast_id", existing_type=sa.Integer(), nullable=False)
    op.drop_constraint(op.f("uq_alerts_rule_id_dedup_key"), "alerts", type_="unique")
    op.drop_column("alerts", "details")
    op.drop_column("alerts", "dedup_key")
    op.drop_index(op.f("ix_refresh_tokens_user_id"), table_name="refresh_tokens")
    op.drop_table("refresh_tokens")
