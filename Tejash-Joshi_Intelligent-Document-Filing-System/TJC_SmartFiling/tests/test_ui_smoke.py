"""Build every screen offscreen and exercise the main flows without user interaction."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from conftest import ABC_GSTIN, PQR_GSTIN, invoice_text, make_pdf, setup_clients  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from ui.theme import STYLE
    app.setStyleSheet(STYLE)
    yield app


def test_all_pages_build_and_refresh(qapp, env, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    setup_clients(env)
    make_pdf(env["dl"] / "123.pdf", invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN))
    from ui.app_context import AppContext
    from ui.main_window import MainWindow, PAGES
    ctx = AppContext(env["db"])
    ctx.save_many({k: env["settings"][k] for k in ("download_folder", "client_root", "report_dir", "min_file_age_seconds")})
    ctx.save("ocr_enabled", False)
    win = MainWindow(ctx)
    win.show()
    for key, _, _ in PAGES:
        win.show_page(key)
        qapp.processEvents()
    # run a preview synchronously through the processing page's completion handler
    page = win.pages["processing"][0]
    res = ctx.engine().run_batch("Preview")
    page._done(res)
    assert page.table.rowCount() == 1
    assert page.table.item(0, 2).text() == "Preview - ready to file"
    win.pages["recon"][0].run(False)
    win.pages["exceptions"][0].refresh()
    win.pages["history"][0].refresh()
    assert win.pages["history"][0].table.rowCount() >= 1
    win.pages["folders"][0]._test()
    assert "ABC Limited" in win.pages["folders"][0].t_result.text() or "E0" in win.pages["folders"][0].t_result.text()
    win.close()
