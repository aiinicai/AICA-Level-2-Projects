"""Rule-based management commentary (deterministic, auditable) + AI prompt export."""
from __future__ import annotations

import pandas as pd

from . import config as C
from .engine import Model

LEAF_DIR = {lbl: d for _k, lbl, d, kind, _ in C.MIS_SPEC if kind == "leaf"}

ACTIONS = {
    "Revenue": "Review {pc} pipeline, pricing and utilisation; agree a recovery plan with its head.",
    "Materials & goods sold": "Check purchase prices and wastage against standard; renegotiate key supplier rates.",
    "Direct labour": "Review overtime and crew productivity against the budgeted labour ratio.",
    "Subcontractors": "Re-tender or cap subcontract packages and track against the bill of quantities.",
    "Fuel & equipment costs": "Monitor fuel and maintenance per unit; tighten preventive-maintenance scheduling.",
    "Staff costs": "Freeze non-critical hiring; review overtime and allowances.",
    "Insurance, professional & other": "Pre-approve professional fees and consultancy; review scope of work.",
    "IT & communication": "Review licences and project spend; defer non-critical IT purchases.",
    "Premises & utilities": "Review repair backlog and utility consumption.",
    "Travel & marketing": "Apply trip pre-approval; re-phase marketing spend.",
    "Credit loss expense": "Review ageing and customer limits; tighten collections.",
}


def omr(x: float, unit="m") -> str:
    sign = "-" if x < 0 else ""
    x = abs(x)
    if unit == "m":
        return f"{sign}OMR {x/1e6:,.2f}m"
    return f"{sign}OMR {x/1e3:,.0f}k"


def pct(x: float, signed=False) -> str:
    return f"{x*100:+.1f}%" if signed else f"{x*100:.1f}%"


def drivers(m: Model) -> pd.DataFrame:
    """YTD variance (favourable +, adverse -) by profit centre x MIS line."""
    ytd = range(1, m.rep_month + 1)
    p = m.pnl[m.pnl["Month"].isin(ytd) & (m.pnl["MIS Line"] != "Income tax")]
    g = p.groupby(["PC", "MIS Line", "Scenario"])["Amount"].sum().unstack("Scenario").fillna(0).reset_index()
    for col in ("Actual", "Budget", "PY"):
        if col not in g:
            g[col] = 0.0
    g["Dir"] = g["MIS Line"].map(LEAF_DIR)
    g["Variance"] = (g["Actual"] - g["Budget"]) * g["Dir"]
    g["Var %"] = g["Variance"] / g["Budget"].abs().where(g["Budget"] != 0)
    return g.sort_values("Variance").reset_index(drop=True)


def _pc_name(code):
    return C.PROFIT_CENTERS[code][0]


def build_commentary(m: Model) -> dict:
    x = m.metrics
    a, b, py = x["ytd"]["Actual"], x["ytd"]["Budget"], x["ytd"]["PY"]
    mon_a, mon_b = x["month"]["Actual"], x["month"]["Budget"]
    label = f"{C.MONTH_NAMES[m.rep_month-1]}-{str(m.fy)[2:]}"
    d = drivers(m)
    adv, fav = d[d["Variance"] < 0].head(5), d[d["Variance"] > 0].sort_values("Variance", ascending=False).head(5)

    pc_ebitda = {pc: (x["pc"][pc]["Actual"]["EBITDA"] - x["pc"][pc]["Budget"]["EBITDA"]) for pc in C.PC_ORDER}
    worst = min(pc_ebitda, key=pc_ebitda.get)
    best = max(pc_ebitda, key=pc_ebitda.get)
    rev_var = a["REV"] / b["REV"] - 1
    ebitda_var = a["EBITDA"] / b["EBITDA"] - 1
    k0, k1 = x["kpi_open"], x["kpi_close"]
    cf = x["cf"]

    headlines = [
        f"Revenue of {omr(a['REV'])} YTD {label} is {pct(rev_var, True)} vs budget and "
        f"{pct(a['REV']/py['REV']-1, True)} vs prior year.",
        f"EBITDA of {omr(a['EBITDA'])} ({pct(a['EBITDAP'])} margin) is {pct(ebitda_var, True)} vs budget "
        f"({pct(b['EBITDAP'])} budgeted); gross margin {pct(a['GPP'])} vs {pct(b['GPP'])} budget.",
        f"Profit after tax of {omr(a['PAT'])} is {pct(a['PAT']/b['PAT']-1, True)} vs budget and "
        f"{pct(a['PAT']/py['PAT']-1, True)} vs prior year.",
        f"{_pc_name(best)} is the strongest contributor vs budget ({omr(pc_ebitda[best], 'k')} EBITDA); "
        f"{_pc_name(worst)} is the main drag ({omr(pc_ebitda[worst], 'k')}).",
        f"Operating cash flow is {omr(cf['Net cash from operations'])}; closing cash {omr(cf['Closing cash'])}; "
        f"net debt {omr(k1['Net debt'])} ({k1['Net debt / EBITDA (annualised)']:.2f}x annualised EBITDA).",
        f"DSO moved from {k0['DSO']:.0f} to {k1['DSO']:.0f} days - receivables absorbed "
        f"{omr(-cf['Receivables'])} of cash.",
    ]

    actions = []
    for _, r in adv.head(4).iterrows():
        actions.append((f"{_pc_name(r['PC'])}: {r['MIS Line']} {omr(r['Variance'], 'k')} vs budget"
                        + (f" ({pct(r['Var %'], True)})" if pd.notna(r['Var %']) else ""),
                        ACTIONS.get(r["MIS Line"], "Investigate the driver and agree corrective action.").format(pc=_pc_name(r["PC"]))))
    if k1["DSO"] - k0["DSO"] > 3:
        actions.append((f"DSO up {k1['DSO']-k0['DSO']:.0f} days to {k1['DSO']:.0f}",
                        "Escalate overdue balances above 60 days; weekly collections review with profit-centre heads."))

    pc_rows = []
    for pc in C.PC_ORDER:
        t = x["pc"][pc]
        pc_rows.append(dict(PC=pc, Name=_pc_name(pc), Rev=t["Actual"]["REV"], RevBud=t["Budget"]["REV"],
                            RevPY=t["PY"]["REV"], GP=t["Actual"]["GP"], GPP=t["Actual"]["GPP"],
                            EBITDA=t["Actual"]["EBITDA"], EBITDABud=t["Budget"]["EBITDA"],
                            EBITDAP=t["Actual"]["EBITDAP"]))
    return {"label": label, "headlines": headlines, "actions": actions, "adverse": adv, "favourable": fav,
            "pc_rows": pc_rows, "worst": worst, "best": best, "drivers": d,
            "month_label": label,
            "month_rev_var": mon_a["REV"] / mon_b["REV"] - 1}


def ai_prompt(m: Model, com: dict) -> str:
    x = m.metrics
    lines = [
        f"# AI commentary prompt - {m.company} - MIS {com['label']} YTD",
        "",
        "Paste this file into an AI assistant (e.g. Claude) to draft an executive narrative. "
        "All numbers below are produced by the automation (verified, reconciled to the TB); the AI must not alter them.",
        "",
        "## Role", "You are a Chartered Accountant writing to the Board / CFO. Be precise and concise. "
        "Use only the figures given. Flag anything that needs management attention.",
        "",
        "## Task",
        "1) Executive summary (max 5 bullets).  2) Explain the 3 largest variances vs budget with likely causes "
        "(clearly marked as hypotheses to be validated).  3) Three recommended actions with owners.  "
        "4) One paragraph on cash flow and working capital.", "",
        "## Headline figures (OMR)",
    ]
    for k in ("REV", "GP", "EBITDA", "PBT", "PAT"):
        lines.append(f"- {k}: Actual {x['ytd']['Actual'][k]:,.0f} | Budget {x['ytd']['Budget'][k]:,.0f} | PY {x['ytd']['PY'][k]:,.0f}")
    lines += ["", "## Profit centres (YTD)"]
    for r in com["pc_rows"]:
        lines.append(f"- {r['PC']} {r['Name']}: Revenue {r['Rev']:,.0f} (Bud {r['RevBud']:,.0f}); EBITDA {r['EBITDA']:,.0f} (Bud {r['EBITDABud']:,.0f})")
    lines += ["", "## Largest adverse drivers (PC x line, vs budget)"]
    for _, r in com["adverse"].iterrows():
        lines.append(f"- {r['PC']} / {r['MIS Line']}: {r['Variance']:,.0f}")
    lines += ["", "## Largest favourable drivers"]
    for _, r in com["favourable"].iterrows():
        lines.append(f"- {r['PC']} / {r['MIS Line']}: +{r['Variance']:,.0f}")
    lines += ["", "## Working capital & liquidity (opening -> closing)"]
    for k, v in x["kpi_close"].items():
        lines.append(f"- {k}: {x['kpi_open'][k]:,.2f} -> {v:,.2f}")
    lines += ["", "## Rules", "- Do not invent numbers. - Mark hypotheses clearly. - Plain professional English."]
    return "\n".join(lines)
