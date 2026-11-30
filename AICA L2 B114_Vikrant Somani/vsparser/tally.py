"""Tally Prime connector: sync ledgers over Tally's XML/HTTP port, build import XML, post vouchers."""
import re
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from .gst import state_name, state_code
from .utils import r2


# ------------------------------------------------------------------ low-level
def _clean(b):
    if isinstance(b, bytes):
        for enc in ("utf-8", "utf-16"):
            try:
                s = b.decode(enc)
                break
            except UnicodeDecodeError:
                s = None
        if s is None:
            s = b.decode("latin-1")
    else:
        s = b
    s = re.sub(r"&#(?:[0-8]|1[1-2]|1[4-9]|2[0-9]|3[01]);", "", s)
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s)


def _post(host, port, xml, timeout=60):
    import requests
    r = requests.post(f"http://{host}:{port}", data=xml.encode("utf-8"), timeout=timeout,
                      headers={"Content-Type": "text/xml; charset=utf-8"})
    return _clean(r.content)


def _collection_request(coll_id, ctype, fetch, company=""):
    comp = f"<SVCURRENTCOMPANY>{escape(company)}</SVCURRENTCOMPANY>" if company else ""
    return (f"<ENVELOPE><HEADER><VERSION>1</VERSION><TALLYREQUEST>Export</TALLYREQUEST><TYPE>Collection</TYPE>"
            f"<ID>{coll_id}</ID></HEADER><BODY><DESC><STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>"
            f"{comp}</STATICVARIABLES><TDL><TDLMESSAGE><COLLECTION NAME=\"{coll_id}\" ISMODIFY=\"No\">"
            f"<TYPE>{ctype}</TYPE><FETCH>{fetch}</FETCH></COLLECTION></TDLMESSAGE></TDL></DESC></BODY></ENVELOPE>")


def fetch_companies(host="localhost", port=9000):
    xml = _post(host, port, _collection_request("VSCompanies", "Company", "Name"))
    root = ET.fromstring(xml)
    names = []
    for el in root.iter("COMPANY"):
        n = el.attrib.get("NAME") or (el.findtext("NAME") or "")
        if n:
            names.append(n)
    return names


def parse_ledger_xml(xml):
    root = ET.fromstring(_clean(xml))
    rows = []
    for el in root.iter("LEDGER"):
        name = el.attrib.get("NAME") or el.findtext("NAME") or ""
        if not name:
            nl = el.find("LANGUAGENAME.LIST/NAME.LIST/NAME")
            name = nl.text if nl is not None else ""
        if not name:
            continue
        alias = ""
        names = [n.text for n in el.findall(".//NAME.LIST/NAME") if n.text]
        if len(names) > 1:
            alias = names[1]
        gst = (el.findtext("PARTYGSTIN") or el.findtext(".//GSTIN") or "").strip().upper()
        rows.append({"name": name.strip(), "parent": (el.findtext("PARENT") or "").strip(),
                     "gstin": gst, "state": (el.findtext("LEDSTATENAME") or "").strip(),
                     "reg_type": (el.findtext("GSTREGISTRATIONTYPE") or "").strip(), "alias": alias.strip()})
    return rows


def fetch_ledgers(host="localhost", port=9000, company=""):
    xml = _post(host, port, _collection_request(
        "VSLedgers", "Ledger", "Name,Parent,PartyGSTIN,LedStateName,GSTRegistrationType,Alias", company))
    return parse_ledger_xml(xml)


def load_ledger_file(path):
    """Fallback: ledger list exported from Tally as XML, or CSV/XLSX with Name/Parent/GSTIN columns."""
    import csv
    import os
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xml":
        with open(path, "rb") as f:
            return parse_ledger_xml(f.read())
    if ext == ".xlsx":
        import openpyxl
        ws = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
        grid = [["" if c is None else str(c) for c in r] for r in ws.iter_rows(values_only=True)]
    else:
        with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
            grid = list(csv.reader(f))
    hi = next((i for i, r in enumerate(grid) if any(re.search(r"name|particulars|ledger", c, re.I) for c in r)), 0)
    hdr = [c.strip().lower() for c in grid[hi]]

    def col(*keys):
        for i, h in enumerate(hdr):
            if any(k in h for k in keys):
                return i
        return None
    cn, cp, cg = col("name", "particulars", "ledger"), col("parent", "group Under".lower(), "group"), col("gstin", "gst")
    out = []
    for r in grid[hi + 1:]:
        if cn is None or cn >= len(r) or not r[cn].strip():
            continue
        out.append({"name": r[cn].strip(), "parent": r[cp].strip() if cp is not None and cp < len(r) else "",
                    "gstin": r[cg].strip().upper() if cg is not None and cg < len(r) else "",
                    "state": "", "reg_type": "", "alias": ""})
    return out


# ------------------------------------------------------------------ builders
def _d(iso):
    return (iso or "").replace("-", "")


def _amt(x):
    return f"{float(x):.2f}"


def _entry(ledger, amount, extra=""):
    """amount > 0 = credit, < 0 = debit (Tally XML convention)."""
    deemed = "No" if amount > 0 else "Yes"
    return (f"<ALLLEDGERENTRIES.LIST><LEDGERNAME>{escape(ledger)}</LEDGERNAME>"
            f"<ISDEEMEDPOSITIVE>{deemed}</ISDEEMEDPOSITIVE><AMOUNT>{_amt(amount)}</AMOUNT>{extra}</ALLLEDGERENTRIES.LIST>")


def gst_ledger_name(template, taxable, amount):
    if "{rate}" in template and taxable:
        return template.replace("{rate}", f"{amount / taxable * 100:g}")
    return template


def purchase_voucher(inv, s):
    """-> (xml, roles) ; roles = [(ledger, role)] for existence checks."""
    taxable = float(inv.get("taxable_value") or 0)
    total = float(inv.get("total") or 0)
    cg, sg, ig, ce = (float(inv.get(k) or 0) for k in ("cgst", "sgst", "igst", "cess"))
    party, pur = inv.get("party_ledger") or inv.get("supplier_name"), inv.get("purchase_ledger") or s["purchase_ledger"]
    ents, roles = [], []
    bill = (f"<BILLALLOCATIONS.LIST><NAME>{escape(inv['invoice_no'])}</NAME><BILLTYPE>New Ref</BILLTYPE>"
            f"<AMOUNT>{_amt(total)}</AMOUNT></BILLALLOCATIONS.LIST>")
    ents.append(_entry(party, total, bill))
    roles.append((party, "party"))
    ents.append(_entry(pur, -taxable))
    roles.append((pur, "purchase"))
    for amt, tmpl in ((cg, s["cgst_ledger"]), (sg, s["sgst_ledger"]), (ig, s["igst_ledger"]), (ce, s["cess_ledger"])):
        if amt:
            nm = gst_ledger_name(tmpl, taxable, amt)
            ents.append(_entry(nm, -amt))
            roles.append((nm, "gst"))
    rnd = r2(total - taxable - cg - sg - ig - ce)
    if abs(rnd) >= 0.01:
        ents.append(_entry(s["roundoff_ledger"], -rnd))
        roles.append((s["roundoff_ledger"], "roundoff"))
    pos = state_name(inv.get("place_of_supply") or state_code(inv.get("buyer_gstin") or ""))
    num = inv["invoice_no"] if s.get("voucher_number_mode") == "invoice" else ""
    xml = ("<TALLYMESSAGE xmlns:UDF=\"TallyUDF\"><VOUCHER VCHTYPE=\"Purchase\" ACTION=\"Create\" "
           "OBJVIEW=\"Accounting Voucher View\">"
           f"<DATE>{_d(inv['invoice_date'])}</DATE><EFFECTIVEDATE>{_d(inv['invoice_date'])}</EFFECTIVEDATE>"
           f"<VOUCHERTYPENAME>Purchase</VOUCHERTYPENAME>"
           + (f"<VOUCHERNUMBER>{escape(num)}</VOUCHERNUMBER>" if num else "")
           + f"<REFERENCE>{escape(inv['invoice_no'])}</REFERENCE><REFERENCEDATE>{_d(inv['invoice_date'])}</REFERENCEDATE>"
           f"<PARTYLEDGERNAME>{escape(party)}</PARTYLEDGERNAME><PARTYGSTIN>{escape(inv.get('supplier_gstin') or '')}</PARTYGSTIN>"
           + (f"<PLACEOFSUPPLY>{escape(pos)}</PLACEOFSUPPLY>" if pos else "")
           + f"<NARRATION>{escape('Purchase from ' + str(inv.get('supplier_name') or '') + ' Inv ' + inv['invoice_no'])}</NARRATION>"
           + "".join(ents) + "</VOUCHER></TALLYMESSAGE>")
    return xml, roles


def bank_voucher(txn, bank_ledger):
    amt = float(txn.get("debit") or txn.get("credit") or 0)
    is_debit = bool(txn.get("debit"))
    vt = txn.get("vtype") or ("Payment" if is_debit else "Receipt")
    counter = txn["ledger"]
    narr = " ".join(x for x in [txn.get("ref") and f"Ref {txn['ref']}", txn.get("narration")] if x)[:240]
    if is_debit:   # money leaves bank: counter debited, bank credited
        ents = _entry(counter, -amt) + _entry(bank_ledger, amt)
    else:
        ents = _entry(bank_ledger, -amt) + _entry(counter, amt)
    xml = ("<TALLYMESSAGE xmlns:UDF=\"TallyUDF\"><VOUCHER VCHTYPE=\"%s\" ACTION=\"Create\" OBJVIEW=\"Accounting Voucher View\">"
           f"<DATE>{_d(txn['date'])}</DATE><VOUCHERTYPENAME>%s</VOUCHERTYPENAME>"
           f"<NARRATION>{escape(narr)}</NARRATION>{ents}</VOUCHER></TALLYMESSAGE>") % (vt, vt)
    return xml, [(counter, "bank_counter_" + ("payment" if is_debit else "receipt")), (bank_ledger, "bank")]


def ledger_master(name, parent, gstin="", state=""):
    gst = ""
    if gstin:
        gst = (f"<PARTYGSTIN>{escape(gstin)}</PARTYGSTIN><GSTREGISTRATIONTYPE>Regular</GSTREGISTRATIONTYPE>"
               f"<LEDGSTREGDETAILS.LIST><APPLICABLEFROM>20170701</APPLICABLEFROM>"
               f"<GSTREGISTRATIONTYPE>Regular</GSTREGISTRATIONTYPE><GSTIN>{escape(gstin)}</GSTIN></LEDGSTREGDETAILS.LIST>")
        if state:
            gst += f"<LEDSTATENAME>{escape(state)}</LEDSTATENAME>"
    duty = ""
    low = name.lower()
    if parent == "Duties & Taxes":
        head = ("Central Tax" if "cgst" in low else "State Tax" if "sgst" in low else
                "Integrated Tax" if "igst" in low else "Cess" if "cess" in low else "")
        if head:
            duty = f"<TAXTYPE>GST</TAXTYPE><GSTDUTYHEAD>{head}</GSTDUTYHEAD>"
        else:
            duty = ""
    bw = "Yes" if parent in ("Sundry Creditors", "Sundry Debtors") else "No"
    return (f"<TALLYMESSAGE xmlns:UDF=\"TallyUDF\"><LEDGER NAME=\"{escape(name)}\" ACTION=\"Create\">"
            f"<NAME.LIST><NAME>{escape(name)}</NAME></NAME.LIST><PARENT>{escape(parent)}</PARENT>"
            f"<ISBILLWISEON>{bw}</ISBILLWISEON>{duty}{gst}</LEDGER></TALLYMESSAGE>")


def envelope(report, company, messages):
    comp = f"<SVCURRENTCOMPANY>{escape(company)}</SVCURRENTCOMPANY>" if company else ""
    return ("<ENVELOPE><HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER><BODY><IMPORTDATA><REQUESTDESC>"
            f"<REPORTNAME>{report}</REPORTNAME><STATICVARIABLES>{comp}</STATICVARIABLES></REQUESTDESC>"
            f"<REQUESTDATA>{''.join(messages)}</REQUESTDATA></IMPORTDATA></BODY></ENVELOPE>")


def parent_for(role, name, s):
    n = name.lower()
    if n == s.get("bank_charges_ledger", "").lower() or n == s.get("roundoff_ledger", "").lower():
        return "Indirect Expenses"
    if n == s.get("interest_ledger", "").lower():
        return "Indirect Incomes"
    if n == s.get("cash_ledger", "").lower():
        return "Cash-in-Hand"
    if n == s.get("suspense_ledger", "").lower():
        return "Suspense A/c"
    return {"party": s.get("new_party_group", "Sundry Creditors"), "purchase": "Purchase Accounts",
            "gst": "Duties & Taxes", "roundoff": "Indirect Expenses", "bank": "Bank Accounts",
            "bank_counter_payment": "Sundry Creditors", "bank_counter_receipt": "Sundry Debtors"}.get(role, "Suspense A/c")


def build_export(docs, s, mapper):
    """docs = approved doc dicts. -> {masters_xml, vouchers_xml, n_vouchers, new_ledgers, skipped:[(name, why)]}"""
    msgs, need, skipped, n = [], {}, [], 0
    for d in docs:
        data = d["data"]
        try:
            if d["kind"] == "invoice":
                data = dict(data)
                if not data.get("party_ledger"):
                    if s.get("create_missing_ledgers") and data.get("supplier_name"):
                        data["party_ledger"] = data["supplier_name"].strip()    # will be created as a new party
                    else:
                        skipped.append((d["name"], "no supplier ledger chosen"))
                        continue
                xml, roles = purchase_voucher(data, s)
                msgs.append((d, xml, roles, data))
                n += 1
            else:
                bank = data.get("bank_ledger") or mapper.bank_ledger(data.get("account_no", ""))
                if not bank:
                    skipped.append((d["name"], "no bank ledger set for this account"))
                    continue
                miss = 0
                for t in data["txns"]:
                    if not t.get("ledger"):
                        if s.get("unmapped_to_suspense") and s.get("suspense_ledger"):
                            t = {**t, "ledger": s["suspense_ledger"]}
                        else:
                            miss += 1
                            continue
                    xml, roles = bank_voucher(t, bank)
                    msgs.append((d, xml, roles, t))
                    n += 1
                if miss:
                    skipped.append((d["name"], f"{miss} transaction(s) without ledger were left out"))
        except Exception as e:
            skipped.append((d["name"], f"could not build voucher: {e}"))
    final, masters = [], []
    blocked = set()
    for d, xml, roles, src in msgs:
        absent = [(nm, rl) for nm, rl in roles if not mapper.exists(nm)]
        if absent and not s.get("create_missing_ledgers"):
            blocked.add(d["name"])
            skipped.append((d["name"], "ledger not in Tally: " + ", ".join(sorted({a for a, _ in absent}))
                            + " (tick 'create missing ledgers' or fix the mapping)"))
            continue
        for nm, rl in absent:
            if nm not in need:
                need[nm] = rl
                gstin = src.get("supplier_gstin", "") if rl == "party" else ""
                st = state_name(state_code(gstin)) if gstin else ""
                masters.append(ledger_master(nm, parent_for(rl, nm, s), gstin, st))
        final.append(xml)
    comp = s.get("tally_company", "")
    return {"masters_xml": envelope("All Masters", comp, masters) if masters else "",
            "vouchers_xml": envelope("Vouchers", comp, final) if final else "",
            "n_vouchers": len(final), "new_ledgers": sorted(need), "skipped": skipped}


def post_xml(xml, host="localhost", port=9000):
    resp = _post(host, port, xml, timeout=300)
    def g(tag):
        m = re.search(rf"<{tag}>(\d+)</{tag}>", resp)
        return int(m.group(1)) if m else 0
    errs = re.findall(r"<LINEERROR>(.*?)</LINEERROR>", resp, re.S)
    return {"created": g("CREATED"), "altered": g("ALTERED"), "errors": g("ERRORS"),
            "line_errors": [e.strip() for e in errs][:20], "raw": resp[:2000]}
