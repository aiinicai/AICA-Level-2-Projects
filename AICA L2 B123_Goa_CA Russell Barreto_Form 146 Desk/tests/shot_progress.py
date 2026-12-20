"""Screenshots of the Filing progress tab and the Run dialog on the fake demo data."""
import os, sys, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtWidgets import QApplication
from f146 import ui
from f146.upload_ui import UploadDialog
from f146 import pipeline
import demo_data
out = sys.argv[1]
app = QApplication([]); app.setStyleSheet(ui.STYLE)
root = tempfile.mkdtemp()
d, ids = demo_data.build(os.path.join(tempfile.mkdtemp(), "s.db"), root)
w = ui.MainWindow(d); w.resize(1400, 560); w.show(); w.tabs.setCurrentIndex(1); app.processEvents()
w.grab().save(f"{out}/progress.png")
forms = [f for f in d.forms() if pipeline.needs(root, f)]
dlg = UploadDialog(d, forms); dlg.show(); app.processEvents(); dlg.grab().save(f"{out}/run.png")
print("saved")
