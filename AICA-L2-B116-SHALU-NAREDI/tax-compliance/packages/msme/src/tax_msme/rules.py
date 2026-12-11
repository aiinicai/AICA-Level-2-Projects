from __future__ import annotations

from datetime import date
from typing import Any

from tax_msme.models import MsmeCategory, Vendor


def threshold_days_for_vendor(vendor: Vendor | None, client_settings: dict[str, Any]) -> int:
    policy = client_settings.get("msme_policy", "default")
    if policy == "goods_15_services_45":
        if vendor and vendor.category == MsmeCategory.micro:
            return int(client_settings.get("micro_threshold_days", 15))
        return int(client_settings.get("default_threshold_days", 45))
    return int(client_settings.get("default_threshold_days", 45))


def compute_days_overdue(
    row: dict[str, Any],
    as_of: date,
    basis: str = "due_date",
) -> int:
    if row.get("age_days") is not None:
        return max(0, int(row["age_days"]))
    ref: date | None = None
    if basis == "invoice_date":
        ref = row.get("invoice_date")
    else:
        ref = row.get("due_date") or row.get("invoice_date")
    if not ref:
        return 0
    return max(0, (as_of - ref).days)


def indicative_disallowance(outstanding: float, tax_rate: float = 0.309) -> float:
    """Indicative modeling only—not legal advice."""
    return round(outstanding * tax_rate, 2)


def analyze_exposure(
    payable_rows: list[dict[str, Any]],
    vendor_by_id: dict[str, Vendor],
    client_settings: dict[str, Any],
    as_of: date | None = None,
) -> list[dict[str, Any]]:
    as_of = as_of or date.today()
    basis = client_settings.get("overdue_basis", "due_date")
    tax_rate = float(client_settings.get("indicative_tax_rate", 0.309))
    exposures: list[dict[str, Any]] = []

    for row in payable_rows:
        if row.get("outstanding", 0) <= 0:
            continue
        vid = row.get("vendor_id")
        vendor = vendor_by_id.get(str(vid)) if vid else None
        if not vendor or not vendor.is_msme:
            continue
        if vendor.category not in (MsmeCategory.micro, MsmeCategory.small):
            continue
        days = compute_days_overdue(row, as_of, basis)
        threshold = threshold_days_for_vendor(vendor, client_settings)
        if days <= threshold:
            continue
        exposures.append(
            {
                "payable_line_id": row.get("id"),
                "vendor_id": vendor.id,
                "days_overdue": days,
                "threshold_days": threshold,
                "rule_key": f"43b_h_{threshold}d",
                "outstanding": row.get("outstanding", 0),
                "indicative_disallowance": indicative_disallowance(
                    float(row.get("outstanding", 0)), tax_rate
                ),
            }
        )
    return exposures