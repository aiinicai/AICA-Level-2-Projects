"""Run the full suite and write a plain-text report next to this file."""
import io
import sys
import time
import unittest
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from mis_automation.bootstrap import ensure_packages  # noqa: E402

ensure_packages()

suite = unittest.defaultTestLoader.discover(str(HERE), pattern="test_*.py")
buf = io.StringIO()
t0 = time.time()
res = unittest.TextTestRunner(stream=buf, verbosity=2).run(suite)
dt = time.time() - t0
text = buf.getvalue()
header = (f"AUTOMATED TEST REPORT - Orion Peak MIS Automation\nRun: {datetime.now():%d-%b-%Y %H:%M}   Python {sys.version.split()[0]}\n"
          f"Tests run: {res.testsRun}   Failures: {len(res.failures)}   Errors: {len(res.errors)}   "
          f"Skipped: {len(res.skipped)}   Duration: {dt:.1f}s\n"
          f"RESULT: {'PASS' if res.wasSuccessful() else 'FAIL'}\n{'=' * 78}\n")
(HERE / "test_report.txt").write_text(header + text, encoding="utf-8")
print(header + text)
sys.exit(0 if res.wasSuccessful() else 1)
