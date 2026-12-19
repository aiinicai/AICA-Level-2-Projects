"""Built-in self-test for source and packaged (PyInstaller) builds.

    DocVaultAI.exe --self-test report.json
    python -m docvault --self-test report.json

Runs the critical non-GUI dependencies in-process (no window, no network) and writes a JSON report.
Exit code 0 = all checks passed, 1 = at least one check failed. Uses a throw-away data folder.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path


def _check(results: list, name: str, fn) -> None:
    t = time.time()
    try:
        detail = fn()
        results.append({"check": name, "ok": True, "detail": detail, "seconds": round(time.time() - t, 2)})
    except Exception:  # noqa: BLE001
        results.append({"check": name, "ok": False, "detail": traceback.format_exc()[-2500:],
                        "seconds": round(time.time() - t, 2)})


def run_self_test(out: str | Path) -> int:
    results: list[dict] = []
    home = Path(tempfile.mkdtemp(prefix="docvault_selftest_"))
    os.environ["DOCVAULT_HOME"] = str(home)

    def crypt_provider():
        from pypdf._crypt_providers import crypt_provider as cp
        if cp[0] != "cryptography":
            from pypdf._crypt_providers import _cryptography  # noqa: F401  re-raise the real import error
        return f"pypdf crypt provider: {cp}"

    def aes_gcm():
        from .core.backup import decrypt_bytes, encrypt_bytes
        blob = encrypt_bytes(b"self-test payload", "Self-Test-Password-1")
        assert decrypt_bytes(blob, "Self-Test-Password-1") == b"self-test payload"
        return "AES-256-GCM + scrypt round trip ok"

    def sample_documents():
        from .core import demo
        kinds = {}
        for rel, kind, content in demo.sample_files():
            kinds[kind] = kinds.get(kind, 0) + 1
        return f"{sum(kinds.values())} sample documents generated in memory: {kinds}"

    def full_context():
        from .app_paths import AppPaths
        from .core import audit, demo, organiser, reports
        from .core.context import AppContext
        ctx = AppContext(AppPaths(home))
        try:
            info = demo.generate_demo(ctx.paths, db=ctx.db)
            s = audit.run_audit(ctx, info["root"], audit.AuditOptions())
            pid = organiser.build_plan(ctx, ctx.paths.samples / demo.DEMO_DEST, source=info["root"])
            pdf = reports.export_report(ctx, "audit_summary", "pdf")
            xl = reports.export_report(ctx, "document_register", "xlsx")
            return (f"demo {info.get('files', '?')} files; audit {s['files']} files, {s['findings']} findings; "
                    f"plan #{pid}; reports {pdf.name}, {xl.name}; OCR: {ctx.ocr.status_text()}; "
                    f"classifier: {ctx.classifier.status_text()}")
        finally:
            ctx.close()

    def fts5():
        import sqlite3
        c = sqlite3.connect(":memory:")
        c.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
        return f"SQLite {sqlite3.sqlite_version} with FTS5"

    def watchdog_observer():
        from watchdog.observers import Observer
        o = Observer()
        o.schedule(__import__("watchdog.events").events.FileSystemEventHandler(), str(home), recursive=False)
        o.start(); o.stop(); o.join(5)
        return type(o).__name__

    _check(results, "pypdf AES provider (cryptography)", crypt_provider)
    _check(results, "backup encryption", aes_gcm)
    _check(results, "sample document generation", sample_documents)
    _check(results, "SQLite FTS5", fts5)
    _check(results, "watchdog observer", watchdog_observer)
    _check(results, "demo → audit → plan → reports", full_context)

    ok = all(r["ok"] for r in results)
    report = {"ok": ok, "frozen": bool(getattr(sys, "frozen", False)), "python": sys.version.split()[0],
              "results": results}
    Path(out).write_text(json.dumps(report, indent=1), encoding="utf-8")
    import shutil
    shutil.rmtree(home, ignore_errors=True)
    return 0 if ok else 1
