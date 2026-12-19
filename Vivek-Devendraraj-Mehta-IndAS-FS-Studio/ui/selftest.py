"""Self-test: checks, on this PC, that everything the app needs works - data file, backups folder, fonts, the demo company
built end to end (statements, casting, Excel, Word, PDF with page numbers), the audit-trail seal, the desktop window and
optional tools. Nothing is changed: the demo is built in memory and the files go to a temporary folder that is deleted."""
import io
import platform
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

from .state import ROOT, STATE


def _t(area, test, fn):
    t0 = time.time()
    try:
        ok, detail = fn()
        status = "Pass" if ok is True else ("Warning" if ok is None else "Fail")
    except Exception as e:  # noqa: BLE001
        status, detail = "Fail", f"{type(e).__name__}: {e}"
    return {"Area": area, "Test": test, "Result": status, "Detail": str(detail)[:300], "Seconds": round(time.time() - t0, 2)}


def run_selftest():
    from engine.compute import build
    from engine.config import load_config
    from engine.docx_writer import render_docx
    from engine.excel_writer import write_excel
    from engine.loader import load_pack
    from engine.pdf_writer import _fonts, render_pdf
    from engine.report_model import build_document
    cfg = load_config()
    out, ctx = [], {}
    tmp = Path(tempfile.mkdtemp(prefix="fs_selftest_"))
    try:
        out.append(_t("PC", "Python version", lambda: (sys.version_info >= (3, 11), platform.python_version())))
        out.append(_t("PC", "Operating system", lambda: (True, f"{platform.system()} {platform.release()}")))
        out.append(_t("Data", "Data file health check", lambda: (not STATE.db.integrity(), STATE.db.integrity() or "OK")))

        def audit():
            n, bad = STATE.db.verify_audit()
            return (bad is None, f"{n} entries sealed" + (f"; entry {bad} does not match" if bad else ""))
        out.append(_t("Data", "Audit trail seal", audit))

        def writable():
            d = STATE.backup_dir()
            d.mkdir(parents=True, exist_ok=True)
            f = d / ".write_test"
            f.write_bytes(b"ok")
            f.unlink()
            free = shutil.disk_usage(d).free / 1e9
            return (free > 0.5 if free > 0.2 else False, f"{d} · {free:,.1f} GB free")
        out.append(_t("Data", "Backups folder can be written", writable))
        out.append(_t("Documents", "Fonts for PDF", lambda: (lambda r: (r[0] != "Helvetica", f"{r[0]}" + (" (₹ supported)" if r[2] else " (₹ printed as Rs.)")))(
            _fonts(cfg, cfg["doc_themes"]["themes"][cfg["doc_themes"]["default"]]["font"]))))
        demo = next(iter(sorted((ROOT / "sample_data").glob("*/Complete*.xlsx"))), None)

        def load():
            ctx["pack"] = load_pack(demo.read_bytes(), cfg)[0]
            return (True, demo.parent.name)
        out.append(_t("Demo company", "Load the demo input pack", load if demo else lambda: (False, "sample_data folder missing")))
        if "pack" in ctx:
            def bld():
                ctx["R"] = build(ctx["pack"], cfg)
                bad = [c for c in ctx["R"].checks if c["Status"] not in ("OK", "Rounding")]
                return (not bad, f"{len(ctx['R'].checks)} checks, {len(bad)} not OK")
            out.append(_t("Demo company", "Build statements and casting checks", bld))
        if "R" in ctx:
            R, pack = ctx["R"], ctx["pack"]
            doc = build_document(R, pack, cfg)

            def xl():
                import openpyxl
                data, n = write_excel(R, pack, cfg, {"stamp": "self-test"})
                (tmp / "t.xlsx").write_bytes(data)
                wb = openpyxl.load_workbook(io.BytesIO(data))
                return (len(wb.sheetnames) > 5, f"{len(wb.sheetnames)} sheets, {n} casting checks, {len(data) // 1024} KB")
            out.append(_t("Outputs", "Excel with live formulas", xl))

            def wd():
                from docx import Document
                data = render_docx(doc, cfg, R.company.get("Company Name", ""), {"stamp": "self-test"})
                d = Document(io.BytesIO(data))
                return (len(d.paragraphs) > 50, f"{len(d.sections)} sections, {len(d.tables)} tables, {len(data) // 1024} KB")
            out.append(_t("Outputs", "Word document", wd))

            def pdf():
                from pypdf import PdfReader
                data = render_pdf(doc, cfg, R.company.get("Company Name", ""), {"stamp": "self-test", "draft": True})
                r = PdfReader(io.BytesIO(data))
                txt = r.pages[1].extract_text() if len(r.pages) > 1 else ""
                return (len(r.pages) > 5 and any(ch.isdigit() for ch in txt), f"{len(r.pages)} pages; contents page numbered")
            out.append(_t("Outputs", "PDF with page numbers", pdf))

        def native():
            from ui.main import native_available
            ok = native_available()
            return (True if ok else None, "Desktop window available" if ok else "Opens in the browser (WebView2 runtime not found) - that is fine")
        out.append(_t("PC", "Desktop window (WebView2)", native))

        def office():
            cands = [p for p in STATE.cfg["settings"].get("soffice_candidates", []) if Path(p).exists()]
            word = False
            if platform.system() == "Windows":
                try:
                    import winreg
                    winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Word.Application")
                    word = True
                except OSError:
                    word = False
            ok = word or bool(cands)
            return (True if ok else None, "Microsoft Word found" if word else (f"LibreOffice: {cands[0]}" if cands else "Neither found - 'PDF via Word' is "
                                                                                                                   "not available; the built-in PDF works"))
        out.append(_t("PC", "Word / LibreOffice for 'PDF via Word'", office))

        def libs():
            import importlib.metadata as md
            need = [ln.split("==")[0].strip() for ln in (ROOT / "requirements.txt").read_text().splitlines()
                    if ln.strip() and not ln.startswith("#") and "==" in ln and ";" not in ln]
            missing = []
            for n in need:
                try:
                    md.version(n)
                except md.PackageNotFoundError:
                    missing.append(n)
            return (not missing, "all installed" if not missing else "missing: " + ", ".join(missing))
        out.append(_t("PC", "Required libraries", libs))
    except Exception:  # noqa: BLE001
        out.append({"Area": "Self-test", "Test": "Unexpected", "Result": "Fail", "Detail": traceback.format_exc(limit=2)[-300:], "Seconds": 0})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out
