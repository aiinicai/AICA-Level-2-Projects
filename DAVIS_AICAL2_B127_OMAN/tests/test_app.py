from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")


def button(at, label):
    return next(b for b in at.button if b.label == label)


def test_app_runs_end_to_end_and_hides_stale_results():
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception
    button(at, "Run journal entry tests").click().run()
    assert not at.exception
    # The sample has two planted unbalanced entries, so that control check must show as a difference.
    assert all("Difference" in e.value or "accounts agree" in e.value for e in at.error), [e.value for e in at.error]
    assert at.metric[0].value != "0"
    at.sidebar.text_input[0].input("Changed Entity").run()
    assert not at.metric and any("have changed" in w.value for w in at.warning)
