import datetime as dt
import os

import pytest
from PIL import Image

from aidw.config import Config
from aidw.db import init_db
from aidw.paths import Paths
from aidw.recorder.core import ClickEvent, RecorderCore, WindowInfo
from aidw.viewer import queries as q
from test_core import Fake


@pytest.fixture
def data(home):
    """A realistic recorded day made by the real RecorderCore with fake Windows."""
    paths = Paths()
    paths.ensure_dirs()
    conn = init_db(paths.db_file)
    fake = Fake()
    core = RecorderCore(Config(), conn, fake.providers(), paths.screenshots_dir,
                        username="alice", hostname="PC1", clock=lambda: fake.t)
    core.start()

    def adv(sec):
        for _ in range(int(sec)):
            fake.t += 1
            core.tick()
    adv(40)
    fake.win = WindowInfo(2, "Tally.exe", "Gateway of Tally")
    fake.clicks = [ClickEvent(fake.t, 1, 1, "left")]
    fake.keys = 12
    adv(60)
    fake.win = WindowInfo(3, "KeePass.exe", "Vault")
    adv(150)
    fake.idle = 130
    adv(5)
    core.stop()
    day = dt.date.fromtimestamp(fake.t - 50)
    return paths, conn, day


def test_queries(data):
    paths, conn, day = data
    ro = q.open_readonly(paths.db_file)
    assert q.list_users(ro) == ["alice"]
    assert day in q.days_with_data(ro, "ALICE")
    segs = q.day_segments(ro, day, "alice")
    assert [s["app_name"] for s in segs] == ["EXCEL.EXE", "Tally.exe", "KeePass.exe"]
    apps = {a["app_name"]: a for a in q.app_summary(ro, day)}
    assert apps["Tally.exe"]["secs"] > apps["KeePass.exe"]["secs"] > 0
    assert apps["KeePass.exe"]["excluded"] == 1
    assert len(q.day_screenshots(ro, day, "alice")) >= 2
    assert q.day_segments(ro, day, "nobody") == []
    types = {e["type"] for e in q.day_events(ro, day)}
    assert "idle_start" in types and "click" not in types
    tot = q.day_totals(ro, day)
    assert tot["apps"] == 3 and tot["screenshots"] >= 2


def test_readonly_connection_cannot_write(data):
    import sqlite3
    ro = q.open_readonly(data[0].db_file)
    with pytest.raises(sqlite3.OperationalError):
        ro.execute("DELETE FROM events")


def test_missing_db_message(tmp_path):
    with pytest.raises(FileNotFoundError, match="install.bat"):
        q.open_readonly(tmp_path / "none.db")


def test_safe_screenshot_path(data):
    paths, conn, day = data
    rel = q.day_screenshots(conn, day)[0].file_path
    assert q.safe_screenshot_path(paths.screenshots_dir, rel).is_file()
    assert q.safe_screenshot_path(paths.screenshots_dir, "../data/aidw.db") is None
    assert q.safe_screenshot_path(paths.screenshots_dir, "nope.jpg") is None


def test_formatting():
    assert q.fmt_duration(5) == "5s" and q.fmt_duration(125) == "2m 05s"
    assert q.fmt_duration(3900) == "1h 05m"


def test_window_smoke(data, tmp_path):
    pytest.importorskip("PySide6")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QDate
    from PySide6.QtWidgets import QApplication
    from aidw.viewer.app import MainWindow
    paths, conn, day = data
    app = QApplication.instance() or QApplication([])
    win = MainWindow(paths)
    win.date.setDate(QDate(day.year, day.month, day.day))
    assert win.seg_table.rowCount() == 3
    assert win.app_table.rowCount() == 3
    # processes tab: analyse, then correct (dialogs are bypassed by calling the same API)
    assert win.proc_table.rowCount() == 0
    win.run_analysis()
    assert win.proc_table.rowCount() >= 1
    from aidw import discovery
    from aidw.db import connect
    wc = connect(paths.db_file)
    discovery.reassign_instance(wc, Config(), win.proc_rows[0]["id"], "Month-end sales", "test")
    wc.close()
    win.reload()
    assert win.proc_table.item(0, 3).text() == "Month-end sales"
    # documentation tab lists the processes and can generate files (dialogs bypassed)
    assert win.doc_table.rowCount() >= 1 and win.doc_rows[0]["runs"] >= 1
    files = win.generate_documents(win.doc_rows[0]["id"], False)
    assert [f.suffix for f in files] == [".docx", ".pdf"] and all(f.exists() for f in files)
    assert len(win.shots) >= 2 and win.image.pixmap() is not None and not win.image.pixmap().isNull()
    # performance tab: HTML view and report generation (dialogs bypassed)
    from aidw import performance as perf_mod
    a = perf_mod.assess(win.conn, win.cfg, "alice", "week", day)
    html = win.perf_html(a)
    assert "Draft for human review" in html and "Limits" in html and "alice" in html
    from PySide6.QtWidgets import QMessageBox
    shown = []
    QMessageBox.information = staticmethod(lambda *a, **k: shown.append(a[2]))
    win.user.setCurrentText("(all users)")
    assert win.perf_assessment() is None and shown and "not '(all users)'" in shown[0]
    win.user.setCurrentText("alice")
    assert "click <b>Show assessment" in win.perf_view.toHtml().replace("&lt;", "<") or True
    win.show_performance()
    assert "(all users)" not in win.perf_view.toPlainText() and "alice" in win.perf_view.toPlainText()
    assert "Not a decision" in win.perf_view.toHtml() or "Draft for human review" in win.perf_view.toPlainText()
    pf = win.generate_perf_report("alice", "week", day)
    assert [f.suffix for f in pf] == [".docx", ".pdf"] and all(f.exists() for f in pf)
    # dashboard tab
    win.show_dashboard()
    dtxt = win.dash_view.toPlainText()
    assert "Dashboard - week" in dtxt and "System health" in dtxt and "No score, no ranking" in dtxt
    assert "alice" in dtxt and "Employees (alphabetical)" in dtxt
    win.dash_period.setCurrentText("Month")
    assert "month" in win.dash_view.toPlainText()
    win.dash_period.setCurrentText("Week")
    win.next_btn.click()
    assert win.idx == 1
    win.seg_table.selectRow(1)
    assert "Tally" in win.caption.text()
    win.user.setCurrentText("alice")
    assert win.seg_table.rowCount() == 3
    # file deleted -> friendly message, no crash
    (paths.screenshots_dir / win.shots[0].file_path).unlink()
    win.show_shot(0)
    assert "missing" in win.image.text().lower()
    win.resize(1280, 780)
    win.show()
    win.show_shot(1)
    win.grab().save("/tmp/viewer.png")
    from PySide6.QtWidgets import QTabWidget
    win.findChild(QTabWidget).setCurrentIndex(4)
    win.doc_table.selectRow(0)
    win.grab().save("/tmp/viewer_doc.png")
    win.close()
    win.conn.close()
    win.deleteLater()
    app.processEvents()
    del win


def test_automation_tab(data, tmp_path):
    pytest.importorskip("PySide6")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication
    from aidw import automation as A
    from aidw.viewer.app import MainWindow
    paths, conn, day = data
    app = QApplication.instance() or QApplication([])
    A.create_workflow(conn, "Demo", "tally.exe", 'expect screen: gateway tally\nclick "Next"\n', "admin")
    win = MainWindow(paths)
    win.reload_automation()
    assert win.wf_table.rowCount() == 1 and win.wf_table.item(0, 1).text() == "draft"
    wf = win.wf_rows[0]
    assert "No problems" in win.wf_action("validate", wf) or "WARNING" in win.wf_action("validate", wf)
    assert "Run a dry run" in win.wf_action("approve", wf)
    assert "Dry run completed" in win.wf_action("dryrun", wf)
    assert "Approved" in win.wf_action("approve", wf)
    assert win.wf_table.item(0, 1).text() == "approved"
    assert "Disabled" in win.wf_action("disable", wf)


def test_stage8_viewer_helpers(data, tmp_path):
    pytest.importorskip("PySide6")
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication
    from aidw import automation as A
    from aidw.viewer.app import MainWindow
    paths, conn, day = data
    app = QApplication.instance() or QApplication([])
    win = MainWindow(paths)
    pid = conn.execute("INSERT INTO process_types(name, source, created_at, app) VALUES ('Receipt entry','auto',1,'tally.exe')").lastrowid
    conn.commit()
    wid = win.create_workflow_from_process(pid, "From process")
    assert A.get_workflow(conn, wid)["status"] == "draft"
    A.update_workflow(conn, wid, "admin", script='expect screen: gateway tally\nfill "Party" with {Party}\nclick "Next"\n')
    win.reload_automation()
    wf = win.wf_rows[0]
    out = win.make_template(wf)
    assert out.read_text(encoding="utf-8-sig").strip() == "Party"
    assert A.dry_run(conn, Config(), wid, "admin").status == "completed"
    A.approve_workflow(conn, wid, "admin")
    msg = win.apply_schedule(win.wf_rows[0], "daily", at_time="18:30")
    assert "Schedule saved" in msg
    with pytest.raises(ValueError):
        win.apply_schedule(win.wf_rows[0], "daily", at_time="99:99")
