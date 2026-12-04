from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.core.datetime_utils import parse_date, today_kolkata, format_date
from app.core.money import D, money_str, round2
from app.core.security import CurrentUser, get_current_user
from app.sheets.repository import get_repo

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("")
def dashboard(
    date: Optional[str] = None,
    from_date: Optional[str] = Query(None, alias="from"),
    to_date: Optional[str] = Query(None, alias="to"),
    user: CurrentUser = Depends(get_current_user),
):
    repo = get_repo()
    if date and not from_date:
        from_date = to_date = date
    fd = parse_date(from_date) if from_date else today_kolkata()
    td = parse_date(to_date) if to_date else fd

    bills = sales = discount = taxable = cgst = sgst = D(0)
    cash = bank = pending = unadj = D(0)
    item_qty: dict[str, dict] = {}

    for inv in repo.get_invoices():
        d = parse_date(inv.get("Date", ""))
        if not d or d < fd or d > td:
            continue
        if (inv.get("Status") or "") == "Cancelled":
            continue
        bills += 1
        sales += D(inv.get("Grand Total") or 0)
        discount += D(inv.get("Discount Amt") or 0)
        taxable += D(inv.get("Taxable Value") or 0)
        cgst += D(inv.get("CGST") or 0)
        sgst += D(inv.get("SGST") or 0)
        bal = D(inv.get("Balance") or 0)
        if bal <= 0:
            bal = round2(D(inv.get("Grand Total") or 0) - D(inv.get("Paid/Adjusted") or 0))
        if bal > 0:
            pending += bal

    for r in repo.get_receipts():
        d = parse_date(r.get("Date", ""))
        if not d or d < fd or d > td:
            continue
        if (r.get("Type") or "") == "Refund":
            cash += D(r.get("Cash") or 0)  # negative
            bank += D(r.get("Bank") or 0)
        else:
            cash += D(r.get("Cash") or 0)
            bank += D(r.get("Bank") or 0)

    # unadjusted is live (not date-filtered for "today advances outstanding")
    for r in repo.get_receipts():
        if (r.get("Type") or "") == "Refund":
            continue
        un = D(r.get("Unadjusted") or 0)
        if un <= 0:
            un = round2(D(r.get("Total") or 0) - D(r.get("Adjusted") or 0))
        if un > 0:
            unadj += un

    inv_nos = {
        inv.get("Invoice No")
        for inv in repo.get_invoices()
        if (inv.get("Status") or "") != "Cancelled"
        and (d := parse_date(inv.get("Date", ""))) and fd <= d <= td
    }
    for it in repo.get_invoice_items():
        if it.get("Invoice No") not in inv_nos:
            continue
        if (it.get("Status") or "") == "Cancelled":
            continue
        name = it.get("Item Name") or it.get("Item Code")
        b = item_qty.setdefault(name, {"name": name, "qty": D(0), "amount": D(0)})
        b["qty"] += D(it.get("Qty") or 0)
        b["amount"] += D(it.get("Amount") or 0)

    top_items = sorted(item_qty.values(), key=lambda x: -x["amount"])[:10]
    return {
        "from": format_date(fd),
        "to": format_date(td),
        "bills_count": int(bills),
        "sales": money_str(sales),
        "discount": money_str(discount),
        "taxable": money_str(taxable),
        "cgst": money_str(cgst),
        "sgst": money_str(sgst),
        "cash_collected": money_str(cash),
        "bank_collected": money_str(bank),
        "total_pending": money_str(pending),
        "total_unadjusted": money_str(unadj),
        "top_items": [
            {"name": t["name"], "qty": money_str(t["qty"]), "amount": money_str(t["amount"])}
            for t in top_items
        ],
    }
