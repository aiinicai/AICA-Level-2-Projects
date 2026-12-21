"""excel_report.py - writes the workbook version of the numbers (same engine, same figures)."""
from __future__ import annotations

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from engine import mon3

NAVY = "0F2A43"
HEAD = PatternFill("solid", fgColor=NAVY)
GOOD = PatternFill("solid", fgColor="DCFCE7")
BAD = PatternFill("solid", fgColor="FEE2E2")
WARN = PatternFill("solid", fgColor="FEF3C7")


def _safe(v):
    """Stop text from the ERP file being run as a formula when the workbook is opened."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        return "'" + v
    if isinstance(v, float) and pd.isna(v):
        return None
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime() if pd.notna(v) else None
    return v


def _sheet(wb, name, df, pct_cols=(), num_cols=(), widths=None, status_col=None):
    ws = wb.create_sheet(name)
    ws.append(list(df.columns))
    for _, row in df.iterrows():
        ws.append([_safe(x) for x in row.tolist()])
    for c in ws[1]:
        c.fill, c.font, c.alignment = HEAD, Font(bold=True, color="FFFFFF"), Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "B2"
    for j, col in enumerate(df.columns, 1):
        letter = get_column_letter(j)
        ws.column_dimensions[letter].width = (widths or {}).get(col, max(12, min(34, len(str(col)) + 4)))
        for cell in ws[letter][1:]:
            if col in pct_cols:
                cell.number_format = "0.0%"
            elif col in num_cols:
                cell.number_format = "#,##0.0"
            if status_col == col and isinstance(cell.value, str):
                v = cell.value.lower()
                cell.fill = GOOD if v in ("on track", "ahead of pace") else (WARN if ("near" in v or "attention" in v) else BAD if v in ("off track", "behind pace") else PatternFill())
    return ws


def write_workbook(res, story_, checks, assumptions, path):
    import pandas as _pd
    res = {k: (v.drop(columns=["book_to_bill"], errors="ignore") if isinstance(v, _pd.DataFrame) else v) for k, v in res.items()}
    cfg = res["config"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws["A1"], ws["A1"].font = f"{cfg['report_title']} - {cfg['company_name']}", Font(bold=True, size=16, color=NAVY)
    ws["A2"] = f"{story_['period']}  |  figures in {cfg['display_unit']}"
    who = "  |  ".join(x for x in (cfg.get("presenter_name"), f"Membership No. {cfg['membership_no']}" if cfg.get("membership_no") else "",
                                    f"Batch {cfg['batch']}" if cfg.get("batch") else "") if x)
    if who:
        ws["A3"] = who
    ws["A4"], ws["A4"].font = story_["headline"], Font(bold=True)
    ws["A4"].alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells("A4:H5")
    r = 7
    ws.cell(r, 1, "Key messages").font = Font(bold=True, color=NAVY, size=13)
    for b in story_["bullets"]:
        r += 1
        ws.cell(r, 1, b["title"]).font = Font(bold=True)
        c = ws.cell(r, 2, b["text"])
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=8)
        ws.row_dimensions[r].height = 46
    r += 2
    ws.cell(r, 1, "Suggested focus").font = Font(bold=True, color=NAVY, size=13)
    for a in story_["actions"]:
        r += 1
        c = ws.cell(r, 1, _safe(a))
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
        ws.row_dimensions[r].height = 30
    r += 2
    ws.cell(r, 1, "Headline numbers").font = Font(bold=True, color=NAVY, size=13)
    r += 1
    for j, t in enumerate(["Measure", "Year to date", "Same months LY", "Growth", "Target", "Landing", "Landing vs target", "Needed / month"], 1):
        c = ws.cell(r, j, t)
        c.fill, c.font = HEAD, Font(bold=True, color="FFFFFF")
    h = res["headline"]
    for label, k in (("Order intake", "oi"), ("Billing", "tns")):
        r += 1
        d = h[k]
        for j, v in enumerate([label, d["ytd"], d["ytd_py"], d["growth"], d["target"], d["landing"], d["landing_vs_target"], d["needed_per_month"]], 1):
            c = ws.cell(r, j, v)
            if j == 4:
                c.number_format = "0.0%"
            elif j > 1:
                c.number_format = "#,##0.0"
    ws.column_dimensions["A"].width = 26
    for col in "BCDEFGH":
        ws.column_dimensions[col].width = 17

    sc = res["scorecard"].rename(columns={
        "oi_ytd": "Orders YTD", "oi_py": "Orders LY (same months)", "oi_growth": "Orders growth", "oi_target": "Order target",
        "oi_landing": "Order landing", "oi_gap": "Order gap", "tns_ytd": "Billing YTD", "tns_py": "Billing LY", "tns_growth": "Billing growth",
        "tns_target": "Billing target", "tns_landing": "Billing landing", "tns_gap": "Billing gap", "book_to_bill": "Book-to-bill", "status": "Status",
        "auto_target": "Auto target?"})
    _sheet(wb, "Scorecard", sc, pct_cols=("Orders growth", "Billing growth"),
           num_cols=[c for c in sc.columns if c not in ("Segment", "Category", "Status", "Auto target?", "Orders growth", "Billing growth", "Book-to-bill")], status_col="Status")
    sg = res["segments"].rename(columns={"oi_ytd": "Orders YTD", "oi_py": "Orders LY", "oi_growth": "Orders growth", "oi_target": "Order target",
                                         "oi_landing": "Order landing", "oi_gap": "Order gap", "tns_ytd": "Billing YTD", "tns_py": "Billing LY",
                                         "tns_growth": "Billing growth", "tns_target": "Billing target", "tns_landing": "Billing landing",
                                         "tns_gap": "Billing gap", "oi_share": "Share of orders", "book_to_bill": "Book-to-bill",
                                         "off_track_categories": "Off-track categories", "status": "Status"})
    _sheet(wb, "Segments", sg, pct_cols=("Orders growth", "Billing growth", "Share of orders"),
           num_cols=[c for c in sg.columns if c not in ("Segment", "categories", "Status", "Orders growth", "Billing growth", "Share of orders", "Book-to-bill", "Off-track categories")],
           status_col="Status")

    m = res["monthly"].copy()
    m["month"] = [mon3(cfg)[i - 1] for i in m["month"]]
    mw = _sheet(wb, "Monthly", m.rename(columns={"month": "Month", "oi_cy": "Orders this year", "oi_py": "Orders last year", "oi_target": "Orders target (phased)",
                                                 "oi_needed": "Orders needed / month", "tns_cy": "Billing this year", "tns_py": "Billing last year",
                                                 "tns_target": "Billing target (phased)", "tns_needed": "Billing needed / month"}),
                num_cols=[c for c in ("Orders this year", "Orders last year", "Orders target (phased)", "Orders needed / month", "Billing this year", "Billing last year", "Billing target (phased)", "Billing needed / month")])
    ch = LineChart()
    ch.title, ch.height, ch.width = "Order intake by month", 8, 18
    ch.add_data(Reference(mw, min_col=2, max_col=4, min_row=1, max_row=13), titles_from_data=True)
    ch.set_categories(Reference(mw, min_col=1, min_row=2, max_row=13))
    mw.add_chart(ch, "K2")

    reg = res["regions"].rename(columns={"oi_ytd": "Orders YTD", "oi_py": "Orders LY", "oi_growth": "Orders growth", "oi_change": "Orders change",
                                         "oi_share": "Share of orders", "tns_ytd": "Billing YTD", "tns_py": "Billing LY", "tns_growth": "Billing growth",
                                         "tns_change": "Billing change", "tns_share": "Share of billing"})
    _sheet(wb, "Regions", reg, pct_cols=("Orders growth", "Billing growth", "Share of orders", "Share of billing"),
           num_cols=["Orders YTD", "Orders LY", "Orders change", "Billing YTD", "Billing LY", "Billing change"])
    if len(res["channels"]):
        cdf = res["channels"].rename(columns={"oi_ytd": "Orders YTD", "oi_py": "Orders LY", "oi_growth": "Growth", "oi_change": "Change",
                                              "oi_share": "Share now", "oi_share_py": "Share LY"})
        _sheet(wb, "Channels", cdf, pct_cols=("Growth", "Share now", "Share LY"), num_cols=["Orders YTD", "Orders LY", "Change"])
    mv = res["movers"].rename(columns={"now": "Orders YTD", "before": "Orders LY", "change": "Change"})
    _sheet(wb, "Movers", mv, num_cols=["Orders YTD", "Orders LY", "Change"], widths={"Category": 24})

    s = res["sales"].rename(columns={"oi_ytd": "Orders YTD", "oi_py": "Orders LY", "oi_growth": "Orders growth", "oi_change": "Orders change",
                                     "tns_ytd": "Billing YTD", "tns_py": "Billing LY", "tns_growth": "Billing growth", "tns_change": "Billing change",
                                     "target_total": "Annual target", "achieved_pct": "Achieved % of target", "expected_pct": "Expected % by now",
                                     "landing": "Order landing", "landing_pct_target": "Landing % of target", "needed_per_month": "Needed / month",
                                     "avg_month": "Average / month", "book_to_bill": "Book-to-bill", "pace": "Pace", "customers": "Active customers",
                                     "main_segment": "Main segment"})
    _sheet(wb, "Sales team", s, pct_cols=("Orders growth", "Billing growth", "Achieved % of target", "Expected % by now", "Landing % of target"),
           num_cols=["Orders YTD", "Orders LY", "Orders change", "Billing YTD", "Billing LY", "Billing change", "Annual target", "Order landing", "Needed / month", "Average / month"],
           status_col="Pace")
    g = res["groups"].drop(columns=["rank_py", "cum_share"], errors="ignore").rename(
        columns={"oi_ytd": "Orders YTD", "oi_py": "Orders LY", "oi_growth": "Orders growth", "oi_change": "Orders change", "oi_share": "Share of orders",
                 "tns_ytd": "Billing YTD", "tns_py": "Billing LY", "tns_growth": "Billing growth", "tns_change": "Billing change", "tns_share": "Share of billing",
                 "py_full_oi": "Orders LY full year", "last_order": "Last order", "rank_now": "Rank now", "rank_move": "Rank change vs LY"})
    _sheet(wb, "Customer groups", g, pct_cols=("Orders growth", "Billing growth", "Share of orders", "Share of billing"),
           num_cols=["Orders YTD", "Orders LY", "Orders change", "Billing YTD", "Billing LY", "Billing change", "Orders LY full year"], widths={"Group": 30, "lead_company": 32})
    ar = res["at_risk"][["Group", "channel", "owner", "main_category", "oi_py", "oi_ytd", "status", "orders_lost", "last_order"]].rename(
        columns={"oi_py": "Orders LY", "oi_ytd": "Orders YTD", "orders_lost": "Orders lost", "channel": "Channel", "owner": "Owner",
                 "main_category": "Main category", "status": "Status", "last_order": "Last order"})
    _sheet(wb, "At risk", ar, num_cols=["Orders LY", "Orders YTD", "Orders lost"], widths={"Group": 30})
    ck = pd.DataFrame([{"Result": {"ok": "OK", "info": "NOTE", "warn": "CHECK", "fail": "FIX"}[c["level"]], "Check": c["check"], "Detail": c["detail"]} for c in checks])
    wk = _sheet(wb, "Data checks", ck, widths={"Check": 46, "Detail": 110})
    for row in wk.iter_rows(min_row=2):
        row[0].fill = {"OK": GOOD, "NOTE": PatternFill(), "CHECK": WARN, "FIX": BAD}[row[0].value]
    am = pd.DataFrame({"Assumption": assumptions or ["No assumptions were needed."]})
    _sheet(wb, "Assumptions", am, widths={"Assumption": 140})
    wb.save(path)
    return path
