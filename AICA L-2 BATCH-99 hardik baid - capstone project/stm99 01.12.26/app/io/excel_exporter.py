"""Formula-driven OpenPyXL Excel Exporter matching ICAI Illustrative Workbook (Section 19)."""
from decimal import Decimal
from pathlib import Path
from typing import Any
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from app.utils.decimal_utils import UNIT_DIVISORS, UNIT_LABELS, to_decimal, ZERO
from app.utils.date_utils import format_date_dmy
from app.engine.icai_note_mapper import strip_note_prefix

IND_NUM_FMT = "#,##,##0.00;(#,##,##0.00);\"-\""


def export_financial_statements_excel(
    output_path: Path,
    entity_info: dict[str, Any],
    fy_info: dict[str, Any],
    fs_result: dict[str, Any],
    validation_issues: list[dict[str, Any]],
    cash_flow: dict[str, Any] | None = None,
    unit: str = "Rupees",
    owners_partners: list[dict[str, Any]] | None = None,
    auditor: dict[str, Any] | None = None,
) -> Path:
    """
    Generate a formula-driven Excel workbook matching the ICAI Non-Corporate format.
    - Suppresses blank notes and uses renumbered note titles.
    - Places Cash Flow Statement immediately after Statement of P&L when enabled.
    - Appends Assessee & Auditor signature blocks with Place & Date.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    # Remove default sheet
    wb.remove(wb.active)

    divisor = float(UNIT_DIVISORS.get(unit, Decimal("1")))
    unit_label = UNIT_LABELS.get(unit, "(Amount in Rs.)")
    entity_name = entity_info.get("entity_name", "Entity")
    fy_label = fy_info.get("fy_label", "")
    prev_fy = entity_info.get("previous_fy", fy_info.get("previous_fy_label", ""))

    # Styles
    f_title = Font(name="Calibri", size=13, bold=True, color="1B2A4A")
    f_sub = Font(name="Calibri", size=10, bold=True, color="334155")
    f_hdr = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    f_bold = Font(name="Calibri", size=10, bold=True)
    f_reg = Font(name="Calibri", size=10)
    fill_hdr = PatternFill(start_color="1B2A4A", end_color="1B2A4A", fill_type="solid")
    fill_tot = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
    thin = Side(style="thin", color="CBD5E1")
    thin_dark = Side(style="thin", color="1B2A4A")
    double = Side(style="double", color="1B2A4A")
    b_cell = Border(left=thin, right=thin, top=thin, bottom=thin)
    b_tot = Border(top=thin_dark, bottom=double, left=thin, right=thin)

    def _num(v: Any) -> float:
        return round(float(to_decimal(v)) / divisor, 2)

    def _is_nonzero(cy: Any, py: Any) -> bool:
        return to_decimal(cy) != ZERO or to_decimal(py) != ZERO

    def _fit_one_page(ws) -> None:
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 1
        ws.sheet_properties.pageSetUpPr.fitToPage = True

    def _init_sheet(name: str, subtitle: str, headers: list[str]) -> openpyxl.worksheet.worksheet.Worksheet:
        ws = wb.create_sheet(name)
        ws["A1"] = entity_name.upper()
        ws["A1"].font = f_title
        ws["A2"] = f"{subtitle}  {unit_label}"
        ws["A2"].font = f_sub
        for c_idx, h in enumerate(headers, start=1):
            cell = ws.cell(row=4, column=c_idx, value=h)
            cell.font = f_hdr
            cell.fill = fill_hdr
            cell.alignment = Alignment(horizontal="center" if c_idx > 1 else "left", vertical="center", wrap_text=True)
            cell.border = b_cell
        ws.freeze_panes = "A5"
        ws.page_setup.orientation = ws.ORIENTATION_PORTRAIT
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.print_title_rows = "1:4"
        return ws

    # Create worksheets in order: Balance Sheet -> Statement of P&L -> Cash Flow (if enabled) -> Notes -> Validation
    ws_bs = _init_sheet("Balance Sheet", f"BALANCE SHEET AS AT {format_date_dmy(fy_info.get('end_date', ''))}", ["Particulars", "Note No.", f"As at {fy_label}", f"As at {prev_fy}"])
    ws_pl = _init_sheet("Statement of P&L", f"STATEMENT OF PROFIT AND LOSS FOR THE YEAR ENDED {format_date_dmy(fy_info.get('end_date', ''))}", ["Particulars", "Note No.", f"FY {fy_label}", f"FY {prev_fy}"])

    cf_enabled = bool(cash_flow and cash_flow.get("is_applicable") and not cash_flow.get("exemption_availed"))
    ws_cf = _init_sheet("Cash Flow Statement", f"CASH FLOW STATEMENT ({fy_label})", ["Particulars", f"FY {fy_label}", f"FY {prev_fy}"]) if cf_enabled else None

    def _notes_sheet_title(disp_nums: list[str]) -> str:
        if len(disp_nums) == 1:
            return f"Note {disp_nums[0]}"
        if len(disp_nums) == 2 and int(disp_nums[1]) == int(disp_nums[0]) + 1:
            return f"Notes {disp_nums[0]} & {disp_nums[1]}"
        nums_int = [int(n) for n in disp_nums]
        if nums_int == list(range(nums_int[0], nums_int[-1] + 1)):
            return f"Notes {disp_nums[0]} to {disp_nums[-1]}"
        return f"Notes {', '.join(disp_nums)}"[:31]

    notes = fs_result["notes"]
    active_notes = fs_result.get("active_notes") or [
        (str(i), str(i), notes[str(i)]) for i in range(1, 27) if not notes[str(i)].get("is_blank")
    ]

    # Notes 1 & 2: common narrative notes for both years (no FY amount columns)
    ws_n1_2 = wb.create_sheet("Notes 1 & 2")
    ws_n1_2["A1"] = entity_name.upper()
    ws_n1_2["A1"].font = f_title
    ws_n1_2["A2"] = f"NOTES 1 & 2 — BRIEF ABOUT THE ENTITY & SIGNIFICANT ACCOUNTING POLICIES ({fy_label})"
    ws_n1_2["A2"].font = f_sub
    ws_n1_2.page_setup.orientation = ws_n1_2.ORIENTATION_PORTRAIT
    ws_n1_2.page_setup.paperSize = ws_n1_2.PAPERSIZE_A4

    # Note 3 (separate sheet)
    ws_n3 = None
    if not notes["3"].get("is_blank"):
        n3_disp = notes["3"].get("display_number", "3")
        if notes["3"].get("partners"):
            n3_headers = [
                "Sr. No.", "Name of Partner/ Proprietor/ Owner", "Share of profit/ (loss) (%)",
                f"As at {format_date_dmy(fy_info.get('start_date', '1st April 20XX'))} (Opening Balance)",
                "Capital Introduced/contributed during the year",
                "Remuneration for the year", "Interest for the year",
                "Withdrawals during the year", "Share of Profit / Loss for the year",
                f"As at {format_date_dmy(fy_info.get('end_date', '31st March 20XX'))} (Closing Balance)",
            ]
            ws_n3 = _init_sheet(f"Note {n3_disp}", f"{notes['3']['title']} — 3a Owners'/Partners' Capital Account ({fy_label})", n3_headers)
        else:
            ws_n3 = _init_sheet(f"Note {n3_disp}", f"{notes['3']['title']} ({fy_label})", ["Particulars", f"FY {fy_label}", f"FY {prev_fy}"])

    liab_notes = [(nk, ok, no) for nk, ok, no in active_notes if ok in ("4", "5", "6", "7", "8", "9", "10")]
    ppe_note = next(((nk, ok, no) for nk, ok, no in active_notes if ok == "11"), None)
    asset_notes = [(nk, ok, no) for nk, ok, no in active_notes if ok in ("12", "13", "14", "15", "16", "17", "18")]
    pl_notes = [(nk, ok, no) for nk, ok, no in active_notes if ok in ("19", "20", "21", "22", "23", "24", "25", "26")]

    ws_liab = None
    if liab_notes:
        liab_title = _notes_sheet_title([nk for nk, _, _ in liab_notes])
        ws_liab = _init_sheet(liab_title, f"{liab_title.upper()} ({fy_label})", ["Particulars", f"FY {fy_label}", f"FY {prev_fy}"])

    ws_n11 = None
    if ppe_note:
        n11_disp = ppe_note[0]
        ws_n11 = _init_sheet(f"Note {n11_disp}", f"NOTE {n11_disp} - PPE & INTANGIBLES ({fy_label})", ["Asset Class", "Open GB", "Additions", "Disposals", "Close GB", "Open Dep", "CY Dep", "Close Dep", "Net Block (Current Year)", "Net Block (Previous Year)"])

    ws_assets = None
    if asset_notes:
        asset_title = _notes_sheet_title([nk for nk, _, _ in asset_notes])
        ws_assets = _init_sheet(asset_title, f"{asset_title.upper()} ({fy_label})", ["Particulars", f"FY {fy_label}", f"FY {prev_fy}"])

    ws_pl_notes = None
    pl_notes_sheet_name = ""
    if pl_notes:
        pl_title = _notes_sheet_title([nk for nk, _, _ in pl_notes])
        pl_notes_sheet_name = pl_title
        ws_pl_notes = _init_sheet(pl_title, f"{pl_title.upper()} ({fy_label})", ["Particulars", f"FY {fy_label}", f"FY {prev_fy}"])

    # Helper to populate simple note sheets and return total row coordinates
    anx_tot_rows: dict[str, int] = {}
    anx_group_subtot: dict[tuple[str, str], int] = {}
    note_tot_rows: dict[str, tuple[str, int]] = {}

    def _write_note_block(ws, start_row: int, title: str, lines: list[dict], fallback_cy: Decimal = Decimal("0.00"), fallback_py: Decimal = Decimal("0.00"), orig_note: str = "") -> tuple[int, int]:
        ws.cell(row=start_row, column=1, value=title).font = f_bold
        r = start_row + 1
        first_data = r
        anx_r = anx_tot_rows.get(orig_note) if (orig_note and ws.title != "Annexures") else None
        all_linked = True
        if lines:
            for ln in lines:
                lbl_txt = strip_note_prefix(ln.get("label")) if ln.get("label") else ln.get("ledger_name", "")
                c1 = ws.cell(row=r, column=1, value=lbl_txt)
                c1.font = f_reg
                c1.alignment = Alignment(wrap_text=True, vertical="center")
                sub_r = anx_group_subtot.get((orig_note, lbl_txt)) if (orig_note and ws.title != "Annexures") else None
                if sub_r:
                    c2 = ws.cell(row=r, column=2, value=f"='Annexures'!B{sub_r}")
                    c3 = ws.cell(row=r, column=3, value=f"='Annexures'!C{sub_r}")
                elif len(lines) == 1 and anx_r:
                    c2 = ws.cell(row=r, column=2, value=f"='Annexures'!B{anx_r}")
                    c3 = ws.cell(row=r, column=3, value=f"='Annexures'!C{anx_r}")
                else:
                    all_linked = False
                    c2 = ws.cell(row=r, column=2, value=_num(ln["cy"]))
                    c3 = ws.cell(row=r, column=3, value=_num(ln["py"]))
                c2.number_format = IND_NUM_FMT
                c3.number_format = IND_NUM_FMT
                for cell in (c1, c2, c3):
                    cell.border = b_cell
                r += 1
            last_data = r - 1
            tc1 = ws.cell(row=r, column=1, value="Total")
            tc1.font = f_bold
            if anx_r and len(lines) > 1 and not all_linked:
                tc2 = ws.cell(row=r, column=2, value=f"='Annexures'!B{anx_r}")
                tc3 = ws.cell(row=r, column=3, value=f"='Annexures'!C{anx_r}")
            else:
                tc2 = ws.cell(row=r, column=2, value=f"=SUM(B{first_data}:B{last_data})")
                tc3 = ws.cell(row=r, column=3, value=f"=SUM(C{first_data}:C{last_data})")
        else:
            c1 = ws.cell(row=r, column=1, value="Nil / Direct")
            c1.font = f_reg
            c2 = ws.cell(row=r, column=2, value=_num(fallback_cy))
            c3 = ws.cell(row=r, column=3, value=_num(fallback_py))
            c2.number_format = IND_NUM_FMT
            c3.number_format = IND_NUM_FMT
            for cell in (c1, c2, c3):
                cell.border = b_cell
            r += 1
            tc1 = ws.cell(row=r, column=1, value="Total")
            tc1.font = f_bold
            tc2 = ws.cell(row=r, column=2, value=f"=B{r-1}")
            tc3 = ws.cell(row=r, column=3, value=f"=C{r-1}")
        for cell in (tc1, tc2, tc3):
            cell.font = f_bold
            cell.fill = fill_tot
            cell.border = b_tot
        tc2.number_format = IND_NUM_FMT
        tc3.number_format = IND_NUM_FMT
        if orig_note and ws.title != "Annexures":
            note_tot_rows[orig_note] = (ws.title, r)
        return r, r + 2

    # Populate Annexures first (grouped by Note header-wise with sub-totals; moved to last sheet at end)
    annexures = fs_result.get("annexures", [])
    ws_anx = None
    if annexures:
        ws_anx = _init_sheet("Annexures", f"ANNEXURES TO FINANCIAL STATEMENTS ({fy_label})", ["Ledger / Particulars", f"FY {fy_label}", f"FY {prev_fy}"])
        r = 5
        for anx in annexures:
            ws_anx.cell(row=r, column=1, value=anx["title"]).font = f_bold
            r += 1
            orig_n = anx.get("orig_note", "")
            groups = anx.get("groups") or [{"header": "", "lines": anx["lines"]}]
            subtot_rows: list[int] = []
            for grp in groups:
                hdr_txt = grp.get("header", "")
                if hdr_txt:
                    for ci in range(1, 4):
                        gc = ws_anx.cell(row=r, column=ci)
                        gc.fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
                        gc.border = b_cell
                    gh = ws_anx.cell(row=r, column=1, value=hdr_txt)
                    gh.font = f_bold
                    r += 1
                g_start = r
                for ln in grp["lines"]:
                    c1 = ws_anx.cell(row=r, column=1, value=f"  {ln['ledger_name']}")
                    c1.font = f_reg
                    c1.alignment = Alignment(wrap_text=True, vertical="center")
                    c2 = ws_anx.cell(row=r, column=2, value=_num(ln["cy"]))
                    c3 = ws_anx.cell(row=r, column=3, value=_num(ln["py"]))
                    c2.number_format = IND_NUM_FMT
                    c3.number_format = IND_NUM_FMT
                    for cell in (c1, c2, c3):
                        cell.border = b_cell
                    r += 1
                g_end = r - 1
                if hdr_txt:
                    sc1 = ws_anx.cell(row=r, column=1, value=f"Sub-total ({hdr_txt})")
                    sc2 = ws_anx.cell(row=r, column=2, value=f"=SUM(B{g_start}:B{g_end})" if g_end >= g_start else 0.0)
                    sc3 = ws_anx.cell(row=r, column=3, value=f"=SUM(C{g_start}:C{g_end})" if g_end >= g_start else 0.0)
                    for cell in (sc1, sc2, sc3):
                        cell.font = f_bold
                        cell.fill = fill_tot
                        cell.border = b_cell
                    sc2.number_format = IND_NUM_FMT
                    sc3.number_format = IND_NUM_FMT
                    subtot_rows.append(r)
                    if orig_n:
                        anx_group_subtot[(orig_n, hdr_txt)] = r
                    r += 1
            tc1 = ws_anx.cell(row=r, column=1, value="Total")
            if subtot_rows:
                b_expr = "=" + "+".join(f"B{sr}" for sr in subtot_rows)
                c_expr = "=" + "+".join(f"C{sr}" for sr in subtot_rows)
            else:
                b_expr = f"=SUM(B{r-len(anx['lines'])}:B{r-1})" if anx["lines"] else 0.0
                c_expr = f"=SUM(C{r-len(anx['lines'])}:C{r-1})" if anx["lines"] else 0.0
            tc2 = ws_anx.cell(row=r, column=2, value=b_expr)
            tc3 = ws_anx.cell(row=r, column=3, value=c_expr)
            for cell in (tc1, tc2, tc3):
                cell.font = f_bold
                cell.fill = fill_tot
                cell.border = b_tot
            tc2.number_format = IND_NUM_FMT
            tc3.number_format = IND_NUM_FMT
            if orig_n:
                anx_tot_rows[orig_n] = r
            r += 2

    # Populate Notes 1 & 2 (common narrative presentation for both years — no FY amount columns)
    def _write_narrative_banner(ws, row_idx: int, text: str) -> None:
        ws.merge_cells(start_row=row_idx, start_column=1, end_row=row_idx, end_column=4)
        for ci in range(1, 5):
            c = ws.cell(row=row_idx, column=ci)
            c.fill = fill_hdr
            c.border = b_cell
        c1 = ws.cell(row=row_idx, column=1, value=text)
        c1.font = f_hdr
        c1.alignment = Alignment(horizontal="left", vertical="center")

    def _write_narrative_row(ws, row_idx: int, label: str, body: str) -> None:
        ws.merge_cells(start_row=row_idx, start_column=2, end_row=row_idx, end_column=4)
        c_lbl = ws.cell(row=row_idx, column=1, value=label)
        c_lbl.font = f_bold
        c_lbl.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
        c_body = ws.cell(row=row_idx, column=2, value=body)
        c_body.font = f_reg
        c_body.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
        for ci in range(1, 5):
            ws.cell(row=row_idx, column=ci).border = b_cell

    r = 4
    n1 = notes["1"]
    _write_narrative_banner(ws_n1_2, r, n1["title"])
    r += 1
    _write_narrative_row(ws_n1_2, r, "Entity", f"{n1.get('entity_name', '')} ({n1.get('entity_type', '')})")
    r += 1
    if n1.get("principal_activity"):
        _write_narrative_row(ws_n1_2, r, "Principal Activity", str(n1["principal_activity"]))
        r += 1
    if n1.get("address"):
        _write_narrative_row(ws_n1_2, r, "Address", str(n1["address"]))
        r += 1
    if n1.get("narrative"):
        _write_narrative_row(ws_n1_2, r, "About the Entity", str(n1["narrative"]).strip())
        r += 1
    r += 1

    _write_narrative_banner(ws_n1_2, r, notes["2"]["title"])
    r += 1
    for pol in notes["2"]["policies"]:
        _write_narrative_row(ws_n1_2, r, pol["heading"], pol["policy_text"])
        r += 1
    if notes["2"].get("msme_note"):
        _write_narrative_row(ws_n1_2, r, "MSME Status", notes["2"]["msme_note"])
        r += 1
    ws_n1_2.column_dimensions["A"].width = 30
    for col_l in ("B", "C", "D"):
        ws_n1_2.column_dimensions[col_l].width = 30

    # Populate Note 3 on its own separate sheet (skip if blank)
    n3_tot_row: int | None = None
    n3_py_row: int | None = None
    if ws_n3 is not None and not notes["3"].get("is_blank"):
        partners_n3 = notes["3"].get("partners", [])
        if partners_n3:
            r = 5
            start_p = r
            for idx_p, p in enumerate(partners_n3, start=1):
                ws_n3.cell(row=r, column=1, value=p.get("serial_no", idx_p)).alignment = Alignment(horizontal="center")
                ws_n3.cell(row=r, column=2, value=p["name"])
                ws_n3.cell(row=r, column=3, value=float(to_decimal(p["psr_percent"]))).number_format = "0.00"
                ws_n3.cell(row=r, column=4, value=_num(p["capital_opening"])).number_format = IND_NUM_FMT
                ws_n3.cell(row=r, column=5, value=_num(p["capital_introduced"])).number_format = IND_NUM_FMT
                ws_n3.cell(row=r, column=6, value=_num(p["remuneration"])).number_format = IND_NUM_FMT
                ws_n3.cell(row=r, column=7, value=_num(p["interest_on_capital"])).number_format = IND_NUM_FMT
                ws_n3.cell(row=r, column=8, value=_num(p["withdrawals"])).number_format = IND_NUM_FMT
                ws_n3.cell(row=r, column=9, value=_num(p["share_of_profit"])).number_format = IND_NUM_FMT
                c_cl = ws_n3.cell(row=r, column=10, value=f"=D{r}+E{r}+F{r}+G{r}-H{r}+I{r}")
                c_cl.number_format = IND_NUM_FMT
                r += 1
            end_p = r - 1
            ws_n3.cell(row=r, column=2, value="Total").font = f_bold
            for ci in range(1, 11):
                c = ws_n3.cell(row=r, column=ci)
                if ci >= 4:
                    col_l = openpyxl.utils.get_column_letter(ci)
                    c.value = f"=SUM({col_l}{start_p}:{col_l}{end_p})"
                    c.number_format = IND_NUM_FMT
                c.font = f_bold
                c.fill = fill_tot
                c.border = b_tot
            n3_tot_row = r
            r += 1
            ws_n3.cell(row=r, column=2, value="Previous Year (PY)").font = f_bold
            py_sum = notes["3"].get("py_summary", {})
            py_tot = sum((to_decimal(p.get("prev_capital_closing")) for p in partners_n3), Decimal("0.00"))
            py_keys = ("opening", "capital_introduced", "remuneration", "interest", "withdrawals", "share_of_profit")
            has_py_breakdown = any(to_decimal(py_sum.get(k, ZERO)) != ZERO for k in py_keys)
            for idx_k, k in enumerate(py_keys, start=4):
                c_py_v = ws_n3.cell(row=r, column=idx_k, value=_num(py_sum.get(k, ZERO)))
                c_py_v.font = f_bold
                c_py_v.number_format = IND_NUM_FMT
            c_py_tot = ws_n3.cell(
                row=r,
                column=10,
                value=f"=D{r}+E{r}+F{r}+G{r}-H{r}+I{r}" if has_py_breakdown else _num(py_sum.get("closing", py_tot)),
            )
            c_py_tot.font = f_bold
            c_py_tot.number_format = IND_NUM_FMT
            n3_py_row = r
        else:
            r = 5
            if notes["3"]["lines_3a"]:
                _, r = _write_note_block(ws_n3, r, f"{notes['3']['title']} - Capital Account", notes["3"]["lines_3a"], orig_note="3")
            if notes["3"]["lines_3b"]:
                _, r = _write_note_block(ws_n3, r, f"{notes['3']['title']} - Current Account", notes["3"]["lines_3b"])

    # Populate BS Liabilities Notes in sequential display order
    if ws_liab is not None:
        r = 5
        for _, ok, nobj in liab_notes:
            _, r = _write_note_block(ws_liab, r, nobj["title"], nobj.get("rows") or nobj.get("lines", []), orig_note=ok)

    # Populate PPE Note (skip if blank)
    n11_tang_tot_r: int | None = None
    n11_intang_tot_r: int | None = None
    n11_cwip_tot_r: int | None = None
    n11_sched: dict[str, Any] = {}
    n11_cwip: dict[str, Any] = {}
    if ws_n11 is not None:
        r = 5
        sched = notes["11"]["schedule"]
        n11_sched = sched
        for sec_title, bucket in [("Tangible Assets", sched["tangible_by_class"]), ("Intangible Assets", sched["intangible_by_class"])]:
            if not bucket:
                continue
            ws_n11.cell(row=r, column=1, value=sec_title).font = f_bold
            r += 1
            start_d = r
            for cls_name, v in bucket.items():
                ws_n11.cell(row=r, column=1, value=cls_name)
                ws_n11.cell(row=r, column=2, value=_num(v["opening_gross_block"])).number_format = IND_NUM_FMT
                ws_n11.cell(row=r, column=3, value=_num(v["additions"])).number_format = IND_NUM_FMT
                ws_n11.cell(row=r, column=4, value=_num(v["disposals"])).number_format = IND_NUM_FMT
                ws_n11.cell(row=r, column=5, value=f"=B{r}+C{r}-D{r}").number_format = IND_NUM_FMT
                ws_n11.cell(row=r, column=6, value=_num(v["opening_acc_dep"])).number_format = IND_NUM_FMT
                ws_n11.cell(row=r, column=7, value=_num(v["current_year_dep"])).number_format = IND_NUM_FMT
                ws_n11.cell(row=r, column=8, value=f"=F{r}+G{r}").number_format = IND_NUM_FMT
                ws_n11.cell(row=r, column=9, value=f"=E{r}-H{r}").number_format = IND_NUM_FMT
                ws_n11.cell(row=r, column=10, value=f"=B{r}-F{r}").number_format = IND_NUM_FMT
                r += 1
            if r > start_d:
                ws_n11.cell(row=r, column=1, value=f"Total {sec_title}").font = f_bold
                for col_i in range(1, 11):
                    c = ws_n11.cell(row=r, column=col_i)
                    if col_i >= 2:
                        col_l = openpyxl.utils.get_column_letter(col_i)
                        c.value = f"=SUM({col_l}{start_d}:{col_l}{r-1})"
                        c.number_format = IND_NUM_FMT
                    c.font = f_bold
                    c.fill = fill_tot
                    c.border = b_tot
                if sec_title == "Tangible Assets":
                    n11_tang_tot_r = r
                else:
                    n11_intang_tot_r = r
                r += 2

        # Capital Work in Progress table below PPE table (Note 11)
        cwip = notes["11"].get("cwip_schedule", {})
        n11_cwip = cwip
        r += 1
        ws_n11.cell(row=r, column=1, value="Capital Work in Progress").font = f_bold
        ws_n11.cell(row=r, column=2, value=f"As at {fy_label}").font = f_bold
        ws_n11.cell(row=r, column=3, value=f"As at {prev_fy}").font = f_bold
        for ci in (1, 2, 3):
            ws_n11.cell(row=r, column=ci).fill = fill_hdr
            ws_n11.cell(row=r, column=ci).font = f_hdr
        r += 1
        cwip_open_r = r
        for lbl, k_cy, k_py in [
            ("Opening Balance", "opening_cy", "opening_py"),
            ("Add: Additions during the year", "additions_cy", "additions_py"),
            ("Less: Capitalized during the year", "capitalized_cy", "capitalized_py"),
        ]:
            ws_n11.cell(row=r, column=1, value=lbl).font = f_reg
            c2 = ws_n11.cell(row=r, column=2, value=_num(cwip.get(k_cy)))
            c3 = ws_n11.cell(row=r, column=3, value=_num(cwip.get(k_py)))
            c2.number_format = IND_NUM_FMT
            c3.number_format = IND_NUM_FMT
            r += 1
        c_cwip_tot = ws_n11.cell(row=r, column=1, value="Closing Balance")
        c_cwip_tot.font = f_bold
        c_cwip_tot.fill = fill_tot
        c_cwip_tot.border = b_tot
        for ci, col_l in ((2, "B"), (3, "C")):
            c = ws_n11.cell(row=r, column=ci, value=f"={col_l}{cwip_open_r}+{col_l}{cwip_open_r+1}-{col_l}{cwip_open_r+2}")
            c.font = f_bold
            c.fill = fill_tot
            c.number_format = IND_NUM_FMT
            c.border = b_tot
        n11_cwip_tot_r = r

    # Populate BS Assets Notes in sequential display order
    if ws_assets is not None:
        r = 5
        for _, ok, nobj in asset_notes:
            _, r = _write_note_block(ws_assets, r, nobj["title"], nobj.get("rows") or nobj.get("lines", []), orig_note=ok)

    # Populate P&L Notes in sequential display order
    note_pl_tot_rows: dict[str, int] = {}
    if ws_pl_notes is not None:
        r = 5
        for _, orig_k, nobj in pl_notes:
            tot_r, r = _write_note_block(ws_pl_notes, r, nobj["title"], nobj.get("rows") or nobj.get("lines", []), orig_note=orig_k)
            note_pl_tot_rows[orig_k] = tot_r

    # Populate Statement of P&L with formulas
    pl = fs_result["profit_and_loss"]
    r = 5
    row_map_pl: dict[str, int] = {}
    for item in pl["rows"]:
        lbl = f"{item['code']}. {item['label']}" if item["code"] else item["label"]
        ws_pl.cell(row=r, column=1, value=lbl).font = f_bold if (item.get("is_total") or item.get("is_subtotal") or item.get("is_header")) else f_reg
        ws_pl.cell(row=r, column=2, value=item["note"]).alignment = Alignment(horizontal="center")

        if item.get("is_header"):
            r += 1
            continue

        c_cy = ws_pl.cell(row=r, column=3)
        c_py = ws_pl.cell(row=r, column=4)

        orig_n = str(item.get("orig_note") or "").split("(")[0].strip()
        if orig_n in note_pl_tot_rows and pl_notes_sheet_name:
            c_cy.value = f"='{pl_notes_sheet_name}'!B{note_pl_tot_rows[orig_n]}"
            c_py.value = f"='{pl_notes_sheet_name}'!C{note_pl_tot_rows[orig_n]}"
            if item["code"] == "I":
                row_map_pl["I"] = r
            elif item["code"] == "II":
                row_map_pl["II"] = r
        elif item["code"] == "I":
            row_map_pl["I"] = r
            c_cy.value = _num(item["cy"])
            c_py.value = _num(item["py"])
        elif item["code"] == "II":
            row_map_pl["II"] = r
            c_cy.value = _num(item["cy"])
            c_py.value = _num(item["py"])
        elif item["code"] == "III":
            row_map_pl["III"] = r
            c_cy.value = f"=C{row_map_pl['I']}+C{row_map_pl['II']}"
            c_py.value = f"=D{row_map_pl['I']}+D{row_map_pl['II']}"
        elif item["label"] == "Total Expenses":
            row_map_pl["EXP_END"] = r - 1
            c_cy.value = f"=SUM(C{row_map_pl['III']+2}:C{r-1})"
            c_py.value = f"=SUM(D{row_map_pl['III']+2}:D{r-1})"
            row_map_pl["IV"] = r
        elif item["code"] == "V":
            row_map_pl["V"] = r
            c_cy.value = f"=C{row_map_pl['III']}-C{row_map_pl['IV']}"
            c_py.value = f"=D{row_map_pl['III']}-D{row_map_pl['IV']}"
        elif item["code"] == "VII":
            row_map_pl["VII"] = r
            c_cy.value = f"=C{row_map_pl['V']}-C{r-1}"
            c_py.value = f"=D{row_map_pl['V']}-D{r-1}"
        elif item["code"] == "IX":
            row_map_pl["IX"] = r
            c_cy.value = f"=C{row_map_pl['VII']}-C{r-1}"
            c_py.value = f"=D{row_map_pl['VII']}-D{r-1}"
        elif item["code"] == "XI":
            row_map_pl["XI"] = r
            row_map_pl["PBT"] = r
            c_cy.value = f"=C{row_map_pl['IX']}-C{r-1}"
            c_py.value = f"=D{row_map_pl['IX']}-D{r-1}"
        elif item["code"] == "XIII":
            row_map_pl["XIII"] = r
            c_cy.value = f"=C{row_map_pl['XI']}-SUM(C{row_map_pl['XI']+2}:C{r-1})"
            c_py.value = f"=D{row_map_pl['XI']}-SUM(D{row_map_pl['XI']+2}:D{r-1})"
        elif item["code"] == "XVI":
            row_map_pl["XVI"] = r
            c_cy.value = f"=C{r-2}-C{r-1}"
            c_py.value = f"=D{r-2}-D{r-1}"
        elif item["code"] == "XVII":
            row_map_pl["XVII"] = r
            c_cy.value = f"=C{row_map_pl['XIII']}+C{row_map_pl['XVI']}"
            c_py.value = f"=D{row_map_pl['XIII']}+D{row_map_pl['XVI']}"
        else:
            c_cy.value = _num(item["cy"])
            c_py.value = _num(item["py"])

        if "Depreciation" in item["label"]:
            row_map_pl["DEP"] = r
        elif "Finance Costs" in item["label"]:
            row_map_pl["FIN"] = r

        c_cy.number_format = IND_NUM_FMT
        c_py.number_format = IND_NUM_FMT
        if item.get("is_total") or item.get("is_subtotal"):
            c_cy.font = f_bold
            c_py.font = f_bold
            c_cy.fill = fill_tot
            c_py.fill = fill_tot
            c_cy.border = b_tot
            c_py.border = b_tot
        r += 1

    # Populate Balance Sheet with formula links to Notes & SUM formulas for subtotals & totals
    bs = fs_result["balance_sheet"]
    bs_note_counts: dict[str, int] = {}
    for sec_k in ("owners_funds", "non_current_liabilities", "current_liabilities", "non_current_assets", "current_assets"):
        for it in bs.get(sec_k, []):
            if it.get("is_header") or not _is_nonzero(it.get("cy"), it.get("py")):
                continue
            on = str(it.get("orig_note") or it.get("note") or "").split("(")[0].strip()
            if on:
                bs_note_counts[on] = bs_note_counts.get(on, 0) + 1

    bs_row_map: dict[str, int] = {}
    r = 5

    def _bs_header(text: str):
        nonlocal r
        ws_bs.cell(row=r, column=1, value=text).font = f_bold
        r += 1

    def _bs_items(items: list[dict], total_label: str) -> int:
        nonlocal r
        start_r = r
        pending_header = None
        for it in items:
            if it.get("is_header"):
                pending_header = it
                continue
            if not _is_nonzero(it.get("cy"), it.get("py")):
                continue
            if pending_header is not None:
                ws_bs.cell(row=r, column=1, value=pending_header["label"]).font = f_bold
                ws_bs.cell(row=r, column=2, value=pending_header["note"]).alignment = Alignment(horizontal="center")
                r += 1
                pending_header = None
            ws_bs.cell(row=r, column=1, value=it["label"]).font = f_reg
            ws_bs.cell(row=r, column=2, value=it["note"]).alignment = Alignment(horizontal="center")

            orig_n = str(it.get("orig_note") or it.get("note") or "").strip()
            base_n = orig_n.split("(")[0].strip()
            cls_name = it.get("cls", "")
            cy_val: Any = _num(it["cy"])
            py_val: Any = _num(it["py"])

            if orig_n == "3(a)" and ws_n3 is not None and n3_tot_row is not None:
                cy_val = f"='{ws_n3.title}'!J{n3_tot_row}"
                if n3_py_row is not None:
                    py_val = f"='{ws_n3.title}'!J{n3_py_row}"
            elif cls_name == "Property, Plant and Equipment" and ws_n11 is not None and n11_tang_tot_r is not None:
                if _num(it["cy"]) == _num(n11_sched.get("tangible_totals", {}).get("closing_net_block", 0)):
                    cy_val = f"='{ws_n11.title}'!I{n11_tang_tot_r}"
            elif cls_name == "Intangible Assets" and ws_n11 is not None and n11_intang_tot_r is not None:
                if _num(it["cy"]) == _num(n11_sched.get("intangible_totals", {}).get("closing_net_block", 0)):
                    cy_val = f"='{ws_n11.title}'!I{n11_intang_tot_r}"
            elif cls_name == "Capital Work-in-Progress" and ws_n11 is not None and n11_cwip_tot_r is not None:
                if _num(it["cy"]) == _num(n11_cwip.get("closing_cy", 0)):
                    cy_val = f"='{ws_n11.title}'!B{n11_cwip_tot_r}"
                    py_val = f"='{ws_n11.title}'!C{n11_cwip_tot_r}"
            elif base_n in note_tot_rows and bs_note_counts.get(base_n, 0) == 1:
                n_sheet, n_r = note_tot_rows[base_n]
                cy_val = f"='{n_sheet}'!B{n_r}"
                py_val = f"='{n_sheet}'!C{n_r}"

            c3 = ws_bs.cell(row=r, column=3, value=cy_val)
            c4 = ws_bs.cell(row=r, column=4, value=py_val)
            c3.number_format = IND_NUM_FMT
            c4.number_format = IND_NUM_FMT
            bs_row_map[cls_name or it["label"]] = r
            r += 1
        end_r = r - 1
        ws_bs.cell(row=r, column=1, value=total_label).font = f_bold
        tc3 = ws_bs.cell(row=r, column=3, value=f"=SUM(C{start_r}:C{end_r})" if end_r >= start_r else 0.0)
        tc4 = ws_bs.cell(row=r, column=4, value=f"=SUM(D{start_r}:D{end_r})" if end_r >= start_r else 0.0)
        for c in (tc3, tc4):
            c.font = f_bold
            c.number_format = IND_NUM_FMT
            c.fill = fill_tot
            c.border = b_cell
        tot_r = r
        r += 1
        return tot_r

    _bs_header(f"I. {bs['terminology'].upper()} AND LIABILITIES")
    liab_tot_rows: list[int] = []
    if _is_nonzero(bs["owners_funds_total"]["cy"], bs["owners_funds_total"]["py"]):
        _bs_header(f"1. {bs['terminology']}")
        liab_tot_rows.append(_bs_items(bs["owners_funds"], f"Total {bs['terminology']}"))
    if _is_nonzero(bs["ncl_total"]["cy"], bs["ncl_total"]["py"]):
        _bs_header("2. Non-current Liabilities")
        liab_tot_rows.append(_bs_items(bs["non_current_liabilities"], "Total Non-current Liabilities"))
    if _is_nonzero(bs["cl_total"]["cy"], bs["cl_total"]["py"]):
        _bs_header("3. Current Liabilities")
        liab_tot_rows.append(_bs_items(bs["current_liabilities"], "Total Current Liabilities"))

    fill_grand = PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid")
    ws_bs.cell(row=r, column=1, value="TOTAL").font = f_bold
    for col_i in range(1, 5):
        c = ws_bs.cell(row=r, column=col_i)
        if col_i in (3, 4):
            col_l = "C" if col_i == 3 else "D"
            c.value = "=" + "+".join(f"{col_l}{tr}" for tr in liab_tot_rows) if liab_tot_rows else 0.0
            c.number_format = IND_NUM_FMT
        c.font = f_bold
        c.fill = fill_grand
        c.border = b_tot
    r += 2

    _bs_header("II. ASSETS")
    asset_tot_rows: list[int] = []
    if _is_nonzero(bs["nca_total"]["cy"], bs["nca_total"]["py"]):
        _bs_header("1. Non-current Assets")
        asset_tot_rows.append(_bs_items(bs["non_current_assets"], "Total Non-current Assets"))
    if _is_nonzero(bs["ca_total"]["cy"], bs["ca_total"]["py"]):
        _bs_header("2. Current Assets")
        asset_tot_rows.append(_bs_items(bs["current_assets"], "Total Current Assets"))

    ws_bs.cell(row=r, column=1, value="TOTAL").font = f_bold
    for col_i in range(1, 5):
        c = ws_bs.cell(row=r, column=col_i)
        if col_i in (3, 4):
            col_l = "C" if col_i == 3 else "D"
            c.value = "=" + "+".join(f"{col_l}{tr}" for tr in asset_tot_rows) if asset_tot_rows else 0.0
            c.number_format = IND_NUM_FMT
        c.font = f_bold
        c.fill = fill_grand
        c.border = b_tot

    _fit_one_page(ws_bs)
    _fit_one_page(ws_pl)

    # Cash Flow Statement sheet (formula-linked to P&L, BS, and internal SUMs; zero rows removed, fit to 1 page)
    if ws_cf is not None and cash_flow is not None:
        r = 5
        cf_rows_by_lbl: dict[str, int] = {}
        sec_start = 5

        def _bs_delta_expr(keys: list[str], asset_mode: bool = True) -> str | None:
            terms = []
            for k in keys:
                if k in bs_row_map:
                    br = bs_row_map[k]
                    if asset_mode:
                        terms.append(f"'Balance Sheet'!D{br}-'Balance Sheet'!C{br}")
                    else:
                        terms.append(f"'Balance Sheet'!C{br}-'Balance Sheet'!D{br}")
            return "=" + "+".join(terms) if terms else None

        fill_sec_cf = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
        f_sec_cf = Font(name="Calibri", size=10, bold=True, color="1B2A4A")

        for cr in cash_flow["rows"]:
            is_hdr = bool(cr.get("is_header"))
            is_sub = bool(cr.get("is_subtotal"))
            is_tot = bool(cr.get("is_total"))
            is_b = is_hdr or is_sub or is_tot
            if not is_b and not _is_nonzero(cr.get("cy"), cr.get("py")):
                continue
            lbl = cr["label"]
            c1 = ws_cf.cell(row=r, column=1, value=lbl)
            c1.alignment = Alignment(wrap_text=True, vertical="center")
            if is_hdr:
                for ci in (1, 2, 3):
                    hc = ws_cf.cell(row=r, column=ci)
                    hc.fill = fill_sec_cf
                    hc.border = b_cell
                c1.font = f_sec_cf
                sec_start = r + 1
                r += 1
                continue
            if cr["cy"] is not None:
                cy_v: Any = _num(cr["cy"])
                py_v: Any = _num(cr["py"])

                if lbl == "Profit before Tax" and "PBT" in row_map_pl:
                    cy_v = f"='Statement of P&L'!C{row_map_pl['PBT']}"
                    py_v = f"='Statement of P&L'!D{row_map_pl['PBT']}"
                elif lbl == "Adjustments for: Depreciation and Amortisation" and "DEP" in row_map_pl:
                    cy_v = f"='Statement of P&L'!C{row_map_pl['DEP']}"
                    py_v = f"='Statement of P&L'!D{row_map_pl['DEP']}"
                elif lbl == "Adjustments for: Finance Costs" and "FIN" in row_map_pl:
                    cy_v = f"='Statement of P&L'!C{row_map_pl['FIN']}"
                    py_v = f"='Statement of P&L'!D{row_map_pl['FIN']}"
                elif lbl == "Operating Profit before Working Capital Changes":
                    cy_v = f"=SUM(B{sec_start}:B{r-1})"
                    py_v = f"=SUM(C{sec_start}:C{r-1})"
                elif lbl == "(Increase)/Decrease in Inventories":
                    expr = _bs_delta_expr(["Inventories"], asset_mode=True)
                    if expr:
                        cy_v = expr
                elif lbl == "(Increase)/Decrease in Trade Receivables":
                    expr = _bs_delta_expr(["Trade Receivables"], asset_mode=True)
                    if expr:
                        cy_v = expr
                elif lbl == "(Increase)/Decrease in Other Current Assets & Advances":
                    expr = _bs_delta_expr(["Short-term Loans and Advances", "Other Current Assets"], asset_mode=True)
                    if expr:
                        cy_v = expr
                elif lbl == "Increase/(Decrease) in Trade Payables":
                    expr = _bs_delta_expr(["Trade Payables"], asset_mode=False)
                    if expr:
                        cy_v = expr
                elif lbl == "Increase/(Decrease) in Other Current Liabilities & Provisions":
                    expr = _bs_delta_expr(
                        ["Other Current Liabilities", "Short-term Provisions", "Other Long-term Liabilities", "Long-term Provisions"],
                        asset_mode=False,
                    )
                    if expr:
                        cy_v = expr
                elif lbl == "Cash Generated from Operations":
                    op_r = cf_rows_by_lbl.get("Operating Profit before Working Capital Changes", sec_start)
                    cy_v = f"=SUM(B{op_r}:B{r-1})"
                    py_v = f"=SUM(C{op_r}:C{r-1})"
                elif lbl == "Net Cash from Operating Activities (A)":
                    cg_r = cf_rows_by_lbl.get("Cash Generated from Operations", sec_start)
                    cy_v = f"=SUM(B{cg_r}:B{r-1})"
                    py_v = f"=SUM(C{cg_r}:C{r-1})"
                elif lbl == "Purchase of Property, Plant & Equipment / Intangibles / CWIP":
                    far_add = fs_result.get("far_schedule", {}).get("tangible_totals", {}).get("additions", ZERO) + fs_result.get("far_schedule", {}).get("intangible_totals", {}).get("additions", ZERO)
                    if far_add == ZERO and "Capital Work-in-Progress" in bs_row_map:
                        cwip_r = bs_row_map["Capital Work-in-Progress"]
                        cy_v = f"=-('Balance Sheet'!C{cwip_r}-'Balance Sheet'!D{cwip_r})"
                elif lbl == "(Purchase) / Sale of Investments":
                    expr = _bs_delta_expr(["Non-current Investments", "Current Investments"], asset_mode=True)
                    if expr:
                        cy_v = expr
                elif lbl == "(Increase) / Decrease in Long-term Loans, Advances & Other NCA":
                    expr = _bs_delta_expr(["Long-term Loans and Advances", "Other Non-current Assets"], asset_mode=True)
                    if expr:
                        cy_v = expr
                elif lbl == "Net Cash used in Investing Activities (B)":
                    cy_v = f"=SUM(B{sec_start}:B{r-1})" if r > sec_start else 0.0
                    py_v = f"=SUM(C{sec_start}:C{r-1})" if r > sec_start else 0.0
                elif lbl == "Proceeds / (Repayment) of Borrowings":
                    expr = _bs_delta_expr(["Long-term Borrowings", "Short-term Borrowings"], asset_mode=False)
                    if expr:
                        cy_v = expr
                elif lbl == "Finance Costs Paid" and "Adjustments for: Finance Costs" in cf_rows_by_lbl:
                    fc_r = cf_rows_by_lbl["Adjustments for: Finance Costs"]
                    cy_v = f"=-B{fc_r}"
                    py_v = f"=-C{fc_r}"
                elif lbl == "Net Cash from Financing Activities (C)":
                    cy_v = f"=SUM(B{sec_start}:B{r-1})" if r > sec_start else 0.0
                    py_v = f"=SUM(C{sec_start}:C{r-1})" if r > sec_start else 0.0
                elif lbl == "Net Increase/(Decrease) in Cash & Cash Equivalents (A+B+C)":
                    ra = cf_rows_by_lbl.get("Net Cash from Operating Activities (A)")
                    rb = cf_rows_by_lbl.get("Net Cash used in Investing Activities (B)")
                    rc = cf_rows_by_lbl.get("Net Cash from Financing Activities (C)")
                    if ra and rb and rc:
                        cy_v = f"=B{ra}+B{rb}+B{rc}"
                        py_v = f"=C{ra}+C{rb}+C{rc}"
                elif lbl == "Cash and Cash Equivalents at Beginning of Year" and "Cash and Bank Balances" in bs_row_map:
                    cash_r = bs_row_map["Cash and Bank Balances"]
                    if _num(cr["cy"]) == _num(bs["current_assets"][3]["py"] if len(bs["current_assets"]) > 3 else 0):
                        cy_v = f"='Balance Sheet'!D{cash_r}"
                elif lbl == "Cash and Cash Equivalents at End of Year (Computed)":
                    rn = cf_rows_by_lbl.get("Net Increase/(Decrease) in Cash & Cash Equivalents (A+B+C)")
                    ro = cf_rows_by_lbl.get("Cash and Cash Equivalents at Beginning of Year")
                    if rn and ro:
                        cy_v = f"=B{rn}+B{ro}"
                        py_v = f"=C{rn}+C{ro}"
                elif lbl.startswith("Cash and Bank Balances per Balance Sheet") and "Cash and Bank Balances" in bs_row_map:
                    cash_r = bs_row_map["Cash and Bank Balances"]
                    cy_v = f"='Balance Sheet'!C{cash_r}"
                    py_v = f"='Balance Sheet'!D{cash_r}"

                c2 = ws_cf.cell(row=r, column=2, value=cy_v)
                c3 = ws_cf.cell(row=r, column=3, value=py_v)
                c2.number_format = IND_NUM_FMT
                c3.number_format = IND_NUM_FMT
                is_end_cash = lbl.startswith("Cash and Cash Equivalents at End of Year") or lbl.startswith("Cash and Bank Balances per Balance Sheet")
                for cell in (c1, c2, c3):
                    if is_end_cash:
                        cell.font = f_bold
                        cell.fill = fill_grand
                        cell.border = b_tot
                    elif is_tot:
                        cell.font = f_bold
                        cell.fill = fill_tot
                        cell.border = b_tot
                    elif is_sub:
                        cell.font = f_bold
                        cell.fill = fill_tot
                        cell.border = b_cell
                    else:
                        cell.font = f_reg
                        cell.border = b_cell
            cf_rows_by_lbl[lbl] = r
            r += 1
        _fit_one_page(ws_cf)

    # Helper to append Assessee & Auditor Signature Block matching PDF layout & spacing
    def _append_excel_signatures(ws):
        sr = ws.max_row + 2
        place_str = (auditor.get("place_of_signing", "") if auditor else "") or ""
        aud_date = format_date_dmy((auditor.get("date_of_signing", "") if auditor else "") or "")
        fs_date = format_date_dmy(entity_info.get("date_of_fs", "") or aud_date)

        right_start_col = 3 if ws.max_column >= 4 else 2
        right_end_col = max(right_start_col, ws.max_column)

        # Left Box (Auditor): 4 blank rows between FRN and CA Name
        if auditor and (auditor.get("firm_name") or auditor.get("ca_name")):
            ws.cell(row=sr, column=1, value=f"For {auditor.get('firm_name', '')}").font = f_bold
            ws.cell(row=sr + 1, column=1, value=f"Chartered Accountants (FRN: {auditor.get('frn', '')})").font = f_reg
            ca_row = sr + 6  # 4 blank rows (sr+2..sr+5)
            ws.cell(row=ca_row, column=1, value=auditor.get("ca_name", "")).font = f_bold
            mem_txt = f"{auditor.get('designation', '')} | M. No.: {auditor.get('membership_no', '')}"
            if auditor.get("udin"):
                mem_txt += f" | UDIN: {auditor.get('udin')}"
            ws.cell(row=ca_row + 1, column=1, value=mem_txt).font = f_reg
            ws.cell(row=ca_row + 2, column=1, value=f"Place: {place_str} | Date: {aud_date}").font = f_reg
        else:
            ws.cell(row=sr, column=1, value="Auditor Details: Not Specified / Unaudited").font = f_bold
            ws.cell(row=sr + 6, column=1, value=f"Place: {place_str} | Date: {aud_date}").font = f_reg

        # Right Box (Assessee): left-aligned "For <Entity>", 5 blank rows, then partners + Place/Date
        c_ent = ws.cell(row=sr, column=right_start_col, value=f"For {entity_name}")
        c_ent.font = f_bold
        c_ent.alignment = Alignment(horizontal="left")
        partner_row = sr + 6  # 5 blank rows (sr+1..sr+5)
        if owners_partners:
            if len(owners_partners) <= (right_end_col - right_start_col + 1):
                for idx_p, p in enumerate(owners_partners):
                    col_p = right_start_col + idx_p
                    cp_name = ws.cell(row=partner_row, column=col_p, value=p.get("name", ""))
                    cp_name.font = f_bold
                    cp_name.alignment = Alignment(horizontal="left")
                    cp_des = ws.cell(row=partner_row + 1, column=col_p, value=p.get("designation", "Partner"))
                    cp_des.font = f_reg
                    cp_des.alignment = Alignment(horizontal="left")
            else:
                p_names = ", ".join(p.get("name", "") for p in owners_partners)
                cp_name = ws.cell(row=partner_row, column=right_start_col, value=p_names)
                cp_name.font = f_bold
                cp_name.alignment = Alignment(horizontal="left")
                cp_des = ws.cell(row=partner_row + 1, column=right_start_col, value="Partners")
                cp_des.font = f_reg
                cp_des.alignment = Alignment(horizontal="left")
            ws.cell(row=partner_row + 2, column=right_start_col, value=f"Place: {place_str} | Date: {fs_date}").font = f_reg
        else:
            ws.cell(row=partner_row, column=right_start_col, value="Authorised Signatory").font = f_bold
            ws.cell(row=partner_row + 1, column=right_start_col, value=f"Place: {place_str} | Date: {fs_date}").font = f_reg

    _append_excel_signatures(ws_bs)
    _append_excel_signatures(ws_pl)
    if ws_cf is not None:
        _append_excel_signatures(ws_cf)

    # AS 1 to AS 29 Disclosures sheet (after Notes, before Validation Report & Annexures)
    as_discs = fs_result.get("as_disclosures", [])
    if as_discs:
        ws_as = _init_sheet(
            "AS Disclosures",
            f"ACCOUNTING STANDARDS DISCLOSURES - AS 1 TO AS 29 ({fy_label})",
            ["AS Code", "Accounting Standard", f"FY {fy_label} Disclosure", f"FY {prev_fy} Disclosure", f"FY {fy_label} Amount", f"FY {prev_fy} Amount"],
        )
        r = 5
        for ad in as_discs:
            c1 = ws_as.cell(row=r, column=1, value=ad["as_code"])
            c1.font = f_bold
            c1.alignment = Alignment(horizontal="center", vertical="top")
            c2 = ws_as.cell(row=r, column=2, value=ad["as_name"])
            c2.font = f_reg
            c2.alignment = Alignment(wrap_text=True, vertical="top")
            c3 = ws_as.cell(row=r, column=3, value=ad.get("disclosure_text_cy", ""))
            c3.font = f_reg
            c3.alignment = Alignment(wrap_text=True, vertical="top")
            c4 = ws_as.cell(row=r, column=4, value=ad.get("disclosure_text_py", ""))
            c4.font = f_reg
            c4.alignment = Alignment(wrap_text=True, vertical="top")
            c5 = ws_as.cell(row=r, column=5, value=_num(ad.get("cy_amount", 0)))
            c5.number_format = IND_NUM_FMT
            c6 = ws_as.cell(row=r, column=6, value=_num(ad.get("py_amount", 0)))
            c6.number_format = IND_NUM_FMT
            r += 1

    # Last Notes / AS Disclosures sheet gets signature block too
    note_sheets = [s for s in wb.worksheets if s.title.startswith("Note") or s.title == "AS Disclosures"]
    if note_sheets:
        _append_excel_signatures(note_sheets[-1])

    # Validation Report sheet
    ws_val = _init_sheet("Validation Report", f"VALIDATION & REVIEW REPORT ({fy_label})", ["Code", "Category", "Check Title", "Status", "Message"])
    r = 5
    for v in validation_issues:
        ws_val.cell(row=r, column=1, value=v.get("code", v.get("check_code", "")))
        ws_val.cell(row=r, column=2, value=v["category"])
        ws_val.cell(row=r, column=3, value=v["title"])
        ws_val.cell(row=r, column=4, value=v["status"])
        ws_val.cell(row=r, column=5, value=v["message"])
        r += 1

    # Move Annexures sheet to the very last position (after Validation Report)
    if ws_anx is not None:
        wb.move_sheet(ws_anx, offset=len(wb.worksheets) - wb.index(ws_anx) - 1)

    # Auto-fit column widths across all sheets (preserve custom layout on Notes 1 & 2)
    for ws in wb.worksheets:
        if ws is ws_n1_2:
            continue
        for col in ws.columns:
            max_len = 0
            col_letter = openpyxl.utils.get_column_letter(col[0].column)
            for cell in col:
                val = str(cell.value or "")
                if not val.startswith("="):
                    max_len = max(max_len, min(len(val), 55))
            ws.column_dimensions[col_letter].width = max(16, max_len + 4)

    wb.save(str(output_path))
    return output_path
