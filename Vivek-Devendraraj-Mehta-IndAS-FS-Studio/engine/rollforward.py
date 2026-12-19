"""Creates next year's Input Pack from a completed year: comparatives, layouts, texts, mapping and schedules carry forward."""
import pandas as pd

from .utils import to_date


def _shift(d, years=1):
    x = to_date(d)
    return x.replace(year=x.year + years).isoformat() if x else ""


def roll_forward(prev, R, cfg):
    div = R.div
    p = {k: v.copy() for k, v in prev.items()}
    # Company: move dates, comparatives
    co = p["Company"].set_index("Field")["Value"].to_dict()
    old_fy = co.get("Financial Year End", "")
    co["Previous Year End"] = old_fy
    co["Financial Year End"] = _shift(old_fy)
    co["Date of Signing"] = ""
    co["Auditor UDIN"] = ""  # a UDIN belongs to one year's report
    co["First Financial Year"] = "No"  # the year after a first year has comparatives
    co["Period Start Date"] = ""  # a short first period does not repeat
    nxt = next((x for x in cfg.get("situations", {}).get("situations", []) if x.get("roll_forward")), None)
    if nxt:
        co["Starting Situation"] = nxt["label"]
    for k in ("Weighted Average Shares", "Diluted Weighted Average Shares"):
        co[f"{k} PY"] = co.get(f"{k} CY", "")
    p["Company"] = pd.DataFrame({"Field": list(co), "Value": list(co.values())})
    # TB: last year's final (after audit adjustments) becomes PY; CY awaits import
    # TB: last year's final figures (after audit adjustments) become the previous year; the current year awaits import.
    # Adjustments are folded into the previous-year period columns so opening + debits - credits = closing still holds.
    # Entries booked in the ERP after the year end (audit / management) are part of last year's closing - this year's ERP opening includes them.
    # Presentation-only entries (RJE) never reach the ERP: they come forward as previous-year entries so the comparatives still equal
    # last year's reported figures while the ERP opening = last year's ERP closing.
    t = R.tb
    types = cfg["schema"]["adjustment_types"]
    booked = [k for k, v in types.items() if v.get("year") == "CY" and v.get("booked_in_erp", True)]
    adj = sum((t[f"{k} adj"] for k in booked if f"{k} adj" in t.columns), pd.Series(0.0, index=t.index))
    tb = pd.DataFrame({"GL Code": t["GL Code"], "GL Name": t["GL Name"], "ERP Group": t["ERP Group"], "GL Type": t["GL Type"],
                       "Opening": 0.0, "Period Dr": 0.0, "Period Cr": 0.0, "CY Closing": 0.0,
                       "PY Opening": t["Opening"], "PY Period Dr": t["Period Dr"] + adj.clip(lower=0), "PY Period Cr": t["Period Cr"] + (-adj).clip(lower=0),
                       "PY Closing": t["CY Closing"] + adj})
    if not R.tb_detail:  # closing balances only were given this year
        tb[["PY Opening", "PY Period Dr", "PY Period Cr"]] = 0.0
    p["TB"] = tb.reset_index(drop=True)
    old_adj = prev["Adjustments"]
    carry = []
    for k, v in types.items():
        nxt_t = v.get("next_year_as")
        if v.get("year") == "CY" and not v.get("booked_in_erp", True) and nxt_t:
            a = old_adj[old_adj["Type"] == k].copy()
            if len(a):
                a["Adj No"] = nxt_t + "-" + a["Adj No"].astype(str)
                a["Type"] = nxt_t
                a["Reason"] = ("Last year's " + k + " carried forward: " + a["Reason"].astype(str)).str.rstrip(": ")
                carry.append(a)
    p["Adjustments"] = pd.concat(carry, ignore_index=True) if carry else old_adj.iloc[0:0]
    p["PY_Decisions"] = p["PY_Decisions"].iloc[0:0] if "PY_Decisions" in p else p.get("PY_Decisions")
    p["Ratio_Explanations"] = p["Ratio_Explanations"].iloc[0:0]
    if "Variance_Comments" in p:
        p["Variance_Comments"] = p["Variance_Comments"].iloc[0:0]  # comments explain last year's movements only
    # Cash flow: last year's statement becomes the PY column
    rows = [{"Code": r["code"], "Particulars": r["label"], "CY": 0.0, "PY": round((r["CY"] or 0.0) * div, 2)}
            for r in R.cashflow if r["kind"] == "row" and r["code"] not in ("CF_OPEN",)]
    open_cash = next(r for r in R.cashflow if r["code"] == "CF_OPEN")["CY"] or 0.0
    rows.append({"Code": cfg["cashflow"]["opening_cash_code"], "Particulars": "Cash and cash equivalents at the beginning of previous year",
                 "CY": 0.0, "PY": round(open_cash * div, 2)})
    p["CF_Inputs"] = pd.DataFrame(rows)
    em = p["Equity_Movements"]
    if len(em):
        em = em.assign(PY=em["CY"], CY=0.0)
        p["Equity_Movements"] = em[em["PY"] != 0]
    pm = p["PPE_Movement"]
    if len(pm):
        cy = pm[pm["Year"].str.upper() == "CY"].copy()
        nxt = cy.copy()
        nxt["Year"] = "CY"
        nxt["Gross Opening"] = cy["Gross Opening"] + cy["Additions"] - cy["Disposals"]
        nxt["Dep Opening"] = cy["Dep Opening"] + cy["Dep For Year"] - cy["Dep On Disposals"]
        for c in ("Additions", "Disposals", "Dep For Year", "Dep On Disposals"):
            nxt[c] = 0.0
        cy["Year"] = "PY"
        p["PPE_Movement"] = pd.concat([cy, nxt], ignore_index=True)
    for sheet in ("Ageing_Receivables", "Ageing_Payables"):
        a = p[sheet]
        if len(a):
            cy = a[a["Year"].str.upper() == "CY"].copy()
            blank = cy.copy()
            for c in a.columns[2:]:
                blank[c] = 0.0
            cy["Year"] = "PY"
            p[sheet] = pd.concat([cy, blank], ignore_index=True)
    sh = p["Shareholding"]
    if len(sh):
        sh["Shares PY"] = sh["Shares CY"]
    # note forms: current-year column moves to previous year, current year cleared
    import json
    d = p["Disclosures"].copy()
    for i, row in d.iterrows():
        try:
            t = json.loads(row["Table"]) if str(row["Table"]).strip() else None
        except ValueError:
            t = None
        if t and "Current year" in t["columns"] and "Previous year" in t["columns"]:
            ci, pi = t["columns"].index("Current year"), t["columns"].index("Previous year")
            for r in t["rows"]:
                if len(r) > max(ci, pi):
                    r[pi], r[ci] = r[ci], ""
            d.at[i, "Table"] = json.dumps(t)
    p["Disclosures"] = d
    p["Note_Settings"] = p["Note_Settings"].assign(Status="", **{"Reviewer Comment": ""}) if len(p["Note_Settings"]) else p["Note_Settings"]
    p["Audit_Trail"] = p["Audit_Trail"].iloc[0:0]
    return p, co["Financial Year End"]
