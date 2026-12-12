"""Field change check and the bank account masking switch."""

from __future__ import annotations

import io

import openpyxl
import pandas as pd
import pytest

import core.analytics.custom as custom_mod
import core.clean as clean_mod
import core.config as config_mod
from core.analytics.changes import field_changes, to_excel
from core.clean import to_text
from core.consolidate import ConsolidationResult
from core.models import CleaningRules, FieldRole, FieldType, MasterField, MeasureGroup

P1, P2 = pd.Timestamp("2026-10-01"), pd.Timestamp("2026-11-01")


def _result(full: bool = True):
    """Tiny result: codes 1001 (same account), 1002 (account and bank changed), 1003 (leaver), 1004 (joiner),
    1005 (new account that ends in the same 4 digits)."""
    num = dict(dtype=FieldType.NUMBER, role=FieldRole.MEASURE, group=MeasureGroup.OTHER)
    fields = [MasterField(id="CODE", label="CODE", **num), MasterField(id="EMP_NAME", label="EMP_NAME"),
              MasterField(id="BANK", label="Bank_Name"), MasterField(id="ACCOUNT", label="Account", **num),
              MasterField(id="NET", label="NET_PAY", **num)]
    rows = [(P1, 1001, "A", "SBI", "111111111111", 10), (P1, 1002, "B", "SBI", "222222222222", 20),
            (P1, 1003, "C", "HDFC", "333333333333", 30), (P1, 1005, "E", "ICICI", "555500001234", 50),
            (P2, 1001, "A", "SBI", "111111111111", 11), (P2, 1002, "B", "HDFC", "222222229999", 21),
            (P2, 1004, "D", "SBI", "444444444444", 41), (P2, 1005, "E", "ICICI", "777700001234", 51)]
    df = pd.DataFrame(rows, columns=["_period", "CODE", "EMP_NAME", "BANK", "ACCOUNT", "NET"])
    df["_key"] = df["CODE"].astype(str)
    if not full:      # as held after cleaning with masking on
        df["ACCOUNT"] = df["ACCOUNT"].map(lambda s: "X" * 8 + s[-4:])
    r = ConsolidationResult.__new__(ConsolidationResult)
    r.data, r.fields, r.primary_key = df, fields, ["CODE"]
    return r


@pytest.fixture()
def masking_off(monkeypatch):
    for mod in (custom_mod, clean_mod):
        monkeypatch.setattr(mod, "mask_bank_accounts", lambda: False)


def test_exact_check_with_masking_off(masking_off):
    r = _result(full=True)
    fc = field_changes(r, r.data, "CODE", ["ACCOUNT"], [P1], [P2], "Oct-26", "Nov-26", name_field="EMP_NAME")
    assert fc.compared == 3 and set(fc.changed["CODE"]) == {"1002", "1005"}       # same last 4 is caught
    row = fc.changed.set_index("CODE").loc["1002"]
    assert row["Account · Oct-26"] == "222222222222" and row["Account · Nov-26"] == "222222229999"
    assert row["EMP_NAME"] == "B" and row["What changed"] == "Account"
    assert list(fc.only_a["CODE"]) == ["1003"] and list(fc.only_b["CODE"]) == ["1004"]
    assert fc.unchanged == 1 and not fc.notes


def test_masked_check_shows_only_last_four_and_says_what_it_cannot_see():
    r = _result(full=False)
    fc = field_changes(r, r.data, "CODE", ["ACCOUNT"], [P1], [P2], "Oct-26", "Nov-26")
    assert set(fc.changed["CODE"]) == {"1002"}                                      # 1005 ends alike: not visible
    assert fc.changed.iloc[0]["Account · Nov-26"] == "XXXXXXXX9999"
    assert any("last 4" in n for n in fc.notes)


def test_several_fields_and_report_columns(masking_off):
    r = _result()
    fc = field_changes(r, r.data, "CODE", ["ACCOUNT", "BANK"], [P1], [P2], "Oct-26", "Nov-26")
    t = fc.changed.set_index("CODE")
    assert t.loc["1002", "What changed"] == "Account, Bank_Name"
    assert t.loc["1005", "What changed"] == "Account"
    assert list(fc.changed.columns) == ["CODE", "Account · Oct-26", "Account · Nov-26", "Bank_Name · Oct-26",
                                        "Bank_Name · Nov-26", "What changed"]


def test_same_period_and_errors(masking_off):
    r = _result()
    same = field_changes(r, r.data, "CODE", ["ACCOUNT"], [P1], [P1], "Oct-26", "Oct-26")
    assert same.changed.empty and same.compared == 3 + 1 and same.unchanged == same.compared
    with pytest.raises(ValueError):
        field_changes(r, r.data, "CODE", [], [P1], [P2], "a", "b")
    bad = field_changes(r, r.data, "CODE", ["NOPE"], [P1], [P2], "a", "b")
    assert bad.changed.empty and bad.notes


def test_excel_export(masking_off):
    r = _result()
    fc = field_changes(r, r.data, "CODE", ["ACCOUNT"], [P1], [P2], "Oct-26", "Nov-26", name_field="EMP_NAME")
    wb = openpyxl.load_workbook(io.BytesIO(to_excel(fc, ["x"])))
    assert wb.sheetnames == ["Changed", "Only in A", "Only in B", "About"]
    assert wb["Changed"].max_row == len(fc.changed) + 1


def test_masking_switch_default_on_and_controls_cleaning(monkeypatch):
    assert config_mod.mask_bank_accounts() is True                                   # default: masked
    f = MasterField(id="ACCOUNT", label="Account")
    raw = pd.Series(["123456789012"])
    rules = CleaningRules(profile_name="payroll")
    assert to_text(raw, f, rules).values.iloc[0] == "XXXXXXXX9012"
    try:
        config_mod.set_mask_bank_accounts(False)
        assert config_mod.mask_bank_accounts() is False
        assert to_text(raw, f, rules).values.iloc[0] == "123456789012"               # full number kept
    finally:
        config_mod.set_mask_bank_accounts(True)
    assert config_mod.mask_bank_accounts() is True
    other = MasterField(id="DEPT", label="Dept")
    assert to_text(pd.Series(["Ops"]), other, rules).values.iloc[0] == "Ops"


def test_select_all_mode_adds_other_fields_as_columns(masking_off):
    from core.analytics.changes import CHANGED_COL, with_attributes
    from core.analytics.custom import to_excel as cov_excel, variance_coverage
    r = _result(full=True)
    cov = variance_coverage(r, r.data, ["CODE"], "NET", [P1], [P2], 1.0)
    cov.shown = with_attributes(r, r.data, cov.shown, "CODE", ["EMP_NAME", "BANK", "ACCOUNT", "NET", "CODE"],
                                [P1], [P2])
    cov.extra = ["EMP_NAME", "BANK", "ACCOUNT", "NET"]
    t = cov.shown.set_index("CODE")
    assert list(cov.shown.columns[:5]) == ["CODE", "EMP_NAME", "BANK", "ACCOUNT", "NET"]    # right after the key
    assert t.loc["1002", "BANK"] == "HDFC" and t.loc["1002", "ACCOUNT"] == "222222229999"   # latest value in B
    assert t.loc["1003", "BANK"] == "HDFC"                                                 # leaver: value from A
    assert t.loc["1002", CHANGED_COL] == "Bank_Name, Account" and t.loc["1001", CHANGED_COL] == ""
    assert t.loc["1003", CHANGED_COL] == "" and t.loc["1004", CHANGED_COL] == ""            # one period only
    wb = openpyxl.load_workbook(io.BytesIO(cov_excel(cov, r, "Oct", "Nov", ["x"])))
    assert [c.value for c in wb["Top variance"][1]][:4] == ["CODE", "EMP_NAME", "Bank_Name", "Account"]