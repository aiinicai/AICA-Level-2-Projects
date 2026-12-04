"""Invoice/receipt/adjustment flows against local JSON store."""
from __future__ import annotations

from typing import Any, Optional

from app.core.datetime_utils import format_date, format_time, now_kolkata
from app.core.money import D, money_str, round2
from app.schemas.billing import InvoiceCreateIn, PaymentIn, ReceiptCreateIn
from app.services.allocation import (
    InvoiceBalance,
    ManualPair,
    ReceiptBalance,
    allocate_payment_to_invoices,
    fifo_allocate,
    manual_allocate,
)
from app.services.billing import LineInput, calculate_bill
from app.services import local_store as store
from app.services.numbering import normalize_station_id


def _station_id() -> str:
    from app.core.config import get_settings

    return normalize_station_id(get_settings().station_id)


def _created_by(username: str) -> str:
    st = _station_id()
    user = (username or "user").strip()
    return f"{user}@{st}" if st else user


def _settings_tax():
    s = store.load_settings()
    return D(s.get("CGST %", "2.5")), D(s.get("SGST %", "2.5"))


def _payment_split(payment: PaymentIn, default_amount):
    mode = payment.mode
    if mode == "Split":
        return round2(D(payment.cash)), round2(D(payment.bank)), payment.bank_mode or "UPI"
    amt = round2(D(payment.amount if payment.amount is not None else default_amount))
    if mode == "Cash":
        return amt, D(0), ""
    bank_mode = mode if mode in ("UPI", "Card", "Bank Transfer") else (payment.bank_mode or "UPI")
    return D(0), amt, bank_mode


def preview(body: InvoiceCreateIn) -> dict[str, Any]:
    cgst_pct, sgst_pct = _settings_tax()
    lines = [
        LineInput(l.item_code, l.item_name, l.category, l.qty, l.rate, l.tax_type)
        for l in body.lines
    ]
    result = calculate_bill(
        lines,
        cgst_pct=cgst_pct,
        sgst_pct=sgst_pct,
        discount_pct=body.discount_pct,
        discount_flat=body.discount_flat,
        commission_pct=body.commission_pct,
    )
    return {
        "food_sub": money_str(result.food_sub),
        "mrp_sub": money_str(result.mrp_sub),
        "discount_pct": money_str(result.discount_pct),
        "discount_amt": money_str(result.discount_amt),
        "taxable": money_str(result.taxable),
        "cgst": money_str(result.cgst),
        "sgst": money_str(result.sgst),
        "net": money_str(result.net),
        "round_off": money_str(result.round_off),
        "grand_total": money_str(result.grand_total),
        "commission_pct": money_str(result.commission_pct),
        "commission_amt": money_str(result.commission_amt),
        "total_qty": money_str(result.total_qty),
        "lines": [
            {
                **ln,
                "qty": money_str(ln["qty"]),
                "rate": money_str(ln["rate"]),
                "amount": money_str(ln["amount"]),
            }
            for ln in result.lines
        ],
    }


def create_invoice(body: InvoiceCreateIn, username: str) -> dict[str, Any]:
    from app.core.config import get_settings
    from app.core.sheets_status import gas_webapp_ok
    from app.services.sheets_mirror import maybe_mirror_async, reserve_invoice_no

    # Supabase / local: number from store. Sheets mode (legacy): reserve via GAS.
    reserved_no = ""
    if get_settings().use_supabase() or not gas_webapp_ok():
        reserved_no = ""  # append_invoice assigns next number
    else:
        try:
            reserved_no = reserve_invoice_no()
        except Exception as exc:
            raise ValueError(
                "Internet / Sheet sync required to create invoice "
                f"(cannot verify last invoice number). {exc}"
            ) from exc
        if not reserved_no:
            raise ValueError(
                "Internet / Sheet sync required to create invoice "
                "(set GAS_WEBAPP_URL + GAS_SYNC_SECRET and stay online)."
            )

    cgst_pct, sgst_pct = _settings_tax()
    lines = [
        LineInput(l.item_code, l.item_name, l.category, l.qty, l.rate, l.tax_type)
        for l in body.lines
    ]
    result = calculate_bill(
        lines,
        cgst_pct=cgst_pct,
        sgst_pct=sgst_pct,
        discount_pct=body.discount_pct,
        discount_flat=body.discount_flat,
        commission_pct=body.commission_pct,
    )
    now = now_kolkata()
    inv_date = store.resolve_invoice_date(getattr(body, "date", "") or "")
    guest_id = body.guest_id
    guest_name = (body.guest_name or "").strip()
    mobile = (body.mobile or "").strip()
    if (guest_name or mobile) and not guest_id:
        g = store.find_or_create_guest(guest_name, mobile=mobile)
        guest_id = g["Guest ID"]
        guest_name = g["Guest Name"]
    elif guest_id:
        g = store.get_guest(guest_id)
        if g:
            guest_name = guest_name or g.get("Guest Name", "")

    inv = {
        "Invoice No": reserved_no or "",
        "Date": inv_date,
        "Time": format_time(now),
        "Guest ID": guest_id or "",
        "Guest Name": guest_name,
        "Mobile": mobile,
        "Room No": body.room_no or "",
        "Table No": body.table_no or "",
        "Total Qty": money_str(result.total_qty),
        "Sub Total (GST Items)": money_str(result.food_sub),
        "Sub Total (MRP Items)": "0.00",
        "Discount %": money_str(result.discount_pct),
        "Discount Amt": money_str(result.discount_amt),
        "Taxable Value": money_str(result.taxable),
        "CGST": money_str(result.cgst),
        "SGST": money_str(result.sgst),
        "Round Off": money_str(result.round_off),
        "Grand Total": money_str(result.grand_total),
        "Reference": body.reference or "",
        "Commission %": money_str(result.commission_pct),
        "Commission Amt": money_str(result.commission_amt),
        "Status": "Active",
        "Created By": _created_by(username),
        "Station": _station_id(),
        "PDF Link": "",
    }
    items = [
        {
            "Invoice No": "",
            "Date": inv_date,
            "Guest Name": guest_name,
            "Item Code": ln["item_code"],
            "Item Name": ln["item_name"],
            "Category": ln["category"],
            "Qty": money_str(ln["qty"]),
            "Rate": money_str(ln["rate"]),
            "Amount": money_str(ln["amount"]),
            "Tax Type": ln["tax_type"],
            "Status": "Active",
        }
        for ln in result.lines
    ]
    saved = store.append_invoice(inv, items)
    inv_no = saved["Invoice No"]
    adjustments = []
    payment_info = None

    if body.settle == "pay_now" and body.payment:
        payment_info, adjustments = _bill_payment(
            guest_id or "",
            guest_name,
            body.payment,
            result.grand_total,
            [inv_no],
            username,
        )
    elif body.settle == "adjust_advance" and guest_id:
        adjustments = auto_adjust(guest_id, username).get("adjustments", [])

    maybe_mirror_async()
    return {
        "invoice_no": inv_no,
        "totals": preview(body),
        "guest_id": guest_id,
        "guest_name": guest_name,
        "room_no": body.room_no,
        "table_no": body.table_no,
        "settle": body.settle,
        "payment": payment_info,
        "adjustments": adjustments,
        "bill_type": body.bill_type,
    }


def update_invoice(invoice_no: str, body: InvoiceCreateIn, username: str) -> dict[str, Any]:
    from app.services.sheets_mirror import maybe_mirror_async

    existing = store.get_invoice(invoice_no)
    if not existing:
        raise ValueError("Invoice not found")
    if existing.get("Status") == "Cancelled":
        raise ValueError("Cannot edit cancelled invoice")
    if existing.get("Payment Status") == "Paid":
        raise ValueError("Cannot edit a fully paid invoice")

    cgst_pct, sgst_pct = _settings_tax()
    lines = [
        LineInput(l.item_code, l.item_name, l.category, l.qty, l.rate, l.tax_type)
        for l in body.lines
    ]
    result = calculate_bill(
        lines,
        cgst_pct=cgst_pct,
        sgst_pct=sgst_pct,
        discount_pct=body.discount_pct,
        discount_flat=body.discount_flat,
        commission_pct=body.commission_pct,
    )
    guest_id = body.guest_id or existing.get("Guest ID", "")
    guest_name = (body.guest_name or "").strip()
    mobile = (body.mobile or "").strip() or existing.get("Mobile", "")
    if (guest_name or mobile) and not guest_id:
        g = store.find_or_create_guest(guest_name, mobile=mobile)
        guest_id = g["Guest ID"]
        guest_name = g["Guest Name"]
        mobile = mobile or g.get("Mobile", "")
    elif guest_id and not guest_name:
        g = store.get_guest(guest_id)
        if g:
            guest_name = g.get("Guest Name", "")
            mobile = mobile or g.get("Mobile", "")

    fields = {
        "Guest ID": guest_id or "",
        "Guest Name": guest_name,
        "Mobile": mobile,
        "Room No": body.room_no or existing.get("Room No", ""),
        "Table No": body.table_no or existing.get("Table No", ""),
        "Total Qty": money_str(result.total_qty),
        "Sub Total (GST Items)": money_str(result.food_sub),
        "Sub Total (MRP Items)": "0.00",
        "Discount %": money_str(result.discount_pct),
        "Discount Amt": money_str(result.discount_amt),
        "Taxable Value": money_str(result.taxable),
        "CGST": money_str(result.cgst),
        "SGST": money_str(result.sgst),
        "Round Off": money_str(result.round_off),
        "Grand Total": money_str(result.grand_total),
        "Reference": body.reference or existing.get("Reference", ""),
        "Commission %": money_str(result.commission_pct),
        "Commission Amt": money_str(result.commission_amt),
    }
    now = now_kolkata()
    items = [
        {
            "Invoice No": invoice_no,
            "Date": existing.get("Date") or format_date(now),
            "Guest Name": guest_name,
            "Item Code": ln["item_code"],
            "Item Name": ln["item_name"],
            "Category": ln["category"],
            "Qty": money_str(ln["qty"]),
            "Rate": money_str(ln["rate"]),
            "Amount": money_str(ln["amount"]),
            "Tax Type": "GST",
            "Status": "Active",
        }
        for ln in result.lines
    ]
    saved = store.replace_invoice(invoice_no, fields, items)
    maybe_mirror_async()
    return {
        "invoice_no": invoice_no,
        "totals": preview(body),
        "guest_id": guest_id,
        "guest_name": guest_name,
        "invoice": saved,
    }


def _bill_payment(guest_id, guest_name, payment, default_amount, invoice_nos, username, rtype="Bill Payment"):
    cash, bank, bank_mode = _payment_split(payment, default_amount)
    total = round2(cash + bank)
    now = now_kolkata()
    rc = store.append_receipt({
        "Receipt No": "",
        "Date": format_date(now),
        "Time": format_time(now),
        "Guest ID": guest_id,
        "Guest Name": guest_name,
        "Room No": "",
        "Type": rtype,
        "Cash": money_str(cash),
        "Bank": money_str(bank),
        "Bank Mode": bank_mode,
        "Total": money_str(total),
        "Remarks": payment.remarks or "",
        "Received By": username,
    })
    inv_balances = []
    for inv in store.list_invoices():
        if invoice_nos and inv["Invoice No"] not in invoice_nos:
            continue
        if inv.get("Status") == "Cancelled":
            continue
        bal = D(inv.get("Balance") or 0)
        if bal > 0:
            inv_balances.append(
                InvoiceBalance(inv["Invoice No"], guest_id, guest_name, bal, inv.get("Date", ""))
            )
    if invoice_nos and not inv_balances:
        for no in invoice_nos:
            inv_balances.append(InvoiceBalance(no, guest_id, guest_name, D(default_amount), format_date(now)))
    allocs = allocate_payment_to_invoices(
        rc["Receipt No"], guest_name, total, inv_balances,
        targeted_invoice_nos=invoice_nos or None,
        method="Payment",
    )
    written = _write_adj(allocs, username)
    return {
        "receipt_no": rc["Receipt No"],
        "cash": money_str(cash),
        "bank": money_str(bank),
        "bank_mode": bank_mode,
        "total": money_str(total),
    }, written


def _write_adj(allocations, username, method_override=None):
    if not allocations:
        return []
    now = format_date(now_kolkata())
    rows = []
    written = []
    for a in allocations:
        rows.append({
            "Adj ID": "",
            "Date": now,
            "Receipt No": a.receipt_no,
            "Invoice No": a.invoice_no,
            "Guest Name": a.guest_name,
            "Amount": money_str(a.amount),
            "Method": method_override or a.method,
            "By": username,
        })
        written.append({
            "receipt_no": a.receipt_no,
            "invoice_no": a.invoice_no,
            "amount": money_str(a.amount),
            "method": method_override or a.method,
        })
    store.append_adjustments(rows)
    return written


def create_receipt(body: ReceiptCreateIn, username: str) -> dict[str, Any]:
    guest_id = body.guest_id or ""
    guest_name = (body.guest_name or "").strip()
    if guest_id:
        g = store.get_guest(guest_id)
        if g:
            guest_name = guest_name or g.get("Guest Name", "")
    elif guest_name:
        g = store.find_or_create_guest(guest_name)
        guest_id = g["Guest ID"]
        guest_name = g["Guest Name"]
    else:
        raise ValueError("Guest name required")

    adjustments = []
    if body.adjust_advance_first and body.invoice_nos and guest_id:
        adjustments.extend(auto_adjust(guest_id, username).get("adjustments", []))

    default_amt = D(body.payment.amount or 0)
    if not default_amt and body.invoice_nos:
        for inv in store.list_invoices():
            if inv["Invoice No"] in body.invoice_nos:
                default_amt += D(inv.get("Balance") or 0)

    cash, bank, bank_mode = _payment_split(body.payment, default_amt or D(body.payment.cash + body.payment.bank))
    total = round2(cash + bank)
    if total <= 0:
        raise ValueError("Amount must be greater than zero")

    now = now_kolkata()
    rc_date = (body.date or "").strip() or format_date(now)
    rc = store.append_receipt({
        "Receipt No": "",
        "Date": rc_date,
        "Time": format_time(now),
        "Guest ID": guest_id,
        "Guest Name": guest_name,
        "Room No": body.room_no or "",
        "Table No": body.table_no or "",
        "Type": body.type,
        "Cash": money_str(cash),
        "Bank": money_str(bank),
        "Bank Mode": bank_mode,
        "Total": money_str(total),
        "Remarks": body.remarks or body.payment.remarks,
        "Received By": username,
    })

    if body.type in ("Bill Payment", "Checkout Payment") or body.invoice_nos:
        invs = [
            InvoiceBalance(
                i["Invoice No"], guest_id, guest_name, D(i.get("Balance") or 0), i.get("Date", "")
            )
            for i in store.list_invoices()
            if D(i.get("Balance") or 0) > 0 and i.get("Status") != "Cancelled"
            and (not body.invoice_nos or i["Invoice No"] in body.invoice_nos)
            and (i.get("Guest ID") == guest_id or i.get("Guest Name") == guest_name)
        ]
        allocs = allocate_payment_to_invoices(
            rc["Receipt No"], guest_name, total, invs,
            targeted_invoice_nos=body.invoice_nos or None,
            method="Payment",
        )
        adjustments.extend(_write_adj(allocs, username))

    from app.services.sheets_mirror import maybe_mirror_async

    maybe_mirror_async()
    return {
        "receipt_no": rc["Receipt No"],
        "cash": money_str(cash),
        "bank": money_str(bank),
        "bank_mode": bank_mode,
        "total": money_str(total),
        "type": body.type,
        "adjustments": adjustments,
    }


def auto_adjust(guest_id: str, username: str) -> dict[str, Any]:
    guest = store.get_guest(guest_id)
    name = (guest or {}).get("Guest Name", "")
    rcpts = [
        ReceiptBalance(r["Receipt No"], guest_id, name, D(r.get("Unadjusted") or 0), r.get("Date", ""))
        for r in store.list_receipts()
        if r.get("Guest ID") == guest_id and D(r.get("Unadjusted") or 0) > 0 and r.get("Type") != "Refund"
    ]
    invs = [
        InvoiceBalance(i["Invoice No"], guest_id, name, D(i.get("Balance") or 0), i.get("Date", ""))
        for i in store.list_invoices()
        if i.get("Guest ID") == guest_id and D(i.get("Balance") or 0) > 0 and i.get("Status") != "Cancelled"
    ]
    alloc = fifo_allocate(rcpts, invs, method="Advance Adjusted")
    written = _write_adj(alloc.allocations, username)
    return {"adjustments": written}


def manual_adjust(pairs: list[dict], username: str, method: str = "Payment") -> dict:
    from app.services.sheets_mirror import maybe_mirror_async

    receipt_nos = {p["receipt_no"] for p in pairs}
    invoice_nos = {p["invoice_no"] for p in pairs}
    rcpts = [
        ReceiptBalance(r["Receipt No"], r.get("Guest ID", ""), r.get("Guest Name", ""), D(r.get("Unadjusted") or 0), r.get("Date", ""))
        for r in store.list_receipts() if r["Receipt No"] in receipt_nos
    ]
    invs = [
        InvoiceBalance(i["Invoice No"], i.get("Guest ID", ""), i.get("Guest Name", ""), D(i.get("Balance") or 0), i.get("Date", ""))
        for i in store.list_invoices() if i["Invoice No"] in invoice_nos
    ]
    mpairs = [ManualPair(p["receipt_no"], p["invoice_no"], D(p["amount"])) for p in pairs]
    result = manual_allocate(mpairs, rcpts, invs, method=method)
    written = _write_adj(result.allocations, username, method_override=method)
    maybe_mirror_async()
    return {"adjustments": written}
