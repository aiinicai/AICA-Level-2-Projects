"""The single data model that feeds BOTH exporters, so Excel and PDF can never disagree.

Everything here is already formatted (strings, numbers, flags). The exporters only lay it out.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from typing import Optional

from core.analyse import (OUT_FLAGS, compare, effective_flag, fmt_num, select_trend_params, summarise_single,
                          TREND_BETTER, TREND_NEW, TREND_NORMALISED, TREND_WORSE)
from core.models import DISCLAIMER, Comparison, ComparisonRow, Narrative, Report, SingleSummary
from core.settings import Settings
from core.validate import needs_review

PLACEHOLDER_NOTE = ("Critical-value thresholds shipped with this software are unreviewed placeholders. "
                    "A doctor must review them before any release.")

_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def sanitise_filename(name: str, max_len: int = 150) -> str:
    """Keep letters, digits, spaces, dot, underscore and hyphen; drop everything else."""
    out = "".join(ch for ch in name if ch.isalnum() or ch in " ._-")
    out = re.sub(r"\s+", " ", out).strip(" .")
    out = out[:max_len].strip(" .")
    if not out:
        out = "Report_Summary"
    if out.split(".")[0].upper() in _RESERVED:
        out = "_" + out
    return out


def default_file_name(patient_name: str, latest_iso_date: str) -> str:
    ymd = (latest_iso_date or dt.date.today().isoformat())[:10].replace("-", "")
    return sanitise_filename(f"{patient_name or 'Patient'}_Report_Summary_{ymd}")


@dataclass
class CellOut:
    text: str
    value: Optional[float]
    flag: str                 # H | L | N | A | ""
    ref_text: str
    confidence: float
    note: str = ""
    critical: bool = False


@dataclass
class RowOut:
    panel: str
    name: str
    unit: str
    cells: list[Optional[CellOut]]            # one per column; None = not on that report (blank, never zero)
    first: Optional[float]
    latest: Optional[float]
    abs_change: Optional[float]
    pct_change: Optional[float]
    trend: str
    days: Optional[int]
    range_changed: bool
    range_note: str
    qualitative: bool
    abnormal_anywhere: bool
    notes: str = ""


@dataclass
class ExtractedOut:
    column: str
    source_file: str
    page: int
    panel: str
    raw_name: str
    canonical: str
    value_text: str
    unit: str
    value_std: str
    unit_std: str
    ref_text: str
    ref_low_std: str
    ref_high_std: str
    flag_printed: str
    flag_computed: str
    confidence: float
    conversion_note: str
    notes: str
    edited: bool
    needs_review: bool


@dataclass
class TrendOut:
    name: str
    unit: str
    labels: list[str]
    dates: list[str]
    values: list[Optional[float]]
    low: list[Optional[float]]
    high: list[Optional[float]]
    flags: list[str]


@dataclass
class ExportModel:
    title: str
    patient_name: str
    patient_line: str
    labs: list[str]
    date_from: str
    date_to: str
    source_files: list[str]
    mode: str                                  # "single" | "multi"
    disclaimer: str
    generated_on: str
    columns: list[str]
    column_dates: list[str]
    rows: list[RowOut]
    abnormal_rows: list[RowOut]
    summary: SingleSummary                     # the latest report
    movement: dict[str, list[str]]
    extracted: list[ExtractedOut]
    review: list[ExtractedOut]
    trends: list[TrendOut]
    narratives: list[tuple[str, Narrative]]
    warnings: list[str]
    unmapped: list[str]
    confidence_threshold: float
    placeholder_note: str = PLACEHOLDER_NOTE
    default_name: str = ""
    report_count: int = 1

    @property
    def n_columns(self) -> int:
        return len(self.columns)


def _row_out(row: ComparisonRow, comp: Comparison) -> RowOut:
    cells: list[Optional[CellOut]] = []
    for ci in range(len(comp.columns)):
        c = row.cells.get(ci)
        if c is None:
            cells.append(None)
            continue
        cells.append(CellOut(c.value_text, c.value, c.flag, c.ref_text, c.confidence, c.conversion_note, c.critical))
    rng_note = ""
    if row.range_changed:
        parts = []
        for ci, c in sorted(row.cells.items()):
            parts.append(f"{c.ref_text or 'no range'} ({comp.columns[ci].label})")
        rng_note = "Reference range changed between reports: " + "; ".join(parts)
    return RowOut(
        panel=row.panel, name=row.name, unit=row.unit, cells=cells, first=row.first_value, latest=row.latest_value,
        abs_change=row.abs_change, pct_change=row.pct_change, trend=row.trend, days=row.days_between,
        range_changed=row.range_changed, range_note=rng_note, qualitative=row.qualitative,
        abnormal_anywhere=row.abnormal_anywhere, notes=" ".join(row.notes),
    )


def _extracted(reports: list[Report], labels: list[str], s: Settings) -> list[ExtractedOut]:
    out: list[ExtractedOut] = []
    for lab, r in zip(labels, reports):
        for p in r.parameters:
            out.append(ExtractedOut(
                column=lab, source_file=r.file_name, page=p.page + 1, panel=p.panel, raw_name=p.raw_name, canonical=p.canonical or "(unmapped)",
                value_text=(p.operator + p.value_text.lstrip("<>=")) if p.value is not None else (p.qualitative or p.value_text),
                unit=p.unit, value_std=fmt_num(p.value_std) if p.value_std is not None and p.qualitative is None else "",
                unit_std=p.unit_std if p.qualitative is None else "", ref_text=p.ref_text,
                ref_low_std=fmt_num(p.ref_low_std), ref_high_std=fmt_num(p.ref_high_std),
                flag_printed=p.flag_printed, flag_computed=p.flag_computed, confidence=round(p.confidence, 3),
                conversion_note=p.conversion_note, notes=" ".join(dict.fromkeys(p.notes)), edited=p.edited, needs_review=needs_review(p, s),
            ))
    return out


def build_model(reports: list[Report], s: Settings, patient_name: Optional[str] = None, trend_pick: Optional[list[str]] = None) -> ExportModel:
    """Build the one model both exporters use. *reports* must all belong to the same patient."""
    comp = compare(reports, s, patient_name)
    ordered = sorted(reports, key=lambda r: r.sort_key)
    latest = ordered[-1]
    name = patient_name or comp.patient_name
    summary = summarise_single(latest, s, name)
    rows = [_row_out(r, comp) for r in comp.rows]
    labels = [c.label for c in comp.columns]
    ex = _extracted(ordered, labels, s)
    picks = select_trend_params(comp, s.max_trend_charts, trend_pick)
    trends: list[TrendOut] = []
    for r in picks:
        idx = [ci for ci in sorted(r.cells) if r.cells[ci].value is not None]
        trends.append(TrendOut(
            name=r.name, unit=r.unit, labels=[labels[i] for i in idx], dates=[comp.columns[i].iso_date for i in idx],
            values=[r.cells[i].value for i in idx], low=[r.cells[i].ref_low for i in idx], high=[r.cells[i].ref_high for i in idx],
            flags=[r.cells[i].flag for i in idx],
        ))
    age_sex = summary.age_sex
    labs = list(dict.fromkeys(r.patient.lab for r in ordered if r.patient.lab))
    m = ExportModel(
        title="Medical Report Summary", patient_name=name, patient_line=age_sex, labs=labs,
        date_from=comp.date_from, date_to=comp.date_to, source_files=[r.file_name for r in ordered],
        mode="single" if len(ordered) == 1 else "multi", disclaimer=DISCLAIMER, generated_on=dt.date.today().isoformat(),
        columns=labels, column_dates=[c.iso_date for c in comp.columns], rows=rows,
        abnormal_rows=[r for r in rows if r.abnormal_anywhere], summary=summary, movement=comp.lists,
        extracted=ex, review=[e for e in ex if e.needs_review or e.canonical == "(unmapped)"], trends=trends,
        narratives=comp.narratives, warnings=comp.warnings, unmapped=comp.unmapped, confidence_threshold=s.confidence_threshold,
        default_name=default_file_name(name, comp.date_to), report_count=len(ordered),
    )
    return m
