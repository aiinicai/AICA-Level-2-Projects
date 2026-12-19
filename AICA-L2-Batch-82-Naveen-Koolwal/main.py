"""CA File Manager - entry point.

  python main.py                 launch the GUI
  python main.py --selftest      headless end-to-end check (used to verify the packaged .exe)
  python main.py --weekly-report generate the weekly report and exit (for Windows Task Scheduler)
  python main.py --init-db       create/upgrade the database and exit
"""
import multiprocessing
import os
import sys


def selftest() -> int:
    import tempfile, shutil, json
    tmp = tempfile.mkdtemp(prefix="cafm_selftest_")
    os.environ["CAFM_HOME"] = os.path.join(tmp, "home")
    from cafm.config import Config
    from cafm import db, clients, routing
    from cafm.scanner import Scanner
    from cafm.duplicates import DuplicateEngine
    import pymupdf
    src = os.path.join(tmp, "src"); os.makedirs(src)
    cfg = Config({"destination_root": os.path.join(tmp, "Client Documents"), "quarantine_path": os.path.join(tmp, "Q"),
                  "database_path": os.path.join(tmp, "t.db"), "ocr": {"enabled": False},
                  "reports": {"output_dir": os.path.join(tmp, "rep")}})
    conn = db.open_db(cfg)
    clients.save_client(conn, {"name": "Alpha Demo Traders", "pan": "AAAPD0001D", "category": "Proprietorship", "gstins": ["27AAAPD0001D1Z5"]})
    for i in range(6):
        d = pymupdf.open(); p = d.new_page()
        p.insert_text((50, 80), f"INDIAN INCOME TAX RETURN VERIFICATION FORM\nPAN: AAAPD0001D\nAssessment Year 2025-26\nAcknowledgement Number 12345678901234{i}")
        d.save(os.path.join(src, f"scan{i}.pdf")); d.close()
    shutil.copy(os.path.join(src, "scan0.pdf"), os.path.join(src, "scan0 - copy.pdf"))
    # other formats exercise python-docx, openpyxl, Pillow + ImageHash
    import docx, openpyxl
    from PIL import Image, ImageDraw
    dd = docx.Document(); dd.add_paragraph("Computation of Total Income for Alpha Demo Traders PAN AAAPD0001D " * 6); dd.save(os.path.join(src, "comp.docx"))
    wb = openpyxl.Workbook(); wb.active.append(["ledger", "entry"] * 20); wb.save(os.path.join(src, "book.xlsx"))
    im = Image.new("RGB", (200, 120), "white"); ImageDraw.Draw(im).ellipse([20, 20, 150, 100], fill="black"); im.save(os.path.join(src, "pic.png"))
    import pdfplumber, pytesseract, watchdog.observers, yaml  # noqa: F401  (import check for the frozen build)
    st = Scanner(cfg).run([src])          # uses the multi-process extraction pool
    ready = conn.execute("SELECT COUNT(*) FROM files WHERE status='ready' AND doc_type='ITR_V' AND fy='2024-25'").fetchone()[0]
    out = DuplicateEngine(cfg).run_all()
    moved = routing.organise_ready(conn, cfg)["moved"]
    from cafm import reports
    rep = reports.generate(cfg)
    phash = conn.execute("SELECT COUNT(*) FROM files WHERE phash IS NOT NULL").fetchone()[0]
    doctext = conn.execute("SELECT COUNT(*) FROM files WHERE ext IN ('.docx','.xlsx') AND text_len>0").fetchone()[0]
    ok = st["seen"] == 10 and ready == 7 and phash == 1 and doctext == 2 and out["summary"]["groups"] == 1 and moved == 6 and os.path.exists(rep["pdf"]) and os.path.exists(rep["xlsx"])
    print(json.dumps({"scan": st, "ready": ready, "dups": out["summary"], "moved": moved, "report": os.path.basename(rep["pdf"])}, default=str))
    print("SELFTEST OK" if ok else "SELFTEST FAILED")
    conn.close()
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if ok else 1


def main() -> int:
    multiprocessing.freeze_support()
    args = sys.argv[1:]
    from cafm.logs import setup_logging
    setup_logging()
    if "--selftest" in args:
        return selftest()
    from cafm.config import Config
    cfg = Config.load()
    if "--init-db" in args:
        from cafm import db
        db.open_db(cfg).close(); print("Database ready:", cfg["database_path"]); return 0
    if "--weekly-report" in args:
        from cafm import db, reports
        db.open_db(cfg).close()
        r = reports.generate(cfg); print(r["pdf"]); return 0
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import Qt
    app = QApplication(sys.argv)
    app.setApplicationName("CA File Manager")
    from cafm.gui.main_window import MainWindow
    w = MainWindow(cfg)
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
