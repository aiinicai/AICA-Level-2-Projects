"""Pydantic models for configuration (profiles, templates) and mapping state.

The engine never hard-codes column names. Everything that is payroll-specific
lives in a :class:`Profile` loaded from ``config/profiles/*.json``.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from core.normalize import looks_like_bank_account, normalize_header


class FieldType(str, Enum):
    """Data type of a master field."""

    TEXT = "text"
    NUMBER = "number"
    DATE = "date"


class FieldRole(str, Enum):
    """Analytical class of a master field."""

    IDENTIFIER = "identifier"
    DIMENSION = "dimension"
    MEASURE = "measure"


class MeasureGroup(str, Enum):
    """Grouping of measures used by checks, bridges and reports."""

    EARNINGS = "Earnings"
    DEDUCTIONS = "Deductions"
    RATE = "Rate"
    ATTENDANCE = "Attendance"
    TOTAL = "Total"
    OTHER = "Other"


class MasterField(BaseModel):
    """One field of the consolidated data set.

    ``qualifiers`` is derived from the label at creation (e.g. ``BASIC(R)`` ->
    ``["R"]``) and is deliberately *not* recomputed on rename, so the
    rate-vs-earned separation survives a user renaming the field.
    """

    id: str
    label: str
    dtype: FieldType = FieldType.TEXT
    role: FieldRole = FieldRole.DIMENSION
    group: Optional[MeasureGroup] = None
    qualifiers: list[str] = Field(default_factory=list)
    synonyms: list[str] = Field(default_factory=list)
    rate_of: Optional[str] = None          # rate field -> earned field id
    one_time: bool = False                 # one-time / variable payment
    total_of: Optional[MeasureGroup] = None  # e.g. GROSSSALARY = sum(Earnings)
    sensitive: bool = False                # mask everywhere (bank a/c no.)
    period_field: bool = False             # the Month column
    ignored: bool = False
    origin: Literal["profile", "auto", "user"] = "profile"

    @model_validator(mode="after")
    def _derive_qualifiers(self) -> "MasterField":
        if not self.qualifiers:
            self.qualifiers = sorted(normalize_header(self.label).qualifiers)
        else:
            self.qualifiers = sorted(q.upper() for q in self.qualifiers)
        return self

    @model_validator(mode="after")
    def _bank_account_is_sensitive(self) -> "MasterField":
        """A field named like a bank account (Account, A/c No, ...) is always masked.

        A sensitive field is masked text, never an amount: checks, totals and charts
        must not treat it as a number even when the column was typed as number.
        """
        if not self.sensitive and (looks_like_bank_account(self.label) or looks_like_bank_account(self.id)):
            self.sensitive = True
        if self.sensitive:
            self.dtype = FieldType.TEXT
            if self.role == FieldRole.MEASURE:
                self.role = FieldRole.DIMENSION
            self.group = None
            self.total_of = None
            self.rate_of = None
            self.one_time = False
        return self

    @model_validator(mode="after")
    def _check_synonym_qualifiers(self) -> "MasterField":
        own = set(self.qualifiers)
        for syn in self.synonyms:
            sq = set(normalize_header(syn).qualifiers)
            if sq and sq != own:
                raise ValueError(
                    f"Synonym '{syn}' of field '{self.label}' carries qualifier "
                    f"{sorted(sq)} which differs from the field's {sorted(own)}. "
                    "Qualified fields (e.g. rate columns) must never be merged with others."
                )
        return self


class MappingThresholds(BaseModel):
    """Confidence thresholds for automatic mapping."""

    auto: float = 90.0
    suggest: float = 70.0

    @model_validator(mode="after")
    def _order(self) -> "MappingThresholds":
        if not 0 <= self.suggest <= self.auto <= 100:
            raise ValueError("Thresholds must satisfy 0 <= suggest <= auto <= 100")
        return self


class NetCheck(BaseModel):
    """``gross - deductions = net`` check (field ids)."""

    gross: str
    deductions: str
    net: str


class Profile(BaseModel):
    """A field profile describing one kind of periodic data (payroll, sales...)."""

    name: str
    description: str = ""
    version: int = 1
    fy_start_month: int = 4
    primary_key: list[str] = Field(default_factory=list)
    name_field: Optional[str] = None
    net_check: Optional[NetCheck] = None
    leaving_date_field: Optional[str] = None     # flagged when after period end
    key_measures: list[str] = Field(default_factory=list)       # summaries / recon
    summary_dimensions: list[str] = Field(default_factory=list)  # Dimension_Summary
    period_synonyms: list[str] = Field(
        default_factory=lambda: ["MONTH", "PERIOD", "PAY MONTH", "SALARY MONTH"]
    )
    sensitive_header_patterns: list[str] = Field(
        default_factory=lambda: [r"A\s*/?\s*C\s*NO", r"ACCOUNT\s*(NO|NUMBER)", r"ACNO"]
    )
    thresholds: MappingThresholds = Field(default_factory=MappingThresholds)
    amount_tolerance: float = 1.0
    fields: list[MasterField] = Field(default_factory=list)

    @field_validator("fy_start_month")
    @classmethod
    def _month(cls, v: int) -> int:
        if not 1 <= v <= 12:
            raise ValueError("fy_start_month must be between 1 and 12")
        return v

    @model_validator(mode="after")
    def _unique_ids(self) -> "Profile":
        ids = [f.id for f in self.fields]
        dup = {i for i in ids if ids.count(i) > 1}
        if dup:
            raise ValueError(f"Duplicate field ids in profile: {sorted(dup)}")
        known = set(ids)
        for k in self.primary_key:
            if k not in known:
                raise ValueError(f"Primary key field '{k}' is not defined in the profile")
        for f in self.fields:
            if f.rate_of and f.rate_of not in known:
                raise ValueError(f"Field '{f.id}' rate_of '{f.rate_of}' is not defined")
        refs = list(self.key_measures) + list(self.summary_dimensions)
        if self.net_check:
            refs += [self.net_check.gross, self.net_check.deductions, self.net_check.net]
        if self.leaving_date_field:
            refs.append(self.leaving_date_field)
        if self.name_field:
            refs.append(self.name_field)
        missing = [r for r in refs if r not in known]
        if missing:
            raise ValueError(f"Profile refers to undefined field(s): {missing}")
        return self

    def field(self, field_id: str) -> Optional[MasterField]:
        """Return a field by id, or None."""
        return next((f for f in self.fields if f.id == field_id), None)


# --------------------------------------------------------------------------- mapping

CellStatus = Literal["template", "auto", "suggested", "manual", "new", "missing"]


class MappingCell(BaseModel):
    """How one master field is fed from one source (file x sheet)."""

    source_cols: list[str] = Field(default_factory=list)  # >1 means "sum these"
    status: CellStatus = "missing"
    confidence: float = 0.0
    method: str = ""
    confirmed: bool = False
    hint: Optional[str] = None  # best candidate below threshold, for the user

    @property
    def is_sum(self) -> bool:
        return len(self.source_cols) > 1

    @property
    def needs_attention(self) -> bool:
        return self.status == "suggested" and not self.confirmed


TextCase = Literal["as_is", "upper", "title", "lower"]


class CleaningRules(BaseModel):
    """Editable cleaning rules for one profile (config/rules/<profile>.json).

    * ``value_maps``: field id -> {raw value: mapped value} (e.g. STATUS 1 -> Active)
    * ``aliases``: field id -> {variant: canonical} (e.g. department spellings)
    * ``text_case``: field id -> case applied after trimming
    Matching of raw values is case-insensitive and ignores surrounding spaces.
    """

    profile_name: str
    amount_tolerance: float = 1.0
    value_maps: dict[str, dict[str, str]] = Field(default_factory=dict)
    aliases: dict[str, dict[str, str]] = Field(default_factory=dict)
    text_case: dict[str, TextCase] = Field(default_factory=dict)
    flag_negative: bool = True

    @field_validator("amount_tolerance")
    @classmethod
    def _tol(cls, v: float) -> float:
        if v < 0:
            raise ValueError("Tolerance cannot be negative")
        return v


class TemplateEntry(BaseModel):
    """Header -> field rule. ``header_key`` is the normalised header key."""

    header_key: str
    header_example: str
    field_id: str


class SumRule(BaseModel):
    """Sum several source headers into one field (whenever all are present)."""

    field_id: str
    header_keys: list[str]


class MappingTemplate(BaseModel):
    """A saved, reusable mapping (exported/imported as JSON)."""

    name: str
    profile_name: str
    created_at: datetime = Field(default_factory=datetime.now)
    app_version: str = "0.1.0"
    fields: list[MasterField]
    entries: list[TemplateEntry] = Field(default_factory=list)
    sum_rules: list[SumRule] = Field(default_factory=list)
    ignored_header_keys: list[str] = Field(default_factory=list)
