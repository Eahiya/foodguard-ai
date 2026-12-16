"""Model versions, published forecasts and their SHAP explanations."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Float,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

ALPS_BANDS = ("normal", "stress", "alert", "crisis")


class ModelVersion(TimestampMixin, Base):
    """A trained model bundle. Exactly one version can be active at a time."""

    __tablename__ = "model_versions"
    __table_args__ = (
        UniqueConstraint("name", "version"),
        # At most one active version (partial unique index).
        Index(
            "uq_model_versions_one_active",
            "is_active",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    version: Mapped[str] = mapped_column(String(64))
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    artefact_path: Mapped[str] = mapped_column(String(500))
    data_hash: Mapped[str] = mapped_column(String(64))
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    feature_list: Mapped[list[str]] = mapped_column(JSONB, default=list)
    global_importance: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class Forecast(TimestampMixin, Base):
    """One published forecast: country × commodity × origin month × horizon."""

    __tablename__ = "forecasts"
    __table_args__ = (
        UniqueConstraint("iso3", "commodity", "origin_month", "horizon", "model_version_id"),
        CheckConstraint("horizon IN (1, 3)", name="horizon_valid"),
        CheckConstraint("spike_prob BETWEEN 0 AND 1", name="spike_prob_range"),
        CheckConstraint(f"alps_band IN {ALPS_BANDS}", name="alps_band_valid"),
        CheckConstraint("p10 <= p50 AND p50 <= p90", name="interval_ordered"),
        Index(None, "iso3", "commodity", "origin_month"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    iso3: Mapped[str] = mapped_column(ForeignKey("countries.iso3"))
    commodity: Mapped[str] = mapped_column(ForeignKey("commodities.code"))
    origin_month: Mapped[date] = mapped_column(Date)
    horizon: Mapped[int] = mapped_column(SmallInteger)
    p10: Mapped[float] = mapped_column(Float)
    p50: Mapped[float] = mapped_column(Float)
    p90: Mapped[float] = mapped_column(Float)
    spike_prob: Mapped[float] = mapped_column(Float)
    alps_band: Mapped[str] = mapped_column(String(8))
    anomaly_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    anomaly_source: Mapped[str | None] = mapped_column(String(32))  # stl | isolation_forest | both
    data_as_of: Mapped[date] = mapped_column(Date)  # freshness shown next to every forecast
    model_version_id: Mapped[int] = mapped_column(
        ForeignKey("model_versions.id", ondelete="CASCADE")
    )


class Explanation(Base):
    """SHAP explanation and plain-language narrative for one forecast."""

    __tablename__ = "explanations"

    id: Mapped[int] = mapped_column(primary_key=True)
    forecast_id: Mapped[int] = mapped_column(
        ForeignKey("forecasts.id", ondelete="CASCADE"), unique=True
    )
    shap: Mapped[dict[str, Any]] = mapped_column(JSONB)  # top-10 detailed + base value
    grouped: Mapped[dict[str, Any]] = mapped_column(JSONB)  # by driver family
    narrative: Mapped[str] = mapped_column(Text)
