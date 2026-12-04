from decimal import Decimal

from app.services.billing import LineInput, calculate_bill


def test_sample_pos_bill_2048():
    """§5 / §13.1: food 2390 + water 2×20 MRP, 20% discount → grand 2048."""
    # Represent food 2390 as a single GST line for the mandatory case
    lines = [
        LineInput("X01", "Food Bundle", "Test", Decimal("1"), Decimal("2390"), "GST"),
        LineInput("SH15", "Water Bottle", "Shakes & Beverages", Decimal("2"), Decimal("20"), "MRP"),
    ]
    r = calculate_bill(lines, discount_pct=20, cgst_pct="2.5", sgst_pct="2.5")
    assert r.food_sub == Decimal("2390.00")
    assert r.mrp_sub == Decimal("40.00")
    assert r.discount_amt == Decimal("478.00")
    assert r.taxable == Decimal("1912.00")
    assert r.cgst == Decimal("47.80")
    assert r.sgst == Decimal("47.80")
    assert r.net == Decimal("2047.60")
    assert r.round_off == Decimal("0.40")
    assert r.grand_total == Decimal("2048")


def test_discount_not_on_mrp():
    lines = [
        LineInput("A", "Tea", "BF", Decimal("2"), Decimal("50"), "GST"),
        LineInput("B", "Water", "SH", Decimal("1"), Decimal("20"), "MRP"),
    ]
    r = calculate_bill(lines, discount_pct=10)
    assert r.food_sub == Decimal("100.00")
    assert r.discount_amt == Decimal("10.00")
    assert r.mrp_sub == Decimal("20.00")
    assert r.taxable == Decimal("90.00")


def test_flat_discount_capped():
    lines = [LineInput("A", "Tea", "BF", Decimal("1"), Decimal("50"), "GST")]
    r = calculate_bill(lines, discount_flat=100)
    assert r.discount_amt == Decimal("50.00")
    assert r.taxable == Decimal("0.00")
    assert r.grand_total == Decimal("0")


def test_commission_on_taxable():
    lines = [LineInput("A", "Tea", "BF", Decimal("1"), Decimal("100"), "GST")]
    r = calculate_bill(lines, commission_pct=10)
    assert r.taxable == Decimal("100.00")
    assert r.commission_amt == Decimal("10.00")
