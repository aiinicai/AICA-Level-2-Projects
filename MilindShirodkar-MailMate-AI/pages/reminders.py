"""Reminders management page for MailMate AI (Phase 6)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import streamlit as st

from database import reminder_repository as rem_repo
from database import task_repository as task_repo
from database.db import ensure_db
from services.export_service import (
    EXPORTS_DIR,
    build_reminders_csv_bytes,
    build_reminders_docx_bytes,
    build_reminders_xlsx_bytes,
    sync_daily_reminder_exports,
)
from database.models import (
    DEFAULT_RECURRENCE,
    MAX_REMINDER_MESSAGE_LENGTH,
    MAX_REMINDER_TITLE_LENGTH,
    RECURRENCE_OPTIONS,
    Reminder,
    ValidationError,
)
from ui_helpers import md_escape

REM_KEYS = {
    "title": "mm_rem_title",
    "date": "mm_rem_date",
    "time": "mm_rem_time",
    "recurrence": "mm_rem_rec",
    "task": "mm_rem_task",
    "message": "mm_rem_msg",
}


def _flash(msg: str, kind: str = "success") -> None:
    st.session_state["mm_rem_flash"] = (kind, msg)


def _show_flash() -> None:
    flash = st.session_state.pop("mm_rem_flash", None)
    if flash:
        kind, msg = flash
        getattr(st, kind)(msg)


def _default_dt() -> tuple[date, time]:
    soon = (datetime.now() + timedelta(minutes=15)).replace(second=0, microsecond=0)
    return soon.date(), soon.time()


def _init_form_state() -> None:
    d_def, t_def = _default_dt()
    st.session_state.setdefault(REM_KEYS["title"], "")
    st.session_state.setdefault(REM_KEYS["date"], d_def)
    st.session_state.setdefault(REM_KEYS["time"], t_def)
    st.session_state.setdefault(REM_KEYS["recurrence"], DEFAULT_RECURRENCE)
    st.session_state.setdefault(REM_KEYS["task"], None)
    st.session_state.setdefault(REM_KEYS["message"], "")


def _on_create_reminder() -> None:
    state = st.session_state
    d_val = state.get(REM_KEYS["date"]) or date.today()
    t_val = state.get(REM_KEYS["time"]) or time(9, 0)
    remind_dt = datetime.combine(d_val, t_val).replace(second=0, microsecond=0)
    task_id = state.get(REM_KEYS["task"])
    try:
        rem = rem_repo.create_reminder(
            title=state.get(REM_KEYS["title"]),
            remind_at=remind_dt,
            message=state.get(REM_KEYS["message"]) or "",
            task_id=task_id,
            recurrence=state.get(REM_KEYS["recurrence"], DEFAULT_RECURRENCE),
        )
    except ValidationError as exc:
        state["mm_rem_add_err"] = str(exc)
        return
    state.pop("mm_rem_add_err", None)
    d_def, t_def = _default_dt()
    state[REM_KEYS["title"]] = ""
    state[REM_KEYS["date"]] = d_def
    state[REM_KEYS["time"]] = t_def
    state[REM_KEYS["recurrence"]] = DEFAULT_RECURRENCE
    state[REM_KEYS["task"]] = None
    state[REM_KEYS["message"]] = ""
    _flash(f"Scheduled {rem.display_id}: {rem.title} at {rem.remind_at.strftime('%d %b %Y, %I:%M %p')}")


def _on_save_edit(rem_id: int, prefix: str) -> None:
    state = st.session_state
    d_val = state.get(f"{prefix}_rem_ed_date_{rem_id}") or date.today()
    t_val = state.get(f"{prefix}_rem_ed_time_{rem_id}") or time(9, 0)
    remind_dt = datetime.combine(d_val, t_val).replace(second=0, microsecond=0)
    try:
        updated = rem_repo.edit_reminder(
            rem_id,
            title=state.get(f"{prefix}_rem_ed_title_{rem_id}"),
            remind_at=remind_dt,
            recurrence=state.get(f"{prefix}_rem_ed_rec_{rem_id}"),
            message=state.get(f"{prefix}_rem_ed_msg_{rem_id}"),
        )
    except (ValidationError, rem_repo.ReminderNotFoundError) as exc:
        state["mm_rem_edit_err"] = str(exc)
        return
    state.pop("mm_rem_edit_id", None)
    state.pop("mm_rem_edit_err", None)
    _flash(f"Updated {updated.display_id}.")


def _render_reminder_card(rem: Reminder, prefix: str, *, allow_actions: bool) -> None:
    editing = st.session_state.get("mm_rem_edit_id") == rem.id
    with st.container(border=True):
        st.markdown(f"**`{rem.display_id}` {md_escape(rem.title)}**")
        meta = [
            f"Status: `{rem.status}`",
            f"⏰ {rem.remind_at.strftime('%d %b %Y, %I:%M %p')}",
            f"Repeat: `{rem.recurrence}`",
        ]
        if rem.task_id:
            meta.append(f"Task: `TSK-{rem.task_id:04d}`")
        if rem.delivered_at:
            meta.append(f"Delivered: {rem.delivered_at.strftime('%d %b %Y, %I:%M %p')}")
        st.caption(" • ".join(meta))
        if rem.message:
            st.caption(f"💬 {md_escape(rem.message)}")

        if editing:
            with st.form(f"{prefix}_rem_ed_form_{rem.id}"):
                st.text_input(
                    "Title *",
                    value=rem.title,
                    max_chars=MAX_REMINDER_TITLE_LENGTH,
                    key=f"{prefix}_rem_ed_title_{rem.id}",
                )
                c1, c2, c3 = st.columns(3)
                c1.date_input("Date", value=rem.remind_at.date(), key=f"{prefix}_rem_ed_date_{rem.id}")
                c2.time_input("Time", value=rem.remind_at.time(), key=f"{prefix}_rem_ed_time_{rem.id}")
                rec_idx = RECURRENCE_OPTIONS.index(rem.recurrence) if rem.recurrence in RECURRENCE_OPTIONS else 0
                c3.selectbox("Repeat", RECURRENCE_OPTIONS, index=rec_idx, key=f"{prefix}_rem_ed_rec_{rem.id}")
                st.text_area(
                    "Message",
                    value=rem.message,
                    max_chars=MAX_REMINDER_MESSAGE_LENGTH,
                    height=70,
                    key=f"{prefix}_rem_ed_msg_{rem.id}",
                )
                s1, s2, _ = st.columns([1, 1, 3])
                s1.form_submit_button(
                    "💾 Save",
                    type="primary",
                    on_click=_on_save_edit,
                    args=(rem.id, prefix),
                )
                if s2.form_submit_button("Cancel"):
                    st.session_state.pop("mm_rem_edit_id", None)
                    st.session_state.pop("mm_rem_edit_err", None)
                    st.rerun()
            if st.session_state.get("mm_rem_edit_err"):
                st.error(st.session_state["mm_rem_edit_err"])
        elif allow_actions:
            b1, b2, b3, _ = st.columns([1.2, 1, 1.1, 3])
            if b1.button("✅ Complete", key=f"{prefix}_rem_done_{rem.id}"):
                rem_repo.complete_reminder(rem.id)
                _flash(f"{rem.display_id} marked completed.")
                st.rerun()
            if b2.button("✏️ Edit", key=f"{prefix}_rem_edit_{rem.id}"):
                st.session_state["mm_rem_edit_id"] = rem.id
                st.session_state.pop("mm_rem_edit_err", None)
                st.rerun()
            if b3.button("🚫 Cancel", key=f"{prefix}_rem_cancel_{rem.id}"):
                rem_repo.cancel_reminder(rem.id)
                _flash(f"{rem.display_id} cancelled.", "warning")
                st.rerun()


def render() -> None:
    """Render the Reminders page."""
    st.header("⏰ Reminders")
    st.caption("Schedule local reminders with FastAPI polling & duplicate-notification prevention.")

    try:
        ensure_db()
    except Exception as exc:  # noqa: BLE001
        st.error(f"Database unavailable: {exc}")
        return

    _show_flash()
    _init_form_state()

    now = datetime.now()
    stats = rem_repo.get_reminder_stats(now=now)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Due Today", stats["due_today"])
    c2.metric("Upcoming", stats["upcoming"])
    c3.metric("Overdue", stats["overdue"])
    c4.metric("Sent / Completed", stats["sent"] + stats["completed"])

    open_tasks = task_repo.list_tasks(statuses=("Pending", "In Progress"))
    active_by_task = rem_repo.get_active_reminders_by_task()
    available_tasks = [t for t in open_tasks if t.id not in active_by_task]
    task_options: list[int | None] = [None] + [t.id for t in available_tasks]
    task_labels = {t.id: f"{t.display_id} — {t.description[:50]}" for t in available_tasks}

    err = st.session_state.get("mm_rem_add_err")
    with st.expander("➕ Schedule New Reminder", expanded=(stats["total"] == 0) or bool(err)):
        with st.form("mm_add_reminder_form", border=False):
            st.text_input(
                "Reminder Title *",
                key=REM_KEYS["title"],
                max_chars=MAX_REMINDER_TITLE_LENGTH,
                placeholder="e.g. File Q3 TDS return before 5 PM",
            )
            r1, r2, r3, r4 = st.columns([1.1, 1.0, 1.0, 1.5])
            r1.date_input("Date", key=REM_KEYS["date"])
            r2.time_input("Time", key=REM_KEYS["time"])
            r3.selectbox("Repeat", RECURRENCE_OPTIONS, key=REM_KEYS["recurrence"])
            r4.selectbox(
                "Link to Task (optional)",
                options=task_options,
                format_func=lambda tid: "None" if tid is None else task_labels.get(tid, f"TSK-{tid:04d}"),
                key=REM_KEYS["task"],
            )
            st.text_area(
                "Message / Notification Text (optional)",
                key=REM_KEYS["message"],
                max_chars=MAX_REMINDER_MESSAGE_LENGTH,
                height=70,
            )
            st.form_submit_button("Schedule Reminder", type="primary", on_click=_on_create_reminder)
        if err:
            st.error(err)

    pending = rem_repo.get_pending_reminders(now=now)
    overdue = rem_repo.get_overdue_reminders(now=now)
    due_today = rem_repo.get_reminders_due_today(today=now.date())
    history = rem_repo.get_reminder_history()

    if stats["total"] > 0:
        stamp = now.strftime("%Y-%m-%d")
        d1, d2, d3, _ = st.columns([1.2, 1.3, 1.4, 1.5])
        d1.download_button(
            "⬇️ Download CSV",
            data=build_reminders_csv_bytes(now=now),
            file_name=f"MailMate_Reminders_{stamp}.csv",
            mime="text/csv",
            key="mm_rem_dl_csv",
        )
        docx_bytes = build_reminders_docx_bytes(now=now)
        if docx_bytes is not None:
            d2.download_button(
                "⬇️ Download Word (.docx)",
                data=docx_bytes,
                file_name=f"MailMate_Reminders_{stamp}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                key="mm_rem_dl_docx",
            )
        if d3.button("🔄 Sync Today's File", key="mm_rem_sync_daily"):
            sheet_p, docx_p = sync_daily_reminder_exports(now=now)
            st.success(f"Updated today's sheet: `{sheet_p.name}`" + (f" & `{docx_p.name}`" if docx_p else ""))
        st.caption(
            f"📁 Auto-updated daily sheet folder: `{EXPORTS_DIR}` (`MailMate_Reminders_{stamp}.csv` / `.docx`)"
        )

    t_pend, t_over, t_today, t_hist = st.tabs(
        [
            f"⏳ Pending ({len(pending)})",
            f"🚨 Overdue ({len(overdue)})",
            f"📌 Due Today ({len(due_today)})",
            f"📜 History ({len(history)})",
        ]
    )
    with t_pend:
        if not pending:
            st.info("No upcoming pending reminders.")
        for rem in pending:
            _render_reminder_card(rem, "pend", allow_actions=True)
    with t_over:
        if not overdue:
            st.info("No overdue reminders.")
        for rem in overdue:
            _render_reminder_card(rem, "over", allow_actions=True)
    with t_today:
        if not due_today:
            st.info("No reminders scheduled for today.")
        for rem in due_today:
            _render_reminder_card(rem, "today", allow_actions=True)
    with t_hist:
        if not history:
            st.info("No reminder history yet.")
        else:
            if st.session_state.get("mm_rem_confirm_clear_hist"):
                st.warning(
                    f"Clear all {len(history)} completed/sent/cancelled reminder(s) from history? "
                    "Pending and overdue reminders will not be affected."
                )
                hc1, hc2, _ = st.columns([1.4, 1, 3])
                if hc1.button("🗑️ Yes, clear history", type="primary", key="mm_rem_hist_yes"):
                    count = rem_repo.clear_reminder_history()
                    st.session_state.pop("mm_rem_confirm_clear_hist", None)
                    _flash(f"Cleared {count} reminder(s) from history.", "warning")
                    st.rerun()
                if hc2.button("Cancel", key="mm_rem_hist_no"):
                    st.session_state.pop("mm_rem_confirm_clear_hist", None)
                    st.rerun()
            else:
                if st.button("🗑️ Clear History", key="mm_rem_clear_hist"):
                    st.session_state["mm_rem_confirm_clear_hist"] = True
                    st.rerun()

            for rem in history:
                _render_reminder_card(rem, "hist", allow_actions=False)


if __name__ == "__main__":
    render()
