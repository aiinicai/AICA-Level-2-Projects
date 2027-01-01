"""Server-side working state for one analyst session: uploaded files, mappings, validated ledgers,
overrides, FY+1 scenarios, chat and report items.

No global state: the web server creates one Workspace and keeps it on ``app.state``. All calculations
are delegated to the pure functions in the other modules; this class only holds inputs and caches.
"""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from . import budget_build as BB
from . import drivers as D
from . import loaders, mapping, pipeline as P
from . import scenarios as S
from . import variance as V
from .qa_curated import QAResult
from .store import Store

KINDS: dict[str, tuple[str, bool]] = {
    "budget": ("Budget (current year)", True),
    "actual": ("Actuals (year to date)", True),
    "ly": ("Last-year actuals", False),
    "headcount": ("Headcount plan", False),
    "volume": ("Volume / units", False),
}
LEDGER_KINDS = ("budget", "actual", "ly")
SAMPLE_FILES = {"budget": "sample_budget.xlsx", "actual": "sample_actuals.xlsx", "ly": "sample_ly_actuals.xlsx",
                "headcount": "sample_headcount.xlsx", "volume": "sample_volume.xlsx"}


@dataclass
class Slot:
    kind: str
    name: str
    content: bytes
    sheets: list[str] = field(default_factory=list)
    sheet: str | None = None
    raw: pd.DataFrame | None = None
    mapping: dict[str, str | None] = field(default_factory=dict)
    report: object | None = None      # validate.ValidationReport for ledgers
    table: pd.DataFrame | None = None  # parsed headcount / volume
    error: str = ""
    sample: bool = False

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.content).hexdigest()[:12]


class Workspace:
    def __init__(self, data_dir: Path, store: Store | None = None) -> None:
        self.data_dir = Path(data_dir)
        self.store = store
        self._restoring = False
        self._pending: dict | None = None   # saved scenarios / driver grid, applied once the model exists
        self.lock = threading.RLock()
        self.slots: dict[str, Slot] = {}
        self.version = 0
        self.overrides: dict[str, float] = {}
        self.scenarios: dict[str, S.Scenario] | None = None
        self.active_scenario = "Base"
        self.driver_grid: pd.DataFrame | None = None
        self.grid_sig: object = None
        self.chat: list[QAResult] = []
        self.report: list[dict] = []
        self.events: list[dict] = []           # activity log of this run (also written to SQLite when saving is on)
        self._models: "OrderedDict[tuple, P.Model]" = OrderedDict()
        if store is not None:
            self.restore()

    # ------------------------------------------------------------------ activity log
    def log(self, event: str, **detail: object) -> None:
        """Append one line to the activity log. Never put file contents or keys in ``detail``."""
        if self._restoring:
            return
        ts = datetime.now().isoformat(timespec="seconds")
        with self.lock:
            self.events.append({"id": len(self.events) + 1, "ts": ts, "event": event, "detail": detail})
            if self.store is not None:
                self.store.log_event(ts, event, detail)

    def activity(self, limit: int = 500) -> list[dict]:
        if self.store is not None:
            rows = self.store.load_log(limit)
            if rows or self.store.ok:
                return rows
        return list(reversed(self.events))[:limit]

    # ------------------------------------------------------------------ saving (SQLite, best effort)
    def _persist_files(self) -> None:
        if self.store is None or self._restoring:
            return
        self.store.save_files([{"kind": k, "name": s.name, "content": s.content, "sheet": s.sheet, "mapping": s.mapping, "sample": s.sample}
                               for k, s in self.slots.items()])

    def save_state(self) -> None:
        """Save overrides and (once built) the FY+1 scenarios with the driver grid."""
        if self.store is None or self._restoring:
            return
        with self.lock:
            self.store.put("overrides", self.overrides)
            self.store.put("active_scenario", self.active_scenario)
            if self.scenarios is not None:
                self.store.put("scenarios", self.snapshot_scenarios())

    def restore(self) -> None:
        """Reload what the last run saved. A bad or missing file just means starting empty."""
        assert self.store is not None
        files = self.store.load_files()
        if not files:
            return
        with self.lock:
            self._restoring = True
            try:
                for f in files:
                    slot = self.set_file(f["kind"], f["name"], f["content"], sample=f["sample"], sheet=f["sheet"])
                    if slot.error == "" and f["mapping"] and slot.kind in LEDGER_KINDS and f["mapping"] != slot.mapping:
                        self.set_mapping(f["kind"], f["mapping"])
                ov = self.store.get("overrides", {})
                self.overrides = {str(k): float(v) for k, v in ov.items()} if isinstance(ov, dict) else {}
                sc = self.store.get("scenarios")
                self._pending = {"scenarios": sc, "active": self.store.get("active_scenario", "Base")} if isinstance(sc, str) else None
            finally:
                self._restoring = False

    # ------------------------------------------------------------------ files
    def _bump(self) -> None:
        self.version += 1
        self._models.clear()
        self.scenarios = None
        self.driver_grid = None
        self.grid_sig = None
        if not self._restoring:                   # new data invalidates saved scenarios and grid
            self._pending = None
            if self.store is not None:
                self.store.delete("scenarios", "active_scenario")

    def has_sample_files(self) -> bool:
        return (self.data_dir / SAMPLE_FILES["budget"]).exists()

    def set_file(self, kind: str, name: str, content: bytes, sample: bool = False, sheet: str | None = None) -> Slot:
        if kind not in KINDS:
            raise KeyError(kind)
        with self.lock:
            slot = Slot(kind, name, content, sample=sample)
            try:
                slot.sheets = loaders.list_sheets(content, name)
                slot.sheet = sheet or (None if slot.sheets == ["(csv)"] else slot.sheets[0])
                slot.raw = loaders.read_table(content, name, slot.sheet)
                slot.mapping = mapping.suggest_mapping(list(slot.raw.columns)) if kind in LEDGER_KINDS else {}
                self._process(slot)
            except loaders.LoadError as exc:
                slot.error = str(exc)
            self.slots[kind] = slot
            self._bump()
            self._persist_files()
            rep = slot.report
            self.log("File loaded", kind=kind, file=name, sha256=slot.digest, rows_in=getattr(rep, "rows_in", None),
                     accepted=getattr(rep, "n_accepted", None), rejected=getattr(rep, "n_rejected", None), sample=sample, error=slot.error or None)
            return slot

    def set_mapping(self, kind: str, new_mapping: dict[str, str | None], sheet: str | None = None) -> Slot:
        with self.lock:
            slot = self.slots[kind]
            if sheet and sheet != slot.sheet:
                slot.sheet = sheet
                slot.raw = loaders.read_table(slot.content, slot.name, sheet)
                if not new_mapping:
                    new_mapping = mapping.suggest_mapping(list(slot.raw.columns))
            slot.mapping = {k: (v or None) for k, v in new_mapping.items()}
            self._process(slot)
            self._bump()
            self._persist_files()
            rep = slot.report
            self.log("Column mapping changed", kind=kind, mapping={k: v for k, v in slot.mapping.items() if v}, rows_in=getattr(rep, "rows_in", None),
                     accepted=getattr(rep, "n_accepted", None), rejected=getattr(rep, "n_rejected", None))
            return slot

    def _process(self, slot: Slot) -> None:
        slot.error = ""
        slot.report = None
        slot.table = None
        try:
            if slot.kind in LEDGER_KINDS:
                slot.report = P.ingest_ledger(slot.raw, slot.mapping, KINDS[slot.kind][0])
            elif slot.kind == "headcount":
                slot.table = D.read_headcount(slot.raw)
            else:
                slot.table = D.read_volume(slot.raw)
        except ValueError as exc:
            slot.error = str(exc)

    def remove(self, kind: str) -> None:
        with self.lock:
            gone = self.slots.pop(kind, None)
            self._bump()
            self._persist_files()
            self.log("File removed", kind=kind, file=gone.name if gone else None)

    def load_sample(self) -> None:
        with self.lock:
            for kind, fname in SAMPLE_FILES.items():
                p = self.data_dir / fname
                if p.exists():
                    self.set_file(kind, fname, p.read_bytes(), sample=True)
            self.log("Sample data loaded")

    def clear(self) -> None:
        with self.lock:
            self.slots.clear()
            self.overrides.clear()
            self.chat.clear()
            self.report.clear()
            self._bump()
            if self.store is not None:
                self.store.wipe()
            self.log("All data cleared")

    # ------------------------------------------------------------------ accessors
    def ledger(self, kind: str) -> pd.DataFrame | None:
        s = self.slots.get(kind)
        if s is None or s.report is None or not s.report.n_accepted:
            return None
        return s.report.accepted

    @property
    def budget(self) -> pd.DataFrame | None:
        return self.ledger("budget")

    @property
    def actual(self) -> pd.DataFrame | None:
        return self.ledger("actual")

    @property
    def ly(self) -> pd.DataFrame | None:
        return self.ledger("ly")

    @property
    def headcount(self) -> pd.DataFrame | None:
        s = self.slots.get("headcount")
        return s.table if s is not None and s.table is not None and len(s.table) else None

    @property
    def volume(self) -> pd.DataFrame | None:
        s = self.slots.get("volume")
        return s.table if s is not None and s.table is not None and len(s.table) else None

    @property
    def ready(self) -> bool:
        return self.budget is not None and self.actual is not None

    @property
    def reports(self) -> dict[str, object]:
        return {k: s.report for k, s in self.slots.items() if s.report is not None}

    # ------------------------------------------------------------------ model (cached)
    def model(self, settings: P.Settings) -> P.Model:
        with self.lock:
            key = (self.version, repr(settings), tuple(sorted(self.overrides.items())))
            hit = self._models.get(key)
            if hit is not None:
                self._models.move_to_end(key)
                return hit
            ov = {tuple(k.split("|")): v for k, v in self.overrides.items()}
            m = P.build_model(self.budget, self.actual, self.ly, settings, ov)
            self._models[key] = m
            while len(self._models) > 6:
                self._models.popitem(last=False)
            return m

    # ------------------------------------------------------------------ FY+1 state
    def ensure_fy1(self, model: P.Model) -> tuple[BB.BuildInputs | None, list[str]]:
        """Build inputs plus lazily initialised scenarios / driver grid (kept stable until data changes)."""
        inp = P.make_build_inputs(model, self.ly, self.volume, self.headcount)
        if inp is None:
            return None, []
        have_hc, have_vol = self.headcount is not None, self.volume is not None
        lines = inp.fye
        ccs = sorted(lines["cost_centre"].unique())
        sig = (tuple(map(tuple, lines[V.KEY].to_numpy())), have_hc, have_vol)
        if self.grid_sig != sig:
            self.driver_grid = BB.default_driver_grid(lines, have_hc, have_vol)
            self.grid_sig = sig
            saved = self._saved_scenarios()
            first = next((v.driver_grid for v in saved.values() if v.driver_grid), None) if saved else None
            if first:
                try:
                    self.driver_grid = BB._align_grid(S.records_to_grid(first), lines, have_hc, have_vol)
                except (ValueError, KeyError):
                    pass
        if self.scenarios is None:
            opening = D.last_closing(self.headcount, model.settings.period) if have_hc else {}
            base = D.Assumptions(heads_open={c: float(opening.get(c, 0.0)) for c in ccs},
                                 heads_add={c: [0.0] * 12 for c in ccs}, heads_attr={c: [0.0] * 12 for c in ccs})
            self.scenarios = S.default_scenarios(base)
            saved = self._saved_scenarios()
            if saved:
                self.scenarios = {k: S.Scenario(k, v.assumptions, [], v.notes) for k, v in saved.items()}
                self.active_scenario = (self._pending or {}).get("active") or self.active_scenario
            self._pending = None
        if self.active_scenario not in self.scenarios:
            self.active_scenario = next(iter(self.scenarios))
        return inp, ccs

    def _saved_scenarios(self) -> dict[str, S.Scenario] | None:
        text = (self._pending or {}).get("scenarios")
        if not text:
            return None
        try:
            return S.loads(text)
        except (ValueError, KeyError, TypeError):
            return None

    # ------------------------------------------------------------------ helpers for the API
    def snapshot_scenarios(self) -> str:
        grid = S.grid_to_records(self.driver_grid) if self.driver_grid is not None else []
        snap = {k: S.Scenario(k, v.assumptions, grid, v.notes) for k, v in (self.scenarios or {}).items()}
        return S.dumps(snap)


def api_key(secrets_path: Path | None = None) -> str | None:
    import os
    k = os.environ.get("ANTHROPIC_API_KEY")
    if k:
        return k
    for p in [secrets_path] if secrets_path else []:
        try:
            import tomllib
            return tomllib.loads(Path(p).read_text(encoding="utf-8")).get("ANTHROPIC_API_KEY") or None
        except (OSError, ValueError):
            continue
    return None


def json_default(o: object) -> object:  # pragma: no cover - tiny helper
    if isinstance(o, (pd.Timestamp,)):
        return o.strftime("%b-%y")
    raise TypeError(type(o))


__all__ = ["Workspace", "Slot", "KINDS", "LEDGER_KINDS", "SAMPLE_FILES", "api_key", "json"]
