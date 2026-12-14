"""Unit tests for MSME classification boundaries and 45-day payment rule."""

from app.engine import evaluate_assessment, load_rules_for_fy
from app.models import ClientAssessmentInput, EntityProfile, Financials


def _find(summary, rule_id: str):
    return next(r for r in summary.results if r.rule_id == rule_id)


def test_msme_micro_classification():
    rules, _ = load_rules_for_fy("2025-26")
    client = ClientAssessmentInput(
        entity=EntityProfile(client_name="Micro Mfg", constitution="Proprietorship"),
        financials=Financials(
            investment_plant_machinery=15_000_000,  # 1.5 Cr <= 2.5 Cr
            turnover_current_fy=60_000_000,         # 6 Cr <= 10 Cr
        ),
    )
    summary = evaluate_assessment(rules, client)
    assert _find(summary, "MSME_MICRO").status == "Voluntary"
    assert _find(summary, "MSME_SMALL").status == "Not Applicable"


def test_msme_small_classification_on_turnover_breach():
    rules, _ = load_rules_for_fy("2025-26")
    client = ClientAssessmentInput(
        entity=EntityProfile(client_name="Small Mfg", constitution="Private Ltd"),
        financials=Financials(
            investment_plant_machinery=10_000_000,  # 1 Cr <= 2.5 Cr
            turnover_current_fy=150_000_000,        # 15 Cr > 10 Cr -> pushes to Small
        ),
    )
    summary = evaluate_assessment(rules, client)
    assert _find(summary, "MSME_MICRO").status == "Not Applicable"
    assert _find(summary, "MSME_SMALL").status == "Voluntary"


def test_msme_medium_and_43bh_overdue():
    rules, _ = load_rules_for_fy("2025-26")
    client = ClientAssessmentInput(
        entity=EntityProfile(client_name="Med Ind", constitution="Private Ltd"),
        financials=Financials(
            investment_plant_machinery=400_000_000,  # 40 Cr <= 125 Cr
            turnover_current_fy=1_500_000_000,       # 150 Cr <= 500 Cr
            msme_overdue_amount=850_000,
        ),
    )
    summary = evaluate_assessment(rules, client)
    assert _find(summary, "MSME_MEDIUM").status == "Voluntary"
    assert _find(summary, "MSME_43BH_PAYMENT").status == "Mandatory"
    assert _find(summary, "COMP_MSME1").status == "Mandatory"
