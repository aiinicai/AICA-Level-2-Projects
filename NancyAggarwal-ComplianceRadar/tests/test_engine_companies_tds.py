"""Unit tests for Companies Act CSR, Small Company, Income Tax dual sections, and TDS."""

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


def test_csr_trigger_by_net_profit():
    rules, _ = load_rules_for_fy("2025-26")
    client = ClientAssessmentInput(
        entity=EntityProfile(client_name="Profitable Pvt Ltd", constitution="Private Ltd"),
        financials=Financials(
            paid_up_capital=10_000_000,
            net_worth=100_000_000,
            turnover_previous_fy=300_000_000,
            net_profit=60_000_000,  # 6 Cr >= 5 Cr
        ),
    )
    summary = evaluate_assessment(rules, client)
    assert _find(summary, "COMP_CSR_135").status == "Mandatory"


def test_small_company_status():
    rules, _ = load_rules_for_fy("2025-26")
    client = ClientAssessmentInput(
        entity=EntityProfile(client_name="Boutique Pvt Ltd", constitution="Private Ltd"),
        financials=Financials(
            paid_up_capital=5_000_000,       # 50L <= 4 Cr
            turnover_previous_fy=80_000_000, # 8 Cr <= 40 Cr
        ),
    )
    summary = evaluate_assessment(rules, client)
    assert _find(summary, "COMP_SMALL_CO").status == "Voluntary"


def test_tds_thresholds_and_tan_gap():
    rules, _ = load_rules_for_fy("2025-26")
    client = ClientAssessmentInput(
        entity=EntityProfile(client_name="Payor LLP", constitution="LLP"),
        financials=Financials(turnover_previous_fy=150_000_000),  # 15 Cr > 10 Cr
        payments=PaymentsTransactions(
            contractor_annual=250_000,
            professional_fees_annual=120_000,
            purchase_of_goods_annual=6_000_000,
            non_resident_payments_annual=500_000,
        ),
        registrations=ExistingRegistrations(PAN=True, LLP=True, TAN=False),
    )
    summary = evaluate_assessment(rules, client)
    assert _find(summary, "TDS_194C_CONTRACTOR").status == "Mandatory"
    assert _find(summary, "TDS_194J_PROF").status == "Mandatory"
    assert _find(summary, "TDS_194Q_GOODS").status == "Mandatory"
    assert _find(summary, "TDS_195_NONRESIDENT").status == "Mandatory"
    assert "TAN" in summary.registration_gaps


def test_income_tax_dual_sections_for_fy_2026_27():
    rules, _ = load_rules_for_fy("2026-27")
    client = ClientAssessmentInput(
        entity=EntityProfile(
            client_name="Future Corp",
            constitution="Private Ltd",
            financial_year="2026-27",
        ),
        financials=Financials(turnover_current_fy=50_000_000, cash_receipts_pct=10.0),
    )
    summary = evaluate_assessment(rules, client)
    tax_audit = _find(summary, "IT_TAX_AUDIT_44AB")
    assert tax_audit.status == "Mandatory"
    assert tax_audit.provision_old and "44AB" in tax_audit.provision_old
    assert tax_audit.provision_new and "2025" in tax_audit.provision_new
