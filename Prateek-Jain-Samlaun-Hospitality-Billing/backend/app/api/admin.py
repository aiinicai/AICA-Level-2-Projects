from fastapi import APIRouter, Depends, HTTPException

from app.core.cache import cache
from app.core.security import CurrentUser, hash_password, require_admin
from app.core.sheets_status import sheets_configured
from app.schemas.common import Message, UserCreate
from app.services import local_store
from app.sheets.bootstrap import bootstrap_sheets
from app.sheets.repository import get_repo

router = APIRouter(prefix="/admin", tags=["admin"])

ALLOWED_ROLES = ("admin", "cashier", "staff", "kot", "waiter")


@router.post("/refresh-cache", response_model=Message)
def refresh_cache(user: CurrentUser = Depends(require_admin)):
    cache.invalidate()
    from app.core.config import get_settings as _gs

    if _gs().use_supabase():
        from app.services.supabase_bridge import invalidate_cache

        invalidate_cache()
    elif sheets_configured():
        repo = get_repo()
        repo.get_settings(force=True)
        repo.get_menu(active_only=False, force=True)
        repo.get_references(active_only=False, force=True)
    return Message(message="Cache refreshed")


@router.post("/clear-operational-data")
def clear_operational_data(user: CurrentUser = Depends(require_admin)):
    """Delete invoices, KOTs, guests, receipts — keep menu + settings in Supabase."""
    from app.core.config import get_settings as _gs

    if not _gs().use_supabase():
        raise HTTPException(400, "Supabase is not the active store")
    from app.services.supabase_bridge import clear_operational_data as _clear

    counts = _clear()
    cache.invalidate()
    return {"ok": True, "cleared": counts, "kept": ["menu_items", "settings", "Admin user"]}


@router.post("/send-report-now")
def send_report_now(user: CurrentUser = Depends(require_admin)):
    """Force-send the period Excel report to settings Email / Report Email."""
    from app.services.mail_reports import run_scheduled_report_once

    try:
        result = run_scheduled_report_once(force=True)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    if not result.get("sent"):
        raise HTTPException(400, result.get("reason") or "Report not sent")
    return result


@router.post("/bootstrap")
def run_bootstrap(user: CurrentUser = Depends(require_admin)):
    return bootstrap_sheets()


@router.get("/users")
def list_users(user: CurrentUser = Depends(require_admin)):
    if sheets_configured():
        rows = get_repo().get_users()
        return [
            {
                "username": r.get("Username"),
                "role": r.get("Role"),
                "active": (r.get("Active") or "Yes").lower() in ("yes", "y", "1", "true"),
            }
            for r in rows
        ]
    return [
        {
            "username": r.get("Username"),
            "role": r.get("Role"),
            "active": (r.get("Active") or "Yes").lower() in ("yes", "y", "1", "true"),
        }
        for r in local_store.list_users()
    ]


@router.post("/users")
def upsert_user(body: UserCreate, user: CurrentUser = Depends(require_admin)):
    role = (body.role or "kot").strip().lower()
    if role not in ALLOWED_ROLES:
        raise HTTPException(400, f"Role must be one of: {', '.join(ALLOWED_ROLES)}")
    active = "Yes" if body.active else "No"
    pwd = hash_password(body.password) if body.password else ""
    if sheets_configured():
        if not body.password:
            raise HTTPException(400, "Password required")
        get_repo().upsert_user(body.username, pwd, role, active)
    else:
        existing = local_store.get_user(body.username)
        if not existing and not body.password:
            raise HTTPException(400, "Password required for new user")
        local_store.upsert_user(
            body.username,
            pwd or (existing or {}).get("Password Hash", ""),
            role,
            active,
            password=body.password or (existing or {}).get("Password", ""),
        )
    try:
        from app.services.sheets_mirror import maybe_mirror_async

        maybe_mirror_async()
    except Exception:
        pass
    return {"username": body.username, "role": role, "active": body.active}
