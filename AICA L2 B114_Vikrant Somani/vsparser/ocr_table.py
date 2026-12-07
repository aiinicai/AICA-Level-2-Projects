"""Rebuilds the item table of a scanned invoice from the position of every OCR'd word, so that description / HSN / qty /
rate / taxable and every other printed column are read the same way as on a digital PDF."""
import re
import statistics

_KEY = re.compile(r"^(?:hsn|sac|qty|quantity|unit|uom|rate|price|mrp|taxable|amount|value|description|desc|particulars|goods|part|"
                  r"igst|cgst|sgst|gst|total|disc\w*|net|batch|code|material)\W*$", re.I)
_DEC = re.compile(r"(?<![\d.,])\d{1,3}(?:,\d{2,3})*\.\d{2}(?!\d)")
_HSN = re.compile(r"(?<!\d)\d{8}(?!\d)")
_FOOT = re.compile(r"^\W*(?:grand\s+)?(?:sub\s*)?total\b|amount\s+in\s+words|terms\s+(?:and|&)|certified|^\W*note\b|"
                   r"payable\s+amount|taxable\s+(?:value|amount)\s+\d|bank\s+detail|e\.?\s*&\s*o\.?e", re.I)


def _lines(words):
    ws = sorted(words, key=lambda w: w["top"] + w["height"] / 2)
    if not ws:
        return [], 0
    med_h = statistics.median(w["height"] for w in ws) or 20
    lines, cur, cy = [], [], None
    for w in ws:
        y = w["top"] + w["height"] / 2
        if cur and abs(y - cy) > 0.6 * med_h:
            lines.append(sorted(cur, key=lambda a: a["left"]))
            cur = []
        cur.append(w)
        cy = sum(a["top"] + a["height"] / 2 for a in cur) / len(cur)
    if cur:
        lines.append(sorted(cur, key=lambda a: a["left"]))
    return lines, med_h


def _clean(t):
    t = re.sub(r"[|\[\]{}_]+", " ", t)
    t = re.sub(r"(\d)\s*\)\s*$", r"\1", t.strip())
    return re.sub(r"\s+", " ", t).strip()


def _kind(name):
    n = name.lower()
    if re.search(r"taxable|assessable", n):
        return "taxable"
    if re.search(r"hsn|sac", n) and not re.search(r"desc", n):
        return "hsn"
    if re.search(r"\bqty|quantity|qnty", n):
        return "qty"
    if re.search(r"\b(?:rate|price|mrp)\b", n) and "%" not in n and "tax" not in n:
        return "rate"
    return ""


def _cell(txt, kind):
    """Trim a numeric column's cell to the figure it is meant to hold (OCR drags neighbouring text into it)."""
    if not kind or not txt:
        return txt
    if kind == "hsn":
        m = re.search(r"(?<!\d)\d{8}(?!\d)", txt) or re.search(r"(?<!\d)\d{4,8}(?!\d)", txt)
        return m.group(0) if m else txt
    toks = [t.strip(")(:;") for t in txt.split()]
    if kind == "qty":
        for t in toks:
            if re.fullmatch(r"\d+(?:\.\d+)?", t):
                return t
        return txt
    dec = [t for t in toks if re.fullmatch(r"-?(?:\d{1,3}(?:,\d{2,3})+|\d+)\.\d{2}", t)]
    return dec[-1] if dec else txt


def table_from_words(words, page=1, by="hsn"):
    """words: [{text,left,top,width,height}] -> {"page", "rows": [header, row, ...]} or None."""
    lines, h = _lines([w for w in words if w["text"].strip()])
    if len(lines) < 4:
        return None
    # header = first line with >=3 header keywords that is followed (soon) by a line holding an 8-digit HSN
    h0 = d0 = None
    for i, ln in enumerate(lines):
        if sum(bool(_KEY.match(w["text"])) for w in ln) >= 3:
            for j in range(i + 1, min(i + 7, len(lines))):
                tj = " ".join(w["text"] for w in lines[j])
                if _HSN.search(tj) or len(_DEC.findall(tj)) >= 3:
                    h0, d0 = i, j
                    break
            if h0 is not None:
                break
    if h0 is None:
        return None
    band = [w for ln in lines[h0:d0] for w in ln]
    gap = 0.55 * h
    clusters = []
    for w in sorted(band, key=lambda a: a["left"]):
        l, r = w["left"], w["left"] + w["width"]
        for c in clusters:
            if l <= c["r"] + gap and r >= c["l"] - gap:
                c["l"], c["r"] = min(c["l"], l), max(c["r"], r)
                c["w"].append(w)
                break
        else:
            clusters.append({"l": l, "r": r, "w": [w]})
    clusters.sort(key=lambda c: c["l"])
    merged = []                                       # clusters grown into each other after merging
    for c in clusters:
        if merged and c["l"] <= merged[-1]["r"] + gap:
            m = merged[-1]
            m["l"], m["r"] = min(m["l"], c["l"]), max(m["r"], c["r"])
            m["w"] += c["w"]
        else:
            merged.append(c)
    clusters = merged
    names = [_clean(" ".join(w["text"] for w in sorted(c["w"], key=lambda a: (round(a["top"] / h), a["left"])))) for c in clusters]
    cuts = [(clusters[k]["r"] + clusters[k + 1]["l"]) / 2 for k in range(len(clusters) - 1)]

    def col_of(w):
        x = w["left"] + w["width"] / 2
        for k, c in enumerate(cuts):
            if x < c:
                return k
        return len(clusters) - 1

    body, prev_y, extra = [], None, 0
    for ln in lines[d0:]:
        txt = " ".join(w["text"] for w in ln)
        if _FOOT.search(txt) and body:
            break
        y = sum(w["top"] + w["height"] / 2 for w in ln) / len(ln)
        has_hsn = bool(_HSN.search(txt)) or len(_DEC.findall(txt)) >= 3
        if body and not has_hsn:
            extra += 1
            if (prev_y is not None and y - prev_y > 2.4 * h) or extra > 4 or re.search(
                    r"(?i)received|verified|contents|signator|\bwords\b|rupees", txt):
                break
        else:
            extra = 0
        prev_y = y
        body.append(ln)
    rows, cur = [], None
    for ln in body:
        txt = " ".join(w["text"] for w in ln)
        starts = (len(_DEC.findall(txt)) >= 3) if by == "amounts" else bool(_HSN.search(txt))
        if starts or (cur is None and by == "hsn" and False):
            cur = [[] for _ in clusters]
            rows.append(cur)
        if cur is None:
            continue
        for w in ln:
            cur[col_of(w)].append(w["text"])
    kinds = [_kind(n) for n in names]
    out = [[_cell(_clean(" ".join(c)), kinds[k]) for k, c in enumerate(r)] for r in rows]
    if not out:
        return None
    return {"page": page, "rows": [names] + out}
