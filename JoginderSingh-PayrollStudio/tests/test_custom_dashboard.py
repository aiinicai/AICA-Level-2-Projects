"""Custom dashboard: top variance cases covering a chosen % of the total change."""

from __future__ import annotations

import io

import openpyxl
import pytest

from core.analytics.compare import compare_by_dimension, period_groups
from core.analytics.custom import (STATUS_BOTH, amount_options, identifying_fields, key_options, to_excel,
                                   variance_coverage)
from core.consolidate import SourceBundle, consolidate
from core.mapping import auto_map
from core.models import CleaningRules, FieldRole
from tests.conftest import as_source


@pytest.fixture(scope="module")
def res(profile, sample_tables):
    st = auto_map(profile, [as_source(i, t) for i, t in enumerate(sample_tables)])
    bundles = [SourceBundle(f"s{i}", t.file_name, t.file_name, t.sheet, t.period_guess.period, t.header_row, t)
               for i, t in enumerate(sample_tables)]
    return consolidate(bundles, st, profile, CleaningRules(profile_name="payroll"))


@pytest.fixture(scope="module")
def ab(res):
    m = period_groups(res, "Month")
    return m["Feb-26"], m["Mar-26"]


def test_key_options_list_every_grid_field(res, profile):
    keys = key_options(res, profile)
    fmap = res.field_map
    assert keys == [f.id for f in res.fields if f.id in res.data]    # no other condition, grid order
    assert "DEPARTMENT" in keys and "GROSSSALARY" in keys
    assert set(res.primary_key) <= set(keys)                    # employee code is offered
    bank = [k for k in keys if fmap[k].sensitive]
    assert bank                                                  # the bank account field is listed too
    people = identifying_fields(res, profile)
    assert set(res.primary_key) <= people and profile.name_field in people
    amounts = amount_options(res)
    assert "GROSSSALARY" in amounts and not set(res.primary_key) & set(amounts)
    assert not any(fmap[a].sensitive for a in amounts)


def test_number_code_as_key_and_bank_account_never_offered():
    """Like the user's 'generic' file: CODE and Account typed as number / measure."""
    import pandas as pd

    from core.consolidate import ConsolidationResult
    from core.models import FieldType, MasterField, MeasureGroup
    num = dict(dtype=FieldType.NUMBER, role=FieldRole.MEASURE, group=MeasureGroup.OTHER)
    fields = [MasterField(id="SNO", label="SNO", **num), MasterField(id="CODE", label="CODE", **num),
              MasterField(id="EMP_NAME", label="EMP_NAME"), MasterField(id="LOCATION", label="Location"),
              MasterField(id="NET_PAY", label="NET_PAY", **num), MasterField(id="BANK_NAME", label="Bank_Name"),
              MasterField(id="ACCOUNT", label="Account", **num), MasterField(id="PAYEE_NAME", label="Payee_Name")]
    assert next(f for f in fields if f.id == "ACCOUNT").sensitive        # flagged by its heading
    p1, p2 = pd.Timestamp("2026-02-01"), pd.Timestamp("2026-03-01")
    rows = [(p1, 1001.0, "A", "Patna", 100.0), (p1, 1002.0, "B", "Ranchi", 200.0),
            (p2, 1001.0, "A", "Patna", 150.0), (p2, 1003.0, "C", "Ranchi", 50.0)]
    df = pd.DataFrame(rows, columns=["_period", "CODE", "EMP_NAME", "LOCATION", "NET_PAY"])
    df["_key"] = df["CODE"].map(lambda v: str(int(v)))
    df["SNO"] = range(len(df))
    df["BANK_NAME"] = "SBI"
    df["ACCOUNT"] = "XXXX1234"
    df["PAYEE_NAME"] = df["EMP_NAME"]
    r = ConsolidationResult.__new__(ConsolidationResult)
    r.data, r.fields, r.primary_key = df, fields, ["CODE"]
    keys = key_options(r)
    assert keys == ["SNO", "CODE", "EMP_NAME", "LOCATION", "NET_PAY", "BANK_NAME", "ACCOUNT", "PAYEE_NAME"]
    assert amount_options(r) == ["SNO", "NET_PAY"]                       # Account is not an amount
    assert identifying_fields(r) == {"CODE", "EMP_NAME", "PAYEE_NAME"}
    # an older saved run may still hold full account numbers: the key is masked all the same
    df["ACCOUNT"] = ["123456789012", "123456789012", "999900001234", "555500001234"]
    cov = variance_coverage(r, df, ["ACCOUNT"], "NET_PAY", [p1], [p2], 1.0)
    assert not any("123456789012" in str(v) or "999900001234" in str(v) for v in cov.table["ACCOUNT"])
    assert set(cov.table["ACCOUNT"]) == {"XXXXXXXX9012", "XXXXXXXX1234"}   # last 4 only, 1234 merged
    assert any("masked" in n for n in cov.notes)
    cov = variance_coverage(r, df, ["CODE"], "NET_PAY", [p1], [p2], 1.0)
    assert set(cov.table["CODE"]) == {"1001", "1002", "1003"}          # no '1001.0'
    assert cov.table.set_index("CODE").loc["1002", "Status"] == "Only in A"


@pytest.mark.parametrize("head,bank,person", [
    ("Account", True, False), ("A/c No.", True, False), ("Bank Account Number", True, False),
    ("ACCT_NO", True, False), ("SB A/C NO", True, False), ("Salary Account", True, False),
    ("Account Head", False, False), ("Accountant", False, False), ("AC", False, False),
    ("EMP_NAME", False, True), ("Employee Name", False, True), ("Name", False, True),
    ("Payee_Name", False, True), ("Bank_Name", False, False), ("Department Name", False, False),
    ("Location", False, False), ("IFSC_Code", False, False),
])
def test_heading_rules(head, bank, person):
    from core.normalize import looks_like_bank_account, looks_like_person_name
    assert looks_like_bank_account(head) is bank
    assert looks_like_person_name(head) is person


def test_bank_account_typed_as_number_consolidates(profile, sample_tables):
    """Regression: 'Account' mapped as number/measure made consolidation fail (TypeError in checks)."""
    from core.models import FieldType, MasterField, MeasureGroup
    f = MasterField(id="ACCOUNT", label="Account", dtype=FieldType.NUMBER, role=FieldRole.MEASURE,
                    group=MeasureGroup.OTHER)
    assert f.sensitive and f.dtype == FieldType.TEXT and f.role != FieldRole.MEASURE and f.group is None
    st = auto_map(profile, [as_source(i, t) for i, t in enumerate(sample_tables[:2])])
    bank = next((x for x in st.fields if x.sensitive), None)
    if bank is not None:   # edited back to number in the grid (model_copy skips validation)
        i = st.fields.index(bank)
        st.fields[i] = bank.model_copy(update={"dtype": FieldType.NUMBER, "role": FieldRole.MEASURE,
                                               "group": MeasureGroup.OTHER})
    bundles = [SourceBundle(f"s{i}", t.file_name, t.file_name, t.sheet, t.period_guess.period, t.header_row, t)
               for i, t in enumerate(sample_tables[:2])]
    r = consolidate(bundles, st, profile, CleaningRules(profile_name="payroll"))
    assert len(r.data)
    assert not any(m.sensitive for m in r.measures())


def test_number_typed_bank_account_is_masked():
    import pandas as pd

    from core.clean import convert_field
    from core.models import FieldType, MasterField
    f = MasterField(id="ACCOUNT", label="Account", dtype=FieldType.NUMBER, role=FieldRole.MEASURE)
    out = convert_field(pd.Series([123456789012, None]), f, CleaningRules(profile_name="payroll"))
    assert out.values.iloc[0] == "XXXXXXXX9012"


def test_one_key_matches_comparison_by_dimension(res, ab):
    a, b = ab
    cov = variance_coverage(res, res.data, ["DEPARTMENT"], "GROSSSALARY", a, b, 1.0)
    ref = compare_by_dimension(res, res.data, "DEPARTMENT", "GROSSSALARY", a, b, top=999)
    assert cov.table["A"].sum() == pytest.approx(ref["A"].sum())
    assert cov.table["B"].sum() == pytest.approx(ref["B"].sum())
    assert cov.net == pytest.approx(ref["Change"].sum())
    assert len(cov.shown) == (cov.table["Change"] != 0).sum()   # 100% = every group that changed
    assert cov.covered == pytest.approx(1.0)


def test_coverage_stops_at_the_crossing_group(res, ab):
    a, b = ab
    cov = variance_coverage(res, res.data, ["DEPARTMENT", "_key"], "GROSSSALARY", a, b, 0.25)
    t = cov.table
    assert list(t["Change"].abs()) == sorted(t["Change"].abs(), reverse=True)   # largest first
    n = len(cov.shown)
    assert cov.shown["Cumulative"].iloc[-1] >= 0.25 - 1e-9                       # reaches 25 %
    if n > 1:
        assert cov.shown["Cumulative"].iloc[-2] < 0.25                          # and no more than needed
    assert cov.covered == pytest.approx(cov.shown["Share"].sum())
    assert cov.total_abs == pytest.approx(t["Change"].abs().sum())


def test_joiners_and_leavers_count_as_zero_in_the_other_period(res, ab):
    a, b = ab
    cov = variance_coverage(res, res.data, ["_key"], "GROSSSALARY", a, b, 1.0)
    t = cov.table
    new = t[t["Status"] == "Only in B"]
    gone = t[t["Status"] == "Only in A"]
    assert (new["A"] == 0).all() and (gone["B"] == 0).all()
    assert (t["Status"] == STATUS_BOTH).any()


@pytest.mark.parametrize("status", ["In both", "Only in A", "Only in B"])
def test_status_filter(res, ab, status):
    a, b = ab
    full = variance_coverage(res, res.data, ["_key"], "GROSSSALARY", a, b, 1.0)
    sub = variance_coverage(res, res.data, ["_key"], "GROSSSALARY", a, b, 0.25, status=status)
    part = full.table[full.table["Status"] == status]
    assert set(sub.table["Status"]) <= {status}
    assert len(sub.table) == len(part)
    assert sub.total_abs == pytest.approx(part["Change"].abs().sum())   # totals within the status
    if sub.total_abs:
        assert sub.shown["Cumulative"].iloc[-1] >= 0.25 - 1e-9
        assert sub.table["Share"].sum() == pytest.approx(1.0)
    else:
        assert sub.shown.empty and sub.notes


def test_all_fields_as_keys_beyond_five(res, ab):
    """Every grid field can be a key (more than five), e.g. 'Select all fields'."""
    a, b = ab
    keys = key_options(res, None)
    assert len(keys) > 5
    cov = variance_coverage(res, res.data, keys, "GROSSSALARY", a, b, 0.25)
    assert cov.keys == keys and not cov.table.empty
    assert cov.table["Change"].sum() == pytest.approx(cov.net)
    assert cov.shown["Cumulative"].iloc[-1] >= 0.25 - 1e-9


def test_five_keys_duplicates_and_missing(res, ab):
    a, b = ab
    keys = [k for k in key_options(res, None) if res.field_map[k].role.value != "measure"][:5]
    cov = variance_coverage(res, res.data, keys + keys[:1], "GROSSSALARY", a, b, 0.5)
    assert cov.keys == keys                                     # duplicates dropped
    assert cov.table["Change"].sum() == pytest.approx(cov.net)
    bad = variance_coverage(res, res.data, ["NOPE"], "GROSSSALARY", a, b, 0.5)
    assert bad.shown.empty and bad.notes
    with pytest.raises(ValueError):
        variance_coverage(res, res.data, [], "GROSSSALARY", a, b, 0.5)


def test_same_period_has_no_variance(res, ab):
    a, _ = ab
    cov = variance_coverage(res, res.data, ["DEPARTMENT"], "GROSSSALARY", a, a, 0.25)
    assert cov.total_abs == 0 and cov.shown.empty and cov.notes


def test_excel_export(res, ab):
    a, b = ab
    cov = variance_coverage(res, res.data, ["DEPARTMENT"], "GROSSSALARY", a, b, 0.8)
    wb = openpyxl.load_workbook(io.BytesIO(to_excel(cov, res, "Feb-26", "Mar-26", ["x"])))
    assert wb.sheetnames == ["Top variance", "About"]
    ws = wb["Top variance"]
    assert ws.max_row == len(cov.shown) + 1
    assert [c.value for c in ws[1]][:3] == [res.label("DEPARTMENT"), "A · Feb-26", "B · Mar-26"]
