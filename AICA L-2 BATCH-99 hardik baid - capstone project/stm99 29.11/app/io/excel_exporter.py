"""Formula-driven OpenPyXL Excel Exporter matching ICAI Illustrative Workbook (Section 19)."""
from decimal import Decimal
from pathlib import Path
from typing import Any
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from app.utils.decimal_utils import UNIT_DIVISORS, UNIT_LABELS, to_decimal, ZERO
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
    double = Side(style="double", color="1B2A4A")
    b_cell = Border(left=thin, right=thin, top=thin, bottom=thin)
    b_tot = Border(top=thin, bottom=double, left=thin, right=thin)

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
    ws_bs = _init_sheet("Balance Sheet", f"BALANCE SHEET AS AT {fy_info.get('end_date', '')}", ["Particulars", "Note No.", f"As at {fy_label}", f"As at {prev_fy}"])
    ws_pl = _init_sheet("Statement of P&L", f"STATEMENT OF PROFIT AND LOSS FOR THE YEAR ENDED {fy_info.get('end_date', '')}", ["Particulars", "Note No.", f"FY {fy_label}", f"FY {prev_fy}"])

    cf_enabled = bool(cash_flow and cash_flow.get("is_applicable") and not cash_flow.get("exemption_availed"))
    ws_cf = _init_sheet("Cash Flow Statement", f"CASH FLOW STATEMENT ({fy_label})", ["Particulars", f"FY {fy_label}", f"FY {prev_fy}"]) if cf_enabled else None

    ws_n1_3 = _init_sheet("Note 1 to 3", f"NOTES 1 TO 3 ({fy_label})", ["Particulars", f"FY {fy_label}", f"FY {prev_fy}"])
    ws_n4_6 = _init_sheet("Notes to BS 4 to 6", f"NOTES 4 TO 6 ({fy_label})", ["Particulars", f"FY {fy_label}", f"FY {prev_fy}"])
    ws_n7_10 = _init_sheet("Notes to BS 7 to 10", f"NOTES 7 TO 10 ({fy_label})", ["Particulars", f"FY {fy_label}", f"FY {prev_fy}"])
    ws_n11 = _init_sheet("Notes to BS 11", f"NOTE 11 - PPE & INTANGIBLES ({fy_label})", ["Asset Class", "Open GB", "Additions", "Disposals", "Close GB", "Open Dep", "CY Dep", "Close Dep", "Net Block"])
    ws_n12_18 = _init_sheet("Notes to BS 12 to 18", f"NOTES 12 TO 18 ({fy_label})", ["Particulars", f"FY {fy_label}", f"FY {prev_fy}"])
    ws_n19_26 = _init_sheet("Notes to P&L 19 to 26", f"NOTES 19 TO 26 ({fy_label})", ["Particulars", f"FY {fy_label}", f"FY {prev_fy}"])

    # Helper to populate simple note sheets and return total row coordinates
    def _write_note_block(ws, start_row: int, title: str, lines: list[dict], fallback_cy: Decimal = Decimal("0.00"), fallback_py: Decimal = Decimal("0.00")) -> tuple[int, int]:
        ws.cell(row=start_row, column=1, value=title).font = f_bold
        r = start_row + 1
        first_data = r
        if lines:
            for ln in lines:
                lbl_txt = strip_note_prefix(ln.get("label")) if ln.get("label") else ln.get("ledger_name", "")
                c1 = ws.cell(row=r, column=1, value=lbl_txt)
                c1.font = f_reg
                c1.alignment = Alignment(wrap_text=True, vertical="center")
                c2 = ws.cell(row=r, column=2, value=_num(ln["cy"]))
                c3 = ws.cell(row=r, column=3, value=_num(ln["py"]))
                c2.number_format = IND_NUM_FMT
                c3.number_format = IND_NUM_FMT
                r += 1
            last_data = r - 1
            ws.cell(row=r, column=1, value="Total").font = f_bold
            tc2 = ws.cell(row=r, column=2, value=f"=SUM(B{first_data}:B{last_data})")
            tc3 = ws.cell(row=r, column=3, value=f"=SUM(C{first_data}:C{last_data})")
        else:
            ws.cell(row=r, column=1, value="Nil / Direct").font = f_reg
            c2 = ws.cell(row=r, column=2, value=_num(fallback_cy))
            c3 = ws.cell(row=r, column=3, value=_num(fallback_py))
            c2.number_format = IND_NUM_FMT
            c3.number_format = IND_NUM_FMT
            r += 1
            ws.cell(row=r, column=1, value="Total").font = f_bold
            tc2 = ws.cell(row=r, column=2, value=f"=B{r-1}")
            tc3 = ws.cell(row=r, column=3, value=f"=C{r-1}")
        tc2.font = f_bold
        tc3.font = f_bold
        tc2.number_format = IND_NUM_FMT
        tc3.number_format = IND_NUM_FMT
        tc2.border = b_tot
        tc3.border = b_tot
        return r, r + 2

    notes = fs_result["notes"]

    # Populate Notes 1 to 3 (skip blank notes)
    r = 5
    n1 = notes["1"]
    ws_n1_3.cell(row=r, column=1, value=n1["title"]).font = f_bold
    r += 1
    n1_lines = [
        f"Entity: {n1.get('entity_name', '')} ({n1.get('entity_type', '')})",
    ]
    if n1.get("principal_activity"):
        n1_lines.append(f"Principal Activity: {n1['principal_activity']}")
    if n1.get("address"):
        n1_lines.append(f"Address: {n1['address']}")
    if n1.get("narrative"):
        for para_line in str(n1["narrative"]).splitlines():
            if para_line.strip():
                n1_lines.append(para_line.strip())
    for line_txt in n1_lines:
        c = ws_n1_3.cell(row=r, column=1, value=line_txt)
        c.font = f_reg
        c.alignment = Alignment(wrap_text=True, vertical="top")
        r += 1
    r += 1
    ws_n1_3.cell(row=r, column=1, value=notes["2"]["title"]).font = f_bold
    r += 1
    for pol in notes["2"]["policies"]:
        c = ws_n1_3.cell(row=r, column=1, value=f"{pol['heading']}: {pol['policy_text']}")
        c.font = f_reg
        c.alignment = Alignment(wrap_text=True, vertical="top")
        r += 1
    if notes["2"].get("msme_note"):
        c = ws_n1_3.cell(row=r, column=1, value=f"MSME Status: {notes['2']['msme_note']}")
        c.font = f_reg
        c.alignment = Alignment(wrap_text=True, vertical="top")
        r += 1
    r += 1
    if not notes["3"].get("is_blank"):
        partners_n3 = notes["3"].get("partners", [])
        if partners_n3:
            ws_n1_3.cell(row=r, column=1, value=f"{notes['3']['title']} — 3a Owners'/Partners' Capital Account").font = f_bold
            r += 1
            n3_headers = [
                "Sr. No.", "Name of Partner/ Proprietor/ Owner", "Share of profit/ (loss) (%)",
                f"As at {fy_info.get('start_date', '1st April 20XX')} (Opening Balance)",
                "Capital Introduced/contributed during the year",
                "Remuneration for the year", "Interest for the year",
                "Withdrawals during the year", "Share of Profit / Loss for the year",
                f"As at {fy_info.get('end_date', '31st March 20XX')} (Closing Balance)",
            ]
            for ci, h in enumerate(n3_headers, start=1):
                c = ws_n1_3.cell(row=r, column=ci, value=h)
                c.font = f_hdr
                c.fill = fill_hdr
                c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                c.border = b_cell
            r += 1
            start_p = r
            for idx_p, p in enumerate(partners_n3, start=1):
                ws_n1_3.cell(row=r, column=1, value=p.get("serial_no", idx_p)).alignment = Alignment(horizontal="center")
                ws_n1_3.cell(row=r, column=2, value=p["name"])
                ws_n1_3.cell(row=r, column=3, value=float(to_decimal(p["psr_percent"]))).number_format = "0.00"
                ws_n1_3.cell(row=r, column=4, value=_num(p["capital_opening"])).number_format = IND_NUM_FMT
                ws_n1_3.cell(row=r, column=5, value=_num(p["capital_introduced"])).number_format = IND_NUM_FMT
                ws_n1_3.cell(row=r, column=6, value=_num(p["remuneration"])).number_format = IND_NUM_FMT
                ws_n1_3.cell(row=r, column=7, value=_num(p["interest_on_capital"])).number_format = IND_NUM_FMT
                ws_n1_3.cell(row=r, column=8, value=_num(p["withdrawals"])).number_format = IND_NUM_FMT
                ws_n1_3.cell(row=r, column=9, value=_num(p["share_of_profit"])).number_format = IND_NUM_FMT
                c_cl = ws_n1_3.cell(row=r, column=10, value=f"=D{r}+E{r}+F{r}+G{r}-H{r}+I{r}")
                c_cl.number_format = IND_NUM_FMT
                r += 1
            end_p = r - 1
            ws_n1_3.cell(row=r, column=2, value="Total").font = f_bold
            for ci in range(4, 11):
                col_l = openpyxl.utils.get_column_letter(ci)
                c = ws_n1_3.cell(row=r, column=ci, value=f"=SUM({col_l}{start_p}:{col_l}{end_p})")
                c.font = f_bold
                c.number_format = IND_NUM_FMT
                c.border = b_tot
            r += 1
            ws_n1_3.cell(row=r, column=2, value="Previous Year (PY)").font = f_bold
            py_tot = sum((to_decimal(p.get("prev_capital_closing")) for p in partners_n3), Decimal("0.00"))
            c_py_tot = ws_n1_3.cell(row=r, column=10, value=_num(py_tot))
            c_py_tot.font = f_bold
            c_py_tot.number_format = IND_NUM_FMT
            r += 2
        else:
            if notes["3"]["lines_3a"]:
                _, r = _write_note_block(ws_n1_3, r, f"{notes['3']['title']} - Capital Account", notes["3"]["lines_3a"])
            if notes["3"]["lines_3b"]:
                _, r = _write_note_block(ws_n1_3, r, f"{notes['3']['title']} - Current Account", notes["3"]["lines_3b"])

    # Populate Notes 4 to 6 (skip blank notes, use ICAI particulars)
    r = 5
    if not notes["4"].get("is_blank"):
        _, r = _write_note_block(ws_n4_6, r, notes["4"]["title"], notes["4"]["rows"])
    if not notes["5"].get("is_blank"):
        _, r = _write_note_block(ws_n4_6, r, notes["5"]["title"], notes["5"].get("rows") or notes["5"]["lines"])
    if not notes["6"].get("is_blank"):
        _, r = _write_note_block(ws_n4_6, r, notes["6"]["title"], notes["6"].get("rows") or notes["6"]["lines"])
    if r == 5:
        wb.remove(ws_n4_6)

    # Populate Notes 7 to 10 (skip blank notes, use ICAI particulars)
    r = 5
    for nk in ("7", "8", "9", "10"):
        if not notes[nk].get("is_blank"):
            _, r = _write_note_block(ws_n7_10, r, notes[nk]["title"], notes[nk].get("rows") or notes[nk]["lines"])
    if r == 5:
        wb.remove(ws_n7_10)

    # Populate Note 11 (skip if blank)
    if notes["11"].get("is_blank"):
        wb.remove(ws_n11)
    else:
        r = 5
        sched = notes["11"]["schedule"]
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
                r += 1
            if r > start_d:
                ws_n11.cell(row=r, column=1, value=f"Total {sec_title}").font = f_bold
                for col_i in range(2, 10):
                    col_l = openpyxl.utils.get_column_letter(col_i)
                    c = ws_n11.cell(row=r, column=col_i, value=f"=SUM({col_l}{start_d}:{col_l}{r-1})")
                    c.font = f_bold
                    c.number_format = IND_NUM_FMT
                    c.border = b_tot
                r += 2

        # Capital Work in Progress table below PPE table (Note 11)
        cwip = notes["11"].get("cwip_schedule", {})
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
        ws_n11.cell(row=r, column=1, value="Closing Balance").font = f_bold
        for ci, col_l in ((2, "B"), (3, "C")):
            c = ws_n11.cell(row=r, column=ci, value=f"={col_l}{cwip_open_r}+{col_l}{cwip_open_r+1}-{col_l}{cwip_open_r+2}")
            c.font = f_bold
            c.number_format = IND_NUM_FMT
            c.border = b_tot

    # Populate Notes 12 to 18 (skip blank notes, use ICAI particulars)
    r = 5
    for nk in ("12", "13", "14", "15", "16", "17", "18"):
        if not notes[nk].get("is_blank"):
            _, r = _write_note_block(ws_n12_18, r, notes[nk]["title"], notes[nk].get("rows") or notes[nk]["lines"])
    if r == 5:
        wb.remove(ws_n12_18)

    # Populate Notes 19 to 26 (skip blank notes, use ICAI particulars)
    r = 5
    note_pl_tot_rows: dict[str, int] = {}
    for nk in ("19", "20", "21", "22", "23", "24", "25", "26"):
        if not notes[nk].get("is_blank"):
            tot_r, r = _write_note_block(ws_n19_26, r, notes[nk]["title"], notes[nk].get("rows") or notes[nk]["lines"])
            note_pl_tot_rows[nk] = tot_r
    if r == 5:
        wb.remove(ws_n19_26)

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

        if item["code"] == "I" and "19" in note_pl_tot_rows:
            row_map_pl["I"] = r
            c_cy.value = f"='Notes to P&L 19 to 26'!B{note_pl_tot_rows['19']}"
            c_py.value = f"='Notes to P&L 19 to 26'!C{note_pl_tot_rows['19']}"
        elif item["code"] == "I":
            row_map_pl["I"] = r
            c_cy.value = _num(item["cy"])
            c_py.value = _num(item["py"])
        elif item["code"] == "II" and "20" in note_pl_tot_rows:
            row_map_pl["II"] = r
            c_cy.value = f"='Notes to P&L 19 to 26'!B{note_pl_tot_rows['20']}"
            c_py.value = f"='Notes to P&L 19 to 26'!C{note_pl_tot_rows['20']}"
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

    # Populate Balance Sheet with SUM formulas for subtotals & totals (zero rows removed, fit to 1 page)
    bs = fs_result["balance_sheet"]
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
            c3 = ws_bs.cell(row=r, column=3, value=_num(it["cy"]))
            c4 = ws_bs.cell(row=r, column=4, value=_num(it["py"]))
            c3.number_format = IND_NUM_FMT
            c4.number_format = IND_NUM_FMT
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

    ws_bs.cell(row=r, column=1, value="TOTAL").font = f_bold
    for col_i, col_l in ((3, "C"), (4, "D")):
        expr = "=" + "+".join(f"{col_l}{tr}" for tr in liab_tot_rows) if liab_tot_rows else 0.0
        c = ws_bs.cell(row=r, column=col_i, value=expr)
        c.font = f_bold
        c.number_format = IND_NUM_FMT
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
    for col_i, col_l in ((3, "C"), (4, "D")):
        expr = "=" + "+".join(f"{col_l}{tr}" for tr in asset_tot_rows) if asset_tot_rows else 0.0
        c = ws_bs.cell(row=r, column=col_i, value=expr)
        c.font = f_bold
        c.number_format = IND_NUM_FMT
        c.border = b_tot

    _fit_one_page(ws_bs)
    _fit_one_page(ws_pl)

    # Cash Flow Statement sheet (zero rows removed, fit to 1 page, right after Statement of P&L)
    if ws_cf is not None and cash_flow is not None:
        r = 5
        for cr in cash_flow["rows"]:
            is_b = bool(cr.get("is_header") or cr.get("is_subtotal") or cr.get("is_total"))
            if not is_b and not _is_nonzero(cr.get("cy"), cr.get("py")):
                continue
            ws_cf.cell(row=r, column=1, value=cr["label"]).font = f_bold if is_b else f_reg
            if cr["cy"] is not None:
                c2 = ws_cf.cell(row=r, column=2, value=_num(cr["cy"]))
                c3 = ws_cf.cell(row=r, column=3, value=_num(cr["py"]))
                c2.number_format = IND_NUM_FMT
                c3.number_format = IND_NUM_FMT
            r += 1
        _fit_one_page(ws_cf)

    # Helper to append Assessee & Auditor Signature Block matching PDF layout & spacing
    def _append_excel_signatures(ws):
        sr = ws.max_row + 2
        place_str = (auditor.get("place_of_signing", "") if auditor else "") or ""
        aud_date = (auditor.get("date_of_signing", "") if auditor else "") or ""
        fs_date = entity_info.get("date_of_fs", "") or aud_date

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
    # Last Notes sheet gets signature block too
    note_sheets = [s for s in wb.worksheets if s.title.startswith("Note")]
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

    # Annexures sheet at the very last (separate from Notes to Accounts)
    annexures = fs_result.get("annexures", [])
    if annexures:
        ws_anx = _init_sheet("Annexures", f"ANNEXURES TO FINANCIAL STATEMENTS ({fy_label})", ["Ledger / Particulars", f"FY {fy_label}", f"FY {prev_fy}"])
        r = 5
        for anx in annexures:
            _, r = _write_note_block(ws_anx, r, anx["title"], anx["lines"])

    # Auto-fit column widths across all sheets
    for ws in wb.worksheets:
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
