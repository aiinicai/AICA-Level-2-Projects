"""Word report (python-docx), same sections as the PDF."""
import datetime
import io

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from . import rules as R
from .charts import render_chart

NAVY = RGBColor(0x0B, 0x1F, 0x3A)
GOLD = RGBColor(0xC9, 0xA2, 0x27)


def _shade(cell, hex_):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_)
    tcPr.append(shd)


def _table(doc, hdr, rows):
    t = doc.add_table(rows=1, cols=len(hdr))
    t.style = "Table Grid"
    for i, h in enumerate(hdr):
        c = t.rows[0].cells[i]
        c.text = ""
        r = c.paragraphs[0].add_run(str(h))
        r.bold = True
        r.font.size = Pt(7.5)
        r.font.color.rgb = RGBColor(255, 255, 255)
        _shade(c, "0B1F3A")
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for i in range(len(hdr)):
            cells[i].text = ""
            r = cells[i].paragraphs[0].add_run(str(row[i]) if i < len(row) else "")
            r.font.size = Pt(7.5)
            if ri % 2:
                _shade(cells[i], "F3F5F9")
    doc.add_paragraph()


def build_docx(path, sections, title, group_name, results=None, company=None):
    company = company or {}
    firm = company.get("firm") or R.FIRM_NAME
    doc = Document()
    sec0 = doc.sections[0]
    sec0.orientation = WD_ORIENT.LANDSCAPE
    sec0.page_width, sec0.page_height = Cm(29.7), Cm(21.0)
    for m in ("left_margin", "right_margin"):
        setattr(sec0, m, Cm(1.8))
    sec0.top_margin = sec0.bottom_margin = Cm(1.8)
    stl = doc.styles["Normal"]
    stl.font.name = "Calibri"
    stl.font.size = Pt(10)
    hp = sec0.header.paragraphs[0]
    hr = hp.add_run(f"{R.APP_NAME}  |  {group_name}  |  {title}")
    hr.font.size = Pt(8)
    hr.font.color.rgb = NAVY
    fp = sec0.footer.paragraphs[0]
    fr = fp.add_run(f"{firm}  |  {R.DISCLAIMER}")
    fr.font.size = Pt(7)

    # cover
    p = doc.add_paragraph()
    r = p.add_run(firm.upper())
    r.bold, r.font.size, r.font.color.rgb = True, Pt(11), GOLD
    for _ in range(3):
        doc.add_paragraph()
    p = doc.add_paragraph()
    r = p.add_run(title)
    r.bold, r.font.size, r.font.color.rgb = True, Pt(30), NAVY
    p = doc.add_paragraph()
    r = p.add_run(group_name)
    r.font.size, r.font.color.rgb = Pt(16), GOLD
    doc.add_paragraph(f"Fiscal year {results.year if results else ''}  |  Prepared {datetime.date.today():%d %B %Y}")
    doc.add_paragraph(f"Prepared by {firm} under {R.LAW_REF}")
    p = doc.add_paragraph(R.DISCLAIMER)
    p.runs[0].italic = True
    doc.add_page_break()

    for si, s in enumerate(sections):
        if si:
            doc.add_page_break()
        h = doc.add_heading(s["title"], level=1)
        for r in h.runs:
            r.font.color.rgb = NAVY
        for b in s["blocks"]:
            if b[0] == "p":
                doc.add_paragraph(str(b[1]))
            elif b[0] == "note":
                p = doc.add_paragraph()
                r = p.add_run("Note: " + str(b[1]))
                r.italic = True
                r.font.color.rgb = RGBColor(0x7A, 0x5B, 0x00)
            elif b[0] == "kpi":
                t = doc.add_table(rows=2, cols=len(b[1]))
                t.style = "Table Grid"
                for i, (l, v) in enumerate(b[1]):
                    c = t.rows[0].cells[i]
                    c.text = ""
                    rr = c.paragraphs[0].add_run(str(v))
                    rr.bold, rr.font.size, rr.font.color.rgb = True, Pt(13), NAVY
                    c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                    _shade(c, "F3F5F9")
                    c2 = t.rows[1].cells[i]
                    c2.text = ""
                    r2 = c2.paragraphs[0].add_run(str(l))
                    r2.font.size = Pt(7.5)
                    c2.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                    _shade(c2, "F3F5F9")
                doc.add_paragraph()
            elif b[0] == "table":
                _table(doc, b[1], b[2])
            elif b[0] == "chart":
                png = render_chart(b[1], b[2], b[3], b[4])
                doc.add_picture(io.BytesIO(png), width=Cm(18))
    p = doc.add_paragraph(R.DISCLAIMER)
    p.runs[0].italic = True
    doc.save(path)
    return path
