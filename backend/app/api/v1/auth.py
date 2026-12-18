"""Sign-up, sign-in, token refresh and sign-out, with httpOnly cookies."""

from typing import Any

from fastapi import APIRouter, Request, Response

from app.api.deps import CurrentUser, SessionDep, client_ip
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.ratelimit import auth_limit, limiter
from app.core.security import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    REFRESH_COOKIE,
    REFRESH_COOKIE_PATH,
    new_csrf_token,
)
from app.schemas.auth import LoginRequest, RegisterRequest, SessionOut, UserOut
from app.services import auth as auth_service
from app.services.auth import IssuedTokens

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_session_cookies(response: Response, tokens: IssuedTokens) -> str:
    """Set access, refresh and CSRF cookies; returns the CSRF token."""
    s = get_settings()
    common = {"secure": s.secure_cookies, "samesite": "lax", "domain": s.cookie_domain}
    csrf = new_csrf_token()
    refresh_age = s.refresh_token_days * 86400
    response.set_cookie(
        ACCESS_COOKIE,
        tokens.access,
        max_age=s.access_token_minutes * 60,
        httponly=True,
        path="/",
        **common,  # type: ignore[arg-type]
    )
    response.set_cookie(
        REFRESH_COOKIE,
        tokens.refresh,
        max_age=refresh_age,
        httponly=True,
        path=REFRESH_COOKIE_PATH,
        **common,  # type: ignore[arg-type]
    )
    # Readable by the frontend so it can echo it in X-CSRF-Token.
    response.set_cookie(
        CSRF_COOKIE,
        csrf,
        max_age=refresh_age,
        httponly=False,
        path="/",
        **common,  # type: ignore[arg-type]
    )
    return csrf


def _user_out(user: Any) -> UserOut:
    out = UserOut.model_validate(user)
    out.is_guest = auth_service.is_guest(user)
    return out


def _clear_session_cookies(response: Response) -> None:
    s = get_settings()
    for name, path in (
        (ACCESS_COOKIE, "/"),
        (REFRESH_COOKIE, REFRESH_COOKIE_PATH),
        (CSRF_COOKIE, "/"),
    ):
        response.delete_cookie(
            name, path=path, domain=s.cookie_domain, secure=s.secure_cookies, samesite="lax"
        )


@router.post("/register", response_model=SessionOut, status_code=201)
@limiter.limit(auth_limit)
async def register(
    request: Request, response: Response, body: RegisterRequest, session: SessionDep
) -> SessionOut:
    """Create a viewer account and sign in."""
    if not get_settings().allow_registration:
        raise AppError("registration_closed", "Self-service registration is disabled", 403)
    user = await auth_service.register(session, body.email, body.password, body.full_name)
    tokens = await auth_service.issue_tokens(session, user)
    csrf = _set_session_cookies(response, tokens)
    return SessionOut(user=_user_out(user), csrf_token=csrf)


@router.post("/login", response_model=SessionOut)
@limiter.limit(auth_limit)
async def login(
    request: Request, response: Response, body: LoginRequest, session: SessionDep
) -> SessionOut:
    """Check credentials and set session cookies."""
    user = await auth_service.authenticate(session, body.email, body.password)
    tokens = await auth_service.issue_tokens(session, user)
    csrf = _set_session_cookies(response, tokens)
    return SessionOut(user=_user_out(user), csrf_token=csrf)


@router.post("/guest", response_model=SessionOut)
@limiter.limit(auth_limit)
async def guest(request: Request, response: Response, session: SessionDep) -> SessionOut:
    """Sign in as the shared, read-only guest (no account needed)."""
    if not get_settings().allow_guest:
        raise AppError("guest_closed", "Guest access is disabled", 403)
    user = await auth_service.guest_user(session)
    tokens = await auth_service.issue_tokens(session, user)
    csrf = _set_session_cookies(response, tokens)
    return SessionOut(user=_user_out(user), csrf_token=csrf)


@router.post("/refresh", response_model=SessionOut)
@limiter.limit(auth_limit)
async def refresh(request: Request, response: Response, session: SessionDep) -> SessionOut:
    """Rotate the refresh token and issue a new access token."""
    try:
        user, tokens = await auth_service.rotate(
            session, request.cookies.get(REFRESH_COOKIE), client_ip(request)
        )
    except AppError:
        _clear_session_cookies(response)
        raise
    csrf = _set_session_cookies(response, tokens)
    return SessionOut(user=_user_out(user), csrf_token=csrf)


@router.post("/logout", status_code=204)
async def logout(request: Request, session: SessionDep) -> Response:
    """Revoke the refresh token and clear the cookies."""
    await auth_service.revoke(session, request.cookies.get(REFRESH_COOKIE))
    response = Response(status_code=204)
    _clear_session_cookies(response)
    return response


@router.get("/me", response_model=SessionOut)
async def me(request: Request, response: Response, user: CurrentUser) -> SessionOut:
    """The signed-in user, plus the CSRF token for this session."""
    csrf = request.cookies.get(CSRF_COOKIE)
    if not csrf:
        s = get_settings()
        csrf = new_csrf_token()
        response.set_cookie(
            CSRF_COOKIE,
            csrf,
            max_age=s.refresh_token_days * 86400,
            httponly=False,
            path="/",
            secure=s.secure_cookies,
            samesite="lax",
            domain=s.cookie_domain,
        )
    return SessionOut(user=_user_out(user), csrf_token=csrf)
