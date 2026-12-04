from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response

from app.core.datetime_utils import parse_date
from app.core.money import D
from app.core.security import CurrentUser, get_current_user
from app.core.sheets_status import sheets_configured
from app.schemas.billing import ReceiptCreateIn, RefundIn
from app.services import local_store, ops
from app.services.pdf import receipt_pdf
from app.sheets.repository import get_repo

router = APIRouter(tags=["receipts"])


def _repo_or_none():
    return get_repo() if sheets_configured() else None


@router.post("/receipts")
async def create_receipt(
    body: ReceiptCreateIn,
    user: CurrentUser = Depends(get_current_user),
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
):
    try:
        return await ops.create_receipt(_repo_or_none(), body, user.username, idempotency_key)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/receipts")
def list_receipts(
    from_date: Optional[str] = Query(None, alias="from"),
    to_date: Optional[str] = Query(None, alias="to"),
    type: Optional[str] = None,
    unadjusted_only: bool = False,
    user: CurrentUser = Depends(get_current_user),
):
    rows = local_store.list_receipts() if not sheets_configured() else get_repo().get_receipts()
    fd = parse_date(from_date) if from_date else None
    td = parse_date(to_date) if to_date else None
    out = []
    for r in rows:
        d = parse_date(r.get("Date", ""))
        if fd and d and d < fd:
            continue
        if td and d and d > td:
            continue
        if type and (r.get("Type") or "").lower() != type.lower():
            continue
        if unadjusted_only and D(r.get("Unadjusted") or 0) <= 0:
            continue
        out.append({k: v for k, v in r.items() if k != "_row"})
    return out


@router.get("/receipts/{receipt_no:path}/pdf")
def get_receipt_pdf(
    receipt_no: str,
    thermal: bool = True,
    user: CurrentUser = Depends(get_current_user),
):
    if sheets_configured():
        repo = get_repo()
        rc = repo.get_receipt(receipt_no)
        if not rc:
            raise HTTPException(404, "Receipt not found")
        settings = repo.get_settings()
        adjs = repo.get_adjustments(receipt_no=receipt_no)
    else:
        rc = local_store.get_receipt(receipt_no)
        if not rc:
            raise HTTPException(404, "Receipt not found")
        settings = local_store.load_settings()
        adjs = local_store.list_adjustments(receipt_no=receipt_no)
    try:
        pdf_bytes = receipt_pdf({
            "settings": settings,
            "receipt": rc,
            "adjustments": adjs,
        }, thermal=thermal)
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{receipt_no.replace("/", "-")}.pdf"'},
    )


@router.post("/refunds")
async def create_refund(body: RefundIn, user: CurrentUser = Depends(get_current_user)):
    if not sheets_configured():
        raise HTTPException(400, "Refunds require Google Sheets setup")
    try:
        return await ops.create_refund(get_repo(), body, user.username)
    except ValueError as e:
        raise HTTPException(400, str(e))
