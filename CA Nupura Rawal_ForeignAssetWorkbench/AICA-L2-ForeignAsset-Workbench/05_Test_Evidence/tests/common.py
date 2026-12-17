"""Shared helpers for the tests."""
import csv
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "02_Source_Code"
SAMPLES = ROOT / "sample_data"
sys.path.insert(0, str(SRC))

from fa_engine import Case, FxRates, MissingRateError, PriceBook, compute, load_rules  # noqa: E402,F401

TAXPAYERS = ("arjun_rao", "meera_iyer", "kabir_shah")


def load_case(key):
    profile = json.loads((SAMPLES / key / "profile.json").read_text())
    with open(SAMPLES / key / "transactions.csv", encoding="utf-8") as fh:
        return Case(profile, list(csv.DictReader(fh)))


def run(key, rules=None):
    return compute(load_case(key), rules or load_rules(), FxRates(),
                   PriceBook().load_csv(SAMPLES / "prices_2025.csv"))


def engine_value(result, table, row, column):
    if table in ("A1", "A2", "A3"):
        value = result[table][row - 1][column]
        return value["inr"]
    if table == "BMA":
        return result["BMA"][column]
    if table == "Workings":
        return None
    if table == "FSI":
        if column.startswith("Income"):
            return result["FSI"][row - 1]["(b) Income from outside India"]
        name = {"Tax paid outside India": "(c) Tax paid outside India",
                "Tax payable in India": "(d) Tax payable in India",
                "Tax relief available": "(e) Tax relief available"}[column]
        return result["FSI"][row - 1][name]
    if table == "TR":
        records = result["FSI"][row - 1]
        return records["(c) Tax paid outside India" if "paid" in column else "(e) Tax relief available"]


def expected_rows():
    """Read expected_results.xlsx after LibreOffice/Excel has calculated the formulas.
    Falls back to the Python column (calc 2) if no spreadsheet engine is installed."""
    from openpyxl import load_workbook

    path = SAMPLES / "expected_results.xlsx"
    office = shutil.which("soffice") or shutil.which("libreoffice")
    if office:
        out = Path(tempfile.mkdtemp())
        subprocess.run([office, "--headless", "--convert-to", "xlsx", "--outdir", str(out), str(path)],
                       check=True, capture_output=True)
        path = out / path.name
    sheet = load_workbook(path, data_only=True)["Summary"]
    for taxpayer, table, row, column, formula, python, _ in sheet.iter_rows(min_row=2, values_only=True):
        yield taxpayer, table, row, column, formula if isinstance(formula, (int, float)) else None, python
