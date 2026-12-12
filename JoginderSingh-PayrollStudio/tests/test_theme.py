"""Colour themes: picker, saved choice, Streamlit theme options and chart recolouring."""

from __future__ import annotations

import plotly.graph_objects as go
from streamlit import config as st_config
from streamlit.testing.v1 import AppTest

from core import charts
from core.config import load_app_settings, save_app_settings
from ui import theme

SCRIPT = (
    "import streamlit as st\n"
    "from ui.theme import apply_theme, theme_picker, current_theme\n"
    "apply_theme()\n"
    "with st.sidebar:\n"
    "    theme_picker()\n"
    "st.write('theme:', current_theme().key)\n"
)


def _reset_light():
    for name, value in theme._native_options(theme.LIGHT).items():
        st_config.set_option(name, value)


def test_three_themes_complete():
    assert list(theme.THEMES) == ["light", "medium", "dark"]
    # Dark: every colour used by the chart builders has a dark replacement
    for c in (charts.NAVY, charts.TEAL, charts.AMBER, charts.VIOLET, charts.SLATE, charts.INK,
              charts.MUTED, charts.GRID, "#FFFFFF", "#CBD5E1", "#FEF3C7", "#92400E", "#B91C1C"):
        assert c.upper() in {k.upper() for k in theme.DARK.chart}, c
    # Medium is a light-based theme: chart panels follow its surface
    assert theme.MEDIUM.base == "light" and theme.MEDIUM.chart["#FFFFFF"] == theme.MEDIUM.surface


def test_table_toolbar_not_clipped_and_always_shown():
    """Download CSV / search / full screen live in a toolbar just above each table."""
    import re
    css = theme._css(theme.LIGHT)
    for rule in re.findall(r'div\[data-testid="stDataFrame"\][^{]*\{[^}]*\}', css):
        assert "overflow:hidden" not in rule.replace(" ", ""), rule
    assert re.search(r'stElementToolbar"\][^{]*\{[^}]*opacity:1 !important', css)


def test_sidebar_button_clickable_and_no_header_strip():
    """The « button sits above the logo block; Streamlit's top strip has no height, line or background."""
    import re
    css = theme._css(theme.LIGHT)
    assert re.search(r'stSidebarCollapseButton"\] \{[^}]*z-index:6', css)
    assert re.search(r'header\[data-testid="stHeader"\] \{[^}]*height:0 !important', css)
    assert re.search(r'stExpandSidebarButton"\] \{[^}]*position:fixed', css)


def test_logo_embedded_offline():
    uri = theme._logo_data_uri()
    assert uri.startswith("data:image/png;base64,") and len(uri) > 1000
    assert uri in theme._css(theme.LIGHT)


def test_top_bar_welcome_until_chosen(tmp_path):
    script = tmp_path / "bar.py"
    script.write_text("from ui.theme import apply_theme, top_bar\napply_theme()\ntop_bar()\n", encoding="utf-8")
    settings = load_app_settings()
    settings.pop("theme", None)
    save_app_settings(settings)
    _reset_light()
    try:
        at = AppTest.from_file(str(script), default_timeout=60)
        at.run()
        assert not at.exception, [e.value for e in at.exception]
        assert any("Welcome" in m.value for m in at.markdown)
        from core import __version__
        assert any(f"Version {__version__}" in m.value for m in at.markdown)  # version in the top-right bar
        at.button_group[0].set_value("medium").run()
        assert not at.exception, [e.value for e in at.exception]
        assert load_app_settings()["theme"] == "medium"
        assert not any("Welcome" in m.value for m in at.markdown)
        assert st_config.get_option("theme.primaryColor") == theme.MEDIUM.primary
    finally:
        save_app_settings({**load_app_settings(), "theme": "light"})
        _reset_light()


def test_picker_switches_and_remembers(tmp_path):
    script = tmp_path / "themed.py"
    script.write_text(SCRIPT, encoding="utf-8")
    save_app_settings({**load_app_settings(), "theme": "light"})
    _reset_light()
    try:
        at = AppTest.from_file(str(script), default_timeout=60)
        at.run()
        assert not at.exception, [e.value for e in at.exception]
        at.sidebar.button_group[0].set_value("dark").run()
        assert not at.exception, [e.value for e in at.exception]
        assert at.session_state["ui_theme"] == "dark"
        assert st_config.get_option("theme.base") == "dark"
        assert st_config.get_option("theme.backgroundColor") == theme.DARK.bg
        assert load_app_settings()["theme"] == "dark"

        fresh = AppTest.from_file(str(script), default_timeout=60)  # a new session starts in Dark
        fresh.run()
        assert fresh.session_state["ui_theme"] == "dark"
    finally:
        save_app_settings({**load_app_settings(), "theme": "light"})
        _reset_light()


def test_chart_recoloured_copy_only(monkeypatch):
    fig = charts.amount_trend(["Apr-25", "May-25"], {"Gross": [1e6, 2e6], "Net": [9e5, 1.8e6]}, "Lakhs", "Pay")
    monkeypatch.setattr(theme, "current_theme", lambda: theme.DARK)
    out = theme.themed_figure(fig)
    assert out is not fig
    assert out.data[0].marker.color == theme.DARK.chart[charts.NAVY]
    assert out.layout.paper_bgcolor == theme.DARK.surface
    assert fig.data[0].marker.color == charts.NAVY and fig.layout.paper_bgcolor == "#FFFFFF"  # exports stay light

    monkeypatch.setattr(theme, "current_theme", lambda: theme.LIGHT)
    assert theme.themed_figure(fig) is fig


def test_heatmap_labels_use_auto_contrast(monkeypatch):
    import pandas as pd
    m = pd.DataFrame([[0, 3], [5, 0]], index=["a", "b"], columns=["Apr-25", "May-25"])
    fig = charts.count_heatmap(m, "Exceptions")
    monkeypatch.setattr(theme, "current_theme", lambda: theme.DARK)
    out = theme.themed_figure(fig)
    assert out.data[0].textfont.color is None
    assert isinstance(out, go.Figure)
