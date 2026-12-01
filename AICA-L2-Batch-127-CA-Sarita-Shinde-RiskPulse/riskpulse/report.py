"""Outputs: Excel workpaper (live formulas), Word memo, self-contained HTML dashboard, CSV for dashboards."""
import io
from datetime import datetime

import pandas as pd
import plotly.io as pio
from docx import Document
from docx.shared import Pt, RGBColor
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill
from openpyxl.styles.borders import Side

from . import config
from .config import COMPANY, cur
from .graphs import fig_heatmap, fig_network, fig_timeline

DISCLAIMER = ("All companies, people and figures are fictional (demo data). Findings are indicators that need inquiry; "
              "they are not conclusions about any person. Rules decide every finding; no AI runs in this tool.")
F = "Arial"
HDR = PatternFill("solid", start_color="0F4C81")
YEL = PatternFill("solid", start_color="FFF2CC")
thin = Side(style="thin", color="BFBFBF")
BD = Border(left=thin, right=thin, top=thin, bottom=thin)
RATE_FILL = {"Low": "CDEBD7", "Medium": "FFF1B8", "High": "FFD9B8", "Critical": "F6C1C1"}


def mny(x):
    return f"{cur()} {x:,.0f}"


def _hdr(ws, row, heads, widths):
    for c, (h, w) in enumerate(zip(heads, widths), 1):
        x = ws.cell(row=row, column=c, value=h)
        x.font, x.fill, x.border = Font(name=F, bold=True, color="FFFFFF"), HDR, BD
        x.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[chr(64 + c) if c <= 26 else "A"].width = w
    ws.row_dimensions[row].height = 30


def _put(ws, r, vals, wrap=(), fmt=None, fills=None):
    for j, v in enumerate(vals, 1):
        x = ws.cell(row=r, column=j, value=v)
        x.font, x.border = Font(name=F, size=10), BD
        x.alignment = Alignment(vertical="top", wrap_text=j in wrap)
        if fmt and j in fmt:
            x.number_format = fmt[j]
        if fills and j in fills:
            x.fill = fills[j]


def _title(ws, text, sub=None):
    ws["A1"] = text
    ws["A1"].font = Font(name=F, bold=True, size=14, color="0F4C81")
    if sub:
        ws["A2"] = sub
        ws["A2"].font = Font(name=F, italic=True, size=9, color="595959")


def history_rows(history):
    return [dict(cycle=h["n"], tests=f"{sum(t['ran'] for t in h['tests'])}/{len(h['tests'])}", flagged=h["flagged"], cleared=h["cleared"],
                 cases=h["cases"], exposure=h["exposure"], records=h.get("records", 0)) for h in history]


# =================================================================== Excel
def excel_bytes(cycle, st) -> bytes:
    """st: dict(reg_dec, aud_props, aud_dec, changes, approver, file_log, history, reg_before)."""
    config.CUR["code"] = cycle.params.currency
    wb = Workbook()
    reg_dec, aud_props, aud_dec = st["reg_dec"], st["aud_props"], st["aud_dec"]
    wb.active.title = "Summary"
    ws = wb["Summary"]

    # ---- Risk register with proposals
    wr = wb.create_sheet("Risk register")
    _title(wr, f"Risk register: cycle {cycle.n} proposals", "Yellow cells are decisions by the CA and risk owner. Scores and ratings recalculate by formula.")
    heads = ["Risk", "Description", "Owner", "Likelihood", "Impact", "Score", "Rating", "Depth", "Frequency", "Proposed likelihood",
             "Proposed score", "Proposed rating", "Action", "Why", "Decision", "Note"]
    _hdr(wr, 4, heads, [7, 40, 20, 10, 8, 8, 10, 10, 11, 12, 11, 12, 12, 70, 12, 30])
    for i, pr in enumerate(cycle.reg_proposals):
        r = 5 + i
        dec = reg_dec.get(pr["risk_id"], ("Pending", ""))
        _put(wr, r, [pr["risk_id"], pr["risk"], pr["owner"], pr["L"], pr["I"], f"=D{r}*E{r}", None, pr["depth_name"],
                     cycle.register.set_index("risk_id").loc[pr["risk_id"], "frequency"], pr["new_L"], f"=J{r}*E{r}", None, pr["action"],
                     "; ".join(pr["reasons"]), dec[0] if pr["action"] in ("Raise", "Cool") else "n/a", dec[1]], wrap=(2, 14, 16),
             fills={15: YEL, 16: YEL})
        rating = lambda c: f'=IF({c}{r}>=20,"Critical",IF({c}{r}>=15,"High",IF({c}{r}>=8,"Medium","Low")))'
        wr.cell(row=r, column=7, value=rating("F")).font = Font(name=F, size=10)
        wr.cell(row=r, column=12, value=rating("K")).font = Font(name=F, size=10)
        for col in (7, 12):
            wr.cell(row=r, column=col).border = BD
    last_r = 4 + len(cycle.reg_proposals)
    wr.freeze_panes = "C5"

    # ---- Test plan
    wt = wb.create_sheet("Test plan")
    _title(wt, "Test plan: the risk register sets the depth", "A test runs only if the depth of its risk is at least the test's depth.")
    _hdr(wt, 4, ["Test", "Name", "Risk", "Depth", "Sources joined", "Ran", "Flagged", "Cleared", "Type"], [7, 46, 7, 10, 52, 7, 9, 9, 18])
    for i, t in enumerate(cycle.tests_run):
        _put(wt, 5 + i, [t["test"], t["name"], t["risk"], t["depth_name"], ", ".join(t["sources"]), "Yes" if t["ran"] else "No", t["flagged"], t["cleared"], t["kind"]], wrap=(2, 5))
    last_t = 4 + len(cycle.tests_run)

    # ---- Findings
    wf = wb.create_sheet("Findings")
    _title(wf, "Findings", "Cleared findings keep their reason, so nothing disappears without a trace.")
    _hdr(wf, 4, ["ID", "Test", "Risk", "Depth", "Severity", "Status", "Title", "What was seen", "Why cleared", f"Amount ({cur()})", "Type"], [8, 7, 7, 10, 9, 10, 36, 90, 50, 14, 18])
    for i, f in enumerate(cycle.findings):
        _put(wf, 5 + i, [f["id"], f["test"], f["risk"], {1: "Baseline", 2: "Standard", 3: "Deep"}[f["depth"]], f["sev"], f["status"], f["title"],
                         f["detail"], f["reason"], sum(f["money"].values()), f["kind"]], wrap=(7, 8, 9), fmt={10: "#,##0;(#,##0);-"})
    last_f = 4 + len(cycle.findings)
    wf.freeze_panes = "A5"
    wf.auto_filter.ref = f"A4:K{max(last_f, 5)}"

    # ---- Cases
    wc = wb.create_sheet("Cases")
    _title(wc, "Cases: findings connected by shared accounts, vendors and actors")
    _hdr(wc, 4, ["Case", "Title", "Risks", "Tests", "Severity", f"Exposure ({cur()})", "Personal records", "Findings", "Summary", "Questions for management", "Next audit steps", "Pattern"],
         [9, 36, 20, 24, 9, 14, 12, 9, 60, 80, 80, 34])
    for i, c in enumerate(cycle.cases):
        _put(wc, 5 + i, [c["id"], c["title"], ", ".join(c["risks"]), ", ".join(c["tests"]), c["sev"], c["exposure"], c["records"], len(c["findings"]), c["summary"],
                         "\n".join(f"{k}. {q}" for k, q in enumerate(c["questions"], 1)), "\n".join(f"{k}. {q}" for k, q in enumerate(c["steps"], 1)), c["pattern"]],
             wrap=(2, 9, 10, 11), fmt={6: "#,##0;(#,##0);-", 7: "#,##0;(#,##0);-"})
    last_c = 4 + len(cycle.cases)

    # ---- Alerts
    wa = wb.create_sheet("Alerts")
    _title(wa, "Alert log (local file, never emailed)")
    _hdr(wa, 4, ["Date", "Level", "Risk", "Case", "Message"], [12, 10, 12, 10, 120])
    for i, a in enumerate(cycle.alerts):
        _put(wa, 5 + i, [a["date"].date(), a["level"], a["risk"], a["case"], a["message"]], wrap=(5,), fmt={1: "dd-mmm-yyyy"})

    # ---- Audit programme
    wp = wb.create_sheet("Audit programme")
    _title(wp, "Audit programme refresh: proposals", "Proposals follow the approved risk ratings. Yellow cells are for the CA.")
    _hdr(wp, 4, ["Audit", "Title", "Risk", "Rating", "Quarter now", "Quarter proposed", "Priority now", "Priority proposed", "Hours now", "Hours proposed",
                 "Action", "Why", "Decision"], [8, 56, 7, 10, 10, 10, 10, 10, 9, 9, 10, 70, 12])
    for i, a in enumerate(aud_props):
        _put(wp, 5 + i, [a["audit_id"], a["title"], a["risk_id"], a["rating"], a["q_from"], a["q_to"], a["prio_from"], a["prio_to"], a["hrs_from"], a["hrs_to"],
                         a["action"], a["reason"], aud_dec.get(a["audit_id"], "Pending") if a["action"] != "No change" else "n/a"], wrap=(2, 12), fills={13: YEL})
    last_p = 4 + len(aud_props)
    wp.cell(row=last_p + 2, column=8, value="Total hours").font = Font(name=F, bold=True)
    wp.cell(row=last_p + 2, column=9, value=f"=SUM(I5:I{last_p})").font = Font(name=F, bold=True)
    wp.cell(row=last_p + 2, column=10, value=f"=SUM(J5:J{last_p})").font = Font(name=F, bold=True)

    # ---- Change log
    wl = wb.create_sheet("Change log")
    _title(wl, "Register change log: who approved what, when and why")
    _hdr(wl, 4, ["Cycle", "Risk", "Action", "Score from", "Score to", "Rating from", "Rating to", "Approved by", "Date", "Reason", "Evidence"], [7, 7, 8, 10, 9, 11, 11, 24, 12, 80, 40])
    for i, ch in enumerate(st["changes"]):
        _put(wl, 5 + i, [ch["cycle"], ch["risk_id"], ch["action"], ch["score_from"], ch["score_to"], ch["rating_from"], ch["rating_to"], ch["approved_by"],
                         ch["date"].date(), ch["reason"], ch["evidence"]], wrap=(10, 11), fmt={9: "dd-mmm-yyyy"})

    # ---- Evidence log
    we = wb.create_sheet("Evidence log")
    _title(we, "Data analysed: SHA-256 fingerprint", "If the workbook is changed after this analysis, the fingerprint will no longer match.")
    _hdr(we, 4, ["File", "Sheet", "Rows", "SHA-256"], [34, 18, 9, 70])
    for i, f in enumerate(st["file_log"]):
        _put(we, 5 + i, [f["file"], f["sheet"], f["rows"], f["sha256"]])

    # ---- Summary (formulas)
    _title(ws, "RiskPulse Forensic Engine: assurance summary", f"{COMPANY} · cycle {cycle.n} · as of {cycle.params.as_of:%d %b %Y}")
    ws["A3"] = DISCLAIMER
    ws["A3"].font = Font(name=F, italic=True, size=9, color="C00000")
    kp = [("Tests that ran", f"=COUNTIF('Test plan'!F5:F{last_t},\"Yes\")"), ("Tests available", f"=COUNTA('Test plan'!A5:A{last_t})"),
          ("Findings flagged", f"=COUNTIF(Findings!F5:F{max(last_f, 5)},\"flagged\")"), ("Findings cleared (with reason)", f"=COUNTIF(Findings!F5:F{max(last_f, 5)},\"cleared\")"),
          ("Connected cases", f"=COUNTA(Cases!A5:A{max(last_c, 5)})"), (f"Exposure across cases ({cur()})", f"=SUM(Cases!F5:F{max(last_c, 5)})"),
          ("Personal records involved", f"=SUM(Cases!G5:G{max(last_c, 5)})"),
          ("Control signals flagged", f'=COUNTIFS(Findings!K5:K{max(last_f, 5)},"Control signal",Findings!F5:F{max(last_f, 5)},"flagged")'),
          ("Forensic indicators flagged", f'=COUNTIFS(Findings!K5:K{max(last_f, 5)},"Forensic indicator",Findings!F5:F{max(last_f, 5)},"flagged")'),
          ("Register changes proposed", f"=COUNTIF('Risk register'!M5:M{last_r},\"Raise\")+COUNTIF('Risk register'!M5:M{last_r},\"Cool\")"),
          ("Register changes approved", f"=COUNTIF('Risk register'!O5:O{last_r},\"Approved\")"),
          ("Audit programme hours now", f"='Audit programme'!I{last_p + 2}"), ("Audit programme hours proposed", f"='Audit programme'!J{last_p + 2}")]
    ws["A5"] = "Key figures"
    ws["A5"].font = Font(name=F, bold=True)
    for i, (k, v) in enumerate(kp):
        ws.cell(row=6 + i, column=1, value=k).font = Font(name=F, size=10)
        c = ws.cell(row=6 + i, column=2, value=v)
        c.font, c.number_format = Font(name=F, size=10, bold=True), "#,##0"
    r0 = 6 + len(kp) + 1
    ws.cell(row=r0, column=1, value="Loop history").font = Font(name=F, bold=True)
    for j, h in enumerate(["Cycle", "Tests ran", "Flagged", "Cleared", "Cases", f"Exposure ({cur()})", "Personal records"]):
        x = ws.cell(row=r0 + 1, column=1 + j, value=h)
        x.font, x.fill, x.border = Font(name=F, bold=True, color="FFFFFF"), HDR, BD
    for i, h in enumerate(history_rows(st["history"])):
        _put(ws, r0 + 2 + i, [h["cycle"], h["tests"], h["flagged"], h["cleared"], h["cases"], h["exposure"], h["records"]], fmt={6: "#,##0", 7: "#,##0"})
    r1 = r0 + 3 + len(st["history"])
    ws.cell(row=r1, column=1, value="Prepared by:").font = Font(name=F, bold=True)
    ws.cell(row=r1, column=2, value=f"{st['approver']}   Date: ____________")
    ws.cell(row=r1 + 1, column=1, value="Reviewed by:").font = Font(name=F, bold=True)
    ws.cell(row=r1 + 1, column=2, value="____________________   Date: ____________")
    ws.cell(row=r1 + 3, column=1, value=f"Generated {datetime.now():%d %b %Y %H:%M} by RiskPulse. Independence: the tool proposes; the risk owner and CA decide.").font = Font(name=F, italic=True, size=9, color="595959")
    ws.column_dimensions["A"].width = 44
    for col in "BCDEF":
        ws.column_dimensions[col].width = 16
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# =================================================================== Word
def docx_bytes(cycle, st) -> bytes:
    config.CUR["code"] = cycle.params.currency
    d = Document()
    d.styles["Normal"].font.name, d.styles["Normal"].font.size = "Arial", Pt(10)
    d.add_heading("Internal audit assurance update", 0)
    d.add_paragraph(f"{COMPANY} · cycle {cycle.n} · as of {cycle.params.as_of:%d %B %Y}").runs[0].bold = True
    p = d.add_paragraph(DISCLAIMER)
    p.runs[0].italic, p.runs[0].font.color.rgb = True, RGBColor(0xC0, 0, 0)
    d.add_heading("How the loop worked", 1)
    d.add_paragraph("The risk register set how deeply each area was tested. The tests ran on the data held on this computer. Findings were tagged to risks. "
                    "The tool then proposed register changes and an audit-programme refresh. The risk owner and the Head of Internal Audit decide; nothing changed without approval.")
    d.add_heading("Result", 1)
    n_fl = sum(f["status"] == "flagged" for f in cycle.findings)
    n_cl = sum(f["status"] == "cleared" for f in cycle.findings)
    d.add_paragraph(f"{sum(t['ran'] for t in cycle.tests_run)} of {len(cycle.tests_run)} tests ran. {n_fl} findings are flagged and {n_cl} were cleared with a recorded reason. "
                    f"{len(cycle.cases)} connected cases carry exposure of {mny(sum(c['exposure'] for c in cycle.cases))} and involve "
                    f"{sum(c['records'] for c in cycle.cases):,} personal records. Of the flagged findings, "
                    f"{sum(f['status'] == 'flagged' and f['kind'] == 'Control signal' for f in cycle.findings)} are control signals (where a control is missing or did not operate) and "
                    f"{sum(f['status'] == 'flagged' and f['kind'] == 'Forensic indicator' for f in cycle.findings)} are forensic indicators (what the data shows happened).")
    d.add_heading("Proposed risk-register changes", 1)
    t = d.add_table(rows=1, cols=6)
    t.style = "Table Grid"
    for i, h in enumerate(["Risk", "From", "To", "Action", "Decision", "Why"]):
        t.rows[0].cells[i].text = h
    for pr in cycle.reg_proposals:
        if pr["action"] in ("Raise", "Cool", "Not covered"):
            row = t.add_row().cells
            row[0].text, row[1].text, row[2].text = f"{pr['risk_id']} {pr['risk']}", f"{pr['score']} {pr['rating']}", f"{pr['new_score']} {pr['new_rating']}"
            row[3].text, row[4].text = pr["action"], st["reg_dec"].get(pr["risk_id"], ("Pending", ""))[0] if pr["action"] != "Not covered" else "n/a"
            row[5].text = "; ".join(pr["reasons"])
    d.add_heading("Cases", 1)
    for c in cycle.cases:
        d.add_heading(f"{c['id']} · {c['title']} · {mny(c['exposure'])}", 2)
        d.add_paragraph(c["summary"])
        for line in c["narrative"]:
            d.add_paragraph(line, style="List Bullet")
        d.add_paragraph("Questions for management").runs[0].bold = True
        for q in c["questions"]:
            d.add_paragraph(q, style="List Number")
    d.add_heading("Audit programme refresh (proposed)", 1)
    t = d.add_table(rows=1, cols=5)
    t.style = "Table Grid"
    for i, h in enumerate(["Audit", "Quarter", "Priority", "Hours", "Decision"]):
        t.rows[0].cells[i].text = h
    for a in st["aud_props"]:
        if a["action"] != "No change":
            row = t.add_row().cells
            row[0].text = f"{a['audit_id']} {a['title']}"
            row[1].text, row[2].text, row[3].text = f"{a['q_from']} to {a['q_to']}", f"{a['prio_from']} to {a['prio_to']}", f"{a['hrs_from']} to {a['hrs_to']}"
            row[4].text = st["aud_dec"].get(a["audit_id"], "Pending")
    d.add_paragraph()
    d.add_paragraph("Prepared by: ______________________   Date: ____________")
    d.add_paragraph("Reviewed by: ______________________   Date: ____________")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


# =================================================================== HTML
def html_bytes(cycle, st) -> bytes:
    config.CUR["code"] = cycle.params.currency
    first = [True]

    def fig(f):
        out = pio.to_html(f, full_html=False, include_plotlyjs=True if first[0] else False, config={"displayModeBar": False})
        first[0] = False
        return out
    before, after = st.get("reg_before"), st.get("reg_after")
    heat = fig(fig_heatmap(before, after, "Risk heat map: current rating to proposed rating") if before is not None and after is not None
               else fig_heatmap(cycle.register, None, "Risk heat map"))
    cards = []
    for c in cycle.cases:
        col = "#c8283a" if c["sev"] >= 3 else "#d9a400"
        tl = fig_timeline(c)
        cards.append(f"""<section class="card" style="border-left:6px solid {col}"><h2>{c['id']} · {c['title']} <span class="amt">{mny(c['exposure'])}</span></h2>
<p class="meta"><b>{c['pattern']}.</b> {c['summary']}</p><ul>{''.join(f'<li>{x}</li>' for x in c['narrative'])}</ul>{fig(fig_network(c))}{fig(tl) if tl else ''}
<h3>Questions for management</h3><ol>{''.join(f'<li>{q}</li>' for q in c['questions'])}</ol></section>""")
    hist = "".join(f"<tr><td>{h['cycle']}</td><td>{h['tests']}</td><td>{h['flagged']}</td><td>{h['cleared']}</td><td>{h['cases']}</td><td>{h['exposure']:,.0f}</td><td>{h['records']:,}</td></tr>" for h in history_rows(st["history"]))
    rows = "".join(f"<tr><td>{p['risk_id']} {p['risk']}</td><td>{p['score']} {p['rating']}</td><td>{p['new_score']} {p['new_rating']}</td><td>{p['action']}</td><td>{'; '.join(p['reasons'])}</td></tr>" for p in cycle.reg_proposals)
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>RiskPulse dashboard</title>
<style>body{{font-family:Arial,sans-serif;margin:0;background:#f4f6f9;color:#1d2733}}header{{background:linear-gradient(110deg,#0B1F3A,#0F4C81 60%,#0E8F9C);color:#fff;padding:24px 28px}}header h1{{margin:0;font-size:24px}}
header p{{margin:6px 0 0;opacity:.85}}main{{max-width:1050px;margin:auto;padding:18px}}.card{{background:#fff;border-radius:10px;padding:16px 22px;margin:16px 0;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
.amt{{float:right;color:#c8283a}}.meta{{color:#5b6670;font-size:13px}}li{{margin:6px 0;line-height:1.45}}.note{{font-size:12px;color:#c00000}}
table{{border-collapse:collapse;width:100%;font-size:13px}}td,th{{border:1px solid #d5dbe1;padding:6px 8px;text-align:left}}th{{background:#0F4C81;color:#fff}}</style></head><body>
<header><h1>RiskPulse Forensic Engine</h1><p>{COMPANY} · cycle {cycle.n} · from risk register to forensic review to alerts to register update</p></header><main>
<p class="note">{DISCLAIMER}</p><section class="card"><h2>Loop history</h2><table><tr><th>Cycle</th><th>Tests ran</th><th>Flagged</th><th>Cleared</th><th>Cases</th><th>Exposure ({cur()})</th><th>Personal records</th></tr>{hist}</table></section>
<section class="card"><h2>Risk movement</h2>{heat}<table><tr><th>Risk</th><th>Now</th><th>Proposed</th><th>Action</th><th>Why</th></tr>{rows}</table></section>{''.join(cards)}</main></body></html>"""
    return html.encode("utf-8")


# =================================================================== CSV
def csv_bytes(cycle) -> bytes:
    rows = [dict(id=f["id"], test=f["test"], test_name=f["test_name"], risk=f["risk"], depth=f["depth"], severity=f["sev"], status=f["status"],
                 title=f["title"], detail=f["detail"], reason=f["reason"], amount=sum(f["money"].values()), records=sum(f.get("records", {}).values()), kind=f["kind"],
                 case=next((c["id"] for c in cycle.cases if f in c["findings"]), "")) for f in cycle.findings]
    return pd.DataFrame(rows).to_csv(index=False).encode("utf-8")
