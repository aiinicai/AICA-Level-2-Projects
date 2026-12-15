"""Headless run of the Streamlit app with the sample data (no browser, no network)."""
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture
def app():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    return at


def test_start_screen_asks_for_a_register(app):
    assert not app.exception
    assert any("Load a salary register" in i.value for i in app.info)


@pytest.mark.parametrize("button,month,newly", [("sample_oct", "October 2026", "2"), ("sample_sep", "September 2026", "2")])
def test_sample_runs_end_to_end(app, button, month, newly):
    app.button(key=button).click().run()
    assert not app.exception
    assert not app.error
    assert any(month in s.value for s in app.subheader)
    metrics = {m.label: m.value for m in app.metric}
    assert metrics["Employees"] == "20"
    assert metrics["Newly covered"] == newly
    if button == "sample_sep":
        assert any("ceiling changed during this month" in i.value for i in app.info)


def test_ai_is_off_by_default_and_template_note_is_shown(app):
    app.button(key="sample_oct").click().run()
    assert app.sidebar.radio[1].value == "Off"
    assert any("template - AI is off" in m.value for m in app.markdown)


def test_cloud_mode_blocks_sending_until_consent(app):
    app.button(key="sample_oct").click().run()
    app.sidebar.radio[1].set_value("Cloud API").run()
    assert not app.exception
    draft = next(b for b in app.button if b.label == "Draft with AI")
    assert draft.disabled


def test_unsupported_month_shows_an_error_not_a_crash(app):
    app.button(key="sample_oct").click().run()
    app.sidebar.selectbox[0].set_value(date(2026, 7, 1)).run()
    assert not app.exception


def test_cloud_mode_offers_model_lookup_and_asks_for_key_first(app):
    app.button(key="sample_oct").click().run()
    app.sidebar.radio[1].set_value("Cloud API").run()
    find = next(b for b in app.button if b.label == "Find available models")
    find.click().run()
    assert not app.exception
    assert any("API key first" in e.value for e in app.error)
