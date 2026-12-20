"""Inbox, Gmail (Read-Only) & Local AI Email Analysis page for MailMate AI (Phase 4)."""

from __future__ import annotations

import json
from datetime import date

import streamlit as st

from config import SAMPLE_EMAILS, get_ai_config
from database import analysis_repository as analysis_repo
from database import task_repository as task_repo
from database.db import get_setting, set_setting
from database.models import PRIORITIES, TASK_CATEGORIES, ValidationError
from services.ai_service import (
    AIServiceError,
    ClassificationResult,
    REPLY_TONES,
    analyze_conversation,
    analyze_email,
    assess_reply_eligibility,
    check_health,
    draft_reply,
    extract_tasks_from_email,
    prepare_thread_email,
)
from services.gmail_service import (
    DEFAULT_PAGE_SIZE,
    GmailMessage,
    GmailServiceError,
    build_search_query,
    get_auth_status,
    get_thread,
    list_messages,
)
from ui_helpers import md_escape

SPAM_SAMPLE_KEY = "spam_sample_ids"
SPAM_GMAIL_KEY = "spam_gmail_ids"


# ---------------------------------------------------------------------------
# Local Spam / Quarantine persistence
# ---------------------------------------------------------------------------
def _load_spam_ids(setting_key: str) -> set[str]:
    raw = get_setting(setting_key, "[]")
    try:
        data = json.loads(raw or "[]")
        return {str(item) for item in data} if isinstance(data, list) else set()
    except ValueError:
        return set()


def _save_spam_ids(setting_key: str, spam_ids: set[str]) -> None:
    set_setting(setting_key, json.dumps(sorted(spam_ids)))


def _move_to_spam(setting_key: str, email_id: str) -> None:
    spam_ids = _load_spam_ids(setting_key)
    spam_ids.add(email_id)
    _save_spam_ids(setting_key, spam_ids)


def _restore_from_spam(setting_key: str, email_id: str) -> None:
    spam_ids = _load_spam_ids(setting_key)
    spam_ids.discard(email_id)
    _save_spam_ids(setting_key, spam_ids)


def _render_bullets(title: str, items: tuple[str, ...]) -> None:
    st.markdown(f"**{title}**")
    if not items:
        st.caption("None identified.")
        return
    for item in items:
        st.markdown(f"- {item}")


def _gmail_to_dict(msg: GmailMessage) -> dict:
    return {
        "id": msg.id,
        "thread_id": msg.thread_id,
        "sender": msg.sender,
        "recipients": msg.recipients,
        "subject": msg.subject,
        "received": msg.received,
        "body": msg.body,
        "snippet": msg.snippet,
        "is_unread": msg.is_unread,
        "is_starred": msg.is_starred,
        "is_important": msg.is_important,
    }


def _gmail_badges(email: dict) -> str:
    badges: list[str] = []
    if email.get("is_unread"):
        badges.append("🔵 Unread")
    if email.get("is_starred"):
        badges.append("⭐ Starred")
    if email.get("is_important"):
        badges.append("❗ Important")
    return " • ".join(badges)


# ---------------------------------------------------------------------------
# Sample email selector (Phase 3 offline mode)
# ---------------------------------------------------------------------------
def _render_email_list_and_pick(pool: list[dict], state_key: str) -> dict:
    """Render a clean multi-email inbox list and return the opened email."""
    valid_ids = {e["id"] for e in pool}
    current_id = st.session_state.get(state_key)
    if current_id not in valid_ids:
        current_id = pool[0]["id"]
        st.session_state[state_key] = current_id

    st.caption(f"Showing {len(pool)} email(s) — click **Open** to view & analyze below.")
    with st.container(border=True):
        for e in pool:
            is_open = e["id"] == current_id
            flags = _gmail_badges(e)
            c_info, c_btn = st.columns([5, 1])
            with c_info:
                prefix = "▶ " if is_open else ""
                unread_dot = "🔵 " if e.get("is_unread") else ""
                star = "⭐ " if e.get("is_starred") else ""
                st.markdown(f"{prefix}{unread_dot}{star}**{md_escape(e['subject'])}**")
                meta = [md_escape(e["sender"]), e["received"]]
                if flags:
                    meta.append(flags)
                st.caption(" • ".join(meta))
            with c_btn:
                btn_label = "Opened" if is_open else "Open"
                if st.button(
                    btn_label,
                    key=f"open_{state_key}_{e['id']}",
                    type="primary" if is_open else "secondary",
                    disabled=is_open,
                ):
                    st.session_state[state_key] = e["id"]
                    st.rerun()

    return next(e for e in pool if e["id"] == st.session_state[state_key])


def _select_sample_email(spam_ids: set[str]) -> tuple[dict | None, bool]:
    use_custom = st.toggle("Test with a custom sample email", value=False, key="mm_inbox_custom_toggle")
    if use_custom:
        with st.container(border=True):
            c1, c2 = st.columns(2)
            sender = c1.text_input("Sender", value="finance@vendor.example", key="mm_custom_sender")
            received = c2.text_input("Received", value="Today, 02:00 PM", key="mm_custom_received")
            subject = st.text_input("Subject", value="Invoice #INV-2045 Payment Reminder", key="mm_custom_subject")
            body = st.text_area(
                "Email Body",
                value="Hi, please confirm payment of INR 12,500 for Invoice #INV-2045 by Friday 5:00 PM.",
                height=140,
                key="mm_custom_body",
            )
        return (
            {
                "id": "CUSTOM",
                "sender": sender,
                "recipients": "me",
                "subject": subject,
                "received": received,
                "body": body,
            },
            False,
        )

    inbox_emails = [e for e in SAMPLE_EMAILS if e["id"] not in spam_ids]
    spam_emails = [e for e in SAMPLE_EMAILS if e["id"] in spam_ids]

    folder = st.radio(
        "Folder",
        options=["Inbox", "Spam"],
        format_func=lambda f: f"📥 Inbox ({len(inbox_emails)})" if f == "Inbox" else f"🚫 Spam / Quarantine ({len(spam_emails)})",
        horizontal=True,
        key="mm_inbox_folder",
    )
    pool = inbox_emails if folder == "Inbox" else spam_emails

    if not pool:
        st.info("No emails in this folder." if folder == "Spam" else "Your Inbox is empty.")
        return None, folder == "Spam"

    search_query = st.text_input(
        "Filter emails",
        placeholder="Filter by sender, subject, or body...",
        key="mm_inbox_search",
    )
    filtered = [
        email
        for email in pool
        if not search_query
        or search_query.lower() in email["subject"].lower()
        or search_query.lower() in email["sender"].lower()
        or search_query.lower() in email.get("body", "").lower()
    ]
    if not filtered:
        st.warning("No emails match your filter.")
        return None, folder == "Spam"

    return _render_email_list_and_pick(filtered, f"mm_opened_sample_{folder}"), folder == "Spam"


# ---------------------------------------------------------------------------
# Live Gmail selector (Phase 4)
# ---------------------------------------------------------------------------
def _on_clear_search_inputs() -> None:
    """Clear only the search form fields without fetching from Gmail."""
    for key in ("mm_gm_sender", "mm_gm_subject", "mm_gm_keyword"):
        st.session_state[key] = ""
    for flag in ("mm_gm_use_dates", "mm_gm_unread", "mm_gm_starred", "mm_gm_important"):
        st.session_state[flag] = False
    st.session_state["mm_gm_after"] = date.today()
    st.session_state["mm_gm_before"] = date.today()


def _on_reset_gmail_filters() -> None:
    """Clear search inputs and reload today's latest inbox emails."""
    _on_clear_search_inputs()
    st.session_state["mm_gm_use_dates"] = True
    st.session_state["mm_gmail_token_history"] = [None]
    st.session_state["mm_gmail_query"] = build_search_query(after_date=date.today())
    st.session_state["mm_opened_gmail_Inbox_subpage"] = 0
    st.session_state.pop("mm_gmail_page", None)


def _on_page_size_change() -> None:
    st.session_state["mm_gmail_token_history"] = [None]
    st.session_state["mm_opened_gmail_Inbox_subpage"] = 0
    st.session_state.pop("mm_gmail_page", None)


def _fetch_gmail_page(query: str, page_token: str | None, max_results: int = DEFAULT_PAGE_SIZE) -> None:
    try:
        page = list_messages(max_results=max_results, page_token=page_token, query=query)
        st.session_state["mm_gmail_page"] = page
        st.session_state["mm_gmail_query"] = query
        st.session_state["mm_gmail_error"] = None
    except GmailServiceError as exc:
        st.session_state["mm_gmail_error"] = str(exc)


def _select_gmail_email(spam_ids: set[str]) -> tuple[dict | None, bool]:
    auth = get_auth_status(check_profile=False)
    if not auth.authorized:
        st.warning(auth.error or "Gmail is not authorized yet.")
        st.info("Go to **Settings → Gmail Integration** to configure `credentials.json` and authorize read-only access.")
        return None, False

    # Default to today's emails on first Inbox open
    st.session_state.setdefault("mm_gm_use_dates", True)
    st.session_state.setdefault("mm_gm_after", date.today())
    st.session_state.setdefault("mm_gm_before", date.today())
    st.session_state.setdefault("mm_gmail_query", build_search_query(after_date=date.today()))

    with st.expander("🔍 Search & Filter Gmail (Read-Only)", expanded=False):
        with st.form("mm_gmail_search_form", border=False):
            c1, c2, c3 = st.columns(3)
            sender = c1.text_input("Sender", placeholder="e.g. prof@university.edu", key="mm_gm_sender")
            subject = c2.text_input("Subject", placeholder="e.g. Invoice", key="mm_gm_subject")
            keyword = c3.text_input("Keyword", placeholder="Any text in email", key="mm_gm_keyword")

            f1, f2, f3, f4 = st.columns(4)
            use_dates = f1.checkbox("Filter by date", key="mm_gm_use_dates")
            unread_only = f2.checkbox("Unread", key="mm_gm_unread")
            starred_only = f3.checkbox("Starred", key="mm_gm_starred")
            important_only = f4.checkbox("Important", key="mm_gm_important")

            d1, d2 = st.columns(2)
            after_d = d1.date_input("From date", key="mm_gm_after")
            before_d = d2.date_input("To date", key="mm_gm_before")

            s1, s2 = st.columns([1, 4])
            submitted = s1.form_submit_button("Search Gmail", type="primary")
            s2.form_submit_button("Reset Filters", on_click=_on_clear_search_inputs)

        if submitted:
            query = build_search_query(
                sender=sender,
                subject=subject,
                keyword=keyword,
                after_date=after_d if use_dates else None,
                before_date=before_d if use_dates else None,
                unread_only=unread_only,
                starred_only=starred_only,
                important_only=important_only,
            )
            st.session_state["mm_gmail_token_history"] = [None]
            page_size_now = int(st.session_state.get("mm_gm_page_size", DEFAULT_PAGE_SIZE))
            _fetch_gmail_page(query=query, page_token=None, max_results=page_size_now)

    # Top controls: Refresh + Today + Per page + Gmail Pagination
    c_ref, c_clr, c_size, c_prev, c_next, c_info = st.columns([1.15, 1.15, 0.9, 1.0, 1.0, 1.8])
    page_size = int(
        c_size.selectbox(
            "Per page",
            options=[10, 20, 30, 50],
            index=1,
            key="mm_gm_page_size",
            on_change=_on_page_size_change,
            label_visibility="collapsed",
        )
    )
    token_history: list[str | None] = st.session_state.setdefault("mm_gmail_token_history", [None])
    current_query = st.session_state.get("mm_gmail_query", "")

    if "mm_gmail_page" not in st.session_state:
        with st.spinner(f"Fetching latest {page_size} Gmail messages (read-only)..."):
            _fetch_gmail_page(query=current_query, page_token=token_history[-1], max_results=page_size)

    if c_ref.button("🔄 Refresh", key="mm_gm_refresh", help="Re-fetch current inbox page from Gmail"):
        with st.spinner("Refreshing Gmail inbox..."):
            _fetch_gmail_page(query=current_query, page_token=token_history[-1], max_results=page_size)

    c_clr.button(
        "🧹 Today",
        key="mm_gm_clear_reset",
        on_click=_on_reset_gmail_filters,
        help="Reset filters and load today's latest inbox emails",
    )

    if st.session_state.get("mm_gmail_error"):
        st.error(st.session_state["mm_gmail_error"])
        return None, False

    page = st.session_state.get("mm_gmail_page")
    if page is None:
        return None, False

    if c_prev.button(f"⬅️ Prev {page_size}", disabled=len(token_history) <= 1, key="mm_gm_prev"):
        token_history.pop()
        _fetch_gmail_page(query=current_query, page_token=token_history[-1], max_results=page_size)
        st.rerun()

    if c_next.button(f"Next {page_size} ➡️", disabled=not page.next_page_token, key="mm_gm_next"):
        token_history.append(page.next_page_token)
        _fetch_gmail_page(query=current_query, page_token=page.next_page_token, max_results=page_size)
        st.rerun()

    c_info.caption(
        f"Page {len(token_history)} ({page_size}/page) • Loaded {len(page.messages)} email(s)"
        + (f" • Query: `{current_query}`" if current_query else "")
    )

    all_dicts = [_gmail_to_dict(m) for m in page.messages]
    inbox_emails = [e for e in all_dicts if e["id"] not in spam_ids]
    spam_emails = [e for e in all_dicts if e["id"] in spam_ids]

    folder = st.radio(
        "Folder",
        options=["Inbox", "Spam"],
        format_func=lambda f: f"📥 Gmail Inbox ({len(inbox_emails)})" if f == "Inbox" else f"🚫 Local Spam / Quarantine ({len(spam_emails)})",
        horizontal=True,
        key="mm_gm_folder",
    )
    pool = inbox_emails if folder == "Inbox" else spam_emails
    if not pool:
        st.info("No emails in this view.")
        return None, folder == "Spam"

    return _render_email_list_and_pick(pool, f"mm_opened_gmail_{folder}"), folder == "Spam"


# ---------------------------------------------------------------------------
# Main render
# ---------------------------------------------------------------------------
def _prepare_email_for_ai(email: dict, is_live_gmail: bool) -> dict:
    """Focus threaded emails on the latest incoming message before calling local AI."""
    if not is_live_gmail or not email.get("thread_id"):
        return prepare_thread_email(email)

    email_id = email["id"]
    thread_msgs = st.session_state.get(f"mm_thread_{email_id}")
    if thread_msgs is None:
        try:
            thread_msgs = get_thread(email["thread_id"])
            st.session_state[f"mm_thread_{email_id}"] = thread_msgs
        except GmailServiceError:
            thread_msgs = None

    user_email = st.session_state.get("mm_gmail_profile_email")
    if user_email is None:
        prof = get_auth_status(check_profile=True)
        user_email = prof.email_address or ""
        st.session_state["mm_gmail_profile_email"] = user_email

    return prepare_thread_email(email, thread_messages=thread_msgs, user_email=user_email)


def render() -> None:
    """Render the Inbox, Gmail (Read-Only) & Local AI Analysis page."""
    st.header("📥 Inbox & Email Analysis")
    st.caption(
        "Phase 4: Read-only Gmail integration paired with local Gemma AI analysis. "
        "MailMate AI never sends, deletes, or modifies your Gmail messages."
    )

    ai_cfg = get_ai_config()
    health = check_health(base_url=str(ai_cfg["base_url"]), preferred_model=ai_cfg["model"])
    gmail_auth = get_auth_status(check_profile=False)

    s1, s2 = st.columns(2)
    if gmail_auth.authorized:
        s1.success("🟢 Gmail OAuth: Connected (Read-Only)")
    else:
        s1.info("🟡 Gmail OAuth: Not connected (Sample mode available)")

    if health.connected:
        s2.success(f"🟢 Local AI Ready: `{health.active_model}` ({health.latency_ms} ms)")
    else:
        s2.warning(f"🟡 Local AI Unavailable: {health.error}")

    default_source_idx = 0 if gmail_auth.authorized else 1
    source = st.radio(
        "Email Source",
        options=["Gmail (Read-Only)", "Sample Emails (Offline Testing)"],
        index=default_source_idx,
        horizontal=True,
        key="mm_inbox_source",
    )

    is_live_gmail = source == "Gmail (Read-Only)"
    spam_key = SPAM_GMAIL_KEY if is_live_gmail else SPAM_SAMPLE_KEY
    spam_ids = _load_spam_ids(spam_key)

    if is_live_gmail:
        email, is_in_spam = _select_gmail_email(spam_ids)
    else:
        email, is_in_spam = _select_sample_email(spam_ids)

    if email is None:
        return

    email_id = email["id"]

    with st.container(border=True):
        h1, h2 = st.columns([4, 1])
        h1.markdown(f"### {md_escape(email['subject'])}")
        if email_id != "CUSTOM":
            if is_in_spam:
                if h2.button("↩️ Restore to Inbox", key=f"btn_restore_{email_id}"):
                    _restore_from_spam(spam_key, email_id)
                    st.rerun()
            else:
                if h2.button("🚫 Move to Spam", key=f"btn_spam_{email_id}"):
                    _move_to_spam(spam_key, email_id)
                    st.rerun()

        meta_parts = [f"**From:** {md_escape(email['sender'])}", f"**Received:** {email['received']}"]
        if email.get("recipients"):
            meta_parts.append(f"**To:** {md_escape(email['recipients'])}")
        badge_line = _gmail_badges(email)
        if badge_line:
            meta_parts.append(badge_line)
        st.caption(" • ".join(meta_parts))

        st.text_area(
            "Email Content (Untrusted Input)",
            value=email.get("body") or email.get("summary") or "",
            height=180,
            disabled=True,
            key=f"mm_email_body_view_{email_id}",
        )

    tab_analysis, tab_thread, tab_tasks, tab_reply = st.tabs(
        ["🧠 Smart Analysis", "🧵 Conversation Analysis", "✅ Extract Tasks", "✉️ Draft Reply"]
    )

    # --- Tab 1: Smart Email Analysis (Phase 5, cached in SQLite) ---
    with tab_analysis:
        prepared = _prepare_email_for_ai(email, is_live_gmail)
        c_a1, c_a2, _ = st.columns([1.2, 1.2, 3])
        run_analysis = c_a1.button(
            "Analyze Email", type="primary", key=f"btn_ana_{email_id}", disabled=not health.connected
        )
        rerun_analysis = c_a2.button(
            "🔄 Re-analyse", key=f"btn_reana_{email_id}", disabled=not health.connected
        )
        if run_analysis or rerun_analysis:
            with st.spinner("Analyzing email locally with Gemma (using SQLite cache if unchanged)..."):
                try:
                    res = analyze_email(
                        prepared,
                        base_url=str(ai_cfg["base_url"]),
                        model=ai_cfg["model"],
                        timeout=float(ai_cfg["timeout"]),
                        force_refresh=rerun_analysis,
                    )
                    st.session_state[f"mm_ana_{email_id}"] = res
                    if (
                        email_id != "CUSTOM"
                        and not is_in_spam
                        and (res.classification == "Suspicious" or "Suspicious" in res.secondary_categories)
                    ):
                        _move_to_spam(spam_key, email_id)
                        st.session_state[f"mm_auto_spam_{email_id}"] = True
                        st.rerun()
                except AIServiceError as exc:
                    st.error(str(exc))

        if st.session_state.pop(f"mm_auto_spam_{email_id}", False):
            st.warning("🚨 Classified as Suspicious (phishing risk) and moved to Local Spam / Quarantine.")

        ana_res = st.session_state.get(f"mm_ana_{email_id}")
        if ana_res:
            with st.container(border=True):
                m1, m2, m3 = st.columns(3)
                m1.markdown(f"**Classification:** `{ana_res.classification}`")
                m2.markdown(f"**Priority:** `{ana_res.priority}`")
                m3.markdown(f"**Response:** {ana_res.response_requirement}")
                if ana_res.secondary_categories:
                    st.markdown("**Tags:** " + ", ".join(f"`{c}`" for c in ana_res.secondary_categories))
                st.markdown("**Summary**")
                st.write(ana_res.summary)
                c1, c2 = st.columns(2)
                with c1:
                    _render_bullets("Important Dates", ana_res.important_dates)
                with c2:
                    _render_bullets("Action Items", ana_res.action_items)
                st.info(f"**Suggested Next Step:** {ana_res.suggested_next_step}")
                cache_note = f"Cached ({ana_res.cached_at})" if ana_res.from_cache else f"{ana_res.elapsed_seconds:.2f}s"
                st.caption(f"Model: `{ana_res.model}` • {cache_note} • {ana_res.classification_reason}")

    # --- Tab 2: Conversation Analysis ---
    with tab_thread:
        thread_msgs = st.session_state.get(f"mm_thread_{email_id}")
        if is_live_gmail and email.get("thread_id"):
            t1, t2, t3 = st.columns([1.4, 1.4, 2.5])
            if t1.button("Load Thread Messages", key=f"btn_thread_{email_id}"):
                with st.spinner("Loading thread from Gmail (read-only)..."):
                    try:
                        thread_msgs = get_thread(email["thread_id"])
                        st.session_state[f"mm_thread_{email_id}"] = thread_msgs
                    except GmailServiceError as exc:
                        st.error(str(exc))
            run_conv = t2.button(
                "Analyze Conversation", type="primary", key=f"btn_conv_{email_id}", disabled=not health.connected
            )
            rerun_conv = t3.button(
                "🔄 Re-analyse Thread", key=f"btn_reconv_{email_id}", disabled=not health.connected
            )
        else:
            t1, t2 = st.columns([1.4, 3])
            run_conv = t1.button(
                "Analyze Conversation", type="primary", key=f"btn_conv_{email_id}", disabled=not health.connected
            )
            rerun_conv = t2.button(
                "🔄 Re-analyse Thread", key=f"btn_reconv_{email_id}", disabled=not health.connected
            )

        if run_conv or rerun_conv:
            with st.spinner("Analyzing full conversation chronologically with Gemma..."):
                try:
                    if is_live_gmail and email.get("thread_id") and thread_msgs is None:
                        thread_msgs = get_thread(email["thread_id"])
                        st.session_state[f"mm_thread_{email_id}"] = thread_msgs
                    user_email = st.session_state.get("mm_gmail_profile_email") or ""
                    if is_live_gmail and not user_email:
                        user_email = get_auth_status(check_profile=True).email_address or ""
                        st.session_state["mm_gmail_profile_email"] = user_email
                    conv_res = analyze_conversation(
                        email,
                        thread_messages=thread_msgs,
                        user_email=user_email,
                        base_url=str(ai_cfg["base_url"]),
                        model=ai_cfg["model"],
                        timeout=float(ai_cfg["timeout"]),
                        force_refresh=rerun_conv,
                    )
                    st.session_state[f"mm_conv_{email_id}"] = conv_res
                except (AIServiceError, GmailServiceError) as exc:
                    st.error(str(exc))

        conv_res = st.session_state.get(f"mm_conv_{email_id}")
        if conv_res:
            with st.container(border=True):
                st.markdown(f"**Latest Message:** {md_escape(conv_res.latest_sender)} ({conv_res.latest_received})")
                st.write(conv_res.latest_message_summary)
                st.markdown("**Complete Discussion**")
                st.write(conv_res.complete_discussion)
                c1, c2 = st.columns(2)
                with c1:
                    _render_bullets("Unresolved Questions", conv_res.unresolved_questions)
                    _render_bullets("Pending Commitments", conv_res.pending_commitments)
                with c2:
                    _render_bullets("Changes in Deadlines / Amounts", conv_res.changes_in_deadlines_or_amounts)
                cache_note = f"Cached ({conv_res.cached_at})" if conv_res.from_cache else f"{conv_res.elapsed_seconds:.2f}s"
                st.caption(f"Model: `{conv_res.model}` • {cache_note}")

        if thread_msgs:
            st.caption(f"Thread contains {len(thread_msgs)} message(s) in chronological order:")
            for idx, tmsg in enumerate(thread_msgs, start=1):
                with st.expander(f"{idx}. {tmsg.sender} — {tmsg.received}", expanded=(idx == len(thread_msgs))):
                    st.caption(f"To: {tmsg.recipients} • Subject: {tmsg.subject}")
                    st.text(tmsg.body)

    # --- Tab 3: Task Extraction (Requires Explicit User Confirmation) ---
    with tab_tasks:
        st.caption(
            "Extract candidate tasks from this email. "
            "Tasks are never saved automatically, and ambiguous deadlines are never guessed."
        )
        prepared_t = _prepare_email_for_ai(email, is_live_gmail)
        e1, e2, _ = st.columns([1.3, 1.2, 3])
        run_ext = e1.button(
            "Extract Tasks", type="primary", key=f"btn_ext_{email_id}", disabled=not health.connected
        )
        rerun_ext = e2.button(
            "🔄 Re-extract", key=f"btn_reext_{email_id}", disabled=not health.connected
        )
        if run_ext or rerun_ext:
            with st.spinner("Extracting actionable tasks locally with Gemma..."):
                try:
                    ext_res = extract_tasks_from_email(
                        prepared_t,
                        base_url=str(ai_cfg["base_url"]),
                        model=ai_cfg["model"],
                        timeout=float(ai_cfg["timeout"]),
                        force_refresh=rerun_ext,
                    )
                    st.session_state[f"mm_ext_{email_id}"] = ext_res
                    for old_idx in range(len(ext_res.tasks) + 5):
                        st.session_state.pop(f"ext_done_{email_id}_{old_idx}", None)
                except AIServiceError as exc:
                    st.error(str(exc))

        ext_res = st.session_state.get(f"mm_ext_{email_id}")
        if ext_res:
            cache_note = f"Cached ({ext_res.cached_at})" if ext_res.from_cache else f"{ext_res.elapsed_seconds:.2f}s"
            st.caption(f"Model: `{ext_res.model}` • {cache_note} • {len(ext_res.tasks)} candidate task(s)")
            if not ext_res.tasks:
                st.info("No actionable tasks identified in this email.")
            else:
                for idx, cand in enumerate(ext_res.tasks):
                    done_msg = st.session_state.get(f"ext_done_{email_id}_{idx}")
                    if done_msg:
                        st.success(f"{done_msg} (View or manage it on the **Tasks** page.)")
                        continue

                    dupes = analysis_repo.find_duplicate_tasks(cand.description, prepared_t)
                    with st.container(border=True):
                        desc_val = st.text_input(
                            "Task Description",
                            value=cand.description,
                            key=f"ext_desc_{email_id}_{idx}",
                        )
                        c1, c2, c3, c4 = st.columns([1, 1, 1.1, 1.1])
                        cat_val = c1.selectbox(
                            "Category",
                            options=TASK_CATEGORIES,
                            index=TASK_CATEGORIES.index(cand.category),
                            key=f"ext_cat_{email_id}_{idx}",
                        )
                        prio_val = c2.selectbox(
                            "Priority",
                            options=PRIORITIES,
                            index=PRIORITIES.index(cand.priority),
                            key=f"ext_prio_{email_id}_{idx}",
                        )
                        no_due = c3.checkbox(
                            "No due date (uncheck to set)",
                            value=cand.due_date is None,
                            key=f"ext_nodue_{email_id}_{idx}",
                        )
                        due_val = c4.date_input(
                            "Due Date",
                            value=cand.due_date or date.today(),
                            disabled=no_due,
                            key=f"ext_due_{email_id}_{idx}",
                        )
                        if cand.due_date_note:
                            st.caption(f"📅 Date note: {cand.due_date_note}")
                        notes_val = st.text_area(
                            "Notes",
                            value=cand.notes,
                            height=70,
                            key=f"ext_notes_{email_id}_{idx}",
                        )
                        staff_val = st.text_input(
                            "Assign to Staff (optional)",
                            value="",
                            placeholder="e.g. Rahul / Tax Team",
                            key=f"ext_staff_{email_id}_{idx}",
                        )
                        if dupes:
                            target_dupe = dupes[0]
                            st.warning(
                                f"⚠️ Existing task found for this email: **{target_dupe.display_id}** — "
                                f"\"{target_dupe.description}\" ({target_dupe.status}). "
                                "Replace it or save a separate new task?"
                            )
                            b_rep, b_new, _ = st.columns([1.6, 1.5, 2])
                            if b_rep.button(
                                f"🔄 Replace {target_dupe.display_id}",
                                type="primary",
                                key=f"ext_replace_{email_id}_{idx}",
                            ):
                                try:
                                    updated = task_repo.update_task(
                                        target_dupe.id,
                                        description=desc_val,
                                        due_date=None if no_due else due_val,
                                        priority=prio_val,
                                        category=cat_val,
                                        assigned_to=staff_val,
                                        notes=notes_val,
                                        source_email_ref=cand.source_email_ref,
                                    )
                                    st.session_state[f"ext_done_{email_id}_{idx}"] = (
                                        f"Replaced {updated.display_id}: {updated.description}"
                                    )
                                    st.rerun()
                                except (ValidationError, task_repo.TaskNotFoundError) as exc:
                                    st.error(str(exc))
                            if b_new.button(
                                "➕ Save as New Task",
                                key=f"ext_save_{email_id}_{idx}",
                            ):
                                try:
                                    saved = task_repo.create_task(
                                        description=desc_val,
                                        due_date=None if no_due else due_val,
                                        priority=prio_val,
                                        category=cat_val,
                                        assigned_to=staff_val,
                                        notes=notes_val,
                                        source_email_ref=cand.source_email_ref,
                                    )
                                    st.session_state[f"ext_done_{email_id}_{idx}"] = (
                                        f"Saved {saved.display_id}: {saved.description}"
                                    )
                                    st.rerun()
                                except ValidationError as exc:
                                    st.error(str(exc))
                        else:
                            if st.button(
                                "✅ Confirm & Save Task",
                                type="primary",
                                key=f"ext_save_{email_id}_{idx}",
                            ):
                                try:
                                    saved = task_repo.create_task(
                                        description=desc_val,
                                        due_date=None if no_due else due_val,
                                        priority=prio_val,
                                        category=cat_val,
                                        assigned_to=staff_val,
                                        notes=notes_val,
                                        source_email_ref=cand.source_email_ref,
                                    )
                                    st.session_state[f"ext_done_{email_id}_{idx}"] = (
                                        f"Saved {saved.display_id}: {saved.description}"
                                    )
                                    st.rerun()
                                except ValidationError as exc:
                                    st.error(str(exc))

    # --- Tab 4: Reply Drafting ---
    with tab_reply:
        ana_res = st.session_state.get(f"mm_ana_{email_id}")
        cls_for_guard = (
            ClassificationResult(
                primary_category=ana_res.classification,
                secondary_categories=ana_res.secondary_categories,
                reason=ana_res.classification_reason,
                model=ana_res.model,
                elapsed_seconds=ana_res.elapsed_seconds,
                raw_text="",
            )
            if ana_res
            else None
        )
        blocked_suspicious, reply_unnecessary, guard_reason = assess_reply_eligibility(
            classification=cls_for_guard,
            is_in_spam=is_in_spam,
        )
        if not blocked_suspicious and ana_res and ana_res.response_requirement.lower().startswith("no"):
            reply_unnecessary = True
            guard_reason = f"No reply necessary: {ana_res.response_requirement}"

        override_no_reply = False
        if blocked_suspicious:
            st.error(f"🛡️ {guard_reason}")
        elif reply_unnecessary:
            st.info(f"ℹ️ {guard_reason}")
            override_no_reply = st.checkbox(
                "Draft a reply anyway",
                value=False,
                key=f"mm_override_reply_{email_id}",
            )

        can_draft = health.connected and not blocked_suspicious and (not reply_unnecessary or override_no_reply)

        c1, c2 = st.columns([1, 2])
        tone = c1.selectbox("Reply Tone", options=REPLY_TONES, key=f"mm_tone_{email_id}", disabled=blocked_suspicious)
        guidance = c2.text_input(
            "Optional guidance for the reply",
            placeholder="e.g., Confirm attendance for Friday at 4:00 PM",
            key=f"mm_guidance_{email_id}",
            disabled=blocked_suspicious,
        )
        if st.button("Generate Reply Draft", type="primary", key=f"btn_rep_{email_id}", disabled=not can_draft):
            with st.spinner("Drafting reply locally with Gemma..."):
                try:
                    prepared = _prepare_email_for_ai(email, is_live_gmail)
                    res = draft_reply(
                        prepared,
                        tone=tone,
                        user_guidance=guidance,
                        base_url=str(ai_cfg["base_url"]),
                        model=ai_cfg["model"],
                        timeout=float(ai_cfg["timeout"]),
                        classification=cls_for_guard,
                        is_in_spam=is_in_spam,
                    )
                    st.session_state[f"mm_rep_meta_{email_id}"] = res
                    st.session_state[f"mm_rep_target_{email_id}"] = prepared.get("sender", "")
                    st.session_state[f"mm_rep_subj_{email_id}"] = res.subject
                    st.session_state[f"mm_rep_body_{email_id}"] = res.body
                except AIServiceError as exc:
                    st.error(str(exc))

        rep_meta = st.session_state.get(f"mm_rep_meta_{email_id}")
        if rep_meta and not blocked_suspicious:
            with st.container(border=True):
                rep_target = st.session_state.get(f"mm_rep_target_{email_id}")
                to_note = f"Replying to: {rep_target} • " if rep_target else ""
                st.caption(
                    f"{to_note}Tone: `{rep_meta.tone}` • Model: `{rep_meta.model}` • "
                    f"Response time: {rep_meta.elapsed_seconds:.2f}s • Read-only mode (never sends automatically)"
                )
                subj_val = st.text_input("Draft Subject", key=f"mm_rep_subj_{email_id}")
                body_val = st.text_area("Draft Body (Editable)", height=200, key=f"mm_rep_body_{email_id}")
                st.caption("📋 Copy Reply (use the copy icon in the top-right corner of the box below):")
                st.code(f"Subject: {subj_val}\n\n{body_val}", language=None)


if __name__ == "__main__":
    render()
