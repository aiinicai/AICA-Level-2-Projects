"""
GSTR-2B -> Tally purchase vouchers : pipeline (capstone / demo edition).

Steps:  read  ->  validate  ->  match against Tally masters (SIMULATED from a JSON file)  ->
        preview (Excel)  ->  build voucher XML files.
Nothing is posted to a live Tally in this edition.
"""
import json
import os
from datetime import datetime

from gstr2b_reader import read_2b
from tally_xml import purchase_ledger_for, rate_key, lines_for, voucher_xml

KIND_LABEL = {"INV": "Purchase", "CN": "Debit Note (supplier CN)", "DN": "Purchase (supplier DN)"}


def load_settings(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _last_day(period):
    import calendar
    try:
        m, y = int(period[:2]), int(period[2:])
        return datetime(y, m, calendar.monthrange(y, m)[1]).date()
    except Exception:
        return None


def load_files(paths, cfg):
    """Read GSTR-2B files -> (docs, messages)."""
    docs, msgs = [], []
    for p in paths:
        try:
            meta, ds = read_2b(p)
        except Exception as e:
            msgs.append(f"{os.path.basename(p)}: could not read - {e}")
            continue
        if meta.get("gstin") and cfg.get("company_gstin") and meta["gstin"] != cfg["company_gstin"]:
            msgs.append(f"{os.path.basename(p)}: belongs to GSTIN {meta['gstin']}, not {cfg['company_gstin']} - skipped")
            continue
        if meta.get("skipped_sections"):
            msgs.append(f"{os.path.basename(p)}: sections left for manual handling: " + ", ".join(meta["skipped_sections"]))
        for d in ds:
            d["file"] = os.path.basename(p)
            d["return_period"] = meta.get("period", "")
        docs += ds
    for d in docs:
        validate(d, cfg)
    seen = set()
    for d in docs:                                   # duplicate inside the uploaded files
        k = (d["kind"], d["gstin"], d["number"].lower())
        if k in seen and d["status"] == "Ready":
            d["status"] = "Duplicate in file"
        seen.add(k)
    docs.sort(key=lambda d: (d["date"] or datetime.max.date(), d["name"], d["number"]))
    return docs, msgs


def validate(d, cfg):
    """Arithmetic and rule checks. Sets d['status'] to Ready / ERROR / Skip."""
    d["errors"], d["notes"] = [], []
    d["party"], d["party_new"] = "", False
    d["taxable"] = round(sum(i["txval"] for i in d["items"]), 2)
    for k in ("igst", "cgst", "sgst", "cess"):
        d[k] = round(sum(i[k] for i in d["items"]), 2)
    d["diff"] = round(d["value"] - d["taxable"] - d["igst"] - d["cgst"] - d["sgst"] - d["cess"], 2)
    d["vch_date"] = (_last_day(d.get("return_period", "")) or d["date"]) if cfg.get("voucher_date") == "period_end" else d["date"]

    if not d["date"]:
        d["errors"].append("Date could not be read")
    if not d["number"]:
        d["errors"].append("Invoice / note number is empty")
    for it in d["items"]:
        if not purchase_ledger_for(it, cfg):
            d["errors"].append(f"No purchase ledger configured for GST rate {rate_key(it['rate'])}%")
    if abs(d["diff"]) > float(cfg.get("max_round_off", 1)):
        d["errors"].append(f"Invoice value differs from taxable+tax by {d['diff']:.2f} (more than allowed round-off)")

    if d["errors"]:
        d["status"] = "ERROR"
    elif d["rcm"] and cfg.get("skip_rcm", True):
        d["status"] = "Skip: RCM"
    else:
        d["status"] = "Ready"
        if not d["itc"]:
            d["notes"].append("ITC not available - booked as per books of account")


def check_against_masters(docs, cfg, masters):
    """
    Party-ledger matching and duplicate detection, using a JSON snapshot of Tally masters
    (the production tool reads the same facts live from Tally's XML gateway).

    Party match order:  1. explicit override by GSTIN   2. ledger carrying the same GSTIN
                        3. exact name match             4. otherwise a NEW ledger is proposed
    Duplicate rule:     same party + same supplier invoice number already booked  ->  skip
    """
    ledgers = masters["ledgers"]
    refs = {(p.lower(), r.lower()) for p, r in masters.get("existing_vouchers", [])}
    by_gstin = {}
    for name, info in ledgers.items():
        if info.get("gstin"):
            by_gstin.setdefault(info["gstin"].upper(), []).append(name)
    lower_names = {n.lower(): n for n in ledgers}
    overrides = {k.upper(): v for k, v in cfg.get("party_overrides", {}).items()}

    for d in docs:
        if d["status"] in ("ERROR", "Duplicate in file"):
            continue
        party = overrides.get(d["gstin"])
        if not party:
            c = by_gstin.get(d["gstin"], [])
            if len(c) == 1:
                party = c[0]
            elif len(c) > 1:
                d["errors"].append("More than one ledger has this GSTIN: " + ", ".join(c))
                d["status"] = "ERROR"
                continue
        if not party and d["name"].strip().lower() in lower_names:
            party = lower_names[d["name"].strip().lower()]
            d["notes"].append("Matched by name (ledger has no GSTIN)")
        if not party:
            party = d["name"].strip()[:90] or d["gstin"]
            d["party_new"] = True
            d["notes"].append(f"New ledger will be created: {party}")
        d["party"] = party
        if (party.lower(), d["number"].lower()) in refs:
            d["status"] = "Already in Tally"
            continue
    return docs


def export_excel(docs, path):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Preview"
    ws.append(["Type", "Supplier", "GSTIN", "Number", "Date", "Taxable", "IGST", "CGST", "SGST", "Value",
               "Tally party ledger", "Status", "Remarks"])
    for c in ws[1]:
        c.font = Font(bold=True)
    for d in docs:
        ws.append([KIND_LABEL[d["kind"]], d["name"], d["gstin"], d["number"], d["date"], d["taxable"], d["igst"],
                   d["cgst"], d["sgst"], d["value"], d.get("party", ""), d["status"], "; ".join(d["errors"] + d["notes"])])
    for row in ws.iter_rows(min_row=2):
        row[4].number_format = "DD-MM-YYYY"
    for col, w in zip("ABCDEFGHIJKLM", [24, 28, 17, 16, 11, 12, 10, 10, 10, 12, 28, 18, 60]):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"
    wb.save(path)


def write_vouchers(docs, cfg, folder):
    """Write one XML file per 'Ready' document. Returns the number written."""
    os.makedirs(folder, exist_ok=True)
    n = 0
    for d in docs:
        if d["status"] != "Ready":
            continue
        xml, _ = voucher_xml(d, cfg)
        safe = "".join(c if c.isalnum() else "_" for c in d["number"])
        with open(os.path.join(folder, f"{d['vch_date']:%Y%m%d}_{safe}.xml"), "w", encoding="utf-8") as f:
            f.write(xml)
        n += 1
    return n
