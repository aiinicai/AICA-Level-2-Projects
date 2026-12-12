"""Session workspace: everything the user has loaded and decided so far.

Kept in ``st.session_state['ws']``. Calculation stays in ``core``; this module
only orchestrates core calls and caches their results.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

import streamlit as st

from core.config import load_profile, load_rules
from core.consolidate import ConsolidationResult, SourceBundle
from core.ingest import SheetTable, WorkbookInfo, build_table
from core.mapping import MappingState, SourceInfo, auto_map, to_template
from core.models import CleaningRules, MappingTemplate, Profile
from core.periods import period_label


@dataclass
class LoadedSource:
    """One selected sheet of one file."""

    source_id: str
    sha: str
    file_name: str
    sheet: str
    table: SheetTable
    header_auto: int
    period: Optional[date]
    period_confirmed: bool = False

    def label(self, multi_sheet: bool) -> str:
        base = f"{period_label(self.period)} | {self.file_name}"
        return f"{base} / {self.sheet}" if multi_sheet else base


@dataclass
class Workspace:
    """All session data."""

    profile_name: str = "payroll"
    files: dict[str, WorkbookInfo] = field(default_factory=dict)       # sha -> workbook
    selected: dict[str, list[str]] = field(default_factory=dict)        # sha -> sheets
    skipped: dict[str, dict[str, str]] = field(default_factory=dict)    # sha -> sheet -> reason left out
    sources: dict[str, LoadedSource] = field(default_factory=dict)      # source id -> source
    mapping: Optional[MappingState] = None
    mapping_stale: bool = True
    template: Optional[MappingTemplate] = None
    undo: list[MappingState] = field(default_factory=list)
    editor_version: int = 0
    rules_: Optional[CleaningRules] = None
    primary_key: Optional[list[str]] = None
    result: Optional[ConsolidationResult] = None
    result_signature: str = ""

    # ----------------------------------------------------------- profile
    @property
    def profile(self) -> Profile:
        return _cached_profile(self.profile_name)

    @property
    def rules(self) -> CleaningRules:
        if self.rules_ is None or self.rules_.profile_name != self.profile_name:
            self.rules_ = load_rules(self.profile_name, self.profile.amount_tolerance)
        return self.rules_

    @rules.setter
    def rules(self, value: CleaningRules) -> None:
        self.rules_ = value

    def effective_primary_key(self) -> list[str]:
        return list(self.primary_key) if self.primary_key is not None else list(self.profile.primary_key)

    # ------------------------------------------------------ consolidation
    def bundles(self) -> list[SourceBundle]:
        """Sources in the form the consolidation engine expects."""
        out = []
        for s in self.ordered_sources():
            multi = len(self.selected.get(s.sha, [])) > 1
            out.append(SourceBundle(s.source_id, s.label(multi), s.file_name, s.sheet, s.period,
                                    s.table.header_row, s.table))
        return out

    def signature(self) -> str:
        """Fingerprint of everything that feeds consolidation."""
        h = hashlib.sha256()
        for s in self.ordered_sources():
            h.update(f"{s.source_id}|{s.period}|{s.table.header_row}|{s.table.row_count}".encode())
        if self.mapping is not None:
            h.update(self.mapping.model_dump_json().encode())
        h.update(self.rules.model_dump_json().encode())
        h.update(",".join(self.effective_primary_key()).encode())
        return h.hexdigest()

    @property
    def result_stale(self) -> bool:
        return self.result is not None and self.result_signature != self.signature()

    # ----------------------------------------------------------- sources
    def ordered_sources(self) -> list[LoadedSource]:
        return sorted(
            self.sources.values(),
            key=lambda s: (s.period is None, s.period or date.max, s.file_name, s.sheet),
        )

    def source_infos(self) -> list[SourceInfo]:
        """Sources in period order as seen by the mapping engine."""
        out = []
        for s in self.ordered_sources():
            multi = len(self.selected.get(s.sha, [])) > 1
            out.append(SourceInfo(s.source_id, s.label(multi), s.period, s.table.columns))
        return out

    def add_source(self, sha: str, sheet: str, header_row: Optional[int] = None) -> LoadedSource:
        """Build (or rebuild) the table of a sheet."""
        wb = self.files[sha]
        prof = self.profile
        table = build_table(
            wb, sheet, header_row,
            period_synonyms=prof.period_synonyms,
            sensitive_patterns=prof.sensitive_header_patterns,
            multi_sheet=self.is_multi_sheet(sha),
        )
        sid = f"{sha[:10]}:{sheet}"
        prev = self.sources.get(sid)
        header_auto = prev.header_auto if prev else table.header_row
        period = table.period_guess.period if table.period_guess else None
        confirmed = False
        if prev and prev.period_confirmed:
            period, confirmed = prev.period, True
        src = LoadedSource(sid, sha, wb.file_name, sheet, table, header_auto, period, confirmed)
        self.sources[sid] = src
        self.mapping_stale = True
        return src

    def is_multi_sheet(self, sha: str) -> bool:
        """True when several sheets of this file are loaded (each is a separate month)."""
        return len(self.selected.get(sha, [])) > 1

    def remove_file(self, sha: str) -> None:
        self.files.pop(sha, None)
        self.selected.pop(sha, None)
        self.skipped.pop(sha, None)
        for sid in [k for k, v in self.sources.items() if v.sha == sha]:
            self.sources.pop(sid)
        self.mapping_stale = True

    def sync_sheets(self, sha: str, sheets: list[str]) -> None:
        """Make loaded sources match the selected sheets of a file.

        When a file switches between one sheet and several, the sheets already loaded
        are rebuilt so their period is re-read in the right order (sheet name first
        for a multi-sheet workbook). Confirmed periods are kept.
        """
        was_multi = self.is_multi_sheet(sha)
        self.selected[sha] = list(sheets)
        for sid in [k for k, v in self.sources.items() if v.sha == sha and v.sheet not in sheets]:
            self.sources.pop(sid)
            self.mapping_stale = True
        rebuild = was_multi != self.is_multi_sheet(sha)
        for sh in sheets:
            src = self.sources.get(f"{sha[:10]}:{sh}")
            if src is None:
                self.add_source(sha, sh)
            elif rebuild:
                self.add_source(sha, sh, src.table.header_row if src.table.header_row != src.header_auto else None)

    # ----------------------------------------------------------- mapping
    def ensure_mapping(self) -> MappingState:
        """(Re)build the mapping when sources changed, preserving decisions.

        Previous decisions are carried forward by turning the current mapping
        into a template, so only new or changed headers need attention.
        """
        infos = self.source_infos()
        if self.mapping is None or self.mapping_stale:
            carry = self.template
            if self.mapping is not None:
                old_infos = [i for i in infos if i.source_id in self.mapping.sources]
                if old_infos:
                    carry = to_template(
                        self.mapping, old_infos, "carry-forward", self.profile_name,
                        include_unconfirmed=False,
                    )
            self.mapping = auto_map(self.profile, infos, carry)
            self.mapping_stale = False
            self.editor_version += 1
        else:
            # keep labels fresh (period may have been edited)
            for i in infos:
                self.mapping.source_labels[i.source_id] = i.label
        return self.mapping

    def remap(self, template: Optional[MappingTemplate]) -> MappingState:
        """Discard current decisions and auto-map again (optionally with a template)."""
        self.template = template
        self.push_undo()
        self.mapping = auto_map(self.profile, self.source_infos(), template)
        self.mapping_stale = False
        self.editor_version += 1
        return self.mapping

    def replace_mapping(self, state: MappingState, template: Optional[MappingTemplate]) -> None:
        """Use a mapping built elsewhere (e.g. an imported grid file); undo-able."""
        self.push_undo()
        self.template = template
        self.mapping = state
        self.mapping_stale = False
        self.editor_version += 1

    def push_undo(self) -> None:
        if self.mapping is not None:
            self.undo.append(self.mapping.model_copy(deep=True))
            self.undo = self.undo[-20:]

    def pop_undo(self) -> bool:
        if not self.undo:
            return False
        self.mapping = self.undo.pop()
        self.editor_version += 1
        return True


class _ProfileCache:
    """Module-level profile cache (reset automatically when modules reload)."""

    def __init__(self) -> None:
        self._data: dict[str, Profile] = {}

    def __call__(self, name: str) -> Profile:
        if name not in self._data:
            self._data[name] = load_profile(name)
        return self._data[name]

    def clear(self) -> None:
        self._data.clear()


_cached_profile = _ProfileCache()


def get_ws() -> Workspace:
    """The session's workspace (created on first use)."""
    if "ws" not in st.session_state:
        st.session_state["ws"] = Workspace()
    return st.session_state["ws"]


def reset_ws() -> None:
    """Forget everything loaded in this session."""
    for k in list(st.session_state.keys()):
        if k != "authenticated":
            del st.session_state[k]
    _cached_profile.clear()
