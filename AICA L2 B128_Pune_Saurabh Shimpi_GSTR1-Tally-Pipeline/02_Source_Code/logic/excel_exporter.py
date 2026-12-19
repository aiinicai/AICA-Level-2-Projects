"""Excel (.xlsx) Export Builder for Review Grid Invoices & GSTR-1 Summary."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .models import InvoiceRecord


def export_invoices_to_excel(
    invoices: Iterable[InvoiceRecord],
    client: dict[str, Any],
    output_path: Path | str,
    filter_summary: str = "",
) -> tuple[Path, int]:
    """Export Review Grid invoices + Summary/HSN sheets into a formatted .xlsx file."""
    inv_list = list(invoices)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    ws = wb.active
    ws.title = "Review Grid Invoices"

    headers = [
        "Approved",
        "Status",
        "Duplicate",
        "GSTR-1 Table",
        "Source File",
        "Format Classified",
        "Invoice No",
        "Invoice Date",
        "Party Name",
        "Recipient GSTIN",
        "POS Code",
        "POS State",
        "Supply Type",
        "Taxable Value",
        "CGST",
        "SGST",
        "IGST",
        "Cess",
        "Round Off",
        "Invoice Total",
        "Party Ledger",
        "Sales Ledger",
        "CGST Ledger",
        "SGST Ledger",
        "IGST Ledger",
        "HSN / SAC",
        "Items Count",
        "Extraction Method",
        "Confidence %",
        "Issues / Notes",
    ]

    hdr_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    hdr_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    num_fmt = "#,##0.00"
    err_fill = PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid")
    warn_fill = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")

    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = hdr_fill
        cell.font = hdr_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    amt_cols = {14, 15, 16, 17, 18, 19, 20}
    for row_idx, inv in enumerate(inv_list, start=2):
        hsn_list = ", ".join(sorted({i.hsn_sac for i in inv.line_items if i.hsn_sac}))
        issues_txt = "; ".join(f"[{e['severity']}] {e['code']}: {e['message']}" for e in inv.validation_errors)
        dup_txt = inv.duplicate_decision if inv.is_duplicate or inv.duplicate_decision != "NONE" else "Unique"
        row_vals = [
            "Yes" if inv.approved_for_export else "No",
            inv.validation_status,
            dup_txt,
            inv.gstr1_table,
            inv.source_file,
            inv.format_name or "-",
            inv.invoice_number,
            inv.invoice_date,
            inv.recipient_name,
            inv.recipient_gstin or "Unregistered",
            inv.place_of_supply_code,
            inv.place_of_supply_name,
            inv.supply_type,
            float(inv.taxable_value),
            float(inv.cgst_amount),
            float(inv.sgst_amount),
            float(inv.igst_amount),
            float(inv.cess_amount),
            float(inv.round_off),
            float(inv.invoice_total),
            inv.party_ledger,
            inv.sales_ledger,
            inv.cgst_ledger or "",
            inv.sgst_ledger or "",
            inv.igst_ledger or "",
            hsn_list,
            len(inv.line_items),
            inv.extraction_method,
            round(float(inv.extraction_confidence) * 100.0, 1),
            issues_txt,
        ]
        ws.append(row_vals)
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            if col_idx in amt_cols:
                cell.number_format = num_fmt
                cell.alignment = Alignment(horizontal="right", vertical="center")
            if inv.validation_status == "ERROR":
                cell.fill = err_fill
            elif inv.validation_status == "WARNING":
                cell.fill = warn_fill

    if inv_list:
        tot_row = len(inv_list) + 2
        ws.cell(row=tot_row, column=1, value="TOTAL").font = Font(bold=True)
        for col_idx in amt_cols:
            col_ltr = get_column_letter(col_idx)
            c = ws.cell(row=tot_row, column=col_idx, value=f"=SUM({col_ltr}2:{col_ltr}{len(inv_list) + 1})")
            c.font = Font(bold=True)
            c.number_format = num_fmt

    last_col_ltr = get_column_letter(len(headers))
    ws.auto_filter.ref = f"A1:{last_col_ltr}{max(1, len(inv_list) + 1)}"
    ws.freeze_panes = "A2"

    for col_idx in range(1, len(headers) + 1):
        max_len = len(headers[col_idx - 1])
        for row_idx in range(2, min(len(inv_list) + 2, 200)):
            val = ws.cell(row=row_idx, column=col_idx).value
            if val is not None:
                max_len = max(max_len, len(str(val)))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(45, max(11, max_len + 3))

    # Sheet 2: Summary & HSN Breakdown
    ws2 = wb.create_sheet("Summary & GSTR-1")
    ws2.append(["Field", "Value"])
    ws2["A1"].fill = hdr_fill
    ws2["B1"].fill = hdr_fill
    ws2["A1"].font = hdr_font
    ws2["B1"].font = hdr_font
    summary_rows = [
        ("Company Name", client.get("legal_name", "")),
        ("Supplier GSTIN", client.get("gstin", "")),
        ("Export Scope", filter_summary or "All Working Invoices"),
        ("Total Invoices Exported", len(inv_list)),
        ("Valid Invoices", sum(1 for i in inv_list if i.validation_status == "VALID")),
        ("Warnings (Review)", sum(1 for i in inv_list if i.validation_status == "WARNING")),
        ("Errors", sum(1 for i in inv_list if i.validation_status == "ERROR")),
        ("Total Taxable Value", round(sum(i.taxable_value for i in inv_list), 2)),
        ("Total CGST", round(sum(i.cgst_amount for i in inv_list), 2)),
        ("Total SGST", round(sum(i.sgst_amount for i in inv_list), 2)),
        ("Total IGST", round(sum(i.igst_amount for i in inv_list), 2)),
        ("Grand Invoice Total", round(sum(i.invoice_total for i in inv_list), 2)),
    ]
    for k, v in summary_rows:
        ws2.append([k, v])
    ws2.column_dimensions["A"].width = 28
    ws2.column_dimensions["B"].width = 42

    wb.save(str(out))
    return out, len(inv_list)
