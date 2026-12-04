"""Push local JSON billing data into the linked Google Spreadsheet."""
from __future__ import annotations

import logging
from typing import Any

import httpx

from app.core.sheets_status import (
    gas_sync_secret,
    gas_webapp_ok,
    gas_webapp_url,
    sheets_mirror_enabled,
    sheets_sa_ok,
    spreadsheet_id,
)
from app.services import local_store
from app.sheets.constants import SHEETS

logger = logging.getLogger(__name__)

# Suppress push-while-importing (avoids pull→push loops)
_importing_from_sheet = False
_last_pull_at: str = ""
_last_pull_counts: dict[str, int] = {}
_last_push_at: str = ""


def sheets_status() -> dict[str, Any]:
    sid = spreadsheet_id()
    gas_ok = gas_webapp_ok()
    sa_ok = sheets_sa_ok()
    creds = gas_ok or sa_ok
    sa_email = ""
    if sa_ok:
        try:
            from app.core.config import get_settings
            import json

            s = get_settings()
            if s.google_service_account_json_content.strip():
                info = json.loads(s.google_service_account_json_content)
            else:
                info = json.loads(s.resolve_sa_path().read_text(encoding="utf-8"))
            sa_email = info.get("client_email") or ""
        except Exception:
            sa_email = ""
    url = f"https://docs.google.com/spreadsheets/d/{sid}/edit" if sid else ""
    if gas_ok:
        method = "Apps Script web app"
        hint = (
            "Two-way sync: this PC pushes after saves; all PCs pull from the Sheet every few seconds. "
            "Locked Sheet still stores data (script writes are allowed)."
        )
    elif sa_ok:
        method = "Service account"
        hint = "Share the Google Sheet with the service account email as Editor."
    else:
        method = "Not configured"
        hint = (
            "Set GAS_WEBAPP_URL + GAS_SYNC_SECRET in .env (and SYNC_SECRET in Apps Script), "
            "or add service-account.json."
        )
    return {
        "spreadsheet_id": sid,
        "url": url,
        "credentials_ok": creds,
        "mirror_enabled": sheets_mirror_enabled(),
        "method": method,
        "gas_webapp_ok": gas_ok,
        "gas_webapp_url": gas_webapp_url() if gas_ok else "",
        "service_account_email": sa_email,
        "last_pull_at": _last_pull_at,
        "last_pull_counts": _last_pull_counts,
        "last_push_at": _last_push_at,
        "hint": hint,
    }


def _replace_tab(ss: Any, title: str, headers: list[str], rows: list[list[Any]]) -> int:
    try:
        ws = ss.worksheet(title)
    except Exception:
        ws = ss.add_worksheet(title=title, rows=max(2000, len(rows) + 10), cols=max(len(headers), 12))

    ws.clear()
    payload = [headers] + rows
    if payload:
        ws.update("A1", payload, value_input_option="USER_ENTERED")
    return len(rows)


# Local JSON uses "Paid/Adjusted"; Telegram/Code.gs sheet uses "Paid / Adjusted".
_FIELD_ALIASES = {
    "Paid / Adjusted": ("Paid / Adjusted", "Paid/Adjusted"),
    "Paid/Adjusted": ("Paid/Adjusted", "Paid / Adjusted"),
    "Received By": ("Received By", "Created By"),
    "By": ("By", "Created By"),
    "Sub Total (GST Items)": ("Sub Total (GST Items)", "Food Sub"),
    "Taxable Value": ("Taxable Value", "Taxable"),
}


def _row_values(obj: dict[str, Any], headers: list[str]) -> list[Any]:
    out: list[Any] = []
    for h in headers:
        if h in obj and obj.get(h) not in (None, ""):
            out.append(obj.get(h, ""))
            continue
        aliases = _FIELD_ALIASES.get(h, (h,))
        val = ""
        for key in aliases:
            if key in obj:
                val = obj.get(key, "")
                break
        out.append(val)
    return out


def _build_tabs_payload() -> dict[str, Any]:
    settings = local_store.load_settings()
    # Machine-local / secret keys must not overwrite other PCs or phones via Sheet
    _skip_settings = {
        "Station ID",
        "GAS WebApp URL",
        "SYNC_SECRET",
        "GAS_WEBAPP_URL",
        "GAS_SYNC_SECRET",
        "Thermal Printer IP",
        "Thermal Printer Port",
        "Thermal Width",
    }
    settings_rows = [
        [k, v, ""]
        for k, v in settings.items()
        if k not in _skip_settings and not str(k).startswith("_Sync")
    ]
    menu = local_store.load_menu(active_only=False)
    guests = local_store.list_guests()
    invoices = local_store.list_invoices()
    items = local_store.list_all_invoice_items()
    receipts = local_store.list_receipts()
    adjs = local_store.list_adjustments()

    def pack(name: str, rows_objs: list[dict[str, Any]] | list[list[Any]], as_dicts: bool = True):
        headers = SHEETS[name]
        if as_dicts:
            rows = [_row_values(o, headers) for o in rows_objs]  # type: ignore[arg-type]
        else:
            rows = list(rows_objs)  # type: ignore[arg-type]
        return {"headers": headers, "rows": rows}

    kots = local_store.list_kots(active_only=False)
    kot_items = local_store.list_all_kot_items()
    users = local_store.list_users()
    return {
        "Settings": pack("Settings", settings_rows, as_dicts=False),
        "Menu": pack("Menu", menu),
        "Guests": pack("Guests", guests),
        "Invoices": pack("Invoices", invoices),
        "InvoiceItems": pack("InvoiceItems", items),
        "Receipts": pack("Receipts", receipts),
        "Adjustments": pack("Adjustments", adjs),
        "KOTs": pack("KOTs", kots),
        "KOTItems": pack("KOTItems", kot_items),
        "Users": pack("Users", users),
    }


def _post_gas(payload: dict[str, Any]) -> dict[str, Any]:
    """POST to Apps Script /exec, then GET redirect Location for the JSON body.

    Google's web-app flow: POST runs doPost, then 302 to googleusercontent echo URL
    which only accepts GET for the already-computed result (POST → 405).
    """
    url = gas_webapp_url()
    with httpx.Client(timeout=120.0, follow_redirects=False) as client:
        r = client.post(url, json=payload)
        hops = 0
        while r.status_code in (301, 302, 303, 307, 308):
            hops += 1
            if hops > 6:
                raise ValueError("Too many redirects from Apps Script")
            loc = r.headers.get("Location")
            if not loc:
                raise ValueError(f"Apps Script redirect without Location (HTTP {r.status_code})")
            r = client.get(loc)
        if r.status_code >= 400:
            raise ValueError(f"Apps Script HTTP {r.status_code}: {r.text[:300]}")

    text = (r.text or "").strip()
    try:
        data = r.json()
    except Exception as exc:
        raise ValueError(f"Apps Script returned non-JSON: {text[:300]}") from exc
    if not data.get("ok"):
        raise ValueError(data.get("error") or "Apps Script sync failed")
    return data


def reserve_invoice_no() -> str:
    """Ask Apps Script for the next single-series invoice number (PC create requires this)."""
    if not gas_webapp_ok():
        raise ValueError(
            "Internet / Sheet sync required to create invoice "
            "(set GAS_WEBAPP_URL + GAS_SYNC_SECRET)."
        )
    data = _post_gas(
        {
            "action": "reserveInvoiceNo",
            "secret": gas_sync_secret(),
        }
    )
    no = (data.get("invoice_no") or "").strip()
    if not no:
        raise ValueError("Sheet did not return the next invoice number")
    return no


def push_via_gas() -> dict[str, Any]:
    global _last_push_at
    if not gas_webapp_ok():
        raise ValueError("GAS_WEBAPP_URL and GAS_SYNC_SECRET must be set in .env")
    tabs = _build_tabs_payload()
    # Omit empty tabs so a fresh PC/phone never wipes shared Sheet data
    non_empty = {
        name: pack
        for name, pack in tabs.items()
        if (pack.get("rows") or [])
    }
    data = _post_gas(
        {
            "action": "mirror",
            "mode": "merge",
            "secret": gas_sync_secret(),
            "tabs": non_empty,
        }
    )
    counts = data.get("counts") or {k: len(v.get("rows") or []) for k, v in tabs.items()}
    sid = data.get("spreadsheet_id") or spreadsheet_id()
    from app.core.datetime_utils import now_kolkata

    _last_push_at = now_kolkata().strftime("%Y-%m-%d %H:%M:%S")
    logger.info("Mirrored local data via Apps Script: %s", counts)
    return {
        "ok": True,
        "direction": "push",
        "method": "apps_script",
        "spreadsheet": data.get("spreadsheet") or "",
        "spreadsheet_id": sid,
        "url": f"https://docs.google.com/spreadsheets/d/{sid}/edit" if sid else "",
        "counts": counts,
        "pushed_at": _last_push_at,
    }


def pull_via_gas() -> dict[str, Any]:
    """Download Sheet tabs into local JSON (shared multi-PC database)."""
    global _importing_from_sheet, _last_pull_at, _last_pull_counts
    from app.core.config import get_settings

    if get_settings().use_supabase():
        # Never overwrite Supabase billing data from Google Sheets
        return {"ok": False, "skipped": "supabase_primary", "counts": {}}
    if not gas_webapp_ok():
        raise ValueError("GAS_WEBAPP_URL and GAS_SYNC_SECRET must be set in .env")
    data = _post_gas(
        {
            "action": "pull",
            "secret": gas_sync_secret(),
        }
    )
    tabs = data.get("tabs") or {}
    _importing_from_sheet = True
    try:
        counts = local_store.apply_tabs_from_sheet(tabs)
    finally:
        _importing_from_sheet = False
    from app.core.datetime_utils import now_kolkata

    _last_pull_at = now_kolkata().strftime("%Y-%m-%d %H:%M:%S")
    _last_pull_counts = counts
    sid = data.get("spreadsheet_id") or spreadsheet_id()
    logger.info("Pulled Google Sheet into local store: %s", counts)
    return {
        "ok": True,
        "direction": "pull",
        "method": "apps_script",
        "spreadsheet": data.get("spreadsheet") or "",
        "spreadsheet_id": sid,
        "url": f"https://docs.google.com/spreadsheets/d/{sid}/edit" if sid else "",
        "counts": counts,
        "pulled_at": _last_pull_at,
    }


def refresh_users_from_sheet() -> int:
    """Pull Users tab for login. Sheet Password / Role become the source of truth."""
    from app.core.config import get_settings

    # Supabase is the web user store — do not rehydrate from Google Sheet
    if get_settings().use_supabase():
        return 0
    if not gas_webapp_ok():
        return 0
    data = None
    # Prefer dedicated action=users (after Code.gs redeploy); fall back to full pull
    for action in ("users", "pull"):
        try:
            data = _post_gas(
                {
                    "action": action,
                    "secret": gas_sync_secret(),
                }
            )
            if (data.get("tabs") or {}).get("Users"):
                break
        except Exception as exc:
            logger.warning("Could not refresh users via action=%s: %s", action, exc)
            data = None
    if not data:
        return 0
    pack = (data.get("tabs") or {}).get("Users")
    if not pack:
        return 0
    from app.sheets.constants import SHEETS

    headers = pack.get("headers") or SHEETS["Users"]
    rows = pack.get("rows") or []
    dicts = []
    for row in rows:
        if not row:
            continue
        d: dict[str, str] = {}
        for i, h in enumerate(headers):
            d[h] = "" if i >= len(row) or row[i] is None else str(row[i]).strip()
        if (d.get("Username") or "").strip():
            dicts.append(d)
    return local_store.replace_users_from_sheet(dicts)


def push_via_gspread() -> dict[str, Any]:
    if not spreadsheet_id():
        raise ValueError("SPREADSHEET_ID is not set")
    if not sheets_sa_ok():
        raise ValueError(
            "Google service account credentials missing. "
            "Add service-account.json or use GAS_WEBAPP_URL instead."
        )

    from app.sheets.bootstrap import bootstrap_sheets
    from app.sheets.client import get_spreadsheet, reset_clients

    reset_clients()
    boot = bootstrap_sheets()
    ss = get_spreadsheet()
    tabs = _build_tabs_payload()
    counts: dict[str, int] = {}
    for name, pack in tabs.items():
        counts[name] = _replace_tab(ss, name, pack["headers"], pack["rows"])

    logger.info("Mirrored local data to Google Sheet %s: %s", spreadsheet_id(), counts)
    return {
        "ok": True,
        "method": "service_account",
        "spreadsheet": boot.get("spreadsheet") or ss.title,
        "spreadsheet_id": spreadsheet_id(),
        "url": f"https://docs.google.com/spreadsheets/d/{spreadsheet_id()}/edit",
        "counts": counts,
    }


def push_local_to_sheets() -> dict[str, Any]:
    # Prefer Apps Script (no Cloud service account)
    if gas_webapp_ok():
        return push_via_gas()
    if sheets_sa_ok():
        return push_via_gspread()
    raise ValueError(
        "No Google sync path configured. "
        "Set GAS_WEBAPP_URL + GAS_SYNC_SECRET (Apps Script), or add service-account.json."
    )


def maybe_mirror_async() -> None:
    """Best-effort background sync after local writes (no-op if not configured)."""
    if not sheets_mirror_enabled():
        return
    if _importing_from_sheet:
        return
    try:
        import threading

        def _run() -> None:
            try:
                push_local_to_sheets()
            except Exception as exc:
                logger.warning("Sheets mirror failed: %s", exc)

        threading.Thread(target=_run, daemon=True).start()
    except Exception as exc:
        logger.warning("Could not start sheets mirror: %s", exc)


def maybe_pull_async() -> None:
    """Background pull Sheet → local (for multi-PC)."""
    if not sheets_mirror_enabled() or not gas_webapp_ok():
        return
    if _importing_from_sheet:
        return
    try:
        import threading

        def _run() -> None:
            try:
                pull_via_gas()
            except Exception as exc:
                logger.warning("Sheets pull failed: %s", exc)

        threading.Thread(target=_run, daemon=True).start()
    except Exception as exc:
        logger.warning("Could not start sheets pull: %s", exc)


def start_pull_loop(interval_sec: int = 20) -> None:
    """Daemon loop: keep local DB aligned with the shared Google Sheet."""
    if not sheets_mirror_enabled() or not gas_webapp_ok():
        return
    import threading
    import time

    def _loop() -> None:
        # First pull shortly after boot so this PC sees other PCs' data
        time.sleep(2)
        while True:
            try:
                if not _importing_from_sheet:
                    pull_via_gas()
            except Exception as exc:
                logger.warning("Periodic sheets pull failed: %s", exc)
            time.sleep(max(10, interval_sec))

    threading.Thread(target=_loop, daemon=True, name="sheets-pull").start()
    logger.info("Started Google Sheet pull loop (every %ss)", interval_sec)
