"""
D I T & Company. — Chartered Accountants Task Delegation & Practice Management App
User-Friendly Edition:
- Sidebar navigation for clean, clutter-free workflow
- Guided Quick-Start Onboarding for new firms & teams
- Visual status/priority/due-date badges, instant search, and quick-action buttons
- Strict RBAC: Admin full portal vs Employee personal pending-task workspace
- Self-service Password Reset + Admin Password Reset
"""

import io
import json
import os
import sys
from datetime import date, datetime, timedelta

import altair as alt
import pandas as pd
import streamlit as st

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from database.db import FIRM_ROLES, init_db
from services.auth_service import (
    admin_reset_user_password,
    get_auth_logs,
    has_any_users,
    login_user,
    register_user,
    reset_user_password,
)
from services.billing_service import (
    INTEGRATION_MODES,
    build_billing_payload,
    get_billable_tasks,
    get_billing_config,
    get_billing_sync_logs,
    mark_tasks_as_billed,
    push_tasks_to_billing_app,
    update_billing_config,
)
from services.email_service import (
    create_task_from_email,
    fetch_emails_via_imap,
    get_email_import_logs,
    parse_email_bytes_or_text,
)
from services.employee_service import (
    add_employee,
    get_default_rate_for_role,
    list_employees,
    update_employee,
)
from services.recurring_service import (
    RECURRING_FREQUENCIES,
    get_recurring_rules,
    process_due_recurring_tasks,
    toggle_recurring_rule,
)
from services.task_service import (
    TASK_CATEGORIES,
    TASK_PRIORITIES,
    TASK_STATUSES,
    add_task_template,
    admin_update_task,
    create_task,
    delete_task,
    employee_update_task,
    get_dashboard_metrics,
    get_distinct_clients,
    get_member_wise_summary,
    get_task_templates,
    get_task_wise_summary,
    get_tasks_for_user,
)

# Page Setup
st.set_page_config(
    page_title="D I T & Company. | Task Delegation App",
    page_icon="🏛️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Initialize SQLite database
init_db()

# Custom CSS for clean, modern CA Office UI
st.markdown(
    """
<style>
    .dit-banner {
        background: linear-gradient(135deg, #0f2942 0%, #1c4e73 100%);
        color: #ffffff;
        padding: 18px 24px;
        border-radius: 12px;
        margin-bottom: 18px;
        box-shadow: 0 4px 14px rgba(15, 41, 66, 0.14);
    }
    .dit-banner h1 {
        color: #f8d47a;
        margin: 0 0 4px 0;
        font-size: 24px;
        font-weight: 700;
    }
    .dit-banner p {
        margin: 0;
        color: #dce9f5;
        font-size: 14px;
    }
    .role-badge {
        display: inline-block;
        padding: 4px 12px;
        border-radius: 16px;
        font-size: 12px;
        font-weight: 600;
        background-color: #e0f2fe;
        color: #0369a1;
        margin-top: 4px;
    }
    .task-card {
        background-color: #f8fafc;
        border: 1px solid #e2e8f0;
        border-left: 5px solid #1c4e73;
        border-radius: 10px;
        padding: 16px 20px;
        margin-bottom: 14px;
    }
    .step-box {
        background-color: #f1f5f9;
        border-radius: 10px;
        padding: 14px 16px;
        border: 1px solid #cbd5e1;
        height: 100%;
    }
</style>
""",
    unsafe_allow_html=True,
)

ADMIN_PAGES = [
    "📊 Visual Dashboard",
    "➕ Allocate Task",
    "📋 All Tasks & Task-Wise",
    "👥 Team Member Wise",
    "📈 Analytics & Audit Logs",
    "🧑‍💼 Team & Task Library",
    "🔄 Recurring Tasks",
    "📧 Email to Task",
    "💳 Billing App",
]


def _status_badge(status: str) -> str:
    mapping = {
        "Pending": "🟠 Pending",
        "In Progress": "🔵 In Progress",
        "Under Review": "🟣 Under Review",
        "Completed": "🟢 Completed",
    }
    return mapping.get(status, status)


def _priority_badge(priority: str) -> str:
    mapping = {
        "Urgent": "🔴 Urgent",
        "High": "🟠 High",
        "Medium": "🟡 Medium",
        "Low": "⚪ Low",
    }
    return mapping.get(priority, priority)


def _due_health(due_str: str, status: str) -> str:
    if status == "Completed":
        return "✅ Done"
    try:
        due_dt = datetime.strptime(due_str, "%Y-%m-%d").date()
    except Exception:
        return due_str
    diff = (due_dt - date.today()).days
    if diff < 0:
        return f"🔴 Overdue ({abs(diff)}d)"
    if diff == 0:
        return "🟠 Due Today"
    if diff <= 3:
        return f"🟡 Due in {diff}d"
    return f"🟢 {diff}d left"


def render_header(subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="dit-banner">
            <h1>🏛️ D I T &amp; Company. — Chartered Accountants</h1>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_auth_screen() -> None:
    """Clean, friendly Login, Sign Up, and Reset Password portal."""
    render_header("Task Delegation, Team Tracking & Billing Automation Portal")

    users_exist = has_any_users()
    _, center, _ = st.columns([1, 1.8, 1])

    with center:
        login_tab, signup_tab, reset_tab = st.tabs(
            ["🔐 Sign In", "📝 Sign Up", "🔑 Reset Password"]
        )

        with login_tab:
            st.subheader("Welcome Back")
            st.caption("Enter your registered office email ID and password to access your workspace.")
            with st.form("login_form"):
                login_email = st.text_input("Email ID", placeholder="e.g., partner@ditcompany.in")
                login_password = st.text_input("Password", type="password", placeholder="Enter your password")
                submit_login = st.form_submit_button("Sign In →", use_container_width=True, type="primary")

            if submit_login:
                ok, msg, user_data = login_user(login_email, login_password)
                if ok and user_data:
                    st.session_state["user"] = user_data
                    st.session_state["nav_page"] = ADMIN_PAGES[0]
                    generated = process_due_recurring_tasks()
                    st.session_state["auto_generated_count"] = len(generated)
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)

        with signup_tab:
            st.subheader("Create Your Account")
            if not users_exist:
                st.info(
                    "👋 **First-Time Setup:** No accounts exist yet. "
                    "The **first person** to sign up automatically becomes the **Firm Administrator (Admin)**."
                )
            else:
                st.info(
                    "🔒 **Team Member Sign Up:** Use the exact email ID added by your Admin in the Team Directory."
                )

            with st.form("signup_form"):
                signup_name = st.text_input("Full Name", placeholder="e.g., CA. Deepak Kumar")
                signup_email = st.text_input("Email ID", placeholder="e.g., name@ditcompany.in")
                if not users_exist:
                    signup_role = st.selectbox("Your Role", FIRM_ROLES, index=0)
                else:
                    signup_role = "Employee"
                    st.caption("Your role and billing rate will be applied automatically from Admin's directory.")
                signup_pwd = st.text_input("Password (minimum 6 characters)", type="password")
                signup_pwd_confirm = st.text_input("Confirm Password", type="password")
                submit_signup = st.form_submit_button("Create Account →", use_container_width=True, type="primary")

            if submit_signup:
                if signup_pwd != signup_pwd_confirm:
                    st.error("Passwords do not match. Please re-enter.")
                else:
                    ok, msg, user_data = register_user(
                        email=signup_email,
                        password=signup_pwd,
                        full_name=signup_name,
                        role=signup_role,
                    )
                    if ok and user_data:
                        st.session_state["user"] = user_data
                        st.session_state["nav_page"] = ADMIN_PAGES[0]
                        generated = process_due_recurring_tasks()
                        st.session_state["auto_generated_count"] = len(generated)
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

        with reset_tab:
            st.subheader("Reset Forgotten Password")
            st.caption("Verify your registered Email ID, Full Name, and Role to set a new password.")
            with st.form("reset_pwd_form"):
                rs_email = st.text_input("Registered Email ID", placeholder="name@ditcompany.in")
                rs_name = st.text_input("Registered Full Name", placeholder="Exact name used during Sign Up")
                rs_role = st.selectbox("Registered Role", FIRM_ROLES)
                rs_pwd = st.text_input("New Password (minimum 6 characters)", type="password")
                rs_pwd_confirm = st.text_input("Confirm New Password", type="password")
                submit_reset = st.form_submit_button("Update Password →", use_container_width=True, type="primary")

            if submit_reset:
                if rs_pwd != rs_pwd_confirm:
                    st.error("New passwords do not match.")
                else:
                    ok, msg = reset_user_password(
                        email=rs_email,
                        full_name=rs_name,
                        role=rs_role,
                        new_password=rs_pwd,
                    )
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)


def render_employee_workspace(user: dict) -> None:
    """
    Friendly, restricted workspace for Employees (Non-Admin).
    Employees only see and edit pending/active tasks assigned to them.
    """
    render_header(f"My Workspace — {user['full_name']} ({user['role']})")

    my_tasks = get_tasks_for_user(user_email=user["email"], is_admin=False)
    pending_active = [t for t in my_tasks if t["status"] != "Completed"]
    completed_tasks = [t for t in my_tasks if t["status"] == "Completed"]
    overdue_tasks = [t for t in pending_active if t["is_overdue"]]
    due_today = [t for t in pending_active if t["due_date"] == date.today().isoformat()]

    if overdue_tasks:
        st.error(f"⏰ Attention: You have **{len(overdue_tasks)} overdue task(s)** requiring immediate update.")
    elif due_today:
        st.warning(f"📅 Reminder: You have **{len(due_today)} task(s) due today**.")

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Open Tasks", len(pending_active))
    k2.metric("In Progress", sum(1 for t in pending_active if t["status"] == "In Progress"))
    k3.metric("Overdue", len(overdue_tasks))
    k4.metric("Completed", len(completed_tasks))

    tab_pending, tab_completed = st.tabs([
        f"📌 My Pending & Active Tasks ({len(pending_active)})",
        f"✅ My Completed History ({len(completed_tasks)})",
    ])

    with tab_pending:
        if not pending_active:
            st.success("🎉 All caught up! You have zero pending tasks right now.")
        else:
            search_q = st.text_input("🔎 Quick Search your tasks (by Client, Title, or Code):", placeholder="Type client or task name...")
            shown_tasks = [
                t for t in pending_active
                if not search_q
                or search_q.lower() in t["title"].lower()
                or search_q.lower() in t["client_name"].lower()
                or search_q.lower() in t["task_code"].lower()
            ]

            if not shown_tasks:
                st.info("No pending tasks match your search.")
            else:
                df_rows = []
                for t in shown_tasks:
                    df_rows.append({
                        "Code": t["task_code"],
                        "Client": t["client_name"],
                        "Task": t["title"],
                        "Category": t["category"],
                        "Priority": _priority_badge(t["priority"]),
                        "Status": _status_badge(t["status"]),
                        "Due Date": t["due_date"],
                        "Schedule": _due_health(t["due_date"], t["status"]),
                        "Est. Hrs": t["estimated_hours"],
                        "Logged Hrs": t["actual_hours"],
                    })
                st.dataframe(pd.DataFrame(df_rows), use_container_width=True, hide_index=True)

                st.markdown("### ✏️ Update Task Progress")
                task_map = {f"{t['task_code']} — {t['title']} ({t['client_name']})": t for t in shown_tasks}
                selected_label = st.selectbox("Select a Task to Update:", list(task_map.keys()))
                sel = task_map[selected_label]

                st.markdown(
                    f"""
                    <div class="task-card">
                        <strong>{sel['task_code']} • {sel['title']}</strong><br>
                        <small>Client: <strong>{sel['client_name']}</strong> &nbsp;|&nbsp;
                        Category: <strong>{sel['category']}</strong> &nbsp;|&nbsp;
                        Due: <strong>{sel['due_date']}</strong> ({_due_health(sel['due_date'], sel['status'])})</small><br><br>
                        <em>Instructions:</em> {sel['description'] or 'No additional instructions provided.'}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                # Quick 1-click buttons for fast updates
                qb1, qb2, qb3 = st.columns(3)
                curr_hrs = float(sel["actual_hours"]) if float(sel["actual_hours"]) > 0 else float(sel["estimated_hours"])
                with qb1:
                    if st.button("🔵 Start Task (In Progress)", use_container_width=True, disabled=(sel["status"] == "In Progress")):
                        ok, msg = employee_update_task(sel["task_code"], user["email"], "In Progress", curr_hrs, sel["employee_remarks"] or "")
                        if ok:
                            st.success(msg)
                            st.rerun()
                with qb2:
                    if st.button("🟣 Send for Review", use_container_width=True, disabled=(sel["status"] == "Under Review")):
                        ok, msg = employee_update_task(sel["task_code"], user["email"], "Under Review", curr_hrs, sel["employee_remarks"] or "")
                        if ok:
                            st.success(msg)
                            st.rerun()
                with qb3:
                    if st.button("🟢 Mark Completed", type="primary", use_container_width=True):
                        ok, msg = employee_update_task(sel["task_code"], user["email"], "Completed", curr_hrs, sel["employee_remarks"] or "")
                        if ok:
                            st.success(msg)
                            st.rerun()

                with st.expander("📝 Log Exact Hours & Detailed Work Remarks", expanded=True):
                    with st.form("emp_edit_task_form"):
                        ec1, ec2 = st.columns(2)
                        with ec1:
                            new_status = st.selectbox("Status", TASK_STATUSES, index=TASK_STATUSES.index(sel["status"]))
                        with ec2:
                            new_hours = st.number_input("Actual Hours Worked", min_value=0.0, max_value=500.0, value=curr_hrs, step=0.5)
                        new_remarks = st.text_area(
                            "Work Remarks / Filing Reference / Notes",
                            value=sel["employee_remarks"] or "",
                            placeholder="Enter ARN, acknowledgment number, challan details, or client follow-up notes...",
                        )
                        if st.form_submit_button("💾 Save Progress Update", type="primary"):
                            ok, msg = employee_update_task(
                                task_code=sel["task_code"],
                                employee_email=user["email"],
                                new_status=new_status,
                                actual_hours=new_hours,
                                remarks=new_remarks,
                            )
                            if ok:
                                st.success(msg)
                                st.rerun()
                            else:
                                st.error(msg)

    with tab_completed:
        if not completed_tasks:
            st.info("No completed tasks recorded yet.")
        else:
            df_comp = pd.DataFrame(completed_tasks)[
                ["task_code", "client_name", "title", "category", "due_date", "actual_hours", "completed_at", "employee_remarks"]
            ]
            df_comp.columns = ["Code", "Client", "Task", "Category", "Due Date", "Hours Logged", "Completed At", "Remarks"]
            st.dataframe(df_comp, use_container_width=True, hide_index=True)


def _jump_to(page_name: str) -> None:
    st.session_state["nav_page"] = page_name
    st.rerun()


def render_admin_portal(user: dict, page: str) -> None:
    """Clean multi-page Admin Portal controlled via Sidebar Navigation."""
    render_header(f"Admin Portal — {user['full_name']} ({user['role']})")

    auto_count = st.session_state.pop("auto_generated_count", 0)
    if auto_count > 0:
        st.toast(f"🔄 Automatically generated {auto_count} due recurring task(s)!", icon="✅")

    all_tasks = get_tasks_for_user(user_email=user["email"], is_admin=True)
    active_employees = list_employees(active_only=True)

    # ==========================================================================
    # PAGE 1: VISUAL DASHBOARD
    # ==========================================================================
    if page == ADMIN_PAGES[0]:
        metrics = get_dashboard_metrics()
        m1, m2, m3, m4, m5, m6 = st.columns(6)
        m1.metric("Total Tasks", metrics["total_tasks"])
        m2.metric("Pending", metrics["pending_tasks"])
        m3.metric("In Progress", metrics["in_progress_tasks"])
        m4.metric("Completed", f"{metrics['completed_tasks']} ({metrics['completion_rate_pct']}%)")
        m5.metric("Overdue", metrics["overdue_tasks"])
        m6.metric("Billable Value", f"₹{metrics['total_billable_value']:,.0f}", f"₹{metrics['ready_to_bill_value']:,.0f} Ready")

        # Quick Action Strip
        qa1, qa2, qa3, qa4 = st.columns(4)
        with qa1:
            if st.button("➕ Allocate New Task", type="primary", use_container_width=True):
                _jump_to(ADMIN_PAGES[1])
        with qa2:
            if st.button("👥 Add / Manage Team", use_container_width=True):
                _jump_to(ADMIN_PAGES[5])
        with qa3:
            if st.button("📧 Import Task from Email", use_container_width=True):
                _jump_to(ADMIN_PAGES[7])
        with qa4:
            if st.button("💳 Sync to Billing App", use_container_width=True):
                _jump_to(ADMIN_PAGES[8])

        st.divider()

        if not all_tasks:
            st.subheader("🚀 Quick Start Guide for D I T & Company.")
            s1, s2, s3 = st.columns(3)
            with s1:
                st.markdown(
                    "<div class='step-box'><h4>Step 1: Add Your Team</h4>"
                    "<p>Go to <b>Team & Task Library</b> to add Partners, Managers, Accountants, Paid Assistants, and Articles with their email IDs and hourly billing rates.</p></div>",
                    unsafe_allow_html=True,
                )
            with s2:
                st.markdown(
                    "<div class='step-box'><h4>Step 2: Delegate Tasks</h4>"
                    "<p>Use <b>Allocate Task</b> (or <b>Email to Task</b>) to assign GST, Income Tax, Audit, or ROC work—one-time or automatically recurring.</p></div>",
                    unsafe_allow_html=True,
                )
            with s3:
                st.markdown(
                    "<div class='step-box'><h4>Step 3: Track & Bill</h4>"
                    "<p>Monitor team progress visually, review logged hours, and push completed billable work straight to your billing software.</p></div>",
                    unsafe_allow_html=True,
                )
        else:
            df_all = pd.DataFrame(all_tasks)
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("**Task Status Breakdown**")
                status_counts = df_all.groupby("status", as_index=False).size().rename(columns={"size": "Count"})
                ch_status = (
                    alt.Chart(status_counts)
                    .mark_arc(innerRadius=55)
                    .encode(
                        theta=alt.Theta("Count:Q"),
                        color=alt.Color("status:N", title="Status"),
                        tooltip=["status", "Count"],
                    )
                    .properties(height=280)
                )
                st.altair_chart(ch_status, use_container_width=True)

            with c2:
                st.markdown("**Team Member Workload**")
                m_df = df_all.groupby(["assignee_name", "status"], as_index=False).size().rename(columns={"size": "Tasks"})
                ch_mem = (
                    alt.Chart(m_df)
                    .mark_bar()
                    .encode(
                        x=alt.X("assignee_name:N", title="Team Member"),
                        y=alt.Y("Tasks:Q", title="Tasks"),
                        color=alt.Color("status:N", title="Status"),
                        tooltip=["assignee_name", "status", "Tasks"],
                    )
                    .properties(height=280)
                )
                st.altair_chart(ch_mem, use_container_width=True)

            c3, c4 = st.columns(2)
            with c3:
                st.markdown("**Billable Value by Team Member (₹)**")
                b_df = df_all.groupby("assignee_name", as_index=False)["billable_amount"].sum()
                ch_bill = (
                    alt.Chart(b_df)
                    .mark_bar(color="#1c4e73")
                    .encode(
                        x=alt.X("assignee_name:N", title="Team Member", sort="-y"),
                        y=alt.Y("billable_amount:Q", title="Billable (₹)"),
                        tooltip=["assignee_name", "billable_amount"],
                    )
                    .properties(height=260)
                )
                st.altair_chart(ch_bill, use_container_width=True)

            with c4:
                st.markdown("**Tasks by Priority**")
                p_df = df_all.groupby("priority", as_index=False).size().rename(columns={"size": "Count"})
                ch_prio = (
                    alt.Chart(p_df)
                    .mark_bar()
                    .encode(
                        x=alt.X("priority:N", sort=["Urgent", "High", "Medium", "Low"], title="Priority"),
                        y=alt.Y("Count:Q"),
                        color=alt.Color("priority:N", legend=None),
                        tooltip=["priority", "Count"],
                    )
                    .properties(height=260)
                )
                st.altair_chart(ch_prio, use_container_width=True)

            st.subheader("🚨 Priority & Overdue Watchlist")
            watch = [t for t in all_tasks if t["status"] != "Completed" and (t["is_overdue"] or t["priority"] in ("Urgent", "High"))]
            if not watch:
                st.success("✅ No overdue or urgent pending tasks.")
            else:
                w_rows = [
                    {
                        "Code": t["task_code"],
                        "Client": t["client_name"],
                        "Task": t["title"],
                        "Assignee": f"{t['assignee_name']} ({t['assignee_role']})",
                        "Priority": _priority_badge(t["priority"]),
                        "Status": _status_badge(t["status"]),
                        "Schedule": _due_health(t["due_date"], t["status"]),
                        "Billable (₹)": t["billable_amount"],
                    }
                    for t in watch
                ]
                st.dataframe(
                    pd.DataFrame(w_rows),
                    use_container_width=True,
                    hide_index=True,
                    column_config={"Billable (₹)": st.column_config.NumberColumn(format="₹%.2f")},
                )

    # ==========================================================================
    # PAGE 2: ALLOCATE NEW TASK
    # ==========================================================================
    elif page == ADMIN_PAGES[1]:
        st.subheader("➕ Allocate a New Task")
        if not active_employees:
            st.warning("No active team members found. Please add team members first.")
            if st.button("Go to Team & Task Library →"):
                _jump_to(ADMIN_PAGES[5])
            return

        templates = get_task_templates()
        template_names = ["— Custom Task (Enter Manually) —"] + [f"{t['title']}  [{t['category']}]" for t in templates]

        left_col, right_col = st.columns([1.3, 1])

        with left_col:
            st.markdown("#### 1. Task & Client Details")
            chosen_tpl = st.selectbox("Pick from Standard CA Office Tasks:", template_names)
            tpl_obj = None
            if chosen_tpl != "— Custom Task (Enter Manually) —":
                tpl_obj = templates[template_names.index(chosen_tpl) - 1]

            existing_clients = get_distinct_clients()
            client_mode_opts = ["Type New Client Name"] + existing_clients
            picked_client = st.selectbox("Select Previous Client or Enter New:", client_mode_opts)

        with right_col:
            st.markdown("#### 2. Assignee, Billing & Repetition")
            emp_labels = [f"{e['full_name']} — {e['role']} (₹{e['hourly_rate']:,.0f}/hr)" for e in active_employees]
            sel_emp_idx = st.selectbox("Assign To:", range(len(emp_labels)), format_func=lambda i: emp_labels[i])
            sel_emp = active_employees[sel_emp_idx]

            is_repetitive = st.checkbox(
                "🔄 Repetitive Task (auto-create in future cycles)",
                value=(tpl_obj is not None and tpl_obj["default_frequency"] != "One-Time"),
            )
            freq_choice = "One-Time"
            if is_repetitive:
                def_freq = tpl_obj["default_frequency"] if (tpl_obj and tpl_obj["default_frequency"] in RECURRING_FREQUENCIES) else "Monthly"
                freq_choice = st.selectbox("Repetition Frequency:", RECURRING_FREQUENCIES, index=RECURRING_FREQUENCIES.index(def_freq))

            is_billable = st.checkbox("💰 Billable to Client", value=bool(tpl_obj["is_billable"]) if tpl_obj else True)

        with st.form("allocate_task_form"):
            fc1, fc2 = st.columns(2)
            with fc1:
                t_title = st.text_input("Task Title *", value=tpl_obj["title"] if tpl_obj else "", placeholder="e.g., GSTR-3B Monthly Filing")
                cat_idx = TASK_CATEGORIES.index(tpl_obj["category"]) if (tpl_obj and tpl_obj["category"] in TASK_CATEGORIES) else 0
                t_category = st.selectbox("Practice Category", TASK_CATEGORIES, index=cat_idx)
                t_client = st.text_input(
                    "Client Name *",
                    value="" if picked_client == "Type New Client Name" else picked_client,
                    placeholder="e.g., Sharma Exports Pvt Ltd",
                )
            with fc2:
                t_priority = st.selectbox("Priority", TASK_PRIORITIES, index=1)
                t_due = st.date_input("Due Date", value=date.today() + timedelta(days=7))
                c_hrs, c_rate = st.columns(2)
                with c_hrs:
                    t_est_hrs = st.number_input("Est. Hours", min_value=0.25, max_value=500.0, value=float(tpl_obj["default_hours"]) if tpl_obj else 2.0, step=0.5)
                with c_rate:
                    t_rate = st.number_input(f"Rate ₹/hr ({sel_emp['role']})", min_value=0.0, value=float(sel_emp["hourly_rate"]), step=100.0)

            t_desc = st.text_area("Instructions / Scope for Assignee", value=tpl_obj["description"] if tpl_obj else "", height=85)

            est_fee = t_est_hrs * t_rate if is_billable else 0.0
            st.info(
                f"**Summary:** Assigning to **{sel_emp['full_name']}** ({sel_emp['role']}) • "
                f"Schedule: **{freq_choice}** • Estimated Fee: **₹{est_fee:,.2f}**"
            )
            submit_alloc = st.form_submit_button("✅ Allocate Task Now", type="primary", use_container_width=True)

        if submit_alloc:
            ok, msg, code = create_task(
                title=t_title,
                category=t_category,
                client_name=t_client,
                assigned_to_email=sel_emp["email"],
                assigned_by_email=user["email"],
                due_date=t_due.isoformat(),
                description=t_desc,
                priority=t_priority,
                is_repetitive=is_repetitive,
                frequency=freq_choice,
                is_billable=is_billable,
                estimated_hours=t_est_hrs,
                hourly_rate_override=t_rate,
            )
            if ok:
                st.success(f"{msg} (Code: {code})")
            else:
                st.error(msg)

    # ==========================================================================
    # PAGE 3: ALL TASKS & TASK-WISE VIEW
    # ==========================================================================
    elif page == ADMIN_PAGES[2]:
        st.subheader("📋 All Delegated Tasks & Task-Wise Summary")

        view_mode = st.radio("View:", ["Master Task Register", "Grouped Task-Wise Summary"], horizontal=True)
        if view_mode == "Grouped Task-Wise Summary":
            tw_summary = get_task_wise_summary()
            if not tw_summary:
                st.info("No tasks recorded yet.")
            else:
                tw_df = pd.DataFrame(tw_summary)
                tw_df.columns = ["Category", "Task Title", "Total", "Open", "Completed", "Hours", "Billable (₹)"]
                st.dataframe(
                    tw_df,
                    use_container_width=True,
                    hide_index=True,
                    column_config={"Billable (₹)": st.column_config.NumberColumn(format="₹%.2f")},
                )
        else:
            f0, f1, f2, f3 = st.columns([1.4, 1, 1, 1])
            with f0:
                q_search = st.text_input("🔎 Search (Client, Title, Code)", placeholder="Type to filter...")
            with f1:
                flt_status = st.selectbox("Status", ["All"] + TASK_STATUSES)
            with f2:
                flt_cat = st.selectbox("Category", ["All"] + TASK_CATEGORIES)
            with f3:
                flt_mem = st.selectbox("Assignee", ["All"] + [e["email"] for e in active_employees])

            filtered = get_tasks_for_user(
                user_email=user["email"],
                is_admin=True,
                status_filter=flt_status,
                category_filter=flt_cat,
                member_filter=flt_mem,
            )
            if q_search:
                ql = q_search.lower()
                filtered = [
                    t for t in filtered
                    if ql in t["client_name"].lower() or ql in t["title"].lower() or ql in t["task_code"].lower()
                ]

            if not filtered:
                st.info("No tasks match the current filters.")
            else:
                rows = [
                    {
                        "Code": t["task_code"],
                        "Client": t["client_name"],
                        "Task": t["title"],
                        "Assignee": t["assignee_name"],
                        "Role": t["assignee_role"],
                        "Status": _status_badge(t["status"]),
                        "Priority": _priority_badge(t["priority"]),
                        "Schedule": _due_health(t["due_date"], t["status"]),
                        "Due Date": t["due_date"],
                        "Frequency": t["frequency"],
                        "Billable (₹)": t["billable_amount"],
                        "Billing": t["billing_status"],
                    }
                    for t in filtered
                ]
                st.dataframe(
                    pd.DataFrame(rows),
                    use_container_width=True,
                    hide_index=True,
                    column_config={"Billable (₹)": st.column_config.NumberColumn(format="₹%.2f")},
                )

                with st.expander("🛠️ Edit / Reassign / Delete a Task"):
                    edit_map = {f"{t['task_code']} — {t['title']} ({t['client_name']})": t for t in filtered}
                    ed_label = st.selectbox("Select Task:", list(edit_map.keys()))
                    ed_task = edit_map[ed_label]

                    with st.form("admin_edit_task_form"):
                        ec1, ec2, ec3 = st.columns(3)
                        emp_emails = [e["email"] for e in active_employees]
                        curr_idx = emp_emails.index(ed_task["assigned_to_email"]) if ed_task["assigned_to_email"] in emp_emails else 0
                        with ec1:
                            new_assignee = st.selectbox("Reassign To (auto-updates rate)", emp_emails, index=curr_idx)
                            new_st = st.selectbox("Status", TASK_STATUSES, index=TASK_STATUSES.index(ed_task["status"]))
                        with ec2:
                            new_pr = st.selectbox("Priority", TASK_PRIORITIES, index=TASK_PRIORITIES.index(ed_task["priority"]))
                            new_act_hrs = st.number_input("Actual Hours", min_value=0.0, value=float(ed_task["actual_hours"]), step=0.5)
                        with ec3:
                            new_bill = st.checkbox("Billable", value=bool(ed_task["is_billable"]))
                            new_rem = st.text_input("Remarks", value=ed_task["employee_remarks"] or "")

                        b_upd, b_del = st.columns(2)
                        with b_upd:
                            upd_clicked = st.form_submit_button("💾 Save Changes", type="primary", use_container_width=True)
                        with b_del:
                            del_clicked = st.form_submit_button("🗑️ Delete Task", use_container_width=True)

                    if upd_clicked:
                        ok, msg = admin_update_task(
                            task_code=ed_task["task_code"],
                            assigned_to_email=new_assignee,
                            status=new_st,
                            priority=new_pr,
                            actual_hours=new_act_hrs,
                            is_billable=1 if new_bill else 0,
                            remarks=new_rem,
                        )
                        if ok:
                            st.success(msg)
                            st.rerun()
                        else:
                            st.error(msg)

                    if del_clicked:
                        ok, msg = delete_task(ed_task["task_code"])
                        if ok:
                            st.warning(msg)
                            st.rerun()

    # ==========================================================================
    # PAGE 4: TEAM MEMBER WISE
    # ==========================================================================
    elif page == ADMIN_PAGES[3]:
        st.subheader("👥 Team Member Wise Workload & Performance")
        member_summary = get_member_wise_summary()
        if not member_summary:
            st.info("No active team members found.")
        else:
            ms_df = pd.DataFrame(member_summary)[
                [
                    "full_name",
                    "role",
                    "hourly_rate",
                    "total_tasks",
                    "pending_count",
                    "in_progress_count",
                    "review_count",
                    "completed_count",
                    "overdue_count",
                    "total_hours",
                    "total_billable_inr",
                ]
            ]
            ms_df.columns = [
                "Member",
                "Role",
                "Rate (₹/hr)",
                "Total",
                "Pending",
                "In Progress",
                "Review",
                "Completed",
                "Overdue",
                "Hours",
                "Billable (₹)",
            ]
            st.dataframe(
                ms_df,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Rate (₹/hr)": st.column_config.NumberColumn(format="₹%.0f"),
                    "Billable (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                },
            )

            st.markdown("### 🔎 Inspect Member's Tasks")
            member_options = {f"{m['full_name']} ({m['role']})": m["email"] for m in member_summary}
            chosen_lbl = st.selectbox("Choose Team Member:", list(member_options.keys()))
            m_tasks = get_tasks_for_user(user_email=user["email"], is_admin=True, member_filter=member_options[chosen_lbl])
            if m_tasks:
                mt_rows = [
                    {
                        "Code": t["task_code"],
                        "Client": t["client_name"],
                        "Task": t["title"],
                        "Category": t["category"],
                        "Status": _status_badge(t["status"]),
                        "Schedule": _due_health(t["due_date"], t["status"]),
                        "Est Hrs": t["estimated_hours"],
                        "Act Hrs": t["actual_hours"],
                        "Billable (₹)": t["billable_amount"],
                    }
                    for t in m_tasks
                ]
                st.dataframe(
                    pd.DataFrame(mt_rows),
                    use_container_width=True,
                    hide_index=True,
                    column_config={"Billable (₹)": st.column_config.NumberColumn(format="₹%.2f")},
                )
            else:
                st.info("No tasks allocated to this team member yet.")

    # ==========================================================================
    # PAGE 5: ANALYTICS & AUTH LOGS
    # ==========================================================================
    elif page == ADMIN_PAGES[4]:
        st.subheader("📈 Practice Analytics & Login Audit Trail")
        if all_tasks:
            df_an = pd.DataFrame(all_tasks)
            a1, a2 = st.columns(2)
            with a1:
                st.markdown("**Billable Value by Role**")
                role_rev = df_an.groupby("assignee_role", as_index=False)["billable_amount"].sum()
                ch_role = (
                    alt.Chart(role_rev)
                    .mark_bar(color="#2a9d8f")
                    .encode(
                        x=alt.X("assignee_role:N", title="Role", sort="-y"),
                        y=alt.Y("billable_amount:Q", title="Billable (₹)"),
                        tooltip=["assignee_role", "billable_amount"],
                    )
                    .properties(height=280)
                )
                st.altair_chart(ch_role, use_container_width=True)

            with a2:
                st.markdown("**Hours by Practice Area**")
                df_an["effective_hours"] = df_an.apply(
                    lambda r: r["actual_hours"] if r["actual_hours"] > 0 else r["estimated_hours"], axis=1
                )
                cat_hrs = df_an.groupby("category", as_index=False)["effective_hours"].sum()
                ch_cat = (
                    alt.Chart(cat_hrs)
                    .mark_bar(color="#e76f51")
                    .encode(
                        x=alt.X("category:N", title="Category", sort="-y"),
                        y=alt.Y("effective_hours:Q", title="Hours"),
                        tooltip=["category", "effective_hours"],
                    )
                    .properties(height=280)
                )
                st.altair_chart(ch_cat, use_container_width=True)

            a3, a4 = st.columns(2)
            with a3:
                st.markdown("**Task Source (Manual vs Recurring vs Email)**")
                src_df = df_an.groupby("source", as_index=False).size().rename(columns={"size": "Count"})
                st.dataframe(src_df, use_container_width=True, hide_index=True)
            with a4:
                st.markdown("**Billing Pipeline Summary**")
                bs_df = df_an.groupby("billing_status", as_index=False)["billable_amount"].sum()
                bs_df.columns = ["Billing Status", "Amount (₹)"]
                st.dataframe(
                    bs_df,
                    use_container_width=True,
                    hide_index=True,
                    column_config={"Amount (₹)": st.column_config.NumberColumn(format="₹%.2f")},
                )
        else:
            st.info("Allocate tasks to see live analytics charts.")

        st.divider()
        st.subheader("🔐 Sign-In, Sign-Up & Password Reset Audit Logs")
        logs = get_auth_logs(limit=60)
        if logs:
            st.dataframe(
                pd.DataFrame(logs)[["timestamp", "email", "event_type", "role", "status", "details"]],
                use_container_width=True,
                hide_index=True,
            )

    # ==========================================================================
    # PAGE 6: TEAM & TASK LIBRARY
    # ==========================================================================
    elif page == ADMIN_PAGES[5]:
        emp_col, tpl_col = st.columns(2)

        with emp_col:
            st.subheader("👥 Add Team Member")
            st.caption("Pre-approve an employee's email ID so they can sign up and access their tasks.")
            sel_new_role = st.selectbox("Select Role", FIRM_ROLES, key="add_emp_role")
            def_rate = get_default_rate_for_role(sel_new_role)

            with st.form("add_employee_form"):
                e_name = st.text_input("Full Name *", placeholder="e.g., Saloni Kardam")
                e_email = st.text_input("Email ID *", placeholder="e.g., saloni@ditcompany.in")
                e_rate = st.number_input("Hourly Billable Rate (₹)", min_value=0.0, value=def_rate, step=100.0)
                e_dept = st.text_input("Department", value="Audit & Tax")
                e_phone = st.text_input("Phone", placeholder="+91 98XXXXXXXX")
                e_is_admin = st.checkbox("Grant Admin Dashboard Access?", value=False)
                if st.form_submit_button("➕ Add Employee", type="primary", use_container_width=True):
                    ok, msg = add_employee(
                        email=e_email,
                        full_name=e_name,
                        role=sel_new_role,
                        hourly_rate=e_rate,
                        department=e_dept,
                        phone=e_phone,
                        is_admin=1 if e_is_admin else 0,
                        added_by=user["email"],
                    )
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

            st.markdown("### Team Directory")
            all_emps = list_employees(active_only=False)
            if all_emps:
                ed_df = pd.DataFrame(all_emps)[["full_name", "email", "role", "hourly_rate", "is_signed_up", "is_admin", "is_active"]]
                ed_df.columns = ["Name", "Email", "Role", "Rate (₹/hr)", "Signed Up?", "Admin?", "Active?"]
                ed_df["Signed Up?"] = ed_df["Signed Up?"].map({1: "✅ Yes", 0: "⏳ Pending"})
                ed_df["Admin?"] = ed_df["Admin?"].map({1: "Yes", 0: "No"})
                ed_df["Active?"] = ed_df["Active?"].map({1: "Active", 0: "Disabled"})
                st.dataframe(
                    ed_df,
                    use_container_width=True,
                    hide_index=True,
                    column_config={"Rate (₹/hr)": st.column_config.NumberColumn(format="₹%.0f")},
                )

                with st.expander("✏️ Edit Employee Role / Billable Rate / Status"):
                    emp_edit_map = {f"{e['full_name']} ({e['email']})": e for e in all_emps}
                    sel_e_lbl = st.selectbox("Select Employee:", list(emp_edit_map.keys()))
                    sel_e = emp_edit_map[sel_e_lbl]
                    with st.form("edit_emp_form"):
                        up_role = st.selectbox("Role", FIRM_ROLES, index=FIRM_ROLES.index(sel_e["role"]) if sel_e["role"] in FIRM_ROLES else 0)
                        up_rate = st.number_input("Hourly Rate (₹)", min_value=0.0, value=float(sel_e["hourly_rate"]), step=100.0)
                        up_active = st.checkbox("Active Account", value=bool(sel_e["is_active"]))
                        up_admin = st.checkbox("Admin Privileges", value=bool(sel_e["is_admin"]))
                        if st.form_submit_button("Save Employee Update"):
                            ok, msg = update_employee(
                                email=sel_e["email"],
                                role=up_role,
                                hourly_rate=up_rate,
                                is_active=1 if up_active else 0,
                                is_admin=1 if up_admin else 0,
                            )
                            if ok:
                                st.success(msg)
                                st.rerun()

                signed_up_emps = [e for e in all_emps if e["is_signed_up"] == 1]
                if signed_up_emps:
                    with st.expander("🔑 Reset Employee Password"):
                        rst_map = {f"{e['full_name']} ({e['email']})": e["email"] for e in signed_up_emps}
                        sel_rst_lbl = st.selectbox("Select Signed-Up User:", list(rst_map.keys()), key="adm_rst_sel")
                        with st.form("admin_reset_pwd_form"):
                            adm_new_pwd = st.text_input("New Password (min 6 chars)", type="password")
                            if st.form_submit_button("Reset Password"):
                                ok, msg = admin_reset_user_password(
                                    target_email=rst_map[sel_rst_lbl],
                                    new_password=adm_new_pwd,
                                    admin_email=user["email"],
                                )
                                if ok:
                                    st.success(msg)
                                else:
                                    st.error(msg)

        with tpl_col:
            st.subheader("📚 Standard CA Firm Task Library")
            st.caption("Pre-loaded CA office tasks. Add more standard tasks below for quick allocation.")
            with st.form("add_template_form"):
                nt_title = st.text_input("New Standard Task Name *", placeholder="e.g., FEMA FLA Return Filing")
                nt_cat = st.selectbox("Category", TASK_CATEGORIES, key="tpl_cat")
                nt_freq = st.selectbox("Default Frequency", ["One-Time"] + RECURRING_FREQUENCIES)
                nt_hrs = st.number_input("Default Estimated Hours", min_value=0.5, value=3.0, step=0.5)
                nt_bill = st.checkbox("Billable by Default", value=True)
                nt_desc = st.text_area("Standard Procedure / Notes", height=70)
                if st.form_submit_button("➕ Add to CA Task Library", type="primary", use_container_width=True):
                    ok, msg = add_task_template(
                        title=nt_title,
                        category=nt_cat,
                        description=nt_desc,
                        default_frequency=nt_freq,
                        default_hours=nt_hrs,
                        is_billable=1 if nt_bill else 0,
                        created_by=user["email"],
                    )
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

            tpl_list = get_task_templates()
            if tpl_list:
                t_df = pd.DataFrame(tpl_list)[["title", "category", "default_frequency", "default_hours", "is_billable"]]
                t_df.columns = ["Task Name", "Category", "Frequency", "Est. Hrs", "Billable"]
                t_df["Billable"] = t_df["Billable"].map({1: "Yes", 0: "No"})
                st.dataframe(t_df, use_container_width=True, hide_index=True)

    # ==========================================================================
    # PAGE 7: RECURRING TASKS
    # ==========================================================================
    elif page == ADMIN_PAGES[6]:
        st.subheader("🔄 Automatic Recurring Task Schedules")
        st.info("Repetitive tasks generate automatically when their scheduled date arrives (on sign-in or when you click below).")

        if st.button("⚡ Check & Generate Due Recurring Tasks Now", type="primary"):
            gen = process_due_recurring_tasks()
            if gen:
                st.success(f"Generated {len(gen)} recurring task(s)!")
                st.dataframe(pd.DataFrame(gen), use_container_width=True, hide_index=True)
            else:
                st.info("All recurring schedules are up to date for today.")

        rules = get_recurring_rules()
        if not rules:
            st.info("No recurring schedules yet. Check 'Repetitive Task' when allocating a task.")
        else:
            r_df = pd.DataFrame(rules)[
                ["id", "title", "client_name", "assignee_name", "frequency", "next_run_date", "last_generated_date", "is_active"]
            ]
            r_df.columns = ["Rule ID", "Task", "Client", "Assigned To", "Frequency", "Next Run", "Last Generated", "Status"]
            r_df["Status"] = r_df["Status"].map({1: "🟢 Active", 0: "⏸️ Paused"})
            st.dataframe(r_df, use_container_width=True, hide_index=True)

            rc1, rc2 = st.columns([2, 1])
            with rc1:
                sel_rule_id = st.selectbox("Select Rule ID to Pause/Resume:", [r["id"] for r in rules])
            with rc2:
                curr_rule = next(r for r in rules if r["id"] == sel_rule_id)
                btn_lbl = "⏸️ Pause Schedule" if curr_rule["is_active"] else "▶️ Resume Schedule"
                if st.button(btn_lbl, use_container_width=True):
                    ok, msg = toggle_recurring_rule(sel_rule_id, 0 if curr_rule["is_active"] else 1)
                    if ok:
                        st.success(msg)
                        st.rerun()

    # ==========================================================================
    # PAGE 8: EMAIL TO TASK
    # ==========================================================================
    elif page == ADMIN_PAGES[7]:
        st.subheader("📧 Convert Client Emails into Delegated Tasks")
        em_tab1, em_tab2 = st.tabs(["📄 Paste Email / Upload .eml", "📬 Connect Live IMAP Inbox"])

        with em_tab1:
            sample_email = (
                "From: Rajesh Mehta <rajesh@mehtasteels.com>\n"
                "Subject: URGENT: GST DRC-01 Notice & GSTR-3B ITC Mismatch Reply\n"
                "Date: Mon, 14 Dec 2026 10:15:00 +0530\n\n"
                "Client: Mehta Steels Pvt Ltd\n"
                "Dear D I T & Company team,\n"
                "We received a GST notice u/s 73 for FY 2023-24 regarding GSTR-2B vs 3B ITC difference. "
                "Please prepare the reconciliation and draft the reply before 2026-12-20."
            )
            if st.button("📥 Try with Sample Client Email"):
                st.session_state["raw_email_input"] = sample_email

            uploaded_eml = st.file_uploader("Upload an .eml file (optional)", type=["eml", "txt"])
            raw_text = st.text_area(
                "Or Paste Raw Email Content:",
                value=st.session_state.get("raw_email_input", ""),
                height=160,
                placeholder="Paste email headers & message here...",
            )

            if st.button("🔍 Extract Task Details from Email", type="primary"):
                content_to_parse = uploaded_eml.read() if uploaded_eml is not None else raw_text
                if not content_to_parse:
                    st.error("Please upload an .eml file or paste email text.")
                else:
                    st.session_state["parsed_email_preview"] = parse_email_bytes_or_text(content_to_parse)
                    st.session_state["parsed_email_mode"] = "EML_Upload" if uploaded_eml else "Text_Paste"

            parsed = st.session_state.get("parsed_email_preview")
            if parsed and active_employees:
                st.markdown("### ✅ Review & Allocate Extracted Task")
                with st.form("email_to_task_form"):
                    em_c1, em_c2 = st.columns(2)
                    with em_c1:
                        em_title = st.text_input("Task Title", value=parsed["suggested_title"])
                        em_client = st.text_input("Client Name", value=parsed["suggested_client"])
                        cat_idx = TASK_CATEGORIES.index(parsed["suggested_category"]) if parsed["suggested_category"] in TASK_CATEGORIES else 0
                        em_cat = st.selectbox("Category", TASK_CATEGORIES, index=cat_idx)
                    with em_c2:
                        emp_opts = [e["email"] for e in active_employees]
                        em_assignee = st.selectbox("Allocate To:", emp_opts)
                        prio_idx = TASK_PRIORITIES.index(parsed["suggested_priority"]) if parsed["suggested_priority"] in TASK_PRIORITIES else 1
                        em_prio = st.selectbox("Priority", TASK_PRIORITIES, index=prio_idx)
                        em_due = st.date_input("Due Date", value=date.fromisoformat(parsed["suggested_due_date"]))
                    em_hrs = st.number_input("Estimated Hours", min_value=0.5, value=3.0, step=0.5)
                    em_bill = st.checkbox("Billable Task", value=True)
                    if st.form_submit_button("🚀 Create Task from Email", type="primary"):
                        ok, msg, code = create_task_from_email(
                            parsed_email=parsed,
                            title=em_title,
                            category=em_cat,
                            client_name=em_client,
                            assigned_to_email=em_assignee,
                            assigned_by_email=user["email"],
                            due_date=em_due.isoformat(),
                            priority=em_prio,
                            estimated_hours=em_hrs,
                            is_billable=em_bill,
                            import_mode=st.session_state.get("parsed_email_mode", "Text_Paste"),
                        )
                        if ok:
                            st.success(f"{msg} (Code: {code})")
                            st.session_state.pop("parsed_email_preview", None)
                        else:
                            st.error(msg)

        with em_tab2:
            st.write("Connect directly to your firm's IMAP inbox (`imap.gmail.com` or `outlook.office365.com`) using an App Password.")
            with st.form("imap_fetch_form"):
                ic1, ic2, ic3 = st.columns(3)
                with ic1:
                    imap_host = st.text_input("IMAP Host", value="imap.gmail.com")
                    imap_port = st.number_input("IMAP SSL Port", value=993)
                with ic2:
                    imap_user = st.text_input("Email ID", placeholder="tasks@ditcompany.in")
                    imap_pass = st.text_input("App Password", type="password")
                with ic3:
                    imap_limit = st.number_input("Max Emails", min_value=1, max_value=25, value=5)
                    imap_unread = st.checkbox("Unread Only", value=True)
                fetch_btn = st.form_submit_button("📡 Fetch Emails")

            if fetch_btn:
                ok, msg, fetched = fetch_emails_via_imap(imap_host, int(imap_port), imap_user, imap_pass, limit=int(imap_limit), unread_only=imap_unread)
                if ok:
                    st.success(msg)
                    st.session_state["imap_fetched"] = fetched
                else:
                    st.error(msg)

            fetched_list = st.session_state.get("imap_fetched", [])
            if fetched_list and active_employees:
                sel_mail_idx = st.selectbox(
                    "Select Fetched Email:",
                    range(len(fetched_list)),
                    format_func=lambda i: f"{fetched_list[i]['subject']} (From: {fetched_list[i]['sender']})",
                )
                if st.button("Load Email into Task Creator"):
                    st.session_state["parsed_email_preview"] = fetched_list[sel_mail_idx]
                    st.session_state["parsed_email_mode"] = "IMAP"
                    st.info("Loaded! Open the 'Paste Email / Upload .eml' tab above to allocate.")

        st.divider()
        st.markdown("### 📜 Recent Email Imports")
        em_logs = get_email_import_logs()
        if em_logs:
            st.dataframe(
                pd.DataFrame(em_logs)[["imported_at", "sender_email", "subject", "parsed_client", "created_task_code", "import_mode"]],
                use_container_width=True,
                hide_index=True,
            )

    # ==========================================================================
    # PAGE 9: BILLING APP CONNECTOR
    # ==========================================================================
    elif page == ADMIN_PAGES[8]:
        st.subheader("💳 Billing App Integration & Fee Realization")
        st.caption("Fees are calculated automatically from the assigned team member's hourly rate and hours worked.")

        cfg = get_billing_config()
        with st.expander("⚙️ Billing Software Connection Settings", expanded=False):
            with st.form("billing_cfg_form"):
                bc1, bc2 = st.columns(2)
                with bc1:
                    b_app = st.text_input("Billing App Name", value=cfg.get("app_name", "D I T Billing Connector"))
                    b_mode = st.selectbox(
                        "Integration Mode",
                        INTEGRATION_MODES,
                        index=INTEGRATION_MODES.index(cfg.get("integration_mode", INTEGRATION_MODES[0])) if cfg.get("integration_mode") in INTEGRATION_MODES else 0,
                    )
                    b_url = st.text_input("Webhook / REST API URL (optional for file export)", value=cfg.get("api_endpoint_url", ""), placeholder="https://billing.example.com/api/v1/invoices")
                with bc2:
                    b_key = st.text_input("API Key / Bearer Token", value=cfg.get("api_key", ""), type="password")
                    b_gstin = st.text_input("D I T & Company GSTIN", value=cfg.get("firm_gstin", ""), placeholder="07AABCD1234E1Z5")
                    b_sac = st.text_input("Default SAC Code", value=cfg.get("default_sac_code", "998221"))
                    b_gst = st.number_input("GST Rate (%)", min_value=0.0, max_value=28.0, value=float(cfg.get("gst_rate_pct", 18.0)), step=1.0)
                if st.form_submit_button("💾 Save Settings", type="primary"):
                    ok, msg = update_billing_config(b_app, b_mode, b_url, b_key, b_gstin, b_sac, b_gst)
                    if ok:
                        st.success(msg)
                        st.rerun()

        b_filter = st.selectbox("Filter Billing Queue:", ["All", "Ready to Bill", "Unbilled", "Sent to Billing App", "Billed"])
        bill_items = get_billable_tasks(billing_status=b_filter)

        if not bill_items:
            st.info("No billable tasks match this filter.")
        else:
            b_df = pd.DataFrame(bill_items)[
                [
                    "task_code",
                    "client_name",
                    "title",
                    "handler_name",
                    "handler_role",
                    "status",
                    "billed_hours",
                    "hourly_rate",
                    "base_amount_inr",
                    "gst_amount_inr",
                    "grand_total_inr",
                    "billing_status",
                    "billing_ref_id",
                ]
            ]
            b_df.columns = [
                "Code",
                "Client",
                "Task",
                "Handled By",
                "Role",
                "Work Status",
                "Hours",
                "Rate (₹/hr)",
                "Base Fee (₹)",
                "GST (₹)",
                "Total (₹)",
                "Billing Status",
                "Ref / Inv No.",
            ]
            st.dataframe(
                b_df,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Rate (₹/hr)": st.column_config.NumberColumn(format="₹%.0f"),
                    "Base Fee (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                    "GST (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                    "Total (₹)": st.column_config.NumberColumn(format="₹%.2f"),
                },
            )

            syncable = [t["task_code"] for t in bill_items if t["billing_status"] in ("Ready to Bill", "Unbilled")]
            selected_codes = st.multiselect("Select Tasks to Sync / Export:", [t["task_code"] for t in bill_items], default=syncable)

            if selected_codes:
                payload_preview = build_billing_payload(selected_codes)
                st.write(
                    f"**Selected:** {payload_preview['task_count']} task(s) | "
                    f"**Subtotal:** ₹{payload_preview['subtotal_inr']:,.2f} | "
                    f"**GST:** ₹{payload_preview['gst_total_inr']:,.2f} | "
                    f"**Grand Total:** ₹{payload_preview['grand_total_inr']:,.2f}"
                )

                ac1, ac2, ac3, ac4 = st.columns(4)
                with ac1:
                    if st.button("🚀 Push to Billing App", type="primary", use_container_width=True):
                        ok, msg, _ = push_tasks_to_billing_app(selected_codes, synced_by=user["email"])
                        if ok:
                            st.success(msg)
                            st.rerun()
                        else:
                            st.error(msg)
                with ac2:
                    export_df = pd.DataFrame(payload_preview["line_items"])
                    st.download_button(
                        "⬇️ CSV Export",
                        export_df.to_csv(index=False).encode("utf-8"),
                        file_name=f"{payload_preview['batch_ref']}.csv",
                        mime="text/csv",
                        use_container_width=True,
                    )
                with ac3:
                    excel_buf = io.BytesIO()
                    pd.DataFrame(payload_preview["line_items"]).to_excel(excel_buf, index=False, engine="openpyxl")
                    st.download_button(
                        "⬇️ Excel Export",
                        excel_buf.getvalue(),
                        file_name=f"{payload_preview['batch_ref']}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True,
                    )
                with ac4:
                    st.download_button(
                        "⬇️ JSON Payload",
                        json.dumps(payload_preview, indent=2).encode("utf-8"),
                        file_name=f"{payload_preview['batch_ref']}.json",
                        mime="application/json",
                        use_container_width=True,
                    )

                with st.expander("🧾 Mark Selected Tasks as Billed (Enter Invoice Number)"):
                    inv_no = st.text_input("Invoice Number:", placeholder="e.g., DIT/2026-27/0105")
                    if st.button("Confirm Invoice Raised"):
                        ok, msg = mark_tasks_as_billed(selected_codes, inv_no)
                        if ok:
                            st.success(msg)
                            st.rerun()
                        else:
                            st.error(msg)

        st.divider()
        st.markdown("### 📜 Billing Sync History")
        sync_logs = get_billing_sync_logs()
        if sync_logs:
            st.dataframe(
                pd.DataFrame(sync_logs)[["synced_at", "batch_ref", "task_count", "grand_total", "destination", "status", "response_message", "synced_by"]],
                use_container_width=True,
                hide_index=True,
                column_config={"grand_total": st.column_config.NumberColumn(label="Grand Total (₹)", format="₹%.2f")},
            )


def main() -> None:
    user = st.session_state.get("user")
    if not user:
        render_auth_screen()
        return

    with st.sidebar:
        st.markdown("## 🏛️ D I T & Company.")
        st.caption("Chartered Accountants")
        st.divider()
        st.write(f"**{user['full_name']}**")
        st.caption(f"📧 {user['email']}")
        access_lbl = "Firm Admin" if user["is_admin"] else "Team Member"
        st.markdown(f"<span class='role-badge'>{user['role']} • {access_lbl}</span>", unsafe_allow_html=True)
        st.caption(f"💰 Billing Rate: ₹{float(user['hourly_rate']):,.0f}/hr")
        st.divider()

        selected_page = None
        if user["is_admin"] == 1:
            current_page = st.session_state.get("nav_page", ADMIN_PAGES[0])
            if current_page not in ADMIN_PAGES:
                current_page = ADMIN_PAGES[0]
            selected_page = st.radio(
                "Navigation",
                ADMIN_PAGES,
                index=ADMIN_PAGES.index(current_page),
                label_visibility="collapsed",
            )
            st.session_state["nav_page"] = selected_page
            st.divider()

        if st.button("🚪 Sign Out", use_container_width=True):
            st.session_state.clear()
            st.rerun()

    if user["is_admin"] == 1:
        render_admin_portal(user, selected_page or ADMIN_PAGES[0])
    else:
        render_employee_workspace(user)


if __name__ == "__main__":
    main()
