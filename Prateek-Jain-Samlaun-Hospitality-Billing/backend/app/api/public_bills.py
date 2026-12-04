"""Guest-facing public bill links (no staff login) — used in WhatsApp messages."""
from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Request, Response

from app.core.config import get_settings
from app.core.security import create_public_bill_token, verify_public_bill_token
from app.core.sheets_status import sheets_configured
from app.services import local_store
from app.services.pdf import invoice_pdf
from app.services.temp_shares import create_temp_share, resolve_temp_share
from app.sheets.repository import get_repo

router = APIRouter(prefix="/public", tags=["public"])


def _load_invoice_bundle(invoice_no: str):
    from app.core.config import get_settings as _gs

    if _gs().use_supabase():
        from app.services import supabase_store as store

        inv = store.get_invoice(invoice_no)
        if not inv:
            raise HTTPException(404, "Invoice not found")
        settings = store.load_settings()
        items = store.get_invoice_items(invoice_no)
        adjs = store.list_adjustments(invoice_no=invoice_no)
        return inv, settings, items, adjs

    if sheets_configured():
        repo = get_repo()
        inv = repo.get_invoice(invoice_no)
        if not inv:
            raise HTTPException(404, "Invoice not found")
        return (
            inv,
            repo.get_settings(),
            repo.get_invoice_items(invoice_no),
            repo.get_adjustments(invoice_no=invoice_no),
        )

    inv = local_store.get_invoice(invoice_no)
    if not inv:
        raise HTTPException(404, "Invoice not found")
    return (
        inv,
        local_store.load_settings(),
        local_store.get_invoice_items(invoice_no),
        local_store.list_adjustments(invoice_no=invoice_no),
    )


def _lan_ipv4() -> str:
    """Best-effort LAN IP so phones on Wi‑Fi can open bill links (not localhost)."""
    import socket

    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    return ""


def _public_base(request: Request | None = None) -> str:
    settings = get_settings()
    base = (settings.public_base_url or "").rstrip("/")
    if not base:
        try:
            from app.services import local_store

            base = (local_store.load_settings().get("Public Base URL") or "").rstrip("/")
        except Exception:
            base = ""
    if not base and request is not None:
        origin = (request.headers.get("origin") or "").rstrip("/")
        referer = request.headers.get("referer") or ""
        if origin:
            base = origin
        elif referer:
            parts = referer.split("/", 3)
            if len(parts) >= 3:
                base = f"{parts[0]}//{parts[2]}"
        if not base:
            base = str(request.base_url).rstrip("/")
            if base.endswith(":8000"):
                base = base[:-4] + "5173"
    if not base:
        base = "http://localhost:5173"
    # WhatsApp guests cannot open localhost — swap to LAN IP for local/dev hosts
    if "localhost" in base or "127.0.0.1" in base:
        lan = _lan_ipv4()
        if lan:
            if "://localhost:5173" in base or "://127.0.0.1:5173" in base:
                base = base.replace("localhost", lan).replace("127.0.0.1", lan)
            elif "://localhost:8000" in base or "://127.0.0.1:8000" in base:
                base = f"http://{lan}:5173"
            else:
                base = f"http://{lan}:5173"
    return base.rstrip("/")


def public_bill_url(invoice_no: str, request: Request | None = None) -> str:
    """Absolute guest URL: {base}/i/{invoiceNo}?k={token}."""
    token = create_public_bill_token(invoice_no)
    path = f"/i/{quote(invoice_no, safe='')}?k={quote(token, safe='')}"
    return f"{_public_base(request)}{path}"


def public_pdf_url(invoice_no: str, request: Request | None = None) -> str:
    """Legacy JWT PDF link (invoice in path). Prefer public_temp_pdf_url for WhatsApp."""
    token = create_public_bill_token(invoice_no)
    path = (
        f"/api/public/bills/{quote(invoice_no, safe='')}/pdf"
        f"?k={quote(token, safe='')}&thermal=true"
    )
    return f"{_public_base(request)}{path}"


def public_temp_pdf_url(
    invoice_no: str,
    request: Request | None = None,
    *,
    ttl_hours: float = 1,
) -> str:
    """Opaque 1-hour PDF link: {base}/s/{random} — no invoice number in the URL."""
    token = create_temp_share(invoice_no, ttl_hours=ttl_hours)
    return f"{_public_base(request)}/s/{token}"


def _require_key(invoice_no: str, k: str) -> None:
    if not k or not verify_public_bill_token(k, invoice_no):
        raise HTTPException(403, "Invalid or expired bill link")


@router.get("/bills/{invoice_no:path}")
def get_public_bill(invoice_no: str, k: str = Query("")):
    _require_key(invoice_no, k)
    inv, settings, items, adjs = _load_invoice_bundle(invoice_no)
    return {
        "invoice": {key: val for key, val in inv.items() if key != "_row"},
        "items": [{key: val for key, val in i.items() if key != "_row"} for i in items],
        "adjustments": [{key: val for key, val in a.items() if key != "_row"} for a in adjs],
        "settings": {
            "Business Name": settings.get("Business Name") or "",
            "Bill Title": settings.get("Bill Title") or "",
            "Phone": settings.get("Phone") or "",
            "GSTIN": settings.get("GSTIN") or "",
            "Address": settings.get("Address") or "",
            "Footer": settings.get("Footer") or "Thank You, Please Visit Again",
        },
    }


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
    mobile = inv.get("Mobile") or ""
    return {
        "settings": settings,
        "invoice": inv,
        "items": items,
        "payments": payments,
        "watermark": watermark,
        "guest_mobile": mobile,
        "bill_type": "Dine-in",
    }


@router.get("/bills/{invoice_no:path}/pdf")
def get_public_bill_pdf(
    invoice_no: str,
    k: str = Query(""),
    thermal: bool = Query(True),
):
    _require_key(invoice_no, k)
    inv, settings, items, adjs = _load_invoice_bundle(invoice_no)
    try:
        pdf_bytes = invoice_pdf(_pdf_payload(inv, settings, items, adjs), thermal=thermal)
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    filename = invoice_no.replace("/", "-") + ".pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.get("/s/{token}")
def get_temp_share_pdf(token: str, thermal: bool = Query(True)):
    """Serve invoice PDF for an opaque 1-hour share token (no invoice in URL)."""
    invoice_no = resolve_temp_share(token)
    if not invoice_no:
        raise HTTPException(
            410,
            "This invoice link has expired or is invalid. Ask the restaurant to resend WhatsApp.",
        )
    inv, settings, items, adjs = _load_invoice_bundle(invoice_no)
    try:
        pdf_bytes = invoice_pdf(_pdf_payload(inv, settings, items, adjs), thermal=thermal)
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    filename = invoice_no.replace("/", "-") + ".pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
