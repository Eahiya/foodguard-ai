"""Alert rules and the alerts they raise."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class AlertRule(TimestampMixin, Base):
    """E.g. "spike probability ≥ 0.6 for rice in BGD at the 3-month horizon".

    A null ``iso3`` or ``commodity`` means "any".
    """

    __tablename__ = "alert_rules"
    __table_args__ = (
        CheckConstraint("threshold BETWEEN 0 AND 1", name="threshold_range"),
        CheckConstraint("horizon IN (1, 3)", name="horizon_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    iso3: Mapped[str | None] = mapped_column(ForeignKey("countries.iso3"))
    commodity: Mapped[str | None] = mapped_column(ForeignKey("commodities.code"))
    threshold: Mapped[float] = mapped_column(Float)
    horizon: Mapped[int] = mapped_column(SmallInteger, default=3)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    email: Mapped[bool] = mapped_column(Boolean, default=False)


class Alert(TimestampMixin, Base):
    """An in-app notification raised when a published forecast matches a rule.

    ``dedup_key`` ("BGD:rice:2026-11-01:h3") makes one alert per rule and forecast
    target, so re-publishing the same month never notifies twice. Republishing replaces
    forecast rows, so ``forecast_id`` is set to null rather than deleting the alert.
    """

    __tablename__ = "alerts"
    __table_args__ = (UniqueConstraint("rule_id", "dedup_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    rule_id: Mapped[int] = mapped_column(
        ForeignKey("alert_rules.id", ondelete="CASCADE"), index=True
    )
    forecast_id: Mapped[int | None] = mapped_column(ForeignKey("forecasts.id", ondelete="SET NULL"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    dedup_key: Mapped[str] = mapped_column(String(96))
    message: Mapped[str] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
