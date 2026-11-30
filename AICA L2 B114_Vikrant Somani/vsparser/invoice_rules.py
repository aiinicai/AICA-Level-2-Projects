"""Rule-based invoice field extraction (no LLM). Works on digital PDFs and OCR text."""
import re

from .gst import GSTIN_RE, check_gstin, code_from_state_text, pan_of, state_code
from . import ocr_rules as ocr
from .utils import find_amounts, parse_amount, parse_date, find_all_dates

_BUYER_CTX = re.compile(r"bill(?:ed)?\s*to|buyer|ship(?:ped)?\s*to|consignee|recipient|customer|receiver|sold\s*to",
                        re.I)
_COMPANY_WORDS = re.compile(r"\b(pvt|private|ltd|limited|llp|traders|enterprises|industries|solutions|"
                            r"associates|services|agency|agencies|corporation|corp|stores|company|co\.|"
                            r"& co|brothers|bros|logistics|technologies|infotech|motors|foods)\b", re.I)
_SKIP_HEAD = re.compile(r"invoice|\boriginal\b|\bduplicate\b|\btriplicate\b|gstin|bill of supply|e-?way|\birn\b|"
                        r"\back\b|\bpage\b|\bcopy\b|\bcin\b|\bpan\b|phone|mobile|e-?mail|www\.|@|"
                        r"^\s*(?:bill|ship)(?:ed)?\s*to|^\s*buyer|^\s*consignee|^\s*customer|^\s*tax\b", re.I)

TOTAL_LABELS = [
    (4, re.compile(r"payable\s*value|net\s*payable\s*value", re.I)),
    (3, re.compile(r"grand\s*total|invoice\s*(?:total|value|amount)|net\s*payable|amount\s*payable|"
                   r"total\s*payable|amount\s*due|balance\s*due", re.I)),
    (2, re.compile(r"total\s*(?:amount|value)|net\s*(?:amount|total)|bill\s*amount|total\s*invoice", re.I)),
    (1, re.compile(r"^\s*total\b", re.I)),
]
TOTAL_EXCL = re.compile(r"on\s*or\s*before|payment\s*made|in\s*words|taxable|tax\s*amount|total\s*tax|cgst|sgst|igst|gst\s*amount|discount|"
                        r"qty|quantity|before\s*tax|rupees", re.I)
TAXABLE_LBL = re.compile(r"taxable\s*(?:value|amount)|value\s*of\s*supply\s*before|before\s*gst|sub\s*-?\s*total|total\s*before\s*tax|"
                         r"amount\s*before\s*tax|net\s*amount\s*before", re.I)
TAX_LINE = re.compile(r"^\W*(?:output\s*|input\s*|add\s*[:\-]?\s*|dd\s*[:\-]?\s*|total\s*)?(?:(cgst|sgst|utgst|igst|cess)\b|"
                      r"(central|state|integrated)\s+(?:goods|gst|tax)[^\n(]*?(?:\((cgst|sgst|igst)\))?)", re.I)
ROUND_LBL = re.compile(r"round(?:ing)?[\s\-]*off|rounded", re.I)


def _lines(text):
    return [l.strip() for l in text.splitlines() if l.strip()]


def find_gstins(text):
    out = []
    for m in GSTIN_RE.finditer(text):
        out.append((m.start(), m.group(1)))
    return out


def assign_gstins(text, client_gstin=""):
    gl = find_gstins(text)
    uniq = []
    for pos, g in gl:
        if g not in [u[1] for u in uniq]:
            uniq.append((pos, g))
    supplier = buyer = ""
    cg = (client_gstin or "").upper()
    if cg and any(g == cg for _, g in uniq):
        buyer = cg
        others = [g for _, g in uniq if g != cg]
        supplier = others[0] if others else ""
        return supplier, buyer
    counts = {g: len(re.findall(re.escape(g), text)) for _, g in uniq}
    if len(uniq) == 2 and sorted(counts.values()) == [1, 2] or (len(uniq) >= 2 and max(counts.values()) >= 2 and
                                                                 list(counts.values()).count(max(counts.values())) == 1):
        buyer = max(counts, key=counts.get)          # the receiver is printed twice (billed-to and shipped-to)
        rest = [g for _, g in uniq if g != buyer]
        return rest[0], buyer
    for pos, g in uniq:
        ctx = text[max(0, pos - 140):pos]
        if _BUYER_CTX.search(ctx) and not buyer:
            buyer = g
        elif not supplier:
            supplier = g
    if not supplier and uniq:
        supplier = uniq[0][1]
    if not buyer:
        rest = [g for _, g in uniq if g != supplier]
        buyer = rest[0] if rest else ""
    return supplier, buyer


_COMBINED = re.compile(r"inv(?:oice)?\.?\s*(?:no|number)\.?\s*/\s*date\s*[:\-\s]*([A-Za-z0-9][A-Za-z0-9\-._]*?)\s*/\s*"
                       r"(\d{1,2}[./\-]\d{1,2}[./\-]\d{2,4})", re.I)
_NOT_INV_DATE = re.compile(r"on\s*or\s*before|due\s*(?:date|on)|payable\s*(?:by|on)|payment\s*made|valid\s*(?:till|until)|"
                           r"within\s*\d+\s*days|if\s*paid|early\s*payment|delivery\s*date|\back\b|acknowledg|order\s*date|p\.?o\.?\s*date|"
                           r"e-?way|lr\s*date|time\s*of|date\s*of\s*issue\s*time", re.I)


def find_invoice_no(text):
    m = _COMBINED.search(text)
    if m:
        return m.group(1).rstrip(".-/")
    n, _ = ocr.invoice_no_date_block(text)
    if n:
        return n
    pats = [
        r"(?:tax\s+)?invoice\s*(?:no|number|num|#)\b\.?\s*[:\-#'\"`]*\s*([A-Za-z0-9][A-Za-z0-9/\-._]{1,24})",
        r"\binv\.?\s*(?:no|number|#)\b\.?\s*[:\-#]?\s*([A-Za-z0-9][A-Za-z0-9/\-._]{1,24})",
        r"\bbill\s*(?:no|number)\b\.?\s*[:\-#]?\s*([A-Za-z0-9][A-Za-z0-9/\-._]{1,24})",
        r"\bdocument\s*(?:no|number)\b\.?\s*[:\-#]?\s*([A-Za-z0-9][A-Za-z0-9/\-._]{1,24})",
    ]
    for p in pats:
        for m in re.finditer(p, text, re.I):
            c = m.group(1).rstrip(".-/")
            if re.search(r"\d", c) and c.lower() not in ("date", "dated"):
                return c
    return ""


def find_invoice_date(text):
    m = _COMBINED.search(text)
    if m:
        d = parse_date(m.group(2))
        if d:
            return d
    _, d = ocr.invoice_no_date_block(text)
    if d:
        return d
    text = "\n".join(l for l in text.splitlines() if not _NOT_INV_DATE.search(l))
    for m in re.finditer(r"(?:invoice\s*date|invoice\s*dt|date\s*of\s*invoice|inv\.?\s*date|inv\.?\s*dt|bill\s*date|dated|date)\s*[:\-]?\s*"
                         r"([^\n]{0,30})", text, re.I):
        d = parse_date(m.group(1))
        if d:
            return d
    ds = find_all_dates(text)
    return ds[0] if ds else None


def find_pos(text, buyer_gstin):
    m = re.search(r"place\s*of\s*supply\s*[:\-]?\s*([^\n]{0,40})", text, re.I)
    if m:
        c = code_from_state_text(m.group(1))
        if c:
            return c
    return state_code(buyer_gstin)


def find_supplier_name(text, supplier_gstin):
    lines = _lines(text)[:14]
    best = ""
    for l in lines:
        if _SKIP_HEAD.search(l) or len(re.findall(r"[A-Za-z]", l)) < 3:
            continue
        if sum(c.isdigit() for c in l) > len(l) * 0.3 or re.search(r"\d[\d,]*\.\d{2}\b", l):
            continue  # numbers/amounts => table row, not a name
        if _COMPANY_WORDS.search(l):
            return l.strip(" :-"), 0.85
        if not best:
            best = l.strip(" :-")
    return best, (0.6 if best else 0.0)


_NAME_STOP = re.compile(r"\b(delivery\s*term|payment\s*term|tel\b|phone|mobile|carrier|state\s*name|state\s*code|gstin|"
                        r"lr\.?\s*number|ship(?:ped)?\s*to|inv(?:oice)?\.?\s*no|cust(?:omer)?\.?\s*[:\-]|address|pan\b)", re.I)


def _clean_party(v):
    """Cut a captured party line at the next column's label; collapse a name that is printed twice (sold-to + ship-to)."""
    v = re.sub(r"(?i)^\s*(?:cust(?:omer)?\.?|code)\s*[:\-]*\s*[\w\-]*\d[\w\-]*\s*", "", v)   # 'Cust:-28656'
    m = _NAME_STOP.search(v)
    if m:
        v = v[:m.start()]
    toks = v.split()
    norm = lambda ts: [re.sub(r"[^a-z0-9]", "", t.lower()) for t in ts]
    for k in range(len(toks) // 2, 1, -1):
        if norm(toks[:k]) == norm(toks[k:2 * k]):
            toks = toks[:k]
            break
    return " ".join(toks).strip(" :-.,")


def find_buyer_name(text):
    lines = text.splitlines()
    for i, l in enumerate(lines):
        m = re.search(r"(?:bill(?:ed)?\s*to|buyer|sold\s*to|customer\s*name|consignee)\b\s*(?:\(.*?\))?\s*[:\-]?\s*(.*)$", l, re.I)
        if not m:
            continue
        for cand in (m.group(1), lines[i + 1] if i + 1 < len(lines) else ""):
            v = _clean_party(cand)
            if len(re.findall(r"[A-Za-z]", v)) >= 3 and not GSTIN_RE.search(v) and not re.match(r"(?i)(address|gstin|name)\b", v):
                return v
    return ""


def _last_amount(line):
    a = find_amounts(line, require_decimals=True) or find_amounts(line)
    return a[-1] if a else None


def find_totals(text):
    lines = _lines(text)
    res = {"total": None, "taxable": None, "cgst": 0.0, "sgst": 0.0, "igst": 0.0, "cess": 0.0, "round_off": 0.0, "tcs": 0.0}
    # total
    best = (0, None)
    cands = []
    for l in lines:
        if TOTAL_EXCL.search(l):
            continue
        for pr, rx in TOTAL_LABELS:
            if rx.search(l):
                v = _last_amount(l)
                if v is not None:
                    cands.append((pr, v))
                break
    for l in lines:
        m = re.search(r"invoice\s*total\s*[:\-]?\s*(?:rs\.?|inr)?\s*([\d,]+\.\d{2})", l, re.I)
        if m and not re.search(r"words", l, re.I):
            cands.append((4, parse_amount(m.group(1))))
    if cands:
        top = max(p for p, _ in cands)
        best = (top, [v for p, v in cands if p == top][-1])
        res["total"] = best[1]
    # taxable
    tv = None
    for i, l in enumerate(lines):
        if TAXABLE_LBL.search(l):
            v = _last_amount(l)
            if v is None and i and len(re.findall(r"[A-Za-z]{3,}", lines[i - 1])) <= 1:
                v = _last_amount(lines[i - 1])        # OCR put the figure on the line above its label
            if v is not None:
                tv = v
    res["taxable"] = tv
    # taxes
    for key in ("cgst", "sgst", "utgst", "igst", "cess"):
        total_line, parts = None, []
        for l in lines:
            m = TAX_LINE.match(l)
            if not m or re.search(r"in\s*words", l, re.I):
                continue
            gk = m.group(1) or m.group(3) or {"central": "cgst", "state": "sgst", "integrated": "igst"}.get((m.group(2) or "").lower(), "")
            if gk.lower() != key:
                continue
            v = _last_amount(l)
            if v is None:
                continue
            if re.match(r"^\W*total\b", l, re.I):
                total_line = v
            else:
                parts.append(v)
        val = total_line if total_line is not None else sum(parts)
        k = "sgst" if key == "utgst" else key
        res[k] = round(res[k] + val, 2)
    for l in lines:                      # tax collected at source (added to the payable amount)
        if re.match(r"^\W*tcs\b", l, re.I):
            a = find_amounts(l, require_decimals=True)
            if a and a[0]:
                res["tcs"] = a[0]
    # rounding
    for l in lines:
        if ROUND_LBL.search(l):
            nums = [parse_amount(t) for t in l.split()]
            nums = [n for n in nums if n is not None]
            if nums:
                v = nums[-1]
                if re.search(r"\(\s*-\s*\)|less|\-\s*\d", l, re.I) and v > 0:
                    v = -v
                res["round_off"] = v
    return res


# --- item-table headers differ from supplier to supplier ("Description of goods", "Partcode/desc", "Material & Description",
# "Particulars", "Customer part no" ...), so the description column is found in two tiers.
_DESC1 = re.compile(r"description|\bdesc\b|desc\.|/\s*desc|particulars?|goods|product|material|item\s*name|name\s*of|"
                    r"article|service|narration", re.I)
_DESC2 = re.compile(r"part\s*(?:code|no|number)|partcode|item|sku|model|code", re.I)
_NOT_DESC = re.compile(r"hsn|sac|sr\.?\s*no|s\.?\s*no|sl\.?\s*no|serial|qty|quantity|unit|uom|rate|price|amount|value|tax|gst|batch|"
                       r"cust(?:omer)?\.?\s*ord|order|date", re.I)
_HDR = {
    "hsn": re.compile(r"hsn|sac", re.I),
    "qty": re.compile(r"^qty|quantity|qnty|^nos\b|^pcs\b", re.I),
    "rate": re.compile(r"^(?:unit\s*)?(?:rate|price|mrp)(?!.*%)", re.I),
    "gst_rate": re.compile(r"gst\s*(?:per)?\s*%|tax\s*(?:per)?\s*%|gst\s*rate|tax\s*rate|igst\s*(?:per)?\s*%|cgst\s*(?:per)?\s*%|"
                           r"rate\s*of\s*tax", re.I),
    "taxable": re.compile(r"taxable|assessable|net\s*amount|^amount|^value|total\s*value", re.I),
}


def _map_header(row):
    cols = {}
    row = [re.sub(r"^[^A-Za-z0-9%]+", "", c or "") for c in row]
    for i, c in enumerate(row):
        for k, rx in _HDR.items():
            if k not in cols and rx.search(c or ""):
                cols[k] = i
                break
    for i, c in enumerate(row):                      # description: tier 1, else tier 2 (part code / item code)
        if _DESC1.search(c or "") and not re.search(r"^(?:hsn|sac)\b", c or "", re.I):
            cols["desc"] = i
            break
    else:
        for i, c in enumerate(row):
            if _DESC2.search(c or "") and not _NOT_DESC.search(c or ""):
                cols["desc"] = i
                break
    # a column explicitly called "taxable ..." beats "total value" / "net amount" (invoices with a trade-discount column)
    for i, c in enumerate(row):
        if re.search(r"taxable|assessable", c or "", re.I):
            cols["taxable"] = i
            break
    return cols


def _rate_cell(txt):
    """'Per%: 18.00 700.49' or '18%' or '18' -> 18.0"""
    m = re.search(r"%\s*:?\s*(\d+(?:\.\d+)?)", txt or "")
    if m:
        return float(m.group(1))
    return parse_amount(re.sub(r"%", "", txt or ""))


def _find_item_header(rows):
    """(header index, column map) of the item table inside a table's rows, or None."""
    for hi, row in enumerate(rows[:10]):
        cols = _map_header(row)
        if "desc" in cols and "taxable" in cols:
            return hi, cols
    return None


def _hsn_of(cell):
    m = re.search(r"(?<!\d)\d{8}(?!\d)", cell or "") or re.search(r"(?<!\d)\d{4,8}(?!\d)", cell or "")
    return m.group(0) if m else re.sub(r"\D", "", cell or "")


def lines_from_tables(tables):
    items = []
    for tb in tables:
        rows = tb["rows"]
        found = _find_item_header(rows)
        if not found:
            continue
        hi, cols = found
        for r in rows[hi + 1:]:
            if len(r) <= max(cols.values()):
                continue
            d = r[cols["desc"]]
            tx = parse_amount(r[cols["taxable"]])
            if not d or tx is None or tx <= 0 or re.match(r"(?i)\s*(total|sub)", d):
                continue
            d = re.sub(r"\s*(?<!\d)\d{8}(?!\d)\s*", " ", d).strip() or d
            items.append({
                "desc": d,
                "hsn": _hsn_of(r[cols["hsn"]]) if "hsn" in cols else "",
                "qty": (lambda v: v if v is not None and v < 1e6 else None)(parse_amount(r[cols["qty"]])) if "qty" in cols else None,
                "rate": parse_amount(r[cols["rate"]]) if "rate" in cols else None,
                "taxable": tx,
                "gst_rate": _rate_cell(r[cols["gst_rate"]]) if "gst_rate" in cols else None,
            })
        break
    return items


_TOTAL_ROW = re.compile(r"^\s*(?:grand\s*)?(?:sub\s*-?\s*)?total\b|^\s*(?:amount|total)\s+in\s+words|round(?:ing)?\s*off", re.I)


def raw_item_table(tables):
    """The item table exactly as printed: {"headers": [...], "rows": [[...]], "desc_header": "..."} or None.
    Every printed column is kept, whatever the supplier calls it. Continues over pages that repeat no header."""
    out = None
    for tb in tables:
        rows = tb["rows"]
        found = _find_item_header(rows)
        if found:
            if out:                                     # a second table with its own header: stop at the first
                break
            hi, cols = found
            hdr = [re.sub(r"\s+", " ", c or "").strip() for c in rows[hi]]
            body = rows[hi + 1:]
            out = {"cols": cols, "hdr": hdr, "rows": [], "width": len(hdr)}
        elif out and rows and len(rows[0]) == out["width"]:
            body = rows                                 # continuation page without a repeated header
        else:
            continue
        cols = out["cols"]
        for r in body:
            r = [re.sub(r"\s+", " ", c or "").strip() for c in r]
            if len(r) != out["width"] or not any(r):
                continue
            nonempty = [c for c in r if c]
            if _TOTAL_ROW.search(" ".join(nonempty[:2])) or max(len(c) for c in nonempty) > 140:
                if out["rows"]:
                    break
                continue
            dcol = cols.get("desc")
            if len(nonempty) == 1 and dcol is not None and r[dcol] and out["rows"] and not re.search(r"\d[\d,]*\.\d\d", r[dcol]):
                prev = out["rows"][-1]                  # wrapped description continues on the next row
                prev[dcol] = (prev[dcol] + " " + r[dcol]).strip()
                continue
            if cols.get("taxable") is not None and parse_amount(r[cols["taxable"]]) is None:
                if out["rows"]:                         # a row with no taxable amount after the items = the summary block
                    break
                continue
            out["rows"].append(r)
    if not out or not out["rows"]:
        return None
    keep = [i for i in range(out["width"]) if out["hdr"][i] or any(r[i] for r in out["rows"])]
    names, seen = [], {}
    for i in keep:
        n = out["hdr"][i] or f"Column {i + 1}"
        seen[n] = seen.get(n, 0) + 1
        names.append(n if seen[n] == 1 else f"{n} ({seen[n]})")
    dcol = out["cols"].get("desc")
    return {"headers": names, "rows": [[r[i] for i in keep] for r in out["rows"]],
            "desc_header": names[keep.index(dcol)] if dcol in keep else ""}


def _extract_one(text, tables, client_gstin="", scanned=False, tables_alt=None):
    """One reading of the invoice from one text (the cleaned OCR text, or a digital PDF's text)."""
    if scanned:
        text = ocr.normalize_ocr(text)
        text = ocr.repair_gstins(text, client_gstin)
    conf = {}
    printed_total = None
    sup, buy = assign_gstins(text, client_gstin)
    inv_no = find_invoice_no(text)
    date = find_invoice_date(text)
    t = find_totals(text)
    lines = lines_from_tables(tables)
    tbl_alt = lines_from_tables(tables_alt) if tables_alt else []
    alt_lines = ocr.text_items(text) if scanned else []
    alt2 = ocr.text_items2(text) if scanned else []
    if not lines and scanned:
        lines, alt_lines = alt_lines, []
    taxes = t["cgst"] + t["sgst"] + t["igst"] + t["cess"] + t.get("tcs", 0.0)
    taxable = t["taxable"]
    total = t["total"]
    if scanned and (taxable is None or taxes == 0):          # 'Total' row of the item table: taxable | tax | grand total
        tr = ocr.total_row(text)
        if tr:
            if taxable is None:
                taxable = tr[0]
                conf["taxable_value"] = 0.6
            if taxes == 0 and tr[1] > 0:
                inter = (sup[:2] != buy[:2]) if (sup and buy) else bool(ocr.amount_in_words(text, "igst"))
                if inter:
                    t["igst"] = tr[1]
                else:
                    t["cgst"] = t["sgst"] = round(tr[1] / 2, 2)
                taxes = tr[1]
                conf["igst"] = 0.6
            if total is None or (taxes > 0 and abs(total - taxable) <= 1.0):
                total = tr[2]
                printed_total = False
    if scanned and taxable is not None:                      # tax amounts printed in words ('IGST in Words: ...')
        for key, lab in (("igst", r"igst"), ("cgst", r"cgst"), ("sgst", r"[su]gst")):
            if t[key] == 0:
                w = ocr.amount_in_words(text, lab)
                if w and w > 0 and any(abs(taxable * r / 100 - w) <= 1.0 for r in (5, 12, 18, 28, 2.5, 6, 9, 14, 0.125, 1.5)):
                    t[key] = w
                    taxes += w
                    conf[key] = 0.6
                    if total is not None and abs(total - taxable) <= 1.0:
                        total, printed_total = None, False
    if taxable is not None and taxable <= 0:
        taxable = None
    if taxable is None:
        for cand in (lines, tbl_alt, alt2, alt_lines):        # taxable value from the item rows, if it fits the printed total
            sm = round(sum(l["taxable"] for l in cand), 2) if cand else 0
            if sm > 0 and (total is None or sm <= total + 0.01 and total <= sm * 1.29):
                taxable, lines = sm, cand
                conf["taxable_value"] = 0.6
                break
    if taxable is None and total is not None:
        taxable = round(total - taxes - t["round_off"], 2)
        conf["taxable_value"] = 0.4
    if t["igst"] > 0 and (t["cgst"] > 0 or t["sgst"] > 0) and abs(t["cgst"] + t["sgst"] - t["igst"]) <= 0.02:
        taxes -= t["cgst"] + t["sgst"]                      # halves derived by mistake next to a printed IGST figure
        t["cgst"] = t["sgst"] = 0.0
    if taxable is not None and total is not None and taxes == 0 and total - taxable > 1 and sup and buy:
        gap = round(total - taxable - t["round_off"], 2)      # tax not printed as a labelled line: derive it
        if sup[:2] != buy[:2]:
            t["igst"] = gap
        else:
            t["cgst"] = t["sgst"] = round(gap / 2, 2)
        taxes = gap
        conf["igst"] = 0.5
    if total is not None and taxable is not None and total + 0.01 < taxable:
        total = round(taxable + taxes + t["round_off"], 2)
        conf["total"] = 0.4
    if total is None and taxable is not None:
        total = round(taxable + taxes + t["round_off"], 2)
        conf["total"] = 0.4
        if scanned and t["round_off"] == 0 and 0 < abs(total - round(total)) <= 0.05:
            t["round_off"] = round(round(total) - total, 2)      # totals are normally rounded to a whole rupee
            total = float(round(total))
    ok = lambda L: bool(L) and taxable is not None and abs(sum(l["taxable"] for l in L) - taxable) <= max(2.0, taxable * 0.001)
    def repair(L):
        """One unreadable row amount (e.g. '2.50' for 28,312.50): the other rows plus the printed taxable value give it back."""
        if taxable is None or len(L) < 2:
            return L
        for i, ln in enumerate(L):
            need = round(taxable - sum(x["taxable"] for j, x in enumerate(L) if j != i), 2)
            if need > 0 and ln["taxable"] < need * 0.1:
                L = [dict(x) for x in L]
                L[i]["taxable"] = need
                return L
        return L
    chosen = None
    for cand in (lines, tbl_alt, alt2, alt_lines):
        if ok(cand):
            chosen = cand
            break
    if chosen is None:
        for cand in (lines, tbl_alt, alt2):
            if ok(repair(cand)):
                chosen = repair(cand)
                break
    lines = chosen or []
    if not ok(lines):
        lines = []                      # rows that do not add up to the printed taxable value are not trusted
    if scanned:
        for ln in lines:
            ln["desc"] = ocr.clean_desc(ln.get("desc"))
    has_disc = bool(re.search(r"trade\s*disc|disc\s*%|add\.?\s*disc", text, re.I))
    for ln in lines:
        if not has_disc and not ln.get("qty") and ln.get("rate") and ln.get("taxable"):
            q = ln["taxable"] / ln["rate"]
            if q >= 1 and abs(q - round(q)) <= 0.005 * q:
                ln["qty"] = float(round(q))
    irn = re.search(r"\b([0-9a-f]{64})\b", text)
    buyer_name = find_buyer_name(text)
    sup_name, sup_conf = find_supplier_name(text, sup)
    if scanned:
        names = ocr.company_names(text)
        cand = [n for n in names if n[0]]
        bn = ""
        m = re.search(r"(?i)(?:bill(?:ed)?\s*to|recipient|receiver)[^\n]*\n?[^\n]*", text)
        bm = ocr.company_names(m.group(0)) if m else []
        bn = bm[0][0] if bm else ""
        if not bn:
            bn = next((n[0] for n in cand if re.search(r"(?i)\bmobility\b", n[0])), "")
        if bn:
            buyer_name = bn
        others = [n for n in cand if not (bn and ocr.same_name(n[0], bn))]
        if others:
            sup_name, sup_conf = others[0][0], 0.7
    return {
        "supplier_name": sup_name, "sup_conf": sup_conf,
        "supplier_gstin": sup, "supplier_pan": pan_of(sup),
        "buyer_name": buyer_name, "buyer_gstin": buy,
        "invoice_no": inv_no, "invoice_date": date,
        "place_of_supply": find_pos(text, buy),
        "irn": irn.group(1) if irn else "",
        "lines": lines,
        "taxable_value": taxable, "cgst": t["cgst"], "sgst": t["sgst"], "igst": t["igst"], "cess": t["cess"],
        "round_off": t["round_off"], "total": total, "tcs": t.get("tcs", 0.0), "_conf": conf,
        "_printed": (t["total"] is not None) if printed_total is None else printed_total,
        "_names": [n[0] for n in ocr.company_names(text)] if scanned else [],
    }


def _arith(r):
    if r["total"] is None or r["taxable_value"] is None:
        return False
    calc = r["taxable_value"] + r["cgst"] + r["sgst"] + r["igst"] + r["cess"] + r["round_off"] + (r.get("tcs") or 0)
    return abs(calc - r["total"]) <= 0.02 or (float(r["total"]).is_integer() and abs(round(calc) - r["total"]) <= 0.02)


def _consistent(r):
    if not r.get("_printed") or r["total"] is None or r["taxable_value"] is None:
        return False
    calc = r["taxable_value"] + r["cgst"] + r["sgst"] + r["igst"] + r["cess"] + r["round_off"] + (r.get("tcs") or 0)
    return abs(calc - r["total"]) <= 0.02 or (float(r["total"]).is_integer() and abs(round(calc) - r["total"]) <= 0.02)


def _vote(vals):
    from collections import Counter
    vals = [v for v in vals if v not in (None, "", [])]
    if not vals:
        return None
    c = Counter(map(str, vals))
    top = max(c.values())
    for v in vals:                      # first (best-quality) reading wins a tie
        if c[str(v)] == top:
            return v


def extract_invoice(ext, client_gstin=""):
    """ext = extract_document() result -> invoice dict with per-field confidence.
    Scanned pages were OCR'd more than once; each reading is parsed and the fields are settled by majority vote,
    preferring readings whose amounts add up (taxable + tax = total)."""
    scanned = ext.get("method") in ("ocr", "mixed")
    tables = ext.get("tables", [])
    if scanned and not tables and ext.get("tables_fn"):
        try:
            tables = ext["tables_fn"]()
            ext["tables"] = tables
        except Exception:
            tables = []
    tables_alt = []
    if scanned and ext.get("tables_alt_fn"):
        try:
            tables_alt = ext["tables_alt_fn"]()
        except Exception:
            tables_alt = []
    reads = [_extract_one(ext["text"], tables, client_gstin, scanned, tables_alt)]
    first = reads[0]
    clean = (_consistent(first) and first["invoice_no"] and first["invoice_date"] and
             all(check_gstin(first[k])[0] for k in ("supplier_gstin", "buyer_gstin")))
    variants = ext.get("variants") or []
    if scanned and not clean and not variants and ext.get("variants_fn"):
        try:
            variants = ext["variants_fn"]()
        except Exception:
            variants = []
    for v in variants:
        try:
            reads.append(_extract_one(v, tables, client_gstin, True, tables_alt))
        except Exception:
            pass
    from collections import Counter
    sig = lambda r: tuple(round(r[k] or 0, 2) for k in ("taxable_value", "igst", "cgst", "sgst", "total"))
    cnt = Counter(sig(r) for r in reads)
    score = lambda r: 2 * int(_consistent(r)) + int(_arith(r))
    ranked = sorted(range(len(reads)), key=lambda i: (-score(reads[i]), -cnt[sig(reads[i])], i))
    good = [reads[i] for i in ranked if score(reads[i]) == score(reads[ranked[0]])]
    base = dict(good[0])
    for k in ("supplier_gstin", "buyer_gstin", "invoice_no", "invoice_date", "place_of_supply", "irn"):
        pick = _vote([r[k] for r in reads])
        if pick is not None:
            base[k] = pick
    if len(reads) > 1:
        pick = _vote([r["buyer_name"] for r in good if r["buyer_name"]])
        if pick:
            base["buyer_name"] = pick
        pick = ocr.vote_names([[n for n in r["_names"] if not ocr.same_name(n, base["buyer_name"])] for r in reads])
        if pick:
            base["supplier_name"] = pick
        if not base["lines"]:
            for r in good:
                if r["lines"]:
                    base["lines"] = r["lines"]
                    break
    base["supplier_pan"] = pan_of(base["supplier_gstin"])
    tv = base.get("taxable_value")
    base["lines"] = []
    for r in reads:
        if r["lines"] and tv is not None and abs(sum(l["taxable"] for l in r["lines"]) - tv) <= max(2.0, tv * 0.001):
            base["lines"] = r["lines"]
            break
    if not base.get("place_of_supply"):
        base["place_of_supply"] = find_pos(ext["text"], base["buyer_gstin"])
    conf = dict(base.pop("_conf", {}))
    sup_conf = base.pop("sup_conf", 0.0)
    inv = {k: base[k] for k in ("supplier_name", "supplier_gstin", "supplier_pan", "buyer_name", "buyer_gstin", "invoice_no",
                                "invoice_date", "place_of_supply", "irn", "lines", "taxable_value", "cgst", "sgst",
                                "igst", "cess", "round_off", "total")}
    if base.get("tcs"):
        inv["tcs"] = base["tcs"]
    raw = raw_item_table(tables)
    if raw:
        inv["raw_table"] = raw
    for k in ("supplier_gstin", "invoice_no", "invoice_date", "total", "taxable_value"):
        conf.setdefault(k, 0.85 if inv.get(k) else 0.0)
    if scanned:
        for k in list(conf):
            conf[k] = min(conf[k], 0.8)
        if len(reads) > 1 and not _consistent(base):
            conf["total"] = min(conf.get("total", 0.5), 0.45)
    conf.setdefault("supplier_name", sup_conf)
    inv["conf"] = {k: conf.get(k, 0.7) for k in conf}
    return inv
