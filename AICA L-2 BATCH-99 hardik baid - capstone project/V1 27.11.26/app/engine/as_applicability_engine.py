"""Accounting Standards Applicability Engine (ICAI 1 April 2024 Criteria)."""
from decimal import Decimal
from typing import Any
from app.models.enums import ACCOUNTING_STANDARDS
from app.utils.decimal_utils import to_decimal

TURNOVER_THRESHOLD_MSME = Decimal("2500000000.00")   # Rs. 250 Crore
BORROWING_THRESHOLD_MSME = Decimal("500000000.00")   # Rs. 50 Crore
TURNOVER_THRESHOLD_LOWER = Decimal("500000000.00")   # Rs. 50 Crore (Level III / lower)
BORROWING_THRESHOLD_LOWER = Decimal("100000000.00")  # Rs. 10 Crore


def assess_msme_status(
    is_listed: bool,
    is_bank_fi_insurance: bool,
    prev_year_turnover: Decimal | str,
    max_prev_year_borrowings: Decimal | str,
    is_holding_or_subsidiary_non_msme: bool,
) -> dict[str, Any]:
    """
    Evaluate ICAI effective 1 April 2024 MSME vs Large Entity criteria.
    Returns classification, eligibility flags, and standard note text.
    """
    turnover = to_decimal(prev_year_turnover)
    borrowings = to_decimal(max_prev_year_borrowings)

    reasons = []
    if is_listed:
        reasons.append("Securities are listed or in the process of listing.")
    if is_bank_fi_insurance:
        reasons.append("Entity is a bank, financial institution, or insurance company.")
    if turnover > TURNOVER_THRESHOLD_MSME:
        reasons.append(f"Previous year turnover ({turnover:,.2f}) exceeds Rs. 250 Crore.")
    if borrowings > BORROWING_THRESHOLD_MSME:
        reasons.append(f"Maximum borrowings ({borrowings:,.2f}) exceed Rs. 50 Crore.")
    if is_holding_or_subsidiary_non_msme:
        reasons.append("Entity is a holding or subsidiary of a non-MSME entity.")

    is_msme = len(reasons) == 0
    lower_eligible = is_msme and turnover <= TURNOVER_THRESHOLD_LOWER and borrowings <= BORROWING_THRESHOLD_LOWER

    if not is_msme:
        classification = "Large Entity (Non-MSME)"
        note_text = "The entity does not qualify as a Micro, Small and Medium Sized Entity (MSME) under the ICAI criteria effective 1 April 2024. All applicable Accounting Standards are complied with in full."
    elif lower_eligible:
        classification = "MSME (Eligible for Lower-Threshold Exemptions)"
        note_text = "The entity is a Micro, Small and Medium Sized Entity (MSME) under the ICAI classification effective 1 April 2024 and has availed applicable exemptions/relaxations as selected in the Accounting Standards checklist."
    else:
        classification = "MSME (Standard Threshold)"
        note_text = "The entity is a Micro, Small and Medium Sized Entity (MSME) under the ICAI classification effective 1 April 2024 and has availed applicable exemptions/relaxations as selected."

    return {
        "is_msme": is_msme,
        "lower_threshold_eligible": lower_eligible,
        "classification_result": classification,
        "disqualifying_reasons": reasons,
        "msme_note_text": note_text,
    }


def get_as_exemptions_info(is_msme: bool, lower_eligible: bool) -> list[dict[str, str]]:
    """Return AS 1-29 checklist with applicability & exemption notes."""
    rows = []
    for code, name in ACCOUNTING_STANDARDS:
        exemption = "Full Compliance"
        if code in ("AS 3", "AS 17") and is_msme:
            exemption = "Exempted for MSME (Optional)"
        elif code in ("AS 15", "AS 19", "AS 20", "AS 28", "AS 29") and is_msme:
            exemption = "Relaxations available for MSME" if lower_eligible else "Partial relaxations"
        elif code in ("AS 21", "AS 23", "AS 25", "AS 27"):
            exemption = "Applicable only if relevant"
        rows.append({"code": code, "name": name, "exemption_info": exemption})
    return rows
