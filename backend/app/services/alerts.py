"""Alert rules: after each publish (and on promote) every active rule is checked against
the active model's forecasts. A match creates one in-app alert per rule and forecast
target (country, commodity, origin month, horizon), so re-publishing never repeats an
alert. Email is optional (``SMTP_ENABLED``) and best effort."""

from __future__ import annotations

import logging
import smtplib
from datetime import date
from email.message import EmailMessage
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import Alert, AlertRule, Country, Forecast, ModelVersion, User
from app.schemas.alerts import AlertRuleIn, AlertRuleUpdate
from app.services.common import active_version, check_commodity, current_from, get_country

logger = logging.getLogger(__name__)

COMMODITY_WORDS = {"vegetable_oil": "Vegetable oil"}


def dedup_key(f: Forecast) -> str:
    return f"{f.iso3}:{f.commodity}:{f.origin_month.isoformat()}:h{f.horizon}"


def alert_message(f: Forecast, country: str, rule: AlertRule) -> str:
    commodity = COMMODITY_WORDS.get(f.commodity, f.commodity.capitalize())
    month = "month" if f.horizon == 1 else "months"
    return (
        f"{commodity} in {country}: {f.spike_prob:.0%} chance of a price spike within "
        f"{f.horizon} {month} (your threshold {rule.threshold:.0%}). Projected ALPS band: "
        f"{f.alps_band}."
    )


def matching_forecasts(rule: AlertRule, mv: ModelVersion, current: date | None = None) -> Any:
    stmt = (
        select(Forecast, Country.name)
        .join(Country, Country.iso3 == Forecast.iso3)
        .where(
            Forecast.model_version_id == mv.id,
            Forecast.horizon == rule.horizon,
            Forecast.spike_prob >= rule.threshold,
        )
    )
    if current is not None:  # no alerts from series whose data is out of date
        stmt = stmt.where(Forecast.origin_month >= current)
    if rule.iso3:
        stmt = stmt.where(Forecast.iso3 == rule.iso3)
    if rule.commodity:
        stmt = stmt.where(Forecast.commodity == rule.commodity)
    return stmt


async def evaluate(session: AsyncSession, rule_ids: list[int] | None = None) -> int:
    """Check active rules (or the given ones) against the active model. Returns how many
    new alerts were created; sends email for rules that ask for it."""
    mv = await active_version(session)
    if mv is None:
        return 0
    stmt = (
        select(AlertRule, User)
        .join(User, User.id == AlertRule.user_id)
        .where(AlertRule.is_active, User.is_active)
    )
    if rule_ids is not None:
        stmt = stmt.where(AlertRule.id.in_(rule_ids))
    created = 0
    emails: list[tuple[str, str]] = []
    current = await current_from(session, mv)
    for rule, user in (await session.execute(stmt)).all():
        for f, country in await session.execute(matching_forecasts(rule, mv, current)):
            message = alert_message(f, country, rule)
            result = await session.execute(
                insert(Alert)
                .values(
                    rule_id=rule.id,
                    forecast_id=f.id,
                    user_id=rule.user_id,
                    dedup_key=dedup_key(f),
                    message=message,
                    details={
                        "iso3": f.iso3,
                        "country": country,
                        "commodity": f.commodity,
                        "horizon": f.horizon,
                        "spike_prob": f.spike_prob,
                        "threshold": rule.threshold,
                        "alps_band": f.alps_band,
                        "origin_month": f.origin_month.isoformat(),
                        "model_version": mv.version,
                        "is_demo": mv.is_demo,
                    },
                )
                .on_conflict_do_nothing(index_elements=["rule_id", "dedup_key"])
                .returning(Alert.id)
            )
            if result.scalar() is not None:
                created += 1
                if rule.email:
                    emails.append((user.email, message))
    await session.commit()
    if emails and get_settings().smtp_enabled:
        await run_in_threadpool(send_emails, emails)
    return created


def send_emails(emails: list[tuple[str, str]]) -> int:
    """Send alert emails over SMTP. Failures are logged, never raised."""
    s = get_settings()
    sent = 0
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
            if s.smtp_starttls:
                smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            for to, body in emails:
                msg = EmailMessage()
                msg["From"] = s.smtp_from
                msg["To"] = to
                msg["Subject"] = "FoodGuard AI price spike alert"
                msg.set_content(
                    body + "\n\nForecasts are probabilistic. Check the dashboard for the "
                    "explanation and data freshness before acting."
                )
                smtp.send_message(msg)
                sent += 1
    except (OSError, smtplib.SMTPException) as exc:
        logger.warning("Alert email failed: %s", exc)
    return sent


# --- Rule CRUD ---------------------------------------------------------------------------


async def _validate_targets(session: AsyncSession, iso3: str | None, commodity: str | None) -> None:
    if iso3:
        await get_country(session, iso3)
    if commodity:
        await check_commodity(session, commodity)


async def create_rule(session: AsyncSession, user: User, body: AlertRuleIn) -> AlertRule:
    iso3 = body.iso3.upper() if body.iso3 else None
    await _validate_targets(session, iso3, body.commodity)
    rule = AlertRule(user_id=user.id, **(body.model_dump() | {"iso3": iso3}))
    session.add(rule)
    await session.commit()
    return rule


async def own_rule(session: AsyncSession, user: User, rule_id: int) -> AlertRule:
    rule = await session.get(AlertRule, rule_id)
    if rule is None or rule.user_id != user.id:
        raise AppError("not_found", "Alert rule not found", 404)
    return rule


async def update_rule(
    session: AsyncSession, user: User, rule_id: int, body: AlertRuleUpdate
) -> AlertRule:
    rule = await own_rule(session, user, rule_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("iso3"):
        changes["iso3"] = changes["iso3"].upper()
    await _validate_targets(session, changes.get("iso3"), changes.get("commodity"))
    for key, value in changes.items():
        if value is None and key in ("threshold", "horizon", "is_active", "email", "name"):
            continue
        setattr(rule, key, value)
    await session.commit()
    return rule


async def delete_rule(session: AsyncSession, user: User, rule_id: int) -> None:
    rule = await own_rule(session, user, rule_id)
    await session.delete(rule)
    await session.commit()


async def list_alerts(
    session: AsyncSession, user: User, unread_only: bool, limit: int, offset: int
) -> tuple[list[Alert], int, int]:
    base = select(Alert).where(Alert.user_id == user.id)
    if unread_only:
        base = base.where(Alert.read_at.is_(None))
    total = await session.scalar(select(func.count()).select_from(base.subquery())) or 0
    unread = (
        await session.scalar(
            select(func.count(Alert.id)).where(Alert.user_id == user.id, Alert.read_at.is_(None))
        )
        or 0
    )
    rows = await session.scalars(base.order_by(Alert.id.desc()).limit(limit).offset(offset))
    return list(rows), total, unread


async def mark_read(session: AsyncSession, user: User, alert_id: int | None) -> int:
    """Mark one alert (or all, when ``alert_id`` is None) as read."""
    stmt = update(Alert).where(Alert.user_id == user.id, Alert.read_at.is_(None))
    if alert_id is not None:
        exists = await session.get(Alert, alert_id)
        if exists is None or exists.user_id != user.id:
            raise AppError("not_found", "Alert not found", 404)
        stmt = stmt.where(Alert.id == alert_id)
    result = await session.execute(stmt.values(read_at=func.now()))
    await session.commit()
    return int(getattr(result, "rowcount", 0) or 0)
