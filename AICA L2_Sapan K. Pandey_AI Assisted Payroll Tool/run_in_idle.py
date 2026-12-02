"""Run the payroll tool from IDLE: open this file in IDLE, edit the SETTINGS, press F5.

Change STEP to 1, 2, 3 or 4 and press F5 each time:
  1 = suggest column mapping (writes mapping.json - open it, check it, set "confirmed": true)
  2 = prepare the payroll (maker)
  3 = approve the payroll (checker - use a different CHECKER name from MAKER)
  4 = record that a VERIFY rate item was checked against the official source
"""
import os
import subprocess
import sys

# ----------------------------- SETTINGS (edit these) -----------------------------
STEP = 1
CLIENT = "ACME"                 # short client code: letters, digits, - or _
MONTH = "2026-11"               # pay month as YYYY-MM
INPUT = "examples/sample_input.xlsx"    # your salary sheet (.xls / .xlsx)
MASTER = "examples/sample_master.csv"   # your employee master file
MAPPING = "mapping.json"
ROOT = "runs"                   # output folder; keep the same one every month
MAKER = "maker1"
CHECKER = "checker1"
RATE_ITEM = "V1"                # used in STEP 4 (V1, V2, V3 or V4)
ACKNOWLEDGE_WARNINGS = True     # STEP 3: confirm you have read the warnings
# ---------------------------------------------------------------------------------

here = os.path.dirname(os.path.abspath(__file__))
os.chdir(here)
sys.path.insert(0, here)

try:
    import openpyxl, xlrd  # noqa: F401,E401
except ImportError:
    print("Installing openpyxl and xlrd (one time)...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "openpyxl", "xlrd"])

from payroll_tool.cli import main  # noqa: E402

if STEP == 1:
    args = ["suggest-mapping", "--input", INPUT, "--out", MAPPING]
elif STEP == 2:
    args = ["run", "--root", ROOT, "--client", CLIENT, "--month", MONTH, "--input", INPUT,
            "--master", MASTER, "--mapping", MAPPING, "--user", MAKER]
elif STEP == 3:
    args = ["approve", "--root", ROOT, "--client", CLIENT, "--month", MONTH, "--user", CHECKER]
    if ACKNOWLEDGE_WARNINGS:
        args.append("--acknowledge-warnings")
elif STEP == 4:
    args = ["rates-confirm", "--root", ROOT, "--item", RATE_ITEM, "--user", CHECKER]
else:
    raise SystemExit("STEP must be 1, 2, 3 or 4")

print(f"--- STEP {STEP} ---")
code = main(args)
print(f"--- finished (exit code {code}) ---")
if STEP == 2 and code == 0:
    print("Open the folder:", os.path.join(here, ROOT, CLIENT, MONTH))
