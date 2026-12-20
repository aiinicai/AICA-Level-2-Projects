"""Dashboard page for MailMate AI (Phase 2 – SQLite backed tasks)."""

from __future__ import annotations

from datetime import date, datetime

import streamlit as st

from config import (
    APP_NAME,
    APP_TAGLINE,
    CURRENT_PHASE,
    SAMPLE_EMAILS,
    STATE_BADGES,
    get_system_status,
)
from database import reminder_repository as rem_repo
from database import task_repository as repo
from database.db import ensure_db, get_connection, get_dashboard_email_metrics
from services.gmail_service import GmailServiceError, get_auth_status, list_messages
from ui_helpers import PRIORITY_ICONS, STATUS_ICONS, md_escape


def _load_recent_gmail_emails(limit: int = 5) -> list[dict]:
    """Load recent Gmail metadata from SQLite (or fetch latest 5 if cache is empty)."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT gmail_message_id, sender, subject, snippet, received_at, is_read
            FROM email_metadata
            ORDER BY received_at DESC, id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    if rows:
        return [
            {
                "id": r["gmail_message_id"],
                "sender": r["sender"] or "(Unknown sender)",
                "subject": r["subject"] or "(No subject)",
                "received": r["received_at"] or "",
                "snippet": r["snippet"] or "",
                "is_unread": not bool(r["is_read"]),
            }
            for r in rows
        ]

    try:
        page = list_messages(max_results=limit)
        return [
            {
                "id": m.id,
                "sender": m.sender,
                "subject": m.subject,
                "received": m.received,
                "snippet": m.snippet,
                "is_unread": m.is_unread,
            }
            for m in page.messages
        ]
    except GmailServiceError:
        return []


def render() -> None:
    """Render the MailMate AI Dashboard page."""
    st.markdown(
        f"""
        <div class="mm-hero">
            <h1>📬 {APP_NAME}</h1>
            <p>{APP_TAGLINE} • {CURRENT_PHASE}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    try:
        ensure_db()
        today = date.today()
        stats = repo.get_task_stats(today=today)
        open_tasks = repo.list_tasks(statuses=("Pending", "In Progress"))
        now = datetime.now()
        rem_stats = rem_repo.get_reminder_stats(now=now)
        rem_overdue = rem_repo.get_overdue_reminders(now=now)
        rem_due_today = rem_repo.get_reminders_due_today(today=today)
        rem_upcoming = rem_repo.get_pending_reminders(now=now)
        email_metrics = get_dashboard_email_metrics()
        db_error = None
    except Exception as exc:  # noqa: BLE001
        stats = {
            "total": 0,
            "open": 0,
            "overdue": 0,
            "due_today": 0,
            "due_soon": 0,
            "completed": 0,
            "high_priority_open": 0,
        }
        open_tasks = []
        rem_stats = {"due_today": 0, "upcoming": 0, "overdue": 0}
        rem_overdue, rem_due_today, rem_upcoming = [], [], []
        email_metrics = {
            "total_emails": 0,
            "unread_emails": 0,
            "urgent_emails": 0,
            "awaiting_response": 0,
            "recently_processed": [],
        }
        today = date.today()
        db_error = str(exc)

    gmail_auth = get_auth_status(check_profile=False)

    if db_error:
        st.error(f"Could not load task statistics from SQLite: {db_error}")
    elif gmail_auth.authorized:
        st.info("Dashboard connected to live SQLite tasks and read-only Gmail.")
    else:
        st.info(
            "Task data is live from local SQLite. "
            "Connect Gmail in Settings to replace sample emails with your live inbox."
        )

    e1, e2, e3, e4 = st.columns(4)
    e1.metric("Total Emails", email_metrics["total_emails"])
    e2.metric("Unread Emails", email_metrics["unread_emails"])
    e3.metric("Urgent Emails", email_metrics["urgent_emails"])
    e4.metric("Awaiting Response", email_metrics["awaiting_response"])

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Pending Tasks", stats["open"], f"{stats['high_priority_open']} high priority")
    c2.metric("Overdue Tasks", stats["overdue"])
    c3.metric("Tasks Due Today", stats["due_today"])
    c4.metric("Reminders Due Today", rem_stats["due_today"])
    c5.metric("Completed Tasks", stats["completed"])

    st.divider()

    left_col, right_col = st.columns([1.25, 1])

    with left_col:
        st.subheader("Live Tasks Overview")
        if not open_tasks:
            st.info("No open tasks yet. Open the **Tasks** page from the sidebar to create your first task.")
        else:
            for task in open_tasks[:6]:
                with st.container(border=True):
                    st.markdown(
                        f"{STATUS_ICONS[task.status]} `{task.display_id}` **{md_escape(task.description)}**"
                    )
                    meta = [
                        f"{PRIORITY_ICONS[task.priority]} {task.priority}",
                        task.status,
                        task.due_label(today),
                    ]
                    if task.source_email_ref:
                        meta.append(f"📧 {md_escape(task.source_email_ref)}")
                    st.caption(" • ".join(meta))
            if len(open_tasks) > 6:
                st.caption(f"Showing top 6 of {len(open_tasks)} open task(s). View all on the Tasks page.")

        st.subheader("Recently Processed Emails")
        recent_proc = email_metrics.get("recently_processed", [])
        if not recent_proc:
            st.caption("No AI-processed emails cached yet. Open **Inbox** and run AI analysis on an email.")
        else:
            for item in recent_proc[:5]:
                with st.container(border=True):
                    st.markdown(f"**{md_escape(item['subject'])}**")
                    badges = [md_escape(item["sender"]), item["analysis_type"]]
                    if item["classification"]:
                        badges.append(md_escape(str(item["classification"])))
                    if item["priority"]:
                        badges.append(f"Priority: {md_escape(str(item['priority']))}")
                    badges.append(item["created_at"])
                    st.caption(" • ".join(badges))

        if gmail_auth.authorized and not db_error:
            st.subheader("Recent Gmail Emails (Read-Only)")
            recent_gmail = _load_recent_gmail_emails(limit=5)
            if not recent_gmail:
                st.info("No cached Gmail messages yet. Open **Inbox** to load your latest 50 emails.")
            else:
                for email in recent_gmail:
                    unread_tag = "🔵 Unread" if email["is_unread"] else "Read"
                    with st.container(border=True):
                        st.markdown(f"**{md_escape(email['subject'])}**")
                        st.caption(f"{md_escape(email['sender'])} • {email['received']} • {unread_tag}")
                        if email["snippet"]:
                            st.write(md_escape(email["snippet"]))
        else:
            st.subheader("Recent Sample Emails (Offline Preview)")
            for email in SAMPLE_EMAILS:
                action_tag = "Action Required" if email["action_required"] else "FYI"
                with st.container(border=True):
                    st.markdown(f"**{email['subject']}**")
                    st.caption(f"{email['sender']} • {email['received']} • {email['category']} • {action_tag}")
                    st.write(email["summary"])

    with right_col:
        st.subheader("Application Status Indicators")
        with st.container(border=True):
            for item in get_system_status():
                badge_cls = STATE_BADGES.get(item["state"], "mm-badge-pending")
                st.markdown(
                    f"""
                    <div class="mm-status-row">
                        <div>
                            <strong>{item['component']}</strong><br/>
                            <span class="mm-muted">{item['detail']}</span>
                        </div>
                        <span class="mm-badge {badge_cls}">{item['status']}</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        st.subheader("Reminders Overview")
        r1, r2, r3 = st.columns(3)
        r1.metric("Due Today", rem_stats["due_today"])
        r2.metric("Upcoming", rem_stats["upcoming"])
        r3.metric("Overdue", rem_stats["overdue"])

        if rem_overdue:
            st.warning(f"🚨 {len(rem_overdue)} overdue reminder(s):")
            for r in rem_overdue[:3]:
                st.caption(f"• `{r.display_id}` **{md_escape(r.title)}** ({r.remind_at.strftime('%d %b, %I:%M %p')})")
        if rem_due_today:
            st.info(f"📌 {len(rem_due_today)} reminder(s) due today:")
            for r in rem_due_today[:3]:
                st.caption(f"• `{r.display_id}` **{md_escape(r.title)}** ({r.remind_at.strftime('%I:%M %p')})")
        if rem_upcoming:
            st.caption(f"⏳ Next upcoming: `{rem_upcoming[0].display_id}` **{md_escape(rem_upcoming[0].title)}** at {rem_upcoming[0].remind_at.strftime('%d %b, %I:%M %p')}")
        elif not rem_overdue and not rem_due_today:
            st.caption("No scheduled reminders. Open **Reminders** to create one.")


if __name__ == "__main__":
    render()
