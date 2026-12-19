"""Budget calculations. No screen code here, so every rule can be tested on its own.

Three audited years + one estimate year -> linked budget, shown under IFRS (IFRS 18) and US GAAP.
All costs are held as positive numbers.
"""
import copy

PREPARED = "Prepared as on 12-12-2026 IFRS & US GAAP"      # fixed line, shown on every page and export

PL = [("rev", "Revenue"), ("cogs", "Cost of goods sold"), ("oi", "Other operating income"), ("emp", "Employee costs"),
      ("rent", "Rent and occupancy"), ("sm", "Selling and marketing"), ("admin", "Administrative expenses"),
      ("dep", "Depreciation"), ("gain", "Gain on disposal of equipment"), ("restr", "Restructuring costs"),
      ("fin", "Interest on borrowings"), ("tax", "Income tax expense")]
BS = [("nfa", "Property, plant and equipment"), ("inv", "Inventories"), ("ar", "Trade receivables"),
      ("oca", "Other current assets"), ("cash", "Cash and cash equivalents"), ("cap", "Share capital"),
      ("re", "Retained earnings"), ("debtl", "Borrowings (non-current)"), ("debtc", "Borrowings (current)"),
      ("ap", "Trade payables"), ("ocl", "Accrued and other current liabilities")]
KEYS = [k for k, _ in PL + BS]
LABEL = dict(PL + BS)
ONEOFF = ("gain", "restr")
COSTS = ("cogs", "emp", "rent", "sm", "admin")

# ---------------------------------------------------------------- fictional sample company (USD '000)
OPENING = dict(nfa=4000, inv=2050, ar=2450, oca=400, cash=3064, cap=3000, re=3544, debtl=2700, debtc=600, ap=1530, ocl=590)
SAMPLE = dict(
    rev=[18400, 20650, 23900], cogs=[11408, 13010, 15296], oi=[120, 135, 150], emp=[2760, 3050, 3420], rent=[840, 870, 905],
    sm=[552, 640, 765], admin=[980, 1035, 1110], dep=[410, 440, 485], gain=[0, 0, 160], restr=[0, 0, 280],
    fin=[210, 225, 264], tax=[204, 227, 253], nfa=[4300, 4560, 4975], inv=[2340, 2850, 3600], ar=[2770, 3340, 4320],
    oca=[450, 500, 560], cash=[3200, 3098, 2760], cap=[3000, 3000, 3000], re=[4200, 4988, 5820], debtl=[2800, 2960, 3440],
    debtc=[700, 740, 860], ap=[1720, 1960, 2305], ocl=[640, 700, 790])
SAMPLE_EST = dict(rev=27000, cogs=17415, oi=155, emp=3810, rent=940, sm=850, admin=1190, dep=530, gain=0, restr=0, fin=290, tax=320,
                  nfa=5445, inv=4150, ar=5030, oca=630, cash=2675, cap=3000, re=6930, debtl=3600, debtc=900, ap=2620, ocl=880)
SAMPLE_PROCEEDS = {2025: 200}                                # cash received for the equipment sold in FY2025
SAMPLE_COMPANY, SAMPLE_CCY = "AiVi Trading Co. (fictional sample)", "USD '000"

# ---------------------------------------------------------------- assumptions: (key, label, unit) or (heading,)
DRIVERS = [
    ("Income",), ("g", "Revenue growth", "pct"), ("oi", "Other operating income growth", "pct"),
    ("Operating costs",), ("cogs", "Cost of goods sold", "pct"), ("emp", "Employee costs", "pct"), ("rent", "Rent and occupancy", "pct"),
    ("sm", "Selling and marketing", "pct"), ("admin", "Administrative expenses", "pct"),
    ("Investment, funding and tax",), ("capex", "Capital spending, % of revenue", "pct"), ("dep", "Depreciation, % of opening assets", "pct"),
    ("debt", "Net new borrowing", "amt"), ("fin", "Interest rate on average borrowings", "pct"), ("tax", "Effective tax rate", "pct"),
    ("pay", "Dividends, % of profit after tax", "pct"),
    ("Working capital",), ("dso", "Days customers take to pay", "day"), ("dio", "Days of stock held", "day"),
    ("dpo", "Days taken to pay suppliers", "day"), ("oca", "Other current assets, % of revenue", "pct"),
    ("ocl", "Other current liabilities, % of revenue", "pct")]
DKEYS = [d[0] for d in DRIVERS if len(d) > 1]
UNIT = {d[0]: d[2] for d in DRIVERS if len(d) > 1}
CAP, TOL = 0.05, 0.10                       # growth cap and reliability tolerance, set from back-tests on listed companies
BASES = [("avg", "Average"), ("weighted", "Weighted to recent"), ("cap", "Weighted, capped at ±5%"),("latest", "Latest audited year"), ("est", "Estimate year"), ("manual", "Set manually")]
SCEN = [("cons", "Conservative"), ("base", "Base"), ("str", "Stretch")]
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
ZERO = dict(g=0.0, cogs=0.0, opex=0.0, dso=0.0)


def new_state(sample=False):
    a = {k: dict(basis="avg", man=0.0, note="") for k in DKEYS}
    a["fin"]["basis"], a["g"]["basis"] = "latest", "cap"
    for k in ("oi", "debt"):
        a[k]["basis"] = "manual"
    for k in COSTS:
        a[k]["mode"] = "pct" if k in ("cogs", "sm") else "growth"
    s = dict(company="My company", currency=SAMPLE_CCY, last=2025, end_month=12, loaded=False, aud={k: [0.0] * 3 for k in KEYS}, est=None,
             drv=a, active="base", season=[1.0] * 12,
             scen=dict(cons=dict(g=-.06, cogs=.01, opex=.02, dso=7.0), base=dict(ZERO), str=dict(g=.04, cogs=-.01, opex=0.0, dso=-5.0)))
    if sample:
        s.update(company=SAMPLE_COMPANY, loaded=True, aud=copy.deepcopy(SAMPLE), est=dict(SAMPLE_EST))
    return s


def budget_year(s):
    return s["last"] + (2 if s["est"] else 1)


def div(a, b):
    return a / b if b else None


def at(s, i):
    return dict(s["est"]) if i == 3 else {k: s["aud"][k][i] for k in KEYS}


def derive(y, p=None):
    """Add subtotals; with the year before (p), add the movements used in cash flow and equity."""
    y["gp"] = y["rev"] - y["cogs"]
    y["op"] = y["gp"] + y["oi"] - y["emp"] - y["rent"] - y["sm"] - y["admin"] - y["dep"] + y["gain"] - y["restr"]
    y["ebitda"] = y["op"] + y["dep"]
    y["pbt"] = y["op"] - y["fin"]
    y["pat"] = y["pbt"] - y["tax"]
    y["ta"] = y["nfa"] + y["inv"] + y["ar"] + y["oca"] + y["cash"]
    y["tl"] = y["cap"] + y["re"] + y["debtl"] + y["debtc"] + y["ap"] + y["ocl"]
    y["chk"] = y["ta"] - y["tl"]
    if p:
        y["capn"] = y["nfa"] - p["nfa"] + y["dep"] - y["gain"]          # capital spending net of disposal proceeds
        y["divd"] = p["re"] + y["pat"] - y["re"]
        for d, k in (("dinv", "inv"), ("dar", "ar"), ("doca", "oca"), ("dap", "ap"), ("docl", "ocl"), ("dcap", "cap")):
            y[d] = y[k] - p[k]
        y["ddebt"] = y["debtl"] + y["debtc"] - p["debtl"] - p["debtc"]
        y["ocash"], y["ocap"], y["ore"] = p["cash"], p["cap"], p["re"]
        y["wc"] = -y["dinv"] - y["dar"] - y["doca"] + y["dap"] + y["docl"]
        y["cfo_us"] = y["pat"] + y["dep"] - y["gain"] + y["wc"]
        y["cfo_if"] = y["cfo_us"] + y["fin"]                            # IFRS: interest paid sits in financing
        y["net"] = y["cfo_us"] - y["capn"] + y["ddebt"] + y["dcap"] - y["divd"]
    return y


def hist(s, k, i):
    """Value of an assumption in year i (3 = estimate). None when it cannot be worked out."""
    y = at(s, i)
    p = at(s, i - 1) if i else None
    growth = lambda key: None if not p or not p[key] else y[key] / p[key] - 1
    if k in COSTS:
        return div(y[k], y["rev"]) if s["drv"][k]["mode"] == "pct" else growth(k)
    if k == "g":
        return growth("rev")
    if k == "oi":
        return growth("oi")
    if k in ("dso", "dio", "dpo"):
        a, b = {"dso": ("ar", "rev"), "dio": ("inv", "cogs"), "dpo": ("ap", "cogs")}[k]
        return div(y[a] * 365, y[b])
    if k in ("oca", "ocl"):
        return div(y[k], y["rev"])
    t = derive(dict(y))
    if k == "tax":
        return y["tax"] / t["pbt"] if t["pbt"] > 0 else None
    if not p:
        return None
    if k == "capex":
        return div(y["nfa"] - p["nfa"] + y["dep"], y["rev"])
    if k == "dep":
        return div(y["dep"], p["nfa"])
    d1, d0 = y["debtl"] + y["debtc"], p["debtl"] + p["debtc"]
    if k == "debt":
        return d1 - d0
    if k == "fin":
        return div(y["fin"], (d1 + d0) / 2)
    if k == "pay":
        return (p["re"] + t["pat"] - y["re"]) / t["pat"] if t["pat"] > 0 else None


def driver(s, k, n=3):
    """n = audited years the calculation may see: 3 normally, 2 in the reliability test."""
    a = s["drv"][k]
    if a["basis"] == "manual" and n == 3:
        return float(a["man"])
    if a["basis"] == "est" and n == 3 and s["est"]:
        v = hist(s, k, 3)
        if v is not None:
            return v
    h = [(v, i + 1) for i in range(n) if (v := hist(s, k, i)) is not None]
    # ratios include the estimate year, the most recent evidence; cost growth rates use audited years only (back-tested)
    if n == 3 and s["est"] and a["basis"] != "latest" and not (k in COSTS and a.get("mode") == "growth") and (v := hist(s, k, 3)) is not None:
        h.append((v, 4))
    if not h:
        return 0.0
    if a["basis"] in ("latest", "est"):
        return h[-1][0]
    w = sum(v * x for v, x in h) / sum(x for _, x in h)
    if a["basis"] == "weighted":
        return w
    if a["basis"] == "cap":
        return max(-CAP, min(CAP, w))
    return sum(v for v, _ in h) / len(h)


def drivers(s, n=3):
    return {k: driver(s, k, n) for k in DKEYS}


def step(s, p, d, x):
    """One budget year from opening year p, assumptions d and scenario changes x."""
    y = {"rev": p["rev"] * (1 + d["g"] + x["g"]), "gain": 0.0, "restr": 0.0}      # one-off items are not repeated
    line = lambda k: y["rev"] * d[k] if s["drv"][k]["mode"] == "pct" else p[k] * (1 + d[k])
    y["cogs"] = line("cogs") + y["rev"] * x["cogs"]
    for k in COSTS[1:]:
        y[k] = line(k) * (1 + x["opex"])
    y["oi"] = p["oi"] * (1 + d["oi"])
    y["dep"] = p["nfa"] * d["dep"]
    y["nfa"] = p["nfa"] + y["rev"] * d["capex"] - y["dep"]
    d0 = p["debtl"] + p["debtc"]
    d1 = max(0.0, d0 + d["debt"])
    y["debtc"] = d1 * (p["debtc"] / d0 if d0 else 0)
    y["debtl"] = d1 - y["debtc"]
    y["fin"] = (d0 + d1) / 2 * d["fin"]
    y["tax"] = y["cash"] = y["re"] = 0.0
    y["cap"] = p["cap"]
    y["ar"] = y["rev"] * (d["dso"] + x["dso"]) / 365
    y["inv"], y["ap"] = y["cogs"] * d["dio"] / 365, y["cogs"] * d["dpo"] / 365
    y["oca"], y["ocl"] = y["rev"] * d["oca"], y["rev"] * d["ocl"]
    pbt = y["rev"] - y["cogs"] + y["oi"] - sum(y[k] for k in COSTS[1:]) - y["dep"] - y["fin"]
    y["tax"] = max(0.0, pbt) * d["tax"]
    pat = pbt - y["tax"]
    y["re"] = p["re"] + pat - max(0.0, pat) * d["pay"]
    # cash comes from the cash flow statement, so the balance sheet check is a genuine test
    y["cash"] = p["cash"] + derive(dict(y), p)["net"]
    return derive(y, p)


def run(s, x=None):
    x = x or s["scen"][s["active"]]
    n = 4 if s["est"] else 3
    ys = []
    for i in range(n):
        ys.append(derive(at(s, i), ys[-1] if ys else None))
    d = drivers(s)
    ys.append(step(s, ys[-1], d, x))
    first = s["last"] - 2
    return dict(d=d, x=x, years=ys, bud=ys[-1], last=ys[2], prev=ys[-2], est=ys[3] if n == 4 else None,
                labels=[f"FY{first + i}" for i in range(n + 1)], tags=["Audited"] * 3 + ["Estimate"] * (n - 3) + ["Budget"])


# ---------------------------------------------------------------- statements: (kind, label, {model key: sign})
# kind: h heading, r line, t total. Screen, PDF and Excel all use these same definitions.
_OP = dict(rev=1, cogs=-1, oi=1, emp=-1, rent=-1, sm=-1, admin=-1, dep=-1, gain=1, restr=-1)
_PBT = {**_OP, "fin": -1}
_PAT = {**_PBT, "tax": -1}
_NCA, _CA = dict(nfa=1), dict(inv=1, ar=1, oca=1, cash=1)
_EQ, _CL = dict(cap=1, re=1), dict(debtc=1, ap=1, ocl=1)
_WC = dict(dinv=-1, dar=-1, doca=-1, dap=1, docl=1)
_CGO = {**_OP, "dep": 0, "gain": 0, **_WC}
_CFO_IF = {**_CGO, "tax": -1}
_CFO_US = {**_CFO_IF, "fin": -1}
_FIN_US = dict(dcap=1, ddebt=1, divd=-1)
_NET = {**_CFO_US, "capn": -1, **_FIN_US}
STATEMENTS = {
    "IFRS": [
        ("Statement of profit or loss", "pl", [
            ("h", "Operating category", {}), ("r", "Revenue", {"rev": 1}), ("r", "Cost of goods sold", {"cogs": -1}), ("t", "Gross profit", {"rev": 1, "cogs": -1}),
            ("r", "Other operating income", {"oi": 1}), ("r", "Employee costs", {"emp": -1}), ("r", "Rent and occupancy", {"rent": -1}),
            ("r", "Selling and marketing", {"sm": -1}), ("r", "Administrative expenses", {"admin": -1}), ("r", "Depreciation", {"dep": -1}),
            ("r", "Gain on disposal of equipment", {"gain": 1}), ("r", "Restructuring costs", {"restr": -1}), ("t", "Operating profit", _OP),
            ("h", "Investing category", {}), ("r", "Income from investments", {}), ("t", "Profit before financing and income taxes", _OP),
            ("h", "Financing category", {}), ("r", "Interest on borrowings", {"fin": -1}), ("t", "Profit before income taxes", _PBT),
            ("r", "Income tax expense", {"tax": -1}), ("t", "Profit for the year", _PAT)]),
        ("Statement of financial position", "bs", [
            ("h", "Non-current assets", {}), ("r", "Property, plant and equipment", _NCA),
            ("h", "Current assets", {}), ("r", "Inventories", {"inv": 1}), ("r", "Trade receivables", {"ar": 1}), ("r", "Other current assets", {"oca": 1}),
            ("r", "Cash and cash equivalents", {"cash": 1}), ("t", "Total current assets", _CA), ("t", "Total assets", {**_NCA, **_CA}),
            ("h", "Equity", {}), ("r", "Share capital", {"cap": 1}), ("r", "Retained earnings", {"re": 1}), ("t", "Total equity", _EQ),
            ("h", "Non-current liabilities", {}), ("r", "Borrowings", {"debtl": 1}),
            ("h", "Current liabilities", {}), ("r", "Borrowings", {"debtc": 1}), ("r", "Trade payables", {"ap": 1}),
            ("r", "Accrued and other liabilities", {"ocl": 1}), ("t", "Total current liabilities", _CL),
            ("t", "Total liabilities", {"debtl": 1, **_CL}), ("t", "Total equity and liabilities", {**_EQ, "debtl": 1, **_CL})]),
        ("Statement of cash flows", "cf", [
            ("h", "Operating activities", {}), ("r", "Operating profit", _OP), ("r", "Add back: depreciation", {"dep": 1}), ("r", "Less: gain on disposal", {"gain": -1}),
            ("r", "Change in inventories", {"dinv": -1}), ("r", "Change in trade receivables", {"dar": -1}), ("r", "Change in other current assets", {"doca": -1}),
            ("r", "Change in trade payables", {"dap": 1}), ("r", "Change in other liabilities", {"docl": 1}), ("t", "Cash generated from operations", _CGO),
            ("r", "Income taxes paid", {"tax": -1}), ("t", "Net cash from operating activities", _CFO_IF),
            ("h", "Investing activities", {}), ("r", "Capital spending, net of disposal proceeds", {"capn": -1}), ("t", "Net cash used in investing activities", {"capn": -1}),
            ("h", "Financing activities", {}), ("r", "Share capital issued", {"dcap": 1}), ("r", "Net borrowings raised or repaid", {"ddebt": 1}), ("r", "Interest paid", {"fin": -1}),
            ("r", "Dividends paid", {"divd": -1}), ("t", "Net cash from financing activities", {**_FIN_US, "fin": -1}),
            ("t", "Net change in cash", _NET), ("r", "Cash at start of year", {"ocash": 1}), ("t", "Cash at end of year", {**_NET, "ocash": 1})]),
        ("Statement of changes in equity", "eq", [
            ("h", "Share capital", {}), ("r", "At start of year", {"ocap": 1}), ("r", "Shares issued", {"dcap": 1}), ("t", "At end of year", {"ocap": 1, "dcap": 1}),
            ("h", "Retained earnings", {}), ("r", "At start of year", {"ore": 1}), ("r", "Profit for the year", _PAT), ("r", "Dividends", {"divd": -1}),
            ("t", "At end of year", {"ore": 1, **_PAT, "divd": -1}), ("t", "Total equity", _EQ)])],
    "US GAAP": [
        ("Income statement", "pl", [
            ("r", "Net sales", {"rev": 1}), ("r", "Cost of goods sold", {"cogs": -1}), ("t", "Gross profit", {"rev": 1, "cogs": -1}),
            ("h", "Operating expenses and income", {}), ("r", "Employee costs", {"emp": -1}), ("r", "Rent and occupancy", {"rent": -1}), ("r", "Selling and marketing", {"sm": -1}),
            ("r", "General and administrative", {"admin": -1}), ("r", "Depreciation", {"dep": -1}), ("r", "Restructuring charges", {"restr": -1}),
            ("r", "Gain on sale of equipment", {"gain": 1}), ("r", "Other operating income", {"oi": 1}), ("t", "Operating income", _OP),
            ("h", "Other income and expense", {}), ("r", "Interest expense", {"fin": -1}), ("t", "Income before income taxes", _PBT),
            ("r", "Income tax expense", {"tax": -1}), ("t", "Net income", _PAT)]),
        ("Balance sheet", "bs", [
            ("h", "Current assets", {}), ("r", "Cash and cash equivalents", {"cash": 1}), ("r", "Accounts receivable", {"ar": 1}), ("r", "Inventories", {"inv": 1}),
            ("r", "Prepaid and other current assets", {"oca": 1}), ("t", "Total current assets", _CA), ("r", "Property, plant and equipment, net", _NCA), ("t", "Total assets", {**_NCA, **_CA}),
            ("h", "Current liabilities", {}), ("r", "Accounts payable", {"ap": 1}), ("r", "Accrued and other liabilities", {"ocl": 1}), ("r", "Current portion of debt", {"debtc": 1}),
            ("t", "Total current liabilities", _CL), ("r", "Long-term debt", {"debtl": 1}), ("t", "Total liabilities", {"debtl": 1, **_CL}),
            ("h", "Stockholders' equity", {}), ("r", "Common stock", {"cap": 1}), ("r", "Retained earnings", {"re": 1}), ("t", "Total stockholders' equity", _EQ),
            ("t", "Total liabilities and stockholders' equity", {**_EQ, "debtl": 1, **_CL})]),
        ("Statement of cash flows", "cf", [
            ("h", "Operating activities", {}), ("r", "Net income", _PAT), ("r", "Depreciation", {"dep": 1}), ("r", "Gain on sale of equipment", {"gain": -1}),
            ("r", "Change in accounts receivable", {"dar": -1}), ("r", "Change in inventories", {"dinv": -1}), ("r", "Change in prepaid and other assets", {"doca": -1}),
            ("r", "Change in accounts payable", {"dap": 1}), ("r", "Change in accrued liabilities", {"docl": 1}), ("t", "Net cash provided by operating activities", _CFO_US),
            ("h", "Investing activities", {}), ("r", "Capital expenditures, net of sale proceeds", {"capn": -1}), ("t", "Net cash used in investing activities", {"capn": -1}),
            ("h", "Financing activities", {}), ("r", "Common stock issued", {"dcap": 1}), ("r", "Net debt borrowed or repaid", {"ddebt": 1}), ("r", "Dividends paid", {"divd": -1}),
            ("t", "Net cash from financing activities", _FIN_US), ("t", "Net change in cash", _NET), ("r", "Cash at beginning of year", {"ocash": 1}), ("t", "Cash at end of year", {**_NET, "ocash": 1})]),
        ("Statement of stockholders' equity", "eq", [
            ("h", "Common stock", {}), ("r", "Beginning balance", {"ocap": 1}), ("r", "Stock issued", {"dcap": 1}), ("t", "Ending balance", {"ocap": 1, "dcap": 1}),
            ("h", "Retained earnings", {}), ("r", "Beginning balance", {"ore": 1}), ("r", "Net income", _PAT), ("r", "Dividends", {"divd": -1}),
            ("t", "Ending balance", {"ore": 1, **_PAT, "divd": -1}), ("t", "Total stockholders' equity", _EQ)])]}


def value(y, terms):
    """None when the year has no prior year to compare with."""
    if any(k not in y for k in terms):
        return None
    return sum(c * y[k] for k, c in terms.items())


def follows(s, k):
    return k == "rev" or (k in COSTS and s["drv"][k]["mode"] == "pct")


def weights(s):
    w = [max(0.0, v) for v in s["season"]]
    return w if sum(w) else [1.0] * 12


def monthly(s, b):
    w = weights(s)
    out = []
    for v in w:
        y = {k: b[k] * (v / sum(w) if follows(s, k) else 1 / 12) for k, _ in PL if k != "tax"}
        pbt = value(y, _PBT)
        y["tax"] = b["tax"] * pbt / b["pbt"] if b["pbt"] > 0 else 0.0
        out.append(y)
    return out


def month_names(s):
    return [MONTHS[(s["end_month"] + i) % 12] for i in range(12)]


def bridge(r):
    a, b = r["last"], r["bud"]
    g0, g1 = div(a["gp"], a["rev"]) or 0, div(b["gp"], b["rev"]) or 0
    return [("One-offs", a["restr"] - a["gain"]), ("Sales growth", (b["rev"] - a["rev"]) * g0), ("Gross margin", b["rev"] * (g1 - g0)),
            ("Other income", b["oi"] - a["oi"]), ("Employees", a["emp"] - b["emp"]), ("Selling", a["sm"] - b["sm"]),
            ("Rent, admin", a["rent"] + a["admin"] - b["rent"] - b["admin"]), ("Deprec., interest", a["dep"] + a["fin"] - b["dep"] - b["fin"])]


def sensitivity(s):
    x, base = s["scen"][s["active"]], run(s)["bud"]
    out = []
    for label, k, v in (("Revenue growth 1 point lower", "g", -.01), ("Cost of goods sold 1 point of revenue higher", "cogs", .01),
                        ("Overheads 5% higher", "opex", .05), ("Customers pay 10 days later", "dso", 10)):
        b = run(s, {**x, k: x[k] + v})["bud"]
        out.append((label, b["pbt"] - base["pbt"], b["cash"] - base["cash"]))
    return out


def backtest(s):
    """Hide the last audited year, predict it from the first two, compare."""
    p, a = derive(at(s, 1)), derive(at(s, 2))
    f = step(s, p, drivers(s, 2), ZERO)
    core = lambda y: {**y, "op": y["op"] - y["gain"] + y["restr"], "pbt": y["pbt"] - y["gain"] + y["restr"]}
    p, a = core(p), core(a)
    rows = []
    for k, l in (("rev", "Revenue"), ("cogs", "Cost of goods sold"), ("emp", "Employee costs"), ("rent", "Rent and occupancy"), ("sm", "Selling and marketing"),
                 ("admin", "Administrative expenses"), ("op", "Operating profit, excluding one-offs"), ("pbt", "Profit before tax, excluding one-offs")):
        rows.append((l, f[k], a[k], div(f[k] - a[k], abs(a[k])), div(p[k] - a[k], abs(a[k]))))
    m = lambda j: sum(abs(r[j] or 0) for r in rows[:6]) / 6
    return rows, m(3), m(4)


def money(v, dash=True):
    if v is None:
        return "n/a"
    r = round(v)
    return ("–" if dash else "0") if r == 0 else f"({abs(r):,})" if r < 0 else f"{r:,}"


def pct(v, n=1):
    if v is None:
        return "n/a"
    t = f"{v * 100:.{n}f}"
    return (t[1:] if t.startswith("-") and float(t) == 0 else t) + "%"


def signed(v):
    return "n/a" if v is None else ("+" if v > 0 else "") + pct(v)


def unit(v, u):
    return "n/a" if v is None else pct(v) if u == "pct" else f"{v:.0f}" if u == "day" else money(v)


def basis_text(s, k):
    b = s["drv"][k]["basis"]
    return {"avg": "Average of audited and estimate years" if s["est"] else "Average of audited years",
            "weighted": "Weighted to recent years", "cap": "Weighted to recent years, capped at ±5%", "latest": f"FY{s['last']} audited level",
            "est": f"FY{s['last'] + 1} estimate level" if s["est"] else f"FY{s['last']} audited level", "manual": "Set by management"}[b]


def driver_label(s, k):
    l = next(d[1] for d in DRIVERS if len(d) > 1 and d[0] == k)
    return l + (", % of revenue" if s["drv"][k]["mode"] == "pct" else ", yearly growth") if k in COSTS else l


def findings(s, r):
    """Points for the budget meeting: (level, title, detail)."""
    o, b, l, L, B = [], r["bud"], r["last"], r["labels"], r["labels"][-1]
    h = lambda k: [hist(s, k, i) for i in range(3)]
    for y, n in zip(r["years"][:-1], L):
        if abs(y["chk"]) > 1:
            o.append(("bad", f"{n} balance sheet does not balance", f"Assets and liabilities differ by {money(y['chk'])}. Correct this before relying on the budget."))
    if b["cash"] < 0:
        o.append(("bad", f"Cash runs out in {B}", f"Closing cash is {money(b['cash'])}. Plan for at least {money(-b['cash'])} in borrowing, faster collections or lower spending."))
    elif l["cash"] > 0 and b["cash"] < l["cash"] * .7:
        o.append(("warn", "Cash falls sharply", f"Closing cash drops from {money(l['cash'])} to {money(b['cash'])}."))
    if b["pbt"] < 0:
        o.append(("bad", f"{B} shows a loss before tax", f"The loss is {money(-b['pbt'])}. Review prices and the cost base."))
    cg = [div(y["cogs"], y["rev"]) for y in r["years"]]
    if None not in cg[:3] and cg[2] > cg[1] > cg[0]:
        o.append(("warn", "Gross margin has fallen every audited year", f"Cost of goods sold rose from {pct(cg[0])} to {pct(cg[2])} of revenue. One point is worth {money(b['rev'] * .01)} of {B} profit."))
    if r["est"] and cg[3] is not None and cg[-1] is not None and cg[3] - cg[-1] > .004:
        o.append(("warn", f"The budget assumes a better gross margin than the {L[3]} estimate",
                  f"Cost of goods sold is {pct(cg[-1])} of revenue in the budget but {pct(cg[3])} in the estimate. Using the estimate's level would cut {B} profit by {money((cg[3] - cg[-1]) * b['rev'])}."))
    for k, t, base in (("dso", "Customers are taking longer to pay", "rev"), ("dio", "Stock is being held for longer", "cogs")):
        v = h(k)
        if None not in v and v[2] - v[0] > 5:
            o.append(("warn", t, f"Up from {v[0]:.0f} to {v[2]:.0f} days. The extra days tie up {money((v[2] - v[0]) * l[base] / 365)} at {L[2]} volumes."))
    g, hg = r["d"]["g"] + r["x"]["g"], [v for v in h("g") if v is not None]
    if hg and g > max(hg) + 1e-9:
        o.append(("warn", "Budget growth is above any audited year", f"{pct(g)} compares with a best audited year of {pct(max(hg))}."))
    m = [div(y["pbt"] - y["gain"] + y["restr"], y["rev"]) or 0 for y in r["years"][:3]]
    if b["rev"] > 0 and b["pbt"] / b["rev"] > max(m) + .01:
        o.append(("warn", "Profit margin is above any audited year", f"Profit before tax is {pct(b['pbt'] / b['rev'])} of revenue, against a best audited year of {pct(max(m))} without one-offs. This relies on overheads growing more slowly than sales."))
    if b["fin"] > 0 and b["op"] / b["fin"] < 3:
        o.append(("warn", "Interest cover is thin", f"Operating profit covers interest {b['op'] / b['fin']:.1f} times. Lenders often look for 3 or more."))
    if l["gain"] or l["restr"]:
        o.append(("info", "One-off items are not repeated", f"{L[2]} included {money(l['restr'])} of restructuring costs and a disposal gain of {money(l['gain'])}. Both are left out of the budget."))
    if r["est"]:
        o.append(("info", f"{L[3]} is an estimate, not audited", f"The budget starts from its sales, costs and closing balances. Update it if the final results differ."))
    return o


# ---------------------------------------------------------------- IFRS and US GAAP basis (sources checked 12-12-2026)
GAAP_DIFF = [
    ("Income statement layout", "IFRS 18 sorts items into operating, investing and financing categories", "No set categories. Operating income is customary, not required"),
    ("Required subtotals", "Operating profit; profit before financing and income taxes; profit", "Net income. Other subtotals follow practice"),
    ("Cash flow starting point", "Operating profit", "Net income"),
    ("Interest paid", "Financing activities", "Operating activities"),
    ("Dividends paid", "Financing activities", "Financing activities"),
    ("Balance sheet order", "Non-current items first here; order is a choice", "Most liquid items first"),
    ("Inventories", "LIFO is not allowed; write-downs can reverse", "LIFO is allowed; write-downs generally do not reverse"),
    ("Leases (lessee)", "IFRS 16: most leases show depreciation and interest", "ASC 842: operating leases show one straight-line cost"),
]
STANDARDS = [
    ("IFRS 18", "Presentation and Disclosure in Financial Statements, replacing IAS 1", "1 Jan 2027", "Applied: sets the layout of the FY2027 budget"),
    ("IAS 7 (amended)", "Cash flows start from operating profit; interest paid moves to financing", "1 Jan 2027", "Applied in the cash flow statement"),
    ("IFRS 9 / IFRS 7 (amended)", "Classification and measurement; nature-dependent electricity contracts", "1 Jan 2026", "No effect assumed for a trading company"),
    ("IFRS 19", "Reduced disclosures for eligible subsidiaries", "1 Jan 2027", "Optional and affects notes only"),
    ("ASU 2024-03", "Breakdown of expenses, public companies", "Years after 15 Dec 2026", "Affects notes only, so not shown"),
    ("ASU 2023-09", "Income tax disclosures", "In force; 2026 for non-public", "Affects notes only, so not shown"),
]
LIMITS = ["Both views use the same budget figures. The layout and classification change; amounts are not re-measured from one framework to the other.",
          "Rent is kept as one cost. If the company has long leases, an accountant needs to calculate the IFRS 16 and ASC 842 effects.",
          "Audited years are re-presented in the new layout for comparison. Their totals do not change.",
          "Other operating income is treated as operating. Interest earned on cash would normally go in the investing category under IFRS 18.",
          "A budget is a forecast. Neither framework governs budgets, and this is not a statement of compliance or an audit opinion.",
          "The IFRS list was checked against EY's update of standards in issue at 30 September 2026. US items were checked against published summaries, not the FASB text."]
