"""Phase 5: PowerPoint, PDF, Excel and HTML exports of the comparison."""

import base64
import io
import re
import zlib
import zipfile

import openpyxl
import pandas as pd
import pytest
from pptx import Presentation

from core.analytics.compare import compare, period_groups
from core.analytics.dashboard import key_measures
from core.analytics.filters import Filters, apply_filters
from core.consolidate import SourceBundle, consolidate
from core.mapping import auto_map
from core.models import CleaningRules
from core.report import bridge_axis, build_report, nice_step
from exports.excel_report import build_excel_report
from exports.html_report import build_html
from exports.pdf_report import build_pdf
from exports.pptx_report import build_pptx
from tests.conftest import as_source


@pytest.fixture(scope="module")
def res(profile, sample_tables):
    st_ = auto_map(profile, [as_source(i, t) for i, t in enumerate(sample_tables)])
    bundles = [SourceBundle(f"s{i}", t.file_name, t.file_name, t.sheet, t.period_guess.period, t.header_row, t)
               for i, t in enumerate(sample_tables)]
    return consolidate(bundles, st_, profile, CleaningRules(profile_name="payroll"))


def _rep(res, profile, detail=False, grain="Quarter", a="FY 2025-26 Q3", b="FY 2025-26 Q4", unit="Lakhs"):
    return build_report(res, res.data, profile, grain=grain, label_a=a, label_b=b, unit=unit,
                        filters=Filters(None, None, {}), detail=detail, title="Test report", company="Demo Org")


@pytest.fixture(scope="module")
def rep(res, profile):
    return _rep(res, profile)


@pytest.fixture(scope="module")
def files(rep):
    return {"pptx": build_pptx(rep), "pdf": build_pdf(rep), "xlsx": build_excel_report(rep),
            "html": build_html(rep).encode("utf-8")}


@pytest.fixture(scope="module")
def detail_files(res, profile):
    r = _rep(res, profile, detail=True)
    return r, {"pptx": build_pptx(r), "pdf": build_pdf(r), "xlsx": build_excel_report(r),
               "html": build_html(r).encode("utf-8")}


# ------------------------------------------------------------------ helpers

def pptx_text(data: bytes) -> str:
    prs = Presentation(io.BytesIO(data))
    out = []
    for s in prs.slides:
        for sh in s.shapes:
            if sh.has_text_frame:
                out.append(sh.text_frame.text)
            if sh.has_table:
                out += [c.text for row in sh.table.rows for c in row.cells]
    return "\n".join(out)


def xlsx_strings(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return "\n".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith(".xml"))


def pdf_text(data: bytes) -> str:
    """Raw page content (inflated) - enough to search for literal strings."""
    chunks = [data.decode("latin-1")]
    for m in re.finditer(rb"\bstream\r?\n(.*?)endstream", data, re.S):
        raw = m.group(1).strip()
        try:
            if raw.endswith(b"~>"):  # ReportLab: /ASCII85Decode then /FlateDecode
                raw = base64.a85decode(raw if raw.startswith(b"<~") else b"<~" + raw, adobe=True)
            chunks.append(zlib.decompress(raw).decode("latin-1"))
        except (ValueError, zlib.error):
            pass  # images and other binary streams
    return "\n".join(chunks)


def names_and_ids(res, profile, n=8):
    d = res.data[res.data["_period"].isin(period_groups(res, "Quarter")["FY 2025-26 Q4"])]
    names = [x for x in d[profile.name_field].dropna().astype(str).unique() if len(x) > 6][:n]
    ids = [x for x in d["_key"].unique() if x][:n]
    return names, ids


# -------------------------------------------------------------------- model

def test_report_matches_comparison(res, profile, rep):
    g = period_groups(res, "Quarter")
    c = compare(res, res.data, "FY 2025-26 Q3", g["FY 2025-26 Q3"], "FY 2025-26 Q4", g["FY 2025-26 Q4"],
                key_measures(res, profile))
    pd.testing.assert_frame_equal(rep.comparison.measures, c.measures)
    assert rep.bridge is not None and rep.bridge.closes
    assert rep.bridge_note  # quarters: bridge uses the last month of each
    assert rep.trend.shape[0] == len(res.periods)
    assert rep.detail_tables == {}
    assert not any(k.fid == "PAYDAYS" for k in rep.kpis)  # attendance is not a money KPI


def test_axis_helpers(rep):
    assert nice_step(37) == 10 and nice_step(0.9) == 0.2
    lo, hi, step = bridge_axis(rep.bridge)
    assert lo < min(rep.bridge.start, rep.bridge.end) < hi and step > 0
    assert lo % step == 0


# ------------------------------------------------------------- open & content

def test_pptx_opens(files, rep):
    prs = Presentation(io.BytesIO(files["pptx"]))
    assert len(prs.slides) >= 8
    charts = sum(1 for s in prs.slides for sh in s.shapes if sh.has_chart)
    assert charts >= 5  # bridge, dimension, earnings, deductions, trend (+ headcount)
    text = pptx_text(files["pptx"])
    assert rep.subtitle in text and "Residual" in text and "aggregates only" in text


def test_pdf_opens(files):
    data = files["pdf"]
    assert data.startswith(b"%PDF-") and data.rstrip().endswith(b"%%EOF")
    pages = len(re.findall(rb"/Type /Page\b", data))
    assert pages >= 6
    assert "Variance bridge" in pdf_text(data)


def test_excel_opens_and_formulas(files, rep):
    wb = openpyxl.load_workbook(io.BytesIO(files["xlsx"]))
    assert {"Summary", "By_Dimension", "Components", "Bridge", "Trend", "Data_Quality", "About"} <= set(wb.sheetnames)
    assert not {"Joiners", "Leavers", "Largest_changes"} & set(wb.sheetnames)
    ws = wb["Bridge"]
    resid = [r for r in ws.iter_rows() if r[0].value == "Residual (must be 0)"][0][1]
    assert str(resid.value).startswith("=") and "SUM(" in resid.value
    cached = openpyxl.load_workbook(io.BytesIO(files["xlsx"]), data_only=True)
    resid_v = [r for r in cached["Bridge"].iter_rows() if r[0].value == "Residual (must be 0)"][0][1].value
    assert abs(resid_v) < 0.005
    summ = cached["Summary"]
    gross = [r for r in summ.iter_rows(values_only=True) if r[0] == "GROSSSALARY"][0]
    m = rep.comparison.measures.set_index("field")
    assert gross[2] == pytest.approx(m.loc["GROSSSALARY", "A"]) and gross[3] == pytest.approx(m.loc["GROSSSALARY", "B"])
    assert gross[4] == pytest.approx(m.loc["GROSSSALARY", "Change"])


def test_html_self_contained(files, rep):
    h = files["html"].decode("utf-8")
    assert h.startswith("<!doctype html>")
    assert "<script src" not in h and "<link" not in h and "@import" not in h
    assert "Plotly.newPlot" in h and h.count('class="plotly-graph-div"') >= 6
    assert re.search(r'id="fig-bridge"', h) and 'id="bridge"' in h  # chart ids never collide with sections
    assert rep.subtitle in h and "aggregates only" in h


# ------------------------------------------------------------------ privacy

def test_aggregates_only_without_detail(res, profile, files):
    names, ids = names_and_ids(res, profile)
    texts = {"pptx": pptx_text(files["pptx"]), "xlsx": xlsx_strings(files["xlsx"]),
             "html": files["html"].decode("utf-8"), "pdf": pdf_text(files["pdf"])}
    for fmt, t in texts.items():
        leaked = [x for x in names + ids if x in t]
        assert not leaked, (fmt, leaked)


def test_detail_included_only_when_asked(res, profile, detail_files):
    r, f = detail_files
    assert {"Joiners", "Leavers", "Largest changes"} <= set(r.detail_tables)
    names, _ = names_and_ids(res, profile)
    joiner = r.detail_tables["Joiners"]
    who = str(joiner.iloc[0][res.label(profile.name_field)])
    assert who in pptx_text(f["pptx"]) and who in xlsx_strings(f["xlsx"]) and who in f["html"].decode("utf-8")
    assert who in pdf_text(f["pdf"])  # proves the PDF text search used by the privacy test works
    assert "contains employee detail" in pptx_text(f["pptx"])


def test_bank_accounts_never_exported(res, detail_files, sample_months):
    raw = {str(row["BANKACNO"]) for _, rows in sample_months for row in rows if row.get("BANKACNO")}
    assert raw
    _, f = detail_files
    blob = pptx_text(f["pptx"]) + xlsx_strings(f["xlsx"]) + f["html"].decode("utf-8") + pdf_text(f["pdf"])
    leaked = [a for a in list(raw)[:200] if a in blob]
    assert not leaked
    for t in detail_files[0].detail_tables.values():
        assert "BANKACNO" not in t.columns


def test_month_vs_month_and_rs_unit(res, profile):
    r = _rep(res, profile, grain="Month", a="Jun-25", b="Jul-25", unit="Rs")
    assert r.bridge is not None and r.bridge.closes and not r.bridge_note
    for fn in (build_pptx, build_pdf, build_excel_report):
        assert len(fn(r)) > 1000
    assert len(build_html(r)) > 1_000_000  # plotly.js is inline


def test_same_period_is_refused(res, profile):
    with pytest.raises(ValueError):
        _rep(res, profile, grain="Month", a="Jul-25", b="Jul-25")


def test_dimension_filtered_report(res, profile):
    """A filtered report (one department) still closes and builds every format."""
    dept = res.data["DEPARTMENT"].dropna().iloc[0]
    flt = Filters(None, None, {"DEPARTMENT": [dept]})
    r = build_report(res, apply_filters(res, flt), profile, grain="Month", label_a="Apr-25", label_b="May-25",
                     filters=flt)
    assert r.bridge.closes
    assert dept in r.filters_text
    assert any("Dimension filters" in n for n in r.notes)
    for fn in (build_pptx, build_pdf, build_excel_report, build_html):
        assert fn(r)
