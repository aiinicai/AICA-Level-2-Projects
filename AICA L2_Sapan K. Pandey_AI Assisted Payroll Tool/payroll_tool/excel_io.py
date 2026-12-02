"""Safe reading of .xls / .xlsx / .csv into a header list and row dicts."""
import csv
import datetime as dt
from pathlib import Path

MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 5000


class FileError(Exception):
    """Unreadable / unsupported / too-large input (validation rule E-09)."""


def _load_rows(p):
    ext = p.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        try:
            return [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
        finally:
            wb.close()
    if ext == ".xls":
        import xlrd
        wb = xlrd.open_workbook(str(p))
        sh = wb.sheet_by_index(0)
        rows = []
        for r in range(sh.nrows):
            row = []
            for c in range(sh.ncols):
                cell = sh.cell(r, c)
                if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    row.append(None)
                elif cell.ctype == xlrd.XL_CELL_DATE:
                    row.append(xlrd.xldate.xldate_as_datetime(cell.value, wb.datemode))
                elif cell.ctype == xlrd.XL_CELL_ERROR:
                    row.append(None)
                else:
                    row.append(cell.value)
            rows.append(row)
        return rows
    if ext == ".csv":
        with open(p, newline="", encoding="utf-8-sig") as f:
            return [list(r) for r in csv.reader(f)]
    raise FileError(f"unsupported file type {ext!r}; use .xls, .xlsx or .csv")


def read_table(path):
    """Return (headers, rows) where rows are dicts keyed by header. Header row is
    the first of the top 10 rows holding at least 3 non-empty text cells."""
    p = Path(path)
    if not p.is_file():
        raise FileError(f"file not found: {path}")
    if p.stat().st_size > MAX_BYTES:
        raise FileError("file larger than 10 MB")
    try:
        rows = _load_rows(p)
    except FileError:
        raise
    except Exception as e:  # corrupt / password protected / wrong format
        raise FileError(f"cannot read {p.name}: {e}")
    if len(rows) > MAX_ROWS + 20:
        raise FileError(f"more than {MAX_ROWS} rows")
    hdr_i = None
    for need in (3, 2):  # prefer a row with 3+ headings; accept 2 for very small files
        for i, r in enumerate(rows[:10]):
            if sum(1 for c in r if isinstance(c, str) and c.strip()) >= need:
                hdr_i = i
                break
        if hdr_i is not None:
            break
    if hdr_i is None:
        raise FileError("could not find a header row")
    headers, seen = [], {}
    for j, c in enumerate(rows[hdr_i]):
        h = str(c).strip() if c is not None and str(c).strip() else f"column_{j + 1}"
        if h in seen:
            seen[h] += 1
            h = f"{h}_{seen[h]}"
        else:
            seen[h] = 1
        headers.append(h)
    out = []
    for r in rows[hdr_i + 1:]:
        if all(c is None or (isinstance(c, str) and not c.strip()) for c in r):
            continue
        r = list(r) + [None] * (len(headers) - len(r))
        out.append(dict(zip(headers, r)))
    return headers, out


def parse_date(v):
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%b-%Y", "%d %b %Y"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"unrecognised date {v!r} (use YYYY-MM-DD)")


def norm_code(v):
    s = str(v).strip() if v is not None else ""
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]
    return s.upper()
