"""Unit tests for EPF, ESI, and Other Labour Laws."""

from app.engine import evaluate_assessment, load_rules_for_fy
from app.models import ClientAssessmentInput, EntityProfile, People


def _find(summary, rule_id: str):
    return next(r for r in summary.results if r.rule_id == rule_id)


def test_epf_and_esi_mandatory():
    rules, _ = load_rules_for_fy("2025-26")
    client = ClientAssessmentInput(
        entity=EntityProfile(client_name="Workforce Co", constitution="Private Ltd"),
        people=People(
            total_employees=25,
            employees_upto_15000=12,
            employees_15001_to_21000=8,
            employees_above_21000=5,
        ),
    )
    summary = evaluate_assessment(rules, client)
    assert _find(summary, "EPF_MANDATORY").status == "Mandatory"
    assert _find(summary, "ESI_MANDATORY").status == "Mandatory"
    assert _find(summary, "LAB_POSH").status == "Mandatory"
    assert "EPF" in summary.registration_gaps
    assert "ESIC" in summary.registration_gaps


def test_epf_borderline_19_employees():
    rules, _ = load_rules_for_fy("2025-26")
    client = ClientAssessmentInput(
        entity=EntityProfile(client_name="Near 20 Co", constitution="Partnership"),
        people=People(
            total_employees=19,  # within 10% of 20 (18..22)
            employees_upto_15000=10,
            employees_above_21000=9,
        ),
    )
    summary = evaluate_assessment(rules, client)
    res = _find(summary, "EPF_MANDATORY")
    assert res.status == "Review"
    assert "10%" in (res.borderline_reason or "")
    assert _find(summary, "EPF_VOLUNTARY").status == "Voluntary"


def test_optional_labour_toggle_off():
    rules, _ = load_rules_for_fy("2025-26")
    client = ClientAssessmentInput(
        entity=EntityProfile(client_name="Toggle Off Co", constitution="Private Ltd"),
        people=People(total_employees=15),
        include_optional_labour=False,
    )
    summary = evaluate_assessment(rules, client)
    assert all(r.act != "Other Labour & State Laws" for r in summary.results)
