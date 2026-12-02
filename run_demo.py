#!/usr/bin/env python3
"""
run_demo.py - one-click demonstration (no Tally needed).

  1. Copies the anonymised cashflow to  demo_output/Cashflow_LIVE.xlsx
  2. Starts a mock Tally and runs SYNC 1  (the accountants' payables so far)
  3. 'Accountants post' 3 more vouchers, then runs SYNC 2 -> the cashflow moves by itself
  4. Runs the independent verification (if LibreOffice is installed) and prints a before/after table

Run:  python run_demo.py
"""
import shutil
import subprocess
import sys
from pathlib import Path

import openpyxl

import mock_data
import mock_tally_server
import tally_cashflow_sync as sync

HERE = Path(__file__).parent
SRC = HERE.parent / "5_Supporting_Data" / "Anonymised_Consolidated_Cashflow.xlsx"
OUT = HERE / "demo_output"
LIVE = OUT / "Cashflow_LIVE.xlsx"
PORT = 9099
AS_OF = "2026-11-30"


def lo_values(path, tag):
    """Recalculate with LibreOffice and return Consolidated outflow lines for Dec-26 / Jan-27 (None if no LibreOffice)."""
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        return None
    tmp = OUT / f"calc_{tag}"
    tmp.mkdir(exist_ok=True)
    subprocess.run([exe, "--headless", "--calc", "--convert-to", "xlsx:Calc MS Excel 2007 XML", "--outdir", str(tmp), str(path)],
                   check=True, capture_output=True, timeout=300)
    ws = openpyxl.load_workbook(tmp / path.name, data_only=True)["Consolidated (Categorywise)"]
    rows = {str(ws.cell(r, 1).value).strip(): r for r in range(6, 54) if ws.cell(r, 1).value}
    out = {}
    for label in ["Freelancers / Part timers", "Trade Payables", "Admin Costs", "Total Outflows (B)", "Closing Balance (Opening + A - B + C)"]:
        out[label] = (ws.cell(rows[label], 13).value, ws.cell(rows[label], 14).value)   # Dec-26 (M), Jan-27 (N)
    shutil.rmtree(tmp, ignore_errors=True)
    return out


def main():
    OUT.mkdir(exist_ok=True)
    shutil.copy2(SRC, LIVE)
    base = lo_values(LIVE, "before")
    srv = mock_tally_server.start_mock_server(PORT)
    args = ["--workbook", str(LIVE), "--source", "tally", "--tally-url", f"http://127.0.0.1:{PORT}",
            "--as-of", AS_OF, "--backup-dir", str(OUT / "backups")]
    try:
        print("=== SYNC 1: payables already posted in Tally ===")
        if sync.main(args) != 0:
            return 1
        after1 = lo_values(LIVE, "sync1")
        print("\n=== Accountants post 3 more vouchers in Tally (2 new payables, 1 payment) ===")
        for v in mock_data.SECOND_WAVE:
            print(f"   {v['company']}: {v['vtype']} {v['vno']}  {v['party'] or v['entries'][0]['ledger']}  - {v['case']}")
        mock_data.VOUCHERS.extend(mock_data.SECOND_WAVE)
        print("\n=== SYNC 2 ===")
        if sync.main(args) != 0:
            return 1
        after2 = lo_values(LIVE, "sync2")
    finally:
        srv.shutdown()

    if base and after1 and after2:
        print("\nConsolidated cashflow (OMR)                    Original      After sync 1     After sync 2")
        for period, idx in (("Dec-26", 0), ("Jan-27", 1)):
            print(f"  -- {period}")
            for label in base:
                short = label.replace(" (Opening + A - B + C)", "")
                print(f"  {short:<38}{base[label][idx]:>12,.3f}{after1[label][idx]:>16,.3f}{after2[label][idx]:>16,.3f}")
    else:
        print("\n(LibreOffice not found - open demo_output/Cashflow_LIVE.xlsx in Excel to see the updated figures.)")
    print(f"\nWorkbook: {LIVE}")
    print("Tabs added: Tally_Summary, Tally_Feed, Tally_Exceptions, Tally_Sync_Log")
    if base:
        print("\n=== Independent verification ===")
        rc = subprocess.call([sys.executable, str(HERE / "verify_sync.py"), "--original", str(SRC), "--linked", str(LIVE),
                              "--report", str(OUT / "verification_report.md")])
        return rc
    return 0


if __name__ == "__main__":
    sys.exit(main())
