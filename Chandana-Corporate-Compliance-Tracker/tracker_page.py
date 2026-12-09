"""
tracker_page.py - Streamlit screen for Module 3: Compliance Tracker.
Records are created only from CA-approved applicable compliances (see tracker_store.py).
"""
from datetime import date, datetime

import pandas as pd
import streamlit as st

import compliance_store as cstore
import database
import tracker_store as tstore

ICON = {"Not started": "⚪", "In progress": "🔵", "Under review": "🟡",
        "Completed": "🟢", tstore.OVERDUE: "🔴"}


def fmt_date(iso):
    """ISO date text -> dd-mm-yyyy ('-' if blank)."""
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%d-%m-%Y")
    except (TypeError, ValueError):
        return "-"


def _parse(iso):
    try:
        return datetime.strptime(iso, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _sync_box(client_id: int) -> None:
    profile = database.get_current_profile(client_id)
    if not profile:
        st.warning("This client has no approved profile yet.")
        return
    assessments = cstore.list_assessments(profile["profile_id"])
    if not assessments:
        st.info("No applicability assessment yet. Run one in 'Compliance Applicability' first.")
        return
    eligible = sum(1 for a in assessments if tstore._is_tracked(a))
    st.write(f"**{eligible} of {len(assessments)}** assessed compliances are CA-approved as applicable "
             f"and can be tracked.")
    if eligible == 0:
        st.info("Approve the applicable results in 'Compliance Applicability' (decision: Approved), then come back.")
    with st.form(f"sync_{client_id}"):
        who = st.text_input("Your name (CA)", key=f"sync_by_{client_id}")
        if st.form_submit_button("Create / refresh tracker records"):
            try:
                counts = tstore.sync_from_assessments(client_id, assessments,
                                                      profile["financial_year"] or "", who)
                st.success(f"Created {counts['created']}, updated {counts['updated']}, "
                           f"removed {counts['deactivated']}.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))


def page_tracker() -> None:
    clients = database.list_clients()
    if not clients:
        st.warning("No clients registered yet.")
        return
    try:
        cstore.init_store()
        tstore.init_tracker()
    except Exception as error:
        st.error(f"Could not prepare the tracker tables ({type(error).__name__}).")
        return

    labels = {f"{c['client_name']} [ID {c['id']}]": c["id"] for c in clients}
    client_id = labels[st.selectbox("Client", list(labels))]
    _sync_box(client_id)

    rows = tstore.list_tracking(client_id)
    if not rows:
        st.info("No tracker records yet.")
        return

    st.subheader("Tracker")
    st.dataframe(pd.DataFrame([{
        "Compliance": r["compliance_name"],
        "Provision": r["applicable_act"],
        "Period": r["period"],
        "Statutory due date": fmt_date(r["statutory_due_date"]) if r["statutory_due_date"]
                              else (r["due_date_note"] or "No fixed date"),
        "Internal target": fmt_date(r["internal_target_date"]),
        "Assigned to": r["assigned_to"] or "-",
        "Status": f"{ICON.get(r['display_status'], '')} {r['display_status']}",
        "Completed on": fmt_date(r["completion_date"]),
    } for r in rows]), hide_index=True)
    st.caption("'Overdue' is calculated from the statutory due date and today's date. "
               "The statutory date comes from the rule engine; the internal target is the firm's own deadline.")

    st.subheader("Update a record")
    options = {f"{r['compliance_name']} ({r['period']})": r for r in rows}
    row = options[st.selectbox("Compliance", list(options))]
    key = row["id"]
    with st.form(f"update_{key}"):
        st.write(f"Statutory due date: **{fmt_date(row['statutory_due_date']) if row['statutory_due_date'] else (row['due_date_note'] or 'No fixed date')}**")
        status = st.selectbox("Status", tstore.STATUSES, index=tstore.STATUSES.index(row["status"]),
                              key=f"st_{key}")
        assigned = st.text_input("Assigned to (staff member)", value=row["assigned_to"] or "", key=f"as_{key}")
        has_target = st.checkbox("Set an internal target date", value=bool(row["internal_target_date"]),
                                 key=f"ht_{key}")
        target = st.date_input("Internal target date", value=_parse(row["internal_target_date"]) or date.today(),
                               format="DD/MM/YYYY", key=f"tg_{key}")
        done = st.date_input("Completion / filing date (needed if Completed)",
                             value=_parse(row["completion_date"]) or date.today(),
                             format="DD/MM/YYYY", key=f"cd_{key}")
        doc_ref = st.text_input("Document / SRN reference", value=row["document_reference"] or "", key=f"dr_{key}")
        remarks = st.text_area("Remarks", value=row["remarks"] or "", key=f"rm_{key}")
        who = st.text_input("Your name", key=f"by_{key}")
        if st.form_submit_button("Save update"):
            try:
                tstore.update_tracking(key, who, status, assigned,
                                       target.isoformat() if has_target else "",
                                       done.isoformat() if status == "Completed" else "",
                                       doc_ref, remarks)
                st.success("Saved.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))

    with st.expander("Change history of this record"):
        history = tstore.list_history(key)
        if history:
            st.dataframe(pd.DataFrame(history), hide_index=True)
        else:
            st.write("No changes recorded.")
