"""Logic behind the simple window (no GUI code here, so it can be tested)."""
import json
import os
import tempfile
from datetime import date
from pathlib import Path

from .excel_io import read_table
from .mapping import REQUIRED, suggest_mapping
from .pipeline import approve_run, run_payroll
from .rates import RateTable
from .store import Store

DEFAULTS = {"client": "", "month": "", "input": "", "master": "", "root": "", "user": "", "labour_code_pf": "0", "out_format": "xlsx",
            "company": "", "address": ""}


def load_settings(path):
    try:
        return {**DEFAULTS, **json.loads(Path(path).read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return dict(DEFAULTS)


def save_settings(path, s):
    try:
        Path(path).write_text(json.dumps(s, indent=2), encoding="utf-8")
    except OSError:
        pass


def check_settings(s):
    """Return a list of plain-language problems (empty = OK)."""
    p = []
    if not s["client"].strip():
        p.append("Enter a client code (letters and digits, for example APFT).")
    if len(s["month"]) != 7 or s["month"][4] != "-":
        p.append("Enter the pay month like 2026-11.")
    for key, label in (("input", "salary file"), ("master", "employee master file")):
        if not s[key] or not os.path.isfile(s[key]):
            p.append(f"Choose the {label}.")
    if not s["root"]:
        p.append("Choose the output folder.")
    if not s["user"].strip():
        p.append("Enter your name in 'Prepared by'.")
    return p


def prepare(s, confirm_cb, today=None):
    """Run the payroll. `confirm_cb(rows, unmapped)` must return True if the person
    accepts the column mapping. Returns the run_payroll result, or a dict with
    status 'CANCELLED' / 'MAPPING_INCOMPLETE'."""
    headers, _ = read_table(s["input"])
    store = Store(s["root"], s["client"])
    saved = store.load_mapping()
    mapping_path = None
    if saved and saved.get("confirmed") and saved.get("headers") == headers \
            and all(r in saved["mapping"] for r in REQUIRED):
        pass  # same layout as last time: reuse the confirmed mapping
    else:
        sug = suggest_mapping(headers)
        mapping = {x["canonical"]: x["header"] for x in sug if x["canonical"]}
        missing = [r for r in REQUIRED if r not in mapping]
        if missing:
            return {"status": "MAPPING_INCOMPLETE", "missing": missing, "headers": headers}
        rows = [(x["header"], x["canonical"]) for x in sug if x["canonical"]]
        unmapped = [x["header"] for x in sug if not x["canonical"]]
        if not confirm_cb(rows, unmapped):
            return {"status": "CANCELLED"}
        fd, mapping_path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"confirmed": True, "mapping": mapping}, f)
    try:
        cfg = {"pf_wage_mode": "labour_code" if s.get("labour_code_pf") == "1" else "basic_da"}
        return run_payroll(s["root"], s["client"], s["month"], s["input"], s["master"], s["user"],
                           mapping_path=mapping_path, config=cfg, today=today,
                           out_format=s.get("out_format", "xlsx"))
    finally:
        if mapping_path:
            os.remove(mapping_path)


def approve(s, approver, acknowledge, today=None):
    """Approve the latest DRAFT of the month. If the approver is the same person as the
    preparer, the approval is recorded openly as a self-approval."""
    return approve_run(s["root"], s["client"], s["month"], approver, acknowledge_warnings=acknowledge, today=today)


def needs_self_approval(s):
    store = Store(s["root"], s["client"])
    vs = store.versions(s["month"])
    return bool(vs) and store.read_run(s["month"], vs[-1])["maker"] == s["user"]


def pending_rates(s):
    store = Store(s["root"], s["client"])
    rt = RateTable.load(None, store.rates_confirm_path)
    return [(v["id"], v["item"]) for v in rt.verify_items() if not v.get("checked_on")]


def confirm_rate(s, item_id, user):
    store = Store(s["root"], s["client"])
    RateTable.confirm(item_id, date.today(), store.rates_confirm_path)
    Store(s["root"], "_global").audit("RATE_CONFIRMED", user, item=item_id)


def load_register(folder):
    """Rows of the payroll register (CSV or Excel) in a run folder, for the on-screen table."""
    import csv
    folder = Path(folder)
    for f in sorted(folder.glob("*payroll_register*")):
        if f.suffix.lower() == ".csv":
            with open(f, newline="", encoding="utf-8-sig") as fh:
                return list(csv.DictReader(fh))
        if f.suffix.lower() == ".xlsx":
            import openpyxl
            wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
            rows = list(wb.worksheets[0].iter_rows(values_only=True))
            wb.close()
            head = [str(h) for h in rows[0]]
            return [{h: ("" if v is None else str(v)) for h, v in zip(head, r)} for r in rows[1:]]
    return []


def generate_payslips(s):
    """Make payslip PDFs from the latest APPROVED run of the month.
    Returns (folder, number_of_payslips, combined_pdf_path)."""
    from .payslip import make_pdfs
    store = Store(s["root"], s["client"])
    approved = [v for v in store.versions(s["month"]) if store.read_run(s["month"], v)["status"] == "APPROVED"]
    if not approved:
        raise ValueError("There is no approved payroll for this month yet. Process and approve it first.")
    rd = store.run_dir(s["month"], approved[-1])
    data = json.loads((rd / "payslips.json").read_text(encoding="utf-8"))
    files, combined = make_pdfs(data, s.get("company", ""), s.get("address", ""), rd / "Payslips")
    return rd / "Payslips", len(files), combined
