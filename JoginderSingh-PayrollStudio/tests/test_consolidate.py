from dataclasses import replace

import openpyxl
import pandas as pd
import pytest

from core import store
from core.analytics.summaries import HEADCOUNT, dimension_summary, month_summary
from core.config import load_rules
from core.consolidate import SourceBundle, consolidate
from core.mapping import auto_map
from core.models import CleaningRules
from exports.excel_consolidated import build_consolidated_workbook
from tests.conftest import as_source


def _bundles(tables):
    return [SourceBundle(f"s{i}", t.file_name, t.file_name, t.sheet, t.period_guess.period, t.header_row, t)
            for i, t in enumerate(tables)]


@pytest.fixture(scope="module")
def rules():
    return CleaningRules(profile_name="payroll", value_maps={"STATUS": {"1": "Active", "3": "Separated", "Hold": "Hold"}})


@pytest.fixture(scope="module")
def sample_result(profile, sample_tables, rules):
    st = auto_map(profile, [as_source(i, t) for i, t in enumerate(sample_tables)])
    return consolidate(_bundles(sample_tables), st, profile, rules)


def test_rows_and_lineage(sample_result, sample_months):
    r = sample_result
    assert len(r.data) == sum(len(rows) for _, rows in sample_months)
    assert r.data["_uid"].is_unique
    assert r.data[["_file", "_sheet", "_src_row"]].notna().all().all()
    assert r.recon_ok
    assert (r.recon_rows["Difference"] == 0).all()


def test_checks_pass_on_consistent_data(sample_result):
    errors = sample_result.exceptions[sample_result.exceptions["severity"] == "error"]
    assert errors.empty, errors[["check", "file", "excel_row"]].head()
    info = sample_result.exceptions[sample_result.exceptions["severity"] == "info"]
    assert len(info) == 5 and (info["check"] == "Row excluded at import").all()


def test_file_total_rows_reconcile(sample_result):
    t = sample_result.recon_totals.dropna(subset=["File's own total row"])
    assert len(t) > 0
    assert (t["Diff vs file total"].abs() < 0.005).all()


def test_not_in_file_is_blank_and_counts_zero(sample_result):
    r = sample_result
    ms = month_summary(r)
    assert pd.isna(ms.loc["GRATUITY", "May-25"]) and pd.notna(ms.loc["GRATUITY", "Apr-25"])
    may = r.data[r.data["_period"] == pd.Timestamp("2025-05-01")]
    assert may["GRATUITY"].isna().all()


def test_headcount_is_distinct_keys(sample_result, sample_months):
    ms = month_summary(sample_result)
    for (p, rows), col in zip(sample_months, ms.columns):
        assert ms.loc[HEADCOUNT, col] == len({r["CODE"] for r in rows})


def test_dimension_summary(sample_result):
    ds = dimension_summary(sample_result, ["DEPARTMENT"], ["GROSSSALARY"])
    total = ds.groupby("Period")["GROSSSALARY"].sum()
    by_month = sample_result.data.groupby("_period")["GROSSSALARY"].sum()
    assert (total.values == by_month.values).all()


def test_injected_faults_are_caught(profile, sample_tables, rules):
    t = sample_tables[0]
    data = t.data.copy().astype(object)
    data.loc[0, "GROSSSALARY"] = float(data.loc[0, "GROSSSALARY"]) + 100   # breaks earnings + net
    data.loc[1, "PF"] = "abc"                                              # text in numeric
    data.loc[2, "CODE"] = data.loc[3, "CODE"]                              # duplicate key
    data.loc[4, "CODE"] = None                                             # blank key
    data.loc[5, "STATUS"] = "7"                                            # unmapped status
    data.loc[6, "DOJ"] = "31-31-2020"                                      # bad date
    bad = replace(t, data=data)
    st = auto_map(profile, [as_source(0, bad)])
    r = consolidate(_bundles([bad]), st, profile, rules)
    checks = set(r.exceptions["check"])
    assert {"Sum of earnings = GROSSSALARY", "GROSSSALARY - GROSSDED = NETPAY", "Text in numeric column",
            "Duplicate key in month", "Blank key", "Value not in value map", "Unparseable date"} <= checks
    row = r.exceptions[r.exceptions["check"] == "Sum of earnings = GROSSSALARY"].iloc[0]
    assert row["excel_row"] == t.data.loc[0, "_src_row"] and row["difference"] == pytest.approx(100)
    assert len(r.data) == len(t.data)  # nothing dropped


def test_tolerance_respected(profile, sample_tables):
    t = sample_tables[0]
    data = t.data.copy().astype(object)
    data.loc[0, "NETPAY"] = float(data.loc[0, "NETPAY"]) + 1
    bad = replace(t, data=data)
    st = auto_map(profile, [as_source(0, bad)])
    loose = consolidate(_bundles([bad]), st, profile, CleaningRules(profile_name="payroll", amount_tolerance=1))
    strict = consolidate(_bundles([bad]), st, profile, CleaningRules(profile_name="payroll", amount_tolerance=0.5))
    net = "GROSSSALARY - GROSSDED = NETPAY"
    assert net not in set(loose.exceptions["check"])
    assert net in set(strict.exceptions["check"])


def test_name_mismatch_across_months(profile, sample_tables, rules):
    a, b = sample_tables[0], sample_tables[1]
    data = b.data.copy().astype(object)
    code = a.data.loc[0, "CODE"]
    idx = data.index[data["CODE"] == code][0]
    data.loc[idx, "EMP NAME"] = "Somebody Else"
    b2 = replace(b, data=data)
    st = auto_map(profile, [as_source(0, a), as_source(1, b2)])
    r = consolidate(_bundles([a, b2]), st, profile, rules)
    names = r.exceptions[r.exceptions["check"] == "Name differs across months"]
    assert len(names) == 2 and set(names["key"]) == {str(int(code))}


def test_sum_mapping_and_ignored_field(profile, sample_tables, rules):
    from core.mapping import add_field, set_mapping, update_field
    t = sample_tables[0]
    src = as_source(0, t)
    st = auto_map(profile, [src])
    f = add_field(st, "TAX TOTAL")
    set_mapping(st, src, f.id, ["ITAX", "ADDTAX"])
    update_field(st, "SNO", ignored=True)
    r = consolidate(_bundles([t]), st, profile, rules)
    assert "SNO" not in r.data.columns
    expected = pd.to_numeric(t.data["ITAX"]).sum() + pd.to_numeric(t.data["ADDTAX"]).sum()
    assert r.data[f.id].sum() == expected


def test_excel_export_structure(sample_result, tmp_path):
    path = tmp_path / "c.xlsx"
    build_consolidated_workbook(sample_result, "Demo", str(path))
    wb = openpyxl.load_workbook(path)
    assert wb.sheetnames == ["Consolidated_Data", "Month_Summary", "Dimension_Summary", "Mapping_Used",
                             "Reconciliation", "Exceptions", "About"]
    data = wb["Consolidated_Data"]
    assert data.freeze_panes == "D2" and data.auto_filter.ref
    assert data.max_row == len(sample_result.data) + 2  # header + rows + total
    ms = wb["Month_Summary"]
    assert str(ms["C3"].value).startswith("=SUMIFS(")
    headers = [c.value for c in data[1]]
    gcol = headers.index("GROSSSALARY") + 1
    assert str(data.cell(data.max_row, gcol).value).startswith("=SUBTOTAL(109,")
    assert r"##\,##\,##0" in data.cell(2, gcol).number_format  # Indian grouping
    cached = openpyxl.load_workbook(path, data_only=True)["Month_Summary"]
    gross_row = next(r for r in cached.iter_rows(values_only=True) if r[0] == "GROSSSALARY")
    d = sample_result.data
    assert gross_row[2] == pytest.approx(d.loc[d["_period"] == pd.Timestamp("2025-04-01"), "GROSSSALARY"].sum())
    recon = [r for r in wb["Reconciliation"].iter_rows(values_only=True)]
    assert any(isinstance(v, str) and v.startswith("=SUMIFS(") for row in recon for v in row)
    bank_col = headers.index("BANKACNO") + 1
    assert all(str(data.cell(r, bank_col).value).startswith("X") for r in range(2, 6))


def test_store_roundtrip(sample_result, tmp_path):
    db = tmp_path / "s.duckdb"
    store.save_result(sample_result, db)
    fact = store.read_table("fact", db)
    assert len(fact) == len(sample_result.data)
    assert store.read_table("audit", db).iloc[0]["action"] == "consolidate"
    assert store.read_table("nope", db) is None
    store.clear(db)
    assert not db.exists()


def test_default_rules_file_loads():
    r = load_rules("payroll")
    assert r.value_maps["STATUS"]["1"] == "Active"
