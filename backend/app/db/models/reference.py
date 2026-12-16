"""Reference data: countries, commodities, markets and IKS notes."""

from __future__ import annotations

from sqlalchemy import Float, ForeignKey, Integer, SmallInteger, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Country(Base):
    """A country, keyed by ISO 3166-1 alpha-3."""

    __tablename__ = "countries"

    iso3: Mapped[str] = mapped_column(String(3), primary_key=True)
    m49: Mapped[int] = mapped_column(Integer, unique=True)
    name: Mapped[str] = mapped_column(String(120))
    region: Mapped[str] = mapped_column(String(80))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)


class Commodity(Base):
    """One of the four modelled staples."""

    __tablename__ = "commodities"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)  # e.g. "vegetable_oil"
    label: Mapped[str] = mapped_column(String(64))
    unit: Mapped[str] = mapped_column(String(8))  # "KG" or "L"


class Market(Base):
    """A WFP market (market-level observations reference it)."""

    __tablename__ = "markets"
    __table_args__ = (UniqueConstraint("iso3", "admin1", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    iso3: Mapped[str] = mapped_column(ForeignKey("countries.iso3"), index=True)
    admin1: Mapped[str] = mapped_column(String(120), default="")
    name: Mapped[str] = mapped_column(String(160))
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)


class IksNote(TimestampMixin, Base):
    """Seasonal context (e.g. Kharif/Rabi) and credited traditional early-warning notes.

    Context only: not a model input unless turned into a season feature.
    Months are 1–12; a season may wrap the year end (e.g. sow Oct → Dec).
    """

    __tablename__ = "iks_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    iso3: Mapped[str] = mapped_column(ForeignKey("countries.iso3"), index=True)
    season: Mapped[str] = mapped_column(String(64))
    sow_start: Mapped[int | None] = mapped_column(SmallInteger)
    sow_end: Mapped[int | None] = mapped_column(SmallInteger)
    harvest_start: Mapped[int | None] = mapped_column(SmallInteger)
    harvest_end: Mapped[int | None] = mapped_column(SmallInteger)
    note: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(255))
    credit: Mapped[str] = mapped_column(String(255))
