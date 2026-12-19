"""Reads the manpower supplier's documents (agreement / PO, service entry note, invoice, labour licence, PF / ESIC / PT challans)
and turns them into the values the Manpower screen needs. Pure Python; text comes from scan.extract_text (PDF text, or OCR for photos).
Everything it reads is a suggestion: the screen shows what was read and the auditor can correct it."""
import re, os, datetime as dt
from core import pdate, num, inr
import scan, manpower

MONTHS = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"])}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})
KINDS = {"po": "Agreement / purchase order", "ses": "Service entry note", "inv": "Invoice", "lic": "Labour licence", "pf": "PF challan", "esic": "ESIC challan", "pt": "Professional tax challan", "other": "Other document"}
BASE_CATS = ["Highly skilled", "Semi-skilled", "Semi skilled", "Unskilled", "Skilled", "Supervisor", "Helper", "Driver", "Security guard", "Housekeeping", "Electrician", "Operator"]

def _flat(t): return re.sub(r"\s+", " ", (t or "").replace("\u00a0", " ")).strip()
def _dmy(s):
    d = pdate(s); return d.strftime("%d-%m-%Y") if d else ""
def _amt(s): return num(str(s).replace(",", ""))
_N = r"([\d,]+(?:\.\d{1,2})?)"
_D = r"(\d{1,2}[-/.]\d{1,2}[-/.]\d{4})"

def _cat_re(names):
    alts = "|".join(re.escape(n).replace(r"\ ", r"[\s-]?") for n in sorted(set(names), key=len, reverse=True))
    return r"(?<![\w-])(" + alts + r")(?![\w])"

def classify(text, filename=""):
    t = _flat(text).lower(); f = filename.lower(); head = t[:260]
    # 1. what the document calls itself at the top
    if "agreement for" in head or "purchase order" in head or "work order" in head or "contract labour agreement" in head: return "po"
    if "service entry" in head or "service receipt" in head or "work completion" in head: return "ses"
    if "labour licence" in head or "labour license" in head or "contractor's licence" in head: return "lic"
    if "epfo" in head or "ecr challan" in head or "provident fund" in head and "challan" in head: return "pf"
    if "esic" in head and ("challan" in head or "contribution" in head): return "esic"
    if "professional tax" in head: return "pt"
    if "tax invoice" in head or "invoice no" in t[:700]: return "inv"
    if "purchase requisition" in head: return "other"
    # 2. otherwise from the body or the file name
    if "epfo" in t: return "pf"
    if "esic" in t and "challan" in t: return "esic"
    if "professional tax" in t and ("challan" in t or "grn" in t): return "pt"
    if "tax invoice" in t: return "inv"
    if "pf" in f and "challan" in f: return "pf"
    if "esic" in f and "challan" in f: return "esic"
    if "challan" in f and ("tax" in f or "pt" in f): return "pt"
    if "licen" in f: return "lic"
    return "other"

def classify_xlsx(path):
    """Contractor's Excel files, recognised from their column headings."""
    from manpower import _rows, _norm
    try: rows = _rows(path)
    except Exception: return "other"
    for r in rows[:15]:
        h = [_norm(x) for x in r]
        if not any(h): continue
        days = sum(1 for x in h if re.fullmatch(r"\d{1,2}", x or ""))
        if days >= 28: return "att"
        if "agreeddailywage" in h or "agreedwage" in h or "agreedrate" in h: return "emp"
        if "grosswages" in h or ("gross" in h and any(x in h for x in ("dayspaid", "paiddays", "pfemployee"))): return "pay"
        if "ipnumber" in h or "ipno" in h: return "esic"
        if any(x.startswith("epfcontribution") for x in h) or ("uan" in h and "wages" in h and "gross" not in h): return "pf"
        if "utr" in h: return "bank"
        if "intime" in h or "punchin" in h: return "gate"
    return "other"

def _cats_from(flat, extra):
    return _cat_re(BASE_CATS + [e for e in (extra or []) if e])

def parse_po(text, extra=None):
    f = _flat(text); h = {}; cats = {}; info = []
    m = re.search(r"\bPO[-\s]?(?:No\.?\s*:?\s*)?([A-Z]*-?\d{3,})", f)
    if m: h["_po"] = ("PO-" + m.group(1)) if not m.group(1).upper().startswith("PO") else m.group(1)
    m = re.search(r"Agreement\s*no\.?\s*:?\s*([A-Za-z0-9/\-_.]+)", f, re.I)
    if m: h["_agr"] = m.group(1).rstrip(".")
    m = re.search(r"(?:approved\s+)?head\s*count(?:\s+is|\s+approved)?\s*:?\s*(?:of\s+)?(\d+)", f, re.I) or re.search(r"(\d+)\s+(?:persons|workers|workmen)\s+(?:only|approved)", f, re.I)
    if m: h["approved_headcount"] = m.group(1)
    m = re.search(r"service\s+charge[^%\d]{0,40}?(\d+(?:\.\d+)?)\s*%", f, re.I)
    if m: h["svc_pct"] = m.group(1)
    m = re.search(r"overtime[^.\d]{0,40}?(?:rs\.?|₹)\s*" + _N + r"\s*per\s*hour", f, re.I)
    if m: info.append("overtime rate ₹%s per hour" % m.group(1))
    cr = _cat_re(BASE_CATS + (extra or []))
    for m in re.finditer(cr + r"\s+(\d+)\s+(?:Rs\.?\s*)?" + _N, f, re.I):
        nm = _canon(m.group(1)); r = _amt(m.group(3))
        if r >= 50: cats.setdefault(nm, {})["po_rate"] = r; cats[nm]["persons"] = int(m.group(2))
    return {"hdr": h, "cats": cats, "info": info}

def parse_ses(text, extra=None):
    f = _flat(text); cats = {}; info = []; h = {}
    cr = _cat_re(BASE_CATS + (extra or []))
    for m in re.finditer(cr + r"\s+(\d+)\s+(\d+(?:\.\d+)?)\s+" + _N, f, re.I):
        nm = _canon(m.group(1)); cats.setdefault(nm, {})["declared_days"] = float(m.group(3)); cats[nm]["persons"] = int(m.group(2))
    m = re.search(r"overtime\s+hours\s+certified\s*:?\s*(\d+(?:\.\d+)?)", f, re.I)
    if m: info.append("overtime certified %s h" % m.group(1))
    m = re.search(r"service\s+entry\s+no\b\.?\s*:?\s*([A-Z0-9\-/]+)|\b(SES[-/ ]?[0-9\-/]+)", f, re.I)
    if m: info.append("service entry " + (m.group(1) or m.group(2)))
    m = re.search(r"service month\s*:?\s*([A-Za-z]+)\s+(\d{4})", f, re.I)
    if m and m.group(1).lower() in MONTHS: h["service_month"] = "%s-%02d" % (m.group(2), MONTHS[m.group(1).lower()])
    return {"hdr": h, "cats": cats, "info": info}

def parse_invoice(text, extra=None):
    f = _flat(text); h = {}; cats = {}; info = []
    m = re.search(r"Invoice\s*No\.?\s*:?\s*([A-Za-z0-9/\-_.]+)", f, re.I)
    inv = m.group(1).rstrip(".") if m else ""
    if inv: info.append("invoice " + inv)
    m = re.search(r"Invoice\s*Date\s*:?\s*" + _D, f, re.I)
    if m: info.append("dated " + _dmy(m.group(1)))
    # service month: 'October 2026' close to words like manpower / month / service / period
    for m in re.finditer(r"(?:month of|for the month|period|manpower[^.]{0,40}?,?|services? for)\s*:?\s*(?:\d{1,2}\s*[-/]\s*)?([A-Za-z]{3,9})[\s,-]+(\d{4})", f, re.I):
        if m.group(1).lower() in MONTHS: h["service_month"] = "%s-%02d" % (m.group(2), MONTHS[m.group(1).lower()]); break
    cr = _cat_re(BASE_CATS + (extra or []))
    for m in re.finditer(cr + r"\s+(\d+(?:\.\d+)?)\s+" + _N + r"\s+" + _N, f, re.I):
        nm = _canon(m.group(1)); days = float(m.group(2)); rate = _amt(m.group(3)); amt = _amt(m.group(4))
        if abs(days * rate - amt) <= max(2.0, amt * 0.001):
            cats.setdefault(nm, {}).update({"inv_rate": rate, "billed_days": days, "declared_days": days, "_decl_from_invoice": True})
    m = re.search(r"service\s+charge\s*(?:@|at)?\s*(\d+(?:\.\d+)?)\s*%\s*" + _N, f, re.I)
    if m: h["svc_pct_inv"] = m.group(1); h["svc_billed"] = "%.2f" % _amt(m.group(2))
    else:
        m = re.search(r"service\s+charge[^\d]{0,30}" + _N, f, re.I)
        if m: h["svc_billed"] = "%.2f" % _amt(m.group(1))
    m = re.search(r"over\s*time(?:\s+hours?)?\s+(\d+(?:\.\d+)?)\s+" + _N + r"\s+" + _N, f, re.I)
    if m: h["ot_hours_billed"] = m.group(1).rstrip("0").rstrip(".") if "." in m.group(1) else m.group(1); info.append("overtime %s h @ ₹%s" % (m.group(1), m.group(2)))
    m = re.search(r"Taxable\s+value\s*" + _N, f, re.I)
    if m: info.append("taxable ₹%s" % inr(_amt(m.group(1))))
    m = re.search(r"Grand\s+Total[^\d]{0,12}" + _N, f, re.I)
    if m: h["_total"] = _amt(m.group(1)); info.append("total ₹%s" % inr(_amt(m.group(1))))
    h["_invno"] = inv
    return {"hdr": h, "cats": cats, "info": info}

def _challan(text, total_labels):
    f = _flat(text); h = {}; info = []
    for lab in total_labels:
        m = re.search(lab + r"[^\d]{0,25}" + _N, f, re.I)
        if m: h["total"] = "%.2f" % _amt(m.group(1)); break
    m = re.search(r"date\s+of\s+(?:deposit|payment|credit|remittance)\s*:?\s*" + _D, f, re.I)
    if m: h["paid"] = _dmy(m.group(1))
    m = re.search(r"(?:wage\s+month|contribution\s+period|period)\s*:?\s*([A-Za-z]+)\s+(\d{4})", f, re.I)
    if m and m.group(1).lower() in MONTHS: info.append("period %s %s" % (m.group(1).title(), m.group(2)))
    return h, info

def parse_pf(text, extra=None):
    h, info = _challan(text, [r"total\s+challan\s+amount", r"grand\s+total", r"total\s+amount"])
    return {"hdr": {"pf_challan_total": h.get("total", ""), "pf_paid_on": h.get("paid", "")}, "cats": {}, "info": info}
def parse_esic(text, extra=None):
    h, info = _challan(text, [r"total\s+challan\s+amount", r"grand\s+total", r"total\s+amount"])
    return {"hdr": {"esic_challan_total": h.get("total", ""), "esic_paid_on": h.get("paid", "")}, "cats": {}, "info": info}
def parse_pt(text, extra=None):
    h, info = _challan(text, [r"total\s+professional\s+tax", r"total\s+challan\s+amount", r"total\s+amount", r"grand\s+total"])
    return {"hdr": {"pt_challan_total": h.get("total", ""), "pt_paid_on": h.get("paid", "")}, "cats": {}, "info": info}

def parse_licence(text, extra=None):
    f = _flat(text); h = {}; info = []
    m = re.search(r"Licen[cs]e\s*(?:no\.?|number)\s*:?\s*([A-Za-z0-9/\-_.]+)", f, re.I)
    if m: h["licence_no"] = m.group(1).rstrip(".")
    m = re.search(r"maximum\s+(?:number\s+of\s+)?(?:workmen|workers|persons|contract\s+labour)[^\d]{0,80}(\d+)", f, re.I) or re.search(r"(?:not\s+exceeding|limit(?:ed)?\s+(?:to|of))\s+(\d+)\s+(?:workmen|workers|persons)", f, re.I)
    if m: h["licence_limit"] = m.group(1)
    m = re.search(r"valid\s+from\s*:?\s*" + _D, f, re.I)
    if m: h["_lic_from"] = _dmy(m.group(1))
    m = re.search(r"valid\s+(?:up\s*to|till|until|upto)\s*:?\s*" + _D, f, re.I) or re.search(r"valid\s+from\s*:?\s*" + _D + r"\s*to\s*" + _D, f, re.I)
    if m: h["_lic_to"] = _dmy(m.group(m.lastindex))
    if h.get("_lic_from") or h.get("_lic_to"): info.append("valid %s to %s" % (h.get("_lic_from", "?"), h.get("_lic_to", "?")))
    return {"hdr": h, "cats": {}, "info": info}

PARSERS = {"po": parse_po, "ses": parse_ses, "inv": parse_invoice, "lic": parse_licence, "pf": parse_pf, "esic": parse_esic, "pt": parse_pt}

def _canon(n):
    k = re.sub(r"[\s-]+", "", n.lower())
    return {"semiskilled": "Semi-skilled", "highlyskilled": "Highly skilled"}.get(k, n[:1].upper() + n[1:].lower() if n.lower() == n or n.upper() == n else n)

def _fmt(v):
    return ("%g" % v) if isinstance(v, float) else str(v)

def apply(mp, kind, res, fname, voucher=None):
    """Merge a parsed document into the manpower record. Returns (filled list, warnings list)."""
    hdr = mp.setdefault("hdr", {}); cats = mp.setdefault("cats", []); filled = []; warn = []
    idx = {(c.get("name") or "").strip().lower(): c for c in cats}
    h = res["hdr"]
    def put(k, v, label):
        if v not in (None, ""): hdr[k] = v; filled.append(label)
    if kind == "po":
        if h.get("_po"): hdr["_po"] = h["_po"]
        if h.get("_agr"): hdr["_agr"] = h["_agr"]
        both = " / ".join(x for x in (hdr.get("_agr"), hdr.get("_po")) if x)
        if both: hdr["agreement"] = both; filled.append("agreement / PO no.")
        put("approved_headcount", h.get("approved_headcount"), "headcount approved")
        put("svc_pct", h.get("svc_pct"), "service charge %")
    elif kind == "ses":
        put("service_month", h.get("service_month"), "service month")
    elif kind == "inv":
        put("service_month", h.get("service_month"), "service month")
        put("svc_billed", h.get("svc_billed"), "service charge billed")
        put("ot_hours_billed", h.get("ot_hours_billed"), "overtime hours billed")
        if h.get("svc_pct_inv") and not hdr.get("svc_pct"): put("svc_pct", h["svc_pct_inv"], "service charge %")
        if voucher and h.get("_invno") and voucher.get("invoice_no") and re.sub(r"[^a-z0-9]", "", h["_invno"].lower()) != re.sub(r"[^a-z0-9]", "", str(voucher["invoice_no"]).lower()):
            warn.append("Invoice no. in the file (%s) is not the voucher's invoice (%s)." % (h["_invno"], voucher["invoice_no"]))
        if voucher and h.get("_total") and abs(h["_total"] - num(voucher.get("amount"))) > 1: warn.append("Invoice total ₹%s differs from the Zoho amount ₹%s." % (inr(h["_total"]), inr(voucher.get("amount"))))
    elif kind == "lic":
        put("licence_no", h.get("licence_no"), "labour licence no.")
        put("licence_limit", h.get("licence_limit"), "licence limit")
        for k in ("_lic_from", "_lic_to"):
            if h.get(k): hdr[k] = h[k]
    elif kind in ("pf", "esic", "pt"):
        lab = {"pf": "PF", "esic": "ESIC", "pt": "PT"}[kind]
        put(kind + "_challan_total", h.get(kind + "_challan_total"), lab + " challan total")
        put(kind + "_paid_on", h.get(kind + "_paid_on"), lab + " deposited on")
    for nm, vals in (res.get("cats") or {}).items():
        c = idx.get(nm.strip().lower())
        if not c:
            c = {"name": nm, "po_rate": "", "inv_rate": "", "declared_days": "", "billed_days": "", "min_wage": ""}; cats.append(c); idx[nm.strip().lower()] = c
        for k, v in vals.items():
            if k in ("persons", "_decl_from_invoice"): continue
            if k == "declared_days":
                if kind == "ses": c[k] = _fmt(v); c["_decl_src"] = "ses"
                elif not c.get(k) or c.get("_decl_src") == "invoice": c[k] = _fmt(v); c["_decl_src"] = "invoice"
            else: c[k] = _fmt(v)
        filled.append("category " + nm)
    return list(dict.fromkeys(filled)), warn

def read_document(path, name, tess="", extra=None, kind=None, voucher=None, mp=None):
    """Read one PDF / photo. kind=None or 'other' lets the tool recognise the type itself."""
    ex = scan.extract_text(path, tess); text = ex["text"]
    if len(_flat(text)) < 20: return {"kind": kind or "other", "ok": False, "engine": ex["engine"], "info": [], "filled": [], "warn": [ex["engine"] or "Nothing could be read from this file."]}
    det = classify(text, name)
    if kind in (None, "", "auto") or kind == "other": k = det
    else: k = kind
    warn = []
    if kind not in (None, "", "auto", "other") and det not in ("other", kind): warn.append("This looks like a %s, but it was added as %s. Values were read as %s." % (KINDS.get(det, det).lower(), KINDS[kind].lower(), KINDS[kind].lower()))
    res = PARSERS[k](text, extra) if k in PARSERS else {"hdr": {}, "cats": {}, "info": []}
    filled = []
    if mp is not None:
        filled, w2 = apply(mp, k, res, name, voucher); warn += w2
    if k == "other" and mp is not None:           # an 'other' document may still carry the licence (e.g. a bundle of registrations)
        lr = parse_licence(text)
        if lr["hdr"].get("licence_no"): f2, w2 = apply(mp, "lic", lr, name, voucher); filled += f2; warn += w2; res["info"] += lr["info"]
    return {"kind": k, "ok": True, "engine": ex["engine"], "info": res["info"], "filled": filled, "warn": warn}
