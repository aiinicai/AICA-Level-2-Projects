from __future__ import annotations

from decimal import Decimal
from typing import Any, Optional

from app.core.datetime_utils import format_date, format_time, now_kolkata
from app.core.locks import sheet_write_lock
from app.core.money import D, money_str, round2
from app.schemas.billing import (
    InvoiceCreateIn,
    PaymentIn,
    ReceiptCreateIn,
    RefundIn,
)
from app.services.allocation import (
    InvoiceBalance,
    ManualPair,
    ReceiptBalance,
    allocate_payment_to_invoices,
    fifo_allocate,
    manual_allocate,
)
from app.services.billing import LineInput, calculate_bill
from app.services.numbering import next_number
from app.sheets.repository import SheetsRepository


def _settings_tax(settings: dict[str, str]) -> tuple[Decimal, Decimal]:
    return D(settings.get("CGST %", "2.5")), D(settings.get("SGST %", "2.5"))


def _load_settings(repo: SheetsRepository | None = None) -> dict[str, str]:
    from app.core.sheets_status import sheets_configured
    from app.services import local_store

    if not sheets_configured():
        return local_store.load_settings()
    try:
        if repo is None:
            from app.sheets.repository import get_repo
            repo = get_repo()
        return repo.get_settings()
    except Exception:
        return local_store.load_settings()


def preview_invoice(repo: SheetsRepository | None, body: InvoiceCreateIn) -> dict[str, Any]:
    settings = _load_settings(repo)
    cgst_pct, sgst_pct = _settings_tax(settings)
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


def _payment_split(payment: PaymentIn, default_amount: Decimal) -> tuple[Decimal, Decimal, str]:
    """Return cash, bank, bank_mode."""
    mode = payment.mode
    if mode == "Split":
        return round2(D(payment.cash)), round2(D(payment.bank)), payment.bank_mode or "UPI"
    amt = round2(D(payment.amount if payment.amount is not None else default_amount))
    if mode == "Cash":
        return amt, D(0), ""
    bank_mode = mode if mode in ("UPI", "Card", "Bank Transfer") else (payment.bank_mode or "UPI")
    return D(0), amt, bank_mode


def _guest_receipt_balances(repo: SheetsRepository, guest_id: str) -> list[ReceiptBalance]:
    out = []
    for r in repo.get_receipts():
        if r.get("Guest ID") != guest_id:
            continue
        if (r.get("Type") or "") == "Refund":
            continue
        unadj = D(r.get("Unadjusted") or 0)
        if unadj <= 0:
            # formulas may lag; compute from total - adjusted
            unadj = round2(D(r.get("Total") or 0) - D(r.get("Adjusted") or 0))
        if unadj > 0:
            out.append(
                ReceiptBalance(
                    receipt_no=r["Receipt No"],
                    guest_id=guest_id,
                    guest_name=r.get("Guest Name", ""),
                    unadjusted=unadj,
                    date=r.get("Date", ""),
                )
            )
    return out


def _guest_invoice_balances(repo: SheetsRepository, guest_id: str) -> list[InvoiceBalance]:
    out = []
    for inv in repo.get_invoices():
        if inv.get("Guest ID") != guest_id:
            continue
        if (inv.get("Status") or "") == "Cancelled":
            continue
        bal = D(inv.get("Balance") or 0)
        if bal <= 0 and (inv.get("Payment Status") or "") == "Paid":
            continue
        if bal <= 0:
            # compute if formula empty
            bal = round2(D(inv.get("Grand Total") or 0) - D(inv.get("Paid/Adjusted") or 0))
        if bal > 0:
            out.append(
                InvoiceBalance(
                    invoice_no=inv["Invoice No"],
                    guest_id=guest_id,
                    guest_name=inv.get("Guest Name", ""),
                    balance=bal,
                    date=inv.get("Date", ""),
                    status=inv.get("Status", "Active"),
                    payment_status=inv.get("Payment Status", "Pending"),
                )
            )
    return out


def _write_adjustments(repo: SheetsRepository, allocations, by_user: str, method_override: Optional[str] = None) -> list[dict]:
    if not allocations:
        return []
    start_id = repo.next_adj_id()
    start_n = int(start_id[1:])
    now = format_date(now_kolkata())
    rows = []
    written = []
    for i, a in enumerate(allocations):
        adj_id = f"A{start_n + i:05d}"
        method = method_override or a.method
        rows.append([
            adj_id,
            now,
            a.receipt_no,
            a.invoice_no,
            a.guest_name,
            money_str(a.amount),
            method,
            by_user,
        ])
        written.append({
            "adj_id": adj_id,
            "receipt_no": a.receipt_no,
            "invoice_no": a.invoice_no,
            "amount": money_str(a.amount),
            "method": method,
        })
    repo.append_adjustments(rows)
    return written


async def create_invoice(
    repo: SheetsRepository | None,
    body: InvoiceCreateIn,
    username: str,
    idempotency_key: Optional[str] = None,
) -> dict[str, Any]:
    from app.core.sheets_status import sheets_configured

    if not sheets_configured():
        from app.services import local_ops
        if idempotency_key:
            cached = _idem_get(idempotency_key)
            if cached:
                return cached
        out = local_ops.create_invoice(body, username)
        if idempotency_key:
            _idem_set(idempotency_key, out)
        return out

    async with sheet_write_lock():
        if idempotency_key:
            cached = _idem_get(idempotency_key)
            if cached:
                return cached

        settings = _load_settings(repo)
        cgst_pct, sgst_pct = _settings_tax(settings)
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

        all_invs = repo.get_invoices()
        from app.core.config import get_settings as _gs
        from app.core.sheets_status import gas_webapp_ok
        from app.services.numbering import normalize_station_id
        from app.services.sheets_mirror import reserve_invoice_no

        station = normalize_station_id(_gs().station_id)
        # PC single series via Apps Script (requires internet)
        try:
            if gas_webapp_ok():
                inv_no = reserve_invoice_no()
            else:
                raise ValueError("GAS_WEBAPP_URL + GAS_SYNC_SECRET required")
        except Exception as exc:
            raise ValueError(
                "Internet / Sheet sync required to create invoice "
                f"(cannot verify last invoice number). {exc}"
            ) from exc

        now = now_kolkata()
        # Chronological series: cannot date before latest existing invoice
        from app.core.datetime_utils import parse_date as _parse_date, today_kolkata as _today
        inv_date_d = _parse_date((body.date or "").strip()) or _today()
        last = None
        for i in all_invs:
            if (i.get("Status") or "") == "Cancelled":
                continue
            d = _parse_date(i.get("Date") or "")
            if d and (last is None or d > last):
                last = d
        if last and inv_date_d < last:
            raise ValueError(
                f"Cannot create invoice dated {format_date(inv_date_d)}. "
                f"Last invoice is {format_date(last)} — date cannot go backwards in the series."
            )
        if inv_date_d > _today():
            raise ValueError(
                f"Cannot create invoice dated {format_date(inv_date_d)} (future date)."
            )
        inv_date = format_date(inv_date_d)

        guest_id = body.guest_id
        guest_name = body.guest_name
        room_no = body.room_no
        table_no = body.table_no or ""

        if not guest_id and guest_name:
            # walk-in auto guest
            g = repo.create_guest({
                "Guest Name": guest_name or "Walk-in",
                "Room No": room_no,
                "Status": "Walk-in" if not room_no else "In-House",
            })
            guest_id = g["Guest ID"]
            guest_name = g["Guest Name"]
        elif guest_id:
            g = repo.get_guest(guest_id)
            if g:
                guest_name = guest_name or g.get("Guest Name", "")
                room_no = room_no or g.get("Room No", "")

        invoice_row = [
            inv_no,
            inv_date,
            format_time(now),
            guest_id,
            guest_name,
            room_no,
            table_no,
            money_str(result.total_qty),
            money_str(result.food_sub),
            money_str(result.mrp_sub),
            money_str(result.discount_pct),
            money_str(result.discount_amt),
            money_str(result.taxable),
            money_str(result.cgst),
            money_str(result.sgst),
            money_str(result.round_off),
            money_str(result.grand_total),
            body.reference,
            money_str(result.commission_pct),
            money_str(result.commission_amt),
            "Active",
            "",  # Paid/Adjusted formula
            "",  # Balance formula
            "",  # Payment Status formula
            f"{username}@{station}" if station else username,
            "",  # PDF link
        ]
        item_rows = [
            [
                inv_no,
                inv_date,
                guest_name,
                ln["item_code"],
                ln["item_name"],
                ln["category"],
                money_str(ln["qty"]),
                money_str(ln["rate"]),
                money_str(ln["amount"]),
                ln["tax_type"],
                "Active",
            ]
            for ln in result.lines
        ]
        repo.append_invoice_with_items(invoice_row, item_rows)

        payment_info = None
        adjustments = []

        if body.settle == "pay_now" and body.payment:
            payment_info, adjustments = _create_bill_payment(
                repo, guest_id, guest_name, room_no, body.payment,
                result.grand_total, [inv_no], username, rtype="Bill Payment",
            )
        elif body.settle == "adjust_advance" and guest_id:
            rcpts = _guest_receipt_balances(repo, guest_id)
            invs = [
                InvoiceBalance(inv_no, guest_id, guest_name, result.grand_total, format_date(now))
            ]
            alloc = fifo_allocate(rcpts, invs, method="Advance Adjusted")
            adjustments = _write_adjustments(repo, alloc.allocations, username)

        repo.audit(username, "CREATE_INVOICE", inv_no, "", money_str(result.grand_total))

        out = {
            "invoice_no": inv_no,
            "totals": preview_invoice(repo, body),
            "guest_id": guest_id,
            "guest_name": guest_name,
            "room_no": room_no,
            "table_no": table_no,
            "settle": body.settle,
            "payment": payment_info,
            "adjustments": adjustments,
            "bill_type": body.bill_type,
        }
        if idempotency_key:
            _idem_set(idempotency_key, out)
        return out


def _create_bill_payment(
    repo: SheetsRepository,
    guest_id: str,
    guest_name: str,
    room_no: str,
    payment: PaymentIn,
    default_amount: Decimal,
    invoice_nos: list[str],
    username: str,
    rtype: str = "Bill Payment",
) -> tuple[dict, list]:
    settings = repo.get_settings()
    cash, bank, bank_mode = _payment_split(payment, default_amount)
    total = round2(cash + bank)
    prefix = settings.get("Receipt Prefix", "RC")
    existing = [r.get("Receipt No", "") for r in repo.get_receipts()]
    rc_no = next_number(existing, prefix=prefix, kind="receipt")
    now = now_kolkata()
    row = [
        rc_no,
        format_date(now),
        format_time(now),
        guest_id,
        guest_name,
        room_no,
        rtype,
        money_str(cash),
        money_str(bank),
        bank_mode,
        money_str(total),
        payment.remarks,
        username,
        "",
        "",
    ]
    repo.append_receipt(row)

    # Build invoice balances for allocation
    inv_balances = []
    for inv in repo.get_invoices():
        if inv.get("Invoice No") in invoice_nos or (not invoice_nos and inv.get("Guest ID") == guest_id):
            if invoice_nos and inv.get("Invoice No") not in invoice_nos:
                continue
            if (inv.get("Status") or "") == "Cancelled":
                continue
            bal = D(inv.get("Balance") or 0)
            if bal <= 0:
                bal = round2(D(inv.get("Grand Total") or 0) - D(inv.get("Paid/Adjusted") or 0))
            if inv.get("Invoice No") in invoice_nos and bal <= 0:
                # just created – use grand total from sheet
                bal = D(inv.get("Grand Total") or default_amount)
            if bal > 0:
                inv_balances.append(
                    InvoiceBalance(
                        inv["Invoice No"], guest_id, guest_name, bal, inv.get("Date", "")
                    )
                )

    # If brand-new invoice not yet visible with balance, seed it
    if invoice_nos and not any(i.invoice_no in invoice_nos for i in inv_balances):
        for no in invoice_nos:
            inv_balances.append(
                InvoiceBalance(no, guest_id, guest_name, default_amount, format_date(now))
            )

    allocs = allocate_payment_to_invoices(
        rc_no, guest_name, total, inv_balances,
        targeted_invoice_nos=invoice_nos or None,
        method="Payment",
    )
    written = _write_adjustments(repo, allocs, username)
    return {
        "receipt_no": rc_no,
        "cash": money_str(cash),
        "bank": money_str(bank),
        "bank_mode": bank_mode,
        "total": money_str(total),
    }, written


async def create_receipt(
    repo: SheetsRepository | None,
    body: ReceiptCreateIn,
    username: str,
    idempotency_key: Optional[str] = None,
) -> dict[str, Any]:
    from app.core.sheets_status import sheets_configured

    if not sheets_configured():
        from app.services import local_ops
        if idempotency_key:
            cached = _idem_get(idempotency_key)
            if cached:
                return cached
        out = local_ops.create_receipt(body, username)
        if idempotency_key:
            _idem_set(idempotency_key, out)
        return out

    async with sheet_write_lock():
        if idempotency_key:
            cached = _idem_get(idempotency_key)
            if cached:
                return cached

        guest = repo.get_guest(body.guest_id)
        guest_name = body.guest_name or (guest or {}).get("Guest Name", "")
        room_no = body.room_no or (guest or {}).get("Room No", "")
        table_no = body.table_no or ""

        adjustments = []
        if body.adjust_advance_first and body.invoice_nos:
            rcpts = _guest_receipt_balances(repo, body.guest_id)
            invs = [i for i in _guest_invoice_balances(repo, body.guest_id) if i.invoice_no in body.invoice_nos]
            alloc = fifo_allocate(rcpts, invs, method="Advance Adjusted")
            adjustments.extend(_write_adjustments(repo, alloc.allocations, username))

        settings = repo.get_settings()
        # remaining due for targeted invoices after advance adjust
        default_amt = D(body.payment.amount or 0)
        if not default_amt and body.invoice_nos:
            invs = _guest_invoice_balances(repo, body.guest_id)
            default_amt = sum(
                (i.balance for i in invs if i.invoice_no in body.invoice_nos),
                D(0),
            )

        cash, bank, bank_mode = _payment_split(body.payment, default_amt or D(body.payment.cash + body.payment.bank))
        total = round2(cash + bank)
        if total <= 0:
            raise ValueError("Payment amount must be greater than zero")

        prefix = settings.get("Receipt Prefix", "RC")
        existing = [r.get("Receipt No", "") for r in repo.get_receipts()]
        rc_no = next_number(existing, prefix=prefix, kind="receipt")
        now = now_kolkata()
        rc_date = (getattr(body, "date", None) or "").strip() or format_date(now)
        row = [
            rc_no,
            rc_date,
            format_time(now),
            body.guest_id,
            guest_name,
            room_no,
            table_no,
            body.type,
            money_str(cash),
            money_str(bank),
            bank_mode,
            money_str(total),
            body.remarks or body.payment.remarks,
            username,
            "",
            "",
        ]
        repo.append_receipt(row)

        if body.type in ("Bill Payment", "Checkout Payment") or body.invoice_nos:
            invs = _guest_invoice_balances(repo, body.guest_id)
            allocs = allocate_payment_to_invoices(
                rc_no, guest_name, total, invs,
                targeted_invoice_nos=body.invoice_nos or None,
                method="Payment",
            )
            adjustments.extend(_write_adjustments(repo, allocs, username))

        repo.audit(username, "CREATE_RECEIPT", rc_no, "", money_str(total))
        out = {
            "receipt_no": rc_no,
            "cash": money_str(cash),
            "bank": money_str(bank),
            "bank_mode": bank_mode,
            "total": money_str(total),
            "type": body.type,
            "adjustments": adjustments,
        }
        if idempotency_key:
            _idem_set(idempotency_key, out)
        return out


async def auto_adjust(repo: SheetsRepository | None, guest_id: str, username: str) -> dict[str, Any]:
    from app.core.sheets_status import sheets_configured

    if not sheets_configured():
        from app.services import local_ops
        return local_ops.auto_adjust(guest_id, username)

    async with sheet_write_lock():
        rcpts = _guest_receipt_balances(repo, guest_id)
        invs = _guest_invoice_balances(repo, guest_id)
        alloc = fifo_allocate(rcpts, invs, method="Advance Adjusted")
        written = _write_adjustments(repo, alloc.allocations, username)
        repo.audit(username, "AUTO_ADJUST", guest_id, "", str(len(written)))
        return {
            "adjustments": written,
            "receipt_remaining": {k: money_str(v) for k, v in alloc.receipt_remaining.items()},
            "invoice_remaining": {k: money_str(v) for k, v in alloc.invoice_remaining.items()},
        }


async def manual_adjust(repo: SheetsRepository | None, pairs: list[dict], username: str, method: str = "Payment") -> dict:
    from app.core.sheets_status import sheets_configured

    if not sheets_configured():
        from app.services import local_ops
        return local_ops.manual_adjust(pairs, username, method=method)

    async with sheet_write_lock():
        receipt_nos = {p["receipt_no"] for p in pairs}
        invoice_nos = {p["invoice_no"] for p in pairs}
        rcpts = []
        for r in repo.get_receipts():
            if r["Receipt No"] in receipt_nos:
                unadj = D(r.get("Unadjusted") or 0)
                if unadj <= 0:
                    unadj = round2(D(r.get("Total") or 0) - D(r.get("Adjusted") or 0))
                rcpts.append(ReceiptBalance(
                    r["Receipt No"], r.get("Guest ID", ""), r.get("Guest Name", ""), unadj, r.get("Date", "")
                ))
        invs = []
        for inv in repo.get_invoices():
            if inv["Invoice No"] in invoice_nos:
                bal = D(inv.get("Balance") or 0)
                if bal <= 0:
                    bal = round2(D(inv.get("Grand Total") or 0) - D(inv.get("Paid/Adjusted") or 0))
                invs.append(InvoiceBalance(
                    inv["Invoice No"], inv.get("Guest ID", ""), inv.get("Guest Name", ""), bal, inv.get("Date", "")
                ))
        mpairs = [ManualPair(p["receipt_no"], p["invoice_no"], D(p["amount"])) for p in pairs]
        result = manual_allocate(mpairs, rcpts, invs, method=method)
        written = _write_adjustments(repo, result.allocations, username)
        return {"adjustments": written}


async def cancel_invoice(repo: SheetsRepository | None, invoice_no: str, reason: str, username: str) -> dict:
    from app.core.sheets_status import sheets_configured
    from app.services import local_store

    if not sheets_configured():
        inv = local_store.get_invoice(invoice_no)
        if not inv:
            raise ValueError("Invoice not found")
        if (inv.get("Status") or "") == "Cancelled":
            raise ValueError("Already cancelled")
        deleted = local_store.delete_adjustments_for_invoice(invoice_no)
        local_store.cancel_invoice(invoice_no)
        return {"invoice_no": invoice_no, "adjustments_released": deleted, "reason": reason}

    async with sheet_write_lock():
        inv = repo.get_invoice(invoice_no)
        if not inv:
            raise ValueError("Invoice not found")
        if (inv.get("Status") or "") == "Cancelled":
            raise ValueError("Already cancelled")
        deleted = repo.delete_adjustments_for_invoice(invoice_no)
        repo.cancel_invoice_rows(invoice_no)
        repo.audit(username, "CANCEL_INVOICE", invoice_no, inv.get("Status", ""), reason)
        return {"invoice_no": invoice_no, "adjustments_released": deleted, "reason": reason}


def update_invoice_guest(invoice_no: str, guest_name: str, guest_id: str = "", mobile: str = "") -> dict:
    from app.core.sheets_status import sheets_configured
    from app.services import local_store
    from app.sheets.repository import get_repo as _get_repo

    guest_name = (guest_name or "").strip()
    if not guest_name:
        raise ValueError("Guest name required")

    if not sheets_configured():
        return local_store.update_invoice_guest(invoice_no, guest_name, guest_id, mobile)

    repo = _get_repo()
    inv = repo.get_invoice(invoice_no)
    if not inv:
        raise ValueError("Invoice not found")
    if not guest_id:
        g = repo.create_guest({
            "Guest Name": guest_name,
            "Mobile": mobile,
            "Status": "Walk-in",
        })
        guest_id = g["Guest ID"]
        guest_name = g["Guest Name"]
    return repo.update_invoice_guest(invoice_no, guest_id, guest_name)


async def create_refund(repo: SheetsRepository, body: RefundIn, username: str) -> dict:
    async with sheet_write_lock():
        settings = repo.get_settings()
        prefix = settings.get("Refund Prefix", "RF")
        existing = [r.get("Receipt No", "") for r in repo.get_receipts()]
        rf_no = next_number(existing, prefix=prefix, kind="refund")
        now = now_kolkata()
        amt = round2(D(body.amount))
        cash = amt if body.mode == "Cash" else D(0)
        bank = D(0) if body.mode == "Cash" else amt
        bank_mode = "" if body.mode == "Cash" else (body.bank_mode or body.mode)
        # Negative amounts for refund
        row = [
            rf_no,
            format_date(now),
            format_time(now),
            body.guest_id,
            body.guest_name,
            body.room_no,
            "Refund",
            money_str(-cash),
            money_str(-bank),
            bank_mode,
            money_str(-amt),
            body.remarks,
            username,
            "",
            "",
        ]
        repo.append_receipt(row)
        repo.audit(username, "REFUND", rf_no, "", money_str(-amt))
        return {
            "receipt_no": rf_no,
            "total": money_str(-amt),
            "cash": money_str(-cash),
            "bank": money_str(-bank),
        }


async def checkout_guest(
    repo: SheetsRepository,
    guest_id: str,
    username: str,
    collect_payment: Optional[PaymentIn] = None,
    refund: Optional[RefundIn] = None,
    allow_pending: bool = False,
) -> dict:
    async with sheet_write_lock():
        guest = repo.get_guest(guest_id)
        if not guest:
            raise ValueError("Guest not found")

        # Auto-adjust first
        rcpts = _guest_receipt_balances(repo, guest_id)
        invs = _guest_invoice_balances(repo, guest_id)
        alloc = fifo_allocate(rcpts, invs, method="Advance Adjusted")
        adjustments = _write_adjustments(repo, alloc.allocations, username)

        # Recompute balances
        invs2 = _guest_invoice_balances(repo, guest_id)
        rcpts2 = _guest_receipt_balances(repo, guest_id)
        due = round2(sum((i.balance for i in invs2), D(0)))
        excess = round2(sum((r.unadjusted for r in rcpts2), D(0)))

        payment_info = None
        refund_info = None

        if collect_payment and due > 0:
            payment_info, more = _create_bill_payment(
                repo, guest_id, guest.get("Guest Name", ""), guest.get("Room No", ""),
                collect_payment, due, [i.invoice_no for i in invs2], username,
                rtype="Checkout Payment",
            )
            adjustments.extend(more)
            invs2 = _guest_invoice_balances(repo, guest_id)
            due = round2(sum((i.balance for i in invs2), D(0)))

        if refund and excess > 0:
            rf = RefundIn(
                guest_id=guest_id,
                guest_name=guest.get("Guest Name", ""),
                room_no=guest.get("Room No", ""),
                amount=min(D(refund.amount), excess) if refund.amount else excess,
                mode=refund.mode,
                bank_mode=refund.bank_mode,
                remarks=refund.remarks or "Checkout refund",
            )
            # inline refund without nested lock
            settings = repo.get_settings()
            prefix = settings.get("Refund Prefix", "RF")
            existing = [r.get("Receipt No", "") for r in repo.get_receipts()]
            rf_no = next_number(existing, prefix=prefix, kind="refund")
            now = now_kolkata()
            amt = round2(D(rf.amount))
            cash = amt if rf.mode == "Cash" else D(0)
            bank = D(0) if rf.mode == "Cash" else amt
            bank_mode = "" if rf.mode == "Cash" else (rf.bank_mode or rf.mode)
            repo.append_receipt([
                rf_no, format_date(now), format_time(now), guest_id,
                rf.guest_name, rf.room_no, "Refund",
                money_str(-cash), money_str(-bank), bank_mode, money_str(-amt),
                rf.remarks, username, "", "",
            ])
            refund_info = {"receipt_no": rf_no, "total": money_str(-amt)}
            excess = D(0)

        invs_final = _guest_invoice_balances(repo, guest_id)
        due_final = round2(sum((i.balance for i in invs_final), D(0)))
        if due_final > 0 and not allow_pending:
            # still allow with warning flag
            pass

        now = now_kolkata()
        repo.update_guest(guest_id, {
            "Status": "Checked-out",
            "Check-out": format_date(now),
        })
        repo.audit(username, "CHECKOUT", guest_id, guest.get("Status", ""), "Checked-out")
        return {
            "guest_id": guest_id,
            "adjustments": adjustments,
            "payment": payment_info,
            "refund": refund_info,
            "balance_due": money_str(due_final),
            "warning": "Balance still pending" if due_final > 0 else None,
        }


# Simple in-memory idempotency (process lifetime)
_IDEM: dict[str, Any] = {}


def _idem_get(key: str):
    return _IDEM.get(key)


def _idem_set(key: str, value: Any) -> None:
    if len(_IDEM) > 2000:
        _IDEM.clear()
    _IDEM[key] = value
