"""Run all tests, score each entry, build the follow-up sample and the Benford analysis."""
from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import __version__
from .config import Settings
from .loader import Ledger
from .rules import TESTS, Context, Skip, build_entries


@dataclass
class Results:
    ledger: Ledger
    settings: Settings
    tests: pd.DataFrame
    flagged: pd.DataFrame      # one row per flagged entry
    details: pd.DataFrame      # one row per entry per test
    sample: pd.DataFrame
    benford: pd.DataFrame
    benford_note: str
    run_at: str
    version: str = __version__
    reconciliation: pd.DataFrame | None = None
    commentary: str = ""
    commentary_source: str = ""
    control_checks: list = field(default_factory=list)

    @property
    def incomplete(self) -> bool:
        return bool((self.tests["status"] == "ERROR").any())


def benford(ledger: Ledger):
    """First-digit analysis with Nigrini's mean absolute deviation bands."""
    scale = 10**ledger.decimals
    values = ledger.lines["net"].abs()
    values = values[values >= 10 * scale]
    n = len(values)
    digits = np.array([int(str(int(v))[0]) for v in values], dtype=int)
    observed = np.bincount(digits, minlength=10)[1:10] if n else np.zeros(9, dtype=int)
    expected = np.array([math.log10(1 + 1 / d) for d in range(1, 10)])
    share = observed / n if n else np.zeros(9)
    table = pd.DataFrame({"digit": range(1, 10), "count": observed.astype(int),
                          "observed_pct": share * 100, "expected_pct": expected * 100,
                          "difference_pct": (share - expected) * 100})
    if n < 300:
        return table, f"Only {n:,} amounts of 10 or more: too few for a reliable Benford conclusion."
    mad = float(np.abs(share - expected).mean())
    verdict = ("close conformity" if mad <= 0.006 else "acceptable conformity" if mad <= 0.012
               else "marginally acceptable conformity" if mad <= 0.015 else "nonconformity")
    return table, (f"Mean absolute deviation {mad:.4f} on {n:,} amounts: {verdict}. Benford is an "
                   "indicator only; fixed prices, limits or small populations can explain departures.")


def _sample(flagged: pd.DataFrame, entries: pd.DataFrame, s: Settings, scale: int) -> pd.DataFrame:
    rng = np.random.default_rng(s.random_seed)
    picks = [(i, "All high-risk entries") for i in flagged.loc[flagged["risk"] == "High", "entry_id"]]
    medium = flagged.loc[flagged["risk"] == "Medium", "entry_id"].head(s.sample_medium)
    picks += [(i, "Top medium-risk by score and amount") for i in medium]
    pool = np.array(sorted(set(entries.index) - set(flagged["entry_id"])), dtype=object)
    if len(pool) and s.sample_random:
        chosen = rng.choice(pool, size=min(s.sample_random, len(pool)), replace=False)
        picks += [(i, f"Random unflagged entry (seed {s.random_seed})") for i in sorted(chosen)]
    out = pd.DataFrame(picks, columns=["entry_id", "selection_basis"])
    info = entries.reindex(out["entry_id"])
    out["posting_date"] = info["posting_date"].to_numpy()
    out["amount"] = info["amount"].to_numpy() / scale
    out["user"] = info["user"].to_numpy()
    out["description"] = info["description"].to_numpy()
    return out


def run_tests(ledger: Ledger, settings: Settings, progress=None) -> Results:
    settings.validate()
    if ledger.decimals != settings.decimals:
        raise ValueError("The ledger was loaded with a different number of decimals than the "
                         "settings. Reload the file.")
    unknown = set(settings.disabled_tests) - {t.code for t in TESTS}
    if unknown:
        raise ValueError(f"Unknown test code(s) in disabled_tests: {', '.join(sorted(unknown))}")
    scale = 10**ledger.decimals
    entries = build_entries(ledger.lines)
    ctx = Context(ledger.lines, entries, settings, scale, set(ledger.mapping), {})
    status, detail_rows = [], []
    for number, test in enumerate(TESTS):
        if progress:
            progress(number / len(TESTS), test.name)
        hits, state, note = {}, "Performed", ""
        missing = [f for f in test.needs if f not in ledger.mapping]
        if test.code in settings.disabled_tests:
            state, note = "Not run", "Switched off by the user"
        elif missing:
            state, note = "Not run", f"Column(s) not provided: {', '.join(missing)}"
        else:
            try:
                hits = test.func(ctx)
                note = ctx.notes.get(test.code, "")
                # A column can be mapped yet empty, which would look like a clean result.
                blank = [f for f in test.needs if f in ("user", "approver", "description")
                         and (ledger.lines[f] == "").all()]
                if blank and test.code not in ("T11", "T12"):
                    hits, state, note = {}, "Not run", f"Column(s) entirely blank: {', '.join(blank)}"
                elif blank:
                    note = f"Warning: column(s) entirely blank: {', '.join(blank)}"
            except Skip as exc:
                state, note = "Not run", str(exc)
            except Exception as exc:  # one failing test must be visible, not hide the others
                state, note = "ERROR", f"{type(exc).__name__}: {exc}"
        status.append((test.code, test.name, state, len(hits) if state == "Performed" else None,
                       test.weight, test.rationale, note))
        detail_rows += [(entry, test.code, test.name, test.weight, reason) for entry, reason in hits.items()]

    tests = pd.DataFrame(status, columns=["code", "test", "status", "exceptions", "weight", "rationale", "note"])
    details = pd.DataFrame(detail_rows, columns=["entry_id", "code", "test", "weight", "reason"])
    details = details.sort_values(["entry_id", "code"], ignore_index=True)

    columns = ["entry_id", "risk", "score", "tests_failed", "codes", "reasons", "posting_date",
               "amount", "line_count", "user", "approver", "source", "description"]
    if details.empty:
        flagged = pd.DataFrame(columns=columns)
    else:
        g = details.groupby("entry_id")
        flagged = pd.DataFrame({"score": g["weight"].sum().astype(int), "tests_failed": g.size(),
                                "codes": g["code"].agg(", ".join),
                                "reasons": g["reason"].agg("; ".join)})
        flagged["risk"] = np.where(flagged["score"] >= settings.high_risk_score, "High",
                                   np.where(flagged["score"] >= settings.medium_risk_score, "Medium", "Low"))
        flagged = flagged.join(entries[["posting_date", "amount", "line_count", "user", "approver",
                                        "source", "description"]])
        flagged["amount"] = flagged["amount"] / scale
        flagged = flagged.rename_axis("entry_id").reset_index()
        flagged = flagged.sort_values(["score", "amount", "entry_id"], ascending=[False, False, True],
                                      ignore_index=True)[columns]

    table, note = benford(ledger)
    s = ledger.stats
    diff = s["total_debit"] - s["total_credit"]
    checks = [("Ledger debits equal credits", "Agreed" if diff == 0 else "Difference",
               f"debits less credits = {diff / scale:,.{ledger.decimals}f}"),
              ("Rows read equal rows tested", "Agreed" if s["lines_excluded"] == 0 else "Difference",
               f"{s['lines_tested']:,} of {s['rows_in_file']:,} rows tested")]
    if progress:
        progress(1.0, "Done")
    return Results(ledger, settings, tests, flagged, details,
                   _sample(flagged, entries, settings, scale), table, note,
                   dt.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z"),
                   control_checks=checks)
