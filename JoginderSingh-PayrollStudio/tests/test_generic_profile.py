"""The generic profile on non-payroll data: no column names are hard-coded anywhere.

Monthly sales files go through mapping, consolidation, the dashboard analytics
and all four exports with fields built only from the files' headers.
"""

import io

import openpyxl
import pandas as pd
import pytest
from pptx import Presentation
from streamlit.testing.v1 import AppTest

from core.analytics.bridge import bridge
from core.analytics.compare import compare, period_groups
from core.analytics.dashboard import key_measures, month_totals, movement
from core.analytics.filters import Filters
from core.config import load_profile
from core.consolidate import SourceBundle, consolidate
from core.mapping import auto_map, blocking_issues
from core.models import CleaningRules
from core.report import build_report
from exports.excel_report import build_excel_report
from exports.html_report import build_html
from exports.pdf_report import build_pdf
from exports.pptx_report import build_pptx
from sample_data.generate_sales import build_sales_months, write_sales_files
from tests.conftest import as_source, load_table
from ui.state import Workspace


@pytest.fixture(scope="module")
def generic():
    return load_profile("generic", synonyms={})


@pytest.fixture(scope="module")
def tables(tmp_path_factory, generic):
    files = write_sales_files(tmp_path_factory.mktemp("sales"))
    return [load_table(p, generic) for p in files]


@pytest.fixture(scope="module")
def mapped(generic, tables):
    return auto_map(generic, [as_source(i, t) for i, t in enumerate(tables)])


@pytest.fixture(scope="module")
def res(generic, tables, mapped):
    bundles = [SourceBundle(f"s{i}", t.file_name, t.file_name, t.sheet, t.period_guess.period, t.header_row, t)
               for i, t in enumerate(tables)]
    key = next(f.id for f in mapped.fields if f.label.upper() == "CUSTOMER CODE")
    return consolidate(bundles, mapped, generic, CleaningRules(profile_name="generic"), primary_key=[key])


def _fid(res, label):
    return next(f.id for f in res.fields if f.label.upper() == label)


def test_fields_come_from_headers(generic, tables, mapped):
    assert generic.fields == []
    assert all(t.period_guess.period is not None for t in tables)
    assert tables[1].header_row > 1  # title row above the header was skipped
    labels = {f.label.upper() for f in mapped.fields if not f.ignored}
    assert {"CUSTOMER CODE", "REGION", "UNITS", "GROSS SALES", "DISCOUNT", "NET SALES", "FREIGHT"} <= labels
    # "NET SALES" and "Net Sales" are one field, not two
    assert sum(1 for f in mapped.fields if f.label.upper() == "NET SALES") == 1
    key = next(f.id for f in mapped.fields if f.label.upper() == "CUSTOMER CODE")
    assert not blocking_issues(mapped, [as_source(i, t) for i, t in enumerate(tables)], [key])


def test_totals_equal_source_and_month_specific_blank(res):
    months = build_sales_months()
    net, freight = _fid(res, "NET SALES"), _fid(res, "FREIGHT")
    by = res.data.groupby("_period")[net].sum()
    for (p, rows), total in zip(months, by):
        assert total == pytest.approx(sum(r["NET SALES"] for r in rows))
    assert len(res.data) == sum(len(rows) for _, rows in months)
    assert res.count("error") == 0 and res.recon_ok
    mt = month_totals(res, res.data, [freight], [pd.Timestamp(p) for p in res.periods])
    assert mt[freight].iloc[:2].isna().all() and mt[freight].iloc[2:].notna().all()  # not in file = blank


def test_movement_bridge_and_compare(res):
    ms = key_measures(res, None)
    assert ms  # falls back to the measures found in the files
    net = _fid(res, "NET SALES")
    p = [pd.Timestamp(x) for x in res.periods]
    mv = movement(res, res.data, p[1])
    assert mv.opening + mv.joiners - mv.leavers == mv.closing
    for a, b in zip(p, p[1:]):
        br = bridge(res, res.data, net, a, b, "drivers", None)
        assert br.closes
        assert {s.label for s in br.steps} >= {"Leavers", "Joiners"}
    g = period_groups(res, "Quarter")
    assert list(g) == ["FY 2025-26 Q1", "FY 2025-26 Q2"]
    c = compare(res, res.data, "FY 2025-26 Q1", g["FY 2025-26 Q1"], "FY 2025-26 Q2", g["FY 2025-26 Q2"], ms)
    assert c.measures["A"].notna().all()


def test_all_four_exports_for_generic_data(res, generic):
    rep = build_report(res, res.data, generic, grain="Quarter", label_a="FY 2025-26 Q1", label_b="FY 2025-26 Q2",
                       filters=Filters(None, None, {}), title="Sales comparison")
    assert rep.bridge.closes and rep.components.empty
    assert len(Presentation(io.BytesIO(build_pptx(rep))).slides) >= 6
    assert build_pdf(rep).startswith(b"%PDF-")
    wb = openpyxl.load_workbook(io.BytesIO(build_excel_report(rep)))
    assert "Summary" in wb.sheetnames and "Components" not in wb.sheetnames
    h = build_html(rep)
    assert "Sales comparison" in h and "<script src" not in h


@pytest.mark.parametrize("module", ["executive", "comparison", "bridge", "trend", "key_analysis", "quality",
                                    "reports"])
def test_dashboard_pages_render_generic(res, module, tmp_path):
    ws = Workspace()
    ws.profile_name = "generic"
    ws.result = res
    script = tmp_path / f"{module}.py"
    script.write_text("from ui.theme import apply_theme\napply_theme()\n"
                      f"from ui.pages import {module} as page\npage.render()\n", encoding="utf-8")
    at = AppTest.from_file(str(script), default_timeout=60)
    at.session_state["ws"] = ws
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert not [e.value for e in at.error]
