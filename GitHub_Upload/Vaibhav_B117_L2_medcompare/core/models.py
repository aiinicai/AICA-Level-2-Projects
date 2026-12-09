"""Data model shared by the pipeline, the UI and both exporters.

No GUI imports here. Everything is a plain dataclass with full type hints so the
Excel and PDF exporters consume the very same objects.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any, Optional

DISCLAIMER = (
    "Automated summary for convenience only. Verify against the original report "
    "and consult a qualified doctor."
)

# Normalised bounding box: (x0, y0, x1, y1) as fractions (0..1) of page width/height.
BBox = tuple[float, float, float, float]


@dataclass
class Word:
    """One word with coordinates in PDF points (origin top-left)."""

    text: str
    x0: float
    x1: float
    top: float
    bottom: float
    conf: float = 1.0
    page: int = 0

    @property
    def height(self) -> float:
        return max(self.bottom - self.top, 0.1)

    @property
    def yc(self) -> float:
        return (self.top + self.bottom) / 2.0


@dataclass
class PageInfo:
    index: int
    width: float
    height: float
    kind: str = "text"  # "text" | "scan"
    char_count: int = 0
    ocr_conf: float = 1.0
    rotation: int = 0  # degrees applied before OCR (0/90/180/270)
    skew: float = 0.0  # degrees corrected by deskew
    image_path: Optional[str] = None  # processed page image (scans only, in session temp)


@dataclass
class Patient:
    name: str = ""            # normalised display name (editable by the user)
    name_raw: str = ""        # as printed
    name_confidence: float = 0.0
    name_source: str = ""     # label that produced it
    name_bbox: Optional[BBox] = None
    name_page: int = 0
    age_years: Optional[float] = None
    age_raw: str = ""
    sex: str = ""             # "M" | "F" | ""
    patient_id: str = ""
    lab: str = ""
    name_order_uncertain: bool = False


@dataclass
class ReportDates:
    collection: Optional[str] = None   # ISO date or ISO datetime "YYYY-MM-DDTHH:MM"
    reported: Optional[str] = None
    registered: Optional[str] = None
    metadata: Optional[str] = None
    used: Optional[str] = None         # the one chosen for ordering
    used_source: str = ""              # collection | reported | registered | metadata | manual | missing
    warnings: list[str] = field(default_factory=list)

    @property
    def used_date(self) -> Optional[str]:
        return self.used[:10] if self.used else None

    @property
    def used_time(self) -> str:
        if self.used and len(self.used) >= 16:
            return self.used[11:16]
        return ""


@dataclass
class Parameter:
    panel: str                      # section header as printed on the report ("" if none)
    raw_name: str
    canonical: Optional[str]        # None => Unmapped
    canonical_panel: str = ""
    value: Optional[float] = None   # numeric value in the units printed on the report
    value_text: str = ""            # printed value text (also used for qualitative)
    operator: str = ""              # "<" or ">" attached to the value
    qualitative: Optional[str] = None
    unit: str = ""                  # normalised unit as printed
    ref_low: Optional[float] = None
    ref_high: Optional[float] = None
    ref_low_inclusive: bool = True
    ref_high_inclusive: bool = True
    ref_text: str = ""              # range text exactly as printed
    ref_tiers: list[dict[str, Any]] = field(default_factory=list)
    ref_note: str = ""              # e.g. "Tier for Male selected"
    flag_printed: str = ""          # "H" | "L" | "C" (critical) | "A" | ""
    flag_computed: str = ""         # "H" | "L" | "N" | ""
    # standardised (canonical-unit) view used for comparison across reports
    value_std: Optional[float] = None
    unit_std: str = ""
    ref_low_std: Optional[float] = None
    ref_high_std: Optional[float] = None
    conversion_note: str = ""
    page: int = 0
    bbox: Optional[BBox] = None
    confidence: float = 1.0
    match_method: str = ""          # exact | fuzzy | user | none
    match_score: float = 0.0
    notes: list[str] = field(default_factory=list)
    suggested_value: Optional[float] = None
    source_file: str = ""
    edited: bool = False
    report_critical: bool = False   # report itself flags the value as critical
    row_id: int = 0

    @property
    def display_name(self) -> str:
        return self.canonical or self.raw_name

    @property
    def is_qualitative(self) -> bool:
        return self.qualitative is not None

    @property
    def is_unmapped(self) -> bool:
        return self.canonical is None


@dataclass
class Narrative:
    title: str
    text: str
    page: int = 0
    bbox: Optional[BBox] = None


@dataclass
class Report:
    source_file: str
    file_hash: str = ""
    page_count: int = 0
    status: str = "Queued"
    error: str = ""
    error_code: str = ""
    patient: Patient = field(default_factory=Patient)
    dates: ReportDates = field(default_factory=ReportDates)
    pages: list[PageInfo] = field(default_factory=list)
    parameters: list[Parameter] = field(default_factory=list)
    narratives: list[Narrative] = field(default_factory=list)
    kind: str = "lab"               # lab | narrative | mixed | empty
    warnings: list[str] = field(default_factory=list)
    sequence: int = 0               # upload order, used to separate same-date reports
    layout_adapter: str = ""
    needs_review_count: int = 0

    @property
    def file_name(self) -> str:
        import os

        return os.path.basename(self.source_file)

    @property
    def sort_key(self) -> tuple[str, str, int]:
        return (self.dates.used_date or "9999-99-99", self.dates.used_time or "00:00", self.sequence)


# ---------------------------------------------------------------------------
# Analysis outputs
# ---------------------------------------------------------------------------

@dataclass
class FlaggedItem:
    panel: str
    name: str
    value_text: str
    unit: str
    ref_text: str
    direction: str          # "above range" | "below range"
    deviation_pct: Optional[float]
    severity: str           # mild | moderate | marked | ""
    description: str = ""
    critical: bool = False
    critical_reason: str = ""
    confidence: float = 1.0
    needs_review: bool = False


@dataclass
class SingleSummary:
    patient_name: str
    age_sex: str
    lab: str
    collection_date: str
    date_source: str
    total: int
    within: int
    outside: int
    needs_review: int
    unmapped: int
    no_range: int = 0
    flagged: list[FlaggedItem] = field(default_factory=list)
    critical: list[FlaggedItem] = field(default_factory=list)
    within_by_panel: dict[str, list[str]] = field(default_factory=dict)
    qualitative_abnormal: list[FlaggedItem] = field(default_factory=list)
    narratives: list[Narrative] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    critical_placeholder: bool = True


@dataclass
class Cell:
    report_idx: int                 # index into Comparison.columns
    value_text: str = ""            # display text (standardised units)
    value: Optional[float] = None
    qualitative: Optional[str] = None
    flag: str = ""                  # H | L | N | "" (computed against own report range)
    ref_low: Optional[float] = None
    ref_high: Optional[float] = None
    ref_text: str = ""
    unit: str = ""
    confidence: float = 1.0
    conversion_note: str = ""
    critical: bool = False
    page: int = 0
    source_file: str = ""


@dataclass
class ColumnInfo:
    label: str
    iso_date: str
    time: str
    report_idx: int
    source_file: str


@dataclass
class ComparisonRow:
    panel: str
    name: str
    unit: str
    cells: dict[int, Cell] = field(default_factory=dict)    # column index -> Cell
    first_idx: Optional[int] = None
    latest_idx: Optional[int] = None
    first_value: Optional[float] = None
    latest_value: Optional[float] = None
    abs_change: Optional[float] = None
    pct_change: Optional[float] = None
    trend: str = ""
    days_between: Optional[int] = None
    range_changed: bool = False
    qualitative: bool = False
    unit_conflict: bool = False
    notes: list[str] = field(default_factory=list)
    abnormal_anywhere: bool = False


@dataclass
class Comparison:
    patient_name: str
    columns: list[ColumnInfo]
    rows: list[ComparisonRow]
    lists: dict[str, list[str]]       # New abnormal / Worsening / Improving / Normalised
    narratives: list[tuple[str, Narrative]] = field(default_factory=list)  # (column label, narrative)
    warnings: list[str] = field(default_factory=list)
    unmapped: list[str] = field(default_factory=list)
    date_from: str = ""
    date_to: str = ""
    source_files: list[str] = field(default_factory=list)


@dataclass
class ReviewIssue:
    report_idx: int
    row_id: int
    reason: str


def to_dict(obj: Any) -> Any:
    """Recursive dataclass -> JSON-able dict (used by the opt-in cache only)."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: to_dict(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
    if isinstance(obj, (list, tuple)):
        return [to_dict(x) for x in obj]
    if isinstance(obj, dict):
        return {str(k): to_dict(v) for k, v in obj.items()}
    return obj


def report_from_dict(d: dict[str, Any]) -> Report:
    def bbox(v: Any) -> Optional[BBox]:
        return tuple(v) if v else None  # type: ignore[return-value]

    pat = Patient(**{**d["patient"], "name_bbox": bbox(d["patient"].get("name_bbox"))})
    dates = ReportDates(**d["dates"])
    pages = [PageInfo(**p) for p in d["pages"]]
    params = [Parameter(**{**p, "bbox": bbox(p.get("bbox"))}) for p in d["parameters"]]
    narr = [Narrative(**{**n, "bbox": bbox(n.get("bbox"))}) for n in d["narratives"]]
    rest = {k: v for k, v in d.items() if k not in ("patient", "dates", "pages", "parameters", "narratives")}
    return Report(patient=pat, dates=dates, pages=pages, parameters=params, narratives=narr, **rest)
