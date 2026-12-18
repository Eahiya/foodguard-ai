"""Account and token logic behind the auth endpoints.

Refresh tokens rotate: each use revokes the presented token and issues a new one. If a
token that was already revoked is presented again, it has been replayed (stolen or
leaked), so every refresh token of that user is revoked and they must sign in again.
"""

from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    needs_rehash,
    verify_password,
)
from app.db.models import RefreshToken, User
from app.services import audit

logger = logging.getLogger(__name__)

# Verified against when the email is unknown, so both paths cost one argon2 check.
_DUMMY_HASH = hash_password("not-a-real-password-dummy")


@dataclass(frozen=True)
class IssuedTokens:
    access: str
    refresh: str


def _now() -> datetime:
    return datetime.now(UTC)


def invalid_credentials() -> AppError:
    return AppError("invalid_credentials", "Email or password is incorrect", 401)


def session_expired() -> AppError:
    return AppError("session_expired", "Your session has expired, please sign in again", 401)


# The shared guest account: a viewer whose password nobody knows, so it is reached only
# through POST /auth/guest. Guests read everything a viewer can but write nothing.
GUEST_EMAIL = "guest@foodguard.local"


def is_guest(user: User) -> bool:
    return user.email == GUEST_EMAIL


async def guest_user(session: AsyncSession) -> User:
    """The guest account, created on first use."""
    user = await session.scalar(select(User).where(User.email == GUEST_EMAIL))
    if user is None:
        user = User(
            email=GUEST_EMAIL,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            full_name="Guest",
            role="viewer",
            is_active=True,
        )
        session.add(user)
        try:
            await session.flush()
        except IntegrityError:  # another request created it first
            await session.rollback()
            user = await session.scalar(select(User).where(User.email == GUEST_EMAIL))
    if user is None or not user.is_active or user.role != "viewer":
        raise AppError("guest_closed", "Guest access is not available", 403)
    user.last_login_at = _now()
    return user


async def authenticate(session: AsyncSession, email: str, password: str) -> User:
    """The active user with these credentials, or ``invalid_credentials``."""
    user = await session.scalar(select(User).where(User.email == email))
    if user is not None and is_guest(user):
        verify_password(password, _DUMMY_HASH)
        raise invalid_credentials()
    if user is None:
        verify_password(password, _DUMMY_HASH)
        raise invalid_credentials()
    if not verify_password(password, user.password_hash) or not user.is_active:
        raise invalid_credentials()
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = _now()
    return user


async def register(session: AsyncSession, email: str, password: str, full_name: str) -> User:
    """Create a viewer account. Roles are raised only by an admin."""
    user = User(
        email=email,
        password_hash=hash_password(password),
        full_name=full_name.strip(),
        role="viewer",
        is_active=True,
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError("email_taken", "An account with this email already exists", 409) from exc
    return user


async def issue_tokens(session: AsyncSession, user: User) -> IssuedTokens:
    """New access and refresh tokens; the refresh ``jti`` is recorded. Commits."""
    refresh, claims = create_refresh_token(user.id, user.role)
    session.add(RefreshToken(jti=claims.jti, user_id=user.id, expires_at=claims.expires_at))
    await session.commit()
    return IssuedTokens(access=create_access_token(user.id, user.role), refresh=refresh)


async def revoke_all(session: AsyncSession, user_id: int) -> int:
    """Revoke every live refresh token of a user. Does not commit."""
    result = await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
    return int(getattr(result, "rowcount", 0) or 0)


async def rotate(
    session: AsyncSession, refresh_token: str | None, ip: str | None = None
) -> tuple[User, IssuedTokens]:
    """Exchange a refresh token for a new pair, with reuse detection."""
    claims = decode_token(refresh_token, "refresh") if refresh_token else None
    if claims is None:
        raise session_expired()
    row = await session.scalar(
        select(RefreshToken).where(RefreshToken.jti == claims.jti).with_for_update()
    )
    if row is None or row.user_id != claims.user_id:
        raise session_expired()
    if row.revoked_at is not None:
        user = await session.get(User, row.user_id)
        if user is not None and is_guest(user):
            # Every guest shares this account: one visitor replaying an old token must
            # not sign every other guest out.
            raise session_expired()
        revoked = await revoke_all(session, row.user_id)
        await audit.record(
            session,
            user_id=row.user_id,
            action="auth.refresh_reuse",
            target=f"user:{row.user_id}",
            details={"revoked_tokens": revoked},
            ip=ip,
        )
        logger.warning("Refresh token reuse detected; all sessions revoked")
        raise session_expired()
    user = await session.get(User, row.user_id)
    row.revoked_at = _now()
    if user is None or not user.is_active:
        await session.commit()
        raise session_expired()
    return user, await issue_tokens(session, user)


async def revoke(session: AsyncSession, refresh_token: str | None) -> None:
    """Revoke one refresh token (logout). Unknown or invalid tokens are ignored."""
    claims = decode_token(refresh_token, "refresh") if refresh_token else None
    if claims is None:
        return
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.jti == claims.jti, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
    await session.commit()
