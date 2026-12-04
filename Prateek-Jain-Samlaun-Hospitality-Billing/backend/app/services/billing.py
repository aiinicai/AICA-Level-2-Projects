from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal, Optional, Sequence

from app.core.money import D, round2, round_rupee


@dataclass
class LineInput:
    item_code: str
    item_name: str
    category: str
    qty: Decimal
    rate: Decimal
    tax_type: Literal["GST", "MRP"]


@dataclass
class BillResult:
    food_sub: Decimal
    mrp_sub: Decimal
    discount_pct: Decimal
    discount_amt: Decimal
    taxable: Decimal
    cgst: Decimal
    sgst: Decimal
    net: Decimal
    round_off: Decimal
    grand_total: Decimal
    commission_pct: Decimal
    commission_amt: Decimal
    total_qty: Decimal
    lines: list[dict] = field(default_factory=list)


def calculate_bill(
    lines: Sequence[LineInput],
    *,
    cgst_pct: Decimal | str | float = "2.5",
    sgst_pct: Decimal | str | float = "2.5",
    discount_pct: Decimal | str | float | None = None,
    discount_flat: Decimal | str | float | None = None,
    commission_pct: Decimal | str | float = "0",
) -> BillResult:
    """
    Pure bill calculation (§5).

    food_sub   = Σ qty × rate   (Tax Type = GST)
    mrp_sub    = Σ qty × rate   (Tax Type = MRP)
    discount   = % of food_sub OR flat ₹ (capped at food_sub); not on MRP
    taxable    = food_sub − discount
    cgst/sgst  = round2(taxable × rate%)
    net        = taxable + cgst + sgst + mrp_sub
    grand      = round(net) to nearest rupee; round_off = grand − net
    commission = taxable × reference commission %
    """
    food_sub = D(0)
    mrp_sub = D(0)  # unused — all items taxed at CGST+SGST (5% total)
    total_qty = D(0)
    out_lines: list[dict] = []

    for line in lines:
        qty = D(line.qty)
        rate = D(line.rate)
        amount = round2(qty * rate)
        total_qty += qty
        food_sub += amount
        out_lines.append({
            "item_code": line.item_code,
            "item_name": line.item_name,
            "category": line.category,
            "qty": qty,
            "rate": rate,
            "amount": amount,
            "tax_type": "GST",
        })

    food_sub = round2(food_sub)
    mrp_sub = D(0)

    disc_pct = D(0)
    if discount_flat is not None and D(discount_flat) > 0:
        discount_amt = min(round2(D(discount_flat)), food_sub)
        if food_sub > 0:
            disc_pct = round2(discount_amt / food_sub * D(100))
    elif discount_pct is not None and D(discount_pct) > 0:
        disc_pct = D(discount_pct)
        discount_amt = round2(food_sub * disc_pct / D(100))
        discount_amt = min(discount_amt, food_sub)
    else:
        discount_amt = D(0)

    taxable = round2(food_sub - discount_amt)
    cgst = round2(taxable * D(cgst_pct) / D(100))
    sgst = round2(taxable * D(sgst_pct) / D(100))
    net = round2(taxable + cgst + sgst + mrp_sub)
    grand = round_rupee(net)
    round_off = round2(grand - net)
    comm_pct = D(commission_pct or 0)
    commission_amt = round2(taxable * comm_pct / D(100))

    return BillResult(
        food_sub=food_sub,
        mrp_sub=mrp_sub,
        discount_pct=disc_pct,
        discount_amt=discount_amt,
        taxable=taxable,
        cgst=cgst,
        sgst=sgst,
        net=net,
        round_off=round_off,
        grand_total=grand,
        commission_pct=comm_pct,
        commission_amt=commission_amt,
        total_qty=total_qty,
        lines=out_lines,
    )
