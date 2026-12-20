"""Render every screen with the fake demo data, in light and dark mode, and save PNGs.
Usage: python tests/shot_all.py <out folder>   (offscreen; no real client data)."""
import os, sys, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtCore import QTimer, qInstallMessageHandler
from PySide6.QtWidgets import QApplication, QMessageBox
from f146 import ui, theme, pipeline
from f146.upload_ui import UploadDialog
import demo_data

problems = []
qInstallMessageHandler(lambda mode, ctx, msg: problems.append(msg) if "propagateSizeHints" not in msg else None)
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
app = QApplication([])
root = tempfile.mkdtemp()
d, ids = demo_data.build(os.path.join(tempfile.mkdtemp(), "s.db"), root)
samples = tempfile.mkdtemp()
demo_data.add_v2(d, ids, root, samples)


def settle(ms=450):   # let fades finish before grabbing
    import time
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


for mode in ("light", "dark"):
    theme.apply(app, mode)
    lg = ui.LoginDialog(d); lg.setWindowOpacity(1); lg.show(); settle(); lg.grab().save(f"{out}/{mode}-01-sign-in.png"); lg.close()
    w = ui.MainWindow(d); w.resize(1366, 768); w.show(); settle()
    names = [f"{i + 2:02d}-" + w.tabs.tabText(i).lower().replace(" ", "-") for i in range(w.tabs.count())]
    for i, n in enumerate(names):
        w.tabs.setCurrentIndex(i); settle()
        QTimer.singleShot(0, lambda: None); settle()
        w.grab().save(f"{out}/{mode}-{n}.png")
    e = ui.FormEditor(d, ids[0], w); e.resize(1366, 768); e.show(); settle(); e.grab().save(f"{out}/{mode}-07-form-editor.png"); e.close()
    e = ui.FormEditor(d, ids[4], w); e.resize(1366, 768); e.show(); settle(); e.grab().save(f"{out}/{mode}-08-filed-form-read-only.png"); e.close()
    forms = [f for f in d.forms() if pipeline.needs(root, f)]
    dlg = UploadDialog(d, forms, w); dlg.show(); settle(); dlg.grab().save(f"{out}/{mode}-09-run-filing.png"); dlg.close()
    rd = ui.RecordDialog("Client", ui.CLIENT_FORM, d.client(1), w); rd.show(); settle(); rd.grab().save(f"{out}/{mode}-10-client-dialog.png"); rd.close()
    rd = ui.RemitteeDialog("Remittee", d.remittees(1)[0], w); rd.show(); settle(); rd.grab().save(f"{out}/{mode}-12-remittee-trc.png"); rd.close()
    e = ui.FormEditor(d, ids[1], w); e.resize(1366, 900); e.show(); settle(); e.grab().save(f"{out}/{mode}-13-editor-approved-udin.png"); e.close()
    dd = ui.DataFolderDialog(); dd.show(); settle(); dd.grab().save(f"{out}/{mode}-14-first-run-folder.png"); dd.close()
    def grab_about(mode=mode):
        for m in app.topLevelWidgets():
            if isinstance(m, QMessageBox) and m.isVisible():
                m.grab().save(f"{out}/{mode}-11-about.png")
                m.done(0)
    QTimer.singleShot(300, grab_about)
    QTimer.singleShot(3000, lambda: [m.done(0) for m in app.topLevelWidgets() if isinstance(m, QMessageBox)])
    w.about()
    w.toggle_theme(); settle()   # exercise the toggle + crossfade path
    w.close()
print("saved to", out)
print("Qt warnings:", problems or "none")
