"""Ratios, red flags, scores. Deterministic and explainable: no AI involved here."""
from . import config

SEVERITY_POINTS = {"high": 12, "medium": 6, "low": 3}


def div(a, b):
    return None if a is None or not b else a / b


def growth(now, before):
    if now is None or before is None or before <= 0:
        return None
    return now / before - 1


def _sum(v, *keys):
    got = [v[k] for k in keys if v.get(k) is not None]
    return sum(got) if got else None


def year_metrics(v: dict, prev: dict | None) -> dict:
    g = v.get
    rev, pat, pbt = g("RevenueFromOperations"), g("ProfitLossForPeriod"), g("ProfitBeforeTax")
    exc = g("ExceptionalItemsBeforeTax") or 0
    fin, dep, oi = g("FinanceCosts"), g("DepreciationDepletionAndAmortisationExpense"), g("OtherIncome")
    cfo = g("CashFlowsFromUsedInOperatingActivities")
    equity, assets = g("Equity"), g("Assets")
    has_bs = assets is not None and equity is not None and g("CurrentLiabilities") is not None
    debt = _sum(v, "BorrowingsNoncurrent", "BorrowingsCurrent") if has_bs else None
    cash = _sum(v, "CashAndCashEquivalents", "BankBalanceOtherThanCashAndCashEquivalents",
                "CurrentInvestments") if has_bs else None
    capex = _sum(v, "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
                 "PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities")
    ebit = None if pbt is None or fin is None else pbt - exc + fin
    ebitda = None if ebit is None or dep is None or oi is None else ebit + dep - oi
    cogs = _sum(v, "CostOfMaterialsConsumed", "PurchasesOfStockInTrade",
                "ChangesInInventoriesOfFinishedGoodsWorkInProgressAndStockInTrade")
    goods = cogs is not None and rev and cogs > 0.1 * rev  # inventory ratios suit goods firms
    owners = g("ProfitOrLossAttributableToOwnersOfParent")
    if owners is None or owners == 0:
        owners = pat
    owners_equity = None if equity is None else equity - (g("NonControllingInterest") or 0)
    p = prev or {}
    return {
        "Revenue": rev, "Revenue growth": growth(rev, p.get("RevenueFromOperations")),
        "EBITDA": ebitda, "EBITDA margin": div(ebitda, rev),
        "Net profit": pat, "Net profit growth": growth(pat, p.get("ProfitLossForPeriod")),
        "Net margin": div(pat, rev), "EPS (Rs)": g(config.EPS_FIELD),
        "ROE": div(owners, owners_equity) if has_bs else None,
        "ROCE": div(ebit, None if debt is None else equity + debt),
        "ROA": div(pat, assets) if has_bs else None,
        "Debt": debt, "Net debt": None if debt is None or cash is None else debt - cash,
        "Debt / equity": div(debt, equity),
        "Interest coverage": div(ebit, fin),
        "Current ratio": div(g("CurrentAssets"), g("CurrentLiabilities")) if has_bs else None,
        "Receivable days": div(_sum(v, "TradeReceivablesCurrent") if has_bs else None, rev and rev / 365),
        "Inventory days": div(g("Inventories"), cogs / 365) if has_bs and goods else None,
        "Asset turnover": div(rev, assets) if has_bs else None,
        "Operating cash flow": cfo, "Cash flow / profit": div(cfo, pat) if pat and pat > 0 else None,
        "Capex": capex, "Free cash flow": None if cfo is None or capex is None else cfo - capex,
        "Accruals / assets": None if pat is None or cfo is None or not has_bs else (pat - cfo) / assets,
        "Other income / PBT": div(oi, pbt) if pbt and pbt > 0 else None,
        "Effective tax rate": div(g("TaxExpense"), pbt) if pbt and pbt > 0 else None,
        "Dividends paid": g("DividendsPaidClassifiedAsFinancingActivities"),
    }


def red_flags(data: dict, metrics: dict, years: list[int]) -> tuple[list, list]:
    last, prior = years[-1], (years[-2] if len(years) > 1 else None)
    v, m = data[last], metrics[last]
    pv, pm = (data[prior], metrics[prior]) if prior else ({}, {})
    flags, strengths = [], []

    def flag(sev, title, detail):
        flags.append({"severity": sev, "title": title, "detail": detail, "source": "financials"})

    cp = m["Cash flow / profit"]
    if cp is not None and cp < 0.8:
        flag("high" if cp < 0.5 else "medium", "Profit is not turning into cash",
             f"Operating cash flow was {cp:.2f}x net profit in FY{last}.")
    elif cp is not None and cp >= 1:
        strengths.append(f"Operating cash flow covers net profit ({cp:.2f}x) in FY{last}.")
    for key, label in (("TradeReceivablesCurrent", "Receivables"), ("Inventories", "Inventory")):
        a, b = growth(v.get(key), pv.get(key)), m["Revenue growth"]
        big = m["Revenue"] and (v.get(key) or 0) > 0.05 * m["Revenue"]
        if a is not None and b is not None and big and a - b > 0.10:
            flag("high" if a - b > 0.25 else "medium", f"{label} growing faster than sales",
                 f"{label} rose {a:.1%} against revenue growth of {b:.1%}.")
    if (x := m["Other income / PBT"]) is not None and x > 0.2:
        flag("medium", "Heavy reliance on other income", f"Other income was {x:.0%} of pre-tax profit.")
    exc, pbt = v.get("ExceptionalItemsBeforeTax"), v.get("ProfitBeforeTax")
    if exc and pbt and abs(exc) > 0.05 * abs(pbt):
        flag("medium" if abs(exc) > 0.15 * abs(pbt) else "low", "Material exceptional items",
             f"Exceptional items of Rs {exc:,.0f} crore against pre-tax profit of Rs {pbt:,.0f} crore.")
    if pbt is not None and pbt < 0:
        flag("high", "Loss before tax", f"Pre-tax loss of Rs {-pbt:,.0f} crore in FY{last}.")
    if (x := m["Interest coverage"]) is not None and x < 3:
        flag("high" if x < 1.5 else "medium", "Weak interest cover", f"EBIT covers finance costs {x:.1f}x.")
    elif x is not None and x > 10:
        strengths.append(f"Interest is comfortably covered ({x:.0f}x).")
    if (x := m["Debt / equity"]) is not None:
        if x > 1:
            flag("high" if x > 2 else "medium", "High leverage", f"Borrowings are {x:.2f}x equity.")
        elif x < 0.2:
            strengths.append(f"Very low borrowings ({x:.2f}x equity).")
    if (x := growth(m["Debt"], pm.get("Debt"))) is not None and x > 0.3 and (m["Debt / equity"] or 0) > 0.2:
        flag("medium", "Borrowings jumped", f"Borrowings rose {x:.0%} in one year.")
    if (x := m["Current ratio"]) is not None and x < 1:
        flag("medium", "Current liabilities exceed current assets", f"Current ratio is {x:.2f}.")
    if (x := m["Revenue growth"]) is not None:
        if x < 0:
            flag("medium", "Revenue declined", f"Revenue fell {-x:.1%} in FY{last}.")
        elif x > 0.1:
            strengths.append(f"Revenue grew {x:.1%} in FY{last}.")
    a, b = m["EBITDA margin"], pm.get("EBITDA margin")
    if a is not None and b is not None and b - a > 0.02:
        flag("medium" if b - a < 0.05 else "high", "Operating margin contracted",
             f"EBITDA margin moved from {b:.1%} to {a:.1%}.")
    if (x := m["Free cash flow"]) is not None and x < 0:
        flag("medium", "Negative free cash flow", f"Operating cash flow less capex was Rs {x:,.0f} crore.")
    d, f = m["Dividends paid"], m["Free cash flow"]
    if d and f is not None and d > max(f, 0) * 1.1:
        flag("low", "Dividends exceed free cash flow", f"Dividends Rs {d:,.0f} cr, free cash flow Rs {f:,.0f} cr.")
    if (x := m["Effective tax rate"]) is not None and (x < 0.15 or x > 0.36):
        flag("low", "Unusual effective tax rate", f"Tax was {x:.1%} of pre-tax profit.")
    a, b = v.get("Goodwill"), pv.get("Goodwill")
    if a is not None and b is not None and a > 1.5 * b and a - b > 0.01 * (v.get("Assets") or 1e18):
        flag("low", "Goodwill up sharply (acquisitions)", f"Goodwill moved from Rs {b:,.0f} to {a:,.0f} crore.")
    w, p = v.get("CapitalWorkInProgress"), v.get("PropertyPlantAndEquipment")
    if w and p and w / (w + p) > 0.25:
        flag("low", "Large capital work in progress", f"{w / (w + p):.0%} of fixed assets are not yet in use.")
    a, e, li = v.get("Assets"), v.get("Equity"), v.get("Liabilities")
    if a and e is not None and li is not None and abs(a - e - li) > max(2.0, 0.002 * a):
        flag("low", "Balance sheet does not add up in the filing",
             f"Assets Rs {a:,.0f} cr vs equity plus liabilities Rs {e + li:,.0f} cr. Check the source.")
    return flags, strengths


def piotroski(data, metrics, years) -> dict | None:
    if len(years) < 2:
        return None
    a, b = years[-1], years[-2]
    m, p, v, pv = metrics[a], metrics[b], data[a], data[b]

    def turnover(x, mm):
        return div(mm["Revenue"], x.get("Assets"))

    def gross(x):
        r = x.get("RevenueFromOperations")
        c = _sum(x, "CostOfMaterialsConsumed", "PurchasesOfStockInTrade",
                 "ChangesInInventoriesOfFinishedGoodsWorkInProgressAndStockInTrade")
        return None if not r or c is None else (r - c) / r

    def cmp(x, y, op):
        return None if x is None or y is None else bool(op(x, y))

    up = lambda x, y: x > y
    tests = {
        "Positive return on assets": cmp(m["ROA"], 0, up),
        "Positive operating cash flow": cmp(m["Operating cash flow"], 0, up),
        "Return on assets improved": cmp(m["ROA"], p["ROA"], up),
        "Cash flow exceeds profit": cmp(m["Operating cash flow"], m["Net profit"], up),
        "Long-term debt ratio not higher": cmp(
            div(v.get("BorrowingsNoncurrent"), v.get("Assets")),
            div(pv.get("BorrowingsNoncurrent"), pv.get("Assets")), lambda x, y: x <= y),
        "Current ratio improved": cmp(m["Current ratio"], p["Current ratio"], up),
        "No new share capital": cmp(v.get("EquityShareCapital"), pv.get("EquityShareCapital"),
                                    lambda x, y: x <= y * 1.001),
        "Gross margin improved": cmp(gross(v), gross(pv), up),
        "Asset turnover improved": cmp(turnover(v, m), turnover(pv, p), up),
    }
    known = [t for t in tests.values() if t is not None]
    return {"score": sum(known), "out_of": len(known), "tests": tests}


def altman_z(v: dict) -> dict | None:
    """Z''-score (non-manufacturer / emerging market form). Other equity stands in for retained earnings."""
    need = ("Assets", "CurrentAssets", "CurrentLiabilities", "OtherEquity", "Equity",
            "Liabilities", "ProfitBeforeTax", "FinanceCosts")
    if any(v.get(k) is None for k in need) or not v["Assets"] or not v["Liabilities"]:
        return None
    a = v["Assets"]
    ebit = v["ProfitBeforeTax"] - (v.get("ExceptionalItemsBeforeTax") or 0) + v["FinanceCosts"]
    z = (6.56 * (v["CurrentAssets"] - v["CurrentLiabilities"]) / a + 3.26 * v["OtherEquity"] / a
         + 6.72 * ebit / a + 1.05 * v["Equity"] / v["Liabilities"])
    zone = "safe" if z > 2.6 else "grey" if z >= 1.1 else "distress"
    return {"score": round(z, 2), "zone": zone}


def analyse(company: dict) -> dict:
    """company = {symbol, name, cin, consolidated, bank_format, years: {'2026': {...}}}"""
    data = {int(y): v for y, v in company.get("years", {}).items()}
    years = sorted(data)
    result = {"company": {k: v for k, v in company.items() if k != "years"}, "years": years,
              "data": data, "metrics": {}, "flags": [], "strengths": [], "piotroski": None,
              "altman": None, "notes": [], "text": None, "score": None, "grade": None}
    if not years:
        result["notes"].append("No structured financial figures were available.")
        return result
    if company.get("bank_format"):
        result["notes"].append("Bank / NBFC filing format: industrial-company ratios and scores do "
                               "not apply, so they are not calculated.")
        return result
    for y in years:
        prev = data.get(y - 1)
        result["metrics"][y] = year_metrics(data[y], prev)
    if len(years) > 1 and years[-2] != years[-1] - 1:
        result["notes"].append("There is a gap in the years; year-on-year checks are limited.")
    comparable = years if len(years) < 2 or years[-2] == years[-1] - 1 else years[-1:]
    result["flags"], result["strengths"] = red_flags(data, result["metrics"], comparable)
    result["piotroski"] = piotroski(data, result["metrics"], comparable)
    result["altman"] = altman_z(data[years[-1]])
    result["notes"] += [
        "Returns and day counts use year-end balances, not averages.",
        "Borrowings exclude lease liabilities. Per-share figures are as filed (not adjusted for "
        "later splits or bonus issues)."]
    rescore(result)
    return result


CRITICAL = {"Qualified audit opinion", "Adverse audit opinion", "Auditor disclaimed an opinion",
            "Going-concern uncertainty", "Fraud reported by auditor under section 143(12)",
            "Default in repaying lenders"}


def rescore(result: dict) -> None:
    """Autopsy score: 100 minus points per red flag. A screening heuristic, not a rating.

    A critical audit finding caps the score at 40. Without financial figures there is no score.
    """
    order = {"high": 0, "medium": 1, "low": 2}
    result["flags"].sort(key=lambda f: order[f["severity"]])
    if not result["metrics"]:
        return
    score = max(0, 100 - sum(SEVERITY_POINTS[f["severity"]] for f in result["flags"]))
    if any(f["title"] in CRITICAL for f in result["flags"]):
        score = min(score, 40)
    result["score"] = score
    result["grade"] = "A" if score >= 85 else "B" if score >= 70 else "C" if score >= 55 else \
        "D" if score >= 40 else "E"
