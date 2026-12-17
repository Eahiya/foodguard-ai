"""Alert rules and the alerts they raise."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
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


class ActionTrigger(TimestampMixin, Base):
    """A pre-agreed anticipatory-action trigger, shared by the whole organisation.

    E.g. "spike probability ≥ 0.5 at the 3-month horizon for rice in BGD in 2
    consecutive published forecasts → release cash transfers". Its status is computed
    from the append-only ``forecast_archive``, so history can't be rewritten.
    """

    __tablename__ = "action_triggers"
    __table_args__ = (
        CheckConstraint("threshold BETWEEN 0 AND 1", name="threshold_range"),
        CheckConstraint(
            "watch_threshold IS NULL OR (watch_threshold >= 0 AND watch_threshold <= threshold)",
            name="watch_range",
        ),
        CheckConstraint("horizon IN (1, 3)", name="horizon_valid"),
        CheckConstraint("consecutive BETWEEN 1 AND 6", name="consecutive_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    iso3: Mapped[str] = mapped_column(ForeignKey("countries.iso3"), index=True)
    commodity: Mapped[str] = mapped_column(ForeignKey("commodities.code"))
    horizon: Mapped[int] = mapped_column(SmallInteger, default=3)
    threshold: Mapped[float] = mapped_column(Float)
    watch_threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    consecutive: Mapped[int] = mapped_column(SmallInteger, default=1)
    action: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


FEEDBACK_VERDICTS = ("useful", "too_high", "too_low", "missing_context", "data_problem")


class ForecastFeedback(TimestampMixin, Base):
    """A user's verdict on one published forecast, with an optional comment.

    The forecast is copied in (country, commodity, months, model version, median and
    spike probability), so the feedback still makes sense after the forecast is replaced.
    """

    __tablename__ = "forecast_feedback"
    __table_args__ = (
        CheckConstraint(f"verdict IN {FEEDBACK_VERDICTS}", name="verdict_valid"),
        CheckConstraint("horizon IN (1, 3)", name="horizon_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    forecast_id: Mapped[int | None] = mapped_column(
        ForeignKey("forecasts.id", ondelete="SET NULL"), nullable=True
    )
    iso3: Mapped[str] = mapped_column(ForeignKey("countries.iso3"), index=True)
    commodity: Mapped[str] = mapped_column(ForeignKey("commodities.code"))
    origin_month: Mapped[date] = mapped_column(Date)
    horizon: Mapped[int] = mapped_column(SmallInteger)
    model_version: Mapped[str] = mapped_column(String(64))
    p50: Mapped[float] = mapped_column(Float)
    spike_prob: Mapped[float] = mapped_column(Float)
    verdict: Mapped[str] = mapped_column(String(16))
    comment: Mapped[str] = mapped_column(Text, default="")
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
