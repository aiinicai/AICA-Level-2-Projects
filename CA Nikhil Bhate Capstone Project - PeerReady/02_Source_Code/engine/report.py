"""Word report and Excel gap register."""
from __future__ import annotations

import io

import pandas as pd
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, RGBColor

from .assess import findings_frame, remediation_plan

RAG = {"green": RGBColor(0x1E, 0x7B, 0x34), "amber": RGBColor(0xB2, 0x6B, 0x00), "red": RGBColor(0xB0, 0x1E, 0x1E)}


def _table(doc, df: pd.DataFrame, widths=None):
    t = doc.add_table(rows=1, cols=len(df.columns))
    t.style = "Light Grid Accent 1"
    for i, c in enumerate(df.columns):
        t.rows[0].cells[i].text = str(c)
    for _, r in df.iterrows():
        cells = t.add_row().cells
        for i, c in enumerate(df.columns):
            v = r[c]
            cells[i].text = "" if pd.isna(v) else (f"{v:%d-%b-%Y}" if hasattr(v, "strftime") else str(v))
    for row in t.rows:
        for c in row.cells:
            for p in c.paragraphs:
                for run in p.runs:
                    run.font.size = Pt(8.5)
    return t


def build_word_report(ds, result, checklist, rules, summary_text: str) -> bytes:
    sc = result["scores"]
    fdf = findings_frame(result["findings"])
    plan = remediation_plan(result["findings"], result["as_of"])
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10.5)

    doc.add_heading("Pre-Peer-Review Readiness Report", 0)
    doc.add_paragraph(f"Practice unit: {ds.profile.get('firm_name')}\n"
                      f"Assessment as of: {result['as_of']:%d %B %Y}\n"
                      f"Review period: {rules['review_period']['start']} to {rules['review_period']['end']}\n"
                      f"Prepared with: PeerReady v1.0 (AICA Level 2 capstone)")
    p = doc.add_paragraph()
    r = p.add_run(f"Readiness score: {sc['overall']:.1f} / 100 – {sc['band']}")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(14), RAG[sc["colour"]]

    doc.add_heading("1. Executive summary", 1)
    doc.add_paragraph(summary_text)

    doc.add_heading("2. Scores by element", 1)
    el = pd.DataFrame([{"Element": f"{k} – {sc['names'][k]}", "Score": f"{v:.1f}",
                        "Gaps": int(((fdf.element == k) & fdf.status.isin(["Gap", "Partial"])).sum())}
                       for k, v in sc["elements"].items()])
    _table(doc, el)

    doc.add_heading("3. Engagements selected for review", 1)
    reg = ds.register.set_index("eng_id")
    sdf = pd.DataFrame([{"Engagement": e, "Client": reg.loc[e, "client"], "Type": reg.loc[e, "engagement_type"],
                         "Partner": reg.loc[e, "partner"], "Reason": result["sample_reasons"][e]}
                        for e in result["sample"]])
    _table(doc, sdf)

    doc.add_heading("4. Gap register", 1)
    gaps = fdf[fdf.status.isin(["Gap", "Partial"])][["scope", "check_id", "severity", "question", "evidence"]]
    gaps.columns = ["Scope", "Check", "Severity", "Requirement", "Evidence / observation"]
    _table(doc, gaps)

    doc.add_heading("5. Remediation plan", 1)
    if not plan.empty:
        _table(doc, plan[["priority", "scope", "check_id", "action", "owner", "target_date"]]
               .rename(columns=str.title))

    doc.add_heading("6. Basis, limitations and verification notes", 1)
    notes = [
        "This is a self-assessment aid for a practice unit preparing for peer review under the ICAI Peer Review "
        "Guidelines, 2022. It is not a peer review and does not express any opinion.",
        "Checklist structure follows Form 1 Part B (General Controls, based on SQC 1) in paraphrased form; "
        + ("it has been validated by the user." if checklist.get("validated_by_reviewer") else
           "it has NOT yet been validated by a peer reviewer."),
        "SQM 1 and SQM 2: ICAI deferred their mandatory effective date (Council, March 2026); SQC 1 continues to apply "
        "until further announcement. Confirm the position on the date of use.",
        "Sample size and selection criteria must be set from the Peer Review Board's current sample selection criteria.",
    ]
    for k in ("cpe_hours_min_per_year", "udin_max_days_from_signing", "file_assembly_max_days"):
        v = rules[k]
        notes.append(f"Parameter '{k}' = {v['value']} – {v['source']} [{v['status']}].")
    for k, v in rules["audit_ceilings"].items():
        notes.append(f"Ceiling '{k}' = {v['value']} – {v['source']} [{v['status']}].")
    for n in notes:
        doc.add_paragraph(n, style="List Bullet")

    foot = doc.add_paragraph("Generated from synthetic sample data for demonstration." if "SAMPLE" in str(ds.profile.get("firm_name")) else "")
    foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def build_excel(ds, result) -> bytes:
    fdf = findings_frame(result["findings"])
    plan = remediation_plan(result["findings"], result["as_of"])
    sc = result["scores"]
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame([{"Element": k, "Name": sc["names"][k], "Score": v} for k, v in sc["elements"].items()]
                     + [{"Element": "OVERALL", "Name": sc["band"], "Score": sc["overall"]}]).to_excel(xw, sheet_name="Scores", index=False)
        fdf[fdf.status.isin(["Gap", "Partial"])].to_excel(xw, sheet_name="Gap register", index=False)
        plan.to_excel(xw, sheet_name="Remediation plan", index=False)
        fdf.to_excel(xw, sheet_name="All checks", index=False)
        pd.DataFrame([{"eng_id": e, "reason": result["sample_reasons"][e]} for e in result["sample"]]).to_excel(xw, sheet_name="Sample", index=False)
        for ws in xw.book.worksheets:
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(60, max(10, max(len(str(c.value or "")) for c in col) + 2))
    return buf.getvalue()
