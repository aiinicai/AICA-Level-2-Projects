"""Streamlit screen for the Journal Entry Testing Tool.  Start with:  streamlit run app.py"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pandas as pd
import streamlit as st

from jet.config import DAY_NAMES, Settings
from jet.engine import run_tests
from jet.loader import (DATE_ORDERS, FIELDS, LoadError, guess_mapping, load_ledger, read_table,
                        reconcile, sheet_names)
from jet.report import to_csv, to_excel
from jet.rules import TESTS
from jet.summary import build_summary

SAMPLE = Path(__file__).parent / "sample_data" / "sample_ledger.csv"
SAMPLE_TB = Path(__file__).parent / "sample_data" / "sample_trial_balance.csv"
LABELS = {"entry_id": "Entry / voucher no. *", "posting_date": "Posting date *", "entry_date": "Entry date & time",
          "account_code": "Account code *", "account_name": "Account name", "debit": "Debit", "credit": "Credit",
          "amount": "Amount (instead of Dr/Cr)", "dr_cr": "Dr/Cr indicator", "description": "Description / narration",
          "user": "Prepared by", "approver": "Approved by", "source": "Source / voucher type"}
NONE = "(not available)"

st.set_page_config(page_title="Journal Entry Testing Tool", page_icon="🔎", layout="wide")
st.title("🔎 Journal Entry Testing Tool")
st.caption("Rule-based, statistical and machine-learning tests with an audit-ready Excel working paper. "
           "Testing runs on this computer.")


def plain(text) -> str:
    """Show file-derived text literally, never as Markdown (no links or remote images)."""
    return re.sub(r"([\\`*_{}\[\]()<>#+!|$~:-])", r"\\\1", str(text)).replace("\n", "  \n")


def lines_of(text: str) -> list:
    return [x.strip() for x in text.replace("\n", ",").split(",") if x.strip()]


def sidebar_settings() -> dict:
    d = Settings()
    sb = st.sidebar
    sb.header("Settings")
    upload = sb.file_uploader("Load saved settings (JSON)", type=["json"])
    if upload is not None:
        try:
            d = Settings.from_dict(json.loads(upload.getvalue().decode("utf-8-sig")))
        except (ValueError, UnicodeError, TypeError) as exc:
            sb.error(plain(f"Settings file not used: {exc}"))
    k = hashlib.md5(json.dumps(d.to_dict()).encode()).hexdigest()[:8]   # reset widgets on new file
    v = d.to_dict()
    v["entity_name"] = sb.text_input("Entity name", d.entity_name, key=f"en{k}")
    c1, c2 = sb.columns(2)
    v["currency"] = c1.text_input("Currency", d.currency, key=f"cu{k}")
    v["decimals"] = c2.number_input("Decimals", 0, 4, d.decimals, key=f"de{k}", help="Use 3 for OMR, KWD or BHD")
    v["weekend_days"] = sb.multiselect("Weekend days", DAY_NAMES, d.weekend_days, key=f"we{k}")
    holidays = sb.text_area("Holidays (YYYY-MM-DD)", "\n".join(d.holidays), key=f"ho{k}")
    thresholds = sb.text_input("Approval limits (separate with ;)",
                               "; ".join(str(int(t)) if float(t).is_integer() else str(t) for t in d.approval_thresholds), key=f"th{k}")
    with sb.expander("Thresholds"):
        v["threshold_band_pct"] = st.number_input("Band below limit (%)", 0.01, 50.0, float(d.threshold_band_pct), key=f"tb{k}")
        v["round_unit"] = st.number_input("Round-sum multiple", 0.001, 1e12, float(d.round_unit), key=f"ru{k}")
        v["round_minimum"] = st.number_input("Round-sum minimum", 0.0, 1e13, float(d.round_minimum), key=f"rm{k}")
        v["large_amount"] = st.number_input("Large amount (0 = top 5%)", 0.0, 1e13, float(d.large_amount), key=f"la{k}")
        v["period_end_days"] = st.number_input("Period-end days", 1, 15, d.period_end_days, key=f"pe{k}")
        v["fiscal_year_end_month"] = st.number_input("Year-end month (1-12)", 1, 12, d.fiscal_year_end_month, key=f"fy{k}")
        v["backdate_days"] = st.number_input("Backdating gap (days)", 0, 366, d.backdate_days, key=f"bd{k}")
        v["duplicate_window_days"] = st.number_input("Duplicate window (days)", 0, 366, d.duplicate_window_days, key=f"dw{k}")
        v["business_start_hour"] = st.number_input("Business hours start", 0, 23, d.business_start_hour, key=f"bs{k}")
        v["business_end_hour"] = st.number_input("Business hours end", 1, 24, d.business_end_hour, key=f"be{k}")
        v["rare_user_max_entries"] = st.number_input("Infrequent user: max entries", 0, 10000, d.rare_user_max_entries, key=f"ur{k}")
    with sb.expander("Words and tests"):
        keywords = st.text_area("Sensitive keywords", ", ".join(d.keywords), key=f"kw{k}")
        manual = st.text_input("Source values meaning manual", ", ".join(d.manual_source_values), key=f"ms{k}")
        v["ml_enabled"] = st.checkbox("Machine-learning test", d.ml_enabled, key=f"ml{k}")
        names = {t.code: f"{t.code} {t.name}" for t in TESTS}
        v["disabled_tests"] = st.multiselect("Switch tests off", list(names),
                                             [c for c in d.disabled_tests if c in names],
                                             format_func=names.get, key=f"dt{k}")
    v["holidays"] = lines_of(holidays)
    v["keywords"] = lines_of(keywords)
    v["manual_source_values"] = lines_of(manual)
    try:
        v["approval_thresholds"] = [float(x.replace(",", "").strip()) for x in thresholds.split(";") if x.strip()]
    except ValueError:
        st.sidebar.error("Approval limits must be numbers separated by ;")
        st.stop()
    return v


values = sidebar_settings()
try:
    settings = Settings.from_dict(values)
except ValueError as exc:
    st.error(plain(exc))
    st.stop()
st.sidebar.download_button("Save these settings", json.dumps(settings.to_dict(), indent=2),
                           "jet_settings.json", "application/json")

st.subheader("1. Choose the ledger")
choice = st.radio("Data source", ["Use sample data (fictional)", "Upload my file"], horizontal=True,
                  label_visibility="collapsed")
data = name = None
if choice.startswith("Use"):
    if not SAMPLE.exists():
        st.error("Sample data is missing. Run:  python make_sample_data.py")
        st.stop()
    data, name = SAMPLE.read_bytes(), SAMPLE.name
else:
    up = st.file_uploader("General ledger (.csv or .xlsx)", type=["csv", "xlsx", "xlsm", "txt", "tsv"])
    if up is not None:
        data, name = up.getvalue(), up.name
if data is None:
    st.info("Upload a ledger to continue. Needed: entry number, posting date, account, and debit/credit or amount.")
    st.stop()

try:
    sheet = None
    if name.lower().endswith((".xlsx", ".xlsm")):
        sheet = st.selectbox("Worksheet", sheet_names(data))
    preview = read_table(data, name, sheet)
except LoadError as exc:
    st.error(plain(exc))
    st.stop()
st.dataframe(preview.head(5).astype(str), hide_index=True)

st.subheader("2. Confirm the columns")
guess = guess_mapping(list(preview.columns))
file_key = hashlib.sha256(data + str(sheet).encode()).hexdigest()
mapping = {}
grid = st.columns(4)
options = [NONE] + list(preview.columns)
for n, fld in enumerate(FIELDS):
    selected = grid[n % 4].selectbox(LABELS[fld], options, options.index(guess.get(fld, NONE)),
                                     key=f"map_{fld}_{file_key[:12]}")
    if selected != NONE:
        mapping[fld] = selected
c1, c2 = st.columns(2)
date_order = c1.selectbox("Date order", DATE_ORDERS, help="'auto' stops and asks if dates are ambiguous")
exclude = c2.checkbox("Exclude unreadable entries and list them in the working paper", value=False)
tb_file = st.file_uploader("Optional: trial balance for completeness (account code, opening balance, closing balance; "
                           "debit positive)", type=["csv", "xlsx"])
use_sample_tb = choice.startswith("Use") and SAMPLE_TB.exists() and tb_file is None
tb = (tb_file.getvalue(), tb_file.name) if tb_file else ((SAMPLE_TB.read_bytes(), SAMPLE_TB.name) if use_sample_tb else None)

# Results are only shown while they match the current file and every current choice.
run_key = hashlib.sha256(json.dumps([file_key, mapping, date_order, exclude, settings.to_dict(),
                                     hashlib.sha256(tb[0]).hexdigest() if tb else None],
                                    sort_keys=True).encode()).hexdigest()

st.subheader("3. Run")
if st.button("Run journal entry tests", type="primary"):
    st.session_state.pop("run", None)
    bar = st.progress(0.0, "Reading the ledger")
    try:
        ledger = load_ledger(data, name, settings.decimals, mapping, date_order, sheet, exclude)
        results = run_tests(ledger, settings, progress=lambda p, t: bar.progress(p, t))
        if tb:
            results.reconciliation = reconcile(ledger, *tb)
        results.commentary = build_summary(results)
        results.commentary_source = "Automated summary (rule-based)"
        bar.progress(1.0, "Preparing the Excel working paper")
        st.session_state["run"] = {"key": run_key, "results": results, "excel": to_excel(results)}
    except LoadError as exc:
        st.error(plain(exc))
        if exc.issues is not None:
            st.dataframe(exc.issues.head(1000), hide_index=True)
            st.download_button("Download all data problems", to_csv(exc.issues), "data_problems.csv", "text/csv")
    except MemoryError:
        st.error("This computer ran out of memory. Split the ledger by period.")
    except Exception as exc:
        st.error(plain(f"Unexpected error: {type(exc).__name__}: {exc}"))
    finally:
        bar.empty()

run = st.session_state.get("run")
if not run:
    st.stop()
if run["key"] != run_key:
    st.warning("The file or settings have changed. Run the tests again to see up-to-date results.")
    st.stop()
r = run["results"]
stats, counts = r.ledger.stats, r.flagged["risk"].value_counts()

st.divider()
if r.incomplete:
    st.error("One or more tests failed. These results are INCOMPLETE; see the Tests tab.")
for w in r.ledger.warnings:
    st.warning(w)
m = st.columns(5)
m[0].metric("Entries tested", f"{stats['entries']:,}")
m[1].metric("Flagged", f"{len(r.flagged):,}")
m[2].metric("High risk", f"{counts.get('High', 0):,}")
m[3].metric("Medium risk", f"{counts.get('Medium', 0):,}")
m[4].metric("Low risk", f"{counts.get('Low', 0):,}")

stem = "".join(ch if ch.isalnum() else "_" for ch in settings.entity_name).strip("_")[:40] or "Entity"
st.download_button("⬇️ Download Excel working paper", run["excel"], f"JE_Testing_{stem}.xlsx",
                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")

tabs = st.tabs(["Overview", "Flagged entries", "Tests", "Benford", "Completeness", "Summary"])
with tabs[0]:
    chart = r.tests[r.tests["status"] == "Performed"][["test", "exceptions"]].astype({"exceptions": int})
    st.markdown("**Exceptions by test**")
    st.bar_chart(chart.set_index("test"), horizontal=True, height=520)
    for label, result, note in r.control_checks:
        (st.success if result == "Agreed" else st.error)(f"{label}: {result}. {note}")

with tabs[1]:
    f1, f2, f3 = st.columns([1, 2, 1])
    risks = f1.multiselect("Risk", ["High", "Medium", "Low"], ["High", "Medium"])
    chosen = f2.multiselect("Failed any of these tests", [t.name for t in TESTS])
    search = f3.text_input("Search entry, user or narration")
    view = r.flagged[r.flagged["risk"].isin(risks)]
    if chosen:
        view = view[view["entry_id"].isin(r.details.loc[r.details["test"].isin(chosen), "entry_id"])]
    if search:
        text = view[["entry_id", "user", "description"]].astype(str).agg(" ".join, axis=1)
        view = view[text.str.contains(search, case=False, regex=False)]
    st.caption(f"{len(view):,} entries (first 2,000 shown; the Excel file holds all)")
    st.dataframe(view.head(2000), hide_index=True, column_config={
        "posting_date": st.column_config.DateColumn(format="DD-MMM-YYYY"),
        "amount": st.column_config.NumberColumn(format=f"%.{settings.decimals}f"),
        "reasons": st.column_config.TextColumn(width="large")})
    if len(view):
        pick = st.selectbox("Open an entry", view["entry_id"].head(2000))
        for d in r.details[r.details["entry_id"] == pick].itertuples():
            st.markdown(f"**{d.code} {d.test}**")
            st.text(d.reason)
        entry = r.ledger.lines[r.ledger.lines["entry_id"] == pick].copy()
        scale = 10**r.ledger.decimals
        entry["debit"] = entry["net"].clip(lower=0) / scale
        entry["credit"] = (-entry["net"]).clip(lower=0) / scale
        st.dataframe(entry[["row_no", "posting_date", "entry_date", "account_code", "account_name", "debit",
                            "credit", "description", "user", "approver", "source"]], hide_index=True)
    st.download_button("Download filtered list (CSV)", to_csv(view), "flagged_entries.csv", "text/csv")

with tabs[2]:
    st.dataframe(r.tests, hide_index=True, height=710,
                 column_config={"rationale": st.column_config.TextColumn(width="large")})

with tabs[3]:
    st.info(r.benford_note)
    st.bar_chart(r.benford.set_index("digit")[["observed_pct", "expected_pct"]], stack=False)
    st.dataframe(r.benford, hide_index=True)

with tabs[4]:
    if r.reconciliation is None:
        st.info("No trial balance supplied, so completeness has not been checked against account balances.")
    else:
        rec = r.reconciliation
        bad = rec[rec["status"] != "Agreed"]
        (st.success if bad.empty else st.error)(
            f"{len(rec) - len(bad)} of {len(rec)} accounts agree: opening + movement = closing.")
        st.dataframe(bad if len(bad) else rec, hide_index=True)

with tabs[5]:
    st.text_area("Written summary (included in the Excel file)", r.commentary, height=420, disabled=True)
    st.caption(r.commentary_source)
