"""
reports.py
Exports polished Excel Risk Register & Pre-Filing Checklist workbooks,
standalone DRC-01C (Rule 88D) Reconciliation Packs, CSV extracts,
and Markdown executive review summaries.
"""

from io import BytesIO
from datetime import datetime
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils.dataframe import dataframe_to_rows


def _style_sheet_from_df(ws, df: pd.DataFrame, highlight_col: str = None):
    header_fill = PatternFill("solid", fgColor="1B365D")
    header_font = Font(bold=True, color="FFFFFF", size=10)
    high_fill = PatternFill("solid", fgColor="FADBD8")
    med_fill = PatternFill("solid", fgColor="FCF3CF")
    low_fill = PatternFill("solid", fgColor="D5F5E3")
    thin_border = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )

    if df is None or df.empty:
        ws.append(["No records available."])
        return

    for r_idx, row in enumerate(dataframe_to_rows(df, index=False, header=True), 1):
        ws.append(row)
        for c_idx in range(1, len(row) + 1):
            cell = ws.cell(row=r_idx, column=c_idx)
            cell.border = thin_border
            if r_idx == 1:
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center", vertical="center")
            elif highlight_col and df.columns[c_idx - 1] == highlight_col:
                val = str(cell.value)
                if val in ("High", "True") or "ALERT" in val:
                    cell.fill = high_fill
                elif val == "Medium" or "Monitor" in val:
                    cell.fill = med_fill
                elif val in ("Low", "False") or "Matched" in val:
                    cell.fill = low_fill

    for col in ws.columns:
        max_len = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 14), 52)
    ws.freeze_panes = "A2"


def generate_excel_report(
    risks_df: pd.DataFrame,
    vendor_df: pd.DataFrame,
    anomalies_df: pd.DataFrame,
    source_file: str = "Uploaded Workbook",
    drc01c_summary_df: pd.DataFrame = None,
    drc01c_recon_df: pd.DataFrame = None,
) -> bytes:
    """Create a multi-sheet styled Excel Risk Register, DRC-01C Pack, and Pre-Filing Checklist."""
    wb = Workbook()
    wb.remove(wb.active)

    header_fill = PatternFill("solid", fgColor="1B365D")
    header_font = Font(bold=True, color="FFFFFF", size=10)
    thin_border = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )

    ws_sum = wb.create_sheet("Pre_Filing_Checklist")
    total_findings = len(risks_df)
    high_cnt = int((risks_df["risk_level"] == "High").sum()) if not risks_df.empty else 0
    med_cnt = int((risks_df["risk_level"] == "Medium").sum()) if not risks_df.empty else 0
    low_cnt = int((risks_df["risk_level"] == "Low").sum()) if not risks_df.empty else 0
    total_amt = float(risks_df["risk_amount"].sum()) if not risks_df.empty else 0.0
    drc_breaches = (
        int(drc01c_summary_df["drc01c_triggered"].sum())
        if drc01c_summary_df is not None and not drc01c_summary_df.empty
        else 0
    )

    summary_rows = [
        ["GST SENTINEL - PRE-FILING COMPLIANCE REVIEW SUMMARY", ""],
        ["Generated On", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
        ["Source File", source_file],
        ["Total Findings Identified", total_findings],
        ["High Priority Findings", high_cnt],
        ["Medium Priority Findings", med_cnt],
        ["Low Priority Findings", low_cnt],
        ["DRC-01C (> Rs. 25,00,000) Breached Periods", drc_breaches],
        ["Total Amount Under Review (INR)", round(total_amt, 2)],
        ["Important Note", "Prototype review report. Verify all observations against source documents and law before return filing."],
        ["", ""],
        ["PRE-FILING CHECKLIST ITEM", "REVIEW STATUS"],
        ["1. DRC-01C excess ITC (> Rs. 25,00,000) periods reconciled & Part B explanation prepared", "Pending Review"],
        ["2. Duplicate purchase invoices investigated and reversed if duplicate", "Pending Review"],
        ["3. Purchase invoices missing in GSTR-2B followed up / deferred", "Pending Review"],
        ["4. GSTR-2B tax differences reconciled with original supplier invoices", "Pending Review"],
        ["5. Sales invoices missing or mismatched in GSTR-1 corrected", "Pending Review"],
        ["6. Monthly GSTR-1 vs GSTR-3B outward tax liability fully reconciled", "Pending Review"],
        ["7. Unusual monthly ITC movements reviewed for Section 17(5) compliance", "Pending Review"],
    ]
    for r_idx, row in enumerate(summary_rows, 1):
        ws_sum.append(row)
        for c_idx in range(1, 3):
            cell = ws_sum.cell(row=r_idx, column=c_idx)
            cell.border = thin_border
            if r_idx in (1, 12):
                cell.fill = header_fill
                cell.font = header_font
    ws_sum.column_dimensions["A"].width = 64
    ws_sum.column_dimensions["B"].width = 45

    _style_sheet_from_df(wb.create_sheet("Risk_Register"), risks_df, highlight_col="risk_level")
    if drc01c_summary_df is not None:
        _style_sheet_from_df(wb.create_sheet("DRC01C_Summary"), drc01c_summary_df, highlight_col="drc01c_status")
    if drc01c_recon_df is not None:
        _style_sheet_from_df(wb.create_sheet("DRC01C_Reconciliation"), drc01c_recon_df)
    _style_sheet_from_df(wb.create_sheet("Vendor_Intelligence"), vendor_df)
    _style_sheet_from_df(wb.create_sheet("Monthly_Anomaly_Trends"), anomalies_df)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


def generate_drc01c_reconciliation_excel(
    drc01c_summary_df: pd.DataFrame,
    drc01c_recon_df: pd.DataFrame,
    source_file: str = "Uploaded Workbook",
    threshold: float = 2500000.0,
) -> bytes:
    """Create a standalone, ready-to-submit FORM GST DRC-01C Part B Reconciliation Pack (.xlsx)."""
    wb = Workbook()
    wb.remove(wb.active)

    header_fill = PatternFill("solid", fgColor="922B21")
    header_font = Font(bold=True, color="FFFFFF", size=10)
    thin_border = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )

    ws_cover = wb.create_sheet("DRC01C_Executive_Brief")
    breached = drc01c_summary_df[drc01c_summary_df["drc01c_triggered"]] if not drc01c_summary_df.empty else pd.DataFrame()
    breached_periods = ", ".join(breached["period"].astype(str).tolist()) if not breached.empty else "None"
    total_excess = float(breached["excess_itc"].sum()) if not breached.empty else 0.0

    cover_rows = [
        ["FORM GST DRC-01C (RULE 88D) — READY RECONCILIATION PACK", ""],
        ["Generated On", datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
        ["Source File", source_file],
        ["Configured DRC-01C Excess ITC Threshold (INR)", round(float(threshold), 2)],
        ["Periods Breaching Threshold", breached_periods],
        ["Total Excess ITC in Breached Periods (INR)", round(total_excess, 2)],
        ["Statutory Action Window", "Reply in Part B of FORM GST DRC-01C within 7 days of intimation (or resolve prior to GSTR-3B filing)."],
        ["Disclaimer", "Prepared by GST Sentinel prototype. Review against original invoices, GSTR-2B JSON, and CGST Rules before portal submission."],
    ]
    for r_idx, row in enumerate(cover_rows, 1):
        ws_cover.append(row)
        for c_idx in range(1, 3):
            cell = ws_cover.cell(row=r_idx, column=c_idx)
            cell.border = thin_border
            if r_idx == 1:
                cell.fill = header_fill
                cell.font = header_font
    ws_cover.column_dimensions["A"].width = 48
    ws_cover.column_dimensions["B"].width = 65

    _style_sheet_from_df(wb.create_sheet("Monthly_3B_vs_2B_Summary"), drc01c_summary_df, highlight_col="drc01c_status")
    _style_sheet_from_df(wb.create_sheet("Invoice_Level_Reconciliation"), drc01c_recon_df)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


def generate_markdown_summary(risks_df: pd.DataFrame, source_file: str) -> str:
    """Generate a concise Markdown review summary suitable for audit documentation."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    total = len(risks_df)
    high = int((risks_df["risk_level"] == "High").sum()) if not risks_df.empty else 0
    med = int((risks_df["risk_level"] == "Medium").sum()) if not risks_df.empty else 0
    low = int((risks_df["risk_level"] == "Low").sum()) if not risks_df.empty else 0
    amt = float(risks_df["risk_amount"].sum()) if not risks_df.empty else 0.0

    lines = [
        "# GST Sentinel — Pre-Filing Compliance Review Summary",
        f"- **Generated:** {now_str}",
        f"- **Source File:** `{source_file}`",
        f"- **Total Findings:** {total} (High: {high} | Medium: {med} | Low: {low})",
        f"- **Total Amount Under Review:** INR {amt:,.2f}",
        "",
        "## Priority Findings",
    ]
    if risks_df.empty:
        lines.append("No compliance exceptions detected.")
    else:
        for _, r in risks_df.iterrows():
            lines.append(
                f"- **[{r['risk_level']} | Score {r['review_score']}] {r['risk_type']}** "
                f"(`{r['invoice_no']}`, Period `{r['period']}`, INR {float(r['risk_amount']):,.2f}): {r['explanation']}"
            )
    lines.append("")
    lines.append(
        "> *Disclaimer: Generated by GST Sentinel capstone prototype. Priority scores are internal review indicators, "
        "not statutory ratings. Professional review is required before any GST return adjustment.*"
    )
    return "\n".join(lines)
