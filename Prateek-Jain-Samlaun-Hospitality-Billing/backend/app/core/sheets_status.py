from pathlib import Path

from app.core.config import get_settings


def _has_sa_credentials() -> bool:
    s = get_settings()
    if (s.google_service_account_json_content or "").strip():
        return True
    try:
        return s.resolve_sa_path().is_file()
    except Exception:
        return Path(s.google_service_account_json).is_file()


def spreadsheet_id() -> str:
    sheet_id = (get_settings().spreadsheet_id or "").strip()
    if not sheet_id or "your_google_sheet" in sheet_id.lower():
        return ""
    return sheet_id


def gas_webapp_url() -> str:
    return (get_settings().gas_webapp_url or "").strip()


def gas_sync_secret() -> str:
    return (get_settings().gas_sync_secret or "").strip()


def gas_webapp_ok() -> bool:
    """Apps Script bridge ready: URL + shared secret."""
    return bool(gas_webapp_url() and gas_sync_secret())


def sheets_sa_ok() -> bool:
    """Service-account JSON present (gspread path)."""
    return bool(spreadsheet_id()) and _has_sa_credentials()


def sheets_credentials_ok() -> bool:
    """True if any Google write path is ready (Apps Script or service account)."""
    if gas_webapp_ok():
        return True
    return sheets_sa_ok()


def sheets_mode() -> str:
    mode = (get_settings().sheets_mode or "mirror").strip().lower()
    if mode not in ("local", "mirror", "primary"):
        return "mirror"
    return mode


def sheets_configured() -> bool:
    """True when Google Sheet is the live primary database (needs service account)."""
    # Web-first: Supabase takes over — do not use Sheet as primary.
    if get_settings().use_supabase():
        return False
    if not sheets_sa_ok():
        return False
    return sheets_mode() == "primary"


def sheets_mirror_enabled() -> bool:
    """Local JSON is primary; also push to the linked Google Sheet."""
    # Android/Sheets sync deferred while Supabase is the web database.
    if get_settings().use_supabase():
        return False
    if sheets_mode() not in ("mirror", "primary"):
        return False
    return gas_webapp_ok() or sheets_sa_ok()
