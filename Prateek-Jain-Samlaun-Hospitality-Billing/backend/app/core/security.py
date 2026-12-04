from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import bcrypt
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from app.core.config import get_settings

bearer = HTTPBearer(auto_error=False)


def _bcrypt_secret_bytes(password: str) -> bytes:
    """bcrypt only uses the first 72 bytes."""
    raw = (password or "").encode("utf-8")
    return raw if len(raw) <= 72 else raw[:72]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_bcrypt_secret_bytes(password), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(_bcrypt_secret_bytes(plain), (hashed or "").encode("utf-8"))
    except Exception:
        return False


def create_access_token(data: dict[str, Any], expires_minutes: Optional[int] = None) -> str:
    settings = get_settings()
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=expires_minutes or settings.jwt_expire_minutes
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def create_public_bill_token(invoice_no: str) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(days=max(1, settings.public_bill_expire_days))
    return jwt.encode(
        {"purpose": "public_bill", "inv": invoice_no, "exp": expire},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def verify_public_bill_token(token: str, invoice_no: str) -> bool:
    try:
        payload = decode_token(token)
        if payload.get("purpose") != "public_bill":
            return False
        return (payload.get("inv") or "") == invoice_no
    except JWTError:
        return False


def normalize_role(raw: str) -> str:
    """Map Sheet / free-text roles onto the permission set."""
    r = (raw or "").strip().lower()
    if not r:
        return ""
    if r in ("admin", "owner", "ca", "chartered accountant", "accountant"):
        return "admin"
    if r in ("cashier", "billing"):
        return "cashier"
    if r in ("staff", "counter"):
        return "staff"
    if r in ("kot", "kitchen", "miraki"):
        return "kot"
    if r == "waiter":
        return "waiter"
    return r


class CurrentUser:
    def __init__(self, username: str, role: str):
        self.username = username
        self.role = normalize_role(role)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def can_kot(self) -> bool:
        """Create / progress kitchen KOTs."""
        return self.role in ("admin", "kot", "waiter", "cashier", "staff")

    @property
    def can_invoice(self) -> bool:
        """Create sales invoices (from KOTs or directly)."""
        return self.role in ("admin", "cashier", "staff")

    @property
    def can_menu(self) -> bool:
        """Food Menu screen — Owner / CA only."""
        return self.role == "admin"

    @property
    def can_guests(self) -> bool:
        """Guest Details screen — Owner / CA only."""
        return self.role == "admin"

    def require_roles(self, *roles: str) -> None:
        if self.role not in roles and self.role != "admin":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")

    def require_kot(self) -> None:
        if not self.can_kot:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="KOT permission required")

    def require_invoice(self) -> None:
        if not self.can_invoice:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invoice permission required")

    def require_menu(self) -> None:
        if not self.can_menu:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Menu permission required")

    def require_guests_page(self) -> None:
        if not self.can_guests:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Guest Details permission required")


async def get_current_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
    access_token: Optional[str] = Query(None, description="JWT for print/PDF browser navigation"),
) -> CurrentUser:
    # Print pages open via window navigation (no Authorization header) — allow ?access_token=
    raw = (creds.credentials if creds and creds.credentials else None) or (access_token or "").strip() or None
    if not raw:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    try:
        payload = decode_token(raw)
        username = payload.get("sub")
        role = payload.get("role", "waiter")
        if not username:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
        return CurrentUser(username=username, role=role)
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")


def require_admin(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if not user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin only")
    return user


def require_cashier(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    user.require_roles("cashier", "staff", "admin")
    return user


def require_kot(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    user.require_kot()
    return user


def require_invoice_auth(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    user.require_invoice()
    return user


def require_menu_auth(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    user.require_menu()
    return user


def require_guests_page_auth(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    user.require_guests_page()
    return user
