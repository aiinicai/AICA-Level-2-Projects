"""Column mapping engine.

Order of automatic matching for every source column:

1. saved mapping template (header key -> field)       method "template"
2. exact match after normalising case/space/punct.    method "exact"
3. synonym dictionary                                 method "synonym"
4. RapidFuzz similarity adjusted by type/pattern      method "fuzzy"

Columns are assigned greedily by score (one column -> one field per source,
one field <- one column per source unless an explicit sum rule exists).
Scores >= ``thresholds.auto`` are auto-mapped, scores between ``suggest`` and
``auto`` are suggested and need confirmation, anything lower becomes a new
master field (the master list is the union of all headers) with a hint
naming the closest existing field.

Hard rule: :func:`core.normalize.qualifier_conflict` blocks any mapping that
would merge a qualified column such as ``BASIC(R)`` with ``BASIC`` - for
automatic, template and manual mapping alike.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import date
from typing import Iterable, Optional

from pydantic import BaseModel, Field
from rapidfuzz import fuzz

from core.ingest import SourceColumn
from core.log import get_logger
from core.models import (
    FieldRole,
    FieldType,
    MappingCell,
    MappingTemplate,
    MasterField,
    MeasureGroup,
    Profile,
    SumRule,
    TemplateEntry,
)
from core.normalize import NormHeader, normalize_header, qualifier_conflict, slugify

log = get_logger("mapping")

NOT_IN_FILE = "— not in file —"
_METHOD_PRIORITY = {"template": 0, "exact": 1, "synonym": 2, "fuzzy": 3}


class MappingError(ValueError):
    """A mapping request that violates a rule (message is user-facing)."""


@dataclass
class SourceInfo:
    """A mapped source = one sheet of one file."""

    source_id: str
    label: str
    period: Optional[date]
    columns: list[SourceColumn]

    def col(self, name: str) -> Optional[SourceColumn]:
        return next((c for c in self.columns if c.name == name), None)


class MappingState(BaseModel):
    """Complete, serialisable mapping between sources and master fields."""

    fields: list[MasterField]
    sources: list[str] = Field(default_factory=list)
    source_labels: dict[str, str] = Field(default_factory=dict)
    cells: dict[str, dict[str, MappingCell]] = Field(default_factory=dict)
    ignored: dict[str, list[str]] = Field(default_factory=dict)
    thresholds_auto: float = 90.0
    thresholds_suggest: float = 70.0

    # ---------------------------------------------------------------- helpers
    def field(self, field_id: str) -> MasterField:
        f = next((f for f in self.fields if f.id == field_id), None)
        if f is None:
            raise MappingError(f"Unknown field '{field_id}'.")
        return f

    def cell(self, source_id: str, field_id: str) -> MappingCell:
        return self.cells.setdefault(source_id, {}).setdefault(field_id, MappingCell())

    def assigned_columns(self, source_id: str) -> dict[str, str]:
        """column name -> field id for one source."""
        out: dict[str, str] = {}
        for fid, c in self.cells.get(source_id, {}).items():
            for col in c.source_cols:
                out[col] = fid
        return out


# ------------------------------------------------------------------ scoring

def _norm(text: str) -> NormHeader:
    return normalize_header(text)


def _type_adjust(col: SourceColumn, f: MasterField) -> float:
    t = col.inferred_type
    if t == "empty":
        return 0.0
    if f.dtype == FieldType.NUMBER:
        return {"number": 0.0, "date": -20.0, "text": -30.0}.get(t, 0.0)
    if f.dtype == FieldType.DATE:
        # numbers may be Excel date serials (e.g. DOL in some months)
        return {"date": 0.0, "number": -5.0, "text": -15.0}.get(t, 0.0)
    if f.role == FieldRole.IDENTIFIER:
        return 0.0
    return {"text": 0.0, "number": -5.0, "date": -10.0}.get(t, 0.0)


def _pattern_adjust(col: SourceColumn, f: MasterField) -> float:
    if f.role == FieldRole.IDENTIFIER and col.non_null > 5 and col.unique_ratio < 0.8:
        return -15.0
    return 0.0


def _fuzzy(a: NormHeader, b: NormHeader) -> float:
    if a.compact == b.compact:
        return 100.0
    s = max(fuzz.ratio(a.base, b.base), fuzz.token_sort_ratio(a.base, b.base),
            fuzz.ratio(a.compact, b.compact))
    if min(len(a.compact), len(b.compact)) <= 4:
        s = min(s, 60.0)  # short codes (PF/VPF, ESI) must match exactly or by synonym
    return float(s)


def score_column(
    col: SourceColumn, f: MasterField, template_index: Optional[dict[str, str]] = None
) -> tuple[float, str]:
    """Score a source column against a master field. Returns (score, method)."""
    label_n = _norm(f.label)
    if qualifier_conflict(col.norm, label_n, f.qualifiers):
        return 0.0, "blocked"
    if template_index and template_index.get(col.norm.key) == f.id:
        return 100.0, "template"
    fq = frozenset(f.qualifiers)
    if col.norm.compact == label_n.compact and col.norm.qualifiers == fq:
        return 100.0, "exact"
    for syn in f.synonyms:
        sn = _norm(syn)
        if sn.compact == col.norm.compact and sn.qualifiers == col.norm.qualifiers:
            return 95.0, "synonym"
    if col.norm.qualifiers != fq:
        return 0.0, "blocked"
    best = max([_fuzzy(col.norm, label_n)] + [
        _fuzzy(col.norm, _norm(s)) for s in f.synonyms
        if _norm(s).qualifiers == col.norm.qualifiers
    ])
    score = best + _type_adjust(col, f) + _pattern_adjust(col, f)
    return max(0.0, min(99.0, score)), "fuzzy"


# ---------------------------------------------------------------- auto map

def _unique_id(base: str, existing: Iterable[str]) -> str:
    ids = set(existing)
    if base not in ids:
        return base
    i = 2
    while f"{base}_{i}" in ids:
        i += 1
    return f"{base}_{i}"


def new_field_from_column(col: SourceColumn, existing_ids: Iterable[str]) -> MasterField:
    """Create an auto-generated master field from an unmatched header."""
    dtype = {"number": FieldType.NUMBER, "date": FieldType.DATE}.get(col.inferred_type, FieldType.TEXT)
    role = FieldRole.MEASURE if dtype == FieldType.NUMBER else FieldRole.DIMENSION
    group = None
    if role == FieldRole.MEASURE:
        group = MeasureGroup.RATE if "R" in col.norm.qualifiers else MeasureGroup.OTHER
    return MasterField(
        id=_unique_id(slugify(col.name), existing_ids),
        label=col.name,
        dtype=dtype,
        role=role,
        group=group,
        qualifiers=sorted(col.norm.qualifiers),
        sensitive=col.sensitive,
        origin="auto",
    )


def _template_index(template: Optional[MappingTemplate]) -> dict[str, str]:
    return {e.header_key: e.field_id for e in template.entries} if template else {}


def auto_map(
    profile: Profile,
    sources: list[SourceInfo],
    template: Optional[MappingTemplate] = None,
) -> MappingState:
    """Build the master field list and map every source automatically."""
    if template is not None:
        fields = [f.model_copy(deep=True) for f in template.fields]
        have = {f.id for f in fields}
        fields += [f.model_copy(deep=True) for f in profile.fields if f.id not in have]
    else:
        fields = [f.model_copy(deep=True) for f in profile.fields]

    state = MappingState(
        fields=fields,
        thresholds_auto=profile.thresholds.auto,
        thresholds_suggest=profile.thresholds.suggest,
    )
    t_index = _template_index(template)
    t_ignored = set(template.ignored_header_keys) if template else set()
    t_sums = template.sum_rules if template else []

    ordered = sorted(sources, key=lambda s: (s.period is None, s.period or date.max, s.label))
    for src in ordered:
        _map_source(state, src, t_index, t_ignored, t_sums)
    remove_empty_auto_fields(state)
    log.info(
        "Auto-mapped %d source(s) to %d master field(s)", len(sources), len(state.fields)
    )
    return state


def _map_source(
    state: MappingState,
    src: SourceInfo,
    t_index: dict[str, str],
    t_ignored: set[str],
    t_sums: list[SumRule],
) -> None:
    sid = src.source_id
    state.sources.append(sid)
    state.source_labels[sid] = src.label
    state.cells[sid] = {}
    state.ignored[sid] = [c.name for c in src.columns if c.norm.key in t_ignored]
    used_cols: set[str] = set(state.ignored[sid])
    used_fields: set[str] = set()

    # 1. template sum rules
    by_key = {c.norm.key: c for c in src.columns}
    for rule in t_sums:
        cols = [by_key.get(k) for k in rule.header_keys]
        if all(cols) and rule.field_id in {f.id for f in state.fields}:
            names = [c.name for c in cols if c]
            if used_cols.isdisjoint(names) and rule.field_id not in used_fields:
                state.cells[sid][rule.field_id] = MappingCell(
                    source_cols=names, status="template", confidence=100, method="template sum",
                    confirmed=True,
                )
                used_cols.update(names)
                used_fields.add(rule.field_id)

    # 2. scored candidates
    active = [f for f in state.fields if not f.ignored]
    order = {f.id: i for i, f in enumerate(state.fields)}
    cands: list[tuple[float, int, int, str, str, str]] = []
    best_below: dict[str, tuple[float, str]] = {}
    for col in src.columns:
        if col.name in used_cols:
            continue
        for f in active:
            sc, method = score_column(col, f, t_index)
            if sc >= state.thresholds_suggest:
                cands.append((-sc, _METHOD_PRIORITY.get(method, 9), order[f.id], col.name, f.id, method))
            elif sc > best_below.get(col.name, (0.0, ""))[0]:
                best_below[col.name] = (sc, f.label)
    cands.sort()
    for neg, _, _, cname, fid, method in cands:
        if cname in used_cols or fid in used_fields:
            continue
        sc = -neg
        if method == "template":
            status = "template"
        else:
            status = "auto" if sc >= state.thresholds_auto else "suggested"
        state.cells[sid][fid] = MappingCell(
            source_cols=[cname], status=status, confidence=round(sc, 1), method=method,
            confirmed=status != "suggested",
        )
        used_cols.add(cname)
        used_fields.add(fid)

    # 3. leftovers -> new master fields (union of headers)
    for col in src.columns:
        if col.name in used_cols:
            continue
        nf = new_field_from_column(col, [f.id for f in state.fields])
        state.fields.append(nf)
        hint = None
        if col.name in best_below:
            sc, lbl = best_below[col.name]
            hint = f"Closest existing field: {lbl} ({sc:.0f})"
        state.cells[sid][nf.id] = MappingCell(
            source_cols=[col.name], status="new", confidence=100, method="new field",
            confirmed=True, hint=hint,
        )
        used_cols.add(col.name)
        used_fields.add(nf.id)

    # 4. every other field is missing in this source
    for f in state.fields:
        state.cells[sid].setdefault(f.id, MappingCell(status="missing", method="not in file"))
    # fields created by this source must show as missing in earlier sources
    for other in state.sources:
        for f in state.fields:
            state.cells[other].setdefault(f.id, MappingCell(status="missing", method="not in file"))


# ------------------------------------------------------------- manual edits

def set_mapping(
    state: MappingState, src: SourceInfo, field_id: str, cols: list[str]
) -> list[str]:
    """Map ``cols`` (0, 1 or several to sum) of a source to a field.

    Returns informational messages. Raises :class:`MappingError` on a rule
    violation (unknown column, qualifier conflict).
    """
    f = state.field(field_id)
    msgs: list[str] = []
    label_n = _norm(f.label)
    for c in cols:
        sc = src.col(c)
        if sc is None:
            raise MappingError(f"Column '{c}' does not exist in {src.label}.")
        reason = qualifier_conflict(sc.norm, label_n, f.qualifiers)
        if reason:
            raise MappingError(f"Cannot map to '{f.label}': {reason}")
    if len(set(cols)) != len(cols):
        raise MappingError("The same column was selected twice.")

    sid = src.source_id
    assigned = state.assigned_columns(sid)
    for c in cols:
        prev = assigned.get(c)
        if prev and prev != field_id:
            pc = state.cell(sid, prev)
            pc.source_cols = [x for x in pc.source_cols if x != c]
            if not pc.source_cols:
                pc.status, pc.method, pc.confidence, pc.confirmed = "missing", "not in file", 0, True
            msgs.append(f"'{c}' moved from '{state.field(prev).label}' to '{f.label}'.")
        if c in state.ignored.get(sid, []):
            state.ignored[sid].remove(c)
    old = state.cell(sid, field_id)
    released = [c for c in old.source_cols if c not in cols]
    state.cells[sid][field_id] = MappingCell(
        source_cols=list(cols),
        status="manual" if cols else "missing",
        confidence=100 if cols else 0,
        method=("manual sum" if len(cols) > 1 else "manual") if cols else "manual: not in file",
        confirmed=True,
    )
    for r in released:
        msgs.append(f"'{r}' in {src.label} is now unassigned - map it or mark it ignored.")
    remove_empty_auto_fields(state)
    return msgs


def confirm_cell(state: MappingState, source_id: str, field_id: str) -> None:
    """Accept a suggested mapping."""
    c = state.cell(source_id, field_id)
    c.confirmed = True


def confirm_all_suggested(state: MappingState) -> int:
    """Accept every suggested mapping; returns how many were confirmed."""
    n = 0
    for cells in state.cells.values():
        for c in cells.values():
            if c.needs_attention:
                c.confirmed = True
                n += 1
    return n


def ignore_column(state: MappingState, source_id: str, col: str) -> None:
    """Exclude a source column from the consolidation (kept in the audit)."""
    for fid, c in state.cells.get(source_id, {}).items():
        if col in c.source_cols:
            c.source_cols = [x for x in c.source_cols if x != col]
            if not c.source_cols:
                c.status, c.method, c.confidence, c.confirmed = "missing", "not in file", 0, True
    lst = state.ignored.setdefault(source_id, [])
    if col not in lst:
        lst.append(col)
    remove_empty_auto_fields(state)


def remove_empty_auto_fields(state: MappingState) -> list[str]:
    """Drop auto-generated fields that no longer receive any column."""
    removed = []
    for f in list(state.fields):
        if f.origin != "auto":
            continue
        if any(state.cell(s, f.id).source_cols for s in state.sources):
            continue
        state.fields.remove(f)
        for s in state.sources:
            state.cells[s].pop(f.id, None)
        removed.append(f.id)
    return removed


def add_field(
    state: MappingState,
    label: str,
    dtype: FieldType = FieldType.NUMBER,
    role: FieldRole = FieldRole.MEASURE,
    group: Optional[MeasureGroup] = MeasureGroup.OTHER,
) -> MasterField:
    """Add a user-defined master field."""
    label = label.strip()
    if not label:
        raise MappingError("Field name cannot be blank.")
    if any(_norm(f.label).key == _norm(label).key for f in state.fields):
        raise MappingError(f"A field named '{label}' already exists.")
    f = MasterField(
        id=_unique_id(slugify(label), [x.id for x in state.fields]),
        label=label, dtype=dtype, role=role,
        group=group if role == FieldRole.MEASURE else None, origin="user",
    )
    state.fields.append(f)
    for s in state.sources:
        state.cells[s][f.id] = MappingCell(status="missing", method="not in file")
    return f


def delete_field(state: MappingState, field_id: str) -> list[str]:
    """Delete a field; its columns become unassigned. Returns messages."""
    f = state.field(field_id)
    msgs = []
    for s in state.sources:
        c = state.cells[s].pop(field_id, None)
        if c and c.source_cols:
            msgs.append(
                f"{', '.join(c.source_cols)} in {state.source_labels[s]} is now unassigned."
            )
    state.fields.remove(f)
    return msgs


def update_field(state: MappingState, field_id: str, **changes) -> None:
    """Rename or re-type a field. The old label is kept as a synonym."""
    f = state.field(field_id)
    new_label = changes.pop("label", None)
    if new_label and new_label.strip() and new_label.strip() != f.label:
        new_label = new_label.strip()
        if any(x.id != f.id and _norm(x.label).key == _norm(new_label).key for x in state.fields):
            raise MappingError(f"A field named '{new_label}' already exists.")
        nq = set(_norm(new_label).qualifiers)
        if nq and nq != set(f.qualifiers):
            raise MappingError(
                f"'{new_label}' carries qualifier {sorted(nq)}; the field's qualifier is "
                f"{f.qualifiers or 'none'}. Rate and earned fields cannot be renamed into each other."
            )
        if f.label not in f.synonyms:
            f.synonyms.append(f.label)
        f.label = new_label
    for k, v in changes.items():
        if not hasattr(f, k):
            raise MappingError(f"Unknown field attribute '{k}'.")
        setattr(f, k, v)
    if f.role != FieldRole.MEASURE:
        f.group = None
    elif f.group is None:
        f.group = MeasureGroup.OTHER
    if f.origin == "auto":
        f.origin = "user"


# ----------------------------------------------------------------- queries

def unassigned_columns(state: MappingState, sources: list[SourceInfo]) -> dict[str, list[str]]:
    """Columns that are neither mapped nor ignored, per source id."""
    out: dict[str, list[str]] = {}
    for src in sources:
        assigned = state.assigned_columns(src.source_id)
        ign = set(state.ignored.get(src.source_id, []))
        left = [c.name for c in src.columns if c.name not in assigned and c.name not in ign]
        if left:
            out[src.source_id] = left
    return out


def status_counts(state: MappingState) -> dict[str, int]:
    """Count of cells by status (unconfirmed suggestions counted separately)."""
    counts: dict[str, int] = {}
    for s in state.sources:
        for f in state.fields:
            c = state.cell(s, f.id)
            key = "suggested (to confirm)" if c.needs_attention else c.status
            counts[key] = counts.get(key, 0) + 1
    return counts


def blocking_issues(
    state: MappingState, sources: list[SourceInfo], primary_key: list[str]
) -> list[str]:
    """Problems that must be fixed before consolidation."""
    issues: list[str] = []
    n_sugg = sum(c.needs_attention for s in state.sources for c in state.cells[s].values())
    if n_sugg:
        issues.append(f"{n_sugg} suggested mapping(s) need confirmation.")
    for sid, cols in unassigned_columns(state, sources).items():
        issues.append(f"{state.source_labels[sid]}: unassigned column(s) {', '.join(cols)}.")
    for k in primary_key:
        if not any(f.id == k for f in state.fields):
            issues.append(f"Primary key field '{k}' has been deleted.")
            continue
        for sid in state.sources:
            if not state.cell(sid, k).source_cols:
                issues.append(f"{state.source_labels[sid]}: primary key '{state.field(k).label}' is not mapped.")
    return issues


def field_columns(state: MappingState, field_id: str) -> dict[str, list[str]]:
    """source id -> mapped column names for one field."""
    return {s: list(state.cell(s, field_id).source_cols) for s in state.sources}


# --------------------------------------------------------------- templates

def to_template(
    state: MappingState,
    sources: list[SourceInfo],
    name: str,
    profile_name: str,
    include_unconfirmed: bool = True,
) -> MappingTemplate:
    """Capture the current mapping as a reusable template.

    With ``include_unconfirmed=False`` suggested-but-unconfirmed cells are left
    out, so they are suggested again rather than silently accepted.
    """
    entries: dict[str, TemplateEntry] = {}
    sums: dict[str, SumRule] = {}
    ignored: set[str] = set()
    for src in sources:
        sid = src.source_id
        for fid, c in state.cells.get(sid, {}).items():
            if c.needs_attention and not include_unconfirmed:
                continue
            if len(c.source_cols) == 1:
                col = src.col(c.source_cols[0])
                if col:
                    entries[col.norm.key] = TemplateEntry(
                        header_key=col.norm.key, header_example=col.name, field_id=fid
                    )
            elif len(c.source_cols) > 1:
                keys = [src.col(x).norm.key for x in c.source_cols if src.col(x)]
                sums[f"{fid}|{'+'.join(keys)}"] = SumRule(field_id=fid, header_keys=keys)
        for colname in state.ignored.get(sid, []):
            col = src.col(colname)
            if col:
                ignored.add(col.norm.key)
    fields = [f.model_copy(deep=True) for f in state.fields]
    return MappingTemplate(
        name=name, profile_name=profile_name, fields=fields,
        entries=sorted(entries.values(), key=lambda e: e.header_key),
        sum_rules=list(sums.values()), ignored_header_keys=sorted(ignored),
    )


def headers_needing_attention(
    template: MappingTemplate, sources: list[SourceInfo]
) -> dict[str, list[str]]:
    """Headers not covered by a template (new or changed), per source label."""
    known = {e.header_key for e in template.entries} | set(template.ignored_header_keys)
    for r in template.sum_rules:
        known.update(r.header_keys)
    out: dict[str, list[str]] = {}
    for src in sources:
        new = [c.name for c in src.columns if c.norm.key not in known]
        if new:
            out[src.label] = new
    return out


def clone_state(state: MappingState) -> MappingState:
    """Deep copy (used for undo)."""
    return copy.deepcopy(state)
