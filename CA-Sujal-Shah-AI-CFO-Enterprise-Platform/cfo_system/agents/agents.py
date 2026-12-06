"""The five specialist agents.  Each has its own role, toolbox, analysis and narrative prompt."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..aging import DEFAULT_ECL_RATES, DEFAULT_INV_RATES
from ..engine import build_is
from ..ocr import extract_text, parse_invoice, validate_invoice
from ..ocr.bank import parse_bank_statement, reconcile
from ..predict import (SCENARIOS, backtest_revenue, forecast_13w, monte_carlo, scenario_summary, score_open_ar)
from ..ratios import ratios_at
from ..variance import account_variance
from .base import Agent, AgentReport, Finding

pct = lambda a, b: (a / b * 100) if b else np.nan


# =============================================================== 1. PERFORMANCE
class PerformanceAgent(Agent):
    name = "Performance Agent"
    role = "FP&A analyst - business-unit profitability, budget variance, margins and cost control"
    system_prompt = ("You are the Performance Agent, an FP&A specialist in the CFO office. You assess revenue, gross margin, EBITDA and cost "
                     "performance of the company and each business unit against budget and prior year.")
    topics = ["performance", "revenue", "sales", "margin", "profit", "ebitda", "budget", "variance", "business unit", "bu", "cost", "expense", "opex", "heavy equipment", "rental", "spare", "service", "loss"]

    def analyse(self, task, peers=None):
        w, rep = self.w, AgentReport(self.name, self.role, task)
        kb, p, cur = w.kb, w.period, w.currency
        th = kb.threshold
        F = lambda *a, **k: rep.findings.append(Finding(self.name, *a, **k))
        isy = self.tool("income_statement_ytd", w.fm.income_statement, p, "YTD")
        has_b = w.fm.has_budget
        if isy is not None:
            a = isy["Actual"]
            rep.metrics.update(revenue_ytd=a["Revenue"], gross_margin_pct=pct(a["Gross profit"], a["Revenue"]), ebitda_ytd=a["EBITDA"], net_profit_ytd=a["Net profit"])
            if has_b:
                rv, rb = isy.loc["Revenue", "Variance"], isy.loc["Revenue", "Var %"]
                thr = th("variance_revenue_pct", 5)
                if rb < -thr:
                    F("Revenue", "High" if rb < -2 * thr else "Medium", f"Company revenue {abs(rb):.1f}% below budget",
                      f"YTD revenue {w.fmt(a['Revenue'])} vs budget {w.fmt(isy.loc['Revenue','Budget'])} (shortfall {w.fmt(-rv)}).",
                      {"impact_omr": -rv, "var_pct": rb}, "Business-unit heads to submit written explanations and recovery plans.", "CFO / BU heads", [kb.cite("variance_revenue_pct")], ["revenue", "budget"])
                eb = isy.loc["EBITDA", "Var %"]
                if eb < -th("variance_ebit_pct", 10):
                    F("Profitability", "High", f"EBITDA {abs(eb):.1f}% below budget",
                      f"YTD EBITDA {w.fmt(a['EBITDA'])} vs budget {w.fmt(isy.loc['EBITDA','Budget'])}; margin {pct(a['EBITDA'],a['Revenue']):.1f}% vs {pct(isy.loc['EBITDA','Budget'],isy.loc['Revenue','Budget']):.1f}% budgeted.",
                      {"impact_omr": -isy.loc["EBITDA", "Variance"], "var_pct": eb}, "Board-level explanation required; review pricing, discounting and cost base.", "CFO", [kb.cite("variance_ebit_pct")], ["ebitda", "budget"])
                ox = isy.loc["Total operating expenses", "Var %"]
                if ox > th("variance_opex_pct", 7):
                    F("Cost control", "Medium", f"Operating expenses {ox:.1f}% over budget", f"Opex {w.fmt(a['Total operating expenses'])} vs budget {w.fmt(isy.loc['Total operating expenses','Budget'])}.",
                      {"impact_omr": isy.loc["Total operating expenses", "Variance"] * -1}, "Freeze discretionary spend until explained.", "CFO", [kb.cite("variance_opex_pct")], ["opex"])
        # ---- account level overspends
        av = self.tool("account_variance", account_variance, w.fm, p, "YTD") if has_b else None
        if av is not None and len(av):
            ov = av[(av["Type"] == "Cost") & (av["Variance"] < 0) & (av["Var %"].abs() > th("variance_opex_pct", 7))].sort_values("Variance").head(3)
            for r in ov.itertuples():
                F("Cost control", "Low" if abs(r.Variance) < 40_000 else "Medium", f"{r.Name} over budget by {abs(r._7):.0f}%",
                  f"Actual {w.fmt(r.Actual)} vs budget {w.fmt(r.Budget)} ({w.fmt(-r.Variance)} adverse).", {"impact_omr": -r.Variance}, "Obtain owner explanation; confirm whether one-off (e.g. professional fees for audit/ERP).", "Account owner", [kb.cite("variance_opex_pct")], ["opex"])
        # ---- business units
        if w.bum is not None:
            bum = w.bum
            kt = self.tool("bu_kpi_table_allocated", bum.kpi_table, p, "YTD", True)
            vt = self.tool("bu_variance_table", bum.variance_table, p, "YTD")
            rows = []
            for b in bum.ops:
                nm = bum.names[b]
                act, bud = build_is(bum.actual(b, p)), (build_is(bum.budget_vals(b, p)) if bum.budget is not None else None)
                gm = pct(act["Gross profit"], act["Revenue"])
                gmb = pct(bud["Gross profit"], bud["Revenue"]) if bud is not None else np.nan
                revv = pct(act["Revenue"] - bud["Revenue"], bud["Revenue"]) if bud is not None else np.nan
                ebv = pct(act["EBIT (operating profit)"] - bud["EBIT (operating profit)"], abs(bud["EBIT (operating profit)"])) if bud is not None else np.nan
                alloc_ebit = kt.loc[nm, "EBIT"] if kt is not None else np.nan
                rows.append({"Business unit": nm, "Revenue": act["Revenue"], "Rev vs budget %": revv, "Gross margin %": gm, "Budget GM %": gmb,
                             "GM vs budget (pts)": gm - gmb, "EBIT (direct)": act["EBIT (operating profit)"], "EBIT after allocation": alloc_ebit, "EBIT vs budget %": ebv})
                if bud is not None and gm - gmb < -th("variance_margin_pts", 1.5):
                    F("Gross margin", "High" if gm - gmb < -2.5 else "Medium", f"{nm}: gross margin {gmb - gm:.1f} pts below budget",
                      f"YTD gross margin {gm:.1f}% vs {gmb:.1f}% budgeted - equivalent to {w.fmt((gmb-gm)/100*act['Revenue'])} of lost gross profit.",
                      {"impact_omr": (gmb - gm) / 100 * act["Revenue"], "bu": b}, "Review discounting authority and price lists; tighten deal-desk approval.", f"Head of {nm}", [kb.cite("variance_margin_pts")], ["margin", b])
                if alloc_ebit < th("risk_unit_ebit_negative", 0):
                    F("Segment profitability", "High", f"{nm} is loss-making after shared costs", f"EBIT after allocating corporate costs by revenue: {w.fmt(alloc_ebit)} on revenue of {w.fmt(act['Revenue'])}.",
                      {"impact_omr": -alloc_ebit, "bu": b}, "Prepare BU turnaround plan (pricing, mix, cost-to-serve) for the Board.", f"Head of {nm}", [kb.cite("risk_unit_ebit_negative")], ["segment", b])
                elif gm < th("risk_gross_margin_floor_pct", 15):
                    F("Gross margin", "Medium", f"{nm}: gross margin {gm:.1f}% is below the {th('risk_gross_margin_floor_pct',15):.0f}% risk floor", "Low-margin trading unit - confirm an approved plan exists.",
                      {"bu": b}, "Confirm margin recovery plan.", f"Head of {nm}", [kb.cite("risk_gross_margin_floor_pct")], ["margin", b])
                if bud is not None and revv > 5 and ebv > 5:
                    F("Segment profitability", "Info", f"{nm} is ahead of budget", f"Revenue {revv:+.1f}% and EBIT {ebv:+.1f}% versus budget.", {"bu": b}, "Consider reallocating capital / capacity to this unit.", "CEO", [], ["positive", b])
            rep.tables["BU scorecard"] = pd.DataFrame(rows)
            # margin erosion trend (last 3 months vs same 3 months, six months earlier)
            gm_m = bum.monthly_series("Gross profit") / bum.monthly_series("Revenue").replace(0, np.nan) * 100
            for b in bum.ops:
                nm = bum.names[b]
                s = gm_m[nm].dropna()
                if len(s) >= 9:
                    recent, earlier = s.tail(3).mean(), s.iloc[-9:-6].mean()
                    if recent - earlier < -1.0:
                        F("Gross margin", "Medium", f"{nm}: margin eroding", f"Gross margin averaged {recent:.1f}% in the last 3 months versus {earlier:.1f}% six months earlier ({recent-earlier:+.1f} pts).",
                          {"recent": recent, "earlier": earlier, "bu": b}, "Investigate discount depth and cost-of-sale inflation by product line.", f"Head of {nm}", [], ["margin", "trend", b])
            rep.tables["Gross margin trend by BU (%)"] = gm_m.tail(12).drop(columns=[c for c in gm_m.columns if c.startswith("Corporate")], errors="ignore")
        return rep


# ================================================================ 2. LIQUIDITY
class LiquidityAgent(Agent):
    name = "Liquidity Agent"
    role = "Treasury & working-capital analyst - cash, covenants, receivables, payables and inventory"
    system_prompt = ("You are the Liquidity Agent, a treasury and working-capital specialist. You assess cash headroom, bank-covenant compliance, "
                     "receivable/payable/inventory health and customer credit exposure.")
    topics = ["liquidity", "cash", "covenant", "debt", "borrow", "loan", "receivable", "ar", "dso", "collect", "customer", "credit", "payable", "ap", "supplier", "vendor", "inventory", "stock", "working capital", "aging"]

    def analyse(self, task, peers=None):
        w, rep = self.w, AgentReport(self.name, self.role, task)
        kb, p = w.kb, w.period
        th = kb.threshold
        F = lambda *a, **k: rep.findings.append(Finding(self.name, *a, **k))
        r = self.tool("ratios", ratios_at, w.fm, p)
        cash = w.fm.cash(p)
        rep.metrics.update(cash=cash, net_debt=w.fm.net_debt(p))
        # ---- covenants
        rows = []
        tests = [("Current ratio", "Current ratio", th("covenant_current_ratio_min", 1.2), "min", "covenant_current_ratio_min"),
                 ("Net debt / EBITDA", "Net debt / EBITDA", th("covenant_net_debt_ebitda_max", 3.0), "max", "covenant_net_debt_ebitda_max"),
                 ("Interest cover", "Interest cover", th("covenant_interest_cover_min", 3.0), "min", "covenant_interest_cover_min"),
                 ("Gearing (debt / equity)", "Debt to equity", th("covenant_gearing_max", 1.0), "max", "covenant_gearing_max")]
        for label, key, lim, kind, pk in tests:
            if r is None or pd.isna(r.get(key)):
                continue
            v = r[key]
            head = (v - lim) / lim * 100 if kind == "min" else (lim - v) / lim * 100
            state = "BREACH" if head < 0 else "Early warning" if head < 10 else "Compliant"
            rows.append({"Covenant": label, "Actual": v, "Limit": lim, "Type": "minimum" if kind == "min" else "maximum", "Headroom %": head, "Status": state, "Policy": kb.cite(pk)})
            if state != "Compliant":
                F("Covenants", "High" if state == "BREACH" else "Medium", f"{label} {('breaches' if state=='BREACH' else 'is within 10% of')} the covenant limit",
                  f"{label} is {v:.2f}x against a {kind}imum of {lim:.2f}x (headroom {head:.0f}%).", {"impact_omr": 0}, "Engage lenders early; model remedies (equity, asset sale, working-capital release).", "CFO", [kb.cite(pk)], ["covenant"])
        rep.tables["Covenant tests"] = pd.DataFrame(rows)
        rep.metrics["covenants_breached"] = sum(1 for x in rows if x["Status"] == "BREACH")
        # ---- cash
        mc = th("min_cash_balance", 300_000)
        if cash < mc:
            F("Cash", "High", "Cash below policy minimum", f"Cash {w.fmt(cash)} vs minimum {w.fmt(mc)}.", {"impact_omr": mc - cash}, "Draw on facility / accelerate collections.", "Treasury", [kb.cite("min_cash_balance")], ["cash"])
        elif cash < 1.5 * mc:
            F("Cash", "Low", "Cash headroom is thin", f"Cash {w.fmt(cash)} is only {cash/mc:.1f}x the policy minimum of {w.fmt(mc)}.", {}, "Maintain weekly cash forecast.", "Treasury", [kb.cite("min_cash_balance")], ["cash"])
        # ---- DSO
        if r is not None and not pd.isna(r["Receivable days (DSO)"]):
            d = r["Receivable days (DSO)"]
            rep.metrics.update(dso=d, dio=r["Inventory days (DIO)"], dpo=r["Payable days (DPO)"])
            if d > th("dso_alert_days", 85):
                F("Receivables", "High", f"DSO of {d:.0f} days exceeds the {th('dso_alert_days',85):.0f}-day Board alert level", f"Group DSO {d:.0f} days vs target {th('dso_target_days',70):.0f}.",
                  {"impact_omr": (d - th("dso_target_days", 70)) / 365 * w.fm.annual_vals(p)[0]["Revenue"]}, "Present a recovery plan to the Board; weekly collection calls on top-10 balances.", "Credit controller", [kb.cite("dso_alert_days")], ["dso"])
            elif d > th("dso_target_days", 70):
                F("Receivables", "Medium", f"DSO of {d:.0f} days is above the {th('dso_target_days',70):.0f}-day target", "", {"impact_omr": (d - th("dso_target_days", 70)) / 365 * w.fm.annual_vals(p)[0]["Revenue"]}, "Tighten follow-up on 31-60 day balances.", "Credit controller", [kb.cite("dso_target_days")], ["dso"])
        # ---- BU DSO
        if w.bum is not None:
            wc = self.tool("working_capital_by_bu", w.bum.working_capital_by_bu, p)
            if wc is not None:
                rep.tables["Working capital by BU"] = wc
                for nm, row in wc.iterrows():
                    if row["DSO (days)"] > th("dso_alert_days", 85):
                        F("Receivables", "High", f"{nm}: DSO {row['DSO (days)']:.0f} days", f"Receivables {w.fmt(row['Receivables'])} equal {row['DSO (days)']:.0f} days of this unit's annualised revenue.",
                          {"impact_omr": (row["DSO (days)"] - th("dso_target_days", 70)) / 365 * row["Receivables"] / max(row["DSO (days)"], 1) * 365}, "Introduce milestone billing / advance payments on large equipment sales.", f"Head of {nm}", [kb.cite("dso_alert_days")], ["dso"])
        # ---- AR aging, concentration, credit limits
        ag = w.ar_aging
        if ag:
            k = ag["kpi"]
            rep.metrics.update(ar_total=k["total"], ar_overdue_pct=k["overdue_pct"], ar_over90_pct=k["over90_pct"])
            if k["over90_pct"] > th("overdue_over_90_ratio_max", 10):
                F("Receivables", "High", f"{k['over90_pct']:.1f}% of receivables are over 90 days past due", f"{w.fmt(k['over90'])} is more than 90 days overdue (policy maximum {th('overdue_over_90_ratio_max',10):.0f}%).",
                  {"impact_omr": k["over90"]}, "CFO referral, legal notice and recovery plan for each account >90 days.", "CFO / Credit controller", [kb.cite("overdue_over_90_ratio_max")], ["ar", "overdue"])
            if k["top1_pct"] > th("customer_concentration_max", 15):
                F("Credit concentration", "Medium", f"{k['top1_name']} is {k['top1_pct']:.0f}% of receivables", f"Policy maximum for a single customer is {th('customer_concentration_max',15):.0f}%.", {"impact_omr": 0}, "Seek security / credit insurance.", "Credit controller", [kb.cite("customer_concentration_max")], ["concentration"])
            if w.cust_master is not None and "Credit Limit" in w.cust_master:
                bp = ag["by_party"][["Total", "Overdue", "Max days past due"]].join(w.cust_master.set_index("Customer")[["Credit Limit", "Risk Rating"]], how="left")
                bp["Utilisation %"] = bp["Total"] / bp["Credit Limit"] * 100
                rep.tables["Credit-limit utilisation"] = bp.sort_values("Utilisation %", ascending=False).head(12)
                for nm, row in bp[bp["Utilisation %"] > th("credit_limit_utilisation_hold", 100)].iterrows():
                    F("Credit limits", "High", f"{nm} exceeds its credit limit", f"Balance {w.fmt(row['Total'])} is {row['Utilisation %']:.0f}% of the {w.fmt(row['Credit Limit'])} limit; {w.fmt(row['Overdue'])} overdue.",
                      {"impact_omr": row["Total"] - row["Credit Limit"], "customer": nm}, "Place on credit hold; new orders need CFO approval.", "Credit controller", [kb.cite("credit_limit_utilisation_hold")], ["credit", "customer"])
            rep.tables["Receivables aging"] = ag["summary"]
        # ---- AP
        ap = w.ap_aging
        if ap:
            k = ap["kpi"]
            rep.metrics.update(ap_total=k["total"], ap_overdue_pct=k["overdue_pct"])
            if k["overdue_pct"] > th("ap_overdue_ratio_max", 15):
                F("Payables", "Medium", f"{k['overdue_pct']:.0f}% of payables are overdue", f"{w.fmt(k['overdue'])} overdue (policy maximum {th('ap_overdue_ratio_max',15):.0f}%): supplier-relationship and supply risk.", {"impact_omr": k["overdue"]}, "Agree a payment schedule with key suppliers.", "AP manager", [kb.cite("ap_overdue_ratio_max")], ["ap"])
            rep.tables["Payables aging"] = ap["summary"]
        # ---- inventory
        iv = w.inv_aging
        if iv:
            k = iv["kpi"]
            rep.metrics.update(inventory=k["total"], inv_over180_pct=k["over180_pct"])
            if k["over180_pct"] > th("inventory_over_180_days_max", 25):
                F("Inventory", "High" if k["over180_pct"] > 40 else "Medium", f"{k['over180_pct']:.0f}% of stock has not moved for 180+ days", f"{w.fmt(k['over180'])} of {w.fmt(k['total'])} (policy maximum {th('inventory_over_180_days_max',25):.0f}%); {w.fmt(k['over365'])} is over 365 days.",
                  {"impact_omr": k["over180"]}, "Run a clearance / return-to-supplier programme for items over 180 days.", "COO", [kb.cite("inventory_over_180_days_max")], ["inventory"])
            prov = abs(w.fm.gross("Inventory provision", p))
            gross_inv = w.fm.gross("Inventory", p)
            if gross_inv and prov / gross_inv * 100 < th("inventory_provision_cover_min", 5):
                F("Inventory", "Medium", "Inventory provision cover is below policy", f"Provision {w.fmt(prov)} = {prov/gross_inv*100:.1f}% of gross stock (minimum {th('inventory_provision_cover_min',5):.0f}%).", {"impact_omr": gross_inv * th("inventory_provision_cover_min", 5) / 100 - prov}, "Top up provision.", "CFO", [kb.cite("inventory_provision_cover_min")], ["inventory", "provision"])
            rep.tables["Inventory aging"] = iv["summary"]
        # ---- cash conversion
        try:
            from ..insights import kpis
            k = kpis(w.fm, p)
            if k["ebitda_ytd"] > 0:
                cc = k["ocf_ytd"] / k["ebitda_ytd"] * 100
                rep.metrics["cash_conversion_pct"] = cc
                if cc < th("risk_cash_conversion_min", 70):
                    F("Cash", "Medium", f"Cash conversion of {cc:.0f}% is below policy", f"Operating cash flow {w.fmt(k['ocf_ytd'])} vs EBITDA {w.fmt(k['ebitda_ytd'])}.", {"impact_omr": 0}, "Focus on working-capital release.", "CFO", [kb.cite("risk_cash_conversion_min")], ["cash"])
        except Exception:
            pass
        return rep


# =============================================================== 3. FORECAST
class ForecastScenarioAgent(Agent):
    name = "Forecast & Scenario Agent"
    role = "Predictive analyst - 13-week cash forecast, scenarios, Monte Carlo liquidity risk and payment-delay model"
    system_prompt = ("You are the Forecast & Scenario Agent, a predictive-analytics specialist. You forecast cash week by week, stress-test it under "
                     "downside scenarios and estimate which customers are likely to pay late.")
    topics = ["forecast", "predict", "scenario", "stress", "13", "week", "projection", "outlook", "monte carlo", "probability", "what if", "future", "next", "late", "delay", "expected"]

    def __init__(self, world, bus, mc_runs: int = 800):
        super().__init__(world, bus)
        self.mc_runs = mc_runs

    def analyse(self, task, peers=None):
        w, rep = self.w, AgentReport(self.name, self.role, task)
        kb, p = w.kb, w.period
        F = lambda *a, **k: rep.findings.append(Finding(self.name, *a, **k))
        inp = w.cash_inputs
        if inp is None:
            rep.findings.append(Finding(self.name, "Data", "Info", "Cash forecast not available", "Upload business-unit TB, AR/AP sub-ledgers and payment history to enable predictive analytics."))
            return rep
        summ, res = self.tool("scenario_summary", scenario_summary, inp)
        rep.tables["Scenario summary"] = summ
        rep.tables["13-week cash forecast (Base)"] = res["Base"]
        rep.metrics.update(base_closing_cash=summ.loc["Base", "Closing cash week 13"], base_lowest_cash=summ.loc["Base", "Lowest cash"], facility_headroom=inp.facility_limit - inp.drawn)
        mn = inp.min_cash
        b = summ.loc["Base"]
        sev = "High" if b["Lowest cash"] < mn else "Info"
        F("Cash forecast", sev, f"Base case: cash troughs at {w.fmt(b['Lowest cash'])} in the week ending {pd.Timestamp(b['Lowest in week ending']):%d %b}",
          f"13-week net cash flow {w.fmt(b['Net cash flow (13w)'])}; closing cash {w.fmt(b['Closing cash week 13'])}. Minimum-cash policy is {w.fmt(mn)}.", {"impact_omr": max(mn - b["Lowest cash"], 0)},
          "Time large supplier payments after major collections; review payment run calendar." if sev == "High" else "", "Treasury", [kb.cite("min_cash_balance")], ["cash", "forecast"])
        for s in ("Downside", "Stress"):
            r_ = summ.loc[s]
            if r_["Facility breached"]:
                F("Scenario", "High", f"{s} scenario exhausts the credit facility", f"Funding need peaks at {w.fmt(r_['Peak funding need'])} against {w.fmt(inp.facility_limit - inp.drawn)} of undrawn headroom (lowest cash {w.fmt(r_['Lowest cash'])}).",
                  {"impact_omr": r_["Peak funding need"] - (inp.facility_limit - inp.drawn)}, "Arrange a standby facility / contingency plan before the stress materialises.", "CFO", [kb.cite("min_liquidity_weeks")], ["scenario", s.lower()])
            elif r_["Weeks below minimum"] > 0:
                F("Scenario", "Medium", f"{s} scenario breaches the minimum cash policy for {int(r_['Weeks below minimum'])} week(s)", f"Lowest cash {w.fmt(r_['Lowest cash'])}; funding of {w.fmt(r_['Peak funding need'])} would be needed (headroom {w.fmt(inp.facility_limit - inp.drawn)}).",
                  {"impact_omr": r_["Peak funding need"]}, "Pre-agree drawdown with the bank.", "Treasury", [kb.cite("min_cash_balance")], ["scenario", s.lower()])
        mc = self.tool("monte_carlo", monte_carlo, inp, SCENARIOS[0], self.mc_runs)
        if mc:
            rep.tables["Monte Carlo percentiles"] = mc["percentiles"]
            rep.metrics.update(p_below_min=mc["p_below_min"], p_facility_breach=mc["p_facility_breach"], lowest_cash_p5=mc["lowest_cash_p5"])
            rep.metrics["_mc"] = {k: v for k, v in mc.items() if k != "paths"}
            sv = "High" if mc["p_below_min"] > 0.3 else "Medium" if mc["p_below_min"] > 0.1 else "Low"
            F("Liquidity risk", sv, f"{mc['p_below_min']*100:.0f}% probability of cash falling below the policy minimum within 13 weeks", f"Across {mc['n']:,} simulated paths the 5th-percentile lowest cash is {w.fmt(mc['lowest_cash_p5'])}; chance of exhausting facility headroom {mc['p_facility_breach']*100:.1f}%.",
              {"impact_omr": max(mn - mc["lowest_cash_p5"], 0)}, "Hold back discretionary payments until collections land.", "Treasury", [kb.cite("min_cash_balance")], ["montecarlo", "cash"])
        # ---- payment-delay model
        mdl = w.delay_model
        if mdl is not None and w.ar is not None:
            m = mdl.metrics
            rep.metrics.update(model_auc=m["auc"], model_accuracy=m["accuracy"])
            scored = self.tool("score_open_ar", score_open_ar, mdl, w.ar, p)
            rep.tables["Open invoices - late-payment risk"] = scored[["Customer", "BU", "Amount", "Days past due", "P(>30d late)", "Expected days late", "Expected pay date", "Risk"]].head(15)
            hi = scored[scored["P(>30d late)"] > 0.5]
            if len(hi):
                top = hi.groupby("Customer")["Amount"].sum().sort_values(ascending=False)
                F("Collections", "High" if hi["Amount"].sum() > 500_000 else "Medium", f"{len(hi)} open invoices ({w.fmt(hi['Amount'].sum())}) are likely to be paid more than 30 days late",
                  f"Logistic model (AUC {m['auc']:.2f} on hold-out data) flags {', '.join(top.index[:3])} as largest exposures.", {"impact_omr": hi["Amount"].sum()}, "Prioritise collection calls and consider early-settlement discounts for these accounts.", "Credit controller", [], ["delay", "ml"])
            cs = mdl.cust_stats
            rep.tables["Customer payment behaviour"] = cs.sort_values("Recent days late (EWMA)", ascending=False).head(12)
            worse = cs[(cs["Slope (days/mth)"] > 0.8) & (cs["Recent days late (EWMA)"] > 15)]
            for nm, row in worse.iterrows():
                F("Collections", "Medium", f"{nm} is paying progressively later", f"Recent average {row['Recent days late (EWMA)']:.0f} days late and deteriorating by {row['Slope (days/mth)']:.1f} days per month.", {"customer": nm}, "Review credit terms; shorten limit.", "Credit controller", [], ["delay", "customer"])
        # ---- revenue forecast & backtest
        try:
            rev = pd.Series({q: w.fm.pl_month.loc["Revenue", q] for q in w.fm.periods})
            bt = self.tool("backtest_revenue", backtest_revenue, rev)
            if bt is not None and len(bt):
                rep.tables["Revenue forecast backtest"] = bt
                rep.metrics["revenue_mape_pct"] = float(bt["MAPE model %"].mean())
        except Exception:
            pass
        if inp is not None:
            rep.tables["Revenue forecast by BU (next months)"] = inp.rev_fc
        return rep


# ============================================================ 4. RISK & COMPLIANCE
class RiskComplianceAgent(Agent):
    name = "Risk & Compliance Agent"
    role = "Second line of defence - policy compliance, provisioning adequacy, risk register and escalation"
    system_prompt = ("You are the Risk & Compliance Agent. You test the company against its approved financial policies, check provisioning "
                     "adequacy and consolidate all agents' findings into a rated risk register for the Audit & Risk Committee.")
    topics = ["risk", "policy", "compliance", "provision", "ecl", "impairment", "delegation", "authority", "approve", "audit", "control", "register", "doa", "fraud", "tax"]

    def analyse(self, task, peers=None):
        w, rep = self.w, AgentReport(self.name, self.role, task)
        kb, p = w.kb, w.period
        th = kb.threshold
        F = lambda *a, **k: rep.findings.append(Finding(self.name, *a, **k))
        # ---- ECL adequacy against the policy provision matrix
        pol_ecl = {"Not due": .5, "1-30": 2, "31-60": 5, "61-90": 12, "91-180": 30, ">180": 60}
        if w.ar_aging is not None:
            summ = w.ar_aging["summary"]["Amount"]
            req = sum(summ.get(b, 0) * pol_ecl[b] / 100 for b in pol_ecl)
            booked = abs(w.fm.gross("ECL allowance", p))
            hit = kb.search("expected credit loss provision matrix", 1)
            cite = hit[0].chunk.citation if hit else ""
            rep.metrics.update(ecl_required=req, ecl_booked=booked)
            rep.tables["ECL adequacy test"] = pd.DataFrame({"Bucket": list(pol_ecl), "Balance": [summ.get(b, 0) for b in pol_ecl], "Policy rate %": list(pol_ecl.values()),
                                                           "Required": [summ.get(b, 0) * pol_ecl[b] / 100 for b in pol_ecl]})
            if booked < req * 0.95:
                F("Provisioning", "High" if req - booked > 100_000 else "Medium", "Expected credit loss allowance is below the policy matrix", f"Policy matrix requires {w.fmt(req)}; booked allowance is {w.fmt(booked)} - shortfall {w.fmt(req-booked)} (a direct hit to profit).",
                  {"impact_omr": req - booked}, "Book a top-up provision before the next Board pack; document specific provisions for customers in dispute.", "CFO", [cite], ["ecl", "provision"])
            else:
                F("Provisioning", "Info", "ECL allowance meets the policy matrix", f"Booked {w.fmt(booked)} vs required {w.fmt(req)}.", {}, "", "", [cite], ["ecl"])
        if w.inv_aging is not None:
            pol = {"0-90": 0, "91-180": 5, "181-365": 25, ">365": 60}
            s = w.inv_aging["summary"]["Amount"]
            req = sum(s.get(b, 0) * pol[b] / 100 for b in pol)
            booked = abs(w.fm.gross("Inventory provision", p))
            hit = kb.search("slow-moving obsolete stock provision matrix days since last movement", 1)
            cite = hit[0].chunk.citation if hit else ""
            rep.metrics.update(inv_prov_required=req, inv_prov_booked=booked)
            rep.tables["Inventory provision test"] = pd.DataFrame({"Bucket": list(pol), "Value": [s.get(b, 0) for b in pol], "Policy rate %": list(pol.values()), "Required": [s.get(b, 0) * pol[b] / 100 for b in pol]})
            if booked < req * 0.95:
                F("Provisioning", "High" if req - booked > 100_000 else "Medium", "Slow-moving stock provision is below the policy matrix", f"Policy requires {w.fmt(req)}; booked {w.fmt(booked)} - potential under-provision of {w.fmt(req-booked)}.",
                  {"impact_omr": req - booked}, "Book provision or document net-realisable-value evidence for stock over 180 days.", "CFO / COO", [cite], ["inventory", "provision"])
        # ---- tax accrual reasonableness
        try:
            isy = w.fm.income_statement(p, "YTD")["Actual"]
            exp_tax = th("corporate_tax_rate", 15) / 100 * isy["Profit before tax"]
            booked_tax = isy["Income tax"]
            if exp_tax and abs(booked_tax - exp_tax) / abs(exp_tax) > 0.1:
                F("Tax", "Medium", "Income-tax charge differs from the statutory rate", f"Booked {w.fmt(booked_tax)} vs {th('corporate_tax_rate',15):.0f}% of PBT = {w.fmt(exp_tax)}.", {"impact_omr": abs(booked_tax - exp_tax)}, "Reconcile the tax charge.", "Finance Manager", [kb.cite("corporate_tax_rate")], ["tax"])
        except Exception:
            pass
        # ---- consolidate peers -> risk register
        peers = peers or {}
        ebitda = rep.metrics.get("ebitda") or (peers.get("Performance Agent").metrics.get("ebitda_ytd") if peers.get("Performance Agent") else None) or 1_000_000
        cat = lambda f: {"Receivables": "Credit", "Credit limits": "Credit", "Credit concentration": "Credit", "Collections": "Credit", "Cash": "Liquidity", "Covenants": "Liquidity",
                         "Cash forecast": "Liquidity", "Liquidity risk": "Liquidity", "Scenario": "Liquidity", "Payables": "Liquidity", "Gross margin": "Margin", "Revenue": "Strategic",
                         "Profitability": "Margin", "Segment profitability": "Margin", "Cost control": "Cost", "Inventory": "Inventory", "Provisioning": "Financial reporting",
                         "Tax": "Compliance", "Document control": "Fraud & control", "Document": "Fraud & control"}.get(f.area, f.area)
        reg = []
        allf = [f for rp in peers.values() for f in rp.findings] + [f for f in rep.findings if f.severity != "Info"]
        for f in allf:
            if f.severity in ("Info", "Low"):
                continue
            like = {"High": 4, "Medium": 3}[f.severity]
            imp_v = float(f.evidence.get("impact_omr", 0) or 0)
            ratio = imp_v / ebitda if ebitda else 0
            imp = 5 if ratio > 0.25 else 4 if ratio > 0.10 else 3 if ratio > 0.05 else 2 if ratio > 0.02 else (3 if f.severity == "High" else 2)
            reg.append({"Risk": f.title, "Category": cat(f), "Likelihood (1-5)": like, "Impact (1-5)": imp, "Score": like * imp,
                        "Rating": "Red" if like * imp >= 15 else "Amber" if like * imp >= 8 else "Green", "Exposure": imp_v, "Owner": f.owner, "Action": f.action,
                        "Raised by": f.agent, "Policy reference": ", ".join(f.citations)})
        reg_df = pd.DataFrame(reg)
        if len(reg_df):
            reg_df = reg_df.sort_values(["Score", "Exposure"], ascending=False).reset_index(drop=True)
            reg_df.index += 1
        rep.tables["Risk register"] = reg_df
        rep.metrics.update(red=int((reg_df["Rating"] == "Red").sum()) if len(reg_df) else 0, amber=int((reg_df["Rating"] == "Amber").sum()) if len(reg_df) else 0, risks=len(reg_df))
        if rep.metrics["red"]:
            F("Risk register", "High", f"{rep.metrics['red']} red-rated risks require Board reporting within five working days", "; ".join(reg_df[reg_df["Rating"] == "Red"]["Risk"].head(4)), {}, "Escalate to the Audit & Risk Committee.", "CFO", ["[POL-08 - 2. Escalation]"], ["register"])
        return rep


# ====================================================== 5. DOCUMENT INTELLIGENCE
class DocumentIntelligenceAgent(Agent):
    name = "Document Intelligence Agent"
    role = "OCR & document controls - invoice extraction, three-way checks, duplicate and fraud detection, bank reconciliation"
    system_prompt = ("You are the Document Intelligence Agent. You read supplier invoices and bank statements with OCR, extract the key fields and "
                     "run payment controls: vendor master, VAT, arithmetic, duplicates, delegation of authority and bank-detail verification.")
    topics = ["document", "invoice", "ocr", "scan", "bank statement", "reconcil", "duplicate", "vat", "vendor", "payment", "approval", "pdf"]

    def _bank_ledger_balance(self) -> float:
        """Ledger balance of the bank accounts (cash & bank excluding petty cash / cash in hand)."""
        fm, p = self.w.fm, self.w.period
        t = fm.tb[fm.tb["Period"] == p].merge(fm.mapping[["Code", "FS Line"]], on="Code")
        t = t[(t["FS Line"] == "Cash & bank") & ~t["Name"].str.contains("petty|in hand", case=False, na=False)]
        return float(t["Balance"].sum())

    def analyse(self, task, peers=None):
        w, rep = self.w, AgentReport(self.name, self.role, task)
        kb = w.kb
        F = lambda *a, **k: rep.findings.append(Finding(self.name, *a, **k))
        if not w.docs:
            F("Document control", "Info", "No documents uploaded", "Upload supplier invoices (PDF/image) and bank statements on the OCR page to run document controls.")
            return rep
        known, regs, excs = set(), [], []
        vbanks = {}
        for name, data in w.docs.items():
            if "bank" in name.lower() and "statement" in name.lower():
                continue
            ocr = self.tool(f"ocr:{name}", extract_text, name, data)
            if ocr is None or not ocr.text:
                F("Document control", "Medium", f"{name}: unreadable", "No OCR engine could read the document.", {}, "Re-scan at higher resolution.", "AP clerk", [], ["ocr"])
                continue
            inv = parse_invoice(ocr.text, name, ocr.engine, ocr.confidence)
            v = validate_invoice(inv, w.vendor_master, known, kb, vbanks)
            known.add(("".join(c for c in inv.vendor.lower() if c.isalnum()), "".join(c for c in inv.number.lower() if c.isalnum())))
            bad = v[v["Severity"].isin(["High", "Medium"])]
            nh = int((v["Severity"] == "High").sum())
            regs.append({"File": name, "Engine": ocr.engine, "OCR confidence": ocr.confidence, "Vendor": inv.vendor, "Invoice no": inv.number, "Total": inv.total,
                         "Status": "BLOCK" if nh else "Review" if len(bad) else "Clear", "High": nh, "Medium": int((v["Severity"] == "Medium").sum())})
            for _, r in bad.iterrows():
                excs.append({"File": name, "Vendor": inv.vendor, "Severity": r["Severity"], "Check": r["Check"], "Finding": r["Finding"], "Policy": r["Policy reference"]})
            if nh:
                F("Document control", "High", f"{inv.vendor or name} invoice {inv.number or ''}: {', '.join(bad[bad['Severity']=='High']['Check'])}",
                  " ".join(bad[bad["Severity"] == "High"]["Finding"].head(3)), {"impact_omr": inv.total or 0, "file": name}, "Hold payment; refer to Finance Manager.", "AP manager",
                  sorted({c for x in bad["Policy reference"] for c in str(x).split(", ") if c}), ["invoice", "control"])
            elif len(bad):
                F("Document control", "Medium", f"{inv.vendor or name} invoice {inv.number or ''}: {', '.join(bad['Check'])}", " ".join(bad["Finding"].head(2)), {"impact_omr": inv.total or 0}, "Review before payment.", "AP clerk", [], ["invoice"])
        rep.tables["Document register"] = pd.DataFrame(regs)
        rep.tables["Exceptions"] = pd.DataFrame(excs)
        rep.metrics.update(docs=len(regs), blocked=sum(1 for r in regs if r["Status"] == "BLOCK"), amount_blocked=sum((r["Total"] or 0) for r in regs if r["Status"] == "BLOCK"))
        # bank statement reconciliation
        for name, data in w.docs.items():
            if "bank" in name.lower() and "statement" in name.lower():
                ocr = self.tool(f"ocr:{name}", extract_text, name, data)
                if ocr and ocr.text:
                    st = parse_bank_statement(ocr.text)
                    rc = reconcile(st, self._bank_ledger_balance())
                    rep.tables["Bank statement transactions"] = st["transactions"]
                    rep.metrics["bank_reconciled"] = rc["reconciled"]
                    if rc["reconciled"]:
                        F("Bank reconciliation", "Info", "Bank statement agrees to the ledger cash balance", f"Statement closing {w.fmt(rc['statement_closing'],3)} equals the bank accounts in the trial balance {w.fmt(rc['ledger_cash'],3)}.", {}, "", "", [], ["bank"])
                    else:
                        F("Bank reconciliation", "High", "Bank statement does not agree to the ledger", f"Statement closing {w.fmt(rc['statement_closing'],3)} vs ledger {w.fmt(rc['ledger_cash'],3)} (difference {w.fmt(rc['difference'],3)}).", {"impact_omr": abs(rc["difference"] or 0)}, "Prepare a bank reconciliation.", "Accountant", [], ["bank"])
        return rep


ALL_AGENTS = [PerformanceAgent, LiquidityAgent, ForecastScenarioAgent, DocumentIntelligenceAgent, RiskComplianceAgent]
