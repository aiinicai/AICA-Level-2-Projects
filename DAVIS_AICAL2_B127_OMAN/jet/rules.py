"""The journal entry tests. Each returns {entry_id: reason} so every flag is explainable."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd

from .config import DAY_NAMES, Settings


@dataclass
class Context:
    lines: pd.DataFrame
    entries: pd.DataFrame          # one row per entry_id, indexed by entry_id
    settings: Settings
    scale: int                     # minor units per currency unit
    fields: set                    # mapped fields
    notes: dict

    def money(self, minor) -> str:
        return f"{minor / self.scale:,.{self.settings.decimals}f}"

    def minor(self, amount: float) -> int:
        return int(round(amount * self.scale))


class Skip(Exception):
    """Raised when a test cannot be performed; the reason is shown to the user."""


@dataclass(frozen=True)
class Test:
    code: str
    name: str
    weight: int
    rationale: str
    func: Callable
    needs: tuple = ()


def _joined(values) -> str:
    return " | ".join(dict.fromkeys(v for v in values if v))


def build_entries(lines: pd.DataFrame) -> pd.DataFrame:
    df = lines.assign(debit_part=lines["net"].clip(lower=0), credit_part=(-lines["net"]).clip(lower=0))
    g = df.groupby("entry_id", sort=True)
    entries = g.agg(posting_date=("posting_date", "min"), last_posting_date=("posting_date", "max"),
                    entry_date=("entry_date", "max"), line_count=("row_no", "size"),
                    debit=("debit_part", "sum"), credit=("credit_part", "sum"),
                    imbalance=("net", "sum"))
    entries["amount"] = entries[["debit", "credit"]].max(axis=1)
    for col in ("user", "approver", "source", "description"):
        present = df.loc[df[col] != "", ["entry_id", col]].drop_duplicates()
        joined = present.groupby("entry_id")[col].agg(" | ".join)
        entries[col] = joined.reindex(entries.index).fillna("")
    return entries


def _hits(series_of_reasons) -> dict:
    return dict(series_of_reasons)


def t_unbalanced(c: Context):
    bad = c.entries[c.entries["imbalance"].abs() > c.minor(c.settings.balance_tolerance)]
    return {i: f"Debits and credits differ by {c.money(v)}" for i, v in bad["imbalance"].items()}


def t_multi_date(c: Context):
    bad = c.entries[c.entries["posting_date"] != c.entries["last_posting_date"]]
    return {i: f"Lines carry different posting dates ({a:%d-%b-%Y} to {b:%d-%b-%Y}); check for a "
               "reused entry number" for i, a, b in zip(bad.index, bad["posting_date"], bad["last_posting_date"])}


def t_duplicate(c: Context):
    ordered = c.lines.sort_values(["entry_id", "account_code", "net"], kind="stable")
    signature = {}
    for entry, account, net in zip(ordered["entry_id"], ordered["account_code"], ordered["net"]):
        signature.setdefault(entry, []).append((account, int(net)))
    groups = {}
    for entry, sig in signature.items():
        if any(n for _, n in sig):
            groups.setdefault(tuple(sig), []).append(entry)
    dates = c.entries["posting_date"].to_dict()
    window = pd.Timedelta(days=c.settings.duplicate_window_days)
    hits = {}
    for members in groups.values():
        if len(members) < 2:
            continue
        members.sort(key=lambda e: (dates[e], e))
        matched = {}
        for a, b in zip(members, members[1:]):
            if dates[b] - dates[a] <= window:
                matched.setdefault(a, []).append(b)
                matched.setdefault(b, []).append(a)
        for entry, others in matched.items():
            hits[entry] = (f"Same accounts and amounts as {', '.join(others)} within "
                           f"{c.settings.duplicate_window_days} day(s)")
    return hits


def t_weekend(c: Context):
    if not c.settings.weekend_days:
        raise Skip("No weekend days are configured")
    days = {DAY_NAMES.index(d) for d in c.settings.weekend_days}
    hits = {}
    for col, label in (("posting_date", "Posting date"), ("entry_date", "Entry date")):
        s = c.entries[col].dropna()
        s = s[s.dt.dayofweek.isin(days)]
        for i, d in s.items():
            hits.setdefault(i, []).append(f"{label} {d:%d-%b-%Y} is a {DAY_NAMES[d.dayofweek]}")
    return {i: "; ".join(v) for i, v in hits.items()}


def t_holiday(c: Context):
    if not c.settings.holidays:
        raise Skip("No holiday dates were supplied")
    days = {dt.date.fromisoformat(str(h)) for h in c.settings.holidays}
    hits = {}
    for col, label in (("posting_date", "Posting date"), ("entry_date", "Entry date")):
        for i, d in c.entries[col].dropna().items():
            if d.date() in days:
                hits.setdefault(i, []).append(f"{label} {d:%d-%b-%Y} is a holiday")
    return {i: "; ".join(v) for i, v in hits.items()}


def t_off_hours(c: Context):
    timed = c.lines[c.lines["has_time"] & c.lines["entry_date"].notna()]
    if timed.empty:
        raise Skip("Entry date has no time of day")
    hour = timed["entry_date"].dt.hour
    out = timed[(hour < c.settings.business_start_hour) | (hour >= c.settings.business_end_hour)]
    first = out.groupby("entry_id")["entry_date"].min()
    return {i: f"Recorded at {d:%H:%M}, outside {c.settings.business_start_hour:02d}:00-"
               f"{c.settings.business_end_hour:02d}:00" for i, d in first.items()}


def t_date_gap(c: Context):
    e = c.entries.dropna(subset=["entry_date"])
    if e.empty:
        raise Skip("Entry date is blank on every line")
    gap = (e["entry_date"].dt.normalize() - e["posting_date"].dt.normalize()).dt.days
    gap = gap[gap.abs() > c.settings.backdate_days]
    return {i: (f"Recorded {int(g)} days after its posting date (backdated)" if g > 0 else
                f"Posting date is {int(-g)} days after the date recorded (post-dated)")
            for i, g in gap.items()}


def t_round(c: Context):
    unit = c.minor(c.settings.round_unit)
    if unit <= 0:
        raise Skip("Round unit is smaller than the smallest currency unit")
    a = c.lines["net"].abs()
    bad = c.lines[(a >= c.minor(c.settings.round_minimum)) & (a > 0) & (a % unit == 0)]
    biggest = bad["net"].abs().groupby(bad["entry_id"]).max()
    return {i: f"Round-sum line of {c.money(v)} (multiple of {c.settings.round_unit:,.0f})"
            for i, v in biggest.items()}


def t_threshold(c: Context):
    if not c.settings.approval_thresholds:
        raise Skip("No approval thresholds are configured")
    hits = {}
    for t in sorted(c.settings.approval_thresholds):
        top = c.minor(t)
        bottom = c.minor(t * (1 - c.settings.threshold_band_pct / 100))
        s = c.entries["amount"]
        for i, v in s[(s >= bottom) & (s < top)].items():
            hits[i] = (f"Amount {c.money(v)} is within {c.settings.threshold_band_pct:g}% below "
                       f"the approval limit {t:,.0f}")
    return hits


def t_self_approval(c: Context):
    d = c.lines[(c.lines["user"] != "") & (c.lines["approver"] != "")]
    d = d[d["user"].str.casefold() == d["approver"].str.casefold()]
    names = d.groupby("entry_id")["user"].agg(_joined)
    return {i: f"Prepared and approved by the same person ({u})" for i, u in names.items()}


def t_no_approval(c: Context):
    if not c.settings.approval_thresholds:
        raise Skip("No approval thresholds are configured")
    lowest = min(c.settings.approval_thresholds)
    e = c.entries[(c.entries["approver"] == "") & (c.entries["amount"] >= c.minor(lowest))]
    return {i: f"Amount {c.money(v)} is at or above {lowest:,.0f} with no approver recorded"
            for i, v in e["amount"].items()}


def t_description(c: Context):
    generic = {g.strip().casefold() for g in c.settings.generic_descriptions}
    text = c.lines["description"].str.strip()
    weak = (text.str.len() < c.settings.min_description_length) | text.str.casefold().isin(generic)
    all_weak = weak.groupby(c.lines["entry_id"]).all()
    desc = c.entries["description"]
    return {i: ("No description" if not desc[i] else f"Uninformative description: '{desc[i][:60]}'")
            for i in all_weak[all_weak].index}


def t_keywords(c: Context):
    words = sorted({k.strip().casefold() for k in c.settings.keywords if k.strip()}, key=len, reverse=True)
    if not words:
        raise Skip("No keywords are configured")
    pattern = re.compile(r"(?<!\w)(" + "|".join(re.escape(w) for w in words) + r")(?!\w)")
    hits = {}
    for i, text in c.entries["description"].items():
        found = list(dict.fromkeys(pattern.findall(text.casefold())))
        if found:
            hits[i] = f"Description contains: {', '.join(found)}"
    return hits


def t_rare_user(c: Context):
    d = c.lines.loc[c.lines["user"] != "", ["entry_id", "user"]].drop_duplicates()
    counts = d["user"].value_counts()
    if len(counts) < 2:
        raise Skip("Needs at least two different users")
    rare = d[d["user"].map(counts) <= c.settings.rare_user_max_entries]
    return {i: f"Posted by infrequent user {u} ({counts[u]} entr{'y' if counts[u] == 1 else 'ies'} "
               "in the period)" for i, u in zip(rare["entry_id"], rare["user"])}


def t_rare_account(c: Context):
    if len(c.entries) < c.settings.rare_pair_min_population:
        raise Skip(f"Needs at least {c.settings.rare_pair_min_population} entries")
    d = c.lines[["entry_id", "account_code"]].drop_duplicates()
    counts = d["account_code"].value_counts()
    rare = d[d["account_code"].map(counts) <= c.settings.rare_account_max_entries]
    names = rare.groupby("entry_id")["account_code"].agg(", ".join)
    return {i: f"Uses seldom-used account(s) {a}" for i, a in names.items()}


def t_rare_pair(c: Context):
    if len(c.entries) < c.settings.rare_pair_min_population:
        raise Skip(f"Needs at least {c.settings.rare_pair_min_population} entries")
    d = c.lines.loc[c.lines["net"] != 0, ["entry_id", "account_code", "net"]]
    dr = d[d["net"] > 0][["entry_id", "account_code"]].drop_duplicates()
    cr = d[d["net"] < 0][["entry_id", "account_code"]].drop_duplicates()
    # Very large compound entries would create millions of meaningless pairs.
    size = dr.groupby("entry_id").size().mul(cr.groupby("entry_id").size(), fill_value=0)
    large = set(size[size > 400].index)
    if large:
        c.notes["T15"] = f"{len(large)} very large compound entries were not analysed for pairs"
        dr, cr = dr[~dr["entry_id"].isin(large)], cr[~cr["entry_id"].isin(large)]
    pairs = dr.merge(cr, on="entry_id", suffixes=("_dr", "_cr"))
    if pairs.empty:
        return {}
    freq = pairs.groupby(["account_code_dr", "account_code_cr"])["entry_id"].transform("size")
    unique = pairs[freq == 1]
    hits = {}
    for i, a, b in zip(unique["entry_id"], unique["account_code_dr"], unique["account_code_cr"]):
        hits.setdefault(i, []).append(f"Dr {a} / Cr {b}")
    return {i: "Account combination seen only once: " + "; ".join(v[:3]) for i, v in hits.items()}


def t_outlier(c: Context):
    d = c.lines.loc[c.lines["net"] != 0, ["entry_id", "account_code", "net"]]
    if d.empty:
        raise Skip("No non-zero amounts")
    logs = np.log10(d["net"].abs() / c.scale)
    stats = logs.groupby(d["account_code"])
    count = stats.transform("size")
    median = stats.transform("median")
    mad = (logs - median).abs().groupby(d["account_code"]).transform("median")
    eligible = (count >= c.settings.outlier_min_lines) & (mad > 1e-9)
    if not eligible.any():
        raise Skip(f"No account has {c.settings.outlier_min_lines}+ lines with varying amounts")
    z = (0.6745 * (logs - median) / mad.where(mad > 1e-9)).where(eligible)
    bad = d[(z > c.settings.outlier_z)].assign(z=z, typical=10 ** median)
    bad = bad.sort_values("z", ascending=False).drop_duplicates("entry_id")
    return {i: f"{c.money(abs(n))} is unusually large for account {a} (typical about "
               f"{t:,.0f}; robust z = {s:.1f})"
            for i, a, n, s, t in zip(bad["entry_id"], bad["account_code"], bad["net"], bad["z"], bad["typical"])}


def large_threshold(c: Context) -> int:
    if c.settings.large_amount > 0:
        return c.minor(c.settings.large_amount)
    positive = c.entries.loc[c.entries["amount"] > 0, "amount"]
    return int(positive.quantile(0.95)) if len(positive) else 1


def t_period_end(c: Context):
    limit = large_threshold(c)
    e = c.entries
    month_end = e["posting_date"].dt.normalize() + pd.offsets.MonthEnd(0)
    left = (month_end - e["posting_date"].dt.normalize()).dt.days
    mask = (left < c.settings.period_end_days) & (e["amount"] >= limit)
    if "source" in c.fields:
        manual = {m.strip().casefold() for m in c.settings.manual_source_values}
        is_manual = c.lines["source"].str.casefold().isin(manual)
        if not is_manual.any():
            raise Skip("No line has a source value listed as manual; check 'manual_source_values'")
        mask &= e.index.isin(c.lines.loc[is_manual, "entry_id"])
        kind = "manual entry"
    else:
        kind = "entry"
        c.notes["T17"] = "No source column: all large period-end entries were considered"
    hits = {}
    for i, d, v in zip(e.index[mask], e.loc[mask, "posting_date"], e.loc[mask, "amount"]):
        period = "year" if d.month == c.settings.fiscal_year_end_month else "month"
        hits[i] = f"Large {kind} ({c.money(v)}) posted at {period} end on {d:%d-%b-%Y}"
    return hits


def t_ml(c: Context):
    if not c.settings.ml_enabled:
        raise Skip("Switched off in settings")
    e = c.entries
    if len(e) < c.settings.ml_min_entries:
        raise Skip(f"Needs at least {c.settings.ml_min_entries} entries")
    try:
        from sklearn.ensemble import IsolationForest
    except ImportError as exc:
        raise Skip("scikit-learn is not installed") from exc
    lines = c.lines
    account_freq = lines["account_code"].map(lines["account_code"].value_counts())
    f = pd.DataFrame(index=e.index)
    f["amount size"] = np.log10(e["amount"] / c.scale + 1)
    f["number of lines"] = np.log10(e["line_count"])
    f["account rarity"] = -np.log10(account_freq.groupby(lines["entry_id"]).min() / len(lines))
    users = e["user"].map(e["user"].value_counts())
    f["user rarity"] = -np.log10(users / len(e))
    f["day of month"] = e["posting_date"].dt.day
    f["day of week"] = e["posting_date"].dt.dayofweek
    timed = lines[lines["has_time"]].groupby("entry_id")["entry_date"].max()
    if len(timed):
        hours = timed.dt.hour.reindex(e.index)
        f["time of day"] = hours.fillna(hours.median())
    f = f.fillna(0.0)
    model = IsolationForest(n_estimators=200, random_state=c.settings.random_seed, n_jobs=1)
    score = pd.Series(-model.fit(f.to_numpy()).score_samples(f.to_numpy()), index=f.index)
    k = max(1, int(len(e) * c.settings.ml_top_pct / 100))
    top = score.sort_values(ascending=False, kind="stable").head(k)
    median = f.median()
    spread = (f - median).abs().mean().replace(0, 1)
    deviation = ((f.loc[top.index] - median) / spread).abs()
    return {i: f"Machine-learning anomaly (score {s:.2f}); differs most on: "
               f"{', '.join(deviation.loc[i].sort_values(ascending=False).head(2).index)}"
            for i, s in top.items()}


TESTS = [
    Test("T01", "Unbalanced entry", 6, "Entries that do not balance suggest an incomplete extract or a control failure.", t_unbalanced),
    Test("T02", "Mixed posting dates", 2, "One entry number across several dates may indicate reuse or later alteration.", t_multi_date),
    Test("T03", "Possible duplicate entry", 4, "Repeated entries can mean double recording or duplicate payment.", t_duplicate),
    Test("T04", "Weekend entry", 2, "Entries outside normal working days may bypass review.", t_weekend),
    Test("T05", "Holiday entry", 2, "Entries on holidays may bypass review.", t_holiday),
    Test("T06", "Off-hours entry", 2, "Entries outside business hours may bypass review.", t_off_hours, ("entry_date",)),
    Test("T07", "Backdated or post-dated", 3, "A large gap between dates may indicate period manipulation.", t_date_gap, ("entry_date",)),
    Test("T08", "Round-sum amount", 1, "Round sums are often estimates or fabricated figures.", t_round),
    Test("T09", "Just below approval limit", 3, "Amounts just under a limit may be structured to avoid approval.", t_threshold),
    Test("T10", "Self-approved entry", 5, "Breaches segregation of duties.", t_self_approval, ("user", "approver")),
    Test("T11", "No approval above limit", 4, "Material entries without approval evidence a control gap.", t_no_approval, ("approver",)),
    Test("T12", "Weak or missing description", 2, "Entries without a business explanation are harder to support.", t_description, ("description",)),
    Test("T13", "Sensitive keyword", 2, "Words linked to overrides, plugs or unusual transactions.", t_keywords, ("description",)),
    Test("T14", "Infrequent user", 3, "Users who rarely post (for example senior management) merit attention.", t_rare_user, ("user",)),
    Test("T15", "Unusual account combination", 1, "A debit/credit pairing seen once is outside the normal pattern.", t_rare_pair),
    Test("T16", "Seldom-used account", 2, "Dormant or unusual accounts can be used to conceal items.", t_rare_account),
    Test("T17", "Large period-end entry", 2, "Period-end manual entries carry higher risk of earnings management.", t_period_end),
    Test("T18", "Amount outlier for account", 3, "Amounts far from an account's normal range (robust statistics).", t_outlier),
    Test("T19", "Machine-learning anomaly", 1, "Isolation Forest highlights unusual combinations of features. A prompt for judgement, not evidence.", t_ml),
]
