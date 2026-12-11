import os
import sys
import traceback
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

try:
    import numpy as np
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    import pandas as pd
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        PageBreak,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )
except ImportError as exc:
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror(
        "Missing Required Packages",
        f"Required library not found: {exc}\n\n"
        "Please install required packages in Command Prompt or PowerShell:\n"
        "pip install pandas numpy openpyxl reportlab",
    )
    sys.exit(1)


# ==============================================================================
# 1. CONSTANTS & THEME
# ==============================================================================
APP_TITLE = "AR Aging & Cash Collection Forecaster"
HORIZON_MONTHS = [
    "2026-12",
    "2027-01",
    "2027-02",
    "2027-03",
    "2027-04",
    "2027-05",
    "2027-06",
]

AGING_BUCKETS = [
    "Current",
    "Days_1_30",
    "Days_31_60",
    "Days_61_90",
    "Days_91_120",
    "Days_Over_120",
]

PALETTE = {
    "bg_main": "#FFFFFF",
    "bg_card": "#FFF7ED",
    "bg_header": "#EA580C",
    "bg_header_hover": "#C2410C",
    "bg_accent_soft": "#FFEDD5",
    "text_dark": "#1E293B",
    "text_muted": "#475569",
    "text_orange": "#C2410C",
    "white": "#FFFFFF",
}


def empty_opening_ar() -> pd.DataFrame:
    cols = [
        "Entity", "Customer_ID", "Customer_Name", "Currency", "Credit_Terms_Days",
        "Current", "Days_1_30", "Days_31_60", "Days_61_90", "Days_91_120", "Days_Over_120",
        "Dispute_Hold", "Dispute_Reason", "GST_Tax_Pct",
    ]
    return pd.DataFrame(columns=cols)


def empty_future_billings() -> pd.DataFrame:
    cols = ["Entity", "Segment", "Currency", "GST_Tax_Pct"] + HORIZON_MONTHS
    return pd.DataFrame(columns=cols)


def empty_opening_weights() -> pd.DataFrame:
    cols = ["Bucket"] + HORIZON_MONTHS
    return pd.DataFrame(columns=cols)


def empty_future_weights() -> pd.DataFrame:
    return pd.DataFrame(columns=["Lag_Offset", "Weight"])


# ==============================================================================
# 2. DETERMINISTIC FORECASTING ENGINE (PURE FUNCTIONS)
# ==============================================================================
def adjust_weights_for_scenario(weights_arr: np.ndarray, scenario: str) -> np.ndarray:
    arr = np.clip(np.array(weights_arr, dtype=float), 0.0, 1.0).copy()
    if arr.size == 0:
        return arr

    if scenario == "Optimistic":
        for r in range(arr.shape[0]):
            row = arr[r].copy()
            for idx in range(1, len(row)):
                shift = row[idx] * 0.15
                row[idx] -= shift
                row[idx - 1] += shift
            row_sum = row.sum()
            if row_sum > 1.0:
                row = row / row_sum
            arr[r] = row
    elif scenario == "Conservative":
        for r in range(arr.shape[0]):
            row = arr[r].copy()
            shifted = np.zeros_like(row)
            for idx in range(len(row)):
                slip = row[idx] * 0.18
                stay = row[idx] - slip
                shifted[idx] += stay
                if idx + 1 < len(row):
                    shifted[idx + 1] += slip
                else:
                    shifted[idx] += slip
            row_sum = shifted.sum()
            if row_sum > 1.0:
                shifted = shifted / row_sum
            arr[r] = shifted
    return arr


def validate_opening_df(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    warnings = []
    out = df.copy()
    required = ["Entity", "Customer_Name"] + AGING_BUCKETS
    missing = [c for c in required if c not in out.columns]
    if missing:
        raise ValueError(f"Missing required columns in Opening AR: {', '.join(missing)}")

    if "Customer_ID" not in out.columns:
        out["Customer_ID"] = [f"CUST-{i+1:03d}" for i in range(len(out))]
    if "Currency" not in out.columns:
        out["Currency"] = "INR"
    if "Credit_Terms_Days" not in out.columns:
        out["Credit_Terms_Days"] = 30

    if "Dispute_Hold" not in out.columns:
        out["Dispute_Hold"] = "No"
        warnings.append("Column 'Dispute_Hold' not found; defaulted all rows to 'No'.")
    else:
        out["Dispute_Hold"] = out["Dispute_Hold"].fillna("No").astype(str).str.strip().str.title()

    if "Dispute_Reason" not in out.columns:
        out["Dispute_Reason"] = ""
    else:
        out["Dispute_Reason"] = out["Dispute_Reason"].fillna("")

    if "GST_Tax_Pct" not in out.columns:
        out["GST_Tax_Pct"] = 0.0
        warnings.append("Column 'GST_Tax_Pct' not found; defaulted to 0%.")
    else:
        out["GST_Tax_Pct"] = pd.to_numeric(out["GST_Tax_Pct"], errors="coerce").fillna(0.0)

    for b in AGING_BUCKETS:
        out[b] = pd.to_numeric(out[b], errors="coerce").fillna(0.0)

    if not out.empty:
        neg_rows = (out[AGING_BUCKETS] < 0).any(axis=1).sum()
        if neg_rows > 0:
            warnings.append(f"{neg_rows} Opening AR row(s) contain negative balances (credit notes).")

    out["Total_AR"] = out[AGING_BUCKETS].sum(axis=1)
    return out, warnings


def validate_billings_df(df: pd.DataFrame, months: list[str]) -> tuple[pd.DataFrame, list[str]]:
    warnings = []
    out = df.copy()
    if "Entity" not in out.columns:
        raise ValueError("Missing required column 'Entity' in Future Billings.")
    if "Segment" not in out.columns:
        out["Segment"] = "General"
    if "Currency" not in out.columns:
        out["Currency"] = "INR"
    if "GST_Tax_Pct" not in out.columns:
        out["GST_Tax_Pct"] = 0.0
    else:
        out["GST_Tax_Pct"] = pd.to_numeric(out["GST_Tax_Pct"], errors="coerce").fillna(0.0)

    missing_m = [m for m in months if m not in out.columns]
    if missing_m:
        raise ValueError(f"Future Billings missing forecast month columns: {', '.join(missing_m)}")

    for m in months:
        out[m] = pd.to_numeric(out[m], errors="coerce").fillna(0.0)

    return out, warnings


def compute_opening_runoff(
    opening_df: pd.DataFrame,
    weights_df: pd.DataFrame,
    months: list[str],
    scenario: str = "Base",
    include_disputes: bool = False,
) -> tuple[dict[str, float], pd.DataFrame]:
    if weights_df.empty:
        raw_mat = np.zeros((len(AGING_BUCKETS), len(months)), dtype=float)
    else:
        w_ordered = weights_df.set_index("Bucket").reindex(AGING_BUCKETS).fillna(0.0)
        raw_mat = w_ordered[months].to_numpy(dtype=float)

    adj_mat = adjust_weights_for_scenario(raw_mat, scenario)

    bucket_summary = pd.DataFrame(index=AGING_BUCKETS)
    bucket_summary["Active_Balance"] = 0.0
    bucket_summary["Disputed_Balance"] = 0.0
    bucket_summary["Weight_Sum_Pct"] = np.clip(raw_mat.sum(axis=1), 0.0, 1.0) * 100.0
    bucket_summary["Uncollected_Tail_Pct"] = np.maximum(0.0, 100.0 - bucket_summary["Weight_Sum_Pct"])

    period_cash = {m: 0.0 for m in months}
    if opening_df.empty:
        return period_cash, bucket_summary.reset_index().rename(columns={"index": "Bucket"})

    for idx, b in enumerate(AGING_BUCKETS):
        disputed_mask = opening_df["Dispute_Hold"] == "Yes"
        disp_val = float(opening_df.loc[disputed_mask, b].sum())
        act_val = float(opening_df.loc[~disputed_mask, b].sum())

        bucket_summary.loc[b, "Disputed_Balance"] = disp_val
        bucket_summary.loc[b, "Active_Balance"] = act_val

        eligible_balance = act_val + (disp_val if include_disputes else 0.0)
        for m_idx, m in enumerate(months):
            period_cash[m] += eligible_balance * float(adj_mat[idx, m_idx])

    bucket_summary = bucket_summary.reset_index().rename(columns={"index": "Bucket"})
    return period_cash, bucket_summary


def compute_future_collections(
    billings_df: pd.DataFrame,
    future_weights_df: pd.DataFrame,
    months: list[str],
    scenario: str = "Base",
    billings_include_gst: bool = True,
) -> tuple[dict[str, float], dict[str, float]]:
    period_gross_billings = {m: 0.0 for m in months}
    period_cash_from_future = {m: 0.0 for m in months}

    if billings_df.empty:
        return period_cash_from_future, period_gross_billings

    if future_weights_df.empty:
        lag_weights = np.zeros(len(months), dtype=float)
    else:
        lag_weights = pd.to_numeric(future_weights_df["Weight"], errors="coerce").fillna(0.0).to_numpy(dtype=float)
        lag_weights = adjust_weights_for_scenario(lag_weights.reshape(1, -1), scenario)[0]

    for _, row in billings_df.iterrows():
        tax_pct = float(row.get("GST_Tax_Pct", 0.0))
        gross_factor = 1.0 if billings_include_gst else (1.0 + tax_pct / 100.0)

        for b_idx, b_month in enumerate(months):
            net_amt = float(row[b_month])
            gross_amt = net_amt * gross_factor
            period_gross_billings[b_month] += gross_amt

            for lag_idx, w_val in enumerate(lag_weights):
                c_idx = b_idx + lag_idx
                if c_idx < len(months):
                    c_month = months[c_idx]
                    period_cash_from_future[c_month] += gross_amt * float(w_val)

    return period_cash_from_future, period_gross_billings


def compute_dso_metrics(
    opening_df: pd.DataFrame,
    weights_df: pd.DataFrame,
    future_weights_df: pd.DataFrame,
    billings_df: pd.DataFrame,
    months: list[str],
    scenario: str = "Base",
    billings_include_gst: bool = True,
    include_disputes: bool = False,
    target_dso: float = 45.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    open_cash, bucket_summary = compute_opening_runoff(
        opening_df, weights_df, months, scenario=scenario, include_disputes=include_disputes
    )
    future_cash, gross_billings = compute_future_collections(
        billings_df, future_weights_df, months, scenario=scenario, billings_include_gst=billings_include_gst
    )

    total_opening_ar = float(opening_df["Total_AR"].sum()) if not opening_df.empty else 0.0
    disputed_ar = float(opening_df.loc[opening_df["Dispute_Hold"] == "Yes", "Total_AR"].sum()) if not opening_df.empty else 0.0

    records = []
    running_open_ar = total_opening_ar
    running_disputed_ar = disputed_ar if not include_disputes else 0.0
    billings_history = []

    for m in months:
        c_open = open_cash[m]
        c_future = future_cash[m]
        total_cash = c_open + c_future
        new_bill = gross_billings[m]

        if include_disputes and running_disputed_ar > 0:
            running_disputed_ar = max(0.0, running_disputed_ar - c_open * 0.25)

        ending_ar = max(0.0, running_open_ar + new_bill - total_cash)
        active_ending_ar = max(0.0, ending_ar - running_disputed_ar)

        billings_history.append(new_bill)
        trailing_3m_billings = sum(billings_history[-3:])
        days_window = min(len(billings_history), 3) * 30.0
        implied_dso = (ending_ar / trailing_3m_billings * days_window) if trailing_3m_billings > 0 else 0.0

        records.append(
            {
                "Month": m,
                "Opening_AR": running_open_ar,
                "New_Gross_Billings": new_bill,
                "Cash_From_Opening_AR": c_open,
                "Cash_From_Future_Billings": c_future,
                "Total_Cash_Inflow": total_cash,
                "Ending_AR": ending_ar,
                "Active_Ending_AR": active_ending_ar,
                "Disputed_AR_Est": running_disputed_ar,
                "Implied_DSO": implied_dso,
                "Target_DSO": target_dso,
                "DSO_Variance_Days": implied_dso - target_dso,
            }
        )

        running_open_ar = max(0.0, running_open_ar - c_open)

    return pd.DataFrame(records), bucket_summary


def build_exceptions_table(opening_df: pd.DataFrame) -> pd.DataFrame:
    cols = [
        "Entity", "Customer_ID", "Customer_Name", "Total_AR",
        "Overdue_90_Plus", "Share_Of_Total_AR_Pct", "Dispute_Hold",
        "Dispute_Reason", "Exception_Flag",
    ]
    if opening_df.empty:
        return pd.DataFrame(columns=cols)

    total_ar = float(opening_df["Total_AR"].sum())
    df = opening_df.copy()
    df["Overdue_90_Plus"] = df["Days_91_120"] + df["Days_Over_120"]
    df["Share_Of_Total_AR_Pct"] = np.where(total_ar > 0, df["Total_AR"] / total_ar * 100.0, 0.0)

    flags = []
    for _, r in df.iterrows():
        reasons = []
        if r["Dispute_Hold"] == "Yes":
            reasons.append("Dispute/Hold")
        if r["Overdue_90_Plus"] > 0:
            reasons.append(">90 Days Overdue")
        if r["Share_Of_Total_AR_Pct"] >= 15.0:
            reasons.append("Concentration >=15%")
        flags.append(", ".join(reasons) if reasons else "Normal")

    df["Exception_Flag"] = flags
    flagged = df[df["Exception_Flag"] != "Normal"].copy()
    if flagged.empty:
        flagged = df.head(5).copy()
    return flagged[cols].sort_values(by="Total_AR", ascending=False)


# ==============================================================================
# 3. EXCEL & MANAGEMENT PDF DECK EXPORTERS
# ==============================================================================
def export_to_excel(
    filepath: str,
    rollforward_df: pd.DataFrame,
    bucket_summary: pd.DataFrame,
    opening_df: pd.DataFrame,
    billings_df: pd.DataFrame,
    weights_df: pd.DataFrame,
    future_weights_df: pd.DataFrame,
    meta: dict,
) -> None:
    wb = openpyxl.Workbook()
    header_fill = PatternFill(start_color="EA580C", end_color="EA580C", fill_type="solid")
    sub_fill = PatternFill(start_color="FFEDD5", end_color="FFEDD5", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=10)
    bold_font = Font(bold=True, size=10)

    def write_df_sheet(ws, df: pd.DataFrame, start_row: int = 1):
        for c_idx, col_name in enumerate(df.columns, start=1):
            cell = ws.cell(row=start_row, column=c_idx, value=str(col_name))
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center" if c_idx == 1 else "right")

        for r_offset, (_, row) in enumerate(df.iterrows(), start=1):
            r_num = start_row + r_offset
            for c_idx, col_name in enumerate(df.columns, start=1):
                val = row[col_name]
                cell = ws.cell(row=r_num, column=c_idx, value=val)
                if isinstance(val, (int, float, np.floating, np.integer)):
                    cell.number_format = "#,##0.00" if "DSO" in col_name or "Pct" in col_name else "#,##0"
                    cell.alignment = Alignment(horizontal="right")
                else:
                    cell.alignment = Alignment(horizontal="left")

        for col in ws.columns:
            max_len = max(len(str(c.value or "")) for c in col)
            ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 4, 14), 34)

    ws_exec = wb.active
    ws_exec.title = "Executive_Summary"
    ws_exec["A1"] = "AR Aging & Cash Collection Forecast - Executive Summary"
    ws_exec["A1"].font = Font(bold=True, size=13, color="C2410C")

    summary_rows = [
        ("Entity Filter", meta.get("entity", "All Entities")),
        ("Scenario", meta.get("scenario", "Base")),
        ("Billings Include GST", "Yes" if meta.get("include_gst", True) else "No (Grossed Up)"),
        ("Include Disputed AR", "Yes" if meta.get("include_disputes", False) else "No"),
        ("Target DSO (Days)", meta.get("target_dso", 45.0)),
        ("Total Projected Cash Inflow", float(rollforward_df["Total_Cash_Inflow"].sum())),
        ("Cash From Opening AR", float(rollforward_df["Cash_From_Opening_AR"].sum())),
        ("Cash From Future Billings", float(rollforward_df["Cash_From_Future_Billings"].sum())),
        ("Ending AR (Horizon End)", float(rollforward_df["Ending_AR"].iloc[-1]) if not rollforward_df.empty else 0.0),
        ("Ending Implied DSO", float(rollforward_df["Implied_DSO"].iloc[-1]) if not rollforward_df.empty else 0.0),
    ]
    for idx, (k, v) in enumerate(summary_rows, start=3):
        ws_exec.cell(row=idx, column=1, value=k).font = bold_font
        ws_exec.cell(row=idx, column=1).fill = sub_fill
        c_val = ws_exec.cell(row=idx, column=2, value=v)
        if isinstance(v, (int, float)):
            c_val.number_format = "#,##0.0" if "DSO" in k else "#,##0"
    ws_exec.column_dimensions["A"].width = 32
    ws_exec.column_dimensions["B"].width = 24

    ws_rf = wb.create_sheet("Cash_Rollforward")
    write_df_sheet(ws_rf, rollforward_df, start_row=1)

    ws_op = wb.create_sheet("Opening_AR_Schedule")
    write_df_sheet(ws_op, opening_df, start_row=1)

    ws_fb = wb.create_sheet("Future_Billings_Schedule")
    write_df_sheet(ws_fb, billings_df, start_row=1)

    ws_as = wb.create_sheet("Assumptions_Matrix")
    ws_as["A1"] = "Opening AR Bucket Run-Off Weights"
    ws_as["A1"].font = bold_font
    write_df_sheet(ws_as, weights_df, start_row=2)

    next_row = len(weights_df) + 5
    ws_as.cell(row=next_row - 1, column=1, value="Future Billing Cohort Lag Weights").font = bold_font
    write_df_sheet(ws_as, future_weights_df, start_row=next_row)

    bucket_row = next_row + len(future_weights_df) + 3
    ws_as.cell(row=bucket_row - 1, column=1, value="Bucket Validation & Uncollected Tail").font = bold_font
    write_df_sheet(ws_as, bucket_summary, start_row=bucket_row)

    wb.save(filepath)


def export_management_pdf(
    filepath: str,
    rollforward_df: pd.DataFrame,
    bucket_summary: pd.DataFrame,
    opening_df: pd.DataFrame,
    billings_df: pd.DataFrame,
    weights_df: pd.DataFrame,
    future_weights_df: pd.DataFrame,
    exc_df: pd.DataFrame,
    meta: dict,
) -> None:
    doc = SimpleDocTemplate(
        filepath,
        pagesize=landscape(A4),
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )

    styles = getSampleStyleSheet()
    orange_hex = colors.HexColor("#EA580C")
    dark_orange = colors.HexColor("#C2410C")
    soft_orange = colors.HexColor("#FFF7ED")
    tint_orange = colors.HexColor("#FFEDD5")
    slate_dark = colors.HexColor("#1E293B")
    slate_muted = colors.HexColor("#475569")
    border_grey = colors.HexColor("#CBD5E1")

    title_style = ParagraphStyle(
        "DeckTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=19,
        textColor=dark_orange,
        spaceAfter=4,
        alignment=0,
    )
    sub_style = ParagraphStyle(
        "DeckSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        textColor=slate_muted,
        spaceAfter=10,
    )
    h2_style = ParagraphStyle(
        "SectionH2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12.5,
        textColor=dark_orange,
        spaceBefore=8,
        spaceAfter=5,
    )
    body_style = ParagraphStyle(
        "DeckBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=slate_dark,
        spaceAfter=6,
    )
    bullet_style = ParagraphStyle(
        "DeckBullet",
        parent=body_style,
        leftIndent=12,
        bulletIndent=4,
        spaceAfter=4,
    )

    def styled_table(data: list[list], col_widths=None, num_cols_from: int = 1) -> Table:
        tbl = Table(data, colWidths=col_widths, repeatRows=1)
        ts = [
            ("BACKGROUND", (0, 0), (-1, 0), orange_hex),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 8.2),
            ("FONTSIZE", (0, 1), (-1, -1), 8.0),
            ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
            ("TEXTCOLOR", (0, 1), (-1, -1), slate_dark),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, soft_orange]),
            ("GRID", (0, 0), (-1, -1), 0.4, border_grey),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("ALIGN", (0, 0), (num_cols_from - 1, -1), "LEFT"),
            ("ALIGN", (num_cols_from, 0), (-1, -1), "RIGHT"),
        ]
        tbl.setStyle(TableStyle(ts))
        return tbl

    total_open_ar = float(opening_df["Total_AR"].sum()) if not opening_df.empty else 0.0
    disputed_ar = float(opening_df.loc[opening_df["Dispute_Hold"] == "Yes", "Total_AR"].sum()) if not opening_df.empty else 0.0
    active_open_ar = total_open_ar - disputed_ar
    tot_billings = float(rollforward_df["New_Gross_Billings"].sum()) if not rollforward_df.empty else 0.0
    tot_cash = float(rollforward_df["Total_Cash_Inflow"].sum()) if not rollforward_df.empty else 0.0
    open_cash = float(rollforward_df["Cash_From_Opening_AR"].sum()) if not rollforward_df.empty else 0.0
    fut_cash = float(rollforward_df["Cash_From_Future_Billings"].sum()) if not rollforward_df.empty else 0.0
    end_ar = float(rollforward_df["Ending_AR"].iloc[-1]) if not rollforward_df.empty else 0.0
    end_dso = float(rollforward_df["Implied_DSO"].iloc[-1]) if not rollforward_df.empty else 0.0
    target_dso = float(meta.get("target_dso", 45.0))
    open_share = (open_cash / tot_cash * 100.0) if tot_cash > 0 else 0.0
    fut_share = (fut_cash / tot_cash * 100.0) if tot_cash > 0 else 0.0

    peak_bill_row = rollforward_df.loc[rollforward_df["New_Gross_Billings"].idxmax()] if not rollforward_df.empty else None
    peak_cash_row = rollforward_df.loc[rollforward_df["Total_Cash_Inflow"].idxmax()] if not rollforward_df.empty else None

    story = []

    story.append(Paragraph("AR Aging & Cash Collection Forecast — Management Deck", title_style))
    story.append(
        Paragraph(
            f"Entity Scope: <b>{meta.get('entity', 'All Entities')}</b>  |  "
            f"Scenario: <b>{meta.get('scenario', 'Base')}</b>  |  "
            f"Horizon: <b>Dec 2026 – Jun 2027 (7 Months)</b>  |  "
            f"Generated: {datetime.now().strftime('%d %b %Y %H:%M')}",
            sub_style,
        )
    )

    kpi_data = [
        [
            "Opening AR (Cut-Off)",
            "7M Gross Billings",
            "Total Cash Inflow (7M)",
            "Ending AR (Jun 2027)",
            f"Ending DSO (Target {target_dso:.0f}d)",
        ],
        [
            f"{total_open_ar:,.0f}\n(Active: {active_open_ar:,.0f} | Disp: {disputed_ar:,.0f})",
            f"{tot_billings:,.0f}\n(GST Inc: {'Yes' if meta.get('include_gst', True) else 'Grossed Up'})",
            f"{tot_cash:,.0f}\n(Open: {open_share:.1f}% | New: {fut_share:.1f}%)",
            f"{end_ar:,.0f}\n(Disp Hold: {disputed_ar if not meta.get('include_disputes', False) else 0:,.0f})",
            f"{end_dso:.1f} Days\n(Var: {end_dso - target_dso:+.1f} Days)",
        ],
    ]
    kpi_tbl = Table(kpi_data, colWidths=[53 * mm] * 5)
    kpi_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), dark_orange),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8.5),
                ("BACKGROUND", (0, 1), (-1, 1), tint_orange),
                ("TEXTCOLOR", (0, 1), (-1, 1), slate_dark),
                ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 1), (-1, 1), 8.5),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 0), (-1, -1), 0.6, orange_hex),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(kpi_tbl)
    story.append(Spacer(1, 8))

    story.append(Paragraph("1. Executive Highlights & Cash Realization Takeaways", h2_style))
    insights = [
        f"<b>Strong Cash Conversion Engine:</b> Across the 7-month horizon (Dec 2026 – Jun 2027), the portfolio is projected to generate <b>{tot_cash:,.0f}</b> in total cash inflows—comprising <b>{open_cash:,.0f}</b> ({open_share:.1f}%) from opening receivables and <b>{fut_cash:,.0f}</b> ({fut_share:.1f}%) from new billings.",
        f"<b>Dispute Ring-Fencing:</b> Out of <b>{total_open_ar:,.0f}</b> in opening AR, <b>{disputed_ar:,.0f}</b> ({(disputed_ar/total_open_ar*100 if total_open_ar else 0):.1f}%) is flagged under <i>Dispute / Hold</i> and excluded from automatic cash inflows unless resolved.",
    ]
    if peak_bill_row is not None and peak_cash_row is not None:
        insights.append(
            f"<b>Seasonal Billing & Collection Cadence:</b> Gross billings peak in <b>{peak_bill_row['Month']}</b> at <b>{peak_bill_row['New_Gross_Billings']:,.0f}</b> (FY/Q4 close), driving peak monthly cash collections in <b>{peak_cash_row['Month']}</b> (<b>{peak_cash_row['Total_Cash_Inflow']:,.0f}</b>)."
        )
    insights.append(
        f"<b>DSO Trajectory:</b> Ending Implied DSO settles at <b>{end_dso:.1f} days</b> against the <b>{target_dso:.0f}-day</b> benchmark ({'favorable' if end_dso <= target_dso else 'elevated'} by {abs(end_dso - target_dso):.1f} days), driven primarily by active AR run-off and residual disputed balances."
    )
    for item in insights:
        story.append(Paragraph(f"• {item}", bullet_style))

    story.append(Paragraph("2. Present AR Position & Aging Bucket Profile", h2_style))
    if not opening_df.empty:
        ent_grp = (
            opening_df.groupby(["Entity", "Currency"], as_index=False)
            .agg(
                Customers=("Customer_Name", "count"),
                Total_AR=("Total_AR", "sum"),
                Current=("Current", "sum"),
                Days_1_60=("Days_1_30", lambda s: float(s.sum()) + float(opening_df.loc[s.index, "Days_31_60"].sum())),
                Over_60_Days=("Days_61_90", lambda s: float(s.sum()) + float(opening_df.loc[s.index, "Days_91_120"].sum()) + float(opening_df.loc[s.index, "Days_Over_120"].sum())),
                Disputed_AR=("Total_AR", lambda s: float(opening_df.loc[s.index][opening_df.loc[s.index, "Dispute_Hold"] == "Yes"]["Total_AR"].sum())),
            )
        )
        ent_rows = [["Entity", "Curr", "Customers", "Total Opening AR", "Current", "1–60 Days", ">60 Days", "Disputed Hold"]]
        for _, r in ent_grp.iterrows():
            ent_rows.append(
                [
                    str(r["Entity"]),
                    str(r["Currency"]),
                    f"{int(r['Customers'])}",
                    f"{r['Total_AR']:,.0f}",
                    f"{r['Current']:,.0f}",
                    f"{r['Days_1_60']:,.0f}",
                    f"{r['Over_60_Days']:,.0f}",
                    f"{r['Disputed_AR']:,.0f}",
                ]
            )
        story.append(styled_table(ent_rows, col_widths=[45 * mm, 18 * mm, 24 * mm, 38 * mm, 35 * mm, 35 * mm, 35 * mm, 35 * mm], num_cols_from=2))

    story.append(PageBreak())

    story.append(Paragraph("3. Future Billings Plan & Realization Assumptions", h2_style))
    story.append(
        Paragraph(
            "Future cash collections apply a two-tier deterministic model: (a) existing AR buckets decay according to historical bucket realization curves, while (b) new monthly billings follow a cohort lag curve (15% in M+0, 55% in M+1, 20% in M+2, 10% across M+3 to M+5 under Base Case).",
            body_style,
        )
    )

    if not billings_df.empty:
        fb_grp = billings_df.groupby(["Entity", "Currency"], as_index=False)[HORIZON_MONTHS].sum()
        fb_grp["Total_7M"] = fb_grp[HORIZON_MONTHS].sum(axis=1)
        fb_rows = [["Entity", "Curr"] + HORIZON_MONTHS + ["Total 7M"]]
        for _, r in fb_grp.iterrows():
            fb_rows.append(
                [str(r["Entity"]), str(r["Currency"])]
                + [f"{r[m]:,.0f}" for m in HORIZON_MONTHS]
                + [f"{r['Total_7M']:,.0f}"]
            )
        story.append(styled_table(fb_rows, col_widths=[42 * mm, 16 * mm] + [25.5 * mm] * 7 + [29 * mm], num_cols_from=2))
        story.append(Spacer(1, 6))

    if not bucket_summary.empty:
        b_rows = [["Aging Bucket", "Active Balance", "Disputed Balance", "7M Collection Weight (%)", "Uncollected Tail / Risk (%)"]]
        for _, r in bucket_summary.iterrows():
            b_rows.append(
                [
                    str(r["Bucket"]),
                    f"{r['Active_Balance']:,.0f}",
                    f"{r['Disputed_Balance']:,.0f}",
                    f"{r['Weight_Sum_Pct']:.1f}%",
                    f"{r['Uncollected_Tail_Pct']:.1f}%",
                ]
            )
        story.append(styled_table(b_rows, col_widths=[48 * mm, 52 * mm, 52 * mm, 56 * mm, 57 * mm], num_cols_from=1))

    story.append(Paragraph("4. Monthly Cash Realization & AR Roll-Forward (Dec 2026 – Jun 2027)", h2_style))
    rf_rows = [
        [
            "Month",
            "Opening AR",
            "New Billings",
            "Open AR Cash",
            "New Bill Cash",
            "Total Cash In",
            "Ending AR",
            "Active End AR",
            "Implied DSO",
        ]
    ]
    for _, r in rollforward_df.iterrows():
        rf_rows.append(
            [
                str(r["Month"]),
                f"{r['Opening_AR']:,.0f}",
                f"{r['New_Gross_Billings']:,.0f}",
                f"{r['Cash_From_Opening_AR']:,.0f}",
                f"{r['Cash_From_Future_Billings']:,.0f}",
                f"{r['Total_Cash_Inflow']:,.0f}",
                f"{r['Ending_AR']:,.0f}",
                f"{r['Active_Ending_AR']:,.0f}",
                f"{r['Implied_DSO']:.1f}d",
            ]
        )
    story.append(styled_table(rf_rows, col_widths=[24 * mm] + [30.1 * mm] * 8, num_cols_from=1))

    if not exc_df.empty:
        story.append(Paragraph("5. Key Account Exceptions & Collection Watchlist", h2_style))
        ex_rows = [["Entity", "Customer", "Total AR", ">90d Overdue", "Share %", "Dispute", "Flag / Reason"]]
        for _, r in exc_df.head(6).iterrows():
            reason_txt = str(r["Exception_Flag"])
            if str(r.get("Dispute_Reason", "")).strip():
                reason_txt += f" ({r['Dispute_Reason']})"
            ex_rows.append(
                [
                    str(r["Entity"]),
                    str(r["Customer_Name"]),
                    f"{r['Total_AR']:,.0f}",
                    f"{r['Overdue_90_Plus']:,.0f}",
                    f"{r['Share_Of_Total_AR_Pct']:.1f}%",
                    str(r["Dispute_Hold"]),
                    reason_txt[:52],
                ]
            )
        story.append(styled_table(ex_rows, col_widths=[36 * mm, 48 * mm, 30 * mm, 30 * mm, 22 * mm, 20 * mm, 79 * mm], num_cols_from=2))

    doc.build(story)


# ==============================================================================
# 4. TKINTER DESKTOP APPLICATION
# ==============================================================================
class ARForecasterApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1220x780")
        self.root.minsize(1024, 680)
        self.root.configure(bg=PALETTE["bg_main"])

        self.opening_df = empty_opening_ar()
        self.billings_df = empty_future_billings()
        self.weights_df = empty_opening_weights()
        self.future_weights_df = empty_future_weights()
        self.warnings: list[str] = []

        self.entity_var = tk.StringVar(value="All Entities")
        self.scenario_var = tk.StringVar(value="Base")
        self.gst_inc_var = tk.BooleanVar(value=True)
        self.disputes_inc_var = tk.BooleanVar(value=False)
        self.target_dso_var = tk.StringVar(value="45")
        self.status_var = tk.StringVar(value="Ready. Upload Opening AR, Future Billings, and Run-Off Weights in Tab 1.")

        self._configure_styles()
        self._build_ui()
        self.refresh_all()

    def _configure_styles(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure("TFrame", background=PALETTE["bg_main"])
        style.configure("Card.TFrame", background=PALETTE["bg_card"], relief="solid", borderwidth=1)
        style.configure("TLabel", background=PALETTE["bg_main"], foreground=PALETTE["text_dark"], font=("Segoe UI", 10))
        style.configure("CardTitle.TLabel", background=PALETTE["bg_card"], foreground=PALETTE["text_muted"], font=("Segoe UI", 9, "bold"))
        style.configure("KPIVal.TLabel", background=PALETTE["bg_card"], foreground=PALETTE["text_orange"], font=("Segoe UI", 13, "bold"))
        style.configure("TCheckbutton", background=PALETTE["bg_main"], foreground=PALETTE["text_dark"], font=("Segoe UI", 9))

        style.configure(
            "Orange.TButton",
            background=PALETTE["bg_header"],
            foreground=PALETTE["white"],
            font=("Segoe UI", 9, "bold"),
            padding=(10, 6),
        )
        style.map(
            "Orange.TButton",
            background=[("active", PALETTE["bg_header_hover"])],
            foreground=[("active", PALETTE["white"])],
        )

        style.configure(
            "Soft.TButton",
            background=PALETTE["bg_accent_soft"],
            foreground=PALETTE["text_orange"],
            font=("Segoe UI", 9, "bold"),
            padding=(8, 5),
        )

        style.configure("TNotebook", background=PALETTE["bg_main"], borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            background=PALETTE["bg_accent_soft"],
            foreground=PALETTE["text_dark"],
            padding=(14, 7),
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", PALETTE["bg_header"])],
            foreground=[("selected", PALETTE["white"])],
        )

        style.configure(
            "Treeview",
            background=PALETTE["white"],
            foreground=PALETTE["text_dark"],
            fieldbackground=PALETTE["white"],
            rowheight=25,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Treeview.Heading",
            background=PALETTE["bg_accent_soft"],
            foreground=PALETTE["text_orange"],
            font=("Segoe UI", 9, "bold"),
        )

    def _build_ui(self):
        banner = tk.Frame(self.root, bg=PALETTE["bg_header"], padx=16, pady=10)
        banner.pack(fill="x")
        tk.Label(
            banner,
            text=APP_TITLE,
            bg=PALETTE["bg_header"],
            fg=PALETTE["white"],
            font=("Segoe UI", 15, "bold"),
        ).pack(side="left")
        tk.Label(
            banner,
            text="Horizon: Dec 2026 – Jun 2027  |  Deterministic AR Run-Off & DSO Model",
            bg=PALETTE["bg_header"],
            fg="#FFEDD5",
            font=("Segoe UI", 9),
        ).pack(side="right")

        ctrl = ttk.Frame(self.root, padding=(14, 8))
        ctrl.pack(fill="x")

        ttk.Label(ctrl, text="Entity:").pack(side="left", padx=(0, 4))
        self.entity_combo = ttk.Combobox(
            ctrl,
            textvariable=self.entity_var,
            values=["All Entities"],
            width=18,
            state="readonly",
        )
        self.entity_combo.pack(side="left", padx=(0, 12))
        self.entity_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh_all())

        ttk.Label(ctrl, text="Scenario:").pack(side="left", padx=(0, 4))
        self.scenario_combo = ttk.Combobox(
            ctrl,
            textvariable=self.scenario_var,
            values=["Base", "Optimistic", "Conservative"],
            width=14,
            state="readonly",
        )
        self.scenario_combo.pack(side="left", padx=(0, 12))
        self.scenario_combo.bind("<<ComboboxSelected>>", lambda _e: self.refresh_all())

        ttk.Checkbutton(
            ctrl,
            text="Billings Include GST",
            variable=self.gst_inc_var,
            command=self.refresh_all,
        ).pack(side="left", padx=(0, 10))

        ttk.Checkbutton(
            ctrl,
            text="Include Disputed AR",
            variable=self.disputes_inc_var,
            command=self.refresh_all,
        ).pack(side="left", padx=(0, 12))

        ttk.Label(ctrl, text="Target DSO:").pack(side="left", padx=(0, 4))
        dso_entry = ttk.Entry(ctrl, textvariable=self.target_dso_var, width=6)
        dso_entry.pack(side="left", padx=(0, 8))
        dso_entry.bind("<Return>", lambda _e: self.refresh_all())

        ttk.Button(ctrl, text="Recalculate", style="Orange.TButton", command=self.refresh_all).pack(side="left", padx=(0, 6))
        ttk.Button(ctrl, text="Clear All Data", style="Soft.TButton", command=self.clear_all_data).pack(side="left")

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=14, pady=(4, 8))

        self.tab_data = ttk.Frame(self.notebook, padding=10)
        self.tab_weights = ttk.Frame(self.notebook, padding=10)
        self.tab_forecast = ttk.Frame(self.notebook, padding=10)
        self.tab_exceptions = ttk.Frame(self.notebook, padding=10)

        self.notebook.add(self.tab_data, text="1. Data Upload & Validation")
        self.notebook.add(self.tab_weights, text="2. Run-Off Weights & Assumptions")
        self.notebook.add(self.tab_forecast, text="3. Cash Forecast & DSO Schedule")
        self.notebook.add(self.tab_exceptions, text="4. Exceptions & Reports Export")

        self._build_tab_data()
        self._build_tab_weights()
        self._build_tab_forecast()
        self._build_tab_exceptions()

        status_bar = tk.Frame(self.root, bg=PALETTE["bg_accent_soft"], padx=14, pady=5)
        status_bar.pack(fill="x", side="bottom")
        tk.Label(
            status_bar,
            textvariable=self.status_var,
            bg=PALETTE["bg_accent_soft"],
            fg=PALETTE["text_dark"],
            font=("Segoe UI", 9),
        ).pack(side="left")

    def _build_tab_data(self):
        top_btns = ttk.Frame(self.tab_data)
        top_btns.pack(fill="x", pady=(0, 8))

        ttk.Button(top_btns, text="1. Upload Opening AR (CSV/XLSX)", style="Orange.TButton", command=self.upload_opening_ar).pack(side="left", padx=(0, 8))
        ttk.Button(top_btns, text="2. Upload Future Billings (CSV/XLSX)", style="Orange.TButton", command=self.upload_future_billings).pack(side="left", padx=(0, 8))
        ttk.Button(top_btns, text="3. Upload Run-Off Weights (CSV/XLSX)", style="Orange.TButton", command=self.upload_runoff_weights).pack(side="left", padx=(0, 8))

        self.validation_lbl = ttk.Label(self.tab_data, text="", foreground=PALETTE["text_orange"], font=("Segoe UI", 9, "bold"))
        self.validation_lbl.pack(fill="x", pady=(0, 6))

        ttk.Label(self.tab_data, text="Opening AR Preview", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        open_box, self.open_tree = self._create_tree(self.tab_data, height=8)
        open_box.pack(fill="both", expand=True, pady=(2, 8))

        ttk.Label(self.tab_data, text="Future Billings Preview", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        bill_box, self.bill_tree = self._create_tree(self.tab_data, height=6)
        bill_box.pack(fill="both", expand=True, pady=(2, 0))

    def _build_tab_weights(self):
        info = ttk.Label(
            self.tab_weights,
            text="Upload Run-Off Weights in Tab 1, then select any bucket row below to fine-tune monthly collection weights (row sum must be <= 100%).",
            wraplength=1120,
        )
        info.pack(anchor="w", pady=(0, 8))

        w_box, self.weights_tree = self._create_tree(self.tab_weights, height=7)
        w_box.pack(fill="x", pady=(0, 8))
        self.weights_tree.bind("<<TreeviewSelect>>", self._on_weight_row_selected)

        edit_frame = ttk.Frame(self.tab_weights, padding=8)
        edit_frame.pack(fill="x", pady=(0, 8))
        ttk.Label(edit_frame, text="Selected Bucket:", font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 6))
        self.sel_bucket_lbl = ttk.Label(edit_frame, text="None", foreground=PALETTE["text_orange"], font=("Segoe UI", 9, "bold"))
        self.sel_bucket_lbl.pack(side="left", padx=(0, 14))

        self.weight_entries: dict[str, ttk.Entry] = {}
        for m in HORIZON_MONTHS:
            ttk.Label(edit_frame, text=f"{m}:").pack(side="left", padx=(0, 2))
            ent = ttk.Entry(edit_frame, width=6)
            ent.pack(side="left", padx=(0, 6))
            self.weight_entries[m] = ent

        ttk.Button(edit_frame, text="Apply Row Weights", style="Orange.TButton", command=self._apply_weight_row).pack(side="left", padx=(6, 0))

        diag_box, self.bucket_diag_tree = self._create_tree(self.tab_weights, height=7)
        diag_box.pack(fill="both", expand=True, pady=(4, 0))

    def _on_weight_row_selected(self, _event=None):
        sel = self.weights_tree.selection()
        if not sel:
            return
        vals = self.weights_tree.item(sel[0], "values")
        if not vals:
            return
        bucket_name = vals[0]
        self.sel_bucket_lbl.config(text=bucket_name)
        row_df = self.weights_df[self.weights_df["Bucket"] == bucket_name]
        if row_df.empty:
            return
        row = row_df.iloc[0]
        for m in HORIZON_MONTHS:
            self.weight_entries[m].delete(0, tk.END)
            self.weight_entries[m].insert(0, f"{float(row[m]):.2f}")

    def _apply_weight_row(self):
        bucket_name = self.sel_bucket_lbl.cget("text")
        if bucket_name == "None" or self.weights_df.empty:
            messagebox.showinfo("Select Bucket", "Upload weights first and select a bucket row.")
            return
        try:
            new_vals = []
            for m in HORIZON_MONTHS:
                v = float(self.weight_entries[m].get().strip())
                if v < 0:
                    raise ValueError("Weights cannot be negative.")
                new_vals.append(v)
            if sum(new_vals) > 1.0001:
                messagebox.showwarning("Weight Sum > 100%", f"Row sum is {sum(new_vals)*100:.1f}%. Keep total weight <= 1.00 (100%).")
                return
            mask = self.weights_df["Bucket"] == bucket_name
            for m, v in zip(HORIZON_MONTHS, new_vals):
                self.weights_df.loc[mask, m] = v
            self.refresh_all()
        except ValueError as exc:
            messagebox.showerror("Invalid Weight Input", str(exc))

    def _build_tab_forecast(self):
        kpi_row = ttk.Frame(self.tab_forecast)
        kpi_row.pack(fill="x", pady=(0, 10))

        self.kpi_cards: dict[str, ttk.Label] = {}
        kpi_titles = [
            ("total_cash", "Total Cash Inflow (7M)"),
            ("open_cash", "Cash From Opening AR"),
            ("future_cash", "Cash From New Billings"),
            ("ending_ar", "Ending AR (Jun 2027)"),
            ("ending_dso", "Ending Implied DSO"),
        ]
        for key, title in kpi_titles:
            card = ttk.Frame(kpi_row, style="Card.TFrame", padding=10)
            card.pack(side="left", fill="both", expand=True, padx=4)
            ttk.Label(card, text=title, style="CardTitle.TLabel").pack(anchor="w")
            lbl = ttk.Label(card, text="0", style="KPIVal.TLabel")
            lbl.pack(anchor="w", pady=(4, 0))
            self.kpi_cards[key] = lbl

        ttk.Label(self.tab_forecast, text="Monthly Cash Realization & AR Roll-Forward Schedule", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(2, 4))
        fc_box, self.forecast_tree = self._create_tree(self.tab_forecast, height=14)
        fc_box.pack(fill="both", expand=True)

    def _build_tab_exceptions(self):
        top = ttk.Frame(self.tab_exceptions)
        top.pack(fill="x", pady=(0, 8))
        ttk.Label(
            top,
            text="Flagged Accounts: Disputed/Hold items, >90 Days overdue balances, and concentration >=15% of total AR.",
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")

        btn_box = ttk.Frame(top)
        btn_box.pack(side="right")
        ttk.Button(
            btn_box,
            text="Export Management Deck (.pdf)",
            style="Orange.TButton",
            command=self.export_pdf_dialog,
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            btn_box,
            text="Export Audit Workbook (.xlsx)",
            style="Soft.TButton",
            command=self.export_excel_dialog,
        ).pack(side="left")

        exc_box, self.exc_tree = self._create_tree(self.tab_exceptions, height=16)
        exc_box.pack(fill="both", expand=True)

    def _read_table(self, path: str) -> pd.DataFrame:
        ext = os.path.splitext(path)[1].lower()
        if ext in (".xlsx", ".xls"):
            df = pd.read_excel(path)
        else:
            df = pd.read_csv(path)
        new_cols = []
        for c in df.columns:
            if hasattr(c, "strftime"):
                new_cols.append(c.strftime("%Y-%m"))
            else:
                s = str(c).strip()
                if len(s) >= 7 and s[:4].isdigit() and s[4] == "-" and s[5:7].isdigit():
                    new_cols.append(s[:7])
                else:
                    new_cols.append(s)
        df.columns = new_cols
        return df

    def upload_opening_ar(self):
        path = filedialog.askopenfilename(filetypes=[("CSV / Excel", "*.csv *.xlsx *.xls"), ("All files", "*.*")])
        if not path:
            return
        try:
            df = self._read_table(path)
            validated, warns = validate_opening_df(df)
            self.opening_df = validated
            self.warnings = warns
            self._sync_entity_filter()
            self.refresh_all()
        except Exception as exc:
            messagebox.showerror("Opening AR Error", f"{exc}\n\n{traceback.format_exc()}")

    def upload_future_billings(self):
        path = filedialog.askopenfilename(filetypes=[("CSV / Excel", "*.csv *.xlsx *.xls"), ("All files", "*.*")])
        if not path:
            return
        try:
            df = self._read_table(path)
            validated, warns = validate_billings_df(df, HORIZON_MONTHS)
            self.billings_df = validated
            self.warnings = warns
            self._sync_entity_filter()
            self.refresh_all()
        except Exception as exc:
            messagebox.showerror("Future Billings Error", f"{exc}\n\n{traceback.format_exc()}")

    def upload_runoff_weights(self):
        path = filedialog.askopenfilename(filetypes=[("CSV / Excel", "*.csv *.xlsx *.xls"), ("All files", "*.*")])
        if not path:
            return
        try:
            df = self._read_table(path)
            if "Matrix_Type" in df.columns and "Bucket_or_Cohort" in df.columns:
                m_type = df["Matrix_Type"].astype(str).str.strip()
                open_part = df[m_type == "Opening_AR"].copy()
                open_part = open_part.rename(columns={"Bucket_or_Cohort": "Bucket"})[["Bucket"] + HORIZON_MONTHS]
                open_part["Bucket"] = open_part["Bucket"].astype(str).str.strip()
                self.weights_df = open_part

                fut_part = df[m_type == "Future_Billing"].copy()
                if not fut_part.empty:
                    vals = [float(fut_part.iloc[0][m]) for m in HORIZON_MONTHS]
                    self.future_weights_df = pd.DataFrame(
                        {
                            "Lag_Offset": [f"M+{i}" for i in range(len(HORIZON_MONTHS))],
                            "Weight": vals,
                        }
                    )
            elif "Bucket" in df.columns:
                for m in HORIZON_MONTHS:
                    if m not in df.columns:
                        raise ValueError(f"Weights file missing month column '{m}'.")
                self.weights_df = df[["Bucket"] + HORIZON_MONTHS].copy()
            else:
                raise ValueError("Weights file must contain either ('Matrix_Type', 'Bucket_or_Cohort') or ('Bucket') columns.")

            self.refresh_all()
        except Exception as exc:
            messagebox.showerror("Weights File Error", f"{exc}\n\n{traceback.format_exc()}")

    def clear_all_data(self):
        self.opening_df = empty_opening_ar()
        self.billings_df = empty_future_billings()
        self.weights_df = empty_opening_weights()
        self.future_weights_df = empty_future_weights()
        self.warnings = []
        self.entity_var.set("All Entities")
        self.entity_combo.configure(values=["All Entities"])
        self.refresh_all()
        self.status_var.set("Cleared all loaded files.")

    def _sync_entity_filter(self):
        entities = sorted(
            set(self.opening_df["Entity"].dropna().astype(str)).union(
                set(self.billings_df["Entity"].dropna().astype(str))
            )
        )
        opts = ["All Entities"] + entities
        self.entity_combo.configure(values=opts)
        if self.entity_var.get() not in opts:
            self.entity_var.set("All Entities")

    def _filtered_data(self) -> tuple[pd.DataFrame, pd.DataFrame]:
        ent = self.entity_var.get()
        op_df, _ = validate_opening_df(self.opening_df)
        bl_df, _ = validate_billings_df(self.billings_df, HORIZON_MONTHS)
        if ent != "All Entities":
            op_df = op_df[op_df["Entity"] == ent].copy()
            bl_df = bl_df[bl_df["Entity"] == ent].copy()
        return op_df, bl_df

    def refresh_all(self):
        try:
            target_dso = float(self.target_dso_var.get().strip() or "45")
        except ValueError:
            target_dso = 45.0
            self.target_dso_var.set("45")

        try:
            op_df, bl_df = self._filtered_data()
            roll_df, bucket_sum = compute_dso_metrics(
                opening_df=op_df,
                weights_df=self.weights_df,
                future_weights_df=self.future_weights_df,
                billings_df=bl_df,
                months=HORIZON_MONTHS,
                scenario=self.scenario_var.get(),
                billings_include_gst=self.gst_inc_var.get(),
                include_disputes=self.disputes_inc_var.get(),
                target_dso=target_dso,
            )
            exc_df = build_exceptions_table(op_df)

            total_open = float(op_df["Total_AR"].sum()) if not op_df.empty else 0.0
            disp_open = float(op_df.loc[op_df["Dispute_Hold"] == "Yes", "Total_AR"].sum()) if not op_df.empty else 0.0
            warn_txt = f"  |  Warnings: {'; '.join(self.warnings)}" if self.warnings else ""
            self.validation_lbl.config(
                text=f"Loaded Rows: {len(op_df)} Opening AR, {len(bl_df)} Future Billing, {len(self.weights_df)} Weight Buckets  |  Opening AR: {total_open:,.0f}  |  Disputed AR: {disp_open:,.0f}{warn_txt}"
            )
            self._populate_tree(self.open_tree, op_df.head(200))
            self._populate_tree(self.bill_tree, bl_df.head(200))

            self._populate_tree(self.weights_tree, self.weights_df)
            self._populate_tree(self.bucket_diag_tree, bucket_sum)

            tot_cash = float(roll_df["Total_Cash_Inflow"].sum())
            open_cash = float(roll_df["Cash_From_Opening_AR"].sum())
            fut_cash = float(roll_df["Cash_From_Future_Billings"].sum())
            end_ar = float(roll_df["Ending_AR"].iloc[-1]) if not roll_df.empty else 0.0
            end_dso = float(roll_df["Implied_DSO"].iloc[-1]) if not roll_df.empty else 0.0

            self.kpi_cards["total_cash"].config(text=f"{tot_cash:,.0f}")
            self.kpi_cards["open_cash"].config(text=f"{open_cash:,.0f}")
            self.kpi_cards["future_cash"].config(text=f"{fut_cash:,.0f}")
            self.kpi_cards["ending_ar"].config(text=f"{end_ar:,.0f}")
            self.kpi_cards["ending_dso"].config(text=f"{end_dso:.1f} days")

            formatted_roll = roll_df.copy()
            for col in formatted_roll.columns:
                if col == "Month":
                    continue
                if "DSO" in col:
                    formatted_roll[col] = formatted_roll[col].map(lambda x: f"{x:.1f}")
                else:
                    formatted_roll[col] = formatted_roll[col].map(lambda x: f"{x:,.0f}")
            self._populate_tree(self.forecast_tree, formatted_roll)

            exc_disp = exc_df.copy()
            if not exc_disp.empty:
                for c in ["Total_AR", "Overdue_90_Plus"]:
                    exc_disp[c] = exc_disp[c].map(lambda x: f"{x:,.0f}")
                exc_disp["Share_Of_Total_AR_Pct"] = exc_disp["Share_Of_Total_AR_Pct"].map(lambda x: f"{x:.1f}%")
            self._populate_tree(self.exc_tree, exc_disp)

            self.status_var.set(
                f"Entity: {self.entity_var.get()} | Scenario: {self.scenario_var.get()} | Target DSO: {target_dso:.0f}d"
            )
        except Exception as exc:
            messagebox.showerror("Calculation Error", f"{exc}\n\n{traceback.format_exc()}")

    def _run_current_model(self):
        target_dso = float(self.target_dso_var.get().strip() or "45")
        op_df, bl_df = self._filtered_data()
        roll_df, bucket_sum = compute_dso_metrics(
            opening_df=op_df,
            weights_df=self.weights_df,
            future_weights_df=self.future_weights_df,
            billings_df=bl_df,
            months=HORIZON_MONTHS,
            scenario=self.scenario_var.get(),
            billings_include_gst=self.gst_inc_var.get(),
            include_disputes=self.disputes_inc_var.get(),
            target_dso=target_dso,
        )
        exc_df = build_exceptions_table(op_df)
        meta = {
            "entity": self.entity_var.get(),
            "scenario": self.scenario_var.get(),
            "include_gst": self.gst_inc_var.get(),
            "include_disputes": self.disputes_inc_var.get(),
            "target_dso": target_dso,
        }
        return op_df, bl_df, roll_df, bucket_sum, exc_df, meta

    def export_excel_dialog(self):
        if self.opening_df.empty and self.billings_df.empty:
            messagebox.showwarning("No Data", "Please upload Opening AR and Future Billings files before exporting.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            initialfile="AR_Cash_Forecast_Jun2027.xlsx",
            filetypes=[("Excel Workbook", "*.xlsx")],
        )
        if not path:
            return
        try:
            op_df, bl_df, roll_df, bucket_sum, _exc_df, meta = self._run_current_model()
            export_to_excel(
                filepath=path,
                rollforward_df=roll_df,
                bucket_summary=bucket_sum,
                opening_df=op_df,
                billings_df=bl_df,
                weights_df=self.weights_df,
                future_weights_df=self.future_weights_df,
                meta=meta,
            )
            messagebox.showinfo("Export Complete", f"Excel workbook saved successfully to:\n{path}")
        except Exception as exc:
            messagebox.showerror("Export Failed", f"{exc}\n\n{traceback.format_exc()}")

    def export_pdf_dialog(self):
        if self.opening_df.empty and self.billings_df.empty:
            messagebox.showwarning("No Data", "Please upload Opening AR and Future Billings files before exporting.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            initialfile="AR_Cash_Forecast_Management_Deck.pdf",
            filetypes=[("PDF Document", "*.pdf")],
        )
        if not path:
            return
        try:
            op_df, bl_df, roll_df, bucket_sum, exc_df, meta = self._run_current_model()
            export_management_pdf(
                filepath=path,
                rollforward_df=roll_df,
                bucket_summary=bucket_sum,
                opening_df=op_df,
                billings_df=bl_df,
                weights_df=self.weights_df,
                future_weights_df=self.future_weights_df,
                exc_df=exc_df,
                meta=meta,
            )
            messagebox.showinfo("PDF Deck Ready", f"Management PDF deck saved successfully to:\n{path}")
        except Exception as exc:
            messagebox.showerror("PDF Export Failed", f"{exc}\n\n{traceback.format_exc()}")

    def _create_tree(self, parent: ttk.Widget, height: int = 8) -> tuple[ttk.Frame, ttk.Treeview]:
        frame = ttk.Frame(parent)
        tree = ttk.Treeview(frame, show="headings", height=height)
        vsb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        hsb = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        return frame, tree

    def _populate_tree(self, tree: ttk.Treeview, df: pd.DataFrame):
        tree.delete(*tree.get_children())
        cols = list(df.columns)
        tree["columns"] = cols
        text_cols = {
            "Entity", "Customer_ID", "Customer_Name", "Currency",
            "Dispute_Hold", "Dispute_Reason", "Segment", "Bucket",
            "Month", "Exception_Flag",
        }
        for c in cols:
            tree.heading(c, text=str(c))
            tree.column(
                c,
                width=max(95, min(180, len(str(c)) * 11)),
                anchor="w" if c in text_cols else "e",
            )

        for _, row in df.iterrows():
            vals = [
                f"{row[c]:,.2f}" if isinstance(row[c], float) and pd.api.types.is_float_dtype(df[c]) else str(row[c])
                for c in cols
            ]
            tree.insert("", "end", values=vals)


def main():
    root = tk.Tk()
    app = ARForecasterApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()