"""Payroll Consolidation & Analytics Studio - Streamlit entry point.

Run with ``run.bat`` or ``streamlit run app.py``. Everything runs locally;
no data leaves the machine.
"""

from __future__ import annotations

import html
import secrets
import shutil

import streamlit as st

from core import __version__
from core.config import (hash_password, load_app_settings, mask_bank_accounts, save_app_settings,
                         set_mask_bank_accounts)
from core.log import get_logger
from core.paths import DATA_DIR, USER_DIR, ensure_dirs
from core import store
from ui.pages import consolidate as consolidate_page
from ui.pages import bridge as bridge_page
from ui.pages import comparison as comparison_page
from ui.pages import custom as custom_page
from ui.pages import field_change as field_change_page
from ui.pages import executive as executive_page
from ui.pages import key_analysis as key_page
from ui.pages import trend as trend_page
from ui.pages import quality as quality_page
from ui.pages import reports as reports_page
from ui.pages import mapping as mapping_page
from ui.pages import rules as rules_page
from ui.pages import upload as upload_page
from ui.state import get_ws, reset_ws
from ui.theme import apply_theme, top_bar

log = get_logger("app")

st.set_page_config(
    page_title="Payroll Consolidation & Analytics Studio",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)
ensure_dirs()
apply_theme()


def _password_gate() -> bool:
    """Optional app password (PBKDF2 hash stored in the user folder's config/app_settings.json)."""
    settings = load_app_settings()
    if not settings.get("password_hash") or st.session_state.get("authenticated"):
        return True
    st.markdown("### 🔒 Payroll Consolidation & Analytics Studio")
    with st.form("login"):
        pw = st.text_input("Password", type="password")
        if st.form_submit_button("Unlock", type="primary"):
            if hash_password(pw, settings.get("salt", "")) == settings["password_hash"]:
                st.session_state["authenticated"] = True
                log.info("Unlocked")
                st.rerun()
            st.error("Incorrect password.")
    return False


def _save_mask() -> None:
    """Toggle callback: save the bank account masking switch."""
    set_mask_bank_accounts(st.session_state["mask_bank_toggle"])
    log.info("Bank account masking set to %s", "on" if st.session_state["mask_bank_toggle"] else "off")


def _sidebar() -> None:
    ws = get_ws()
    with st.sidebar:
        st.markdown(f"<div class='studio-side-meta'>v{__version__} · 🔒 offline · "
                    f"profile: <b>{html.escape(ws.profile_name)}</b></div>", unsafe_allow_html=True)
        with st.expander("🔐 Security"):
            settings = load_app_settings()
            has_pw = bool(settings.get("password_hash"))
            st.caption("App password is " + ("**on**." if has_pw else "**off**."))
            with st.form("pw_form", clear_on_submit=True):
                new = st.text_input("New password (blank = turn off)", type="password")
                if st.form_submit_button("Save password"):
                    if new:
                        salt = secrets.token_hex(16)
                        settings.update(password_hash=hash_password(new, salt), salt=salt)
                    else:
                        settings.pop("password_hash", None)
                        settings.pop("salt", None)
                    save_app_settings(settings)
                    st.success("Saved.")
            st.divider()
            st.toggle("Mask bank account numbers", value=mask_bank_accounts(), key="mask_bank_toggle",
                      on_change=_save_mask,
                      help="On: bank account values keep only their last 4 characters in the data, "
                           "dashboards and downloads. Off: the full number is kept, so changes between "
                           "months are exact. Takes effect from the next Validate & consolidate run.")
            if not mask_bank_accounts():
                st.caption("Masking is **off**: bank account numbers are shown in full after the next "
                           "*Validate & consolidate* run.")
        with st.expander("ℹ️ About"):
            st.caption(f"Version {__version__}. Runs only on this computer; nothing is sent anywhere.")
            st.caption("Your data, settings and logs are kept in:")
            st.code(str(USER_DIR), language=None)
            st.caption("Log file: `logs\\studio.log` in that folder (counts and names of files and "
                       "fields only, never cell values).")
        with st.expander("🧹 Clear all data"):
            st.caption("Removes every uploaded file, mapping and result from this session "
                       "and the local data folder. Saved templates and settings are kept.")
            sure = st.checkbox("I understand", key="clear_sure")
            if st.button("Clear all data", disabled=not sure, type="primary"):
                store.clear()
                if DATA_DIR.exists():
                    shutil.rmtree(DATA_DIR, ignore_errors=True)
                    DATA_DIR.mkdir(parents=True, exist_ok=True)
                st.cache_data.clear()
                reset_ws()
                log.info("All session data cleared")
                st.rerun()


def main() -> None:
    if not _password_gate():
        return
    pages = {
        "upload": st.Page(upload_page.render, title="Upload & periods", icon="📤",
                          url_path="upload", default=True),
        "mapping": st.Page(mapping_page.render, title="Column mapping", icon="🧭", url_path="mapping"),
        "rules": st.Page(rules_page.render, title="Cleaning rules", icon="🧽", url_path="rules"),
        "consolidate": st.Page(consolidate_page.render, title="Validate & consolidate", icon="✅",
                               url_path="consolidate"),
    }
    dash = {
        "executive": st.Page(executive_page.render, title="Executive summary", icon="📈", url_path="executive"),
        "custom": st.Page(custom_page.render, title="Custom dashboard", icon="🎯", url_path="custom"),
        "fieldchange": st.Page(field_change_page.render, title="Field change check", icon="🔍",
                               url_path="field-change"),
        "comparison": st.Page(comparison_page.render, title="Comparison", icon="⚖️", url_path="comparison"),
        "bridge": st.Page(bridge_page.render, title="Variance bridge", icon="🌉", url_path="bridge"),
        "trend": st.Page(trend_page.render, title="Trend", icon="📉", url_path="trend"),
        "keys": st.Page(key_page.render, title="Key analysis", icon="🔑", url_path="key-analysis"),
        "quality": st.Page(quality_page.render, title="Data quality", icon="🩺", url_path="quality"),
    }
    out = {"reports": st.Page(reports_page.render, title="Reports & exports", icon="📦", url_path="reports")}
    st.session_state["_pages"] = pages | dash | out
    nav = st.navigation({"Data preparation": list(pages.values()), "Dashboard": list(dash.values()),
                         "Reports": list(out.values())})
    _sidebar()
    top_bar()
    try:
        nav.run()
    except Exception as exc:  # noqa: BLE001 - last-resort friendly message
        log.exception("Unhandled error on page %s", nav.title)
        st.error(f"Something went wrong: {type(exc).__name__}. Details are in the log (see *About* in the sidebar). "
                 "Your data is still loaded; try the action again or use Undo.")


main()
