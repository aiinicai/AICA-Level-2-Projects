"""User manual (PDF): the workflow step by step, with one small worked example from input to output.

The example is not typed by hand. Three tiny monthly files (5-6 dummy people) are
built in memory and run through the real engine - the same reading, mapping and
consolidation code the app uses - so every number in the "output" part of the
manual is what the program actually produces. No real data is used and nothing
is written to disk.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from xml.sax.saxutils import escape

import openpyxl
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    CondPageBreak, Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from core import __version__
from core.charts import AMBER, GRID, INK, MUTED, NAVY, TEAL
from core.fmt import inr
from core.log import get_logger
from core.paths import ROOT

log = get_logger("export.manual")

PAGE = A4
MARGIN = 16 * mm
WIDTH = PAGE[0] - 2 * MARGIN
LOGO = ROOT / "ui" / "assets" / "artemis_logo.png"
C_NAVY, C_TEAL, C_AMBER = colors.HexColor(NAVY), colors.HexColor(TEAL), colors.HexColor(AMBER)
C_INK, C_MUTED, C_GRID = colors.HexColor(INK), colors.HexColor(MUTED), colors.HexColor(GRID)
C_SOFT, C_TIP, C_WARN = colors.HexColor("#F1F5F9"), colors.HexColor("#ECFDF5"), colors.HexColor("#FFFBEB")

_S = {
    "title": ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=26, leading=31, textColor=C_NAVY),
    "subtitle": ParagraphStyle("subtitle", fontName="Helvetica", fontSize=13, leading=18, textColor=C_TEAL),
    "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=16, leading=20, textColor=C_NAVY,
                         spaceBefore=2, spaceAfter=8),
    "h2": ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=C_TEAL,
                         spaceBefore=8, spaceAfter=4),
    "body": ParagraphStyle("body", fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=C_INK, spaceAfter=4),
    "small": ParagraphStyle("small", fontName="Helvetica", fontSize=8, leading=10.5, textColor=C_MUTED),
    "bullet": ParagraphStyle("bullet", fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=C_INK,
                             leftIndent=12, bulletIndent=2, spaceAfter=2),
    "num": ParagraphStyle("num", fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=C_INK,
                          leftIndent=16, bulletIndent=0, spaceAfter=3),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=8, leading=10, textColor=C_INK),
    "cellr": ParagraphStyle("cellr", fontName="Helvetica", fontSize=8, leading=10, textColor=C_INK, alignment=2),
    "cellh": ParagraphStyle("cellh", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=colors.white),
    "cellhr": ParagraphStyle("cellhr", fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=colors.white,
                             alignment=2),
    "box": ParagraphStyle("box", fontName="Helvetica", fontSize=9, leading=12.5, textColor=C_INK),
    "step": ParagraphStyle("step", fontName="Helvetica-Bold", fontSize=9, leading=11, textColor=colors.white,
                           alignment=1),
    "stepsub": ParagraphStyle("stepsub", fontName="Helvetica", fontSize=7.5, leading=9.5,
                              textColor=colors.HexColor("#E2E8F0"), alignment=1),
}


def _p(text: str, style: str = "body") -> Paragraph:
    """Paragraph; ``text`` may use <b>, <i> and <br/> - everything else is escaped by the caller."""
    return Paragraph(text, _S[style])


def _e(text) -> str:
    return escape(str(text))


def _bullets(items: list[str], style: str = "bullet") -> list:
    return [Paragraph(x, _S[style], bulletText="•") for x in items]


def _steps(items: list[str]) -> list:
    return [Paragraph(x, _S["num"], bulletText=f"{i}.") for i, x in enumerate(items, 1)]


def _box(text: str, kind: str = "tip") -> Table:
    """Highlighted note: tip (green), note (grey) or caution (amber)."""
    label = {"tip": "TIP", "note": "NOTE", "caution": "CAUTION"}[kind]
    bg = {"tip": C_TIP, "note": C_SOFT, "caution": C_WARN}[kind]
    edge = {"tip": C_TEAL, "note": C_MUTED, "caution": C_AMBER}[kind]
    t = Table([[_p(f"<b>{label}</b>  {text}", "box")]], colWidths=[WIDTH])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("LINEBEFORE", (0, 0), (0, -1), 3, edge),
                           ("LEFTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 6),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return t


def _table(df: pd.DataFrame, widths: list[float] | None = None, right: tuple[str, ...] = (),
           bold_last: bool = False) -> Table:
    data = [[Paragraph(_e(c), _S["cellhr" if c in right else "cellh"]) for c in df.columns]]
    for _, r in df.iterrows():
        data.append([Paragraph(_e(v), _S["cellr" if c in right else "cell"]) for c, v in r.items()])
    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    style = [("BACKGROUND", (0, 0), (-1, 0), C_NAVY), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
             ("LINEBELOW", (0, 1), (-1, -1), 0.4, C_GRID),
             ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FAFBFC")]),
             ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if bold_last:
        style += [("BACKGROUND", (0, -1), (-1, -1), C_SOFT), ("LINEABOVE", (0, -1), (-1, -1), 0.8, C_NAVY)]
    t.setStyle(TableStyle(style))
    return t


def _flow() -> Table:
    """The four preparation steps and the two output areas as a strip of coloured boxes."""
    steps = [("1. Upload &amp; periods", "files in, months confirmed"),
             ("2. Column mapping", "columns matched to fields"),
             ("3. Cleaning rules", "optional fixes"),
             ("4. Validate &amp; consolidate", "one checked table"),
             ("Dashboard", "analyse"),
             ("Reports &amp; exports", "Excel, PDF, PPT, HTML")]
    cells, widths = [], []
    for i, (a, b) in enumerate(steps):
        cells.append([_p(a, "step"), _p(b, "stepsub")])
        widths.append((WIDTH - 5 * 5 * mm) / 6)
        if i < len(steps) - 1:
            cells.append(_p("<b>›</b>", "body"))
            widths.append(5 * mm)
    t = Table([cells], colWidths=widths, rowHeights=[17 * mm])
    style = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (0, 0), (-1, -1), "CENTER")]
    for i in range(0, len(cells), 2):
        col = C_NAVY if i < 8 else C_TEAL
        style += [("BACKGROUND", (i, 0), (i, 0), col)]
    t.setStyle(TableStyle(style))
    return t


# ---------------------------------------------------------------- worked example

HEADINGS = ["CODE", "EMP NAME", "DEPARTMENT", "DOJ", "BASIC", "HRA", "SPECIAL ALLOWANCE", "GROSSSALARY",
            "PF", "PROFTAX", "GROSSDED", "NETPAY", "Month"]
PEOPLE = [("E001", "Asha Rao", "Nursing", date(2021, 6, 1), 30000, 5000),
          ("E002", "Vikram Shah", "Admin", date(2019, 1, 15), 40000, 8000),
          ("E003", "Meena Iyer", "Laboratory", date(2022, 3, 10), 25000, 4000),
          ("E004", "Rahul Das", "Nursing", date(2023, 8, 1), 28000, 4500),
          ("E005", "Kiran Patel", "Admin", date(2020, 11, 2), 35000, 6000)]
JOINER = ("E006", "Neha Joshi", "Nursing", date(2025, 5, 5), 27000, 4000)
MONTHS = [date(2025, 4, 1), date(2025, 5, 1), date(2025, 6, 1)]
LEAVER_CODE, RAISE_CODE, RAISE = "E002", "E003", 3000


def _pay_row(p, month: date) -> list:
    code, name, dept, doj, basic, special = p
    if code == RAISE_CODE and month >= MONTHS[2]:
        basic += RAISE
    hra = round(basic * 0.4)
    gross = basic + hra + special
    pf, pt = round(basic * 0.12), 200
    return [code, name, dept, doj, basic, hra, special, gross, pf, pt, pf + pt, gross - pf - pt, month]


def example_rows(month: date) -> list[list]:
    """Dummy payroll rows for one month of the example (May: Neha joins; June: Vikram has left, Meena's raise)."""
    rows = [_pay_row(p, month) for p in PEOPLE if not (p[0] == LEAVER_CODE and month >= MONTHS[2])]
    if month >= MONTHS[1]:
        rows.append(_pay_row(JOINER, month))
    return rows


def example_files() -> list[tuple[str, bytes]]:
    """The three example input files (Apr-25.xlsx, May-25.xlsx, Jun-25.xlsx) as bytes."""
    out = []
    for m in MONTHS:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Salary"
        ws.append(HEADINGS)
        for r in example_rows(m):
            ws.append(r)
        buf = io.BytesIO()
        wb.save(buf)
        out.append((f"{m:%b-%y}.xlsx", buf.getvalue()))
    return out


_FOUND = {"column": "Month column", "filename": "file name", "sheet": "sheet name"}


@dataclass
class ExampleRun:
    """What the engine produced for the example."""

    files: list[str]
    periods: list[tuple[str, str, str]]   # file, detected period, detected from
    columns_per_file: int
    auto_cells: int
    unassigned: int
    rows: int
    errors: int
    warnings: int
    recon_ok: bool
    months: pd.DataFrame                  # Month, Headcount, Joiners, Leavers, Gross, Deductions, Net
    jun_gross_change: float
    leaver_gross: float
    raise_gross: float
    joiner_gross: float
    insights: list[str]


def run_example() -> ExampleRun:
    """Run the example through the real reading, mapping and consolidation code."""
    from core.analytics.dashboard import JOINERS, LEAVERS, insights, month_totals
    from core.analytics.summaries import HEADCOUNT
    from core.config import load_profile
    from core.consolidate import SourceBundle, consolidate
    from core.ingest import build_table, load_workbook_bytes, plan_sheets
    from core.mapping import SourceInfo, auto_map, status_counts, unassigned_columns
    from core.models import CleaningRules
    from core.periods import period_label

    prof = load_profile("payroll", synonyms={})
    tables = []
    for name, content in example_files():
        wb = load_workbook_bytes(name, content)
        plan = plan_sheets(wb)
        tables.append(build_table(wb, plan.sheets[0], None, prof.period_synonyms, prof.sensitive_header_patterns))
    srcs = [SourceInfo(f"s{i}", t.file_name, t.period_guess.period, t.columns) for i, t in enumerate(tables)]
    mapping = auto_map(prof, srcs)
    counts = status_counts(mapping)
    res = consolidate(
        [SourceBundle(f"s{i}", t.file_name, t.file_name, t.sheet, t.period_guess.period, t.header_row, t)
         for i, t in enumerate(tables)],
        mapping, prof, CleaningRules(profile_name="payroll"),
    )
    measures = ["GROSSSALARY", "GROSSDED", "NETPAY"]
    mt = month_totals(res, res.data, measures, list(res.periods))
    months = pd.DataFrame({
        "Month": [period_label(p) for p in mt.index],
        "Headcount": mt[HEADCOUNT].astype(int).tolist(),
        "Joiners": ["-" if pd.isna(x) else int(x) for x in mt[JOINERS]],
        "Leavers": ["-" if pd.isna(x) else int(x) for x in mt[LEAVERS]],
        "Gross salary": mt["GROSSSALARY"].tolist(), "Deductions": mt["GROSSDED"].tolist(),
        "Net pay": mt["NETPAY"].tolist(),
    })

    d = res.data
    may, jun = pd.Timestamp(MONTHS[1]), pd.Timestamp(MONTHS[2])
    g_may = d[d["_period"] == may].set_index("CODE")["GROSSSALARY"]
    g_jun = d[d["_period"] == jun].set_index("CODE")["GROSSSALARY"]
    common = g_may.index.intersection(g_jun.index)
    ex = res.exceptions
    lines = insights(res, d, jun, measures, ["DEPARTMENT"] if "DEPARTMENT" in d.columns else [], "Rs")
    return ExampleRun(
        files=[t.file_name for t in tables],
        periods=[(t.file_name, period_label(t.period_guess.period),
                  t.period_guess.detail or _FOUND.get(t.period_guess.source or "", "not found")) for t in tables],
        columns_per_file=len(tables[0].columns),
        auto_cells=counts.get("auto", 0),
        unassigned=sum(len(v) for v in unassigned_columns(mapping, srcs).values()),
        rows=len(d),
        errors=int((ex["severity"] == "error").sum()),
        warnings=int((ex["severity"] == "warning").sum()),
        recon_ok=bool(res.recon_ok),
        months=months,
        jun_gross_change=float(g_jun.sum() - g_may.sum()),
        leaver_gross=float(g_may.drop(index=common).sum()),
        raise_gross=float((g_jun[common] - g_may[common]).sum()),
        joiner_gross=float(g_jun.drop(index=common).sum()),
        insights=lines[:4],
    )


def _rs(v: float, signed: bool = False) -> str:
    s = "Rs " + inr(abs(v) if signed else v)
    return (("+" if v > 0 else "-" if v < 0 else "") + s) if signed else s


def _input_table(month: date) -> Table:
    cols = ["CODE", "EMP NAME", "DEPARTMENT", "BASIC", "HRA", "SPECIAL", "GROSS", "PF", "PROF TAX", "NET PAY"]
    rows = [[r[0], r[1], r[2], inr(r[4]), inr(r[5]), inr(r[6]), inr(r[7]), inr(r[8]), inr(r[9]), inr(r[11])]
            for r in example_rows(month)]
    df = pd.DataFrame(rows, columns=cols)
    w = [.07, .15, .14, .09, .08, .10, .10, .07, .09, .11]
    return _table(df, [WIDTH * x for x in w], right=tuple(cols[3:]))


# --------------------------------------------------------------------- document

def _cover(story: list) -> None:
    if LOGO.exists():
        im = Image(str(LOGO), width=38 * mm, height=38 * mm)
        im.hAlign = "LEFT"
        story += [Spacer(1, 18 * mm), im, Spacer(1, 10 * mm)]
    story += [_p("Payroll Consolidation &amp; Analytics Studio", "title"), Spacer(1, 4),
              _p("User manual", "subtitle"), Spacer(1, 14),
              _p(f"Version {_e(__version__)} · generated {datetime.now():%d-%b-%Y}", "body"),
              _p("Artemis Cardiac Care", "body"), Spacer(1, 16 * mm)]
    contents = ["What the program does", "Before you start: preparing your files", "The workflow at a glance",
                "Step 1 - Upload &amp; periods", "Step 2 - Column mapping", "Step 3 - Cleaning rules",
                "Step 4 - Validate &amp; consolidate", "Dashboard pages", "Reports &amp; exports",
                "Worked example: three months from input to output", "Security, privacy and housekeeping",
                "Troubleshooting and questions"]
    story += [_p("Contents", "h2")] + _steps(contents)
    story.append(PageBreak())


def _chapters(story: list) -> None:
    story += [_p("1. What the program does", "h1"),
              _p("The studio combines monthly payroll registers (one Excel or CSV file per month, or one workbook "
                 "with a sheet per month) into a single checked table, and then analyses it: headcount, joiners and "
                 "leavers, earnings and deductions, month-on-month and period comparisons, variance bridges and "
                 "data-quality checks. Results can be exported to Excel, PDF, PowerPoint and HTML.")]
    story += _bullets([
        "<b>Runs fully offline.</b> Nothing is sent over the internet; files stay on this computer.",
        "<b>Bank account numbers are masked</b> (last 4 characters) on screen and in every export. Under Security in the sidebar, the <i>Mask bank account numbers</i> switch can be turned off to keep full numbers; do so only if your policy allows it.",
        "<b>Downloaded reports show totals only</b> unless you tick <i>Include employee detail</i> on Reports &amp; exports. The <i>Show employee detail</i> switch at the top of every dashboard page (on by default) shows names and IDs on screen; switch it off for a totals-only view.",
        "<b>Nothing is dropped silently.</b> Every excluded row (blank, total, repeated header) is listed with "
        "its Excel row number and reason.",
    ])
    story += [_p("2. Before you start: preparing your files", "h1")]
    story += _bullets([
        "One row per employee per month, with a heading row at the top (title rows above it are fine - the "
        "program finds the heading row itself).",
        "An employee code column (for example CODE or Emp Code) so the same person can be followed across months.",
        "Amount columns as numbers (BASIC, HRA, GROSSSALARY, PF, NETPAY ...). Headings may differ between months; "
        "the mapping step matches them.",
        "The month can come from a Month column, the file name (Apr-25.xlsx, Salary_2025_04.xlsx ...) or the sheet "
        "name (Apr-25, April 2025 ...).",
        "Total and sub-total rows at the bottom are recognised and left out of the data automatically.",
    ])
    story.append(_box("Keep a copy of the original files. The program never changes them, but it is good practice "
                      "to keep the source registers with the reports you send.", "tip"))
    story += [_p("3. The workflow at a glance", "h1"), _flow(), Spacer(1, 6),
              _p("Work through the four <b>Data preparation</b> pages in order (left sidebar), then use the "
                 "<b>Dashboard</b> pages and <b>Reports &amp; exports</b>. The theme switch, version number and "
                 "this manual are in the top-right corner of every page.")]
    story.append(_table(pd.DataFrame([
        ("1", "Upload & periods", "Add files; check and confirm each month", "List of sources with confirmed months"),
        ("2", "Column mapping", "Check that columns are matched to master fields", "A mapping (can be saved as a template)"),
        ("3", "Cleaning rules", "Optional: adjust how values are cleaned", "Consistent values across months"),
        ("4", "Validate & consolidate", "Pick the employee key; run", "One table, exceptions, reconciliation"),
        ("", "Dashboard", "Choose period range, focus month, filters", "KPIs, charts, comparisons, bridges"),
        ("", "Reports & exports", "Pick periods and format", "Excel / PDF / PowerPoint / HTML files"),
    ], columns=["Step", "Page", "What you do", "What you get"]), [WIDTH * x for x in (.07, .2, .4, .33)]))

    story += [PageBreak(), _p("4. Step 1 - Upload &amp; periods", "h1")]
    story += _steps([
        "Choose the <b>Field profile</b>: <i>payroll</i> for salary registers, <i>generic</i> for other data "
        "(sales, expenses).",
        "Drag your files onto <b>Upload</b> (or click it). You can add files in several goes and mix single-month "
        "files with a workbook that has one sheet per month.",
        "Read the summary cards: files, rows loaded, rows excluded and the period span.",
        "In the <b>Periods</b> table check the <b>Month</b> and <b>Year</b> of every row. Correct a wrong one in "
        "place, then tick <b>Confirmed</b> - or press <b>Confirm all</b> when every month is right.",
        "Press <b>Continue to column mapping</b>.",
    ])
    story.append(_box("Two files may not have the same month. If you see a duplicate-month message, correct the "
                      "Month/Year of one row or remove the extra file under <i>File details</i>.", "caution"))
    story.append(_p("<b>File details</b> (below the table) is only needed when something looks wrong: choose other "
                    "sheets, change the header row, or look at the first 20 rows and the excluded rows."))

    story += [_p("5. Step 2 - Column mapping", "h1"),
              _p("Each master field (for example GROSSSALARY) is fed by one column of each month's file. The "
                 "program matches them automatically and colours each cell by how sure it is:")]
    story.append(_table(pd.DataFrame([
        ("Auto / Template", "Matched with high confidence or from a saved template", "Nothing"),
        ("Suggested - confirm", "Probable match (confidence 70-89)", "Check it and confirm"),
        ("Manual", "You chose the column", "Nothing"),
        ("New field", "A column with no master field yet", "Keep it, rename it or ignore it"),
        ("Not in file", "The month has no such column", "Nothing - counted as 0 in sums"),
    ], columns=["Status", "Meaning", "Your action"]), [WIDTH * x for x in (.25, .5, .25)]))
    story += _steps([
        "Use <b>Needs attention</b> to see only the cells to check; press <b>Confirm all suggestions</b> "
        "when they are right.",
        "To change a match, pick another column in the grid. To add several columns into one field, use "
        "<b>Field details &amp; sums</b>.",
        "Save the mapping as a <b>Template</b> so next month's files map in one click.",
        "To edit the mapping in Excel, open <b>Templates</b> and export it as Excel or CSV. The file has the "
        "same columns as the Mapping grid. Edit it, then import it and press <b>Apply this file to the "
        "mapping grid</b>. Templates need at least one uploaded sample file, so the export always shows "
        "the real headings of your own files.",
    ])
    story += [_p("6. Step 3 - Cleaning rules", "h1"),
              _p("Optional. Rules control how text, dates and amounts are cleaned (trimming spaces, upper-case "
                 "codes, date formats, treating blanks as zero). The defaults suit most payroll files; change them "
                 "only if the validation step reports values you do not expect.")]
    story += [_p("7. Step 4 - Validate &amp; consolidate", "h1")]
    story += _steps([
        "Check the <b>Primary key</b> - the field that identifies a person (normally CODE).",
        "Press <b>Run validation &amp; consolidation</b>.",
        "Read the cards: rows consolidated, closing headcount, errors, warnings and reconciliation.",
        "Look at the <b>Exceptions</b> tab. Errors must be reviewed; warnings and info are for your attention.",
        "<b>Reconciliation</b> compares rows and control totals with the source files - it should say OK.",
        "Use <b>Export workbook</b> for the consolidated Excel file, or <b>Open the dashboard</b>.",
    ])
    story.append(_box("If you change files, mapping, rules or the key later, the dashboard shows a notice until "
                      "you run the consolidation again.", "note"))

    story += [CondPageBreak(70 * mm), _p("8. Dashboard pages", "h1"),
              _p("The filter bar at the top is shared by every dashboard page: <b>Period range</b>, <b>Focus "
                 "month</b>, <b>Amounts in</b> (Rs, Lakhs, Crores) and <b>Filters</b> (department, location ...). Next to it is the <i>Show employee detail</i> switch (on by default).")]
    story.append(_table(pd.DataFrame([
        ("Executive summary", "KPI cards for the focus month vs the previous month, what changed, trends, movement"),
        ("Custom dashboard", "Top variance cases: pick any number of key fields (or all of them), an amount (secondary key), a coverage %, "
                             "a status (All, In both, Only in A, Only in B) and two periods; the largest changes are listed until they cover that % of the "
                             "total change. Download as Excel"),
        ("Field change check", "Which employees (by code) had a change in chosen fields such as bank account between two periods; Excel download for reconfirmation"),
        ("Comparison", "Any two months, quarters, half-years or years side by side"),
        ("Variance bridge", "How a total moved from A to B: joiners, leavers, pay changes, one-time items"),
        ("Trend", "Month-by-month lines and tables for any measure"),
        ("Key analysis", "People present / absent across months, revisions, largest changes"),
        ("Data quality", "Exceptions by month, reconciliation, field coverage"),
    ], columns=["Page", "Use it to see"]), [WIDTH * .25, WIDTH * .75]))
    story.append(Spacer(1, 4))
    story.append(_box("<b>Custom dashboard, example.</b> Number of key fields 2, Primary key 1 = Department, "
                      "Primary key 2 = Location, Secondary key = Gross salary, % of Secondary key = 25.00%, "
                      "A = Feb-26, B = Mar-26. The report lists the Department and Location pairs whose gross "
                      "salary changed most, from the largest down, until together they explain at least 25% of "
                      "the total change. Every field of the mapping grid can be a key (for example the "
                      "employee code); a report by employee code or name needs <i>Show employee detail</i> on. "
                      "A bank account key always shows masked values.", "tip"))
    story.append(Spacer(1, 4))
    story.append(_box("Every table has a toolbar at its top-right: show/hide columns, download as CSV, search and "
                      "full screen. Charts have zoom, pan and download buttons.", "tip"))
    story += [_p("9. Reports &amp; exports", "h1")]
    story += _steps([
        "Choose the comparison (for example two quarters), the unit and whether employee detail is included.",
        "Under <b>Output formats</b> tick the formats you need (<b>Excel</b>, <b>PDF</b>, <b>PowerPoint</b>, self-contained <b>HTML</b>), then click <b>Build selected reports</b>; only those are built and offered for download.",
        "Reports show totals only unless employee detail is switched on; bank account numbers are never included.",
    ])


def _example(story: list, run: ExampleRun) -> None:
    story += [PageBreak(), _p("10. Worked example: three months from input to output", "h1"),
              _p("A small hospital department pays five people in April. In May <b>Neha Joshi</b> joins; in June "
                 "<b>Vikram Shah</b> has left and <b>Meena Iyer</b> gets a raise of Rs 3,000 in basic pay. All names "
                 "are dummy. The tables below are the three input files; the results after them are produced by the "
                 "program itself.")]
    story.append(_p("Input", "h2"))
    for m, name in zip(MONTHS, run.files):
        story.append(KeepTogether([_p(f"<b>{_e(name)}</b> - sheet <i>Salary</i>, with a Month column", "body"),
                                   _input_table(m), Spacer(1, 6)]))
    story.append(_p("In the real files the columns also include DOJ, GROSSDED and Month; HRA is 40% of basic, PF "
                    "12% of basic and professional tax Rs 200.", "small"))

    story += [CondPageBreak(90 * mm), _p("What you do, and what the program shows", "h2"), _p("<b>Step 1 - Upload "
              "&amp; periods.</b> Upload the three files together. The program reads each file's month:")]
    story.append(_table(pd.DataFrame(run.periods, columns=["File", "Month found", "Found from"]),
                        [WIDTH * x for x in (.25, .2, .55)]))
    story.append(_p("All three are right, so press <b>Confirm all 3 period(s)</b>, then <b>Continue to column "
                    "mapping</b>."))
    mapped = ("every column was matched automatically" if run.unassigned == 0
              else f"{run.unassigned} column(s) still need a decision")
    story.append(_p(f"<b>Step 2 - Column mapping.</b> Each file has {run.columns_per_file} columns; {mapped} "
                    f"({run.auto_cells} cells show <i>Auto</i>). Nothing needs attention, so go on."))
    story.append(_p("<b>Step 3 - Cleaning rules.</b> Keep the defaults."))
    story.append(_p("<b>Step 4 - Validate &amp; consolidate.</b> Keep CODE as the primary key and press <b>Run "
                    "validation &amp; consolidation</b>. The cards show:"))
    story.append(_table(pd.DataFrame([
        ("Rows consolidated", f"{run.rows}", "5 (Apr) + 6 (May) + 5 (Jun)"),
        ("Errors / warnings", f"{run.errors} / {run.warnings}", "nothing to fix"),
        ("Reconciliation", "OK" if run.recon_ok else "Differences", "rows and totals agree with the files"),
    ], columns=["Card", "Value", "Why"]), [WIDTH * x for x in (.3, .2, .5)]))

    story += [CondPageBreak(80 * mm), _p("Output", "h2"),
              _p("<b>Month summary</b> (Validate &amp; consolidate, and the Trend page):")]
    mt = run.months.copy()
    for c in ("Gross salary", "Deductions", "Net pay"):
        mt[c] = mt[c].map(_rs)
    story.append(_table(mt, [WIDTH * x for x in (.12, .12, .1, .1, .19, .18, .19)],
                        right=("Headcount", "Joiners", "Leavers", "Gross salary", "Deductions", "Net pay")))
    story.append(_p("Joiners and leavers are not counted for the first month because there is no earlier month to "
                    "compare with.", "small"))
    story += [_p("<b>Executive summary, focus month Jun-25.</b> Gross salary moved by "
                 f"<b>{_rs(run.jun_gross_change, signed=True)}</b> against May-25. The <b>Variance bridge</b> page "
                 "explains it:"),
              _table(pd.DataFrame(
                  [("Gross salary, May-25", _rs(float(run.months['Gross salary'].iloc[1]))),
                   ("Leaver (Vikram Shah)", _rs(-run.leaver_gross, signed=True)),
                   ("Pay change of continuing staff (Meena Iyer's raise)", _rs(run.raise_gross, signed=True))]
                  + ([("Joiners in June", _rs(run.joiner_gross, signed=True))] if run.joiner_gross else [])
                  + [("Gross salary, Jun-25", _rs(float(run.months['Gross salary'].iloc[2])))],
                  columns=["Step", "Amount"]), [WIDTH * .7, WIDTH * .3], right=("Amount",), bold_last=True)]
    if run.insights:
        story += [Spacer(1, 4), _p("The <i>What changed</i> box for Jun-25 reads:")]
        story += _bullets([_e(x) for x in run.insights])
    story += [Spacer(1, 4),
              _p(f"<b>Exports.</b> <i>Export workbook</i> gives the consolidated Excel file ({run.rows} rows with file, "
                 "sheet and Excel row of every value). <i>Reports &amp; exports</i> turns any comparison - for example "
                 "Apr-25 vs Jun-25 - into an Excel, PDF, PowerPoint or HTML report.")]
    story.append(_box("Practise with the buttons on the Upload page: <i>Load dummy sample data</i> (12 monthly "
                      "files) or <i>Load dummy sample workbook</i> (one file with 12 month sheets). They use dummy "
                      "people only.", "tip"))


def _closing(story: list) -> None:
    story += [PageBreak(), _p("11. Security, privacy and housekeeping", "h1")]
    story += _bullets([
        "<b>App password</b> (sidebar - Security): optional; when set, the program asks for it on start.",
        "<b>About</b> (sidebar): version, and the folder where your data, settings and log are kept.",
        "<b>Clear all data</b> (sidebar): removes uploaded files, mappings and results from this computer. "
        "Saved templates and settings are kept.",
        "The log file holds counts and file/field names only - never salaries, names or account numbers.",
        "Always use the latest version: compare the <b>Version</b> badge in the top-right corner with the "
        "latest copy shared by your administrator.",
    ])
    story += [_p("12. Troubleshooting and questions", "h1")]
    story.append(_table(pd.DataFrame([
        ("A month shows 'not detected'", "Type the Month and Year in the Periods table and tick Confirmed."),
        ("Duplicate month message", "Two files or sheets have the same month: correct one or remove a file."),
        ("A column is 'New field'", "Map it to an existing field, keep it as a new field, or ignore it."),
        ("Totals differ in reconciliation", "Open Data quality; check excluded rows and sums in Field details."),
        ("Wrong header row", "File details - Header row: set the Excel row number of the headings."),
        ("A sheet was left out", "File details - Sheets to load: add it. The reason it was left out is shown."),
        ("Dashboard says data changed", "Run Validate & consolidate again."),
        ("The program does not open", "Close it from the tray icon and start Payroll Studio.exe again; keep the "
                                      "folder path short (for example on the Desktop)."),
    ], columns=["Problem", "What to do"]), [WIDTH * .32, WIDTH * .68]))


def _footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setStrokeColor(C_GRID)
    canvas.line(MARGIN, 12 * mm, PAGE[0] - MARGIN, 12 * mm)
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(C_MUTED)
    canvas.drawString(MARGIN, 8 * mm, f"Payroll Consolidation & Analytics Studio - User manual - version {__version__}")
    canvas.drawRightString(PAGE[0] - MARGIN, 8 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build_manual() -> bytes:
    """The complete user manual as PDF bytes."""
    run = run_example()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=PAGE, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN,
                            bottomMargin=18 * mm, title="Payroll Studio - User manual",
                            author="Payroll Consolidation & Analytics Studio", subject=f"User manual v{__version__}")
    story: list = []
    _cover(story)
    _chapters(story)
    _example(story, run)
    _closing(story)
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    data = buf.getvalue()
    log.info("User manual built: %d bytes", len(data))
    return data


@lru_cache(maxsize=1)
def manual_pdf() -> bytes:
    """Cached manual (built once per program start)."""
    return build_manual()
