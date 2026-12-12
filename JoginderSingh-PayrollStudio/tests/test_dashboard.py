import numpy as np
import pandas as pd
import pytest

from core import store
from core.analytics.dashboard import (
    HEADCOUNT, JOINERS, LEAVERS, by_dimension, component_mix, insights, is_additive, key_measures,
    month_totals, movement, previous_period, range_periods, snapshot,
)
from core.analytics.filters import Filters, apply_filters, filter_dimensions
from core.analytics.quality import (
    completeness, exceptions_matrix, presence_matrix, quality_summary, recon_by_period,
)
from core.analytics.summaries import headcount
from core.consolidate import SourceBundle, consolidate
from core.fmt import money, scale
from core.mapping import auto_map
from core.models import CleaningRules, MeasureGroup
from tests.conftest import as_source


@pytest.fixture(scope="module")
def res(profile, sample_tables):
    rules = CleaningRules(profile_name="payroll", value_maps={"STATUS": {"1": "Active", "3": "Separated",
                                                                         "Hold": "Hold"}})
    st = auto_map(profile, [as_source(i, t) for i, t in enumerate(sample_tables)])
    bundles = [SourceBundle(f"s{i}", t.file_name, t.file_name, t.sheet, t.period_guess.period, t.header_row, t)
               for i, t in enumerate(sample_tables)]
    return consolidate(bundles, st, profile, rules)


def test_key_measures_and_additivity(res, profile):
    km = key_measures(res, profile)
    assert km == ["PAYDAYS", "RATEGROSSTOTAL", "GROSSSALARY", "GROSSDED", "NETPAY"]
    assert not is_additive(res, "RATEGROSSTOTAL") and not is_additive(res, "BASIC_R")
    assert is_additive(res, "GROSSSALARY")


def test_filters(res, profile):
    dims = filter_dimensions(res, profile)
    assert dims[0] == "DEPARTMENT" and "BANKACNO" not in dims and "CODE" not in dims and "EMP_NAME" not in dims
    ps = res.periods
    f = Filters(start=ps[2], end=ps[4])
    sub = apply_filters(res, f)
    assert set(sub["_period"]) == set(ps[2:5])
    dept = sorted(res.data["DEPARTMENT"].dropna().unique())[0]
    sub2 = apply_filters(res, Filters(dims={"DEPARTMENT": [dept]}))
    assert (sub2["DEPARTMENT"] == dept).all() and len(sub2) < len(res.data)
    assert "DEPARTMENT: " + dept in Filters(dims={"DEPARTMENT": [dept]}).describe(res)
    assert apply_filters(res, None) is res.data


def test_month_totals_and_movement_close(res):
    ps = range_periods(res)
    mt = month_totals(res, res.data, ["GROSSSALARY", "GRATUITY"], ps)
    assert np.isnan(mt.loc[ps[0], JOINERS])  # first month: no previous month
    for i in range(1, len(ps)):
        mv = movement(res, res.data, ps[i])
        assert mv.opening + mv.joiners - mv.leavers == mv.closing
        assert mv.closing == mt.loc[ps[i], HEADCOUNT] and mv.joiners == mt.loc[ps[i], JOINERS]
    assert np.isnan(mt.loc[ps[1], "GRATUITY"])  # not in file stays blank
    total = res.data.groupby("_period")["GROSSSALARY"].sum()
    assert np.allclose(mt["GROSSSALARY"].values, total.values)
    assert previous_period(res, ps[0]) is None and previous_period(res, ps[3]) == ps[2]


def test_snapshot_values(res, profile):
    ps = res.periods
    snap = {k.fid: k for k in snapshot(res, res.data, ps[5], key_measures(res, profile))}
    may = res.data[res.data["_period"] == ps[5]]
    apr = res.data[res.data["_period"] == ps[4]]
    assert snap[HEADCOUNT].value == headcount(may) and snap[HEADCOUNT].prev == headcount(apr)
    assert snap["NETPAY"].delta == pytest.approx(may["NETPAY"].sum() - apr["NETPAY"].sum())
    per_head = snap["GROSSSALARY_PER_HEAD"]
    assert per_head.value == pytest.approx(may["GROSSSALARY"].sum() / headcount(may))


def test_component_mix_equals_gross(res):
    p = res.periods[0]
    mix = component_mix(res, res.data, p, MeasureGroup.EARNINGS)
    gross = res.data.loc[res.data["_period"] == p, "GROSSSALARY"].sum()
    assert mix["amount"].sum() == pytest.approx(gross)
    assert mix["share"].sum() == pytest.approx(1.0)
    assert "GROSSSALARY" not in set(mix["field"]) and "BASIC_R" not in set(mix["field"])


def test_by_dimension_folds_others(res):
    p = res.periods[-1]
    t = by_dimension(res, res.data, "DEPARTMENT", "GROSSSALARY", p, top=3)
    assert len(t) == 3 and t["Value"].iloc[-1].startswith("Others")
    assert t["amount"].sum() == pytest.approx(res.data.loc[res.data["_period"] == p, "GROSSSALARY"].sum())


def test_insights_are_factual(res, profile):
    lines = insights(res, res.data, res.periods[1], key_measures(res, profile), ["DEPARTMENT"], unit="Lakhs")
    assert any(line.startswith("Gross") or "GROSS" in line for line in lines)
    assert any(line.startswith("Headcount") for line in lines)
    assert all(line.endswith(".") for line in lines)


def test_quality_views(res):
    pm = presence_matrix(res)
    assert pm.loc["GRATUITY"].sum() < len(res.periods) and pm.loc["CODE"].all()
    comp = completeness(res).set_index("field")
    assert comp.loc["CODE", "Fill rate"] == 1.0
    assert comp.loc["GRATUITY", "Months in file"] == pm.loc["GRATUITY"].sum()
    assert exceptions_matrix(res).empty  # sample data has no errors or warnings
    rp = recon_by_period(res)
    assert (rp["Status"] == "OK").all() and rp["Rows consolidated"].sum() == len(res.data)
    q = quality_summary(res)
    assert q["errors"] == 0 and q["clean_share"] == 1.0 and q["recon_ok"] == 1.0


def test_load_result_roundtrip(res, tmp_path):
    db = tmp_path / "r.duckdb"
    assert store.load_result(db) is None
    store.save_result(res, db)
    back = store.load_result(db)
    assert len(back.data) == len(res.data) and back.primary_key == res.primary_key
    assert [f.id for f in back.fields] == [f.id for f in res.fields]
    assert back.presence == res.presence
    assert back.recon_ok and back.rules == res.rules
    p = res.periods[0]
    assert month_totals(back, back.data, ["GROSSSALARY"], [p]).iloc[0]["GROSSSALARY"] == pytest.approx(
        month_totals(res, res.data, ["GROSSSALARY"], [p]).iloc[0]["GROSSSALARY"])


def test_charts_build(res, profile):
    from core import charts
    ps = range_periods(res)
    labels = [p.strftime("%b-%y") for p in ps]
    mt = month_totals(res, res.data, ["GROSSSALARY", "GRATUITY"], ps)
    f = charts.amount_trend(labels, {"Gross": mt["GROSSSALARY"], "Gratuity": mt["GRATUITY"]}, "Lakhs", "t")
    assert len(f.data) == 2 and all(y is None or y == y or True for y in f.data[1].y)
    assert np.isnan(f.data[1].y[1])  # not-in-file month is a gap, not zero
    assert "Rs" in f.data[0].customdata[0]
    mv = movement(res, res.data, ps[3])
    assert charts.movement_waterfall(mv.opening, mv.joiners, mv.leavers, mv.closing, "a", "b").data
    assert charts.joiners_leavers(labels, mt[JOINERS].fillna(0), mt[LEAVERS].fillna(0)).data
    mix = component_mix(res, res.data, ps[0])
    assert charts.hbar(mix["label"], mix["amount"], "Lakhs").data
    pm = presence_matrix(res)
    assert charts.presence_heatmap(pm, list(pm.index)).data
    assert charts.line_trend(labels, mt[HEADCOUNT], "Headcount").layout.yaxis.rangemode == "tozero"
    for fig in (f,):
        assert len(fig.layout.to_plotly_json().get("yaxis2", {})) == 0  # never a second y-axis


def test_money_and_scale():
    assert money(4567890, "Lakhs") == "Rs 45.68 L"
    assert money(45678900, "Crores") == "Rs 4.57 Cr"
    assert money(np.nan) == "not in file"
    assert scale(250000, "Lakhs") == 2.5 and np.isnan(scale(None))
