"""
Tally XML builders (accounting-invoice mode).  Capstone / demo edition.

These functions only BUILD XML text.  The demo never sends anything to Tally;
the XML is written to out/vouchers/ so it can be inspected.
Sign convention in Tally XML: debit = negative, credit = positive.
"""
from xml.sax.saxutils import escape

STATES = {
    '01': 'Jammu and Kashmir', '02': 'Himachal Pradesh', '03': 'Punjab', '04': 'Chandigarh', '05': 'Uttarakhand',
    '06': 'Haryana', '07': 'Delhi', '08': 'Rajasthan', '09': 'Uttar Pradesh', '10': 'Bihar', '11': 'Sikkim',
    '12': 'Arunachal Pradesh', '13': 'Nagaland', '14': 'Manipur', '15': 'Mizoram', '16': 'Tripura', '17': 'Meghalaya',
    '18': 'Assam', '19': 'West Bengal', '20': 'Jharkhand', '21': 'Odisha', '22': 'Chhattisgarh', '23': 'Madhya Pradesh',
    '24': 'Gujarat', '27': 'Maharashtra', '29': 'Karnataka', '30': 'Goa', '32': 'Kerala', '33': 'Tamil Nadu',
    '36': 'Telangana', '37': 'Andhra Pradesh',
}


def esc(s):
    return escape(str(s), {'"': "&quot;"})


def state_of(gstin):
    return STATES.get((gstin or "")[:2], "")


def f2(x):
    return f"{x:.2f}"


def rate_key(r):
    return f"{r:g}"


def purchase_ledger_for(item, cfg):
    inter = item["igst"] > 0
    maps = cfg["purchase_ledgers_interstate"] if inter and cfg.get("purchase_ledgers_interstate") else cfg["purchase_ledgers"]
    return maps.get(rate_key(item["rate"]))


def lines_for(doc, cfg):
    """Debit lines of an invoice: {ledger: amount} (purchase ledger by GST rate + tax ledgers)."""
    led = cfg["tax_ledgers"]
    agg = {}

    def add(l, a):
        if a:
            agg[l] = round(agg.get(l, 0) + a, 2)
    for it in doc["items"]:
        add(purchase_ledger_for(it, cfg), it["txval"])
    for k in ("igst", "cgst", "sgst", "cess"):
        add(led[k], round(sum(it[k] for it in doc["items"]), 2))
    return agg


def voucher_xml(doc, cfg):
    """Purchase voucher (supplier invoice / debit note) or Debit Note voucher (supplier credit note)."""
    is_note = doc["kind"] == "CN"
    vtype = cfg["debit_note_voucher_type"] if is_note else cfg["voucher_type"]
    d = doc["vch_date"].strftime("%Y%m%d")
    party = esc(doc["party"])
    total = round(doc["value"], 2)
    lines = lines_for(doc, cfg)
    ro = round(total - sum(lines.values()), 2)
    if ro:
        lines[cfg["round_off_ledger"]] = round(lines.get(cfg["round_off_ledger"], 0) + ro, 2)
    sign = -1 if is_note else 1
    narr = cfg.get("narration", "").format(
        type={"INV": "Inv", "CN": "Credit Note", "DN": "Debit Note"}[doc["kind"]], number=doc["number"],
        date=doc["date"].strftime("%d-%m-%Y") if doc["date"] else "")
    ref = esc(doc["number"])
    rd = doc["date"].strftime("%Y%m%d") if doc["date"] else d
    x = [f'<VOUCHER VCHTYPE="{esc(vtype)}" ACTION="Create" OBJVIEW="Invoice Voucher View">',
         f"<DATE>{d}</DATE><VOUCHERTYPENAME>{esc(vtype)}</VOUCHERTYPENAME>",
         f"<REFERENCE>{ref}</REFERENCE><REFERENCEDATE>{rd}</REFERENCEDATE><NARRATION>{esc(narr)}</NARRATION>",
         f"<PARTYNAME>{party}</PARTYNAME><PARTYLEDGERNAME>{party}</PARTYLEDGERNAME>",
         f"<PARTYGSTIN>{esc(doc['gstin'])}</PARTYGSTIN><GSTREGISTRATIONTYPE>Regular</GSTREGISTRATIONTYPE>",
         f"<PLACEOFSUPPLY>{esc(cfg.get('company_state') or state_of(doc['gstin']))}</PLACEOFSUPPLY>",
         "<ISINVOICE>Yes</ISINVOICE><VCHENTRYMODE>Accounting Invoice</VCHENTRYMODE>"]
    pamt = sign * total
    x.append(f"<LEDGERENTRIES.LIST><LEDGERNAME>{party}</LEDGERNAME>"
             f"<ISDEEMEDPOSITIVE>{'Yes' if pamt < 0 else 'No'}</ISDEEMEDPOSITIVE><ISPARTYLEDGER>Yes</ISPARTYLEDGER>"
             f"<AMOUNT>{f2(pamt)}</AMOUNT>"
             f"<BILLALLOCATIONS.LIST><NAME>{ref}</NAME><BILLTYPE>New Ref</BILLTYPE><AMOUNT>{f2(pamt)}</AMOUNT>"
             "</BILLALLOCATIONS.LIST></LEDGERENTRIES.LIST>")
    for l, a in lines.items():
        amt = -sign * a
        x.append(f"<LEDGERENTRIES.LIST><LEDGERNAME>{esc(l)}</LEDGERNAME>"
                 f"<ISDEEMEDPOSITIVE>{'Yes' if amt < 0 else 'No'}</ISDEEMEDPOSITIVE>"
                 f"<AMOUNT>{f2(amt)}</AMOUNT></LEDGERENTRIES.LIST>")
    x.append("</VOUCHER>")
    return "".join(x), ro
