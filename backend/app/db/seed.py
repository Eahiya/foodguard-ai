"""Seed reference data, demo users and IKS notes. Safe to run on every start.

    python -m app.db.seed

* Countries come from ``foodguard_ml/reference/countries.csv``; commodities from the ML
  config. Existing rows are updated in place.
* Users (PROMPT.md §11): ``ADMIN_EMAIL`` / ``ADMIN_PASSWORD``, plus
  ``analyst@foodguard.local`` (``ANALYST_PASSWORD``) and ``viewer@foodguard.local``
  (``VIEWER_PASSWORD``). A user is created only if missing, so passwords changed later
  are never overwritten, unless ``SEED_RESET_PASSWORDS=true``: then an existing user's
  password is set back to its variable on every start (for demo sites).
  A user whose password variable is empty is skipped.
  In production, placeholder passwords (``change-me…``) are refused.
* IKS notes for India: Kharif and Rabi crop calendars, as seasonal context only.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.db.models import Commodity, Country, IksNote, User
from foodguard_ml import reference
from foodguard_ml.config import COMMODITIES, COMMODITY_LABELS
from foodguard_ml.harmonise.units import standard_unit

logger = logging.getLogger(__name__)

IKS_CREDIT = "General agricultural calendar; refine with local sources"


@dataclass(frozen=True)
class SeedUser:
    email: str
    password: str
    role: str
    full_name: str


def seed_users() -> list[SeedUser]:
    """The three demo accounts; the admin email can be changed with ADMIN_EMAIL."""
    s = get_settings()
    return [
        SeedUser(s.admin_email, s.admin_password, "admin", "Admin"),
        SeedUser("analyst@foodguard.local", s.analyst_password, "analyst", "Demo Analyst"),
        SeedUser("viewer@foodguard.local", s.viewer_password, "viewer", "Demo Viewer"),
    ]


IKS_NOTES = [
    {
        "iso3": "IND",
        "season": "Kharif",
        "sow_start": 6,
        "sow_end": 7,
        "harvest_start": 9,
        "harvest_end": 10,
        "note": (
            "Monsoon season crops (e.g. rice, maize): sown roughly June–July with the "
            "monsoon and harvested roughly September–October."
        ),
        "source": "Indian agricultural crop calendar",
        "credit": IKS_CREDIT,
    },
    {
        "iso3": "IND",
        "season": "Rabi",
        "sow_start": 10,
        "sow_end": 12,
        "harvest_start": 3,
        "harvest_end": 4,
        "note": (
            "Winter season crops (e.g. wheat): sown roughly October–December and "
            "harvested roughly March–April."
        ),
        "source": "Indian agricultural crop calendar",
        "credit": IKS_CREDIT,
    },
]


async def seed_reference(session: AsyncSession) -> None:
    """Upsert countries and commodities."""
    countries = reference.countries()
    rows = [
        {
            "iso3": r.iso3,
            "m49": int(r.m49),
            "name": r.name,
            "region": r.region,
            "lat": float(r.lat),
            "lon": float(r.lon),
        }
        for r in countries.itertuples()
    ]
    stmt = insert(Country).values(rows)
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=[Country.iso3],
            set_={c: stmt.excluded[c] for c in ("m49", "name", "region", "lat", "lon")},
        )
    )
    crows = [
        {"code": c, "label": COMMODITY_LABELS[c], "unit": standard_unit(c)} for c in COMMODITIES
    ]
    cstmt = insert(Commodity).values(crows)
    await session.execute(
        cstmt.on_conflict_do_update(
            index_elements=[Commodity.code],
            set_={"label": cstmt.excluded.label, "unit": cstmt.excluded.unit},
        )
    )


async def seed_accounts(session: AsyncSession) -> list[str]:
    """Create missing demo users (and reset passwords if asked). Returns the emails created."""
    settings = get_settings()
    created = []
    for u in seed_users():
        password = u.password
        if not password:
            logger.warning("No password configured for %s; skipping", u.email)
            continue
        existing = await session.scalar(select(User).where(User.email == u.email))
        reset = (
            existing is not None
            and settings.seed_reset_passwords
            and not verify_password(password, existing.password_hash)
        )
        if existing is not None and not reset:
            continue
        if settings.is_production and password.startswith("change-me"):
            raise RuntimeError(f"Refusing to seed {u.email} with a placeholder password")
        if existing is not None:
            existing.password_hash = hash_password(password)
            logger.info("Password reset from the environment for %s", u.email)
            continue
        session.add(
            User(
                email=u.email,
                password_hash=hash_password(password),
                role=u.role,
                full_name=u.full_name,
                is_active=True,
            )
        )
        created.append(u.email)
    return created


async def seed_iks(session: AsyncSession) -> None:
    """Insert the India crop-calendar notes once (matched by country + season)."""
    for note in IKS_NOTES:
        exists = await session.scalar(
            select(IksNote.id).where(IksNote.iso3 == note["iso3"], IksNote.season == note["season"])
        )
        if not exists:
            session.add(IksNote(**note))


async def run() -> None:
    """Seed everything in one transaction (with its own short-lived engine)."""
    engine = create_async_engine(get_settings().database_url)
    try:
        async with async_sessionmaker(engine)() as session, session.begin():
            await seed_reference(session)
            created = await seed_accounts(session)
            await seed_iks(session)
    finally:
        await engine.dispose()
    logger.info("Seed complete; users created: %s", created or "none")


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run())


if __name__ == "__main__":
    main()
