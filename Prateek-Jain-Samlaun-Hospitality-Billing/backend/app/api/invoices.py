from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from typing import Optional

from pydantic import BaseModel, Field

from app.core.datetime_utils import parse_date
from app.core.security import CurrentUser, get_current_user, require_admin, require_invoice_auth
from app.core.sheets_status import sheets_configured
from app.schemas.billing import CancelInvoiceIn, InvoiceCreateIn, InvoicePreviewIn
from app.services import local_store, ops
from app.services.pdf import invoice_pdf
from app.sheets.repository import get_repo

router = APIRouter(prefix="/invoices", tags=["invoices"])


class InvoiceGuestIn(BaseModel):
    guest_name: str = Field(min_length=1)
    guest_id: str = ""
    mobile: str = ""


def _repo_or_none():
    return get_repo() if sheets_configured() else None


@router.post("/preview")
def preview(body: InvoicePreviewIn, user: CurrentUser = Depends(get_current_user)):
    create_body = InvoiceCreateIn(
        lines=body.lines,
        discount_pct=body.discount_pct,
        discount_flat=body.discount_flat,
        commission_pct=body.commission_pct,
    )
    return ops.preview_invoice(_repo_or_none(), create_body)


@router.post("")
async def create_invoice(
    body: InvoiceCreateIn,
    user: CurrentUser = Depends(require_invoice_auth),
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
):
    if not body.lines:
        raise HTTPException(400, "Cart is empty")
    try:
        result = await ops.create_invoice(_repo_or_none(), body, user.username, idempotency_key)
        if sheets_configured():
            try:
                await _attach_pdf(result["invoice_no"])
                inv = get_repo().get_invoice(result["invoice_no"])
                result["pdf_link"] = (inv or {}).get("PDF Link", "")
            except Exception:
                result["pdf_link"] = ""
        else:
            result["pdf_link"] = ""
        return result
    except ValueError as e:
        msg = str(e)
        status = 503 if "Internet / Sheet sync required" in msg else 400
        raise HTTPException(status, msg)


async def _attach_pdf(invoice_no: str) -> None:
    repo = get_repo()
    inv = repo.get_invoice(invoice_no)
    if not inv:
        return
    settings = repo.get_settings()
    items = repo.get_invoice_items(invoice_no)
    adjs = repo.get_adjustments(invoice_no=invoice_no)
    payments = [
        {"receipt_no": a.get("Receipt No"), "method": a.get("Method"), "amount": a.get("Amount")}
        for a in adjs
    ]
    watermark = (inv.get("Payment Status") or "PENDING").upper()
    if (inv.get("Status") or "") == "Cancelled":
        watermark = "CANCELLED"
    elif watermark == "PAID":
        watermark = "PAID"
    elif watermark == "PARTLY PAID":
        watermark = "PENDING"
    else:
        watermark = "PENDING"
    pdf_bytes = invoice_pdf({
        "settings": settings,
        "invoice": inv,
        "items": items,
        "payments": payments,
        "watermark": watermark,
        "bill_type": "Room Service" if inv.get("Room No") else "Dine-in",
    })
    link = repo.upload_pdf(f"{invoice_no.replace('/', '-')}.pdf", pdf_bytes)
    repo.update_invoice_pdf_link(invoice_no, link)


@router.get("")
def list_invoices(
    from_date: Optional[str] = Query(None, alias="from"),
    to_date: Optional[str] = Query(None, alias="to"),
    status: Optional[str] = None,
    guest: Optional[str] = None,
    reference: Optional[str] = None,
    user: CurrentUser = Depends(get_current_user),
):
    rows = local_store.list_invoices() if not sheets_configured() else get_repo().get_invoices()
    guests_by_id: dict[str, dict] = {}
    if not sheets_configured():
        guests_by_id = {g["Guest ID"]: g for g in local_store.list_guests() if g.get("Guest ID")}
    fd = parse_date(from_date) if from_date else None
    td = parse_date(to_date) if to_date else None
    out = []
    for r in rows:
        d = parse_date(r.get("Date", ""))
        if fd and d and d < fd:
            continue
        if td and d and d > td:
            continue
        if status:
            ps = (r.get("Payment Status") or r.get("Status") or "").lower()
            if status.lower() not in ps:
                continue
        if guest and guest.lower() not in (r.get("Guest Name", "") + r.get("Guest ID", "")).lower():
            continue
        if reference and reference.lower() not in (r.get("Reference") or "").lower():
            continue
        row = {k: v for k, v in r.items() if k != "_row"}
        if not row.get("Mobile") and row.get("Guest ID") and row["Guest ID"] in guests_by_id:
            row["Mobile"] = guests_by_id[row["Guest ID"]].get("Mobile", "")
        out.append(row)
    return out


@router.patch("/{invoice_no:path}/guest")
def patch_invoice_guest(
    invoice_no: str,
    body: InvoiceGuestIn,
    user: CurrentUser = Depends(get_current_user),
):
    try:
        return ops.update_invoice_guest(invoice_no, body.guest_name, body.guest_id, body.mobile)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.put("/{invoice_no:path}")
def put_invoice(
    invoice_no: str,
    body: InvoiceCreateIn,
    user: CurrentUser = Depends(get_current_user),
):
    if not body.lines:
        raise HTTPException(400, "Cart is empty")
    if not sheets_configured():
        try:
            from app.services import local_ops
            return local_ops.update_invoice(invoice_no, body, user.username)
        except ValueError as e:
            raise HTTPException(400, str(e))
    raise HTTPException(400, "Edit invoice requires local mode or Sheets edit support")


def _pdf_payload(inv: dict, settings: dict, items: list, adjs: list) -> dict:
    payments = [
        {"receipt_no": a.get("Receipt No"), "method": a.get("Method"), "amount": a.get("Amount")}
        for a in adjs
    ]
    watermark = (inv.get("Payment Status") or "PENDING").upper()
    if (inv.get("Status") or "") == "Cancelled":
        watermark = "CANCELLED"
    elif watermark not in ("PAID", "CANCELLED"):
        watermark = "PENDING"
    # Fill mobile from guest store if missing
    mobile = inv.get("Mobile") or ""
    if not mobile and inv.get("Guest ID") and not sheets_configured():
        g = local_store.get_guest(inv["Guest ID"])
        if g:
            mobile = g.get("Mobile") or ""
            inv = {**inv, "Mobile": mobile}
    return {
        "settings": settings,
        "invoice": inv,
        "items": items,
        "payments": payments,
        "watermark": watermark,
        "guest_mobile": mobile,
        "bill_type": "Dine-in",
    }


@router.get("/{invoice_no:path}/pdf")
def get_invoice_pdf(
    invoice_no: str,
    thermal: bool = True,
    user: CurrentUser = Depends(get_current_user),
):
    if sheets_configured():
        repo = get_repo()
        inv = repo.get_invoice(invoice_no)
        if not inv:
            raise HTTPException(404, "Invoice not found")
        settings = repo.get_settings()
        items = repo.get_invoice_items(invoice_no)
        adjs = repo.get_adjustments(invoice_no=invoice_no)
    else:
        inv = local_store.get_invoice(invoice_no)
        if not inv:
            raise HTTPException(404, "Invoice not found")
        settings = local_store.load_settings()
        items = local_store.get_invoice_items(invoice_no)
        adjs = local_store.list_adjustments(invoice_no=invoice_no)

    try:
        pdf_bytes = invoice_pdf(_pdf_payload(inv, settings, items, adjs), thermal=thermal)
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    return Response(content=pdf_bytes, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{invoice_no.replace("/", "-")}.pdf"'})


@router.get("/{invoice_no:path}/whatsapp")
def get_invoice_whatsapp_text(
    invoice_no: str,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
):
    """Plain-text bill for sharing via WhatsApp (phone app or wa.me)."""
    from app.api.public_bills import public_bill_url, public_temp_pdf_url
    from app.core.config import get_settings as _gs

    if _gs().use_supabase():
        from app.services import supabase_store as store

        inv = store.get_invoice(invoice_no)
        if not inv:
            raise HTTPException(404, "Invoice not found")
        settings = store.load_settings()
        items = store.get_invoice_items(invoice_no)
    elif sheets_configured():
        repo = get_repo()
        inv = repo.get_invoice(invoice_no)
        if not inv:
            raise HTTPException(404, "Invoice not found")
        settings = repo.get_settings()
        items = repo.get_invoice_items(invoice_no)
    else:
        inv = local_store.get_invoice(invoice_no)
        if not inv:
            raise HTTPException(404, "Invoice not found")
        settings = local_store.load_settings()
        items = local_store.get_invoice_items(invoice_no)

    def money(v) -> str:
        try:
            return f"{float(str(v or '0').replace(',', '')):.2f}"
        except Exception:
            return str(v or "0.00")

    biz = (settings.get("Business Name") or settings.get("Bill Title") or "Samlaun").strip()
    lines = [f"*{biz}*"]
    title = (settings.get("Bill Title") or "").strip()
    if title and title != biz:
        lines.append(title)
    lines.append(f"Bill No: *{invoice_no}*")
    dt = f"{inv.get('Date') or ''}"
    if inv.get("Time"):
        dt = f"{dt} {inv.get('Time')}".strip()
    lines.append(f"Date: {dt}")
    party = (inv.get("Guest Name") or "").strip()
    if party:
        lines.append(f"Party: {party}")
    mobile = (inv.get("Mobile") or "").strip()
    # Fall back to guest master when invoice row has no mobile
    if not mobile and inv.get("Guest ID"):
        try:
            store = local_store
            if _gs().use_supabase():
                from app.services import supabase_store as store  # type: ignore
            g = store.get_guest(str(inv.get("Guest ID") or ""))
            if g:
                mobile = (g.get("Mobile") or "").strip()
        except Exception:
            pass
    if mobile:
        lines.append(f"Phone: {mobile}")
    lines.append("----------")
    n = 1
    for it in items:
        name = (it.get("Item Name") or "").strip()
        if not name:
            continue
        qty = it.get("Qty") or "1"
        lines.append(f"{n}. {name} x{qty} = {money(it.get('Amount'))}")
        n += 1
    lines.append("----------")
    food = inv.get("Sub Total (GST Items)") or inv.get("Food Sub") or ""
    if food:
        lines.append(f"Sub Total: {money(food)}")
    disc = inv.get("Discount Amt") or "0"
    try:
        disc_n = float(str(disc).replace(",", "") or "0")
    except Exception:
        disc_n = 0.0
    if disc_n > 0:
        pct = (inv.get("Discount %") or "").strip()
        lines.append(f"Discount{f' (@ {pct}%)' if pct else ''}: {money(disc)}")
    if inv.get("CGST"):
        lines.append(f"CGST: {money(inv.get('CGST'))}")
    if inv.get("SGST"):
        lines.append(f"SGST: {money(inv.get('SGST'))}")
    try:
        ro = float(str(inv.get("Round Off") or "0").replace(",", "") or "0")
    except Exception:
        ro = 0.0
    if abs(ro) > 0.0001:
        lines.append(f"Round Off: {money(inv.get('Round Off'))}")
    lines.append(f"*Grand Total: {money(inv.get('Grand Total'))}*")
    try:
        bal = float(str(inv.get("Balance") or "0").replace(",", "") or "0")
    except Exception:
        bal = 0.0
    if bal > 0.009:
        lines.append(f"Balance: {money(inv.get('Balance'))}")
    status = (inv.get("Payment Status") or "").strip()
    if status:
        lines.append(f"Status: {status}")
    lines.append("----------")
    lines.append((settings.get("Footer") or "Thank You, Please Visit Again").strip())
    pub = public_bill_url(invoice_no, request)
    # Opaque 1-hour link — random path, no invoice number to guess
    pdf = public_temp_pdf_url(invoice_no, request, ttl_hours=1)
    short_parts = [biz, f"Bill {invoice_no}", f"Total ₹{money(inv.get('Grand Total'))}"]
    if party:
        short_parts.insert(1, party)
    short = (
        " · ".join(short_parts)
        + "\nPlease find your invoice PDF.\n"
        + pdf
    )
    return {
        "invoice_no": invoice_no,
        "mobile": mobile,
        "text": short,
        "full_text": "\n".join(lines).strip(),
        "public_url": pub,
        "pdf_url": pdf,
        "share_mode": "temp_pdf_link",
        "link_expires_hours": 1,
    }


@router.get("/{invoice_no:path}")
def get_invoice(invoice_no: str, user: CurrentUser = Depends(get_current_user)):
    if sheets_configured():
        repo = get_repo()
        inv = repo.get_invoice(invoice_no)
        if not inv:
            raise HTTPException(404, "Invoice not found")
        items = repo.get_invoice_items(invoice_no)
        adjs = repo.get_adjustments(invoice_no=invoice_no)
    else:
        inv = local_store.get_invoice(invoice_no)
        if not inv:
            raise HTTPException(404, "Invoice not found")
        items = local_store.get_invoice_items(invoice_no)
        adjs = local_store.list_adjustments(invoice_no=invoice_no)
    return {
        "invoice": {k: v for k, v in inv.items() if k != "_row"},
        "items": [{k: v for k, v in i.items() if k != "_row"} for i in items],
        "adjustments": [{k: v for k, v in a.items() if k != "_row"} for a in adjs],
    }


@router.post("/{invoice_no:path}/cancel")
async def cancel_invoice(
    invoice_no: str,
    body: CancelInvoiceIn,
    user: CurrentUser = Depends(require_admin),
):
    try:
        return await ops.cancel_invoice(_repo_or_none(), invoice_no, body.reason, user.username)
    except ValueError as e:
        raise HTTPException(400, str(e))
