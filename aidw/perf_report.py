"""Weekly / monthly employee performance report (Word + PDF) from performance.assess()."""
from __future__ import annotations

import datetime as dt
import re
import sqlite3
from pathlib import Path
from xml.sax.saxutils import escape

from . import performance as perf
from .config import Config
from .docgen import _pdf_font
from .viewer.queries import fmt_duration

BANNER = ("DRAFT FOR HUMAN REVIEW. This is an automated, explainable assessment of recorded work - it is "
          "not a decision. It must not be used on its own for disciplinary, promotion or compensation "
          "decisions. You may contest any item (section 9).")


def _peer_text(p: dict) -> str:
    peer = p["peer"]
    if peer["status"] == "insufficient data":
        return "insufficient data"
    return f"{peer['status']} ({peer['ratio']:.2f}x) [{p['confidence']}]"


def _own_text(p: dict) -> str:
    own = p["own"]
    if own["status"] == "insufficient data":
        return "insufficient data"
    return f"{own['status']} ({own['change']:+.0%})"


def build_spec(a: dict) -> list[tuple]:
    kind_word = "Weekly" if a["kind"] == "week" else "Monthly"
    who = a["display_name"] + (f" - {a['role']}" if a["role"] else "") + \
        (f", {a['department']}" if a["department"] else "")
    spec: list[tuple] = [
        ("title", f"{kind_word} performance review: {who}"),
        ("note", f"Period {a['start']} to {a['end']} (compared with {a['previous'][0]} to {a['previous'][1]}). "
                 f"Benchmarks come from observed work of colleagues over the last "
                 f"{a['parameters']['benchmark_days']} days."),
        ("banner", BANNER),
        ("h", "1. Summary"),
        ("table", ["Indicator", "Value", "Context", "Data confidence"],
         [[i["label"], i["value"], i["context"], i["confidence"]] for i in a["indicators"]], [50, 28, 62, 25]),
        ("note", "Keyboard and mouse counts are never used as a measure of productivity. No overall score is "
                 "produced and employees are not ranked."),
        ("h", "2. Process by process"),
    ]
    if a["processes"]:
        rows = []
        for p in a["processes"]:
            pause = p["pause"]
            rows.append([p["name"], p["runs"], fmt_duration(p["median_sec"]), _peer_text(p), _own_text(p),
                         f"{pause['ratio']:.0%} (normal about {pause['expected']:.0%})"
                         + (" - above normal" if pause["flagged"] else ""),
                         f"{p['adherence']:.0%}" if p["adherence"] is not None else "-"])
        spec.append(("table", ["Process", "Runs", "Median time", "Compared with colleagues",
                               "Compared with own previous period", "Pauses", "Usual method"],
                     rows, [34, 11, 20, 32, 30, 33, 14]))
        spec.append(("note", "Median time excludes time when software was 'Not Responding'. 'Insufficient data' "
                             "means too few runs to draw any conclusion."))
    else:
        spec.append(("p", "No process runs were observed in this period."))

    def section(title: str, items: list[dict], empty: str) -> None:
        spec.append(("h", title))
        if items:
            spec.append(("bullets", [f"{o['text']}  Evidence: {o['evidence']}." for o in items]))
        else:
            spec.append(("p", empty))

    ob = a["observations"]
    section("3. Strengths", ob["strengths"], "None identified with enough evidence in this period.")
    section("4. Bottlenecks and delays", ob["bottlenecks"], "None identified with enough evidence in this period.")
    section("5. Training recommendations", ob["training"], "No recommendation - nothing in this period points to one.")
    section("6. Process improvement and automation opportunities", ob["improvements"] + ob["automation"],
            "None identified in this period.")
    spec.append(("h", "7. Quality and accuracy"))
    q = a["quality"]
    if q["measured"]:
        spec.append(("p", f"{q['items']} item(s) were checked by a reviewer: {q['errors']} with errors "
                          f"(accuracy {q['accuracy']:.1%}) and {q['rework']} needing rework "
                          f"({q['rework_rate']:.1%}). {q['note']}"))
    else:
        spec.append(("p", q["note"]))
    spec.append(("h", "8. Contested items"))
    if a["contests"]:
        spec.append(("table", ["Item", "Employee's comment", "Status", "Reviewer's note"],
                     [[c["subject"], c["comment"], c["status"], c["resolution_note"] or "awaiting review"]
                      for c in a["contests"]], [40, 62, 22, 50]))
    else:
        spec.append(("p", "No items have been contested for this period."))
    spec.append(("h", "9. How to contest, and how this was calculated"))
    spec.append(("p", "If you think any item is wrong or unfair - for example because of a special case, training "
                      "duty or a tool problem - tell your administrator. It is recorded, reviewed by a person and "
                      "the outcome is added to this report."))
    prm = a["parameters"]
    spec.append(("bullets", [
        f"A process run needs at least {prm['min_runs']} runs before it is compared; colleague benchmarks need "
        f"at least {prm['min_peer_employees']} colleagues and {prm['min_peer_runs']} runs.",
        f"'Similar' means within {prm['similar_band']:.0%} of the benchmark.",
        "Expected pauses depend on the kind of work: data entry "
        f"{prm['pause_floor']['data entry']:.0%}, mixed {prm['pause_floor']['mixed']:.0%}, review/reading "
        f"{prm['pause_floor']['review / reading']:.0%} of task time, or the colleagues' normal level if higher; "
        f"flagged only when {prm['pause_margin']:.0%} above that.",
        *a["limits"]]))
    return spec


# --------------------------------------------------------------------- renderers
def render_docx(spec: list[tuple], path: Path) -> Path:
    from docx import Document
    from docx.shared import Pt, RGBColor

    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10)
    for item in spec:
        kind = item[0]
        if kind == "title":
            doc.add_heading(item[1], 0)
        elif kind == "h":
            doc.add_heading(item[1], 1)
        elif kind in ("p",):
            doc.add_paragraph(item[1])
        elif kind in ("note", "banner"):
            r = doc.add_paragraph().add_run(item[1])
            r.italic = True
            r.font.color.rgb = RGBColor(0x80, 0x40, 0x00) if kind == "banner" else RGBColor(0x70, 0x70, 0x70)
            if kind == "banner":
                r.bold = True
        elif kind == "bullets":
            for b in item[1]:
                doc.add_paragraph(str(b), style="List Bullet")
        elif kind == "table":
            _, headers, rows, widths = item
            t = doc.add_table(rows=1, cols=len(headers))
            t.style = "Light Grid Accent 1"
            t.autofit = False
            for i, h in enumerate(headers):
                t.rows[0].cells[i].text = h
            for row in rows:
                cells = t.add_row().cells
                for i, v in enumerate(row):
                    cells[i].text = str(v)
            from docx.shared import Mm
            for row in t.rows:
                for i, wmm in enumerate(widths):
                    row.cells[i].width = Mm(wmm)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    return path


def render_pdf(spec: list[tuple], path: Path, footer: str) -> Path:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    reg, bold = _pdf_font()
    base = ParagraphStyle("b", fontName=reg, fontSize=9.5, leading=13)
    small = ParagraphStyle("s", parent=base, fontSize=8, leading=10.5)
    sty = {
        "title": ParagraphStyle("t", parent=base, fontName=bold, fontSize=17, leading=21, spaceAfter=6,
                                textColor=colors.HexColor("#1F3864")),
        "h": ParagraphStyle("h", parent=base, fontName=bold, fontSize=12.5, leading=16, spaceBefore=10,
                            spaceAfter=3, keepWithNext=1, textColor=colors.HexColor("#1F3864")),
        "note": ParagraphStyle("n", parent=base, textColor=colors.HexColor("#707070"), fontSize=8.5, leading=11),
        "banner": ParagraphStyle("bn", parent=base, fontName=bold, textColor=colors.HexColor("#804000")),
        "p": base,
    }
    P = lambda t, s=base: Paragraph(escape(str(t)), s)  # noqa: E731
    story: list = []
    page = landscape(A4)
    avail = (page[0] - 36 * mm) / mm
    for item in spec:
        kind = item[0]
        if kind in sty:
            story.append(P(item[1], sty[kind]))
        elif kind == "bullets":
            for b in item[1]:
                story.append(P("• " + str(b), small))
        elif kind == "table":
            _, headers, rows, widths = item
            scale = avail / sum(widths)
            data = [[P(h, ParagraphStyle("th", parent=small, fontName=bold, textColor=colors.white))
                     for h in headers]] + [[P(c, small) for c in r] for r in rows]
            t = Table(data, colWidths=[w * scale * mm for w in widths], repeatRows=1)
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3864")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B0B0B0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5FA")])]))
            story.append(t)
            story.append(Spacer(1, 3))

    def footer_fn(canvas, doc_):
        canvas.saveState()
        canvas.setFont(reg, 8)
        canvas.setFillColor(colors.HexColor("#707070"))
        canvas.drawString(18 * mm, 9 * mm, footer + " - draft for human review")
        canvas.drawRightString(page[0] - 18 * mm, 9 * mm, f"Page {doc_.page}")
        canvas.restoreState()

    path.parent.mkdir(parents=True, exist_ok=True)
    SimpleDocTemplate(str(path), pagesize=page, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=14 * mm,
                      bottomMargin=16 * mm, title=footer, author="AI Digital Workforce"
                      ).build(story, onFirstPage=footer_fn, onLaterPages=footer_fn)
    return path


def generate_report(conn: sqlite3.Connection, cfg: Config, reports_dir: Path, username: str,
                    kind: str, day: dt.date, *, formats: tuple[str, ...] = ("docx", "pdf"),
                    actor: str = "system") -> tuple[list[Path], dict]:
    bad = set(formats) - {"docx", "pdf"}
    if bad or not formats:
        raise ValueError("formats must be 'docx' and/or 'pdf'")
    a = perf.assess(conn, cfg, username, kind, day)
    spec = build_spec(a)
    slug = re.sub(r"[^A-Za-z0-9]+", "_", username).strip("_") or "employee"
    base = reports_dir / "performance" / f"{slug}_{kind}_{a['start']}"
    files: list[Path] = []
    if "docx" in formats:
        files.append(render_docx(spec, base.with_suffix(".docx")))
    if "pdf" in formats:
        files.append(render_pdf(spec, base.with_suffix(".pdf"),
                                f"{a['display_name']} - {kind} {a['start']}"))
    perf.save_report_record(conn, a, actor, [f.name for f in files])
    return files, a
