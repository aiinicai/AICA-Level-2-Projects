"""
Monthly PowerPoint compliance report (sent to the client).

Three sections, in this order:
  1. Timesheet Missed            (subtitle "Time Sheet Updates")
  2. StandUp Daily Missed        (subtitle "Daily Standup Updates")
  3. Team Daily Update Missed    (subtitle "Team Daily Updates")

Count = working days in the period on which the employee was expected (on the rolls, not a
weekly off / holiday, not on full-day leave) but the item is missing. Only people whose count
is at or above the section's minimum are listed. Interns get an asterisk.

Slide layout (16:9):
  navy bold title top-left   "Timesheet Missed – DEMOTECH | 1 Nov – 30 Nov 2026"
  italic subtitle below it, company logo top-right,
  up to two tables side by side (28 rows each), serial numbers continue across tables and
  slides; navy header band with the section name and period on two lines, then
  S.No | Name | Project | Count; rows grouped by project (A–Z) then name, project cells merged
  for consecutive rows of the same project; thin black borders; small centred font.
  Footer: "Private & Confidential" (left), "* Marked are interns." (right).
A section with nobody to show gets one slide saying "No defaulters".
"""
from __future__ import annotations

import datetime
import io
from dataclasses import dataclass, field
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

from .engine import DayData

NAVY = RGBColor(0x1E, 0x2A, 0x78)
INK = RGBColor(0x0F, 0x17, 0x2A)
GREY = RGBColor(0x64, 0x74, 0x8B)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
ROWS_PER_TABLE = 28

SECTIONS = [
    ("timesheet", "Timesheet Missed", "Time Sheet Updates"),
    ("standup", "StandUp Daily Missed", "Daily Standup Updates"),
    ("daily", "Team Daily Update Missed", "Team Daily Updates"),
]


@dataclass
class Line:
    employee: object
    name: str
    project: str
    count: int
    excluded: bool = False
    reason: str = ""


@dataclass
class Section:
    key: str
    title: str
    subtitle: str
    minimum: int
    lines: list = field(default_factory=list)

    @property
    def shown(self):
        return [x for x in self.lines if not x.excluded]


def period_label(start, end):
    if start.year == end.year:
        return f"{start.day} {start:%b} – {end.day} {end:%b %Y}"
    return f"{start.day} {start:%b %Y} – {end.day} {end:%b %Y}"


def compute(company, employees, start, end, minimums=None):
    minimums = minimums or {}
    D = DayData(company, employees, start, end)
    have = {"timesheet": D.hours, "standup": D.standup, "daily": D.daily}
    today = datetime.date.today()
    out = []
    for key, title, sub in SECTIONS:
        sec = Section(key, title, sub, max(1, int(minimums.get(key, 1) or 1)))
        for e in employees:
            missed = sum(1 for d in D.expected_days(e) if d <= today and (e.pk, d) not in have[key])
            if missed >= sec.minimum:
                sec.lines.append(Line(e, e.name + ("*" if e.is_intern else ""), str(e.project or "—"), missed))
        sec.lines.sort(key=lambda x: (x.project.lower(), x.name.lower()))
        out.append(sec)
    return out


# ------------------------------------------------------------------ drawing helpers
def _border(cell, color="000000", width=Pt(0.5)):
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        old = tcPr.find(qn(tag))
        if old is not None:
            tcPr.remove(old)
        ln = tcPr.makeelement(qn(tag), {"w": str(int(width)), "cap": "flat", "cmpd": "sng", "algn": "ctr"})
        solid = ln.makeelement(qn("a:solidFill"), {})
        clr = solid.makeelement(qn("a:srgbClr"), {"val": color})
        solid.append(clr)
        ln.append(solid)
        ln.append(ln.makeelement(qn("a:prstDash"), {"val": "solid"}))
        tcPr.append(ln)


def _text(cell, text, size=8, bold=False, color=INK, fill=WHITE, italic=False):
    cell.fill.solid()
    cell.fill.fore_color.rgb = fill
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.margin_left = cell.margin_right = Emu(36000)
    cell.margin_top = cell.margin_bottom = Emu(9000)
    tf = cell.text_frame
    tf.word_wrap = True
    lines = str(text).split("\n")
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.CENTER
        p.text = ""
        r = p.add_run()
        r.text = line
        r.font.size, r.font.bold, r.font.italic = Pt(size), bold, italic
        r.font.color.rgb = color
        r.font.name = "Calibri"
    _border(cell)


def _textbox(slide, x, y, w, h, text, size, bold=False, italic=False, color=INK, align=PP_ALIGN.LEFT):
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run()
    r.text = text
    r.font.size, r.font.bold, r.font.italic = Pt(size), bold, italic
    r.font.color.rgb = color
    r.font.name = "Calibri"
    return tb


def _frame(prs, company, sec, period):
    s = prs.slides.add_slide(prs.slide_layouts[6])          # blank
    W, H = prs.slide_width, prs.slide_height
    short = company.short_name or company.code
    _textbox(s, Inches(0.4), Inches(0.25), W - Inches(2.6), Inches(0.55), f"{sec.title} – {short} | {period}", 22,
             bold=True, color=NAVY)
    _textbox(s, Inches(0.4), Inches(0.78), W - Inches(2.6), Inches(0.35), sec.subtitle, 13, italic=True, color=GREY)
    logo = getattr(company, "logo", None)
    if logo:
        try:
            p = Path(logo.path)
            if p.exists() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".gif", ".bmp"):
                s.shapes.add_picture(str(p), W - Inches(2.0), Inches(0.2), height=Inches(0.75))
        except (ValueError, OSError):
            pass
    _textbox(s, Inches(0.4), H - Inches(0.45), Inches(4), Inches(0.3), "Private & Confidential", 9, color=GREY)
    _textbox(s, W - Inches(4.4), H - Inches(0.45), Inches(4), Inches(0.3), "* Marked are interns.", 9, color=GREY,
             align=PP_ALIGN.RIGHT)
    return s


def _table(slide, x, y, w, sec, period, chunk, first_sno):
    rows = len(chunk) + 2
    row_h = Inches(0.19)
    shape = slide.shapes.add_table(rows, 4, x, y, w, row_h * rows)
    tbl = shape.table
    tbl.first_row = tbl.horz_banding = False
    widths = [0.09, 0.43, 0.36, 0.12]
    for i, f in enumerate(widths):
        tbl.columns[i].width = int(w * f)
    for r in range(rows):
        tbl.rows[r].height = row_h
    tbl.rows[0].height = Inches(0.42)
    band = tbl.cell(0, 0)
    band.merge(tbl.cell(0, 3))
    _text(band, f"{sec.title}\n{period}", size=10, bold=True, color=WHITE, fill=NAVY)
    for c, label in enumerate(["S.No", "Name", "Project", "Count"]):
        _text(tbl.cell(1, c), label, size=8, bold=True, color=WHITE, fill=NAVY)
    for i, line in enumerate(chunk):
        r = i + 2
        _text(tbl.cell(r, 0), first_sno + i)
        _text(tbl.cell(r, 1), line.name)
        _text(tbl.cell(r, 3), line.count)
    # project column: merge consecutive rows of the same project
    i = 0
    while i < len(chunk):
        j = i
        while j + 1 < len(chunk) and chunk[j + 1].project == chunk[i].project:
            j += 1
        cell = tbl.cell(i + 2, 2)
        if j > i:
            cell.merge(tbl.cell(j + 2, 2))
        _text(cell, chunk[i].project)
        for k in range(i + 1, j + 1):
            _border(tbl.cell(k + 2, 2))
        i = j + 1
    return shape


def build(company, sections, start, end) -> bytes:
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    period = period_label(start, end)
    W = prs.slide_width
    gap, top = Inches(0.35), Inches(1.3)
    tw = int((W - Inches(0.8) - gap) / 2)
    for sec in sections:
        lines = sec.shown
        if not lines:
            s = _frame(prs, company, sec, period)
            _textbox(s, Inches(0.4), Inches(3.2), W - Inches(0.8), Inches(0.8), "No defaulters", 28, bold=True,
                     color=NAVY, align=PP_ALIGN.CENTER)
            continue
        chunks = [lines[i:i + ROWS_PER_TABLE] for i in range(0, len(lines), ROWS_PER_TABLE)]
        sno = 1
        for k in range(0, len(chunks), 2):
            s = _frame(prs, company, sec, period)
            for side, chunk in enumerate(chunks[k:k + 2]):
                _table(s, Inches(0.4) + side * (tw + gap), top, tw, sec, period, chunk, sno)
                sno += len(chunk)
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()
