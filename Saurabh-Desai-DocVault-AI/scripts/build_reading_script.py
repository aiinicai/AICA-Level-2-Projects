"""Build a phone-friendly reading version of the demonstration script.

Reads Part C of docs/DEMONSTRATION_VIDEO_SCRIPT.md and writes docs/DEMO_READING_SCRIPT.pdf:
9:16 pages (fits a phone screen), one scene per page, large "say" text, small "do" reminders.

Usage:  .venv\\Scripts\\python scripts\\build_reading_script.py
"""
from __future__ import annotations

import html
import os
import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "DEMONSTRATION_VIDEO_SCRIPT.md"
OUT = ROOT / "docs" / "DEMO_READING_SCRIPT.pdf"
PAGE = (105 * mm, 187 * mm)  # 9:16 portrait – fills a phone screen

FONT, BOLD = "Helvetica", "Helvetica-Bold"
fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
if (fonts / "arial.ttf").exists():
    pdfmetrics.registerFont(TTFont("Arial", str(fonts / "arial.ttf")))
    pdfmetrics.registerFont(TTFont("Arial-Bold", str(fonts / "arialbd.ttf")))
    from reportlab.pdfbase.pdfmetrics import registerFontFamily
    registerFontFamily("Arial", normal="Arial", bold="Arial-Bold", italic="Arial", boldItalic="Arial-Bold")
    FONT, BOLD = "Arial", "Arial-Bold"

ACCENT = colors.HexColor("#1f4e8c")
S = {
    "title": ParagraphStyle("t", fontName=BOLD, fontSize=13, leading=16, textColor=ACCENT, spaceAfter=2),
    "time": ParagraphStyle("tm", fontName=FONT, fontSize=9, leading=11, textColor=colors.grey, spaceAfter=6),
    "label": ParagraphStyle("l", fontName=BOLD, fontSize=8, leading=10, textColor=colors.HexColor("#b35c00"),
                            spaceBefore=4, spaceAfter=2),
    "do": ParagraphStyle("d", fontName=FONT, fontSize=8.5, leading=11, textColor=colors.HexColor("#555555"),
                         leftIndent=8, bulletIndent=0, spaceAfter=1),
    "say": ParagraphStyle("s", fontName=FONT, fontSize=15, leading=21, spaceAfter=9),
    "big": ParagraphStyle("b", fontName=BOLD, fontSize=17, leading=22, spaceAfter=8),
    "note": ParagraphStyle("n", fontName=FONT, fontSize=10.5, leading=14, spaceAfter=5),
}


def inline(t: str) -> str:
    t = html.escape(t, quote=False)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"`([^`]+)`", r"\1", t)
    t = re.sub(r"(?<![\w*])\*([^*\s][^*]*)\*(?![\w*])", r"\1", t)
    return t


def parse_scenes(md: str) -> list[dict]:
    part = md.split("## Part C", 1)[1].split("## Part D", 1)[0]
    scenes = []
    for block in re.split(r"^### ", part, flags=re.M)[1:]:
        lines = block.splitlines()
        m = re.match(r"(Scene \d+) – (.*?) \(([^)]*)\)", lines[0])
        sc = {"name": m.group(1), "title": m.group(2), "time": m.group(3), "do": [], "say": []}
        mode, para = None, []
        for ln in lines[1:]:
            s = ln.strip()
            if s.startswith("**Show:**") or s.startswith("**Do:**"):
                rest = s.split(":**", 1)[1].strip()
                if rest:
                    sc["do"].append(rest)
                mode = "do"
                continue
            if s.startswith("**Say:**"):
                mode = "say"
                continue
            if s.startswith(">"):
                txt = s[1:].strip().strip('"').strip("“”")
                if txt:
                    para.append(txt)
                elif para:
                    sc["say"].append(" ".join(para)); para = []
                continue
            if para:
                sc["say"].append(" ".join(para)); para = []
            if mode == "do" and re.match(r"^\d+\.\s", s):
                sc["do"].append(re.sub(r"^\d+\.\s", "", s))
            elif mode == "do" and s and sc["do"] and ln.startswith("   "):
                sc["do"][-1] += " " + s
            elif s.startswith("**Stop recording"):
                sc["stop"] = True
        if para:
            sc["say"].append(" ".join(para))
        sc["say"] = [p.strip('"').strip() for p in sc["say"]]
        scenes.append(sc)
    return scenes


def main() -> int:
    scenes = parse_scenes(SRC.read_text(encoding="utf-8"))
    story = [
        Paragraph("DocVault AI", S["title"]),
        Paragraph("Demo video – reading script", S["big"]),
        Paragraph("CA Saurabh Subhash Desai · about 6½ minutes · 10 scenes", S["time"]),
        Spacer(1, 6),
        Paragraph("<b>OBS hotkeys</b>", S["note"]),
        Paragraph("Start recording: Ctrl + Shift + R", S["note"]),
        Paragraph("Pause: Ctrl + Shift + P", S["note"]),
        Paragraph("Resume: Ctrl + Shift + U", S["note"]),
        Paragraph("Stop: Ctrl + Shift + S", S["note"]),
        Spacer(1, 6),
        Paragraph("<b>Method</b>", S["note"]),
        Paragraph("1. Pause, then read the next page.", S["note"]),
        Paragraph("2. Resume, speak, and do the clicks.", S["note"]),
        Paragraph("3. Look at the camera for scenes 1 and 10.", S["note"]),
        Paragraph("4. Speak slowly and pause after each click.", S["note"]),
        Spacer(1, 6),
        Paragraph("<b>Before you start</b>", S["note"]),
        Paragraph("Run scripts\\start_demo_session.bat (answer Y). Maximise DocVault. Turn on Focus assist. Minimise OBS.",
                  S["note"]),
    ]
    for sc in scenes:
        story += [PageBreak(), Paragraph(f"{sc['name']} · {inline(sc['title'])}", S["title"]),
                  Paragraph(sc["time"], S["time"])]
        if sc["do"]:
            story.append(Paragraph("DO", S["label"]))
            story += [Paragraph(inline(d), S["do"], bulletText="•") for d in sc["do"]]
            story.append(Spacer(1, 6))
        story.append(Paragraph("SAY", S["label"]))
        story += [Paragraph(inline(p), S["say"]) for p in sc["say"]]
        if sc.get("stop"):
            story.append(Paragraph("STOP RECORDING (Ctrl + Shift + S)", S["big"]))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(FONT, 7)
        canvas.setFillColor(colors.grey)
        canvas.drawRightString(PAGE[0] - 6 * mm, 5 * mm, f"page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(OUT), pagesize=PAGE, leftMargin=7 * mm, rightMargin=7 * mm, topMargin=7 * mm,
                            bottomMargin=10 * mm, title="DocVault AI – demo reading script",
                            author="CA Saurabh Subhash Desai")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print("wrote", OUT.relative_to(ROOT), "scenes:", len(scenes), "pages:", doc.page)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
