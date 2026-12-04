"""
Replace local_store JSON persistence with Supabase when configured.

Keeps all billing logic in local_store; only _db/_save_db and menu/settings I/O change.
"""
from __future__ import annotations

import copy
import logging
import threading
from datetime import datetime, timezone
from typing import Any, Optional

from app.db.supabase_rest import get_supabase
from app.sheets.constants import DEFAULT_SETTINGS, MENU_SEED

logger = logging.getLogger("samlaun.supabase")

_cache: Optional[dict[str, Any]] = None
_menu_cache: Optional[list[dict[str, str]]] = None
_settings_cache: Optional[dict[str, str]] = None
_installed = False

# Background persist — full sync is heavy; never block API on every button click
_persist_lock = threading.Lock()
_persist_cv = threading.Condition(_persist_lock)
_persist_requested = False
_persist_worker_started = False


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _data_row(rec: dict[str, Any]) -> dict[str, str]:
    raw = rec.get("data") or {}
    if not isinstance(raw, dict):
        return {}
    return {str(k): "" if v is None else str(v) for k, v in raw.items()}


def _load_all() -> dict[str, Any]:
    sb = get_supabase()
    guests = [_data_row(r) for r in sb.select("guests")]
    invoices = [_data_row(r) for r in sb.select("invoices")]
    invoice_items = [_data_row(r) for r in sb.select("invoice_items")]
    receipts = [_data_row(r) for r in sb.select("receipts")]
    adjustments = [_data_row(r) for r in sb.select("adjustments")]
    references = [_data_row(r) for r in sb.select("party_references")]
    kots = [_data_row(r) for r in sb.select("kots")]
    kot_items = [_data_row(r) for r in sb.select("kot_items")]
    users = [_data_row(r) for r in sb.select("app_users")]
    return {
        "guests": guests,
        "invoices": invoices,
        "invoice_items": invoice_items,
        "receipts": receipts,
        "adjustments": adjustments,
        "references": references,
        "kots": kots,
        "kot_items": kot_items,
        "users": users,
    }


def _guest_row(g: dict[str, str]) -> dict[str, Any]:
    return {
        "guest_id": g.get("Guest ID") or "",
        "guest_name": g.get("Guest Name") or "",
        "room_no": g.get("Room No") or "",
        "mobile": g.get("Mobile") or "",
        "status": g.get("Status") or "Walk-in",
        "data": g,
        "updated_at": _now(),
    }


def _invoice_row(inv: dict[str, str]) -> dict[str, Any]:
    return {
        "invoice_no": inv.get("Invoice No") or "",
        "inv_date": inv.get("Date") or "",
        "guest_id": inv.get("Guest ID") or "",
        "guest_name": inv.get("Guest Name") or "",
        "mobile": inv.get("Mobile") or "",
        "table_no": inv.get("Table No") or "",
        "status": inv.get("Status") or "Active",
        "payment_status": inv.get("Payment Status") or "Pending",
        "grand_total": inv.get("Grand Total") or "0",
        "balance": inv.get("Balance") or "0",
        "data": inv,
        "updated_at": _now(),
    }


def _receipt_row(r: dict[str, str]) -> dict[str, Any]:
    return {
        "receipt_no": r.get("Receipt No") or "",
        "rc_date": r.get("Date") or "",
        "guest_id": r.get("Guest ID") or "",
        "guest_name": r.get("Guest Name") or "",
        "table_no": r.get("Table No") or "",
        "type": r.get("Type") or "Advance",
        "total": r.get("Total") or "0",
        "unadjusted": r.get("Unadjusted") or "0",
        "data": r,
        "updated_at": _now(),
    }


def _adj_row(a: dict[str, str]) -> dict[str, Any]:
    return {
        "adj_id": a.get("Adj ID") or "",
        "receipt_no": a.get("Receipt No") or "",
        "invoice_no": a.get("Invoice No") or "",
        "guest_name": a.get("Guest Name") or "",
        "amount": a.get("Amount") or "0",
        "data": a,
        "updated_at": _now(),
    }


def _kot_row(k: dict[str, str]) -> dict[str, Any]:
    return {
        "kot_no": k.get("KOT No") or "",
        "kot_date": k.get("Date") or "",
        "guest_id": k.get("Guest ID") or "",
        "guest_name": k.get("Guest Name") or "",
        "mobile": k.get("Mobile") or "",
        "table_no": k.get("Table No") or "",
        "status": k.get("Status") or "Pending",
        "invoice_no": k.get("Invoice No") or "",
        "data": k,
        "updated_at": _now(),
    }


def _user_row(u: dict[str, str]) -> dict[str, Any]:
    return {
        "username": u.get("Username") or "",
        "role": u.get("Role") or "staff",
        "active": u.get("Active") or "Yes",
        "password_hash": u.get("Password Hash") or "",
        "data": u,
        "updated_at": _now(),
    }


def _ref_row(r: dict[str, str]) -> dict[str, Any]:
    return {
        "reference_name": r.get("Reference Name") or "",
        "commission_pct": r.get("Commission %") or "0",
        "mobile": r.get("Mobile") or "",
        "active": r.get("Active") or "Yes",
        "data": r,
        "updated_at": _now(),
    }


def _replace_children(table: str, parent_col: str, parent_key: str, rows: list[dict[str, Any]]) -> None:
    sb = get_supabase()
    sb.delete(table, eq={parent_col: parent_key})
    if rows:
        chunk = 200
        for i in range(0, len(rows), chunk):
            sb.insert(table, rows[i : i + chunk])


def _persist_all(data: dict[str, Any]) -> None:
    sb = get_supabase()

    def sync_pk_table(table: str, rows: list[dict[str, str]], pk_sheet: str, builder):
        conflict = {
            "guests": "guest_id",
            "invoices": "invoice_no",
            "receipts": "receipt_no",
            "adjustments": "adj_id",
            "kots": "kot_no",
            "app_users": "username",
            "party_references": "reference_name",
        }[table]
        existing = sb.select(table)
        new_keys = {(r.get(pk_sheet) or "") for r in rows if r.get(pk_sheet)}
        for rec in existing:
            key = str(rec.get(conflict) or "")
            if key and key not in new_keys:
                sb.delete(table, eq={conflict: key})
        payload = [builder(r) for r in rows if r.get(pk_sheet)]
        for i in range(0, len(payload), 150):
            sb.upsert(table, payload[i : i + 150], on_conflict=conflict)

    sync_pk_table("guests", data.get("guests") or [], "Guest ID", _guest_row)
    sync_pk_table("invoices", data.get("invoices") or [], "Invoice No", _invoice_row)
    sync_pk_table("receipts", data.get("receipts") or [], "Receipt No", _receipt_row)
    sync_pk_table("adjustments", data.get("adjustments") or [], "Adj ID", _adj_row)
    sync_pk_table("kots", data.get("kots") or [], "KOT No", _kot_row)
    sync_pk_table("app_users", data.get("users") or [], "Username", _user_row)
    sync_pk_table("party_references", data.get("references") or [], "Reference Name", _ref_row)

    # child tables: wipe + insert by parent
    # invoice_items
    inv_nos = {(i.get("Invoice No") or "") for i in (data.get("invoices") or [])}
    existing_items = sb.select("invoice_items")
    for rec in existing_items:
        inv = str(rec.get("invoice_no") or _data_row(rec).get("Invoice No") or "")
        if inv and inv not in inv_nos:
            sb.delete("invoice_items", eq={"invoice_no": inv})
    # group items by invoice
    by_inv: dict[str, list[dict[str, Any]]] = {}
    for it in data.get("invoice_items") or []:
        inv = it.get("Invoice No") or ""
        if not inv:
            continue
        by_inv.setdefault(inv, []).append(
            {
                "invoice_no": inv,
                "item_code": it.get("Item Code") or "",
                "item_name": it.get("Item Name") or "",
                "data": it,
                "updated_at": _now(),
            }
        )
    for inv in inv_nos:
        if not inv:
            continue
        _replace_children("invoice_items", "invoice_no", inv, by_inv.get(inv, []))

    kot_nos = {(k.get("KOT No") or "") for k in (data.get("kots") or [])}
    for rec in sb.select("kot_items"):
        kn = str(rec.get("kot_no") or _data_row(rec).get("KOT No") or "")
        if kn and kn not in kot_nos:
            sb.delete("kot_items", eq={"kot_no": kn})
    by_kot: dict[str, list[dict[str, Any]]] = {}
    for it in data.get("kot_items") or []:
        kn = it.get("KOT No") or ""
        if not kn:
            continue
        by_kot.setdefault(kn, []).append(
            {
                "kot_no": kn,
                "item_code": it.get("Item Code") or "",
                "item_name": it.get("Item Name") or "",
                "data": it,
                "updated_at": _now(),
            }
        )
    for kn in kot_nos:
        if not kn:
            continue
        _replace_children("kot_items", "kot_no", kn, by_kot.get(kn, []))


def _db_supabase() -> dict[str, Any]:
    global _cache
    if _cache is None:
        _cache = _load_all()
    return _cache


def _persist_worker() -> None:
    """Coalesce rapid saves into one Supabase sync so UI actions stay snappy."""
    global _persist_requested
    while True:
        with _persist_cv:
            while not _persist_requested:
                _persist_cv.wait(timeout=60.0)
            # Brief debounce so Preparing + Delivered clicks merge into one push
            _persist_cv.wait(timeout=0.12)
            _persist_requested = False
            snapshot = copy.deepcopy(_cache) if _cache is not None else None
        if snapshot is None:
            continue
        try:
            _persist_all(snapshot)
        except Exception as exc:
            logger.warning("Background Supabase persist failed: %s", exc)


def _ensure_persist_worker() -> None:
    global _persist_worker_started
    if _persist_worker_started:
        return
    with _persist_lock:
        if _persist_worker_started:
            return
        threading.Thread(target=_persist_worker, name="supabase-persist", daemon=True).start()
        _persist_worker_started = True


def _save_db_supabase(data: dict[str, Any]) -> None:
    """Update in-memory cache immediately; push to Supabase in the background."""
    global _cache, _persist_requested
    _cache = data
    _ensure_persist_worker()
    with _persist_cv:
        _persist_requested = True
        _persist_cv.notify()


def flush_persist() -> None:
    """Best-effort synchronous flush (admin/tests)."""
    snapshot = copy.deepcopy(_cache) if _cache is not None else None
    if snapshot is None:
        return
    _persist_all(snapshot)


def _seed_menu_rows() -> list[dict[str, str]]:
    return [
        {
            "Item Code": r[0],
            "Category": r[1],
            "Item Name": r[2],
            "Rate": r[3],
            "Tax Type": r[4],
            "Active": r[5],
        }
        for r in MENU_SEED
    ]


def load_menu_supabase(active_only: bool = True) -> list[dict[str, str]]:
    global _menu_cache
    sb = get_supabase()
    if _menu_cache is None:
        rows = [_data_row(r) for r in sb.select("menu_items")]
        if not rows:
            rows = _seed_menu_rows()
            save_menu_supabase(rows)
        _menu_cache = rows
    rows = list(_menu_cache)
    if active_only:
        rows = [
            r
            for r in rows
            if (r.get("Active") or "Yes").strip().lower() in ("yes", "y", "1", "true")
        ]
    return rows


def save_menu_supabase(rows: list[dict[str, str]]) -> None:
    global _menu_cache
    _menu_cache = [dict(r) for r in rows]
    sb = get_supabase()
    existing = sb.select("menu_items")
    new_codes = {(r.get("Item Code") or "") for r in rows}
    for rec in existing:
        code = str(rec.get("item_code") or "")
        if code and code not in new_codes:
            sb.delete("menu_items", eq={"item_code": code})
    payload = [
        {
            "item_code": r.get("Item Code") or "",
            "category": r.get("Category") or "",
            "item_name": r.get("Item Name") or "",
            "rate": r.get("Rate") or "",
            "tax_type": r.get("Tax Type") or "GST",
            "active": r.get("Active") or "Yes",
            "data": r,
            "updated_at": _now(),
        }
        for r in rows
        if r.get("Item Code")
    ]
    if payload:
        sb.upsert("menu_items", payload, on_conflict="item_code")


def _persist_settings(data: dict[str, str]) -> None:
    sb = get_supabase()
    notes = {k: n for k, _, n in DEFAULT_SETTINGS}
    payload = [
        {"key": k, "value": v or "", "note": notes.get(k, ""), "updated_at": _now()}
        for k, v in data.items()
    ]
    if payload:
        sb.upsert("settings", payload, on_conflict="key")


def load_settings_supabase() -> dict[str, str]:
    global _settings_cache
    if _settings_cache is not None:
        return dict(_settings_cache)
    sb = get_supabase()
    rows = sb.select("settings")
    data = {r["key"]: r.get("value") or "" for r in rows if r.get("key")}
    defaults = {k: v for k, v, _ in DEFAULT_SETTINGS}
    if not data:
        data = dict(defaults)
        _settings_cache = dict(data)
        _persist_settings(data)
    else:
        # Fill any new keys (e.g. Report Frequency) without wiping existing values
        missing = {k: v for k, v in defaults.items() if k not in data}
        if missing:
            data.update(missing)
            _persist_settings(data)
        _settings_cache = dict(data)
    return dict(_settings_cache)


def save_settings_supabase(updates: dict[str, str]) -> dict[str, str]:
    global _settings_cache
    data = load_settings_supabase()
    data.update(updates)
    _settings_cache = dict(data)
    _persist_settings(data)
    return dict(data)


def invalidate_cache() -> None:
    global _cache, _menu_cache, _settings_cache
    _cache = None
    _menu_cache = None
    _settings_cache = None


def clear_operational_data() -> dict[str, int]:
    """Wipe invoices/KOTs/guests/receipts/etc. Keep menu_items + settings (+ Admin user)."""
    sb = get_supabase()
    counts = {
        "adjustments": sb.delete_all("adjustments", pk="adj_id"),
        "invoice_items": sb.delete_all("invoice_items", pk="id"),
        "invoices": sb.delete_all("invoices", pk="invoice_no"),
        "receipts": sb.delete_all("receipts", pk="receipt_no"),
        "kot_items": sb.delete_all("kot_items", pk="id"),
        "kots": sb.delete_all("kots", pk="kot_no"),
        "guests": sb.delete_all("guests", pk="guest_id"),
        "party_references": sb.delete_all("party_references", pk="reference_name"),
    }
    invalidate_cache()
    # Reload empty operational cache; keep menu/settings warm
    global _cache
    _cache = _load_all()
    try:
        from app.services import local_store as ls
        from app.paths import data_dir

        ls.ensure_default_users()
        ts = data_dir() / "temp_shares.json"
        if ts.is_file():
            ts.write_text("{}", encoding="utf-8")
    except Exception as exc:
        logger.warning("Post-clear housekeeping: %s", exc)
    logger.info("Cleared operational Supabase data: %s", counts)
    return counts


def install_supabase_backend() -> None:
    """Monkey-patch local_store persistence to Supabase (web primary)."""
    global _installed
    if _installed:
        return
    from app.services import local_store as ls

    ls._db = _db_supabase  # type: ignore[assignment]
    ls._save_db = _save_db_supabase  # type: ignore[assignment]
    ls.load_menu = load_menu_supabase  # type: ignore[assignment]
    ls.save_menu = save_menu_supabase  # type: ignore[assignment]
    ls.load_settings = load_settings_supabase  # type: ignore[assignment]
    ls.save_settings = save_settings_supabase  # type: ignore[assignment]

    # warm / seed
    try:
        _db_supabase()
        load_settings_supabase()
        load_menu_supabase(active_only=False)
        ls.ensure_default_users()
        logger.info("Supabase storage backend active (web primary).")
    except Exception as exc:
        logger.error("Supabase backend install failed: %s", exc)
        raise

    _installed = True


# stub module API expected by public_bills imports
def get_invoice(invoice_no: str):
    from app.services import local_store

    return local_store.get_invoice(invoice_no)


def load_settings():
    return load_settings_supabase()


def get_invoice_items(invoice_no: str):
    from app.services import local_store

    return local_store.get_invoice_items(invoice_no)


def list_adjustments(**kwargs):
    from app.services import local_store

    return local_store.list_adjustments(**kwargs)
