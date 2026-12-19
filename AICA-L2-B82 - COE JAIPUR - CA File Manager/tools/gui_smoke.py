"""Offscreen GUI smoke test: seeds demo data, opens every page, saves screenshots. Usage: gui_smoke.py <outdir>"""
import os, sys, shutil, tempfile, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
out = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()
os.makedirs(out, exist_ok=True)
tmp = tempfile.mkdtemp(prefix="cafm_gui_")
os.environ["CAFM_HOME"] = os.path.join(tmp, "home")
import pymupdf
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QCoreApplication
from cafm.config import Config
from cafm import db, clients
from cafm.scanner import Scanner
from cafm.duplicates import DuplicateEngine

src = os.path.join(tmp, "Downloads"); os.makedirs(src)
cfg = Config({"destination_root": os.path.join(tmp, "Client Documents"), "quarantine_path": os.path.join(tmp, "Q"),
              "database_path": os.path.join(tmp, "t.db"), "ocr": {"enabled": False}, "source_folders": [src],
              "scan": {"use_processes": False}, "reports": {"output_dir": os.path.join(tmp, "rep")}})
conn = db.open_db(cfg)
for n, pan, gst, cat, fl in (("Alpha Demo Traders", "AAAPD0001D", "27AAAPD0001D1Z5", "Proprietorship", {"tax_audit": True}),
                             ("Beta Demo Enterprises Pvt Ltd", "AAACD0002D", "07AAACD0002D1Z2", "Private Limited Company", {"books": True}),
                             ("Gamma Demo Person", "AAAPD0003D", "", "Salaried Individual", {})):
    clients.save_client(conn, {"name": n, "pan": pan, "gstins": [gst] if gst else [], "category": cat, "flags": fl})

def pdf(name, text):
    d = pymupdf.open(); p = d.new_page(); p.insert_text((50, 70), text, fontsize=10); d.save(os.path.join(src, name)); d.close()
pdf("a1.pdf", "INDIAN INCOME TAX RETURV VERIFICATION FORM\nITR-V\nPAN: AAAPD0001D\nAssessment Year 2025-26\nAcknowledgement Number 1234567")
shutil.copy(os.path.join(src, "a1.pdf"), os.path.join(src, "a1 (1).pdf"))
pdf("form26as.pdf", "Form 26AS Annual Tax Statement\nPAN of Deductee: AAACD0002D\nFinancial Year 2024-25")
pdf("gstr3b_apr.pdf", "FORM GSTR-3B\nGSTIN 27AAAPD0001D1Z5\nFinancial Year 2025-26 Period April")
pdf("Gamma Demo Person bank stmt.pdf", "Statement of Account\nOpening Balance 1,000\nClosing Balance 5,000\nIFSC DEMO0001234\nFY 2025-26")
pdf("scan0001.pdf", "something unreadable here")
pdf("itr_ack_2425.pdf", "Acknowledgement Number 99999\nITR-2\nAssessment Year 2024-25\nPAN: AAAPD0003D Gamma Demo Person")
open(os.path.join(src, "invoice.pdf.exe"), "wb").write(b"MZ" + b"\0" * 50)
Scanner(cfg).run([src]); DuplicateEngine(cfg).run_all()
conn.execute("INSERT OR IGNORE INTO review_queue(file_id,reason) SELECT id,'sample' FROM files WHERE name='scan0001.pdf'")

app = QApplication(sys.argv)
from cafm.gui.main_window import MainWindow, NAV
errors = []
for theme in ("light", "dark"):
    cfg["theme"] = theme
    w = MainWindow(cfg); w.show(); w.resize(1400, 860)
    for i, (key, label, cls) in enumerate(NAV):
        w.nav.setCurrentRow(i)
        app.processEvents()
        try:
            w.pages[i].refresh()
        except Exception as e:
            import traceback; traceback.print_exc(); errors.append((label, str(e)))
        app.processEvents()
        if theme == "light" or key == "dashboard":
            w.grab().save(os.path.join(out, f"{theme}_{i:02d}_{key}.png"))
    w.ctx.watcher = None
    w.timer.stop()
    w.close()
print("ERRORS:", errors)
print("OUT:", out)
