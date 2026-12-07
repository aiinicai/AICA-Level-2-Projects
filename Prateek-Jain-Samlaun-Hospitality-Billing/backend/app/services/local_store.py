"""Local JSON store — used when Google Sheets is not configured."""
from __future__ import annotations

import json
from datetime import date
from typing import Any, Optional

from app.core.datetime_utils import format_date, format_time, now_kolkata, parse_date, today_kolkata
from app.core.money import D, money_str, round2
from app.paths import data_dir
from app.services.numbering import next_number
from app.sheets.constants import DEFAULT_SETTINGS, MENU_SEED

DATA_DIR = data_dir()
MENU_FILE = DATA_DIR / "menu.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
DB_FILE = DATA_DIR / "local_db.json"


def _ensure_dir() -> None:
    global DATA_DIR, MENU_FILE, SETTINGS_FILE, DB_FILE
    DATA_DIR = data_dir()
    MENU_FILE = DATA_DIR / "menu.json"
    SETTINGS_FILE = DATA_DIR / "settings.json"
    DB_FILE = DATA_DIR / "local_db.json"
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _db() -> dict[str, Any]:
    _ensure_dir()
    if not DB_FILE.is_file():
        data = {
            "guests": [],
            "invoices": [],
            "invoice_items": [],
            "receipts": [],
            "adjustments": [],
            "references": [],
            "kots": [],
            "kot_items": [],
            "users": [],
        }
        DB_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return data
    data = json.loads(DB_FILE.read_text(encoding="utf-8"))
    changed = False
    for key in ("kots", "kot_items", "users", "references"):
        if key not in data:
            data[key] = []
            changed = True
    if changed:
        _save_db(data)
    return data


def _save_db(data: dict[str, Any]) -> None:
    _ensure_dir()
    DB_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# ---- menu / settings (existing) ----

def seed_menu_rows() -> list[dict[str, str]]:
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


def load_menu(active_only: bool = True) -> list[dict[str, str]]:
    _ensure_dir()
    if not MENU_FILE.is_file():
        rows = seed_menu_rows()
        MENU_FILE.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        rows = json.loads(MENU_FILE.read_text(encoding="utf-8"))
    if active_only:
        rows = [
            r for r in rows
            if (r.get("Active") or "Yes").strip().lower() in ("yes", "y", "1", "true")
        ]
    return rows


def save_menu(rows: list[dict[str, str]]) -> None:
    _ensure_dir()
    MENU_FILE.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def upsert_menu_item(item: dict[str, str]) -> dict[str, str]:
    rows = load_menu(active_only=False)
    code = item["Item Code"]
    for i, r in enumerate(rows):
        if r.get("Item Code") == code:
            rows[i] = {**r, **item}
            save_menu(rows)
            return rows[i]
    rows.append(item)
    save_menu(rows)
    return item


def deactivate_menu_item(code: str) -> bool:
    rows = load_menu(active_only=False)
    for r in rows:
        if r.get("Item Code") == code:
            r["Active"] = "No"
            save_menu(rows)
            return True
    return False


def load_settings() -> dict[str, str]:
    _ensure_dir()
    defaults = {k: v for k, v, _ in DEFAULT_SETTINGS}
    if not SETTINGS_FILE.is_file():
        SETTINGS_FILE.write_text(json.dumps(defaults, ensure_ascii=False, indent=2), encoding="utf-8")
        return dict(defaults)
    data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    missing = {k: v for k, v in defaults.items() if k not in data}
    if missing:
        data.update(missing)
        SETTINGS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def save_settings(updates: dict[str, str]) -> dict[str, str]:
    data = load_settings()
    data.update(updates)
    SETTINGS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def reset_menu_from_seed() -> list[dict[str, str]]:
    rows = seed_menu_rows()
    save_menu(rows)
    return rows


# ---- guests ----

def list_guests(status: Optional[str] = None) -> list[dict[str, str]]:
    rows = _db()["guests"]
    if status:
        rows = [g for g in rows if g.get("Status") == status]
    return [_enrich_guest(g) for g in rows]


def get_guest(guest_id: str) -> Optional[dict[str, str]]:
    for g in _db()["guests"]:
        if g.get("Guest ID") == guest_id:
            return _enrich_guest(g)
    return None


def _enrich_guest(g: dict[str, str]) -> dict[str, str]:
    gid = g.get("Guest ID", "")
    name = g.get("Guest Name", "")
    due = D(0)
    adv = D(0)
    for inv in list_invoices():
        if inv.get("Guest ID") == gid or (name and inv.get("Guest Name") == name):
            if inv.get("Status") == "Cancelled":
                continue
            due += D(inv.get("Balance") or 0)
    for r in list_receipts():
        if r.get("Guest ID") == gid or (name and r.get("Guest Name") == name):
            if r.get("Type") == "Refund":
                continue
            adv += D(r.get("Unadjusted") or 0)
    return {**g, "due": money_str(due), "advance": money_str(adv)}


def normalize_mobile(mobile: str) -> str:
    """Keep digits only; prefer last 10 for IN numbers with country code."""
    digits = "".join(c for c in (mobile or "") if c.isdigit())
    if len(digits) > 10 and digits.startswith("91"):
        digits = digits[-10:]
    elif len(digits) > 10:
        digits = digits[-10:]
    return digits


def create_guest(data: dict[str, str]) -> dict[str, str]:
    db = _db()
    max_n = 0
    for g in db["guests"]:
        gid = g.get("Guest ID", "")
        if gid.startswith("G"):
            try:
                max_n = max(max_n, int(gid[1:]))
            except ValueError:
                pass
    guest_id = data.get("Guest ID") or f"G{max_n + 1:04d}"
    mobile = normalize_mobile(data.get("Mobile", ""))
    row = {
        "Guest ID": guest_id,
        "Guest Name": data.get("Guest Name", ""),
        "Room No": data.get("Room No", ""),
        "Mobile": mobile,
        "Check-in": data.get("Check-in", format_date(now_kolkata())),
        "Check-out": data.get("Check-out", ""),
        "Status": data.get("Status", "Walk-in"),
        "Remarks": data.get("Remarks", ""),
    }
    db["guests"].append(row)
    _save_db(db)
    return _enrich_guest(row)


def find_or_create_guest(name: str, mobile: str = "") -> dict[str, str]:
    name = (name or "").strip()
    mobile = normalize_mobile(mobile)
    db = _db()
    if mobile:
        for g in db["guests"]:
            if normalize_mobile(g.get("Mobile") or "") == mobile:
                changed = False
                if name and (g.get("Guest Name") or "").strip().lower() != name.lower():
                    g["Guest Name"] = name
                    changed = True
                if normalize_mobile(g.get("Mobile") or "") != mobile:
                    g["Mobile"] = mobile
                    changed = True
                if changed:
                    _save_db(db)
                return _enrich_guest(g)
    if name:
        for g in db["guests"]:
            if (g.get("Guest Name") or "").lower() == name.lower():
                if mobile and normalize_mobile(g.get("Mobile") or "") != mobile:
                    g["Mobile"] = mobile
                    _save_db(db)
                return _enrich_guest(g)
    return create_guest({
        "Guest Name": name or (f"Guest {mobile}" if mobile else "Guest"),
        "Mobile": mobile,
        "Status": "Walk-in",
    })


def find_guest_by_mobile(mobile: str) -> Optional[dict[str, str]]:
    mobile = normalize_mobile(mobile)
    if not mobile:
        return None
    for g in _db()["guests"]:
        if normalize_mobile(g.get("Mobile") or "") == mobile:
            return _enrich_guest(g)
    return None


def upsert_guest(name: str = "", mobile: str = "", remarks: str = "") -> dict[str, str]:
    """Save/update guest whenever name or phone is entered in the app."""
    name = (name or "").strip()
    mobile = normalize_mobile(mobile)
    if not name and not mobile:
        raise ValueError("Name or phone required")
    return find_or_create_guest(name or (f"Guest {mobile}" if mobile else "Guest"), mobile)


def update_guest(guest_id: str, data: dict[str, str]) -> Optional[dict[str, str]]:
    db = _db()
    for g in db["guests"]:
        if g.get("Guest ID") == guest_id:
            if "Guest Name" in data and data["Guest Name"] is not None:
                g["Guest Name"] = (data["Guest Name"] or "").strip()
            if "Mobile" in data and data["Mobile"] is not None:
                g["Mobile"] = normalize_mobile(data["Mobile"] or "")
            if "Remarks" in data and data["Remarks"] is not None:
                g["Remarks"] = data["Remarks"] or ""
            if "Status" in data and data["Status"]:
                g["Status"] = data["Status"]
            _save_db(db)
            return _enrich_guest(g)
    return None


# ---- invoices ----

def latest_invoice_date() -> Optional[date]:
    """Latest non-cancelled invoice date — new invoices cannot be earlier."""
    latest: Optional[date] = None
    for inv in list_invoices():
        if (inv.get("Status") or "") == "Cancelled":
            continue
        d = parse_date(inv.get("Date") or "")
        if d and (latest is None or d > latest):
            latest = d
    return latest


def resolve_invoice_date(requested: str = "") -> str:
    """
    Pick invoice date (DD-MM-YYYY). Cannot be before the latest existing invoice date
    so the voucher series stays chronological.
    """
    today = today_kolkata()
    inv_date = parse_date((requested or "").strip()) or today
    last = latest_invoice_date()
    if last and inv_date < last:
        raise ValueError(
            f"Cannot create invoice dated {format_date(inv_date)}. "
            f"Last invoice is {format_date(last)} — date cannot go backwards in the series."
        )
    if inv_date > today:
        # Allow today only (no future dating) for clean books
        raise ValueError(
            f"Cannot create invoice dated {format_date(inv_date)} (future date). Use today or earlier."
        )
    return format_date(inv_date)


def _recompute_invoice(inv: dict[str, str], adjs: list[dict[str, str]]) -> dict[str, str]:
    if inv.get("Status") == "Cancelled":
        inv["Paid/Adjusted"] = "0.00"
        inv["Balance"] = "0.00"
        inv["Payment Status"] = "Cancelled"
        return inv
    paid = sum(
        (D(a.get("Amount") or 0) for a in adjs if a.get("Invoice No") == inv.get("Invoice No")),
        D(0),
    )
    grand = D(inv.get("Grand Total") or 0)
    bal = round2(grand - paid)
    inv["Paid/Adjusted"] = money_str(paid)
    inv["Balance"] = money_str(max(bal, D(0)))
    if bal <= 0:
        inv["Payment Status"] = "Paid"
    elif paid > 0:
        inv["Payment Status"] = "Partly Paid"
    else:
        inv["Payment Status"] = "Pending"
    return inv


def list_invoices() -> list[dict[str, str]]:
    db = _db()
    return [_recompute_invoice(dict(i), db["adjustments"]) for i in db["invoices"]]


def get_invoice(invoice_no: str) -> Optional[dict[str, str]]:
    for inv in list_invoices():
        if inv.get("Invoice No") == invoice_no:
            return inv
    return None


def update_invoice_guest(
    invoice_no: str, guest_name: str, guest_id: str = "", mobile: str = ""
) -> dict[str, str]:
    guest_name = (guest_name or "").strip()
    mobile = normalize_mobile(mobile)
    if not guest_id:
        g = find_or_create_guest(guest_name, mobile)
        guest_id = g["Guest ID"]
        guest_name = g["Guest Name"]
        mobile = normalize_mobile(g.get("Mobile") or mobile)
    elif mobile or guest_name:
        update_guest(guest_id, {"Guest Name": guest_name, "Mobile": mobile})
    db = _db()
    for inv in db["invoices"]:
        if inv.get("Invoice No") == invoice_no:
            inv["Guest Name"] = guest_name
            if guest_id:
                inv["Guest ID"] = guest_id
            if mobile:
                inv["Mobile"] = mobile
            for it in db["invoice_items"]:
                if it.get("Invoice No") == invoice_no:
                    it["Guest Name"] = guest_name
            _save_db(db)
            return get_invoice(invoice_no) or inv
    raise ValueError("Invoice not found")


def get_invoice_items(invoice_no: str) -> list[dict[str, str]]:
    return [dict(it) for it in _db()["invoice_items"] if it.get("Invoice No") == invoice_no]


def list_all_invoice_items() -> list[dict[str, str]]:
    return [dict(it) for it in _db()["invoice_items"]]


def replace_invoice(
    invoice_no: str,
    invoice_fields: dict[str, str],
    items: list[dict[str, str]],
) -> dict[str, str]:
    """Replace header fields + line items for an active unpaid/part-paid invoice."""
    db = _db()
    found = None
    for inv in db["invoices"]:
        if inv.get("Invoice No") == invoice_no:
            found = inv
            break
    if not found:
        raise ValueError("Invoice not found")
    if found.get("Status") == "Cancelled":
        raise ValueError("Cannot edit cancelled invoice")
    # Keep identity; refresh amounts/guest
    for k, v in invoice_fields.items():
        if k in ("Invoice No", "Date", "Time", "Created By", "Status", "PDF Link"):
            continue
        found[k] = v
    _stamp_updated(found)
    db["invoice_items"] = [it for it in db["invoice_items"] if it.get("Invoice No") != invoice_no]
    for it in items:
        it["Invoice No"] = invoice_no
        db["invoice_items"].append(_stamp_updated(it))
    _save_db(db)
    return get_invoice(invoice_no) or found


def append_invoice(
    invoice: dict[str, str],
    items: list[dict[str, str]],
) -> dict[str, str]:
    db = _db()
    settings = load_settings()
    prefix = settings.get("Invoice Prefix", "SH")
    start_no = int(D(settings.get("Invoice Start No", "1") or 1))
    existing = [i.get("Invoice No", "") for i in db["invoices"]]
    if not invoice.get("Invoice No"):
        from app.core.config import get_settings

        station = get_settings().station_id
        invoice["Invoice No"] = next_number(
            existing,
            prefix=prefix,
            kind="invoice",
            start_no=start_no,
            station=station,
        )
        invoice.setdefault("Station", (station or "").strip().upper())
    invoice.setdefault("Status", "Active")
    invoice.setdefault("Paid/Adjusted", "0.00")
    invoice.setdefault("Balance", invoice.get("Grand Total", "0"))
    invoice.setdefault("Payment Status", "Pending")
    _stamp_updated(invoice)
    db["invoices"].append(invoice)
    for it in items:
        it["Invoice No"] = invoice["Invoice No"]
        db["invoice_items"].append(_stamp_updated(it))
    _save_db(db)
    return get_invoice(invoice["Invoice No"]) or invoice


def cancel_invoice(invoice_no: str) -> None:
    db = _db()
    db["adjustments"] = [a for a in db["adjustments"] if a.get("Invoice No") != invoice_no]
    for inv in db["invoices"]:
        if inv.get("Invoice No") == invoice_no:
            inv["Status"] = "Cancelled"
            _stamp_updated(inv)
    for it in db["invoice_items"]:
        if it.get("Invoice No") == invoice_no:
            it["Status"] = "Cancelled"
    _save_db(db)


# ---- receipts / adjustments ----

def _recompute_receipt(r: dict[str, str], adjs: list[dict[str, str]]) -> dict[str, str]:
    if r.get("Type") == "Refund":
        r["Adjusted"] = money_str(abs(D(r.get("Total") or 0)))
        r["Unadjusted"] = "0.00"
        return r
    paid = sum(
        (D(a.get("Amount") or 0) for a in adjs if a.get("Receipt No") == r.get("Receipt No")),
        D(0),
    )
    total = D(r.get("Total") or 0)
    r["Adjusted"] = money_str(paid)
    r["Unadjusted"] = money_str(max(round2(total - paid), D(0)))
    return r


def list_receipts() -> list[dict[str, str]]:
    db = _db()
    return [_recompute_receipt(dict(r), db["adjustments"]) for r in db["receipts"]]


def get_receipt(receipt_no: str) -> Optional[dict[str, str]]:
    for r in list_receipts():
        if r.get("Receipt No") == receipt_no:
            return r
    return None


def append_receipt(receipt: dict[str, str]) -> dict[str, str]:
    db = _db()
    settings = load_settings()
    kind = "refund" if receipt.get("Type") == "Refund" else "receipt"
    prefix = settings.get("Refund Prefix", "RF") if kind == "refund" else settings.get("Receipt Prefix", "RC")
    existing = [r.get("Receipt No", "") for r in db["receipts"]]
    if not receipt.get("Receipt No"):
        receipt["Receipt No"] = next_number(existing, prefix=prefix, kind=kind)
    receipt.setdefault("Adjusted", "0.00")
    receipt.setdefault("Unadjusted", receipt.get("Total", "0"))
    _stamp_updated(receipt)
    db["receipts"].append(receipt)
    _save_db(db)
    return get_receipt(receipt["Receipt No"]) or receipt


def list_adjustments(
    receipt_no: Optional[str] = None,
    invoice_no: Optional[str] = None,
) -> list[dict[str, str]]:
    rows = _db()["adjustments"]
    if receipt_no:
        rows = [a for a in rows if a.get("Receipt No") == receipt_no]
    if invoice_no:
        rows = [a for a in rows if a.get("Invoice No") == invoice_no]
    return rows


def append_adjustments(rows: list[dict[str, str]]) -> None:
    db = _db()
    max_n = 0
    for a in db["adjustments"]:
        aid = a.get("Adj ID", "")
        if aid.startswith("A"):
            try:
                max_n = max(max_n, int(aid[1:]))
            except ValueError:
                pass
    touched_invoices: set[str] = set()
    for i, row in enumerate(rows):
        if not row.get("Adj ID"):
            row["Adj ID"] = f"A{max_n + i + 1:05d}"
        _stamp_updated(row)
        db["adjustments"].append(row)
        inv_no = (row.get("Invoice No") or "").strip()
        if inv_no:
            touched_invoices.add(inv_no)
    # Persist settlement + bump Updated At so multi-device LWW keeps Paid/Balance
    if touched_invoices:
        for inv in db["invoices"]:
            if inv.get("Invoice No") in touched_invoices:
                _recompute_invoice(inv, db["adjustments"])
                _stamp_updated(inv)
    _save_db(db)


def delete_adjustments_for_invoice(invoice_no: str) -> int:
    db = _db()
    before = len(db["adjustments"])
    db["adjustments"] = [a for a in db["adjustments"] if a.get("Invoice No") != invoice_no]
    _save_db(db)
    return before - len(db["adjustments"])


def _cell_str(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v)


def _rows_to_dicts(headers: list[str], rows: list[list[Any]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for row in rows:
        d: dict[str, str] = {}
        for i, h in enumerate(headers):
            key = h.strip()
            if key in ("Paid / Adjusted", "Paid/Adjusted"):
                key = "Paid/Adjusted"
            val = row[i] if i < len(row) else ""
            d[key] = _cell_str(val)
        # skip blank rows
        if not any(str(v).strip() for v in d.values()):
            continue
        out.append(d)
    return out


# ---- KOTs ----
# Food status flow: Edit → Preparing → Delivered → Invoiced
# Edit = can change/cancel; Preparing = kitchen cooking (locked); Delivered = served.

KOT_STATUSES = ("Edit", "Preparing", "Delivered", "Invoiced", "Cancelled")


def normalize_kot_status(raw: str) -> str:
    """Map legacy statuses onto the food-status set."""
    s = (raw or "").strip()
    if s in ("Pending", ""):
        return "Edit"
    if s == "Ready to Invoice":
        return "Delivered"
    if s in KOT_STATUSES:
        return s
    return "Edit"


def _norm_table(table_no: str) -> str:
    return (table_no or "").strip().lower()


def is_takeaway_table(table_no: str) -> bool:
    t = _norm_table(table_no).replace("-", " ").replace("_", " ")
    t = " ".join(t.split())
    return t in ("takeaway", "take away", "ta")


def find_open_group_id(table_no: str) -> str:
    """Open dining session for this table (non-invoiced KOTs), if any.

    Take Away tickets never auto-join by table — each guest gets their own group
    unless the client passes an explicit Group ID (Order more).
    """
    t = _norm_table(table_no)
    if not t or is_takeaway_table(table_no):
        return ""
    for k in list_kots(active_only=True):
        if _norm_table(k.get("Table No") or "") == t:
            return (k.get("Group ID") or k.get("KOT No") or "").strip()
    return ""


def list_kots(*, active_only: bool = True) -> list[dict[str, str]]:
    rows = list(_db().get("kots") or [])
    out: list[dict[str, str]] = []
    for k in rows:
        row = dict(k)
        row["Status"] = normalize_kot_status(row.get("Status") or "")
        if not (row.get("Group ID") or "").strip():
            row["Group ID"] = row.get("KOT No") or ""
        if active_only and row["Status"] in ("Invoiced", "Cancelled"):
            continue
        out.append(row)
    return out


def get_kot(kot_no: str) -> Optional[dict[str, str]]:
    for k in _db().get("kots") or []:
        if k.get("KOT No") == kot_no:
            row = dict(k)
            row["Status"] = normalize_kot_status(row.get("Status") or "")
            if not (row.get("Group ID") or "").strip():
                row["Group ID"] = row.get("KOT No") or ""
            return row
    return None


def get_kot_items(kot_no: str) -> list[dict[str, str]]:
    return [dict(it) for it in (_db().get("kot_items") or []) if it.get("KOT No") == kot_no]


def list_all_kot_items() -> list[dict[str, str]]:
    return [dict(it) for it in (_db().get("kot_items") or [])]


def list_kots_in_group(group_id: str, *, active_only: bool = True) -> list[dict[str, str]]:
    gid = (group_id or "").strip()
    if not gid:
        return []
    return [
        k
        for k in list_kots(active_only=active_only)
        if (k.get("Group ID") or k.get("KOT No") or "").strip() == gid
    ]


def append_kot(kot: dict[str, str], items: list[dict[str, str]]) -> dict[str, str]:
    db = _db()
    db.setdefault("kots", [])
    db.setdefault("kot_items", [])
    from app.core.config import get_settings

    station = get_settings().station_id
    existing = [k.get("KOT No", "") for k in db["kots"]]
    if not kot.get("KOT No"):
        kot["KOT No"] = next_number(existing, prefix="KOT", kind="kot", station=station)
    kot["Status"] = normalize_kot_status(kot.get("Status") or "Edit")
    if kot["Status"] not in ("Edit", "Preparing", "Delivered"):
        kot["Status"] = "Edit"
    kot.setdefault("Station", (station or "").strip().upper())
    table = (kot.get("Table No") or "").strip()
    gid = (kot.get("Group ID") or "").strip()
    if not gid and table:
        gid = find_open_group_id(table)
    if not gid:
        gid = kot["KOT No"]
    kot["Group ID"] = gid
    db["kots"].append(kot)
    for it in items:
        it["KOT No"] = kot["KOT No"]
        it.setdefault("Status", "Active")
        db["kot_items"].append(it)
    _save_db(db)
    return get_kot(kot["KOT No"]) or kot


def update_kot_status(
    kot_no: str,
    status: str,
    *,
    by: str = "",
) -> dict[str, str]:
    status = normalize_kot_status(status)
    if status not in KOT_STATUSES:
        raise ValueError(f"Invalid KOT status: {status}")
    if status == "Invoiced":
        raise ValueError("Use invoice / close-table flow to mark KOT as Invoiced")
    # Edit can go to kitchen or cancel; after Preparing, no cancel/edit
    allowed = {
        "Edit": {"Preparing", "Cancelled"},
        "Preparing": {"Delivered"},
        "Delivered": set(),
        "Cancelled": set(),
    }
    db = _db()
    found = None
    for k in db.get("kots") or []:
        if k.get("KOT No") == kot_no:
            cur = normalize_kot_status(k.get("Status") or "Edit")
            if cur == "Invoiced":
                raise ValueError("KOT already invoiced")
            if cur == "Cancelled":
                raise ValueError("KOT already cancelled")
            if status != cur and status not in allowed.get(cur, set()):
                raise ValueError(f"Cannot change KOT from {cur} to {status}")
            k["Status"] = status
            if status == "Preparing":
                k["Preparing At"] = f"{format_date(now_kolkata())} {format_time(now_kolkata())}"
            if status == "Delivered":
                k["Delivered By"] = by or k.get("Delivered By", "")
                k["Delivered At"] = f"{format_date(now_kolkata())} {format_time(now_kolkata())}"
            if status == "Cancelled":
                k["Cancelled By"] = by or ""
                k["Cancelled At"] = f"{format_date(now_kolkata())} {format_time(now_kolkata())}"
            found = dict(k)
            found["Status"] = status
            break
    if not found:
        raise ValueError("KOT not found")
    if status == "Cancelled":
        for it in db.get("kot_items") or []:
            if it.get("KOT No") == kot_no and (it.get("Status") or "") != "Cancelled":
                it["Status"] = "Cancelled"
    _save_db(db)
    return found


def cancel_kot(kot_no: str, *, by: str = "") -> dict[str, str]:
    """Cancel a KOT that is still in Edit (not yet preparing)."""
    return update_kot_status(kot_no, "Cancelled", by=by)


def update_kot(
    kot_no: str,
    *,
    guest_id: str = "",
    guest_name: str = "",
    mobile: str = "",
    room_no: str = "",
    table_no: str = "",
    remarks: str = "",
    items: list[dict[str, str]],
) -> dict[str, str]:
    """Replace header + lines — only while status is Edit."""
    if not items:
        raise ValueError("Add at least one item")
    db = _db()
    found = None
    for k in db.get("kots") or []:
        if k.get("KOT No") == kot_no:
            st = normalize_kot_status(k.get("Status") or "Edit")
            if st == "Invoiced":
                raise ValueError("Invoiced KOT cannot be edited")
            if st != "Edit":
                raise ValueError("KOT is preparing/delivered — changes are locked")
            k["Status"] = "Edit"
            k["Guest ID"] = guest_id or k.get("Guest ID", "")
            k["Guest Name"] = guest_name
            k["Mobile"] = mobile
            k["Room No"] = room_no
            if table_no != "":
                k["Table No"] = table_no
            if remarks != "":
                k["Remarks"] = remarks
            if not (k.get("Group ID") or "").strip():
                k["Group ID"] = kot_no
            found = dict(k)
            break
    if not found:
        raise ValueError("KOT not found")
    db["kot_items"] = [it for it in (db.get("kot_items") or []) if it.get("KOT No") != kot_no]
    for it in items:
        row = dict(it)
        row["KOT No"] = kot_no
        row.setdefault("Date", found.get("Date") or "")
        row.setdefault("Guest Name", guest_name)
        row.setdefault("Status", "Active")
        db["kot_items"].append(row)
    _save_db(db)
    return get_kot(kot_no) or found


def move_kot_group(group_id: str, new_table: str) -> list[dict[str, str]]:
    """Move an open KOT group to another table (keeps one invoice group)."""
    gid = (group_id or "").strip()
    new_table = (new_table or "").strip()
    if not gid:
        raise ValueError("Group ID required")
    if not new_table:
        raise ValueError("New table number required")
    if is_takeaway_table(new_table):
        new_table = "TAKEAWAY"
    members = list_kots_in_group(gid, active_only=True)
    if not members:
        raise ValueError("No open KOTs in this group")

    # Dine-in destination with an open group merges; takeaway never auto-merges
    dest_gid = "" if is_takeaway_table(new_table) else find_open_group_id(new_table)
    target_gid = dest_gid or gid

    db = _db()
    want = {m.get("KOT No") for m in members}
    updated: list[dict[str, str]] = []
    for k in db.get("kots") or []:
        if k.get("KOT No") not in want:
            continue
        if normalize_kot_status(k.get("Status") or "") == "Invoiced":
            continue
        k["Table No"] = new_table
        k["Group ID"] = target_gid
        updated.append(dict(k))
    if not updated:
        raise ValueError("Nothing to move")
    _save_db(db)
    return list_kots_in_group(target_gid, active_only=True)


def mark_kots_invoiced(kot_nos: list[str], invoice_no: str) -> None:
    db = _db()
    want = set(kot_nos)
    for k in db.get("kots") or []:
        if k.get("KOT No") in want:
            k["Status"] = "Invoiced"
            k["Invoice No"] = invoice_no
    for it in db.get("kot_items") or []:
        if it.get("KOT No") in want:
            it["Status"] = "Invoiced"
    _save_db(db)


# ---- local users (roles) ----

def list_users() -> list[dict[str, str]]:
    return [dict(u) for u in (_db().get("users") or [])]


def get_user(username: str) -> Optional[dict[str, str]]:
    want = (username or "").strip().lower()
    for u in _db().get("users") or []:
        if (u.get("Username") or "").strip().lower() == want:
            return dict(u)
    return None


def upsert_user(
    username: str,
    password_hash: str,
    role: str,
    active: str = "Yes",
    password: str = "",
) -> dict[str, str]:
    db = _db()
    db.setdefault("users", [])
    for u in db["users"]:
        if (u.get("Username") or "").strip().lower() == username.strip().lower():
            if password_hash:
                u["Password Hash"] = password_hash
            if password:
                u["Password"] = password
            u["Role"] = role
            u["Active"] = active
            _save_db(db)
            return dict(u)
    row = {
        "Username": username.strip(),
        "Password": password or "",
        "Password Hash": password_hash,
        "Role": role,
        "Active": active,
    }
    db["users"].append(row)
    _save_db(db)
    return dict(row)


# Default login (web). Only Admin for now.
_DEFAULT_USERS = (("Admin", "admin", "Admin@1234"),)


def ensure_default_users() -> None:
    """Keep only Admin / Admin@1234 — remove all other usernames."""
    from app.core.security import hash_password

    db = _db()
    db.setdefault("users", [])
    wanted = {u.lower() for u, _, _ in _DEFAULT_USERS}
    changed = False
    kept = [
        u
        for u in db["users"]
        if (u.get("Username") or "").strip().lower() in wanted
    ]
    if len(kept) != len(db["users"]):
        db["users"] = kept
        changed = True
    existing = {(u.get("Username") or "").strip().lower() for u in db["users"]}
    for username, role, password in _DEFAULT_USERS:
        key = username.lower()
        if key in existing:
            for u in db["users"]:
                if (u.get("Username") or "").strip().lower() != key:
                    continue
                if (u.get("Role") or "").strip().lower() != role:
                    u["Role"] = role
                    changed = True
                if (u.get("Active") or "Yes").strip().lower() not in ("yes", "y", "1", "true"):
                    u["Active"] = "Yes"
                    changed = True
                if (u.get("Password") or "").strip() != password:
                    u["Password"] = password
                    u["Password Hash"] = hash_password(password)
                    changed = True
            continue
        db["users"].append(
            {
                "Username": username,
                "Password": password,
                "Password Hash": hash_password(password),
                "Role": role,
                "Active": "Yes",
            }
        )
        changed = True
    if changed:
        _save_db(db)


def replace_users_from_sheet(rows: list[dict[str, str]]) -> int:
    """Import Users tab. Plain Password wins for login + recovery; hash is recomputed."""
    from app.core.security import hash_password

    if not rows:
        return 0
    out: list[dict[str, str]] = []
    for r in rows:
        username = (r.get("Username") or "").strip()
        if not username:
            continue
        plain = (r.get("Password") or "").strip()
        role = (r.get("Role") or "kot").strip().lower() or "kot"
        active = (r.get("Active") or "Yes").strip() or "Yes"
        ph = (r.get("Password Hash") or "").strip()
        if plain:
            ph = hash_password(plain)
        out.append(
            {
                "Username": username,
                "Password": plain,
                "Password Hash": ph,
                "Role": role,
                "Active": active,
            }
        )
    if not out:
        return 0
    db = _db()
    db["users"] = out
    _save_db(db)
    return len(out)


def _normalize_ts(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    # dd-MM-yyyy[ …] → yyyy-MM-dd…
    parts = s.split("-", 2)
    if len(parts) >= 3 and len(parts[0]) == 2 and len(parts[1]) == 2 and len(parts[2]) >= 4:
        dd, mm, rest = parts[0], parts[1], parts[2]
        yyyy = rest[:4]
        tail = rest[4:]
        if yyyy.isdigit():
            return f"{yyyy}-{mm}-{dd}{tail}"
    return s


def _row_ts(row: dict[str, Any]) -> str:
    u = str(row.get("Updated At") or "").strip()
    if u:
        return _normalize_ts(u)
    d = str(row.get("Date") or "").strip()
    t = str(row.get("Time") or "").strip()
    if not d:
        return ""
    return _normalize_ts(f"{d} {t}".strip())


def _merge_by_key(
    local_rows: list[dict[str, Any]],
    remote_rows: list[dict[str, Any]],
    key_fn,
) -> list[dict[str, Any]]:
    """Union by key; keep newer Updated At (local wins on ties)."""
    merged: dict[str, dict[str, Any]] = {}

    def ingest(rows: list[dict[str, Any]], prefer_on_tie: bool) -> None:
        for row in rows:
            key = str(key_fn(row) or "").strip()
            if not key:
                continue
            prev = merged.get(key)
            if prev is None:
                merged[key] = dict(row)
                continue
            if _row_ts(row) > _row_ts(prev) or (
                prefer_on_tie and _row_ts(row) == _row_ts(prev)
            ):
                merged[key] = dict(row)

    ingest(remote_rows, prefer_on_tie=False)
    ingest(local_rows, prefer_on_tie=True)
    return list(merged.values())


def _merge_child_rows(
    local_rows: list[dict[str, Any]],
    remote_rows: list[dict[str, Any]],
    parent_field: str,
) -> list[dict[str, Any]]:
    """Per-parent: keep the side with newer max Updated At (cross-device safe)."""

    def group(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
        out: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            p = str(row.get(parent_field) or "").strip()
            if not p:
                continue
            out.setdefault(p, []).append(dict(row))
        return out

    def max_ts(rows: list[dict[str, Any]]) -> str:
        best = ""
        for row in rows:
            t = _row_ts(row)
            if t > best:
                best = t
        return best

    local_g = group(local_rows)
    remote_g = group(remote_rows)
    parents = list(dict.fromkeys([*local_g.keys(), *remote_g.keys()]))
    merged: list[dict[str, Any]] = []
    for p in parents:
        local_lines = local_g.get(p)
        remote_lines = remote_g.get(p)
        if local_lines is None:
            chosen = remote_lines or []
        elif remote_lines is None:
            chosen = local_lines
        elif max_ts(local_lines) >= max_ts(remote_lines):
            chosen = local_lines
        else:
            chosen = remote_lines
        merged.extend(chosen)
    return merged


def _stamp_updated(row: dict[str, Any]) -> dict[str, Any]:
    row["Updated At"] = now_kolkata().strftime("%Y-%m-%dT%H:%M:%S")
    return row


def apply_tabs_from_sheet(tabs: dict[str, Any]) -> dict[str, int]:
    """Merge Google Sheet tabs into local JSON (timestamp LWW; empty remote never wipes)."""
    counts: dict[str, int] = {}

    if "Settings" in tabs:
        pack = tabs["Settings"] or {}
        rows = pack.get("rows") or []
        skip_keys = {
            "Station ID",
            "GAS WebApp URL",
            "SYNC_SECRET",
            "GAS_WEBAPP_URL",
            "GAS_SYNC_SECRET",
            "Thermal Printer IP",
            "Thermal Printer Port",
            "Thermal Width",
        }
        settings: dict[str, str] = {}
        for row in rows:
            if not row:
                continue
            key = _cell_str(row[0] if len(row) > 0 else "")
            val = _cell_str(row[1] if len(row) > 1 else "")
            if key and not key.startswith("_Sync") and key not in skip_keys:
                settings[key] = val
        if settings:
            cur = load_settings()
            cur.update(settings)
            save_settings(cur)
            counts["Settings"] = len(settings)

    if "Menu" in tabs:
        pack = tabs["Menu"] or {}
        from app.sheets.constants import SHEETS as _SHEETS

        remote = _rows_to_dicts(pack.get("headers") or _SHEETS["Menu"], pack.get("rows") or [])
        if remote:
            local = load_menu(active_only=False)
            merged = _merge_by_key(local, remote, lambda r: r.get("Item Code") or "")
            save_menu(merged)
            counts["Menu"] = len(merged)

    db = _db()
    mapping = {
        "Guests": ("guests", lambda r: r.get("Guest ID") or "", None),
        "Invoices": ("invoices", lambda r: r.get("Invoice No") or "", None),
        "InvoiceItems": ("invoice_items", None, "Invoice No"),
        "Receipts": ("receipts", lambda r: r.get("Receipt No") or "", None),
        "Adjustments": ("adjustments", lambda r: r.get("Adj ID") or "", None),
        "References": ("references", lambda r: r.get("Reference Name") or "", None),
        "KOTs": ("kots", lambda r: r.get("KOT No") or "", None),
        "KOTItems": ("kot_items", None, "KOT No"),
    }
    for tab_name, (key, key_fn, child_parent) in mapping.items():
        if tab_name not in tabs:
            continue
        pack = tabs[tab_name] or {}
        headers = pack.get("headers") or []
        rows = pack.get("rows") or []
        remote = _rows_to_dicts(headers, rows)
        local = list(db.get(key) or [])
        if not remote and local:
            counts[tab_name] = len(local)
            continue
        if child_parent:
            merged = _merge_child_rows(local, remote, child_parent)
        else:
            merged = _merge_by_key(local, remote, key_fn)
        db[key] = merged
        counts[tab_name] = len(merged)

    if "Users" in tabs:
        pack = tabs["Users"] or {}
        headers = pack.get("headers") or []
        rows = pack.get("rows") or []
        dicts = _rows_to_dicts(headers, rows)
        from app.core.security import hash_password

        users_out: list[dict[str, str]] = []
        for r in dicts:
            username = (r.get("Username") or "").strip()
            if not username:
                continue
            plain = (r.get("Password") or "").strip()
            role = (r.get("Role") or "kot").strip().lower() or "kot"
            active = (r.get("Active") or "Yes").strip() or "Yes"
            ph = (r.get("Password Hash") or "").strip()
            if plain:
                try:
                    ph = hash_password(plain)
                except Exception:
                    # Corrupt/overlong Sheet password must not block full pull
                    ph = ph or ""
            users_out.append(
                {
                    "Username": username,
                    "Password": plain,
                    "Password Hash": ph,
                    "Role": role,
                    "Active": active,
                    "Updated At": (r.get("Updated At") or "").strip(),
                }
            )
        if users_out:
            local_users = list(db.get("users") or [])
            merged_users = _merge_by_key(local_users, users_out, lambda r: r.get("Username") or "")
            db["users"] = merged_users
            counts["Users"] = len(merged_users)

    if "guests" not in db:
        db["guests"] = []
    if "references" not in db:
        db["references"] = []
    if "users" not in db:
        db["users"] = []
    _save_db(db)
    return counts
