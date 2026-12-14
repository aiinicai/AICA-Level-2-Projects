"""Unit tests for missing-input borderline detection and registration gaps."""

from app.engine import evaluate_assessment, get_gap_checklists, load_rules_for_fy
from app.models import ClientAssessmentInput, EntityProfile, ExistingRegistrations, Financials


def _find(summary, rule_id: str):
    return next(r for r in summary.results if r.rule_id == rule_id)


def test_missing_turnover_triggers_review_not_flat_no():
    rules, _ = load_rules_for_fy("2025-26")
    client = ClientAssessmentInput(
        entity=EntityProfile(
            client_name="Missing Turnover Co",
            constitution="Proprietorship",
            nature_of_business=["Trading"],
        ),
        financials=Financials(aggregate_turnover_gst=None, turnover_current_fy=None),
    )
    summary = evaluate_assessment(rules, client)
    res = _find(summary, "GST_REG_NORMAL_GOODS")
    assert res.status == "Review"
    assert "missing" in (res.borderline_reason or "").lower()


def test_registration_gap_checklist_loading():
    rules, _ = load_rules_for_fy("2025-26")
    client = ClientAssessmentInput(
        entity=EntityProfile(
            client_name="Gap Co",
            constitution="Private Ltd",
            nature_of_business=["Services"],
        ),
        financials=Financials(aggregate_turnover_gst=5_000_000),
        registrations=ExistingRegistrations(PAN=True, MCA_ROC=True, GSTIN=False),
    )
    summary = evaluate_assessment(rules, client)
    assert "GSTIN" in summary.registration_gaps
    assert "MCA_ROC" not in summary.registration_gaps
    checklists = get_gap_checklists(summary.registration_gaps)
    gst_cl = next(c for c in checklists if c.registration_ref == "GSTIN")
    docs = gst_cl.get_documents("Private Ltd")
    assert any("MOA" in d for d in docs)
