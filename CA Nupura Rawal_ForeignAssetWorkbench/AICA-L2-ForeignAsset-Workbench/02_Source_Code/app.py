"""ForeignAsset Workbench - Streamlit front end."""
import copy
import hashlib
import json

import pandas as pd
import streamlit as st

from fa_engine import Case, FxRates, MissingRateError, PriceBook, compute, load_rules
from fa_engine import ai, guide, ingest, mailer, prior, reports, tax
from fa_engine.config import APP_DIR
from fa_engine.prices import MissingPriceError

SAMPLES = APP_DIR.parent / "sample_data"
SAMPLE_NAMES = {"Arjun Rao - US stock grants (sample)": "arjun_rao",
                "Meera Iyer - UAE accounts (sample)": "meera_iyer",
                "Kabir Shah - small holder (sample)": "kabir_shah",
                "Neha Verma - fund, London flat, last year's return (sample)": "neha_verma"}
ACCOUNT_COLS = ["id", "table", "institution", "address", "zip", "country", "country_code", "currency",
                "account_no", "open_date", "status"]
PROPERTY_COLS = ["id", "address", "zip", "country", "country_code", "currency", "ownership", "acquisition_date",
                 "cost", "cost_inr", "use", "loan_interest_fy"]
TXN_TYPES = sorted(["opening_balance", "opening_lot", "vest", "espp_purchase", "buy", "sell", "dividend", "interest",
                    "rent", "property_tax", "loan_interest", "deposit", "withdrawal", "transfer_in", "transfer_out",
                    "fee", "account_closed"])
SECURITY_COLS = ["id", "name", "address", "zip", "nature", "country", "country_code"]

st.set_page_config(page_title="ForeignAsset Workbench", layout="wide")
ss = st.session_state


def load(profile, rows, price_book, returns=()):
    ss.profile, ss.rows, ss.prices = profile, rows, price_book
    ss.returns = list(returns)
    ss.version = ss.get("version", 0) + 1
    ss.pop("confirmed", None)


def blank_profile():
    return {"taxpayer": "New taxpayer", "residential_status": "ROR", "avg_tax_rate": "0.312",
            "accounts": [], "securities": [], "properties": []}


if "profile" not in ss:
    load(blank_profile(), [], PriceBook())

rules = load_rules()

# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("Settings")
    provider = st.selectbox("AI provider (optional)", ["Gemini", "Claude"])
    key = st.text_input("API key (optional)", type="password",
                        help="Blank = demo mode. The key is not saved by this app.")
    with st.expander("Why an API key, and why two providers?"):
        st.markdown("- **Key:** your password to the AI company's service. It is needed only to read your own PDF "
                    "statements (not the samples) and to reword the covering note.\n"
                    "- **No key:** samples, CSV and Excel files, every calculation, downloads and email still work.\n"
                    "- **Gemini or Claude:** two interchangeable readers. Use whichever your firm has an account with. "
                    "Each needs its own key.\n"
                    "- **AI never calculates.** All figures come from fixed Python rules.")
    model = st.text_input("Model", value=ai.DEFAULT_MODEL[provider])
    consent = st.checkbox("I may lawfully send this document to the AI provider", value=False) if key else False
    st.caption("AI mode sends the PDF to the provider. Use synthetic data, or client data only with consent "
               "and on a plan that does not train on it.")

    st.subheader("Exchange rates (online)")
    fx = FxRates(rules["fx"]["max_lookback_days"])
    currencies = sorted({str(r.get("currency") or "USD").upper() for r in ss.rows} - {"INR"}) or ["USD"]
    if st.button("Update SBI TT rates now"):
        for cur in currencies:
            try:
                n, latest = fx.refresh(cur, rules["fx"]["source_url"])
                st.success(f"{cur}: {n} days, latest {latest}")
            except Exception as exc:                      # network or source failure: keep the snapshot
                st.warning(f"{cur}: could not update ({exc}). The saved copy is still in use.")
    for cur in currencies:
        try:
            st.caption(f"{cur}: rates available up to {fx.latest_date(cur)}")
        except MissingRateError as exc:
            st.caption(str(exc))
    st.caption(rules["fx"]["source_note"])

    with st.expander("Positions that practitioners differ on"):
        options = {"peak_method": ["fc_peak_then_convert", "inr_daily_max"],
                   "gross_amount_rate": ["closing_date", "transaction_date"],
                   "proceeds_rate": ["closing_date", "transaction_date"],
                   "a2_balance_basis": ["total_account_value", "cash_only"],
                   "lot_method": ["fifo", "specified_lot_then_fifo"],
                   "espp_initial_value": ["fmv", "paid"],
                   "peak_includes_same_day_sales": [True, False]}
        for name, opts in options.items():
            rules["choices"][name] = st.selectbox(name, opts, index=opts.index(rules["choices"][name]))

st.title("ForeignAsset Workbench")
st.caption(f"Schedule FA, FSI and TR working for AY {rules['periods']['assessment_year']} "
           "(Schedule FA: 1 Jan - 31 Dec 2025). Draft output for review by a Chartered Accountant.")
tab_load, tab_review, tab_fa, tab_fsi, tab_bma, tab_prior, tab_out = st.tabs(
    ["1. Documents and tax rate", "2. Review and confirm", "3. Schedule FA", "4. FSI and TR", "5. Black Money check",
     "6. Previous years", "7. Downloads and email"])

# ---------------------------------------------------------------- 1. load
with tab_load:
    if st.button("New client - clear everything"):
        load(blank_profile(), [], PriceBook())
        ss.new_client = True
        st.rerun()
    with st.expander("Add a new client and details", expanded=bool(ss.get("new_client"))):
        st.caption("Fill this in once, then add accounts and holdings one by one. Everything can be edited later in tab 2.")
        with st.form("client_form"):
            f1, f2, f3 = st.columns([2, 1, 1])
            nm = f1.text_input("Client name", ss.profile["taxpayer"] if ss.profile["taxpayer"] != "New taxpayer" else "")
            stt = f2.selectbox("Residential status", ["ROR", "RNOR", "NR"])
            hp = f3.checkbox("Also holds property abroad", bool(ss.profile.get("foreign_immovable_property")))
            if st.form_submit_button("Save client"):
                if not nm.strip():
                    st.error("Enter the client's name.")
                else:
                    ss.profile = {**ss.profile, "taxpayer": nm.strip(), "residential_status": stt,
                                  "foreign_immovable_property": hp}
                    ss.version += 1
                    ss.pop("confirmed", None)
                    st.rerun()
        codes = rules.get("country_codes", {})
        kind = st.radio("Add", ["Bank or broker account", "Share / fund holding", "Property"], horizontal=True)
        with st.form("add_form", clear_on_submit=True):
            g1, g2, g3 = st.columns(3)
            if kind == "Bank or broker account":
                tbl = g1.selectbox("Type", ["A1 - bank account", "A2 - broker / custodian", "Folio - fund units held directly"])
                inst = g2.text_input("Institution name")
                accno = g3.text_input("Account / folio number")
                g4, g5, g6 = st.columns(3)
                country = g4.text_input("Country", "United States of America")
                code = g5.text_input("Country code (ITR list)", "2", help="Known codes: " + ", ".join(f"{k} {v}" for k, v in codes.items()))
                cur = g6.text_input("Currency (3 letters)", "USD")
                g7, g8, g9 = st.columns(3)
                addr = g7.text_input("Address")
                zp = g8.text_input("ZIP / postal code")
                opened = g9.text_input("Account opening date (YYYY-MM-DD)")
            elif kind == "Share / fund holding":
                nm2 = g1.text_input("Name of company / fund")
                nat = g2.text_input("Nature", "Equity shares")
                country = g3.text_input("Country", "United States of America")
                g4, g5, g6 = st.columns(3)
                code = g4.text_input("Country code", "2")
                addr = g5.text_input("Address of entity")
                zp = g6.text_input("ZIP")
            else:
                addr = g1.text_input("Address of property")
                zp = g2.text_input("ZIP")
                country = g3.text_input("Country", "United Kingdom")
                g4, g5, g6 = st.columns(3)
                code = g4.text_input("Country code", "44")
                cur = g5.text_input("Currency", "GBP")
                acq = g6.text_input("Date of acquisition (YYYY-MM-DD)")
                g7, g8, g9 = st.columns(3)
                cost = g7.text_input("Cost (in property currency)")
                use = g8.selectbox("Use", ["Let out", "Self-occupied"])
                intr = g9.text_input("Loan interest for FY 2025-26")
            if st.form_submit_button("Add to this client"):
                new = {**ss.profile, "accounts": list(ss.profile["accounts"]), "securities": list(ss.profile["securities"]),
                       "properties": list(ss.profile.get("properties") or [])}
                try:
                    for label, val in (("opening / acquisition date", opened if kind == "Bank or broker account" else
                                        (acq if kind == "Property" else "2000-01-01")),):
                        if val:
                            pd.Timestamp(val)
                    if kind == "Bank or broker account":
                        assert inst.strip() and accno.strip(), "Enter the institution and account number."
                        new["accounts"].append({"id": f"{tbl.split()[0]}-{len(new['accounts']) + 1}", "table": tbl.split()[0],
                                                "institution": inst.strip(), "address": addr, "zip": zp, "country": country,
                                                "country_code": code, "currency": cur.upper().strip(), "account_no": accno.strip(),
                                                "open_date": opened, "status": "Active"})
                    elif kind == "Share / fund holding":
                        assert nm2.strip(), "Enter the name."
                        new["securities"].append({"id": f"SEC-{len(new['securities']) + 1}", "name": nm2.strip(), "address": addr,
                                                  "zip": zp, "nature": nat, "country": country, "country_code": code})
                    else:
                        assert addr.strip(), "Enter the property address."
                        new["properties"].append({"id": f"PROP-{len(new['properties']) + 1}", "address": addr.strip(), "zip": zp,
                                                  "country": country, "country_code": code, "currency": cur.upper().strip(),
                                                  "ownership": "Direct", "acquisition_date": acq, "cost": cost, "cost_inr": "",
                                                  "use": use, "loan_interest_fy": intr})
                        new["foreign_immovable_property"] = True
                    ss.profile = new
                    ss.version += 1
                    ss.pop("confirmed", None)
                    st.rerun()
                except (AssertionError, ValueError) as exc:
                    st.error(str(exc) if isinstance(exc, AssertionError) else "Dates must look like 2025-03-31.")
        st.caption("Transactions come from the statements you attach below, or can be typed in tab 2. Tick-list of "
                   "documents is in Step A.")
    st.subheader("Try a sample (all fictional)")
    c1, c2 = st.columns([3, 1])
    choice = c1.selectbox("Sample taxpayer", list(SAMPLE_NAMES), label_visibility="collapsed")
    if c2.button("Load sample", type="primary"):
        folder = SAMPLES / SAMPLE_NAMES[choice]
        rows, _ = ingest.read_statement("transactions.csv", (folder / "transactions.csv").read_bytes())
        returns = [prior.parse_return(f.read_bytes()) for f in sorted(folder.glob("previous_ITR_*.json"))]
        load(json.loads((folder / "profile.json").read_text()), rows,
             PriceBook().load_csv(SAMPLES / "prices_2025.csv", "sample price file"), returns)
        st.rerun()

    st.subheader("Step A - which statement to attach")
    have = {a.get("table") for a in ss.profile.get("accounts", [])}
    loaded = {"bank": "A1" in have, "broker": "A2" in have, "fund": "Folio" in have,
              "property": any(r.get("type") in ("rent", "property_tax") for r in ss.rows), "prior": bool(ss.returns)}
    st.table(pd.DataFrame(
        [{"Attach this": d, "When": when, "It fills": goes, "Period": period, "Format": fmt,
          "Status": "" if k == "manual" else ("Loaded" if loaded[k] else "Not loaded")}
         for k, d, when, goes, period, fmt in guide.DOCUMENTS]))

    st.subheader("Step B - attach the files")
    slots = {}
    cols = st.columns(2)
    for i, (k, label) in enumerate([("bank", "Foreign BANK statement(s)"), ("broker", "BROKER / RSU / ESPP statement(s)"),
                                    ("fund", "MUTUAL FUND / ETF statement(s)"), ("property", "PROPERTY rent / expense statement(s)")]):
        slots[k] = cols[i % 2].file_uploader(label, type=["csv", "xlsx", "pdf"], accept_multiple_files=True, key=f"slot_{k}")
    append = st.checkbox("Add to the rows already loaded (untick to replace them)", value=False)
    if st.button("Read attached statements", type="primary"):
        files = [f for group in slots.values() for f in (group or [])]
        if not files:
            st.warning("Attach at least one statement first.")
        else:
            rows, ok = (list(ss.rows) if append else []), True
            for f in files:
                try:
                    use_key = key if consent else ""
                    if f.name.lower().endswith(".pdf") and key and not consent:
                        st.info("Tick the consent box to use AI; trying demo mode instead.")
                    got, method = ingest.read_statement(f.name, f.getvalue(), provider, use_key, model)
                    rows += got
                    st.success(f"{f.name}: {len(got)} rows - {method}")
                except Exception as exc:
                    ok = False
                    st.error(f"{f.name}: {exc}")
            if ok:
                ss.rows = rows
                ss.version += 1
                ss.pop("confirmed", None)
            else:
                st.error("Nothing was changed. Fix or remove the failed file and read again, so no statement is left out.")

    st.markdown("**Previous years' return (Winman or income-tax portal JSON)**")
    st.caption("Winman: attach the ITR JSON it generated for upload. Portal: e-File > Income Tax Returns > View Filed "
               "Returns > download JSON. [Open the e-filing portal](https://www.incometax.gov.in/iec/foportal/)")
    old = st.file_uploader("Previous years' ITR JSON (one or more years)", type=["json"], accept_multiple_files=True, key="slot_prior")
    if st.button("Read previous returns") and old:
        for f in old:
            try:
                parsed = prior.parse_return(f.getvalue())
                ss.returns = [r for r in ss.returns if r["ay"] != parsed["ay"]] + [parsed]
                st.success(f"{f.name}: AY {parsed['ay']}, {len(parsed['entries'])} Schedule FA entries. See tab 6.")
            except (ValueError, AttributeError, TypeError) as exc:
                st.error(f"{f.name}: {exc}")

    with st.expander("Account details, blank templates"):
        profile_file = st.file_uploader("Account details (profile.json, optional)", type=["json"])
        if st.button("Apply account details") and profile_file:
            ss.profile = {**blank_profile(), **json.loads(profile_file.getvalue())}
            ss.version += 1
            ss.pop("confirmed", None)
            st.rerun()
        st.download_button("Blank statement template (CSV)", ",".join(ai.FIELDS) + "\n", "statement_template.csv")
        st.caption("For rent rows put the property id (for example PROP-LDN) in the 'security' column.")

    st.subheader("Step C - average rate of Indian income-tax (AY 2026-27)")
    st.caption("Average rate = total tax (after rebate, with surcharge and cess) divided by total income. It caps the "
               "foreign tax credit. Enter TAXABLE amounts after deductions, including the foreign income.")
    r1, r2, r3 = st.columns(3)
    regime = r1.radio("Tax regime", ["New", "Old"], horizontal=True)
    age = r2.selectbox("Age (matters in old regime only)", list(tax.OLD_SLABS))
    resident = r3.checkbox("Resident in India", value=True)
    n1, n2, n3, n4, n5 = st.columns(5)
    other = n1.number_input("Salary, house property, business, interest etc.", 0, value=3000000, step=50000)
    div = n2.number_input("Dividend", 0, value=0, step=10000)
    stcg = n3.number_input("STCG u/s 111A", 0, value=0, step=10000)
    l112a = n4.number_input("LTCG u/s 112A", 0, value=0, step=10000)
    lother = n5.number_input("Other LTCG (incl. foreign shares)", 0, value=0, step=10000)
    calc = tax.average_rate(other, div, l112a, stcg, lother, regime, age, resident)
    ss.tax_calc = calc
    left, right = st.columns(2)
    with left:
        st.markdown("**1. Slab working (normal-rate income)**")
        frame = pd.DataFrame(calc["slabs"])
        for col in ("Income in slab (Rs)", "Tax (Rs)"):
            frame[col] = frame[col].map(reports.rs)
        st.table(frame)
    with right:
        st.markdown("**2. From slab tax to average rate**")
        st.table(pd.DataFrame([{"Step": x["Step"], "Amount (Rs)": reports.rs(x["Amount (Rs)"])} for x in calc["summary"]]))
    st.metric("Average rate = tax payable / total income",
              f"{calc['rate'] * 100:.2f}%", help=f"{reports.rs(calc['tax'])} / {reports.rs(calc['total_income'])}")
    st.caption("Surcharge on special-rate income and dividend is capped at 15%. Not covered: agricultural income, "
               "VDA, lottery, AMT, s.89 relief. Confirm against your return software.")
    st.caption(f"Rate now in the working: {float(ss.profile['avg_tax_rate']) * 100:.2f}% "
               "(samples carry their own illustrative rate until you press the button).")
    if st.button("Use this rate in the working"):
        ss.profile["avg_tax_rate"] = str(calc["rate"])
        ss[f"rate{ss.version}"] = float(calc["rate"])
        ss.pop("confirmed", None)
        st.success(f"Rate {calc['rate'] * 100:.2f}% applied in tab 2.")

    st.subheader("Share prices")
    c1, c2 = st.columns(2)
    with c1:
        price_file = st.file_uploader("Price CSV (date,ticker,close)", type=["csv"])
        if st.button("Add price file") and price_file:
            try:
                ss.prices.load_csv(price_file)
                st.success("Prices added.")
            except Exception as exc:
                st.error(f"Could not read prices: {exc}")
    with c2:
        tickers = st.text_input("Fetch online - ticker symbols, comma separated (e.g. MSFT, AAPL)")
        if st.button("Fetch prices online"):
            for t in [t.strip().upper() for t in tickers.split(",") if t.strip()]:
                try:
                    n = ss.prices.fetch_online(t, rules["periods"]["fa_start"], rules["periods"]["fa_end"])
                    st.success(f"{t}: {n} closing prices. Check them against the broker statement.")
                except Exception as exc:
                    st.error(f"{t}: could not fetch ({exc}). Upload a price CSV instead.")
    for t, source in ss.prices.source.items():
        st.caption(f"{t}: {len(ss.prices.data[t])} prices from {source}")

# ---------------------------------------------------------------- 2. review
with tab_review:
    v = ss.version
    st.subheader("Taxpayer")
    a, b, c, d = st.columns(4)
    p = copy.deepcopy(ss.profile)
    p["taxpayer"] = a.text_input("Name", p["taxpayer"], key=f"name{v}")
    statuses = ["ROR", "RNOR", "NR"]
    p["residential_status"] = b.selectbox("Residential status", statuses,
                                          index=statuses.index(p["residential_status"]), key=f"status{v}")
    ss.setdefault(f"rate{v}", float(p["avg_tax_rate"]))
    p["avg_tax_rate"] = str(round(c.number_input("Average Indian tax rate (from tab 1, step C)", 0.0, 0.45,
                                                 step=0.0001, format="%.4f", key=f"rate{v}"), 4))
    p["foreign_immovable_property"] = d.checkbox("Also holds property abroad",
                                                 bool(p.get("foreign_immovable_property")), key=f"imm{v}")

    def editor(records, columns, name, column_config=None):
        frame = pd.DataFrame(records, columns=columns).fillna("").astype(str)
        edited = st.data_editor(frame, num_rows="dynamic", width="stretch", hide_index=True,
                                key=f"{name}{v}", column_config=column_config)
        return [r for r in edited.fillna("").to_dict("records") if any(str(x).strip() for x in r.values())]

    if ss.returns:
        with st.expander("Last year's Schedule FA, for reference (copy from here, or use the copy button in tab 6)"):
            st.dataframe(pd.DataFrame(prior.reference_rows(ss.returns)), width="stretch", hide_index=True)
    st.subheader("Accounts")
    st.caption("Table: A1 = bank account, A2 = broker/custodian, Folio = fund units held directly (Table A3 only).")
    p["accounts"] = editor(p["accounts"], ACCOUNT_COLS, "acc",
                           {"table": st.column_config.SelectboxColumn(options=["A1", "A2", "Folio"], required=True)})
    st.subheader("Shares and other securities")
    p["securities"] = editor(p["securities"], SECURITY_COLS, "sec")
    if p["foreign_immovable_property"]:
        st.subheader("Property held outside India (Schedule FA Table C)")
        st.caption("Amounts in the property's currency. cost_inr: fill only to override the converted cost (needed "
                   "for purchases before 2020). loan_interest_fy: interest payable for 1-4-2025 to 31-3-2026.")
        p["properties"] = editor(p.get("properties") or [], PROPERTY_COLS, "prop",
                                 {"ownership": st.column_config.SelectboxColumn(
                                     options=["Direct", "Beneficial owner", "Beneficiary"]),
                                  "use": st.column_config.SelectboxColumn(options=["Let out", "Self-occupied"])})
    st.subheader("Transactions - check against the statement")
    rows = editor(ss.rows, ai.FIELDS, "txn",
                  {"type": st.column_config.SelectboxColumn(options=TXN_TYPES)})

    signature = hashlib.sha256(json.dumps(
        [p, rows, rules["choices"], {t: sorted((str(k), str(x)) for k, x in d.items()) for t, d in ss.prices.data.items()},
         {c: str(fx.table(c)[1]) for c in currencies if (fx.cache_dir / f"{c}.csv").exists()}],
        sort_keys=True, default=str).encode()).hexdigest()

    st.divider()
    if st.button("I have checked these rows - compute", type="primary", disabled=not rows):
        try:
            result = compute(Case(p, rows), rules, fx, ss.prices)
            ss.confirmed, ss.result, ss.profile_used = signature, result, p
            st.success("Computed. See tabs 3 to 6.")
        except (ValueError, KeyError, ArithmeticError, MissingRateError, MissingPriceError) as exc:
            ss.pop("confirmed", None)
            st.error(f"Cannot compute: {exc}")

result = ss.result if ss.get("confirmed") == signature else None
WAIT = "Load data, check the rows in tab 2 and press the compute button. Any change needs a fresh confirmation."


def show(rows_):
    if not rows_:
        st.write("Nothing to report.")
        return
    frame = pd.DataFrame(reports.flat_rows(rows_))
    for col in frame.columns:
        if col.endswith("(Rs)"):
            frame[col] = frame[col].map(reports.rs)
    names = ["Name of financial institution", "Name of entity", "Account number", "Status",
             "Date of acquiring the interest", "Address of the property", "Ownership", "Date of acquisition",
             "Schedule where offered"]
    short = [c for c in frame.columns if c in names or c.endswith("(Rs)")]
    st.dataframe(frame[short].astype(str),
                 width="stretch", hide_index=True)
    with st.expander("All columns, with foreign amount and rate / date used"):
        st.dataframe(frame.astype(str), width="stretch", hide_index=True)


with tab_fa:
    if not result:
        st.info(WAIT)
    else:
        for w in result["warnings"]:
            st.warning(w)
        for t in ("A1", "A2", "A3"):
            st.subheader(f"Table {t} - {rules['tables'][t]['title']}")
            show(result[t])
        st.subheader(f"Table C - {rules['tables']['C']['title']}")
        show(result["C"])
        if result["HP"]:
            st.markdown("**Income from house property, FY 2025-26** (goes to Schedule HP and FSI)")
            st.dataframe(pd.DataFrame(result["HP"]).astype(str).T.rename(columns=lambda i: f"Property {i + 1}"),
                         width="stretch")
        elif not result["C"]:
            st.caption("No property. Tick 'Also holds property abroad' in tab 2 to add one.")
        st.caption("Open a table's detail panel to see the SBI TT buying rate and date behind every figure.")

with tab_fsi:
    if not result:
        st.info(WAIT)
    else:
        st.subheader("Schedule FSI (financial year 2025-26)")
        st.dataframe(pd.DataFrame(result["FSI"]).astype(str), width="stretch", hide_index=True)
        st.subheader("Schedule TR")
        st.dataframe(pd.DataFrame(result["TR"]).astype(str), width="stretch", hide_index=True)
        st.subheader("Conversion of each receipt (Rule 115 / Rule 128)")
        st.dataframe(pd.DataFrame(result["fsi_lines"]).astype(str), width="stretch", hide_index=True)
        if any(r["(c) Tax paid outside India"] for r in result["FSI"]):
            st.warning(f"Form 67 reminder: {rules['compliance']['ftc_form']} Outer date for AY 2026-27: "
                       "31 March 2027, if the return was filed u/s 139(1) or 139(4). File it before the return.")
        if result["HP"]:
            st.caption("Rent is converted at the 31-03-2026 rate; see the house-property working in tab 3.")
        st.caption("Foreign capital gains are not computed here; add them from your capital gains working.")

with tab_bma:
    st.subheader("First: what is the black money law?")
    st.markdown(guide.BMA_INTRO)
    st.table(pd.DataFrame(guide.BMA_TABLE, columns=["Question", "Plain answer"]))
    st.subheader("Now: the result for this client")
    if not result:
        st.info(WAIT)
    else:
        b = result["BMA"]
        x, y, z = st.columns(3)
        x.metric("Highest aggregate value", "Rs " + reports.rs(b["Highest simultaneous aggregate value (Rs)"]),
                 help=f"On {b['Date of highest aggregate']}")
        y.metric("Sum of individual peaks", "Rs " + reports.rs(b["Conservative test: sum of individual peaks (Rs)"]))
        z.metric("Penalty exposure per year", "Rs " + reports.rs(b["Penalty exposure per assessment year (Rs)"]))
        (st.success if b["Status"] == "Relaxation available" else st.error)(
            f"{b['Status']} (threshold Rs {reports.rs(b['Threshold (Rs)'])})")
        if b["Foreign immovable property (cost, Rs)"]:
            st.error(f"Immovable property at cost Rs {reports.rs(b['Foreign immovable property (cost, Rs)'])}: "
                     f"no Rs 20 lakh relief. Other assets taken alone: {b['Status of assets other than immovable property']}.")
        st.write(f"Disclosure in Schedule FA: **{b['Disclosure in Schedule FA']}**")
        st.caption("How the Rs 20 lakh aggregate is to be valued is not prescribed, so both tests are shown.")

findings = []
if ss.returns:
    held = [(x["Name of entity"], x["Date of acquiring the interest"]) for x in result["A3"]] if result else []
    findings = prior.reconcile(ss.profile_used if result else ss.profile, held, ss.returns)

with tab_prior:
    if not ss.returns:
        st.info("Attach a previous year's ITR JSON in tab 1 (step B) to check for omissions.")
    else:
        st.subheader("Returns read")
        st.table(pd.DataFrame([{
            "Assessment year": r["ay"], "Form": r["form"], "Schedule FA present": "Yes" if r["has_schedule_fa"] else "NO",
            "Entries": len(r["entries"]), "Total income (Rs)": reports.rs(r["total_income"] or 0),
            "Average rate that year": f"{r['average_rate'] * 100:.2f}%" if r["average_rate"] else "-"}
            for r in sorted(ss.returns, key=lambda r: r["ay"])]))
        st.subheader("Schedule FA as filed in the earlier return (reference)")
        ref = pd.DataFrame(prior.reference_rows(ss.returns))
        st.caption("Select cells and press Ctrl+C to copy into another table, or use the buttons below.")
        st.dataframe(ref, width="stretch", hide_index=True)
        st.download_button("Download this reference (CSV)", ref.to_csv(index=False), "previous_schedule_FA.csv")
        pick = st.selectbox("Return to copy from", [r["ay"] for r in sorted(ss.returns, key=lambda r: r["ay"])][::-1])
        if st.button("Prefill tab 2 tables from this return"):
            chosen = next(r for r in ss.returns if r["ay"] == pick)
            base = {**ss.profile, "accounts": p["accounts"], "securities": p["securities"],
                    "properties": p.get("properties", []), "foreign_immovable_property": p["foreign_immovable_property"],
                    "taxpayer": p["taxpayer"], "residential_status": p["residential_status"],
                    "avg_tax_rate": p["avg_tax_rate"]}
            merged, added, notes = prior.copy_into_profile(base, chosen)
            ss.profile, ss.rows = merged, rows
            ss.version += 1
            ss.pop("confirmed", None)
            ss.copy_msg = (f"{added} entries copied into tab 2. Currency, cost and rent are left blank: fill them from "
                           "this year's statements. Delete any account that was closed before 2025." + "".join(f" {n}" for n in notes))
            st.rerun()
        if ss.get("copy_msg"):
            st.success(ss.pop("copy_msg"))
        st.subheader("Compared with this year's holdings")
        if not result:
            st.info("Compute in tab 2 for the share and fund comparison as well.")
        if findings:
            st.table(pd.DataFrame(findings))
        else:
            st.success("No differences found by name / account number.")
        st.caption("Matching is by account number, entity name and property ZIP. A finding is a question to ask "
                   "the client, not a conclusion.")

with tab_out:
    if not result:
        st.info(WAIT)
    else:
        stem = "".join(ch if ch.isalnum() else "_" for ch in result["taxpayer"])
        calc = ss.tax_calc if float(ss.profile_used["avg_tax_rate"]) == float(ss.tax_calc["rate"]) else None
        excel = reports.excel_report(result, rules, prior=findings if ss.returns else None, tax=calc)
        st.download_button("Excel working paper", excel, f"ScheduleFA_{stem}.xlsx")
        note = reports.covering_note(result, rules)
        if key and consent and st.button(f"Draft the covering note with {provider}"):
            try:
                ss.note = (signature, ai.draft_note(note, provider, key, model))
            except ai.AIError as exc:
                st.error(str(exc))
        if ss.get("note", ("",))[0] == signature:
            note = ss.note[1]
        note = st.text_area("Covering note (edit before download)", note, height=260)
        memo = reports.memo_docx(result, rules, note, findings)
        st.download_button("Client memo (.docx)", memo, f"Memo_{stem}.docx")

        st.divider()
        st.subheader("Email the result to the client (through n8n)")
        st.caption("Set-up is in 07_n8n/n8n_Email_Guide.docx. The mail password stays in n8n, never in this app.")
        e1, e2 = st.columns(2)
        url = e1.text_input("n8n webhook address", "http://localhost:5678/webhook/foreignasset-send")
        secret = e2.text_input("Shared secret", type="password")
        to = st.text_input("Client email address")
        subject = st.text_input("Subject", f"Foreign asset disclosure working - AY {rules['periods']['assessment_year']}")
        body = st.text_area("Message", "Dear Sir / Madam,\n\nPlease find attached the draft Schedule FA working and memo "
                            "for your review. Please confirm the details and point out any foreign account or asset "
                            "that is missing.\n\nThe attachments are a draft and not a filed return.\n\nRegards", height=190)
        sure = st.checkbox("I have reviewed both attachments and the address, and the client has agreed to receive them by email",
                           key=f"sure_{signature}_{to}")
        done = (signature, to) in ss.setdefault("sent", set())
        if st.button("Send to client", type="primary", disabled=not sure or done):
            try:
                mailer.send(url, secret, to, subject, body, excel, memo, stem)
                ss.sent.add((signature, to))
                st.success(f"n8n reports the mail to {to} as sent.")
            except mailer.MailError as exc:
                st.error(str(exc))
        if done:
            st.caption(f"Already sent to {to} for this computation.")
