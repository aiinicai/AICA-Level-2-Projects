"""Predictive analytics: payment-delay ML model, 13-week direct cash forecast, four scenarios, Monte Carlo liquidity risk
and honest backtests.

Everything is deterministic given a seed.  The AI layer only narrates these outputs.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .bu import BUModel, SHARED
from .data_loader import _find, _month_end, _num, _pick_sheet
from .forecast import seasonal_forecast

HORIZON_WEEKS = 13


# =========================================================== payment behaviour
def load_history(sheets) -> pd.DataFrame | None:
    df = next((d for n, d in sheets.items() if "history" in n.lower() or "payment" in n.lower()), None)
    if df is None:
        return None
    need = ["Customer", "Invoice Date", "Due Date", "Paid Date", "Amount"]
    if any(c not in df.columns for c in need):
        return None
    h = df.copy()
    for c in ("Invoice Date", "Due Date", "Paid Date"):
        h[c] = pd.to_datetime(h[c], errors="coerce")
    h["Days Late"] = (h["Paid Date"] - h["Due Date"]).dt.days
    if "Business Unit" not in h:
        h["Business Unit"] = "ALL"
    h["Terms (days)"] = (h["Due Date"] - h["Invoice Date"]).dt.days
    return h.dropna(subset=["Customer", "Invoice Date", "Paid Date", "Days Late"]).sort_values("Invoice Date").reset_index(drop=True)


def load_ar_bu(sheets) -> pd.DataFrame | None:
    df = next((d for n, d in sheets.items() if "aropen" in n.lower().replace("_", "")), None)
    if df is None:
        return None
    cc, dd, ac = _find(df, "customer"), _find(df, "due_date"), _find(df, "amount")
    if cc is None or dd is None or ac is None:
        return None
    bc = _find(df, "bu")
    out = pd.DataFrame({"BU": df[bc].astype(str) if bc is not None else "ALL", "Customer": df[cc].astype(str),
                        "Due Date": pd.to_datetime(df[dd], errors="coerce"), "Amount": _num(df[ac])})
    return out.dropna(subset=["Due Date"]).reset_index(drop=True)


def _add_history_features(h: pd.DataFrame, half_life: int = 6) -> pd.DataFrame:
    """Customer behaviour known BEFORE each invoice (expanding stats, shifted - no look-ahead on the target)."""
    h = h.copy().sort_values("Invoice Date")
    g = h.groupby("Customer")["Days Late"]
    h["prior_n"] = g.cumcount()
    h["prior_mean"] = g.transform(lambda s: s.shift(1).expanding().mean())
    h["prior_late_share"] = g.transform(lambda s: (s > 0).astype(float).shift(1).expanding().mean())
    h["prior_ewm"] = g.transform(lambda s: s.shift(1).ewm(halflife=half_life).mean())
    glob = float(h["Days Late"].mean())
    for c in ("prior_mean", "prior_ewm"):
        h[c] = h[c].fillna(glob)
    h["prior_late_share"] = h["prior_late_share"].fillna(0.5)
    h["log_amt"] = np.log1p(h["Amount"].clip(lower=0))
    h["month_sin"] = np.sin(2 * np.pi * h["Invoice Date"].dt.month / 12)
    h["month_cos"] = np.cos(2 * np.pi * h["Invoice Date"].dt.month / 12)
    return h


FEATS = ["Terms (days)", "log_amt", "prior_mean", "prior_ewm", "prior_late_share", "month_sin", "month_cos"]


@dataclass
class DelayModel:
    clf: object = None
    reg: object = None
    metrics: dict = field(default_factory=dict)
    cust_stats: pd.DataFrame | None = None
    threshold_days: int = 30
    bus: list = field(default_factory=list)


def train_delay_model(h: pd.DataFrame, severe_days: int = 30) -> DelayModel:
    """Logistic regression: P(invoice paid > severe_days late)  +  ridge regression for expected days late.
    Time-based split (first 70% of invoices train / last 30% test)."""
    from sklearn.linear_model import LogisticRegression, Ridge
    from sklearn.metrics import mean_absolute_error, roc_auc_score
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline

    d = _add_history_features(h)
    bus = sorted(d["Business Unit"].unique())
    X = pd.concat([d[FEATS], pd.get_dummies(d["Business Unit"], prefix="bu").reindex(columns=[f"bu_{b}" for b in bus], fill_value=0).astype(float)], axis=1)
    y_c = (d["Days Late"] > severe_days).astype(int)
    y_r = d["Days Late"].clip(-30, 120)
    cut = int(len(d) * 0.7)
    mdl = DelayModel(threshold_days=severe_days, bus=bus)
    clf = make_pipeline(StandardScaler(), LogisticRegression(max_iter=500, class_weight="balanced", C=1.0))
    reg = make_pipeline(StandardScaler(), Ridge(alpha=5.0))
    clf.fit(X.iloc[:cut], y_c.iloc[:cut]); reg.fit(X.iloc[:cut], y_r.iloc[:cut])
    te = slice(cut, None)
    p = clf.predict_proba(X.iloc[te])[:, 1]
    auc = roc_auc_score(y_c.iloc[te], p) if y_c.iloc[te].nunique() > 1 else np.nan
    pred_days = reg.predict(X.iloc[te])
    naive = d["prior_mean"].iloc[te]
    mdl.metrics = {
        "train_n": int(cut), "test_n": int(len(d) - cut), "severe_rate_test": float(y_c.iloc[te].mean()),
        "auc": float(auc), "accuracy": float(((p > 0.5) == y_c.iloc[te]).mean()),
        "mae_model_days": float(mean_absolute_error(y_r.iloc[te], pred_days)),
        "mae_customer_mean_days": float(mean_absolute_error(y_r.iloc[te], naive)),
        "mae_global_mean_days": float(mean_absolute_error(y_r.iloc[te], np.full(len(pred_days), y_r.iloc[:cut].mean()))),
    }
    clf.fit(X, y_c); reg.fit(X, y_r)                       # refit on everything for scoring
    mdl.clf, mdl.reg = clf, reg
    g = d.groupby("Customer")["Days Late"]
    recent = d.sort_values("Invoice Date").groupby("Customer")["Days Late"].apply(lambda s: s.ewm(halflife=6).mean().iloc[-1])
    mdl.cust_stats = pd.DataFrame({"Invoices": g.size(), "Avg days late": g.mean(), "Recent days late (EWMA)": recent,
                                   "Std dev (days)": g.std().fillna(g.std().mean()),
                                   "% paid >30d late": g.apply(lambda s: (s > severe_days).mean() * 100),
                                   "Slope (days/mth)": d.groupby("Customer").apply(
                                       lambda x: np.polyfit((x["Invoice Date"] - x["Invoice Date"].min()).dt.days / 30.0, x["Days Late"], 1)[0] if len(x) > 4 else 0.0, include_groups=False)})
    mdl._hist = d
    return mdl


def score_open_ar(mdl: DelayModel, ar: pd.DataFrame, asof) -> pd.DataFrame:
    """Per open invoice: days past due, predicted severe-late probability and expected total days late."""
    asof = pd.Timestamp(asof)
    cs = mdl.cust_stats
    glob = float(mdl.cust_stats["Avg days late"].mean())
    d = ar.copy()
    d["Days past due"] = (asof - d["Due Date"]).dt.days
    d["Terms (days)"] = 45.0
    d["prior_mean"] = d["Customer"].map(cs["Avg days late"]).fillna(glob)
    d["prior_ewm"] = d["Customer"].map(cs["Recent days late (EWMA)"]).fillna(glob)
    late_share = mdl._hist.groupby("Customer")["Days Late"].apply(lambda s: (s > 0).mean())
    d["prior_late_share"] = d["Customer"].map(late_share).fillna(0.5)
    d["log_amt"] = np.log1p(d["Amount"])
    m = d["Due Date"].dt.month
    d["month_sin"], d["month_cos"] = np.sin(2 * np.pi * m / 12), np.cos(2 * np.pi * m / 12)
    X = pd.concat([d[FEATS], pd.get_dummies(d["BU"], prefix="bu").reindex(columns=[f"bu_{b}" for b in mdl.bus], fill_value=0).astype(float)], axis=1)
    d["P(>30d late)"] = mdl.clf.predict_proba(X)[:, 1]
    d["Expected days late"] = mdl.reg.predict(X)
    d["Expected pay date"] = (d["Due Date"] + pd.to_timedelta(d["Expected days late"].round().clip(lower=0), unit="D")).clip(lower=asof + pd.Timedelta(days=7))
    d["Risk"] = pd.cut(d["P(>30d late)"], [-0.01, 0.25, 0.5, 1.01], labels=["Low", "Medium", "High"])
    return d.sort_values(["P(>30d late)", "Amount"], ascending=False)


# ================================================================ cash forecast
@dataclass
class CashInputs:
    asof: pd.Timestamp
    opening_cash: float
    min_cash: float
    facility_limit: float
    drawn: float
    total_debt: float
    ar: pd.DataFrame                  # BU, Customer, Due Date, Amount
    ap: pd.DataFrame                  # Vendor, Due Date, Amount
    rev_fc: pd.DataFrame              # monthly revenue forecast, columns = BU (index month ends, covers horizon)
    cost_ratio: dict                  # BU -> direct cost / revenue
    goods_bus: list
    dso: dict                         # BU -> days from billing to cash (all-in)
    dpo: float
    staff_monthly: float
    other_opex_monthly: float
    opening_accruals: float
    interest_rate: float
    loan_instalment: float
    cust_delay: pd.Series             # customer -> expected days late
    cust_sd: pd.Series
    slow_customers: list
    capex: list = field(default_factory=list)       # (date, amount)
    ap_late_days: int = 8
    over90_collect_prob: float = 0.5


@dataclass
class Scenario:
    name: str
    revenue_mult: float = 1.0
    delay_add_days: float = 0.0
    slow_extra_days: float = 0.0
    cost_mult: float = 1.0
    interest_add: float = 0.0
    over90_prob: float | None = None
    capex_extra: list = field(default_factory=list)
    description: str = ""


SCENARIOS = [
    Scenario("Base", description="Expected behaviour: customers pay as they have recently, revenue per seasonal forecast."),
    Scenario("Upside", revenue_mult=1.05, delay_add_days=-5, over90_prob=0.65, description="Revenue +5%, collections 5 days faster, more old debt recovered."),
    Scenario("Downside", revenue_mult=0.90, delay_add_days=15, over90_prob=0.35, cost_mult=1.02, description="Revenue -10%, collections 15 days slower, costs +2%."),
    Scenario("Stress", revenue_mult=0.80, delay_add_days=30, slow_extra_days=30, cost_mult=1.03, interest_add=0.02, over90_prob=0.2,
             description="Revenue -20%, all customers 30 days slower (rated-C customers a further 30), costs +3%, interest +2 pts."),
]


def build_cash_inputs(bum: BUModel, fm, ar_bu: pd.DataFrame, ap_df: pd.DataFrame, mdl: DelayModel | None, cust_master: pd.DataFrame | None = None,
                      min_cash: float = 300_000, facility_limit: float | None = None, loan_instalment: float = 20_000) -> CashInputs:
    p = bum.periods[-1]
    cash = fm.cash(p)
    drawn = abs(float(fm.gross("Short-term borrowings", p)))
    # revenue forecast per BU (3+ months, we need up to 4 to cover the 13 weeks)
    fc = {}
    for b in bum.ops:
        s = pd.Series({q: bum.monthly.loc[(q, b), "Revenue"] for q in bum.periods})
        f = seasonal_forecast(s, 4)
        fc[b] = f["Forecast"] if len(f) else pd.Series([s.tail(3).mean()] * 4, index=[p + pd.offsets.MonthEnd(k) for k in range(1, 5)])
    rev_fc = pd.DataFrame(fc)
    last3 = bum.periods[-3:]
    cost_ratio, dso = {}, {}
    sa = bum.segment_assets(p)
    for b in bum.ops:
        rev3 = sum(bum.monthly.loc[(q, b), "Revenue"] for q in last3)
        cost3 = sum(bum.monthly.loc[(q, b), "Cost of sales"] for q in last3)
        cost_ratio[b] = cost3 / rev3 if rev3 else 0.7
        ar_b = float(sa.loc[bum.names[b], "Trade receivables (net)"])
        dso[b] = float(np.clip(ar_b / (rev3 / 91.0) if rev3 else 60, 20, 130))
    staff = np.mean([sum(bum.monthly.loc[(q, b), "Staff costs"] for b in bum.bus) for q in last3])
    other = np.mean([sum(bum.monthly.loc[(q, b), l] for b in bum.bus for l in ("Occupancy costs", "Selling, marketing & travel", "Administrative expenses")) for q in last3])
    # administrative expenses include non-cash ECL charge; treat 3% of AR growth ignorable -> keep conservative (cash-like)
    acc = abs(float(fm.gross("Accrued expenses", p))) + abs(float(fm.gross("Other payables", p)))
    debt = float(fm.debt(p))
    rate = 0.075
    r = fm.income_statement(p, "YTD")
    try:
        fin = float(r.loc["Finance costs", "Actual"]); n = len(fm.period_range_ytd(p))
        rate = fin / n * 12 / debt if debt else rate
    except Exception:
        pass
    cd = pd.Series(dtype=float); cs = pd.Series(dtype=float)
    if mdl is not None:
        cd = mdl.cust_stats["Recent days late (EWMA)"]; cs = mdl.cust_stats["Std dev (days)"]
    slow = []
    if cust_master is not None and "Risk Rating" in cust_master:
        slow = list(cust_master.loc[cust_master["Risk Rating"].astype(str).str.upper().eq("C"), "Customer"])
    dpo_days = 55.0
    try:
        from .ratios import ratios_at
        dpo_days = float(ratios_at(fm, p)["Payable days (DPO)"])
    except Exception:
        pass
    return CashInputs(asof=p, opening_cash=float(cash), min_cash=min_cash, facility_limit=facility_limit or (drawn + 600_000), drawn=drawn, total_debt=debt,
                      ar=ar_bu, ap=ap_df, rev_fc=rev_fc, cost_ratio=cost_ratio, goods_bus=[b for b in ("HES", "SPA") if b in bum.ops],
                      dso=dso, dpo=dpo_days, staff_monthly=float(staff), other_opex_monthly=float(other), opening_accruals=max(acc, 0.0),
                      interest_rate=float(rate), loan_instalment=loan_instalment, cust_delay=cd, cust_sd=cs, slow_customers=slow)


def _week_idx(asof: pd.Timestamp, dates) -> np.ndarray:
    dd = (pd.to_datetime(dates) - asof).days
    return np.floor((np.asarray(dd) - 1) / 7).astype(int)          # 0-based week; <0 = already past, >=13 = beyond horizon


def _bins(idx: np.ndarray, amt: np.ndarray) -> np.ndarray:
    ok = (idx >= 0) & (idx < HORIZON_WEEKS)
    return np.bincount(idx[ok], weights=amt[ok], minlength=HORIZON_WEEKS)[:HORIZON_WEEKS]


def _core(inp: CashInputs, sc: Scenario, cust_shift: dict | None = None, rev_noise: dict | None = None, cost_noise: float = 1.0):
    W, D = HORIZON_WEEKS, HORIZON_WEEKS * 7
    asof = inp.asof
    rec = {}
    pay = {}
    # ---- opening receivables: expected payment day = due + customer's recent lateness (+ scenario);
    #      invoices already past that point are assumed to take a further 7 days + half of their age
    ar = inp.ar
    glob = float(inp.cust_delay.mean()) if len(inp.cust_delay) else 10.0
    delay = ar["Customer"].map(inp.cust_delay).fillna(glob).values + sc.delay_add_days
    delay = delay + np.where(ar["Customer"].isin(inp.slow_customers), sc.slow_extra_days, 0.0)
    if cust_shift:
        delay = delay + ar["Customer"].map(cust_shift).fillna(0).values
    dpd = (asof - ar["Due Date"]).dt.days.values
    day_exp = -dpd + delay                                        # days from today
    overdue_wait = 7 + np.maximum(delay - dpd, 0) + 0.5 * np.maximum(dpd, 0)
    day = np.where(dpd > 0, np.maximum(day_exp, overdue_wait), np.maximum(day_exp, 1))
    prob = np.where(dpd > 90, sc.over90_prob if sc.over90_prob is not None else inp.over90_collect_prob, 1.0)
    rec["Collections - opening receivables"] = _bins(np.floor((np.round(day) - 1) / 7).astype(int), ar["Amount"].values * prob)
    # ---- new sales: daily billing collected after the BU's DSO lag
    days = pd.date_range(asof + pd.Timedelta(days=1), periods=D)
    mend = days + pd.offsets.MonthEnd(0)
    dim = np.array([calendar.monthrange(d.year, d.month)[1] for d in days])
    ar_idx = np.arange(D)
    new_sales = np.zeros(W); goods = np.zeros(W); direct = np.zeros(W)
    for b in inp.rev_fc.columns:
        daily = inp.rev_fc[b].reindex(mend).values / dim
        mult = sc.revenue_mult * (rev_noise.get(b, 1.0) if rev_noise else 1.0)
        lag = int(round(inp.dso[b] + sc.delay_add_days * 0.6))
        new_sales += _bins((ar_idx + lag) // 7, daily * mult)
        cost = daily * inp.cost_ratio[b] * mult * sc.cost_mult * cost_noise
        if b in inp.goods_bus:
            goods += _bins((ar_idx + int(round(inp.dpo))) // 7, cost)
        else:
            direct += _bins((ar_idx + 20) // 7, cost)
    rec["Collections - new sales"] = new_sales
    # ---- opening payables: due date + usual lateness; overdue ones are cleared progressively
    ap = inp.ap
    apd = (asof - ap["Due Date"]).dt.days.values
    ap_day = np.where(apd > 0, 7 + 0.5 * apd, np.maximum(-apd + inp.ap_late_days, 3))
    pay["Suppliers - opening payables"] = _bins(np.floor((np.round(ap_day) - 1) / 7).astype(int), ap["Amount"].values)
    pay["Suppliers - new purchases"] = goods
    pay["Direct costs (service & fleet)"] = direct
    dd = np.array([d.day for d in days])
    wk = ar_idx // 7
    pay["Payroll"] = _bins(wk[dd == 25], np.full((dd == 25).sum(), inp.staff_monthly * cost_noise))
    last = np.array([d.day == calendar.monthrange(d.year, d.month)[1] for d in days])
    pay["Loan instalments"] = _bins(wk[last], np.full(last.sum(), inp.loan_instalment))
    pay["Interest"] = _bins(wk[last], np.full(last.sum(), inp.total_debt * (inp.interest_rate + sc.interest_add) / 12))
    pay["Other operating expenses"] = np.full(W, inp.other_opex_monthly * 12 / 52 * cost_noise * max(sc.cost_mult, 1.0))
    acc = np.zeros(W); acc[:6] = inp.opening_accruals / 6
    pay["Opening accruals settled"] = acc
    cap = np.zeros(W)
    for dte, amt in list(inp.capex) + list(sc.capex_extra):
        w = int(_week_idx(asof, [dte])[0])
        if 0 <= w < W:
            cap[w] += amt
    pay["Capex"] = cap
    order = ["Suppliers - opening payables", "Suppliers - new purchases", "Direct costs (service & fleet)", "Payroll", "Other operating expenses",
             "Opening accruals settled", "Loan instalments", "Interest", "Capex"]
    return pd.DataFrame(rec), pd.DataFrame({k: pay[k] for k in order})


def forecast_13w(inp: CashInputs, sc: Scenario = SCENARIOS[0]) -> pd.DataFrame:
    R, P = _core(inp, sc)
    weeks = pd.date_range(inp.asof + pd.Timedelta(days=7), periods=HORIZON_WEEKS, freq="7D")
    df = pd.DataFrame(index=weeks)
    df.index.name = "Week ending"
    for c in R: df[c] = R[c].values
    df["Total receipts"] = R.sum(axis=1).values
    for c in P: df[c] = -P[c].values
    df["Total payments"] = -P.sum(axis=1).values
    df["Net cash flow"] = df["Total receipts"] + df["Total payments"]
    df["Opening cash"] = inp.opening_cash + df["Net cash flow"].cumsum().shift(1).fillna(0.0)
    df["Closing cash"] = df["Opening cash"] + df["Net cash flow"]
    df["Minimum cash policy"] = inp.min_cash
    df["Cash vs minimum"] = df["Closing cash"] - inp.min_cash
    headroom = inp.facility_limit - inp.drawn
    df["Funding needed"] = np.maximum(inp.min_cash - df["Closing cash"], 0.0)
    df["Facility headroom after funding"] = headroom - df["Funding needed"]
    df.attrs.update(scenario=sc.name, description=sc.description)
    return df


def scenario_summary(inp: CashInputs, scenarios: list[Scenario] | None = None) -> tuple[pd.DataFrame, dict]:
    scenarios = scenarios or SCENARIOS
    res = {s.name: forecast_13w(inp, s) for s in scenarios}
    head = inp.facility_limit - inp.drawn
    rows = []
    for n, d in res.items():
        mi = d["Closing cash"].idxmin()
        rows.append({"Scenario": n, "Total receipts": d["Total receipts"].sum(), "Total payments": d["Total payments"].sum(),
                     "Net cash flow (13w)": d["Net cash flow"].sum(), "Closing cash week 13": d["Closing cash"].iloc[-1],
                     "Lowest cash": d["Closing cash"].min(), "Lowest in week ending": mi,
                     "Weeks below minimum": int((d["Closing cash"] < inp.min_cash).sum()),
                     "Peak funding need": d["Funding needed"].max(), "Facility headroom left": head - d["Funding needed"].max(),
                     "Facility breached": bool(d["Funding needed"].max() > head)})
    return pd.DataFrame(rows).set_index("Scenario"), res


def monte_carlo(inp: CashInputs, sc: Scenario = SCENARIOS[0], n: int = 1500, seed: int = 2026) -> dict:
    rng = np.random.default_rng(seed)
    customers = list(inp.ar["Customer"].unique())
    sd = inp.cust_sd.reindex(customers).fillna(inp.cust_sd.mean() if len(inp.cust_sd) else 8.0).values
    closes = np.zeros((n, HORIZON_WEEKS))
    for k in range(n):
        macro = rng.normal(0, 4.0)
        shift = {c: macro + rng.normal(0, s * 0.6) for c, s in zip(customers, sd)}
        common = rng.normal(1.0, 0.05)
        rn = {b: common * rng.normal(1.0, 0.05) for b in inp.rev_fc.columns}
        R, P = _core(inp, sc, shift, rn, rng.normal(1.0, 0.025))
        closes[k] = inp.opening_cash + np.cumsum(R.sum(axis=1).values - P.sum(axis=1).values)
    weeks = pd.date_range(inp.asof + pd.Timedelta(days=7), periods=HORIZON_WEEKS, freq="7D")
    pct = pd.DataFrame({f"P{q}": np.percentile(closes, q, axis=0) for q in (5, 25, 50, 75, 95)}, index=weeks)
    head = inp.facility_limit - inp.drawn
    need = np.maximum(inp.min_cash - closes, 0.0).max(axis=1)
    return {"percentiles": pct, "paths": closes, "p_below_min": float((closes < inp.min_cash).any(axis=1).mean()),
            "p_facility_breach": float((need > head).mean()), "p_negative_cash": float((closes < 0).any(axis=1).mean()),
            "cash_at_risk_95": float(np.percentile(closes[:, -1], 50) - np.percentile(closes[:, -1], 5)),
            "lowest_cash_p5": float(np.percentile(closes.min(axis=1), 5)), "lowest_cash_p50": float(np.percentile(closes.min(axis=1), 50)),
            "n": n, "headroom": head}


# ================================================================= backtests
def backtest_revenue(series: pd.Series, origins: int = 4, horizon: int = 3) -> pd.DataFrame:
    """Rolling-origin test of the seasonal trend model against a naive 'last value' forecast."""
    rows = []
    n = len(series)
    for o in range(n - origins - horizon + 1, n - horizon + 1):
        train, test = series.iloc[:o], series.iloc[o:o + horizon]
        f = seasonal_forecast(train, horizon)
        if f.empty or len(test) < horizon:
            continue
        naive = np.full(horizon, train.iloc[-1])
        rows.append({"Origin": train.index[-1], "MAPE model %": float(np.mean(np.abs((test.values - f["Forecast"].values) / test.values)) * 100),
                     "MAPE naive %": float(np.mean(np.abs((test.values - naive) / test.values)) * 100)})
    return pd.DataFrame(rows)
