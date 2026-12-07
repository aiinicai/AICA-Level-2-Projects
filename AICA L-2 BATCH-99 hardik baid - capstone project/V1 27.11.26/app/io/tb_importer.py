"""Trial Balance Importer (XLSX, XLS, CSV) with column mapping and validation (Section 6C)."""
from decimal import Decimal
from pathlib import Path
from typing import Any
import pandas as pd
from app.utils.decimal_utils import ZERO, to_decimal


STANDARD_FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "ledger_code": ("ledger code", "code", "account code", "acc code"),
    "ledger_name": ("ledger name", "particulars", "account name", "ledger", "account"),
    "imported_group": ("ledger group", "group", "parent group", "financial statement classification"),
    "sub_group": ("sub-group", "sub group", "subgroup", "detailed note classification"),
    "cy_debit": ("debit balance - current year", "cy debit", "debit", "dr", "debit amount", "current year debit"),
    "cy_credit": ("credit balance - current year", "cy credit", "credit", "cr", "credit amount", "current year credit"),
    "py_debit": ("debit balance - previous year", "py debit", "previous year debit", "prev debit"),
    "py_credit": ("credit balance - previous year", "py credit", "previous year credit", "prev credit"),
    "opening_balance": ("opening balance", "opening"),
    "closing_balance": ("closing balance", "closing"),
    "current_non_current": ("current / non-current", "current/non-current"),
    "secured_unsecured": ("secured / unsecured", "secured/unsecured"),
    "related_party": ("related party",),
    "msme_classification": ("msme classification", "msme"),
    "remarks": ("remarks", "narration"),
}


def read_tb_file(file_path: Path) -> pd.DataFrame:
    """Read XLSX, XLS, or CSV into a clean DataFrame."""
    p = Path(file_path)
    ext = p.suffix.lower()
    if ext == ".csv":
        df = pd.read_csv(p, dtype=str, keep_default_na=False)
    elif ext in (".xlsx", ".xlsm", ".xls"):
        df = pd.read_excel(p, dtype=str, keep_default_na=False)
    else:
        raise ValueError(f"Unsupported file format: {ext}")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def auto_detect_columns(columns: list[str]) -> dict[str, str]:
    """Map internal field names to detected file column headers."""
    lower_map = {c.lower().strip(): c for c in columns}
    detected: dict[str, str] = {}
    for field, aliases in STANDARD_FIELD_ALIASES.items():
        for alias in aliases:
            if alias in lower_map:
                detected[field] = lower_map[alias]
                break
    return detected


def parse_and_validate_tb(
    df: pd.DataFrame,
    col_map: dict[str, str],
) -> dict[str, Any]:
    """
    Parse rows using col_map and validate per Section 6C:
    blank names, duplicate codes, invalid numbers, negative balances, CY/PY tally.
    """
    rows: list[dict[str, Any]] = []
    errors: list[str] = []
    warnings: list[str] = []
    seen_codes: set[str] = set()

    cy_dr_total = ZERO
    cy_cr_total = ZERO
    py_dr_total = ZERO
    py_cr_total = ZERO

    name_col = col_map.get("ledger_name", "")
    if not name_col or name_col not in df.columns:
        return {
            "rows": [],
            "errors": ["Ledger Name column is not mapped."],
            "warnings": [],
            "cy_debit_total": ZERO,
            "cy_credit_total": ZERO,
            "py_debit_total": ZERO,
            "py_credit_total": ZERO,
            "cy_diff": ZERO,
            "py_diff": ZERO,
        }

    def _cell(rec: pd.Series, field: str) -> str:
        col = col_map.get(field, "")
        if col and col in df.columns:
            return str(rec[col]).strip()
        return ""

    for idx, rec in df.iterrows():
        row_num = int(idx) + 2
        lname = _cell(rec, "ledger_name")
        lcode = _cell(rec, "ledger_code")

        # Skip completely empty trailing rows
        raw_cy_dr = _cell(rec, "cy_debit")
        raw_cy_cr = _cell(rec, "cy_credit")
        if not lname and not raw_cy_dr and not raw_cy_cr:
            continue

        if not lname:
            errors.append(f"Row {row_num}: Blank ledger name.")
            continue

        if lcode:
            if lcode in seen_codes:
                errors.append(f"Row {row_num}: Duplicate ledger code '{lcode}'.")
            seen_codes.add(lcode)

        cy_dr = to_decimal(raw_cy_dr)
        cy_cr = to_decimal(raw_cy_cr)
        py_dr = to_decimal(_cell(rec, "py_debit"))
        py_cr = to_decimal(_cell(rec, "py_credit"))

        if cy_dr < ZERO or cy_cr < ZERO or py_dr < ZERO or py_cr < ZERO:
            warnings.append(f"Row {row_num} ({lname}): Negative balance detected.")

        if cy_dr > ZERO and cy_cr > ZERO:
            warnings.append(f"Row {row_num} ({lname}): Both Debit and Credit balances present.")

        cy_dr_total += cy_dr
        cy_cr_total += cy_cr
        py_dr_total += py_dr
        py_cr_total += py_cr

        rows.append({
            "ledger_code": lcode,
            "ledger_name": lname,
            "imported_group": _cell(rec, "imported_group"),
            "sub_group": _cell(rec, "sub_group"),
            "cy_debit": str(cy_dr),
            "cy_credit": str(cy_cr),
            "py_debit": str(py_dr),
            "py_credit": str(py_cr),
            "opening_balance": str(to_decimal(_cell(rec, "opening_balance"))),
            "closing_balance": str(to_decimal(_cell(rec, "closing_balance"))),
            "current_non_current": _cell(rec, "current_non_current"),
            "secured_unsecured": _cell(rec, "secured_unsecured"),
            "related_party": _cell(rec, "related_party") or "No",
            "msme_classification": _cell(rec, "msme_classification") or "Non-MSME",
            "remarks": _cell(rec, "remarks"),
        })

    cy_diff = cy_dr_total - cy_cr_total
    py_diff = py_dr_total - py_cr_total

    if cy_diff != ZERO:
        errors.append(f"Current Year Trial Balance does not tally. Difference: Rs. {cy_diff:,.2f}")
    if py_diff != ZERO:
        warnings.append(f"Previous Year Trial Balance does not tally. Difference: Rs. {py_diff:,.2f}")

    return {
        "rows": rows,
        "errors": errors,
        "warnings": warnings,
        "cy_debit_total": cy_dr_total,
        "cy_credit_total": cy_cr_total,
        "py_debit_total": py_dr_total,
        "py_credit_total": py_cr_total,
        "cy_diff": cy_diff,
        "py_diff": py_diff,
    }
