#!/usr/bin/env python3
"""
run_weekly_demo.py - simulates two weekly runs of the unattended workflow against a mock Tally.

  Week 1 (as of 30-Nov-2026): payables posted so far.
  Week 2 (as of 07-Dec-2026): accountants posted 3 more vouchers during the week.
Output goes to weekly_demo/ : Cashflow_MASTER.xlsx, snapshots/, reports/, logs/, backups/
"""
import shutil
import subprocess
import sys
from pathlib import Path

import mock_data
import mock_tally_server
import weekly_workflow

HERE = Path(__file__).parent
DEMO = HERE / "weekly_demo"
SRC = HERE.parent / "5_Supporting_Data" / "Anonymised_Consolidated_Cashflow.xlsx"
PORT = 9096


def main():
    shutil.rmtree(DEMO, ignore_errors=True)
    DEMO.mkdir()
    shutil.copy2(SRC, DEMO / "Cashflow_MASTER.xlsx")
    srv = mock_tally_server.start_mock_server(PORT)
    common = ["--tally-url", f"http://127.0.0.1:{PORT}", "--fast", "--no-notify"]
    try:
        print("######## WEEK 1 ########")
        rc1 = weekly_workflow.main(["--as-of", "2026-11-30"] + common)
        print("\n(During the week the accountants post 3 more vouchers in Tally)\n")
        mock_data.VOUCHERS.extend(mock_data.SECOND_WAVE)
        print("######## WEEK 2 ########")
        rc2 = weekly_workflow.main(["--as-of", "2026-12-07"] + common)
    finally:
        srv.shutdown()
    last = sorted((DEMO / "reports").glob("*.md"))[-1]
    print("\n==================== WEEK 2 REPORT ====================\n")
    print(last.read_text(encoding="utf-8"))
    rc3 = 0
    if shutil.which("soffice") or shutil.which("libreoffice"):
        print("\n==================== INDEPENDENT VERIFICATION ====================")
        rc3 = subprocess.call([sys.executable, str(HERE / "verify_sync.py"), "--original", str(SRC),
                               "--linked", str(DEMO / "Cashflow_MASTER.xlsx"), "--report", str(DEMO / "verification_report.md")])
    return rc1 or rc2 or rc3


if __name__ == "__main__":
    sys.exit(main())
