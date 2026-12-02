"""Inventory calculation engine per ICAI Guidance Note (Notes 15, 21, 22)."""
from decimal import Decimal
from typing import Any
from app.utils.decimal_utils import ZERO, to_decimal

INVENTORY_CATEGORIES = [
    "Raw Material",
    "Packing Material",
    "Other Materials",
    "Work-in-Progress",
    "Finished Goods",
    "Stock-in-Trade",
    "Stores and Spares",
    "Loose Tools",
    "Other Inventories",
]


def compute_inventory_summary(items: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Compute Cost of Material Consumed (Note 21), Changes in Inventories (Note 22),
    and Closing Inventory (Note 15) using exact Decimal arithmetic.
    """
    by_cat: dict[str, dict[str, Decimal]] = {}
    for cat in INVENTORY_CATEGORIES:
        by_cat[cat] = {
            "opening": ZERO,
            "purchases": ZERO,
            "closing": ZERO,
            "prev_closing": ZERO,
            "goods_in_transit": ZERO,
            "write_down": ZERO,
        }

    for it in items:
        cat = it.get("category", "")
        if cat not in by_cat:
            by_cat[cat] = {
                "opening": ZERO,
                "purchases": ZERO,
                "closing": ZERO,
                "prev_closing": ZERO,
                "goods_in_transit": ZERO,
                "write_down": ZERO,
            }
        by_cat[cat]["opening"] = to_decimal(it.get("opening_value"))
        by_cat[cat]["purchases"] = to_decimal(it.get("purchases_value"))
        by_cat[cat]["closing"] = to_decimal(it.get("closing_value"))
        by_cat[cat]["prev_closing"] = to_decimal(it.get("prev_closing_value"))
        by_cat[cat]["goods_in_transit"] = to_decimal(it.get("goods_in_transit"))
        by_cat[cat]["write_down"] = to_decimal(it.get("write_down_provision"))

    # Note 21: Cost of Material Consumed = Opening + Purchases - Closing
    material_cats = ["Raw Material", "Packing Material", "Other Materials"]
    material_breakdown: dict[str, dict[str, Decimal]] = {}
    total_material_consumed_cy = ZERO
    for mc in material_cats:
        d = by_cat[mc]
        consumed = d["opening"] + d["purchases"] - d["closing"]
        material_breakdown[mc] = {
            "opening": d["opening"],
            "purchases": d["purchases"],
            "closing": d["closing"],
            "consumed": consumed,
        }
        total_material_consumed_cy += consumed

    # Note 22: Changes in Inventories = Opening (FG + WIP + Stock-in-Trade) - Closing (FG + WIP + Stock-in-Trade)
    # Positive value = decrease in inventory (expense); Negative value = increase in inventory (reduction of expense)
    chg_cats = ["Finished Goods", "Work-in-Progress", "Stock-in-Trade"]
    changes_breakdown: dict[str, dict[str, Decimal]] = {}
    total_changes_cy = ZERO
    for cc in chg_cats:
        d = by_cat[cc]
        change = d["opening"] - d["closing"]
        changes_breakdown[cc] = {
            "opening": d["opening"],
            "closing": d["closing"],
            "change": change,
        }
        total_changes_cy += change

    # Note 15: Closing Inventories (net of write-down provision if applicable)
    note15_breakdown: dict[str, dict[str, Decimal]] = {}
    total_closing_cy = ZERO
    total_closing_py = ZERO
    for cat, d in by_cat.items():
        net_closing = d["closing"] - d["write_down"]
        note15_breakdown[cat] = {
            "closing": net_closing,
            "prev_closing": d["prev_closing"],
            "goods_in_transit": d["goods_in_transit"],
        }
        total_closing_cy += net_closing
        total_closing_py += d["prev_closing"]

    return {
        "by_category": by_cat,
        "material_breakdown": material_breakdown,
        "total_material_consumed_cy": total_material_consumed_cy,
        "changes_breakdown": changes_breakdown,
        "total_changes_cy": total_changes_cy,
        "note15_breakdown": note15_breakdown,
        "total_closing_cy": total_closing_cy,
        "total_closing_py": total_closing_py,
    }
