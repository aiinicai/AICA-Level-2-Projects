"""Excel / CSV supporting documents (vendor ledgers, loan schedules) wrapped like DocText."""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

import pandas as pd


def _plain(x) -> str:
    """Numbers as plain digits (no 2.83788e+09), whole numbers without '.0'."""
    if isinstance(x, float):
        if pd.isna(x):
            return ""
        return f"{x:.0f}" if x == int(x) else f"{x:.2f}"
    return str(x)


@dataclass
class TableDoc:
    name: str
    sheets: dict                       # sheet name -> DataFrame (every sheet of the workbook)
    pages: list = field(default_factory=list)
    scanned_pages: int = 0
    review_pages: list = field(default_factory=list)

    @property
    def df(self) -> pd.DataFrame:
        return next(iter(self.sheets.values()))

    @property
    def text(self) -> str:
        parts = []
        for sh, df in self.sheets.items():
            parts.append(f"=== Sheet: {sh} ===")
            parts.append(compact_text(df))
        return "\n".join(parts)

    def sheet_with(self, *keyword_groups) -> pd.DataFrame:
        """First sheet that has a column for every keyword group (e.g. ('pan',), ('date',))."""
        for df in self.sheets.values():
            if all(find_col(df, *g) for g in keyword_groups):
                return df
        return self.df


def _is_num(s: str) -> bool:
    try:
        float(s.replace(",", ""))
        return True
    except ValueError:
        return False


def compact_text(df: pd.DataFrame, only_with_amounts: bool = False, header_rows: int = 3) -> str:
    """One line per row with only the non-empty cells, joined by ' | '.

    Schedules that copy the MCA layout have long particulars and many empty columns; a fixed-width
    dump pads every row with hundreds of spaces. With only_with_amounts=True, rows whose numbers are
    all zero are dropped (the first `header_rows` rows are always kept as column headings)."""
    cols = [c for c in df.columns if not str(c).startswith("Unnamed")]
    lines = []
    if cols:
        lines.append(" | ".join(str(c) for c in df.columns if not str(c).startswith("Unnamed")))
    for i, (_, row) in enumerate(df.iterrows()):
        cells = [re.sub(r"\s+", " ", _plain(v)).strip() for v in row.tolist()]
        cells = [c for c in cells if c and c.lower() not in ("nan", "none", "nat")]
        if not cells:
            continue
        if only_with_amounts and i >= header_rows:
            nums = [float(c.replace(",", "")) for c in cells if _is_num(c)]
            if not any(abs(n) > 0 for n in nums):
                continue
        lines.append(" | ".join(cells))
    return "\n".join(lines)


def read_table(data: bytes, name: str) -> TableDoc:
    if name.lower().endswith(".csv"):
        sheets = {"Sheet1": pd.read_csv(io.BytesIO(data))}
    else:
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None)
    for df in sheets.values():
        df.columns = [str(c).strip() for c in df.columns]
    return TableDoc(name, sheets, pages=[None] * len(sheets))


def find_col(df: pd.DataFrame, *keywords: str) -> str | None:
    """First column whose header contains any keyword (case-insensitive)."""
    for c in df.columns:
        low = c.lower()
        if any(k in low for k in keywords):
            return c
    return None
