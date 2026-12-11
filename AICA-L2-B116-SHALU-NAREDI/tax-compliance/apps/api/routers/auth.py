import logging
import secrets
from hmac import compare_digest
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from tax_core.audit import log_audit
from tax_core.auth import create_access_token, get_current_user, verify_password
from tax_core.config import get_settings
from tax_core.db import get_db
from tax_core.models import AuditAction, User

from apps.api.oidc import (
    OIDCError,
    create_pkce_pair,
    exchange_code_for_claims,
    get_authorization_url,
)
from apps.api.schemas import TokenResponse, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)
settings = get_settings()


def _oidc_cookie_path() -> str:
    return f"{settings.api_prefix.rstrip('/')}/auth/oidc"


def _login_redirect(error: str) -> RedirectResponse:
    return RedirectResponse(
        f"{settings.oidc_frontend_url.rstrip('/')}/login?error={error}",
        status_code=303,
    )


def _clear_oidc_cookies(response: RedirectResponse) -> None:
    for name in ("oidc_state", "oidc_nonce", "oidc_code_verifier"):
        response.delete_cookie(
            name,
            path=_oidc_cookie_path(),
            secure=settings.app_env == "production",
            samesite="lax",
        )


@router.post("/token", response_model=TokenResponse)
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenResponse:
    result = await db.execute(select(User).where(User.email == form.username))
    user = result.scalar_one_or_none()
    if not user or not verify_password(form.password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Incorrect email or password")
    await log_audit(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action=AuditAction.login,
        entity_type="user",
        entity_id=str(user.id),
    )
    token = create_access_token(user.email, str(user.org_id), user.role.value)
    return TokenResponse(access_token=token)


@router.get("/methods")
async def auth_methods() -> dict[str, bool]:
    return {"sso_enabled": settings.oidc_enabled}


@router.get("/oidc/start", include_in_schema=False)
async def oidc_start() -> RedirectResponse:
    if not settings.oidc_enabled:
        return _login_redirect("sso_unavailable")

    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    code_verifier, code_challenge = create_pkce_pair()
    try:
        authorization_url = await get_authorization_url(
            settings,
            state,
            nonce,
            code_challenge,
        )
    except OIDCError as exc:
        logger.warning("OIDC authorization could not start: %s", exc)
        return _login_redirect("sso_unavailable")

    response = RedirectResponse(authorization_url, status_code=302)
    for name, value in (
        ("oidc_state", state),
        ("oidc_nonce", nonce),
        ("oidc_code_verifier", code_verifier),
    ):
        response.set_cookie(
            name,
            value,
            max_age=300,
            httponly=True,
            secure=settings.app_env == "production",
            samesite="lax",
            path=_oidc_cookie_path(),
        )
    return response


@router.get("/oidc/callback", include_in_schema=False)
async def oidc_callback(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    state_cookie = request.cookies.get("oidc_state")
    nonce = request.cookies.get("oidc_nonce")
    code_verifier = request.cookies.get("oidc_code_verifier")
    if (
        not state
        or not state_cookie
        or not compare_digest(state, state_cookie)
        or not nonce
        or not code_verifier
    ):
        response = _login_redirect("sso_failed")
        _clear_oidc_cookies(response)
        return response
    if error or not code:
        response = _login_redirect("sso_failed")
        _clear_oidc_cookies(response)
        return response

    try:
        claims = await exchange_code_for_claims(code, code_verifier, nonce, settings)
    except OIDCError as exc:
        logger.warning("OIDC callback validation failed: %s", exc)
        response = _login_redirect("sso_failed")
        _clear_oidc_cookies(response)
        return response

    email = claims["email"].strip().casefold()
    result = await db.execute(select(User).where(func.lower(User.email) == email))
    matching_users = result.scalars().all()
    if len(matching_users) != 1 or not matching_users[0].is_active:
        response = _login_redirect("sso_failed")
        _clear_oidc_cookies(response)
        return response
    user = matching_users[0]

    await log_audit(
        db,
        org_id=user.org_id,
        user_id=user.id,
        action=AuditAction.login,
        entity_type="user",
        entity_id=str(user.id),
    )
    token = create_access_token(user.email, str(user.org_id), user.role.value)
    callback_url = f"{settings.oidc_frontend_url.rstrip('/')}/auth/callback"
    response = RedirectResponse(
        f"{callback_url}#access_token={quote(token, safe='')}",
        status_code=303,
    )
    _clear_oidc_cookies(response)
    return response


@router.get("/me", response_model=UserOut)
async def me(user: Annotated[User, Depends(get_current_user)]) -> User:
    return user