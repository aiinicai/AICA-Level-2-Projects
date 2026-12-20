"""MailMate AI - Main Streamlit Application Entry Point."""

import streamlit as st
from config import (
    APP_NAME,
    APP_TAGLINE,
    APP_VERSION,
    CURRENT_PHASE,
    STATE_ICONS,
    STYLE_PATH,
    get_system_status,
)
from pages import dashboard, inbox, reminders, settings, tasks


def load_css() -> None:
    """Inject custom CSS from assets/style.css if available."""
    if STYLE_PATH.exists():
        css = STYLE_PATH.read_text(encoding="utf-8")
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def render_sidebar() -> str:
    """Render MailMate AI branding, navigation, and status indicators."""
    with st.sidebar:
        st.markdown(f"## 📬 {APP_NAME}")
        st.caption(APP_TAGLINE)
        st.divider()

        page = st.radio(
            "Navigation",
            options=["Dashboard", "Inbox", "Tasks", "Reminders", "Settings"],
            index=0,
        )

        st.divider()
        st.markdown("**System Status**")
        for item in get_system_status():
            icon = STATE_ICONS.get(item["state"], "🟡")
            st.caption(f"{icon} **{item['component']}**: {item['status']}")

        st.divider()
        st.caption(f"v{APP_VERSION} • {CURRENT_PHASE}")

    return page


def main() -> None:
    """Configure and run the MailMate AI Streamlit application."""
    st.set_page_config(
        page_title=APP_NAME,
        page_icon="📬",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    load_css()

    selected_page = render_sidebar()

    routes = {
        "Dashboard": dashboard.render,
        "Inbox": inbox.render,
        "Tasks": tasks.render,
        "Reminders": reminders.render,
        "Settings": settings.render,
    }
    routes[selected_page]()


if __name__ == "__main__":
    main()
