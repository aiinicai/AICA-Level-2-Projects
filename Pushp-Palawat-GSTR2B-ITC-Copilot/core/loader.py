"""Read Excel/CSV files and convert them to a standard set of columns."""
import io
import re

import pandas as pd
from openpyxl import load_workbook

from . import clean

MAX_ROWS = 20000
AMOUNTS = ["taxable", "igst", "cgst", "sgst", "cess"]
REQUIRED = ["gstin", "invoice_no", "invoice_date", "taxable"]

FIELDS = {
    "gstin": ["gstin", "gstinofsupplier", "suppliergstin", "vendorgstin", "partygstin", "gstinuin"],
    "vendor_name": ["vendorname", "suppliername", "tradelegalname", "tradename", "partyname", "legalname"],
    "doc_type": ["documenttype", "doctype", "notetype", "vouchertype"],
    "invoice_no": ["invoicenumber", "invoiceno", "notenumber", "noteno", "billno", "billnumber",
                   "documentnumber", "supplierinvoiceno"],
    "invoice_date": ["invoicedate", "notedate", "billdate", "documentdate", "supplierinvoicedate"],
    "taxable": ["taxablevalue", "taxableamount", "taxable", "assessablevalue"],
    "igst": ["igst", "integratedtax", "igstamount"],
    "cgst": ["cgst", "centraltax", "cgstamount"],
    "sgst": ["sgst", "stateuttax", "statetax", "sgstamount", "utgst", "sgstutgst"],
    "cess": ["cess", "cessamount"],
    "description": ["description", "itemdescription", "lineitemdescription", "particulars", "narration"],
    "vendor_email": ["vendoremail", "email", "supplieremail", "emailid"],
}


class LoadError(ValueError):
    """A problem with an uploaded file that the user can fix."""


def _key(name) -> str:
    return re.sub(r"[^a-z]", "", re.sub(r"\(.*?\)", "", str(name).lower()))


def _find_header(rows) -> int:
    for i, row in enumerate(rows[:20]):
        keys = [_key(c) for c in row if not clean.is_blank(c)]
        if len(keys) >= 3 and any("gstin" in k for k in keys):
            return i
    return 0


def _to_table(rows, sheet: str) -> pd.DataFrame:
    """Build a table from raw rows, joining the two-row header used by the GST portal."""
    rows = [list(r) for r in rows]
    if not rows:
        return pd.DataFrame()
    h = _find_header(rows)
    header = [clean.text(c) for c in rows[h]]
    start = h + 1
    known = {alias for aliases in FIELDS.values() for alias in aliases}
    if start < len(rows):
        sub = [clean.text(c) for c in rows[start]]
        hits = sum(_key(c) in known for c in sub if c)
        if hits >= 2 and not any(clean.valid_gstin(clean.normalise_gstin(c)) for c in sub):
            width = max(len(header), len(sub))
            header += [""] * (width - len(header))
            sub += [""] * (width - len(sub))
            header = [s or p for p, s in zip(header, sub)]
            start += 1
    names, seen = [], {}
    for i, name in enumerate(header):
        name = name or f"column_{i + 1}"
        seen[name] = seen.get(name, 0) + 1
        names.append(name if seen[name] == 1 else f"{name}_{seen[name]}")
    records, source_rows = [], []
    for offset, row in enumerate(rows[start:]):
        if all(clean.is_blank(c) for c in row):
            continue
        records.append((row + [None] * len(names))[: len(names)])
        source_rows.append(f"{sheet}!{start + offset + 1}" if sheet else str(start + offset + 1))
    table = pd.DataFrame(records, columns=names, dtype=object)
    table["_source_row"] = source_rows
    return table


def _canonical_name(column):
    """Give invoice and credit note columns the same name so portal sheets can be stacked."""
    renames = {"notenumber": "Invoice number", "invoicenumber": "Invoice number",
               "notedate": "Invoice Date", "invoicedate": "Invoice Date", "notetype": "Note type"}
    return renames.get(_key(column), column)


def read_file(data: bytes, filename: str) -> pd.DataFrame:
    """Read an uploaded file. GSTR-2B portal workbooks use their B2B and B2B-CDNR sheets."""
    try:
        if filename.lower().endswith(".csv"):
            frame = pd.read_csv(io.BytesIO(data), header=None, dtype=str, encoding="utf-8-sig",
                                keep_default_na=False, nrows=MAX_ROWS + 20)
            tables = [_to_table(frame.values.tolist(), "")]
        else:
            book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            portal = [n for n in book.sheetnames if n.strip().upper() in ("B2B", "B2B-CDNR")]
            tables = []
            for name in portal or book.sheetnames[:1]:
                rows = []
                for row in book[name].iter_rows(values_only=True):
                    rows.append(row)
                    if len(rows) > MAX_ROWS + 20:
                        break
                table = _to_table(rows, name)
                if name.strip().upper() == "B2B-CDNR" and len(table):
                    if not any(_key(c) == "notetype" for c in table.columns):
                        table["Note type"] = "Credit Note"
                tables.append(table.rename(columns=_canonical_name))
            book.close()
    except Exception as exc:
        raise LoadError(f"Could not read {filename}: {exc}") from exc
    tables = [t for t in tables if len(t)]
    if not tables:
        raise LoadError(f"{filename} has no data rows.")
    result = pd.concat(tables, ignore_index=True)
    if len(result) > MAX_ROWS:
        raise LoadError(f"{filename} has more than {MAX_ROWS:,} rows.")
    return result


def auto_map(table: pd.DataFrame) -> dict:
    keys = {}
    for column in table.columns:
        if column != "_source_row":
            keys.setdefault(_key(column), column)
    return {field: next((keys[a] for a in aliases if a in keys), None)
            for field, aliases in FIELDS.items()}


def standardise(table: pd.DataFrame, mapping: dict, source: str):
    """Return (clean rows, list of data issues). No input row is dropped."""
    missing = [f for f in REQUIRED if not mapping.get(f)]
    if missing:
        raise LoadError(f"{source}: map these columns first: {', '.join(missing)}.")

    rows, issues = [], []
    for i, record in enumerate(table.to_dict("records")):
        def get(field):
            column = mapping.get(field)
            return record.get(column) if column else None

        source_row = record.get("_source_row", str(i + 2))

        def issue(message):
            issues.append({"file": source, "row": source_row, "issue": message})

        row = {
            "row_id": i,
            "source_row": source_row,
            "gstin": clean.normalise_gstin(get("gstin")),
            "vendor_name": clean.text(get("vendor_name")),
            "doc_type": clean.document_type(get("doc_type")),
            "invoice_no": clean.text(get("invoice_no")),
            "invoice_date": clean.parse_date(get("invoice_date")),
            "description": clean.text(get("description")),
            "vendor_email": clean.text(get("vendor_email")),
        }
        row["invoice_key"] = clean.invoice_key(row["invoice_no"])
        if not clean.valid_gstin(row["gstin"]):
            issue(f"GSTIN '{row['gstin']}' fails the format or check-digit test")
        if not row["invoice_key"]:
            issue("Invoice number is blank")
        if row["invoice_date"] is None:
            issue(f"Date '{clean.text(get('invoice_date'))}' could not be read")
        for field in AMOUNTS:
            amount = clean.parse_amount(get(field))
            if amount is None:
                issue(f"{field} '{get(field)}' is not a number; treated as 0")
                amount = 0.0
            if row["doc_type"] == "Credit Note":
                amount = -abs(amount)
            row[field] = amount
        rows.append(row)
    return pd.DataFrame(rows), issues


def load(data: bytes, filename: str, source: str, mapping: dict | None = None):
    table = read_file(data, filename)
    return standardise(table, mapping or auto_map(table), source)
