from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Sequence

from app.core.money import D, round2


@dataclass
class ReceiptBalance:
    receipt_no: str
    guest_id: str
    guest_name: str
    unadjusted: Decimal
    date: str = ""  # DD-MM-YYYY for FIFO sort


@dataclass
class InvoiceBalance:
    invoice_no: str
    guest_id: str
    guest_name: str
    balance: Decimal
    date: str = ""
    status: str = "Active"
    payment_status: str = "Pending"


@dataclass
class Allocation:
    receipt_no: str
    invoice_no: str
    guest_name: str
    amount: Decimal
    method: str  # Payment / Advance Adjusted / Refund


@dataclass
class AllocationResult:
    allocations: list[Allocation] = field(default_factory=list)
    receipt_remaining: dict[str, Decimal] = field(default_factory=dict)
    invoice_remaining: dict[str, Decimal] = field(default_factory=dict)


def _parse_sort_date(s: str) -> tuple:
    """Sort key for DD-MM-YYYY (and fallbacks)."""
    s = (s or "").strip()
    parts = s.replace("/", "-").split("-")
    if len(parts) == 3:
        try:
            if len(parts[0]) == 4:  # YYYY-MM-DD
                return (int(parts[0]), int(parts[1]), int(parts[2]))
            return (int(parts[2]), int(parts[1]), int(parts[0]))  # DD-MM-YYYY
        except ValueError:
            pass
    return (9999, 12, 31)


def fifo_allocate(
    receipts: Sequence[ReceiptBalance],
    invoices: Sequence[InvoiceBalance],
    *,
    method: str = "Advance Adjusted",
) -> AllocationResult:
    """
    Oldest unadjusted receipt → oldest pending bill (§7).
    One receipt can settle many bills; one bill can take many receipts.
    """
    rcpts = sorted(
        [r for r in receipts if D(r.unadjusted) > 0],
        key=lambda r: (_parse_sort_date(r.date), r.receipt_no),
    )
    invs = sorted(
        [
            i for i in invoices
            if D(i.balance) > 0
            and (i.status or "Active").lower() != "cancelled"
            and (i.payment_status or "").lower() != "cancelled"
        ],
        key=lambda i: (_parse_sort_date(i.date), i.invoice_no),
    )

    rc_left = {r.receipt_no: round2(D(r.unadjusted)) for r in rcpts}
    inv_left = {i.invoice_no: round2(D(i.balance)) for i in invs}
    name_by_inv = {i.invoice_no: i.guest_name for i in invs}
    allocations: list[Allocation] = []

    ri = 0
    ii = 0
    while ri < len(rcpts) and ii < len(invs):
        r = rcpts[ri]
        inv = invs[ii]
        left_r = rc_left[r.receipt_no]
        left_i = inv_left[inv.invoice_no]
        if left_r <= 0:
            ri += 1
            continue
        if left_i <= 0:
            ii += 1
            continue
        amt = round2(min(left_r, left_i))
        if amt <= 0:
            break
        allocations.append(
            Allocation(
                receipt_no=r.receipt_no,
                invoice_no=inv.invoice_no,
                guest_name=name_by_inv[inv.invoice_no],
                amount=amt,
                method=method,
            )
        )
        rc_left[r.receipt_no] = round2(left_r - amt)
        inv_left[inv.invoice_no] = round2(left_i - amt)
        if rc_left[r.receipt_no] <= 0:
            ri += 1
        if inv_left[inv.invoice_no] <= 0:
            ii += 1

    return AllocationResult(
        allocations=allocations,
        receipt_remaining=rc_left,
        invoice_remaining=inv_left,
    )


@dataclass
class ManualPair:
    receipt_no: str
    invoice_no: str
    amount: Decimal


def manual_allocate(
    pairs: Sequence[ManualPair],
    receipts: Sequence[ReceiptBalance],
    invoices: Sequence[InvoiceBalance],
    *,
    method: str = "Payment",
) -> AllocationResult:
    """
    Validate manual adjustments: no receipt over-used, no invoice over-paid.
    """
    rc_avail = {r.receipt_no: round2(D(r.unadjusted)) for r in receipts}
    inv_avail = {i.invoice_no: round2(D(i.balance)) for i in invoices}
    name_by_inv = {i.invoice_no: i.guest_name for i in invoices}
    rc_used: dict[str, Decimal] = {k: D(0) for k in rc_avail}
    inv_used: dict[str, Decimal] = {k: D(0) for k in inv_avail}
    allocations: list[Allocation] = []

    for p in pairs:
        amt = round2(D(p.amount))
        if amt <= 0:
            raise ValueError(f"Amount must be positive for {p.receipt_no} → {p.invoice_no}")
        if p.receipt_no not in rc_avail:
            raise ValueError(f"Unknown or empty receipt {p.receipt_no}")
        if p.invoice_no not in inv_avail:
            raise ValueError(f"Unknown or settled invoice {p.invoice_no}")
        if round2(rc_used[p.receipt_no] + amt) > rc_avail[p.receipt_no]:
            raise ValueError(
                f"Receipt {p.receipt_no} over-used: "
                f"need {amt}, available {rc_avail[p.receipt_no] - rc_used[p.receipt_no]}"
            )
        if round2(inv_used[p.invoice_no] + amt) > inv_avail[p.invoice_no]:
            raise ValueError(
                f"Invoice {p.invoice_no} over-paid: "
                f"need {amt}, balance {inv_avail[p.invoice_no] - inv_used[p.invoice_no]}"
            )
        rc_used[p.receipt_no] = round2(rc_used[p.receipt_no] + amt)
        inv_used[p.invoice_no] = round2(inv_used[p.invoice_no] + amt)
        allocations.append(
            Allocation(
                receipt_no=p.receipt_no,
                invoice_no=p.invoice_no,
                guest_name=name_by_inv.get(p.invoice_no, ""),
                amount=amt,
                method=method,
            )
        )

    return AllocationResult(
        allocations=allocations,
        receipt_remaining={k: round2(rc_avail[k] - rc_used.get(k, D(0))) for k in rc_avail},
        invoice_remaining={k: round2(inv_avail[k] - inv_used.get(k, D(0))) for k in inv_avail},
    )


def allocate_payment_to_invoices(
    receipt_no: str,
    guest_name: str,
    amount: Decimal,
    invoices: Sequence[InvoiceBalance],
    *,
    targeted_invoice_nos: Sequence[str] | None = None,
    method: str = "Payment",
) -> list[Allocation]:
    """
    Apply a fresh payment receipt across invoices (FIFO or targeted list).
    Excess is left unallocated (stays as unadjusted on the receipt).
    """
    amount = round2(D(amount))
    if targeted_invoice_nos:
        order = []
        by_no = {i.invoice_no: i for i in invoices}
        for no in targeted_invoice_nos:
            if no in by_no:
                order.append(by_no[no])
    else:
        order = sorted(
            [i for i in invoices if D(i.balance) > 0 and (i.status or "Active").lower() != "cancelled"],
            key=lambda i: (_parse_sort_date(i.date), i.invoice_no),
        )

    left = amount
    out: list[Allocation] = []
    for inv in order:
        if left <= 0:
            break
        bal = round2(D(inv.balance))
        if bal <= 0:
            continue
        take = round2(min(left, bal))
        out.append(
            Allocation(
                receipt_no=receipt_no,
                invoice_no=inv.invoice_no,
                guest_name=guest_name or inv.guest_name,
                amount=take,
                method=method,
            )
        )
        left = round2(left - take)
    return out
