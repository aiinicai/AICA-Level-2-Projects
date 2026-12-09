"""Analysis engine: single-report summary and multi-report comparison with trend labels.

Descriptive only. Values are described against the reference range printed on their own
report ("above range", "below range"). No diagnosis, no advice.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Optional

from . import ranges as rg
from .models import (Cell, ColumnInfo, Comparison, ComparisonRow, FlaggedItem, Narrative, Parameter, Report,
                     SingleSummary)
from .parameters import critical_thresholds, glossary
from .settings import Settings

OUT_FLAGS = ("H", "L", "A")

TREND_NEW = "New abnormal"
TREND_WORSE = "Worsening"
TREND_BETTER = "Improving"
TREND_NORMALISED = "Normalised"
TREND_CHANGED = "Changed within range"
TREND_STABLE = "Stable"
TREND_QUAL_CHANGED = "Changed"
TREND_QUAL_SAME = "Unchanged"
TREND_NA = "Not assessable"
TREND_SINGLE = "Single value"
TREND_UNITS = "Units differ"


def effective_flag(p: Parameter) -> str:
    """Flag computed from the report's own range; falls back to the printed flag when no range was readable."""
    if p.flag_computed in ("H", "L", "N", "A"):
        return p.flag_computed
    if p.flag_printed in ("H", "L"):
        return p.flag_printed
    if p.flag_printed in ("A", "C"):
        return "A"
    return ""


def fmt_num(v: Optional[float]) -> str:
    if v is None:
        return ""
    if abs(v) >= 10000:
        return f"{v:.0f}"
    s = f"{v:.4g}"
    if "e" in s:
        s = f"{v:.6f}".rstrip("0").rstrip(".")
    return s


def display_value(p: Parameter) -> str:
    """Value text in the parameter's standard unit (what the comparison shows)."""
    if p.qualitative is not None:
        return p.qualitative
    if p.value_std is None:
        return (p.operator + p.value_text.lstrip("<>=")) if p.value_text else ""
    if p.conversion_note and p.value_std != p.value:
        return p.operator + fmt_num(p.value_std)
    return p.value_text or (p.operator + fmt_num(p.value_std))


def panel_of(p: Parameter) -> str:
    return p.canonical_panel or p.panel or "Other"


def row_key(p: Parameter) -> str:
    return (p.canonical or ("~" + re.sub(r"[^a-z0-9]+", " ", p.raw_name.lower()).strip())).lower()


def deviation_of(p: Parameter) -> tuple[str, Optional[float]]:
    return rg.deviation(p.value, p.ref_low, p.ref_high, p.ref_low_inclusive, p.ref_high_inclusive)


def critical_reason(p: Parameter) -> str:
    if p.report_critical or p.flag_printed == "C":
        return "The report itself flags this value as critical."
    thr = critical_thresholds().get("thresholds", {}).get(p.canonical or "")
    v = p.value_std
    if thr and v is not None:
        if thr.get("low") is not None and v <= thr["low"]:
            return f"Below the placeholder critical threshold ({thr['low']:g} {thr['unit']}). Thresholds are unreviewed placeholders."
        if thr.get("high") is not None and v >= thr["high"]:
            return f"Above the placeholder critical threshold ({thr['high']:g} {thr['unit']}). Thresholds are unreviewed placeholders."
    return ""


def _item(p: Parameter, s: Settings) -> FlaggedItem:
    f = effective_flag(p)
    direction, pct = deviation_of(p)
    if f == "H":
        d = "above range"
    elif f == "L":
        d = "below range"
    else:
        d = "different from the expected result"
        pct = None
    cr = critical_reason(p)
    gl = glossary().get(p.canonical or "", "")
    return FlaggedItem(
        panel=panel_of(p), name=p.display_name, value_text=(p.operator + p.value_text.lstrip("<>=")) if p.value is not None else (p.qualitative or p.value_text),
        unit=p.unit, ref_text=p.ref_text, direction=d, deviation_pct=pct, severity=s.severity(pct) if f in ("H", "L") else "",
        description=gl, critical=bool(cr), critical_reason=cr, confidence=p.confidence, needs_review=p.confidence < s.confidence_threshold,
    )


def summarise_single(report: Report, s: Settings, patient_name: Optional[str] = None) -> SingleSummary:
    pt = report.patient
    age_sex = ""
    if pt.age_years is not None or pt.sex:
        a = pt.age_raw or (f"{pt.age_years:g} Y" if pt.age_years is not None else "")
        age_sex = " / ".join(x for x in (a, {"M": "Male", "F": "Female"}.get(pt.sex, "")) if x)
    params = report.parameters
    within = sum(1 for p in params if effective_flag(p) == "N")
    outside = [p for p in params if effective_flag(p) in OUT_FLAGS]
    no_range = sum(1 for p in params if effective_flag(p) == "")
    review = sum(1 for p in params if p.confidence < s.confidence_threshold)
    sm = SingleSummary(
        patient_name=patient_name or pt.name or "Unknown patient", age_sex=age_sex, lab=pt.lab,
        collection_date=(report.dates.used or "")[:16].replace("T", " "), date_source=report.dates.used_source,
        total=len(params), within=within, outside=len(outside), needs_review=review,
        unmapped=sum(1 for p in params if p.canonical is None), no_range=no_range,
        narratives=list(report.narratives), warnings=list(report.warnings),
    )
    items = [_item(p, s) for p in outside]
    items.sort(key=lambda i: (i.panel.lower(), 0 if i.critical else 1, i.name.lower()))
    sm.flagged = items
    sm.critical = [i for i in items if i.critical]
    for p in params:
        f = effective_flag(p)
        if f == "N":
            sm.within_by_panel.setdefault(panel_of(p), []).append(f"{p.display_name} {display_value(p)} {p.unit_std or p.unit}".strip())
        elif f == "":
            sm.within_by_panel.setdefault(panel_of(p) + " (no reference range printed)", []).append(f"{p.display_name} {display_value(p)} {p.unit_std or p.unit}".strip())
    sm.qualitative_abnormal = [_item(p, s) for p in outside if p.qualitative is not None]
    return sm


# ---------------------------------------------------------------------------------------------
# Trend labelling
# ---------------------------------------------------------------------------------------------

def _state(flag: str) -> Optional[str]:
    if flag == "N":
        return "in"
    if flag in OUT_FLAGS:
        return "out"
    return None


def _dist(c: Cell) -> Optional[float]:
    """Deviation beyond the nearest limit of the cell's own range (percent); 0 when inside."""
    if c.value is None:
        return None
    _d, pct = rg.deviation(c.value, c.ref_low, c.ref_high)
    if pct is not None:
        return pct
    f = c.flag
    if f == "H" and c.ref_high is not None:
        return abs(c.value - c.ref_high) * 1e6          # limit of zero: keep an ordering
    if f == "L" and c.ref_low is not None:
        return abs(c.ref_low - c.value) * 1e6
    return 0.0


def trend_label(first: Cell, latest: Cell, pct_change: Optional[float], threshold_pct: float) -> str:
    """Trend judged against each report's own reference range (see the table in the spec)."""
    if first.qualitative is not None or latest.qualitative is not None:
        a = re.sub(r"[\s\-]", "", (first.qualitative or first.value_text or "")).lower()
        b = re.sub(r"[\s\-]", "", (latest.qualitative or latest.value_text or "")).lower()
        return TREND_QUAL_SAME if a == b else TREND_QUAL_CHANGED
    sf, sl = _state(first.flag), _state(latest.flag)
    if sf is None or sl is None:
        return TREND_NA
    if sf == "in" and sl == "out":
        return TREND_NEW
    if sf == "out" and sl == "in":
        return TREND_NORMALISED
    if sf == "out" and sl == "out":
        d1, d2 = _dist(first), _dist(latest)
        if d1 is None or d2 is None:
            return TREND_NA
        if abs(d2 - d1) < 1e-9:
            return TREND_STABLE
        return TREND_BETTER if d2 < d1 else TREND_WORSE
    if pct_change is not None and abs(pct_change) >= threshold_pct:
        return TREND_CHANGED
    return TREND_STABLE


# ---------------------------------------------------------------------------------------------
# Comparison
# ---------------------------------------------------------------------------------------------

def _col_label(iso_date: str, time: str, dup_index: int, dup_total: int) -> str:
    try:
        d = dt.date.fromisoformat(iso_date)
        lab = d.strftime("%d %b %Y")
    except ValueError:
        lab = iso_date or "No date"
    if dup_total > 1:
        lab += f" {time}" if time else f" ({dup_index + 1})"
    return lab


def make_cell(col_idx: int, p: Parameter) -> Cell:
    f = effective_flag(p)
    return Cell(
        report_idx=col_idx, value_text=display_value(p), value=p.value_std if p.qualitative is None else None,
        qualitative=p.qualitative, flag=f, ref_low=p.ref_low_std, ref_high=p.ref_high_std,
        ref_text=p.ref_text, unit=p.unit_std or p.unit, confidence=p.confidence, conversion_note=p.conversion_note,
        critical=bool(critical_reason(p)), page=p.page, source_file=p.source_file,
    )


def compare(reports: list[Report], s: Settings, patient_name: Optional[str] = None) -> Comparison:
    """Earliest to latest. Same-date reports become separate columns (ordered by time, then upload order)."""
    ordered = sorted(reports, key=lambda r: r.sort_key)
    by_date: dict[str, int] = {}
    for r in ordered:
        by_date[r.dates.used_date or ""] = by_date.get(r.dates.used_date or "", 0) + 1
    seen: dict[str, int] = {}
    columns: list[ColumnInfo] = []
    for i, r in enumerate(ordered):
        d = r.dates.used_date or ""
        k = seen.get(d, 0)
        seen[d] = k + 1
        columns.append(ColumnInfo(_col_label(d, r.dates.used_time, k, by_date[d]), d, r.dates.used_time, i, r.source_file))

    rows: dict[str, ComparisonRow] = {}
    order: list[str] = []
    panel_first: dict[str, int] = {}
    for ci, r in enumerate(ordered):
        used: set[str] = set()
        for p in r.parameters:
            key = row_key(p)
            if key in used:
                continue                        # duplicate name inside one report: first value only
            used.add(key)
            pn = panel_of(p)
            panel_first.setdefault(pn, len(panel_first))
            if key not in rows:
                rows[key] = ComparisonRow(panel=pn, name=p.display_name, unit=p.unit_std or p.unit)
                order.append(key)
            rows[key].cells[ci] = make_cell(ci, p)
    cmp_rows = [rows[k] for k in order]
    cmp_rows.sort(key=lambda r: (panel_first.get(r.panel, 99), 0))       # stable: keeps first-seen order inside a panel

    for row in cmp_rows:
        _finish_row(row, columns, s)

    lists = {TREND_NEW: [], TREND_WORSE: [], TREND_BETTER: [], TREND_NORMALISED: []}
    for row in cmp_rows:
        if row.trend in lists and row.first_idx is not None and row.latest_idx is not None:
            f, l = row.cells[row.first_idx], row.cells[row.latest_idx]
            lists[row.trend].append(f"{row.name}: {f.value_text} → {l.value_text} {row.unit}".strip())

    comp = Comparison(
        patient_name=patient_name or next((r.patient.name for r in ordered if r.patient.name), "Unknown patient"),
        columns=columns, rows=cmp_rows, lists=lists,
        narratives=[(columns[i].label, n) for i, r in enumerate(ordered) for n in r.narratives],
        date_from=next((c.iso_date for c in columns if c.iso_date), ""), date_to=next((c.iso_date for c in reversed(columns) if c.iso_date), ""),
        source_files=[r.source_file for r in ordered],
    )
    for i, r in enumerate(ordered):
        for w in r.warnings:
            comp.warnings.append(f"{columns[i].label}: {w}")
    comp.unmapped = sorted({row.name for row in cmp_rows if row.name and rows_unmapped(row, reports)})
    return comp


def rows_unmapped(row: ComparisonRow, reports: list[Report]) -> bool:
    for r in reports:
        for p in r.parameters:
            if p.display_name == row.name and p.canonical is None:
                return True
    return False


def _finish_row(row: ComparisonRow, cols: list[ColumnInfo], s: Settings) -> None:
    idxs = sorted(row.cells)
    row.qualitative = any(c.qualitative is not None for c in row.cells.values())
    row.abnormal_anywhere = any(c.flag in OUT_FLAGS for c in row.cells.values())
    # reference ranges that changed between reports
    ranges = {(None if c.ref_low is None else round(c.ref_low, 6), None if c.ref_high is None else round(c.ref_high, 6))
              for c in row.cells.values() if c.ref_low is not None or c.ref_high is not None}
    row.range_changed = len(ranges) > 1
    usable = [i for i in idxs if row.cells[i].value is not None or row.cells[i].qualitative is not None]
    # a numeric value that could not be converted to the standard unit cannot be compared
    bad_units = [i for i in idxs if row.cells[i].value is None and row.cells[i].qualitative is None and row.cells[i].value_text]
    if bad_units:
        row.unit_conflict = True
        row.notes.append("A value was printed in a unit that could not be converted; it is shown but not compared.")
    if not usable:
        row.trend = TREND_UNITS if row.unit_conflict else ""
        return
    row.first_idx, row.latest_idx = usable[0], usable[-1]
    first, latest = row.cells[row.first_idx], row.cells[row.latest_idx]
    if row.first_idx == row.latest_idx:
        row.trend = TREND_SINGLE if not row.unit_conflict else TREND_UNITS
        row.first_value = row.latest_value = first.value
        return
    row.first_value, row.latest_value = first.value, latest.value
    if first.value is not None and latest.value is not None:
        row.abs_change = latest.value - first.value
        row.pct_change = (row.abs_change / abs(first.value) * 100.0) if first.value else None
    d1, d2 = cols[row.first_idx].iso_date, cols[row.latest_idx].iso_date
    if d1 and d2:
        try:
            row.days_between = (dt.date.fromisoformat(d2) - dt.date.fromisoformat(d1)).days
        except ValueError:
            row.days_between = None
    row.trend = trend_label(first, latest, row.pct_change, s.trend_change_threshold_pct)
    if row.unit_conflict:
        row.notes.append("Some values were excluded from the trend because their unit could not be converted.")


def select_trend_params(comp: Comparison, max_n: int = 12, chosen: Optional[list[str]] = None) -> list[ComparisonRow]:
    """Abnormal and changed parameters first (max_n by default); the user may pick others."""
    numeric = [r for r in comp.rows if not r.qualitative and sum(1 for c in r.cells.values() if c.value is not None) >= 2]
    if chosen:
        by_name = {r.name: r for r in numeric}
        return [by_name[n] for n in chosen if n in by_name]
    priority = {TREND_WORSE: 0, TREND_NEW: 1, TREND_BETTER: 2, TREND_NORMALISED: 3, TREND_CHANGED: 4}
    flagged = [r for r in numeric if r.trend in priority or r.abnormal_anywhere]
    flagged.sort(key=lambda r: (priority.get(r.trend, 5), r.panel, r.name))
    return flagged[:max_n]
