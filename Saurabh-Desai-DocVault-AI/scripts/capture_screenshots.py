"""Drive the real GUI through the demonstration workflow and capture screenshots of every screen.

Usage:  python scripts/capture_screenshots.py [<empty-runtime-dir> <output-dir>]
Defaults: build/screens_home and docs/screenshots.
Runs on the native Windows Qt platform. Uses only synthetic demonstration data; the Windows
account name shown in screenshots is replaced by a placeholder (see scripts/_neutral.py).
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _neutral import ROOT, neutral_home, neutralise_account  # noqa: E402

if len(sys.argv) >= 3:
    home, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
else:
    home, out = neutral_home("screens_home"), ROOT / "docs" / "screenshots"
os.environ["DOCVAULT_HOME"] = str(home)
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtWidgets import QApplication  # noqa: E402

from docvault.app_paths import AppPaths  # noqa: E402
from docvault.core import backup, demo  # noqa: E402
from docvault.core.context import AppContext  # noqa: E402
from docvault.core.organiser import approve_plan  # noqa: E402
from docvault.gui import theme  # noqa: E402
from docvault.gui.main_window import DemoDialog, MainWindow  # noqa: E402

neutralise_account()

app = QApplication(sys.argv)
app.setStyleSheet(theme.stylesheet("dark"))
ctx = AppContext(AppPaths(home))
ctx.settings.set("debounce_seconds", 1.0, log=False)
w = MainWindow(ctx)
w.resize(1500, 940)
w.show()
log = []


def pump(sec):
    end = time.time() + sec
    while time.time() < end:
        app.processEvents()
        time.sleep(0.02)


def wait(pred, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        pump(0.2)
        if pred():
            return True
    return False


def shot(name, key=None):
    if key:
        w.go(key)
    pump(0.8)
    out.mkdir(parents=True, exist_ok=True)
    w.grab().save(str(out / f"{name}.png"))
    log.append(name)


pump(1.0)
dlg = DemoDialog(w)
dlg.generate()
log.append("demo: " + dlg.status.text())
dlg.close()
root = str(demo.demo_root(ctx.paths))
shot("01_dashboard_empty", "dashboard")
# Audit through the GUI (background worker)
a = w.pages["audit"]
w.go("audit")
a.source.setText(root)
a.opts["full_text_index"].setChecked(True)
a.start()
assert wait(lambda: a.task is None and a.start_btn.isEnabled(), 120), "audit did not finish"
log.append("audit: " + a.status.text())
shot("02_audit_findings", "audit")
# Organise through the GUI
o = w.pages["organise"]
w.go("organise")
o.source.setCurrentText(root)
o.dest.setText(str(ctx.paths.samples / demo.DEMO_DEST))
o.generate()
pump(0.5)
shot("03_organise_preview")
approve_plan(ctx, o.plan_id)  # equivalent of the approval dialog (clicked by the user in normal use)
o.approve_execute()
assert wait(lambda: o.task is None, 120), "organisation did not finish"
log.append("organise: " + o.status.text())
shot("04_organise_executed", "organise")
# Continuous monitoring through the GUI
m = w.pages["monitor"]
w.go("monitor")
m.do_start()
assert wait(lambda: ctx.db.scalar("SELECT COUNT(*) FROM monitoring_events WHERE event_type='reconciliation'"), 60)
acts = demo.simulate_changes(ctx.paths, db=ctx.db)
log.append("simulated: " + "; ".join(acts))
assert wait(lambda: ctx.db.scalar("SELECT COUNT(*) FROM monitoring_events WHERE event_type IN ('modified')") and
            ctx.db.scalar("SELECT COUNT(*) FROM monitoring_events WHERE event_type='new_file'") and
            ctx.db.scalar("SELECT COUNT(*) FROM monitoring_events WHERE event_type IN ('renamed','moved')"), 60)
m.refresh()
shot("05_monitor_activity", "monitor")
m.tabs.setCurrentIndex(1)
shot("06_monitor_alerts")
# Classification correction + learning
doc = ctx.db.one("SELECT id FROM documents WHERE filename LIKE 'misc document%'")
ctx.classifier.record_review(doc["id"], "Correspondence", "Please see attached. Follow up next week regarding pending items.")
shot("07_register", "register")
reg = w.pages["register"]
reg.table.select_keys({ctx.db.scalar("SELECT id FROM documents WHERE filename='GSTR3B_Mar2024.pdf'")})
pump(0.5)
shot("08_register_details")
shot("09_exception_centre", "exceptions")
mid = ctx.classifier.train_candidate(notes="Retrained after demo correction")
w.go("learning")
w.pages["learning"].models.select_keys({mid})
shot("10_learning_centre")
backup.create_backup(ctx, ctx.paths.backups, "Demo-Backup-2024")
shot("11_reports", "reports")
shot("12_backup", "backup")
shot("13_settings", "settings")
shot("14_dashboard", "dashboard")
ctx.settings.set("theme", "light", log=False)
w.apply_theme()
shot("15_dashboard_light", "dashboard")
ctx.settings.set("theme", "dark", log=False)
m.do_stop()
w._quitting = True
w.hide()
ctx.close()
print("\n".join(log))
print("screenshots:", out)
