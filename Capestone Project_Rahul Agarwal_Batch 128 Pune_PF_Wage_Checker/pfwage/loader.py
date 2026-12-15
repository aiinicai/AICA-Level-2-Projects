"""Read and validate a salary register (.xlsx or .csv)."""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import PurePath

import pandas as pd

from .gratuity import FIXED_TERM, PERMANENT
from .money import to_decimal

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_ROWS = 10_000
ALLOWED_EXTENSIONS = (".xlsx", ".csv")

REQUIRED_COLUMNS = (
    "Emp_ID", "Employee_Name", "Date_of_Joining", "Employment_Type",
    "PF_Member", "EPS_Member", "Basic",
)
# Columns that describe the employee rather than pay. Everything else is a pay component.
META_COLUMNS = frozenset({
    "Emp_ID", "Employee_Name", "Date_of_Joining", "Date_of_Birth", "Employment_Type",
    "PF_Member", "EPS_Member", "Higher_Wage_Contribution", "Paid_Days_P1", "Paid_Days_P2",
    "PAN", "UAN", "Aadhaar", "Mobile", "Email", "Department", "Designation", "Remarks",
    "Test_Case",
})
IDENTIFIER_COLUMNS = ("PAN", "UAN", "Aadhaar", "Mobile", "Email")

# Common headings in real salary registers, matched ignoring case, spaces and punctuation.
_ALIASES: dict[str, tuple[str, ...]] = {
    "Emp_ID": ("empid", "employeeid", "empcode", "employeecode", "empno", "employeeno",
               "employeenumber", "staffid", "staffcode", "ecode", "code", "id"),
    "Employee_Name": ("employeename", "empname", "name", "nameofemployee", "staffname", "fullname"),
    "Date_of_Joining": ("dateofjoining", "doj", "joiningdate", "dateofjoin", "joindate"),
    "Date_of_Birth": ("dateofbirth", "dob", "birthdate"),
    "Employment_Type": ("employmenttype", "emptype", "employeetype", "typeofemployment"),
    "PF_Member": ("pfmember", "pfapplicable", "pfcovered", "pfyn", "underpf", "pfeligible", "epfmember"),
    "EPS_Member": ("epsmember", "epsapplicable", "pensionmember", "epscovered", "epsyn"),
    "Higher_Wage_Contribution": ("higherwagecontribution", "higherwages", "pfonactual", "pfonfullwages"),
    "Paid_Days_P1": ("paiddaysp1",), "Paid_Days_P2": ("paiddaysp2",),
    "PAN": ("pan", "panno", "pannumber"), "UAN": ("uan", "uanno", "uannumber"),
    "Aadhaar": ("aadhaar", "aadhar", "aadhaarno", "aadharno"),
    "Mobile": ("mobile", "mobileno", "phone", "phoneno", "contactno"), "Email": ("email", "emailid"),
    "Department": ("department", "dept"), "Designation": ("designation",),
    "Remarks": ("remarks", "remark", "notes", "comments"), "Test_Case": ("testcase",),
    "Basic": ("basic", "basicpay", "basicsalary", "basicwages"),
    "DA": ("da", "dearnessallowance"),
    "Retaining_Allowance": ("retainingallowance",),
    "Special_Allowance": ("specialallowance", "splallowance", "spl", "special"),
    "Other_Allowance": ("otherallowance", "otherallowances", "others"),
    "HRA": ("hra", "houserentallowance"),
    "Conveyance": ("conveyance", "conveyanceallowance"),
    "LTA": ("lta", "leavetravelallowance", "leavetravelconcession", "ltc"),
    "Statutory_Bonus": ("statutorybonus", "bonus"),
    "Special_Expenses": ("specialexpenses",),
    "Overtime": ("overtime", "ot", "overtimeallowance"),
    "Commission": ("commission", "salescommission"),
    "Gratuity_Paid": ("gratuitypaid", "gratuity"),
    "Retrenchment_Compensation": ("retrenchmentcompensation",),
}
_ALIAS_TO_CANONICAL = {alias: canon for canon, names in _ALIASES.items() for alias in names}
_ALIAS_TO_CANONICAL.update({re.sub(r"[^a-z0-9]", "", c.lower()): c for c in _ALIASES})

# Totals, deductions, day counts and bank details: not pay components, so left out
# (counting "Gross" or "Net Pay" as pay would double the wages).
_IGNORED_KEYS = frozenset({
    "srno", "sno", "slno", "serialno", "sr", "gross", "grosssalary", "grosspay", "grossearnings",
    "grosswages", "totalearnings", "total", "totalsalary", "netpay", "netsalary", "nettakehome",
    "takehome", "netamount", "pf", "pfdeduction", "employeepf", "employerpf", "epf", "pfamount",
    "esi", "esic", "esideduction", "pt", "professionaltax", "tds", "incometax", "totaldeductions",
    "deductions", "lop", "lopdays", "paiddays", "workingdays", "daysworked", "days", "ctc",
    "annualctc", "monthlyctc", "advance", "loan", "lwf", "bankaccount", "bankaccountno",
    "accountno", "accountnumber", "ifsc", "ifsccode", "bankname",
})
# Sheets that only this app's own working paper has.
_OWN_OUTPUT_SHEETS = {"ECR_Prep_NOT_UPLOAD", "Rules_and_Sources", "Flags_Explained"}
HEADER_SEARCH_ROWS = 15
TEMPLATE_HINT = "Use the 'Download blank template' button in the sidebar, or copy the layout of sample_data\\Salary_Register_Oct_2026.xlsx."

_YES = {"Y", "YES", "TRUE", "1"}
_NO = {"N", "NO", "FALSE", "0", ""}


class RegisterError(ValueError):
    """The file cannot be processed. The message is safe to show the user."""


@dataclass(frozen=True)
class EmployeeRecord:
    row_number: int
    emp_id: str
    name: str
    date_of_joining: date
    date_of_birth: date | None
    employment_type: str
    pf_member: bool
    eps_member: bool
    higher_wages: bool
    components: dict[str, Decimal]
    paid_days: tuple[int, int] | None = None
    identifiers: dict[str, str] = field(default_factory=dict)
    remarks: str = ""


@dataclass
class LoadedRegister:
    records: list[EmployeeRecord]
    component_columns: list[str]
    errors: list[str]
    warnings: list[str]

    @property
    def ok(self) -> bool:
        return not self.errors


def _key(value: object) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def _canonical(value: object) -> str | None:
    key = _key(value)
    if not key or key in ("nan", "none"):
        return None
    return _ALIAS_TO_CANONICAL.get(key)


def _header_score(cells: list[object]) -> int:
    found = {_canonical(c) for c in cells}
    return sum(1 for c in REQUIRED_COLUMNS if c in found)


def _frame_from_raw(raw: pd.DataFrame, header_row: int, notes: list[str]) -> pd.DataFrame:
    names: list[str] = []
    ignored: list[str] = []
    keep: list[int] = []
    for position, cell in enumerate(raw.iloc[header_row].tolist()):
        text = "" if cell is None or (isinstance(cell, float) and cell != cell) else str(cell).strip()
        column = raw.iloc[header_row + 1:, position]
        has_values = column.map(lambda v: str(v).strip() not in ("", "nan", "None")).any()
        if not text:
            if not has_values:
                continue
            text = f"Column_{position + 1}"
        if _key(text) in _IGNORED_KEYS:
            ignored.append(text)
            continue
        name = _canonical(text) or text
        while name in names:
            name += "_2"
        names.append(name)
        keep.append(position)
    if ignored:
        notes.append("Left out (totals, deductions, day counts or bank details - not pay components): "
                     + ", ".join(ignored) + ".")
    renamed = [f"{raw.iloc[header_row, p]} -> {n}" for p, n in zip(keep, names)
               if str(raw.iloc[header_row, p]).strip() != n and not n.startswith("Column_")]
    if renamed:
        notes.append("Headings recognised: " + "; ".join(renamed) + ".")
    frame = raw.iloc[header_row + 1:, keep].copy()
    frame.columns = names
    frame = frame.dropna(how="all")
    frame = frame[~frame.apply(lambda r: all(str(v).strip() in ("", "nan", "None") for v in r), axis=1)]
    frame.attrs["row_offset"] = 1  # Excel row number = index label + 1
    frame.attrs["notes"] = notes
    return frame


def read_table(file_name: str, data: bytes) -> pd.DataFrame:
    suffix = PurePath(file_name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise RegisterError("Only .xlsx or .csv files are accepted.")
    if len(data) > MAX_FILE_BYTES:
        raise RegisterError("File is larger than 5 MB.")
    if not data:
        raise RegisterError("The file is empty.")
    try:
        if suffix == ".xlsx":
            sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, header=None, dtype=object, engine="openpyxl")
        else:
            # csv.reader copes with title lines that have fewer fields than the table below.
            rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
            width = max((len(r) for r in rows), default=0)
            sheets = {"CSV": pd.DataFrame([r + [""] * (width - len(r)) for r in rows], dtype=object)}
    except Exception as exc:  # noqa: BLE001 - parser errors vary by file
        raise RegisterError("The file could not be read as a salary register.") from exc

    if _OWN_OUTPUT_SHEETS & set(sheets):
        raise RegisterError(
            "This is a working paper made by this app (a result file), not a salary register. "
            "Upload the salary register itself. " + TEMPLATE_HINT
        )

    best: tuple[int, str, int] | None = None  # (score, sheet, header row)
    for sheet_name, raw in sheets.items():
        for row in range(min(HEADER_SEARCH_ROWS, len(raw))):
            score = _header_score(raw.iloc[row].tolist())
            if score >= 3 and (best is None or score > best[0]):
                best = (score, sheet_name, row)
    if best is None:
        first = next(iter(sheets.values()), pd.DataFrame())
        seen = [str(v).strip() for v in (first.iloc[0].tolist() if len(first) else [])
                if str(v).strip() not in ("", "nan", "None")][:8]
        found = f" The first row has: {', '.join(seen)}." if seen else ""
        raise RegisterError(
            "Could not find the salary register's column headings (such as Emp_ID or Employee Code, "
            f"Employee_Name, Date_of_Joining, PF_Member, Basic).{found} {TEMPLATE_HINT}"
        )

    _, sheet_name, header_row = best
    notes: list[str] = []
    if len(sheets) > 1 or header_row > 0:
        notes.append(f"Read sheet '{sheet_name}', headings on row {header_row + 1}.")
    frame = _frame_from_raw(sheets[sheet_name], header_row, notes)
    if len(frame) > MAX_ROWS:
        raise RegisterError(f"More than {MAX_ROWS:,} rows; split the register.")
    return frame


def _text(value: object) -> str:
    if value is None or (isinstance(value, float) and value != value):
        return ""
    return str(value).strip()


def _flag(value: object, column: str, row: int, errors: list[str]) -> bool:
    text = _text(value).upper()
    if text in _YES:
        return True
    if text in _NO:
        return False
    errors.append(f"Row {row}: {column} must be Y or N (found '{_text(value)}').")
    return False


def _date(value: object, column: str, row: int, errors: list[str], required: bool) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = _text(value)
    if not text:
        if required:
            errors.append(f"Row {row}: {column} is missing.")
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    errors.append(f"Row {row}: {column} '{text}' is not a date (use DD-MM-YYYY).")
    return None


def _employment_type(value: object, row: int, errors: list[str]) -> str:
    text = _text(value).lower().replace("_", "-").replace(" ", "-")
    if text in ("permanent", "regular"):
        return PERMANENT
    if text in ("fixed-term", "fixedterm", "fte", "contract-fixed-term"):
        return FIXED_TERM
    errors.append(f"Row {row}: Employment_Type must be Permanent or Fixed-Term.")
    return PERMANENT


def _days(value: object, column: str, row: int, errors: list[str]) -> int | None:
    text = _text(value)
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        errors.append(f"Row {row}: {column} must be a whole number of days.")
        return None
    if number != int(number) or number < 0:
        errors.append(f"Row {row}: {column} must be a whole number of days.")
        return None
    return int(number)


def parse_register(frame: pd.DataFrame) -> LoadedRegister:
    errors: list[str] = []
    warnings: list[str] = list(frame.attrs.get("notes", []))
    frame = frame.copy()
    if "Employment_Type" not in frame.columns and "Emp_ID" in frame.columns:
        frame["Employment_Type"] = "Permanent"
        warnings.append("No Employment_Type column: everyone treated as Permanent (affects gratuity vesting).")
    if "EPS_Member" not in frame.columns and "PF_Member" in frame.columns:
        frame["EPS_Member"] = frame["PF_Member"]
        warnings.append("No EPS_Member column: EPS membership taken as the same as PF_Member - check it.")
    missing = [c for c in REQUIRED_COLUMNS if c not in frame.columns]
    if missing:
        found = ", ".join(str(c) for c in list(frame.columns)[:12])
        return LoadedRegister([], [], [
            f"Missing required column(s): {', '.join(missing)}. Columns found: {found}. {TEMPLATE_HINT}"
        ], warnings)
    if frame.empty:
        return LoadedRegister([], [], ["The register has no employee rows."], warnings)

    component_columns = [c for c in frame.columns if c not in META_COLUMNS]
    records: list[EmployeeRecord] = []
    seen: set[str] = set()
    offset = int(frame.attrs.get("row_offset", 2))
    for position, (label, row) in enumerate(frame.iterrows()):
        # Row number as the user sees it in Excel (header on row 1 unless detected lower down).
        index = (int(label) if isinstance(label, int) else position) + offset
        emp_id = _text(row.get("Emp_ID"))
        name_text = _text(row.get("Employee_Name")).lower()
        if (not emp_id and name_text.startswith(("total", "grand total"))) or emp_id.lower().startswith("total"):
            warnings.append(f"Row {index}: totals row skipped.")
            continue
        if not emp_id:
            errors.append(f"Row {index}: Emp_ID is missing.")
            continue
        if emp_id in seen:
            errors.append(f"Row {index}: duplicate Emp_ID '{emp_id}'.")
            continue
        seen.add(emp_id)

        components: dict[str, Decimal] = {}
        for column in component_columns:
            try:
                amount = to_decimal(row.get(column))
            except ValueError:
                errors.append(f"Row {index}: {column} is not a number.")
                continue
            if amount < 0:
                errors.append(f"Row {index}: {column} is negative.")
                continue
            components[column] = amount

        p1 = _days(row.get("Paid_Days_P1"), "Paid_Days_P1", index, errors)
        p2 = _days(row.get("Paid_Days_P2"), "Paid_Days_P2", index, errors)
        paid_days = (p1, p2) if p1 is not None and p2 is not None else None
        if (p1 is None) != (p2 is None):
            warnings.append(f"Row {index}: only one paid-days column filled; calendar split used.")

        records.append(
            EmployeeRecord(
                row_number=index,
                emp_id=emp_id,
                name=_text(row.get("Employee_Name")),
                date_of_joining=_date(row.get("Date_of_Joining"), "Date_of_Joining", index, errors, True)
                or date(1900, 1, 1),
                date_of_birth=_date(row.get("Date_of_Birth"), "Date_of_Birth", index, errors, False),
                employment_type=_employment_type(row.get("Employment_Type"), index, errors),
                pf_member=_flag(row.get("PF_Member"), "PF_Member", index, errors),
                eps_member=_flag(row.get("EPS_Member"), "EPS_Member", index, errors),
                higher_wages=_flag(row.get("Higher_Wage_Contribution", ""), "Higher_Wage_Contribution", index, errors),
                components=components,
                paid_days=paid_days,
                identifiers={c: _text(row.get(c)) for c in IDENTIFIER_COLUMNS if _text(row.get(c))},
                remarks=_text(row.get("Remarks")),
            )
        )
        if records[-1].eps_member and not records[-1].pf_member:
            warnings.append(f"Row {index}: EPS_Member is Y but PF_Member is N - check membership.")
    return LoadedRegister(records, component_columns, errors, warnings)


def load_register(file_name: str, data: bytes) -> LoadedRegister:
    return parse_register(read_table(file_name, data))
