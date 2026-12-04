from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.datetime_utils import format_date, format_time, now_kolkata
from app.core.money import money_str
from app.core.security import CurrentUser, get_current_user, require_kot
from app.schemas.billing import InvoiceCreateIn, LineIn
from app.services import local_ops, local_store
from app.services.local_ops import _created_by, _station_id
from app.services.sheets_mirror import maybe_mirror_async

router = APIRouter(prefix="/kots", tags=["kots"])


class KotLineIn(BaseModel):
    item_code: str
    item_name: str
    category: str = ""
    qty: Decimal = Field(gt=0)
    rate: Decimal = Field(ge=0)
    tax_type: str = "GST"


class KotCreateIn(BaseModel):
    guest_id: str = ""
    guest_name: str = ""
    mobile: str = ""
    room_no: str = ""
    table_no: str = ""
    group_id: str = ""
    remarks: str = ""
    lines: list[KotLineIn]


class KotStatusIn(BaseModel):
    status: str


class KotInvoiceIn(BaseModel):
    kot_nos: list[str] = Field(min_length=1)
    discount_pct: Decimal | None = None
    discount_flat: Decimal | None = None
    settle: str = "pending"


class KotMoveTableIn(BaseModel):
    group_id: str = ""
    kot_no: str = ""
    table_no: str


class KotCloseGroupIn(BaseModel):
    group_id: str
    discount_pct: Decimal | None = None
    discount_flat: Decimal | None = None
    settle: str = "pending"


def _lines_from_kot(kot_no: str) -> list[LineIn]:
    out: list[LineIn] = []
    for it in local_store.get_kot_items(kot_no):
        if (it.get("Status") or "") == "Cancelled":
            continue
        out.append(
            LineIn(
                item_code=it.get("Item Code") or "",
                item_name=it.get("Item Name") or "",
                category=it.get("Category") or "",
                qty=Decimal(str(it.get("Qty") or "0")),
                rate=Decimal(str(it.get("Rate") or "0")),
                tax_type="MRP" if (it.get("Tax Type") or "").upper() == "MRP" else "GST",
            )
        )
    return out


def _create_invoice_from_kots(
    kot_nos: list[str],
    username: str,
    *,
    discount_pct: Decimal | None = None,
    discount_flat: Decimal | None = None,
    settle: str = "pending",
) -> dict:
    """Build one sales invoice from open KOTs in a table group."""
    kots = []
    all_lines: list[LineIn] = []
    guest_id = ""
    guest_name = ""
    mobile = ""
    room_no = ""
    table_no = ""
    for no in kot_nos:
        k = local_store.get_kot(no)
        if not k:
            raise HTTPException(404, f"KOT not found: {no}")
        st = local_store.normalize_kot_status(k.get("Status") or "")
        if st == "Invoiced" or k.get("Invoice No"):
            raise HTTPException(400, f"KOT {no} already invoiced")
        if st not in ("Edit", "Preparing", "Delivered"):
            raise HTTPException(400, f"KOT {no} cannot be invoiced (status: {st})")
        kots.append(k)
        if not guest_name:
            guest_id = k.get("Guest ID") or ""
            guest_name = k.get("Guest Name") or ""
            mobile = k.get("Mobile") or ""
            room_no = k.get("Room No") or ""
            table_no = k.get("Table No") or ""
        all_lines.extend(_lines_from_kot(no))
    if not all_lines:
        raise HTTPException(400, "No items on selected KOTs")

    inv_body = InvoiceCreateIn(
        guest_id=guest_id,
        guest_name=guest_name,
        mobile=mobile,
        room_no=room_no,
        table_no=table_no,
        lines=all_lines,
        discount_pct=discount_pct,
        discount_flat=discount_flat,
        settle="pending" if settle not in ("pay_now", "adjust_advance", "pending") else settle,  # type: ignore[arg-type]
    )
    result = local_ops.create_invoice(inv_body, username)
    inv_no = result["invoice_no"]
    local_store.mark_kots_invoiced(kot_nos, inv_no)
    maybe_mirror_async()
    return {**result, "kot_nos": kot_nos}


@router.get("")
def list_kots(
    active_only: bool = Query(True),
    status: str = Query(""),
    user: CurrentUser = Depends(get_current_user),
):
    rows = local_store.list_kots(active_only=active_only)
    if status:
        want = local_store.normalize_kot_status(status)
        rows = [k for k in rows if local_store.normalize_kot_status(k.get("Status") or "") == want]
    # One pass over items (faster than per-KOT scans)
    by_kot: dict[str, list] = {}
    for it in local_store.list_all_kot_items():
        kn = it.get("KOT No") or ""
        if kn:
            by_kot.setdefault(kn, []).append(it)
    out = []
    for k in rows:
        items = by_kot.get(k["KOT No"], [])
        amt = sum(float(it.get("Amount") or 0) for it in items if (it.get("Status") or "") != "Cancelled")
        out.append({**k, "item_count": len(items), "amount": f"{amt:.2f}", "items": items})
    return out


@router.post("")
def create_kot(body: KotCreateIn, user: CurrentUser = Depends(require_kot)):
    if not body.lines:
        raise HTTPException(400, "Add at least one item")
    now = now_kolkata()
    guest_id = body.guest_id
    guest_name = (body.guest_name or "").strip()
    mobile = (body.mobile or "").strip()
    table_no = (body.table_no or "").strip()
    if local_store.is_takeaway_table(table_no):
        table_no = "TAKEAWAY"
    # Explicit group (Order more) wins; dine-in still auto-joins open table group
    group_id = (body.group_id or "").strip()
    if not group_id and table_no and not local_store.is_takeaway_table(table_no):
        group_id = local_store.find_open_group_id(table_no)
    # Same open group → reuse guest/mobile so phone is not asked again
    if group_id:
        for m in local_store.list_kots_in_group(group_id, active_only=True):
            if not guest_name and (m.get("Guest Name") or "").strip():
                guest_name = (m.get("Guest Name") or "").strip()
            if not mobile and (m.get("Mobile") or "").strip():
                mobile = (m.get("Mobile") or "").strip()
            if not guest_id and (m.get("Guest ID") or "").strip():
                guest_id = (m.get("Guest ID") or "").strip()
            if guest_name and mobile and guest_id:
                break
    if (guest_name or mobile) and not guest_id:
        g = local_store.find_or_create_guest(guest_name, mobile=mobile)
        guest_id = g["Guest ID"]
        guest_name = g["Guest Name"]
        if not mobile:
            mobile = (g.get("Mobile") or "").strip()
    kot = {
        "KOT No": "",
        "Date": format_date(now),
        "Time": format_time(now),
        "Guest ID": guest_id or "",
        "Guest Name": guest_name,
        "Room No": body.room_no or "",
        "Table No": table_no,
        "Mobile": mobile,
        "Status": "Edit",
        "Group ID": group_id,
        "Station": _station_id(),
        "Created By": _created_by(user.username),
        "Delivered By": "",
        "Delivered At": "",
        "Invoice No": "",
        "Remarks": body.remarks or "",
    }
    items = []
    for ln in body.lines:
        qty = float(ln.qty)
        rate = float(ln.rate)
        items.append(
            {
                "KOT No": "",
                "Date": kot["Date"],
                "Guest Name": guest_name,
                "Item Code": ln.item_code,
                "Item Name": ln.item_name,
                "Category": ln.category or "",
                "Qty": money_str(qty),
                "Rate": money_str(rate),
                "Amount": money_str(qty * rate),
                "Tax Type": ln.tax_type or "GST",
                "Status": "Active",
            }
        )
    saved = local_store.append_kot(kot, items)
    maybe_mirror_async()
    return {**saved, "items": local_store.get_kot_items(saved["KOT No"])}


@router.post("/invoice")
def invoice_from_kots(body: KotInvoiceIn, user: CurrentUser = Depends(require_kot)):
    """Merge one or more open KOTs into a single sales invoice."""
    return _create_invoice_from_kots(
        body.kot_nos,
        user.username,
        discount_pct=body.discount_pct,
        discount_flat=body.discount_flat,
        settle=body.settle,
    )


@router.post("/close-group")
def close_group(body: KotCloseGroupIn, user: CurrentUser = Depends(require_kot)):
    """Close a table group: all KOTs in the group → one invoice."""
    members = local_store.list_kots_in_group(body.group_id, active_only=True)
    if not members:
        raise HTTPException(404, "No open KOTs in this table group")
    nos = [m["KOT No"] for m in members if m.get("KOT No")]
    return _create_invoice_from_kots(
        nos,
        user.username,
        discount_pct=body.discount_pct,
        discount_flat=body.discount_flat,
        settle=body.settle,
    )


@router.post("/move-table")
def move_table(body: KotMoveTableIn, user: CurrentUser = Depends(require_kot)):
    """Move an open KOT group to another table (orders stay one bill)."""
    gid = (body.group_id or "").strip()
    if not gid and body.kot_no:
        k = local_store.get_kot(body.kot_no)
        if not k:
            raise HTTPException(404, "KOT not found")
        gid = (k.get("Group ID") or k.get("KOT No") or "").strip()
    if not gid:
        raise HTTPException(400, "group_id or kot_no required")
    try:
        members = local_store.move_kot_group(gid, body.table_no)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    maybe_mirror_async()
    return {
        "ok": True,
        "group_id": (members[0].get("Group ID") if members else gid),
        "table_no": (body.table_no or "").strip(),
        "kots": members,
    }


@router.get("/{kot_no:path}")
def get_kot(kot_no: str, user: CurrentUser = Depends(get_current_user)):
    k = local_store.get_kot(kot_no)
    if not k:
        raise HTTPException(404, "KOT not found")
    items = local_store.get_kot_items(kot_no)
    return {**k, "items": items}


@router.put("/{kot_no:path}")
def edit_kot(kot_no: str, body: KotCreateIn, user: CurrentUser = Depends(require_kot)):
    """Edit items only while status is Edit (before Preparing)."""
    if not body.lines:
        raise HTTPException(400, "Add at least one item")
    guest_id = body.guest_id
    guest_name = (body.guest_name or "").strip()
    mobile = (body.mobile or "").strip()
    if (guest_name or mobile) and not guest_id:
        g = local_store.find_or_create_guest(guest_name, mobile=mobile)
        guest_id = g["Guest ID"]
        guest_name = g["Guest Name"]
    k = local_store.get_kot(kot_no)
    if not k:
        raise HTTPException(404, "KOT not found")
    items = []
    for ln in body.lines:
        qty = float(ln.qty)
        rate = float(ln.rate)
        items.append(
            {
                "KOT No": kot_no,
                "Date": k.get("Date") or "",
                "Guest Name": guest_name,
                "Item Code": ln.item_code,
                "Item Name": ln.item_name,
                "Category": ln.category or "",
                "Qty": money_str(qty),
                "Rate": money_str(rate),
                "Amount": money_str(qty * rate),
                "Tax Type": ln.tax_type or "GST",
                "Status": "Active",
            }
        )
    try:
        saved = local_store.update_kot(
            kot_no,
            guest_id=guest_id or "",
            guest_name=guest_name,
            mobile=mobile,
            room_no=body.room_no or "",
            table_no=body.table_no or "",
            remarks=body.remarks or "",
            items=items,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    maybe_mirror_async()
    return {**saved, "items": local_store.get_kot_items(kot_no)}


@router.post("/{kot_no:path}/status")
def set_status(kot_no: str, body: KotStatusIn, user: CurrentUser = Depends(require_kot)):
    """Food status: Edit → Preparing → Delivered, or Cancel while still Edit."""
    want = local_store.normalize_kot_status((body.status or "").strip())
    if want in ("Ready to Invoice", "Invoiced"):
        raise HTTPException(
            400,
            "Use Close table / Make invoice to bill the table group",
        )
    try:
        updated = local_store.update_kot_status(kot_no, want, by=_created_by(user.username))
    except ValueError as e:
        raise HTTPException(400, str(e))
    maybe_mirror_async()
    return updated


@router.post("/{kot_no:path}/cancel")
def cancel_kot(kot_no: str, user: CurrentUser = Depends(require_kot)):
    """Cancel KOT only while status is Edit (before kitchen starts)."""
    try:
        updated = local_store.cancel_kot(kot_no, by=_created_by(user.username))
    except ValueError as e:
        raise HTTPException(400, str(e))
    maybe_mirror_async()
    return updated
