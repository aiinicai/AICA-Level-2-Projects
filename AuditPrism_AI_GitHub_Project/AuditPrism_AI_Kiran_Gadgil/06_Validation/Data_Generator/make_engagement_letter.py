"""Creates the fictitious engagement letter used by the AuditPrism AI test data, in four formats:
.txt, .docx, .pdf and a .png "scan" of page 1.

Usage:  python make_engagement_letter.py [output_folder]
(default: output/Engagement_Letter and output_small/Engagement_Letter next to this script)
"""
import os, subprocess, sys
from docx import Document
from docx.shared import Pt
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

NAME = "Engagement_Letter_IA-2025-26-07"
HEAD = ["KGG & ASSOCIATES", "Chartered Accountants", "Office 304, Shivaji Nagar, Pune 411005 (fictitious firm)"]
REF = ["Ref: IA/2025-26/07", "Date: 18th April 2026"]
TO = ["To,", "The Board of Directors and Audit Committee", "Shreeyash Engineering Pvt. Ltd.", "Plot 45, Bhosari MIDC, Pune 411026"]
SUB = "Sub: Internal audit of Shreeyash Engineering Pvt. Ltd. for FY 2025-26"
SECTIONS = [
    ("1. Appointment", "We refer to the resolution of the Audit Committee appointing us as internal auditors of Shreeyash Engineering Pvt. Ltd. "
     "(the Company). This letter sets out the terms of the engagement in line with SIA 120, Terms of Internal Audit Engagement."),
    ("2. Period", "The internal audit will cover the period from 1st April 2025 to 31st March 2026."),
    ("3. Objective", "The objective of the engagement is to analyse, using data analytics, the transactions of the areas in scope and to "
     "identify irregularities, fraud risk indicators and compliance exceptions for management action. The engagement does not include "
     "an evaluation of the design or operating effectiveness of internal controls, and no opinion will be given on internal controls "
     "or internal financial controls."),
    ("4. Scope", "The scope covers Procure-to-Pay (purchases, vendor master and payables), Order-to-Cash (sales and receivables), "
     "Treasury (bank and cash management), Inventory (stores and physical verification) and the year-end closing and financial "
     "reporting process, including the MIS presented to the Board."),
    ("5. Approach", "We will use data analytics over full populations of the Company's records, followed by verification of the red "
     "flags with documents and explanations. Our work does not constitute a forensic engagement."),
    ("6. Reporting", "Our reports will be addressed to the Audit Committee, with action reports to the heads of departments for their "
     "responses. The internal audit report will be issued within 30 days of the completion of fieldwork, unless otherwise agreed in writing."),
    ("7. Management's responsibility", "Management is responsible for designing and maintaining internal controls and for providing "
     "complete and accurate data."),
]
SIGN = ["Yours faithfully,", "For KGG & Associates", "Chartered Accountants", "", "Partner"]
FOOT = "(This is a fictitious letter created for testing AuditPrism AI.)"


def text():
    out = HEAD + [""] + REF + [""] + TO + ["", SUB, "", "Dear Sirs,", ""]
    for h, b in SECTIONS:
        out += [h, b, ""]
    return "\n".join(out + SIGN + [FOOT]) + "\n"


def write_docx(path):
    d = Document()
    st = d.styles["Normal"]; st.font.name = "Arial"; st.font.size = Pt(11)
    def para(t, bold=False, space=0):
        p = d.add_paragraph(); r = p.add_run(t); r.bold = bold; p.paragraph_format.space_after = Pt(space)
    for i, t in enumerate(HEAD): para(t, bold=i == 0, space=8 if i == len(HEAD) - 1 else 0)
    para(REF[0], bold=True); para(REF[1], space=8)
    for i, t in enumerate(TO): para(t, space=8 if i == len(TO) - 1 else 0)
    para(SUB, bold=True, space=8); para("Dear Sirs,", space=8)
    for h, b in SECTIONS: para(h); para(b, space=8)
    for t in SIGN: para(t)
    para(FOOT)
    d.save(path)


def write_pdf(path):
    n = ParagraphStyle("n", fontName="Helvetica", fontSize=11, leading=15)
    b = ParagraphStyle("b", parent=n, fontName="Helvetica-Bold")
    esc = lambda s: s.replace("&", "&amp;")
    f = []
    for i, t in enumerate(HEAD): f.append(Paragraph(esc(t), b if i == 0 else n))
    f += [Spacer(1, 10), Paragraph(esc(REF[0]), b), Paragraph(esc(REF[1]), n), Spacer(1, 10)]
    f += [Paragraph(esc(t), n) for t in TO] + [Spacer(1, 10), Paragraph(esc(SUB), b), Spacer(1, 10), Paragraph("Dear Sirs,", n), Spacer(1, 10)]
    for h, t in SECTIONS: f += [Paragraph(esc(h), n), Paragraph(esc(t), n), Spacer(1, 10)]
    f += [Paragraph(esc(t) or "&nbsp;", n) for t in SIGN] + [Spacer(1, 10), Paragraph(esc(FOOT), n)]
    SimpleDocTemplate(path, pagesize=A4, leftMargin=60, rightMargin=60, topMargin=50, bottomMargin=50).build(f)


def main(folders):
    for out in folders:
        os.makedirs(out, exist_ok=True)
        base = os.path.join(out, NAME)
        open(base + ".txt", "w", encoding="utf-8").write(text())
        write_docx(base + ".docx"); write_pdf(base + ".pdf")
        # page 1 as a picture, to stand in for a scanned copy
        subprocess.run(["pdftoppm", "-png", "-r", "110", "-f", "1", "-l", "1", "-singlefile", base + ".pdf", base + "_scan"], check=True)
        print("written:", out)


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    main(sys.argv[1:] or [os.path.join(here, "output", "Engagement_Letter"), os.path.join(here, "output_small", "Engagement_Letter")])
