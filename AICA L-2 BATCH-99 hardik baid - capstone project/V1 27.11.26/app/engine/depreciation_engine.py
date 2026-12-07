"""Fixed Asset Register & Depreciation calculation engine (SLM / WDV) for Note 11 and Note 25."""
from decimal import Decimal
from typing import Any
from app.utils.decimal_utils import ZERO, round_amt, to_decimal


def calculate_asset_depreciation(asset: dict[str, Any]) -> dict[str, Decimal]:
    """
    Calculate closing gross block, current year depreciation, closing accumulated depreciation,
    and closing net block for a single fixed asset using exact Decimal arithmetic.
    Does not impose Companies Act rates on non-corporate entities.
    """
    open_gb = to_decimal(asset.get("opening_gross_block"))
    additions = to_decimal(asset.get("additions"))
    disposals = to_decimal(asset.get("disposals"))
    adjustments = to_decimal(asset.get("adjustments"))
    closing_gb = open_gb + additions - disposals + adjustments

    open_acc_dep = to_decimal(asset.get("opening_acc_dep"))
    dep_on_disposals = to_decimal(asset.get("dep_on_disposals"))
    method = str(asset.get("dep_method", "WDV")).upper()
    rate = to_decimal(asset.get("dep_rate"))
    useful_life = to_decimal(asset.get("useful_life"))
    is_manual = bool(asset.get("is_manual_override"))
    is_cwip = bool(asset.get("is_cwip"))

    if is_cwip or "LAND" in str(asset.get("asset_class", "")).upper():
        cy_dep = ZERO
    elif is_manual:
        cy_dep = to_decimal(asset.get("current_year_dep"))
    else:
        dep_base_gb = max(ZERO, open_gb + additions - disposals + adjustments)
        if method == "SLM":
            if rate > ZERO:
                cy_dep = round_amt(dep_base_gb * rate / Decimal("100"))
            elif useful_life > ZERO:
                cy_dep = round_amt(dep_base_gb / useful_life)
            else:
                cy_dep = ZERO
        else:  # WDV
            wdv_base = max(ZERO, dep_base_gb - (open_acc_dep - dep_on_disposals))
            if rate > ZERO:
                cy_dep = round_amt(wdv_base * rate / Decimal("100"))
            else:
                cy_dep = ZERO

        # Cap depreciation so accumulated depreciation never exceeds gross block
        max_allowed = max(ZERO, closing_gb - (open_acc_dep - dep_on_disposals))
        if cy_dep > max_allowed:
            cy_dep = max_allowed

    closing_acc_dep = open_acc_dep - dep_on_disposals + cy_dep
    closing_net_block = closing_gb - closing_acc_dep

    return {
        "opening_gross_block": open_gb,
        "additions": additions,
        "disposals": disposals,
        "adjustments": adjustments,
        "closing_gross_block": closing_gb,
        "opening_acc_dep": open_acc_dep,
        "current_year_dep": cy_dep,
        "dep_on_disposals": dep_on_disposals,
        "closing_acc_dep": closing_acc_dep,
        "closing_net_block": closing_net_block,
        "prev_net_block": to_decimal(asset.get("prev_net_block")),
    }


def compute_note11_schedule(assets: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate Fixed Asset Register into Note 11 Tangible, Intangible, CWIP, and IAUD schedules."""
    tangible_by_class: dict[str, dict[str, Decimal]] = {}
    intangible_by_class: dict[str, dict[str, Decimal]] = {}
    cwip_total = ZERO
    iaud_total = ZERO
    tangible_dep_total = ZERO
    intangible_dep_total = ZERO

    def _empty_row() -> dict[str, Decimal]:
        return {
            "opening_gross_block": ZERO,
            "additions": ZERO,
            "disposals": ZERO,
            "adjustments": ZERO,
            "closing_gross_block": ZERO,
            "opening_acc_dep": ZERO,
            "current_year_dep": ZERO,
            "dep_on_disposals": ZERO,
            "closing_acc_dep": ZERO,
            "closing_net_block": ZERO,
            "prev_net_block": ZERO,
        }

    for a in assets:
        calc = calculate_asset_depreciation(a)
        cls = a.get("asset_class", "Other Tangible Assets")
        nature = a.get("asset_nature", "Tangible")
        is_cwip = bool(a.get("is_cwip"))

        if is_cwip:
            if nature == "Intangible":
                iaud_total += calc["closing_net_block"]
            else:
                cwip_total += calc["closing_net_block"]
            continue

        bucket = intangible_by_class if nature == "Intangible" else tangible_by_class
        if cls not in bucket:
            bucket[cls] = _empty_row()
        for k, v in calc.items():
            bucket[cls][k] += v

        if nature == "Intangible":
            intangible_dep_total += calc["current_year_dep"]
        else:
            tangible_dep_total += calc["current_year_dep"]

    tangible_totals = _empty_row()
    for row in tangible_by_class.values():
        for k, v in row.items():
            tangible_totals[k] += v

    intangible_totals = _empty_row()
    for row in intangible_by_class.values():
        for k, v in row.items():
            intangible_totals[k] += v

    return {
        "tangible_by_class": tangible_by_class,
        "tangible_totals": tangible_totals,
        "intangible_by_class": intangible_by_class,
        "intangible_totals": intangible_totals,
        "cwip_total": cwip_total,
        "iaud_total": iaud_total,
        "tangible_dep_total": tangible_dep_total,
        "intangible_dep_total": intangible_dep_total,
        "total_depreciation": tangible_dep_total + intangible_dep_total,
    }
