"""PDF export (reportlab). Consumes ExportModel only, so it always agrees with the Excel file."""
from __future__ import annotations

import io
import os
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (BaseDocTemplate, Frame, Image, KeepTogether, NextPageTemplate, PageBreak, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle)

from .charts import trend_png
from .model import ExportModel, RowOut

MAX_DATE_COLS = 8
NAVY = colors.HexColor("#1f4e79")
PANEL = colors.HexColor("#dde6ee")
RED_BG, RED_FG = colors.HexColor("#f8d7da"), colors.HexColor("#842029")
BLUE_BG, BLUE_FG = colors.HexColor("#d6e4ff"), colors.HexColor("#1c3f8f")
AMBER_BG, AMBER_FG = colors.HexColor("#fff0c2"), colors.HexColor("#7a5200")
GREEN_BG = colors.HexColor("#d9f2e0")
GRID = colors.HexColor("#b8c4d0")

_FONTS_DONE = False


def _register_fonts() -> None:
    """DejaVu (shipped with matplotlib) covers micro, superscripts and comparison signs that the base-14 fonts lack."""
    global _FONTS_DONE
    if _FONTS_DONE:
        return
    import matplotlib

    d = os.path.join(matplotlib.get_data_path(), "fonts", "ttf")
    for name, fn in (("DejaVu", "DejaVuSans.ttf"), ("DejaVu-Bold", "DejaVuSans-Bold.ttf"),
                     ("DejaVu-Italic", "DejaVuSans-Oblique.ttf"), ("DejaVu-BoldItalic", "DejaVuSans-BoldOblique.ttf")):
        pdfmetrics.registerFont(TTFont(name, os.path.join(d, fn)))
    pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold", italic="DejaVu-Italic", boldItalic="DejaVu-BoldItalic")
    _FONTS_DONE = True


def _styles() -> dict[str, ParagraphStyle]:
    base = dict(fontName="DejaVu", fontSize=9, leading=12)
    return {
        "body": ParagraphStyle("body", **base),
        "small": ParagraphStyle("small", fontName="DejaVu", fontSize=7.5, leading=9.5),
        "cell": ParagraphStyle("cell", fontName="DejaVu", fontSize=7.8, leading=9.6),
        "cellc": ParagraphStyle("cellc", fontName="DejaVu", fontSize=7.8, leading=9.6, alignment=TA_CENTER),
        "head": ParagraphStyle("head", fontName="DejaVu-Bold", fontSize=7.8, leading=9.6, textColor=colors.white, alignment=TA_CENTER),
        "h1": ParagraphStyle("h1", fontName="DejaVu-Bold", fontSize=16, leading=20, textColor=NAVY, spaceAfter=6),
        "h2": ParagraphStyle("h2", fontName="DejaVu-Bold", fontSize=12, leading=15, textColor=NAVY, spaceBefore=8, spaceAfter=4),
        "title": ParagraphStyle("title", fontName="DejaVu-Bold", fontSize=26, leading=32, textColor=NAVY, spaceAfter=10),
        "disc": ParagraphStyle("disc", fontName="DejaVu-Italic", fontSize=9, leading=12, textColor=colors.HexColor("#7a1f1f"),
                               borderColor=colors.HexColor("#c58a8a"), borderWidth=0.8, borderPadding=6, backColor=colors.HexColor("#fff6f6")),
    }


def _p(text: str, style) -> Paragraph:
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)


class _NumberedCanvas(rl_canvas.Canvas):
    """Two-pass canvas so the footer can say 'Page X of Y'."""

    disclaimer = ""

    def __init__(self, *a, **kw):
        kw.setdefault("initialFontName", "DejaVu")       # no un-embedded base-14 font anywhere in the file
        super().__init__(*a, **kw)
        self._saved: list[dict] = []

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        n = len(self._saved)
        for st in self._saved:
            self.__dict__.update(st)
            self._footer(n)
            super().showPage()
        super().save()

    def _footer(self, total: int) -> None:
        w, _h = self._pagesize
        self.setStrokeColor(GRID)
        self.setLineWidth(0.5)
        self.line(15 * mm, 15 * mm, w - 15 * mm, 15 * mm)
        self.setFont("DejaVu-Italic", 7)
        self.setFillColor(colors.HexColor("#7a1f1f"))
        self.drawString(15 * mm, 10.5 * mm, self.disclaimer)
        self.setFont("DejaVu", 8)
        self.setFillColor(colors.black)
        self.drawRightString(w - 15 * mm, 6 * mm, f"Page {self._pageNumber} of {total}")


def _flag_style(flag: str):
    if flag == "H":
        return RED_BG, RED_FG
    if flag == "L":
        return BLUE_BG, BLUE_FG
    if flag == "A":
        return AMBER_BG, AMBER_FG
    return None, None


def _table(data, widths, extra=None, repeat=1) -> Table:
    t = Table(data, colWidths=widths, repeatRows=repeat)
    st = [("GRID", (0, 0), (-1, -1), 0.4, GRID), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
          ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
          ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3)]
    t.setStyle(TableStyle(st + (extra or [])))
    return t


def _chunks(n: int, size: int) -> list[range]:
    return [range(i, min(i + size, n)) for i in range(0, max(n, 1), size)]


def _fmt_change(row: RowOut) -> tuple[str, str]:
    from core.analyse import fmt_num

    chg = fmt_num(row.abs_change) if row.abs_change is not None else ""
    pct = f"{row.pct_change:+.1f}%" if row.pct_change is not None else ""
    return chg, pct


# ---------------------------------------------------------------------------------------------

def _cover(m: ExportModel, S) -> list:
    out = [Spacer(1, 30 * mm), _p(m.title, S["title"]), _p(m.patient_name, S["h1"])]
    info = [("Age / sex", m.patient_line), ("Laboratory", ", ".join(m.labs)),
            ("Reports", str(m.report_count)),
            ("Date range" if m.mode == "multi" else "Collection date",
             f"{m.date_from} to {m.date_to}" if m.mode == "multi" else m.summary.collection_date),
            ("Source files", "\n".join(m.source_files)), ("Generated on", m.generated_on)]
    rows = [[_p(k, S["small"]), _p(v or "-", S["body"])] for k, v in info]
    t = Table(rows, colWidths=[35 * mm, 125 * mm])
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.3, GRID), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    out += [t, Spacer(1, 14 * mm), _p(m.disclaimer, S["disc"])]
    return out


def _exec_summary(m: ExportModel, S) -> list:
    sm = m.summary
    out = [_p("Executive summary", S["h1"])]
    counts = [["Parameters read", "Within range", "Outside range", "No range printed", "Needs review"],
              [str(sm.total), str(sm.within), str(sm.outside), str(sm.no_range), str(sm.needs_review)]]
    t = Table([[_p(c, S["head"]) for c in counts[0]], [_p(c, S["cellc"]) for c in counts[1]]], colWidths=[34 * mm] * 5)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("GRID", (0, 0), (-1, -1), 0.4, GRID), ("TOPPADDING", (0, 0), (-1, -1), 4),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    out += [_p(f"Values described are from the latest report ({sm.collection_date}; date taken from: {sm.date_source}).", S["body"]), Spacer(1, 3), t, Spacer(1, 6)]
    if m.mode == "multi":
        out.append(_p("Movement between the earliest and the latest report", S["h2"]))
        rows = []
        for title in ("New abnormal", "Worsening", "Improving", "Normalised"):
            items = m.movement.get(title, [])
            rows.append([_p(title, S["cell"]), _p("; ".join(items) if items else "None", S["cell"])])
        t2 = Table(rows, colWidths=[35 * mm, 135 * mm])
        t2.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, GRID), ("BACKGROUND", (0, 0), (0, -1), PANEL), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        out.append(t2)
    if sm.critical:
        out.append(_p("Critical alerts", S["h2"]))
        for it in sm.critical:
            out.append(_p(f"• {it.name}: {it.value_text} {it.unit} ({it.direction}). {it.critical_reason}", S["body"]))
        out.append(_p(m.placeholder_note, S["small"]))
    if m.warnings or sm.warnings:
        out.append(_p("Warnings", S["h2"]))
        for w in dict.fromkeys(m.warnings + sm.warnings):
            out.append(_p(f"• {w}", S["small"]))
    out.append(_p("Within range (latest report)", S["h2"]))
    for panel, items in sm.within_by_panel.items():
        out.append(_p(f"{panel}: " + "; ".join(items), S["small"]))
        out.append(Spacer(1, 2))
    return out


def _abnormal(m: ExportModel, S) -> list:
    sm = m.summary
    out = [PageBreak(), _p("Abnormal findings (latest report)", S["h1"]),
           _p("Each value is described against the reference range printed on the report. This is not a diagnosis.", S["small"]), Spacer(1, 4)]
    if not sm.flagged:
        out.append(_p("No values outside the printed reference range.", S["body"]))
        return out
    head = ["Parameter", "Value", "Unit", "Reference range", "Direction", "% beyond", "Severity", "What it measures"]
    data = [[_p(h, S["head"]) for h in head]]
    extra = []
    for i, it in enumerate(sm.flagged, start=1):
        data.append([_p(it.name + (" (review)" if it.needs_review else ""), S["cell"]), _p(it.value_text, S["cellc"]), _p(it.unit, S["cellc"]),
                     _p(it.ref_text, S["cellc"]), _p(it.direction, S["cellc"]),
                     _p("" if it.deviation_pct is None else f"{it.deviation_pct:.1f}", S["cellc"]), _p(it.severity, S["cellc"]),
                     _p(it.description, S["cell"])])
        bg = RED_BG if it.direction == "above range" else BLUE_BG if it.direction == "below range" else AMBER_BG
        extra.append(("BACKGROUND", (1, i), (1, i), bg))
    out.append(_table(data, [34 * mm, 17 * mm, 15 * mm, 22 * mm, 20 * mm, 14 * mm, 15 * mm, 43 * mm], extra))
    return out


def _comparison(m: ExportModel, S, rows: list[RowOut], title: str) -> list:
    out = [NextPageTemplate("land"), PageBreak(), _p(title, S["h1"]),
           _p("Colour: red = above the range printed on that report, blue = below, amber = different from the expected result. "
              "Blank = parameter not on that report.", S["small"]), Spacer(1, 4)]
    if not rows:
        out.append(_p("Nothing to show.", S["body"]))
        return out
    n = m.n_columns
    chunks = _chunks(n, MAX_DATE_COLS)
    for k, rng in enumerate(chunks):
        last = k == len(chunks) - 1
        if len(chunks) > 1:
            out.append(_p(f"Dates {rng[0] + 1} to {rng[-1] + 1} of {n}", S["h2"]))
        head = ["Parameter", "Unit"] + [m.columns[i] for i in rng] + (["First", "Latest", "Change", "% change", "Trend"] if last else [])
        data = [[_p(h, S["head"]) for h in head]]
        extra = []
        ri = 0
        last_panel = None
        for row in rows:
            if row.panel != last_panel:
                ri += 1
                data.append([_p(row.panel, ParagraphStyle("pp", parent=S["cell"], fontName="DejaVu-Bold"))] + [""] * (len(head) - 1))
                extra += [("SPAN", (0, ri), (-1, ri)), ("BACKGROUND", (0, ri), (-1, ri), PANEL)]
                last_panel = row.panel
            ri += 1
            line = [_p(row.name + (" ⚑" if row.range_changed else ""), S["cell"]), _p(row.unit, S["cellc"])]
            for j, i in enumerate(rng):
                c = row.cells[i]
                line.append(_p("" if c is None else c.text, S["cellc"]))
                if c is not None:
                    bg, _fg = _flag_style(c.flag)
                    if bg is not None:
                        extra.append(("BACKGROUND", (2 + j, ri), (2 + j, ri), bg))
            if last:
                chg, pct = _fmt_change(row)
                from core.analyse import fmt_num

                line += [_p(fmt_num(row.first) if row.first is not None else "", S["cellc"]),
                         _p(fmt_num(row.latest) if row.latest is not None else "", S["cellc"]),
                         _p(chg, S["cellc"]), _p(pct, S["cellc"]), _p(row.trend, S["cellc"])]
            data.append(line)
        avail = landscape(A4)[0] - 30 * mm
        fixed = 52 * mm + 16 * mm + (96 * mm if last else 0)
        dw = max(14 * mm, min(24 * mm, (avail - fixed) / max(len(rng), 1)))
        widths = [52 * mm, 16 * mm] + [dw] * len(rng) + ([16 * mm, 16 * mm, 16 * mm, 16 * mm, 32 * mm] if last else [])
        out.append(_table(data, widths, extra))
        out.append(Spacer(1, 6))
    flagged = [r for r in rows if r.range_changed]
    if flagged:
        out.append(_p("⚑ Reference range changed between reports (each value above is flagged against its own report's range):", S["small"]))
        for r in flagged:
            out.append(_p(f"{r.name}: {r.range_note}", S["small"]))
    return out


def _trend_pages(m: ExportModel, S) -> list:
    out = [NextPageTemplate("port"), PageBreak(), _p("Trend charts", S["h1"]),
           _p("Abnormal and changed parameters first. The green band is the reference range printed on each report.", S["small"]), Spacer(1, 4)]
    if not m.trends:
        out.append(_p("No parameter has two or more numeric values to chart.", S["body"]))
        return out
    imgs = []
    for t in m.trends:
        png = trend_png(t)
        imgs.append(Image(io.BytesIO(png), width=88 * mm, height=58.7 * mm))
    rows = [imgs[i:i + 2] + [""] * (2 - len(imgs[i:i + 2])) for i in range(0, len(imgs), 2)]
    t = Table(rows, colWidths=[92 * mm, 92 * mm], rowHeights=[62 * mm] * len(rows))
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    out.append(t)
    return out


def _narratives(m: ExportModel, S) -> list:
    out = [PageBreak(), _p("Impressions and narrative text", S["h1"]),
           _p("Text copied from narrative reports (e.g. imaging). It is not compared numerically and is not interpreted by this software.", S["small"]),
           Spacer(1, 4)]
    for lab, n in m.narratives:
        out.append(KeepTogether([_p(f"{lab} - {n.title}", S["h2"]), _p(n.text, S["body"])]))
    return out


def _disclaimer_page(m: ExportModel, S) -> list:
    return [PageBreak(), _p("Disclaimer", S["h1"]), _p(m.disclaimer, S["disc"]), Spacer(1, 8),
            _p("This summary was produced offline by MedCompare from the PDF report(s) listed on the cover page. "
               "Values are described against the reference range printed on each report; the software does not diagnose or advise treatment. "
               f"Values below the confidence threshold ({m.confidence_threshold:.2f}) were shown to the user for confirmation before export.", S["body"]),
            Spacer(1, 4), _p(m.placeholder_note, S["body"]), Spacer(1, 4),
            _p("Severity words (mild, moderate, marked) are descriptive cut-offs from settings and are not clinical grades.", S["body"])]


def write_pdf(model: ExportModel, path: str) -> str:
    _register_fonts()
    S = _styles()
    pw, ph = A4
    lw, lh = landscape(A4)
    m = model

    class Canvas(_NumberedCanvas):
        disclaimer = m.disclaimer

    doc = BaseDocTemplate(path, pagesize=A4, title=f"Report summary - {m.patient_name}", author="MedCompare", subject=m.disclaimer,
                          leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=20 * mm)
    port = PageTemplate(id="port", pagesize=A4, frames=[Frame(15 * mm, 20 * mm, pw - 30 * mm, ph - 35 * mm, id="fp")])
    land = PageTemplate(id="land", pagesize=landscape(A4), frames=[Frame(15 * mm, 20 * mm, lw - 30 * mm, lh - 35 * mm, id="fl")])
    doc.addPageTemplates([port, land])
    story: list = []
    story += _cover(m, S)
    story += [PageBreak()] + _exec_summary(m, S)
    story += _abnormal(m, S)
    story += _comparison(m, S, m.rows, "Comparison across reports" if m.mode == "multi" else "All parameters")
    story.append(NextPageTemplate("port"))
    story += _trend_pages(m, S) if m.mode == "multi" or m.trends else []
    if m.narratives:
        story += _narratives(m, S)
    story += _disclaimer_page(m, S)
    doc.build(story, canvasmaker=Canvas)
    return path
