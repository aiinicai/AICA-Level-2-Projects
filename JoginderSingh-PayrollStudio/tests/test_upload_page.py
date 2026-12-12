"""Upload page: compact periods table, 'Confirm all', collapsed file details (Streamlit AppTest)."""

from __future__ import annotations

from datetime import date

from streamlit.testing.v1 import AppTest

SCRIPT = (
    "from ui.theme import apply_theme\n"
    "apply_theme()\n"
    "from ui.pages import upload as page\n"
    "page.render()\n"
)


def _app(tmp_path) -> AppTest:
    script = tmp_path / "upload.py"
    script.write_text(SCRIPT, encoding="utf-8")
    at = AppTest.from_file(str(script), default_timeout=120)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    next(b for b in at.button if b.label.startswith("Load dummy sample data")).click().run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def _button(at: AppTest, prefix: str):
    return next(b for b in at.button if b.label.startswith(prefix))


def test_confirm_all_in_one_click(tmp_path):
    at = _app(tmp_path)
    ws = at.session_state["ws"]
    assert len(ws.sources) == 12 and not any(s.period_confirmed for s in ws.sources.values())

    # File details are one section per file below the periods table.
    assert {e.label.split("  -  ")[0] for e in at.expander} == {f"📄 {wb.file_name}" for wb in ws.files.values()}

    _button(at, "✅ Confirm all 12").click().run()
    assert not at.exception, [e.value for e in at.exception]
    ws = at.session_state["ws"]
    assert all(s.period_confirmed for s in ws.sources.values())
    assert _button(at, "✅ All periods confirmed").disabled
    assert not [e.value for e in at.error]

    _button(at, "Clear all confirmations").click().run()
    assert not any(s.period_confirmed for s in at.session_state["ws"].sources.values())


def test_table_edit_changes_period(tmp_path):
    from ui.pages import upload

    at = _app(tmp_path)
    ws = at.session_state["ws"]
    src = ws.ordered_sources()[0]
    edited = upload.pd.DataFrame([{"Month": "Jan", "Year": 2024, "Confirmed": True}], index=[src.source_id])
    assert upload._apply_period_edits(ws, [src], edited)
    assert src.period == date(2024, 1, 1) and src.period_confirmed
    assert not upload._apply_period_edits(ws, [src], edited)  # unchanged on a second pass
