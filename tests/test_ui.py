"""pytest-qt tests for the main window (offscreen)."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QLabel, QPushButton

from app.ui.main_window import MainWindow
from core.models import DISCLAIMER
from core.settings import Settings

pytestmark = pytest.mark.filterwarnings("ignore")

WAIT = 240_000


@pytest.fixture(scope="session")
def ui_files(tmp_path_factory) -> Path:
    from tests.make_fixtures import generate_selftest_set

    d = tmp_path_factory.mktemp("ui_files")
    generate_selftest_set(d)
    return d


@pytest.fixture(scope="session")
def locked_pdf(tmp_path_factory) -> Path:
    import datetime as dt

    from tests.make_fixtures import PEOPLE, TEST_PASSWORD, Case, write_case

    d = tmp_path_factory.mktemp("locked")
    write_case(Case("locked_cbc", "A", ["CBC"], PEOPLE["fatima"], dt.datetime(2024, 4, 4, 8, 0), seed=31), d, password=TEST_PASSWORD, kind="locked")
    return d / "locked_cbc.pdf"


@pytest.fixture
def win(qtbot):
    w = MainWindow(Settings())
    qtbot.addWidget(w)
    # dialogs never block a test: every decision is made explicitly
    w._ask_date = lambda rep: None
    w._ask_identity = lambda a, b, q: "split"
    w._ask_password = lambda name, wrong: None
    w._confirm_low_confidence = lambda n: True
    w.show()
    return w


def _drop(widget, paths: list[str]) -> None:
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
    ev = QDropEvent(QPointF(10, 10), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    widget.dropEvent(ev)


def _load(qtbot, win, paths: list[str], by_drop: bool = True) -> None:
    with qtbot.waitSignal(win.batch_finished, timeout=WAIT):
        (_drop(win.drop, paths) if by_drop else win.add_paths(paths))


def _review(win) -> None:
    win.begin_review()
    assert win.stack.currentIndex() == 1


# ------------------------------------------------------------------------------------------ drag and drop
def test_drop_one_file(qtbot, win, ui_files):
    _load(qtbot, win, [str(ui_files / "single_text.pdf")])
    assert [e.name for e in win.entries] == ["single_text.pdf"]
    assert win.entries[0].usable
    assert win.continue_btn.isEnabled()


def test_drop_several_files(qtbot, win, ui_files):
    _load(qtbot, win, [str(ui_files / f"series_{k}.pdf") for k in (1, 2, 3)])
    assert len(win.entries) == 3 and all(e.usable for e in win.entries)


def test_drop_folder(qtbot, win, ui_files, tmp_path):
    folder = tmp_path / "reports"
    folder.mkdir()
    for k in (1, 2):
        shutil.copy(ui_files / f"series_{k}.pdf", folder / f"r{k}.pdf")
    (folder / "notes.txt").write_text("not a pdf")
    _load(qtbot, win, [str(folder)])
    assert sorted(e.name for e in win.entries) == ["r1.pdf", "r2.pdf"]


def test_non_pdf_is_rejected_with_message(qtbot, win, tmp_path):
    f = tmp_path / "picture.png"
    f.write_bytes(b"\x89PNG")
    _drop(win.drop, [str(f)])
    assert win.entries == [] and "picture.png" in win.notice.text() and "PDF" in win.notice.text()


def test_same_file_twice_is_not_added_twice(qtbot, win, ui_files):
    p = str(ui_files / "single_text.pdf")
    _load(qtbot, win, [p])
    win.add_paths([p])
    assert len(win.entries) == 1 and "already" in win.notice.text()


# ------------------------------------------------------------------------------------------ single-file flow
def test_single_file_flow_to_export(qtbot, win, ui_files, tmp_path, monkeypatch):
    _load(qtbot, win, [str(ui_files / "single_text.pdf")])
    _review(win)
    assert not win.export_btn.isEnabled()                       # disabled before Confirm
    assert win.panel.table.rowCount() >= 8
    win.confirm_btn.click()
    assert win.export_btn.isEnabled()
    target = str(tmp_path / "out" / "My Summary.xlsx")
    win._choose_save_path = lambda default, flt: target
    assert "_Report_Summary_" in win._model().default_name
    with qtbot.waitSignal(win.export_finished, timeout=WAIT) as sig:
        win.export_btn.click()
    written = sig.args[0]
    assert sorted(Path(p).suffix for p in written) == [".pdf", ".xlsx"]
    assert all(os.path.getsize(p) > 1000 for p in written)
    assert Path(written[0]).stem == "My Summary"
    opened = []
    monkeypatch.setattr("export.files.open_file", lambda p: opened.append(("open", p)))
    monkeypatch.setattr("export.files.show_in_folder", lambda p: opened.append(("show", p)))
    btns = win.findChildren(QPushButton, "open_file") + win.findChildren(QPushButton, "show_folder")
    assert len(btns) == 4
    for b in btns:
        b.click()
    assert {k for k, _ in opened} == {"open", "show"}


def test_export_default_name_is_offered(qtbot, win, ui_files):
    _load(qtbot, win, [str(ui_files / "single_text.pdf")])
    _review(win)
    win.confirm_btn.click()
    offered = {}

    def choose(default, flt):
        offered["d"] = default
        return ""                                               # user cancels the dialog

    win._choose_save_path = choose
    win.export_btn.click()
    name = os.path.basename(offered["d"])
    assert name.startswith("Priya") and "_Report_Summary_20240210" in name and name.endswith(".xlsx")


# ------------------------------------------------------------------------------------------ multi-file
def test_multifile_ordering_earliest_to_latest(qtbot, win, ui_files):
    _load(qtbot, win, [str(ui_files / f"series_{k}.pdf") for k in (3, 1, 2)])      # scrambled upload order
    _review(win)
    assert len(win.groups) == 1 and len(win.groups[0].reports) == 3
    dates = [win.panel.report_combo.itemData(i).dates.used_date for i in range(3)]
    assert dates == sorted(dates)
    m = win._model()
    assert m.column_dates == sorted(m.column_dates) and m.mode == "multi"


def test_different_patients_are_never_merged_silently(qtbot, win, ui_files):
    asked = []

    def ask(a, b, q):
        asked.append(q["decision"])
        return "split"

    win._ask_identity = ask
    _load(qtbot, win, [str(ui_files / "series_1.pdf"), str(ui_files / "single_text.pdf")])
    _review(win)
    assert asked, "the user must be asked"
    assert len(win.groups) == 2                                    # split honoured


def test_user_can_choose_compare_anyway(qtbot, win, ui_files):
    win._ask_identity = lambda a, b, q: "merge"
    _load(qtbot, win, [str(ui_files / "series_1.pdf"), str(ui_files / "single_text.pdf")])
    _review(win)
    assert len(win.groups) == 1 and len(win.groups[0].reports) == 2


def test_same_patient_is_merged_without_asking(qtbot, win, ui_files):
    win._ask_identity = lambda a, b, q: pytest.fail("same patient must not trigger a question")
    _load(qtbot, win, [str(ui_files / f"series_{k}.pdf") for k in (1, 2)])
    _review(win)
    assert len(win.groups) == 1


# ------------------------------------------------------------------------------------------ confirm gating
def test_export_disabled_until_confirm_and_after_edit(qtbot, win, ui_files, tmp_path):
    _load(qtbot, win, [str(ui_files / "single_text.pdf")])
    _review(win)
    assert not win.export_btn.isEnabled()
    win.export_clicked()                                            # even a direct call exports nothing
    assert win.last_export == []
    win.confirm_btn.click()
    assert win.export_btn.isEnabled() and not win.confirm_btn.isEnabled()
    # edit a value: the confirmation is withdrawn
    from app.ui.review import C_VALUE

    row = next(r for r, (ri, pi) in enumerate(win.panel._rows) if win.panel.reports[ri].parameters[pi].value is not None)
    item = win.panel.table.item(row, C_VALUE)
    item.setText("123.4")
    ri, pi = win.panel._rows[row]
    p = win.panel.reports[ri].parameters[pi]
    assert p.edited and p.value == pytest.approx(123.4)
    assert not win.export_btn.isEnabled() and win.confirm_btn.isEnabled()
    assert not win.current_group().confirmed


def test_low_confidence_rows_are_first_and_highlighted(qtbot, win, ui_files):
    _load(qtbot, win, [str(ui_files / "single_scan.pdf")])
    _review(win)
    flags = [win.panel._needs(t) for t in win.panel._rows]
    assert any(flags), "the scan should contain values that need checking"
    assert flags == sorted(flags, reverse=True)                     # all low-confidence rows before the confident ones
    first = win.panel.table.item(0, 0)
    assert first.background().color().name() == "#fff0c2"


def test_confirm_warns_about_unchecked_values(qtbot, win, ui_files):
    _load(qtbot, win, [str(ui_files / "single_scan.pdf")])
    _review(win)
    asked = []
    win._confirm_low_confidence = lambda n: (asked.append(n), False)[1]
    win.confirm_btn.click()
    assert asked and asked[0] > 0 and not win.export_btn.isEnabled()


# ------------------------------------------------------------------------------------------ robustness
def test_cancel_during_ocr(qtbot, win, ui_files):
    files = [str(ui_files / "single_scan.pdf"), str(ui_files / "single_text.pdf")]
    win.add_paths(files)
    qtbot.waitUntil(lambda: any(e.status == "OCR" for e in win.entries) or not win.is_busy(), timeout=WAIT)
    with qtbot.waitSignal(win.batch_finished, timeout=WAIT):
        win.cancel_btn.click()
    assert [e.status for e in win.entries] == ["Cancelled", "Cancelled"]
    assert not win.is_busy() and not win.continue_btn.isEnabled()


def test_corrupt_pdf_among_good_ones(qtbot, win, ui_files, tmp_path):
    bad = tmp_path / "broken.pdf"
    bad.write_bytes(b"%PDF-1.4\nthis is not really a pdf\n")
    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    _load(qtbot, win, [str(ui_files / "series_1.pdf"), str(bad), str(empty), str(ui_files / "series_2.pdf")])
    st = {e.name: e for e in win.entries}
    assert st["series_1.pdf"].usable and st["series_2.pdf"].usable
    assert st["broken.pdf"].status == "Failed" and st["broken.pdf"].detail
    assert st["empty.pdf"].status == "Failed"
    _review(win)
    assert len(win.groups) == 1 and len(win.groups[0].reports) == 2
    assert "broken.pdf" in win.skipped_label.text()


def test_password_protected_file(qtbot, win, locked_pdf):
    from tests.make_fixtures import TEST_PASSWORD

    tries = []

    def ask(name, wrong):
        tries.append(wrong)
        return "not-the-password" if len(tries) == 1 else TEST_PASSWORD

    win._ask_password = ask
    _load(qtbot, win, [str(locked_pdf)])
    assert tries == [False, True]                                   # second prompt says the first was wrong
    assert win.entries[0].usable
    _review(win)
    win.panel.select_row(0)                                         # preview works for protected files too
    assert win.panel.preview.label.pixmap() is not None and not win.panel.preview.label.pixmap().isNull()


def test_skipping_password_leaves_file_out(qtbot, win, locked_pdf):
    _load(qtbot, win, [str(locked_pdf)])
    assert win.entries[0].status == "Skipped" and not win.continue_btn.isEnabled()


# ------------------------------------------------------------------------------------------ disclaimer, privacy
def test_disclaimer_on_every_screen(qtbot, win, ui_files):
    def shown():
        return [l.text() for l in win.findChildren(QLabel) if l.isVisible()]

    assert DISCLAIMER in shown()                                    # load screen
    _load(qtbot, win, [str(ui_files / "single_text.pdf")])
    _review(win)
    assert DISCLAIMER in shown()                                    # review screen
    from app.ui.dialogs import DateDialog, IdentityDialog, PasswordDialog, SettingsDialog, TrendPickerDialog

    rep = win.entries[0].report
    for dlg in (PasswordDialog("x.pdf"), DateDialog(rep), SettingsDialog(Settings()), TrendPickerDialog(["a"], [], 3),
                IdentityDialog(rep, rep, {"decision": "ask", "reasons": []})):
        assert any(l.text() == DISCLAIMER for l in dlg.findChildren(QLabel))


def test_clear_all_local_data(tmp_path):
    from core import paths
    from core.privacy import clear_all_local_data

    d = paths.app_data_dir()
    (d / "cache").mkdir(exist_ok=True)
    (d / "cache" / "x.json").write_text("{}")
    (d / "user_aliases.json").write_text("{}")
    tmp = paths.session_temp_dir() / "page.jpg"
    tmp.write_bytes(b"x")
    clear_all_local_data()
    assert not (d / "cache").exists() and not (d / "user_aliases.json").exists() and not tmp.exists()


def test_start_over_forgets_everything(qtbot, win, ui_files):
    _load(qtbot, win, [str(ui_files / "single_text.pdf")])
    win.start_over()
    assert win.entries == [] and win.table.rowCount() == 0 and win.stack.currentIndex() == 0

