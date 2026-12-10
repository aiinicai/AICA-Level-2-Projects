"""Local file reading, row validation and currency-aware AR aggregation."""

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re

import pandas as pd

FIELDS = (
    "Customer Code", "Customer Name", "Business Unit", "Geography/Region",
    "Invoice Number", "Invoice Date", "Due Date", "Currency", "Outstanding Amount",
)
OPTIONAL = {"Due Date", "Currency"}
UNSPECIFIED = "(Unspecified)"
ZERO = Decimal(0)


def read_report(path, sheet=0):
    if Path(path).suffix.lower() == ".csv":
        for encoding in ("utf-8-sig", "cp1252"):
            try:
                return pd.read_csv(path, header=None, dtype=object, keep_default_na=False,
                                   sep=None, engine="python", encoding=encoding,
                                   skip_blank_lines=False)
            except UnicodeDecodeError:
                continue
        raise ValueError("CSV encoding could not be read. Save the file as UTF-8 CSV.")
    engine = "xlrd" if Path(path).suffix.lower() == ".xls" else "openpyxl"
    return pd.read_excel(path, sheet_name=sheet, header=None, dtype=object,
                         keep_default_na=False, engine=engine)


def sheet_names(path):
    if Path(path).suffix.lower() == ".csv":
        return ["CSV"]
    engine = "xlrd" if Path(path).suffix.lower() == ".xls" else "openpyxl"
    with pd.ExcelFile(path, engine=engine) as workbook:
        return workbook.sheet_names


def clean(value):
    return "" if pd.isna(value) else str(value).strip()


def header_labels(frame):
    if frame.empty:
        raise ValueError("The selected sheet is empty.")
    return [f"{index + 1}. {clean(value) or '(Blank header)'}"
            for index, value in enumerate(frame.iloc[0])]


def suggested_mapping(frame):
    aliases = {
        "Business Unit": ("bu", "businessunit"),
        "Geography/Region": ("geography", "region", "geographyregion"),
        "Invoice Number": ("invoiceno", "invoicenumber", "invoice"),
        "Outstanding Amount": ("outstandingamount", "outstanding", "balance", "amount"),
    }

    def key(value):
        return re.sub(r"[^a-z0-9]", "", clean(value).lower())

    headers = [key(value) for value in frame.iloc[0]]
    result = {}
    for field in FIELDS:
        matches = [i for i, header in enumerate(headers)
                   if header in aliases.get(field, (key(field),))]
        if len(matches) == 1:
            result[field] = matches[0]
    return result


def amount(value):
    value = clean(value)
    if value.startswith("(") and value.endswith(")"):
        value = "-" + value[1:-1].strip()
    if "," in value and not re.fullmatch(
        r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3})(?:\.\d+)?", value
    ):
        raise ValueError("Invalid thousands separators")
    try:
        number = Decimal(value.replace(",", ""))
    except InvalidOperation as exc:
        raise ValueError("Invalid amount") from exc
    if (not number.is_finite() or abs(number) >= Decimal("1e15")
            or (number and number.adjusted() < -12)
            or len(number.normalize().as_tuple().digits) > 15):
        raise ValueError("Amount exceeds supported spreadsheet precision")
    return number


def parse_date(value, day_first):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    value = clean(value)
    if not value or not re.search(r"\d{4}", value):
        raise ValueError("Enter a date with a four-digit year")
    if re.match(r"^\d{4}-\d\d-\d\d(?:$|[ T])", value):
        return date.fromisoformat(value[:10])
    result = pd.to_datetime(value, dayfirst=day_first, errors="raise")
    if pd.isna(result):
        raise ValueError("Invalid date")
    return result.date()


@dataclass(frozen=True)
class Buckets:
    boundaries: tuple[int, ...]

    def __post_init__(self):
        if (not 1 <= len(self.boundaries) <= 12 or
                any(type(value) is not int or value < 0 for value in self.boundaries) or
                tuple(sorted(set(self.boundaries))) != self.boundaries):
            raise ValueError("Enter 1 to 12 strictly increasing non-negative bucket limits.")

    @property
    def labels(self):
        lower = (0, *(n + 1 for n in self.boundaries[:-1]))
        return ("Future dated", *(f"{a}-{b}" for a, b in zip(lower, self.boundaries)),
                f">{self.boundaries[-1]}", "Unknown age")

    def classify(self, age):
        if age is None:
            return self.labels[-1]
        if age < 0:
            return self.labels[0]
        for i, limit in enumerate(self.boundaries, 1):
            if age <= limit:
                return self.labels[i]
        return self.labels[-2]


@dataclass(frozen=True)
class Invoice:
    source_row: int
    code: str
    name: str
    bu: str
    region: str
    number: str
    issued: date | None
    due: date | None
    currency: str
    balance: Decimal | None
    age: int | None
    bucket: str
    issues: tuple[str, ...]

    @property
    def customer(self):
        return self.code, self.name


@dataclass
class Report:
    rows: list[Invoice]
    source_totals: dict[str, Decimal]
    as_of: date
    buckets: Buckets
    source_count: int


def analyse(frame, mapping, as_of, buckets, default_currency="", day_first=True):
    missing = [field for field in FIELDS if field not in OPTIONAL and field not in mapping]
    if missing:
        raise ValueError("Map these required fields: " + ", ".join(missing))
    if len(set(mapping.values())) != len(mapping):
        raise ValueError("Each mapped field must use a different source column.")
    rows = []
    source = defaultdict(lambda: ZERO)
    seen = set()
    for row_number, raw in enumerate(frame.iloc[1:].itertuples(index=False, name=None), 2):
        if not any(map(clean, raw)):
            continue
        values = {field: raw[index] for field, index in mapping.items()}
        code, name, bu, region, number, issued, due, currency, balance = (
            values.get(field, "") for field in FIELDS
        )
        code, name, bu, region, number = map(clean, (code, name, bu, region, number))
        currency = clean(currency).upper() or default_currency.strip().upper() or UNSPECIFIED
        issues = []
        for value, label in ((code, "Blank customer code"), (name, "Blank customer name"),
                             (bu, "Blank BU"), (region, "Blank geography"),
                             (number, "Blank invoice number")):
            if not value:
                issues.append(label)
        try:
            balance = amount(balance)
            source[currency] += balance
        except ValueError:
            balance = None
            issues.append("Invalid or missing amount")
        try:
            issued = parse_date(issued, day_first)
        except (ValueError, TypeError, OverflowError):
            issued = None
            issues.append("Invalid or missing invoice date")
        try:
            due = parse_date(due, day_first) if clean(due) else None
        except (ValueError, TypeError, OverflowError):
            due = None
            issues.append("Invalid due date")
        if issued and due and due < issued:
            issues.append("Due date before invoice date")
            due = None
        identity = (code, name, bu, region, number, issued, due, currency, balance)
        if identity in seen:
            issues.append("Duplicate mapped row retained")
        seen.add(identity)
        age = (as_of - issued).days if issued else None
        if age is not None and age < 0:
            issues.append("Future invoice date")
        rows.append(Invoice(row_number, code, name, bu, region, number, issued, due,
                            currency, balance, age, buckets.classify(age), tuple(issues)))
    names = defaultdict(set)
    for row in rows:
        if row.code and row.name:
            names[row.code].add(row.name)
    if any(len(group) > 1 for group in names.values()):
        rows = [replace(row, issues=(*row.issues, "Customer code has multiple names"))
                if len(names[row.code]) > 1 else row for row in rows]
    if not rows:
        raise ValueError("The selected sheet contains no data rows.")
    return Report(rows, dict(source), as_of, buckets, len(rows))


def ageing(rows, dimensions=()):
    result = {}
    for row in rows:
        key = (*(getattr(row, field) for field in dimensions), row.currency)
        totals = result.setdefault(key, defaultdict(lambda: ZERO))
        if row.balance is not None:
            totals[row.bucket] += row.balance
    return result


def invoice_values(row):
    return (row.number, row.issued, row.due, row.currency, row.balance, row.age, row.bucket,
            "Credit / negative" if row.balance is not None and row.balance < ZERO else "")
