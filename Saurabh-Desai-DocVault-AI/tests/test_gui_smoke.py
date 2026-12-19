"""GUI smoke test: builds the real main window (offscreen Qt platform) and exercises every screen."""
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
PySide6 = pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from docvault.core import demo  # noqa: E402
from docvault.core.audit import run_audit  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def pump(app, seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


def test_main_window_all_pages(qapp, ctx):
    """T-GUI-01 Main window opens; all ten screens load and refresh from the database without errors."""
    from docvault.gui.main_window import NAV, MainWindow
    demo.seed_demo_master(ctx.db)
    root = demo.generate_demo(ctx.paths, db=ctx.db)["root"]
    run_audit(ctx, root)
    w = MainWindow(ctx)
    w.show()
    pump(qapp, 0.8)
    for key, label, _cls in NAV:
        w.go(key)
        pump(qapp, 0.2)
        assert w.stack.currentWidget() is w.pages[key]
        assert w.page_title.text()
    dash = w.pages["dashboard"]
    assert dash.cards["documents"].value.text() == "35"
    reg = w.pages["register"]
    assert len(reg.table.rows) == 35
    exc = w.pages["exceptions"]
    exc.refresh()
    assert len(exc.findings.rows) > 0
    # every visible button is either enabled or explains why it is disabled
    for page in w.pages.values():
        for b in page.findChildren(QPushButton):
            if b.isVisibleTo(page) and not b.isEnabled():
                assert b.toolTip(), f"Disabled button without explanation: {b.text()} on {page.title}"
    w._quitting = True
    w.ctx.monitor = None
    w.tasks.cancel_all()
    w.hide()


def test_organise_preview_through_gui(qapp, ctx):
    """T-GUI-02 Organise screen generates a preview into the grid; execute stays disabled until a plan exists."""
    from docvault.gui.main_window import MainWindow
    demo.seed_demo_master(ctx.db)
    root = demo.generate_demo(ctx.paths)["root"]
    run_audit(ctx, root)
    w = MainWindow(ctx)
    w.go("organise")
    page = w.pages["organise"]
    assert not page.exec_btn.isEnabled()
    page.source.setCurrentText(root)
    page.dest.setText(str(ctx.paths.samples / "GuiOut"))
    page.generate()
    pump(qapp, 0.3)
    assert len(page.preview.rows) == 35
    assert page.exec_btn.isEnabled()
    assert not (ctx.paths.samples / "GuiOut").exists()  # preview only
    w.hide()


def test_monitor_page_start_stop(qapp, ctx, src):
    """T-GUI-03 Continuous Monitor screen starts and stops monitoring and shows live events."""
    from docvault.core.monitor import register_folder
    from docvault.gui.main_window import MainWindow
    ctx.settings.set("debounce_seconds", 0.5, log=False)
    register_folder(ctx, str(src), "GUI test")
    w = MainWindow(ctx)
    w.show()
    w.go("monitor")
    page = w.pages["monitor"]
    page.do_start()
    end = time.time() + 15
    while time.time() < end and not ctx.db.scalar("SELECT COUNT(*) FROM monitoring_events WHERE event_type='baseline_established'"):
        pump(qapp, 0.2)
    (src / "gui_new.txt").write_text("Dear Sir, new correspondence. Yours faithfully")
    end = time.time() + 15
    while time.time() < end and not ctx.db.scalar("SELECT COUNT(*) FROM monitoring_events WHERE event_type='new_file'"):
        pump(qapp, 0.2)
    page.refresh_live()
    assert any("New file" in r[2] for r in page.activity.rows)
    page.do_stop()
    assert ctx.monitor.state == "stopped"
    w.hide()
