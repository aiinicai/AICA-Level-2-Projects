"""Headless render of every dashboard page with a consolidated sample result (Streamlit AppTest)."""

import pytest
from streamlit.testing.v1 import AppTest

from core.consolidate import SourceBundle, consolidate
from core.mapping import auto_map
from core.models import CleaningRules
from tests.conftest import as_source
from ui.state import Workspace

PAGES = ["executive", "custom", "field_change", "comparison", "bridge", "trend", "key_analysis", "quality",
         "reports"]


def _page_script(module: str) -> str:
    return (
        "from ui.theme import apply_theme\n"
        "apply_theme()\n"
        f"from ui.pages import {module} as page\n"
        "page.render()\n"
    )


@pytest.fixture(scope="module")
def ws(profile, sample_tables):
    st_ = auto_map(profile, [as_source(i, t) for i, t in enumerate(sample_tables)])
    bundles = [SourceBundle(f"s{i}", t.file_name, t.file_name, t.sheet, t.period_guess.period, t.header_row, t)
               for i, t in enumerate(sample_tables)]
    w = Workspace()
    w.result = consolidate(bundles, st_, profile, CleaningRules(profile_name="payroll"))
    return w


@pytest.mark.parametrize("detail", [False, True])
@pytest.mark.parametrize("module", PAGES)
def test_page_renders(ws, module, detail, tmp_path):
    script = tmp_path / f"{module}.py"
    script.write_text(_page_script(module), encoding="utf-8")
    at = AppTest.from_file(str(script), default_timeout=60)
    at.session_state["ws"] = ws
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    if detail:
        at.toggle(key="f_detail").set_value(True).run()
        assert not at.exception, [e.value for e in at.exception]
    errors = [e.value for e in at.error]
    assert not errors, errors


def test_reports_page_builds_four_files(ws, tmp_path):
    script = tmp_path / "reports.py"
    script.write_text(_page_script("reports"), encoding="utf-8")
    at = AppTest.from_file(str(script), default_timeout=120)
    at.session_state["ws"] = ws
    at.session_state["_sel_cmp"] = {"grain": "Quarter", "a": "FY 2025-26 Q2", "b": "FY 2025-26 Q3"}
    at.run()
    assert not at.exception
    assert at.radio(key="rp_grain").value == "Quarter"          # defaults follow the Comparison page
    assert at.toggle(key="f_detail").value is True               # on-screen detail is on by default
    assert not at.checkbox(key="rp_detail").disabled
    assert at.checkbox(key="rp_detail").value is False           # but downloads stay aggregates-only
    at.button[0].click().run()
    assert not at.exception, [e.value for e in at.exception]
    built = at.session_state["_reports"]
    assert set(built["files"]) == {"pptx", "pdf", "xlsx", "html"}
    assert built["stem"].endswith("FY_2025_26_Q2_vs_FY_2025_26_Q3")
    assert built["closes"] is True and built["detail"] is False
    assert [s.value for s in at.success]


def test_reports_page_builds_only_the_chosen_formats(ws, tmp_path):
    script = tmp_path / "reports2.py"
    script.write_text(_page_script("reports"), encoding="utf-8")
    at = AppTest.from_file(str(script), default_timeout=120)
    at.session_state["ws"] = ws
    at.session_state["_sel_cmp"] = {"grain": "Quarter", "a": "FY 2025-26 Q2", "b": "FY 2025-26 Q3"}
    at.run()
    assert at.multiselect(key="rp_formats").value == ["pptx", "pdf", "xlsx", "html"]    # all ticked at first
    at.multiselect(key="rp_formats").set_value(["xlsx", "html"]).run()
    at.button[0].click().run()
    assert not at.exception, [e.value for e in at.exception]
    built = at.session_state["_reports"]
    assert list(built["files"]) == ["xlsx", "html"]                                     # only what was chosen
    labels = [b.proto.label for b in at.get("download_button")]
    assert len(labels) == 2 and labels[0].startswith("Excel workbook") and labels[1].startswith("HTML dashboard")
    at.multiselect(key="rp_formats").set_value([]).run()
    assert at.button[0].disabled                                                         # nothing chosen: no build