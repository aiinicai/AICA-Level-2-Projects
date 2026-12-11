"""Password hashing, sessions, CSRF and role checks."""
from __future__ import annotations

import secrets

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import MIN_PASSWORD_LENGTH
from .db import get_db
from .models import User

_ph = PasswordHasher()


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(hashed: str, password: str) -> bool:
    try:
        return _ph.verify(hashed, password)
    except (Argon2Error, ValueError):
        return False


def password_problems(password: str) -> list[str]:
    problems = []
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if password.isalpha() or password.isdigit():
        problems.append("Password must contain both letters and digits or symbols.")
    return problems


def generate_temp_password() -> str:
    return secrets.token_urlsafe(9) + "7a"


# ---------------------------------------------------------------- exceptions

class LoginRequired(Exception):
    pass


class PasswordChangeRequired(Exception):
    pass


# ---------------------------------------------------------------- CSRF

def csrf_token(request: Request) -> str:
    token = request.session.get("csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf"] = token
    return token


async def csrf_protect(request: Request) -> None:
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        token = request.headers.get("x-csrf-token")
        expected = request.session.get("csrf", "")
        if not token or not expected or not secrets.compare_digest(str(token), expected):
            raise HTTPException(status_code=403, detail="Invalid or missing security token. Reload the page and try again.")


# ---------------------------------------------------------------- current user

def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    uid = request.session.get("uid")
    if not uid:
        raise LoginRequired()
    user = db.get(User, uid)
    if user is None or not user.is_active:
        request.session.clear()
        raise LoginRequired()
    if user.must_change_password and request.url.path not in ("/api/change-password", "/api/logout",
                                                               "/api/session"):
        raise PasswordChangeRequired()
    request.state.user = user
    request.state.is_manager = is_manager(db, user)
    return user


def require_roles(*roles: str):
    def _dep(user: User = Depends(current_user)) -> User:
        if not any(user.has_role(r) for r in roles):
            raise HTTPException(status_code=403, detail="You do not have access to this page.")
        return user
    return _dep


def is_manager(db: Session, user: User) -> bool:
    return db.scalar(
        select(User.id).where(User.manager_id == user.id, User.id != user.id, User.is_active).limit(1)
    ) is not None
