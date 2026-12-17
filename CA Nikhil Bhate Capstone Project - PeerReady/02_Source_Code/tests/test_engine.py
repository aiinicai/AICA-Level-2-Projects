"""
Automated tests: the engine must find every seeded gap in the sample firm
(answer_key.xlsx) and raise no false positives.  Run:  pytest -v
"""
import datetime as dt
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine import classify_documents, load_config, load_dataset, map_manual, run_assessment, select_sample  # noqa: E402
from engine.assess import findings_frame  # noqa: E402
from engine.report import build_excel, build_word_report  # noqa: E402

DATA = ROOT / "sample_data" / "Demo_Ledgerwise_and_Co"
AS_OF = dt.date(2025, 3, 31)


@pytest.fixture(scope="module")
def ctx():
    ck, rules = load_config()
    ds = load_dataset(DATA)
    mm, _ = map_manual(ds.manual_sections, [i for i in ck["firm_items"] if i["test"] == "manual"])
    types, _ = classify_documents(pd.concat(ds.file_indexes.values()).document.unique())
    return ck, rules, ds, mm, types


def _gaps(result):
    df = findings_frame(result["findings"])
    return set(map(tuple, df[df.status.isin(["Gap", "Partial"])][["scope", "check_id"]].values))


def test_full_scan_matches_answer_key_exactly(ctx):
    ck, rules, ds, mm, types = ctx
    key = pd.read_excel(DATA / "answer_key.xlsx")
    expected = set(zip(key.scope, key.check_id))
    found = _gaps(run_assessment(ds, ck, rules, mm, types, AS_OF, mode="all"))
    assert found - expected == set(), f"False positives: {found - expected}"
    assert expected - found == set(), f"Missed gaps: {expected - found}"


def test_manual_mapping(ctx):
    *_, mm, _ = ctx
    status = {m["id"]: m["status"] for m in mm}
    assert {k for k, v in status.items() if v == "Missing"} == {"B1.05", "B5.03", "B6.01"}
    assert all(v == "Present" for k, v in status.items() if k not in {"B1.05", "B5.03", "B6.01"})


@pytest.mark.parametrize("name,expected", [
    ("EL_202324_countersigned.pdf", "engagement_letter"),
    ("Independent Auditor's Report - signed.pdf", "signed_report"),
    ("Independence confirmation - SR.pdf", "independence_decl"),
    ("Quality reviewer sign-off.pdf", "eqcr"),
    ("PM & OM working.xlsx", "materiality"),
    ("Written representations - management.pdf", "representation_letter"),
    ("Understanding entity & risks.docx", "risk_assessment"),
    ("Trial balance.xlsx", "other"),
])
def test_document_classifier(name, expected):
    assert classify_documents([name])[0][name] == expected


def test_sample_includes_mandatory_and_all_partners(ctx):
    ck, rules, ds, *_ = ctx
    sample, reasons = select_sample(ds.register, rules, 6)
    reg = ds.register.set_index("eng_id")
    mandatory = set(ds.register.query("listed=='Y' or bank_audit=='Y' or eqcr_required=='Y'").eng_id)
    assert mandatory <= set(sample)
    assert set(reg.loc[sample, "partner"]) == set(ds.register.partner)
    assert len(sample) == 6


def test_user_override_changes_result(ctx):
    """Human-in-the-loop: correcting the AI/keyword mapping must flow into the score."""
    ck, rules, ds, mm, types = ctx
    base = run_assessment(ds, ck, rules, mm, types, AS_OF)
    fixed = [dict(m, status="Present") if m["id"] == "B6.01" else m for m in mm]
    after = run_assessment(ds, ck, rules, fixed, types, AS_OF)
    assert after["scores"]["elements"]["B6"] > base["scores"]["elements"]["B6"]
    assert ("FIRM", "B6.01") not in _gaps(after)


def test_parameter_change_flows_through(ctx):
    """Limits come from rules.yaml: raising the tax-audit ceiling clears B2.05."""
    ck, rules, ds, mm, types = ctx
    r2 = {**rules, "audit_ceilings": {**rules["audit_ceilings"],
                                      "tax_audits_per_partner": {**rules["audit_ceilings"]["tax_audits_per_partner"], "value": 70}}}
    assert ("FIRM", "B2.05") not in _gaps(run_assessment(ds, ck, r2, mm, types, AS_OF))


def test_scores_and_band(ctx):
    ck, rules, ds, mm, types = ctx
    sc = run_assessment(ds, ck, rules, mm, types, AS_OF)["scores"]
    assert 0 <= sc["overall"] <= 100
    assert sc["elements"]["B6"] == 0.0          # all three monitoring items fail
    assert sc["band"] == "Not ready"


def test_reports_build(ctx):
    ck, rules, ds, mm, types = ctx
    r = run_assessment(ds, ck, rules, mm, types, AS_OF)
    assert build_word_report(ds, r, ck, rules, "summary")[:2] == b"PK"
    assert build_excel(ds, r)[:2] == b"PK"


def test_invented_quote_is_flagged(ctx, monkeypatch):
    """If the AI 'quotes' text that is not in the manual, the result is flagged for verification."""
    import engine.ai as A
    ck, rules, ds, *_ = ctx
    items = [i for i in ck["firm_items"] if i["id"] in ("B1.01", "B6.01")]
    fake = [{"id": "B1.01", "status": "Present", "section": "1. Introduction",
             "evidence": "This Quality Control Manual sets out the system of quality control"},
            {"id": "B6.01", "status": "Present", "section": "8. Monitoring",
             "evidence": "The firm conducts an annual inspection of completed engagements"}]   # not in manual
    monkeypatch.setattr(A, "ask", lambda *a, **k: fake)
    res = {r["id"]: r for r in A.map_manual_ai(ds.manual_sections, items, {"provider": "gemini", "model": "x"})}
    assert "verify" not in res["B1.01"]["method"]
    assert "quote not found in manual" in res["B6.01"]["method"]


def test_gemini_failure_falls_back(ctx):
    ck, rules, ds, *_ = ctx
    res, warn = map_manual(ds.manual_sections, [i for i in ck["firm_items"] if i["test"] == "manual"],
                           {"provider": "gemini", "api_key": "INVALID", "model": "gemini-2.5-flash"})
    assert warn and "keyword engine used" in warn
    assert {r["id"] for r in res if r["status"] == "Missing"} == {"B1.05", "B5.03", "B6.01"}
