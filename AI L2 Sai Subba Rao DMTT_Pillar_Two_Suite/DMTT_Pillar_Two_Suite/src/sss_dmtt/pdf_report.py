"""Big Four style PDF report (reportlab)."""
import datetime
import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (BaseDocTemplate, Frame, Image, KeepTogether, PageBreak, PageTemplate, Paragraph, Spacer, Table,
                                TableStyle)

from . import rules as R
from .charts import render_chart

NAVY = colors.HexColor("#0B1F3A")
GOLD = colors.HexColor("#C9A227")
LIGHT = colors.HexColor("#F3F5F9")


def _styles():
    return {
        "h1": ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=16, textColor=NAVY, spaceAfter=6, spaceBefore=4),
        "p": ParagraphStyle("p", fontName="Helvetica", fontSize=9, leading=12, spaceAfter=5),
        "note": ParagraphStyle("note", fontName="Helvetica-Oblique", fontSize=8.5, leading=11, textColor=colors.HexColor("#7A5B00"),
                               backColor=colors.HexColor("#FFF7DB"), borderPadding=4, spaceAfter=6),
        "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=7, leading=8.6),
        "cellh": ParagraphStyle("cellh", fontName="Helvetica-Bold", fontSize=7, leading=8.6, textColor=colors.white),
        "kl": ParagraphStyle("kl", fontName="Helvetica", fontSize=7, textColor=colors.HexColor("#5A6478"), alignment=1),
        "kv": ParagraphStyle("kv", fontName="Helvetica-Bold", fontSize=13, textColor=NAVY, alignment=1),
        "cov": ParagraphStyle("cov", fontName="Helvetica-Bold", fontSize=28, textColor=colors.white, leading=34),
        "cov2": ParagraphStyle("cov2", fontName="Helvetica", fontSize=13, textColor=GOLD, leading=18),
        "cov3": ParagraphStyle("cov3", fontName="Helvetica", fontSize=10, textColor=colors.white, leading=14),
    }


def _esc(t):
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _flow(sections, st, width):
    fl = []
    for si, s in enumerate(sections):
        if si:
            fl.append(PageBreak())
        fl.append(Paragraph(_esc(s["title"]), st["h1"]))
        t = Table([[""]], colWidths=[width], rowHeights=[1.5])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), GOLD)]))
        fl += [t, Spacer(1, 6)]
        for b in s["blocks"]:
            kind = b[0]
            if kind == "p":
                fl.append(Paragraph(_esc(b[1]), st["p"]))
            elif kind == "note":
                fl.append(Paragraph(_esc(b[1]), st["note"]))
            elif kind == "kpi":
                items = b[1]
                cw = width / max(1, len(items))
                row1 = [Paragraph(_esc(v), st["kv"]) for _, v in items]
                row2 = [Paragraph(_esc(l), st["kl"]) for l, _ in items]
                t = Table([row1, row2], colWidths=[cw] * len(items))
                t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), LIGHT), ("LINEABOVE", (0, 0), (-1, 0), 2, GOLD),
                                       ("BOX", (0, 0), (-1, -1), 0.4, colors.HexColor("#D5DAE3")),
                                       ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.white), ("TOPPADDING", (0, 0), (-1, -1), 5),
                                       ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
                fl += [t, Spacer(1, 8)]
            elif kind == "table":
                hdr, rows = b[1], b[2]
                data = [[Paragraph(_esc(h), st["cellh"]) for h in hdr]] + [[Paragraph(_esc(c), st["cell"]) for c in r] for r in rows]
                if not rows:
                    data.append([Paragraph("No data", st["cell"])] + [""] * (len(hdr) - 1))
                n = len(hdr)
                lens = [max([len(str(h))] + [min(60, len(str(r[i]))) for r in rows if i < len(r)] + [4]) for i, h in enumerate(hdr)]
                tot = float(sum(lens))
                cws = [max(width * 0.05, width * l / tot) for l in lens]
                sc = width / sum(cws)
                cws = [c * sc for c in cws]
                t = Table(data, colWidths=cws, repeatRows=1)
                sty = [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                       ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#C8CFDB")), ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                       ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]
                for i in range(2, len(data), 2):
                    sty.append(("BACKGROUND", (0, i), (-1, i), LIGHT))
                t.setStyle(TableStyle(sty))
                fl += [t, Spacer(1, 8)]
            elif kind == "chart":
                png = render_chart(b[1], b[2], b[3], b[4])
                fl += [Image(io.BytesIO(png), width=min(width, 190 * mm), height=min(width, 190 * mm) * 3.2 / 7.0), Spacer(1, 6)]
    return fl


def build_pdf(path, sections, title, group_name, results=None, company=None):
    company = company or {}
    st = _styles()
    ps = landscape(A4)
    W, H = ps
    lm = 15 * mm
    cw = W - 2 * lm
    today = datetime.date.today().strftime("%d %B %Y")
    firm = company.get("firm") or R.FIRM_NAME

    def cover(c, d):
        c.saveState()
        c.setFillColor(NAVY)
        c.rect(0, 0, W, H, fill=1, stroke=0)
        c.setFillColor(GOLD)
        c.rect(lm, H - 40 * mm, 40 * mm, 2.5, fill=1, stroke=0)
        c.setFont("Helvetica-Bold", 11)
        c.drawString(lm, H - 30 * mm, firm.upper())
        c.restoreState()

    def later(c, d):
        c.saveState()
        c.setFillColor(NAVY)
        c.rect(0, H - 12 * mm, W, 12 * mm, fill=1, stroke=0)
        c.setFillColor(GOLD)
        c.rect(0, H - 12.8 * mm, W, 0.8 * mm, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 8)
        c.drawString(lm, H - 8 * mm, f"{R.APP_NAME}  |  {group_name}")
        c.drawRightString(W - lm, H - 8 * mm, title)
        c.setFillColor(colors.HexColor("#5A6478"))
        c.setFont("Helvetica", 6.5)
        c.drawString(lm, 8 * mm, R.DISCLAIMER[:190])
        c.drawRightString(W - lm, 8 * mm, f"{firm}  |  Page {d.page}")
        c.restoreState()

    doc = BaseDocTemplate(path, pagesize=ps, leftMargin=lm, rightMargin=lm, topMargin=18 * mm, bottomMargin=16 * mm,
                          title=title, author=firm)
    f1 = Frame(lm, 20 * mm, cw, H - 70 * mm, id="c1")
    f2 = Frame(lm, 14 * mm, cw, H - 34 * mm, id="c2")
    doc.addPageTemplates([PageTemplate(id="cover", frames=[f1], onPage=cover), PageTemplate(id="body", frames=[f2], onPage=later)])
    story = [Spacer(1, 20 * mm), Paragraph(_esc(title), st["cov"]), Spacer(1, 6),
             Paragraph(_esc(group_name), st["cov2"]),
             Paragraph(f"Fiscal year {results.year if results else ''}  |  Prepared {today}", st["cov3"]), Spacer(1, 14),
             Paragraph(_esc(f"Prepared by {firm} under {R.LAW_REF}"), st["cov3"]), Spacer(1, 40),
             Paragraph(_esc(R.DISCLAIMER), st["cov3"])]
    from reportlab.platypus.doctemplate import NextPageTemplate
    story += [NextPageTemplate("body"), PageBreak()]
    story += _flow(sections, st, cw)
    story += [Spacer(1, 10), Paragraph(_esc(R.DISCLAIMER), st["note"])]
    doc.build(story)
    return path
