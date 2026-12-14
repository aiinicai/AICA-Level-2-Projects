"""Unit tests for GST threshold edge cases."""

from app.engine import evaluate_assessment, load_rules_for_fy
from app.models import (
    ClientAssessmentInput,
    EntityProfile,
    ExistingRegistrations,
    Financials,
    PaymentsTransactions,
)


def _find(summary, rule_id: str):
    return next(r for r in summary.results if r.rule_id == rule_id)


def test_gst_goods_normal_state_above_40l():
    rules, _ = load_rules_for_fy("2025-26")
    client = ClientAssessmentInput(
        entity=EntityProfile(
            client_name="Alpha Traders",
            constitution="Proprietorship",
            states_of_operation=["Maharashtra"],
            nature_of_business=["Trading"],
        ),
        financials=Financials(aggregate_turnover_gst=4_600_000),
    )
    summary = evaluate_assessment(rules, client)
    assert _find(summary, "GST_REG_NORMAL_GOODS").status == "Mandatory"
    assert "GSTIN" in summary.registration_gaps


def test_gst_goods_normal_state_borderline_38l():
    rules, _ = load_rules_for_fy("2025-26")
    client = ClientAssessmentInput(
        entity=EntityProfile(
            client_name="Borderline Traders",
            constitution="Proprietorship",
            states_of_operation=["Gujarat"],
            nature_of_business=["Trading"],
        ),
        financials=Financials(aggregate_turnover_gst=3_800_000),  # within 10% of 40L
    )
    summary = evaluate_assessment(rules, client)
    res = _find(summary, "GST_REG_NORMAL_GOODS")
    assert res.status == "Review"
    assert "10%" in (res.borderline_reason or "")


def test_gst_services_above_20l():
    rules, _ = load_rules_for_fy("2025-26")
    client = ClientAssessmentInput(
        entity=EntityProfile(
            client_name="Beta Consultants",
            constitution="Partnership",
            states_of_operation=["Karnataka"],
            nature_of_business=["Services"],
        ),
        financials=Financials(aggregate_turnover_gst=2_500_000),
    )
    summary = evaluate_assessment(rules, client)
    assert _find(summary, "GST_REG_SERVICES_NORMAL").status == "Mandatory"


def test_gst_special_category_state_and_interstate():
    rules, _ = load_rules_for_fy("2025-26")
    client = ClientAssessmentInput(
        entity=EntityProfile(
            client_name="NE Crafts",
            constitution="Proprietorship",
            states_of_operation=["Manipur"],
            special_category_state=True,
            nature_of_business=["Trading"],
        ),
        financials=Financials(aggregate_turnover_gst=1_200_000),
        payments=PaymentsTransactions(interstate_supplies=True),
        registrations=ExistingRegistrations(GSTIN=True),
    )
    summary = evaluate_assessment(rules, client)
    assert _find(summary, "GST_REG_SPECIAL_STATE").status == "Mandatory"
    assert _find(summary, "GST_MANDATORY_S24").status == "Mandatory"
    assert "GSTIN" not in summary.registration_gaps
