"""Shared FastAPI dependencies: database session, current user, roles and CSRF."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    CSRF_HEADER,
    csrf_matches,
    decode_token,
)
from app.db.models import User
from app.db.session import get_session

SessionDep = Annotated[AsyncSession, Depends(get_session)]

ROLE_RANK = {"viewer": 0, "analyst": 1, "admin": 2}
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
# No session exists yet when these are called; SameSite=Lax cookies and CORS cover them.
CSRF_EXEMPT = {"/api/v1/auth/login", "/api/v1/auth/register", "/api/v1/auth/guest"}


def _bearer(request: Request) -> str | None:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None


async def csrf_protect(request: Request) -> None:
    """Double-submit check on state-changing requests authenticated by cookie.

    Requests that carry a Bearer token (scripts, API clients) are not exposed to CSRF,
    because browsers never attach that header on their own.
    """
    if request.method not in UNSAFE_METHODS or request.url.path in CSRF_EXEMPT:
        return
    if _bearer(request) is not None:
        return
    if not csrf_matches(request.cookies.get(CSRF_COOKIE), request.headers.get(CSRF_HEADER)):
        raise AppError("csrf_failed", "Missing or invalid CSRF token", 403)


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


async def current_user(request: Request, session: SessionDep) -> User:
    """The signed-in, active user (access token from cookie or Bearer header)."""
    token = _bearer(request) or request.cookies.get(ACCESS_COOKIE)
    claims = decode_token(token, "access") if token else None
    if claims is None:
        raise AppError("unauthorized", "Not signed in or session expired", 401)
    user = await session.get(User, claims.user_id)
    if user is None or not user.is_active:
        raise AppError("unauthorized", "Not signed in or session expired", 401)
    request.state.user_id = user.id
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require_role(role: str) -> Callable[..., Awaitable[User]]:
    """Dependency factory: the current user, if their role is at least ``role``."""
    needed = ROLE_RANK[role]

    async def _check(user: CurrentUser) -> User:
        if ROLE_RANK.get(user.role, -1) < needed:
            raise AppError("forbidden", f"This action needs the {role} role", 403)
        return user

    return _check


Viewer = Annotated[User, Depends(require_role("viewer"))]
Analyst = Annotated[User, Depends(require_role("analyst"))]
Admin = Annotated[User, Depends(require_role("admin"))]
