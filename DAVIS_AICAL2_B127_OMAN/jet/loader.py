"""Read a general ledger extract and turn it into a clean, typed table.

Design principle: never guess silently and never drop data silently. Any row that cannot
be read exactly is reported with its row number, and the run stops unless the user
explicitly chooses to exclude those rows (which is then recorded in the working paper).
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import re
import zipfile
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

import pandas as pd

FIELDS = {
    "entry_id": ["entry id", "journal id", "je id", "je no", "journal no", "journal number",
                 "voucher no", "voucher number", "document no", "document number", "doc no",
                 "entry no", "entry number", "transaction id"],
    "posting_date": ["posting date", "gl date", "voucher date", "transaction date",
                     "journal date", "accounting date", "date"],
    "entry_date": ["entry date", "created date", "created on", "created at", "entry timestamp",
                   "system date", "created datetime"],
    "account_code": ["account code", "gl code", "account", "account no", "account number",
                     "ledger code", "gl account", "ledger", "ledger name"],
    "account_name": ["account name", "gl name", "account description"],
    "debit": ["debit", "debit amount", "dr", "dr amount"],
    "credit": ["credit", "credit amount", "cr", "cr amount"],
    "amount": ["amount", "net amount", "signed amount"],
    "dr_cr": ["dr cr", "drcr", "dc indicator", "debit credit indicator", "type dr cr"],
    "description": ["description", "narration", "line description", "memo", "particulars"],
    "user": ["user", "user id", "posted by", "prepared by", "created by", "entered by", "maker"],
    "approver": ["approver", "approved by", "authorised by", "authorized by", "checker"],
    "source": ["source", "journal source", "entry source", "entry type", "voucher type"],
}
REQUIRED = ("entry_id", "posting_date", "account_code")
DATE_ORDERS = ("auto", "DMY", "MDY", "YMD")
MAX_ROWS = 2_000_000
MAX_MINOR = 10**15


class LoadError(Exception):
    """A problem the user must fix; the message is written for the user."""

    def __init__(self, message: str, issues: pd.DataFrame | None = None):
        super().__init__(message)
        self.issues = issues


@dataclass
class Ledger:
    lines: pd.DataFrame
    mapping: dict
    file_name: str
    file_hash: str
    decimals: int
    stats: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)
    excluded: pd.DataFrame = field(default_factory=pd.DataFrame)


def _norm(name: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(name).lower()).split())


def file_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sheet_names(data: bytes) -> list:
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True)
    except (zipfile.BadZipFile, KeyError, OSError, ValueError) as exc:
        raise LoadError("This Excel file could not be opened. It may be damaged or password "
                        "protected. Re-save it as .xlsx or CSV.") from exc
    names = list(wb.sheetnames)
    wb.close()
    return names


def read_table(data: bytes, file_name: str, sheet: str | None = None) -> pd.DataFrame:
    """Return the raw file as a DataFrame of Python objects (text stays text)."""
    if not data:
        raise LoadError("The file is empty.")
    lower = file_name.lower()
    if lower.endswith((".xlsx", ".xlsm")):
        names = sheet_names(data)
        chosen = sheet or names[0]
        if chosen not in names:
            raise LoadError(f"Sheet '{chosen}' not found. Available: {', '.join(names)}")
        try:
            raw = pd.read_excel(io.BytesIO(data), sheet_name=chosen, header=None, dtype=object,
                                engine="openpyxl", keep_default_na=False, na_values=[])
        except Exception as exc:  # openpyxl raises many types on damaged content
            raise LoadError(f"Could not read the Excel sheet: {exc}") from exc
        rows = raw.values.tolist()
    elif lower.endswith((".csv", ".txt", ".tsv")):
        if b"\x00" in data[:4096] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
            raise LoadError("This does not look like a text CSV file.")
        encodings = ["utf-16"] if data.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "cp1252"]
        for enc in encodings:
            try:
                text = data.decode(enc)
                break
            except UnicodeError:
                continue
        else:
            raise LoadError("Could not decode the file. Save it as 'CSV UTF-8' and retry.")
        first = text.split("\n", 1)[0]
        delimiter = max([",", ";", "\t", "|"], key=first.count)
        try:
            rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True))
        except csv.Error as exc:
            raise LoadError(f"The CSV file is malformed: {exc}") from exc
    else:
        raise LoadError("Unsupported file type. Use .xlsx, .xlsm or .csv "
                        "(re-save old .xls files as .xlsx).")

    if not rows:
        raise LoadError("The file has no rows.")
    header = ["" if v is None else str(v).strip() for v in rows[0]]
    while header and not header[-1]:
        if any(len(r) >= len(header) and str(r[len(header) - 1] or "").strip() for r in rows[1:]):
            break
        header.pop()
    if not header or sum(bool(h) for h in header) < 2:
        raise LoadError("The first row must contain the column headings. Remove any title "
                        "rows above the headings.")
    seen = set()
    for i, h in enumerate(header):
        name = h or f"(blank column {i + 1})"
        if name in seen:
            raise LoadError(f"Column heading '{name}' appears more than once. Rename one of them.")
        seen.add(name)
        header[i] = name
    width = len(header)
    body = []
    for number, r in enumerate(rows[1:], start=2):
        extra = r[width:]
        if any(str(v if v is not None else "").strip() for v in extra):
            raise LoadError(f"Row {number} has more values than there are headings. Check for "
                            "unquoted commas in text or amounts.")
        r = list(r[:width]) + [""] * (width - len(r))
        body.append(r)
    if len(body) > MAX_ROWS:
        raise LoadError(f"The file has {len(body):,} rows; the limit is {MAX_ROWS:,}. "
                        "Split it by period.")
    df = pd.DataFrame(body, columns=header, dtype=object)
    df.index = range(2, len(df) + 2)          # index = row number as seen in the file
    blank = df.apply(lambda col: col.map(_is_blank)).all(axis=1) if len(df) else pd.Series(dtype=bool)
    df = df[~blank] if len(df) else df
    if df.empty:
        raise LoadError("The file has headings but no data rows.")
    return df


def guess_mapping(columns: list) -> dict:
    normalised = {}
    for c in columns:
        normalised.setdefault(_norm(c), c)
    mapping, used = {}, set()
    for fld, aliases in FIELDS.items():
        for alias in [_norm(fld)] + aliases:
            col = normalised.get(alias)
            if col is not None and col not in used:
                mapping[fld] = col
                used.add(col)
                break
    # A ledger with debit/credit columns does not also need a single amount column.
    if "debit" in mapping and "credit" in mapping:
        mapping.pop("amount", None)
        mapping.pop("dr_cr", None)
    return mapping


def check_mapping(mapping: dict, columns: list) -> None:
    unknown = [f for f in mapping if f not in FIELDS]
    if unknown:
        raise LoadError(f"Unknown field(s) in mapping: {', '.join(unknown)}")
    missing_cols = [c for c in mapping.values() if c not in columns]
    if missing_cols:
        raise LoadError(f"Mapped column(s) not in the file: {', '.join(map(str, missing_cols))}")
    cols = list(mapping.values())
    twice = sorted({c for c in cols if cols.count(c) > 1})
    if twice:
        raise LoadError(f"Column(s) mapped to more than one field: {', '.join(twice)}")
    missing = [f for f in REQUIRED if f not in mapping]
    if missing:
        raise LoadError(f"Please map these required fields: {', '.join(missing)}")
    pair = ("debit" in mapping, "credit" in mapping)
    if "amount" in mapping and any(pair):
        raise LoadError("Map either Debit and Credit, or a single Amount column, not both.")
    if "amount" not in mapping and not all(pair):
        raise LoadError("Map both Debit and Credit columns, or a single Amount column.")
    if "dr_cr" in mapping and "amount" not in mapping:
        raise LoadError("The Dr/Cr indicator is only used together with an Amount column.")


def _is_blank(v) -> bool:
    if v is None:
        return True
    if isinstance(v, str):
        return not v.strip()
    try:
        return bool(pd.isna(v))
    except (TypeError, ValueError):
        return False


def clean_text(v) -> str:
    if _is_blank(v):
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)                      # Excel stores codes such as 1000 as 1000.0
    return " ".join(str(v).split())


_GROUPED = re.compile(r"^(\d+|\d{1,3}(,\d{3})+|\d{1,2}(,\d{2})*,\d{3})(\.\d*)?$|^\.\d+$")


def parse_amount(v, decimals: int) -> int:
    """Convert to integer minor units (paise, baisa, cents). Raises ValueError."""
    if _is_blank(v):
        return 0
    if isinstance(v, bool) or isinstance(v, (dt.date, dt.time)):
        raise ValueError("not an amount")
    from_float = not isinstance(v, str)
    if from_float:
        d = Decimal(repr(float(v))) if isinstance(v, float) else Decimal(int(v))
    else:
        s = v.strip().replace(" ", "").replace("−", "-")
        if s in ("-", "–", "—"):
            return 0
        negative = False
        if s.startswith("(") and s.endswith(")"):
            negative, s = True, s[1:-1].strip()
        if s[:1] in "+-" and s:
            negative ^= s[0] == "-"
            s = s[1:].strip()
        elif s.endswith("-"):
            negative, s = not negative, s[:-1].strip()
        if not _GROUPED.match(s):
            raise ValueError("not a recognised number (check commas and symbols)")
        try:
            d = Decimal(s.replace(",", ""))
        except InvalidOperation as exc:
            raise ValueError("not a recognised number") from exc
        if negative:
            d = -d
    if not d.is_finite():
        raise ValueError("not a finite number")
    scaled = d.scaleb(decimals)
    if abs(scaled) >= MAX_MINOR:
        raise ValueError("amount is too large")
    nearest = scaled.to_integral_value()
    # Excel binary floats carry tiny noise (0.1+0.2); text must be exact.
    tolerance = max(Decimal("0.000001"), abs(scaled) * Decimal("1e-14")) if from_float else Decimal(0)
    if abs(scaled - nearest) > tolerance:
        raise ValueError(f"has more than {decimals} decimal places (check the currency decimals setting)")
    return int(nearest)


_TIME = r"(?:[ T](\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?\s*([AaPp][Mm])?)?"
_YMD = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})" + _TIME + r"$")
_XXY = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})" + _TIME + r"$")
_NAMED = re.compile(r"^(\d{1,2})[-/ ]([A-Za-z]{3,9})[-/ ,]+(\d{4}|\d{2})" + _TIME + r"$")
_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def detect_date_order(values) -> str:
    """Decide between day-first and month-first, or refuse if the data cannot tell."""
    day_first = month_first = False
    ambiguous = None
    for v in values:
        if not isinstance(v, str):
            continue
        m = _XXY.match(v.strip())
        if not m:
            continue
        a, b = int(m.group(1)), int(m.group(2))
        if a > 12:
            day_first = True
        elif b > 12:
            month_first = True
        elif a != b:
            ambiguous = v
    if day_first and month_first:
        raise LoadError("The file mixes day-first and month-first dates. Re-export it with "
                        "one date format (YYYY-MM-DD is safest).")
    if day_first:
        return "DMY"
    if month_first:
        return "MDY"
    if ambiguous:
        raise LoadError(f"Dates such as '{ambiguous}' could be day-first or month-first. "
                        "Choose the date order (DMY or MDY) and run again.")
    return "DMY"


def parse_date(v, order: str):
    """Return (datetime, has_time). Raises ValueError. Blank returns (None, False)."""
    if _is_blank(v):
        return None, False
    if isinstance(v, dt.datetime):
        out, has_time = v.replace(tzinfo=None), (v.hour, v.minute, v.second) != (0, 0, 0)
    elif isinstance(v, dt.date):
        out, has_time = dt.datetime(v.year, v.month, v.day), False
    elif isinstance(v, str):
        s = v.strip()
        if m := _YMD.match(s):
            y, mo, d = int(m[1]), int(m[2]), int(m[3])
        elif m := _NAMED.match(s):
            d, y = int(m[1]), int(m[3])
            mo = _MONTHS.get(m[2][:3].lower())
            if mo is None:
                raise ValueError("unknown month name")
        elif m := _XXY.match(s):
            a, b, y = int(m[1]), int(m[2]), int(m[3])
            if order == "YMD":
                raise ValueError("date is not in YYYY-MM-DD form")
            d, mo = (b, a) if order == "MDY" else (a, b)
        else:
            raise ValueError("not a recognised date")
        if y < 100:
            y += 2000
        hh, mm, ss, ampm = m[4], m[5], m[6], m[7]
        has_time = hh is not None
        hour = int(hh or 0)
        if ampm:
            if not 1 <= hour <= 12:
                raise ValueError("invalid 12-hour time")
            hour = hour % 12 + (12 if ampm.lower() == "pm" else 0)
        out = dt.datetime(y, mo, d, hour, int(mm or 0), int(ss or 0))
    else:
        raise ValueError("not a date (format the column as a date, not a number)")
    if not 1990 <= out.year <= 2100:
        raise ValueError("year is outside 1990-2100")
    return out, has_time


def load_ledger(data: bytes, file_name: str, decimals: int = 2, mapping: dict | None = None,
                date_order: str = "auto", sheet: str | None = None,
                exclude_bad_rows: bool = False) -> Ledger:
    if date_order not in DATE_ORDERS:
        raise LoadError(f"date_order must be one of {', '.join(DATE_ORDERS)}")
    raw = read_table(data, file_name, sheet)
    mapping = {k: v for k, v in (mapping or guess_mapping(list(raw.columns))).items() if v}
    check_mapping(mapping, list(raw.columns))

    issues = []                      # (row, field, value, problem)
    warnings = []
    out = pd.DataFrame(index=raw.index)
    out["row_no"] = raw.index

    for fld in ("entry_id", "account_code", "account_name", "description", "user", "approver", "source"):
        out[fld] = [clean_text(v) for v in raw[mapping[fld]]] if fld in mapping else ""
    for fld in ("entry_id", "account_code"):
        for row in out.index[out[fld] == ""]:
            issues.append((row, fld, "", "is blank"))

    for fld in ("posting_date", "entry_date"):
        if fld not in mapping:
            out[fld] = pd.NaT
            if fld == "entry_date":
                out["has_time"] = False
            continue
        values = raw[mapping[fld]].tolist()
        order = date_order
        if order == "auto":
            order = detect_date_order(values)
        parsed, times, cache = [], [], {}
        for row, v in zip(raw.index, values):
            key = (type(v), v) if isinstance(v, (str, dt.date)) else None
            result = cache.get(key) if key else None
            if result is None:
                try:
                    result = (*parse_date(v, order), None)
                except ValueError as exc:
                    result = (None, False, str(exc))
                if key:
                    cache[key] = result
            value, has_time, problem = result
            if problem:
                issues.append((row, fld, str(v), problem))
            elif value is None and fld == "posting_date":
                issues.append((row, fld, "", "is blank"))
            parsed.append(value)
            times.append(has_time)
        out[fld] = pd.to_datetime(pd.Series(parsed, index=raw.index, dtype=object)).astype("datetime64[s]")
        if fld == "entry_date":
            out["has_time"] = times

    def amounts(fld):
        result = []
        for row, v in zip(raw.index, raw[mapping[fld]]):
            try:
                result.append(parse_amount(v, decimals))
            except (ValueError, OverflowError) as exc:
                issues.append((row, fld, str(v), str(exc)))
                result.append(0)
        return pd.Series(result, index=raw.index, dtype="int64")

    if "amount" in mapping:
        net = amounts("amount")
        for row, v in zip(raw.index, raw[mapping["amount"]]):
            if _is_blank(v):
                issues.append((row, "amount", "", "is blank"))
        if "dr_cr" in mapping:
            sign = []
            for row, v in zip(raw.index, raw[mapping["dr_cr"]]):
                s = clean_text(v).lower().rstrip(".")
                if s in ("d", "dr", "debit", "s"):
                    sign.append(1)
                elif s in ("c", "cr", "credit", "h"):
                    sign.append(-1)
                else:
                    issues.append((row, "dr_cr", clean_text(v), "must be Dr or Cr"))
                    sign.append(1)
            if (net < 0).any() and (net > 0).any():
                warnings.append("Amounts contain both signs AND there is a Dr/Cr indicator. "
                                "The indicator was applied to the absolute amount.")
            net = net.abs() * pd.Series(sign, index=raw.index)
    else:
        debit, credit = amounts("debit"), amounts("credit")
        both = int(((debit != 0) & (credit != 0)).sum())
        if both:
            warnings.append(f"{both:,} line(s) have both a debit and a credit; the net was used.")
        if (debit < 0).any() or (credit < 0).any():
            warnings.append("Some debit or credit values are negative; they were netted as given.")
        net = debit - credit
    out["net"] = net.astype("int64")
    if sum(abs(int(x)) for x in out["net"]) >= 9 * 10**18:
        raise LoadError("Total ledger value is too large to process exactly. Split the file.")

    issue_df = pd.DataFrame(issues, columns=["row_no", "field", "value", "problem"]).sort_values(
        ["row_no", "field"], ignore_index=True)
    excluded = issue_df.iloc[0:0]
    if len(issue_df):
        bad_rows = sorted(set(issue_df["row_no"]))
        if not exclude_bad_rows:
            sample = "\n".join(f"- row {r.row_no}, {r.field} '{r.value}': {r.problem}"
                               for r in issue_df.head(10).itertuples())
            raise LoadError(f"{len(bad_rows):,} row(s) could not be read:\n{sample}\n"
                            "Fix the file, or choose to exclude unreadable rows.", issue_df)
        # Exclude whole entries, so that a dropped line cannot create a false imbalance.
        bad_ids = set(out.loc[bad_rows, "entry_id"]) - {""}
        drop = out.index.isin(bad_rows) | out["entry_id"].isin(bad_ids)
        warnings.append(f"EXCLUDED {int(drop.sum()):,} line(s) ({len(bad_rows):,} unreadable, plus "
                        "other lines of the same entries). These were NOT tested.")
        excluded = raw.loc[drop].astype(str).copy()
        excluded.insert(0, "row_no", excluded.index)
        problems = issue_df.groupby("row_no").apply(
            lambda g: "; ".join(f"{a}: {b}" for a, b in zip(g["field"], g["problem"])),
            include_groups=False)
        excluded.insert(1, "reason", [problems.get(r, "same entry as an unreadable line")
                                      for r in excluded.index])
        out = out[~drop]
    if out.empty:
        raise LoadError("No readable rows remain.", issue_df)

    zero = int((out["net"] == 0).sum())
    if zero:
        warnings.append(f"{zero:,} line(s) have a zero amount.")
    full_dupes = int(out.drop(columns="row_no").duplicated().sum())
    if full_dupes:
        warnings.append(f"{full_dupes:,} line(s) are exact repeats of another line. Check the "
                        "extract was not appended twice.")
    out = out.reset_index(drop=True)
    stats = {
        "rows_in_file": int(len(raw)),
        "lines_tested": int(len(out)),
        "lines_excluded": int(len(raw) - len(out)),
        "entries": int(out["entry_id"].nunique()),
        "total_debit": int(out.loc[out["net"] > 0, "net"].sum()),
        "total_credit": int(-out.loc[out["net"] < 0, "net"].sum()),
        "first_date": out["posting_date"].min().date().isoformat(),
        "last_date": out["posting_date"].max().date().isoformat(),
    }
    return Ledger(out, mapping, file_name, file_sha256(data), decimals, stats, warnings, excluded)


def reconcile(ledger: Ledger, data: bytes, file_name: str, sheet: str | None = None) -> pd.DataFrame:
    """Completeness: opening balance + ledger movement should equal closing balance."""
    raw = read_table(data, file_name, sheet)
    cols = {_norm(c): c for c in raw.columns}

    def pick(*aliases):
        for a in aliases:
            if a in cols:
                return cols[a]
        raise LoadError(f"Trial balance needs a '{aliases[0]}' column.")

    code = pick("account code", "gl code", "account", "account no", "account number", "ledger")
    opening = pick("opening balance", "opening")
    closing = pick("closing balance", "closing")
    records, seen = [], set()
    for row, r in raw.iterrows():
        account = clean_text(r[code])
        if not account:
            raise LoadError(f"Trial balance row {row}: account code is blank (remove total rows).")
        if account in seen:
            raise LoadError(f"Trial balance lists account {account} more than once.")
        seen.add(account)
        try:
            records.append((account, parse_amount(r[opening], ledger.decimals),
                            parse_amount(r[closing], ledger.decimals)))
        except ValueError as exc:
            raise LoadError(f"Trial balance row {row}: {exc}") from exc
    tb = pd.DataFrame(records, columns=["account_code", "opening", "closing"])
    movement = ledger.lines.groupby("account_code")["net"].sum().rename("movement").reset_index()
    m = tb.merge(movement, on="account_code", how="outer", indicator=True)
    for c in ("opening", "closing", "movement"):
        m[c] = m[c].fillna(0).astype("int64")
    m["difference"] = m["opening"] + m["movement"] - m["closing"]
    m["status"] = ["Not in trial balance" if side == "right_only"
                   else ("Agreed" if diff == 0 else "Difference")
                   for side, diff in zip(m["_merge"], m["difference"])]
    for c in ("opening", "movement", "closing", "difference"):
        m[c] = m[c] / 10**ledger.decimals
    return m.drop(columns="_merge").sort_values("account_code", ignore_index=True)
