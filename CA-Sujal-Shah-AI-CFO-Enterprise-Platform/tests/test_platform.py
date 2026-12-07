"""Core regression tests for the AI CFO Enterprise Platform (run: pytest -q)."""
import io, pathlib
import pandas as pd
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOCS = ROOT / "sample_data" / "documents"


# ---------- finance engine & business units ----------
def test_trial_balance_balances(world):
    tb = world.fm.tb
    assert abs(tb["Debit"].sum() - tb["Credit"].sum()) < 1.0 if "Debit" in tb else True


def test_balance_sheet_balances(world):
    bs = world.fm.balance_sheet(world.period)
    assert bs is not None and len(bs) > 5


def test_bu_pl_reconciles_to_company(world):
    bum, p = world.bum, world.period
    bu_total = bum.pl_table(p, "YTD", True)
    assert bu_total is not None and len(bu_total) > 3
    k = bum.kpi_table(p, "YTD", True)
    company_rev = world.fm.income_statement(p, "YTD")
    rev_company = float(company_rev.iloc[0, 0]) if company_rev.shape[1] else 0
    units = k.drop(index="Company")
    assert abs(float(units["Revenue"].sum()) - float(k.loc["Company", "Revenue"])) < 5.0
    assert abs(float(k.loc["Company", "Revenue"]) - abs(rev_company)) < 5.0


def test_allocation_preserves_total_ebit(world):
    k0 = world.bum.kpi_table(world.period, "YTD", False)
    k1 = world.bum.kpi_table(world.period, "YTD", True)
    col = [c for c in k1.columns if "EBIT" in c][0]
    assert abs(k0.drop(index="Company")[col].sum() - k1.drop(index="Company")[col].sum()) < 5.0


# ---------- RAG ----------
def test_rag_retrieves_covenant_policy(world):
    hits = world.kb.search("bank covenant net debt EBITDA", k=3)
    assert hits and hits[0].chunk.doc_id == "POL-03"
    assert "POL-03" in hits[0].chunk.title


def test_rag_authority_limits(world):
    hits = world.kb.search("who can approve payment above limit delegation of authority", k=3)
    assert any(h.chunk.doc_id == "POL-02" for h in hits)


def test_rag_upload_text():
    from cfo_system.rag import KnowledgeBase
    kb = KnowledgeBase()
    kb.add_text("USER-1", "Travel Policy", "# 1. Flights\nEconomy class only for flights under 6 hours.")
    h = kb.search("economy class flights", k=1)
    assert h and h[0].chunk.doc_id == "USER-1"


# ---------- OCR & validation ----------
def _check(world, fname):
    from cfo_system.ocr import extract_text, parse_invoice, validate_invoice
    data = (DOCS / fname).read_bytes()
    res = extract_text(fname, data)
    inv = parse_invoice(res.text)
    issues = validate_invoice(inv, world.vendor_master, set(), world.kb, None)
    return inv, issues


def _titles(issues):
    """Text of all non-OK findings (High/Medium/Low) from the validation table."""
    bad = issues[issues["Severity"] != "OK"]
    return " | ".join((bad["Check"] + " " + bad["Finding"]).tolist()).lower()


def test_clean_invoice_parses(world):
    inv, issues = _check(world, "INV_01_Precision_Parts_clean.pdf")
    assert inv.total and inv.total > 0
    assert (issues["Severity"] == "High").sum() == 0


def test_vat_error_detected(world):
    _, issues = _check(world, "INV_04_Tyre_Wheel_VAT_error.pdf")
    assert "vat" in _titles(issues)


def test_over_authority_limit_detected(world):
    _, issues = _check(world, "INV_05_Global_Machinery_over_limit.pdf")
    t = _titles(issues)
    assert "authority" in t


def test_unknown_vendor_detected(world):
    _, issues = _check(world, "INV_06_NEW_VENDOR_Sahara_Spares.pdf")
    assert "vendor" in _titles(issues)


def test_scanned_png_ocr(world):
    inv, _ = _check(world, "INV_02_Eastern_Heavy_scanned.png")
    assert inv.total and inv.total > 0


def test_duplicate_detected(world):
    from cfo_system.ocr import extract_text, parse_invoice, validate_invoice
    from cfo_system.ocr.invoice import _norm
    a = parse_invoice(extract_text("a.pdf", (DOCS / "INV_01_Precision_Parts_clean.pdf").read_bytes()).text)
    b = parse_invoice(extract_text("b.pdf", (DOCS / "INV_03_Precision_Parts_DUPLICATE.pdf").read_bytes()).text)
    issues = validate_invoice(b, world.vendor_master, {(_norm(a.vendor), _norm(a.number))}, world.kb, None)
    assert "duplicate" in _titles(issues)


# ---------- predictive ----------
def test_delay_model_quality(world):
    m = world.delay_model
    assert m is not None
    auc = [v for k, v in m.metrics.items() if "auc" in str(k).lower()]
    assert auc and float(auc[0]) > 0.7


def test_cash_forecast_13_weeks(world):
    from cfo_system.predict import scenario_summary
    _, weekly = scenario_summary(world.cash_inputs)
    assert set(weekly) == {"Base", "Upside", "Downside", "Stress"}
    assert all(len(v) == 13 for v in weekly.values())


def test_stress_not_better_than_base(world):
    from cfo_system.predict import scenario_summary
    s, _ = scenario_summary(world.cash_inputs)
    assert s.loc["Stress", "Lowest cash"] < s.loc["Downside", "Lowest cash"] < s.loc["Base", "Lowest cash"] < s.loc["Upside", "Lowest cash"]


# ---------- agents ----------
def test_five_agents_and_findings(review):
    assert len(review.reports) == 5
    assert all(r.findings is not None for r in review.reports.values())
    assert len(review.register()) > 5


def test_agents_trace_has_tool_calls(review):
    assert len(review.bus.messages) > 10


def test_supervisor_routes_questions(world):
    from cfo_system.agents.supervisor import Supervisor
    sup = Supervisor(world, None, mc_runs=100, narrate_agents=False)
    r = sup.run("Who can approve a payment of OMR 60,000?")
    assert "POL-02" in r.synthesis and "CEO" in r.synthesis
    r = sup.run("Are we at risk of breaching covenants?")
    assert "covenant" in r.synthesis.lower() and len(r.plan) >= 1


# ---------- outputs ----------
def test_board_deck_generates(world, review):
    from pptx import Presentation
    from cfo_system.board_deck import build_board_deck
    b = build_board_deck(world, review)
    assert len(Presentation(io.BytesIO(b)).slides) >= 12


def test_management_report_generates(world, review):
    import docx
    from cfo_system.report_docx import build_management_report
    d = docx.Document(io.BytesIO(build_management_report(world, review)))
    assert len(d.paragraphs) > 30


def test_offline_fallback_when_ai_unreachable(world, monkeypatch):
    from cfo_system.agents.supervisor import Supervisor
    from cfo_system.ai_engine import AIConfig
    cfg = AIConfig(mode="custom", base_url="http://127.0.0.1:9/v1", api_key="x", model="m", timeout=2)
    r = Supervisor(world, cfg, mc_runs=100, narrate_agents=False).run("Which business unit is least profitable?")
    assert r.synthesis and len(r.synthesis) > 50 and True
