"""Inbuilt Excel Trial Balance Template Generator (Section 6A)."""
from pathlib import Path
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.worksheet.datavalidation import DataValidation
from app.models.enums import LEDGER_GROUPS

TEMPLATE_COLUMNS = [
    "Ledger Code",
    "Ledger Name",
    "Ledger Group",
    "Sub-Group",
    "Financial Statement Classification",
    "Note Number",
    "Detailed Note Classification",
    "Debit Balance - Current Year",
    "Credit Balance - Current Year",
    "Debit Balance - Previous Year",
    "Credit Balance - Previous Year",
    "Opening Balance",
    "Closing Balance",
    "Current / Non-current",
    "Secured / Unsecured",
    "Related Party",
    "MSME Classification",
    "Remarks",
]


def generate_tb_template(output_path: Path) -> Path:
    """Generate a formatted Excel Trial Balance template with ICAI dropdown validations."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Trial_Balance_Template"

    # Reference sheet for dropdown lists
    ref_ws = wb.create_sheet("ICAI_Classifications")
    ref_ws.sheet_state = "hidden"
    for idx, grp in enumerate(LEDGER_GROUPS, start=1):
        ref_ws.cell(row=idx, column=1, value=grp)

    header_fill = PatternFill(start_color="1B2A4A", end_color="1B2A4A", fill_type="solid")
    header_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    thin_side = Side(style="thin", color="CBD5E1")
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    for col_idx, col_name in enumerate(TEMPLATE_COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=col_name)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = 22 if col_idx in (2, 3, 5, 7) else 16

    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "C2"

    # Data Validations
    dv_cls = DataValidation(
        type="list",
        formula1=f"=ICAI_Classifications!$A$1:$A${len(LEDGER_GROUPS)}",
        allow_blank=True,
    )
    ws.add_data_validation(dv_cls)
    dv_cls.add("E2:E1000")

    dv_cnc = DataValidation(type="list", formula1='"Current,Non-current,Not Applicable"', allow_blank=True)
    ws.add_data_validation(dv_cnc)
    dv_cnc.add("N2:N1000")

    dv_sec = DataValidation(type="list", formula1='"Secured,Unsecured,Not Applicable"', allow_blank=True)
    ws.add_data_validation(dv_sec)
    dv_sec.add("O2:O1000")

    dv_rp = DataValidation(type="list", formula1='"Yes,No"', allow_blank=True)
    ws.add_data_validation(dv_rp)
    dv_rp.add("P2:P1000")

    dv_msme = DataValidation(type="list", formula1='"MSME,Non-MSME,Not Applicable"', allow_blank=True)
    ws.add_data_validation(dv_msme)
    dv_msme.add("Q2:Q1000")

    wb.save(str(output_path))
    return output_path
