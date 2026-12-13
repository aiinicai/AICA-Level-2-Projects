import io

import numpy as np
import pandas as pd
import pytest
from openpyxl import load_workbook

from business_twin.ai import Decision, extract, provider_json, recommendations
from business_twin.data import SAMPLES, Store, baseline, sample, validate
from business_twin.health import health
from business_twin.model import Assumptions, Opening, change, forecast, summary
from business_twin.report import report
from business_twin.risk import DRIVERS, optimise, simulate, stress
from business_twin.scenarios import compare, presets


@pytest.fixture
def case():
    opening = Opening(cash=400, receivables=100, inventory=40, payables=40,
                      gross_ppe=500, net_ppe=400, debt=200, equity=700)
    a = Assumptions(revenue=300, gross_margin=.5, opex=50, payroll=50, debtor_days=30,
                    creditor_days=15, inventory_days=15, reserve=100, interest_rate=.12,
                    depreciation_rate=.12, repayment=20, capex=100, new_debt=100, tax=.25)
    return opening, a


def test_independent_month_one(case):
    opening, a = case
    r = forecast(opening, a, 12).iloc[0]
    assert r.ebitda == 50
    assert r.interest == 3
    assert r.principal == 20
    assert r.debt == 280
    assert r.depreciation == 6
    assert r.net_ppe == 494
    assert r.wc == 300
    assert r.wc_change == 200
    assert r.profit == 30.75
    assert r.cfo == -163.25
    assert r.cfi == -100
    assert r.cff == 80
    assert r.cash == 216.75
    assert r.assets == r.liabilities_equity == 1085.75


@pytest.mark.parametrize("months", [12, 24, 36])
def test_statements_reconcile(case, months):
    frame = forecast(*case, months)
    np.testing.assert_allclose(frame.assets, frame.liabilities_equity, atol=1e-8)
    np.testing.assert_allclose(frame.cash, frame.opening_cash + frame.cfo + frame.cfi + frame.cff)
    np.testing.assert_allclose(frame.opening_cash.iloc[1:], frame.cash.iloc[:-1])
    assert frame.debt.ge(0).all()


@pytest.mark.parametrize("industry", list(SAMPLES))
def test_sample_balances_health(industry):
    frame = validate(sample(industry), "Linked monthly ledger", 1)
    assert len(frame) == 24
    ratios = health(frame, {}).set_index("Indicator").Value
    year = frame.tail(12)
    assert ratios["Gross profit margin"] == pytest.approx(
        (year.revenue.sum() - year.materials.sum()) / year.revenue.sum())
    assert ratios["Debt/equity"] == pytest.approx(frame.debt.iloc[-1] / frame.equity.iloc[-1])


def test_scenario_positive_profit_and_cash_stress():
    h = sample("Manufacturing")
    opening, base = baseline(h, 1e6, .12, .10, .25, float(h.principal.iloc[-1]))
    a = presets(base, .24)["Working capital crisis"]
    result = compare(opening, {"base": base, "crisis": a}, 12)
    assert result.loc["crisis", "profit"] == result.loc["base", "profit"]
    assert result.loc["crisis", "profit"] > 0
    assert result.loc["crisis", "first_breach"] == 1
    assert result.loc["crisis", "minimum_cash"] < result.loc["base", "minimum_cash"]
    assert recommendations(opening, a, 12)[0]["impact"] > 0


def test_simulation_reproducible(case):
    deviations = {key: config[0] for key, config in DRIVERS.items()}
    args = (*case, 12, 1000, 8, deviations, np.eye(6), 1.25)
    result = simulate(*args)
    assert result["fan"].shape == (12, 5)
    np.testing.assert_array_equal(result["closing"], simulate(*args)["closing"])
    zero = simulate(*case, 12, 1000, 8, dict.fromkeys(DRIVERS, 0.), np.eye(6), 1.25)
    assert zero["expected_cash"] == pytest.approx(forecast(*case).cash.iloc[-1])
    with pytest.raises(ValueError, match="Correlation"):
        simulate(*case, 12, 1000, 8, deviations, -np.eye(6), 1.25)


def test_stress_analytical_boundary(case):
    opening, a = case
    answer = stress(opening, a, 12, {"Additional debtor days": 60.}, "Negative cash", 0)
    assert answer["shocks"]["Additional debtor days"] == pytest.approx(21.675)
    assert stress(opening, a, 12, {"Additional debtor days": 1.}, "Negative cash", 0)["fraction"] is None
    assert stress(opening, change(a, debtor_days=60), 12, {"Additional debtor days": 1.}, "Negative cash", 0)["fraction"] == 0.


def test_optimiser_constraints(case):
    opening, a = case
    a = change(a, debtor_days=54)
    limits = [25., 0., 0., 0., 0., 0., 0.]
    result = optimise(opening, a, 12, limits, 1.25, "Minimise additional funding")
    assert result["frame"].cash.min() >= a.reserve - 1e-6
    assert result["frame"].dscr.dropna().min() >= 1.25
    assert list(result["actions"].values())[0] == pytest.approx(12.325, abs=1e-4)
    assert optimise(opening, a, 12, [0.] * 7, 1.25, "Minimise additional funding") is None


@pytest.mark.parametrize("field,bad", [("cash", 7), ("revenue", None), ("period", "oops"), ("materials", -3)])
def test_import_rejects_bad_rows(field, bad):
    frame = sample("Trading")
    frame.loc[0, field] = bad
    with pytest.raises(ValueError):
        validate(frame, "Linked monthly ledger", 1)


def test_duplicate_and_mixed_unit_rows():
    frame = sample("Trading")
    with pytest.raises(ValueError, match="Duplicate"):
        validate(pd.concat([frame, frame.iloc[:1]]), "Linked monthly ledger", 1)
    frame.loc[1, "cfo"] *= 100_000
    with pytest.raises(ValueError, match="Cash flow"):
        validate(frame, "Linked monthly ledger", 1)


def test_decision_validation_and_consent():
    text = "Investment of Rs. 30 lakh, hire five employees at Rs. 40,000 each and additional monthly sales of Rs. 10 lakh after three months."
    decision = extract("Offline rules", text)
    assert decision.model_dump(exclude_none=True) == {
        "capex": 3e6, "extra_staff": 5, "staff_salary": 40_000., "additional_sales": 1e6, "start_month": 4}
    assert extract("Offline rules", "Consider growth.").capex is None
    with pytest.raises(ValueError):
        Decision.model_validate({"extra_staff": -1, "unexpected": 1})
    with pytest.raises(ValueError, match="Authorise"):
        provider_json("Gemini", "Analyse", {}, False)


def test_store_isolation(tmp_path):
    store = Store(tmp_path / "test.sqlite")
    first, second = [store.save({"name": name}) for name in ["one", "two"]]
    store.put(first, "scenario", "x", {"capex": 9})
    store.save({"name": "edited", "archived": True}, first)
    assert store.profiles()[first]["archived"]
    assert store.records(second, "scenario") == {}
    store.delete(first)
    assert store.profiles() == {second: {"name": "two"}}
    assert store.records(first, "scenario") == {}


def test_reports(case):
    opening, a = case
    frame = forecast(*case)
    profile = {"name": "=SUM(1,2)"}
    args = ("A < B", "Example & Company", profile, a, frame, {})
    assert report("pdf", *args).startswith(b"%PDF")
    assert report("docx", *args).startswith(b"PK")
    book = load_workbook(io.BytesIO(report("xlsx", *args)))
    assert book["Business profile"]["B2"].data_type == "s"
    assert book["Model workings"]["M2"].data_type == "f"
    assert book["Projected Cash Flow"]["I2"].data_type == "f"
