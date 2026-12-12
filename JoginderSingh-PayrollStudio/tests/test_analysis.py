from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from core.analytics.bridge import bridge
from core.analytics.compare import (
    GRAINS, compare, compare_by_dimension, compare_components, default_pair, per_head, period_groups,
)
from core.analytics.dashboard import movement
from core.analytics.filters import Filters, apply_filters
from core.analytics.keys import (
    change_bands, movers, population, rate_field, rate_revisions, revision_summary, status_counts,
)
from core.analytics.summaries import HEADCOUNT, headcount
from core.analytics.trend import dimension_trend, growth, trend_table
from core.consolidate import SourceBundle, consolidate
from core.mapping import auto_map
from core.models import CleaningRules
from tests.conftest import as_source


@pytest.fixture(scope="module")
def res(profile, sample_tables):
    rules = CleaningRules(profile_name="payroll")
    st = auto_map(profile, [as_source(i, t) for i, t in enumerate(sample_tables)])
    bundles = [SourceBundle(f"s{i}", t.file_name, t.file_name, t.sheet, t.period_guess.period, t.header_row, t)
               for i, t in enumerate(sample_tables)]
    return consolidate(bundles, st, profile, rules)


# ------------------------------------------------------------- comparison

def test_period_groups(res):
    m = period_groups(res, "Month")
    q = period_groups(res, "Quarter")
    h = period_groups(res, "Half-year")
    fy = period_groups(res, "Financial year")
    assert len(m) == 12 and len(q) == 4 and len(h) == 2 and list(fy) == ["FY 2025-26"]
    assert list(q)[0] == "FY 2025-26 Q1" and len(q["FY 2025-26 Q1"]) == 3
    assert default_pair(q) == ("FY 2025-26 Q3", "FY 2025-26 Q4")
    assert set(GRAINS) == {"Month", "Quarter", "Half-year", "Financial year"}


def test_compare_quarters_rules(res):
    q = period_groups(res, "Quarter")
    a, b = q["FY 2025-26 Q1"], q["FY 2025-26 Q2"]
    c = compare(res, res.data, "Q1", a, "Q2", b, ["GROSSSALARY", "RATEGROSSTOTAL", "GRATUITY"]).measures.set_index("field")
    d = res.data
    assert c.loc["GROSSSALARY", "A"] == pytest.approx(d[d["_period"].isin(a)]["GROSSSALARY"].sum())
    assert c.loc["GROSSSALARY", "basis"] == "total"
    # rate: monthly average, never summed
    monthly = [d[d["_period"] == p]["RATEGROSSTOTAL"].sum() for p in a]
    assert c.loc["RATEGROSSTOTAL", "A"] == pytest.approx(np.mean(monthly))
    assert c.loc["RATEGROSSTOTAL", "basis"] == "monthly average"
    # headcount: monthly average of distinct keys
    assert c.loc[HEADCOUNT, "A"] == pytest.approx(np.mean([headcount(d[d["_period"] == p]) for p in a]))
    assert c.loc["GROSSSALARY", "Change"] == pytest.approx(c.loc["GROSSSALARY", "B"] - c.loc["GROSSSALARY", "A"])


def test_compare_not_in_file_and_unequal(res):
    m = period_groups(res, "Month")
    c = compare(res, res.data, "May-25", m["May-25"], "Q1", period_groups(res, "Quarter")["FY 2025-26 Q1"],
                ["GRATUITY"])
    row = c.measures.set_index("field").loc["GRATUITY"]
    assert np.isnan(row["A"]) and np.isnan(row["Change"])
    assert c.notes  # unequal lengths flagged
    ph = per_head(c)
    assert "GRATUITY" in set(ph["field"])


def test_compare_by_dimension_adds_up(res):
    m = period_groups(res, "Month")
    a, b = m["Feb-26"], m["Mar-26"]
    t = compare_by_dimension(res, res.data, "DEPARTMENT", "GROSSSALARY", a, b, top=4)
    assert len(t) == 4 and t["Value"].iloc[-1].startswith("Others")
    d = res.data
    assert t["A"].sum() == pytest.approx(d[d["_period"].isin(a)]["GROSSSALARY"].sum())
    assert t["Change"].sum() == pytest.approx(t["B"].sum() - t["A"].sum())


def test_compare_components_equal_gross_change(res):
    m = period_groups(res, "Month")
    a, b = m["Apr-25"], m["May-25"]
    comp = compare_components(res, res.data, a, b)
    earn = comp[comp["Group"] == "Earnings"]
    d = res.data
    gross = d[d["_period"].isin(b)]["GROSSSALARY"].sum() - d[d["_period"].isin(a)]["GROSSSALARY"].sum()
    assert earn["Change"].sum() == pytest.approx(gross)
    grat = comp.set_index("field").loc["GRATUITY"]
    assert pd.notna(grat["A"]) and np.isnan(grat["B"])  # not in May file


# ---------------------------------------------------------------- bridge

@pytest.mark.parametrize("measure", ["GROSSSALARY", "NETPAY", "GROSSDED", "RATEGROSSTOTAL", "PAYDAYS"])
@pytest.mark.parametrize("mode", ["drivers", "components"])
def test_bridge_closes_every_month(res, profile, measure, mode):
    ps = res.periods
    for a, b in zip(ps[:-1], ps[1:]):
        br = bridge(res, res.data, measure, a, b, mode, profile)
        assert br.closes, (measure, mode, a, br.residual)
        assert br.residual == pytest.approx(0, abs=0.005)


def test_bridge_people_match_movement(res, profile):
    ps = res.periods
    br = bridge(res, res.data, "GROSSSALARY", ps[4], ps[5], "drivers", profile)
    steps = {s.label: s for s in br.steps}
    mv = movement(res, res.data, ps[5])
    assert steps["Leavers"].people == mv.leavers and steps["Joiners"].people == mv.joiners
    assert br.start == pytest.approx(res.data[res.data["_period"] == ps[4]]["GROSSSALARY"].sum())
    assert "Rate revision" in steps and "Pay-days and other regular pay" in steps
    t = br.table()
    assert t["Step"].iloc[-1] == "Residual" and abs(t["Amount"].iloc[-1]) < 0.005


def test_bridge_net_has_deductions_and_one_time(res, profile):
    ps = res.periods
    # find a month pair with one-time payments
    for a, b in zip(ps[:-1], ps[1:]):
        br = bridge(res, res.data, "NETPAY", a, b, "drivers", profile)
        labels = {s.label for s in br.steps}
        if "One-time payments" in labels:
            assert "Deductions change" in labels and br.closes
            break
    else:
        pytest.fail("no month pair with one-time payments in the sample data")


def test_bridge_with_filter_and_blank_keys(res, profile):
    ps = res.periods
    dept = sorted(res.data["DEPARTMENT"].dropna().unique())[0]
    sub = apply_filters(res, Filters(dims={"DEPARTMENT": [dept]}))
    assert bridge(res, sub, "GROSSSALARY", ps[0], ps[1], "drivers", profile).closes
    d = res.data.copy()
    d.loc[d.index[:3], "_key"] = ""  # rows without a key
    br = bridge(res, d, "GROSSSALARY", ps[0], ps[1], "drivers", profile)
    assert br.closes and "Rows without a key" in {s.label for s in br.steps}


def test_bridge_components_flags_broken_totals(res, profile):
    ps = res.periods
    d = res.data.copy()
    both = set(d.loc[d["_period"] == ps[0], "_key"]) & set(d.loc[d["_period"] == ps[1], "_key"])
    i = d.index[(d["_period"] == ps[1]) & d["_key"].isin(both)][0]
    d.loc[i, "GROSSSALARY"] += 500  # total no longer equals its parts (continuing employee)
    br = bridge(res, d, "GROSSSALARY", ps[0], ps[1], "components", profile)
    assert br.closes
    assert {s.label: s.amount for s in br.steps}["Not itemised"] == pytest.approx(500)
    dr = bridge(res, d, "GROSSSALARY", ps[0], ps[1], "drivers", profile)
    assert dr.closes
    assert {s.label: s.amount for s in dr.steps}["Pay-days and other regular pay"] != 0


# ----------------------------------------------------------------- trend

def test_trend_table_grains(res):
    ms = ["GROSSSALARY", "RATEGROSSTOTAL"]
    m = trend_table(res, res.data, ms, res.periods, "Month")
    q = trend_table(res, res.data, ms, res.periods, "Quarter")
    assert len(m) == 12 and len(q) == 4
    assert q["GROSSSALARY"].sum() == pytest.approx(m["GROSSSALARY"].sum())
    assert q["RATEGROSSTOTAL"].iloc[0] == pytest.approx(m["RATEGROSSTOTAL"].iloc[:3].mean())
    assert q[HEADCOUNT].iloc[0] == pytest.approx(m[HEADCOUNT].iloc[:3].mean())
    ph = m["GROSSSALARY per head"].iloc[0]
    assert ph == pytest.approx(m["GROSSSALARY"].iloc[0] / m[HEADCOUNT].iloc[0])
    g = growth(m["GROSSSALARY"])
    assert np.isnan(g.iloc[0]) and g.iloc[1] == pytest.approx(m["GROSSSALARY"].iloc[1] / m["GROSSSALARY"].iloc[0] - 1)


def test_dimension_trend_top_and_others(res):
    t = dimension_trend(res, res.data, "DEPARTMENT", "GROSSSALARY", res.periods, top=3)
    assert t.shape == (12, 4) and t.columns[-1].startswith("Others")
    assert t.sum(axis=1).to_numpy() == pytest.approx(res.data.groupby("_period")["GROSSSALARY"].sum().to_numpy())


# ------------------------------------------------------------------- keys

def test_population(res):
    pop = population(res.data, res.periods)
    assert pop["key"].is_unique and len(pop) == res.data.loc[res.data["_key"] != "", "_key"].nunique()
    sc = status_counts(pop).set_index("Status")["People"]
    assert sc.sum() == len(pop) and sc["Every month"] > 0
    every = pop[pop["Status"] == "Every month"]
    assert (every["Months present"] == 12).all()
    mid = population(res.data, res.periods[3:6])
    assert len(mid) <= len(pop)


def test_rate_revisions_and_movers(res):
    rf = rate_field(res)
    assert rf == "RATEGROSSTOTAL"
    rev = rate_revisions(res.data, rf, res.periods)
    assert len(rev) > 0 and (rev["Change"].abs() >= 0.5).all()
    summ = revision_summary(rev, res.periods)
    assert summ["People revised"].sum() == len(rev) and summ["People revised"].iloc[0] == 0
    ps = res.periods
    mv = movers(res.data, "GROSSSALARY", ps[4], ps[5])
    mvt = movement(res, res.data, ps[5])
    assert (mv["Status"] == "Joiner").sum() == mvt.joiners and (mv["Status"] == "Leaver").sum() == mvt.leavers
    d = res.data
    assert mv["Change"].sum() == pytest.approx(d[d["_period"] == ps[5]]["GROSSSALARY"].sum()
                                               - d[d["_period"] == ps[4]]["GROSSSALARY"].sum())
    bands = change_bands(mv)
    assert bands["People"].sum() == (mv["Status"] == "Continuing").sum() - mv.loc[
        mv["Status"] == "Continuing", "Change %"].isna().sum()
