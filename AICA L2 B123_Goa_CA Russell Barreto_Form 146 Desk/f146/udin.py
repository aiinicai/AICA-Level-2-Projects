"""udin.py - v2: the UDIN step.

1. copy_text(): the particulars to paste on the ICAI UDIN portal (office format, from model.udin_particulars).
2. read_page(): read the UDIN page PDF saved from the UDIN portal.
3. check(): compare that page with the Form 146 (UDIN format, MRN, FRN, remitter PAN, tax year,
   document type, TDS in Rs, remittance after TDS, date of signing). Format and figures only.
4. store(): copy the page into the form's folder as "UDIN - <udin>.pdf".
"""
import datetime as _dt
import os
import re
import shutil

from . import model, sorter

UDIN_RX = re.compile(r"\b(\d{8}[A-Z]{6}\d{4})\b")


def copy_text(record, data, client_name=""):
    """All UDIN fields, one per line (the panel in the form copies each one on its own)."""
    return "\n".join(f"{k}: {v}" for k, _, v in model.udin_fields(record, data, client_name))


def _after(label, text):
    m = re.search(re.escape(label) + r"\s*:?\s*(.+)", text)
    return m.group(1).strip() if m else ""


def read_page_text(text):
    """Fields of a UDIN page (text from the PDF)."""
    t = text.replace("\r", "")
    out = {"udin": "", "mrn": "", "frn": "", "pan": "", "doc_type": "", "cert_type": "", "signed_on": "",
           "tax_year": "", "description": "", "tds": "", "net_foreign": "", "net_inr": ""}
    m = re.search(r"UDIN\s*:\s*([0-9A-Z]{18})", t.upper())
    out["udin"] = m.group(1) if m else ""
    mrn = _after("MRN/Name", t)
    out["mrn"] = mrn.split("/")[0].strip() if mrn else ""
    frn = _after("Firm Registration No.", t)
    out["frn"] = frn.split("-")[0].strip() if frn else ""
    out["pan"] = (_after("PAN of the Assessee/ Auditee", t) or _after("PAN of the Assessee/Auditee", t)).split(" ")[0]
    out["doc_type"] = _after("Document Type", t)
    out["cert_type"] = _after("Type of certificate", t)
    out["signed_on"] = _after("Date of Signing of Document", t)
    out["tax_year"] = _after("Tax Year", t)
    out["description"] = _after("Document Description", t)
    flat = re.sub(r"\s+", " ", t)
    m = re.search(r"Tax deducted at source\s*(?:in INR|\(INR\))\s*:?\s*([\d,.]+)", flat, re.I)
    out["tds"] = m.group(1).replace(",", "") if m else ""
    # v5: the net amount in INR ("2. Amount remitted after TDS (INR)"); older pages had it in foreign currency
    m = re.search(r"(?:Amount remitted after TDS\s*\(INR\)|after Tax deduction at source\s*:?-?\s*In INR)\s*:?\s*([\d,.]+)",
                  flat, re.I)
    out["net_inr"] = m.group(1).replace(",", "") if m else ""
    m = re.search(r"after Tax deduction at source\s*:?-?\s*In foreign currency\s+([\d,.]+)", flat, re.I)
    out["net_foreign"] = m.group(1).replace(",", "") if m else ""
    return out


def read_page(path):
    return read_page_text(sorter.pdf_text(path))


def _num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _date(v):
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%b-%Y"):
        try:
            return _dt.datetime.strptime(str(v).strip()[:11].strip(), fmt).date()
        except ValueError:
            pass
    return None


def check(page, record, data):
    """List of {level, field, msg}. Empty list = the page matches the form."""
    out = []

    def bad(field, msg, level="error"):
        out.append({"level": level, "field": field, "msg": msg})
    A, R, T = record["accountant"], record["remitter"], record["tds"]
    if not page.get("udin"):
        bad("UDIN", "No UDIN found on this page. Is it the UDIN page from the ICAI portal?")
    elif not model._FORMATS["udin"][0].match(page["udin"]):
        bad("UDIN", f"'{page['udin']}' does not look like a UDIN.")
    entered = (data.get("udin") or "").strip().upper()
    if entered and page.get("udin") and entered != page["udin"]:
        bad("UDIN", f"The form has UDIN {entered}, the page has {page['udin']}.")
    if A.get("mrn") and page.get("mrn") and page["mrn"].lstrip("0") != str(A["mrn"]).lstrip("0"):
        bad("MRN", f"Page MRN {page['mrn']} is not the CA's {A['mrn']}.")
    if page.get("udin") and A.get("mrn") and page["udin"][2:8].lstrip("0") != str(A["mrn"]).lstrip("0"):
        bad("UDIN", "Digits 3 to 8 of the UDIN are not the CA's membership number.", "warn")
    if A.get("frn") and page.get("frn") and page["frn"].upper() != str(A["frn"]).upper():
        bad("FRN", f"Page FRN {page['frn']} is not {A['frn']}.")
    if R.get("pan") and page.get("pan") and page["pan"].upper() != R["pan"].upper():
        bad("PAN", f"Page PAN {page['pan']} is not the remitter's {R['pan']}.")
    if page.get("cert_type") and "146" not in page["cert_type"]:
        bad("Document", f"Certificate type on the page is '{page['cert_type']}', not Form 146.")
    tds_inr, net_inr = model.udin_amounts(record)
    if page.get("net_inr") or not page.get("net_foreign"):        # v5: INR; a v1-v4 page in foreign currency still reads
        net = ("Amount remitted after TDS (INR)", net_inr, page.get("net_inr"))
    else:
        net = ("Remittance after TDS (foreign currency)", T.get("net_foreign"), page.get("net_foreign"))
    for label, mine, theirs in (("TDS (INR)", tds_inr, page.get("tds")), net):
        a, b = _num(mine), _num(theirs)
        if a is not None and b is not None and abs(a - b) > 0.01:
            bad(label, f"Form has {mine}, the UDIN page has {theirs}.")
        elif a is not None and b is None:
            bad(label, "Not found on the UDIN page.", "warn")
    ty = page.get("tax_year", "")
    want = record.get("tax_year") or "2026-27"
    if ty and want[:4] not in ty:
        bad("Tax year", f"Page tax year {ty}, form tax year {want}.")
    signed, cert = _date(page.get("signed_on")), _date(record["accountant"].get("date"))
    if signed and cert and signed != cert:
        bad("Date", f"Date of signing on the page is {signed:%d %b %Y}, certificate date is {cert:%d %b %Y}.", "warn")
    return out


def store(src, root, folder, udin):
    """Copy the UDIN page into the form's folder. Returns the new path."""
    dest_dir = os.path.join(root, folder)
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, f"UDIN - {udin or os.path.splitext(os.path.basename(src))[0]}.pdf")
    if os.path.abspath(src) != os.path.abspath(dest):
        shutil.copy2(src, dest)
    return dest
