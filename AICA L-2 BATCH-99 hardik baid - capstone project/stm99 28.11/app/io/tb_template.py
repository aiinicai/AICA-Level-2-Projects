"""Revised Trial Balance Excel Template Generator & Export-for-Grouping (11-column ICAI format with dependent Note dropdowns)."""
import re
from pathlib import Path
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation
from app.models.enums import ICAI_CLASSIFICATIONS, LEDGER_GROUPS
from app.engine.icai_note_mapper import NOTE_SPECS
from app.utils.decimal_utils import to_decimal

TEMPLATE_COLUMNS = [
    "Name of Ledger",
    "Current Year amount\n(31 March xxxx)",
    "Face Grouping_Current Year",
    "Note Grouping_Current Year",
    "Sub-Note Grouping_Current Year",
    "Annexure Grouping\nCurrent Year",
    "Previous Year amount\n(31 March xxxx)",
    "Face Grouping \nPrevious Year",
    "Note Grouping \nPrevious Year",
    "Sub-Note Grouping  Previous Year",
    "Annexure Grouping\nPrevious Year",
]

# Clean alphabetical Note Grouping options mapped by Note Number (from ICAI Illustrative Format)
CLEAN_NOTE_OPTIONS_BY_NOTE: dict[str, list[str]] = {
    "3(a)": sorted([
        "Capital Introduced/contributed during the year",
        "Interest for the year",
        "Opening Balance",
        "Remuneration for the year",
        "Share of Profit / Loss for the year",
        "Withdrawals during the year",
    ]),
    "3(b)": sorted([
        "Capital Introduced/contributed during the year",
        "Interest for the year",
        "Opening Balance",
        "Remuneration for the year",
        "Share of Profit / Loss for the year",
        "Withdrawals during the year",
    ]),
    "4": sorted([
        "Capital Reserve",
        "Other Reserve (Please specify)",
        "Revaluation Reserve",
        "Undistributed Surplus (Balance from statement of profit and loss)",
    ]),
    "11": sorted([
        "Brands/trademarks",
        "Buildings",
        "Capital work in progress",
        "Computer Software",
        "Copyrights/patents",
        "Freehold land",
        "Furniture & Fixtures",
        "Goodwill",
        "Intangible asset under development",
        "License and franchise",
        "Masthead and publishing title",
        "Mining Rights",
        "Office equipment",
        "Other Intangible Assets",
        "Other Tangible Assets",
        "Plant and Equipment",
        "Recipe/formulae/model/design prototype",
        "Vehicles",
    ]),
    "15": sorted([
        "Finished goods",
        "Loose Tools",
        "Others (Specify nature)",
        "Raw materials",
        "Stock-in-trade",
        "Stores and spares",
        "Work-in-progress",
    ]),
    "21": sorted([
        "Cost of other material consumed",
        "Cost of packing material consumed",
        "Cost of raw material consumed",
        "Purchases of stock-in-trade",
    ]),
    "21A": sorted([
        "Purchases of stock-in-trade",
    ]),
    "22": sorted([
        "Finished goods",
        "Stock-in-trade",
        "Work in progress",
    ]),
    "25": sorted([
        "Depreciation on intangible assets",
        "Depreciation on tangible assets",
    ]),
}


def strip_particular_prefix(text: str) -> str:
    """Remove leading '(a) ', '(i) ', 'A. ', '1. ', '(a.) ' prefixes cleanly."""
    s = text.strip()
    # Strip patterns like "(a) ", "(i) ", "A. ", "B. ", "1. ", "(a.) ", "A. Cash... - (a) "
    s = re.sub(r"^[A-Za-z0-9]+\.\s+", "", s)
    s = re.sub(r"^\([A-Za-z0-9]+\.?\)\s*", "", s)
    # Also strip inner " - (a) " / " - (i) " markers if present
    s = re.sub(r"\s*-\s*\([A-Za-z0-9]+\.?\)\s*", " - ", s)
    return " ".join(s.split()).strip()


def get_clean_note_options_for_face(face_group: str) -> list[str]:
    """Return sorted clean alphabetical Note Grouping options for a given Face Grouping."""
    _, _, note_no, _ = ICAI_CLASSIFICATIONS.get(face_group, ("", "", "", "Dr"))
    if note_no in CLEAN_NOTE_OPTIONS_BY_NOTE:
        return CLEAN_NOTE_OPTIONS_BY_NOTE[note_no]
    if note_no in NOTE_SPECS:
        ordered, _, _ = NOTE_SPECS[note_no]
        cleaned = sorted({strip_particular_prefix(p) for p in ordered if strip_particular_prefix(p)})
        return cleaned
    if note_no == "9":
        return sorted([
            "Total outstanding dues of creditors other than micro, small and medium enterprises",
            "Total outstanding dues of micro, small and medium enterprises",
        ])
    if note_no == "6":
        return sorted([
            "Difference between book depreciation & tax depreciation",
            "Expenses provided but allowable in Income Tax on payment basis",
            "Others (please specify)",
            "Provision for doubtful debts",
        ])
    return [face_group] if face_group and face_group != "Unmapped" else ["Not Applicable"]


def _excel_safe_name(face_group: str) -> str:
    cleaned = face_group
    for ch in (" ", "-", "/", "'", "(", ")", ","):
        cleaned = cleaned.replace(ch, "_")
    return f"FG_{cleaned}"


def _add_reference_sheets_and_validations(wb: openpyxl.Workbook, max_row: int = 1000) -> None:
    ref_face = wb.create_sheet("Face_Groupings")
    ref_face.sheet_state = "hidden"
    for idx, grp in enumerate(LEDGER_GROUPS, start=1):
        ref_face.cell(row=idx, column=1, value=grp)

    ref_notes = wb.create_sheet("Note_By_Face")
    ref_notes.sheet_state = "hidden"
    for col_idx, grp in enumerate(LEDGER_GROUPS, start=1):
        opts = get_clean_note_options_for_face(grp)
        ref_notes.cell(row=1, column=col_idx, value=grp)
        for r_idx, opt in enumerate(opts, start=2):
            ref_notes.cell(row=r_idx, column=col_idx, value=opt)
        col_letter = openpyxl.utils.get_column_letter(col_idx)
        end_row = 1 + len(opts)
        dn = DefinedName(
            name=_excel_safe_name(grp),
            attr_text=f"Note_By_Face!${col_letter}$2:${col_letter}${end_row}",
        )
        wb.defined_names.add(dn)

    ws = wb.active
    dv_face = DataValidation(
        type="list",
        formula1=f"=Face_Groupings!$A$1:$A${len(LEDGER_GROUPS)}",
        allow_blank=True,
    )
    ws.add_data_validation(dv_face)
    dv_face.add(f"C2:C{max_row}")
    dv_face.add(f"H2:H{max_row}")

    # Dependent dropdown per row for Note Grouping_Current Year (Col D -> Col C) and Previous Year (Col I -> Col H)
    for r in range(2, max_row + 1):
        formula_cy = (
            f'=INDIRECT("FG_"&SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(SUBSTITUTE('
            f'C{r}," ","_"),"-","_"),"/","_"),"\'",""),"(",""),")",""),",","_"))'
        )
        dv_cy = DataValidation(type="list", formula1=formula_cy, allow_blank=True)
        dv_cy.errorStyle = "information"
        ws.add_data_validation(dv_cy)
        dv_cy.add(f"D{r}")

        formula_py = (
            f'=INDIRECT("FG_"&SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(SUBSTITUTE('
            f'H{r}," ","_"),"-","_"),"/","_"),"\'",""),"(",""),")",""),",","_"))'
        )
        dv_py = DataValidation(type="list", formula1=formula_py, allow_blank=True)
        dv_py.errorStyle = "information"
        ws.add_data_validation(dv_py)
        dv_py.add(f"I{r}")


def _style_header_row(ws) -> Border:
    header_fill = PatternFill(start_color="1B2A4A", end_color="1B2A4A", fill_type="solid")
    header_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    thin_side = Side(style="thin", color="CBD5E1")
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    widths = [34, 20, 28, 38, 26, 26, 20, 28, 38, 26, 26]
    for col_idx, col_name in enumerate(TEMPLATE_COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=col_name)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = widths[col_idx - 1]
    ws.row_dimensions[1].height = 36
    ws.freeze_panes = "B2"
    return border


def generate_tb_template(output_path: Path) -> Path:
    """Generate a blank Trial Balance Excel template using the revised 11-column format."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Trial_Balance_Template"
    _style_header_row(ws)
    _add_reference_sheets_and_validations(wb, max_row=300)

    wb.save(str(output_path))
    return output_path


def export_tb_for_grouping(
    output_path: Path,
    tb_rows: list[dict],
    mappings: list[dict] | None = None,
) -> Path:
    """
    Export imported Trial Balance (from Tally ODBC or Excel) in the revised 11-column format:
    (+) for debit balances and (-) for credit balances, with dependent Note Grouping dropdowns.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Trial_Balance_For_Grouping"
    border = _style_header_row(ws)

    map_by_tb_id = {m.get("tb_line_id"): m for m in (mappings or []) if m.get("tb_line_id")}
    map_by_name = {m.get("ledger_name"): m for m in (mappings or [])}

    for r_idx, row in enumerate(tb_rows, start=2):
        m = map_by_tb_id.get(row.get("id")) or map_by_name.get(row.get("ledger_name"), {})
        face_cy = m.get("final_classification") or row.get("imported_group") or ""
        if face_cy == "Unmapped":
            face_cy = ""

        cy_amt = float(to_decimal(row.get("cy_debit")) - to_decimal(row.get("cy_credit")))
        py_amt = float(to_decimal(row.get("py_debit")) - to_decimal(row.get("py_credit")))

        note_cy = strip_particular_prefix(m.get("eff_note_grouping_cy") or row.get("note_grouping_cy", ""))
        note_py = strip_particular_prefix(m.get("eff_note_grouping_py") or row.get("note_grouping_py", ""))

        vals = [
            row.get("ledger_name", ""),
            cy_amt,
            face_cy,
            note_cy,
            m.get("eff_sub_note_grouping_cy") or row.get("sub_note_grouping_cy", ""),
            m.get("eff_annexure_grouping_cy") or row.get("annexure_grouping_cy", ""),
            py_amt,
            m.get("eff_face_grouping_py") or row.get("face_grouping_py", "") or face_cy,
            note_py,
            m.get("eff_sub_note_grouping_py") or row.get("sub_note_grouping_py", ""),
            m.get("eff_annexure_grouping_py") or row.get("annexure_grouping_py", ""),
        ]
        for c_idx, v in enumerate(vals, start=1):
            c = ws.cell(row=r_idx, column=c_idx, value=v)
            c.border = border
            if c_idx in (2, 7):
                c.number_format = "#,##,##0.00;(#,##,##0.00);\"0.00\""

    _add_reference_sheets_and_validations(wb, max_row=max(len(tb_rows) + 100, 300))
    wb.save(str(output_path))
    return output_path
