"""Render main screens offscreen with demo data and save PNGs (for checking layout)."""
import os, sys, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication
from f146 import ui, model
from f146.db import DB
out = sys.argv[1]
app = QApplication([]); app.setStyleSheet(ui.STYLE)
d = DB(os.path.join(tempfile.mkdtemp(), "t.db"))
d.add_user("Demo CA", "ca", "1234"); d.login("Demo CA", "1234")
d.save_ca_profile({"name": "DEMO CA", "pan": "AAAPA1111A", "mrn": "123456", "firm": "Demo & Co", "frn": "123456W", "address": "Panaji", "place": "Panaji"})
cid = d.save_client({"code": "DHPL", "name": "DEMO HOTELS PRIVATE LIMITED", "pan": "AAACD1234E", "address": "1 Demo Road, Panaji, Goa 403001", "status": "Company", "residential_status": "Resident", "bank_ifsc": "HDFC0000001", "bank_name": "Demo Bank", "bank_branch": "Panaji", "bank_bsr": "6360001", "ad_same": "Yes"})
rid = d.save_remittee(cid, {"name": "Example Systems Ltd", "tin": "GB123", "country": "United Kingdom", "address": "1 Sample St, London", "trc_no": "TRC1", "dtaa": "India - UK DTAA"})
data = model.defaults_for(d.client(cid), d.remittee(rid))
data["remittance"].update(currency="GBP", amount_foreign="1200", amount_inr="135000", proposed_date="2026-12-30")
d.save_form(cid, rid, data)
w = ui.MainWindow(d); w.show(); app.processEvents(); w.grab().save(f"{out}/main.png")
w.tabs.setCurrentIndex(1); app.processEvents(); w.grab().save(f"{out}/clients.png")
e = ui.FormEditor(d, 1); e.show(); app.processEvents(); e.grab().save(f"{out}/editor.png")
print("saved")
