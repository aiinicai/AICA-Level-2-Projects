"""
dashboard_page.py - Streamlit screen for the Compliance Dashboard (Module 3).
Every number and chart is calculated from the database (tracker records and saved assessments).
"""
import pandas as pd
import streamlit as st

import compliance_store as cstore
import database
import tracker_store as tstore

try:
    import plotly.express as px
except ImportError:  # shown as a friendly message instead of crashing
    px = None

# One colour per status, used consistently in every chart.
STATUS_COLOURS = {
    "Completed": "#2E9E5B",
    "Not started": "#9AA3AF",
    "In progress": "#3B82C4",
    "Under review": "#E0A526",
    tstore.OVERDUE: "#D64545",
}


def _legislation(act_text: str) -> str:
    text = (act_text or "").lower()
    if "companies act" in text:
        return "Companies Act, 2013"
    if "income" in text:
        return "Income-tax"
    if "gst" in text:
        return "GST"
    return "Other"


def page_dashboard() -> None:
    try:
        cstore.init_store()
        tstore.init_tracker()
    except Exception as error:
        st.error(f"Could not prepare the database ({type(error).__name__}).")
        return

    clients = database.list_clients()
    choice = st.selectbox("Client", ["All clients"] + [f"{c['client_name']} [ID {c['id']}]" for c in clients])
    client_id = None
    if choice != "All clients":
        client_id = int(choice.rsplit("[ID ", 1)[1].rstrip("]"))

    rows = tstore.list_tracking(client_id)
    metrics = tstore.dashboard_metrics(rows)
    verify = tstore.verification_counts(client_id)
    needs_attention = sum(verify.values())

    cols = st.columns(6)
    cols[0].metric("Clients", len(clients) if client_id is None else 1)
    cols[1].metric("Applicable (tracked)", metrics["applicable"])
    cols[2].metric("Completed", metrics["completed"])
    cols[3].metric("Pending", metrics["pending"])
    cols[4].metric("Overdue", metrics["overdue"])
    cols[5].metric("Need verification", needs_attention,
                   help="Assessed results that are 'Requires further verification' or "
                        "'Insufficient information' on current profiles.")

    if not rows:
        st.info("No tracked compliances yet. Approve results in 'Compliance Applicability', then create "
                "tracker records in 'Compliance Tracker'.")
        return
    if px is None:
        st.error("The Plotly library is not installed. Run:  pip install plotly   then restart the app.")
        return

    df = pd.DataFrame([{
        "Client": r["client_name"], "Compliance": r["compliance_name"],
        "Legislation": _legislation(r["applicable_act"]), "Status": r["display_status"],
        "Due date": r["statutory_due_date"],
    } for r in rows])

    left, right = st.columns(2)
    with left:
        by_status = df.groupby("Status").size().reset_index(name="Count")
        fig = px.pie(by_status, names="Status", values="Count", hole=0.45, title="Compliances by status",
                     color="Status", color_discrete_map=STATUS_COLOURS)
        st.plotly_chart(fig)
    with right:
        by_law = df.groupby(["Legislation", "Status"]).size().reset_index(name="Count")
        fig = px.bar(by_law, x="Legislation", y="Count", color="Status", title="By legislation and status",
                     color_discrete_map=STATUS_COLOURS)
        fig.update_layout(yaxis=dict(dtick=1))
        st.plotly_chart(fig)

    dated = df[df["Due date"].notna()].copy()
    if not dated.empty:
        dated["Due date"] = pd.to_datetime(dated["Due date"])
        dated["Month"] = dated["Due date"].dt.to_period("M").dt.to_timestamp()
        timeline = dated.groupby(["Month", "Status"]).size().reset_index(name="Count")
        fig = px.bar(timeline, x="Month", y="Count", color="Status",
                     title="Statutory due dates by month", color_discrete_map=STATUS_COLOURS)
        fig.update_layout(yaxis=dict(dtick=1))
        st.plotly_chart(fig)
    st.caption("Compliances without a fixed statutory date (for example monthly GST returns) are counted "
               "in the totals but not in the due-date chart.")

    if verify:
        st.subheader("Results needing attention")
        st.dataframe(pd.DataFrame([{"Outcome": k, "Number of rules": v} for k, v in verify.items()]),
                     hide_index=True)

    overdue_rows = [r for r in rows if r["display_status"] == tstore.OVERDUE]
    if overdue_rows:
        st.subheader("Overdue compliances")
        st.dataframe(pd.DataFrame([{
            "Client": r["client_name"], "Compliance": r["compliance_name"],
            "Statutory due date": pd.to_datetime(r["statutory_due_date"]).strftime("%d-%m-%Y"),
            "Assigned to": r["assigned_to"] or "-", "Status recorded": r["status"],
        } for r in overdue_rows]), hide_index=True)
