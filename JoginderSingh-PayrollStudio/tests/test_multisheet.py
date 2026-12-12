"""One workbook with a sheet per month: each sheet is loaded as a separate source."""

from __future__ import annotations

import io
from datetime import date

import openpyxl
from streamlit.testing.v1 import AppTest

from core.ingest import load_workbook_bytes, plan_sheets
from core.periods import detect_period, period_from_text
from sample_data.generate import WORKBOOK_NAME, write_workbook
from ui.state import Workspace


def _xlsx(sheets: dict[str, list[list]]) -> bytes:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


HEAD = ["CODE", "EMP NAME", "DEPARTMENT", "GROSSSALARY", "NETPAY"]


def _rows(n: int, base: int = 1000) -> list[list]:
    return [HEAD] + [[f"E{i:03}", f"Person {i}", "Ops", base + i, base + i - 100] for i in range(n)]


def _ws_with(name: str, content: bytes) -> tuple[Workspace, str]:
    ws = Workspace()
    wb = load_workbook_bytes(name, content)
    ws.files[wb.sha256] = wb
    plan = plan_sheets(wb)
    ws.skipped[wb.sha256] = plan.skipped if plan.multi else {}
    ws.sync_sheets(wb.sha256, plan.sheets)
    return ws, wb.sha256


def test_sample_workbook_loads_every_month_sheet(tmp_path):
    path = write_workbook(tmp_path)
    assert period_from_text(WORKBOOK_NAME) is None  # the file name itself carries no month
    ws, sha = _ws_with(path.name, path.read_bytes())
    plan = plan_sheets(ws.files[sha])
    assert plan.multi and len(plan.sheets) == 12
    assert plan.sheets[0] == "Apr-25" and plan.sheets[-1] == "Mar-26"
    assert set(plan.skipped) == {"Summary", "Notes"}
    periods = sorted(s.period for s in ws.sources.values())
    assert periods == [date(2025 + (m + 3) // 12, (m + 3) % 12 + 1, 1) for m in range(12)]
    for s in ws.sources.values():  # every sheet's period agrees with its own sheet name
        assert s.period == period_from_text(s.sheet)
    labels = [b.label for b in ws.bundles()]
    assert all(f" / {b.sheet}" in b.label for b in ws.bundles()) and len(set(labels)) == 12


def test_sheet_name_beats_shared_file_name():
    content = _xlsx({"Jun-25": _rows(5), "Jul-25": _rows(6)})
    ws, sha = _ws_with("May-25.xlsx", content)
    got = {s.sheet: s.period for s in ws.sources.values()}
    assert got == {"Jun-25": date(2025, 6, 1), "Jul-25": date(2025, 7, 1)}
    assert not any("disagree" in w for s in ws.sources.values() for w in s.table.warnings)

    ws.sync_sheets(sha, ["Jun-25"])  # back to one sheet: ordinary file rules (file name first)
    (only,) = ws.sources.values()
    assert only.period == date(2025, 5, 1)


def test_detect_period_orders():
    assert detect_period(None, "May-25.xlsx", "Jun-25").period == date(2025, 5, 1)
    g = detect_period(None, "May-25.xlsx", "Jun-25", prefer_sheet=True)
    assert g.period == date(2025, 6, 1) and g.source == "sheet" and not g.conflict
    g = detect_period(None, "May-25.xlsx", "Data", prefer_sheet=True)
    assert g.period == date(2025, 5, 1) and g.source == "filename"
    g = detect_period(["01-08-2025"] * 3, "May-25.xlsx", "Jun-25", prefer_sheet=True)
    assert g.period == date(2025, 8, 1) and g.source == "column"


def test_different_layout_and_empty_sheets_left_out():
    content = _xlsx({
        "Apr-25": _rows(8), "May-25": _rows(7),
        "Bank list": [["BANK", "IFSC", "BRANCH"], ["X", "Y", "Z"], ["P", "Q", "R"]],
        "Blank": [],
        "Monthly summary": _rows(3),
    })
    plan = plan_sheets(load_workbook_bytes("Payroll.xlsx", content))
    assert plan.multi and plan.sheets == ["Apr-25", "May-25"]
    assert plan.skipped["Bank list"] == "column headings differ from the main sheet"
    assert plan.skipped["Blank"] == "empty sheet"
    assert "summary" in plan.skipped["Monthly summary"]


def test_ordinary_file_still_loads_one_sheet():
    content = _xlsx({"Payroll": _rows(20), "Notes": [["prepared by HR"]]})
    plan = plan_sheets(load_workbook_bytes("Apr25.xlsx", content))
    assert plan.sheets == ["Payroll"] and not plan.multi


def test_upload_page_sample_workbook(tmp_path):
    script = tmp_path / "upload.py"
    script.write_text("from ui.theme import apply_theme\napply_theme()\n"
                      "from ui.pages import upload as page\npage.render()\n", encoding="utf-8")
    at = AppTest.from_file(str(script), default_timeout=120)
    at.run()
    next(b for b in at.button if b.label.startswith("Load dummy sample workbook")).click().run()
    assert not at.exception, [e.value for e in at.exception]
    ws = at.session_state["ws"]
    assert len(ws.files) == 1 and len(ws.sources) == 12
    assert any("12 sheets loaded as separate months" in i.value for i in at.info)
    next(b for b in at.button if b.label.startswith("✅ Confirm all 12")).click().run()
    assert all(s.period_confirmed for s in at.session_state["ws"].sources.values())
    assert not [e.value for e in at.error]
