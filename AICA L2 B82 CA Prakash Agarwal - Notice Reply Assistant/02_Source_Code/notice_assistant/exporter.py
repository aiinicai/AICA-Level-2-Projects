"""Turns the Markdown draft into a Word (.docx) file ready for letterhead printing."""

from __future__ import annotations

import io
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor, Cm

BOLD_RE = re.compile(r"(\*\*[^*]+\*\*)")
PLACEHOLDER_RE = re.compile(r"(\[[^\]]{3,}\])")


def _add_runs(paragraph, text: str) -> None:
    """Writes text into a paragraph, making **bold** bold and [PLACEHOLDERS] highlighted red."""
    for chunk in BOLD_RE.split(text):
        if not chunk:
            continue
        bold = chunk.startswith("**") and chunk.endswith("**")
        chunk = chunk[2:-2] if bold else chunk
        for piece in PLACEHOLDER_RE.split(chunk):
            if not piece:
                continue
            run = paragraph.add_run(piece)
            run.bold = bold
            if PLACEHOLDER_RE.fullmatch(piece):
                run.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)
                run.bold = True


def markdown_to_docx(markdown: str, title: str = "Reply to notice") -> bytes:
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Cm(4.0)  # room for the firm's letterhead
    section.bottom_margin = Cm(2.0)
    section.left_margin = section.right_margin = Cm(2.5)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11.5)
    doc.core_properties.title = title

    for raw in markdown.splitlines():
        line = raw.rstrip()
        if not line.strip():
            doc.add_paragraph()
            continue
        if line.startswith("### "):
            p = doc.add_paragraph()
            _add_runs(p, f"**{line[4:].strip()}**")
        elif line.startswith("## "):
            h = doc.add_heading(level=2)
            _add_runs(h, line[3:].strip())
        elif line.startswith("# "):
            h = doc.add_heading(level=1)
            _add_runs(h, line[2:].strip())
        elif re.match(r"^\s*[-*] ", line):
            p = doc.add_paragraph(style="List Bullet")
            _add_runs(p, re.sub(r"^\s*[-*] ", "", line))
        elif re.match(r"^\s*\d+[.)] ", line):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.6)
            p.paragraph_format.first_line_indent = Cm(-0.6)
            _add_runs(p, line.strip())
        else:
            p = doc.add_paragraph()
            _add_runs(p, line)
            if len(line) > 90:
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        if doc.paragraphs:
            doc.paragraphs[-1].paragraph_format.space_after = Pt(2)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
