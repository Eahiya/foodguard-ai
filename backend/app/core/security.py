"""Password hashing (argon2), JWT access/refresh tokens and CSRF helpers."""

import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Return an argon2id hash of ``password``."""
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """True if ``password`` matches ``password_hash``; never raises on a bad hash."""
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    """True when the hash was made with older argon2 parameters."""
    return _hasher.check_needs_rehash(password_hash)


# --- Tokens -----------------------------------------------------------------------------
#
# Access token: short-lived JWT (HS256) carrying the user id and role, in the httpOnly
# cookie ``fg_access``. Refresh token: JWT with a random ``jti`` recorded in the
# ``refresh_tokens`` table, in the httpOnly cookie ``fg_refresh`` scoped to the auth path.
# CSRF: double submit. ``fg_csrf`` is a readable cookie; state-changing requests must
# echo it in the ``X-CSRF-Token`` header. A cross-site page can't read the cookie.

JWT_ALGORITHM = "HS256"
ACCESS_COOKIE = "fg_access"
REFRESH_COOKIE = "fg_refresh"
CSRF_COOKIE = "fg_csrf"
CSRF_HEADER = "X-CSRF-Token"
REFRESH_COOKIE_PATH = "/api/v1/auth"


@dataclass(frozen=True)
class TokenClaims:
    """Verified claims of a token."""

    user_id: int
    role: str
    kind: str
    jti: str
    expires_at: datetime


def _encode(user_id: int, role: str, kind: str, lifetime: timedelta, jti: str) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role,
        "typ": kind,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int((now + lifetime).timestamp()),
    }
    return jwt.encode(payload, get_settings().jwt_secret, algorithm=JWT_ALGORITHM)


def create_access_token(user_id: int, role: str) -> str:
    """A short-lived access token."""
    minutes = get_settings().access_token_minutes
    return _encode(user_id, role, "access", timedelta(minutes=minutes), secrets.token_hex(8))


def create_refresh_token(user_id: int, role: str) -> tuple[str, TokenClaims]:
    """A refresh token and its claims (the ``jti`` must be stored by the caller)."""
    lifetime = timedelta(days=get_settings().refresh_token_days)
    jti = secrets.token_hex(16)
    token = _encode(user_id, role, "refresh", lifetime, jti)
    claims = decode_token(token, "refresh")
    assert claims is not None
    return token, claims


def decode_token(token: str, kind: str) -> TokenClaims | None:
    """Verify signature, expiry and type; None if anything is wrong."""
    try:
        payload = jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "exp", "iat", "jti", "typ"]},
        )
    except jwt.PyJWTError:
        return None
    if payload.get("typ") != kind:
        return None
    try:
        return TokenClaims(
            user_id=int(payload["sub"]),
            role=str(payload.get("role", "")),
            kind=kind,
            jti=str(payload["jti"]),
            expires_at=datetime.fromtimestamp(int(payload["exp"]), UTC),
        )
    except (TypeError, ValueError):
        return None


def new_csrf_token() -> str:
    """A random token for the double-submit CSRF cookie."""
    return secrets.token_urlsafe(32)


def csrf_matches(cookie: str | None, header: str | None) -> bool:
    """Constant-time comparison of the CSRF cookie and header."""
    if not cookie or not header:
        return False
    return hmac.compare_digest(cookie.encode(), header.encode())
