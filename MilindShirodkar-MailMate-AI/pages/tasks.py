"""Task management page for MailMate AI (Phase 2 – SQLite backed)."""

from __future__ import annotations

from datetime import date, datetime, time

import streamlit as st

from database import reminder_repository as rem_repo
from database import task_repository as task_repo
from database import task_repository as repo
from services.export_service import (
    build_task_board_csv_bytes,
    build_task_board_docx_bytes,
    build_task_board_xlsx_bytes,
)
from database.db import ensure_db, get_setting
from database.models import (
    DEFAULT_CATEGORY,
    DEFAULT_PRIORITY,
    DEFAULT_RECURRENCE,
    MAX_DESCRIPTION_LENGTH,
    MAX_NOTES_LENGTH,
    MAX_SOURCE_REF_LENGTH,
    OPEN_STATUSES,
    PRIORITIES,
    RECURRENCE_OPTIONS,
    STATUSES,
    TASK_CATEGORIES,
    Task,
    ValidationError,
    format_display_date,
)
from ui_helpers import PRIORITY_ICONS, STATUS_ICONS, md_escape

DATE_MIN = date(2000, 1, 1)
DATE_MAX = date(2100, 12, 31)
DATE_WIDGET_FORMAT = "DD/MM/YYYY"

ADD_KEYS = {
    "description": "mm_new_desc",
    "category": "mm_new_category",
    "assigned_to": "mm_new_assigned",
    "priority": "mm_new_priority",
    "status": "mm_new_status",
    "no_due": "mm_new_no_due",
    "due": "mm_new_due",
    "source_ref": "mm_new_ref",
    "notes": "mm_new_notes",
}


# ---------------------------------------------------------------------------
# Session-state helpers
# ---------------------------------------------------------------------------
def _flash(message: str, kind: str = "success") -> None:
    st.session_state["mm_flash"] = (kind, message)


def _show_flash() -> None:
    flash = st.session_state.pop("mm_flash", None)
    if flash:
        kind, message = flash
        getattr(st, kind)(message)


def _default_priority() -> str:
    value = get_setting("default_task_priority", DEFAULT_PRIORITY)
    return value if value in PRIORITIES else DEFAULT_PRIORITY


def _add_form_defaults() -> dict:
    return {
        ADD_KEYS["description"]: "",
        ADD_KEYS["category"]: DEFAULT_CATEGORY,
        ADD_KEYS["assigned_to"]: "",
        ADD_KEYS["priority"]: _default_priority(),
        ADD_KEYS["status"]: "Pending",
        ADD_KEYS["no_due"]: False,
        ADD_KEYS["due"]: date.today(),
        ADD_KEYS["source_ref"]: "",
        ADD_KEYS["notes"]: "",
    }


def _init_add_form_state() -> None:
    for key, value in _add_form_defaults().items():
        st.session_state.setdefault(key, value)


# ---------------------------------------------------------------------------
# Callbacks (run before the script reruns)
# ---------------------------------------------------------------------------
def _on_add_task() -> None:
    state = st.session_state
    try:
        task = repo.create_task(
            description=state.get(ADD_KEYS["description"]),
            due_date=None if state.get(ADD_KEYS["no_due"]) else state.get(ADD_KEYS["due"]),
            priority=state.get(ADD_KEYS["priority"]),
            status=state.get(ADD_KEYS["status"]),
            category=state.get(ADD_KEYS["category"], DEFAULT_CATEGORY),
            assigned_to=state.get(ADD_KEYS["assigned_to"], ""),
            notes=state.get(ADD_KEYS["notes"]),
            source_email_ref=state.get(ADD_KEYS["source_ref"]),
        )
    except ValidationError as exc:
        state["mm_add_error"] = str(exc)
        return
    state.pop("mm_add_error", None)
    for key, value in _add_form_defaults().items():
        state[key] = value
    _flash(f"Created {task.display_id}: {task.description}")


def _on_request_complete(task_id: int) -> None:
    st.session_state["mm_complete_id"] = task_id
    st.session_state.pop("mm_edit_id", None)
    st.session_state.pop("mm_delete_id", None)
    st.session_state.pop("mm_complete_error", None)


def _on_cancel_complete() -> None:
    st.session_state.pop("mm_complete_id", None)
    st.session_state.pop("mm_complete_error", None)


def _on_confirm_complete(task_id: int, prefix: str) -> None:
    how = (st.session_state.get(f"{prefix}_comp_note_{task_id}") or "").strip()
    if not how:
        st.session_state["mm_complete_error"] = "Please explain how this task was completed before marking it complete."
        return
    try:
        current = repo.get_task(task_id)
        if current is None:
            _on_cancel_complete()
            _flash(f"TSK-{task_id:04d} no longer exists.", "error")
            return
        existing_notes = (current.notes or "").strip()
        completion_entry = f"Completed: {how}"
        updated_notes = f"{existing_notes}\n{completion_entry}" if existing_notes else completion_entry
        task = repo.update_task(task_id, status="Completed", notes=updated_notes)
        _on_cancel_complete()
        _flash(f"{task.display_id} marked as completed. 🎉")
    except (repo.TaskNotFoundError, ValidationError) as exc:
        st.session_state["mm_complete_error"] = str(exc)


def _on_reopen(task_id: int) -> None:
    try:
        task = repo.reopen_task(task_id)
        _flash(f"{task.display_id} reopened (status set to Pending).", "info")
    except (repo.TaskNotFoundError, ValidationError) as exc:
        _flash(str(exc), "error")


def _on_start_edit(task_id: int) -> None:
    st.session_state["mm_edit_id"] = task_id
    st.session_state.pop("mm_delete_id", None)
    st.session_state.pop("mm_complete_id", None)
    st.session_state.pop("mm_edit_error", None)


def _on_cancel_edit() -> None:
    st.session_state.pop("mm_edit_id", None)
    st.session_state.pop("mm_edit_error", None)


def _on_save_edit(task_id: int, prefix: str) -> None:
    state = st.session_state

    def field(name: str):
        return state.get(f"{prefix}_edit_{name}_{task_id}")

    try:
        if field("status") == "Completed" and not (field("notes") or "").strip():
            state["mm_edit_error"] = "Please describe how the task was completed in Notes before setting status to Completed."
            return
        task = repo.update_task(
            task_id,
            description=field("desc"),
            category=field("category"),
            assigned_to=field("assigned"),
            priority=field("priority"),
            status=field("status"),
            due_date=None if field("no_due") else field("due"),
            source_email_ref=field("ref"),
            notes=field("notes"),
        )
    except ValidationError as exc:
        state["mm_edit_error"] = str(exc)
        return
    except repo.TaskNotFoundError as exc:
        _on_cancel_edit()
        _flash(str(exc), "error")
        return
    _on_cancel_edit()
    _flash(f"Saved changes to {task.display_id}.")


def _on_request_delete(task_id: int) -> None:
    st.session_state["mm_delete_id"] = task_id
    st.session_state.pop("mm_edit_id", None)
    st.session_state.pop("mm_complete_id", None)


def _on_cancel_delete() -> None:
    st.session_state.pop("mm_delete_id", None)


def _on_confirm_delete(task_id: int) -> None:
    st.session_state.pop("mm_delete_id", None)
    try:
        deleted = repo.delete_task(task_id)
    except ValidationError as exc:
        _flash(str(exc), "error")
        return
    if deleted:
        _flash(f"TSK-{task_id:04d} deleted permanently.", "warning")
    else:
        _flash(f"TSK-{task_id:04d} no longer exists.", "error")


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------
def _render_metrics(stats: dict[str, int]) -> None:
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Open Tasks", stats["open"])
    c2.metric("Overdue", stats["overdue"])
    c3.metric("Due Today", stats["due_today"])
    c4.metric("Next 7 Days", stats["due_soon"])
    c5.metric("Completed", stats["completed"])


def _render_add_form(has_tasks: bool) -> None:
    _init_add_form_state()
    error = st.session_state.get("mm_add_error")
    with st.expander("➕ Add New Task", expanded=(not has_tasks) or bool(error)):
        with st.form("mm_add_task_form", border=False):
            st.text_area(
                "Task description *",
                key=ADD_KEYS["description"],
                max_chars=MAX_DESCRIPTION_LENGTH,
                placeholder="e.g. Reply to Prof. Sharma about the Milestone 1 review",
                height=80,
            )
            c1, c2, c3, c4 = st.columns(4)
            c1.selectbox("Category", TASK_CATEGORIES, key=ADD_KEYS["category"])
            c2.selectbox("Priority", PRIORITIES, key=ADD_KEYS["priority"])
            c3.selectbox("Status", OPEN_STATUSES, key=ADD_KEYS["status"])
            c4.date_input(
                "Due date",
                key=ADD_KEYS["due"],
                min_value=DATE_MIN,
                max_value=DATE_MAX,
                format=DATE_WIDGET_FORMAT,
            )
            st.checkbox("No due date", key=ADD_KEYS["no_due"])
            a1, a2 = st.columns(2)
            a1.text_input(
                "Assign to Staff (optional)",
                key=ADD_KEYS["assigned_to"],
                max_chars=120,
                placeholder="e.g. Rahul / Audit Team",
            )
            a2.text_input(
                "Source email reference (optional)",
                key=ADD_KEYS["source_ref"],
                max_chars=MAX_SOURCE_REF_LENGTH,
                placeholder="e.g. email subject or Gmail message ID",
            )
            st.text_area(
                "Notes (optional)",
                key=ADD_KEYS["notes"],
                max_chars=MAX_NOTES_LENGTH,
                height=80,
            )
            st.form_submit_button("Add Task", type="primary", key="mm_add_submit", on_click=_on_add_task)
        if error:
            st.error(error)


def _render_edit_form(task: Task, prefix: str) -> None:
    def key(name: str) -> str:
        return f"{prefix}_edit_{name}_{task.id}"

    with st.form(f"{prefix}_edit_form_{task.id}"):
        st.markdown(f"**Editing {task.display_id}**")
        st.text_area(
            "Task description *",
            value=task.description,
            key=key("desc"),
            max_chars=MAX_DESCRIPTION_LENGTH,
            height=80,
        )
        c1, c2, c3, c4 = st.columns(4)
        cat_idx = TASK_CATEGORIES.index(task.category) if task.category in TASK_CATEGORIES else TASK_CATEGORIES.index(DEFAULT_CATEGORY)
        c1.selectbox("Category", TASK_CATEGORIES, index=cat_idx, key=key("category"))
        c2.selectbox("Priority", PRIORITIES, index=PRIORITIES.index(task.priority), key=key("priority"))
        c3.selectbox("Status", STATUSES, index=STATUSES.index(task.status), key=key("status"))
        c4.date_input(
            "Due date",
            value=task.due_date or date.today(),
            key=key("due"),
            min_value=DATE_MIN,
            max_value=DATE_MAX,
            format=DATE_WIDGET_FORMAT,
        )
        st.checkbox("No due date", value=task.due_date is None, key=key("no_due"))
        a1, a2 = st.columns(2)
        a1.text_input(
            "Assign to Staff (optional)",
            value=task.assigned_to,
            key=key("assigned"),
            max_chars=120,
        )
        a2.text_input(
            "Source email reference (optional)",
            value=task.source_email_ref or "",
            key=key("ref"),
            max_chars=MAX_SOURCE_REF_LENGTH,
        )
        st.text_area("Notes", value=task.notes, key=key("notes"), max_chars=MAX_NOTES_LENGTH, height=80)
        s1, s2, _ = st.columns([1, 1, 3])
        s1.form_submit_button(
            "💾 Save",
            type="primary",
            key=key("save"),
            on_click=_on_save_edit,
            args=(task.id, prefix),
        )
        s2.form_submit_button("Cancel", key=key("cancel"), on_click=_on_cancel_edit)
    error = st.session_state.get("mm_edit_error")
    if error:
        st.error(error)


def _render_complete_confirm(task: Task, prefix: str) -> None:
    st.info(f"Confirm completion of **{task.display_id}**: describe how it was completed.")
    st.text_area(
        "How was this task completed? *",
        key=f"{prefix}_comp_note_{task.id}",
        placeholder="e.g., Filed TDS return (Ack #...) / Sent confirmation email to client",
        height=75,
    )
    error = st.session_state.get("mm_complete_error")
    if error:
        st.error(error)
    c1, c2, _ = st.columns([1.6, 1, 3])
    c1.button(
        "✅ Confirm Complete",
        key=f"{prefix}_comp_yes_{task.id}",
        type="primary",
        on_click=_on_confirm_complete,
        args=(task.id, prefix),
    )
    c2.button("Cancel", key=f"{prefix}_comp_no_{task.id}", on_click=_on_cancel_complete)


def _on_request_remind(task_id: int) -> None:
    st.session_state["mm_remind_id"] = task_id
    st.session_state.pop("mm_edit_id", None)
    st.session_state.pop("mm_delete_id", None)
    st.session_state.pop("mm_complete_id", None)
    st.session_state.pop("mm_remind_error", None)


def _on_cancel_remind() -> None:
    st.session_state.pop("mm_remind_id", None)
    st.session_state.pop("mm_remind_error", None)


def _on_save_task_reminder(task_id: int, prefix: str, existing_rem_id: int | None = None) -> None:
    state = st.session_state
    d_val = state.get(f"{prefix}_rem_date_{task_id}") or date.today()
    t_val = state.get(f"{prefix}_rem_time_{task_id}") or time(9, 0)
    remind_dt = datetime.combine(d_val, t_val).replace(second=0, microsecond=0)
    try:
        if existing_rem_id is not None:
            rem = rem_repo.edit_reminder(
                existing_rem_id,
                title=state.get(f"{prefix}_rem_title_{task_id}"),
                remind_at=remind_dt,
                message=state.get(f"{prefix}_rem_msg_{task_id}") or "",
                recurrence=state.get(f"{prefix}_rem_rec_{task_id}", DEFAULT_RECURRENCE),
            )
            msg = f"Updated {rem.display_id} for TSK-{task_id:04d} ({rem.remind_at.strftime('%d %b %Y, %I:%M %p')})."
        else:
            rem = rem_repo.create_reminder(
                title=state.get(f"{prefix}_rem_title_{task_id}"),
                remind_at=remind_dt,
                message=state.get(f"{prefix}_rem_msg_{task_id}") or "",
                task_id=task_id,
                recurrence=state.get(f"{prefix}_rem_rec_{task_id}", DEFAULT_RECURRENCE),
            )
            msg = f"Scheduled {rem.display_id} for TSK-{task_id:04d} at {rem.remind_at.strftime('%d %b %Y, %I:%M %p')}."
    except (ValidationError, rem_repo.ReminderNotFoundError) as exc:
        state["mm_remind_error"] = str(exc)
        return
    _on_cancel_remind()
    _flash(msg)


def _render_task_remind_form(task: Task, prefix: str, active_rem=None) -> None:
    if active_rem is not None:
        st.info(
            f"**{task.display_id}** already has active reminder **{active_rem.display_id}**. "
            "Edit it below:"
        )
        init_title = active_rem.title
        init_date = active_rem.remind_at.date()
        init_time = active_rem.remind_at.time()
        init_rec_idx = RECURRENCE_OPTIONS.index(active_rem.recurrence) if active_rem.recurrence in RECURRENCE_OPTIONS else 0
        init_msg = active_rem.message
        btn_label = f"💾 Update {active_rem.display_id}"
        existing_id = active_rem.id
    else:
        st.info(f"Schedule a reminder linked to **{task.display_id}**")
        init_title = task.description[:200]
        init_date = task.due_date or date.today()
        init_time = time(9, 0)
        init_rec_idx = 0
        init_msg = task.source_email_ref or ""
        btn_label = "⏰ Schedule"
        existing_id = None

    with st.form(f"{prefix}_rem_form_{task.id}"):
        st.text_input("Reminder Title *", value=init_title, key=f"{prefix}_rem_title_{task.id}")
        c1, c2, c3 = st.columns(3)
        c1.date_input("Date", value=init_date, key=f"{prefix}_rem_date_{task.id}")
        c2.time_input("Time", value=init_time, key=f"{prefix}_rem_time_{task.id}")
        c3.selectbox("Repeat", RECURRENCE_OPTIONS, index=init_rec_idx, key=f"{prefix}_rem_rec_{task.id}")
        st.text_input(
            "Message (optional)",
            value=init_msg,
            key=f"{prefix}_rem_msg_{task.id}",
        )
        s1, s2, _ = st.columns([1.6, 1, 3])
        s1.form_submit_button(
            btn_label,
            type="primary",
            on_click=_on_save_task_reminder,
            args=(task.id, prefix, existing_id),
        )
        s2.form_submit_button("Cancel", on_click=_on_cancel_remind)
    if st.session_state.get("mm_remind_error"):
        st.error(st.session_state["mm_remind_error"])


def _render_delete_confirm(task: Task, prefix: str) -> None:
    st.warning(f"Delete **{task.display_id}** permanently? This cannot be undone.")
    c1, c2, _ = st.columns([1.3, 1, 3])
    c1.button(
        "🗑️ Yes, delete",
        key=f"{prefix}_del_yes_{task.id}",
        type="primary",
        on_click=_on_confirm_delete,
        args=(task.id,),
    )
    c2.button("Cancel", key=f"{prefix}_del_no_{task.id}", on_click=_on_cancel_delete)


def _render_task_card(task: Task, prefix: str, today: date) -> None:
    editing = st.session_state.get("mm_edit_id") == task.id
    deleting = st.session_state.get("mm_delete_id") == task.id
    completing = st.session_state.get("mm_complete_id") == task.id
    reminding = st.session_state.get("mm_remind_id") == task.id

    with st.container(border=True):
        description = md_escape(task.description)
        title = f"~~{description}~~" if task.is_completed else f"**{description}**"
        st.markdown(f"{STATUS_ICONS[task.status]} `{task.display_id}` {title}")

        meta = [
            f"🏷️ {task.category}",
            f"{PRIORITY_ICONS[task.priority]} {task.priority} priority",
            task.status,
            task.due_label(today),
            f"Created {format_display_date(task.created_at)}",
        ]
        if task.assigned_to:
            meta.append(f"👤 {md_escape(task.assigned_to)}")
        if task.completed_at:
            meta.append(f"Completed {format_display_date(task.completed_at)}")
        if task.source_email_ref:
            meta.append(f"📧 {md_escape(task.source_email_ref)}")
        st.caption(" • ".join(meta))
        if task.notes:
            st.caption(f"📝 {md_escape(task.notes)}")

        active_rem = rem_repo.get_active_reminder_for_task(task.id) if not task.is_completed else None
        if editing:
            _render_edit_form(task, prefix)
        elif completing:
            _render_complete_confirm(task, prefix)
        elif reminding:
            _render_task_remind_form(task, prefix, active_rem=active_rem)
        elif deleting:
            _render_delete_confirm(task, prefix)
        else:
            c1, c2, c3, c4, _ = st.columns([1.2, 1.35, 1.0, 1.0, 2.0])
            if task.is_completed:
                c1.button("↩️ Reopen", key=f"{prefix}_reopen_{task.id}", on_click=_on_reopen, args=(task.id,))
            else:
                c1.button(
                    "✅ Complete", key=f"{prefix}_complete_{task.id}", on_click=_on_request_complete, args=(task.id,)
                )
                remind_label = f"⏰ Edit {active_rem.display_id}" if active_rem is not None else "⏰ Remind"
                c2.button(
                    remind_label, key=f"{prefix}_remind_{task.id}", on_click=_on_request_remind, args=(task.id,)
                )
            c3.button("✏️ Edit", key=f"{prefix}_edit_{task.id}", on_click=_on_start_edit, args=(task.id,))
            c4.button(
                "🗑️ Delete", key=f"{prefix}_delete_{task.id}", on_click=_on_request_delete, args=(task.id,)
            )


def _render_task_list(tasks: list[Task], prefix: str, today: date, empty_message: str) -> None:
    if not tasks:
        st.info(empty_message)
        return
    for task in tasks:
        _render_task_card(task, prefix, today)


def _render_duplicate_finder() -> None:
    d_col1, d_col2 = st.columns([1.6, 3.4])
    if d_col1.button("🔍 Find Possible Duplicates", key="mm_btn_find_dupes"):
        st.session_state["mm_show_dupes"] = True

    if st.session_state.get("mm_show_dupes"):
        groups = repo.find_possible_duplicate_groups(include_completed=False)
        with st.container(border=True):
            h1, h2 = st.columns([4, 1])
            h1.markdown(f"**Duplicate Check Results ({len(groups)} group(s) found)**")
            if h2.button("Close", key="mm_close_dupes"):
                st.session_state["mm_show_dupes"] = False
                st.rerun()
            if not groups:
                st.success("No duplicate open tasks detected.")
            else:
                for g_idx, grp in enumerate(groups, start=1):
                    st.warning(f"Group {g_idx} — {grp['reason']}")
                    for t in grp["tasks"]:
                        r1, r2 = st.columns([4.5, 1])
                        r1.markdown(
                            f"- `{t.display_id}` **{md_escape(t.description)}** "
                            f"(🏷️ {t.category} • {t.priority} • {t.due_label(date.today())})"
                        )
                        if r2.button("🗑️ Delete", key=f"dupe_del_{g_idx}_{t.id}"):
                            repo.delete_task(t.id)
                            _flash(f"Deleted duplicate {t.display_id}.", "warning")
                            st.rerun()


def _on_clear_filters() -> None:
    st.session_state["mm_filter_search"] = ""
    st.session_state["mm_filter_category"] = []
    st.session_state["mm_filter_status"] = []
    st.session_state["mm_filter_priority"] = []


def _render_all_tasks_tab(today: date, total: int) -> None:
    c1, c2, c3, c4 = st.columns([1.8, 1.2, 1.1, 1.1])
    search = c1.text_input(
        "Search tasks",
        key="mm_filter_search",
        placeholder="Description, notes, source or ID (e.g. TSK-0003)",
    )
    categories = c2.multiselect("Category", TASK_CATEGORIES, default=[], key="mm_filter_category")
    statuses = c3.multiselect("Status", STATUSES, default=list(OPEN_STATUSES), key="mm_filter_status")
    priorities = c4.multiselect("Priority", PRIORITIES, default=list(PRIORITIES), key="mm_filter_priority")

    tasks = repo.list_tasks(statuses=statuses, priorities=priorities, categories=categories, search=search)
    cap_col, clr_col = st.columns([4, 1])
    cap_col.caption(
        f"Showing {len(tasks)} of {total} task(s). "
        "Empty category/status/priority filter = show all. Completed tasks are hidden by default."
    )
    clr_col.button("🧹 Clear Filters", key="mm_clear_filters", on_click=_on_clear_filters)
    _render_task_list(tasks, "all", today, "No tasks match the current filters.")


def render() -> None:
    """Render the Tasks page."""
    st.header("✅ Tasks")
    st.caption("Create, edit, complete and track your tasks. Data is saved locally in SQLite.")

    try:
        ensure_db()
    except Exception as exc:  # noqa: BLE001
        st.error(f"Database unavailable: {exc}")
        return

    _show_flash()

    today = date.today()
    stats = repo.get_task_stats(today=today)
    _render_metrics(stats)
    if stats["total"] > 0:
        now_tb = datetime.now()
        stamp_tb = now_tb.strftime("%Y-%m-%d")
        ex1, ex2, _ = st.columns([1.2, 1.3, 2.5])
        ex1.download_button(
            "⬇️ Task Board (CSV)",
            data=build_task_board_csv_bytes(now=now_tb),
            file_name=f"MailMate_TaskBoard_{stamp_tb}.csv",
            mime="text/csv",
            key="mm_tb_dl_csv",
        )
        docx_tb = build_task_board_docx_bytes(now=now_tb)
        if docx_tb is not None:
            ex2.download_button(
                "⬇️ Task Board (Word)",
                data=docx_tb,
                file_name=f"MailMate_TaskBoard_{stamp_tb}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                key="mm_tb_dl_docx",
            )
    _render_add_form(has_tasks=stats["total"] > 0)
    _render_duplicate_finder()

    overdue = repo.get_overdue_tasks(today=today)
    due_today = repo.get_tasks_due_today(today=today)
    due_soon = repo.get_tasks_due_soon(days=7, today=today)

    tab_all, tab_overdue, tab_today, tab_soon = st.tabs(
        [
            f"📋 All Tasks ({stats['total']})",
            f"🚨 Overdue ({len(overdue)})",
            f"📌 Due Today ({len(due_today)})",
            f"🗓️ Next 7 Days ({len(due_soon)})",
        ]
    )
    with tab_all:
        _render_all_tasks_tab(today, stats["total"])
    with tab_overdue:
        _render_task_list(overdue, "overdue", today, "Nothing overdue. 👍")
    with tab_today:
        _render_task_list(due_today, "today", today, "No open tasks due today.")
    with tab_soon:
        st.caption("Open tasks due from tomorrow up to 7 days ahead.")
        _render_task_list(due_soon, "soon", today, "No open tasks due in the next 7 days.")


if __name__ == "__main__":
    render()
