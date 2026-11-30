"""Helpers that make the rule-based reader tolerate scanned / OCR text: cleaned amounts, repaired GSTINs, company names,
'Invoice No & Date' blocks and item rows rebuilt from text lines when no table could be detected."""
import difflib
import re

from .gst import GSTIN_RE, check_gstin, STATES
from .utils import parse_amount, parse_date

_TO_DIGIT = {"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "B": "8", "G": "6"}
_TO_ALPHA = {"0": "O", "1": "I", "2": "Z", "5": "S", "8": "B", "6": "G"}


def normalize_ocr(text):
    """Amounts split by OCR: '30833 .40' -> '30833.40', '39;223.72' -> '39,223.72', '1 ,228.98' -> '1,228.98'."""
    t = text or ""
    t = re.sub(r"[_\u2014\u2013\u2012\u2015]{2,}", " ", t)
    t = re.sub(r"(\d)\s+([.,])(\d{2})\b", r"\1\2\3", t)
    t = re.sub(r"(\d{1,3});(\d{3}\b)", r"\1,\2", t)
    t = re.sub(r"(\d),\s+(\d{3}\b)", r"\1,\2", t)
    return t


def _fix_gstin_token(tok):
    tok = tok.upper()
    if len(tok) != 15:
        return None
    out = []
    for i, c in enumerate(tok):
        if i in (0, 1, 7, 8, 9, 10):                    # digit positions
            out.append(_TO_DIGIT.get(c, c))
        elif i in (2, 3, 4, 5, 6, 11):                  # letter positions
            out.append(_TO_ALPHA.get(c, c))
        elif i == 13:
            out.append("Z" if c in "2Z7" else c)
        else:
            out.append(c)
    g = "".join(out)
    return g if GSTIN_RE.fullmatch(g) and g[:2] in STATES else None


def repair_gstins(text, client_gstin=""):
    """Replace OCR-damaged GSTINs by their corrected form; snap near-misses to the client's own GSTIN."""
    cg = (client_gstin or "").upper().strip()

    def fix(m):
        tok = m.group(0)
        if GSTIN_RE.fullmatch(tok.upper()) and check_gstin(tok)[0]:
            return tok
        if cg and len(tok) in (14, 15, 16) and difflib.SequenceMatcher(None, tok.upper(), cg).ratio() >= 0.86:
            return cg
        g = _fix_gstin_token(tok)
        return g or tok
    return re.sub(r"(?<![A-Za-z0-9])[0-9A-Za-z]{14,16}(?![A-Za-z0-9])", lambda m: fix(m) if re.search(r"\d", m.group(0)) and re.search(r"[A-Za-z]", m.group(0)) else m.group(0), text)


_CO_SUFFIX = r"(?i:PRIVATE\s+LIMITED|PVT\.?\s*LTD\.?|LIMITED|LTD\.?|LLP)"
_CO_RX = re.compile(r"((?:(?:[A-Z][A-Za-z&.\-()']*|&)\s+){1,7}" + _CO_SUFFIX + r")")
_LEAD = re.compile(r"^(?:tax|invoice|original|duplicate|triplicate|for|regd\.?|office|registered|by|m/s|ms|to|name|sold|bill|billed|details|of|the|ds|dap)\b[\s.:]*", re.I)


def _key(v):
    return re.sub(r"[^a-z]", "", v.lower())


def company_names(text):
    """Distinct company-looking phrases (up to 'Limited / Pvt Ltd'), best first: more repeats, 'For X' signatures count double."""
    found = []
    for m in _CO_RX.finditer(text):
        raw = re.sub(r"\s+", " ", m.group(1)).strip(" .:-")
        pre = text[max(0, m.start() - 40):m.start()].split("\n")[-1]
        if re.search(r"(?i)(?:formerly(?:\s+known)?(?:\s+as)?|payable\s+to|supplementary\s+to|known\s+as|previously(?:\s+as)?)\W*$", pre):
            continue
        bonus = 2 if re.match(r"(?i)for\s", raw) else 1
        v = raw
        for _ in range(3):
            v2 = _LEAD.sub("", v).strip()
            if v2 == v:
                break
            v = v2
        v = re.split(r"(?i)\bfor\s+", v)[-1].strip() if re.search(r"(?i)\bfor\s+\S", v) else v
        segs = [x.strip() for x in re.split(r"(?i)(?:(?<=limited)|(?<=ltd\.)|(?<=ltd))\s+(?=[A-Z])", v) if x.strip()]
        if len(segs) > 1:
            v = max(segs, key=len)
        ws = v.split()
        caps = [w for w in ws if w.isupper() and len(w) > 1]
        if len(caps) >= 3 and not ws[0].isupper():
            while ws and not ws[0].isupper():
                ws = ws[1:]
            v = " ".join(ws)
        words = re.findall(r"[A-Za-z]+", v)
        core = [w for w in words if w.lower() not in ("private", "limited", "pvt", "ltd", "llp")]
        if len(core) < 2 and sum(map(len, core)) < 8:
            continue
        if len(words) < 2 or sum(len(w) == 1 for w in words) > 1 or re.search(r"(?i)\b(formerly|known|previously|under|section|payable|cheque|supplementary)\b", v):
            continue
        ws = v.split()
        while ws and len(ws[0]) == 1:
            ws = ws[1:]
        v = " ".join(ws)
        k = _key(v)
        for f in found:                                   # merge near-identical / suffix-truncated spellings
            fk = f[3]
            if fk == k or fk.endswith(k) or k.endswith(fk) or difflib.SequenceMatcher(None, fk, k).ratio() >= 0.85:
                f[1] += bonus
                f[4][v] = f[4].get(v, 0) + bonus
                f[0] = max(f[4], key=lambda x: (f[4][x], -len(x)))
                f[3] = _key(f[0])
                break
        else:
            found.append([v, bonus, m.start(), k, {v: bonus}])
    return sorted(found, key=lambda x: (-x[1], x[2]))


def same_name(a, b):
    na, nb = re.sub(r"[^a-z]", "", (a or "").lower()), re.sub(r"[^a-z]", "", (b or "").lower())
    return bool(na and nb) and difflib.SequenceMatcher(None, na, nb).ratio() >= 0.8


_NO_DATE_BLOCK = re.compile(r"inv(?:oice)?\.?\s*no\.?\s*(?:&|and|/)\s*date", re.I)


def invoice_no_date_block(text):
    """Layouts that print 'Invoice No & Date' as a heading and the values underneath."""
    lines = text.splitlines()
    for i, l in enumerate(lines):
        if _NO_DATE_BLOCK.search(l):
            no = dt = None
            for nxt in [l[_NO_DATE_BLOCK.search(l).end():]] + lines[i + 1:i + 7]:
                if not no:
                    for t in re.findall(r"[A-Za-z0-9][A-Za-z0-9/\-]{5,24}", nxt):
                        if re.search(r"\d{5}", t) and not parse_date(t):
                            no = t
                            break
                if not dt and not re.search(r"(?i)order|p\.?o\.?\s*(?:no|date)|issue", nxt):
                    dt = parse_date(nxt)
            if no or dt:
                return no, dt
    return None, None


# ------------------------------------------------------------------ item rows from plain text
_HSN = re.compile(r"(?<!\d)(\d{8}|\d{6}|\d{4})(?!\d)")
_AMT = re.compile(r"(?<![\d.,])-?(?:\d{1,3}(?:,\d{2,3})+|\d+)\.\d{2}(?![\d])")
_RATES = (0.0, 0.25, 3.0, 5.0, 12.0, 18.0, 28.0)
_FOOT = re.compile(r"(?i)^\W*(?:grand\s*)?total\b|amount\s+in\s+words|total\s+invoice|terms\s+and\s+cond|^\W*sub\s*total|"
                   r"conditions|certified|rupees|tax\s+payable|bank\s+detail")


def amounts_in(line):
    return [parse_amount(x) for x in _AMT.findall(line)]


def solve_row(amts):
    """From the amounts printed on one item row find (taxable, tax_rate, line_total) when taxable x (1+rate) = total."""
    a = [x for x in amts if x is not None]
    if len(a) < 2:
        return None
    for g in reversed(a):
        for t in a:
            if 0 < t < g:
                for r in _RATES[1:]:
                    if abs(t * (1 + r / 100) - g) <= 1.0:
                        return t, r, g
    return None


def text_items(text):
    """Best-effort item rows from OCR text: a row starts at a line holding an HSN code; the amounts on that line (and the
    following continuation lines) are solved for taxable value / GST rate."""
    lines = [l for l in text.splitlines() if l.strip()]
    starts = [i for i, l in enumerate(lines) if re.search(r"(?<!\d)\d{8}(?!\d)", re.sub(_AMT, " ", l)) and not _FOOT.search(l)]
    items = []
    for n, s in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else min(len(lines), s + 4)
        block = []
        for j in range(s, min(end, s + 4)):
            if j > s and _FOOT.search(lines[j]):
                break
            block.append(lines[j])
        amts = []
        for b in block:
            amts += amounts_in(b)
        sol = solve_row(amts)
        first_amts = amounts_in(block[0])
        if sol:
            taxable, rate = sol[0], sol[1]
        elif first_amts:
            taxable, rate = first_amts[-1], None
        else:
            continue
        hsn_m = re.search(r"(?<!\d)(\d{8})(?!\d)", block[0]) or _HSN.search(re.sub(_AMT, " ", block[0]))
        hsn = hsn_m.group(1) if hsn_m else ""
        desc = " ".join(re.sub(_AMT, " ", re.sub(r"(?<!\d)\d{4,}(?!\d)", " ", b)) for b in block)
        words = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9/&.\-()]{1,}", desc)
                 if w.lower() not in ("nos", "pcs", "set", "box", "ea", "per", "rate", "no", "po", "order", "date", "sr")]
        desc = " ".join(words)[:90] or "Item"
        qm = re.search(r"(?<![\d.,])(\d{1,6}(?:\.\d+)?)\s*(?:nos|pcs|set|box|ea|kg|ltr|mtr|unit)s?\b", " ".join(block), re.I)
        it = {"desc": desc, "hsn": hsn, "qty": float(qm.group(1)) if qm else None, "rate": None,
              "taxable": taxable, "gst_rate": rate}
        q, r = fill_qty_rate(it, " ".join(block))
        if q:
            it["qty"], it["rate"] = q, r
        items.append(it)
    return items


def total_row(text):
    """The 'Total' row of the item table printed with several amounts: returns (taxable, tax, grand) when they reconcile."""
    best = None
    for l in text.splitlines():
        if re.match(r"^(?:\W*\w{1,2}\W+){0,2}total\b", l, re.I) and not re.search(r"(?i)words|invoice|value\s+of|pcs", l):
            a = amounts_in(l)
            if len(a) >= 3:
                sol = solve_row(a)
                if sol:
                    best = (sol[0], round(sol[2] - sol[0], 2), sol[2])
                    continue
                last = a[-1]                                  # last column is the tax amount: tax = rate % of an earlier amount
                for t in reversed(a[:-1]):
                    if t > last > 0 and any(abs(t * r / 100 - last) <= 1.0 for r in _RATES[1:]):
                        best = (t, last, round(t + last, 2))
                        break
    return best


# ------------------------------------------------------------------ amounts printed in words
_W = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
      "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
      "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
      "seventy": 70, "eighty": 80, "ninety": 90}
_SCALE = {"hundred": 100, "thousand": 1000, "lakh": 100000, "lakhs": 100000, "lac": 100000, "crore": 10000000, "crores": 10000000}


def _words_num(tokens):
    total, cur = 0, 0
    for w in tokens:
        if w in _W:
            cur += _W[w]
        elif w == "hundred":
            cur = max(cur, 1) * 100
        elif w in _SCALE:
            total += max(cur, 1) * _SCALE[w]
            cur = 0
    return total + cur


def words_to_amount(s):
    """'SEVEN THOUSAND SIXTY RUPEES TWENTY SIX PAISE' -> 7060.26 ; None when it cannot be understood."""
    vocab = list(_W) + list(_SCALE) + ["rupees", "rupee", "paise", "paisa", "only", "and", "nil", "rs"]
    toks = []
    for w in re.findall(r"[A-Za-z]+", s.lower()):
        if w in vocab:
            toks.append(w)
        else:
            m = difflib.get_close_matches(w, vocab, n=1, cutoff=0.8)
            if m:
                toks.append(m[0])
    if not toks or "nil" in toks:
        return None
    rup, paise = [], []
    cur = rup
    for w in toks:
        if w in ("rupees", "rupee", "rs"):
            if rup:
                cur = paise
        elif w in ("paise", "paisa", "only", "and"):
            continue
        else:
            cur.append(w)
    r, p = _words_num(rup), _words_num(paise)
    if not r and not p:
        return None
    return round(r + p / 100.0, 2)


def amount_in_words(text, label):
    """Amount from a line like '<label> in Words: ... RUPEES ... PAISE' (continued on the next line when it wraps)."""
    lines = text.splitlines()
    for i, l in enumerate(lines):
        m = re.search(label + r"[^\n]*?in\s*words\s*[:\-]?\s*(.*)$", l, re.I)
        if m:
            seg = m.group(1)
            if not re.search(r"(?i)paise|only|nil", seg) and i + 1 < len(lines):
                seg += " " + lines[i + 1]
            return words_to_amount(seg)
    return None


def vote_names(lists):
    """Majority vote over company names read in several OCR passes; a truncated spelling counts for the longer one."""
    groups = []                                   # [name, count, key]
    for lst in lists:
        for n in lst:
            k = _key(n)
            for g in groups:
                if g[2] == k or g[2].endswith(k) or k.endswith(g[2]):
                    g[1] += 1
                    if len(k) > len(g[2]):
                        g[0], g[2] = n, k
                    break
            else:
                groups.append([n, 1, k])
    return max(groups, key=lambda g: g[1])[0] if groups else None


def fill_qty_rate(item, block_text):
    """Find (qty, rate) among the numbers of an item row such that qty x rate is the row's gross value (taxable, or before discount)."""
    nums = []
    for tok in re.findall(r"(?<![\d,.])\d{1,3}(?:,\d{3})*(?:\.\d+)?(?![\d,])", block_text):
        v = parse_amount(tok)
        if v:
            nums.append(v)
    gross = [x for x in nums if x >= (item["taxable"] or 0) * 0.999]
    for q in sorted(nums, key=lambda x: (x == 1, nums.index(x))):
        if q <= 0 or q > 100000 or q in gross or q != int(q) and len(str(q).split(".")[-1]) > 3:
            continue
        for r in sorted(nums, key=lambda x: x in gross):          # a rate that equals the row's own amount is the last resort
            if r is q or r <= 0:
                continue
            if any(abs(q * r - g) <= max(0.6, g * 0.002) for g in gross + [item["taxable"]]) and q * r >= item["taxable"] * 0.999:
                return q, r
    return None, None


def text_items2(text):
    """Item rows that carry no HSN on the amount line (HSN printed on the next line): found from 'taxable ... rate ... tax' figures."""
    lines = [l for l in text.splitlines() if l.strip()]
    items = []
    for i, l in enumerate(lines):
        if _FOOT.search(l) or re.search(r"(?i)\b(total|gst\s+@|tax\s+collected)", l):
            continue
        a = amounts_in(l)
        if len(a) < 3:
            continue
        sol = None
        last = a[-1]
        for t in reversed(a[:-1]):
            if t > last > 0:
                for r in _RATES[1:]:
                    if abs(t * r / 100 - last) <= 1.0:
                        sol = (t, r)
                        break
            if sol:
                break
        if not sol:                      # tax amount unreadable: a figure printed twice (value, taxable) next to a GST rate
            rates = [float(x) for x in re.findall(r"(?<![\d.])(\d{1,2}(?:\.\d+)?)(?:0)?\b", " ".join(re.findall(r"(?<![\d.,])\d{1,2}\.\d{2}(?![\d])", l)))]
            rr = [x for x in rates if x in _RATES[1:]]
            dup = [x for x in a if a.count(x) >= 2 and x > 100]
            if rr and dup:
                sol = (dup[0], rr[0])
            elif rr:                     # qty x rate reproduces an amount printed on the row
                ints = [float(x) for x in re.findall(r"(?<![\d.,])\d{1,5}(?![\d.,])", l)]
                for q in ints:
                    for r in a:
                        hit = [x for x in a if x > r and abs(q * r - x) <= 0.6]
                        if q > 0 and r > 0 and hit:
                            sol = (hit[0], rr[0])
                            break
                    if sol:
                        break
        if not sol:
            continue
        block = [l] + lines[i + 1:i + 4]
        hsn = ""
        for b in block[1:]:
            m = re.search(r"(?<!\d)(\d{8})(?!\d)", b)
            if m:
                hsn = m.group(1)
                break
        desc = " ".join(w for w in re.findall(r"[A-Za-z][A-Za-z0-9/&.\-()]{1,}", " ".join(re.sub(_AMT, " ", b) for b in block[:2]))
                        if w.lower() not in ("igst", "cgst", "sgst", "no", "nos", "pcs", "per", "rate"))[:90] or "Item"
        it = {"desc": desc, "hsn": hsn, "qty": None, "rate": None, "taxable": sol[0], "gst_rate": sol[1]}
        it["qty"], it["rate"] = fill_qty_rate(it, l)
        items.append(it)
    return items


def clean_desc(d):
    """Drop OCR debris from a description: stray symbols, 1-3 letter lower-case fragments, a leading serial number."""
    toks = []
    for t in (d or "").split():
        if re.search(r"[\\|;~\u201c\u201d]", t):
            t = re.sub(r"^.*[\\|;~\u201c\u201d]", "", t)
            if not t:
                continue
        if re.fullmatch(r"[a-z]{1,3}", t) and t not in ("and", "of", "for", "with", "to", "rh", "lh"):
            continue
        toks.append(t)
    while toks and re.fullmatch(r"\d{1,2}[\W_]*", toks[0]) and len(toks) > 2:
        toks.pop(0)
    toks = [re.sub(r"^\d(?=[A-Z]{2})", "", t) for t in toks]
    return " ".join(toks).strip(" -:,.") or d
