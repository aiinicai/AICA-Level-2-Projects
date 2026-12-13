"""GSTR-9 PRO - Core Edition (offline). Run in IDLE with F5.
Install once (Command Prompt):  py -m pip install openpyxl xlrd
EXE:  py -m pip install pyinstaller && py -m PyInstaller --onefile --noconsole gstr9_pro.py
DRAFT working papers only: the reviewing CA must verify every figure."""
import csv, hashlib, json, re, shutil, sqlite3, threading, getpass
from io import BytesIO
from collections import Counter
from datetime import datetime, date
from decimal import Decimal as D, InvalidOperation
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

HOME = Path.home() / "GSTR9_PRO"
HEADS = ("taxable", "igst", "cgst", "sgst", "cess")
KINDS = ("SALES", "PURCHASE", "GSTR1", "GSTR2B", "GSTR3B")
ITC_CATEGORIES = ("Inputs", "Input services", "Capital goods", "Unclassified")
PURCHASE_DETAIL_COLS = ("GSTIN", "Books document", "GSTR-2B document", "Books date", "GSTR-2B date", "Books taxable", "2B taxable", "Taxable diff",
                        "Books IGST", "2B IGST", "IGST diff", "Books CGST", "2B CGST", "CGST diff",
                        "Books SGST", "2B SGST", "SGST diff", "Books cess", "2B cess", "Cess diff",
                        "Status", "Books source", "GSTR-2B source")
ALIASES = {
 "number": "invoiceno invoicenumber billno voucherno vchno documentnumber notenumber supplierinvoiceno",
 "date": "invoicedate date billdate voucherdate notedate documentdate",
 "gstin": "gstin gstinuin partygstin suppliergstin customergstin gstinofsupplier gstinofrecipient",
 "party": "partyname particulars customername suppliername tradelegalname",
 "taxable": "taxablevalue taxableamount assessablevalue taxable professionalfeesreceived",
 "igst": "igst integratedtax igstamount", "cgst": "cgst centraltax cgstamount cgstliability9",
 "sgst": "sgst sgstutgst stateuttax sgstamount statetax sgstliability9", "cess": "cess cessamount",
 "rate": "rate taxrate gstrate", "hsn": "hsn hsnsac hsncode sac", "uqc": "uqc unit",
 "qty": "quantity qty", "stype": "supplytype nature", "dtype": "doctype documenttype notetype vouchertype",
 "month": "month period"}
# supply code -> (GSTR-9 row, row for credit note, row for debit note)
T45 = {"B2C": "4A", "B2B": "4B", "EXPWP": "4C", "SEZWP": "4D", "DE": "4E", "ADV": "4F", "RCMIN": "4G",
       "ECO95_OPERATOR": "4G1", "EXPWOP": "5A", "SEZWOP": "5B", "RCMOUT": "5C", "ECO95_SUPPLIER": "5C1",
       "EXEMPT": "5D", "NIL": "5E", "NONGST": "5F"}
T67 = {"ITC_OTHER": "6B", "ITC_RCM": "6C/6D", "ITC_IMPG": "6E", "ITC_IMPS": "6F", "ITC_ISD": "6G",
       "ITC_RECLAIM": "6H", "ITC_PRIOR": "6A1", "REV_37": "7A", "REV_37A": "7A1", "REV_39": "7B",
       "REV_42": "7C", "REV_43": "7D", "REV_17_5": "7E", "REV_OTHER": "7H"}
LABEL = {"4A": "B2C supplies (net of notes)", "4B": "B2B supplies", "4C": "Exports with tax", "4D": "SEZ with tax",
 "4E": "Deemed exports", "4F": "Advances, invoice not issued", "4G": "Inward supplies under RCM", "4G1": "Sec 9(5): ECO pays",
 "4I": "Credit notes (4B-4E)", "4J": "Debit notes (4B-4E)", "5A": "Exports without tax", "5B": "SEZ without tax",
 "5C": "Outward RCM supplies", "5C1": "Sec 9(5): supplier through ECO", "5D": "Exempted", "5E": "Nil rated", "5F": "Non-GST",
 "5H": "Credit notes (5A-5F)", "5I": "Debit notes (5A-5F)", "6A": "Total ITC availed in GSTR-3B", "6A1": "Preceding FY ITC availed this FY",
 "6A2": "Net current FY ITC (6A-6A1)", "6B": "Other ITC on inward supplies (GSTR-3B 4(A)(5))", "6C/6D": "RCM ITC (CA to split)",
 "6E": "Import of goods", "6F": "Import of services", "6G": "ISD", "6H": "ITC reclaimed", "7A": "Rule 37", "7A1": "Rule 37A",
 "7B": "Rule 39", "7C": "Rule 42", "7D": "Rule 43", "7E": "Sec 17(5)", "7H": "Other reversals"}

def norm(s): return re.sub(r"[^a-z0-9]", "", str(s or "").lower())

def money(v):
    s = str("" if v is None else v).replace(",", "").replace("₹", "").strip()
    if s in ("", "-"): return D("0")
    if s.startswith("(") and s.endswith(")"): s = "-" + s[1:-1]
    x = D(s)
    if not x.is_finite(): raise InvalidOperation
    return x.quantize(D("0.01"))

def unique_invoice_number_pairs(left, right, tol=D("1")):
    """Pair differently numbered invoices on a unique GSTIN and full-value match.

    Exact invoice-date matches take priority. A unique full-value match is then
    allowed when a source has a different/missing date, with that date difference
    displayed in the reconciliation status for review.
    """
    amount = lambda rows: {h: sum((r[h] for r in rows), D(0)) for h in HEADS}
    dates = lambda rows: {r["date"] for r in rows if r["date"]}
    def unique(edges):
        reverse = {}
        for lk, rks in edges.items():
            for rk in rks: reverse.setdefault(rk, []).append(lk)
        return {lk: rks[0] for lk, rks in edges.items()
                if len(rks) == 1 and len(reverse.get(rks[0], ())) == 1}
    def find_pairs(lmap, rmap, require_same_date):
        edges = {}
        for lk, lr in lmap.items():
            ld = dates(lr)
            if require_same_date and (not ld or any(not r["date"] for r in lr)): continue
            la = amount(lr)
            for rk, rr in rmap.items():
                rd = dates(rr)
                if lk[0] != rk[0] or lk[2] != rk[2]: continue
                if require_same_date and (rd != ld or any(not r["date"] for r in rr)): continue
                ra = amount(rr)
                if all(abs(la[h] - ra[h]) <= tol for h in HEADS): edges.setdefault(lk, []).append(rk)
        return unique(edges)
    # Prefer date-supported pairs, then accept a one-to-one amount match from
    # the remaining records. Ties remain probable/manual-review exceptions.
    paired = find_pairs(left, right, True)
    used_left, used_right = set(paired), set(paired.values())
    remaining = {lk: v for lk, v in left.items() if lk not in used_left}
    remaining_right = {rk: v for rk, v in right.items() if rk not in used_right}
    paired.update(find_pairs(remaining, remaining_right, False))
    return paired

def invoice_alias_status(left, right):
    ld = {r["date"] for r in left if r["date"]}
    rd = {r["date"] for r in right if r["date"]}
    if ld and rd and ld == rd and all(r["date"] for r in left + right):
        return "Matched - different invoice numbers (unique GSTIN, date and values; verify number)"
    if not ld or not rd or any(not r["date"] for r in left + right):
        return "Matched - different invoice numbers (unique GSTIN and values; date missing; verify number)"
    return "Matched - different invoice numbers (unique GSTIN and values; dates differ; verify number)"

def classify_purchase_ledger(ledger):
    """Heuristic nature classification from Tally purchase-account names."""
    n = norm(ledger)
    if not n: return "Unclassified", "Low"
    capital = ("capital", "plantmachinery", "machinery", "furniture", "computer", "equipment",
               "equipments", "vehicle", "motorvehicle", "building", "fixedasset")
    services = ("service", "professionalfee", "consultancy", "calibration", "callibration", "testing",
                "repairs", "repair", "maint", "maintenance", "internet", "telephone", "rent", "auditfee",
                "courier", "freight", "travel", "travelling", "accommodation", "conveyance", "bankcharge",
                "renewalcharge", "annualmaint", "corecuttingcharge", "participationcharge", "consultancycharge",
                "fees", "legalfee", "software", "subscription", "printingcharge", "calibrationcharge")
    inputs = ("rawmaterial", "material", "stationery", "stationary", "consumable", "inventory", "stock",
              "purchase", "goods", "spare", "parts", "chemical", "hardware", "electrical", "printing",
              "refreshment", "food", "packing", "supplies")
    if any(word in n for word in capital): return "Capital goods", "High"
    has_service = any(word in n for word in services)
    has_input = any(word in n for word in inputs)
    if has_service and has_input: return "Unclassified", "Low"
    if has_service:
        confidence = "High" if any(w in n for w in ("professionalfee", "consultancy", "calibration", "testing", "repairs", "maint", "internet", "rent")) else "Medium"
        return "Input services", confidence
    if has_input:
        confidence = "Low" if "refreshment" in n or "food" in n else "Medium"
        return "Inputs", confidence
    return "Unclassified", "Low"

def parse_date(v):
    if isinstance(v, (datetime, date)): return v.strftime("%Y-%m-%d")
    for f in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%b-%Y", "%d-%b-%y", "%d.%m.%Y"):
        try: return datetime.strptime(str(v).strip(), f).strftime("%Y-%m-%d")
        except ValueError: pass
    return ""

def sheets(path):
    ext = path.suffix.lower()
    if ext == ".csv":
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as f: yield "CSV", list(csv.reader(f))
    elif ext in (".tsv", ".txt"):
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
            sample = f.read(8192); f.seek(0)
            try: delim = csv.Sniffer().sniff(sample, delimiters="\t,;|").delimiter
            except csv.Error: delim = "\t" if ext == ".tsv" else ","
            yield "Text", list(csv.reader(f, delimiter=delim))
    elif ext == ".json":
        obj = json.loads(path.read_text(encoding="utf-8-sig"))
        def records(value):
            if isinstance(value, list):
                if value and all(isinstance(x, dict) for x in value): return value
                for x in value:
                    found = records(x)
                    if found: return found
            elif isinstance(value, dict):
                for x in value.values():
                    found = records(x)
                    if found: return found
            return []
        data = records(obj)
        if not data: raise ValueError("JSON must contain a non-empty array of objects/records")
        headers = list(dict.fromkeys(k for item in data for k in item))
        yield "JSON", [headers] + [[item.get(k, "") for k in headers] for item in data]
    elif ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True)
        for ws in wb: yield ws.title, [list(r) for r in ws.iter_rows(values_only=True)]
    elif ext == ".xls":
        with open(path, "rb") as f: signature = f.read(8)
        if signature.startswith(b"PK\x03\x04"):
            # Some Excel exports are OOXML workbooks saved with a .xls suffix.
            import openpyxl
            wb = openpyxl.load_workbook(BytesIO(path.read_bytes()), data_only=True)
            for ws in wb: yield ws.title, [list(r) for r in ws.iter_rows(values_only=True)]
        else:
            import xlrd
            wb = xlrd.open_workbook(path)
            for ws in wb.sheets():
                yield ws.name, [[xlrd.xldate_as_datetime(c.value, wb.datemode) if c.ctype == 3 else c.value for c in ws.row(i)] for i in range(ws.nrows)]
    elif ext == ".pdf":
        try: import pymupdf
        except ImportError: import fitz as pymupdf
        doc = pymupdf.open(path)
        count = 0
        for pi, page in enumerate(doc, 1):
            try: tables = page.find_tables().tables
            except Exception: tables = []
            for ti, table in enumerate(tables, 1):
                rows = table.extract()
                if rows and any(any(str(c or "").strip() for c in r) for r in rows):
                    count += 1; yield f"Page {pi} Table {ti}", rows
        if not count:
            raise ValueError("No machine-readable tables detected in this PDF. Scanned/image PDFs need OCR, and unstructured return summaries must be mapped manually.")
    else: raise ValueError("Supported formats: XLS, XLSX, XLSM, CSV, TSV, TXT, JSON and table-based PDF")

def find_header(rows, manual):
    best = (0, 0, {})
    for i in range(min(15, len(rows))):
        for two in (False, True):   # two=True handles the portal's two-row headings
            if two and i + 1 >= len(rows): continue
            head = list(rows[i])
            if two:
                nxt = rows[i + 1]
                head = [(nxt[j] if j < len(nxt) and nxt[j] else head[j] if j < len(head) else None) for j in range(max(len(head), len(nxt)))]
            cols = {}
            for j, h in enumerate(head):
                n = norm(re.sub(r"\(.*?\)", "", str(h or "")))
                for field, names in ALIASES.items():
                    if field not in cols and (n in names.split() or (manual.get(field) and n == norm(manual[field]))): cols[field] = j
            if len(cols) > best[0]: best = (len(cols), i + (2 if two else 1), cols)
    return best[1], best[2]

def pdf_return_gstin(path):
    try: import pymupdf
    except ImportError: import fitz as pymupdf
    doc = pymupdf.open(path)
    # Redacted demo PDFs may have replacement text appended to the content
    # stream; use page order so the GSTIN remains next to its printed label.
    text = "\n".join(page.get_text(sort=True) for page in doc[:2])
    m = re.search(r"GSTIN(?:\s+of\s+the\s+supplier)?[\s:]+(\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9])", text, re.I)
    if not m: raise ValueError("Could not verify the taxpayer GSTIN printed in this return PDF; import stopped for safety")
    return m.group(1).upper()

def parse_gstr1_pdf(path):
    """Read the GST portal's filed GSTR-1 summary PDF (aggregate, not invoices)."""
    data, log = [], []
    taxpayer_gstin = pdf_return_gstin(path)
    section = ""
    note_type = ""
    amendment_type = ""
    section_patterns = (("4A", "B2B"), ("4B", "RCMOUT"), ("6C", "DE"),
                        ("6A", "EXPORT"), ("6B", "SEZ"), ("11A", "ADV"),
                        ("11B", "ADV_ADJ"), ("7", "B2C"), ("5", "B2C"), ("8", "EXEMPT"))
    def amount(row, index):
        if index >= len(row) or row[index] is None: return D("0")
        # PDF table extraction can leave line-break artifacts such as "N\\n0.00".
        value = re.sub(r"[^0-9,().-]", "", str(row[index]).replace("\n", ""))
        try: return money(value)
        except (InvalidOperation, ValueError): return D("0")
    def make(row, sheet, line, stype, label, sign=D("1")):
        vals = [amount(row, i) * sign for i in range(3, 8)]
        rec = dict(sheet=sheet, row=line, number=f"PDF SUMMARY: {label}", date="", gstin="", party="",
                   hsn="", uqc="", qty="", rate="", stype=stype, dtype="INV", inferred=0,
                   month="", summary=1, return_gstin=taxpayer_gstin)
        rec.update(dict(zip(HEADS, map(str, vals))))
        data.append(rec)
    for sheet, rows in sheets(path):
        for n, row in enumerate(rows, 1):
            if not row: continue
            desc = re.sub(r"\s+", " ", str(row[0] or "")).strip()
            desc = re.sub(r"^[A-Z]\s+(?=\d)", "", desc, flags=re.I)
            if not desc: continue
            low = norm(desc)
            if low == "description" or low.startswith("financialyear") or low.startswith("taxperiod"): continue
            if "9bcreditdebitnotesregistered" in low: section, note_type = "9B", ""
            elif "9bcreditdebitnotesunregistered" in low: section, note_type = "9B_UNREG", ""
            elif "9c" in low and ("amendedcredit" in low or "creditdebitnotes" in low): section, note_type = "9C", ""
            elif "9a" in low and "amendment" in low:
                section = "9A"
                amendment_type = ("B2B" if "b2bregular" in low else "RCMOUT" if "b2breversecharge" in low else
                                  "B2C" if "b2cl" in low or "b2cothers" in low else "EXPWP" if "expwp" in low else
                                  "EXPWOP" if "expwop" in low else "SEZWP" if "sezwp" in low else
                                  "SEZWOP" if "sezwop" in low else "DE" if "de" in low else "")
            elif low.startswith("11a") and "advance" in low: section = "ADV"
            elif low.startswith("11b") and "advance" in low: section = "ADV_ADJ"
            else:
                found = False
                for code, mapped in section_patterns:
                    if re.match(rf"\s*(?:[A-Z]\s+)?{code}\s*[-–:]", desc, re.I):
                        section = mapped; found = True; break
                if not found and re.match(r"\s*(?:9|10|12|13|14|15)\s*[-–]", desc):
                    section = "IGNORE"

            # The summary table has no invoice number. Import only labeled totals,
            # never its overall roll-ups or HSN/document-count totals.
            if len(row) < 4: continue
            label = norm(desc)
            stype = None; sign = D("1")
            if section in ("B2B", "RCMOUT", "B2C", "DE") and label == "total":
                stype = section
            elif section == "EXPORT" and label.startswith("expwp"):
                stype = "EXPWP"
            elif section == "EXPORT" and label.startswith("expwop"):
                stype = "EXPWOP"
            elif section == "SEZ" and label.startswith("sezwp"):
                stype = "SEZWP"
            elif section == "SEZ" and label.startswith("sezwop"):
                stype = "SEZWOP"
            elif section == "EXEMPT" and label.startswith("nil"):
                stype = "NIL"
            elif section == "EXEMPT" and label.startswith("exempted"):
                stype = "EXEMPT"
            elif section == "EXEMPT" and label.startswith("nongst"):
                stype = "NONGST"
            elif section == "ADV" and label == "total":
                stype = "ADV"
            elif section == "ADV_ADJ" and label == "total":
                stype, sign = "ADV", D("-1")
            # 9A/9C amendment schedules and 12/13/14/15 summaries are excluded
            # from this invoice-period reconciliation; they are reported separately.
            elif section == "9B" and ("creditdebitnotesissuedtoregisteredperson" in low):
                note_type = ("SEZWP" if "sezwp" in low else "DE" if "table6c" in low else
                             "RCMOUT" if "reversecharge" in low else "B2B")
            elif section == "9B" and label.startswith("nettotal"):
                stype = note_type
            elif section == "9B_UNREG" and label.startswith("b2cl"):
                stype = "B2C"
            elif section == "9B_UNREG" and label.startswith("expwp"):
                stype = "EXPWP"
            elif section == "9B_UNREG" and label.startswith("expwop"):
                stype = "EXPWOP"
            if stype and (any(amount(row, i) for i in range(3, min(8, len(row))))):
                make(row, sheet, n, stype, desc, sign)
    if not data:
        raise ValueError("This GSTR-1 PDF was detected, but no supported section totals were extracted. Check that it is a text-based filed GSTR-1 summary PDF.")
    log.append("Filed GSTR-1 PDF imported as aggregate section totals; invoice-level matching is unavailable for these summary rows.")
    return data, log

def parse_gstr3b_pdf(path):
    """Read the portal's GSTR-3B summary PDF without treating summary lines as invoices."""
    data, log = [], []
    taxpayer_gstin = pdf_return_gstin(path)
    itc_section = ""
    def amount(row, index):
        if index >= len(row) or row[index] is None: return D("0")
        value = re.sub(r"[^0-9,().-]", "", str(row[index]).replace("\n", ""))
        try: return money(value)
        except (InvalidOperation, ValueError): return D("0")
    def add(sheet, line, label, stype, taxable=D("0"), taxes=None):
        taxes = taxes or [D("0")] * 4
        rec = dict(sheet=sheet, row=line, number=f"PDF SUMMARY: {label}", date="", gstin="", party="",
                   hsn="", uqc="", qty="", rate="", stype=stype, dtype="INV", inferred=0,
                   month="", summary=1, return_gstin=taxpayer_gstin, taxable=str(taxable), igst=str(taxes[0]), cgst=str(taxes[1]),
                   sgst=str(taxes[2]), cess=str(taxes[3]))
        data.append(rec)
    for sheet, rows in sheets(path):
        # GSTR-3B Table 6.1 carries tax payable, ITC utilisation and cash paid.
        # Preserve it separately from supply/ITC summary rows for GSTR-9 Table 9.
        payment_header = None
        payment_section = "A"
        for n, row in enumerate(rows, 1):
            if not row: continue
            label = re.sub(r"\s+", " ", str(row[0] or "")).strip()
            label = re.sub(r"^[A-Z]\s+(?=\(?[ivx0-9])", "", label, flags=re.I)
            low = norm(label)
            combined_header = [norm(" ".join(str(rows[k][j] or "") for k in (n - 1, n) if 0 <= k < len(rows) and j < len(rows[k]))) for j in range(max((len(rows[k]) for k in (n - 1, n) if 0 <= k < len(rows)), default=0))]
            if any("taxpaidthroughitc" in h for h in combined_header) and any("nettaxpayable" in h for h in combined_header):
                payment_header = combined_header
                continue
            if payment_header:
                if "reversechargeandsuppliesmade" in low: payment_section = "B"; continue
                if re.fullmatch(r"(?:integratedtax|centraltax|stateuttax|cess)", low):
                    head = {"integratedtax": "IGST", "centraltax": "CGST", "stateuttax": "SGST", "cess": "CESS"}[low]
                    def col_index(*needles):
                        return next((i for i, h in enumerate(payment_header) if all(n in h for n in needles)), None)
                    pay_col = col_index("nettaxpayable")
                    cash_col = col_index("taxpaid", "cash")
                    itc_start = next((i for i, h in enumerate(payment_header) if "taxpaidthroughitc" in h), None)
                    itc_cols = [itc_start + offset if itc_start is not None else None for offset in range(4)]
                    cells = rows[n - 1]
                    def cell_amount(index): return amount(cells, index) if index is not None else D(0)
                    payment = {"head": head, "payable": str(cell_amount(pay_col)), "cash": str(cell_amount(cash_col)),
                               "itc_igst": str(cell_amount(itc_cols[0])), "itc_cgst": str(cell_amount(itc_cols[1])),
                               "itc_sgst": str(cell_amount(itc_cols[2])), "itc_cess": str(cell_amount(itc_cols[3])),
                               "section": payment_section}
                    add(sheet, n, f"Table 6.1 {payment_section} {head}", "PAYMENT_DETAIL")
                    data[-1]["gstr9_payment"] = payment
                    continue
            if not label: continue
            if low.startswith("anatureofsupp") or low.startswith("natureofsupp"):
                continue
            if low.startswith("aitcavailable") or low.startswith("aitcavailablewhether"):
                itc_section = "A"; continue
            if low.startswith("bitcreversed"):
                itc_section = "B"; continue
            if low.startswith("ditc") or low.startswith("dotherdetails"):
                itc_section = "D"; continue
            if low.startswith("cnetitc"):
                itc_section = "C"; continue
            if len(row) >= 6 and low.startswith("aoutwardtaxablesupplies"):
                add(sheet, n, label, "OUT", amount(row, 1), [amount(row, i) for i in range(2, 6)])
            elif len(row) >= 6 and low.startswith("boutwardtaxablesupplieszerorated"):
                add(sheet, n, label, "ZERO", amount(row, 1), [amount(row, i) for i in range(2, 6)])
            elif len(row) >= 6 and (low.startswith("cotheroutwardsupplies") or low.startswith("enongstoutwardsupplies")):
                add(sheet, n, label, "EXEMPT", amount(row, 1), [amount(row, i) for i in range(2, 6)])
            elif len(row) >= 6 and low.startswith("dinwardsuppliesliabletoreversecharge"):
                add(sheet, n, label, "RCMIN", amount(row, 1), [amount(row, i) for i in range(2, 6)])
            elif len(row) >= 6 and low.startswith("itaxablesuppliesonwhichelectroniccommerceoperatorpaystax"):
                add(sheet, n, label, "ECO95_OPERATOR", amount(row, 1), [amount(row, i) for i in range(2, 6)])
            elif len(row) >= 6 and low.startswith("iitaxablesuppliesmadebyregisteredpersonthrough"):
                add(sheet, n, label, "ECO95_SUPPLIER", amount(row, 1), [amount(row, i) for i in range(2, 6)])
            elif itc_section == "A" and low.startswith("1importofgoods"):
                add(sheet, n, label, "ITC_IMPG", taxes=[amount(row, i) for i in range(1, 5)])
            elif itc_section == "A" and low.startswith("2importofservices"):
                add(sheet, n, label, "ITC_IMPS", taxes=[amount(row, i) for i in range(1, 5)])
            elif itc_section == "A" and low.startswith("3inwardsuppliesliabletoreversecharge"):
                add(sheet, n, label, "ITC_RCM", taxes=[amount(row, i) for i in range(1, 5)])
            elif itc_section == "A" and low.startswith("4inwardsuppliesfromisd"):
                add(sheet, n, label, "ITC_ISD", taxes=[amount(row, i) for i in range(1, 5)])
            elif itc_section == "A" and low.startswith("5allotheritc"):
                add(sheet, n, label, "ITC_OTHER", taxes=[amount(row, i) for i in range(1, 5)])
            elif itc_section == "B" and (low.startswith("1asperrules") or low.startswith("2others")):
                add(sheet, n, label, "REV_OTHER", taxes=[amount(row, i) for i in range(1, 5)])
            elif itc_section == "D" and low.startswith("1itcreclaimed"):
                add(sheet, n, label, "ITC_RECLAIM", taxes=[amount(row, i) for i in range(1, 5)])
    if not data:
        raise ValueError("This GSTR-3B PDF was detected, but no supported summary lines were extracted.")
    log.append("Filed GSTR-3B PDF imported as quarterly/period summary rows; month-by-month detail is not present in this PDF.")
    return data, log

def parse_tally_purchase(path):
    """Import Tally Journal Register rows with supplier GSTIN and GST ITC ledgers."""
    out, log = [], []
    for sheet, rows in sheets(path):
        header_i = next((i for i, row in enumerate(rows[:15])
                         if any(norm(c) == "grosstotal" for c in row if c is not None)
                         and any(norm(c) in ("gstinuin", "gstin") for c in row if c is not None)), None)
        if header_i is None: continue
        headers = [str(c or "").strip() for c in rows[header_i]]
        idx = {norm(h): i for i, h in enumerate(headers) if h}
        tax_idx = {h: [] for h in HEADS[1:]}
        for i, h in enumerate(headers):
            n = norm(h)
            if any(x in n for x in ("liability", "payable", "output", "adjustment")): continue
            for gst_head, tokens in (("igst", ("igst", "integratedtax")),
                                     ("cgst", ("cgst", "centraltax")),
                                     ("sgst", ("sgst", "stateuttax", "statetax")),
                                     ("cess", ("cess",))):
                # Only classify tax-ledger headings themselves (CGST, CGST 9%,
                # IGST Amount, etc.) or explicitly named input-tax ledgers.
                # Expense headings such as "Professional Fees @18% CGST/SGST"
                # contain tax names but are taxable bases, not tax amounts.
                starts_with_tax = any(n == tok or n.startswith(tok) for tok in tokens)
                named_input_tax = any(flag in n for flag in ("itc", "inputtax", "inputcgst", "inputsgst", "inputigst")) \
                                  and any(tok in n for tok in tokens)
                if starts_with_tax or named_input_tax:
                    tax_idx[gst_head].append(i)
        base_idx = [i for i, h in enumerate(headers)
                    if re.search(r"\d+(?:\.\d+)?%", h) and not any(x in norm(h) for x in ("itc", "liability", "payable"))]
        classification_idx = {}
        for i, h in enumerate(headers):
            n = norm(h)
            if i <= idx.get("grosstotal", 0) or i in {j for group in tax_idx.values() for j in group}: continue
            if any(x in n for x in ("liability", "payable", "output", "adjustment", "gstin", "voucher", "date")): continue
            category, confidence = classify_purchase_ledger(h)
            if category != "Unclassified" or i in base_idx:
                classification_idx[i] = (category, confidence)
        for ri, row in enumerate(rows[header_i + 1:], header_i + 2):
            get = lambda i: row[i] if i < len(row) else None
            gstin = str(get(idx.get("gstinuin", idx.get("gstin", len(row)))) or "").strip().upper()
            number = str(get(idx.get("supplierinvoiceno", idx.get("supplierbillno", len(row))) or idx.get("voucherrefno", len(row))) or "").strip()
            if not number: number = str(get(idx.get("voucherrefno", len(row))) or "").strip()
            if not number: number = str(get(idx.get("voucherno", len(row))) or "").strip()
            if not gstin or not number: continue
            try:
                taxes = {h: sum((money(get(i)) for i in tax_idx[h]), D("0")) for h in HEADS[1:]}
                gross = money(get(idx["grosstotal"])) if "grosstotal" in idx else D("0")
                if "value" in idx and gross:
                    # DayBook exports split the invoice's net value and tax
                    # ledgers across several columns; Gross Total less tax
                    # recovers the taxable value including freight/add-ons.
                    base = gross - sum(taxes.values())
                else:
                    base = sum((money(get(i)) for i in base_idx), D("0"))
                    if not base and gross: base = gross - sum(taxes.values())
                if not base and not any(taxes.values()): continue
            except (InvalidOperation, ValueError):
                log.append(f"{sheet} row {ri} skipped (invalid amount)"); continue
            dt = parse_date(get(idx.get("supplierinvoicedate", len(row)))) or parse_date(get(idx.get("date", len(row))))
            party = str(get(idx.get("particulars", len(row))) or "")
            active_ledgers = []
            for i, (category, confidence) in classification_idx.items():
                if i >= len(row) or norm(headers[i]) == norm(party): continue
                try: ledger_value = money(get(i))
                except (InvalidOperation, ValueError): continue
                if ledger_value: active_ledgers.append((str(headers[i]).strip(), category, confidence, ledger_value))
            ledger_weights = {}
            for _, category, _, ledger_value in active_ledgers:
                ledger_weights[category] = ledger_weights.get(category, D(0)) + abs(ledger_value)
            if not ledger_weights: ledger_weights = {"Unclassified": D(1)}
            weight_total = sum(ledger_weights.values(), D(0))
            itc_split = {category: {} for category in ledger_weights}
            for tax_head in HEADS[1:]:
                allocated = D(0)
                categories = list(ledger_weights)
                for category in categories[:-1]:
                    portion = (taxes[tax_head] * ledger_weights[category] / weight_total).quantize(D("0.01"))
                    itc_split[category][tax_head] = str(portion); allocated += portion
                last = categories[-1]
                itc_split[last][tax_head] = str(taxes[tax_head] - allocated)
            active_categories = set(ledger_weights) - {"Unclassified"}
            if len(ledger_weights) == 1:
                itc_category = next(iter(ledger_weights))
                confidences = [x[2] for x in active_ledgers]
                itc_confidence = "Low" if "Low" in confidences else "Medium" if "Medium" in confidences else "High"
            elif active_categories:
                itc_category = "Mixed ledger categories"
                itc_confidence = "Medium"
            else:
                itc_category, itc_confidence = "Unclassified", "Low"
            rec = dict(sheet=sheet, row=ri, number=number, date=parse_date(dt), gstin=gstin,
                       party=party, hsn="", uqc="", qty="", rate="", stype="", dtype="INV", inferred=0, month="",
                       itc_category=itc_category, itc_confidence=itc_confidence,
                       itc_ledger="; ".join(x[0] for x in active_ledgers), itc_split=itc_split)
            rec.update(taxable=str(base), **{h: str(taxes[h]) for h in HEADS[1:]})
            out.append(rec)
    if out: log.append("Tally purchase register imported using net values and explicit tax ledger columns; verify journal voucher scope in CA Review.")
    return out, log

def parse_tally_sales(path):
    """Import Tally Sales Register revenue and tax ledgers, including interstate columns."""
    out, log = [], []
    for sheet, rows in sheets(path):
        header_i = next((i for i, row in enumerate(rows[:15])
                         if any(norm(c) == "grosstotal" for c in row if c is not None)
                         and any(norm(c) in ("gstinuin", "gstin") for c in row if c is not None)), None)
        if header_i is None: continue
        headers = [str(c or "").strip() for c in rows[header_i]]
        idx = {norm(h): i for i, h in enumerate(headers) if h}
        tax_idx = {h: [] for h in HEADS[1:]}
        for i, h in enumerate(headers):
            n = norm(h)
            if "liability" not in n and "outputtax" not in n: continue
            for gst_head, tokens in (("igst", ("igst", "integratedtax")),
                                     ("cgst", ("cgst", "centraltax")),
                                     ("sgst", ("sgst", "stateuttax", "statetax")),
                                     ("cess", ("cess",))):
                if any(tok in n for tok in tokens): tax_idx[gst_head].append(i)
        base_idx = [i for i, h in enumerate(headers)
                    if i != idx["grosstotal"] and not any(x in norm(h) for x in ("liability", "outputtax", "payable"))
                    and ("received" in norm(h) or re.search(r"\d+(?:\.\d+)?%", h))]
        for ri, row in enumerate(rows[header_i + 1:], header_i + 2):
            get = lambda i: row[i] if i < len(row) else None
            number = str(get(idx.get("voucherno", len(row))) or "").strip()
            if not number: continue
            try:
                taxable = sum((money(get(i)) for i in base_idx), D("0"))
                taxes = {h: sum((money(get(i)) for i in tax_idx[h]), D("0")) for h in HEADS[1:]}
                if not taxable:
                    gross = money(get(idx["grosstotal"]))
                    taxable = gross - sum(taxes.values()) if gross and any(taxes.values()) else D("0")
                if not taxable and not any(taxes.values()):
                    log.append(f"{sheet} row {ri} skipped (cancelled or no sales ledger amount)"); continue
            except (InvalidOperation, ValueError):
                log.append(f"{sheet} row {ri} skipped (invalid amount)"); continue
            dt = get(idx.get("date", len(row)))
            gstin = str(get(idx.get("gstinuin", idx.get("gstin", len(row)))) or "").strip().upper()
            vtype = norm(get(idx.get("vouchertype", len(row))))
            dtype = "CN" if "creditnote" in vtype or vtype in ("cn", "c") else "DN" if "debitnote" in vtype or vtype in ("dn", "d") else "INV"
            if dtype == "CN": taxable = -abs(taxable); taxes = {h: -abs(v) for h, v in taxes.items()}
            elif dtype == "DN": taxable = abs(taxable); taxes = {h: abs(v) for h, v in taxes.items()}
            stype = ("B2B" if gstin else "B2C") if any(taxes.values()) else "UNCLASSIFIED"
            rec = dict(sheet=sheet, row=ri, number=number, date=parse_date(dt), gstin=gstin,
                       party=str(get(idx.get("particulars", len(row))) or ""), hsn="", uqc="", qty="", rate="",
                       stype=stype, dtype=dtype, inferred=1 if stype in ("B2B", "B2C") else 0, month="")
            rec.update(taxable=str(taxable), **{h: str(taxes[h]) for h in HEADS[1:]})
            out.append(rec)
    if out: log.append("Tally Sales Register imported from local/interstate sales and tax ledger columns.")
    return out, log

def parse_file(path, kind, manual):
    if kind == "GSTR1" and path.suffix.lower() == ".pdf":
        return parse_gstr1_pdf(path)
    if kind == "GSTR3B" and path.suffix.lower() == ".pdf":
        return parse_gstr3b_pdf(path)
    if kind == "PURCHASE" and path.suffix.lower() in (".xls", ".xlsx", ".xlsm"):
        tally, tally_log = parse_tally_purchase(path)
        if tally: return tally, tally_log
    if kind == "SALES" and path.suffix.lower() in (".xls", ".xlsx", ".xlsm"):
        tally, tally_log = parse_tally_sales(path)
        if tally: return tally, tally_log
    out, log = [], []
    all_sheets = list(sheets(path))
    gstr2b_itc_summary = None
    if kind == "GSTR2B" and any(n.upper() == "B2B" for n, _ in all_sheets):
        # Quarterly GSTR-2B workbooks include an authoritative ITC Available
        # summary spanning B2B, ISD, RCM and import sections. Retain its net
        # section totals separately from invoice-level matching rows.
        for sheet_name, summary_rows in all_sheets:
            if norm(sheet_name) != "itcavailable": continue
            part = ""; available = [D(0)] * 4; notes = [D(0)] * 4
            for row in summary_rows:
                first = norm(row[0]) if row else ""
                if first == "parta": part = "A"; continue
                if first == "partb": part = "B"; continue
                if first not in ("i", "ii", "iii", "iv") or len(row) < 7: continue
                try: amounts = [money(row[i]) for i in range(3, 7)]
                except (InvalidOperation, ValueError): continue
                target = available if part == "A" else notes if part == "B" else None
                if target is not None:
                    for i, value in enumerate(amounts): target[i] += value
            if any(available) or any(notes):
                gstr2b_itc_summary = [available[i] - notes[i] for i in range(4)]
            break
        # GSTR-2B workbooks contain many explanatory/ITC summary tabs. Import
        # invoice tabs and amended invoices; don't report every ignored portal
        # summary tab as an exception.
        all_sheets = [s for s in all_sheets if s[0].upper() in ("B2B", "B2B-CDNR", "B2BA")]
    for sheet, rows in all_sheets:
        if kind == "GSTR2B" and sheet.upper() == "B2BA":
            # B2BA has two header rows: original details then revised details.
            # Reconcile on the revised supplier invoice while retaining the
            # original invoice number so it can replace the old B2B record.
            for n, r in enumerate(rows[7:], 8):
                get = lambda i: r[i] if i < len(r) and r[i] is not None else ""
                number, original = str(get(4)).strip(), str(get(0)).strip()
                gstin = str(get(2)).strip().upper()
                if not number or not gstin: continue
                try:
                    amt = {"taxable": money(get(10)), "igst": money(get(11)),
                           "cgst": money(get(12)), "sgst": money(get(13)), "cess": money(get(14))}
                except (InvalidOperation, ValueError):
                    log.append(f"{sheet} row {n} rejected: invalid amount"); continue
                if norm(" ".join(str(c or "") for c in r[:5])).startswith("total"): continue
                rec = dict(sheet=sheet, row=n, number=number, original_number=original,
                           amended=1, date=parse_date(get(6)), gstin=gstin, party=str(get(3)),
                           hsn="", uqc="", qty="", rate="", stype="", dtype="INV",
                           inferred=0, month="")
                rec.update({h: str(v) for h, v in amt.items()})
                out.append(rec)
            continue
        start, cols = find_header(rows, manual)
        need = {"taxable", "stype"} if kind == "GSTR3B" else {"taxable", "number"}
        if not need <= set(cols):
            log.append(f"Sheet '{sheet}' rejected: columns not identified {sorted(need - set(cols))}"); continue
        for n, r in enumerate(rows[start:], start + 1):
            g = lambda k: r[cols[k]] if k in cols and cols[k] < len(r) and r[cols[k]] is not None else ""
            if not any(str(c or "").strip() for c in r): continue
            first = norm(" ".join(str(c or "") for c in r[:3]))
            if first.startswith(("total", "grandtotal")) or (kind != "GSTR3B" and not str(g("number")).strip()):
                log.append(f"{sheet} row {n} skipped (total line or no document number)"); continue
            try: amt = {h: money(g(h)) for h in HEADS}
            except (InvalidOperation, ValueError):
                log.append(f"{sheet} row {n} REJECTED: invalid amount"); continue
            dt = norm(g("dtype"))
            dtype = "CN" if "credit" in dt or dt in ("cn", "c") else "DN" if "debit" in dt or dt in ("dn", "d") else "INV"
            if kind == "GSTR2B" and "cdnr" in norm(sheet) and dtype == "INV": log.append(f"{sheet} row {n}: note type unknown, verify sign")
            if dtype != "INV": amt = {h: -abs(v) if dtype == "CN" else abs(v) for h, v in amt.items()}
            st = str(g("stype")).strip().upper().replace(" ", "")
            gstin = str(g("gstin")).strip().upper()
            inferred = 0
            if not st and kind in ("SALES", "GSTR1"):
                taxed = any(amt[h] for h in HEADS[1:])
                st, inferred = (("B2B" if gstin else "B2C") if taxed else "UNCLASSIFIED"), 1
            rec = dict(sheet=sheet, row=n, number=str(g("number")).strip(), date=parse_date(g("date")), gstin=gstin,
                       party=str(g("party")), hsn=str(g("hsn")).split(".")[0], uqc=str(g("uqc")), qty=str(g("qty")),
                       rate=str(g("rate")), stype=st, dtype=dtype, inferred=inferred, month=str(g("month")))
            rec.update({h: str(v) for h, v in amt.items()})
            out.append(rec)
    if gstr2b_itc_summary is not None:
        rec = dict(sheet="ITC Available", row="summary", number="GSTR-2B ITC Available net of credit notes",
                   date="", gstin="", party="", hsn="", uqc="", qty="", rate="", stype="ITC2B_SUMMARY",
                   dtype="INV", inferred=0, month="", summary=1, return_gstin="")
        rec.update({h: "0" for h in HEADS})
        rec["gstr2b_itc_summary"] = {h: str(v) for h, v in zip(("igst", "cgst", "sgst", "cess"), gstr2b_itc_summary)}
        out.append(rec)
        log.append("Quarterly GSTR-2B ITC Available summary imported for GSTR-9 Table 8A; review quarter coverage and eligibility.")
    return out, log

class Core:
    def __init__(self, home=HOME):
        self.home = home; home.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(home / "gstr9.db")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS project(id INTEGER PRIMARY KEY, name TEXT, gstin TEXT, fy TEXT, turnover TEXT, reviewer TEXT, UNIQUE(gstin,fy));
        CREATE TABLE IF NOT EXISTS doc(id INTEGER PRIMARY KEY, pid INT, kind TEXT, file TEXT, hash TEXT, log TEXT, at TEXT);
        CREATE TABLE IF NOT EXISTS txn(id INTEGER PRIMARY KEY, pid INT, doc INT, data TEXT);
        CREATE TABLE IF NOT EXISTS adj(id INTEGER PRIMARY KEY, pid INT, data TEXT);
        CREATE TABLE IF NOT EXISTS approval(pid INT, tbl TEXT, hash TEXT, by TEXT, at TEXT, PRIMARY KEY(pid,tbl));
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, pid INT, at TEXT, user TEXT, action TEXT);
        CREATE TRIGGER IF NOT EXISTS a_u BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'append only'); END;
        CREATE TRIGGER IF NOT EXISTS a_d BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'append only'); END;""")

    def q(self, sql, *a):
        with self.db: return self.db.execute(sql, a).fetchall()
    def log(self, pid, action):
        self.q("INSERT INTO audit(pid,at,user,action) VALUES(?,?,?,?)", pid, datetime.now().isoformat(" ", "seconds"), getpass.getuser(), action)
    def project(self, pid):
        return dict(zip(("id", "name", "gstin", "fy", "turnover", "reviewer"), self.q("SELECT * FROM project WHERE id=?", pid)[0]))
    def new_project(self, name, gstin, fy, turnover, reviewer):
        if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]", gstin): raise ValueError("Invalid GSTIN format")
        if not re.fullmatch(r"20\d\d-\d\d", fy) or int(fy[-2:]) != (int(fy[:4]) + 1) % 100: raise ValueError("FY must look like 2025-26")
        if money(turnover) < 0: raise ValueError("Aggregate turnover cannot be negative")
        try:
            with self.db: pid = self.db.execute("INSERT INTO project VALUES(NULL,?,?,?,?,?)", (name.strip(), gstin, fy, str(money(turnover)), reviewer.strip())).lastrowid
        except sqlite3.IntegrityError as e:
            raise ValueError(f"A project already exists for GSTIN {gstin} and FY {fy}") from e
        self.log(pid, f"Project created {gstin} {fy}"); return pid

    def save_import(self, pid, path, kind, recs, log):
        p = self.project(pid)
        return_gstin = next((r.get("return_gstin") for r in recs if r.get("return_gstin")), "")
        file_gstins = set(re.findall(r"\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]", path.name.upper()))
        source_gstin = return_gstin or (next(iter(file_gstins)) if len(file_gstins) == 1 and kind in ("GSTR1", "GSTR2B", "GSTR3B") else "")
        if source_gstin and source_gstin != p["gstin"]:
            raise ValueError(f"GSTIN mismatch: this return is for {source_gstin}, but the open project is {p['gstin']} ({p['name']}). Open the matching client project and retry.")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if not recs: raise ValueError("No rows imported.\n" + "\n".join(log[:10]))
        old = self.q("SELECT id,kind FROM doc WHERE pid=? AND hash=?", pid, digest)
        if old:
            did, old_kind = old[0]
            if old_kind != kind: raise ValueError(f"This exact file is already stored as {old_kind}. Select that type to reprocess it.")
            at = datetime.now().isoformat(" ", "seconds")
            with self.db:
                self.db.execute("DELETE FROM txn WHERE doc=? AND pid=?", (did, pid))
                self.db.execute("UPDATE doc SET log=?,at=? WHERE id=? AND pid=?", ("\n".join(log), at, did, pid))
                self.db.executemany("INSERT INTO txn VALUES(NULL,?,?,?)", [(pid, did, json.dumps(r)) for r in recs])
            self.log(pid, f"Reprocessed {kind} {path.name} with current importer: {len(recs)} rows, {len(log)} exceptions")
            return
        folder = self.home / "clients" / f"{p['gstin']}_{p['fy']}"; folder.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, folder / f"{digest[:8]}_{path.name}")
        with self.db:
            did = self.db.execute("INSERT INTO doc VALUES(NULL,?,?,?,?,?,?)", (pid, kind, path.name, digest, "\n".join(log), datetime.now().isoformat(" ", "seconds"))).lastrowid
            self.db.executemany("INSERT INTO txn VALUES(NULL,?,?,?)", [(pid, did, json.dumps(r)) for r in recs])
        self.log(pid, f"Imported {kind} {path.name}: {len(recs)} rows, {len(log)} exceptions")

    def delete_doc(self, pid, did):
        name = self.q("SELECT file FROM doc WHERE id=? AND pid=?", did, pid)
        self.q("DELETE FROM txn WHERE doc=? AND pid=?", did, pid); self.q("DELETE FROM doc WHERE id=? AND pid=?", did, pid)
        self.log(pid, f"Removed document {name}")

    def delete_project(self, pid):
        p = self.project(pid)
        root = (self.home / "clients").resolve()
        folder = (root / f"{p['gstin']}_{p['fy']}").resolve()
        if folder.parent != root: raise ValueError("Invalid client data folder")
        with self.db:
            self.db.execute("DROP TRIGGER IF EXISTS a_d")
            for table in ("txn", "doc", "adj", "approval", "audit"):
                self.db.execute(f"DELETE FROM {table} WHERE pid=?", (pid,))
            self.db.execute("DELETE FROM project WHERE id=?", (pid,))
            self.db.execute("CREATE TRIGGER IF NOT EXISTS a_d BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'append only'); END")
        cleanup_error = ""
        if folder.exists():
            try: shutil.rmtree(folder)
            except OSError as e: cleanup_error = str(e)
        return p, cleanup_error

    def txns(self, pid):
        p = self.project(pid); y = int(p["fy"][:4]); lo, hi = f"{y}-04-01", f"{y+1}-03-31"
        out = []
        for data, kind, file in self.q("SELECT t.data,d.kind,d.file FROM txn t JOIN doc d ON d.id=t.doc WHERE t.pid=?", pid):
            r = json.loads(data); r.update(kind=kind, file=file)
            r["outfy"] = bool(r["date"]) and not lo <= r["date"] <= hi
            for h in HEADS: r[h] = D(r[h])
            out.append(r)
        # A filed B2BA amendment supersedes the original invoice detail in
        # the same GSTR-2B period. Keep the revised record and suppress the
        # original key so reconciliation cannot double count both versions.
        amended_keys = {(r["gstin"], norm(r.get("original_number"))) for r in out
                        if r["kind"] == "GSTR2B" and r.get("amended") and r.get("original_number")}
        if amended_keys:
            out = [r for r in out if not (r["kind"] == "GSTR2B" and not r.get("amended")
                    and (r["gstin"], norm(r["number"])) in amended_keys)]
        return out

    def mapped(self, pid):
        """Every source row / adjustment that feeds a GSTR-9 row."""
        new = self.project(pid)["fy"] >= "2024-25"; out = []
        for r in self.txns(pid):
            if r["outfy"]: continue
            k, st, ref = r["kind"], r["stype"], None
            if k == "SALES" and st in T45 and st != "RCMIN":
                ref = T45[st]
                if r["dtype"] != "INV" and st not in ("B2C", "ADV", "ECO95_OPERATOR", "ECO95_SUPPLIER"):
                    ref = ("4" if ref[0] == "4" else "5") + (("I" if r["dtype"] == "CN" else "J") if ref[0] == "4" else ("H" if r["dtype"] == "CN" else "I"))
            elif k == "PURCHASE" and st == "RCMIN": ref = "4G"
            elif k == "GSTR3B" and st in T67:
                ref = T67[st]
                if not new: ref = {"6A1": "6B", "7A1": "7H"}.get(ref, ref)
            if ref: out.append(dict(r, ref=ref))
        for (data,) in self.q("SELECT data FROM adj WHERE pid=?", pid):
            a = json.loads(data)
            out.append(dict(a, **{h: D(a[h]) for h in HEADS}, file="MANUAL ADJUSTMENT", sheet="", row="", number=a["reason"], date="", gstin=""))
        return out

    def tables(self, pid):
        t = {}
        for r in self.mapped(pid):
            row = t.setdefault(r["ref"], dict.fromkeys(HEADS, D(0)))
            for h in HEADS: row[h] += r[h]
        # 6A1 is the separately disclosed preceding-year ITC component. It
        # must not be added to the current-year ITC total or it is counted twice.
        avail = [v for k, v in t.items() if k.startswith("6") and k not in ("6A", "6A1", "6A2")]
        if avail:
            t["6A"] = {h: sum(v[h] for v in avail) for h in HEADS}
            if self.project(pid)["fy"] >= "2024-25":
                t["6A2"] = {h: t["6A"][h] - t.get("6A1", {}).get(h, 0) for h in HEADS}
        return dict(sorted(t.items()))

    def gstr2b_itc_total(self, pid):
        tx = [r for r in self.txns(pid) if r["kind"] == "GSTR2B" and not r["outfy"]]
        summaries = [r for r in tx if r.get("gstr2b_itc_summary")]
        if summaries:
            return {h: sum((money(r["gstr2b_itc_summary"].get(h, 0)) for r in summaries), D(0))
                    for h in HEADS[1:] } | {"taxable": ""}, len(summaries)
        rows = [r for r in tx if not r.get("summary")]
        if not rows: return None, 0
        return {h: sum((r[h] for r in rows), D(0)) for h in HEADS}, len(rows)

    def gstr3b_payments(self, pid):
        """Aggregate parsed Table 6.1 amounts by tax liability head."""
        keys = ("payable", "cash", "itc_igst", "itc_cgst", "itc_sgst", "itc_cess")
        totals = {head: dict.fromkeys(keys, D(0)) for head in ("IGST", "CGST", "SGST", "CESS")}
        count = 0
        for r in self.txns(pid):
            payment = r.get("gstr9_payment")
            if r["kind"] != "GSTR3B" or not payment or payment.get("head") not in totals: continue
            count += 1
            for key in keys: totals[payment["head"]][key] += money(payment.get(key, 0))
        return (totals, count) if count else (None, 0)

    def table6b_split(self, pid):
        """Ledger-based estimate of the 6B ITC nature split from purchase books."""
        totals = {category: dict.fromkeys(HEADS, D(0)) for category in ITC_CATEGORIES}
        counts = dict.fromkeys(ITC_CATEGORIES, 0)
        confidence = {category: Counter() for category in ITC_CATEGORIES}
        ledgers = {category: Counter() for category in ITC_CATEGORIES}
        for r in self.txns(pid):
            if r["kind"] != "PURCHASE" or r["outfy"] or r.get("summary"): continue
            if not any(r[h] for h in HEADS[1:]): continue
            allocations = r.get("itc_split") or {r.get("itc_category", "Unclassified"): {h: r[h] for h in HEADS[1:]}}
            for category, amounts in allocations.items():
                if category not in totals: category = "Unclassified"
                counts[category] += 1
                confidence[category][r.get("itc_confidence", "Low")] += 1
                for ledger in filter(None, str(r.get("itc_ledger", "")).split("; ")): ledgers[category][ledger] += 1
                for h in HEADS[1:]: totals[category][h] += D(str(amounts.get(h, 0)))
        return {"totals": totals, "counts": counts, "confidence": confidence, "ledgers": ledgers}

    def table6b_split_rows(self, pid, total=None):
        split = self.table6b_split(pid)
        labels = (("Inputs", "Inputs — classified from purchase ledger"),
                  ("Input services", "Input services — classified from purchase ledger"),
                  ("Capital goods", "Capital goods — classified from purchase ledger"),
                  ("Unclassified", "Unclassified ledger ITC — CA review required"))
        rows = []
        for number, (category, label) in enumerate(labels, 1):
            vals = [D(0)] + [split["totals"][category][h] for h in HEADS[1:]]
            rows.append((f"6B.{number}", f"{label} ({split['counts'][category]} ledger allocations)", *vals))
        if total:
            allocated = {h: sum((split["totals"][category][h] for category in ITC_CATEGORIES), D(0)) for h in HEADS[1:]}
            variance = [D(0)] + [total[h] - allocated[h] for h in HEADS[1:]]
            rows.append(("6B.5", "Difference to GSTR-3B 4(A)(5) total — review", *variance))
        return rows

    def table6b_detail(self, pid):
        rows = []
        for r in self.txns(pid):
            if r["kind"] != "PURCHASE" or r["outfy"] or r.get("summary"): continue
            if not any(r[h] for h in HEADS[1:]): continue
            allocations = r.get("itc_split") or {r.get("itc_category", "Unclassified"): {h: r[h] for h in HEADS[1:]}}
            for category, amounts in allocations.items():
                rows.append((r["gstin"], r["party"], r["number"], r["date"], r.get("itc_ledger", ""), category,
                             r.get("itc_confidence", "Low"), *[D(str(amounts.get(h, 0))) for h in HEADS[1:]],
                             f"{r['file']}/{r['sheet']}/row {r['row']}"))
        return rows

    def hsn(self, pid):
        g = {}
        for r in self.txns(pid):
            if r["kind"] != "SALES" or r["outfy"] or r["stype"] in ("ADV", "RCMIN"): continue
            v = g.setdefault((r["hsn"] or "MISSING", r["uqc"], r["rate"]), dict.fromkeys(("qty",) + HEADS, D(0)))
            try: q = abs(money(r["qty"])); v["qty"] += -q if r["dtype"] == "CN" else q
            except (InvalidOperation, ValueError): pass
            for h in HEADS: v[h] += r[h]
        return g

    def recons(self, pid, tol=D("1")):
        tx = [r for r in self.txns(pid) if not r["outfy"]]
        outward = set(T45) - {"RCMIN", "RCMOUT", "ECO95_OPERATOR", "ECO95_SUPPLIER"}
        def total(kind, types=None, prefix=None):
            rows = [r for r in tx if r["kind"] == kind and (types is None or r["stype"] in types) and (not prefix or r["stype"].startswith(prefix))]
            if not any(r["kind"] == kind for r in tx): return None   # missing is not zero
            return {h: sum((r[h] for r in rows), D(0)) for h in HEADS}
        # Sales-register invoices do not include advances awaiting invoices;
        # GSTR-1 reports those separately as 11A/11B and GSTR-3B includes them
        # in outward liability. Compare invoice sales separately from advances.
        invoice_outward = outward - {"ADV"}
        books = total("SALES", invoice_outward)
        g1 = total("GSTR1", outward)
        g1_invoice = total("GSTR1", invoice_outward)
        g1_adv = total("GSTR1", {"ADV"})
        b3 = total("GSTR3B", {"OUT", "ZERO", "EXEMPT"})
        b3_invoice = ({h: b3[h] - g1_adv[h] for h in HEADS} if b3 is not None and g1_adv is not None else None)
        itc_b, itc_2b, itc_3b = total("PURCHASE"), total("GSTR2B"), total("GSTR3B", prefix="ITC_")
        out = []
        for name, a, b, heads in [("Books vs GSTR-1 (invoice supplies)", books, g1_invoice, HEADS), ("GSTR-1 vs GSTR-3B (incl. advances)", g1, b3, HEADS),
                ("Books vs GSTR-3B (invoice supplies; advances removed)", books, b3_invoice, HEADS), ("Purchase register vs GSTR-2B", itc_b, itc_2b, HEADS[1:]),
                ("GSTR-2B vs GSTR-3B ITC", itc_2b, itc_3b, HEADS[1:]), ("Purchase register vs GSTR-3B ITC", itc_b, itc_3b, HEADS[1:]),
                ("RCM inward: register vs 3B", total("PURCHASE", {"RCMIN"}), total("GSTR3B", {"RCMIN"}), HEADS)]:
            for h in heads:
                if a is None or b is None: out.append((name, h, "NO DATA" if a is None else a[h], "NO DATA" if b is None else b[h], "", "PENDING"))
                else: out.append((name, h, a[h], b[h], a[h] - b[h], "MATCH" if abs(a[h] - b[h]) <= tol else "DIFFERENCE"))
        return out

    def matching(self, pid, a_kind, b_kind, tol=D("1")):
        tx = self.txns(pid); key = lambda r: (r["gstin"], norm(r["number"]), r["dtype"])
        sides = []
        for kind in (a_kind, b_kind):
            g = {}
            for r in tx:
                if r["kind"] == kind and not r["outfy"] and not r.get("summary"): g.setdefault(key(r), []).append(r)
            sides.append(g)
        a, b = sides
        if not a or not b: return []
        left_only = {k: v for k, v in a.items() if k not in b}
        right_only = {k: v for k, v in b.items() if k not in a}
        aliases = unique_invoice_number_pairs(left_only, right_only, tol)
        reverse_aliases = {rk: lk for lk, rk in aliases.items()}
        out = []
        for k in sorted(set(a) | set(b)):
            if k in reverse_aliases: continue
            alias = aliases.get(k)
            x, y = a.get(k, []), b.get(alias, []) if alias else b.get(k, [])
            sx, sy = ({h: sum((r[h] for r in z), D(0)) for h in HEADS} for z in (x, y))
            if alias:
                status = invoice_alias_status(x, y)
            elif not x or not y:
                status = f"Missing in {b_kind if x else a_kind}"
                paired_keys = set(aliases.values()) if x else set(aliases)
                other_source = right_only if x else left_only
                other = {o: v for o, v in other_source.items() if o not in paired_keys}
                s = sx if x else sy
                if any(o[0] == k[0] and o not in (a if x else b) and all(abs(s[h] - sum(r[h] for r in v)) <= tol for h in HEADS) for o, v in other.items()):
                    status += " (PROBABLE match by amount - verify number)"
            elif abs(sx["taxable"] - sy["taxable"]) > tol: status = "Value mismatch"
            elif any(abs(sx[h] - sy[h]) > tol for h in HEADS[1:]): status = "Tax mismatch"
            elif x[0]["date"] and y[0]["date"] and x[0]["date"] != y[0]["date"]: status = "Date differs - verify"
            elif not x[0]["date"] or not y[0]["date"]: status = "Exact match - date missing in source"
            else: status = "Exact match"
            # rows with one number across rate lines are summed; flag identical repeats
            for z in (x, y):
                if len({tuple(r[h] for h in HEADS) + (r["rate"], r["hsn"]) for r in z}) < len(z): status += " + POSSIBLE DUPLICATE"
            f = (x or y)[0]
            document = f"{x[0]['number']} ↔ {y[0]['number']}" if alias else f["number"]
            out.append((f["gstin"], document, sx["taxable"], sy["taxable"], sum(sx[h] - sy[h] for h in HEADS[1:]), status,
                        "; ".join(f"{r['file']}/{r['sheet']}/row {r['row']}" for r in x + y)))
        return out

    def purchase_detail(self, pid, tol=D("1")):
        """Invoice-level comparison of purchase books against GSTR-2B by supplier and invoice."""
        tx = self.txns(pid); groups = []
        key = lambda r: (r["gstin"], norm(r["number"]), r["dtype"])
        for kind in ("PURCHASE", "GSTR2B"):
            g = {}
            for r in tx:
                if r["kind"] == kind and not r["outfy"] and not r.get("summary"):
                    g.setdefault(key(r), []).append(r)
            groups.append(g)
        books, portal = groups
        left_only = {k: v for k, v in books.items() if k not in portal}
        right_only = {k: v for k, v in portal.items() if k not in books}
        aliases = unique_invoice_number_pairs(left_only, right_only, tol)
        reverse_aliases = {rk: lk for lk, rk in aliases.items()}
        result = []
        for k in sorted(set(books) | set(portal)):
            if k in reverse_aliases: continue
            alias = aliases.get(k)
            x, y = books.get(k, []), portal.get(alias, []) if alias else portal.get(k, [])
            sx = {h: sum((r[h] for r in x), D(0)) for h in HEADS}
            sy = {h: sum((r[h] for r in y), D(0)) for h in HEADS}
            if alias:
                status = invoice_alias_status(x, y)
            elif not x or not y:
                status = f"Missing in {'GSTR2B' if x else 'PURCHASE'}"
                paired_keys = set(aliases.values()) if x else set(aliases)
                other_source = right_only if x else left_only
                other = {o: z for o, z in other_source.items() if o not in paired_keys}
                sample = sx if x else sy
                probable = any(o[0] == k[0] and o not in (books if x else portal)
                               and all(abs(sample[h] - sum((r[h] for r in z), D(0))) <= tol for h in HEADS)
                               for o, z in other.items())
                if probable: status += " (probable number mismatch - verify)"
            elif abs(sx["taxable"] - sy["taxable"]) > tol: status = "Value mismatch"
            elif any(abs(sx[h] - sy[h]) > tol for h in HEADS[1:]): status = "Tax mismatch"
            elif x[0]["date"] and y[0]["date"] and x[0]["date"] != y[0]["date"]: status = "Date differs - verify"
            elif not x[0]["date"] or not y[0]["date"]: status = "Exact match - date missing in source"
            else: status = "Exact match"
            if any(len({tuple(r[h] for h in HEADS) for r in z}) < len(z) for z in (x, y)):
                status += " + possible duplicate"
            values = [k[0], x[0]["number"] if x else "", y[0]["number"] if y else "",
                      x[0]["date"] if x else "", y[0]["date"] if y else ""]
            for h in HEADS:
                values.extend((sx[h], sy[h], sx[h] - sy[h]))
            source = lambda z: "; ".join(f"{r['file']}/{r['sheet']}/row {r['row']}" for r in z)
            values.extend((status, source(x), source(y)))
            result.append(values)
        return result

    def review(self, pid):
        p = self.project(pid); tx = self.txns(pid); out = []
        add = lambda lvl, msg: out.append((lvl, msg))
        for name, h, a, b, d, s in self.recons(pid):
            if s == "DIFFERENCE": add("RED", f"{name} {h.upper()}: unresolved difference {d}")
            elif s == "PENDING": add("AMBER", f"{name} {h}: source data missing")
        for kind in KINDS:
            if not any(r["kind"] == kind for r in tx): add("AMBER", f"{kind} not uploaded - dependent figures are blank, not zero")
        months = {norm(r["month"])[:3] for r in tx if r["kind"] == "GSTR3B" and r["month"] and not r.get("summary")}
        # Filed quarterly 3B PDFs cover all three months in the filename's period.
        for r in tx:
            if r["kind"] != "GSTR3B" or not r.get("summary"): continue
            period = re.search(r"_(\d{2})(20\d{2})", r["file"])
            if not period: continue
            month_num = int(period.group(1))
            if month_num in (3, 6, 9, 12):
                first = month_num - 2
                months.update(date(2000, m, 1).strftime("%b").lower() for m in range(first, month_num + 1))
            elif 1 <= month_num <= 12:
                months.add(date(2000, month_num, 1).strftime("%b").lower())
        miss = [m for m in "apr may jun jul aug sep oct nov dec jan feb mar".split() if m not in months]
        if months and miss: add("RED", "GSTR-3B months with no data: " + ", ".join(miss))
        for r in tx:
            where = f"{r['file']} row {r['row']} ({r['number']})"
            if r["outfy"]: add("AMBER", f"Outside FY, excluded (check Tables 10-13): {where}")
            elif r["kind"] in ("SALES", "PURCHASE") and not r["date"]: add("AMBER", f"Date unreadable: {where}")
            if r["kind"] == "SALES":
                if r["stype"] not in T45: add("RED", f"Unknown/unclassified supply type, not in any table: {where}")
                elif r["inferred"]: add("AMBER", f"Supply type inferred as {r['stype']}: {where}")
                if not r["hsn"]: add("AMBER", f"HSN missing: {where}")
            if r["kind"] == "GSTR3B" and r["stype"] not in set(T67) | {"OUT", "ZERO", "EXEMPT", "RCMIN", "ECO95_OPERATOR", "ECO95_SUPPLIER", "PAYMENT_DETAIL"}: add("RED", f"Unknown 3B nature, ignored: {where}")
        if any(r["kind"] == "PURCHASE" and not r["outfy"] for r in tx):
            split = self.table6b_split(pid); counts = split["counts"]
            if counts["Unclassified"]:
                add("AMBER", f"Table 6B ledger estimate: {counts['Unclassified']} purchase record(s) could not be classified confidently; see Table 6B Ledger Detail.")
            reported = self.tables(pid).get("6B")
            if reported:
                book_itc = {h: sum((split["totals"][cat][h] for cat in ITC_CATEGORIES), D(0)) for h in HEADS[1:]}
                diffs = {h: reported[h] - book_itc[h] for h in HEADS[1:] if abs(reported[h] - book_itc[h]) > D("1")}
                if diffs:
                    detail = ", ".join(f"{h.upper()} {v:+,.2f}" for h, v in diffs.items())
                    add("AMBER", f"Table 6B ledger estimate differs from GSTR-3B 4(A)(5): {detail}; review the unallocated variance before filing.")
        for kind, file, log in self.q("SELECT kind,file,log FROM doc WHERE pid=?", pid):
            file_gstins = set(re.findall(r"\d{2}[A-Z]{5}\d{4}[A-Z0-9]Z[A-Z0-9]", file.upper()))
            if kind in ("GSTR1", "GSTR2B", "GSTR3B") and file_gstins and p["gstin"] not in file_gstins:
                add("RED", f"Wrong client return GSTIN {', '.join(sorted(file_gstins))}; open project is {p['gstin']}: {file}")
            for line in filter(None, log.split("\n")): add("AMBER", f"{file}: {line}")
        if money(p["turnover"]) <= D("20000000"): add("AMBER", "Turnover up to Rs 2 crore: check GSTR-9 filing exemption")
        if money(p["turnover"]) > D("50000000"): add("AMBER", "Turnover above Rs 5 crore: GSTR-9C applies - prepare separately")
        add("AMBER", "Tables 8-18 are shown in GSTR-9 Tables; complete rows marked source required using portal / next-FY records before filing.")
        return sorted(out, key=lambda x: x[0] != "RED")

    def sig(self, tables, sec, pid=None):
        values = [(k, v) for k, v in tables.items() if k.startswith(sec)]
        if sec == "6" and pid is not None: values.append(("6B ledger classification", self.table6b_split(pid)["totals"]))
        return hashlib.sha256(repr(values).encode()).hexdigest()
    def approvals(self, pid):
        t, ok = self.tables(pid), {}
        for sec, h, by, at in self.q("SELECT tbl,hash,by,at FROM approval WHERE pid=?", pid):
            if h == self.sig(t, sec, pid): ok[sec] = f"Approved by {by} {at}"
            else:
                self.q("DELETE FROM approval WHERE pid=? AND tbl=?", pid, sec); self.log(pid, f"Table {sec} approval revoked: figures changed")
        return ok

    def export(self, pid, path):
        import openpyxl
        from openpyxl.styles import Font, PatternFill
        wb = openpyxl.Workbook(); wb.remove(wb.active)
        def sheet(title, head, rows):
            ws = wb.create_sheet(title); ws.append(head)
            for row in rows:
                ws.append([float(v) if isinstance(v, D) else v for v in row])
                for c, v in zip(ws[ws.max_row], row):
                    if isinstance(v, D): c.number_format = '#,##0.00'
                    elif c.data_type == "f" and not str(v).startswith(("=SUMIFS", "=ROUND", "=SUM(")): c.data_type = "s"
            for c in ws[1]: c.font = Font(name="Arial", bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="0B2545")
            for i in range(1, len(head) + 1): ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = 20
            ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions
            return ws
        p = self.project(pid); ok = self.approvals(pid)
        sheet("Client Master", ["Field", "Value"], list(p.items()) + [("status", "DRAFT WORKING - NOT A FILED RETURN")] + [(f"Table {k}", v) for k, v in ok.items()])
        t = self.tables(pid)
        col = dict(zip(HEADS, "BCDEF"))
        def f(ref, h): return f"SUMIFS('Source Map'!{col[h]}:{col[h]},'Source Map'!A:A,\"{ref}\")"
        for sec in "4567":
            rows = []
            for ref in (k for k in t if k.startswith(sec)):
                cells = []
                for h in HEADS:
                    if ref in ("6A", "6A2"):
                        parts = [k for k in t if k.startswith("6") and k not in ("6A", "6A1", "6A2")]
                        if ref == "6A2" and "6A1" in t: parts.append("-" + "6A1")
                        cells.append("=SUM(" + ",".join(f(k[1:] if k.startswith("-") else k, h) if not k.startswith("-") else "-" + f(k[1:], h) for k in parts) + ")" if parts else 0)
                    else: cells.append("=" + f(ref, h))
                rows.append([ref, LABEL[ref]] + cells)
                if sec == "6" and ref == "6B": rows.extend(self.table6b_split_rows(pid, t["6B"]))
            ws = sheet(f"Table {sec}", ["Row", "Particulars"] + [h.upper() for h in HEADS], rows)
            for r in ws.iter_rows(min_row=2, min_col=3):
                for c in r: c.number_format = '#,##0.00'
        sheet("Table 17", ["HSN", "UQC", "Rate", "Qty"] + [h.upper() for h in HEADS], [list(k) + list(v.values()) for k, v in self.hsn(pid).items()])
        extra_rows = []
        extra_labels = {
            "8A": "ITC as per GSTR-2B (portal Table 8A download required)", "8B": "ITC as per Table 6B (GSTR-3B 4(A)(5))",
            "8C": "Current-FY ITC first availed next FY", "8D": "Difference (8A − 8B − 8C)",
            "8E": "ITC available but not availed", "8F": "ITC available but ineligible", "8G": "IGST paid on import of goods",
            "8H": "IGST credit on import of goods as per Table 6E", "8H1": "Import ITC first availed next FY",
            "8I": "Difference for import ITC", "8J": "Import ITC available but not availed", "8K": "Total ITC lapsed",
            "9A": "IGST payable / cash paid / paid through ITC", "9B": "CGST payable / cash paid / paid through ITC",
            "9C": "SGST/UTGST payable / cash paid / paid through ITC", "9D": "Cess payable / cash paid / paid through ITC",
            "10": "Increase in supplies/tax reported next FY", "11": "Reduction in supplies/tax reported next FY",
            "12": "Current-FY ITC reversed next FY", "13": "Current-FY ITC availed next FY", "14": "Differential tax paid",
            "15A": "Refund claimed", "15B": "Refund sanctioned", "15C": "Refund rejected", "15D": "Refund pending",
            "15E": "Demand of taxes", "15F": "Taxes paid against demand", "15G": "Demand pending recovery",
            "16A": "Purchases from composition taxpayers", "16B": "Deemed supply under section 143",
            "16C": "Goods sent on approval but not returned",
        }
        for ref, label in extra_labels.items():
            source_ref = {"8B": "6B", "8H": "6E"}.get(ref)
            vals = t.get(source_ref, {}) if source_ref else {}
            cash_paid = ""
            if ref == "8A":
                vals, count = self.gstr2b_itc_total(pid)
                if vals: vals = {**vals, "taxable": ""}
                status = f"Imported GSTR-2B period summary ({count} file(s)) — verify completeness / eligibility" if vals else "Upload GSTR-2B"
            elif ref in ("8B", "8H"):
                if vals: vals = {**vals, "taxable": ""}
                status = "Imported summary — verify" if vals else "Not populated — source required / CA review"
            elif ref in ("9A", "9B", "9C", "9D"):
                payments, count = self.gstr3b_payments(pid)
                payment_head = {"9A": "IGST", "9B": "CGST", "9C": "SGST", "9D": "CESS"}[ref]
                if payments:
                    payment = payments[payment_head]
                    vals = {"taxable": payment["payable"], "igst": payment["itc_igst"], "cgst": payment["itc_cgst"],
                            "sgst": payment["itc_sgst"], "cess": payment["itc_cess"]}
                    cash_paid = payment["cash"]
                    status = f"Imported from {count} GSTR-3B Table 6.1 row(s) — verify period coverage"
                else: status = "Upload / reprocess GSTR-3B PDFs containing Table 6.1"
            else:
                status = "Imported summary — verify" if vals else "Not populated — source required / CA review"
            vals = vals or {}
            extra_rows.append([ref, label, *[vals.get(h, "") for h in HEADS], cash_paid, status])
        for (hsn, uqc, rate), vals in self.hsn(pid).items():
            extra_rows.append([f"17:{hsn}:{uqc}:{rate}", f"HSN {hsn} | UQC {uqc} | rate {rate}% | quantity {vals['qty']}",
                               *[vals[h] for h in HEADS], "", "Imported from sales ledger — verify"])
        if not self.hsn(pid):
            extra_rows.append(["17", "Outward HSN summary", *[""] * len(HEADS), "", "GSTR-1 Table 12 / sales HSN source required"])
        extra_rows.append(["18", "Optional inward HSN summary", *[""] * len(HEADS),
                           "", "Purchase lines need HSN, UQC, quantity and taxable/tax values"])
        sheet("Tables 8-18", ["Row", "Particulars", "Taxable / payable", "IGST", "CGST", "SGST", "Cess", "Cash Paid", "Data status"], extra_rows)
        sheet("Table 6B Ledger Detail", ["Supplier GSTIN", "Supplier", "Books document", "Date", "Purchase ledger(s)",
              "Auto classification", "Confidence", "IGST", "CGST", "SGST", "Cess", "Source"], self.table6b_detail(pid))
        sheet("Reconciliation", ["Check", "Head", "Source A", "Source B", "Difference", "Status"], self.recons(pid))
        for name, a, b in (("Sales Matching", "SALES", "GSTR1"), ("Purchase Matching", "PURCHASE", "GSTR2B")):
            sheet(name, ["GSTIN", "Document", "Books taxable", "Return taxable", "Tax difference", "Status", "Source"], self.matching(pid, a, b))
        sheet("Purchase Reconciliation Detail", list(PURCHASE_DETAIL_COLS), self.purchase_detail(pid))
        matched_purchases = [r for r in self.purchase_detail(pid)
                             if str(r[20]).startswith(("Exact match", "Matched - different invoice numbers"))]
        sheet("Matched Purchases", list(PURCHASE_DETAIL_COLS), matched_purchases)
        purchase_exceptions = [r for r in self.purchase_detail(pid)
                               if not str(r[20]).startswith(("Exact match", "Matched - different invoice numbers"))]
        sheet("Unmatched-Mismatched Purchases", list(PURCHASE_DETAIL_COLS), purchase_exceptions)
        sheet("CA Review", ["Level", "Observation", "Resolution status", "Reviewer remarks"], [list(x) + ["", ""] for x in self.review(pid)])
        sheet("Source Map", ["GSTR-9 row"] + [h.upper() for h in HEADS] + ["File", "Sheet", "Row", "Document / reason", "Date", "GSTIN"],
              [[r["ref"]] + [r[h] for h in HEADS] + [r[k] for k in ("file", "sheet", "row", "number", "date", "gstin")] for r in self.mapped(pid)])
        sheet("Audit Trail", ["Time", "User", "Action"], self.q("SELECT at,user,action FROM audit WHERE pid=? ORDER BY id", pid))
        wb.save(path); self.log(pid, f"Excel exported {Path(path).name}")

    def sample(self):
        gst = "30ABCDE1234F1Z5"
        old = self.q("SELECT id FROM project WHERE gstin=? AND fy='2025-26' AND name='SAMPLE CLIENT'", gst)
        if old:
            pid = old[0][0]
            for tbl in ("txn", "doc", "adj", "approval"): self.q(f"DELETE FROM {tbl} WHERE pid=?", pid)
            self.log(pid, "Sample data reset")
        else: pid = self.new_project("SAMPLE CLIENT", gst, "2025-26", "25000000", "CA Reviewer")
        head = "Invoice No,Invoice Date,GSTIN,Taxable Value,IGST,CGST,SGST,Cess,HSN,Rate,Supply Type\n"
        a = "S-001,10-04-2025,30AAAAA0000A1Z5,100000,0,9000,9000,0,8471,18,B2B\n"
        b = "S-002,15-05-2025,,50000,0,4500,4500,0,8471,18,B2C\n"
        p = "P-77,02-04-2025,30BBBBB0000B1Z5,60000,0,5400,5400,0,8471,18,\n"
        files = {"SALES": head + a + b, "GSTR1": head + a, "PURCHASE": head + p, "GSTR2B": head + p.replace("5400,5400", "5000,5000"),
                 "GSTR3B": "Month,Supply Type,Taxable Value,IGST,CGST,SGST,Cess\nApr,OUT,100000,0,9000,9000,0\nMay,OUT,50000,0,4500,4500,0\nApr,ITC_OTHER,0,0,5000,5000,0\n"}
        folder = self.home / "sample"; folder.mkdir(exist_ok=True)
        for kind, text in files.items():
            path = folder / f"sample_{kind}.csv"; path.write_text(text, encoding="utf-8")
            self.save_import(pid, path, kind, *parse_file(path, kind, {}))
        return pid

class App(tk.Tk):
    def __init__(self):
        super().__init__(); self.core = Core(); self.pid = None
        self.title("GSTR-9 PRO | Professional GST Annual Return Assistant"); self.geometry("1200x700")
        try: self.state("zoomed")
        except tk.TclError: pass
        st = ttk.Style(self); st.theme_use("clam")
        st.configure("Treeview.Heading", background="#0B2545", foreground="white")
        st.configure("H.TLabel", background="#0B2545", foreground="white", font=("Segoe UI", 12, "bold"), padding=8)
        self.head = ttk.Label(self, style="H.TLabel", text="Create or open a client project"); self.head.pack(fill="x")
        bar = ttk.Frame(self); bar.pack(fill="x", padx=5, pady=5)
        self.pick = ttk.Combobox(bar, state="readonly", width=40); self.pick.pack(side="left")
        self.pick.bind("<<ComboboxSelected>>", lambda e: self.open(int(self.pick.get().split(":")[0])))
        self.kind = ttk.Combobox(bar, state="readonly", values=KINDS, width=11); self.kind.set("SALES")
        for text, cmd in (("New client", self.new), ("Load/Reset sample", lambda: self.open(self.core.sample()))):
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=2)
        self.kind.pack(side="left", padx=4)
        for text, cmd in (("Upload files", self.upload), ("Reprocess imports", self.reprocess), ("Delete document", self.remove),
                          ("Delete client", self.delete_client), ("Adjustment", self.adjust),
                          ("Approve table", self.approve), ("Export Excel", self.export), ("Backup", self.backup)):
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=2)
        self.prog = ttk.Progressbar(bar, mode="indeterminate", length=90); self.prog.pack(side="left")
        self.search = tk.StringVar(); self.search.trace_add("write", lambda *a: self.refresh())
        ttk.Label(bar, text="Search").pack(side="left", padx=4); ttk.Entry(bar, textvariable=self.search).pack(side="left")
        self.nb = ttk.Notebook(self); self.nb.pack(fill="both", expand=True)
        self.trees = {}
        heads = ["Row", "Particulars"] + [h.upper() for h in HEADS] + ["Cash Paid"]
        match = ["GSTIN", "Document", "Books taxable", "Return taxable", "Tax diff", "Status", "Source"]
        self.sections = {"GSTR-9": ttk.Notebook(self.nb), "GSTR-2B vs Books": ttk.Notebook(self.nb)}
        self.nb.add(self.sections["GSTR-9"], text="GSTR-9")
        self.nb.add(self.sections["GSTR-2B vs Books"], text="GSTR-2B vs Books")
        self.tab_notebooks = {}
        tab_specs = (("CA Review", ["Level", "Observation"]), ("GSTR-9 Tables", heads + ["Approval"]),
                ("Table 6B Ledger Detail", ["Supplier GSTIN", "Supplier", "Books document", "Date", "Purchase ledger(s)",
                  "Auto classification", "Confidence", "IGST", "CGST", "SGST", "Cess", "Source"]),
                ("Reconciliation", ["Check", "Head", "A", "B", "Difference", "Status"]),
                ("Sales Matching", match), ("Purchase Matching", match),
                ("GSTR-2B Detail", list(PURCHASE_DETAIL_COLS)), ("Matched Purchases", list(PURCHASE_DETAIL_COLS)),
                ("Unmatched / Mismatched Purchases", list(PURCHASE_DETAIL_COLS)),
                ("HSN Table 17", ["HSN", "UQC", "Rate", "Qty"] + heads[2:]),
                ("Documents", ["ID", "Type", "File", "Uploaded"]), ("Audit Trail", ["Time", "User", "Action"]))
        purchase_tabs = {"Reconciliation", "Purchase Matching", "GSTR-2B Detail", "Matched Purchases",
                         "Unmatched / Mismatched Purchases"}
        for name, cols in tab_specs:
            section_nb = self.sections["GSTR-2B vs Books" if name in purchase_tabs else "GSTR-9"]
            f = ttk.Frame(section_nb); section_nb.add(f, text=name)
            self.tab_notebooks[name] = section_nb
            if name == "GSTR-9 Tables":
                tv = ttk.Treeview(f, columns=cols[1:], show="tree headings")
                tv.heading("#0", text="Row")
                tv.column("#0", width=110, stretch=False)
                for c in cols[1:]:
                    tv.heading(c, text="Taxable / payable" if c == "TAXABLE" else c, command=lambda t=tv, c=c: self.sort(t, c))
                    tv.column(c, width=440 if c == "Particulars" else 220 if c == "Approval" else 145 if c in ("TAXABLE", "Cash Paid") else 125, stretch=False)
                tv.tag_configure("summary", background="#E6EEF5", font=("Segoe UI", 9, "bold"))
            else:
                tv = ttk.Treeview(f, columns=cols, show="headings")
                for c in cols:
                    tv.heading(c, text=c, command=lambda t=tv, c=c: self.sort(t, c))
                    tv.column(c, width=850 if c == "Observation" else 250 if c in ("Particulars", "Check", "Source", "Status", "Action", "File") else 110, stretch=False)
            y = ttk.Scrollbar(f, command=tv.yview); x = ttk.Scrollbar(f, orient="horizontal", command=tv.xview)
            tv.configure(yscrollcommand=y.set, xscrollcommand=x.set)
            y.pack(side="right", fill="y"); x.pack(side="bottom", fill="x"); tv.pack(fill="both", expand=True)
            tv.tag_configure("bad", foreground="#B00020"); tv.tag_configure("good", foreground="#1B7F3A")
            self.trees[name] = tv
        self.trees["GSTR-9 Tables"].bind("<Double-1>", self.drill)
        self.projects()

    def report_callback_exception(self, e, v, tb): messagebox.showerror("GSTR-9 PRO", str(v))
    def projects(self):
        self.pick["values"] = [f"{i}: {n} | {g} | {f}" for i, n, g, f in self.core.q("SELECT id,name,gstin,fy FROM project ORDER BY name")]
    def open(self, pid):
        self.pid = pid; self.projects(); self.pick.set(next(v for v in self.pick["values"] if v.startswith(f"{pid}:"))); self.refresh()
    def need(self):
        if not self.pid: raise ValueError("Open a client project first")
    def ask(self, prompt):
        v = simpledialog.askstring("GSTR-9 PRO", prompt, parent=self)
        if not v or not v.strip(): raise ValueError("Cancelled - input required")
        return v.strip()
    def new(self):
        self.open(self.core.new_project(self.ask("Client name"), self.ask("GSTIN").upper(), self.ask("Financial year (e.g. 2025-26)"),
                                        self.ask("Aggregate turnover (Rs)"), self.ask("Reviewing CA")))

    def upload(self):
        self.need(); pid, kind = self.pid, self.kind.get()
        files = [Path(f) for f in filedialog.askopenfilenames(filetypes=[("Supported ledgers and returns", "*.xlsx *.xlsm *.xls *.csv *.tsv *.txt *.json *.pdf"), ("All files", "*.*")])]
        summary = {"files": 0, "rows": 0, "exceptions": 0, "failed": 0}
        def run(path, manual):
            res = []
            def work():
                try: res.append((parse_file(path, kind, manual), None))
                except Exception as e: res.append((None, e))
            th = threading.Thread(target=work, daemon=True); th.start(); self.prog.start()
            def poll():
                if th.is_alive(): return self.after(100, poll)
                self.prog.stop(); data, err = res[0]
                if err:
                    summary["failed"] += 1
                    messagebox.showerror(path.name, str(err))
                elif not data[0] and not manual and messagebox.askyesno(path.name, "Columns not identified. Map them manually?"):
                    m = {k: simpledialog.askstring("Mapping", f"Exact column heading for '{k}' (blank if none)", parent=self)
                         for k in (("stype", "taxable", "month") if kind == "GSTR3B" else ("number", "date", "gstin", "taxable", "igst", "cgst", "sgst"))}
                    self.core.log(pid, f"Manual mapping {path.name}: {m}"); return run(path, m)
                else:
                    try:
                        self.core.save_import(pid, path, kind, *data)
                        summary["files"] += 1; summary["rows"] += len(data[0]); summary["exceptions"] += len(data[1])
                    except Exception as e:
                        summary["failed"] += 1
                        messagebox.showerror(path.name, str(e))
                    self.refresh()
                if files: run(files.pop(0), {})
                else:
                    self.refresh()
                    self.head["text"] += (f" | Last upload: {summary['files']} files, {summary['rows']} rows, "
                                           f"{summary['exceptions']} exceptions" +
                                           (f", {summary['failed']} failed" if summary["failed"] else ""))
            poll()
        if files: run(files.pop(0), {})

    def reprocess(self):
        self.need(); pid = self.pid; p = self.core.project(pid)
        docs = self.core.q("SELECT kind,file,hash FROM doc WHERE pid=? ORDER BY id", pid)
        if not docs: raise ValueError("No imported documents to reprocess")
        if not messagebox.askyesno("Reprocess imports", "Re-read all stored source files for this client with the current importer? Existing rows from the same files will be refreshed.", parent=self): return
        folder = self.core.home / "clients" / f"{p['gstin']}_{p['fy']}"
        todo = []
        for kind, name, digest in docs:
            source = folder / f"{digest[:8]}_{name}"
            todo.append((kind, source))
        result = []
        def work():
            for kind, source in todo:
                try:
                    if not source.is_file(): raise FileNotFoundError(f"Stored source is missing: {source.name}")
                    recs, log = parse_file(source, kind, {})
                    result.append((kind, source, recs, log, None))
                except Exception as e: result.append((kind, source, None, None, e))
        th = threading.Thread(target=work, daemon=True); th.start(); self.prog.start()
        def poll():
            if th.is_alive(): return self.after(150, poll)
            self.prog.stop(); ok = failed = 0; details = []
            for kind, source, recs, log, err in result:
                if err:
                    failed += 1; details.append(f"{source.name}: {err}"); continue
                try:
                    self.core.save_import(pid, source, kind, recs, log); ok += 1
                except Exception as e:
                    failed += 1; details.append(f"{source.name}: {e}")
            self.refresh()
            self.head["text"] += f" | Reprocessed: {ok}/{len(todo)} files" + (f", {failed} failed" if failed else "")
            if details: messagebox.showwarning("Reprocess imports", "Some files could not be refreshed:\n\n" + "\n".join(details[:12]), parent=self)
        poll()

    def delete_client(self):
        self.need(); p = self.core.project(self.pid)
        if not messagebox.askyesno("Delete client", f"Permanently delete {p['name']} ({p['gstin']}, FY {p['fy']}) and all its imported files, adjustments, approvals and audit history?", parent=self): return
        confirm = simpledialog.askstring("Confirm client deletion", f"Type this GSTIN to confirm: {p['gstin']}", parent=self)
        if (confirm or "").strip().upper() != p["gstin"]:
            messagebox.showinfo("Delete client", "GSTIN did not match. Client was not deleted.", parent=self); return
        old_pid = self.pid
        deleted, cleanup_error = self.core.delete_project(old_pid)
        self.pid = None; self.projects(); self.pick.set("")
        for tv in self.trees.values(): tv.delete(*tv.get_children())
        self.head["text"] = f"Deleted client {deleted['name']} | {deleted['gstin']} | FY {deleted['fy']}"
        if cleanup_error: messagebox.showwarning("Client deleted", f"Database records were deleted, but stored source files could not be removed: {cleanup_error}", parent=self)

    def remove(self):
        self.need(); tv = self.trees["Documents"]
        if not tv.selection(): raise ValueError("Select a row in the Documents tab")
        if messagebox.askyesno("Confirm", "Delete this document and its rows?"):
            self.core.delete_doc(self.pid, int(tv.item(tv.selection()[0])["values"][0])); self.refresh()
    def adjust(self):
        self.need(); ref = self.ask("GSTR-9 row (e.g. 4B, 5D, 7E)").upper()
        if ref not in LABEL or ref in ("6A", "6A2"): raise ValueError("Unknown or calculated row")
        a = {h: str(money(self.ask(f"{h.upper()} adjustment (0 if none, negative to reduce)"))) for h in HEADS}
        a.update(ref=ref, reason=self.ask("Reason and supporting reference"))
        self.core.q("INSERT INTO adj VALUES(NULL,?,?)", self.pid, json.dumps(a)); self.core.log(self.pid, f"Adjustment {a}"); self.refresh()
    def approve(self):
        self.need(); sec = self.ask("Table to approve: 4, 5, 6 or 7"); t = self.core.tables(self.pid)
        if sec not in "4567" or len(sec) != 1 or not any(k.startswith(sec) for k in t): raise ValueError("No figures for that table")
        by = self.ask("Reviewer name"); note = self.ask("Review remarks")
        self.core.q("INSERT OR REPLACE INTO approval VALUES(?,?,?,?,?)", self.pid, sec, self.core.sig(t, sec, self.pid), by, datetime.now().isoformat(" ", "seconds"))
        self.core.log(self.pid, f"Table {sec} approved by {by}: {note}"); self.refresh()
    def export(self):
        self.need(); p = self.core.project(self.pid)
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile=f"GSTR9_DRAFT_{p['gstin']}_{p['fy']}.xlsx")
        if path: self.core.export(self.pid, path); messagebox.showinfo("Exported", path)
    def backup(self):
        path = filedialog.asksaveasfilename(defaultextension=".db", initialfile=f"gstr9_backup_{date.today()}.db")
        if path:
            dst = sqlite3.connect(path); self.core.db.backup(dst)
            ok = dst.execute("PRAGMA integrity_check").fetchone()[0]; dst.close()
            messagebox.showinfo("Backup (unencrypted)", f"Integrity: {ok}\n{path}")

    def sort(self, tv, col):
        def key(i):
            v = tv.set(i, col)
            try: return (0, D(v), "")
            except InvalidOperation: return (1, D(0), v.lower())
        items = sorted(tv.get_children(), key=key)
        if list(items) == list(tv.get_children()): items.reverse()
        for n, i in enumerate(items): tv.move(i, "", n)

    def refresh(self):
        if not self.pid: return
        c, pid, find = self.core, self.pid, self.search.get().lower()
        ok = c.approvals(pid); review = c.review(pid); p = c.project(pid)
        self.head["text"] = (f"{p['name']} | {p['gstin']} | FY {p['fy']} | RED: {sum(x[0] == 'RED' for x in review)}"
                             f" | AMBER: {sum(x[0] == 'AMBER' for x in review)} | Tables approved: {len(ok)}/4 | DRAFT")
        sales_matching = c.matching(pid, "SALES", "GSTR1")
        if not sales_matching and any(r["kind"] == "GSTR1" and r.get("summary") for r in c.txns(pid)):
            sales_matching = [("", "Filed summary PDF", "", "", "", "Invoice-level matching unavailable for summary PDFs", "Use Reconciliation for aggregate checks")]
        purchase_detail = c.purchase_detail(pid)
        matched_purchases = [r for r in purchase_detail
                             if str(r[20]).startswith(("Exact match", "Matched - different invoice numbers"))]
        purchase_exceptions = [r for r in purchase_detail
                               if not str(r[20]).startswith(("Exact match", "Matched - different invoice numbers"))]
        self.tab_notebooks["Matched Purchases"].tab(self.trees["Matched Purchases"].master,
                                                     text=f"Matched Purchases ({len(matched_purchases)})")
        self.tab_notebooks["Unmatched / Mismatched Purchases"].tab(
            self.trees["Unmatched / Mismatched Purchases"].master,
            text=f"Unmatched / Mismatched ({len(purchase_exceptions)})")
        gstr9_tables = c.tables(pid)
        data = {"CA Review": review,
                "GSTR-9 Tables": [],
                "Table 6B Ledger Detail": c.table6b_detail(pid),
                "Reconciliation": c.recons(pid), "Sales Matching": sales_matching,
                "Purchase Matching": c.matching(pid, "PURCHASE", "GSTR2B"),
                "GSTR-2B Detail": purchase_detail,
                "Matched Purchases": matched_purchases,
                "Unmatched / Mismatched Purchases": purchase_exceptions,
                "HSN Table 17": [[*k, *v.values()] for k, v in c.hsn(pid).items()],
                "Documents": c.q("SELECT id,kind,file,at FROM doc WHERE pid=?", pid),
                "Audit Trail": c.q("SELECT at,user,action FROM audit WHERE pid=? ORDER BY id DESC", pid)}
        for name, rows in data.items():
            tv = self.trees[name]; tv.delete(*tv.get_children()); shown = 0
            if name == "GSTR-9 Tables":
                self.populate_gstr9_tables(tv, c, gstr9_tables, ok, find)
                continue
            if name == "Matched Purchases" and not rows:
                empty = [""] * len(PURCHASE_DETAIL_COLS); empty[20] = "No exact or unique invoice number matches yet."
                rows = [empty]
            if name == "Unmatched / Mismatched Purchases" and not rows:
                empty = [""] * len(PURCHASE_DETAIL_COLS); empty[20] = "No unmatched or mismatched purchases to review."
                rows = [empty]
            for row in rows:
                text = " ".join(map(str, row))
                if find and find not in text.lower(): continue
                tag = "bad" if re.search(r"RED|DIFFERENCE|mismatch|Missing in|DUPLICATE", text) else "good" if re.search(r"MATCH|Exact|Approved", text) else ""
                tv.insert("", "end", values=[str(v) for v in row], tags=(tag,)); shown += 1
                if shown >= 3000: break   # display cap; Excel export has every row

    def populate_gstr9_tables(self, tv, core, tables, approvals, find=""):
        """Show expandable GSTR-9 tables, distinguishing missing inputs from zero values."""
        heads = HEADS
        find = find.lower()
        def add_extra_group(tv, sec, title, children, find):
            visible = [(ref, vals, subrows) for ref, vals, subrows in children
                       if not find or find in (ref + " " + " ".join(map(str, vals))).lower()]
            root_text = f"Table {sec}"
            if find and find not in (root_text + " " + title).lower() and not visible:
                return
            summary_children = ([(r, v, s) for r, v, s in children if r == "8B"] if sec == "8" else
                                children if sec in ("9", "17") else children if len(children) == 1 else [])
            totals = []
            for i in range(len(heads)):
                known = [money(vals[1 + i]) for _, vals, _ in summary_children if vals[1 + i] not in ("", None)]
                totals.append(str(sum(known, D(0))) if known else "")
            cash_total = str(sum((money(vals[6]) for _, vals, _ in children if len(vals) == len(heads) + 3 and vals[6] not in ("", None)), D(0))) if sec == "9" else ""
            status = "Source required / CA review" if any(vals[-1] == "Not populated — source required / CA review" for _, vals, _ in children) else "Imported — verify"
            parent = tv.insert("", "end", text=root_text, values=[title, *totals, cash_total, status], open=bool(find))
            for ref, vals, subrows in visible:
                row_values = vals if len(vals) == len(heads) + 3 else [*vals[:-1], "", vals[-1]]
                item = tv.insert(parent, "end", text=ref, values=[str(v) for v in row_values])
                tv.item(item, tags=("good",) if "Imported" in str(vals[-1]) else ("bad",))

        for sec, title in (("4", "Outward taxable supplies"), ("5", "Outward supplies without tax"),
                           ("6", "Input tax credit availed"), ("7", "ITC reversed / ineligible")):
            refs = [ref for ref in tables if ref.startswith(sec)]
            if sec == "6" and "6B" in tables:
                summary = tables.get("6A", dict.fromkeys(heads, D(0)))
            else:
                summary = {h: sum((tables[ref][h] for ref in refs), D(0)) for h in heads}
            parent_values = [title, *[str(summary[h]) if refs else "" for h in heads], "", approvals.get(sec, "CA review required")]
            parent_text = f"Table {sec}"
            parent_search = find and find in (parent_text + " " + " ".join(parent_values)).lower()
            children = []
            for ref in refs:
                vals = [LABEL.get(ref, ref), *[tables[ref][h] for h in heads], approvals.get(sec, "CA review required")]
                children.append((ref, vals, None))
                if sec == "6" and ref == "6B":
                    split_rows = core.table6b_split_rows(self.pid, tables[ref])
                    children[-1] = (ref, vals, split_rows)
            def contains(values): return not find or find in " ".join(map(str, values)).lower()
            visible = []
            for ref, vals, subrows in children:
                subvisible = [r for r in (subrows or []) if contains([ref, *r])]
                if not find or parent_search or contains([ref, *vals]) or subvisible:
                    visible.append((ref, vals, subvisible if find and not (parent_search or contains([ref, *vals])) else subrows))
            if find and not parent_search and not visible: continue
            parent = tv.insert("", "end", text=parent_text, values=parent_values, open=bool(find), tags=("summary",))
            if not visible:
                if not refs:
                    tv.insert(parent, "end", text="", values=["No figures available — import the relevant returns or ledgers."] + [""] * (len(heads) + 2))
                continue
            for ref, vals, subrows in visible:
                item = tv.insert(parent, "end", text=ref, values=[str(v) for v in vals[:-1]] + ["", str(vals[-1])], open=bool(find and subrows))
                text = " ".join(map(str, [ref, *vals]))
                tv.item(item, tags=("bad",) if re.search(r"DIFFERENCE|mismatch|Missing|review required", text, re.I) else ("good",) if "Exact match" in text else ())
                for sub in subrows or []:
                    subref, particulars, *amounts = sub
                    values = [particulars, *amounts, "", "Ledger estimate — CA review"]
                    tv.insert(item, "end", text=subref, values=[str(v) for v in values])

        # Later tables were previously omitted entirely. Keep their statutory
        # row structure visible, but leave unavailable figures blank (never 0).
        missing = "Not populated — source required / CA review"
        gstr2b_total, gstr2b_count = core.gstr2b_itc_total(self.pid)
        if gstr2b_total:
            gstr2b_total = {**gstr2b_total, "taxable": ""}
        payment_totals, payment_count = core.gstr3b_payments(self.pid)
        extra = {
            "8": ("Other ITC information", [
                ("8A", "ITC as per uploaded GSTR-2B — imported invoice estimate; verify completeness / eligibility", gstr2b_total),
                ("8B", "ITC as per Table 6B (GSTR-3B 4(A)(5))", ({**tables["6B"], "taxable": ""} if "6B" in tables else None)),
                ("8C", "Current-FY ITC first availed in next FY — next-FY GSTR-3B required", None),
                ("8D", "Difference (8A − 8B − 8C) — requires 8A and 8C", None),
                ("8E", "ITC available but not availed — CA determination required", None),
                ("8F", "ITC available but ineligible — CA determination required", None),
                ("8G", "IGST paid on import of goods — bill of entry / portal data required", None),
                ("8H", "IGST credit on import of goods as per Table 6E", ({**tables["6E"], "taxable": ""} if "6E" in tables else None)),
                ("8H1", "Import ITC first availed in next FY — next-FY GSTR-3B required", None),
                ("8I", "Difference for import ITC — source figures required", None),
                ("8J", "Import ITC available but not availed — source figures required", None),
                ("8K", "Total ITC lapsed — requires completed Table 8", None),
            ]),
            "9": ("Tax paid as per returns", [(f"9{letter}", f"{tax}: payable, cash paid and ITC utilisation — from uploaded GSTR-3B Table 6.1",
                   ({"taxable": payment_totals[head]["payable"], "igst": payment_totals[head]["itc_igst"],
                     "cgst": payment_totals[head]["itc_cgst"], "sgst": payment_totals[head]["itc_sgst"],
                     "cess": payment_totals[head]["itc_cess"], "cash_paid": payment_totals[head]["cash"]}
                    if payment_totals else None))
                  for letter, tax, head in zip("ABCD", ("IGST", "CGST", "SGST / UTGST", "Cess"), ("IGST", "CGST", "SGST", "CESS"))]),
            "10": ("Supplies / tax increased in next FY", [("10", "Increase in taxable value / tax — next-FY GSTR-1/IFF amendments through Nov 30 required", None)]),
            "11": ("Supplies / tax reduced in next FY", [("11", "Reduction in taxable value / tax — next-FY GSTR-1/IFF amendments through Nov 30 required", None)]),
            "12": ("ITC reversed in next FY", [("12", "Current-FY ITC reversed in next FY — next-FY GSTR-3B required", None)]),
            "13": ("ITC availed in next FY", [("13", "Current-FY ITC availed in next FY — next-FY GSTR-3B required", None)]),
            "14": ("Differential tax paid", [("14", "Tax paid on Tables 10 and 11 amendments — next-FY GSTR-3B required", None)]),
            "15": ("Refunds and demands", [(f"15{letter}", label, None) for letter, label in (
                ("A", "Total refund claimed"), ("B", "Total refund sanctioned"), ("C", "Total refund rejected"),
                ("D", "Total refund pending"), ("E", "Total demand of taxes"), ("F", "Total taxes paid against demand"),
                ("G", "Total demand pending recovery"))]),
            "16": ("Other information", [(f"16{letter}", label, None) for letter, label in (
                ("A", "Purchases from composition taxpayers"), ("B", "Deemed supply under section 143"),
                ("C", "Goods sent on approval but not returned"))]),
        }
        for sec, (title, rows) in extra.items():
            children = []
            for ref, label, data in rows:
                amounts = [data.get(h, "") for h in heads] if data else [""] * len(heads)
                if data and "cash_paid" in data:
                    status = f"Imported from {payment_count} GSTR-3B Table 6.1 row(s) — verify period coverage"
                    vals = [label, *amounts, data["cash_paid"], status]
                else:
                    status = ("Imported GSTR-2B estimate — verify period coverage / eligibility" if ref == "8A" else
                              "Imported summary — verify completeness") if data else missing
                    vals = [label, *amounts, status]
                children.append((ref, vals, None))
            add_extra_group(tv, sec, title, children, find)

        # Table 17 is populated from classified sales-register HSN rows where
        # present; missing HSN records remain visible in CA Review.
        hsn_rows = []
        for (hsn, uqc, rate), vals in core.hsn(self.pid).items():
            label = f"HSN {hsn} | UQC {uqc or 'missing'} | rate {rate or 'missing'}% | quantity {vals['qty']}"
            hsn_rows.append((f"17:{hsn}:{uqc}:{rate}", [label, *[vals[h] for h in heads], "Imported from sales ledger — verify"], None))
        if not hsn_rows:
            hsn_rows = [("17", ["Outward HSN summary — GSTR-1 Table 12 / sales HSN data required", *[""] * len(heads), missing], None)]
        add_extra_group(tv, "17", "HSN-wise outward supplies", hsn_rows, find)
        add_extra_group(tv, "18", "HSN-wise inward supplies", [("18", [
            "Optional inward HSN summary — purchase lines need HSN, UQC, quantity and taxable/tax values",
            *[""] * len(heads), missing], None)], find)

    def drill(self, event):
        tv = self.trees["GSTR-9 Tables"]; item = tv.identify_row(event.y)
        if not item: return
        ref = str(tv.item(item)["text"])
        if ref.startswith("Table "): return
        if ref.startswith("6B."):
            return
        if re.match(r"^(?:8[A-K]|8H1|9[A-D]|1[0-8])(?::|$)", ref):
            return  # supplemental/manual rows have no invoice-level source map
        w = tk.Toplevel(self); w.title(f"Source of {ref}"); w.geometry("1000x400")
        box = tk.Text(w, wrap="none"); box.pack(fill="both", expand=True)
        for r in self.core.mapped(self.pid):
            if r["ref"] == ref or ref in ("6A", "6A2") and r["ref"].startswith("6") and not (ref == "6A2" and r["ref"] == "6A1"):
                box.insert("end", f"{r['file']} | {r['sheet']} | row {r['row']} | {r['number']} | {r['date']} | {r['gstin']} | "
                           + " | ".join(f"{h.upper()} {r[h]}" for h in HEADS) + "\n")
        box["state"] = "disabled"

if __name__ == "__main__":
    App().mainloop()
