from __future__ import annotations

import re

import openpyxl
import pytest
from pypdf import PdfReader

from core.models import DISCLAIMER
from export.files import export_files, unique_path
from export.model import build_model, default_file_name, sanitise_filename


@pytest.fixture(scope="module")
def series(processed):
    names = ["series_rahul_3.pdf", "series_rahul_1.pdf", "series_rahul_2.pdf"]
    reps = []
    for i, n in enumerate(names):
        r = processed[n][0]
        r.sequence = i
        reps.append(r)
    return reps


@pytest.fixture(scope="module")
def model(series, settings):
    return build_model(series, settings)


@pytest.fixture(scope="module")
def outputs(model, tmp_path_factory):
    d = tmp_path_factory.mktemp("export")
    xlsx, pdf = export_files(model, str(d))
    return xlsx, pdf


# ---- filenames -------------------------------------------------------------------------------

def test_filename_sanitising():
    assert sanitise_filename('Rahul/Sharma: <Report>*?"|') == "RahulSharma Report"
    assert sanitise_filename("../../evil") == "evil"
    assert sanitise_filename("CON") == "_CON"
    assert sanitise_filename("   ...  ") == "Report_Summary"
    out = sanitise_filename("Ré́ne O'Brien #1")                      # letters (any script) and digits are kept
    assert out == "Réne OBrien 1" and re.fullmatch(r"[\w ._-]+", out)
    assert default_file_name("Rahul Sharma", "2024-03-02") == "Rahul Sharma_Report_Summary_20240302"


def test_default_name_and_no_overwrite(model, tmp_path):
    assert model.default_name.endswith("_Report_Summary_20240302")
    a = export_files(model, str(tmp_path), excel=True, pdf=False)[0]
    b = export_files(model, str(tmp_path), excel=True, pdf=False)[0]
    assert a != b and b.endswith("(2).xlsx")
    assert unique_path(str(tmp_path), "x", "pdf").endswith("x.pdf")


# ---- Excel -----------------------------------------------------------------------------------

def test_excel_sheets_and_panes(outputs):
    wb = openpyxl.load_workbook(outputs[0])
    assert wb.sheetnames == ["Summary", "Comparison", "Trends", "Abnormal Only", "Extracted Data", "Needs Review", "Disclaimer"]
    ws = wb["Comparison"]
    assert ws.freeze_panes == "B5"                      # header rows and first column frozen
    assert wb["Abnormal Only"].freeze_panes == "B5"
    assert len(ws.conditional_formatting) >= 3


def test_excel_disclaimer_on_every_sheet(outputs):
    wb = openpyxl.load_workbook(outputs[0])
    for ws in wb.worksheets:
        texts = [str(c.value) for row in ws.iter_rows() for c in row if c.value]
        assert any(DISCLAIMER in t for t in texts), ws.title
        assert DISCLAIMER.split(" and ")[0] in ws.oddFooter.left.text.replace("&&", "&"), ws.title


def test_excel_summary_starts_with_movement_lists(outputs):
    ws = openpyxl.load_workbook(outputs[0])["Summary"]
    col = [str(r[0]) for r in ws.iter_rows(min_row=1, max_row=40, max_col=1, values_only=True)]
    pos = [col.index(t) for t in ("New abnormal", "Worsening", "Improving", "Normalised")]
    assert pos == sorted(pos)
    assert pos[0] < col.index("Values outside the printed reference range (latest report)")


def test_excel_formulas_and_cached_values(outputs, model):
    f = openpyxl.load_workbook(outputs[0])["Comparison"]
    v = openpyxl.load_workbook(outputs[0], data_only=True)["Comparison"]
    n = model.n_columns
    c_first = 2 + n + 1                                # 1-based column of "First value"
    hdr = [c.value for c in f[4]]
    assert hdr[c_first - 1] == "First value" and hdr[c_first + 1] == "Change" and hdr[c_first + 2] == "% change"
    checked = 0
    for r in range(5, f.max_row + 1):
        name = f.cell(r, 1).value
        row = next((x for x in model.rows if x.name == name), None)
        if row is None or row.abs_change is None:
            continue
        assert str(f.cell(r, c_first + 2).value).startswith("=")        # Change is a live formula
        assert str(f.cell(r, c_first + 3).value).startswith("=")        # % change is a live formula
        assert v.cell(r, c_first + 2).value == pytest.approx(row.abs_change, abs=1e-9)
        if row.pct_change is not None:
            assert v.cell(r, c_first + 3).value == pytest.approx(row.pct_change / 100.0, abs=1e-9)
        checked += 1
    assert checked >= 10


def test_excel_values_match_model_and_blanks_are_not_zero(outputs, model):
    ws = openpyxl.load_workbook(outputs[0])["Comparison"]
    by_name = {ws.cell(r, 1).value: r for r in range(5, ws.max_row + 1)}
    for row in model.rows:
        r = by_name[row.name]
        for i, c in enumerate(row.cells):
            got = ws.cell(r, 3 + i).value
            if c is None:
                assert got in (None, "")
            elif c.value is not None and not c.text.startswith(("<", ">")):
                assert got == pytest.approx(c.value)
            else:
                assert got == c.text


def test_excel_native_charts(outputs):
    ws = openpyxl.load_workbook(outputs[0])["Trends"]
    assert len(ws._charts) >= 1


def test_excel_needs_review_lists_only_low_confidence(outputs, model):
    ws = openpyxl.load_workbook(outputs[0])["Needs Review"]
    rows = [r for r in ws.iter_rows(min_row=1, values_only=True) if r[0] and r[0] in model.columns]
    assert len(rows) == len(model.review)


# ---- PDF -------------------------------------------------------------------------------------

def _pdf_text(path):
    rd = PdfReader(path)
    return rd, [p.extract_text() or "" for p in rd.pages]


def test_pdf_structure(outputs):
    rd, pages = _pdf_text(outputs[1])
    assert len(pages) >= 5
    assert "Executive summary" in pages[1]
    assert any("Abnormal findings" in p for p in pages)
    assert any("Comparison across reports" in p for p in pages)
    assert any("Trend charts" in p for p in pages)
    for i, p in enumerate(pages, 1):
        assert re.search(rf"Page {i} of {len(pages)}", p), i               # numbered footer
        assert "Automated summary for convenience only" in p, i             # disclaimer on every page


def test_pdf_comparison_page_is_landscape(outputs):
    rd, pages = _pdf_text(outputs[1])
    idx = next(i for i, p in enumerate(pages) if "Comparison across reports" in p)
    box = rd.pages[idx].mediabox
    assert float(box.width) > float(box.height)


def test_pdf_fonts_embedded(outputs):
    rd, _ = _pdf_text(outputs[1])
    used = set()
    for p in rd.pages:
        content = p.get_contents().get_data().decode("latin-1")
        res = p["/Resources"].get("/Font", {})
        # reportlab always lists (and no-op selects) Helvetica; only fonts that actually SHOW text matter
        for block in re.findall(r"BT(.*?)ET", content, re.S):
            if "Tj" not in block and "TJ" not in block:
                continue
            for key in re.findall(r"(/\S+)\s+[\d.]+\s+Tf", block):
                fo = res[key].get_object()
                used.add(str(fo["/BaseFont"]))
                assert "DejaVu" in str(fo["/BaseFont"]), key
                desc = fo["/DescendantFonts"][0].get_object() if "/DescendantFonts" in fo else fo
                assert "/FontDescriptor" in desc                                  # embedded subset, not a bare reference
    assert used, "no fonts found"


def test_excel_and_pdf_values_identical(outputs, model):
    """Every cell text on the comparison matrix is present in the PDF text (same model, same strings)."""
    _, pages = _pdf_text(outputs[1])
    blob = "\n".join(pages)
    ws = openpyxl.load_workbook(outputs[0])["Comparison"]
    by_name = {ws.cell(r, 1).value: r for r in range(5, ws.max_row + 1)}
    missing = []
    for row in model.rows:
        r = by_name[row.name]
        for i, c in enumerate(row.cells):
            if c is None:
                continue
            xv = ws.cell(r, 3 + i).value
            xt = c.text if isinstance(xv, str) else f"{xv}"
            if isinstance(xv, (int, float)):
                assert float(xv) == pytest.approx(c.value)
            if c.text not in blob:
                missing.append((row.name, c.text))
    assert not missing, missing[:5]


def test_pdf_splits_comparison_when_over_eight_dates(model, tmp_path):
    import copy

    from export.pdf import write_pdf

    m = copy.deepcopy(model)
    k = 10
    m.columns = [f"D{i + 1}" for i in range(k)]
    for r in m.rows:
        base = r.cells[0]
        r.cells = [base] * k
    write_pdf(m, str(tmp_path / "wide.pdf"))
    _, pages = _pdf_text(str(tmp_path / "wide.pdf"))
    blob = "\n".join(pages)
    assert "Dates 1 to 8 of 10" in blob and "Dates 9 to 10 of 10" in blob


def test_single_report_export(processed, settings, tmp_path):
    rep = processed["text_A_cbc_liver_kidney_suresh.pdf"][0]
    m = build_model([rep], settings)
    assert m.mode == "single"
    x, p = export_files(m, str(tmp_path))
    wb = openpyxl.load_workbook(x)
    assert wb.sheetnames[0] == "Summary"
    _, pages = _pdf_text(p)
    assert all("Automated summary for convenience only" in t for t in pages)
