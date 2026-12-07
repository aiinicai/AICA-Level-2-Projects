"""
One-time: pull Menu + Settings from Google Apps Script into Supabase.
Also seed Owner / Admin / Miraki users.

Usage (from backend/):
  .venv\\Scripts\\python.exe scripts\\import_sheet_menu_settings_to_supabase.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    from app.core.config import get_settings
    from app.core.security import hash_password
    from app.core.sheets_status import gas_webapp_ok
    from app.services import local_store
    from app.services.sheets_mirror import _post_gas
    from app.services.supabase_bridge import (
        install_supabase_backend,
        invalidate_cache,
        save_menu_supabase,
        save_settings_supabase,
    )
    from app.sheets.constants import SHEETS

    get_settings.cache_clear()
    s = get_settings()
    if not s.use_supabase():
        print("Supabase is not configured. Set SUPABASE_URL + SUPABASE_SECRET_KEY in .env")
        return 1
    if not gas_webapp_ok():
        print("GAS_WEBAPP_URL + GAS_SYNC_SECRET required for one-time Sheet import")
        return 1

    print("Pulling Menu + Settings from Google Sheet…")
    data = _post_gas({"action": "pull", "secret": s.gas_sync_secret})
    tabs = data.get("tabs") or {}

    # Install Supabase persistence behind local_store
    invalidate_cache()
    install_supabase_backend()

    # --- Settings ---
    settings_pack = tabs.get("Settings") or {}
    settings_rows = settings_pack.get("rows") or []
    settings: dict[str, str] = {}
    for row in settings_rows:
        if not row or len(row) < 2:
            continue
        key = str(row[0] or "").strip()
        val = "" if row[1] is None else str(row[1]).strip()
        if key and not key.startswith("_Sync"):
            settings[key] = val
    # Never import Sheet sync secrets into Supabase app settings as required runtime
    for drop in ("GAS WebApp URL", "SYNC_SECRET", "Drive Folder ID"):
        settings.pop(drop, None)
    if settings:
        save_settings_supabase(settings)
        print(f"Settings imported: {len(settings)} keys")
    else:
        print("No Settings rows found in Sheet pull")

    # --- Menu ---
    menu_pack = tabs.get("Menu") or {}
    headers = menu_pack.get("headers") or SHEETS["Menu"]
    remote = []
    for row in menu_pack.get("rows") or []:
        if not row:
            continue
        d: dict[str, str] = {}
        for i, h in enumerate(headers):
            key = h.strip()
            val = row[i] if i < len(row) else ""
            d[key] = "" if val is None else str(val).strip()
        if (d.get("Item Code") or "").strip() or (d.get("Item Name") or "").strip():
            remote.append(d)
    if remote:
        save_menu_supabase(remote)
        print(f"Menu imported: {len(remote)} items")
    else:
        print("No Menu rows found in Sheet pull")

    # --- Users ---
    users = [
        ("Owner", "admin", "Owner@123"),
        ("Admin", "admin", "Admin@123"),
        ("Miraki", "kot", "Miraki@123"),
    ]
    db = local_store._db()  # noqa: SLF001 — one-time migration
    db["users"] = [
        {
            "Username": username,
            "Password": password,
            "Password Hash": hash_password(password),
            "Role": role,
            "Active": "Yes",
        }
        for username, role, password in users
    ]
    local_store._save_db(db)  # noqa: SLF001
    print("Users set: Owner, Admin, Miraki")
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
