from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from typing import Any, Optional

from openpyxl import Workbook

from app.core.datetime_utils import parse_date, today_kolkata
from app.core.money import D, money_str, round2
from app.sheets.repository import SheetsRepository


def _in_range(d: Optional[date], fd: Optional[date], td: Optional[date]) -> bool:
    if not d:
        return True
    if fd and d < fd:
        return False
    if td and d > td:
        return False
    return True


def build_report(
    repo: SheetsRepository,
    name: str,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
) -> dict[str, Any]:
    fd = parse_date(from_date) if from_date else None
    td = parse_date(to_date) if to_date else None
    name = name.lower().replace("_", "-").replace(" ", "-")

    if name in ("pending-invoices", "pending"):
        return _pending(repo, fd, td)
    if name in ("final-invoices", "final"):
        return _final(repo, fd, td)
    if name in ("unadjusted-receipts", "unadjusted"):
        return _unadjusted(repo, fd, td)
    if name in ("payments-register", "payments"):
        return _payments(repo, fd, td)
    if name in ("cash-bank", "cash-bank-summary", "cash-bank-book"):
        return _cash_bank(repo, fd, td)
    if name in ("sales", "sales-summary", "gst"):
        return _sales(repo, fd, td)
    if name in ("commission", "commission-report"):
        return _commission(repo, fd, td)
    if name in ("item-sales", "items"):
        return _items(repo, fd, td)
    if name in ("guest-ledger", "ledger"):
        return _guest_ledger(repo)
    raise ValueError(f"Unknown report: {name}")


def _pending(repo, fd, td):
    rows = []
    today = today_kolkata()
    for inv in repo.get_invoices():
        if (inv.get("Status") or "") == "Cancelled":
            continue
        ps = inv.get("Payment Status") or ""
        if ps == "Paid":
            continue
        d = parse_date(inv.get("Date", ""))
        if not _in_range(d, fd, td):
            continue
        bal = D(inv.get("Balance") or 0)
        if bal <= 0:
            bal = round2(D(inv.get("Grand Total") or 0) - D(inv.get("Paid/Adjusted") or 0))
        if bal <= 0:
            continue
        ageing = (today - d).days if d else 0
        rows.append({
            "invoice_no": inv.get("Invoice No"),
            "date": inv.get("Date"),
            "guest_name": inv.get("Guest Name"),
            "room_no": inv.get("Room No"),
            "grand_total": inv.get("Grand Total"),
            "paid": inv.get("Paid/Adjusted"),
            "balance": money_str(bal),
            "payment_status": ps,
            "ageing_days": ageing,
        })
    # guest-wise subtotals
    by_guest: dict[str, Decimal] = {}
    for r in rows:
        by_guest[r["guest_name"]] = by_guest.get(r["guest_name"], D(0)) + D(r["balance"])
    return {
        "name": "Pending Invoices",
        "rows": rows,
        "subtotals": {g: money_str(v) for g, v in by_guest.items()},
    }


def _final(repo, fd, td):
    rows = []
    for inv in repo.get_invoices():
        if (inv.get("Payment Status") or "") != "Paid":
            continue
        d = parse_date(inv.get("Date", ""))
        if not _in_range(d, fd, td):
            continue
        rows.append({
            "invoice_no": inv.get("Invoice No"),
            "date": inv.get("Date"),
            "guest_name": inv.get("Guest Name"),
            "grand_total": inv.get("Grand Total"),
            "reference": inv.get("Reference"),
            "taxable": inv.get("Taxable Value"),
        })
    return {"name": "Final Invoices", "rows": rows}


def _unadjusted(repo, fd, td):
    rows = []
    for r in repo.get_receipts():
        if (r.get("Type") or "") == "Refund":
            continue
        d = parse_date(r.get("Date", ""))
        if not _in_range(d, fd, td):
            continue
        un = D(r.get("Unadjusted") or 0)
        if un <= 0:
            un = round2(D(r.get("Total") or 0) - D(r.get("Adjusted") or 0))
        if un <= 0:
            continue
        rows.append({
            "receipt_no": r.get("Receipt No"),
            "date": r.get("Date"),
            "guest_name": r.get("Guest Name"),
            "type": r.get("Type"),
            "total": r.get("Total"),
            "adjusted": r.get("Adjusted"),
            "unadjusted": money_str(un),
        })
    return {"name": "Unadjusted Receipts", "rows": rows}


def _payments(repo, fd, td):
    rows = []
    cash_t = bank_t = D(0)
    for r in repo.get_receipts():
        if (r.get("Type") or "") == "Refund":
            continue
        d = parse_date(r.get("Date", ""))
        if not _in_range(d, fd, td):
            continue
        cash_t += D(r.get("Cash") or 0)
        bank_t += D(r.get("Bank") or 0)
        rows.append({
            "receipt_no": r.get("Receipt No"),
            "date": r.get("Date"),
            "guest_name": r.get("Guest Name"),
            "type": r.get("Type"),
            "cash": r.get("Cash"),
            "bank": r.get("Bank"),
            "bank_mode": r.get("Bank Mode"),
            "total": r.get("Total"),
        })
    return {
        "name": "Payments Register",
        "rows": rows,
        "totals": {"cash": money_str(cash_t), "bank": money_str(bank_t), "total": money_str(cash_t + bank_t)},
    }


def _cash_bank(repo, fd, td):
    by_date: dict[str, dict[str, Decimal]] = {}
    for r in repo.get_receipts():
        d = parse_date(r.get("Date", ""))
        if not _in_range(d, fd, td):
            continue
        key = r.get("Date") or ""
        bucket = by_date.setdefault(key, {"cash_in": D(0), "cash_out": D(0), "bank_in": D(0), "bank_out": D(0)})
        cash = D(r.get("Cash") or 0)
        bank = D(r.get("Bank") or 0)
        if (r.get("Type") or "") == "Refund":
            # refunds stored negative
            if cash < 0:
                bucket["cash_out"] += abs(cash)
            if bank < 0:
                bucket["bank_out"] += abs(bank)
        else:
            bucket["cash_in"] += cash
            bucket["bank_in"] += bank
    rows = [
        {
            "date": k,
            "cash_in": money_str(v["cash_in"]),
            "cash_out": money_str(v["cash_out"]),
            "bank_in": money_str(v["bank_in"]),
            "bank_out": money_str(v["bank_out"]),
        }
        for k, v in sorted(by_date.items(), key=lambda x: parse_date(x[0]) or date.min)
    ]
    return {"name": "Cash & Bank Book", "rows": rows}


def _sales(repo, fd, td):
    by_date: dict[str, dict[str, Decimal]] = {}
    for inv in repo.get_invoices():
        if (inv.get("Status") or "") == "Cancelled":
            continue
        d = parse_date(inv.get("Date", ""))
        if not _in_range(d, fd, td):
            continue
        key = inv.get("Date") or ""
        b = by_date.setdefault(key, {"taxable": D(0), "cgst": D(0), "sgst": D(0), "total": D(0)})
        b["taxable"] += D(inv.get("Taxable Value") or 0)
        b["cgst"] += D(inv.get("CGST") or 0)
        b["sgst"] += D(inv.get("SGST") or 0)
        b["total"] += D(inv.get("Grand Total") or 0)
    rows = [
        {
            "date": k,
            "taxable": money_str(v["taxable"]),
            "cgst": money_str(v["cgst"]),
            "sgst": money_str(v["sgst"]),
            "total": money_str(v["total"]),
        }
        for k, v in sorted(by_date.items(), key=lambda x: parse_date(x[0]) or date.min)
    ]
    return {"name": "Sales / GST Summary", "rows": rows}


def _commission(repo, fd, td):
    by_ref: dict[str, dict[str, Any]] = {}
    rows = []
    for inv in repo.get_invoices():
        if (inv.get("Status") or "") == "Cancelled":
            continue
        ref = (inv.get("Reference") or "").strip()
        if not ref:
            continue
        d = parse_date(inv.get("Date", ""))
        if not _in_range(d, fd, td):
            continue
        taxable = D(inv.get("Taxable Value") or 0)
        comm = D(inv.get("Commission Amt") or 0)
        rows.append({
            "reference": ref,
            "invoice_no": inv.get("Invoice No"),
            "date": inv.get("Date"),
            "taxable": money_str(taxable),
            "commission_pct": inv.get("Commission %"),
            "commission_amt": money_str(comm),
        })
        agg = by_ref.setdefault(ref, {"taxable": D(0), "commission": D(0), "bills": 0})
        agg["taxable"] += taxable
        agg["commission"] += comm
        agg["bills"] += 1
    return {
        "name": "Commission Report",
        "rows": rows,
        "by_reference": {
            k: {"taxable": money_str(v["taxable"]), "commission": money_str(v["commission"]), "bills": v["bills"]}
            for k, v in by_ref.items()
        },
    }


def _items(repo, fd, td):
    inv_dates = {i.get("Invoice No"): parse_date(i.get("Date", "")) for i in repo.get_invoices()}
    by_item: dict[str, dict[str, Any]] = {}
    for it in repo.get_invoice_items():
        if (it.get("Status") or "") == "Cancelled":
            continue
        d = inv_dates.get(it.get("Invoice No"))
        if not _in_range(d, fd, td):
            continue
        code = it.get("Item Code") or ""
        b = by_item.setdefault(code, {
            "item_code": code,
            "item_name": it.get("Item Name"),
            "category": it.get("Category"),
            "qty": D(0),
            "amount": D(0),
        })
        b["qty"] += D(it.get("Qty") or 0)
        b["amount"] += D(it.get("Amount") or 0)
    rows = [
        {
            **{k: v for k, v in b.items() if k not in ("qty", "amount")},
            "qty": money_str(b["qty"]),
            "amount": money_str(b["amount"]),
        }
        for b in sorted(by_item.values(), key=lambda x: -D(x["amount"]))
    ]
    return {"name": "Item-wise Sales", "rows": rows}


def _guest_ledger(repo):
    guests = repo.get_guests()
    invs = repo.get_invoices()
    rcpts = repo.get_receipts()
    rows = []
    for g in guests:
        gid = g.get("Guest ID")
        billed = paid = D(0)
        for inv in invs:
            if inv.get("Guest ID") != gid or (inv.get("Status") or "") == "Cancelled":
                continue
            billed += D(inv.get("Grand Total") or 0)
            paid += D(inv.get("Paid/Adjusted") or 0)
        received = D(0)
        for r in rcpts:
            if r.get("Guest ID") != gid:
                continue
            received += D(r.get("Total") or 0)
        due = round2(billed - paid)
        rows.append({
            "guest_id": gid,
            "guest_name": g.get("Guest Name"),
            "status": g.get("Status"),
            "room_no": g.get("Room No"),
            "billed": money_str(billed),
            "received": money_str(received),
            "due": money_str(due if due > 0 else 0),
            "advance": money_str(-due if due < 0 else max(D(0), received - paid)),
        })
    return {"name": "Guest Ledger", "rows": rows}


def to_xlsx(report: dict[str, Any]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = (report.get("name") or "Report")[:31]
    rows = report.get("rows") or []
    if not rows:
        ws.append(["No data"])
    else:
        headers = list(rows[0].keys())
        ws.append(headers)
        for r in rows:
            ws.append([r.get(h, "") for h in headers])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
