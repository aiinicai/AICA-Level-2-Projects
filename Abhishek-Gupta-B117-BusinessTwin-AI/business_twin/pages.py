"""BusinessTwin workflows."""
from dataclasses import dataclass
import json

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from .ai import Decision, cfo_selection, extract, recommendations
from .benchmark import Benchmark, EVIDENCE_TYPES, METRICS, benchmark_scenario, search_market
from .data import SCHEMAS, SAMPLES, baseline, read_file, sample, validate
from .decision_review import AnalysisRun, BASE_CASE, RECOVERY_CASE
from .health import health
from .model import Assumptions, change, forecast, summary
from .risk import ACTIONS, DRIVERS, FAILURES, STRESSES, optimise, simulate, stress, tornado
from .scenarios import compare, presets
from .ui import AMBER, GREEN, NAVY, RED, SLATE, TEAL, UNITS, cards, chart, fan_chart, indian, table, tornado_chart

LEDGER_KIND = "Linked monthly ledger"
PROVIDERS = ["Offline rules", "Ollama", "Gemini"]
PROFILE_DEFAULT = {"name": "", "industry": "Manufacturing", "business_model": "", "year": "2025-26",
                   "employees": 0, "categories": "", "customer": 0., "supplier": 0., "credit": "",
                   "facilities": "", "reserve": 1_000_000., "archived": False}
LABELS = {
    "revenue": "Monthly baseline revenue (INR)", "gross_margin": "Gross margin (%)",
    "opex": "Operating expenses (INR/month)", "payroll": "Existing payroll (INR/month)",
    "growth": "Annual volume growth (%)", "sales_change": "Immediate volume change (%)",
    "price": "Selling price change (%)", "material_increase": "Material cost change (%)",
    "salary_increase": "Salary change (%)", "customer_loss": "Customer revenue lost (%)",
    "interest_rate": "Annual interest rate (%)", "depreciation_rate": "Annual depreciation rate (%)",
    "tax": "Effective tax rate (%)", "repayment": "Principal repayment (INR/month)",
    "reserve": "Minimum cash reserve (INR)", "extra_staff": "Additional employees",
    "staff_salary": "Salary per hire (INR/month)", "capex": "Capital expenditure (INR)",
    "new_debt": "New borrowing (INR)", "additional_sales": "Branch sales (INR/month)",
    "additional_opex": "Additional operating cost (INR/month)",
    "start_month": "First month for branch sales, staffing and opex", "capex_month": "Capex month",
}
PERCENT = {"growth", "gross_margin", "price", "sales_change", "material_increase", "salary_increase",
           "customer_loss", "interest_rate", "depreciation_rate", "tax"}
BASE_FIELDS = ["revenue", "gross_margin", "opex", "payroll", "debtor_days", "creditor_days", "inventory_days",
               "growth", "interest_rate", "depreciation_rate", "repayment", "tax", "reserve"]
SCENARIO_FIELDS = ["growth", "sales_change", "price", "material_increase", "salary_increase", "extra_staff",
                   "staff_salary", "opex", "debtor_days", "creditor_days", "inventory_days", "interest_rate",
                   "new_debt", "repayment", "capex", "capex_month", "additional_sales", "additional_opex",
                   "start_month", "customer_loss", "tax"]


@dataclass
class Context:
    store: object
    profiles: dict
    key: int | None
    industry: str | None
    unit: str

    @property
    def scope(self):
        return f"profile_{self.key}" if self.key else self.industry

    @property
    def profile(self):
        if self.key:
            return self.profiles[self.key]
        return PROFILE_DEFAULT | {"name": f"Fictional {self.industry} SME", "industry": self.industry,
                                  "customer": 24., "supplier": 18., "business_model": "Fictional demonstration",
                                  "employees": 34, "credit": "Monthly invoicing",
                                  "facilities": "Term loan with scheduled monthly principal"}

    def get(self, name, default=None):
        return st.session_state.get(f"{self.scope}:{name}", default)

    def put(self, name, value):
        st.session_state[f"{self.scope}:{name}"] = value

    def records(self, kind):
        return self.store.records(self.key, kind) if self.key else self.get(f"records:{kind}", {})

    def record(self, kind, name, value):
        if self.key:
            self.store.put(self.key, kind, name, value)
        else:
            self.put(f"records:{kind}", self.records(kind) | {name: value})

    def history(self):
        saved = self.records("dataset").get(LEDGER_KIND)
        if self.key is None:
            return sample(self.industry), "Fictional historical data"
        if saved:
            return pd.DataFrame(saved["rows"]), saved["origin"] + " historical ledger"
        raise ValueError("Import a linked monthly ledger or load a fictional dataset in Financial Data Import.")

    def model(self):
        history, _ = self.history()
        profile = self.profile
        setup = self.records("configuration").get("Forecast assumptions")
        if self.key and setup is None:
            raise ValueError("Confirm the interest, depreciation, principal and tax assumptions in Digital Twin.")
        opening, base = calibrated(self, history, profile)
        return opening, Assumptions.model_validate(setup) if setup else base


def calibrated(context, history, profile):
    return baseline(history, profile["reserve"], .12, .10, .25, float(history.principal.iloc[-1]))


def inputs(source, fields, prefix, columns=3):
    result = {}
    cells = st.columns(columns)
    for index, field in enumerate(fields):
        value = getattr(source, field)
        if field in PERCENT and value is not None:
            value *= 100
        is_integer = field in {"extra_staff", "start_month", "capex_month"}
        value = int(value or 0) if is_integer else float(value or 0.)
        low = -100. if field in {"sales_change", "price", "material_increase", "salary_increase"} else None
        if field in {"growth", "gross_margin"}:
            low = -99. if field == "growth" and value >= -99 else None
        elif low is None:
            low = 1 if field in {"start_month", "capex_month"} else (0 if isinstance(value, int) else 0.)
        high = 100. if field in {"gross_margin", "customer_loss", "depreciation_rate", "tax"} else None
        with cells[index % columns]:
            label = LABELS.get(field, field.replace("_", " ").capitalize())
            key = f"{prefix}:{field}"
            if ":scenario:" in prefix and field in {"sales_change", "price"}:
                result[field] = st.slider(label, min_value=-100., max_value=max(100., value),
                                          value=value, step=.25, key=key)
            else:
                result[field] = st.number_input(label, min_value=low, max_value=high, value=max(1, value)
                                                if field in {"start_month", "capex_month"} else value, key=key)
        if field in PERCENT:
            result[field] /= 100
    return result


def horizon(key):
    return st.radio("Projection horizon (months)", [12, 24, 36], horizontal=True, key=key)


def assumptions_choice(context, base, key):
    options = presets(base, context.profile["customer"] / 100)
    recent = context.records("analysis").get("Latest")
    if recent:
        options[f"Guided · {recent['name']}"] = AnalysisRun.model_validate(recent).scenario
    saved = {f"Saved · {name}": body for name, body in context.records("scenario").items()}
    options.update({name: saved_assumptions(body) for name, body in saved.items()})
    name = st.selectbox("Scenario basis", list(options), key=key)
    if name in saved and saved[name].get("benchmarks"):
        with st.expander("Reviewed benchmark sources"):
            st.text(saved[name]["benchmark_rationale"])
            benchmark_table(benchmark_rows(saved[name], name))
    return name, options[name]


def saved_assumptions(body):
    return Assumptions.model_validate(body.get("assumptions", body))


def numeric_cards(context, outcome):
    cards([
        ("Revenue", indian(outcome["revenue"], context.unit), "Total across the projection horizon"),
        ("Net profit", indian(outcome["profit"], context.unit), "After interest, depreciation and modelled cash tax"),
        ("Minimum cash", indian(outcome["minimum_cash"], context.unit), "Lowest monthly closing cash"),
        ("Funding shortfall", indian(outcome["funding_shortfall"], context.unit), "Gap below the selected reserve"),
    ])
    if outcome["first_breach"] is not None:
        st.warning(f"First reserve breach in month {outcome['first_breach']}.")


def recommendation_panel(rows, unit):
    for row in rows[:4]:
        with st.expander(f"{row['priority']} · {row['option']} · {indian(row['impact'], unit)} minimum cash impact"):
            st.write(row["observation"])
            st.write(f"**Action**  {row['action']}")
            st.write(f"**Base minimum cash**  {indian(row['baseline'], unit)}")
            st.write(f"**Remaining reserve gap**  {indian(row['remaining_shortfall'], unit)}")
            st.write(f"**Model input**  {row['assumption']}")
            st.write(f"**Trade-off**  {row['risk']}")
            st.write(f"**Debt service test**  {'Within threshold or unavailable' if row['debt_service_pass'] else 'Below threshold'}")
            st.caption(row["confidence"])


def dashboard(c):
    history, origin = c.history()
    indicators = health(history, c.profile).set_index("Indicator").Value
    annual = history.tail(12).copy()
    annual["ebitda"] = annual.revenue - annual.materials - annual.payroll - annual.opex
    annual["profit"] = annual.ebitda - annual.depreciation - annual.interest - annual.tax
    st.subheader(c.profile["name"])
    st.caption(f"{origin} · {annual.period.iloc[0]} to {annual.period.iloc[-1]}")
    cards([(label, indian(value, c.unit), "Trailing historical period") for label, value in [
        ("Revenue", annual.revenue.sum()), ("EBITDA", annual.ebitda.sum()),
        ("Net profit", annual.profit.sum()), ("Closing cash", annual.cash.iloc[-1])]])
    mc = c.get("mc")
    cards([
        ("Cash runway", f"{indicators['Cash runway']:.1f} mo" if np.isfinite(indicators["Cash runway"]) else "—", "Available for historical operating cash burn"),
        ("Working capital", indian(indicators["Working capital requirement"], c.unit), "Receivables and inventory less payables"),
        ("DSCR", f"{indicators['DSCR']:.2f}×" if np.isfinite(indicators["DSCR"]) else "—", "Historical debt service cover"),
        ("Simulated reserve breach", f"{mc['result']['probability']:.1%}" if mc else "—", f"{mc['name']} · {mc['months']} months" if mc else "Run a Monte Carlo simulation"),
    ])
    chart(annual, "period", ["revenue", "ebitda", "profit"], c.unit, "Historical revenue and earnings")
    day_names = ["Debtor days", "Inventory days", "Creditor days", "Cash conversion cycle"]
    cols = st.columns(4)
    for name, col in zip(day_names, cols):
        value = indicators[name]
        col.metric(name, f"{value:.0f} days" if np.isfinite(value) else "—")
    if c.key and not c.records("configuration").get("Forecast assumptions"):
        st.info("Confirm forecast assumptions in Digital Twin to see projected risks.")
        return
    opening, base = c.model()
    crisis = presets(base, c.profile["customer"] / 100)["Working capital crisis"]
    lines = forecast(opening, base)
    lines["Delayed collections"] = forecast(opening, crisis).cash
    lines["Reserve"] = base.reserve
    chart(lines, "month", ["cash", "Delayed collections", "Reserve"], c.unit, "Projected cash · base and collections stress")
    comparison = compare(opening, {"Base case": base, "Working capital crisis": crisis}, 12)
    table(comparison[["profit", "minimum_cash", "funding_shortfall", "first_breach"]], c.unit)
    flags = pd.DataFrame({
        "Base case": [int(comparison.loc["Base case", "funding_shortfall"] > 0),
                      int(annual.cfo.sum() < 0), int(comparison.loc["Base case", "minimum_dscr"] < 1)],
        "Collections stress": [int(comparison.loc["Working capital crisis", "funding_shortfall"] > 0),
                               int(forecast(opening, crisis).cfo.sum() < 0),
                               int(comparison.loc["Working capital crisis", "minimum_dscr"] < 1)],
    }, index=["Reserve breach", "Negative operating cash", "DSCR below 1.0×"])
    st.plotly_chart(px.imshow(flags, zmin=0, zmax=1, color_continuous_scale=[TEAL, RED],
                              title="Risk heatmap · 1 indicates the defined trigger"), width="stretch")
    if mc:
        fan_chart(mc["result"]["fan"], c.unit, mc["reserve"])
    tornado_chart(tornado(opening, crisis, 12), c.unit)
    st.subheader("Management actions under collections stress")
    recommendation_panel(recommendations(opening, crisis, 12), c.unit)


def profiles(c):
    choice = st.selectbox("Profile to manage", [None, *c.profiles],
                          format_func=lambda key: c.profiles[key]["name"] +
                          (" (archived)" if c.profiles[key].get("archived") else "") if key else "New profile")
    body = c.profiles.get(choice, PROFILE_DEFAULT)
    with st.form(f"profile:{choice}"):
        cols = st.columns(2)
        updated = {}
        labels = {"name": "Business name", "industry": "Industry", "business_model": "Business model",
                  "year": "Financial year", "employees": "Employees", "categories": "Revenue categories",
                  "customer": "Largest customer share (%)", "supplier": "Largest supplier share (%)",
                  "credit": "Credit policies", "facilities": "Borrowing facilities", "reserve": "Minimum cash (INR)"}
        for index, (field, label) in enumerate(labels.items()):
            with cols[index % 2]:
                value = body[field]
                if isinstance(value, str):
                    updated[field] = st.text_input(label, value)
                else:
                    updated[field] = st.number_input(label, min_value=0. if isinstance(value, float) else 0,
                                                     max_value=100. if field in {"customer", "supplier"} else None,
                                                     value=value)
        updated["archived"] = st.checkbox("Archive profile", body.get("archived", False)) if choice else False
        if st.form_submit_button("Save profile", type="primary"):
            if not updated["name"].strip():
                st.error("Enter a business name.")
            else:
                c.store.save(updated, choice)
                st.rerun()
    if choice:
        contents = {"profile": body} | {kind: c.store.records(choice, kind)
                    for kind in ("dataset", "scenario", "configuration", "history", "benchmark", "analysis")}
        st.download_button("Export profile and records", json.dumps(contents, indent=2, ensure_ascii=False),
                           file_name="business-profile.json", mime="application/json")
        with st.expander("Delete profile"):
            if st.checkbox("Permanently delete this profile and its stored records", key=f"delete:{choice}"):
                if st.button("Delete profile", key=f"confirm:{choice}"):
                    c.store.delete(choice)
                    for key in list(st.session_state):
                        if key.startswith(f"profile_{choice}:"):
                            del st.session_state[key]
                    st.rerun()


def data_import(c, guided=False):
    from .report import workbook

    kind = LEDGER_KIND if guided else st.selectbox("Dataset type", list(SCHEMAS))
    columns = SCHEMAS[kind]
    empty = pd.DataFrame(columns=columns)
    col1, col2 = st.columns(2)
    schemas = {kind: columns} if guided else SCHEMAS
    col1.download_button("Download Excel template" if guided else "Download Excel templates",
                         workbook({label: pd.DataFrame(columns=fields) for label, fields in schemas.items()}),
                         file_name="BusinessTwin-templates.xlsx")
    col2.download_button("Download selected CSV template", empty.to_csv(index=False), file_name="template.csv")
    if c.key is None:
        st.info("Create and select a business profile to persist imported or manually entered data.")
        st.dataframe(sample(c.industry))
        return
    if c.records("dataset"):
        with st.expander("Stored datasets"):
            selected = st.selectbox("Stored dataset", list(c.records("dataset")))
            item = c.records("dataset")[selected]
            st.caption(item["origin"])
            table(pd.DataFrame(item["rows"]), c.unit)
    methods = ["Upload", "Manual entry"] if guided else ["Upload", "Manual entry", "Fictional history", "Combine statements"]
    method = st.radio("Entry method", methods, horizontal=True)
    origin = st.selectbox("Data provenance", ["Actual", "Estimated", "Assumed"]) if method in ("Upload", "Manual entry") else "Fictional"
    scale = UNITS[st.selectbox("Source unit", list(UNITS))] if method in ("Upload", "Manual entry") else 1
    if method == "Fictional history":
        kind = LEDGER_KIND
        raw = sample(st.selectbox("Fictional dataset", list(SAMPLES)))
    elif method == "Combine statements":
        kind = LEDGER_KIND
        datasets = c.records("dataset")
        sources = ["Profit and loss", "Balance sheet", "Cash flow", "Loan schedules", "Capital expenditure"]
        if any(name not in datasets for name in sources):
            st.info("Import profit and loss, balance sheet, cash flow, loan schedules and capital expenditure first.")
            return
        parts = [pd.DataFrame(datasets[name]["rows"]).set_index("period") for name in sources]
        cashflow = parts[2].drop(columns="cash")
        balance_amounts = parts[2].cash.reindex(parts[1].index)
        if not np.allclose(balance_amounts, parts[1].cash, rtol=0, atol=.05):
            raise ValueError("Closing cash in the balance sheet and cash flow differs.")
        loans = parts[3][["principal", "draw"]].groupby(level=0).sum()
        capex = parts[4][["capex"]].groupby(level=0).sum()
        raw = pd.concat([parts[0], parts[1], cashflow, loans, capex], axis=1).reset_index()
        origin = "Combined (" + ", ".join(sorted({datasets[name]["origin"] for name in sources})) + ")"
    elif method == "Manual entry":
        raw = st.data_editor(empty, num_rows="dynamic", key=f"{c.scope}:{kind}:manual")
    else:
        upload = st.file_uploader("Upload an .xlsx or .csv file", type=["xlsx", "csv"])
        if not upload:
            return
        try:
            sheet = st.text_input("Excel worksheet name (blank for first sheet)") if upload.name.endswith(".xlsx") else ""
            loaded = read_file(upload, sheet.strip() or 0)
        except Exception:
            st.error("Unable to read this file. Check the file type, size and worksheet name.")
            return
        selected = {}
        with st.expander("Map source columns", expanded=True):
            cells = st.columns(3)
            choices = ["(select column)", *loaded.columns]
            for index, name in enumerate(columns):
                selected[name] = cells[index % 3].selectbox(name, choices,
                    index=choices.index(name) if name in choices else 0, key=f"map:{kind}:{name}")
        if "(select column)" in selected.values() or len(set(selected.values())) != len(selected):
            st.info("Map each required field to a different source column.")
            return
        raw = loaded[list(selected.values())].set_axis(columns, axis=1)
    st.dataframe(raw.head(10), width="stretch")
    if st.button("Validate and save dataset", type="primary"):
        result = validate(raw, kind, scale)
        c.record("dataset", kind, {"origin": origin, "rows": result.to_dict("records")})
        if kind == LEDGER_KIND:
            c.record("configuration", "Forecast assumptions", None)
            c.record("analysis", "Latest", None)
            c.put("guided_step", 0)
            for name in ("comparison", "mc", "stress", "opt", "cfo", "approved_decision"):
                c.put(name, None)
        st.success(f"Saved {len(result)} validated records.")


def health_page(c):
    history, origin = c.history()
    st.caption(f"{origin} · trailing {min(12, len(history))} months")
    metrics = health(history, c.profile)
    for i, row in metrics.iterrows():
        value = row.Value
        style = row.Unit
        metrics.loc[i, "Reading"] = ("Unavailable" if not np.isfinite(value) else
            f"{value:.1%}" if style == "%" else indian(value, c.unit) if style == "INR" else f"{value:.2f} {style}")
    st.dataframe(metrics[["Indicator", "Reading", "Formula and source"]], hide_index=True)
    st.caption("The current portion of debt uses the latest period’s principal repayments as a proxy. "
               "Capital employed uses opening and closing balances where available.")
    with st.expander("Historical source ledger"):
        table(history, c.unit)


def twin(c):
    history, origin = c.history()
    opening, defaults = calibrated(c, history, c.profile)
    config = c.records("configuration").get("Forecast assumptions")
    source = Assumptions.model_validate(config) if config else defaults
    st.caption(f"Opening balances from {origin.lower()} · {history.period.iloc[-1]}")
    months = horizon("twin_horizon")
    with st.expander("Review and confirm forecast assumptions", expanded=not config):
        st.caption("Default interest, depreciation and tax rates are assumptions. Principal starts at the latest historical payment.")
        with st.form(f"{c.scope}:base:{bool(config)}"):
            edits = inputs(source, BASE_FIELDS, f"{c.scope}:base:{bool(config)}")
            if st.form_submit_button("Save forecast assumptions", type="primary"):
                c.record("configuration", "Forecast assumptions", change(source, **edits).model_dump())
                st.rerun()
    frame = forecast(opening, source, months)
    frame["Period"] = pd.period_range(pd.Period(history.period.iloc[-1], freq="M") + 1,
                                      periods=months, freq="M").astype(str)
    numeric_cards(c, summary(frame, source.reserve))
    chart(frame, "Period", ["cash", "cfo"], c.unit, "Projected cash balance and operating cash flow")
    tabs = st.tabs(["Profit and loss", "Balance sheet", "Cash flow"])
    for tab, columns in zip(tabs, [
            ["revenue", "materials", "payroll", "opex", "ebitda", "depreciation", "ebit", "interest", "tax", "profit"],
            ["cash", "receivables", "inventory", "net_ppe", "assets", "payables", "debt", "equity", "liabilities_equity"],
            ["opening_cash", "profit", "depreciation", "wc_change", "cfo", "cfi", "cff", "cash"]]):
        with tab:
            table(frame[["Period", *columns]], c.unit)
    if not np.allclose(frame.assets, frame.liabilities_equity, rtol=0, atol=.05):
        st.error("Projection reconciliation failed.")
    else:
        st.caption("Projected assets reconcile to liabilities and equity. A negative cash balance represents unfunded cash demand.")





def public_research():
    st.subheader("Search public sources with Gemini")
    with st.form("public_market_search", clear_on_submit=True):
        cols = st.columns(2)
        industry = cols[0].text_input("Industry or subsector", placeholder="Automotive components", max_chars=150)
        market = cols[1].text_input("Market or geography", "India", max_chars=120)
        competitors = st.text_input("Public competitors (optional)", placeholder="Names separated by commas",
                                    max_chars=300)
        st.caption("Send public research terms only. Gemini search may use paid quota.")
        consent = st.checkbox("Send these public research fields to Gemini and Google Search")
        submitted = st.form_submit_button("Search public sources")
    if not submitted:
        return
    try:
        with st.spinner("Searching public filings and industry sources…"):
            response = search_market(industry, market, competitors, consent)
    except ValueError as error:
        st.error(str(error))
        return
    st.caption("Gemini research · open the original sources to check figures, dates and comparability.")
    st.text(response.text)
    benchmark_table([{"Publisher": title, "Source": url} for title, url in response.sources])
    for suggestion in response.suggestions:
        st.html(suggestion)


def benchmark_rows(record, scenario):
    rows = []
    for source in record["benchmarks"]:
        item = Benchmark.model_validate(source)
        metric = METRICS[item.metric]
        applied = record["assumptions"][item.metric] * metric.scale
        rows.append({
            "Scenario": scenario, "Metric": metric.label, "Entity": item.entity,
            "Period": item.period, "Evidence": item.evidence_type, "Unit": metric.unit,
            "Lower": item.low, "Upper": item.high, "Applied": applied,
            "Source": str(item.source), "Comparability": item.comparability,
            "Rationale": record["benchmark_rationale"],
        })
    return rows


def benchmark_table(rows):
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                 column_config={"Source": st.column_config.LinkColumn("Source", display_text="Open source")})


def benchmarks(c):
    public_research()
    st.subheader("Build a benchmark scenario")
    st.caption("Open the original reports and enter comparable figures. Price and product mix can make "
               "published revenue growth unsuitable for the model’s volume growth input.")
    metric_key = st.selectbox("Forecast metric", list(METRICS), format_func=lambda key: METRICS[key].label)
    metric = METRICS[metric_key]
    with st.form(f"{c.scope}:benchmark:{metric_key}"):
        cols = st.columns(3)
        entity = cols[0].text_input("Industry, competitor or lender", max_chars=120)
        period = cols[1].text_input("Source period", placeholder="FY 2025–26", max_chars=80)
        evidence_type = cols[2].selectbox("Evidence type", EVIDENCE_TYPES)
        low = cols[0].number_input(f"Observed value or lower end ({metric.unit})", value=None,
                                   min_value=metric.minimum, max_value=metric.maximum)
        high = cols[1].number_input(f"Upper end ({metric.unit}, optional)", value=None,
                                    min_value=metric.minimum, max_value=metric.maximum)
        url = st.text_input("Original source URL")
        note = st.text_input("Metric definition and comparability", max_chars=500,
                             placeholder="E.g. trade receivables / annual sales × 365. Larger listed peer.")
        if st.form_submit_button("Record verified benchmark"):
            try:
                item = Benchmark(metric=metric_key, entity=entity, period=period, evidence_type=evidence_type,
                                 low=low, high=low if high is None else high, source=url, comparability=note)
                name = f"{metric.label} · {item.entity} · {item.period} · {item.evidence_type}"
                c.record("benchmark", name, item.model_dump(mode="json"))
                st.success("Benchmark recorded for this business.")
            except ValueError as error:
                st.error(str(error))
    observations = {name: Benchmark.model_validate(body) for name, body in c.records("benchmark").items()}
    if not observations:
        return
    try:
        opening, base = c.model()
    except ValueError as error:
        st.info(str(error))
        return
    rows = []
    for item in observations.values():
        metric = METRICS[item.metric]
        current = getattr(base, item.metric) * metric.scale
        rows.append({
            "Metric": metric.label, "Entity": item.entity, "Period": item.period,
            "Evidence": item.evidence_type, "Unit": metric.unit, "Base assumption": current,
            "Benchmark low": item.low, "Benchmark high": item.high,
            "Low less base": item.low - current, "High less base": item.high - current,
            "Source": str(item.source), "Comparability": item.comparability,
        })
    benchmark_table(rows)
    st.caption("Differences for percentage metrics are percentage points.")
    chosen = st.multiselect("Evidence to use (one entry per metric)", list(observations), key=f"{c.scope}:benchmarks_used")
    selected = [observations[name] for name in chosen]
    if len({item.metric for item in selected}) != len(selected):
        st.warning("Select only one benchmark for each forecast metric.")
        return
    if not selected:
        return
    with st.form(f"{c.scope}:benchmark_scenario"):
        values = {}
        for name, item in zip(chosen, selected):
            metric = METRICS[item.metric]
            label = f"Scenario {metric.label.lower()} ({metric.unit})"
            values[item.metric] = st.number_input(label, min_value=metric.minimum, max_value=metric.maximum,
                                                  value=item.low if item.low == item.high else None,
                                                  key=f"{c.scope}:use:{name}")
        rationale = st.text_input("Why these values fit this business", max_chars=500)
        scenario_name = st.text_input("Benchmark scenario name", max_chars=80)
        months = horizon(f"{c.scope}:benchmark_horizon")
        if st.form_submit_button("Save and compare benchmark scenario", type="primary"):
            try:
                name = scenario_name.strip()
                if not name or name in c.records("scenario"):
                    raise ValueError("Enter a new scenario name.")
                record = benchmark_scenario(base, selected, values, rationale)
                c.record("scenario", name, record)
                c.put("last_benchmark_scenario", (name, months))
                st.success(f"Saved benchmark scenario {name}.")
            except ValueError as error:
                st.error(str(error))
    recent = c.get("last_benchmark_scenario")
    if recent:
        name, months = recent
        record = c.records("scenario").get(name)
        if record and record.get("benchmarks"):
            st.subheader("Projection comparison")
            show_comparison(c, opening, {"Base case": base, f"Saved · {name}": saved_assumptions(record)}, months)


def scenarios(c):
    opening, base = c.model()
    months = horizon("scenario_horizon")
    custom, language = st.tabs(["Scenario controls", "Natural-language decision"])
    with custom:
        name, prefilled = assumptions_choice(c, base, f"{c.scope}:scenario")
        with st.expander("Change scenario assumptions", expanded=True):
            values = inputs(prefilled, SCENARIO_FIELDS, f"{c.scope}:scenario:{name}")
        scenario = change(prefilled, **values)
        left, right = st.columns([3, 1])
        custom_name = left.text_input("Save or duplicate under a new name", key=f"{c.scope}:scenario_name")
        if right.button("Save scenario", type="primary") and custom_name.strip():
            c.record("scenario", custom_name.strip(), scenario.model_dump())
            st.success("Scenario saved.")
        other = c.records("scenario")
        compare_names = st.multiselect("Include saved alternatives", list(other))
        options = {"Base case": base, "Current scenario": scenario} | {
            f"Saved · {key}": saved_assumptions(other[key]) for key in compare_names}
        show_comparison(c, opening, options, months)
        if st.button("Record decision"):
            persist_decision(c, custom_name.strip() or name, opening, scenario, months)
    with language:
        natural_decision(c, opening, base, months)


def show_comparison(c, opening, options, months):
    outcomes = compare(opening, options, months)
    table(outcomes, c.unit)
    frames = {name: forecast(opening, a, months) for name, a in options.items()}
    chart(pd.DataFrame({"month": range(1, months + 1)} | {name: value.cash for name, value in frames.items()}),
          "month", list(options), c.unit, "Projected monthly cash by scenario")
    for name, frame in frames.items():
        breach = outcomes.loc[name, "first_breach"]
        if pd.notna(breach):
            st.warning(f"{name} first falls below its cash reserve in month {int(breach)}.")
    c.put("comparison", outcomes)


def persist_decision(c, name, opening, scenario, months):
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    outcome = summary(forecast(opening, scenario, months), scenario.reserve)
    clean = {field: (None if isinstance(v, (float, np.floating)) and not np.isfinite(v)
                     else v.item() if isinstance(v, np.generic) else v) for field, v in outcome.items()}
    c.record("history", now, {"name": name, "months": months, "inputs": scenario.model_dump(),
                              "outputs": clean, "recommendations": recommendations(opening, scenario, months)})
    st.success("Decision recorded.")


def natural_decision(c, opening, base, months):
    provider = st.selectbox("Interpretation method", PROVIDERS, key="decision_provider")
    text = st.text_area("Describe the decision",
        placeholder="Open a branch with investment of Rs. 30 lakh, hire five employees at Rs. 40,000 per month each, with additional monthly sales of Rs. 10 lakh after three months.")
    consent = st.checkbox("I authorise sending this decision text to Gemini", key="decision_consent") if provider == "Gemini" else False
    if st.button("Extract assumptions"):
        decision = extract(provider, text, consent)
        c.put("extraction", (decision, provider, text))
        c.put("extraction_revision", c.get("extraction_revision", 0) + 1)
    saved = c.get("extraction")
    use_saved = saved and saved[1:] == (provider, text)
    decision = saved[0] if use_saved else Decision()
    missing = [field for field, value in decision.model_dump().items() if value is None]
    if use_saved:
        st.caption(f"Extracted by {provider}. Review timing, funding and associated costs before approval.")
        st.json(decision.model_dump(exclude_none=True), expanded=False)
    st.write("Select the fields to apply. Unselected fields retain the reviewed base assumptions.")
    with st.form(f"{c.scope}:decision:{c.get('extraction_revision', 0)}:{bool(use_saved)}"):
        selected = st.multiselect("Decision fields", list(Decision.model_fields),
                                  default=[name for name in Decision.model_fields if name not in missing])
        if use_saved and missing:
            st.caption("Missing from extraction · " + ", ".join(missing))
        values = inputs(decision, list(Decision.model_fields), f"{c.scope}:decision_inputs:{c.get('extraction_revision', 0)}:{bool(use_saved)}")
        confirmed = st.checkbox("I reviewed the selected changes and the unchanged base inputs.")
        if st.form_submit_button("Approve and run decision", type="primary"):
            if not confirmed or not selected:
                st.warning("Select inputs and confirm the reviewed assumptions.")
            else:
                proposed = change(base, **{field: values[field] for field in selected})
                c.put("approved_decision", (proposed, months))
                persist_decision(c, "Approved natural-language or manual decision", opening, proposed, months)
    approved = c.get("approved_decision")
    if approved:
        proposed, approved_months = approved
        show_comparison(c, opening, {"Base case": base, "Approved decision": proposed}, approved_months)
        recommendation_panel(recommendations(opening, proposed, approved_months), c.unit)



def monte_carlo(c):
    opening, base = c.model()
    name, a = assumptions_choice(c, base, f"{c.scope}:mc_basis")
    months = horizon("mc_horizon")
    with st.form(f"{c.scope}:monte"):
        cols = st.columns(3)
        runs = cols[0].selectbox("Runs", [1000, 5000, 10000])
        seed = cols[1].number_input("Random seed", min_value=0, max_value=2**32-1, value=42)
        dscr = cols[2].number_input("DSCR threshold", min_value=0., value=1.25)
        st.caption("Path-level truncated normals. Growth, margin and rates use percentage-point spreads. Expenses use a percentage of their base value.")
        deviations = {}
        for index, (field, (default, _, _)) in enumerate(DRIVERS.items()):
            scale_label = {"debtor_days": "days", "capex": "INR"}.get(field, "%")
            multiplier = 100 if scale_label == "%" else 1
            deviations[field] = cols[index % 3].number_input(
                f"{field.replace('_', ' ').title()} spread ({scale_label})",
                min_value=0., value=default * multiplier) / multiplier
        correlation = pd.DataFrame(np.eye(len(DRIVERS)), index=list(DRIVERS), columns=list(DRIVERS))
        with st.expander("Driver correlation matrix"):
            st.caption("Enter both mirrored cells for each correlation. Leave diagonal entries at 1.")
            matrix = st.data_editor(correlation, key=f"{c.scope}:correlation")
        if st.form_submit_button("Run simulation", type="primary"):
            with st.spinner(f"Evaluating {runs:,} projected paths…"):
                result = simulate(opening, a, months, runs, int(seed), deviations, matrix.values, dscr)
            c.put("mc", dict(name=name, months=months, runs=runs, seed=int(seed), reserve=a.reserve,
                             deviations=deviations, correlation=matrix.values.tolist(), dscr_floor=dscr,
                             assumptions=a.model_dump(), opening=opening.model_dump(), result=result))
    stored = c.get("mc")
    if not stored:
        return
    result = stored["result"]
    st.caption(f"{stored['name']} · {stored['months']} months · {stored['runs']:,} paths · seed {stored['seed']}")
    st.info("Estimated probabilities depend on the selected distributions and correlations. They have not been independently validated.")
    cards([
        ("Reserve breach", f"{result['probability']:.1%}", "Any monthly cash balance below reserve"),
        ("Operating loss", f"{result['loss']:.1%}", "Any month with negative EBIT"),
        ("DSCR breach", "—" if result["dscr"] is None else f"{result['dscr']:.1%}", "Any debt service month below the selected threshold"),
        ("Expected closing cash", indian(result["expected_cash"], c.unit), "Arithmetic mean of all simulated paths"),
    ])
    fan_chart(result["fan"], c.unit, stored["reserve"])
    percentiles = mc_percentiles(result)
    table(percentiles, c.unit)
    metric = st.selectbox("Distribution", ["closing", "profit", "operating_cf"],
                           format_func=lambda key: {"closing": "Closing cash", "profit": "Cumulative profit",
                                                    "operating_cf": "Cumulative operating cash flow"}[key])
    fig = px.histogram(x=result[metric] / UNITS[c.unit], nbins=45, color_discrete_sequence=[TEAL])
    fig.update_layout(xaxis_title=c.unit, yaxis_title="Paths")
    st.plotly_chart(fig, width="stretch")
    if result["sensitivity"]:
        sensitivity = pd.Series(result["sensitivity"], name="Rank correlation").sort_values()
        st.plotly_chart(px.bar(sensitivity, orientation="h", title="Rank correlation with closing cash"), width="stretch")


def mc_percentiles(result):
    return pd.DataFrame({"Percentile": [5, 25, 50, 75, 95]} | {
        field: np.percentile(result[field], [5, 25, 50, 75, 95]) for field in ("closing", "profit", "operating_cf")})


def reverse_stress(c):
    opening, base = c.model()
    name, a = assumptions_choice(c, base, f"{c.scope}:stress_basis")
    months = horizon("stress_horizon")
    failure = st.selectbox("Failure condition", FAILURES)
    threshold = (st.number_input("DSCR threshold", min_value=0., value=1.25) if failure == "DSCR breach" else
                 st.number_input("Borrowing limit (INR)", min_value=0., value=5_000_000.) if failure == "Borrowing limit" else 0.)
    shocks = st.multiselect("Stress drivers", list(STRESSES), default=["Additional debtor days"])
    max_values = {"Sales decline": (.90, "%"), "Additional debtor days": (180., "days"),
                  "Operating cost increase": (a.opex * 2, "INR/month"), "Interest rate increase": (.50, "percentage points"),
                  "Capital expenditure increase": (10_000_000., "INR")}
    weights = {}
    for label in shocks:
        value, unit = max_values[label]
        factor = 100 if unit in {"%", "percentage points"} else 1
        weights[label] = st.number_input(f"Maximum {label.lower()} ({unit})", min_value=0.,
                                        value=value * factor, max_value=100. if unit == "%" else None) / factor
    if st.button("Find breaking point", type="primary"):
        if not weights or not any(weights.values()):
            st.warning("Select a driver and a positive search range.")
        else:
            with st.spinner("Searching for the first breach…"):
                outcome = stress(opening, a, months, weights, failure, threshold)
            c.put("stress", outcome | {"scenario": name, "failure": failure, "months": months, "ranges": weights,
                                      "threshold": threshold, "assumptions": a.model_dump(),
                                      "opening": opening.model_dump()})
    result = c.get("stress")
    if result:
        st.subheader(result["status"])
        st.caption(f"{result['scenario']} · {result['failure']} · {result['months']} months")
        if result["base_margin"] is not None:
            cushion = result["base_margin"]
            st.metric("Base safety margin", f"{cushion:.2f}×" if result["failure"] == "DSCR breach" else indian(cushion, c.unit))
        if result.get("shocks"):
            for name, value in result["shocks"].items():
                unit = max_values[name][1]
                formatted = (f"{value*100:.2f} {unit}" if unit in {"%", "percentage points"} else
                             f"{value:.2f} days" if unit == "days" else indian(value, c.unit))
                st.write(f"**{name}**  {formatted}")
        st.caption("Selected shocks increase together in the specified proportions. The search uses a 1% grid and refines the first detected crossing.")


def optimiser(c):
    opening, base = c.model()
    name, a = assumptions_choice(c, base, f"{c.scope}:opt_basis")
    months = horizon("opt_horizon")
    with st.form(f"{c.scope}:optimise:{name}"):
        cols = st.columns(3)
        defaults = (30., 15., a.opex * .15, .08, 15., a.capex, 3_000_000.)
        limits = [cols[i % 3].number_input(f"Maximum · {label}", min_value=0., value=float(default))
                  for i, (label, default) in enumerate(zip(ACTIONS, defaults))]
        target = st.number_input("Minimum cash reserve (INR)", min_value=0., value=a.reserve)
        dscr = st.number_input("Minimum DSCR", min_value=0., value=1.25)
        objective = st.selectbox("Objective", ["Minimise additional funding", "Improve profitability"])
        if st.form_submit_button("Find feasible actions", type="primary"):
            with st.spinner("Checking candidate actions against monthly constraints…"):
                result = optimise(opening, change(a, reserve=target), months, limits, dscr, objective)
            c.put("opt", {"result": result, "basis": name, "months": months, "target": target, "dscr": dscr})
    stored = c.get("opt")
    if not stored:
        return
    st.caption(f"{stored['basis']} · {stored['months']} months · DSCR target {stored['dscr']:.2f}×")
    result = stored["result"]
    if result is None:
        st.warning("No feasible plan was found within the supplied limits and solver search.")
        return
    st.caption("The candidate passes the monthly cash and applicable DSCR constraints. Outcomes depend on customer, supplier and lender acceptance.")
    if not result["solver_converged"]:
        st.info("The solver returned a feasible candidate without converging to an optimum.")
    st.dataframe(pd.DataFrame(result["actions"].items(), columns=["Action", "Recommended change"]), hide_index=True)
    numeric_cards(c, summary(result["frame"], result["assumptions"].reserve))
    chart(result["frame"], "month", ["cash", "profit"], c.unit, "Projected cash and profit with actions")
    if st.button("Record this plan"):
        persist_decision(c, "Optimised management plan", opening, result["assumptions"], stored["months"])


def cfo(c):
    opening, base = c.model()
    name, a = assumptions_choice(c, base, f"{c.scope}:cfo_basis")
    months = horizon("cfo_horizon")
    question = st.text_area("Management question", "What should management prioritise to improve cash flow?")
    provider = st.selectbox("Analysis method", PROVIDERS, key="cfo_provider")
    consent = st.checkbox("I authorise sending the question and selected financial metrics to Gemini",
                          key="cfo_consent") if provider == "Gemini" else False
    frame = forecast(opening, a, months)
    outcome = summary(frame, a.reserve)
    actions = recommendations(opening, a, months)
    factors = tornado(opening, a, months)
    drivers = abs(factors[["Low impact", "High impact"]]).max(axis=1)
    evidence = {"Scenario": name, "Sales": indian(outcome["revenue"], c.unit),
                "EBITDA": indian(outcome["ebitda"], c.unit), "Profit": indian(outcome["profit"], c.unit),
                "Minimum cash": indian(outcome["minimum_cash"], c.unit),
                "Shortfall": indian(outcome["funding_shortfall"], c.unit),
                "Minimum DSCR": f"{outcome['minimum_dscr']:.2f}×" if np.isfinite(outcome["minimum_dscr"]) else "Unavailable",
                "Largest tested sensitivity": factors.loc[drivers.idxmax(), "Driver"].replace("_", " "),
                "First reserve breach": str(outcome["first_breach"]) if outcome["first_breach"] else "No breach"}
    mc = c.get("mc")
    if mc and mc["months"] == months and mc["assumptions"] == a.model_dump():
        evidence["Monte Carlo reserve breach estimate"] = f"{mc['result']['probability']:.1%}"
    if st.button("Analyse", type="primary"):
        if provider == "Offline rules":
            text = question.lower()
            weights = {
                "profit": ["EBITDA", "Profit", "Sales"],
                "borrow": ["Minimum DSCR", "Shortfall", "Minimum cash"],
                "expand": ["Minimum cash", "Minimum DSCR", "Profit"],
                "variable": ["Largest tested sensitivity", "Minimum cash"],
            }
            ordered = next((keys for word, keys in weights.items() if word in text), list(evidence))
            selected = [evidence_key for evidence_key in dict.fromkeys(ordered + list(evidence))]
            priorities = [action for action in actions]
            heading = "Deterministic CFO analysis"
        else:
            with st.spinner(f"Selecting model evidence with {provider}…"):
                selection = cfo_selection(provider, question, evidence, actions, consent)
            selected = list(dict.fromkeys(selection.evidence_order + list(evidence)))
            priorities = [actions[i] for i in dict.fromkeys(selection.option_order)] or actions
            heading = f"{provider} selected the evidence and priorities"
        c.put("cfo", (heading, [(key, evidence[key]) for key in selected], priorities, name, months))
    stored = c.get("cfo")
    if stored:
        heading, facts, priorities, basis, length = stored
        st.subheader(heading)
        st.caption(f"{basis} · {length} months · figures supplied by the accounting engine")
        st.dataframe(pd.DataFrame(facts, columns=["Evidence", "Model reading"]), hide_index=True)
        recommendation_panel(priorities, c.unit)
    with st.expander("Decision history"):
        for date, record in reversed(list(c.records("history").items())):
            st.write(f"**{record['name']}**  {date[:10]}")
            st.json(record, expanded=False)


def review_screen(c, review):
    from hashlib import sha256
    import plotly.graph_objects as go

    run = review.run
    st.caption(f"{run.business} · {review.basis} · {run.source}")
    st.subheader("Decision requested")
    st.write(review.decision())
    outcome = review.outcome
    cards([
        ("Projected net profit", indian(outcome["profit"], c.unit), run.name),
        ("Lowest projected cash", indian(outcome["minimum_cash"], c.unit), run.name),
        ("Largest reserve gap", indian(outcome["funding_shortfall"], c.unit), run.name),
    ], columns=3)
    st.subheader("What the results mean")
    statements = review.interpretation(c.unit)
    st.write(statements[0])
    if outcome["first_breach"]:
        st.warning(statements[1])
    else:
        st.success(statements[1])
    for sentence in statements[2:]:
        st.write(sentence)
    fig = go.Figure()
    styles = {BASE_CASE: (TEAL, "solid"), run.name: (RED, "dash"), RECOVERY_CASE: (GREEN, "dashdot")}
    axis = review.periods.to_timestamp()
    for name, frame in review.frames.items():
        color, dash = styles[name]
        fig.add_scatter(x=axis, y=frame.cash / UNITS[c.unit], name=name,
                        mode="lines", line=dict(color=color, dash=dash, width=3))
    fig.add_scatter(x=[axis[0], axis[-1]], y=[run.scenario.reserve / UNITS[c.unit]] * 2, name="Cash reserve",
                    mode="lines", line=dict(color=SLATE, dash="dot"))
    fig.update_layout(title="Projected month-end cash", yaxis_title=c.unit, legend_title_text="",
                      legend=dict(orientation="h", y=-.2), margin=dict(l=18, r=18, t=55, b=60),
                      font=dict(family="Inter, sans-serif", color=NAVY), paper_bgcolor="white",
                      plot_bgcolor="white", yaxis=dict(gridcolor="#E6EDF2"))
    st.plotly_chart(fig, width="stretch")
    with st.expander("Compare the numbers"):
        frames = review.comparison()[["revenue", "profit", "minimum_cash", "funding_shortfall"]].rename(
            columns={"revenue": "Revenue", "profit": "Net profit", "minimum_cash": "Minimum cash",
                     "funding_shortfall": "Reserve gap"})
        st.dataframe(frames.map(lambda value: indian(value, c.unit)), width="stretch")
    st.subheader("Recommended next steps")
    st.caption("Review the suggested owners and timing before exporting the brief.")
    run_key = sha256(run.model_dump_json().encode()).hexdigest()[:16]
    actions = st.data_editor(pd.DataFrame(review.actions(c.unit)), hide_index=True, width="stretch",
                             disabled=["Action", "Evidence or trigger"],
                             key=f"{c.scope}:actions:{run_key}:{c.unit}")
    review.action_plan = actions.fillna("").to_dict("records")


def report_downloads(c, review, title, brand, benchmark_names=()):
    from .report import report

    run = review.run
    tables = {
        "Sensitivity to cash": tornado(run.opening, run.scenario, run.months),
    }
    history, origin = c.history()
    if str(history.period.iloc[-1]) == run.as_of and origin == run.source:
        opening, _ = calibrated(c, history, c.profile)
        if opening == run.opening:
            tables["Financial health assessment"] = health(history, c.profile)
    if benchmark_names:
        saved = c.records("scenario")
        options = {name: saved_assumptions(saved[name]) for name in benchmark_names}
        tables["Other reviewed benchmarks"] = compare(run.opening, options, run.months).reset_index(names="Scenario")
        tables["Reviewed benchmark sources"] = pd.DataFrame([
            row for name in benchmark_names for row in benchmark_rows(saved[name], name)])
    mc, reverse = c.get("mc"), c.get("stress")
    if review.matches(mc):
        result = mc["result"]
        tables["Monte Carlo results"] = pd.DataFrame([
            ("Simulations", mc["runs"]), ("Seed", mc["seed"]),
            ("Reserve breach probability", f"{result['probability']:.1%}"),
            ("Operating loss probability", f"{result['loss']:.1%}"),
            ("Expected closing cash", indian(result["expected_cash"], c.unit)),
        ], columns=["Measure", "Result"])
        tables["Monte Carlo percentiles"] = mc_percentiles(result)
    if review.matches(reverse):
        tables["Reverse stress findings"] = pd.DataFrame([
            (label, str(reverse[key])) for label, key in (
                ("Failure condition", "failure"), ("Result", "status"), ("Threshold", "threshold"), ("Shocks", "shocks"))
            if key in reverse
        ], columns=["Measure", "Result"])
    st.caption("The brief and worksheets use the same forecast period and decision scenario. "
               "Risk tests appear when they match this scenario’s opening balances, assumptions and horizon.")
    for col, format_name in zip(st.columns(3), ["pdf", "docx", "xlsx"]):
        col.download_button(f"Download {format_name.upper()}",
                            report(format_name, title, brand, c.profile, run.base, review.frames[BASE_CASE],
                                   tables, review=review, unit=c.unit),
                            file_name=f"BusinessTwin-Decision-Brief.{format_name}")


def reports(c):
    opening, base = c.model()
    history, origin = c.history()
    recent = c.records("analysis").get("Latest")
    modes = ["Latest guided analysis", "Choose a decision scenario"] if recent else ["Choose a decision scenario"]
    mode = st.radio("Report basis", modes, horizontal=True)
    if mode == "Latest guided analysis":
        run = AnalysisRun.model_validate(recent)
    else:
        months = horizon("report_horizon")
        options = presets(base, c.profile["customer"] / 100)
        options.update({f"Saved · {name}": saved_assumptions(body) for name, body in c.records("scenario").items()})
        case = st.selectbox("Decision scenario", list(options), index=list(options).index("Working capital crisis"))
        scenario = options[case]
        recovery = (change(scenario, debtor_days=max(0., scenario.debtor_days - 30))
                    if case == "Working capital crisis" else None)
        run = AnalysisRun(name=case if case != BASE_CASE else "Base projection review",
                          business=c.profile["name"], as_of=history.period.iloc[-1], source=origin,
                          months=months, opening=opening, base=base, scenario=scenario, recovery=recovery)
    reviewed = {name: record for name, record in c.records("scenario").items() if record.get("benchmarks")}
    selected = run.name.removeprefix("Saved · ")
    names = st.multiselect("Include benchmark scenarios and their sources", list(reviewed),
                           default=[selected] if selected in reviewed else []) if reviewed else []
    title = st.text_input("Report title", "BusinessTwin Decision Brief", max_chars=120)
    brand = st.text_input("CA firm or team name", c.profile["name"], max_chars=100)
    review = run.review()
    review_screen(c, review)
    report_downloads(c, review, title, brand, names)


def help_page(c):
    st.markdown("""
### Start with a sample

1. Select a fictional business in the sidebar. Review the historical performance.
2. Open **Digital Twin** to inspect assumptions and the three projected statements.
3. Select **Working capital crisis** in Scenario Simulator. Compare cash with the base case.
4. Use the same scenario in Monte Carlo, Reverse Stress Testing and Decision Optimiser.
5. Open AI Virtual CFO for options with modelled cash impact. Export a management report.

### Data and privacy

The application listens on the local machine and stores saved businesses in SQLite. Files and database
backups may contain confidential information. Profile deletion removes logical records from the live database.
Use the source-unit selector consistently within each import, and check validation before saving.
Gemini requires an explicit authorisation checkbox for the request. Ollama uses a configured local model.
Offline rules require neither provider.

### Research and forecast assumptions

In **Industry & Competitor Benchmarks**, use Gemini to locate public research, then review the
original sources and manually record comparable figures. Save a benchmark scenario to compare
projected earnings and cash with your base case. Independently reviewed benchmarks can be
recorded offline. The web search requires a Gemini API key and a model with Google Search access.

### Methodology

Forecasts model accrual earnings, working capital, financing and cash at monthly granularity.
Negative cash represents an unfunded requirement. Cash taxes, current debt and working capital days use
simplified planning conventions. Customer default represents lost future sales plus collections stress.
Report models and forecasts support planning decisions and require professional review before use.
""")
    st.caption("Setup instructions, detailed assumptions and known limitations are available in README.md and DECISIONS.md.")
