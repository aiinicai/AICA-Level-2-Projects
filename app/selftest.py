"""`MedCompare.exe --selftest`: proves the packaged build really works on this machine.

Reads a bundled text report, a bundled scan (OCR), a three-report series, writes Excel and PDF, creates the main window
offscreen and asserts the network guard is active. Exit code 0 only if every check passes. A windowed exe has no console, so
results are also written to a log file.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import traceback
from pathlib import Path


def _selftest_dir() -> Path:
    from core import paths

    d = paths.resource_path("data", "selftest")
    if d.exists() and any(d.glob("*.pdf")):
        return d
    if paths.is_frozen():
        raise FileNotFoundError("bundled selftest reports are missing")
    from tests.make_fixtures import generate_selftest_set      # source runs may generate them on demand

    out = Path(tempfile.mkdtemp(prefix="medcompare_selftest_set_"))
    generate_selftest_set(out)
    return out


def run(log_path: str | None = None) -> int:
    lines: list[str] = []
    failures: list[str] = []

    def say(msg: str) -> None:
        lines.append(msg)
        if sys.stdout:
            try:
                print(msg, flush=True)
            except Exception:
                pass

    def check(name: str, ok: bool, detail: str = "") -> None:
        say(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" - {detail}" if detail else ""))
        if not ok:
            failures.append(name)

    t0 = time.time()
    try:
        from core import netguard

        netguard.install()
        check("network guard is active and blocks connections", netguard.is_active())

        from core.analyse import compare
        from core.pipeline import process_file
        from core.settings import Settings
        from export.model import build_model
        from export.files import export_files

        s = Settings()
        src = _selftest_dir()
        check("bundled selftest reports found", len(list(src.glob("*.pdf"))) >= 5, str(len(list(src.glob("*.pdf")))))

        text = process_file(str(src / "single_text.pdf"), None, s)
        check("text PDF read", text.status in ("Done", "Needs review") and len(text.parameters) >= 8,
              f"{len(text.parameters)} values, status {text.status}")
        check("text PDF patient name", "priya" in text.patient.name.lower(), "name found" if text.patient.name else "no name")

        scan = process_file(str(src / "single_scan.pdf"), None, s)
        check("scanned PDF read through OCR", scan.status in ("Done", "Needs review") and len(scan.parameters) >= 5,
              f"{len(scan.parameters)} values, status {scan.status}")
        check("scan patient name", "fatima" in scan.patient.name.lower())
        check("scan page treated as image", any(p.kind == "scan" for p in scan.pages))

        series = [process_file(str(src / f"series_{k}.pdf"), None, s, sequence=i) for i, k in enumerate((3, 1, 2))]   # scrambled order
        comp = compare(series, s)
        dates = [c.iso_date for c in comp.columns]
        check("comparison orders reports earliest to latest", dates == sorted(dates) and len(dates) == 3, ", ".join(dates))

        model = build_model(series, s)
        out = Path(tempfile.mkdtemp(prefix="medcompare_selftest_out_"))
        written = export_files(model, str(out), "selftest")
        names = sorted(Path(p).suffix for p in written)
        check("Excel and PDF written", names == [".pdf", ".xlsx"])
        for p in written:
            b = Path(p).read_bytes()
            ok = (b[:2] == b"PK") if p.endswith(".xlsx") else (b[:5] == b"%PDF-")
            check(f"{Path(p).suffix} is a valid file", ok and len(b) > 2000, f"{len(b)} bytes")

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        from app.ui.main_window import MainWindow

        app = QApplication.instance() or QApplication([])
        w = MainWindow(s)
        w.show()
        app.processEvents()
        check("main window opens", w.isVisible() and not w.export_btn.isEnabled(), "Export starts disabled")
        w.close()
        for p in written:
            try:
                os.remove(p)
            except OSError:
                pass
    except Exception as e:  # noqa: BLE001
        failures.append("exception")
        say("[FAIL] unexpected error: " + type(e).__name__)
        say(traceback.format_exc(limit=6))

    say(f"Selftest finished in {time.time() - t0:.1f}s: {'ALL CHECKS PASSED' if not failures else 'FAILED: ' + ', '.join(failures)}")
    if log_path:
        try:
            Path(log_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
        except OSError:
            pass
    return 0 if not failures else 1
