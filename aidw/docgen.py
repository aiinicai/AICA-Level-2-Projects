"""Process documentation: builds a structured process definition from the observed
runs of a process type and renders it as Word (.docx) and PDF.

WHAT IS DERIVED FROM OBSERVATION (reliable): applications and time share, the
step-by-step sequence of a representative run, durations, clicks/keystrokes per
step, documents and sites handled, how runs differ, and performance statistics.

WHAT IS NOT DERIVED (never invented): objective, inputs, outputs, business rules,
decisions, exceptions, expected results and approval requirements cannot be read
from window titles and clicks. They are filled in by an administrator (viewer ->
Documentation -> Edit details). Until then the document says so explicitly.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sqlite3
import statistics
import time
from collections import Counter
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from .audit import log_action
from .discovery import context_of, display_name, generalise_label, normalise_key
from .viewer.queries import fmt_duration, safe_screenshot_path

DETAIL_FIELDS = {
    "objective": "Process objective",
    "inputs": "Input information",
    "outputs": "Output information",
    "business_rules": "Business rules",
    "decisions": "Decisions and conditions",
    "exceptions": "Exceptions",
    "expected_results": "Expected results",
    "approvals": "Approval requirements",
}
NOT_DETERMINED = ("Not determined automatically - to be completed by the process owner "
                  "(viewer > Documentation > Edit details).")
MAX_STEPS = 40
MAX_SCREENSHOTS = 15
MIN_STEP_SEC = 3.0
MAX_FIELD_CHARS = 5000


# ----------------------------------------------------------------------- details
def get_details(conn: sqlite3.Connection, type_id: int) -> dict[str, str]:
    row = conn.execute("SELECT * FROM process_docs WHERE process_type_id=?", (type_id,)).fetchone()
    return {k: (row[k] or "").strip() if row else "" for k in DETAIL_FIELDS}


def save_details(conn: sqlite3.Connection, type_id: int, fields: dict[str, str], actor: str) -> None:
    unknown = set(fields) - set(DETAIL_FIELDS)
    if unknown:
        raise ValueError(f"Unknown field(s): {', '.join(sorted(unknown))}")
    if conn.execute("SELECT 1 FROM process_types WHERE id=?", (type_id,)).fetchone() is None:
        raise ValueError(f"No process with id {type_id}.")
    merged = {**get_details(conn, type_id), **{k: (v or "").strip() for k, v in fields.items()}}
    for k, v in merged.items():
        if len(v) > MAX_FIELD_CHARS:
            raise ValueError(f"'{DETAIL_FIELDS[k]}' is too long (max {MAX_FIELD_CHARS} characters).")
    cols = ", ".join(DETAIL_FIELDS)
    conn.execute(
        f"INSERT INTO process_docs(process_type_id, {cols}, updated_by, updated_at) "
        f"VALUES (?{',?' * len(DETAIL_FIELDS)},?,?) ON CONFLICT(process_type_id) DO UPDATE SET "
        + ", ".join(f"{k}=excluded.{k}" for k in DETAIL_FIELDS)
        + ", updated_by=excluded.updated_by, updated_at=excluded.updated_at",
        (type_id, *[merged[k] for k in DETAIL_FIELDS], actor, time.time()))
    conn.commit()
    log_action(conn, actor, "process_details_saved",
               {"process_type_id": type_id, "fields": sorted(fields)})


def list_types_summary(conn: sqlite3.Connection, only_observed: bool = True,
                       min_sec: float = 30) -> list[dict]:
    rows = conn.execute(
        "SELECT t.id, t.name, COUNT(i.id) runs, COUNT(DISTINCT lower(i.username)) employees, "
        "AVG(i.active_sec) avg_sec FROM process_types t "
        "LEFT JOIN process_instances i ON i.process_type_id = t.id AND i.active_sec >= ? "
        "WHERE t.status <> 'ignored' GROUP BY t.id"
        + (" HAVING COUNT(i.id) > 0" if only_observed else "") + " ORDER BY t.name", (min_sec,)
    ).fetchall()
    out = []
    for r in rows:
        det = get_details(conn, r["id"])
        out.append({**dict(r), "filled": sum(1 for v in det.values() if v), "of": len(det)})
    return out


# ------------------------------------------------------------------------- model
def _segments_for(conn, instance_id: int) -> list[dict]:
    """The recorded windows of one run, cut to the run's own time span (a long segment can be
    shared by several screen-based runs) with key/click counts scaled to that share."""
    out = []
    for r in conn.execute(
            "SELECT s.*, l.weight AS w, i.start_ts AS i0, i.end_ts AS i1 FROM process_instance_segments l "
            "JOIN app_segments s ON s.id = l.segment_id JOIN process_instances i ON i.id = l.instance_id "
            "WHERE l.instance_id = ? ORDER BY s.start_ts", (instance_id,)):
        d = dict(r)
        d["start_ts"], d["end_ts"] = max(d["start_ts"], d.pop("i0")), min(d["end_ts"], d.pop("i1"))
        w = d.pop("w")
        d["click_count"] = round((d["click_count"] or 0) * w)
        d["key_count"] = round((d["key_count"] or 0) * w)
        if d["end_ts"] > d["start_ts"]:
            out.append(d)
    return out


def _steps(conn, segs: list[sqlite3.Row], origin: float, screenshots_root: Path | None,
           want_shots: bool) -> list[dict]:
    steps: list[dict] = []
    for s in segs:
        c = context_of(s["app_name"], s["window_title"], s["url_domain"])
        dur = max(0.0, s["end_ts"] - s["start_ts"])
        if steps and (steps[-1]["key"] == c.key or dur < MIN_STEP_SEC):
            st = steps[-1]            # same place, or a momentary glance: part of the previous step
        else:
            st = {"key": c.key, "label": c.label, "app": display_name(s["app_name"]),
                  "titles": [], "sec": 0.0, "clicks": 0, "keys": 0, "offset": s["start_ts"] - origin,
                  "shot_ts": []}
            steps.append(st)
        st["sec"] += dur
        st["clicks"] += s["click_count"] or 0
        st["keys"] += s["key_count"] or 0
        t = (s["window_title"] or "").strip()
        if t and t not in st["titles"]:
            st["titles"].append(t)
        st["shot_ts"].append((s["start_ts"], s["end_ts"]))
    for n, st in enumerate(steps, 1):
        st["n"] = n
        st["titles"] = st["titles"][:2]
        st["screenshot"] = None
        if want_shots and screenshots_root is not None and n <= MAX_SCREENSHOTS:
            for a, b in st["shot_ts"]:
                row = conn.execute("SELECT file_path FROM screenshots WHERE ts BETWEEN ? AND ? "
                                   "ORDER BY ts LIMIT 1", (a, b + 1)).fetchone()
                path = safe_screenshot_path(screenshots_root, row["file_path"]) if row else None
                if path:
                    st["screenshot"] = str(path)
                    break
        del st["shot_ts"]
    return steps


def build_model(conn: sqlite3.Connection, type_id: int, *, min_sec: float = 30,
                include_screenshots: bool = False,
                screenshots_root: Path | None = None, actor: str = "system") -> dict[str, Any]:
    ptype = conn.execute("SELECT * FROM process_types WHERE id=?", (type_id,)).fetchone()
    if ptype is None:
        raise ValueError(f"No process with id {type_id}.")
    runs = conn.execute("SELECT * FROM process_instances WHERE process_type_id=? AND active_sec >= ? "
                        "ORDER BY start_ts", (type_id, min_sec)).fetchall()
    if not runs:
        raise ValueError(f"'{ptype['name']}' has no observed runs of at least {int(min_sec)} seconds "
                         "yet. Run discovery first (run.bat discover --all).")
    actives = [r["active_sec"] for r in runs]

    # per-run ordered context sequence + context labels / app time
    app_time: Counter[str] = Counter()
    ctx_runs: dict[str, set[int]] = {}
    ctx_label: dict[str, str] = {}
    variants: Counter[tuple[str, ...]] = Counter()
    for r in runs:
        seq: list[str] = []
        if r["terms"]:                       # screen-based run: one process, recognised by on-screen words
            seq.append(generalise_label(ptype["name"]))
        for s in _segments_for(conn, r["id"]):
            c = context_of(s["app_name"], s["window_title"], s["url_domain"])
            nk, glabel = normalise_key(c.key), generalise_label(c.label)   # 'Sales 20-Nov' == 'Sales 21-Nov'
            ctx_label.setdefault(nk, glabel)
            ctx_runs.setdefault(nk, set()).add(r["id"])
            app_time[display_name(s["app_name"])] += max(0.0, s["end_ts"] - s["start_ts"])
            if not r["terms"] and (not seq or seq[-1] != glabel):
                seq.append(glabel)
        variants[tuple(seq)] += 1

    # representative run = closest to the median duration, preferring runs with several segments
    med = statistics.median(actives)
    pool = [r for r in runs if conn.execute(
        "SELECT COUNT(*) FROM process_instance_segments WHERE instance_id=?", (r["id"],)
    ).fetchone()[0] >= 2] or list(runs)
    rep = min(pool, key=lambda r: abs(r["active_sec"] - med))
    rep_segs = _segments_for(conn, rep["id"])
    steps = _steps(conn, rep_segs, rep["start_ts"], screenshots_root, include_screenshots)
    omitted = max(0, len(steps) - MAX_STEPS)
    steps = steps[:MAX_STEPS]

    total_app = sum(app_time.values()) or 1.0
    n_runs = len(runs)
    by_emp: dict[str, list[float]] = {}
    for r in runs:
        by_emp.setdefault(r["username"], []).append(r["active_sec"])
    details = get_details(conn, type_id)
    observed_docs = sorted(ctx_label[k] for k, ids in ctx_runs.items()
                           if k.split(":", 1)[0] not in ("app",))
    conditional = []
    if n_runs >= 3:
        conditional = [f"{ctx_label[k]} - appeared in {len(ids)} of {n_runs} observed runs"
                       for k, ids in sorted(ctx_runs.items(), key=lambda kv: len(kv[1]))
                       if 0 < len(ids) < n_runs]
    days = sorted({r["day"] for r in runs})
    recognition = ""
    if ptype["app"]:
        from . import screens
        grp = next((g for g in screens.list_groups(conn) if g["id"] == type_id), None)
        if grp:
            recognition = (f"Recognised automatically from on-screen words ({', '.join(grp['words'][:6])}) in "
                           f"{display_name(ptype['app'])}; group status: {grp['status']}"
                           + (" (name not yet confirmed by an administrator)." if grp["status"] == "auto" else "."))
    return {
        "recognition": recognition,
        "type_id": type_id, "name": ptype["name"], "source": ptype["source"],
        "generated_at": dt.datetime.now().strftime("%d %b %Y %H:%M"), "generated_by": actor,
        "details": details,
        "stats": {
            "runs": n_runs, "employees": len(by_emp), "days": len(days),
            "first_day": days[0], "last_day": days[-1],
            "avg": statistics.fmean(actives), "median": med, "min": min(actives),
            "max": max(actives), "total": sum(actives),
            "avg_switches": statistics.fmean(r["switches"] for r in runs),
            "avg_interrupted": statistics.fmean(r["interrupted_sec"] for r in runs),
            "avg_confidence": statistics.fmean(r["confidence"] for r in runs),
            "corrected_runs": sum(1 for r in runs if r["label_source"] == "rule"),
        },
        "applications": [{"name": a, "sec": t, "share": t / total_app}
                         for a, t in app_time.most_common()],
        "handled": observed_docs,
        "steps": steps, "steps_omitted": omitted,
        "representative": {"instance": rep["id"], "day": rep["day"], "user": rep["username"],
                           "active": rep["active_sec"]},
        "variants": [{"count": n, "sequence": list(seq)} for seq, n in variants.most_common(5)],
        "variant_total": len(variants),
        "conditional": conditional,
        "employees": [{"name": u, "runs": len(v), "avg": statistics.fmean(v)}
                      for u, v in sorted(by_emp.items())],
        "include_screenshots": include_screenshots,
    }


# --------------------------------------------------------------------- rendering
def _slug(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")
    return (s or "process")[:60]


def output_base(reports_dir: Path, model: dict) -> Path:
    reports_dir.mkdir(parents=True, exist_ok=True)
    return reports_dir / f"{_slug(model['name'])}_{dt.datetime.now():%Y%m%d_%H%M}"


def _detail_blocks(model: dict) -> list[tuple[str, str, list[str]]]:
    """(heading, admin text or '', observed hints) for the ten brief sections that are
    not purely observational."""
    m, d = model, model["details"]
    hints = {
        "objective": [],
        "inputs": [f"Observed handling of: {x}" for x in m["handled"]] or [],
        "outputs": [],
        "business_rules": [],
        "decisions": [f"Possible conditional step (condition not determined): {c}"
                      for c in m["conditional"]],
        "exceptions": ([f"Observed: on average {fmt_duration(m['stats']['avg_interrupted'])} per run "
                        "was spent in other windows (interruptions)."]
                       if m["stats"]["avg_interrupted"] >= 1 else []),
        "expected_results": [],
        "approvals": [],
    }
    return [(DETAIL_FIELDS[k], d[k], hints[k]) for k in DETAIL_FIELDS]


def _step_text(st: dict) -> str:
    bits = [f"Work in {st['label']}"]
    if st["clicks"] or st["keys"]:
        bits.append(f"{st['clicks']} click{'s' if st['clicks'] != 1 else ''}, "
                    f"{st['keys']} key press{'es' if st['keys'] != 1 else ''}")
    return "; ".join(bits)


def render_docx(model: dict, path: Path) -> Path:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Inches, Pt, RGBColor

    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10.5)
    st = model["stats"]
    doc.add_heading(f"Process: {model['name']}", 0)
    p = doc.add_paragraph()
    r = p.add_run(f"AUTO-GENERATED DRAFT - review required. Generated {model['generated_at']} by "
                  f"{model['generated_by']} from {st['runs']} observed run(s) between "
                  f"{st['first_day']} and {st['last_day']}.")
    r.italic = True
    r.font.color.rgb = RGBColor(0x80, 0x40, 0x00)
    if model.get("recognition"):
        q = doc.add_paragraph()
        qq = q.add_run(model["recognition"])
        qq.italic = True
        qq.font.color.rgb = RGBColor(0x70, 0x70, 0x70)

    def grey(text: str) -> None:
        q = doc.add_paragraph()
        rr = q.add_run(text)
        rr.italic = True
        rr.font.color.rgb = RGBColor(0x70, 0x70, 0x70)

    def table(headers: list[str], rows: list[list[str]], widths: list[float] | None = None):
        t = doc.add_table(rows=1, cols=len(headers))
        t.style = "Light Grid Accent 1"
        t.autofit = False
        for i, h in enumerate(headers):
            t.rows[0].cells[i].text = h
        for row in rows:
            cells = t.add_row().cells
            for i, v in enumerate(row):
                cells[i].text = str(v)
        if widths:
            for row in t.rows:
                for i, w in enumerate(widths):
                    row.cells[i].width = Inches(w)
        return t

    blocks = {h: (txt, hint) for h, txt, hint in _detail_blocks(model)}

    def detail_section(num: int, title: str) -> None:
        doc.add_heading(f"{num}. {title}", 1)
        txt, hints = blocks[title]
        if txt:
            for para in txt.splitlines():
                if para.strip():
                    doc.add_paragraph(para.strip())
        else:
            grey(NOT_DETERMINED)
        for h in hints:
            doc.add_paragraph(h, style="List Bullet")

    detail_section(1, DETAIL_FIELDS["objective"])
    doc.add_heading("2. Applications involved", 1)
    table(["Application", "Time observed", "Share"],
          [[a["name"], fmt_duration(a["sec"]), f"{a['share']:.0%}"] for a in model["applications"]],
          [3.0, 1.5, 1.0])
    if model["handled"]:
        doc.add_paragraph("Documents / sites handled: " + "; ".join(model["handled"]))

    doc.add_heading("3. Step-by-step sequence", 1)
    rep = model["representative"]
    grey(f"Taken from a representative run: {rep['day']}, {rep['user']}, active "
         f"{fmt_duration(rep['active'])}. Steps are derived from window changes, not from the "
         "meaning of the work - confirm each step with the process owner.")
    table(["#", "Step", "Window(s) seen", "Starts at", "Time"],
          [[s["n"], _step_text(s), "; ".join(s["titles"]) or "-",
            f"+{fmt_duration(s['offset'])}", fmt_duration(s["sec"])] for s in model["steps"]],
          [0.4, 2.6, 2.4, 0.8, 0.7])
    if model["steps_omitted"]:
        grey(f"({model['steps_omitted']} further step(s) not shown.)")
    if model["include_screenshots"]:
        for s in model["steps"]:
            if s.get("screenshot"):
                doc.add_paragraph(f"Step {s['n']}: {s['label']}").runs[0].bold = True
                try:
                    doc.add_picture(s["screenshot"], width=Inches(5.8))
                    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                except Exception:  # noqa: BLE001 - a bad image must not lose the document
                    grey("(screenshot could not be inserted)")

    detail_section(4, DETAIL_FIELDS["inputs"])
    detail_section(5, DETAIL_FIELDS["outputs"])
    detail_section(6, DETAIL_FIELDS["business_rules"])
    detail_section(7, DETAIL_FIELDS["decisions"])
    detail_section(8, DETAIL_FIELDS["exceptions"])
    detail_section(9, DETAIL_FIELDS["expected_results"])
    detail_section(10, DETAIL_FIELDS["approvals"])

    doc.add_heading("11. Observed variations", 1)
    if model["variants"]:
        grey(f"{model['variant_total']} different sequence(s) of windows were observed; most common:")
        table(["Runs", "Sequence of contexts"],
              [[v["count"], " > ".join(v["sequence"])] for v in model["variants"]], [0.7, 6.2])

    doc.add_heading("12. Observed performance", 1)
    table(["Measure", "Value"], [
        ["Runs observed", f"{st['runs']} on {st['days']} day(s) by {st['employees']} employee(s)"],
        ["Active time per run (average / median)", f"{fmt_duration(st['avg'])} / {fmt_duration(st['median'])}"],
        ["Fastest / slowest run", f"{fmt_duration(st['min'])} / {fmt_duration(st['max'])}"],
        ["Total active time observed", fmt_duration(st["total"])],
        ["Window switches per run (average)", f"{st['avg_switches']:.1f}"],
    ], [3.5, 3.4])
    if len(model["employees"]) > 1:
        doc.add_paragraph()
        table(["Employee", "Runs", "Average active time"],
              [[e["name"], e["runs"], fmt_duration(e["avg"])] for e in model["employees"]],
              [2.5, 1.0, 2.0])
        grey("Differences between employees are information for process improvement, not a "
             "performance judgement.")

    doc.add_heading("13. How this document was produced", 1)
    for line in (
        "Generated automatically from recorded application activity (window titles, timing, "
        "click and key counts). No typed text was recorded.",
        f"Average confidence of the process grouping: {st['avg_confidence']:.0%}; "
        f"{st['corrected_runs']} run(s) were assigned by an administrator.",
        "Sections marked 'Not determined automatically' need a human author.",
        "This document is a draft for review. It must not be used for disciplinary or "
        "compensation decisions."):
        doc.add_paragraph(line, style="List Bullet")
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    return path


def _pdf_font() -> tuple[str, str]:
    """Regular and bold font names. Uses a Unicode TrueType font when one is installed."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    windir = os.environ.get("WINDIR", r"C:\Windows")
    for reg, bold in ((Path(windir) / "Fonts" / "segoeui.ttf", Path(windir) / "Fonts" / "segoeuib.ttf"),
                      (Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
                       Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"))):
        if reg.exists() and bold.exists():
            try:
                pdfmetrics.registerFont(TTFont("AIDW-Regular", str(reg)))
                pdfmetrics.registerFont(TTFont("AIDW-Bold", str(bold)))
                return "AIDW-Regular", "AIDW-Bold"
            except Exception:  # noqa: BLE001
                continue
    return "Helvetica", "Helvetica-Bold"


def render_pdf(model: dict, path: Path) -> Path:
    from PIL import Image as PILImage
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer,
                                    Table, TableStyle)

    reg, bold = _pdf_font()
    base = ParagraphStyle("b", fontName=reg, fontSize=9.5, leading=13)
    small = ParagraphStyle("s", parent=base, fontSize=8.5, leading=11)
    grey_s = ParagraphStyle("g", parent=base, textColor=colors.HexColor("#707070"), fontName=reg)
    h1 = ParagraphStyle("h1", parent=base, fontName=bold, fontSize=13, leading=17, spaceBefore=12,
                        spaceAfter=4, textColor=colors.HexColor("#1F3864"))
    title = ParagraphStyle("t", parent=base, fontName=bold, fontSize=20, leading=24, spaceAfter=6,
                           textColor=colors.HexColor("#1F3864"))
    warn = ParagraphStyle("w", parent=base, textColor=colors.HexColor("#804000"))
    P = lambda t, s=base: Paragraph(escape(str(t)), s)  # noqa: E731

    story: list = []
    st = model["stats"]
    story.append(P(f"Process: {model['name']}", title))
    story.append(P(f"AUTO-GENERATED DRAFT - review required. Generated {model['generated_at']} by "
                   f"{model['generated_by']} from {st['runs']} observed run(s) between "
                   f"{st['first_day']} and {st['last_day']}.", warn))
    if model.get("recognition"):
        story.append(P(model["recognition"], small))

    def tbl(headers, rows, widths):
        data = [[P(h, ParagraphStyle("th", parent=small, fontName=bold, textColor=colors.white))
                 for h in headers]] + [[P(c, small) for c in r] for r in rows]
        t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3864")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B0B0B0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5FA")])]))
        return t

    blocks = {h: (txt, hint) for h, txt, hint in _detail_blocks(model)}

    def detail_section(num: int, key: str) -> None:
        title_ = DETAIL_FIELDS[key]
        story.append(P(f"{num}. {title_}", h1))
        txt, hints = blocks[title_]
        if txt:
            for para in txt.splitlines():
                if para.strip():
                    story.append(P(para.strip()))
        else:
            story.append(P(NOT_DETERMINED, grey_s))
        for h in hints:
            story.append(P("\u2022 " + h, small))

    detail_section(1, "objective")
    story.append(P("2. Applications involved", h1))
    story.append(tbl(["Application", "Time observed", "Share"],
                     [[a["name"], fmt_duration(a["sec"]), f"{a['share']:.0%}"]
                      for a in model["applications"]], [80, 45, 30]))
    if model["handled"]:
        story.append(Spacer(1, 3))
        story.append(P("Documents / sites handled: " + "; ".join(model["handled"]), small))

    story.append(P("3. Step-by-step sequence", h1))
    rep = model["representative"]
    story.append(P(f"Taken from a representative run: {rep['day']}, {rep['user']}, active "
                   f"{fmt_duration(rep['active'])}. Steps are derived from window changes, not from "
                   "the meaning of the work - confirm each step with the process owner.", grey_s))
    story.append(Spacer(1, 3))
    story.append(tbl(["#", "Step", "Window(s) seen", "Starts", "Time"],
                     [[s["n"], _step_text(s), "; ".join(s["titles"]) or "-",
                       f"+{fmt_duration(s['offset'])}", fmt_duration(s["sec"])]
                      for s in model["steps"]], [9, 62, 58, 18, 18]))
    if model["steps_omitted"]:
        story.append(P(f"({model['steps_omitted']} further step(s) not shown.)", grey_s))
    if model["include_screenshots"]:
        for s in model["steps"]:
            if s.get("screenshot"):
                try:
                    with PILImage.open(s["screenshot"]) as im:
                        w, h = im.size
                    width = 150 * mm
                    story.append(KeepTogether([
                        Spacer(1, 6), P(f"Step {s['n']}: {s['label']}", ParagraphStyle(
                            "sh", parent=base, fontName=bold)),
                        Image(s["screenshot"], width=width, height=width * h / w)]))
                except Exception:  # noqa: BLE001
                    story.append(P("(screenshot could not be inserted)", grey_s))

    for num, key in ((4, "inputs"), (5, "outputs"), (6, "business_rules"), (7, "decisions"),
                     (8, "exceptions"), (9, "expected_results"), (10, "approvals")):
        detail_section(num, key)

    story.append(P("11. Observed variations", h1))
    if model["variants"]:
        story.append(P(f"{model['variant_total']} different sequence(s) of windows were observed; "
                       "most common:", grey_s))
        story.append(tbl(["Runs", "Sequence of contexts"],
                         [[v["count"], " > ".join(v["sequence"])] for v in model["variants"]],
                         [15, 140]))

    story.append(P("12. Observed performance", h1))
    story.append(tbl(["Measure", "Value"], [
        ["Runs observed", f"{st['runs']} on {st['days']} day(s) by {st['employees']} employee(s)"],
        ["Active time per run (average / median)", f"{fmt_duration(st['avg'])} / {fmt_duration(st['median'])}"],
        ["Fastest / slowest run", f"{fmt_duration(st['min'])} / {fmt_duration(st['max'])}"],
        ["Total active time observed", fmt_duration(st["total"])],
        ["Window switches per run (average)", f"{st['avg_switches']:.1f}"]], [80, 75]))
    if len(model["employees"]) > 1:
        story.append(Spacer(1, 4))
        story.append(tbl(["Employee", "Runs", "Average active time"],
                         [[e["name"], e["runs"], fmt_duration(e["avg"])] for e in model["employees"]],
                         [70, 25, 50]))
        story.append(P("Differences between employees are information for process improvement, "
                       "not a performance judgement.", grey_s))

    story.append(P("13. How this document was produced", h1))
    for line in (
        "Generated automatically from recorded application activity (window titles, timing, "
        "click and key counts). No typed text was recorded.",
        f"Average confidence of the process grouping: {st['avg_confidence']:.0%}; "
        f"{st['corrected_runs']} run(s) were assigned by an administrator.",
        "Sections marked 'Not determined automatically' need a human author.",
        "This document is a draft for review. It must not be used for disciplinary or "
        "compensation decisions."):
        story.append(P("\u2022 " + line, small))

    path.parent.mkdir(parents=True, exist_ok=True)

    def footer(canvas, doc_):
        canvas.saveState()
        canvas.setFont(reg, 8)
        canvas.setFillColor(colors.HexColor("#707070"))
        canvas.drawString(18 * mm, 10 * mm, f"{model['name']} - AI Digital Workforce draft")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc_.page}")
        canvas.restoreState()

    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                      topMargin=16 * mm, bottomMargin=18 * mm,
                      title=f"Process: {model['name']}", author="AI Digital Workforce"
                      ).build(story, onFirstPage=footer, onLaterPages=footer)
    return path


def generate(conn: sqlite3.Connection, type_id: int, reports_dir: Path, screenshots_root: Path,
             *, min_sec: float = 30, formats: tuple[str, ...] = ("docx", "pdf"), include_screenshots: bool = False,
             actor: str = "system") -> list[Path]:
    """Build the model once and write the requested formats. Returns the files."""
    bad = set(formats) - {"docx", "pdf"}
    if bad or not formats:
        raise ValueError("formats must be 'docx' and/or 'pdf'")
    model = build_model(conn, type_id, min_sec=min_sec, include_screenshots=include_screenshots,
                        screenshots_root=screenshots_root, actor=actor)
    base = output_base(reports_dir, model)
    files: list[Path] = []
    if "docx" in formats:
        files.append(render_docx(model, base.with_suffix(".docx")))
    if "pdf" in formats:
        files.append(render_pdf(model, base.with_suffix(".pdf")))
    log_action(conn, actor, "process_document_generated",
               {"process": model["name"], "files": [f.name for f in files],
                "screenshots": include_screenshots})
    return files
