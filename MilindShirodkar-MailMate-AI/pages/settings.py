"""Settings page for MailMate AI (Phase 4)."""

from __future__ import annotations

from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import time

import streamlit as st

from config import (
    APP_ENV,
    APP_VERSION,
    BASE_DIR,
    CURRENT_PHASE,
    STATE_BADGES,
    get_ai_config,
    get_backup_dir,
    get_reminder_api_url,
    get_reminder_lan_url,
    get_system_status,
)
from api.reminder_api import get_or_create_api_token, regenerate_api_token
from database.db import (
    backup_database,
    get_database_info,
    get_setting,
    restore_database,
    set_setting,
    validate_sqlite_backup,
)
from database.models import DEFAULT_PRIORITY, PRIORITIES
from services.ai_service import AIServiceError, check_health, validate_local_base_url
from services.gmail_service import (
    GMAIL_SCOPES,
    GmailServiceError,
    authorize_gmail,
    disconnect_gmail,
    get_auth_status,
)


def render() -> None:
    """Render the Settings and Environment Diagnostics page."""
    st.header("⚙️ Settings & System Status")
    st.caption("Environment configuration, SQLite diagnostics, Local AI, and Gmail OAuth (Read-Only).")

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Environment Details")
        with st.container(border=True):
            st.markdown(f"**Application Version:** `{APP_VERSION}`")
            st.markdown(f"**Current Phase:** `{CURRENT_PHASE}`")
            st.markdown(f"**Environment:** `{APP_ENV}`")
            st.markdown(f"**Python Version:** `{sys.version.split()[0]}`")
            st.markdown(f"**Platform:** `{platform.system()} {platform.release()}`")
            st.markdown(f"**Project Directory:** `{BASE_DIR}`")

        st.subheader("Application Preferences (Saved in SQLite)")
        with st.container(border=True):
            try:
                current_default = get_setting("default_task_priority", DEFAULT_PRIORITY)
                if current_default not in PRIORITIES:
                    current_default = DEFAULT_PRIORITY
                selected_priority = st.selectbox(
                    "Default priority for new tasks",
                    options=PRIORITIES,
                    index=PRIORITIES.index(current_default),
                    key="mm_setting_default_priority",
                )
                page_sizes = ["20", "50", "100"]
                cur_page_size = get_setting("inbox_page_size", "20")
                if cur_page_size not in page_sizes:
                    cur_page_size = "20"
                selected_page_size = st.selectbox(
                    "Default Inbox emails per page",
                    options=page_sizes,
                    index=page_sizes.index(cur_page_size),
                    key="mm_setting_page_size",
                )
                sources = ["Gmail (Read-Only)", "Sample Emails (Offline Testing)"]
                cur_source = get_setting("default_email_source", sources[0])
                if cur_source not in sources:
                    cur_source = sources[0]
                selected_source = st.selectbox(
                    "Default Inbox source",
                    options=sources,
                    index=sources.index(cur_source),
                    key="mm_setting_email_source",
                )
                if st.button("Save Application Preferences", type="primary", key="mm_save_prefs"):
                    set_setting("default_task_priority", selected_priority)
                    set_setting("inbox_page_size", selected_page_size)
                    set_setting("default_email_source", selected_source)
                    st.success("Saved application preferences.")
            except Exception as exc:  # noqa: BLE001
                st.error(f"Could not read/write settings in SQLite: {exc}")

    with col2:
        st.subheader("AI Provider & Local AI Settings")
        with st.container(border=True):
            ai_cfg = get_ai_config()
            providers = ["LM Studio (Local)", "Google Gemini (Optional Cloud)"]
            cur_provider = get_setting("ai_provider", providers[0]) or providers[0]
            if cur_provider not in providers:
                cur_provider = providers[0]
            selected_provider = st.selectbox(
                "AI Provider",
                options=providers,
                index=providers.index(cur_provider),
                key="mm_ai_provider",
                help="LM Studio keeps all email analysis 100% local on your machine.",
            )
            url_input = st.text_input("LM Studio Base URL (local only)", value=str(ai_cfg["base_url"]), key="mm_ai_url")
            model_input = st.text_input(
                "LM Studio Model Identifier (blank = auto-detect)",
                value=str(ai_cfg["model"] or ""),
                key="mm_ai_model",
            )
            timeout_input = st.number_input(
                "Request Timeout (seconds)",
                min_value=10,
                max_value=300,
                value=int(ai_cfg["timeout"]),
                step=5,
                key="mm_ai_timeout",
            )
            gemini_key_present = bool((get_setting("gemini_api_key", "") or "").strip())
            gemini_key_input = ""
            if selected_provider == "Google Gemini (Optional Cloud)" or gemini_key_present:
                gemini_key_input = st.text_input(
                    "Gemini API Key (optional, stored locally & masked)",
                    value="",
                    type="password",
                    placeholder="Configured (enter new key to replace)" if gemini_key_present else "Paste Gemini API key (optional)",
                    key="mm_gemini_api_key",
                )
            b1, b2 = st.columns(2)
            if b1.button("Save AI Settings", type="primary", key="mm_save_ai"):
                try:
                    clean_url = validate_local_base_url(url_input)
                    set_setting("ai_provider", selected_provider)
                    set_setting("lm_studio_base_url", clean_url)
                    set_setting("lm_studio_model", model_input.strip())
                    set_setting("lm_studio_timeout", str(int(timeout_input)))
                    if gemini_key_input.strip():
                        set_setting("gemini_api_key", gemini_key_input.strip())
                    st.success("Saved AI provider settings.")
                except AIServiceError as exc:
                    st.error(str(exc))

            if b2.button("Test AI Connection", key="mm_test_ai"):
                health = check_health(base_url=url_input, preferred_model=model_input.strip() or None)
                if health.connected:
                    st.success(f"Connected to `{health.active_model}` ({health.latency_ms} ms)")
                else:
                    st.error(health.error or "Connection failed.")

            health_now = check_health(base_url=str(ai_cfg["base_url"]), preferred_model=ai_cfg["model"])
            if health_now.connected:
                st.caption(
                    f"🟢 Active model: `{health_now.active_model}` • "
                    f"Available: {', '.join(health_now.available_models)}"
                )
            else:
                st.caption(f"🔴 Status: {health_now.error}")

        st.subheader("Gmail Integration (Read-Only OAuth 2.0)")
        with st.container(border=True):
            gmail_status = get_auth_status(check_profile=False)
            st.caption(f"Scope: `{GMAIL_SCOPES[0]}` (strictly read-only)")
            st.caption(f"Credentials file: `{gmail_status.credentials_path}`")
            st.caption(f"Token file: `{gmail_status.token_path}`")

            if not gmail_status.credentials_present:
                st.warning("`credentials.json` is missing. Follow these steps to enable Gmail:")
                st.markdown(
                    "1. Open **Google Cloud Console** and create/select a project.\n"
                    "2. Go to **APIs & Services → Library**, search for **Gmail API**, and click **Enable**.\n"
                    "3. Go to **APIs & Services → OAuth consent screen**, configure External/Testing, and add your Gmail address under **Test users**.\n"
                    "4. Go to **Credentials → Create Credentials → OAuth client ID → Desktop app**.\n"
                    f"5. Download the JSON file and save it as:\n   `{gmail_status.credentials_path}`"
                )
            elif not gmail_status.authorized:
                st.info("Credentials found. Click below to authorize Gmail in your browser (read-only).")
                if st.button("Connect Gmail (Read-Only)", type="primary", key="mm_gmail_connect"):
                    try:
                        res = authorize_gmail()
                        st.success(f"Connected to Gmail as `{res.email_address}` (read-only).")
                        st.rerun()
                    except GmailServiceError as exc:
                        st.error(str(exc))
            else:
                st.success("🟢 Gmail OAuth authorized (Read-Only).")
                g1, g2 = st.columns(2)
                if g1.button("Verify Gmail Profile", key="mm_gmail_verify"):
                    checked = get_auth_status(check_profile=True)
                    if checked.authorized:
                        st.success(f"Verified account: `{checked.email_address}`")
                    else:
                        st.error(checked.error or "Verification failed.")
                if g2.button("Disconnect Gmail", key="mm_gmail_disconnect"):
                    disconnect_gmail()
                    st.warning("Disconnected local Gmail token.")
                    st.rerun()

        st.subheader("Reminder FastAPI Service (LAN & Tasker)")
        with st.container(border=True):
            rem_url = get_reminder_api_url()
            lan_url = get_reminder_lan_url()
            st.caption(f"Local Health URL: `{rem_url}/health`")
            st.caption(f"Tasker Poll URL (Same Wi-Fi): `{lan_url}/api/reminders/due`")
            try:
                tok = get_or_create_api_token()
                show_tok = st.checkbox("Reveal API Token", value=False, key="mm_rem_show_tok")
                if show_tok:
                    st.code(tok, language=None)
                else:
                    st.caption(f"Token: `{'•' * 12}{tok[-6:]}`")
                rc1, rc2, rc3 = st.columns(3)
                if rc1.button("🔄 Start / Restart (LAN)", key="mm_start_rem_api"):
                    import requests

                    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    # Stop any existing uvicorn listener on port 8000 (e.g. old 127.0.0.1-only instance)
                    subprocess.run(
                        [
                            "powershell",
                            "-NoProfile",
                            "-Command",
                            "Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }",
                        ],
                        creationflags=flags,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    time.sleep(0.5)
                    subprocess.Popen(
                        [
                            sys.executable,
                            "-m",
                            "uvicorn",
                            "api.reminder_api:app",
                            "--host",
                            "0.0.0.0",
                            "--port",
                            "8000",
                        ],
                        cwd=str(BASE_DIR),
                        creationflags=flags,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    for _ in range(15):
                        time.sleep(0.4)
                        try:
                            if requests.get(f"{rem_url}/health", timeout=1.0).status_code == 200:
                                break
                        except Exception:
                            pass
                    st.rerun()
                if rc2.button("Test LAN API", key="mm_test_rem_api"):
                    import requests

                    try:
                        r = requests.get(f"{lan_url}/health", timeout=2.0)
                        if r.status_code == 200:
                            st.success(f"LAN API Online at `{lan_url}` ({r.json().get('service')})")
                        else:
                            st.error(f"Reminder API returned HTTP {r.status_code}")
                    except Exception as exc:  # noqa: BLE001
                        st.warning(
                            f"LAN API unreachable at `{lan_url}`: {exc}. "
                            "Restart the service in LAN mode and run setup_private_firewall.ps1 as Administrator."
                        )
                if rc3.button("Regenerate Token", key="mm_regen_rem_tok"):
                    regenerate_api_token()
                    st.warning("Generated a new Reminder API token.")
                    st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.error(f"Could not load Reminder API token: {exc}")

    st.subheader("SQLite Database Diagnostics")
    try:
        db_info = get_database_info()
        with st.container(border=True):
            d1, d2, d3, d4 = st.columns(4)
            d1.metric("SQLite Version", db_info["sqlite_version"])
            d2.metric("Schema Version", db_info["schema_version"])
            d3.metric("Integrity Check", db_info["integrity"])
            d4.metric("Tasks Stored", db_info["counts"]["tasks"])
            st.caption(
                f"Database file: `{db_info['display_path']}` ({db_info['size_bytes']:,} bytes) • "
                f"Table rows: "
                + ", ".join(f"{name}={count}" for name, count in db_info["counts"].items())
            )
    except Exception as exc:  # noqa: BLE001
        st.error(f"Database diagnostics unavailable: {exc}")

    st.subheader("Database Backup & Restore")
    with st.container(border=True):
        backup_dir = get_backup_dir()
        st.caption(f"Local backup folder: `{backup_dir}`")
        bk1, bk2 = st.columns(2)
        with bk1:
            if st.button("Create Backup Now", type="primary", key="mm_create_db_backup"):
                try:
                    bk_path = backup_database()
                    st.session_state["mm_last_backup_path"] = str(bk_path)
                    st.success(f"Backup created: `{bk_path.name}`")
                except Exception as exc:  # noqa: BLE001
                    st.error(f"Backup failed: {exc}")
            last_bk = st.session_state.get("mm_last_backup_path")
            if last_bk and Path(last_bk).exists():
                bk_file = Path(last_bk)
                st.download_button(
                    "Download Latest Backup (.db)",
                    data=bk_file.read_bytes(),
                    file_name=bk_file.name,
                    mime="application/octet-stream",
                    key="mm_download_db_backup",
                )
        with bk2:
            uploaded_bk = st.file_uploader(
                "Restore from `.db` backup file",
                type=["db", "sqlite", "sqlite3"],
                key="mm_upload_db_restore",
            )
            if uploaded_bk is not None and st.button("Validate & Restore Backup", key="mm_confirm_db_restore"):
                try:
                    with tempfile.NamedTemporaryFile(delete=False, suffix=".db") as tmp:
                        tmp.write(uploaded_bk.getvalue())
                        tmp_path = Path(tmp.name)
                    try:
                        info_check = validate_sqlite_backup(tmp_path)
                        restore_database(tmp_path)
                        st.success(
                            "Database restored cleanly (a pre-restore safety backup was saved automatically). "
                            f"Tasks={info_check['counts']['tasks']}, Reminders={info_check['counts']['reminders']}."
                        )
                    finally:
                        tmp_path.unlink(missing_ok=True)
                except Exception as exc:  # noqa: BLE001
                    st.error(f"Restore rejected: {exc}")

    st.subheader("Component Status")
    for item in get_system_status():
        badge_cls = STATE_BADGES.get(item["state"], "mm-badge-pending")
        st.markdown(
            f"""
            <div class="mm-card">
                <div class="mm-status-row">
                    <div>
                        <strong>{item['component']}</strong><br/>
                        <span class="mm-muted">{item['detail']}</span>
                    </div>
                    <span class="mm-badge {badge_cls}">{item['status']}</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


if __name__ == "__main__":
    render()
