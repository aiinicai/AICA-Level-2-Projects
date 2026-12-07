"""Shared Streamlit helpers: data loading/caching, formatting, tables, AI settings, supervisor runs."""
from __future__ import annotations

import hashlib
import io
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from cfo_system.ai_engine import AIConfig, PRESETS, test_connection
from cfo_system.loader_all import SAMPLE, load_world
from cfo_system.rag import KnowledgeBase, load_default_kb
from . import theme

SEV_ORDER = {"High": 0, "Medium": 1, "Low": 2, "Info": 3}


def _file(name: str, data: bytes):
    b = io.BytesIO(data)
    b.name = name
    return b


# ------------------------------------------------------------------ formatting
def U() -> float:
    return st.session_state.get("U", 1000.0)


def unit_label() -> str:
    u = U()
    return "OMR" if u == 1 else "OMR '000" if u == 1000 else "OMR million"


def money(v):
    if v is None or pd.isna(v):
        return "-"
    d = st.session_state.get("DEC", 0)
    s = f"{abs(v):,.{d}f}"
    return f"({s})" if v < 0 and float(s.replace(",", "")) != 0 else s


def M(v):
    return money(None if v is None else v / U())


def short(v, cur="OMR"):
    """Compact money for KPI tiles."""
    if v is None or pd.isna(v):
        return "-"
    a = abs(v)
    s = f"{a/1e6:,.2f}M" if a >= 1e6 else f"{a/1e3:,.0f}K" if a >= 1e4 else f"{a:,.0f}"
    return f"{'-' if v < 0 else ''}{cur} {s}"


def show_table(df: pd.DataFrame, pct_cols=(), raw_cols=(), colour_cols=(), bold_idx=(), height="auto", status_col=None, scale=True, dec2=()):
    d = df.copy()
    d.attrs = {}
    if not d.index.is_unique:
        d = d.reset_index(drop=True)
    fmt = {}
    for c in d.columns:
        numeric = pd.api.types.is_numeric_dtype(d[c]) and not pd.api.types.is_bool_dtype(d[c])
        if c in pct_cols:
            fmt[c] = lambda v: "-" if pd.isna(v) else f"{v:+.1f}%"
        elif c in dec2:
            fmt[c] = lambda v: "-" if pd.isna(v) else f"{v:,.2f}"
        elif c in raw_cols:
            fmt[c] = lambda v: "-" if pd.isna(v) else (f"{v:,.0f}" if abs(v) >= 100 or float(v).is_integer() else f"{v:,.1f}")
        elif numeric:
            if scale:
                d[c] = d[c] / U()
            fmt[c] = money
    if height == "auto":
        height = int(min(35 * (len(d) + 1) + 3, 900))
    sty = d.style.format(fmt, na_rep="-")
    if colour_cols:
        sty = sty.map(lambda v: "" if (not isinstance(v, (int, float, np.number)) or pd.isna(v) or v == 0) else ("color:#1E8E5A" if v > 0 else "color:#C0392B"), subset=[c for c in colour_cols if c in d.columns])
    if len(bold_idx):
        sty = sty.apply(lambda r: ["font-weight:700;background:#EAF1F9" if r.name in bold_idx else "" for _ in r], axis=1)
    if status_col and status_col in d.columns:
        colours = {"Good": "#1E8E5A", "Watch": "#D98A00", "Weak": "#C0392B", "BREACH": "#C0392B", "Early warning": "#D98A00", "Compliant": "#1E8E5A",
                   "High": "#C0392B", "Medium": "#D98A00", "Low": "#1F5FA8", "OK": "#1E8E5A", "Red": "#C0392B", "Amber": "#D98A00", "Green": "#1E8E5A",
                   "BLOCK": "#C0392B", "Review": "#D98A00", "Clear": "#1E8E5A"}
        sty = sty.map(lambda v: f"color:{colours[v]};font-weight:700" if v in colours else "", subset=[status_col])
    st.dataframe(sty, width="stretch", height=height)


def show_chart(fig, key: str, height: int | None = None):
    if height:
        fig.update_layout(height=height)
    st.plotly_chart(fig, width="stretch", key=key)


def want_charts() -> bool:
    return st.session_state.get("view", "Charts & numbers") != "Numbers only"


def want_numbers() -> bool:
    return st.session_state.get("view", "Charts & numbers") != "Charts only"


# ---------------------------------------------------------------- AI settings
def ai_cfg() -> AIConfig:
    mode = st.session_state.get("ai_mode", "Free online AI (no key)")
    if mode.startswith("Offline"):
        return AIConfig(mode="offline")
    if mode.startswith("Free"):
        return AIConfig(mode="free")
    return AIConfig(mode="custom", base_url=st.session_state.get("ai_url", ""), api_key=st.session_state.get("ai_key", ""), model=st.session_state.get("ai_model", ""))


# ------------------------------------------------------------------ data/world
@st.cache_resource(show_spinner="Building the financial model, ageing, forecasts and policy index ...")
def _build_world(key: str, _files: dict, company: str, min_cash: float, facility: float | None, overrides_json: str):
    import json
    kb = load_default_kb()
    for name, data in _files.get("policies", []):
        try:
            kb.add_file(name, data)
        except Exception:
            pass
    f = lambda k: (_file(*_files[k]) if _files.get(k) else None)
    world, msgs = load_world(f("tb"), f("bud"), f("sub"), f("hist"), {n: d for n, d in _files.get("docs", [])}, kb=kb, company=company,
                             min_cash=min_cash, facility_limit=facility, overrides=json.loads(overrides_json) or None)
    return world, msgs


def collect_files() -> tuple[str, dict]:
    ss = st.session_state
    if ss.get("source", "Sample company") == "Sample company":
        files = {"tb": ("Sample_TrialBalance.xlsx", (SAMPLE / "Sample_TrialBalance.xlsx").read_bytes()),
                 "bud": ("Sample_Budget.xlsx", (SAMPLE / "Sample_Budget.xlsx").read_bytes()),
                 "sub": ("Sample_Subledgers.xlsx", (SAMPLE / "Sample_Subledgers.xlsx").read_bytes()),
                 "hist": ("Sample_Payment_History.xlsx", (SAMPLE / "Sample_Payment_History.xlsx").read_bytes()),
                 "docs": [(f.name, f.read_bytes()) for f in sorted((SAMPLE / "documents").glob("*"))]}
    else:
        files = {}
        for k in ("tb", "bud", "sub", "hist"):
            u = ss.get(f"up_{k}")
            files[k] = (u.name, u.getvalue()) if u is not None else None
        files["docs"] = [(u.name, u.getvalue()) for u in (ss.get("up_docs") or [])]
    files["policies"] = [(u.name, u.getvalue()) for u in (ss.get("up_policies") or [])]
    h = hashlib.md5()
    for k, v in files.items():
        for item in (v if isinstance(v, list) else [v]):
            if item:
                h.update(item[0].encode()); h.update(hashlib.md5(item[1]).digest())
    return h.hexdigest(), files


def get_world():
    import json
    key, files = collect_files()
    if files.get("tb") is None:
        return None, {"errors": ["Upload a trial balance on the Data & Settings page (or switch to the sample company)."], "warnings": []}
    ss = st.session_state
    company = ss.get("company", "Gulf Equipment Trading LLC") if ss.get("source", "Sample company") == "Sample company" else (ss.get("company") or "Company")
    ov = json.dumps(ss.get("map_overrides", {}), sort_keys=True)
    min_cash = float(ss.get("min_cash", 300_000))
    fac = ss.get("facility_limit") or None
    try:
        return _build_world(key + f"|{company}|{min_cash}|{fac}|{ov}", files, company, min_cash, fac, ov)
    except Exception as e:
        return None, {"errors": [f"Could not process the files: {type(e).__name__}: {e}"], "warnings": []}


# ----------------------------------------------------------- agent supervisor
def run_review(world, question: str = "", mc_runs: int = 800):
    from cfo_system.agents import Supervisor
    cfg = ai_cfg()
    res = Supervisor(world, cfg, mc_runs=mc_runs, narrate_agents=bool(st.session_state.get("agent_llm", True))).run(question)
    return res


def last_review():
    return st.session_state.get("review")


def ensure_review(world, mc_runs: int = 800):
    """Run (once per data version) the full multi-agent review with the offline narrator so every page can show findings instantly."""
    sig = id(world)
    r = st.session_state.get("review")
    if r is None or st.session_state.get("review_sig") != sig:
        from cfo_system.agents import Supervisor
        res = Supervisor(world, None, mc_runs=mc_runs, narrate_agents=False).run("")
        st.session_state["review"], st.session_state["review_sig"] = res, sig
        st.session_state["chat"] = []
    return st.session_state["review"]
