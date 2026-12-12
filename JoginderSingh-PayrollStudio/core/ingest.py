"""Reading source files: sheets, header detection, row/column skipping, profiling.

Rows are never dropped silently. Every row below the header is either loaded
or listed in ``SheetTable.excluded`` with a reason and its Excel row number.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import warnings
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Optional, Sequence

import pandas as pd

from core.log import get_logger
from core.normalize import NormHeader, looks_like_bank_account, mask_value, normalize_header
from core.periods import PeriodGuess, detect_period, to_datetime_value

log = get_logger("ingest")

SUPPORTED_EXTENSIONS = (".xlsx", ".xlsm", ".xls", ".csv")
HEADER_SCAN_ROWS = 30
_TOTAL_LABEL = re.compile(r"^\s*(grand\s*|sub\s*-?\s*)?totals?\b", re.IGNORECASE)
_NUMERIC_TEXT = re.compile(r"^\s*[-+(]?\s*(₹|rs\.?|inr)?\s*[\d,]*\.?\d+\s*\)?\s*$", re.IGNORECASE)


class IngestError(Exception):
    """Raised with a user-friendly message when a file cannot be read."""


# ----------------------------------------------------------------- data classes

@dataclass
class SourceColumn:
    """Profile of one source column (used by mapping)."""

    name: str              # unique display name within the sheet
    original: str          # header text as in the file
    index: int             # 0-based column index in the sheet
    letter: str            # Excel column letter
    norm: NormHeader
    inferred_type: str     # number | date | text | empty
    non_null: int
    unique_ratio: float
    samples: list[str] = field(default_factory=list)
    sensitive: bool = False


@dataclass
class SheetTable:
    """A sheet read into a table with full lineage."""

    file_name: str
    sheet: str
    header_row: int                       # 1-based Excel row number
    data: pd.DataFrame                    # object dtype; includes '_src_row'
    columns: list[SourceColumn]
    excluded: pd.DataFrame                # columns: _src_row, reason
    dropped_columns: list[str]
    title_rows: int
    warnings: list[str] = field(default_factory=list)
    period_guess: Optional[PeriodGuess] = None
    # values of excluded total rows (Excel row -> {column: value}), used as a reconciliation control
    total_rows: dict[int, dict[str, Any]] = field(default_factory=dict)

    @property
    def row_count(self) -> int:
        return len(self.data)

    def column(self, name: str) -> Optional[SourceColumn]:
        return next((c for c in self.columns if c.name == name), None)


@dataclass
class WorkbookInfo:
    """A file loaded into memory: raw grids per sheet."""

    file_name: str
    sha256: str
    sheets: dict[str, pd.DataFrame]  # raw grid, header=None, object dtype

    def sheet_sizes(self) -> dict[str, int]:
        """Non-empty row count per sheet."""
        return {s: int(g.notna().any(axis=1).sum()) for s, g in self.sheets.items()}


# -------------------------------------------------------------------- reading

def col_letter(idx: int) -> str:
    """0-based index -> Excel letters (0 -> A, 26 -> AA)."""
    s = ""
    idx += 1
    while idx:
        idx, r = divmod(idx - 1, 26)
        s = chr(65 + r) + s
    return s


def _clean_cell(v: Any) -> Any:
    if isinstance(v, str):
        v = v.strip()
        return v if v else None
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return v


def _grid(rows: Sequence[Sequence[Any]]) -> pd.DataFrame:
    width = max((len(r) for r in rows), default=0)
    padded = [list(r) + [None] * (width - len(r)) for r in rows]
    # trim trailing fully empty rows (row numbers of the rest are preserved)
    while padded and all(_clean_cell(v) is None for v in padded[-1]):
        padded.pop()
    df = pd.DataFrame(padded, dtype=object)
    if not len(df):
        return df
    df = df.map(_clean_cell).astype(object)
    # use None (never NaN/NaT) for blanks so "v is not None" means "has a value"
    return df.where(df.notna(), None)


def _read_calamine(content: bytes) -> Optional[dict[str, pd.DataFrame]]:
    """Fast Rust-based reader (cached formula values, dates as datetimes).

    Returns None when python-calamine is not installed so callers can fall back.
    """
    try:
        from python_calamine import CalamineWorkbook
    except ImportError:
        return None
    wb = CalamineWorkbook.from_filelike(io.BytesIO(content))
    out: dict[str, pd.DataFrame] = {}
    for name in wb.sheet_names:
        rows = wb.get_sheet_by_name(name).to_python(skip_empty_area=False)
        out[name] = _grid(rows)
    return out


def _read_xlsx(content: bytes) -> dict[str, pd.DataFrame]:
    fast = _read_calamine(content)
    if fast is not None:
        return fast
    import openpyxl

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    out: dict[str, pd.DataFrame] = {}
    try:
        for ws in wb.worksheets:
            rows = list(ws.iter_rows(min_row=1, values_only=True))
            out[ws.title] = _grid(rows)
    finally:
        wb.close()
    return out


def _read_xls(content: bytes) -> dict[str, pd.DataFrame]:
    try:
        fast = _read_calamine(content)
    except Exception:  # noqa: BLE001 - fall back to xlrd for odd legacy files
        fast = None
    if fast is not None:
        return fast
    import xlrd

    book = xlrd.open_workbook(file_contents=content)
    out: dict[str, pd.DataFrame] = {}
    for sh in book.sheets():
        rows = []
        for r in range(sh.nrows):
            row = []
            for c in range(sh.ncols):
                cell = sh.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        row.append(xlrd.xldate_as_datetime(cell.value, book.datemode))
                    except (ValueError, OverflowError):
                        row.append(cell.value)
                elif cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    row.append(None)
                else:
                    row.append(cell.value)
            rows.append(row)
        out[sh.name] = _grid(rows)
    return out


def _read_csv(content: bytes) -> dict[str, pd.DataFrame]:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = content.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:  # pragma: no cover - latin-1 always decodes
        raise IngestError("Could not decode the CSV file.")
    try:
        dialect = csv.Sniffer().sniff(text[:5000], delimiters=",;\t|")
        delim = dialect.delimiter
    except csv.Error:
        delim = ","
    rows = list(csv.reader(io.StringIO(text), delimiter=delim))
    return {"CSV": _grid(rows)}


def load_workbook_bytes(file_name: str, content: bytes) -> WorkbookInfo:
    """Read all sheets of a file into raw grids (no header interpretation)."""
    ext = "." + file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    if ext not in SUPPORTED_EXTENSIONS:
        raise IngestError(
            f"'{file_name}': unsupported file type. Use {', '.join(SUPPORTED_EXTENSIONS)}."
        )
    try:
        if ext in (".xlsx", ".xlsm"):
            sheets = _read_xlsx(content)
        elif ext == ".xls":
            sheets = _read_xls(content)
        else:
            sheets = _read_csv(content)
    except IngestError:
        raise
    except Exception as exc:  # noqa: BLE001 - convert to a friendly message
        log.exception("Failed reading %s", file_name)
        raise IngestError(
            f"'{file_name}' could not be read ({type(exc).__name__}). "
            "Check that it is not password-protected or corrupted."
        ) from exc
    sha = hashlib.sha256(content).hexdigest()
    log.info("Loaded %s: %d sheet(s)", file_name, len(sheets))
    return WorkbookInfo(file_name, sha, sheets)


# ------------------------------------------------------------ header detection

def _is_number(v: Any) -> bool:
    if isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return not pd.isna(v)
    return isinstance(v, str) and bool(_NUMERIC_TEXT.match(v))


def _is_texty(v: Any) -> bool:
    return isinstance(v, str) and not _is_number(v)


def detect_header_row(grid: pd.DataFrame, scan: int = HEADER_SCAN_ROWS) -> int:
    """Return the 0-based index of the most likely header row.

    Score = distinct text (non-numeric) cells in the row, plus a bonus when the
    following rows contain numbers in the same columns. Title rows (one or two
    cells) and data rows (mostly numbers) score lower than real headers.
    """
    if grid.empty:
        return 0
    best_idx, best_score = 0, -1.0
    limit = min(scan, len(grid))
    for i in range(limit):
        row = grid.iloc[i].tolist()
        texts = [str(v).strip().upper() for v in row if _is_texty(v)]
        if len(texts) < 2:
            continue
        distinct = len(set(texts))
        non_empty = sum(v is not None for v in row)
        below = grid.iloc[i + 1: i + 6]
        num_below = 0.0
        if len(below):
            num_below = below.map(_is_number).to_numpy().sum() / len(below)
        score = distinct + 0.25 * min(num_below, distinct) - 0.5 * (non_empty - len(texts))
        if score > best_score:
            best_idx, best_score = i, score
    return best_idx


# ------------------------------------------------------------- sheet planning

# Sheet names that usually hold no monthly data (unless the name also carries a month).
_NON_DATA_SHEET = re.compile(
    r"summary|total|index|\bnotes?\b|read\s*me|instruction|contents|cover|pivot|dashboard|chart|lookup|"
    r"\bmaster\b|working|calc|reconcil|\brecon\b|\bhelp\b",
    re.IGNORECASE,
)
SHEET_HEADER_OVERLAP = 0.5  # share of headings a sheet must share with the main sheet


@dataclass
class SheetPlan:
    """Which sheets of a workbook to load, and why the others were left out."""

    sheets: list[str]                                        # sheets to load, workbook order
    skipped: dict[str, str] = field(default_factory=dict)    # sheet -> reason it was left out
    multi: bool = False                                      # several sheets load as separate months


def _header_set(grid: pd.DataFrame) -> set[str]:
    if grid.empty:
        return set()
    row = grid.iloc[detect_header_row(grid)].tolist()
    return {str(v).strip().upper() for v in row if _is_texty(v) and str(v).strip()}


def plan_sheets(wb: WorkbookInfo, min_overlap: float = SHEET_HEADER_OVERLAP) -> SheetPlan:
    """Decide which sheets of a workbook to load.

    A workbook whose data sheets share their column headings (for example one
    sheet per month) loads every such sheet as a separate source. Empty sheets,
    summary/notes-style sheets and sheets whose headings differ from the main
    (largest) sheet are left out with a reason. Otherwise only the main sheet
    is loaded, as for an ordinary one-month file.
    """
    from core.periods import period_from_text

    sizes = wb.sheet_sizes()
    if not sizes:
        return SheetPlan([])
    skipped: dict[str, str] = {}
    candidates: list[str] = []
    for name, rows in sizes.items():
        if rows <= 1:
            skipped[name] = "empty sheet"
        elif _NON_DATA_SHEET.search(name) and period_from_text(name) is None:
            skipped[name] = "name looks like a summary or notes sheet"
        else:
            candidates.append(name)
    if not candidates:
        main = max(sizes, key=lambda s: sizes[s])
        return SheetPlan([main], {k: v for k, v in skipped.items() if k != main})

    main = max(candidates, key=lambda s: sizes[s])
    ref = _header_set(wb.sheets[main])
    keep = {main}
    for name in candidates:
        if name == main:
            continue
        heads = _header_set(wb.sheets[name])
        overlap = len(ref & heads) / max(1, min(len(ref), len(heads)))
        if len(heads) >= 2 and overlap >= min_overlap:
            keep.add(name)
        else:
            skipped[name] = "column headings differ from the main sheet"
    ordered = [s for s in wb.sheets if s in keep]
    if len(ordered) < 2:
        return SheetPlan([main], skipped)
    log.info("Workbook %s: %d sheets load as separate sources, %d left out",
             wb.file_name, len(ordered), len(skipped))
    return SheetPlan(ordered, skipped, multi=True)


# --------------------------------------------------------------- type profile

def infer_type(values: Sequence[Any]) -> str:
    """Classify a column as number, date, text or empty (80% rule)."""
    vals = [v for v in values if v is not None and not (isinstance(v, float) and pd.isna(v))]
    if not vals:
        return "empty"
    n = len(vals)
    dates = sum(isinstance(v, (datetime, date, pd.Timestamp)) for v in vals)
    nums = sum(_is_number(v) for v in vals)
    if dates / n >= 0.8:
        return "date"
    if nums / n >= 0.8:
        return "number"
    if dates + nums == 0:
        text_dates = sum(
            1 for v in vals[:200]
            if isinstance(v, str) and re.search(r"\d", v) and to_datetime_value(v) is not None
        )
        if text_dates / min(n, 200) >= 0.8:
            return "date"
    return "text"


def _sample_str(v: Any) -> str:
    if isinstance(v, (datetime, pd.Timestamp)):
        return v.strftime("%d-%b-%Y")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def is_sensitive_header(norm: NormHeader, patterns: Sequence[str]) -> bool:
    """True when the header looks like a bank account number column."""
    text = norm.base
    if looks_like_bank_account(norm.original):
        return True
    return any(re.search(p, text, re.IGNORECASE) for p in patterns) or any(
        re.search(p, norm.compact, re.IGNORECASE) for p in patterns
    )


# --------------------------------------------------------------- table build

def build_table(
    wb: WorkbookInfo,
    sheet: str,
    header_row: Optional[int] = None,
    period_synonyms: Sequence[str] = ("MONTH",),
    sensitive_patterns: Sequence[str] = (),
    multi_sheet: bool = False,
) -> SheetTable:
    """Turn a raw sheet grid into a table.

    Args:
        wb: loaded workbook.
        sheet: sheet name.
        header_row: 1-based Excel row of the header; auto-detected when None.
        period_synonyms: header names that identify the period (Month) column.
        sensitive_patterns: regexes identifying bank-account style columns.
        multi_sheet: the sheet is one of several loaded from the same workbook, so the
            sheet name is a better period clue than the (shared) file name.
    """
    if sheet not in wb.sheets:
        raise IngestError(f"Sheet '{sheet}' not found in '{wb.file_name}'.")
    grid = wb.sheets[sheet]
    if grid.empty:
        raise IngestError(f"Sheet '{sheet}' in '{wb.file_name}' is empty.")
    h_idx = detect_header_row(grid) if header_row is None else header_row - 1
    if not 0 <= h_idx < len(grid):
        raise IngestError(f"Header row {h_idx + 1} is outside the sheet (1..{len(grid)}).")

    header_vals = grid.iloc[h_idx].tolist()
    body = grid.iloc[h_idx + 1:].copy()
    body.index = body.index + 1  # Excel row numbers (grid index 0 == row 1)
    warns: list[str] = []

    # ---- columns: drop blank (no header and no data), name unnamed ones
    keep_idx: list[int] = []
    names: list[str] = []
    dropped: list[str] = []
    seen: dict[str, int] = {}
    for ci, hv in enumerate(header_vals):
        col_has_data = body[ci].notna().any() if ci in body.columns else False
        if hv is None or str(hv).strip() == "":
            if not col_has_data:
                dropped.append(f"Column {col_letter(ci)} (blank)")
                continue
            name = f"Column {col_letter(ci)}"
            warns.append(f"Column {col_letter(ci)} has data but no header; named '{name}'.")
        else:
            name = _sample_str(hv).strip()
        key = name.upper()
        if key in seen:
            seen[key] += 1
            new = f"{name} #{seen[key]}"
            warns.append(f"Duplicate header '{name}' in column {col_letter(ci)} renamed '{new}'.")
            name = new
        else:
            seen[key] = 1
        keep_idx.append(ci)
        names.append(name)

    body = body[keep_idx]
    body.columns = names

    # ---- rows: blank, repeated header, total/subtotal (vectorised pre-filter)
    reasons: dict[int, str] = {}
    header_set = {str(h).strip().upper() for h in names}
    filled = body.notna().to_numpy()
    is_str = body.map(lambda v: isinstance(v, str)).to_numpy() if len(body) else filled
    n_filled, n_text = filled.sum(axis=1), is_str.sum(axis=1)
    rep_min = max(3, 0.8 * len(header_set))
    for pos, xl_row in enumerate(body.index):
        if n_filled[pos] == 0:
            reasons[xl_row] = "blank row"
            continue
        if n_text[pos] >= rep_min:
            texts = [str(v).strip().upper() for v in body.iloc[pos].tolist() if isinstance(v, str)]
            if sum(t in header_set for t in texts) >= rep_min:
                reasons[xl_row] = "repeated header row"
                continue
        if 0 < n_text[pos] <= 3:
            vals = body.iloc[pos].tolist()
            if any(isinstance(v, str) and _TOTAL_LABEL.match(v) for v in vals):
                reasons[xl_row] = "total/subtotal row (label)"
    _flag_trailing_sum_rows(body, reasons)

    excluded = pd.DataFrame(
        [{"_src_row": r, "reason": reasons[r]} for r in sorted(reasons)],
        columns=["_src_row", "reason"],
    )
    total_rows = {
        int(r): dict(zip(names, body.loc[r].tolist()))
        for r, why in reasons.items() if "total" in why
    }
    data = body.drop(index=list(reasons.keys()))
    data.insert(0, "_src_row", data.index.astype(int))
    data = data.reset_index(drop=True)

    # ---- column profiles
    cols: list[SourceColumn] = []
    for pos, name in enumerate(names):
        series = data[name]
        nn = series.dropna()
        non_null = nn.tolist()[:5000]  # type inference + samples on a sample
        norm = normalize_header(name)
        sensitive = is_sensitive_header(norm, sensitive_patterns)
        uniq = int(nn.astype(str).nunique()) if len(nn) else 0
        samples_raw: list[str] = []
        for v in non_null:
            s = _sample_str(v)
            if s not in samples_raw:
                samples_raw.append(s)
            if len(samples_raw) >= 5:
                break
        samples = [str(mask_value(s)) for s in samples_raw] if sensitive else samples_raw
        cols.append(
            SourceColumn(
                name=name,
                original=str(header_vals[keep_idx[pos]]) if header_vals[keep_idx[pos]] is not None else name,
                index=keep_idx[pos],
                letter=col_letter(keep_idx[pos]),
                norm=norm,
                inferred_type=infer_type(non_null),
                non_null=int(len(nn)),
                unique_ratio=(uniq / len(nn)) if len(nn) else 0.0,
                samples=samples,
                sensitive=sensitive,
            )
        )

    # ---- period
    syn_keys = {normalize_header(s).compact for s in period_synonyms}
    month_col = next((c.name for c in cols if c.norm.compact in syn_keys and not c.norm.qualifiers), None)
    month_vals = data[month_col].tolist() if month_col else None
    guess = detect_period(month_vals, wb.file_name, sheet, prefer_sheet=multi_sheet)
    if guess.conflict:
        alt = ", ".join(f"{k}: {v:%b-%y}" for k, v in guess.alternatives.items() if v)
        warns.append(f"Period sources disagree ({alt}). Using {guess.source}; please confirm.")

    log.info(
        "Built table %s/%s: header row %d, %d rows loaded, %d excluded, %d columns, %d dropped",
        wb.file_name, sheet, h_idx + 1, len(data), len(excluded), len(cols), len(dropped),
    )
    return SheetTable(
        file_name=wb.file_name,
        sheet=sheet,
        header_row=h_idx + 1,
        data=data,
        columns=cols,
        excluded=excluded,
        dropped_columns=dropped,
        title_rows=h_idx,
        warnings=warns,
        period_guess=guess,
        total_rows=total_rows,
    )


def _to_float(v: Any) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return None if pd.isna(v) else float(v)
    if isinstance(v, str) and _NUMERIC_TEXT.match(v):
        s = re.sub(r"[^\d.\-]", "", v.replace("(", "-"))
        try:
            return float(s)
        except ValueError:
            return None
    return None


def _flag_trailing_sum_rows(body: pd.DataFrame, reasons: dict[int, str]) -> None:
    """Flag up to 3 trailing rows whose numbers equal the sum of the rows above.

    A row qualifies when at least 3 numeric columns with non-zero sums match
    (tolerance 0.5) and at least 80% of its non-zero numeric cells match.
    """
    candidates = [r for r in body.index if r not in reasons][-3:]
    if not candidates:
        return
    num = pd.DataFrame(
        {c: pd.to_numeric(body[c].map(lambda v: None if isinstance(v, bool) else v), errors="coerce")
         for c in body.columns},
        index=body.index,
    ).astype(float)
    if body.map(lambda v: isinstance(v, str)).any().any():
        # numeric text such as "1,23,456" (CSV files)
        num = num.where(num.notna(), body.map(_to_float).astype(float))
    counts = num.notna()
    for r in reversed(candidates):
        mask = (body.index < r) & ~body.index.isin(list(reasons.keys()))
        if mask.sum() < 2:
            continue
        sums = num[mask].sum()
        n_vals = counts[mask].sum()
        row = num.loc[r]
        use = row.notna() & (row != 0) & (n_vals >= 2)
        checked = int(use.sum())
        matched = int(((sums - row).abs() <= 0.5)[use].sum())
        if matched >= 3 and matched >= 0.8 * checked:
            reasons[r] = "total row (equals sum of rows above)"
        else:
            break


def preview(table: SheetTable, n: int = 20, mask_cols: Sequence[str] = ()) -> pd.DataFrame:
    """First ``n`` loaded rows with sensitive columns masked."""
    df = table.data.head(n).copy()
    masked = set(mask_cols) | {c.name for c in table.columns if c.sensitive}
    for c in masked:
        if c in df.columns:
            df[c] = df[c].map(mask_value)
    for c in df.columns:
        if c != "_src_row":
            df[c] = df[c].map(lambda v: "" if v is None else _sample_str(v))
    return df.rename(columns={"_src_row": "Excel row"})
