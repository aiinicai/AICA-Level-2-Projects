"""Client-ready A4 PDF, Excel, and JSON report generator."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

import openpyxl
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.db.repository import FirmSettings
from app.engine.doc_checklist import get_gap_checklists
from app.models.client import ClientAssessmentInput
from app.models.rule import AssessmentSummary, EvaluationResult
from app.pdf.charts import create_summary_chart

NAVY = colors.HexColor("#1B365D")
SLATE = colors.HexColor("#334155")
LIGHT_BG = colors.HexColor("#F8FAFC")
BORDER = colors.HexColor("#CBD5E1")

STATUS_BG = {
    "Mandatory": colors.HexColor("#FEE2E2"),
    "Review": colors.HexColor("#FEF3C7"),
    "Voluntary": colors.HexColor("#DCFCE7"),
    "Not Applicable": colors.HexColor("#F1F5F9"),
}
STATUS_FG = {
    "Mandatory": colors.HexColor("#B91C1C"),
    "Review": colors.HexColor("#B45309"),
    "Voluntary": colors.HexColor("#15803D"),
    "Not Applicable": colors.HexColor("#475569"),
}


def _inr(val: Optional[float]) -> str:
    if val is None:
        return "Not Provided"
    return f"INR {val:,.0f}"


def generate_pdf_report(
    output_path: Path,
    client: ClientAssessmentInput,
    summary: AssessmentSummary,
    firm: FirmSettings,
    doc_progress: Optional[Dict[str, List[str]]] = None,
) -> Path:
    """Generate a multi-section, branded A4 client-ready PDF report."""
    output_path = Path(output_path)
    doc_progress = doc_progress or {}

    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("CR_H1", parent=styles["Heading1"], fontSize=16, textColor=NAVY, spaceAfter=8)
    h2 = ParagraphStyle("CR_H2", parent=styles["Heading2"], fontSize=12.5, textColor=NAVY, spaceBefore=10, spaceAfter=6)
    body = ParagraphStyle("CR_Body", parent=styles["Normal"], fontSize=9.2, leading=13, textColor=SLATE)
    small = ParagraphStyle("CR_Small", parent=styles["Normal"], fontSize=8.2, leading=11, textColor=SLATE)
    cover_title = ParagraphStyle("CR_Cover", parent=styles["Title"], fontSize=24, leading=28, textColor=NAVY, alignment=TA_LEFT)
    cover_sub = ParagraphStyle("CR_CoverSub", parent=styles["Normal"], fontSize=13, leading=18, textColor=SLATE)

    def _draw_header_footer(canvas, doc_obj):
        canvas.saveState()
        w, h = A4
        if doc_obj.page > 1:
            canvas.setStrokeColor(BORDER)
            canvas.setLineWidth(0.5)
            canvas.line(18 * mm, h - 14 * mm, w - 18 * mm, h - 14 * mm)
            canvas.line(18 * mm, 14 * mm, w - 18 * mm, 14 * mm)

            canvas.setFont("Helvetica-Bold", 8)
            canvas.setFillColor(NAVY)
            canvas.drawString(18 * mm, h - 11 * mm, f"{firm.firm_name} | ComplianceRadar Report")
            canvas.setFont("Helvetica", 8)
            canvas.setFillColor(SLATE)
            canvas.drawRightString(w - 18 * mm, h - 11 * mm, f"{client.entity.client_name} (FY {summary.financial_year})")

            canvas.drawString(18 * mm, 9 * mm, f"Prepared by: {firm.firm_name} ({firm.membership_no})")
            canvas.drawRightString(w - 18 * mm, 9 * mm, f"Page {doc_obj.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=f"Compliance Report - {client.entity.client_name}",
        author=firm.firm_name,
    )

    story: List = []

    # ---------------------------------------------------------------- Cover Page
    if firm.logo_path and Path(firm.logo_path).exists():
        try:
            logo = Image(firm.logo_path, width=42 * mm, height=22 * mm, kind="proportional")
            logo.hAlign = "LEFT"
            story.append(logo)
            story.append(Spacer(1, 8 * mm))
        except Exception:
            pass

    story.append(Spacer(1, 14 * mm))
    story.append(Paragraph("STATUTORY COMPLIANCE APPLICABILITY &amp; REGISTRATION GAP REPORT", cover_title))
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph(f"Prepared for: <b>{client.entity.client_name}</b>", cover_sub))
    story.append(Spacer(1, 10 * mm))

    cover_meta = [
        ["Client Name", client.entity.client_name],
        ["PAN", client.entity.pan or "Not Provided"],
        ["Constitution", client.entity.constitution],
        ["Financial Year Assessed", summary.financial_year],
        ["State(s) of Operation", ", ".join(client.entity.states_of_operation)],
        ["Report Date", date.today().strftime("%d-%b-%Y")],
    ]
    t_cover = Table(cover_meta, colWidths=[58 * mm, 110 * mm])
    t_cover.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
                ("TEXTCOLOR", (0, 0), (0, -1), NAVY),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("PADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(t_cover)
    story.append(Spacer(1, 24 * mm))

    prep_box = [
        [Paragraph("<b>Prepared By (Chartered Accountants)</b>", body)],
        [Paragraph(f"<b>{firm.firm_name}</b>", body)],
        [Paragraph(firm.membership_no or "", body)],
        [Paragraph(firm.contact_info or "", body)],
    ]
    t_prep = Table(prep_box, colWidths=[168 * mm])
    t_prep.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
                ("BOX", (0, 0), (-1, -1), 1, NAVY),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(t_prep)
    story.append(PageBreak())

    # -------------------------------------------------------- Executive Summary
    story.append(Paragraph("1. Executive Summary", h1))
    summary_rows = [
        ["Metric", "Count", "Interpretation"],
        ["Mandatory Compliances", str(summary.counts.get("Mandatory", 0)), "Immediate / ongoing statutory obligations"],
        ["Review / Borderline", str(summary.counts.get("Review", 0)), "Within 10% of threshold or missing input; CA review needed"],
        ["Voluntary / Optional", str(summary.counts.get("Voluntary", 0)), "Beneficial schemes / relaxations available"],
        ["Not Applicable", str(summary.counts.get("Not Applicable", 0)), "Thresholds not triggered based on current inputs"],
        ["Registration Gaps", str(len(summary.registration_gaps)), ", ".join(summary.registration_gaps) or "None"],
    ]
    t_sum = Table(summary_rows, colWidths=[50 * mm, 24 * mm, 94 * mm])
    t_sum.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (1, 0), (1, -1), "CENTER"),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(t_sum)
    story.append(Spacer(1, 5 * mm))

    chart_buf = create_summary_chart(summary.counts)
    story.append(Image(chart_buf, width=155 * mm, height=60 * mm))
    story.append(Spacer(1, 4 * mm))

    story.append(Paragraph("Top Mandatory Actions", h2))
    mandatory_items = [r for r in summary.results if r.status == "Mandatory"][:8]
    if mandatory_items:
        for idx, r in enumerate(mandatory_items, 1):
            story.append(
                Paragraph(
                    f"<b>{idx}. [{r.act}] {r.title}:</b> {r.action_required}",
                    body,
                )
            )
            story.append(Spacer(1, 1.5 * mm))
    else:
        story.append(Paragraph("No mandatory compliances triggered for the provided inputs.", body))

    story.append(PageBreak())

    # ---------------------------------------------------- Client Profile & Inputs
    story.append(Paragraph("2. Client Profile &amp; Inputs Used", h1))
    f = client.financials
    p = client.people
    pay = client.payments
    inputs_data = [
        ["Turnover (Current FY)", _inr(f.turnover_current_fy), "Total Employees", str(p.total_employees if p.total_employees is not None else "Missing")],
        ["Turnover (Previous FY)", _inr(f.turnover_previous_fy), "Employees <= 15k / <= 21k", f"{p.employees_upto_15000} / {p.employees_15001_to_21000}"],
        ["GST Aggregate Turnover", _inr(f.aggregate_turnover_gst), "Contract Labour", str(p.contract_labour_count)],
        ["Paid-up Capital", _inr(f.paid_up_capital), "Salary (Annual)", _inr(pay.salary_annual)],
        ["Net Worth / Net Profit", f"{_inr(f.net_worth)} / {_inr(f.net_profit)}", "Contractor / Prof. Fees", f"{_inr(pay.contractor_annual)} / {_inr(pay.professional_fees_annual)}"],
        ["Investment in P&M", _inr(f.investment_plant_machinery), "Rent / Commission", f"{_inr(pay.rent_annual)} / {_inr(pay.commission_annual)}"],
        ["MSME Overdue (>45d)", _inr(f.msme_overdue_amount), "Inter-state / RCM / Imp-Exp", f"{pay.interstate_supplies} / {pay.rcm_supplies} / {pay.imports_exports}"],
    ]
    t_inp = Table(inputs_data, colWidths=[42 * mm, 42 * mm, 44 * mm, 40 * mm])
    t_inp.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
                ("BACKGROUND", (2, 0), (2, -1), LIGHT_BG),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.2),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("PADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(t_inp)
    story.append(Spacer(1, 6 * mm))

    # ---------------------------------------------- Act-wise Applicability Tables
    story.append(Paragraph("3. Act-wise Compliance Applicability", h1))
    by_act: Dict[str, List[EvaluationResult]] = defaultdict(list)
    for r in summary.results:
        by_act[r.act].append(r)

    for act, items in by_act.items():
        story.append(Paragraph(act, h2))
        rows = [["Provision", "Compliance", "Status", "Action / Due Dates"]]
        style_cmds = [
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("PADDING", (0, 0), (-1, -1), 4),
        ]
        for idx, r in enumerate(items, 1):
            prov_txt = r.provision
            if r.provision_old and r.provision_new:
                prov_txt = f"{r.provision_old}<br/><i>New: {r.provision_new}</i>"
            status_lbl = "Review / Borderline" if r.status == "Review" else r.status
            act_txt = r.action_required
            if r.borderline_reason:
                act_txt = f"<b>Note:</b> {r.borderline_reason}<br/>{act_txt}"
            if r.due_dates:
                act_txt += f"<br/><b>Due:</b> {r.due_dates}"

            rows.append(
                [
                    Paragraph(prov_txt, small),
                    Paragraph(f"<b>{r.title}</b>", small),
                    Paragraph(f"<b>{status_lbl}</b>", small),
                    Paragraph(act_txt, small),
                ]
            )
            style_cmds.append(("BACKGROUND", (2, idx), (2, idx), STATUS_BG.get(r.status, LIGHT_BG)))
            style_cmds.append(("TEXTCOLOR", (2, idx), (2, idx), STATUS_FG.get(r.status, SLATE)))

        t_act = Table(rows, colWidths=[34 * mm, 44 * mm, 24 * mm, 66 * mm], repeatRows=1)
        t_act.setStyle(TableStyle(style_cmds))
        story.append(t_act)
        story.append(Spacer(1, 3 * mm))

    story.append(PageBreak())

    # ----------------------------------------- Registration Gaps & Checklists
    story.append(Paragraph("4. Registration Gaps &amp; Document Checklists", h1))
    if not summary.registration_gaps:
        story.append(Paragraph("No registration gaps identified based on existing registrations selected.", body))
    else:
        checklists = get_gap_checklists(summary.registration_gaps)
        for cl in checklists:
            story.append(Paragraph(f"{cl.registration_name} ({cl.registration_ref})", h2))
            story.append(
                Paragraph(
                    f"<b>Portal:</b> {cl.portal_name} | <b>Form:</b> {cl.form_number} | "
                    f"<b>Timeline:</b> {cl.timeline} | <b>Govt Fee:</b> {cl.govt_fee_note}",
                    small,
                )
            )
            collected = set(doc_progress.get(cl.registration_ref, []))
            doc_rows = [["Status", "Required Document"]]
            for d in cl.get_documents(client.entity.constitution):
                mark = "[X] Collected" if d in collected else "[  ] Pending"
                doc_rows.append([mark, Paragraph(d, small)])
            t_doc = Table(doc_rows, colWidths=[26 * mm, 142 * mm], repeatRows=1)
            t_doc.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), LIGHT_BG),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
                        ("PADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            story.append(t_doc)
            story.append(Spacer(1, 3 * mm))

    # ---------------------------------------------------- Compliance Calendar
    story.append(Paragraph("5. Recurring Compliance Calendar", h1))
    if summary.calendar_items:
        cal_rows = [["Frequency", "Act", "Compliance", "Due Date / Timeline"]]
        for item in summary.calendar_items:
            cal_rows.append(
                [
                    item["frequency"],
                    Paragraph(item["act"], small),
                    Paragraph(item["title"], small),
                    Paragraph(item["due_dates"], small),
                ]
            )
        t_cal = Table(cal_rows, colWidths=[24 * mm, 36 * mm, 52 * mm, 56 * mm], repeatRows=1)
        t_cal.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(t_cal)
    else:
        story.append(Paragraph("No recurring filings triggered.", body))

    story.append(PageBreak())

    # -------------------------------------------- Assumptions & Disclaimer
    story.append(Paragraph("6. Assumptions, Limitations &amp; Disclaimer", h1))
    disclaimers = [
        "1. Based on information provided by the client and law as at the report date; thresholds are subject to amendment by Finance Acts, MCA/CBIC/DGFT/Labour notifications, and State rules.",
        "2. Professional judgement of a Practising Chartered Accountant / Legal Advisor is required before acting on any applicability status, especially items marked 'Review / Borderline'.",
        "3. Income-tax Act, 2025 applies from 01-04-2026 (FY 2026-27 onwards) while the Income-tax Act, 1961 continues for earlier assessment years. Both section references are shown where applicable.",
        "4. Labour law thresholds (Professional Tax, Shops & Establishment, ESIC, Contract Labour) vary by State and are subject to Labour Code implementation notifications.",
        "5. Seeded statutory thresholds carry a 'verify_before_use' flag and should be periodically reviewed in the ComplianceRadar Rules Manager.",
    ]
    for d in disclaimers:
        story.append(Paragraph(d, body))
        story.append(Spacer(1, 3 * mm))

    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    return output_path


def export_excel_report(
    output_path: Path,
    client: ClientAssessmentInput,
    summary: AssessmentSummary,
) -> Path:
    """Export assessment results and compliance calendar to an Excel (.xlsx) workbook."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Applicability"
    ws.append(["Act", "Provision", "Title", "Status", "Reg. Gap", "Frequency", "Due Dates", "Action Required", "Borderline Note"])
    for r in summary.results:
        ws.append(
            [
                r.act,
                r.provision,
                r.title,
                r.status,
                r.registration_ref if r.registration_gap else "",
                r.frequency,
                r.due_dates,
                r.action_required,
                r.borderline_reason or "",
            ]
        )

    ws_cal = wb.create_sheet("Compliance Calendar")
    ws_cal.append(["Frequency", "Act", "Title", "Provision", "Status", "Due Dates"])
    for item in summary.calendar_items:
        ws_cal.append(
            [item["frequency"], item["act"], item["title"], item["provision"], item["status"], item["due_dates"]]
        )

    wb.save(output_path)
    return Path(output_path)


def export_json_report(
    output_path: Path,
    client: ClientAssessmentInput,
    summary: AssessmentSummary,
) -> Path:
    """Export complete client input and assessment summary to JSON."""
    payload = {
        "client": client.model_dump(mode="json"),
        "summary": summary.model_dump(mode="json"),
    }
    Path(output_path).write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return Path(output_path)
