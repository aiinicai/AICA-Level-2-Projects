"""Validation layer: deterministic checks for invoices and bank statements.
Each issue: {field, level: error|warn|info, code, msg}."""
import re
import datetime as dt

from .gst import check_gstin, pan_of, valid_pan, state_code, state_name
from .utils import norm_inv, r2

STD_RATES = [0, 0.1, 0.25, 1, 1.5, 3, 5, 6, 7.5, 12, 14, 18, 28, 40]
BLOCKED = re.compile(r"food|beverage|catering|restaurant|canteen|outdoor\s*cater|health\s*club|gym|"
                     r"beauty|cosmetic|club\s*member|membership|life\s*insurance|health\s*insurance|"
                     r"motor\s*vehicle|rent[\s\-]*a[\s\-]*cab|cab\s*hire|gift|personal|travel\s*benefit|"
                     r"leave\s*travel|works\s*contract|construction", re.I)
TDS_HINTS = [
    (re.compile(r"professional|consult|legal|audit|advis|technical\s*serv|royalt", re.I), "194J (professional/technical fees)"),
    (re.compile(r"contract|labou?r|job\s*work|transport|freight|courier|repair|maintenance|advertis|catering", re.I),
     "194C (contractor/transport)"),
    (re.compile(r"\brent\b|lease|hire\s*charges", re.I), "194I (rent)"),
    (re.compile(r"\bcommission\b|\bbrokerage\b", re.I), "194H (commission/brokerage)"),
]


def _i(field, level, code, msg):
    return {"field": field, "level": level, "code": code, "msg": msg}


def status_of(issues):
    if any(i["level"] == "error" for i in issues):
        return "error"
    if any(i["level"] == "warn" for i in issues):
        return "warn"
    return "ok"


def validate_invoice(inv, settings, db=None, doc_id=None):
    iss = []
    num = lambda k: float(inv.get(k) or 0)
    sg, bg = (inv.get("supplier_gstin") or "").upper(), (inv.get("buyer_gstin") or "").upper()

    # --- identity
    if not inv.get("supplier_name"):
        iss.append(_i("supplier_name", "warn", "NO_SUPPLIER", "Supplier name not found"))
    if not sg:
        iss.append(_i("supplier_gstin", "warn", "NO_GSTIN",
                      "Supplier GSTIN missing (unregistered supplier / bill of supply? ITC not available if so)"))
    else:
        ok, why = check_gstin(sg)
        if not ok:
            iss.append(_i("supplier_gstin", "error", "BAD_GSTIN", f"Supplier GSTIN {sg}: {why}"))
        elif inv.get("supplier_pan") and inv["supplier_pan"] != pan_of(sg):
            iss.append(_i("supplier_pan", "error", "PAN_MISMATCH", "Supplier PAN does not match the PAN inside GSTIN"))
    if bg:
        ok, why = check_gstin(bg)
        if not ok:
            iss.append(_i("buyer_gstin", "error", "BAD_GSTIN", f"Buyer GSTIN {bg}: {why}"))
    cg = (settings.get("gstin") or "").upper()
    if cg and bg and bg != cg:
        iss.append(_i("buyer_gstin", "warn", "BUYER_MISMATCH",
                      f"Invoice is addressed to {bg}, not this client's GSTIN {cg} - ITC may not be claimable"))
    if cg and not bg:
        iss.append(_i("buyer_gstin", "warn", "NO_BUYER_GSTIN", "Client GSTIN not found on invoice"))

    # --- invoice no / date
    no = inv.get("invoice_no") or ""
    if not no:
        iss.append(_i("invoice_no", "error", "NO_INVNO", "Invoice number missing"))
    else:
        if len(no) > 16:
            iss.append(_i("invoice_no", "warn", "INVNO_LEN", "Invoice number longer than 16 characters (GST rule)"))
        if re.search(r"[^A-Za-z0-9/\-]", no):
            iss.append(_i("invoice_no", "warn", "INVNO_CHARS", "Invoice number has characters other than letters, digits, / and -"))
    d = inv.get("invoice_date")
    if not d:
        iss.append(_i("invoice_date", "error", "NO_DATE", "Invoice date missing or unreadable"))
    else:
        try:
            dd = dt.date.fromisoformat(d)
            if dd > dt.date.today():
                iss.append(_i("invoice_date", "warn", "FUTURE_DATE", "Invoice date is in the future"))
            fs, fe = settings.get("fy_start"), settings.get("fy_end")
            if fs and fe and not (fs <= d <= fe):
                iss.append(_i("invoice_date", "warn", "OUT_OF_FY", f"Date is outside the working financial year {fs} to {fe}"))
        except ValueError:
            iss.append(_i("invoice_date", "error", "BAD_DATE", "Invalid date"))

    # --- amounts
    total, taxable = inv.get("total"), inv.get("taxable_value")
    cgst, sgst, igst, cess, rnd = num("cgst"), num("sgst"), num("igst"), num("cess"), num("round_off")
    if total in (None, 0):
        iss.append(_i("total", "error", "NO_TOTAL", "Invoice total missing"))
    elif taxable is None:
        iss.append(_i("taxable_value", "warn", "NO_TAXABLE", "Taxable value missing"))
    else:
        calc = r2(float(taxable) + cgst + sgst + igst + cess + rnd + num("tcs"))
        diff = abs(calc - float(total))
        if diff > 1.0:
            iss.append(_i("total", "error", "TOTAL_MISMATCH",
                          f"Taxable {taxable:,.2f} + taxes {cgst + sgst + igst + cess:,.2f} + round-off {rnd:,.2f} "
                          f"= {calc:,.2f}, but invoice total is {float(total):,.2f} (diff {diff:,.2f})"))
        elif diff > 0.011:
            iss.append(_i("total", "info", "ROUNDING", f"Difference of {diff:.2f} treated as rounding"))
    lines = inv.get("lines") or []
    if lines and taxable is not None:
        s = sum(float(l.get("taxable") or 0) for l in lines)
        if abs(s - float(taxable)) > 1.0:
            iss.append(_i("lines", "warn", "LINES_SUM",
                          f"Line items add to {s:,.2f} but taxable value is {float(taxable):,.2f}"))

    # --- tax type and rates
    ss, pos = state_code(sg), inv.get("place_of_supply") or state_code(bg)
    taxes = cgst + sgst + igst
    if abs(cgst - sgst) > 1.0:
        iss.append(_i("cgst", "error", "CGST_SGST_DIFF", f"CGST ({cgst:,.2f}) and SGST ({sgst:,.2f}) must be equal"))
    if ss and pos:
        if ss == pos and igst > 0:
            iss.append(_i("igst", "error", "WRONG_TAX_TYPE",
                          f"Supplier and place of supply are both {state_name(ss)} - should be CGST+SGST, not IGST"))
        if ss != pos and (cgst > 0 or sgst > 0):
            iss.append(_i("cgst", "error", "WRONG_TAX_TYPE",
                          f"Supplier in {state_name(ss)}, supply to {state_name(pos)} - should be IGST, not CGST+SGST"))
    elif sg and not pos:
        iss.append(_i("place_of_supply", "warn", "NO_POS", "Place of supply not found, tax type could not be checked"))
    if sg and taxes == 0 and taxable:
        iss.append(_i("igst", "warn", "NO_TAX", "No GST charged although supplier has a GSTIN (nil-rated/exempt?)"))
    if taxable and taxes > 0:
        rate = taxes / float(taxable) * 100
        if min(abs(rate - r) for r in STD_RATES) > 0.35:
            iss.append(_i("taxable_value", "warn", "ODD_RATE",
                          f"Effective GST rate {rate:.2f}% is not a standard slab (items may have mixed rates)"))
    for ln in lines:
        gr = ln.get("gst_rate")
        if gr is not None and min(abs(gr - r) for r in STD_RATES) > 0.01:
            iss.append(_i("lines", "warn", "ODD_LINE_RATE", f"Line '{str(ln.get('desc'))[:30]}' has unusual GST rate {gr}%"))

    # --- confidence
    for k, c in (inv.get("conf") or {}).items():
        if c is not None and c < 0.6 and inv.get(k) not in (None, "", 0):
            iss.append(_i(k, "warn", "LOW_CONF", f"Low-confidence read for '{k}' - please verify"))

    # --- QR cross-check
    q = inv.get("qr")
    if q:
        if q.get("invoice_no") and norm_inv(q["invoice_no"]) != norm_inv(no):
            iss.append(_i("invoice_no", "warn", "QR_MISMATCH", f"e-invoice QR says invoice no. is {q['invoice_no']}"))
        if q.get("total") and total and abs(q["total"] - float(total)) > 1:
            iss.append(_i("total", "warn", "QR_MISMATCH", f"e-invoice QR says total is {q['total']:,.2f}"))
        if q.get("supplier_gstin") and q["supplier_gstin"] != sg:
            iss.append(_i("supplier_gstin", "warn", "QR_MISMATCH", f"e-invoice QR says supplier GSTIN is {q['supplier_gstin']}"))

    # --- duplicates
    if db is not None and no:
        for other in db.find_duplicate_invoices(sg, no, exclude_id=doc_id):
            iss.append(_i("invoice_no", "error", "DUPLICATE",
                          f"Possible duplicate of '{other['name']}' (same supplier GSTIN and invoice no.)"))
    # --- hints
    blob = " ".join(str(l.get("desc", "")) for l in lines) or inv.get("_text_sample", "")
    if BLOCKED.search(blob):
        iss.append(_i("lines", "info", "ITC_17_5", "Check ITC eligibility - description suggests possible blocked credit u/s 17(5)"))
    for rx, sec in TDS_HINTS:
        if rx.search(blob):
            iss.append(_i("lines", "info", "TDS_HINT", f"Check TDS applicability: {sec}"))
            break
    return iss


def validate_bank(stmt, settings=None):
    iss = []
    tx = stmt.get("txns") or []
    if not tx:
        return [_i("txns", "error", "NO_TXNS", "No transactions could be read from this statement")]
    op, cl = stmt.get("opening"), stmt.get("closing")
    deb = sum(float(t.get("debit") or 0) for t in tx)
    cre = sum(float(t.get("credit") or 0) for t in tx)
    if op is not None and cl is not None:
        calc = r2(op + cre - deb)
        if abs(calc - cl) > 0.01:
            iss.append(_i("closing", "error", "BAL_MISMATCH",
                          f"Opening {op:,.2f} + credits {cre:,.2f} - debits {deb:,.2f} = {calc:,.2f}, "
                          f"but closing balance is {cl:,.2f} (diff {calc - cl:,.2f}) - a page or a row may be missing/mis-read"))
    else:
        iss.append(_i("opening", "warn", "NO_BALANCE", "Opening/closing balance not found - cannot prove completeness"))
    prev, bad = op, []
    for n, t in enumerate(tx, 1):
        b = t.get("balance")
        d, c = float(t.get("debit") or 0), float(t.get("credit") or 0)
        if d and c:
            iss.append(_i("txns", "error", "BOTH_DR_CR", f"Row {n}: both debit and credit are filled"))
        if not d and not c:
            iss.append(_i("txns", "error", "NO_AMOUNT", f"Row {n}: no amount"))
        if not t.get("date"):
            iss.append(_i("txns", "error", "NO_DATE", f"Row {n}: date missing or unreadable"))
        if b is not None and prev is not None and abs(r2(prev + c - d) - b) > 0.01:
            bad.append(n)
        if b is not None:
            prev = b
    if bad:
        iss.append(_i("txns", "error", "ROW_BALANCE",
                      f"Running balance breaks at row(s): {', '.join(map(str, bad[:12]))}{'...' if len(bad) > 12 else ''}"))
    dates = [t["date"] for t in tx if t.get("date")]
    if dates and dates != sorted(dates):
        iss.append(_i("txns", "info", "DATE_ORDER", "Transactions are not in date order (reverse-sorted statement?)"))
    if settings and dates:
        fs, fe = settings.get("fy_start"), settings.get("fy_end")
        if fs and fe and (min(dates) < fs or max(dates) > fe):
            iss.append(_i("txns", "warn", "OUT_OF_FY", f"Some dates fall outside the working financial year {fs} to {fe}"))
    un = sum(1 for t in tx if not t.get("ledger"))
    if un:
        iss.append(_i("txns", "warn", "UNMAPPED", f"{un} transaction(s) have no ledger yet"))
    return iss
