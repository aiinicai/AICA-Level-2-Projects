"""Export an analysis to HTML, PDF, Word and Excel."""
import html
import re
import sys
from datetime import datetime
from pathlib import Path

from . import APP_NAME, CREDIT, ai, charts, prices, valuation

PERCENT = {"Revenue growth", "EBITDA margin", "Net profit growth", "Net margin", "ROE", "ROCE",
           "ROA", "Accruals / assets", "Other income / PBT", "Effective tax rate"}
RATIO = {"Asset turnover", "Debt / equity", "Interest coverage", "Current ratio", "Cash flow / profit", "EPS (Rs)"}
DISCLAIMER = ("Automated screening of public filings. It can be wrong or incomplete; verify against "
              "the original documents. The BUY/HOLD/SELL signal is a mechanical rule, not investment advice.")


def fmt(name: str, x) -> str:
    if x is None:
        return "-"
    if name in PERCENT:
        return f"{x:.1%}"
    if name in RATIO:
        return f"{x:,.2f}"
    return f"{x:,.0f}"


def score_text(r: dict) -> str:
    if r["score"] is None:
        return "Score: not calculated (no financial figures)"
    return f"Score {r['score']}/100, grade {r['grade']}"


def table_rows(r: dict) -> list[list[str]]:
    if not r["metrics"]:
        return []
    head = ["Rs crore / ratio"] + [f"FY{y}" for y in r["years"]]
    names = next(iter(r["metrics"].values())).keys()
    return [head] + [[n] + [fmt(n, r["metrics"][y][n]) for y in r["years"]] for n in names]


def clean(text: str) -> str:
    """Drop control characters that Word and Excel reject."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]", "", str(text))


def verdict_lines(r: dict) -> list[str]:
    if not r.get("verdict"):
        return []
    rows = [f"{a}: {b}" if b else a for a, b in valuation.lines(r)]
    return ai.verdict_text(r["verdict"]).split("\n") + [""] + rows


def all_specs(r: dict) -> list[dict]:
    price = charts.price_spec(r["prices"]) if r.get("prices") else None
    return ([price] if price else []) + charts.specs(r)


def to_html(r: dict, summary: str, path: Path) -> Path:
    e = lambda s: html.escape(str(s))
    c = r["company"]
    rows = table_rows(r)
    table = "".join("<tr>" + "".join(f"<{'th' if i == 0 else 'td'}>{e(v)}</{'th' if i == 0 else 'td'}>" for v in row) + "</tr>"
                    for i, row in enumerate(rows))
    flags = "".join(f"<li class='{f['severity']}'><b>{e(f['severity'].upper())} - {e(f['title'])}</b><br>{e(f['detail'])}</li>"
                    for f in r["flags"]) or "<li>No automated flags.</li>"
    text = ""
    if r["text"]:
        text = "<h2>Annual report text</h2>" + "".join(
            f"<h3>{e(k)} (page {v['page']}, {v['mentions']} mentions)</h3><blockquote>{e(v['excerpt'])}</blockquote>"
            for k, v in r["text"]["topics"].items())
    figures = "".join(f"<figure>{charts.svg(c)}</figure>" for c in all_specs(r))
    if r.get("prices"):
        figures = f"<p>{e(prices.describe(r['prices']))}</p>" + figures
    path.write_text(f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{e(c.get('name'))} - autopsy</title>
<style>header{{background:#14213d;color:#fff;padding:14px 18px;border-radius:8px}}header b{{font-size:20px}}
body{{font:14px Segoe UI,Arial;max-width:1080px;margin:24px auto;padding:0 12px}}table{{border-collapse:collapse}}
td,th{{border:1px solid #ccc;padding:4px 10px;text-align:right}}td:first-child,th:first-child{{text-align:left}}
li{{margin:6px 0}}.high b{{color:#b00020}}.medium b{{color:#b35c00}}figure{{display:inline-block;margin:6px}}
pre{{white-space:pre-wrap;font:14px Segoe UI,Arial}}svg text{{font-size:11px}}blockquote{{color:#444}}</style></head><body>
<header><b>{APP_NAME}</b><br>{CREDIT}</header>
<h1>{e(c.get('name'))} ({e(c.get('symbol'))})</h1><p>CIN: {e(c.get('cin') or 'not available')} |
{e(score_text(r))} | Generated {datetime.now():%d %b %Y %H:%M} by {APP_NAME}</p>
<h2>Signal and valuation</h2><pre>{e(chr(10).join(verdict_lines(r)))}</pre>
<h2>Analysis</h2><pre>{e(summary)}</pre><h2>Red flags</h2><ul>{flags}</ul><h2>Charts</h2>{figures}
<h2>Financial metrics</h2><table>{table}</table>{text}<h2>Notes</h2><ul>{''.join(f'<li>{e(n)}</li>' for n in r['notes'])}</ul>
<p><i>{DISCLAIMER}</i></p><p><b>{CREDIT}</b></p></body></html>""", "utf-8")
    return path


def to_pdf(r: dict, summary: str, path: Path) -> Path:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    st = getSampleStyleSheet()
    # Built-in PDF fonts are Latin-1 only.
    safe = lambda s: html.escape(clean(s).replace("₹", "Rs ").encode("cp1252", "replace").decode("cp1252"))
    c = r["company"]
    story = [Paragraph(safe(f"{c.get('name')} ({c.get('symbol')})"), st["Title"]),
             Paragraph(f"<b>{APP_NAME}</b> - {CREDIT}", st["Normal"]),
             Paragraph(safe(f"CIN: {c.get('cin') or 'not available'} | {score_text(r)}"), st["Normal"]),
             Paragraph("Signal and valuation", st["Heading2"])]
    story += [Paragraph(safe(x), st["Normal"]) if x.strip() else Spacer(1, 6) for x in verdict_lines(r)]
    story.append(Paragraph("Analysis", st["Heading2"]))
    story += [Paragraph(safe(line), st["Normal"]) if line.strip() else Spacer(1, 6) for line in summary.split("\n")]
    rows = table_rows(r)
    if rows:
        t = Table(rows, repeatRows=1)
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dbe5f1")),
                               ("ALIGN", (1, 0), (-1, -1), "RIGHT")]))
        story += [Paragraph("Financial metrics", st["Heading2"]), t]
    figures = all_specs(r)
    if figures:
        story.append(Paragraph("Charts", st["Heading2"]))
        if r.get("prices"):
            story.append(Paragraph(safe(prices.describe(r["prices"])), st["Normal"]))
        for spec in figures:
            story += [Spacer(1, 8), Image(charts.png(spec), width=470, height=470 * 340 / 640)]
    if r["text"]:
        story.append(Paragraph("Annual report text", st["Heading2"]))
        for k, v in r["text"]["topics"].items():
            story += [Paragraph(safe(f"{k} (page {v['page']})"), st["Heading3"]), Paragraph(safe(v["excerpt"]), st["Normal"])]
    story.append(Paragraph("Notes", st["Heading2"]))
    story += [Paragraph(safe(n), st["Normal"]) for n in r["notes"] + [DISCLAIMER]]
    def footer(canvas, doc):
        canvas.setFont("Helvetica", 8)
        canvas.drawString(40, 24, CREDIT)
        canvas.drawRightString(A4[0] - 40, 24, f"Page {doc.page}")

    SimpleDocTemplate(str(path), pagesize=A4, title=clean(c.get("name", "")), author="CA Randal Rodrigues").build(
        story, onFirstPage=footer, onLaterPages=footer)
    return path


def to_docx(r: dict, summary: str, path: Path) -> Path:
    from docx import Document

    if hasattr(sys, "_MEIPASS"):
        # python-docx opens its footer template via "docx/parts/../templates"; in the packaged
        # program "parts" is not a real folder, so create it.
        (Path(sys._MEIPASS) / "docx" / "parts").mkdir(parents=True, exist_ok=True)

    d = Document()
    c = r["company"]
    d.add_heading(clean(f"{c.get('name')} ({c.get('symbol')})"), 0)
    d.add_paragraph(f"{APP_NAME} - {CREDIT}")
    d.sections[0].footer.paragraphs[0].text = CREDIT
    d.core_properties.author = "CA Randal Rodrigues"
    d.add_paragraph(f"CIN: {c.get('cin') or 'not available'} | {score_text(r)}")
    d.add_heading("Signal and valuation", 1)
    for line in verdict_lines(r):
        d.add_paragraph(clean(line))
    d.add_heading("Analysis", 1)
    for line in clean(summary).split("\n"):
        d.add_paragraph(line)
    rows = table_rows(r)
    if rows:
        d.add_heading("Financial metrics", 1)
        t = d.add_table(rows=len(rows), cols=len(rows[0]), style="Light Grid Accent 1")
        for i, row in enumerate(rows):
            for j, value in enumerate(row):
                t.cell(i, j).text = value
    figures = all_specs(r)
    if figures:
        d.add_heading("Charts", 1)
        for spec in figures:
            d.add_picture(charts.png(spec), width=d.sections[0].page_width - d.sections[0].left_margin - d.sections[0].right_margin)
    d.add_heading("Notes", 1)
    for n in r["notes"] + [DISCLAIMER]:
        d.add_paragraph(clean(n))
    d.save(path)
    return path


def to_xlsx(r: dict, summary: str, path: Path) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()

    def sheet(ws, title, rows, width=18):
        ws.title = title
        for row in rows:
            ws.append([clean(v) if isinstance(v, str) else v for v in row])
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for col in ws.iter_cols():
            ws.column_dimensions[col[0].column_letter].width = width
        ws.column_dimensions["A"].width = 46
        for row in ws.iter_rows():
            for cell in row:  # company/report text must never run as a formula
                if cell.data_type == "f":
                    cell.data_type = "s"

    names = list(next(iter(r["metrics"].values()))) if r["metrics"] else []
    sheet(wb.active, "Metrics", [["Metric"] + [f"FY{y}" for y in r["years"]]] +
          [[n] + [r["metrics"][y][n] for y in r["years"]] for n in names])
    for row in wb["Metrics"].iter_rows(min_row=2):
        for cell in row[1:]:
            name = row[0].value
            cell.number_format = "0.0%" if name in PERCENT else "0.00" if name in RATIO else "#,##0"
    fields = sorted({k for v in r["data"].values() for k in v})
    sheet(wb.create_sheet(), "Filed data", [["XBRL element (Rs crore)"] + [f"FY{y}" for y in r["years"]]] +
          [[k] + [r["data"][y].get(k) for y in r["years"]] for k in fields])
    sheet(wb.create_sheet(), "Red flags", [["Severity", "Flag", "Detail", "Source"]] +
          [[f["severity"], f["title"], f["detail"], f["source"]] for f in r["flags"]], 60)
    sheet(wb.create_sheet(), "Analysis", [["Analysis"]] + [[line] for line in summary.split("\n")]
          + [[""], [CREDIT]])
    if r.get("verdict"):
        sheet(wb.create_sheet("Verdict", 0), "Verdict", [["Signal and valuation"]] + [[x] for x in verdict_lines(r)], 100)
        wb["Verdict"].column_dimensions["A"].width = 100
        wb.active = 0
    figures = all_specs(r)
    if figures:
        from openpyxl.drawing.image import Image as XLImage

        ws = wb.create_sheet("Charts")
        ws["A1"] = CREDIT
        for i, spec in enumerate(figures):
            picture = XLImage(charts.png(spec))
            picture.width, picture.height = 560, 298
            ws.add_image(picture, f"{'A' if i % 2 == 0 else 'J'}{3 + (i // 2) * 16}")
    if r.get("prices"):
        sheet(wb.create_sheet(), "Share price", [["Date", "Close (adjusted)", "Close (as traded)"]] +
              [[d, a, raw] for (d, a), (_, raw) in zip(r["prices"]["series"], r["prices"]["raw"])])
    wb.properties.creator = "CA Randal Rodrigues"
    wb.save(path)
    return path


def export_all(r: dict, summary: str, folder: Path) -> list[Path]:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^A-Za-z0-9]+", "_", r["company"].get("symbol") or "company").strip("_") or "company"
    stem = f"{stem}_autopsy_{datetime.now():%Y%m%d_%H%M%S}"
    return [fn(r, summary, folder / f"{stem}.{ext}") for fn, ext in
            ((to_html, "html"), (to_pdf, "pdf"), (to_docx, "docx"), (to_xlsx, "xlsx"))]
