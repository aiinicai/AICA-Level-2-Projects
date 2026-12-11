"""Session, sign-in, password change and first-run setup."""
from __future__ import annotations

import re
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from ..config import BRANDING_DIR, LOCKOUT_ATTEMPTS, LOCKOUT_MINUTES
from ..db import get_db
from ..models import Branch, User
from ..reference_data import seed_reference
from ..security import (
    csrf_token, current_user, hash_password, is_manager, password_problems, verify_password,
)
from ..settings_store import get_setting, org_profile, set_setting
from .serialize import user_full

router = APIRouter(prefix="/api")


def setup_required(db: Session) -> bool:
    return db.scalar(select(User.id).limit(1)) is None


def logo_path():
    for p in BRANDING_DIR.glob("logo.*"):
        return p
    return None


@router.get("/session")
def session(request: Request, db: Session = Depends(get_db)):
    user = None
    uid = request.session.get("uid")
    if uid:
        u = db.get(User, uid)
        if u and u.is_active:
            user = {**user_full(u), "is_manager": is_manager(db, u)}
    org = org_profile(db)
    org["has_logo"] = logo_path() is not None
    return {"user": user, "csrf": csrf_token(request), "org": org, "setup_required": setup_required(db)}


@router.get("/branding/logo")
def org_logo():
    p = logo_path()
    if p is None:
        raise HTTPException(404, "No logo uploaded.")
    return FileResponse(p)


class LoginIn(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    generic = "Invalid username or password."
    user = db.scalar(select(User).where(func.lower(User.username) == body.username.strip().lower()))
    now = datetime.now()
    if user is None or not user.is_active:
        audit.log(db, "login_failed", detail=f"username={body.username[:60]}", request=request)
        db.commit()
        raise HTTPException(400, generic)
    if user.locked_until and user.locked_until > now:
        audit.log(db, "login_locked", user_id=user.id, request=request)
        db.commit()
        raise HTTPException(400, f"Account locked after repeated failures. Try again after "
                                 f"{user.locked_until:%H:%M} or ask your administrator to unlock it.")
    if not verify_password(user.password_hash, body.password):
        user.failed_logins += 1
        remaining = LOCKOUT_ATTEMPTS - user.failed_logins
        if user.failed_logins >= LOCKOUT_ATTEMPTS:
            user.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
            user.failed_logins = 0
            audit.log(db, "account_locked", user_id=user.id, request=request)
        audit.log(db, "login_failed", user_id=user.id, request=request)
        db.commit()
        if 0 < remaining <= 2:
            raise HTTPException(400, f"{generic} {remaining} attempt(s) left before the account is locked.")
        raise HTTPException(400, generic)
    user.failed_logins = 0
    user.locked_until = None
    user.last_login = now
    audit.log(db, "login", user_id=user.id, request=request)
    db.commit()
    request.session.clear()
    request.session["uid"] = user.id
    return {"ok": True, "csrf": csrf_token(request), "must_change_password": user.must_change_password}


@router.post("/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    uid = request.session.get("uid")
    if uid:
        audit.log(db, "logout", user_id=uid, request=request)
        db.commit()
    request.session.clear()
    return {"ok": True, "csrf": csrf_token(request)}


class PasswordIn(BaseModel):
    current: str
    new: str


@router.post("/change-password")
def change_password(body: PasswordIn, request: Request, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    errors = []
    if not verify_password(user.password_hash, body.current):
        errors.append("Current password is incorrect.")
    if body.new == body.current:
        errors.append("New password must differ from the current password.")
    errors += password_problems(body.new)
    if errors:
        raise HTTPException(422, {"problems": errors})
    user.password_hash = hash_password(body.new)
    user.must_change_password = False
    audit.log(db, "password_changed", user_id=user.id, request=request)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ first-run setup

class SetupIn(BaseModel):
    org_name: str
    base_currency: str = "INR"
    currencies: str = "INR,USD"
    locale: str = "en-IN"
    branches: list[str] = ["Head Office"]
    admin_full_name: str
    admin_username: str
    admin_email: str = ""
    admin_password: str
    load_sample_policy: bool = False


@router.post("/setup")
def setup(body: SetupIn, request: Request, db: Session = Depends(get_db)):
    if not setup_required(db):
        raise HTTPException(409, "This installation is already set up.")
    problems = password_problems(body.admin_password)
    if not body.org_name.strip():
        problems.append("Organization name is required.")
    if not re.fullmatch(r"[a-z0-9._-]{3,60}", body.admin_username.strip().lower()):
        problems.append("Username must be 3 to 60 characters: letters, digits, dot, dash or underscore.")
    if not re.fullmatch(r"[A-Za-z]{3}", body.base_currency.strip()):
        problems.append("Base currency must be a 3-letter code such as INR, USD or EUR.")
    branches = [b.strip() for b in body.branches if b.strip()] or ["Head Office"]
    if problems:
        raise HTTPException(422, {"problems": problems})
    set_setting(db, "org.name", body.org_name.strip())
    set_setting(db, "org.base_currency", body.base_currency.strip().upper())
    currencies = {c.strip().upper() for c in body.currencies.split(",") if c.strip()} | {body.base_currency.upper()}
    set_setting(db, "org.currencies", ",".join(sorted(currencies)))
    set_setting(db, "org.locale", body.locale)
    if body.load_sample_policy:
        seed_reference(db)  # sample branches, expense types and rules (India draft policy)
    else:
        seed_reference(db, types_only=True)
    existing = {b.name for b in db.scalars(select(Branch))}
    for i, name in enumerate(branches):
        if name not in existing:
            db.add(Branch(name=name, tally_company=f"{body.org_name.strip()} ({name})", voucher_type="Journal",
                          inter_branch_ledger=f"{name} Branch",
                          is_payment_branch=(i == 0 and not db.scalar(select(Branch.id).where(
                              Branch.is_payment_branch.is_(True))))))
    db.flush()
    first_branch = db.scalar(select(Branch).where(Branch.name == branches[0]))
    admin = User(username=body.admin_username.strip().lower(), full_name=body.admin_full_name.strip(),
                 email=body.admin_email.strip(), roles="employee,admin",
                 password_hash=hash_password(body.admin_password), must_change_password=False,
                 branch_id=first_branch.id if first_branch else None)
    db.add(admin)
    set_setting(db, "setup.complete", "1")
    db.flush()
    audit.log(db, "setup_completed", user_id=admin.id, request=request,
              detail=f"Organization '{body.org_name.strip()}', admin {admin.username}")
    db.commit()
    request.session.clear()
    request.session["uid"] = admin.id
    return {"ok": True, "csrf": csrf_token(request)}
