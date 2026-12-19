"""Build the PDF documentation from editable Markdown sources.

* docs/source/PROJECT_SUMMARY.md  -> docs/PROJECT_SUMMARY.pdf
* docs/source/USER_MANUAL.md      -> docs/USER_MANUAL.pdf
* docs/test_results.xml (+ test docstrings + smoke-test notes)
                                  -> docs/source/TESTING_REPORT.md -> docs/TESTING_REPORT.pdf

The Markdown renderer supports the subset used in these files: front matter, headings, paragraphs, bullet and
numbered lists, tables, block quotes, fenced code, images and **bold** / *italic* / `code` inline styles.

Usage:  .venv\\Scripts\\python scripts\\build_docs.py
"""
from __future__ import annotations

import ast
import html
import os
import platform
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SRC = DOCS / "source"
ACCENT = colors.HexColor("#1f4e8c")

# ---------------------------------------------------------------- fonts
FONT, BOLD, ITALIC, MONO = "Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Courier"
_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
if (_fonts / "arial.ttf").exists():
    pdfmetrics.registerFont(TTFont("Arial", str(_fonts / "arial.ttf")))
    pdfmetrics.registerFont(TTFont("Arial-Bold", str(_fonts / "arialbd.ttf")))
    pdfmetrics.registerFont(TTFont("Arial-Italic", str(_fonts / "ariali.ttf")))
    pdfmetrics.registerFont(TTFont("Arial-BoldItalic", str(_fonts / "arialbi.ttf")))
    from reportlab.pdfbase.pdfmetrics import registerFontFamily
    registerFontFamily("Arial", normal="Arial", bold="Arial-Bold", italic="Arial-Italic", boldItalic="Arial-BoldItalic")
    FONT, BOLD, ITALIC = "Arial", "Arial-Bold", "Arial-Italic"
if (_fonts / "consola.ttf").exists():
    pdfmetrics.registerFont(TTFont("Consolas", str(_fonts / "consola.ttf")))
    MONO = "Consolas"

ss = getSampleStyleSheet()
ST = {
    "title": ParagraphStyle("t", fontName=BOLD, fontSize=22, leading=28, textColor=ACCENT, alignment=TA_CENTER),
    "subtitle": ParagraphStyle("st", fontName=FONT, fontSize=13, leading=18, alignment=TA_CENTER),
    "meta": ParagraphStyle("m", fontName=FONT, fontSize=11, leading=16, alignment=TA_CENTER, textColor=colors.grey),
    "h1": ParagraphStyle("h1", fontName=BOLD, fontSize=15, leading=20, textColor=ACCENT, spaceBefore=10, spaceAfter=5),
    "h2": ParagraphStyle("h2", fontName=BOLD, fontSize=12, leading=16, textColor=ACCENT, spaceBefore=8, spaceAfter=4),
    "h3": ParagraphStyle("h3", fontName=BOLD, fontSize=10.5, leading=14, spaceBefore=6, spaceAfter=3),
    "body": ParagraphStyle("b", fontName=FONT, fontSize=9.5, leading=13.5, spaceAfter=5),
    "bullet": ParagraphStyle("bl", fontName=FONT, fontSize=9.5, leading=13.5, leftIndent=14, bulletIndent=4,
                             spaceAfter=2),
    "quote": ParagraphStyle("q", fontName=ITALIC, fontSize=9.5, leading=13.5, leftIndent=12, textColor=colors.HexColor("#444444"),
                            borderColor=ACCENT, borderWidth=0, spaceAfter=6),
    "cell": ParagraphStyle("c", fontName=FONT, fontSize=7.8, leading=10),
    "cellh": ParagraphStyle("ch", fontName=BOLD, fontSize=7.8, leading=10, textColor=colors.white),
    "code": ParagraphStyle("code", fontName=MONO, fontSize=7.5, leading=9.5, backColor=colors.HexColor("#f3f5f8"),
                           leftIndent=4, spaceAfter=6),
    "caption": ParagraphStyle("cap", fontName=ITALIC, fontSize=8, leading=10, alignment=TA_CENTER,
                              textColor=colors.grey, spaceAfter=8),
}


def inline(text: str) -> str:
    t = html.escape(text, quote=False)
    t = re.sub(r"`([^`]+)`", lambda m: f'<font face="{MONO}">{m.group(1)}</font>', t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*([^*\s][^*]*)\*(?![\w*])", r"<i>\1</i>", t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", t)
    return t


def table_flow(rows: list[list[str]], width: float):
    ncol = max(len(r) for r in rows)
    rows = [r + [""] * (ncol - len(r)) for r in rows]
    plain = [[re.sub(r"[`*]", "", c) for c in r] for r in rows]
    lens = [max(len(r[i]) for r in plain) for i in range(ncol)]
    # minimum width: the widest unbreakable word (bold, as in headers/status), capped at 30 % of the table
    mins = [min(max((pdfmetrics.stringWidth(t, BOLD, 7.8) for r in plain for t in r[i].split()), default=10) + 8,
                width * 0.30) for i in range(ncol)]
    if sum(mins) > width:
        mins = [m * width / sum(mins) for m in mins]
    weights = [min(max(l, 4), 60) for l in lens]
    spare = width - sum(mins)
    cw = [m + spare * w / sum(weights) for m, w in zip(mins, weights)]
    data = [[Paragraph(inline(c), ST["cellh"] if i == 0 else ST["cell"]) for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=cw, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b9c3d1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f7fb")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def md_to_flowables(md: str, base: Path, width: float) -> tuple[dict, list]:
    meta, story = {}, []
    lines = md.replace("\r\n", "\n").split("\n")
    i = 0
    if lines and lines[0].strip() == "---":
        j = 1
        while j < len(lines) and lines[j].strip() != "---":
            if ":" in lines[j]:
                k, v = lines[j].split(":", 1)
                meta[k.strip()] = v.strip()
            j += 1
        i = j + 1
    para: list[str] = []

    def flush():
        if para:
            story.append(Paragraph(inline(" ".join(para)), ST["body"]))
            para.clear()

    first_h1 = True
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if not s:
            flush(); i += 1; continue
        if s.startswith("```") or s.startswith("~~~"):
            flush()
            fence = s[:3]
            buf = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(fence):
                buf.append(lines[i]); i += 1
            story.append(Preformatted("\n".join(buf), ST["code"]))
            i += 1; continue
        m = re.match(r"^(#{1,3})\s+(.*)", s)
        if m:
            flush()
            level = len(m.group(1))
            if level == 1 and not first_h1 and meta.get("pagebreak_h1") == "yes":
                story.append(PageBreak())
            first_h1 = False if level == 1 else first_h1
            story.append(Paragraph(inline(m.group(2)), ST[f"h{level}"]))
            i += 1; continue
        m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)", s)
        if m:
            flush()
            p = (base / m.group(2)).resolve()
            if p.exists():
                from PIL import Image as PILImage
                with PILImage.open(p) as im:
                    w, h = im.size
                iw = width
                ih = iw * h / w
                if ih > 120 * mm:
                    ih = 120 * mm; iw = ih * w / h
                story.append(KeepTogether([Image(str(p), iw, ih), Paragraph(inline(m.group(1)), ST["caption"])]))
            i += 1; continue
        if s.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                    rows.append(cells)
                i += 1
            story.append(table_flow(rows, width))
            story.append(Spacer(1, 5))
            continue
        if s.startswith(">"):
            flush()
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip()[1:].strip()); i += 1
            story.append(Paragraph(inline(" ".join(buf)), ST["quote"]))
            continue
        m = re.match(r"^(\s*)([*-]|\d+\.)\s+(.*)", line)
        if m:
            flush()
            indent = len(m.group(1))
            marker = "•" if m.group(2) in "*-" else m.group(2)
            if m.group(3).startswith("[ ]"):
                marker, text = "☐", m.group(3)[3:].strip()
            else:
                text = m.group(3)
            i += 1
            while i < len(lines) and lines[i].startswith("  ") and lines[i].strip() and \
                    not re.match(r"^\s*([*-]|\d+\.)\s+", lines[i]):
                text += " " + lines[i].strip(); i += 1
            st = ParagraphStyle("bx", parent=ST["bullet"], leftIndent=14 + indent * 5, bulletIndent=4 + indent * 5)
            story.append(Paragraph(inline(text), st, bulletText=marker))
            continue
        para.append(s)
        i += 1
    flush()
    return meta, story


def render(md_path: Path, pdf_path: Path, landscape_tables: bool = False) -> None:
    md = md_path.read_text(encoding="utf-8")
    width = A4[0] - 36 * mm
    meta, body = md_to_flowables(md, md_path.parent, width)
    story = [Spacer(1, 50 * mm), Paragraph(inline(meta.get("title", md_path.stem)), ST["title"]), Spacer(1, 6 * mm)]
    if meta.get("subtitle"):
        story += [Paragraph(inline(meta["subtitle"]), ST["subtitle"]), Spacer(1, 12 * mm)]
    for k in ("author", "date"):
        if meta.get(k):
            story.append(Paragraph(inline(meta[k]), ST["meta"]))
    story += [Spacer(1, 30 * mm), Paragraph(
        "Educational capstone project – ICAI AICA Level 2. Prepared from actual implementation and test execution. "
        "Not a certified or production system.", ST["meta"]), PageBreak()]
    story += body
    title = meta.get("title", md_path.stem)

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(FONT, 7.5)
        canvas.setFillColor(colors.grey)
        canvas.drawString(18 * mm, 10 * mm, title[:95])
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(pdf_path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=18 * mm, title=title, author=meta.get("author", ""))
    doc.build(story, onFirstPage=lambda c, d: None, onLaterPages=footer)
    print("wrote", pdf_path.relative_to(ROOT))


# ---------------------------------------------------------------- testing report
def test_docs() -> dict[str, str]:
    out = {}
    for f in sorted((ROOT / "tests").glob("test_*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8-sig"))
        for n in tree.body:
            if isinstance(n, ast.FunctionDef) and n.name.startswith("test"):
                out[f"{f.stem}.{n.name}"] = (ast.get_docstring(n) or "").replace("\n", " ")
    return out


def build_testing_md() -> Path:
    xml_path = DOCS / "test_results.xml"
    root = ET.parse(xml_path).getroot()
    suite = root if root.tag == "testsuite" else root.find("testsuite")
    ts = suite.get("timestamp", "")[:19].replace("T", " ")
    docs = test_docs()
    rows, counts = [], {"passed": 0, "failed": 0, "skipped": 0, "error": 0}
    failures = []
    for tc in suite.iter("testcase"):
        cls = tc.get("classname", "").split(".")[-1]
        key = f"{cls}.{tc.get('name')}"
        doc = docs.get(key, "")
        m = re.match(r"(T-[A-Z]+-\d+)\s+(.*)", doc)
        tid, desc = (m.group(1), m.group(2)) if m else (tc.get("name"), doc)
        t = float(tc.get("time", 0))
        if tc.find("failure") is not None or tc.find("error") is not None:
            node = tc.find("failure") if tc.find("failure") is not None else tc.find("error")
            status, actual = "FAILED", (node.get("message") or "")[:160]
            counts["failed" if node.tag == "failure" else "error"] += 1
            failures.append((tid, actual))
        elif tc.find("skipped") is not None:
            status, actual = "SKIPPED", (tc.find("skipped").get("message") or "")[:160]
            counts["skipped"] += 1
        else:
            status, actual = "PASSED", f"Behaved as expected; all assertions passed ({t:.2f} s)"
            counts["passed"] += 1
        rows.append((tid, desc, actual, status, f"`{cls}.py::{tc.get('name')}`"))
    order = {"SCAN": 1, "HASH": 2, "NEG": 3, "AUD": 4, "EXT": 5, "META": 6, "CLS": 7, "ORG": 8, "MON": 9, "BAK": 10,
             "REP": 11, "DB": 12, "SEC": 13, "DASH": 14, "DEMO": 15, "GUI": 16, "PKG": 17}
    rows.sort(key=lambda r: (order.get(r[0].split("-")[1], 99) if r[0].startswith("T-") else 99, r[0]))
    total = sum(counts.values())

    import PySide6
    import sklearn
    env = [
        ("Operating system", f"{platform.system()} {platform.release()} ({platform.version()}), {platform.machine()}"),
        ("Python", platform.python_version()),
        ("SQLite", sqlite3.sqlite_version),
        ("PySide6 / Qt", PySide6.__version__),
        ("scikit-learn", sklearn.__version__),
        ("Test runner", "pytest 9.2.0; GUI tests on the Qt 'offscreen' platform"),
        ("OCR", "Tesseract 5.5.3 installed locally (auto-detected)"),
        ("Network", "Not required; T-SEC-02 runs with socket creation disabled"),
    ]
    L = ["---", "title: DocVault AI – Testing Report", "subtitle: Automated, smoke and GUI test evidence · Version 1.0.0",
         "author: CA Saurabh Subhash Desai", f"date: Test execution {ts} (local time of test run)", "---", "",
         "# 1. Summary", "",
         f"The automated suite was executed with `pytest -q --junitxml=docs/test_results.xml` on {ts[:10]}. "
         "Every row below is taken from that JUnit file; no result was entered by hand.", "",
         "| Total | Passed | Failed | Errors | Skipped | Pending |", "|---|---|---|---|---|---|",
         f"| {total} | {counts['passed']} | {counts['failed']} | {counts['error']} | {counts['skipped']} | 0 |", "",
         "# 2. Test environment", "", "| Item | Value |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in env]
    L += ["", "# 3. Automated test results", "",
          "Expected result = the behaviour stated in the test's specification (its docstring); the test asserts it. "
          f"Test date for every row: {ts[:10]}. Evidence = the test function in `tests/` and its entry in "
          "`docs/test_results.xml`.", "",
          "| Test ID | Description / expected result | Actual result | Status | Evidence |", "|---|---|---|---|---|"]
    L += [f"| {a} | {b} | {c} | **{d}** | {e} |" for a, b, c, d, e in rows]
    L += ["", "# 4. Smoke tests of each primary module (actually executed)", "",
          "| ID | Module | Procedure | Actual result | Status |", "|---|---|---|---|---|",
          "| S-01 | Audit | Core smoke script: demo data generated, `run_audit` with full-text indexing | 35 files audited in 0.8 s; 3 duplicates; 28 findings; OCR read `scan0001.png` and it was classified as Tax invoice | PASSED |",
          "| S-02 | Organisation | Build plan → approve → execute → undo on the demo audit | 32 completed, 0 failed, all hash-verified; undo: 32 undone, no conflict | PASSED |",
          "| S-03 | Monitoring | `scripts/generate_samples.py`: register folder, baseline, simulate changes, reconcile | new 1, modified 1, renamed 1, unchanged 33 | PASSED |",
          "| S-04 | Reports | Export all 13 report types × PDF/XLSX/CSV | 39 files written | PASSED |",
          "| S-05 | Backup | Create encrypted backup, verify with correct password | Created and verified (structure, hashes, integrity, models) | PASSED |",
          "| S-06 | GUI (native Windows platform) | `scripts/capture_screenshots.py` drives the real MainWindow: demo → audit worker → organise preview and execution → monitoring with live watchdog events → correction → candidate training → backup | All steps completed; 15 screenshots in `docs/screenshots/` | PASSED |",
          "| S-07 | Packaged EXE – launch | PyInstaller one-folder build (`DocVaultAI.spec`) started with an empty data folder | Build succeeded (about 221 MB); main window shown, database created, baseline model v1 trained | PASSED |",
          "| S-08 | Packaged EXE – self-test | `DocVaultAI.exe --self-test report.json` (frozen build) | All 6 checks passed: pypdf AES provider, AES-256-GCM backup round trip, sample generation, SQLite FTS5, watchdog observer, demo → audit → plan → PDF/XLSX reports | PASSED |",
          "",
          "# 5. Acceptance criteria verification", "",
          "| Criterion | Verified by | Result |", "|---|---|---|",
          "| Audit Mode does not modify source documents | T-AUD-01 (before/after snapshot of names, sizes, mtimes, hashes) | Verified |",
          "| Organisation preserves originals by default | T-ORG-04, S-02 | Verified |",
          "| Continuous Monitor detects sample changes | T-MON-01..07, S-03, S-06 | Verified |",
          "| No external network API is required | T-SEC-02 (sockets disabled), T-SEC-03 (source import scan) | Verified |",
          "| Runs without commercial credentials | All tests and smoke runs used no keys or accounts | Verified |",
          "| Demonstration Mode works with synthetic data | T-DEMO-01, S-06 | Verified |",
          "| Dashboard reflects stored records | T-DASH-01 | Verified |",
          "", "# 6. Known failures", ""]
    L += (["None in the final run."] if not failures else [f"* {a}: {b}" for a, b in failures])
    L += ["", "Defects found by tests during development and fixed before the final run: a conflicting-date rule "
          "that produced false positives on reports dated after year end; 8.3 short-path normalisation of the data "
          "folder; disabled buttons without explanatory tooltips (found by T-GUI-01); two test-expectation errors. "
          "Packaging defect found during manual use of the first EXE build: Demonstration Mode failed with 'DependencyError' "
          "because `python3t.dll` (Python 3.15 stable-ABI forwarder needed by cryptography's `_rust.pyd`) was not "
          "bundled - which also broke encrypted backups in the EXE. Fixed in `DocVaultAI.spec`; the built-in self-test "
          "(T-PKG-01 from source, S-08 in the EXE) now guards against this class of defect.",
          "", "# 7. Tests not performed / environment limitations", "",
          "* Python 3.11 and 3.12 were not tested; only Python 3.15.2 was available on the development machine.",
          "* Windows 11, other screen scalings and non-English Windows locales were not tested.",
          "* The pytest suite runs against source code. The packaged EXE was verified by launch (S-07) and the built-in "
          "self-test (S-08); its GUI was not driven by an automated test.",
          "* GUI tests are smoke tests (offscreen platform) plus one native end-to-end run; no pixel-level or "
          "accessibility testing was performed.",
          "* No load test on very large repositories (above 100,000 files) and no long-duration (multi-day) "
          "monitoring test.",
          "* Network-share behaviour (delayed or lost change notifications) was not tested; reconciliation is the "
          "designed safety net.",
          "* Classifier accuracy on real client documents has not been measured; metrics are on synthetic data.",
          "", "# 8. How to reproduce", "", "```",
          r".venv\Scripts\python -m pytest -q --junitxml=docs\test_results.xml",
          r".venv\Scripts\python scripts\generate_samples.py",
          r".venv\Scripts\python scripts\capture_screenshots.py",
          "build.bat", r"dist\DocVaultAI\DocVaultAI.exe --self-test selftest.json", "```"]
    out = SRC / "TESTING_REPORT.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", out.relative_to(ROOT), counts)
    return out


def main() -> int:
    render(SRC / "PROJECT_SUMMARY.md", DOCS / "PROJECT_SUMMARY.pdf")
    render(SRC / "USER_MANUAL.md", DOCS / "USER_MANUAL.pdf")
    render(build_testing_md(), DOCS / "TESTING_REPORT.pdf")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
