"""Custom dashboard: top variance cases for chosen keys, covering a chosen % of the total variance.

The user picks key fields (any number, up to every field of the mapping grid) (Department, Location, Grade, ... or the employee
code when employee detail is on), one amount field (the "secondary key") and a
coverage %. The rows of the consolidated data are grouped by the key fields, the
amount is compared between period A and period B, and the groups are sorted by
the size of their change. Groups are taken from the largest change down until
together they explain the chosen % of the total absolute change.

- Additive amounts are totals over the months of a period; rates are monthly averages.
- A group present in only one period counts as 0 in the other (joiner / leaver cases).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

from core.analytics.dashboard import is_additive
from core.analytics.filters import BLANK, dim_values
from core.config import mask_bank_accounts
from core.consolidate import ConsolidationResult
from core.models import FieldRole, FieldType, MeasureGroup, Profile
from core.normalize import looks_like_bank_account, looks_like_person_name, mask_value

STATUS_BOTH, STATUS_NEW, STATUS_GONE = "In both", "Only in B", "Only in A"
STATUSES = (STATUS_BOTH, STATUS_GONE, STATUS_NEW)
STATUS_ALL = "All"


def _sensitive(f) -> bool:
    return f.sensitive or looks_like_bank_account(f.label) or looks_like_bank_account(f.id)


def key_options(result: ConsolidationResult, profile: Optional[Profile] = None,
                detail: bool = True) -> list[str]:
    """Fields that can be used as keys: every field of the mapping grid in the data, in grid order.

    No other condition. Sensitive fields (bank account) are listed too but their values are
    always shown masked, see :func:`variance_coverage`. Fields that identify people are
    listed too; see :func:`identifying_fields` (they need employee detail on before rows are
    shown). ``profile`` and ``detail`` are kept for callers.
    """
    return [f.id for f in result.fields if f.id in result.data]


def sensitive_keys(result: ConsolidationResult, keys: list[str]) -> list[str]:
    """The chosen keys that are bank-account style fields."""
    fmap = result.field_map
    return [k for k in keys if k in fmap and _sensitive(fmap[k])]


def masked_keys(result: ConsolidationResult, keys: list[str]) -> list[str]:
    """Sensitive keys whose values are shown masked: all of them while the *Mask bank account
    numbers* switch is on, none when it is off."""
    return sensitive_keys(result, keys) if mask_bank_accounts() else []


def identifying_fields(result: ConsolidationResult, profile: Optional[Profile] = None) -> set[str]:
    """Fields that point to a person: primary key, the profile's name field, identifiers and
    name-like headings (Name, EMP_NAME, Payee Name ...)."""
    out = set(result.primary_key)
    if profile and profile.name_field:
        out.add(profile.name_field)
    for f in result.fields:
        if f.role == FieldRole.IDENTIFIER or looks_like_person_name(f.label):
            out.add(f.id)
    return out


def amount_options(result: ConsolidationResult) -> list[str]:
    """Number fields that can be the secondary key, in grid order.

    Bank account, the primary key (an employee code is not an amount), identifiers and
    attendance days are left out.
    """
    pk = set(result.primary_key)
    return [f.id for f in result.fields
            if f.id in result.data and f.dtype == FieldType.NUMBER and not f.ignored and not f.period_field
            and not _sensitive(f) and f.id not in pk and f.role != FieldRole.IDENTIFIER
            and f.group != MeasureGroup.ATTENDANCE]


@dataclass
class Coverage:
    """Result of :func:`variance_coverage`."""

    keys: list[str]
    measure: str
    coverage: float                      # asked for, 0..1
    table: pd.DataFrame                  # every group, largest change first
    shown: pd.DataFrame                  # the groups that reach the coverage
    total_abs: float                     # sum of |change| over all groups
    net: float                           # B - A over all groups
    covered: float = 0.0                 # share of total_abs explained by `shown`
    notes: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)   # other grid fields added as columns (select-all mode)


def key_values(df: pd.DataFrame, fid: str) -> pd.Series:
    """Key values as display text. Number keys (employee code 1001) show without '.0'."""
    s = df[fid]
    if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
        num = pd.to_numeric(s, errors="coerce")
        whole = bool(num.dropna().mod(1).eq(0).all())
        return num.map(lambda v: BLANK if pd.isna(v) else (str(int(v)) if whole else f"{v:g}"))
    return dim_values(df, fid)


def _masked(values: pd.Series) -> pd.Series:
    """Mask text values keeping the last 4 characters (a sensitive key never shows in full)."""
    return values.map(lambda v: v if v == BLANK else str(mask_value(v)))


def _side(df: pd.DataFrame, keys: list[str], measure: str, periods: list[pd.Timestamp],
          additive: bool, masked: tuple[str, ...] = ()) -> pd.DataFrame:
    """Amount and monthly average headcount per key combination for one period selection."""
    kc = [f"_k{i}" for i in range(len(keys))]
    sub = df[df["_period"].isin(periods)]
    if sub.empty:
        return pd.DataFrame(columns=["amount", "hc"], index=pd.MultiIndex.from_tuples([], names=kc))
    work = pd.DataFrame({c: (_masked(key_values(sub, k)) if k in masked else key_values(sub, k)).to_numpy()
                         for c, k in zip(kc, keys)}, index=sub.index)
    work["_period"] = sub["_period"].to_numpy()
    work["_amt"] = pd.to_numeric(sub[measure], errors="coerce").fillna(0.0).to_numpy()
    key = sub["_key"].astype(str)
    work["_id"] = key.where(key != "", None).to_numpy()
    pm = work.groupby(kc + ["_period"], dropna=False).agg(amount=("_amt", "sum"), ids=("_id", "nunique"),
                                                          rows=("_amt", "size"))
    pm["hc"] = np.where(pm["ids"] > 0, pm["ids"], pm["rows"])
    g = pm.groupby(level=list(range(len(kc))), dropna=False)
    amount = g["amount"].sum() if additive else g["amount"].mean()
    out = pd.DataFrame({"amount": amount, "hc": g["hc"].sum() / max(len(periods), 1)})
    if len(kc) == 1:  # keep a MultiIndex so the join below works the same for 1..5 keys
        out.index = pd.MultiIndex.from_arrays([out.index], names=kc)
    return out


def variance_coverage(result: ConsolidationResult, df: pd.DataFrame, keys: list[str], measure: str,
                      periods_a: list[pd.Timestamp], periods_b: list[pd.Timestamp],
                      coverage: float, status: Optional[str] = None) -> Coverage:
    """Groups by ``keys`` with the change in ``measure`` from A to B, largest change first.

    ``shown`` holds the groups, from the largest change down, needed to reach ``coverage``
    (0..1) of the total absolute change; the group that crosses the line is included.
    ``status`` (one of :data:`STATUSES`) keeps only those cases first, so the totals, shares
    and coverage are then within that status (e.g. 25 % of the change from leavers).
    """
    keys = list(dict.fromkeys(k for k in keys if k))
    if not keys:
        raise ValueError("Choose at least one key field.")
    coverage = float(min(max(coverage, 0.0), 1.0))
    cols = keys + ["A", "B", "Change", "Change %", "Headcount A", "Headcount B", "Status", "Share", "Cumulative"]
    empty = pd.DataFrame(columns=cols)
    missing = [k for k in keys + [measure] if k not in df]
    if missing:
        return Coverage(keys, measure, coverage, empty, empty, 0.0, 0.0,
                        notes=[f"{', '.join(result.label(m) for m in missing)} is not in the data."])
    add = is_additive(result, measure)
    masked = tuple(masked_keys(result, keys))
    a = _side(df, keys, measure, periods_a, add, masked)
    b = _side(df, keys, measure, periods_b, add, masked)
    t = a.add_suffix("_a").join(b.add_suffix("_b"), how="outer")
    in_a, in_b = t["hc_a"].fillna(0) > 0, t["hc_b"].fillna(0) > 0
    t = t.fillna(0.0)
    out = pd.DataFrame({k: t.index.get_level_values(i) for i, k in enumerate(keys)})
    out["A"] = t["amount_a"].to_numpy(dtype=float)
    out["B"] = t["amount_b"].to_numpy(dtype=float)
    out["Change"] = out["B"] - out["A"]
    out["Change %"] = np.where(out["A"] != 0, out["Change"] / out["A"].abs().replace(0, np.nan), np.nan)
    out["Headcount A"] = t["hc_a"].to_numpy(dtype=float)
    out["Headcount B"] = t["hc_b"].to_numpy(dtype=float)
    out["Status"] = np.where(in_a.to_numpy() & in_b.to_numpy(), STATUS_BOTH,
                             np.where(in_b.to_numpy(), STATUS_NEW, STATUS_GONE))
    if status in STATUSES:
        out = out[out["Status"] == status].copy()
    out["_abs"] = out["Change"].abs()
    out = out.sort_values(["_abs"] + keys, ascending=[False] + [True] * len(keys), kind="mergesort")
    out = out.reset_index(drop=True)
    total_abs = float(out["_abs"].sum())
    net = float(out["Change"].sum())
    if total_abs > 0:
        out["Share"] = out["_abs"] / total_abs
        out["Cumulative"] = out["Share"].cumsum()
        before = out["Cumulative"] - out["Share"]
        take = (before < coverage - 1e-12) & (out["_abs"] > 0)
        if coverage > 0 and not take.any():
            take.iloc[0] = True
    else:
        out["Share"] = 0.0
        out["Cumulative"] = 0.0
        take = pd.Series(False, index=out.index)
    out = out.drop(columns="_abs")[cols]
    shown = out[take.to_numpy()].reset_index(drop=True)
    covered = float(shown["Share"].sum()) if len(shown) else 0.0
    notes = []
    if status in STATUSES and out.empty:
        notes.append(f"No case has status '{status}' for these keys and periods.")
    elif total_abs == 0:
        notes.append(f"{result.label(measure)} did not change between the two periods for these keys.")
    if masked:
        notes.append(f"{', '.join(result.label(k) for k in masked)} is shown masked (last 4 characters only); "
                     "cases whose values end in the same 4 characters are counted together.")
    if len(periods_a) != len(periods_b):
        notes.append(f"Period A has {len(periods_a)} month(s) and period B has {len(periods_b)}; "
                     "totals are not like-for-like.")
    return Coverage(keys, measure, coverage, out, shown, total_abs, net, covered, notes)


def to_excel(cov: Coverage, result: ConsolidationResult, label_a: str, label_b: str, about: list[str]) -> bytes:
    """The report as an Excel workbook (sheet 'Top variance' plus 'About'); amounts in Rs."""
    import io

    ren = {k: result.label(k) for k in [*cov.keys, *cov.extra]} | {"A": f"A · {label_a}", "B": f"B · {label_b}",
                                                     "Headcount A": f"Headcount {label_a}",
                                                     "Headcount B": f"Headcount {label_b}",
                                                     "Share": "Share of total variance",
                                                     "Cumulative": "Cumulative share"}
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        cov.shown.rename(columns=ren).to_excel(xw, sheet_name="Top variance", index=False)
        pd.DataFrame({"About this report": about}).to_excel(xw, sheet_name="About", index=False)
        ws = xw.sheets["Top variance"]
        heads = [c.value for c in ws[1]]
        for i, h in enumerate(heads, 1):
            letter = ws.cell(row=1, column=i).column_letter
            ws.column_dimensions[letter].width = max(12, min(40, len(str(h)) + 4))
            fmt = None
            if h in (ren["A"], ren["B"], "Change"):
                fmt = "#,##0.00"
            elif h in ("Change %", ren["Share"], ren["Cumulative"]):
                fmt = "0.0%"
            elif h in (ren["Headcount A"], ren["Headcount B"]):
                fmt = "#,##0.0"
            if fmt:
                for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                    row[0].number_format = fmt
        ws.freeze_panes = "A2"
        xw.sheets["About"].column_dimensions["A"].width = 100
    return buf.getvalue()
