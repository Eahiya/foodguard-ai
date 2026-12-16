"""Data tables: raw observations, the harmonised panel, drivers, features, ingestion runs."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class IngestionRun(Base):
    """One connector run. Written by the ML package (``foodguard_ml.ingest.base``)."""

    __tablename__ = "ingestion_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(64), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16))  # running|success|failed|unavailable
    rows: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    error: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )


class PriceObservation(Base):
    """A raw market-level WFP price (kept as published, before unit conversion)."""

    __tablename__ = "price_observations"
    __table_args__ = (Index(None, "market_id", "commodity", "date"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    market_id: Mapped[int] = mapped_column(ForeignKey("markets.id", ondelete="CASCADE"))
    commodity: Mapped[str] = mapped_column(ForeignKey("commodities.code"))
    source_commodity: Mapped[str] = mapped_column(String(120))
    date: Mapped[date] = mapped_column(Date)
    pricetype: Mapped[str] = mapped_column(String(16))
    unit: Mapped[str] = mapped_column(String(32))
    currency: Mapped[str] = mapped_column(String(8))
    price: Mapped[float] = mapped_column(Float)
    usdprice: Mapped[float | None] = mapped_column(Float)
    ingestion_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("ingestion_runs.id", ondelete="SET NULL")
    )


class PanelMonthly(Base):
    """Harmonised national price per country × commodity × month (mid-month date)."""

    __tablename__ = "panel_monthly"

    iso3: Mapped[str] = mapped_column(ForeignKey("countries.iso3"), primary_key=True)
    commodity: Mapped[str] = mapped_column(ForeignKey("commodities.code"), primary_key=True)
    month: Mapped[date] = mapped_column(Date, primary_key=True)
    price_local: Mapped[float] = mapped_column(Float)
    price_usd: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str] = mapped_column(String(8))
    unit: Mapped[str] = mapped_column(String(8))
    pricetype: Mapped[str] = mapped_column(String(16))
    source_commodity: Mapped[str] = mapped_column(String(120))
    n_markets: Mapped[int] = mapped_column(Integer)
    imputed: Mapped[bool] = mapped_column(Boolean, default=False)
    qualifies: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(32))
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class DriversMonthly(Base):
    """Driver values per country-month (global drivers repeated per country), as JSON.

    ``driver_values`` keys: brent, urea, intl_*, ffpi, fx_implied, precip_mm, temp_c,
    conflict_events, conflict_fatalities. ``sources`` records where each group came from.
    """

    __tablename__ = "drivers_monthly"

    iso3: Mapped[str] = mapped_column(ForeignKey("countries.iso3"), primary_key=True)
    month: Mapped[date] = mapped_column(Date, primary_key=True)
    driver_values: Mapped[dict[str, Any]] = mapped_column(JSONB)
    sources: Mapped[dict[str, Any]] = mapped_column(JSONB)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)


class FeaturesMonthly(Base):
    """Leakage-safe feature vector as of origin month ``month`` (Phase 2)."""

    __tablename__ = "features_monthly"

    iso3: Mapped[str] = mapped_column(ForeignKey("countries.iso3"), primary_key=True)
    commodity: Mapped[str] = mapped_column(ForeignKey("commodities.code"), primary_key=True)
    month: Mapped[date] = mapped_column(Date, primary_key=True)
    feature_set: Mapped[str] = mapped_column(String(32), primary_key=True, default="v1")
    features: Mapped[dict[str, Any]] = mapped_column(JSONB)
