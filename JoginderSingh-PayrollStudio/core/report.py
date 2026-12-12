"""Report model shared by the PowerPoint, PDF, Excel and HTML exports.

``build_report`` computes everything once from the (filtered) consolidated
data - the comparison on screen, its variance bridge, the trend, data quality -
so the four formats always show the same numbers.

Privacy: the report holds aggregates only. Employee IDs and names enter it only
when ``detail=True`` (the user switched on employee detail AND asked for it in
the export). Sensitive fields (bank accounts) are never included.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

import numpy as np
import pandas as pd

from core.analytics.bridge import Bridge, bridge
from core.analytics.compare import (
    Comparison, compare, compare_by_dimension, compare_components, per_head, period_groups,
)
from core.analytics.dashboard import (
    HEADCOUNT, JOINERS, LEAVERS, KpiValue, amount_measures, insights, key_measures, month_totals, plabel,
    snapshot,
)
from core.analytics.filters import Filters, dim_values, filter_dimensions
from core.analytics.keys import movers
from core.analytics.quality import quality_summary
from core.consolidate import ConsolidationResult
from core.fmt import inr, money, pct
from core.models import MeasureGroup, Profile

COUNT, NUMBER, MONEY = "count", "number", "money"
DETAIL_TOP = 25


@dataclass
class Report:
    """Everything an export renders. Amounts are in rupees; ``unit`` is the display unit."""

    title: str
    company: str
    generated_at: datetime
    run_at: datetime
    profile_name: str
    unit: str
    filters_text: str
    detail: bool
    grain: str
    label_a: str
    label_b: str
    months_a: list[str]
    months_b: list[str]
    comparison: Comparison
    key_rows: pd.DataFrame            # Measure, field, Basis, A, B, Change, Change %, kind
    per_head: Optional[pd.DataFrame]  # when A and B differ in length
    cards: list[tuple[str, str, str]]
    insights: list[str]
    dim_label: str
    dim_measure_label: str
    by_dim: pd.DataFrame              # Value, A, B, Change, Change %, Headcount A, Headcount B
    components: pd.DataFrame          # Group, Component, field, One-time, A, B, Change, Change %
    bridge: Optional[Bridge]
    bridge_note: str
    trend: pd.DataFrame               # index month labels; Headcount, Joiners, Leavers, measure labels
    trend_money: list[str]            # trend columns that are amounts
    focus_label: str
    kpis: list[KpiValue]
    focus_insights: list[str]
    quality: dict
    notes: list[str] = field(default_factory=list)
    detail_tables: dict[str, pd.DataFrame] = field(default_factory=dict)

    # ---------------------------------------------------------- formatting
    @property
    def subtitle(self) -> str:
        return f"{self.label_a} vs {self.label_b}"

    @property
    def bridge_title(self) -> str:
        return f"{plabel(self.bridge.base)} to {plabel(self.bridge.compare)}" if self.bridge else ""

    @property
    def file_stem(self) -> str:
        s = re.sub(r"[^A-Za-z0-9]+", "_", f"{self.title} {self.label_a} vs {self.label_b}").strip("_")
        return s[:90] or "report"

    @property
    def unit_note(self) -> str:
        return {"Rs": "Amounts in Rs.", "Lakhs": "Amounts in Rs lakhs (L).",
                "Crores": "Amounts in Rs crores (Cr)."}[self.unit]

    def amount(self, v, signed: bool = False, blank: str = "not in file") -> str:
        """Amount in the display unit with Indian grouping (no 'Rs' prefix; for tables)."""
        if v is None or pd.isna(v):
            return blank
        s = inr(abs(v) if signed else v, unit=self.unit)
        return (("+" if v > 0 else "-" if v < 0 else "") + s) if signed else s

    def value(self, v, kind: str, signed: bool = False, blank: str = "not in file") -> str:
        """A key-measure value by kind: headcount and attendance as numbers, else amounts."""
        if v is None or pd.isna(v):
            return "" if signed else blank
        if kind in (COUNT, NUMBER):
            return f"{v:+,.1f}" if signed else (f"{int(v):,}" if float(v).is_integer() else f"{v:,.1f}")
        return self.amount(v, signed)

    @staticmethod
    def percent(v) -> str:
        return "" if v is None or pd.isna(v) else f"{v * 100:+.1f}%"


# ------------------------------------------------------------------ build

def _kind(result: ConsolidationResult, fid: str) -> str:
    if fid == HEADCOUNT:
        return COUNT
    f = result.field_map.get(fid)
    return NUMBER if f is not None and f.group == MeasureGroup.ATTENDANCE else MONEY


def _num(x: float) -> str:
    return "-" if pd.isna(x) else (f"{int(x):,}" if float(x).is_integer() else f"{x:,.1f}")


def _cards(result, comp: Comparison, km: list[str], unit: str) -> list[tuple[str, str, str]]:
    m = comp.measures.set_index("field")
    la, lb = comp.label_a, comp.label_b
    hc = m.loc[HEADCOUNT]
    out = [(f"{HEADCOUNT}, {lb}", _num(hc["B"]),
            f"{la}: {_num(hc['A'])}" + (f" · {hc['Change']:+,.1f}" if pd.notna(hc["Change"]) else ""))]
    for fid in amount_measures(result, km)[:4]:
        r = m.loc[fid]
        sub = f"{la}: {money(r['A'], unit)}"
        if pd.notna(r["Change"]):
            sub += f" · {'+' if r['Change'] >= 0 else '-'}{money(abs(r['Change']), unit)} ({pct(r['Change %'])})"
        out.append((f"{r['Measure']}, {lb}", money(r["B"], unit), sub))
    return out[:5]


def _comparison_insights(result, comp: Comparison, km: list[str], by_dim: pd.DataFrame, dim_label: str,
                         comps: pd.DataFrame, br: Optional[Bridge], unit: str) -> list[str]:
    """Factual sentences about A vs B (no forecasts, no opinions)."""
    la, lb = comp.label_a, comp.label_b
    m = comp.measures.set_index("field")
    out = []
    for fid in amount_measures(result, km)[:3]:
        r = m.loc[fid]
        if pd.isna(r["A"]) or pd.isna(r["B"]):
            continue
        way = "up" if r["Change"] > 0 else "down" if r["Change"] < 0 else "unchanged"
        tail = "" if way == "unchanged" else f" {way} {pct(abs(r['Change %']))} ({money(abs(r['Change']), unit)})"
        out.append(f"{r['Measure']} {money(r['B'], unit)} in {lb} vs {money(r['A'], unit)} in {la},"
                   f"{tail or ' unchanged'}.")
    hc = m.loc[HEADCOUNT]
    if pd.notna(hc["Change"]):
        basis = "average headcount" if hc["basis"] == "monthly average" else "headcount"
        if abs(hc["Change"]) < 0.05:
            out.append(f"The {basis} was unchanged at {_num(hc['B'])}.")
        else:
            out.append(f"The {basis} moved from {_num(hc['A'])} to {_num(hc['B'])} ({hc['Change']:+,.1f}).")
    if br is not None and br.steps:
        st = {s.label: s for s in br.steps}
        parts = []
        if "Leavers" in st and st["Leavers"].people:
            parts.append(f"{st['Leavers'].people:,} leaver(s) took out {money(abs(st['Leavers'].amount), unit)}")
        if "Joiners" in st and st["Joiners"].people:
            parts.append(f"{st['Joiners'].people:,} joiner(s) added {money(st['Joiners'].amount, unit)}")
        if parts:
            out.append(f"{br.measure_label}, {plabel(br.base)} to {plabel(br.compare)}: " + " and ".join(parts) + ".")
    if len(by_dim):
        named = by_dim[~by_dim["Value"].astype(str).str.startswith("Others")]
        up = named[named["Change"] > 0].head(1)
        down = named[named["Change"] < 0].head(1)
        if len(up):
            out.append(f"Largest increase by {dim_label}: {up['Value'].iloc[0]} "
                       f"+{money(up['Change'].iloc[0], unit)}.")
        if len(down):
            out.append(f"Largest decrease by {dim_label}: {down['Value'].iloc[0]} "
                       f"-{money(abs(down['Change'].iloc[0]), unit)}.")
    if len(comps):
        c = comps.loc[comps["Change"].abs().idxmax()]
        if c["Change"]:
            note = " (not in the earlier files)" if pd.isna(c["A"]) else " (not in the later files)" \
                if pd.isna(c["B"]) else ""
            out.append(f"Largest component change: {c['Component']} "
                       f"{'+' if c['Change'] > 0 else '-'}{money(abs(c['Change']), unit)}{note}.")
    return out


def _detail_tables(result, df: pd.DataFrame, profile: Optional[Profile], br: Bridge) -> dict[str, pd.DataFrame]:
    """Joiners, leavers and largest individual changes for the bridge months (IDs and names)."""
    name = profile.name_field if profile and profile.name_field in df else None
    dims = [d for d in filter_dimensions(result, profile)[:2] if d in df]
    cols = ([name] if name else []) + dims
    m = br.measure
    out = {}

    def listing(period, keys, amount_label):
        sub = df[(df["_period"] == period) & df["_key"].isin(keys)]
        first = sub.drop_duplicates("_key").set_index("_key")
        t = pd.DataFrame({"ID": sorted(set(keys))})
        for c in cols:
            vals = dim_values(first, c) if c in dims else first[c]
            t[result.label(c)] = t["ID"].map(vals)
        t[amount_label] = t["ID"].map(sub.groupby("_key")[m].sum()).fillna(0.0)
        return t

    steps = {s.label: s for s in br.steps}
    if "Joiners" in steps:
        out["Joiners"] = listing(br.compare, steps["Joiners"].keys, f"{br.measure_label}, {plabel(br.compare)}")
    if "Leavers" in steps:
        out["Leavers"] = listing(br.base, steps["Leavers"].keys, f"{br.measure_label}, {plabel(br.base)}")
    mv = movers(df, m, br.base, br.compare).head(DETAIL_TOP)
    if len(mv):
        last = df[df["_period"].isin([br.base, br.compare])].sort_values("_period").drop_duplicates("_key", keep="last")
        last = last.set_index("_key")
        t = pd.DataFrame({"ID": mv["key"].to_numpy()})
        for c in cols:
            vals = dim_values(last, c) if c in dims else last[c]
            t[result.label(c)] = t["ID"].map(vals)
        t["Status"] = mv["Status"].to_numpy()
        t[plabel(br.base)] = mv["A"].to_numpy()
        t[plabel(br.compare)] = mv["B"].to_numpy()
        t["Change"] = mv["Change"].to_numpy()
        out["Largest changes"] = t
    return out


def build_report(result: ConsolidationResult, data: pd.DataFrame, profile: Optional[Profile], *,
                 grain: str, label_a: str, label_b: str, dim: Optional[str] = None,
                 dim_measure: Optional[str] = None, bridge_measure: Optional[str] = None,
                 bridge_mode: str = "drivers", unit: str = "Lakhs", filters: Optional[Filters] = None,
                 detail: bool = False, title: str = "Payroll comparison", company: str = "") -> Report:
    """Compute the report for selection A vs B on the filtered rows ``data``."""
    if label_a == label_b:
        raise ValueError("Choose two different periods to compare.")
    groups = period_groups(result, grain)
    pa, pb = list(groups[label_a]), list(groups[label_b])
    km = key_measures(result, profile)
    comp = compare(result, data, label_a, pa, label_b, pb, km)

    key_rows = comp.measures.rename(columns={"basis": "Basis"}).copy()
    key_rows["kind"] = [_kind(result, f) for f in key_rows["field"]]
    ph = per_head(comp) if len(pa) != len(pb) else None

    dims = filter_dimensions(result, profile)
    money_ms = [f.id for f in result.measures() if f.group != MeasureGroup.ATTENDANCE]
    amounts = amount_measures(result, km)
    dim = dim if dim in dims else (dims[0] if dims else None)
    dim_measure = dim_measure if dim_measure in money_ms else (amounts[0] if amounts else
                                                               (money_ms[0] if money_ms else None))
    by_dim = (compare_by_dimension(result, data, dim, dim_measure, pa, pb, top=12) if dim and dim_measure
              else pd.DataFrame(columns=["Value", "A", "B", "Change", "Change %", "Headcount A", "Headcount B"]))
    comps = compare_components(result, data, pa, pb)

    # bridge: last month of A to last month of B (a bridge is month to month)
    br, note = None, ""
    bm = bridge_measure if bridge_measure in money_ms else (amounts[0] if amounts else None)
    base, cmp_ = pa[-1], pb[-1]
    if bm and base != cmp_:
        br = bridge(result, data, bm, base, cmp_, bridge_mode, profile)
        if len(pa) > 1 or len(pb) > 1:
            note = (f"The bridge runs from the last month of each selection ({plabel(base)} to {plabel(cmp_)}); "
                    "a bridge compares two months.")
    elif bm:
        note = "A and B are the same month, so there is no bridge."

    # trend over every month of the filtered data
    periods = [pd.Timestamp(p) for p in result.periods]
    mt = month_totals(result, data, km, periods)
    trend = mt.copy()
    trend.index = [plabel(p) for p in mt.index]
    trend = trend.rename(columns={m: result.label(m) for m in km})
    trend_money = [result.label(m) for m in amounts]

    focus = pb[-1]
    kpis = [k for k in snapshot(result, data, focus, km)
            if k.fid == HEADCOUNT or k.fid in amounts or k.fid.endswith("_PER_HEAD")]
    f_ins = insights(result, data, focus, km, dims, unit)

    dim_label = result.label(dim) if dim else ""
    ins = _comparison_insights(result, comp, km, by_dim, dim_label, comps, br, unit)
    notes = list(comp.notes)
    if note:
        notes.append(note)
    notes += ["Amounts are totals over the months of each period; headcount and rates are monthly averages "
              "and are never added across months.",
              "Headcount = distinct primary keys in a month.",
              "'not in file' = the column was absent in every file of that period (shown blank, never 0)."]
    if filters is not None and filters.active_dims():
        notes.append("Dimension filters are on: an employee who moved between departments shows as a leaver in "
                     "one and a joiner in the other.")

    rep = Report(
        title=title.strip() or "Payroll comparison", company=company.strip(), generated_at=datetime.now(),
        run_at=result.run_at, profile_name=result.profile_name, unit=unit,
        filters_text=filters.describe(result) if filters is not None else "all rows",
        detail=bool(detail), grain=grain, label_a=label_a, label_b=label_b,
        months_a=[plabel(p) for p in pa], months_b=[plabel(p) for p in pb], comparison=comp,
        key_rows=key_rows, per_head=ph, cards=_cards(result, comp, km, unit), insights=ins,
        dim_label=dim_label, dim_measure_label=result.label(dim_measure) if dim_measure else "",
        by_dim=by_dim, components=comps, bridge=br, bridge_note=note, trend=trend, trend_money=trend_money,
        focus_label=plabel(focus), kpis=kpis, focus_insights=f_ins, quality=quality_summary(result),
        notes=notes,
    )
    if detail and br is not None and result.primary_key:
        rep.detail_tables = _detail_tables(result, data, profile, br)
    return rep


def waterfall_levels(br: Bridge) -> list[tuple[str, float, float, str]]:
    """(label, bottom, top, kind) per bar; kind is total / up / down. Used by static charts."""
    out = [(plabel(br.base), 0.0, br.start, "total")]
    level = br.start
    for s in br.steps:
        nxt = level + s.amount
        out.append((s.label, min(level, nxt), max(level, nxt), "up" if s.amount >= 0 else "down"))
        level = nxt
    out.append((plabel(br.compare), 0.0, br.end, "total"))
    return out


def nice_step(span: float, ticks: int = 6) -> float:
    """1, 2 or 5 x 10^k so that about ``ticks`` gridlines cover ``span`` (readable axis labels)."""
    if not span or not np.isfinite(span):
        return 1.0
    raw = span / ticks
    mag = 10 ** np.floor(np.log10(raw))
    return float(next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw))


def bridge_axis(br: Bridge, div: float = 1.0) -> tuple[float, float, float]:
    """(min, max, major step) for a bridge chart's value axis, in units of ``div`` rupees."""
    floor = axis_floor(br) / div
    levels = np.cumsum([br.start] + [s.amount for s in br.steps])
    top = max(br.start, br.end, float(np.max(levels))) / div
    hi = top + (top - floor) * 0.05
    step = nice_step(hi - floor)
    lo = float(np.floor(floor / step) * step) if floor > 0 else floor
    return lo, float(np.ceil(hi / step) * step), step


def axis_floor(br: Bridge) -> float:
    """Where a bridge chart's value axis starts: 0, or zoomed when the steps are small (same rule as on screen)."""
    lv = waterfall_levels(br)
    edges = [b for _, b, _, k in lv if k != "total"] + [t for _, _, t, _ in lv]
    lo = min(edges + [br.start, br.end])
    top = max(edges + [br.start, br.end])
    span = top - lo
    if lo > 0 and span < 0.25 * top:
        return max(0.0, lo - span * 0.8)
    return min(0.0, lo)
