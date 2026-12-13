"""Guided route from business data to a director brief."""
import pandas as pd
import streamlit as st

from .decision_review import AnalysisRun
from .model import Assumptions, change
from .pages import (BASE_FIELDS, LEDGER_KIND, PROFILE_DEFAULT, calibrated, data_import,
                    horizon, inputs, report_downloads, review_screen)
from .scenarios import presets
from .ui import indian

STEPS = ("Add financial data", "Review assumptions", "Compare a decision", "Review and export")
OPTIONS = {
    "Delayed customer payments": ("Working capital crisis", ["debtor_days"]),
    "Sales decline": ("Recession", ["sales_change", "debtor_days"]),
    "Cost increases": ("Pessimistic", ["material_increase", "salary_increase"]),
    "Expansion investment": ("Business expansion", ["capex", "extra_staff", "staff_salary",
                                                   "additional_sales", "additional_opex", "start_month"]),
    "Higher borrowing costs": ("Interest rate shock", ["interest_rate", "new_debt"]),
    "Review the base forecast": ("Base case", []),
}
KEY_ASSUMPTIONS = ["growth", "reserve", "debtor_days", "creditor_days", "inventory_days", "interest_rate"]


def start(mode):
    st.session_state["guided_mode"] = mode
    if mode == "sample":
        st.session_state["active_business"] = None


def home(c):
    mode = st.session_state.get("guided_mode")
    if not mode:
        st.title("What decision are you evaluating?")
        st.write("Use BusinessTwin to see how a decision could affect profit and cash, "
                 "then share the options and next steps with management.")
        left, right = st.columns(2)
        left.button("Use my business data", type="primary", width="stretch", on_click=start, args=("business",))
        right.button("Try the guided sample", width="stretch", on_click=start, args=("sample",))
        st.divider()
        left, right = st.columns(2)
        with left:
            st.subheader("What you provide")
            st.markdown("- Monthly financial history\n- The cash reserve you want to maintain\n- The change you want to test")
        with right:
            st.subheader("What BusinessTwin calculates")
            st.markdown("- A base forecast and a scenario comparison\n- The first cash reserve breach and size of the gap\n- A director brief with actions and supporting figures")
        return

    st.caption(c.profile["name"] if c.key is not None or mode == "sample" else "New business")
    st.button("Back to Home", on_click=lambda: st.session_state.pop("guided_mode", None))
    dataset = c.key is not None and LEDGER_KIND in c.records("dataset")
    ready = (c.key is None and mode == "sample") or dataset
    confirmed = c.records("configuration").get("Forecast assumptions") if ready else None
    last_run = c.records("analysis").get("Latest")
    available = 3 if last_run and confirmed else 2 if confirmed else 1 if ready else 0
    step = min(c.get("guided_step", 0), available) if ready else 0
    for index, (column, label) in enumerate(zip(st.columns(4), STEPS)):
        column.button(label, key=f"workflow_step_{index}", disabled=index > available,
                      type="primary" if step == index else "secondary", width="stretch",
                      on_click=c.put, args=("guided_step", index))
    st.divider()
    st.title(STEPS[step])
    if step == 0:
        guided_data(c, mode, ready)
    elif step == 1:
        guided_assumptions(c, confirmed)
    elif step == 2:
        guided_scenario(c)
    else:
        review = AnalysisRun.model_validate(last_run).review()
        review_screen(c, review)
        report_downloads(c, review, "BusinessTwin Decision Brief", c.profile["name"])


def guided_data(c, mode, ready):
    if c.key is None and mode == "business":
        st.write("Create a business profile to keep your data and analyses together.")
        with st.form("guided_business"):
            name = st.text_input("Business name", max_chars=120)
            industry = st.text_input("Industry", max_chars=120)
            reserve = st.number_input("Minimum cash reserve (INR)", min_value=0., value=0.,
                                      help="Enter the minimum cash balance you want to maintain. Enter zero to test for negative cash.")
            if st.form_submit_button("Create business profile", type="primary"):
                if not name.strip() or not industry.strip():
                    st.error("Enter a business name and industry.")
                    return
                profile = PROFILE_DEFAULT | {"name": name.strip(), "industry": industry.strip(), "reserve": reserve}
                st.session_state["activate_business"] = c.store.save(profile)
                st.rerun()
        return
    if c.key is not None:
        st.write("Upload one file with monthly accounts and closing balances. BusinessTwin checks "
                 "the dates, units and reconciliations before using it for a forecast.")
        data_import(c, guided=True)
        ready = LEDGER_KIND in c.records("dataset")
    if ready:
        history, origin = c.history()
        st.success(f"{origin} · {len(history)} months · {history.period.iloc[0]} to {history.period.iloc[-1]}")
        if c.key is None:
            st.caption("This is fictional financial history. Choose another sample business in the sidebar.")
        with st.expander("Preview financial history"):
            preview = history[["period", "revenue", "cash"]].tail(6).rename(
                columns={"period": "Period", "revenue": "Revenue", "cash": "Closing cash"})
            for name in ("Revenue", "Closing cash"):
                preview[name] = preview[name].map(lambda value: indian(value, c.unit))
            st.dataframe(preview, hide_index=True, width="stretch")
        st.button("Continue to assumptions", type="primary", on_click=c.put, args=("guided_step", 1))


def guided_assumptions(c, confirmed):
    history, origin = c.history()
    _, seed = calibrated(c, history, c.profile)
    base = Assumptions.model_validate(confirmed) if confirmed else seed
    st.subheader("Calculated from financial history")
    st.caption(f"{origin} · opening balances at {history.period.iloc[-1]}")
    recent = min(12, len(history))
    cells = st.columns(3)
    cells[0].metric("Monthly baseline revenue", indian(seed.revenue, c.unit), help=f"Average of the last {recent} months.")
    cells[1].metric("Historical gross margin", f"{seed.gross_margin:.1%}")
    cells[2].metric("Opening cash", indian(history.cash.iloc[-1], c.unit))
    st.subheader("Assumptions to confirm")
    st.caption("Collection, payment and inventory days start from historical balances. Growth, interest, tax "
               "and depreciation start with model defaults. Your approved entries drive the forecast.")
    with st.form(f"{c.scope}:guided_assumptions"):
        edits = inputs(base, KEY_ASSUMPTIONS, f"{c.scope}:guided_keys")
        with st.expander("Review operating costs, tax and loan payments"):
            edits.update(inputs(base, [field for field in BASE_FIELDS if field not in KEY_ASSUMPTIONS],
                                f"{c.scope}:guided_other"))
        if st.form_submit_button("Confirm assumptions and continue", type="primary"):
            updated = change(base, **edits).model_dump()
            if confirmed != updated:
                c.record("analysis", "Latest", None)
            c.record("configuration", "Forecast assumptions", updated)
            c.put("guided_step", 2)
            st.rerun()


def guided_scenario(c):
    opening, base = c.model()
    history, origin = c.history()
    option = st.selectbox("What would you like to test?", list(OPTIONS), key=f"{c.scope}:decision_type")
    preset, fields = OPTIONS[option]
    prefilled = presets(base, c.profile["customer"] / 100)[preset]
    if option == "Cost increases":
        prefilled = change(prefilled, sales_change=base.sales_change)
    if option == "Sales decline":
        prefilled = change(prefilled, debtor_days=base.debtor_days)
    with st.form(f"{c.scope}:guided_case:{option}"):
        question = st.text_input("Decision or question for management (optional)", max_chars=180)
        months = horizon(f"{c.scope}:guided_horizon:{option}")
        st.caption("Editable assumptions for this scenario. The confirmed base case stays available for comparison.")
        edits = inputs(prefilled, fields, f"{c.scope}:guided_inputs:{option}") if fields else {}
        improvement = 0.
        if option == "Delayed customer payments":
            st.caption(f"Base collection period is {base.debtor_days:.1f} days.")
            improvement = st.number_input("Days to recover in a collections response", min_value=0., value=30.,
                                          help="Enter zero to compare without a collections response.")
        if st.form_submit_button("Calculate and review decision", type="primary"):
            scenario = change(prefilled, **edits)
            if improvement > scenario.debtor_days:
                st.error("Collection days recovered cannot exceed the scenario collection period.")
                return
            recovery = change(scenario, debtor_days=scenario.debtor_days - improvement) if improvement else None
            run = AnalysisRun(name=option, business=c.profile["name"], as_of=history.period.iloc[-1],
                              source=origin, months=months, opening=opening, base=base, scenario=scenario,
                              question=question.strip(), recovery=recovery)
            c.record("analysis", "Latest", run.model_dump())
            c.put("guided_step", 3)
            st.rerun()
