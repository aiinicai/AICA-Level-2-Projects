import time
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.core.security import (
    CurrentUser,
    create_access_token,
    get_current_user,
    normalize_role,
    verify_password,
)
from app.schemas.common import LoginRequest, TokenResponse, UserOut
from app.sheets.repository import get_repo

router = APIRouter(prefix="/auth", tags=["auth"])

_login_hits: dict[str, list[float]] = defaultdict(list)
_RATE_LIMIT = 10  # per minute


def _check_rate(ip: str) -> None:
    now = time.time()
    window = _login_hits[ip]
    _login_hits[ip] = [t for t in window if now - t < 60]
    if len(_login_hits[ip]) >= _RATE_LIMIT:
        raise HTTPException(status_code=429, detail="Too many login attempts. Try again shortly.")
    _login_hits[ip].append(now)


def _password_ok(row: dict, plain: str) -> bool:
    """Accept Sheet plain Password or bcrypt Password Hash."""
    stored_plain = (row.get("Password") or "").strip()
    if stored_plain and plain == stored_plain:
        return True
    hashed = (row.get("Password Hash") or "").strip()
    if hashed:
        try:
            return verify_password(plain, hashed)
        except Exception:
            return False
    return False


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request):
    ip = request.client.host if request.client else "unknown"
    _check_rate(ip)
    from app.core.config import get_settings
    from app.services import local_store

    settings = get_settings()

    # Google Sheet users only when Sheets is primary — never when Supabase is web DB
    user = None
    try:
        from app.core.sheets_status import sheets_configured

        if not settings.use_supabase() and sheets_configured():
            try:
                from app.services.sheets_mirror import refresh_users_from_sheet

                refresh_users_from_sheet()
            except Exception:
                pass
            user = get_repo().get_user(body.username)
    except Exception:
        user = None

    if user is None:
        user = local_store.get_user(body.username)

    if user and (user.get("Active") or "Yes").lower() in ("yes", "y", "1", "true"):
        if _password_ok(user, body.password):
            role = normalize_role(user.get("Role") or "kot") or "kot"
            uname = user.get("Username") or body.username
            token = create_access_token({"sub": uname, "role": role})
            return TokenResponse(access_token=token, role=role, username=uname)

    if (
        body.username.lower() == settings.admin_username.lower()
        and body.password == settings.admin_password
    ):
        token = create_access_token({"sub": settings.admin_username, "role": "admin"})
        return TokenResponse(
            access_token=token, role="admin", username=settings.admin_username
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid credentials",
    )


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser = Depends(get_current_user)):
    return UserOut(username=user.username, role=user.role, active=True)
