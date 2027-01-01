"""Named scenarios (sets of assumptions + driver grid) saved to and loaded from JSON."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from .drivers import Assumptions

SCHEMA_VERSION = 1
DEFAULT_SCENARIOS = {
    "Base": {},
    "Optimistic": {"revenue_growth": +0.03, "inflation": -0.01, "salary_increment": -0.01},
    "Conservative": {"revenue_growth": -0.04, "inflation": +0.02, "salary_increment": +0.01},
}


@dataclass
class Scenario:
    name: str
    assumptions: Assumptions
    driver_grid: list[dict[str, Any]] = field(default_factory=list)  # records of the driver editor
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "assumptions": self.assumptions.to_dict(), "driver_grid": self.driver_grid, "notes": self.notes}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Scenario":
        return cls(d["name"], Assumptions.from_dict(d["assumptions"]), d.get("driver_grid", []), d.get("notes", ""))


def _clean(o: Any) -> Any:
    """Make records JSON-safe (NaN -> None, Timestamps -> str)."""
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, float) and pd.isna(o):
        return None
    if isinstance(o, pd.Timestamp):
        return o.isoformat()
    if hasattr(o, "item"):
        return _clean(o.item())
    return o


def grid_to_records(grid: pd.DataFrame) -> list[dict[str, Any]]:
    return _clean(grid.to_dict("records"))


def records_to_grid(records: list[dict[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame(records)


def dumps(scenarios: dict[str, Scenario]) -> str:
    payload = {"schema_version": SCHEMA_VERSION, "scenarios": [_clean(s.to_dict()) for s in scenarios.values()]}
    return json.dumps(payload, indent=2)


def loads(text: str) -> dict[str, Scenario]:
    payload = json.loads(text)
    if payload.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"Unsupported scenario file version {payload.get('schema_version')}.")
    return {d["name"]: Scenario.from_dict(d) for d in payload["scenarios"]}


def default_scenarios(base: Assumptions) -> dict[str, Scenario]:
    out = {}
    for name, deltas in DEFAULT_SCENARIOS.items():
        kw = {k: round(getattr(base, k) + v, 6) for k, v in deltas.items()}
        out[name] = Scenario(name, base.with_(**kw))
    return out


def compare(inp, scenarios: dict[str, "Scenario"], default_grid: pd.DataFrame | None = None) -> pd.DataFrame:
    """Side-by-side FY+1 totals per scenario: Revenue, COGS, OpEx, Other, net result, plus growth vs CY FYE."""
    from .budget_build import rollup_build, run_build  # local import avoids a cycle at import time

    rows = []
    for name, sc in scenarios.items():
        grid = records_to_grid(sc.driver_grid) if sc.driver_grid else default_grid
        res = run_build(inp, sc.assumptions, grid)
        byg = rollup_build(res.lines, ["account_group"]).set_index("account_group")["fy1_annual"]
        tot = rollup_build(res.lines, []).iloc[0]
        row = {"scenario": name}
        for g in ("Revenue", "COGS", "OpEx", "Other"):
            row[g] = float(byg.get(g, 0.0)) if g in byg.index else 0.0
        row["net_result"] = float(tot["fy1_annual"])
        row["net_vs_cy_fye_pct"] = float(tot["growth_vs_fye_pct"]) if pd.notna(tot["growth_vs_fye_pct"]) else float("nan")
        row["blank_lines"] = int((~res.lines["filled"]).sum())
        rows.append(row)
    return pd.DataFrame(rows)
