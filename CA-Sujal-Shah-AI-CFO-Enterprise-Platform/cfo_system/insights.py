"""Rule-based KPIs, alerts and recommended actions (also the offline 'virtual CFO')."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .engine import FinancialModel, build_is
from .ratios import ratios_at

SEV_ORDER = {"High": 0, "Medium": 1, "Low": 2, "Positive": 3}


def kpis(m: FinancialModel, p) -> dict:
    p = pd.Timestamp(p)
    a = build_is(m.ytd_vals(p))
    out = {"period": p, "fy_months": m.months_in_fy(p),
           "revenue_ytd": a["Revenue"], "gross_profit_ytd": a["Gross profit"], "ebitda_ytd": a["EBITDA"],
           "net_profit_ytd": a["Net profit"], "cash": m.cash(p), "debt": m.debt(p), "net_debt": m.net_debt(p)}
    bv = m.bud_vals(p, "YTD")
    if bv is not None:
        b = build_is(bv)
        out.update({"revenue_budget": b["Revenue"], "ebitda_budget": b["EBITDA"], "net_profit_budget": b["Net profit"],
                    "gross_profit_budget": b["Gross profit"]})
    pv = m.py_vals(p, "YTD")
    if pv is not None:
        c = build_is(pv)
        out.update({"revenue_py": c["Revenue"], "ebitda_py": c["EBITDA"], "net_profit_py": c["Net profit"]})
    month_ok = not m.pl_month[p].isna().any()
    if month_ok:
        mm = build_is(m.month_vals(p))
        out.update({"revenue_month": mm["Revenue"], "net_profit_month": mm["Net profit"]})
        mb = m.bud_vals(p, "Month")
        if mb is not None:
            out["revenue_month_budget"] = build_is(mb)["Revenue"]
    r = ratios_at(m, p)
    out["ratios"] = r
    cf = m.cashflow(m.period_range_ytd(p))
    if not cf.empty:
        out["ocf_ytd"] = cf.loc["Net cash from operating activities", "Amount"]
        out["capex_ytd"] = cf.loc["Purchase of property, plant & equipment", "Amount"]
    return out


def _pct(a, b):
    return (a - b) / abs(b) * 100 if b and not pd.isna(b) else np.nan


def collect_insights(m: FinancialModel, p, ar=None, ap=None, inv=None, ecl_gap=None, inv_gap=None) -> list[dict]:
    """Return list of dicts: severity, area, title, detail, action.  ar/ap/inv are aging dicts."""
    p = pd.Timestamp(p)
    k = kpis(m, p)
    r = k["ratios"]
    cur = m.currency
    fmt = lambda x: f"{cur} {x:,.0f}"
    out = []

    def add(sev, area, title, detail, action=""):
        out.append({"severity": sev, "area": area, "title": title, "detail": detail, "action": action})

    # ---- performance vs budget
    if "revenue_budget" in k:
        v = _pct(k["revenue_ytd"], k["revenue_budget"])
        if v < -5:
            add("High", "Revenue", f"Revenue is {abs(v):.1f}% below budget YTD",
                f"Revenue {fmt(k['revenue_ytd'])} vs budget {fmt(k['revenue_budget'])}.",
                "Review the pipeline by product line, agree a recovery plan with sales and re-forecast the year-end.")
        elif v < -2:
            add("Medium", "Revenue", f"Revenue is {abs(v):.1f}% below budget YTD",
                f"Revenue {fmt(k['revenue_ytd'])} vs budget {fmt(k['revenue_budget'])}.",
                "Identify which product lines are behind and whether the shortfall is timing or structural.")
        elif v > 2:
            add("Positive", "Revenue", f"Revenue is {v:.1f}% ahead of budget YTD", f"Revenue {fmt(k['revenue_ytd'])}.", "")
        e = _pct(k["ebitda_ytd"], k["ebitda_budget"])
        if e < -10:
            add("High", "Profitability", f"EBITDA is {abs(e):.1f}% below budget YTD",
                f"EBITDA {fmt(k['ebitda_ytd'])} vs budget {fmt(k['ebitda_budget'])} (gap {fmt(k['ebitda_ytd'] - k['ebitda_budget'])}).",
                "Split the gap between volume, margin and overheads (see Budget Variance) and decide on corrective actions.")
        elif e < -5:
            add("Medium", "Profitability", f"EBITDA is {abs(e):.1f}% below budget YTD",
                f"EBITDA {fmt(k['ebitda_ytd'])} vs budget {fmt(k['ebitda_budget'])}.", "Tighten discretionary spend and protect margin.")
        gm_a = k["gross_profit_ytd"] / k["revenue_ytd"] * 100 if k["revenue_ytd"] else np.nan
        gm_b = k["gross_profit_budget"] / k["revenue_budget"] * 100 if k["revenue_budget"] else np.nan
        if not pd.isna(gm_a) and not pd.isna(gm_b) and gm_a - gm_b < -0.5:
            add("High" if gm_a - gm_b < -1.5 else "Medium", "Margin",
                f"Gross margin {gm_a:.1f}% is {gm_b - gm_a:.1f} pts below budget ({gm_b:.1f}%)",
                "Margin dilution reduces profit more than the revenue shortfall alone.",
                "Check discounting, product mix, supplier price increases and freight cost recovery.")
        # opex overspends
        av = m.income_statement(p, "YTD")
        for line in ["Staff costs", "Occupancy costs", "Selling, marketing & travel", "Administrative expenses"]:
            if "Var %" in av and av.loc[line, "Var %"] < -8 and abs(av.loc[line, "Variance"]) > 0.005 * k["revenue_ytd"]:
                add("Medium", "Overheads", f"{line} overspent by {abs(av.loc[line, 'Var %']):.0f}% vs budget",
                    f"Adverse variance {fmt(abs(av.loc[line, 'Variance']))} YTD.", "Obtain explanations from the cost-centre owner and freeze non-essential spend.")
    py_np = k.get("net_profit_py")
    if py_np:
        yy = _pct(k["net_profit_ytd"], py_np)
        if yy < -10:
            add("Medium", "Profitability", f"Net profit is down {abs(yy):.1f}% on last year",
                f"{fmt(k['net_profit_ytd'])} vs {fmt(py_np)}.", "Investigate the main drivers of the decline.")
    # ---- working capital
    dso, dio, dpo, ccc = (r["Receivable days (DSO)"], r["Inventory days (DIO)"], r["Payable days (DPO)"], r["Cash conversion cycle"])
    py = m.prior_year_period(p)
    rp = ratios_at(m, py) if py is not None else None
    if dso > 75 or (rp and dso - rp["Receivable days (DSO)"] > 5):
        chg = f" (up {dso - rp['Receivable days (DSO)']:.0f} days on last year)" if rp else ""
        add("High" if dso > 75 else "Medium", "Receivables", f"Receivable days at {dso:.0f}{chg}",
            f"Each day of DSO ties up about {fmt(k['revenue_ytd'] / max(k['fy_months'], 1) * 12 / 365)} of cash.",
            "Intensify collections on overdue accounts, review credit limits and consider early-payment incentives.")
    if dio > 90 or (rp and dio - rp["Inventory days (DIO)"] > 5):
        add("Medium", "Inventory", f"Inventory days at {dio:.0f}", "Stock is turning slower than last year; cash is being absorbed.",
            "Review purchasing plans, slow-moving stock and supplier consignment options.")
    if rp and dpo - rp["Payable days (DPO)"] < -4:
        add("Low", "Payables", f"Payable days fell to {dpo:.0f} (from {rp['Payable days (DPO)']:.0f})",
            "Suppliers are being paid earlier than before, increasing the funding need.", "Check whether supplier terms were lost; renegotiate where possible.")
    if ccc > 100:
        add("Medium", "Working capital", f"Cash conversion cycle is {ccc:.0f} days",
            "Long cycle means growth must be funded by borrowings.", "Set targets for DSO/DIO/DPO and track them monthly.")
    if ar:
        kp = ar["kpi"]
        if kp["over90_pct"] > 10:
            add("High", "Receivables", f"{kp['over90_pct']:.1f}% of receivables are more than 90 days overdue ({fmt(kp['over90'])})",
                f"Top customer concentration: top 5 = {kp['top5_pct']:.0f}% of the ledger.",
                "Escalate the >90-day accounts, agree payment plans and review provisioning.")
        elif kp["overdue_pct"] > 40:
            add("Medium", "Receivables", f"{kp['overdue_pct']:.0f}% of receivables are overdue", f"Overdue {fmt(kp['overdue'])}.", "Weekly collections review with sales.")
        if kp["top1_pct"] > 20:
            add("Medium", "Concentration", f"{kp['top1_name']} is {kp['top1_pct']:.0f}% of receivables", "Single-customer concentration risk.", "Consider credit insurance or tighter limits.")
    if ecl_gap is not None and ecl_gap > 0:
        add("Medium", "Provisioning", f"Indicative credit-loss provision exceeds booked allowance by {fmt(ecl_gap)}",
            "Based on the provision matrix in the Aging page.", "Assess whether an additional ECL charge is needed before closing.")
    if inv:
        kp = inv["kpi"]
        if kp["over180_pct"] > 20:
            add("Medium", "Inventory", f"{kp['over180_pct']:.0f}% of stock ({fmt(kp['over180'])}) has not moved for 180+ days",
                f"{kp['slow_items']} item(s) affected.", "Run a clearance plan and review the inventory provision.")
    if inv_gap is not None and inv_gap > 0:
        add("Medium", "Provisioning", f"Indicative inventory provision exceeds booked provision by {fmt(inv_gap)}", "", "Review slow-moving stock and NRV.")
    if ap:
        kp = ap["kpi"]
        if kp["over90_pct"] > 5:
            add("Medium", "Payables", f"{kp['over90_pct']:.0f}% of payables are 90+ days overdue", "Risk to supply continuity and supplier relations.", "Prioritise settlement of critical suppliers.")
    # ---- liquidity / leverage / cash
    if r["Current ratio"] < 1.2:
        add("High", "Liquidity", f"Current ratio {r['Current ratio']:.2f} is below 1.2", "", "Arrange committed facilities or accelerate collections.")
    if r["Cash ratio"] < 0.1:
        add("Medium", "Liquidity", f"Cash covers only {r['Cash ratio']:.2f}x of current liabilities",
            f"Cash {fmt(k['cash'])} against short-term obligations; reliance on bank lines.", "Agree headroom on working-capital lines and forecast weekly cash.")
    if r["Net debt / EBITDA"] > 3:
        add("High", "Leverage", f"Net debt / EBITDA at {r['Net debt / EBITDA']:.1f}x", "Above a typical 3.0x covenant level.", "Prioritise deleveraging and avoid new debt-funded capex.")
    elif r["Net debt / EBITDA"] > 2:
        add("Medium", "Leverage", f"Net debt / EBITDA at {r['Net debt / EBITDA']:.1f}x", "Approaching typical covenant limits.", "Monitor covenants monthly.")
    if rp and k["net_debt"] > 0:
        dchg = _pct(k["net_debt"], m.net_debt(py))
        if dchg > 15:
            add("Medium", "Leverage", f"Net debt is up {dchg:.0f}% on last year", f"Net debt {fmt(k['net_debt'])}.", "Link capex and dividend decisions to cash generation.")
    if r["Interest cover"] < 3:
        add("High" if r["Interest cover"] < 2 else "Medium", "Leverage", f"Interest cover only {r['Interest cover']:.1f}x", "", "Reduce borrowing cost or debt.")
    if "ocf_ytd" in k and k["ocf_ytd"] < 0:
        add("High", "Cash flow", f"Operating cash flow is negative YTD ({fmt(k['ocf_ytd'])})", "Profits are not converting into cash.", "Focus on working capital release.")
    # ---- positives
    if r["Return on equity"] >= 12:
        add("Positive", "Returns", f"Return on equity {r['Return on equity']:.1f}%", "Returns on shareholder funds are healthy.", "")
    if r["Interest cover"] >= 4:
        add("Positive", "Leverage", f"Interest cover comfortable at {r['Interest cover']:.1f}x", "", "")
    out.sort(key=lambda d: SEV_ORDER[d["severity"]])
    return out
