"""Write the results to a Word document."""
from datetime import datetime

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

HEADINGS = ["#", "Job title and short summary", "Company", "Location", "Experience",
            "Date posted", "Match %", "Salary", "Apply"]
WIDTHS = [0.3, 3.0, 1.2, 1.1, 0.8, 0.8, 0.55, 0.9, 0.75]


def safe(text):
    """Remove control characters that Word cannot store."""
    return "".join(c for c in str(text) if c in "\t\n" or ord(c) >= 32)


def add_link(paragraph, text, url):
    rel = paragraph.part.relate_to(url, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), rel)
    run = OxmlElement("w:r")
    props = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "0563C1")
    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    props.append(color)
    props.append(underline)
    run.append(props)
    node = OxmlElement("w:t")
    node.text = safe(text)
    run.append(node)
    link.append(run)
    paragraph._p.append(link)


def shade(cell, fill):
    node = OxmlElement("w:shd")
    node.set(qn("w:val"), "clear")
    node.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(node)


def write_report(path, jobs, left_out, status, days, min_years):
    doc = Document()
    page = doc.sections[0]
    page.orientation = WD_ORIENT.LANDSCAPE
    page.page_width, page.page_height = Inches(11.69), Inches(8.27)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(page, side, Inches(0.5))
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Calibri", Pt(9)

    doc.add_heading("Job Tracker Report", level=1)
    doc.add_paragraph(
        f"Run on {datetime.now():%d %b %Y at %H:%M}. Jobs posted in the last {days} day(s), "
        f"India or remote from India, {min_years}+ years. {len(jobs)} match(es).")

    if jobs:
        table = doc.add_table(rows=1, cols=len(HEADINGS))
        table.style = "Table Grid"
        header = table.rows[0]
        repeat = OxmlElement("w:tblHeader")
        header._tr.get_or_add_trPr().append(repeat)
        for cell, text in zip(header.cells, HEADINGS):
            shade(cell, "1F4E79")
            run = cell.paragraphs[0].add_run(text)
            run.bold = True
            run.font.color.rgb = RGBColor(255, 255, 255)
        for number, job in enumerate(jobs, 1):
            cells = table.add_row().cells
            values = [number, None, job["company"], job["location"], job["experience"],
                      job["posted"], f"{job['match']}%", job["salary"], None]
            for cell, value in zip(cells, values):
                if value is not None:
                    cell.text = safe(value)
            first = cells[1].paragraphs[0]
            first.add_run(safe(job["title"])).bold = True
            cells[1].add_paragraph(safe(job["summary"]))
            if job["gaps"]:
                cells[1].add_paragraph("Check: " + "; ".join(job["gaps"])).runs[0].italic = True
            add_link(cells[8].paragraphs[0], job["source"] or "Open", job["url"])
        table.autofit = False
        for column, width in zip(table._tbl.tblGrid.findall(qn("w:gridCol")), WIDTHS):
            column.set(qn("w:w"), str(int(width * 1440)))
        for row in table.rows:
            for cell, width in zip(row.cells, WIDTHS):
                cell.width = Inches(width)
    else:
        doc.add_paragraph("No new matching jobs on this run. See the source status below.")

    if left_out:
        doc.add_heading(f"Left out: asks for under {min_years} years", level=2)
        for line in left_out[:40]:
            doc.add_paragraph(safe(line), style="List Bullet")
    doc.add_heading("Source status", level=2)
    for site, text in status.items():
        doc.add_paragraph(safe(f"{site.title()}: {text}"), style="List Bullet")
    doc.add_paragraph(
        "Match % is a keyword-based estimate against your resume (function 40, seniority 20, "
        "skills 25, industry 15). It is not an ATS score. Check each ad before applying.")
    doc.save(path)
