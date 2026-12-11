"""Admin: organization, users, branches, expense types, policy rules, history, AI, outbox, audit, retention."""
from __future__ import annotations

import csv
import io
import json
import re
from datetime import date, datetime, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit, config, notifications
from ..ai import reader, risk, type_model
from ..config import BRANDING_DIR
from ..db import get_db
from ..models import (
    EXPORTED, ROLES, Attachment, AuditLog, Branch, ExpenseType, HistoricalClaim, LineItem, ModelRun,
    OutboxEmail, PolicyRule, Report, User,
)
from ..policy import OPERATORS, RULE_TYPES, to_decimal
from ..security import generate_temp_password, hash_password, password_problems, require_roles
from ..settings_store import DEFAULTS, get_setting, set_setting
from ..storage import attachment_path
from . import serialize as S
from .reports import problems

router = APIRouter(prefix="/api/admin")
admin_only = require_roles("admin")
FIELD_TYPES = ["number", "select", "yesno", "text", "date"]
HEX = re.compile(r"#[0-9a-fA-F]{6}")


# ------------------------------------------------------------------ organization settings

@router.get("/settings")
def settings_get(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    groups: dict[str, list] = {}
    for key, (_, label, group) in DEFAULTS.items():
        if group == "system":
            continue
        groups.setdefault(group, []).append({"key": key, "label": label, "value": get_setting(db, key)})
    return {"groups": groups, "graph_configured": config.graph_configured(), "graph_sender": config.GRAPH_SENDER,
            "base_url": config.BASE_URL}


class SettingsIn(BaseModel):
    values: dict[str, str]


@router.put("/settings")
def settings_save(body: SettingsIn, request: Request, user: User = Depends(admin_only),
                  db: Session = Depends(get_db)):
    errs, changes = [], {}
    for key, raw in body.values.items():
        if key not in DEFAULTS or DEFAULTS[key][2] == "system":
            continue
        val = str(raw).strip()
        if key.startswith("theme.") and not HEX.fullmatch(val):
            errs.append(f"{DEFAULTS[key][1]} must be a colour like #1A2B3C.")
        if key == "org.base_currency" and not re.fullmatch(r"[A-Za-z]{3}", val):
            errs.append("Base currency must be a 3-letter code.")
        if key == "org.name" and not val:
            errs.append("Organization name is required.")
        if key == "ai.autofill_confidence":
            try:
                assert 0 <= float(val) <= 1
            except (ValueError, AssertionError):
                errs.append("Autofill confidence must be between 0 and 1.")
        if val != get_setting(db, key):
            changes[key] = val
    if errs:
        raise problems(422, errs)
    for k, v in changes.items():
        set_setting(db, k, v.upper() if k in ("org.base_currency", "org.currencies") else v)
    if changes:
        audit.log(db, "settings_changed", user_id=user.id, request=request, detail=json.dumps(changes))
    db.commit()
    return {"ok": True, "changed": list(changes)}


@router.post("/logo")
async def logo_upload(request: Request, file: UploadFile = File(...), user: User = Depends(admin_only),
                      db: Session = Depends(get_db)):
    data = await file.read(512 * 1024 + 1)
    if len(data) > 512 * 1024:
        raise problems(422, "Logo must be 512 KB or smaller.")
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        ext = ".png"
    elif data[:3] == b"\xff\xd8\xff":
        ext = ".jpg"
    else:
        raise problems(422, "Logo must be a PNG or JPEG image.")
    for old in BRANDING_DIR.glob("logo.*"):
        old.unlink(missing_ok=True)
    (BRANDING_DIR / f"logo{ext}").write_bytes(data)
    audit.log(db, "logo_uploaded", user_id=user.id, request=request, detail=f"{len(data)} bytes")
    db.commit()
    return {"ok": True}


@router.delete("/logo")
def logo_delete(request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    for old in BRANDING_DIR.glob("logo.*"):
        old.unlink(missing_ok=True)
    audit.log(db, "logo_removed", user_id=user.id, request=request)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ users

@router.get("/users")
def users(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    rows = db.scalars(select(User).order_by(User.is_active.desc(), User.full_name)).unique().all()
    return {"users": [S.user_full(u) for u in rows], "roles": ROLES,
            "branches": [{"id": b.id, "name": b.name} for b in db.scalars(select(Branch).order_by(Branch.name))],
            "default_ledger": get_setting(db, "tally.payable_ledger")}


class UserIn(BaseModel):
    id: int | None = None
    username: str
    full_name: str
    email: str = ""
    roles: list[str] = ["employee"]
    branch_id: int | None = None
    manager_id: int | None = None
    manager_self: bool = False
    is_director: bool = False
    is_short_term: bool = False
    is_active: bool = True
    cost_centre: str = ""
    party_ledger: str = ""
    bill_ref_name: str = ""
    initial_password: str = ""


TRACKED = ("username", "full_name", "email", "roles", "branch_id", "manager_id", "is_director", "is_short_term",
           "is_active", "cost_centre", "party_ledger", "bill_ref_name")


@router.post("/users")
def save_user(body: UserIn, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    target = db.get(User, body.id) if body.id else None
    if body.id and target is None:
        raise HTTPException(404, "User not found.")
    is_new = target is None
    errors = []
    username = body.username.strip().lower()
    if not re.fullmatch(r"[a-z0-9._-]{3,60}", username):
        errors.append("Username must be 3 to 60 characters: letters, digits, dot, dash or underscore.")
    clash = db.scalar(select(User).where(func.lower(User.username) == username))
    if clash and (is_new or clash.id != target.id):
        errors.append("Username already exists.")
    if not body.full_name.strip():
        errors.append("Full name is required.")
    if body.email.strip() and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", body.email.strip()):
        errors.append("Email address is not valid.")
    roles = [r for r in ROLES if r in body.roles]
    if not roles:
        errors.append("Select at least one role.")
    if (body.manager_self or (target and body.manager_id == target.id)) and not body.is_director:
        errors.append("Only an employee with the Director attribute can be their own Manager.")
    if body.branch_id is None or db.get(Branch, body.branch_id) is None:
        errors.append("Branch is required.")
    if body.manager_id and not body.manager_self and db.get(User, body.manager_id) is None:
        errors.append("Manager not found.")
    if is_new and body.initial_password:
        errors += password_problems(body.initial_password)
    if errors:
        raise problems(422, errors)
    temp_pw = None
    if is_new:
        temp_pw = body.initial_password or generate_temp_password()
        target = User(username=username, full_name=body.full_name.strip(), password_hash=hash_password(temp_pw),
                      must_change_password=True)
        db.add(target)
    before = {} if is_new else {k: getattr(target, k) for k in TRACKED}
    target.username = username
    target.full_name = body.full_name.strip()
    target.email = body.email.strip()
    target.roles = ",".join(roles)
    target.branch_id = body.branch_id
    target.is_director = body.is_director
    target.is_short_term = body.is_short_term
    target.is_active = body.is_active if not is_new else True
    target.cost_centre = body.cost_centre.strip()
    target.party_ledger = body.party_ledger.strip() or get_setting(db, "tally.payable_ledger")
    target.bill_ref_name = body.bill_ref_name.strip()
    db.flush()
    target.manager_id = target.id if body.manager_self else body.manager_id
    db.flush()
    after = {k: getattr(target, k) for k in TRACKED}
    changes = {k: [before.get(k), v] for k, v in after.items() if before.get(k) != v}
    audit.log(db, "user_created" if is_new else "user_updated", user_id=user.id, request=request,
              detail=f"User {target.username}: {json.dumps(changes, default=str)}")
    db.commit()
    # A generated temporary password is returned once so the Admin can pass it on; it is never stored in clear.
    return {"ok": True, "id": target.id,
            "temporary_password": temp_pw if (temp_pw and not body.initial_password) else None}


@router.post("/users/{user_id}/reset-password")
def reset_password(user_id: int, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(404, "User not found.")
    temp = generate_temp_password()
    target.password_hash = hash_password(temp)
    target.must_change_password = True
    target.failed_logins = 0
    target.locked_until = None
    audit.log(db, "password_reset", user_id=user.id, request=request, detail=f"User {target.username}")
    db.commit()
    return {"ok": True, "temporary_password": temp}


@router.post("/users/{user_id}/unlock")
def unlock(user_id: int, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(404, "User not found.")
    target.locked_until = None
    target.failed_logins = 0
    audit.log(db, "user_unlocked", user_id=user.id, request=request, detail=f"User {target.username}")
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ branches

def _branch(b: Branch) -> dict:
    return {"id": b.id, "name": b.name, "tally_company": b.tally_company, "voucher_type": b.voucher_type,
            "inter_branch_ledger": b.inter_branch_ledger, "is_payment_branch": b.is_payment_branch,
            "active": b.active}


@router.get("/branches")
def branches(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return [_branch(b) for b in db.scalars(select(Branch).order_by(Branch.name))]


class BranchIn(BaseModel):
    id: int | None = None
    name: str
    tally_company: str = ""
    voucher_type: str = "Journal"
    inter_branch_ledger: str = ""
    is_payment_branch: bool = False
    active: bool = True


@router.post("/branches")
def save_branch(body: BranchIn, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    name = body.name.strip()
    if not name:
        raise problems(422, "Branch name is required.")
    branch = db.get(Branch, body.id) if body.id else None
    clash = db.scalar(select(Branch).where(func.lower(Branch.name) == name.lower()))
    if clash and (branch is None or clash.id != branch.id):
        raise problems(422, "A branch with this name already exists.")
    if branch is None:
        branch = Branch(name=name)
        db.add(branch)
    branch.name = name
    branch.tally_company = body.tally_company.strip()
    branch.voucher_type = body.voucher_type.strip() or "Journal"
    branch.inter_branch_ledger = body.inter_branch_ledger.strip()
    branch.active = body.active
    if body.is_payment_branch:
        for other in db.scalars(select(Branch)):
            other.is_payment_branch = False
    branch.is_payment_branch = body.is_payment_branch
    db.flush()
    audit.log(db, "branch_saved", user_id=user.id, request=request, detail=json.dumps(_branch(branch)))
    db.commit()
    return {"ok": True, "id": branch.id}


# ------------------------------------------------------------------ expense types

def _type(t: ExpenseType) -> dict:
    return {"id": t.id, "name": t.name, "ledger_name": t.ledger_name, "bill_suffix": t.bill_suffix,
            "description": t.description, "fields": t.fields, "keywords": t.keywords, "sort_order": t.sort_order,
            "active": t.active}


@router.get("/types")
def types(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return {"types": [_type(t) for t in db.scalars(select(ExpenseType).order_by(ExpenseType.sort_order,
                                                                                  ExpenseType.name))],
            "field_types": FIELD_TYPES}


class FieldIn(BaseModel):
    key: str = ""
    label: str = ""
    type: str = "text"
    required: bool = False
    options: list[str] = []


class TypeIn(BaseModel):
    id: int | None = None
    name: str
    ledger_name: str = ""
    bill_suffix: str = ""
    description: str = ""
    keywords: str = ""
    sort_order: int = 100
    active: bool = True
    fields: list[FieldIn] = []


@router.post("/types")
def save_type(body: TypeIn, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    et = db.get(ExpenseType, body.id) if body.id else None
    errors = []
    name = body.name.strip()
    if not name:
        errors.append("Name is required.")
    clash = db.scalar(select(ExpenseType).where(func.lower(ExpenseType.name) == name.lower()))
    if clash and (et is None or clash.id != et.id):
        errors.append("An expense type with this name already exists.")
    fields, seen = [], set()
    for f in body.fields:
        label = f.label.strip()
        key = re.sub(r"[^a-z0-9_]", "_", (f.key or label).strip().lower()).strip("_")
        if not key and not label:
            continue
        if key in seen:
            errors.append(f"Duplicate field key '{key}'.")
        seen.add(key)
        ftype = f.type if f.type in FIELD_TYPES else "text"
        opts = [o.strip() for o in f.options if o.strip()]
        if ftype == "select" and not opts:
            errors.append(f"Field '{label or key}' is a list and needs options.")
        field = {"key": key, "label": label or key, "type": ftype, "required": f.required}
        if ftype == "select":
            field["options"] = opts
        if ftype == "yesno":
            field["options"] = ["Yes", "No"]
        fields.append(field)
    if errors:
        raise problems(422, errors)
    is_new = et is None
    before = None if is_new else _type(et)
    if is_new:
        et = ExpenseType(name=name)
        db.add(et)
    et.name = name
    et.ledger_name = body.ledger_name.strip()
    et.bill_suffix = body.bill_suffix.strip()
    et.description = body.description.strip()
    et.keywords = ",".join(k.strip().lower() for k in body.keywords.split(",") if k.strip())
    et.sort_order = body.sort_order
    et.active = body.active if not is_new else True
    et.fields_json = json.dumps(fields)
    db.flush()
    audit.log(db, "expense_type_saved", user_id=user.id, request=request,
              detail=json.dumps({"before": before, "after": _type(et)}))
    db.commit()
    return {"ok": True, "id": et.id}


# ------------------------------------------------------------------ policy rules

def _rule(r: PolicyRule) -> dict:
    return {"id": r.id, "expense_type_id": r.expense_type_id, "expense_type": r.expense_type.name,
            "rule_type": r.rule_type, "params": r.params, "description": r.description,
            "effective_from": S.iso(r.effective_from), "effective_to": S.iso(r.effective_to), "active": r.active}


@router.get("/rules")
def rules(all: int = 0, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    stmt = select(PolicyRule).join(ExpenseType).order_by(ExpenseType.sort_order, ExpenseType.name,
                                                         PolicyRule.effective_from)
    rows = db.scalars(stmt).unique().all()
    today = date.today()
    if not all:
        rows = [r for r in rows if r.active and (r.effective_to is None or r.effective_to >= today)]
    return {"rules": [_rule(r) for r in rows], "rule_types": RULE_TYPES, "operators": OPERATORS}


class ConditionIn(BaseModel):
    field: str
    op: str = "=="
    value: str = ""


class RuleIn(BaseModel):
    id: int | None = None  # the rule being superseded
    expense_type_id: int
    rule_type: str
    effective_from: str
    description: str = ""
    limit: str = ""
    period: str = "month"
    months: str = ""
    field: str = ""
    allowed: str = ""
    value: str = ""
    conditions: list[ConditionIn] = []


@router.post("/rules")
def save_rule(body: RuleIn, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    errors: list[str] = []
    old = db.get(PolicyRule, body.id) if body.id else None
    if body.rule_type not in RULE_TYPES:
        errors.append("Select a rule type.")
    if db.get(ExpenseType, body.expense_type_id) is None:
        errors.append("Select an expense type.")
    try:
        eff_from = date.fromisoformat(body.effective_from)
    except ValueError:
        eff_from = None
        errors.append("Effective-from date is required.")
    conditions = []
    for c in body.conditions:
        if c.field.strip():
            if c.op not in OPERATORS:
                errors.append(f"Invalid operator '{c.op}'.")
            conditions.append({"field": c.field.strip(), "op": c.op,
                               "value": [x.strip() for x in c.value.split(",")] if c.op == "in" else c.value.strip()})
    params: dict = {}
    rt = body.rule_type
    if rt in ("monthly_cap", "per_claim_cap", "conditional_cap"):
        limit = to_decimal(body.limit)
        if limit is None or limit < 0:
            errors.append("A valid limit is required.")
        params["limit"] = str(limit) if limit is not None else ""
    if rt == "conditional_cap":
        params["period"] = "claim" if body.period == "claim" else "month"
        if not conditions:
            errors.append("A conditional cap needs at least one condition.")
        params["conditions"] = conditions
    if rt == "frequency":
        if not body.months.strip().isdigit():
            errors.append("Months must be a whole number (0 means one time only).")
        params["months"] = int(body.months) if body.months.strip().isdigit() else 0
    if rt == "allowed_value":
        params["field"] = body.field.strip()
        params["allowed"] = [a.strip() for a in body.allowed.split(",") if a.strip()]
        if not params["field"] or not params["allowed"]:
            errors.append("Field and allowed values are required.")
        params["conditions"] = conditions
    if rt == "required_field":
        params["field"] = body.field.strip()
        params["value"] = body.value.strip()
        if not params["field"]:
            errors.append("Field is required.")
    if old is not None and eff_from is not None and eff_from <= old.effective_from:
        errors.append(f"A change must take effect after the current version's start "
                      f"({old.effective_from:%d %b %Y}). Past claims keep the old rule.")
    if errors:
        raise problems(422, errors)
    new = PolicyRule(expense_type_id=body.expense_type_id, rule_type=rt, params_json=json.dumps(params),
                     description=body.description.strip()[:300], effective_from=eff_from, active=True,
                     created_by_id=user.id)
    db.add(new)
    if old is not None:
        old.effective_to = eff_from - timedelta(days=1)
    db.flush()
    audit.log(db, "rule_created" if old is None else "rule_superseded", user_id=user.id, request=request,
              detail=json.dumps({"new_rule": new.id, "replaces": old.id if old else None, "type": rt,
                                 "params": params, "effective_from": str(eff_from)}))
    db.commit()
    return {"ok": True, "id": new.id}


class RetireIn(BaseModel):
    effective_to: str


@router.post("/rules/{rule_id}/retire")
def retire_rule(rule_id: int, body: RetireIn, request: Request, user: User = Depends(admin_only),
                db: Session = Depends(get_db)):
    rule = db.get(PolicyRule, rule_id)
    if rule is None:
        raise HTTPException(404, "Rule not found.")
    try:
        end = date.fromisoformat(body.effective_to)
    except ValueError:
        raise problems(422, "Enter the last date the rule applies.")
    if end < rule.effective_from:
        raise problems(422, "The end date cannot be before the rule's start date.")
    rule.effective_to = end
    audit.log(db, "rule_retired", user_id=user.id, request=request, detail=f"Rule {rule.id} ends {end}")
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ historical claims

HISTORY_COLUMNS = ["employee_username", "expense_type", "expense_date", "amount", "note"]


@router.get("/history")
def history(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    rows = db.scalars(select(HistoricalClaim).order_by(HistoricalClaim.uploaded_at.desc()).limit(500)).unique().all()
    return [{"id": r.id, "employee": r.employee.full_name, "username": r.employee.username,
             "expense_type": r.expense_type.name, "expense_date": S.iso(r.expense_date),
             "amount": S.num(r.amount_base), "note": r.note, "uploaded_at": S.iso(r.uploaded_at)} for r in rows]


@router.get("/history/template.csv")
def history_template(user: User = Depends(admin_only)):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(HISTORY_COLUMNS)
    w.writerow(["jdoe", "Mobile handset", "2025-06-15", "42000", "Last handset claim before the tool"])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=historical_claims_template.csv"})


@router.post("/history")
async def history_upload(request: Request, file: UploadFile = File(...), user: User = Depends(admin_only),
                         db: Session = Depends(get_db)):
    raw = await file.read(2 * 1024 * 1024)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    rdr = csv.DictReader(io.StringIO(text))
    cols = [c.strip() for c in (rdr.fieldnames or [])]
    if cols[:4] != HISTORY_COLUMNS[:4]:
        raise problems(422, f"Columns must be: {', '.join(HISTORY_COLUMNS)}.")
    users_ = {u.username.lower(): u for u in db.scalars(select(User)).unique()}
    types_ = {t.name.lower(): t for t in db.scalars(select(ExpenseType))}
    errors, new_rows = [], []
    for n, row in enumerate(rdr, start=2):
        u = users_.get((row.get("employee_username") or "").strip().lower())
        t = types_.get((row.get("expense_type") or "").strip().lower())
        try:
            d = date.fromisoformat((row.get("expense_date") or "").strip())
        except ValueError:
            d = None
        amt = to_decimal(row.get("amount"))
        row_errs = []
        if u is None:
            row_errs.append(f"Row {n}: unknown username.")
        if t is None:
            row_errs.append(f"Row {n}: unknown expense type.")
        if d is None:
            row_errs.append(f"Row {n}: date must be YYYY-MM-DD.")
        if amt is None or amt < 0:
            row_errs.append(f"Row {n}: invalid amount.")
        errors += row_errs
        if not row_errs:
            new_rows.append(HistoricalClaim(employee_id=u.id, expense_type_id=t.id, expense_date=d, amount_base=amt,
                                            note=(row.get("note") or "")[:300], uploaded_by_id=user.id))
    if errors:
        raise problems(422, errors[:50])
    db.add_all(new_rows)
    audit.log(db, "historical_upload", user_id=user.id, request=request,
              detail=f"{len(new_rows)} row(s) from '{file.filename}'")
    db.commit()
    return {"ok": True, "count": len(new_rows)}


@router.delete("/history/{row_id}")
def history_delete(row_id: int, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    row = db.get(HistoricalClaim, row_id)
    if row is not None:
        audit.log(db, "historical_deleted", user_id=user.id, request=request,
                  detail=f"{row.employee.username} / {row.expense_type.name} / {row.expense_date} / {row.amount_base}")
        db.delete(row)
        db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ AI models

@router.get("/ai")
def ai_status(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    runs = db.scalars(select(ModelRun).order_by(ModelRun.trained_at.desc()).limit(30)).all()
    confirmed = db.scalar(select(func.count(LineItem.id)).where(LineItem.expense_type_id.is_not(None))) or 0
    predicted = list(db.execute(select(LineItem.predicted_type_id, LineItem.expense_type_id)
                                .where(LineItem.predicted_type_id.is_not(None))))
    hit = sum(1 for p, a in predicted if p == a)
    return {
        "ocr": reader.ocr_status(),
        "type_model": type_model.model_info(),
        "risk_model_trained": risk.RISK_MODEL_PATH.exists(),
        "confirmed_lines": confirmed,
        "live_accuracy": {"predicted": len(predicted), "correct": hit,
                          "rate": round(hit / len(predicted), 3) if predicted else None},
        "lines_since_training": type_model.lines_since_last_training(db),
        "min_samples": type_model.MIN_SAMPLES, "min_decided": risk.MIN_DECIDED,
        "runs": [{"kind": r.kind, "trained_at": S.iso(r.trained_at), "samples": r.samples, "accuracy": r.accuracy,
                  "status": r.status, "notes": r.notes} for r in runs],
    }


@router.post("/ai/train")
def ai_train(request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    t = type_model.train(db)
    r = risk.train_risk_model(db)
    audit.log(db, "ai_trained", user_id=user.id, request=request,
              detail=f"type model: {t.status} ({t.samples} samples); risk model: {r.status} ({r.samples} reports)")
    db.commit()
    return {"type_model": {"status": t.status, "samples": t.samples, "accuracy": t.accuracy, "notes": t.notes},
            "risk_model": {"status": r.status, "samples": r.samples, "accuracy": r.accuracy, "notes": r.notes}}


# ------------------------------------------------------------------ outbox

@router.get("/outbox")
def outbox(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    rows = db.scalars(select(OutboxEmail).order_by(OutboxEmail.id.desc()).limit(200)).all()
    return {"graph_configured": config.graph_configured(),
            "messages": [{"id": r.id, "created_at": S.iso(r.created_at), "to": r.to_addr, "subject": r.subject,
                          "status": r.status, "error": r.error, "sent_at": S.iso(r.sent_at)} for r in rows]}


@router.post("/outbox/retry")
def outbox_retry(request: Request, background: BackgroundTasks, user: User = Depends(admin_only),
                 db: Session = Depends(get_db)):
    n = 0
    for row in db.scalars(select(OutboxEmail).where(OutboxEmail.status.in_(["failed", "logged"]))):
        row.status = "pending"
        n += 1
    audit.log(db, "outbox_retry", user_id=user.id, request=request, detail=f"{n} message(s)")
    db.commit()
    background.add_task(notifications.process_outbox, 500)
    return {"ok": True, "count": n}


# ------------------------------------------------------------------ audit

@router.get("/audit")
def audit_view(action: str = "", username: str = "", report: str = "", user: User = Depends(admin_only),
               db: Session = Depends(get_db)):
    stmt = select(AuditLog).order_by(AuditLog.id.desc())
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if username:
        u = db.scalar(select(User).where(func.lower(User.username) == username.lower()))
        stmt = stmt.where(AuditLog.user_id == (u.id if u else -1))
    if report:
        digits = re.sub(r"\D", "", report)
        stmt = stmt.where(AuditLog.report_id == (int(digits) if digits else -1))
    rows = db.scalars(stmt.limit(500)).unique().all()
    return {"rows": [{"id": a.id, "at": S.iso(a.at), "user": a.user.username if a.user else None,
                      "report_id": a.report_id, "action": a.action, "detail": a.detail, "ip": a.ip} for a in rows],
            "actions": list(db.scalars(select(AuditLog.action).distinct().order_by(AuditLog.action)))}


# ------------------------------------------------------------------ retention

def _retention_candidates(db: Session):
    years = int(get_setting(db, "retention.years") or 8)
    cutoff = datetime.now() - timedelta(days=365 * years)
    stmt = (select(Attachment).join(LineItem, (LineItem.attachment_id == Attachment.id) |
                                    (LineItem.exception_attachment_id == Attachment.id))
            .join(Report, LineItem.report_id == Report.id)
            .where(Report.status == EXPORTED, Report.exported_at < cutoff, Attachment.purged.is_(False)))
    return years, cutoff, db.scalars(stmt).unique().all()


@router.get("/retention")
def retention(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    years, cutoff, rows = _retention_candidates(db)
    return {"years": years, "cutoff": S.iso(cutoff), "files": [S.attachment(a) for a in rows]}


class PurgeIn(BaseModel):
    confirm: str


@router.post("/retention/purge")
def retention_purge(body: PurgeIn, request: Request, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    if body.confirm != "PURGE":
        raise problems(422, "Type PURGE to confirm.")
    years, _, rows = _retention_candidates(db)
    n = 0
    for att in rows:
        try:
            attachment_path(att).unlink(missing_ok=True)
        except OSError:
            continue
        att.purged = True
        n += 1
    audit.log(db, "retention_purge", user_id=user.id, request=request,
              detail=f"{n} attachment file(s) older than {years} years purged")
    db.commit()
    return {"ok": True, "count": n}
