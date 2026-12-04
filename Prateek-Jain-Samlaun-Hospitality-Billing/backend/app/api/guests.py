from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.money import D, money_str, round2
from app.core.security import CurrentUser, get_current_user, require_cashier
from app.core.sheets_status import sheets_configured
from app.schemas.billing import CheckoutIn, GuestIn
from app.services import local_store, ops
from app.sheets.repository import get_repo

router = APIRouter(prefix="/guests", tags=["guests"])


@router.get("/lookup")
def lookup_guest(
    mobile: str = Query(""),
    user: CurrentUser = Depends(get_current_user),
):
    mobile = (mobile or "").strip()
    if not mobile:
        raise HTTPException(400, "mobile required")
    if not sheets_configured():
        g = local_store.find_guest_by_mobile(mobile)
        if not g:
            return None
        return {k: v for k, v in g.items() if k != "_row"}
    want = local_store.normalize_mobile(mobile)
    for g in get_repo().get_guests():
        if local_store.normalize_mobile(g.get("Mobile") or "") == want:
            return {k: v for k, v in g.items() if k != "_row"}
    return None


@router.post("/upsert")
def upsert_guest(body: GuestIn, user: CurrentUser = Depends(get_current_user)):
    """Create or update guest by phone (preferred) or name — auto-save from billing screens."""
    try:
        if not sheets_configured():
            g = local_store.upsert_guest(body.guest_name, body.mobile, body.remarks)
            try:
                from app.services.sheets_mirror import maybe_mirror_async

                maybe_mirror_async()
            except Exception:
                pass
            return g
        # Sheets path: reuse create if missing
        want = local_store.normalize_mobile(body.mobile)
        repo = get_repo()
        if want:
            for g in repo.get_guests():
                if local_store.normalize_mobile(g.get("Mobile") or "") == want:
                    # no update API on sheets — return existing
                    return {k: v for k, v in g.items() if k != "_row"}
        return repo.create_guest({
            "Guest Name": body.guest_name or (f"Guest {want}" if want else "Guest"),
            "Mobile": want,
            "Room No": body.room_no,
            "Status": body.status or "Walk-in",
            "Remarks": body.remarks,
        })
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.patch("/{guest_id}")
def patch_guest(guest_id: str, body: GuestIn, user: CurrentUser = Depends(get_current_user)):
    if sheets_configured():
        raise HTTPException(400, "Guest edit requires local mode")
    g = local_store.update_guest(guest_id, {
        "Guest Name": body.guest_name,
        "Mobile": body.mobile,
        "Remarks": body.remarks,
        "Status": body.status,
    })
    if not g:
        raise HTTPException(404, "Guest not found")
    return g


@router.get("")
def list_guests(
    status: str | None = None,
    user: CurrentUser = Depends(get_current_user),
):
    if not sheets_configured():
        return local_store.list_guests(status=status)

    repo = get_repo()
    guests = repo.get_guests(status=status)
    invs = repo.get_invoices()
    rcpts = repo.get_receipts()
    out = []
    for g in guests:
        gid = g.get("Guest ID")
        due = D(0)
        adv = D(0)
        for inv in invs:
            if inv.get("Guest ID") == gid and (inv.get("Status") or "") != "Cancelled":
                bal = D(inv.get("Balance") or 0)
                if bal <= 0:
                    bal = round2(D(inv.get("Grand Total") or 0) - D(inv.get("Paid/Adjusted") or 0))
                if bal > 0:
                    due += bal
        for r in rcpts:
            if r.get("Guest ID") == gid and (r.get("Type") or "") != "Refund":
                un = D(r.get("Unadjusted") or 0)
                if un <= 0:
                    un = round2(D(r.get("Total") or 0) - D(r.get("Adjusted") or 0))
                if un > 0:
                    adv += un
        out.append({**{k: v for k, v in g.items() if k != "_row"}, "due": money_str(due), "advance": money_str(adv)})
    return out


@router.post("")
def create_guest(body: GuestIn, user: CurrentUser = Depends(get_current_user)):
    data = {
        "Guest Name": body.guest_name,
        "Room No": body.room_no,
        "Mobile": body.mobile,
        "Status": body.status,
        "Remarks": body.remarks,
    }
    if not sheets_configured():
        g = local_store.create_guest(data)
        try:
            from app.services.sheets_mirror import maybe_mirror_async

            maybe_mirror_async()
        except Exception:
            pass
        return g
    return get_repo().create_guest(data)


@router.get("/{guest_id}")
def get_guest(guest_id: str, user: CurrentUser = Depends(get_current_user)):
    if not sheets_configured():
        g = local_store.get_guest(guest_id)
    else:
        g = get_repo().get_guest(guest_id)
    if not g:
        raise HTTPException(404, "Guest not found")
    return {k: v for k, v in g.items() if k != "_row"}


@router.get("/{guest_id}/ledger")
def guest_ledger(guest_id: str, user: CurrentUser = Depends(get_current_user)):
    if not sheets_configured():
        guest = local_store.get_guest(guest_id)
        if not guest:
            raise HTTPException(404, "Guest not found")
        invoices = [i for i in local_store.list_invoices() if i.get("Guest ID") == guest_id]
        receipts = [r for r in local_store.list_receipts() if r.get("Guest ID") == guest_id]
        name = guest.get("Guest Name", "")
        adjustments = [
            a for a in local_store.list_adjustments()
            if a.get("Guest Name") == name
            or any(a.get("Invoice No") == i.get("Invoice No") for i in invoices)
            or any(a.get("Receipt No") == r.get("Receipt No") for r in receipts)
        ]
        return {
            "guest": {k: v for k, v in guest.items() if k != "_row"},
            "invoices": invoices,
            "receipts": receipts,
            "adjustments": adjustments,
            "closing_due": guest.get("due", "0.00"),
            "closing_advance": guest.get("advance", "0.00"),
        }

    repo = get_repo()
    guest = repo.get_guest(guest_id)
    if not guest:
        raise HTTPException(404, "Guest not found")
    invoices = [i for i in repo.get_invoices() if i.get("Guest ID") == guest_id]
    receipts = [r for r in repo.get_receipts() if r.get("Guest ID") == guest_id]
    name = guest.get("Guest Name", "")
    adjustments = [
        a for a in repo.get_adjustments()
        if a.get("Guest Name") == name
        or any(a.get("Invoice No") == i.get("Invoice No") for i in invoices)
        or any(a.get("Receipt No") == r.get("Receipt No") for r in receipts)
    ]
    due = D(0)
    for i in invoices:
        if (i.get("Status") or "") == "Cancelled":
            continue
        bal = D(i.get("Balance") or 0)
        if bal <= 0:
            bal = round2(D(i.get("Grand Total") or 0) - D(i.get("Paid/Adjusted") or 0))
        if bal > 0:
            due += bal
    adv = D(0)
    for r in receipts:
        if (r.get("Type") or "") == "Refund":
            continue
        un = D(r.get("Unadjusted") or 0)
        if un <= 0:
            un = round2(D(r.get("Total") or 0) - D(r.get("Adjusted") or 0))
        if un > 0:
            adv += un
    return {
        "guest": {k: v for k, v in guest.items() if k != "_row"},
        "invoices": [{k: v for k, v in i.items() if k != "_row"} for i in invoices],
        "receipts": [{k: v for k, v in r.items() if k != "_row"} for r in receipts],
        "adjustments": [{k: v for k, v in a.items() if k != "_row"} for a in adjustments],
        "closing_due": money_str(due),
        "closing_advance": money_str(adv),
    }


@router.post("/{guest_id}/checkout")
async def checkout(
    guest_id: str,
    body: CheckoutIn,
    user: CurrentUser = Depends(require_cashier),
):
    if not sheets_configured():
        raise HTTPException(400, "Checkout is not used in this flow — settle from Advance / Pending")
    try:
        return await ops.checkout_guest(
            get_repo(),
            guest_id,
            user.username,
            collect_payment=body.collect_payment,
            refund=body.refund,
            allow_pending=body.allow_pending,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
