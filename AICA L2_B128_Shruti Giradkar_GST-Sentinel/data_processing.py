"""
data_processing.py
Handles Excel workbook ingestion, schema validation, invoice normalization,
GSTIN format checks, and data quality reporting for GST Sentinel.
"""

import re
import pandas as pd

REQUIRED_SHEETS = [
    "Sales_Register",
    "Purchase_Register",
    "GSTR1",
    "GSTR2B",
    "GSTR3B_Summary",
]

REQUIRED_COLUMNS = {
    "Sales_Register": ["period", "invoice_no", "customer_gstin", "taxable_value", "total_tax"],
    "Purchase_Register": ["period", "invoice_no", "supplier_gstin", "taxable_value", "total_tax"],
    "GSTR1": ["period", "invoice_no", "taxable_value", "total_tax"],
    "GSTR2B": ["period", "invoice_no", "supplier_gstin", "taxable_value", "total_tax"],
    "GSTR3B_Summary": ["period", "outward_tax_liability", "itc_claimed"],
}

GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")


def normalize_invoice_no(series: pd.Series) -> pd.Series:
    """Normalize invoice numbers for consistent matching without losing raw display values."""
    return (
        series.astype(str)
        .str.strip()
        .str.upper()
        .str.replace(r"\s+", "", regex=True)
    )


def normalize_gstin(series: pd.Series) -> pd.Series:
    """Trim and uppercase GSTIN values."""
    return series.astype(str).str.strip().str.upper()


def is_valid_gstin(value: str) -> bool:
    """Validate 15-character Indian GSTIN structural format."""
    if pd.isna(value):
        return False
    return bool(GSTIN_REGEX.match(str(value).strip().upper()))


def validate_workbook(file) -> dict:
    """
    Validate sheet names, required columns, and basic data quality metrics.
    Returns a dictionary with validation status, messages, and sheet summaries.
    """
    xl = pd.ExcelFile(file)
    available_sheets = xl.sheet_names
    missing_sheets = [s for s in REQUIRED_SHEETS if s not in available_sheets]

    report = {
        "is_valid": len(missing_sheets) == 0,
        "available_sheets": available_sheets,
        "missing_sheets": missing_sheets,
        "missing_columns": {},
        "row_counts": {},
        "warnings": [],
    }

    if missing_sheets:
        report["warnings"].append(f"Missing required worksheet(s): {', '.join(missing_sheets)}")
        return report

    for sheet in REQUIRED_SHEETS:
        df = pd.read_excel(xl, sheet_name=sheet)
        report["row_counts"][sheet] = len(df)
        missing_cols = [c for c in REQUIRED_COLUMNS[sheet] if c not in df.columns]
        if missing_cols:
            report["is_valid"] = False
            report["missing_columns"][sheet] = missing_cols
            report["warnings"].append(f"Sheet '{sheet}' missing column(s): {', '.join(missing_cols)}")

    return report


def _clean_dataframe(df: pd.DataFrame, gstin_col: str = None) -> pd.DataFrame:
    """Standardize numeric fields, period strings, and normalized keys."""
    df = df.copy()
    if "period" in df.columns:
        df["period"] = df["period"].astype(str).str.strip()
    if "invoice_no" in df.columns:
        df["invoice_no"] = df["invoice_no"].astype(str).str.strip()
        df["invoice_no_norm"] = normalize_invoice_no(df["invoice_no"])
    if gstin_col and gstin_col in df.columns:
        df[gstin_col] = normalize_gstin(df[gstin_col])

    numeric_cols = [
        "taxable_value", "gst_rate", "cgst", "sgst", "igst",
        "total_tax", "invoice_value", "outward_tax_liability",
        "itc_claimed", "net_tax_payable_cash",
    ]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    return df


def load_gst_data(file):
    """
    Read the five core GST worksheets and return cleaned DataFrames:
    (sales, purchases, gstr1, gstr2b, gstr3b).
    """
    xl = pd.ExcelFile(file)
    sales = _clean_dataframe(pd.read_excel(xl, sheet_name="Sales_Register"), gstin_col="customer_gstin")
    purchases = _clean_dataframe(pd.read_excel(xl, sheet_name="Purchase_Register"), gstin_col="supplier_gstin")
    gstr1 = _clean_dataframe(pd.read_excel(xl, sheet_name="GSTR1"), gstin_col="customer_gstin")
    gstr2b = _clean_dataframe(pd.read_excel(xl, sheet_name="GSTR2B"), gstin_col="supplier_gstin")
    gstr3b = _clean_dataframe(pd.read_excel(xl, sheet_name="GSTR3B_Summary"))
    return sales, purchases, gstr1, gstr2b, gstr3b


def load_optional_masters(file):
    """Load Vendor Master and Customer Master if present in the workbook."""
    xl = pd.ExcelFile(file)
    vendors = pd.DataFrame()
    customers = pd.DataFrame()
    for name in ["Vendor Master", "Vendor_Master"]:
        if name in xl.sheet_names:
            vendors = pd.read_excel(xl, sheet_name=name)
            break
    for name in ["Customer_Master", "Customer Master"]:
        if name in xl.sheet_names:
            customers = pd.read_excel(xl, sheet_name=name)
            break
    return vendors, customers
