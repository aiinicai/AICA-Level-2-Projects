import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from sss_dmtt import content as C  # noqa: E402
from sss_dmtt import engine as E  # noqa: E402
from sss_dmtt import exporter, loader, rules as R  # noqa: E402

DEMO = os.path.join(os.path.dirname(__file__), "..", "demo_data")


@pytest.fixture(scope="module")
def data():
    ents, grp = loader.load_folder(DEMO)
    return ents, grp


def _grp(res, kind):
    return next(g for g in res.groups if g.kind == kind)


def test_rules_sbie_table():
    assert R.sbie_rates(2025) == (0.096, 0.076)
    assert R.sbie_rates(2033) == (0.05, 0.05)
    assert R.sbie_rates(2029) == (0.082, 0.066)
    assert R.safe_harbour_etr(2025) == 0.16


def test_loader(data):
    ents, grp = data
    assert len(ents) >= 3 and grp is not None
    assert len(grp["jurisdictions"]) == 35
    for e in ents:
        assert e.tb and e.prior_years and e.substance["payroll"] > 0


def test_tb_balances(data):
    for e in data[0]:
        assert abs(sum(r["debit"] for r in e.tb) - sum(r["credit"] for r in e.tb)) < 1


def test_minority_owned_ce(data):
    res = E.compute_all(data[0])
    g = _grp(res, "MOCE")
    assert round(g.globe_income) == 1_534_500      # 1,459,500 + 75,000 penalty; EUR 23k penalty and 0% EXD not adjusted
    assert round(g.sbie) == 350_000
    assert round(g.topup) == 177_675


def test_joint_venture_nil_by_routine_profits(data):
    g = _grp(E.compute_all(data[0]), "JV")
    assert g.topup_pre_sh > 0 and g.safe_harbour_met and g.topup == 0
    assert "routine" in g.safe_harbour_name.lower()


def test_net_main_blend_without_upe(data):
    g = _grp(E.compute_all(data[0]), "MAIN")
    assert round(g.globe_income) == 6_357_000       # NI 5,552,000 + PDE 85,000 + IFA 720,000
    assert round(g.topup) == 259_890


def test_zakat_not_covered_by_default_and_sensitivity(data):
    base, sens = E.zakat_comparison(data[0], E.Settings())
    assert base.total_covered_taxes == 0
    assert sens.total_covered_taxes > 0
    assert sens.total_globe_income > base.total_globe_income


def test_penalty_threshold(data):
    pay = next(e for e in data[0] if "Pay" in e.name)
    er = E.compute_entity(pay, E.Settings())
    notes = {l.code: l for l in er.trail}
    assert notes["6600"].adjustment == 75_000
    assert notes["6610"].adjustment == 0 and "Below" in notes["6610"].note
    assert notes["4500"].adjustment == 0        # EXD at 0%


def test_readiness_scoring(data):
    res = E.compute_all(data[0])
    st = {"Pass": 1, "Warn": .5, "Fail": 0}
    exp = sum(st[c["status"]] for c in res.readiness) / len(res.readiness) * 100
    assert abs(res.readiness_pct - exp) < 1e-9


def test_scenarios(data):
    s = E.Settings()
    base = E.compute_all(data[0], s).total_topup
    nosbie = E.compute_all(data[0], E.Settings(apply_sbie=False)).total_topup
    up = E.compute_all(data[0], E.Settings(income_pct=115)).total_topup
    assert nosbie > base and up > base


def test_allocation_sums_to_topup(data):
    res = E.compute_all(data[0])
    for g in res.groups:
        assert abs(sum(g.allocation.values()) - g.topup) < 1e-6


def test_scope_and_screening(data):
    assert E.scope_test(data[1]["profile"])["in_scope"]
    rows = E.group_screening(data[1]["jurisdictions"], 2.9)
    assert len(rows) == 35


def test_exports(tmp_path, data):
    res = E.compute_all(data[0])
    ctx = C.Context(res, data[1])
    saved, errors = exporter.export(ctx, str(tmp_path))
    assert not errors and len(saved) == 3 and all(os.path.getsize(p) > 5000 for p in saved)
    saved, errors = exporter.export(ctx, str(tmp_path), what="masterfile")
    assert not errors and len(saved) == 2


def test_blank_template_roundtrip(tmp_path):
    p = str(tmp_path / "t.xlsx")
    loader.write_blank_template(p)
    e = loader.load_entity(p)
    assert e.profile.get("Entity Name", "") == ""
