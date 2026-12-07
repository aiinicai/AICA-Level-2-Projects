"""
AI layer - the "Virtual CFO" voice.

* All numbers are computed by the finance engine; the AI only *explains* them.
* Only a compact, aggregated summary (no ledger lines, no customer / supplier names,
  no company name unless the user opts in) is sent to the online AI.
* Three modes, so the app always works:
    1. "free"    - keyless public endpoint (Pollinations, OpenAI-compatible)
    2. "custom"  - any OpenAI-compatible endpoint with your own (free-tier) key:
                   Groq, OpenRouter, Google Gemini, OpenAI ...
    3. "offline" - deterministic rule-based analyst (also the automatic fallback)
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass

import numpy as np
import pandas as pd
import requests

from .engine import FinancialModel, build_is
from .ratios import ratio_table, ratio_trend
from .variance import account_variance, top_variances

FREE_URL = "https://text.pollinations.ai/openai"
FREE_MODEL = "openai"

PRESETS = {
    "Groq (free tier key)": ("https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
    "OpenRouter (free models)": ("https://openrouter.ai/api/v1", "meta-llama/llama-3.3-70b-instruct:free"),
    "Google Gemini (free tier key)": ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.0-flash"),
    "OpenAI": ("https://api.openai.com/v1", "gpt-4o-mini"),
    "Other OpenAI-compatible": ("", ""),
}

SECTIONS = {
    "executive_summary": "Executive summary for the board: 4-5 crisp bullet points (performance, cash & debt, biggest risk, headline action).",
    "performance": "Commentary on revenue, gross margin, EBITDA and net profit versus budget and prior year. 4-6 sentences.",
    "variance": "Explain the main budget variances and likely causes to investigate. 4-6 sentences. Do not invent causes as facts - phrase as 'to be confirmed'.",
    "working_capital": "Commentary on receivables, inventory and payables (days, aging, overdue, concentration). 4-6 sentences.",
    "liquidity_leverage": "Commentary on liquidity, borrowings, cash flow, interest cover and covenant headroom. 4-6 sentences.",
    "risks_actions": "Top 5 risks, each with a specific recommended management action. Numbered list.",
    "outlook": "Short forward-looking comment (3-4 sentences) based only on the trends and any forecast supplied.",
}

SYSTEM_PROMPT = (
    "You are the Virtual CFO of a company, advising the CFO and the Board of Directors. "
    "Use ONLY the figures in the JSON data provided; never invent numbers, customers or causes. "
    "If something cannot be answered from the data, say so. Quote amounts with the currency code and thousands "
    "separators, percentages with one decimal. Be concise, specific and professional - board-level language, "
    "no filler, no disclaimers. Variances are signed so that positive = favourable and negative = adverse."
)


@dataclass
class AIConfig:
    mode: str = "free"            # free | custom | offline
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    timeout: int = 75
    share_company_name: bool = False


# ----------------------------------------------------------------- utilities
def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if (pd.isna(o) or np.isinf(o)) else round(float(o), 2)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (pd.Timestamp,)):
        return o.strftime("%Y-%m-%d")
    return o


def build_context(m: FinancialModel, p, insights: list[dict], ar=None, ap=None, inv=None,
                  forecast: pd.DataFrame | None = None, share_company_name: bool = False) -> dict:
    from .insights import kpis
    p = pd.Timestamp(p)
    k = kpis(m, p)
    ytd = m.income_statement(p, "YTD")
    ctx = {"company": m.company if share_company_name else "The Company", "currency": m.currency,
           "period_end": p.strftime("%Y-%m-%d"), "months_in_financial_year": k["fy_months"],
           "amounts": "full currency units"}
    ctx["income_statement_ytd"] = {
        line: {c: ytd.loc[line, c] for c in ytd.columns} for line in ytd.index}
    if not m.pl_month[p].isna().any():
        mon = m.income_statement(p, "Month")
        ctx["income_statement_month"] = {l: {c: mon.loc[l, c] for c in mon.columns}
                                         for l in ("Revenue", "Gross profit", "EBITDA", "Net profit")}
    t = m.bs_totals(p)
    ctx["balance_sheet"] = {**t, "cash": m.cash(p), "borrowings": m.debt(p), "net_debt": m.net_debt(p)}
    py = m.prior_year_period(p)
    if py is not None:
        ctx["balance_sheet_prior_year"] = {"cash": m.cash(py), "borrowings": m.debt(py), "net_debt": m.net_debt(py),
                                           "total_assets": m.bs_totals(py)["Total assets"]}
    cf = m.cashflow(m.period_range_ytd(p))
    if not cf.empty:
        ctx["cash_flow_ytd"] = {i: cf.loc[i, "Amount"] for i in cf.index if i != "Check: movement vs balance sheet"}
    rt = ratio_table(m, p)
    ctx["ratios"] = {r["Ratio"]: {"value": r["Value"], "unit": r["Unit"], "prior_year": r["Prior year"], "status": r["Status"]}
                     for r in rt.to_dict("records")}
    if m.has_budget:
        tv = top_variances(account_variance(m, p, "YTD"), 8)
        ctx["top_account_variances_ytd"] = [
            dict(account=r["Name"], actual=r["Actual"], budget=r["Budget"],
                 variance_favourable_positive=r["Variance"], var_pct=r["Var %"]) for r in tv.to_dict("records")]
    ag = {}
    for key, d in (("receivables", ar), ("payables", ap), ("inventory", inv)):
        if d:
            ag[key] = d["kpi"]
    if ag:
        ctx["aging"] = {k2: {a: b for a, b in v.items() if not str(a).startswith("top1_name")} for k2, v in ag.items()}
    ctx["alerts"] = [{"severity": i["severity"], "title": i["title"], "detail": i["detail"], "suggested_action": i["action"]}
                     for i in insights[:12]]
    tr = ratio_trend(m, ["Receivable days (DSO)", "Inventory days (DIO)", "Payable days (DPO)"]).tail(12)
    mtrend = m.is_trend().T.tail(12)
    ctx["trend_last_12_months"] = {
        "month": [d.strftime("%b-%y") for d in mtrend.index],
        "revenue": mtrend["Revenue"].round(0).tolist(), "ebitda": mtrend["EBITDA"].round(0).tolist(),
        "net_profit": mtrend["Net profit"].round(0).tolist(),
        "dso": tr["Receivable days (DSO)"].round(1).tolist()[-len(mtrend):],
        "dio": tr["Inventory days (DIO)"].round(1).tolist()[-len(mtrend):],
        "dpo": tr["Payable days (DPO)"].round(1).tolist()[-len(mtrend):]}
    if forecast is not None and len(forecast):
        ctx["statistical_revenue_forecast"] = {d.strftime("%b-%y"): v for d, v in forecast["Forecast"].items()}
    return _clean(ctx)


# ------------------------------------------------------------------ LLM calls
def _post(cfg: AIConfig, messages: list[dict]) -> tuple[str | None, str | None]:
    if cfg.mode == "free":
        url, headers = FREE_URL, {"Content-Type": "application/json"}
        body = {"model": FREE_MODEL, "messages": messages, "temperature": 0.3, "private": True}
    else:
        if not cfg.base_url or not cfg.api_key or not cfg.model:
            return None, "Missing endpoint, model or API key."
        url = cfg.base_url.rstrip("/") + "/chat/completions"
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {cfg.api_key}"}
        body = {"model": cfg.model, "messages": messages, "temperature": 0.3}
    err = None
    for attempt in range(2):
        try:
            r = requests.post(url, headers=headers, json=body, timeout=cfg.timeout)
            if r.status_code == 429 and attempt == 0:
                time.sleep(8)               # anonymous tier is rate-limited
                continue
            if r.status_code != 200:
                err = f"HTTP {r.status_code}: {r.text[:200]}"
                break
            data = r.json()
            text = data["choices"][0]["message"]["content"]
            if not text or not text.strip():
                err = "Empty reply from the AI service."
                break
            return text.strip(), None
        except Exception as e:                       # network, JSON, timeout ...
            err = f"{type(e).__name__}: {str(e)[:200]}"
            break
    return None, err


def test_connection(cfg: AIConfig) -> tuple[bool, str]:
    if cfg.mode == "offline":
        return True, "Offline analyst selected - no connection needed."
    text, err = _post(cfg, [{"role": "user", "content": "Reply with the single word: OK"}])
    return (text is not None), (text or err or "No reply")


# ------------------------------------------------------------ board commentary
def _compact(ctx: dict) -> str:
    return json.dumps(ctx, separators=(",", ":"), ensure_ascii=False)


def board_commentary(ctx: dict, cfg: AIConfig, sections: list[str] | None = None) -> dict:
    """Returns {'sections': {key: text}, 'source': 'online'|'offline', 'error': str|None}."""
    sections = sections or list(SECTIONS)
    offline = {k: offline_section(k, ctx) for k in sections}
    if cfg.mode == "offline":
        return {"sections": offline, "source": "offline", "error": None}
    spec = "\n".join(f"- {k}: {SECTIONS[k]}" for k in sections)
    user = (f"Prepare board-pack commentary from this financial data (JSON):\n{_compact(ctx)}\n\n"
            f"Write each of these sections, in this order:\n{spec}\n\n"
            "FORMAT: start every section with a line exactly like '### SECTION: <key>' followed by the text. "
            "Use markdown bullets where a list is requested. No other headings.")
    text, err = _post(cfg, [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}])
    if text is None:
        return {"sections": offline, "source": "offline", "error": err}
    parsed = {}
    for m_ in re.finditer(r"###\s*SECTION:\s*([a-z_]+)\s*\n(.*?)(?=\n###\s*SECTION:|\Z)", text, re.S | re.I):
        parsed[m_.group(1).lower()] = m_.group(2).strip()
    out, used_ai = {}, 0
    for k in sections:
        if parsed.get(k):
            out[k], used_ai = parsed[k], used_ai + 1
        else:
            out[k] = offline[k]
    if used_ai == 0:
        return {"sections": offline, "source": "offline", "error": "AI reply could not be parsed - used offline analyst."}
    return {"sections": out, "source": "online", "error": None if used_ai == len(sections) else "Some sections were filled by the offline analyst."}


def answer_question(question: str, ctx: dict, history: list[dict], cfg: AIConfig) -> tuple[str, str, str | None]:
    """Returns (answer, source, error)."""
    if cfg.mode != "offline":
        msgs = [{"role": "system", "content": SYSTEM_PROMPT + "\nFINANCIAL DATA (JSON): " + _compact(ctx)}]
        msgs += [{"role": h["role"], "content": h["content"]} for h in history[-6:]]
        msgs.append({"role": "user", "content": question})
        text, err = _post(cfg, msgs)
        if text:
            return text, "online", None
        return offline_answer(question, ctx), "offline", err
    return offline_answer(question, ctx), "offline", None


# --------------------------------------------------------------- offline analyst
def _f(x, cur="", dec=0):
    return "n/a" if x is None else f"{cur} {x:,.{dec}f}".strip()


def _pct(a, b):
    return None if (a is None or b in (None, 0)) else (a - b) / abs(b) * 100


def offline_section(key: str, ctx: dict) -> str:
    cur = ctx["currency"]
    is_ = ctx.get("income_statement_ytd", {})
    g = lambda line, col: (is_.get(line) or {}).get(col)
    rev, bud, py = g("Revenue", "Actual"), g("Revenue", "Budget"), g("Revenue", "Prior year")
    ebitda, ebitda_b = g("EBITDA", "Actual"), g("EBITDA", "Budget")
    np_, np_b, np_py = g("Net profit", "Actual"), g("Net profit", "Budget"), g("Net profit", "Prior year")
    gp = g("Gross profit", "Actual")
    gm = gp / rev * 100 if gp and rev else None
    gm_b = (g("Gross profit", "Budget") / bud * 100) if g("Gross profit", "Budget") and bud else None
    bs = ctx.get("balance_sheet", {})
    ratios = ctx.get("ratios", {})
    rv = lambda n: (ratios.get(n) or {}).get("value")
    rpy = lambda n: (ratios.get(n) or {}).get("prior_year")
    months = ctx.get("months_in_financial_year")
    per = ctx["period_end"]
    alerts = ctx.get("alerts", [])
    high = [a for a in alerts if a["severity"] in ("High", "Medium")]

    if key == "executive_summary":
        lines = []
        if rev is not None:
            s = f"- **Revenue** for the {months} months to {per} is {_f(rev, cur)}"
            if bud: s += f", {_pct(rev, bud):+.1f}% against budget"
            if py: s += f" and {_pct(rev, py):+.1f}% on last year"
            lines.append(s + ".")
        if ebitda is not None:
            s = f"- **EBITDA** is {_f(ebitda, cur)} ({ebitda / rev * 100:.1f}% margin)" if rev else f"- **EBITDA** is {_f(ebitda, cur)}"
            if ebitda_b: s += f", {_pct(ebitda, ebitda_b):+.1f}% against budget"
            lines.append(s + f"; **net profit** is {_f(np_, cur)}" + (f" ({_pct(np_, np_b):+.1f}% vs budget)." if np_b else "."))
        if bs:
            lines.append(f"- **Cash** is {_f(bs.get('cash'), cur)} and **net debt** {_f(bs.get('net_debt'), cur)}"
                         + (f" (net debt / EBITDA {rv('Net debt / EBITDA'):.1f}x)." if rv("Net debt / EBITDA") is not None else "."))
        for a in high[:2]:
            lines.append(f"- **Watch:** {a['title']}.")
        return "\n".join(lines)

    if key == "performance":
        t = []
        if rev is not None:
            t.append(f"Revenue of {_f(rev, cur)} is {_pct(rev, bud):+.1f}% against budget" if bud else f"Revenue of {_f(rev, cur)}")
            if py: t[-1] += f" and {_pct(rev, py):+.1f}% year on year"
            t[-1] += "."
        if gm is not None:
            t.append(f"Gross margin is {gm:.1f}%" + (f" versus {gm_b:.1f}% budgeted" if gm_b else "") + ".")
        if ebitda is not None:
            t.append(f"EBITDA is {_f(ebitda, cur)}" + (f" against a budget of {_f(ebitda_b, cur)}" if ebitda_b else "") + ".")
        if np_ is not None:
            t.append(f"Net profit is {_f(np_, cur)}" + (f", {_pct(np_, np_py):+.1f}% on last year" if np_py else "") + ".")
        return " ".join(t)

    if key == "variance":
        tv = ctx.get("top_account_variances_ytd")
        if not tv:
            return "No budget was uploaded, so no budget variance analysis is available."
        parts = []
        for v in tv[:4]:
            fav = "favourable" if v["variance_favourable_positive"] >= 0 else "adverse"
            vp = f" ({v['var_pct']:+.1f}%)" if v.get("var_pct") is not None else ""
            parts.append(f"{v['account']} is {_f(abs(v['variance_favourable_positive']), cur)}{vp} {fav}")
        return ("The largest year-to-date budget variances are: " + "; ".join(parts) +
                ". The underlying causes (volume, price, mix, timing) are to be confirmed with the budget owners.")

    if key == "working_capital":
        t = []
        if rv("Receivable days (DSO)"):
            t.append(f"Receivable days are {rv('Receivable days (DSO)'):.0f}" + (f" (last year {rpy('Receivable days (DSO)'):.0f})" if rpy("Receivable days (DSO)") else "") +
                     f", inventory days {rv('Inventory days (DIO)'):.0f} and payable days {rv('Payable days (DPO)'):.0f}, giving a cash conversion cycle of {rv('Cash conversion cycle'):.0f} days.")
        a = ctx.get("aging", {})
        if "receivables" in a:
            r_ = a["receivables"]
            t.append(f"{r_['overdue_pct']:.0f}% of receivables are overdue and {r_['over90_pct']:.1f}% are more than 90 days past due; the top five customers represent {r_['top5_pct']:.0f}% of the ledger.")
        if "inventory" in a:
            i_ = a["inventory"]
            t.append(f"{i_['over180_pct']:.0f}% of stock value ({_f(i_['over180'], cur)}) has not moved for more than 180 days.")
        if "payables" in a:
            p_ = a["payables"]
            t.append(f"{p_['overdue_pct']:.0f}% of payables are past their due date.")
        return " ".join(t) or "Working-capital detail is not available."

    if key == "liquidity_leverage":
        t = []
        if rv("Current ratio") is not None:
            t.append(f"The current ratio is {rv('Current ratio'):.2f} and the quick ratio {rv('Quick ratio'):.2f}; cash covers {rv('Cash ratio'):.2f}x of current liabilities.")
        t.append(f"Borrowings are {_f(bs.get('borrowings'), cur)} against cash of {_f(bs.get('cash'), cur)}, i.e. net debt of {_f(bs.get('net_debt'), cur)}.")
        if rv("Net debt / EBITDA") is not None:
            t.append(f"Net debt / EBITDA is {rv('Net debt / EBITDA'):.1f}x and interest cover {rv('Interest cover'):.1f}x.")
        cf = ctx.get("cash_flow_ytd", {})
        if cf.get("Net cash from operating activities") is not None:
            t.append(f"Operating cash flow year to date is {_f(cf['Net cash from operating activities'], cur)}, after capex of {_f(abs(cf.get('Purchase of property, plant & equipment', 0)), cur)} and dividends / other equity movements of {_f(abs(cf.get('Dividends & other equity movements', 0)), cur)}.")
        return " ".join(t)

    if key == "risks_actions":
        rs = [a for a in alerts if a["severity"] in ("High", "Medium", "Low")][:5]
        if not rs:
            return "No significant risks were flagged by the rule-based review."
        return "\n".join(f"{i}. **{a['title']}** - {a['suggested_action'] or a['detail']}" for i, a in enumerate(rs, 1))

    if key == "outlook":
        fc = ctx.get("statistical_revenue_forecast")
        tr = ctx.get("trend_last_12_months", {})
        t = []
        if fc:
            vals = list(fc.items())
            t.append(f"A statistical projection (trend and seasonality) indicates revenue of about {_f(vals[0][1], cur)} in {vals[0][0]} and {_f(vals[-1][1], cur)} in {vals[-1][0]}.")
        if tr.get("dso") and len(tr["dso"]) > 3:
            d = tr["dso"][-1] - tr["dso"][-4]
            t.append(f"Receivable days have {'risen' if d > 0 else 'fallen'} by {abs(d):.0f} days over the last three months, which {'will keep absorbing cash' if d > 0 else 'supports cash generation'}.")
        t.append("Key sensitivities are sales conversion against budget, gross margin and the pace of collections; the Forecast & Scenarios page quantifies each.")
        return " ".join(t)
    return ""


def offline_answer(question: str, ctx: dict) -> str:
    q = question.lower()
    routes = [
        (("risk", "concern", "worry", "alert", "action", "recommend"), "risks_actions"),
        (("variance", "budget", "plan", "overspend", "underspend"), "variance"),
        (("receivable", "dso", "customer", "collection", "inventory", "stock", "payable", "supplier", "working capital", "aging", "ageing"), "working_capital"),
        (("cash", "debt", "borrow", "loan", "liquid", "leverage", "interest", "covenant", "current ratio"), "liquidity_leverage"),
        (("revenue", "sales", "profit", "margin", "ebitda", "performance"), "performance"),
        (("outlook", "forecast", "next", "future", "expect"), "outlook"),
    ]
    for kws, sec in routes:
        if any(k in q for k in kws):
            return offline_section(sec, ctx) + "\n\n*(Answered by the offline analyst from the computed figures. Switch on the online AI for free-form questions.)*"
    return offline_section("executive_summary", ctx) + "\n\n*(Offline analyst: I could not match your question to a topic, so here is the executive summary.)*"
