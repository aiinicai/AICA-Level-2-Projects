"""Layer 2 of the AI analyst: free-form questions answered by an LLM under a numeric guard.

The guard is mandatory: every numeric token in the model's answer must be found in the
context tables supplied to it (within a declared rounding tolerance). If any number cannot
be matched the answer is withheld. The only network use in the whole app is the call in
``call_anthropic``; everything else here is pure.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd

from .budget_build import rollup_build
from .forecast import rollup_fye
from .qa_curated import LABEL_AI, QACtx, QAResult

SYSTEM_PROMPT = (
    "You are a financial analyst. Answer ONLY from the data provided. Every number in your answer must appear in the "
    "context tables. If the data cannot answer the question, say exactly what is missing. Never estimate, never assume a "
    "cause, never invent a line item."
)
UNVERIFIED_TEXT = "I could not verify that answer against the data."
AMOUNT_ROUNDING = 1000
TOP_N = 25
DEFAULT_MODEL = "claude-sonnet-5-5"

SCHEMA_DESCRIPTION = (
    "Schema: each line is (entity, cost_centre, gl_code, gl_name, account_group). Amounts are positive magnitudes. "
    "variance_abs = actual - budget. direction is group-aware: for Revenue, actual above budget is Favourable; for COGS/OpEx/Other, "
    "actual above budget is Adverse. fav_impact is positive when favourable and negative when adverse. variance_pct is blank when budget is 0. "
    "actual_lfl is actual restricted to months that have last-year data (basis of yoy_abs / yoy_pct). Rows with account_group 'Mixed' are on a net-result basis (Revenue less costs). Forecast values are estimates. "
    f"Amounts are rounded to the nearest {AMOUNT_ROUNDING:,}; percentages to one decimal."
)


# --------------------------------------------------------------------------- numeric verification
_UNITS = {"lac": 1e5, "lacs": 1e5, "lakh": 1e5, "lakhs": 1e5, "cr": 1e7, "crore": 1e7, "crores": 1e7,
          "k": 1e3, "m": 1e6, "mn": 1e6, "million": 1e6, "bn": 1e9, "billion": 1e9}
_NUM = re.compile(r"(?<![A-Za-z0-9_.])(-?)\(?(\d[\d,]*(?:\.\d+)?|\.\d+)\)?\s*(%|lacs?|lakhs?|crores?|cr\b|mn\b|million|billion|bn\b|k\b|m\b)?", re.I)
_EXEMPT = [
    re.compile(r"\b[A-Za-z]{3}-\d{2}\b"),            # Nov-26
    re.compile(r"\b(?:19|20)\d{2}(?:-\d{2})?\b"),    # 2026, 2026-27
    re.compile(r"\bFY\s*\+?\s*\d*\b", re.I),         # FY+1, FY26
    re.compile(r"^\s*\d+[.)]\s", re.M),              # list numbering
    re.compile(r"\b\d+(?:st|nd|rd|th)\b", re.I),     # ordinals
    re.compile(r"\bQ[1-4]\b", re.I),
]


@dataclass(frozen=True)
class Token:
    raw: str
    value: float          # scaled by unit (lacs, crores ...)
    tol: float            # allowed absolute difference
    is_pct: bool


def _strip_exempt(text: str) -> str:
    for rx in _EXEMPT:
        text = rx.sub(" ", text)
    return text


def extract_numbers(text: str, exempt: bool = True) -> list[Token]:
    """Numeric tokens with the tolerance implied by their own precision and unit."""
    t = _strip_exempt(text) if exempt else text
    out: list[Token] = []
    for m in _NUM.finditer(t):
        sign, num, unit = m.group(1), m.group(2), (m.group(3) or "").lower()
        try:
            v = float(num.replace(",", ""))
        except ValueError:
            continue
        decimals = len(num.split(".")[1]) if "." in num else 0
        mult = _UNITS.get(unit, 1.0)
        value = (-v if sign else v) * mult
        if unit == "%":
            tol = max(0.05, 0.5 * 10 ** -decimals)
        elif mult > 1:
            tol = max(AMOUNT_ROUNDING / 2, 0.5 * 10 ** -decimals * mult)
        elif abs(value) >= AMOUNT_ROUNDING:
            tol = AMOUNT_ROUNDING / 2
        elif decimals:
            tol = max(0.05, 0.5 * 10 ** -decimals)
        else:
            tol = 1e-9  # whole counts must match exactly
        out.append(Token(m.group(0).strip(), value, tol, unit == "%"))
    return out


def verify_numbers(answer: str, context: str) -> tuple[bool, list[str]]:
    """True when every numeric token in ``answer`` exists in ``context`` within tolerance.

    Returns (ok, unmatched_tokens). Signs are compared by magnitude because analysts often say
    'overspent by X' for a negative impact number.
    """
    ctx_vals = np.array([abs(t.value) for t in extract_numbers(context, exempt=False)] or [np.nan])
    bad: list[str] = []
    for tok in extract_numbers(answer):
        if not np.any(np.abs(ctx_vals - abs(tok.value)) <= tok.tol + 1e-9):
            bad.append(tok.raw)
    return (not bad), bad


# --------------------------------------------------------------------------- context
def _r(df: pd.DataFrame) -> pd.DataFrame:
    """Round amounts to the nearest thousand and percentages to 3 decimals as fractions->percent text."""
    d = df.copy()
    for c in d.columns:
        if pd.api.types.is_float_dtype(d[c]):
            if c.endswith("_pct") or c in ("cum_share", "share_of_adverse", "achievement_pct"):
                d[c] = (d[c] * 100).round(1)
            else:
                d[c] = (d[c] / AMOUNT_ROUNDING).round() * AMOUNT_ROUNDING
    return d


def _table(name: str, df: pd.DataFrame, cols: list[str], n: int | None = None) -> str:
    if df is None or df.empty:
        return f"## {name}\n(no data)\n"
    d = df[[c for c in cols if c in df.columns]]
    if n:
        d = d.head(n)
    return f"## {name}\n{_r(d).to_csv(index=False)}\n"


def build_context(ctx: QACtx) -> tuple[str, dict[str, pd.DataFrame]]:
    """Aggregates and top-N lines only (never the raw ledger), under the active filters."""
    m = ctx.model
    s = m.settings
    cols = ["cost_centre", "gl_code", "gl_name", "account_group", "budget", "actual", "ly_actual", "variance_abs", "variance_pct",
            "actual_lfl", "direction", "yoy_abs", "yoy_pct", "material", "run_months"]
    ytd = m.ytd.assign(_k=lambda d: d["fav_impact"].abs()).sort_values("_k", ascending=False) if len(m.ytd) else m.ytd
    mtd = m.mtd.assign(_k=lambda d: d["fav_impact"].abs()).sort_values("_k", ascending=False) if len(m.mtd) else m.mtd
    grp = m.rollup("account_group", "YTD")
    ccr = m.rollup("cost_centre", "YTD")
    tot = m.rollup("total", "YTD")
    rc = ["budget", "actual", "ly_actual", "actual_lfl", "variance_abs", "variance_pct", "direction", "yoy_pct"]
    parts = [SCHEMA_DESCRIPTION, f"Active filters: {s.filter_text()}. Tolerances: materiality abs {s.abs_threshold:,.0f}, pct {s.pct_threshold:.0%}.",
             _table(f"YTD total ({m.settings.period:%b-%y})", tot, ["basis"] + rc),
             _table("YTD by account group", grp, ["account_group"] + rc),
             _table("YTD by cost centre (net result basis)", ccr, ["cost_centre", "basis"] + rc),
             _table(f"YTD top {TOP_N} lines by size of variance", ytd, cols, TOP_N),
             _table(f"MTD {m.settings.period:%b-%y} top {TOP_N} lines", mtd, cols, TOP_N)]
    tables = {"YTD top lines": ytd.head(TOP_N)[[c for c in cols if c in ytd.columns]] if len(ytd) else ytd}
    try:
        from .qa_engine import Engine

        eng = Engine(None, ctx)
        d = eng.d[(eng.d["period"] >= eng.fy0) & (eng.d["period"] <= eng.p)]
        mon = eng.by(d.assign(m_=d["period"].dt.strftime("%Y-%m")), ["m_"], None).rename(columns={"m_": "month"})
        parts.append(_table("Monthly total, fiscal year to date", mon, ["month", "budget", "actual", "ly_actual", "variance_abs", "variance_pct", "direction"]))
        cm = eng.by(d.assign(m_=d["period"].dt.strftime("%Y-%m")), ["cost_centre", "m_"], None).rename(columns={"m_": "month"})
        parts.append(_table("Cost centre by month, fiscal year to date", cm, ["cost_centre", "month", "budget", "actual", "variance_abs", "direction"], 120))
    except Exception:  # noqa: BLE001 - extra context is best effort
        pass
    if m.fye_f is not None:
        fg = rollup_fye(m.fye_f, ["account_group"])
        ft = rollup_fye(m.fye_f, [])
        fc = ["ytd_actual", "remaining_forecast", "fye", "fy_budget", "fye_vs_budget_abs", "fye_vs_budget_pct", "direction"]
        parts += [f"Forecast method: {s.method} (ESTIMATE).", _table("Forecast total", ft, ["basis"] + fc),
                  _table("Forecast by account group", fg, ["account_group"] + fc)]
        if m.backtest is not None:
            parts.append(_table("Back-test MAPE (last 3 months)", m.backtest.assign(line_mape_pct=m.backtest["line_mape"] * 100, group_mape_pct=m.backtest["group_mape"] * 100),
                                ["method", "line_mape_pct", "group_mape_pct"]))
    else:
        parts.append(f"Forecast: {m.forecast_msg}")
    if ctx.build is not None:
        bg = rollup_build(ctx.build.lines, ["account_group"])
        bt = rollup_build(ctx.build.lines, [])
        bc = ["ly_actual", "cy_budget", "cy_fye", "fy1_annual", "growth_vs_fye_pct"]
        parts += ["FY+1 build base: CY FYE.", _table("FY+1 total", bt, ["basis"] + bc), _table("FY+1 by account group", bg, ["account_group"] + bc)]
    if ctx.assumptions is not None:
        a = ctx.assumptions
        parts.append("## Assumptions\n" + ", ".join(f"{k}={getattr(a, k) * 100:.1f}%" for k in ("inflation", "salary_increment", "revenue_growth", "volume_growth")) + "\n")
    return "\n".join(parts), tables


# --------------------------------------------------------------------------- LLM call
LLMFn = Callable[[str, str, str], str]  # (system, user, api_key) -> answer


def call_anthropic(system: str, user: str, api_key: str, model: str = DEFAULT_MODEL) -> str:
    """The only network call in the app (optional Layer 2)."""
    import anthropic  # imported lazily so Layer 1 never needs it

    client = anthropic.Anthropic(api_key=api_key)
    msg = client.messages.create(model=model, max_tokens=700, temperature=0, system=system,
                                 messages=[{"role": "user", "content": user}])
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()


def answer_free_form(ctx: QACtx, question: str, api_key: str | None, llm: LLMFn | None = None) -> QAResult:
    """Send aggregates to the LLM, then verify every number before showing anything."""
    filters = ctx.model.settings.filter_text()
    if not api_key and llm is None:
        return QAResult(question, "Free-form questions need an API key (set the ANTHROPIC_API_KEY environment variable, or put it in .streamlit/secrets.toml). "
                                  "All curated questions work without one.", label=LABEL_AI, filters=filters, verified=False)
    context, tables = build_context(ctx)
    user = f"CONTEXT TABLES\n{context}\n\nQUESTION\n{question}"
    fn = llm or call_anthropic
    try:
        raw = fn(SYSTEM_PROMPT, user, api_key or "")
    except Exception as exc:  # noqa: BLE001 - never crash the app on a network/API error
        return QAResult(question, f"The language model could not be reached ({type(exc).__name__}). Curated questions are unaffected.",
                        label=LABEL_AI, filters=filters, verified=False)
    ok, bad = verify_numbers(raw, context)
    table = next(iter(tables.values()), pd.DataFrame())
    if not ok:
        return QAResult(question, UNVERIFIED_TEXT + f" (Numbers not found in the data: {', '.join(bad)}.)", table,
                        label=LABEL_AI, filters=filters, verified=False)
    n_fig = len(extract_numbers(raw))
    note = (f"All {n_fig} figures matched the computed tables within rounding tolerance. Unmatched figures are never shown."
            if n_fig else "No figures to verify in this answer.")
    return QAResult(question, raw, table, label=LABEL_AI, filters=filters, verified=True, check=note)
