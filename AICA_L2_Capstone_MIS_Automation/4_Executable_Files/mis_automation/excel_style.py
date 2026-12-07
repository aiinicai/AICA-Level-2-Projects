"""Shared openpyxl styling helpers - one visual identity for every workbook."""
from __future__ import annotations

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.workbook.defined_name import DefinedName

from . import config as C

FONT = "Arial"
NUM = '#,##0;(#,##0);"-"'
NUM1 = '#,##0.0;(#,##0.0);"-"'
PCT = '0.0%;(0.0%);"-"'
PP = '0.0%;(0.0%);"-"'
MULT = '0.00"x"'
DAYS = '0" d"'

thin = Side(style="thin", color="B8C4CC")
med = Side(style="medium", color=C.NAVY)


def font(bold=False, color=C.INK, size=10, italic=False):
    return Font(name=FONT, bold=bold, color=color, size=size, italic=italic)


def fill(hex_):
    return PatternFill("solid", fgColor=hex_)


def setw(ws, widths: dict):
    for col, w in widths.items():
        ws.column_dimensions[col].width = w


def title_block(ws, title, subtitle, width_cols="A:L", row=1):
    ws.sheet_view.showGridLines = False
    ws.cell(row=row, column=1, value=title).font = font(True, C.NAVY, 16)
    ws.cell(row=row + 1, column=1, value=subtitle).font = font(False, C.MID, 10, True)
    ws.row_dimensions[row].height = 26


def header_row(ws, row, first_col, last_col, height=22):
    for c in range(first_col, last_col + 1):
        cell = ws.cell(row=row, column=c)
        cell.font = font(True, "FFFFFF", 10)
        cell.fill = fill(C.NAVY)
        cell.alignment = Alignment(horizontal="center" if c > first_col else "left", vertical="center", wrap_text=True)
    ws.row_dimensions[row].height = height


def add_name(wb, name, ref):
    dn = DefinedName(name, attr_text=ref)
    try:
        wb.defined_names[name] = dn
    except TypeError:          # older openpyxl
        wb.defined_names.append(dn)


def box(ws, rng, color=None):
    side = Side(style="thin", color=color or "B8C4CC")
    for row in ws[rng]:
        for c in row:
            c.border = Border(left=side, right=side, top=side, bottom=side)
