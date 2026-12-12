"""Mapping templates as Excel / CSV in the Mapping-grid layout: export, edit in Excel, import back."""

from __future__ import annotations

import io

import openpyxl
import pytest

from core.config import ConfigError
from core.mapping import (NOT_IN_FILE, add_field, auto_map, blocking_issues, ignore_column, set_mapping,
                          to_template)
from core.template_io import (FIELD_COLS, ID_COL, IGNORED_ROW, apply_grid, grid_to_csv, grid_to_excel, read_grid,
                              template_from_grid)
from tests.conftest import as_source


@pytest.fixture()
def sources(sample_tables):
    return [as_source(i, t) for i, t in enumerate(sample_tables)]


@pytest.fixture()
def mapped(profile, sources):
    srcs = sources[:2]
    st = auto_map(profile, srcs)
    f = add_field(st, "TAX TOTAL")
    set_mapping(st, srcs[0], f.id, ["ITAX", "ADDTAX"])
    ignore_column(st, srcs[0].source_id, "SNO")
    return st, srcs


def _rules(t):
    return ({(e.header_key, e.field_id) for e in t.entries},
            {(r.field_id, tuple(sorted(r.header_keys))) for r in t.sum_rules},
            set(t.ignored_header_keys))


def test_excel_has_grid_layout(mapped):
    st, srcs = mapped
    wb = openpyxl.load_workbook(io.BytesIO(grid_to_excel(st, srcs, "t")))
    assert wb.sheetnames == ["Mapping", "About"]
    head = [c.value for c in wb["Mapping"][1]]
    labels = [st.source_labels[s.source_id] for s in srcs]
    assert head == FIELD_COLS + labels + [ID_COL]  # same columns as the grid on screen
    first = [c.value for c in wb["Mapping"][2]]
    assert first[0] == st.fields[0].label
    last = [c.value for c in wb["Mapping"][wb["Mapping"].max_row]]
    assert last[0] == IGNORED_ROW and "SNO" in last[len(FIELD_COLS)]
    tax = next(r for r in wb["Mapping"].iter_rows(values_only=True) if r[0] == "TAX TOTAL")
    assert tax[len(FIELD_COLS)] == "ITAX + ADDTAX"


@pytest.mark.parametrize("fmt", ["xlsx", "csv"])
def test_roundtrip_same_rules_as_program_template(mapped, fmt):
    st, srcs = mapped
    data = grid_to_excel(st, srcs) if fmt == "xlsx" else grid_to_csv(st, srcs)
    back = template_from_grid(data, f"my map.{fmt}", st.fields, "payroll")
    ref = to_template(st, srcs, "ref", "payroll")
    assert _rules(back) == _rules(ref)
    assert [f.id for f in back.fields] == [f.id for f in st.fields]
    assert back.name == "my map"
    # settings the grid does not show are kept from the current fields
    assert {f.id: f.sensitive for f in back.fields} == {f.id: f.sensitive for f in st.fields}


def test_edit_in_excel_rename_new_field_delete(mapped, profile, sources):
    st, srcs = mapped
    wb = openpyxl.load_workbook(io.BytesIO(grid_to_excel(st, srcs)))
    ws = wb["Mapping"]
    nf = len(FIELD_COLS)
    for row in ws.iter_rows(min_row=2):
        if row[0].value == "TAX TOTAL":
            row[0].value = "Income Tax Total"          # rename
        if row[-1].value == "SNO":
            row[6].value = "Yes"                        # delete
    ws.insert_rows(2)
    new = ["Bonus Arrears", "number", "measure", "Earnings", "Yes", "No", "No", "Bonus Arr", NOT_IN_FILE, ""]
    for i, v in enumerate(new, 1):
        ws.cell(row=2, column=i, value=v)
    buf = io.BytesIO()
    wb.save(buf)
    t = template_from_grid(buf.getvalue(), "t.xlsx", st.fields, "payroll")
    ids = {f.id: f for f in t.fields}
    assert "SNO" not in ids
    tax = next(f for f in t.fields if f.label == "Income Tax Total")
    assert tax.id.startswith("TAX")                     # same field, new name
    bonus = next(f for f in t.fields if f.label == "Bonus Arrears")
    assert bonus.one_time and bonus.group.value == "Earnings" and bonus.origin == "user"
    assert any(e.field_id == bonus.id and e.header_key == "BONUSARR" for e in t.entries)
    assert nf == 7
    st2 = auto_map(profile, sources[:1], t)
    assert st2.cell(sources[0].source_id, "CODE").status == "template"


def _edited(st, srcs, edit) -> bytes:
    wb = openpyxl.load_workbook(io.BytesIO(grid_to_excel(st, srcs)))
    edit(wb["Mapping"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_apply_sets_grid_exactly_and_deleted_fields_stay_deleted(mapped, profile):
    """Regression: Delete = Yes used to come back as 'new field' after applying the file."""
    st, srcs = mapped
    gone = ["GENDER", "DOJ"]

    def edit(ws):
        for row in ws.iter_rows(min_row=2):
            if row[-1].value in gone:
                row[6].value = "Yes"
    g = read_grid(_edited(st, srcs, edit), "t.xlsx", st.fields)
    new, notes = apply_grid(g, profile, srcs)
    ids = [f.id for f in new.fields]
    assert not set(gone) & set(ids)                                     # still deleted
    assert ids[: len(g.fields)] == [f.id for f in g.fields]             # file order kept
    for s in srcs:
        names = {c.name for c in s.columns}
        for h in ("GENDER", "DOJ"):
            if h in names:
                assert h in new.ignored[s.source_id]                    # columns left out
    assert blocking_issues(new, srcs, profile.primary_key) == []        # ready to consolidate
    assert any("deleted" in n for n in notes)


def test_apply_uses_the_heading_written_per_file(mapped, profile):
    st, srcs = mapped
    nf = len(FIELD_COLS)

    def edit(ws):
        for row in ws.iter_rows(min_row=2):
            if row[-1].value == "TAX_TOTAL":
                row[nf].value = "ITAX"                                  # no longer a sum
            if row[-1].value == "SNO":
                row[nf].value = NOT_IN_FILE
    g = read_grid(_edited(st, srcs, edit), "t.xlsx", st.fields)
    new, _ = apply_grid(g, profile, srcs)
    sid = srcs[0].source_id
    tax = next(f.id for f in new.fields if f.label == "TAX TOTAL")
    assert new.cell(sid, tax).source_cols == ["ITAX"]
    assert new.cell(sid, "SNO").source_cols == []
    assert "ADDTAX" in [c for f in new.fields for c in new.cell(sid, f.id).source_cols]  # added as new field


def test_apply_reports_heading_missing_from_file(mapped, profile):
    st, srcs = mapped

    def edit(ws):
        for row in ws.iter_rows(min_row=2):
            if row[-1].value == "CODE":
                row[len(FIELD_COLS)].value = "EMPLOYEE NO"
    g = read_grid(_edited(st, srcs, edit), "t.xlsx", st.fields)
    with pytest.raises(ConfigError, match="EMPLOYEE NO"):
        apply_grid(g, profile, srcs)


def test_apply_other_files_by_heading_rules(mapped, profile, sources):
    """Next month's files are not in the grid file: they are mapped by heading rules."""
    st, srcs = mapped
    g = read_grid(grid_to_excel(st, srcs), "t.xlsx", st.fields)
    new, notes = apply_grid(g, profile, sources[:3])
    third = sources[2].source_id
    assert new.cell(third, "CODE").source_cols
    assert any("heading rules" in n for n in notes)


def test_semicolon_csv(mapped):
    st, srcs = mapped
    text = grid_to_csv(st, srcs).decode("utf-8-sig")
    import csv as _csv
    rows = list(_csv.reader(io.StringIO(text)))
    out = io.StringIO()
    _csv.writer(out, delimiter=";").writerows(rows)
    back = template_from_grid(out.getvalue().encode("utf-8"), "x.csv", st.fields, "payroll")
    assert len(back.entries) == len(to_template(st, srcs, "r", "payroll").entries)


def test_clear_errors(mapped):
    st, _ = mapped
    with pytest.raises(ConfigError, match="Master field"):
        template_from_grid(b"Heading,Field\nBasic,BASIC\n", "x.csv", st.fields, "payroll")
    bad = ("Master field,Type,Class,Group,One-time,Ignore,Delete,Apr-25\n"
           "PF,money,measure,Deductions,No,No,No,PF\n"
           "BASIC,number,measure,Earnings,No,No,No,BASIC\n"
           "HRA,number,measure,Earnings,No,No,No,BASIC\n")
    with pytest.raises(ConfigError) as e:
        template_from_grid(bad.encode(), "x.csv", st.fields, "payroll")
    assert "not a valid Type" in str(e.value) and "already used" in str(e.value)
    with pytest.raises(ConfigError, match=".xlsx, .csv"):
        template_from_grid(b"x", "x.txt", st.fields, "payroll")
