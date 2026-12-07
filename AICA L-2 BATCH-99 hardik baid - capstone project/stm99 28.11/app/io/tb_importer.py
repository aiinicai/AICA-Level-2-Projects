"""Trial Balance Importer supporting Revised 11-column signed format and legacy Dr/Cr format."""
from decimal import Decimal
from pathlib import Path
from typing import Any
import pandas as pd
from app.utils.decimal_utils import ZERO, to_decimal


STANDARD_FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "ledger_code": ("ledger code", "code", "account code", "acc code"),
    "ledger_name": ("name of ledger", "ledger name", "particulars", "account name", "ledger", "account"),
    "cy_amount": ("current year amount (31 march xxxx)", "current year amount", "cy amount"),
    "py_amount": ("previous year amount (31 march xxxx)", "previous year amount", "py amount"),
    "imported_group": ("face grouping_current year", "face grouping current year", "ledger group", "group", "parent group"),
    "fs_classification": ("face grouping_current year", "financial statement classification", "fs classification"),
    "note_grouping_cy": ("note grouping_current year", "note grouping current year"),
    "sub_note_grouping_cy": ("sub-note grouping_current year", "sub-note grouping current year", "sub-group", "sub group"),
    "annexure_grouping_cy": ("annexure grouping current year",),
    "face_grouping_py": ("face grouping previous year",),
    "note_grouping_py": ("note grouping previous year",),
    "sub_note_grouping_py": ("sub-note grouping previous year",),
    "annexure_grouping_py": ("annexure grouping previous year",),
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


def _norm_header(h: str) -> str:
    return " ".join(str(h).replace("\n", " ").split()).lower()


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
    df.columns = [" ".join(str(c).replace("\n", " ").split()) for c in df.columns]
    return df


def auto_detect_columns(columns: list[str]) -> dict[str, str]:
    """Map internal field names to detected file column headers."""
    lower_map = {_norm_header(c): c for c in columns}
    detected: dict[str, str] = {}
    for field, aliases in STANDARD_FIELD_ALIASES.items():
        for alias in aliases:
            if alias in lower_map:
                detected[field] = lower_map[alias]
                break
        if field not in detected:
            # Prefix match for dynamic year headers like "Current Year amount (31 March 2026)"
            for norm_col, orig_col in lower_map.items():
                if any(norm_col.startswith(a) for a in aliases):
                    detected[field] = orig_col
                    break
    return detected


def parse_and_validate_tb(
    df: pd.DataFrame,
    col_map: dict[str, str],
) -> dict[str, Any]:
    """
    Parse rows using col_map (supports both signed 11-column format and Dr/Cr columns)
    and validate blank names, duplicate codes, CY/PY tally.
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
            "errors": ["Name of Ledger column is not mapped."],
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

    has_cy_signed = bool(col_map.get("cy_amount") and col_map["cy_amount"] in df.columns)
    has_py_signed = bool(col_map.get("py_amount") and col_map["py_amount"] in df.columns)

    for idx, rec in df.iterrows():
        row_num = int(idx) + 2
        lname = _cell(rec, "ledger_name")
        lcode = _cell(rec, "ledger_code")

        if has_cy_signed and not col_map.get("cy_debit"):
            raw_cy = _cell(rec, "cy_amount")
            if not lname and not raw_cy:
                continue
            signed_cy = to_decimal(raw_cy)
            cy_dr = signed_cy if signed_cy > ZERO else ZERO
            cy_cr = abs(signed_cy) if signed_cy < ZERO else ZERO
        else:
            raw_cy_dr = _cell(rec, "cy_debit")
            raw_cy_cr = _cell(rec, "cy_credit")
            if not lname and not raw_cy_dr and not raw_cy_cr:
                continue
            cy_dr = to_decimal(raw_cy_dr)
            cy_cr = to_decimal(raw_cy_cr)

        if has_py_signed and not col_map.get("py_debit"):
            signed_py = to_decimal(_cell(rec, "py_amount"))
            py_dr = signed_py if signed_py > ZERO else ZERO
            py_cr = abs(signed_py) if signed_py < ZERO else ZERO
        else:
            py_dr = to_decimal(_cell(rec, "py_debit"))
            py_cr = to_decimal(_cell(rec, "py_credit"))

        if not lname:
            errors.append(f"Row {row_num}: Blank ledger name.")
            continue

        if lcode:
            if lcode in seen_codes:
                errors.append(f"Row {row_num}: Duplicate ledger code '{lcode}'.")
            seen_codes.add(lcode)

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
            "imported_group": _cell(rec, "fs_classification") or _cell(rec, "imported_group"),
            "sub_group": _cell(rec, "sub_note_grouping_cy") or _cell(rec, "sub_group"),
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
            "note_grouping_cy": _cell(rec, "note_grouping_cy"),
            "sub_note_grouping_cy": _cell(rec, "sub_note_grouping_cy"),
            "annexure_grouping_cy": _cell(rec, "annexure_grouping_cy"),
            "face_grouping_py": _cell(rec, "face_grouping_py"),
            "note_grouping_py": _cell(rec, "note_grouping_py"),
            "sub_note_grouping_py": _cell(rec, "sub_note_grouping_py"),
            "annexure_grouping_py": _cell(rec, "annexure_grouping_py"),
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
