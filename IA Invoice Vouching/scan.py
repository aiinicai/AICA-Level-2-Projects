"""Scan assist: reads text from an invoice PDF or photo and lines it up against the Zoho record.
Runs fully on this computer. Text PDFs need only 'pypdf'. Photos and scanned PDFs also need the free Tesseract OCR program
installed on the laptop (and 'pypdfium2' for scanned PDFs). Nothing is sent anywhere. The result is a suggestion: you confirm it."""
import os, re, shutil, subprocess, tempfile
from core import pdate, inr, norm_inv

WIN_PATHS = [r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"]
GSTIN = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")
IRN = re.compile(r"\b[0-9a-f]{64}\b", re.I)
DATE = re.compile(r"\b(\d{1,2})[-/.](\d{1,2}|[A-Za-z]{3})[-/.](\d{4}|\d{2})\b")
AMT = re.compile(r"(?<![\d.])(\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})|\d+\.\d{1,2})(?![\d])")

def find_tesseract(custom=""):
    for p in (custom, shutil.which("tesseract") or "", *WIN_PATHS):
        if p and os.path.isfile(p): return p
    return ""

def _ocr_image(path, tess):
    flags = 0x08000000 if os.name == "nt" else 0   # no console window on Windows
    r = subprocess.run([tess, path, "stdout", "--psm", "6"], capture_output=True, text=True, timeout=90, creationflags=flags)
    return r.stdout

def extract_text(path, custom_tess=""):
    ext = os.path.splitext(path)[1].lower(); tess = find_tesseract(custom_tess); engine = ""; text = ""
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
            rd = PdfReader(path); text = "\n".join((pg.extract_text() or "") for pg in rd.pages[:6]); engine = "PDF text"
        except ImportError: engine = "pypdf is not installed (run Install_First.bat again)"
        except Exception as e: engine = "PDF could not be read: %s" % e
        if len(text.strip()) < 40:
            if not tess: return {"text": text, "engine": "Scanned PDF: install Tesseract OCR to read it (see README)."}
            try: import pypdfium2 as pdfium
            except ImportError: return {"text": text, "engine": "Scanned PDF: pypdfium2 is not installed (run Install_First.bat again)."}
            pdf = pdfium.PdfDocument(path); text = ""; tmp = tempfile.mkdtemp()
            for i in range(min(len(pdf), 4)):
                png = os.path.join(tmp, "p%d.png" % i); pdf[i].render(scale=2.5).to_pil().save(png); text += "\n" + _ocr_image(png, tess)
            engine = "OCR of scanned PDF"
    elif ext in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
        if not tess: return {"text": "", "engine": "Photo: install Tesseract OCR to read it (see README)."}
        text = _ocr_image(path, tess); engine = "OCR of photo"
    else: return {"text": "", "engine": "Only PDF and photo files can be read."}
    return {"text": text, "engine": engine}

def _amounts(line): 
    out = []
    for m in AMT.findall(line):
        try: out.append(float(m.replace(",", "")))
        except ValueError: pass
    return out

def fields(text):
    t = text.replace("\u20b9", " ").replace("Rs.", " ")
    f = {"gstins": sorted(set(GSTIN.findall(t.upper()))), "irn": (IRN.findall(t) or [""])[0].lower()}
    m = re.search(r"(?:invoice|inv|bill)\s*(?:no|number|#)\.?\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9/\-_.]{2,29})", t, re.I)
    f["invoice_no"] = m.group(1).strip(".") if m else ""
    ds = []
    for m in DATE.finditer(t):
        try:
            d = pdate("%s-%s-%s" % (m.group(1), m.group(2), m.group(3)))
            if d: ds.append(d)
        except Exception: pass
    mm = re.search(r"(?:invoice|bill)\s*date\s*[:\-]?\s*(\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})", t, re.I)
    f["date"] = (pdate(mm.group(1).replace("/", "-").replace(".", "-")) if mm else (ds[0] if ds else None))
    tot = []
    for ln in t.splitlines():
        if re.search(r"grand\s*total|total\s*(invoice\s*)?(value|amount)|amount\s*payable|net\s*payable|invoice\s*total|^\s*total\b", ln, re.I): tot += _amounts(ln)
    f["total"] = max(tot) if tot else (max(_amounts(t)) if _amounts(t) else 0.0)
    f["total_from_label"] = bool(tot)
    return f

def compare(f, doc, prof, our_gstin=""):
    rows = []
    def add(item, seen, zoho, ok): rows.append({"item": item, "seen": seen, "zoho": zoho, "status": "Agrees" if ok else ("Differs" if seen not in ("", None, "Not found") else "Not found")})
    inv = f["invoice_no"]; zi = doc.get("invoice_no") or ""
    add("Invoice no.", inv or "Not found", zi, bool(inv) and norm_inv(inv) == norm_inv(zi))
    d = f["date"]; zd = pdate(doc.get("date"))
    add("Invoice date", d.strftime("%d-%m-%Y") if d else "Not found", zd.strftime("%d-%m-%Y") if zd else "", bool(d and zd and d == zd))
    add("Total value ₹", inr(f["total"]) if f["total"] else "Not found", inr(doc.get("amount")), bool(f["total"]) and abs(f["total"] - (doc.get("amount") or 0)) <= 1.0)
    vg = (prof.get("gstin") or "").upper()
    add("Vendor GSTIN", ", ".join(f["gstins"]) or "Not found", vg or "(not in master)", bool(vg) and vg in f["gstins"])
    if our_gstin: add("Our GSTIN on invoice", "Yes" if our_gstin.upper() in f["gstins"] else "Not found", our_gstin, our_gstin.upper() in f["gstins"])
    add("IRN printed", (f["irn"][:16] + "…") if f["irn"] else "Not found", "", bool(f["irn"]))
    return rows

def scan_file(path, doc, prof, our_gstin="", custom_tess=""):
    r = extract_text(path, custom_tess); f = fields(r["text"]) if r["text"].strip() else {"gstins": [], "irn": "", "invoice_no": "", "date": None, "total": 0.0}
    return {"engine": r["engine"], "excerpt": r["text"].strip()[:1500], "compare": compare(f, doc, prof, our_gstin) if r["text"].strip() else [],
            "gstins": f["gstins"], "irn": f["irn"]}


# ---------------------------------------------------------------- GST portal result reader
import re as _re, difflib as _dl
_GST_LABELS = ["gstin/uin", "gstin / uin", "legal name of business", "legal name", "trade name", "effective date of registration",
               "constitution of business", "gstin / uin status", "gstin/uin status", "taxpayer type", "date of cancellation",
               "cancellation date", "administrative office", "other office", "center jurisdiction", "state jurisdiction",
               "nature of business activities", "dealer type", "registration status", "date of cancellation of registration"]
_GSTIN_RE = _re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")

def _norm_name(s):
    s = _re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())
    for w in ("private", "pvt", "limited", "ltd", "llp", "m s", "ms", "the"): s = _re.sub(r"\b%s\b" % w, " ", s)
    return " ".join(s.split())

def _date(s):
    m = _re.search(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})", s or "")
    return "%02d-%02d-%s" % (int(m.group(1)), int(m.group(2)), m.group(3)) if m else ""

def parse_gst_result(text, zoho_name="", asked_gstin=""):
    """Read the text copied from the GST portal 'Search Taxpayer' result page. Suggestion only; every value is shown to the user."""
    lines = [l.strip() for l in (text or "").replace("\r", "").split("\n")]
    lines = [l for l in lines if l]
    low = [l.lower() for l in lines]
    def field(*labels):
        for lab in labels:
            for i, l in enumerate(low):
                if l == lab or l.startswith(lab + ":") or l.startswith(lab + " :") or l.startswith(lab + "\t") :
                    rest = _re.split(r"[:\t]", lines[i], 1)[1].strip() if _re.search(r"[:\t]", lines[i]) else ""
                    if rest: return rest
                    for j in range(i + 1, min(i + 3, len(lines))):
                        if low[j] not in _GST_LABELS and not any(low[j].startswith(x) for x in _GST_LABELS): return lines[j]
        return ""
    gs = _GSTIN_RE.findall(text or "")
    shown = field("gstin/uin", "gstin / uin")
    g = (_GSTIN_RE.findall(shown) or gs or [""])[0]
    legal = field("legal name of business", "legal name")
    trade = field("trade name")
    status = field("gstin / uin status", "gstin/uin status", "registration status")
    if not status:
        m = _re.search(r"\b(Active|Cancelled|Canceled|Suspended|Inactive)\b", text or "", _re.I); status = m.group(1) if m else ""
    sl = status.lower()
    st = "Active" if sl.startswith("active") else "Cancelled" if sl.startswith("cancel") else "Suspended" if sl.startswith(("suspend", "inactive")) else ""
    canc = _date(field("date of cancellation", "cancellation date", "date of cancellation of registration"))
    eff = _date(field("effective date of registration"))
    nd = ""; notes = []
    def _same(x, y):
        a, b = _norm_name(x), _norm_name(y)
        return bool(a and b) and (_dl.SequenceMatcher(None, a, b).ratio() >= 0.8 or a in b or b in a)
    if (legal or trade) and zoho_name:
        if legal and _same(legal, zoho_name): nd = "No – matches"
        elif trade and _same(trade, zoho_name):
            nd = "No – matches"; notes.append("Zoho name agrees with the trade name, not the legal name. Confirm with the invoice.")
        else: nd = "Yes – differs"
    if asked_gstin and g and g != asked_gstin.strip().upper(): notes.append("The page shows GSTIN %s, but you asked for %s. Check that you searched the right number." % (g, asked_gstin))
    if not g and not legal and not st: notes.append("Nothing was recognised. On the portal result page press Ctrl+A, then Ctrl+C, and paste again.")
    elif not st: notes.append("Registration status was not found in the text; choose it by hand.")
    return {"gstin": g, "legal": legal, "trade": trade, "status": st, "cancel": canc, "effective": eff, "namediff": nd, "notes": notes}


# ---------------------------------------------------------------- e-invoice applicability and return filing (read from pasted portal text)
import datetime as _dt, math as _m
_MON = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"])}
_MON.update({k[:3]: v for k, v in list(_MON.items())})

def parse_einvoice(text):
    """Reads the e-invoice portal 'Status of e-Invoice enablement of Taxpayer' result (or similar wording). Returns 'Enabled', 'Not enabled' or ''."""
    t = _re.sub(r"\s+", " ", text or "")
    # 1. explicit sentences, checked on the whole text (the pasted page also carries a table of turnover slabs and dates that must not be read)
    if _re.search(r"not\s+(?:yet\s+)?(?:enabled|applicable|covered|liable|required|mandated)[^.]{0,40}e[\s-]?invoic|e[\s-]?invoic[^.]{0,40}not\s+(?:yet\s+)?(?:enabled|applicable|covered|liable|required|mandated)", t, _re.I): return "Not enabled"
    if _re.search(r"(?:is|are)\s+(?:now\s+)?(?:enabled|liable|covered|required|mandated)\s+(?:for|to|under)\s+(?:generate\s+)?e[\s-]?invoic|enabled\s+for\s+e[\s-]?invoic", t, _re.I): return "Enabled"
    # 2. fallback: line by line, ignoring headings and the slab table
    skip = ("date of e-invoic", "aato with dates", "indicates mandatory", "status of e-invoice enablement", "notified aato")
    for ln in (text or "").splitlines():
        l = ln.lower()
        if not _re.search(r"e[\s-]?invoic", l) or any(k in l for k in skip): continue
        if _re.search(r"e[\s-]?invoic[^:\n]*:\s*no\b", l): return "Not enabled"
        if _re.search(r"e[\s-]?invoic[^:\n]*:\s*yes\b", l): return "Enabled"
        if "not applicable" in l or "not enabled" in l or "not yet" in l: return "Not enabled"
        if "applicable" in l or "enabled" in l: return "Enabled"
    return ""

def _period(tokens):
    mon = yr = None
    for tk in tokens:
        l = tk.lower().strip(" ,")
        if l in _MON and mon is None: mon = _MON[l]
        m = _re.fullmatch(r"(\d{2})[/\-]?(\d{4})", tk.strip())
        if m and 1 <= int(m.group(1)) <= 12 and mon is None: mon, yr = int(m.group(1)), int(m.group(2))
        f = _re.search(r"(\d{4})\s*-\s*(\d{2,4})", tk)
        if f and yr is None: yr = ("FY", int(f.group(1)))
    return mon, yr

def _filing_rows_by_fy(toks):
    """Layout: a heading GSTR-1 / GSTR-3B, then rows that begin with the financial year (2026-27, tax period, date, status)."""
    rows = []; rt = None; cur = None
    isfy = lambda t: bool(_re.fullmatch(r"\d{4}\s*-\s*\d{2,4}", t.strip()))
    isrt = lambda t: _re.search(r"GSTR[\s-]?(1|3B)\b", t, _re.I)
    def close(c):
        if not c or c[0] is None: return
        rtt, fy, cells = c
        mon, _y = _period(cells)
        if mon is None: return
        fyy = int(_re.match(r"\d{4}", fy).group(0)); yy = fyy if mon >= 4 else fyy + 1
        date = None
        for w in cells:
            d = _date(w)
            if d: date = _dt.date(int(d[6:]), int(d[3:5]), int(d[:2])); break
        notf = any(_re.search(r"not\s*filed", w, _re.I) for w in cells)
        rows.append((rtt, mon, yy, None if notf else date))
    for t in toks:
        m = isrt(t)
        if m: close(cur); cur = None; rt = "GSTR-" + m.group(1).upper(); continue
        if isfy(t): close(cur); cur = [rt, t.strip(), []]; continue
        if cur is not None: cur[2].append(t)
    close(cur)
    return rows


def parse_filing(text, today=None):
    """Find GSTR-1 / GSTR-3B rows (return type, tax period, filing date) in the pasted text and work out the worst delay in months."""
    toks = [x.strip() for x in _re.split(r"[\n\t]+", text or "") if x.strip()]
    rows = _filing_rows_by_fy(toks)
    idx = [i for i, tk in enumerate(toks) if _re.search(r"GSTR[\s-]?(1|3B)\b", tk, _re.I)] if not rows else []
    for k, i in enumerate(idx):
        rt = "GSTR-" + _re.search(r"GSTR[\s-]?(1|3B)\b", toks[i], _re.I).group(1).upper()
        nxt = idx[k + 1] if k + 1 < len(idx) else len(toks)
        prv = idx[k - 1] if k else -1
        for win in (toks[i:nxt], toks[prv + 1:i + 1]):   # cells after the return type, else the cells before it
            mon, yr = _period(win)
            if mon is not None: break
        if mon is None: continue
        date = None
        for w in win:
            d = _date(w)
            if d: date = _dt.date(int(d[6:]), int(d[3:5]), int(d[:2])); break
        if isinstance(yr, tuple): yr = yr[1] if mon >= 4 else yr[1] + 1
        if yr is None and date: yr = date.year if date.month >= mon else date.year - 1
        if yr is None: continue
        notf = any(_re.search(r"not\s*filed", w, _re.I) for w in win)
        rows.append((rt, mon, yr, None if notf else date))
    seen = {}
    for r in rows: seen[(r[0], r[1], r[2])] = r
    rows = sorted(seen.values(), key=lambda r: (r[2], r[1]))[-12:]
    worst = 0; late = []
    for rt, mon, yr, fd in rows:
        ny, nm = (yr + 1, 1) if mon == 12 else (yr, mon + 1)
        due = _dt.date(ny, nm, 11 if rt == "GSTR-1" else 20)
        if fd is None:
            if (today or _dt.date.today()) > due: worst = max(worst, 3); late.append("%s %02d-%d not filed" % (rt, mon, yr))
            continue
        days = (fd - due).days
        if days > 0:
            mths = _m.ceil(days / 30.0); worst = max(worst, mths); late.append("%s %02d-%d filed %d day(s) late" % (rt, mon, yr, days))
    if not rows: return "", [], 0
    return ("On time" if worst == 0 else "1 month" if worst == 1 else "2 months" if worst == 2 else "3+ months"), late, len(rows)

_old_parse = parse_gst_result
def parse_gst_result(text, zoho_name="", asked_gstin=""):
    r = _old_parse(text, zoho_name, asked_gstin)
    r["einv"] = parse_einvoice(text)
    late, lnotes, n = parse_filing(text)
    r["late"] = late; r["late_notes"] = lnotes; r["filing_rows"] = n
    if r["notes"] and (r["einv"] or late):  # a pasted e-invoice / filing page has no registration block; that is fine
        r["notes"] = [x for x in r["notes"] if not x.startswith("Nothing was recognised") and not x.startswith("Registration status was not found")]
    return r
