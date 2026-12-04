from decimal import Decimal

from app.services.allocation import (
    InvoiceBalance,
    ManualPair,
    ReceiptBalance,
    allocate_payment_to_invoices,
    fifo_allocate,
    manual_allocate,
)


def test_fifo_acceptance_case_2():
    """
    Advance 1000 + ad-hoc 500; bills 700, 600, 400.
    RC1→I1 700, RC1→I2 300, RC2→I2 300, RC2→I3 200.
    I3 balance 200 Partly Paid; I1 I2 Paid; unadjusted 0.
    """
    receipts = [
        ReceiptBalance("RC1", "G1", "A", Decimal("1000"), "01-04-2026"),
        ReceiptBalance("RC2", "G1", "A", Decimal("500"), "02-04-2026"),
    ]
    invoices = [
        InvoiceBalance("I1", "G1", "A", Decimal("700"), "03-04-2026"),
        InvoiceBalance("I2", "G1", "A", Decimal("600"), "04-04-2026"),
        InvoiceBalance("I3", "G1", "A", Decimal("400"), "05-04-2026"),
    ]
    result = fifo_allocate(receipts, invoices)
    pairs = [(a.receipt_no, a.invoice_no, a.amount) for a in result.allocations]
    assert pairs == [
        ("RC1", "I1", Decimal("700.00")),
        ("RC1", "I2", Decimal("300.00")),
        ("RC2", "I2", Decimal("300.00")),
        ("RC2", "I3", Decimal("200.00")),
    ]
    assert result.invoice_remaining["I1"] == Decimal("0.00")
    assert result.invoice_remaining["I2"] == Decimal("0.00")
    assert result.invoice_remaining["I3"] == Decimal("200.00")
    assert result.receipt_remaining["RC1"] == Decimal("0.00")
    assert result.receipt_remaining["RC2"] == Decimal("0.00")


def test_split_payment_full_settle():
    """§13.3: cash 500 + UPI 1500 against 2000 → one receipt fully allocates."""
    invs = [InvoiceBalance("INV1", "G1", "A", Decimal("2000"), "01-04-2026")]
    allocs = allocate_payment_to_invoices(
        "RC/2026-27/0001", "A", Decimal("2000"), invs, method="Payment"
    )
    assert len(allocs) == 1
    assert allocs[0].amount == Decimal("2000.00")


def test_overpayment_leaves_unadjusted():
    """§13.4: 1000 on 800 bill → bill paid, 200 unallocated on receipt."""
    invs = [InvoiceBalance("INV1", "G1", "A", Decimal("800"), "01-04-2026")]
    allocs = allocate_payment_to_invoices(
        "RC1", "A", Decimal("1000"), invs, method="Payment"
    )
    assert allocs[0].amount == Decimal("800.00")
    allocated = sum(a.amount for a in allocs)
    unadjusted = Decimal("1000") - allocated
    assert unadjusted == Decimal("200")


def test_manual_rejects_overuse():
    receipts = [ReceiptBalance("RC1", "G1", "A", Decimal("100"), "01-04-2026")]
    invoices = [InvoiceBalance("I1", "G1", "A", Decimal("100"), "01-04-2026")]
    try:
        manual_allocate(
            [ManualPair("RC1", "I1", Decimal("150"))],
            receipts,
            invoices,
        )
        assert False, "should have raised"
    except ValueError as e:
        assert "over-used" in str(e).lower() or "over-paid" in str(e).lower() or "available" in str(e).lower()
