"""Reads an invoice in any common layout: digital PDF, scan, or phone photo.

1. Photos are straightened first: the page is found on the desk, flattened and its shadows removed.
2. Text comes from the PDF itself, or from a neural network (RapidOCR) for scans and photos.
3. Fields are found by their labels, using many wordings ("Invoice No", "Bill No", "Document No"...).
4. Amounts are cross-checked: taxable value + tax must equal the total, otherwise the app asks the auditor.
"""
import base64, datetime as dt, io, itertools, json, re, tempfile
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np, pymupdf, zxingcpp
from rapidfuzz import fuzz
from gst_utils import gstin_is_valid

IMAGES = (".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff")
MAX_PAGES = 10
GAP = 60            # space left between pages when they are stacked


@dataclass
class Field:
    value: object = None
    confidence: float = 0.0
    box: tuple = None                 # position on its page, used for highlighting
    page: int = 0


@dataclass
class Invoice:
    file: str
    path: str                         # what the app shows; for photos this is the straightened copy
    scanned: bool = False
    photo: bool = False
    pages: int = 1
    fields: dict = field(default_factory=dict)
    rates: dict = field(default_factory=dict)
    qr: dict = None
    qr_status: str = "No QR code found - check applicability"
    error: str = ""
    corrections: dict = field(default_factory=dict)   # field -> (value the AI read, its confidence)

    def get(self, name):
        f = self.fields.get(name)
        return f.value if f else None


@dataclass
class Seg:
    """A phrase on the page."""
    x0: float; y0: float; x1: float; y1: float; text: str; score: float = 1.0
    @property
    def cy(self): return (self.y0 + self.y1) / 2
    @property
    def h(self): return self.y1 - self.y0


# ================================================================== 1. photos
def straighten(img, find_page=True):
    """Finds the sheet of paper in a photo, flattens it and evens out the light."""
    import cv2
    H, W = img.shape[:2]; k = 900 / max(H, W); small = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA); h, w = small.shape[:2]
    lab = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_RGB2LAB), (7, 7), 0); light = lab[..., 0]; colour = np.abs(lab[..., 1:].astype(int) - 128).sum(2).clip(0, 255).astype(np.uint8)
    def edge_contrast(q):
        """How clearly the paper is separated from the table along its weakest side."""
        c = q.mean(0); worst = []
        for i in range(4):
            a, b = q[i], q[(i + 1) % 4]; n = np.array([b[1] - a[1], a[0] - b[0]], float); n /= np.linalg.norm(n) + 1e-6; n = n if (c - (a + b) / 2) @ n > 0 else -n
            pts = a + (b - a) * np.linspace(.08, .92, 40)[:, None]; inn, out = (pts + 7 * n).round().astype(int), (pts - 7 * n).round().astype(int)
            ok = (out[:, 0] >= 0) & (out[:, 1] >= 0) & (out[:, 0] < w) & (out[:, 1] < h) & (inn[:, 0] >= 0) & (inn[:, 1] >= 0) & (inn[:, 0] < w) & (inn[:, 1] < h)
            if ok.sum() < 20: worst.append(6.0); continue                      # this side runs out of the picture
            i1, o1 = inn[ok], out[ok]; diff = lab[i1[:, 1], i1[:, 0]].astype(float) - lab[o1[:, 1], o1[:, 0]].astype(float)
            worst.append(np.median(np.maximum(diff[:, 0], np.abs(diff[:, 1:]).sum(1))))
        return min(worst)
    best, top = None, 0
    levels = [cv2.threshold(light, 0, 255, cv2.THRESH_OTSU)[0]] + list(np.percentile(light, (15, 25, 35, 45, 55, 65, 75)))
    masks = [cv2.threshold(light, t, 255, cv2.THRESH_BINARY)[1] for t in levels] + [cv2.threshold(colour, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]]
    for lo, hi in ((10, 30), (25, 80)):
        edges = cv2.dilate(cv2.Canny(light, lo, hi), np.ones((3, 3), np.uint8)); filled = np.zeros_like(light)
        for c in cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]: cv2.drawContours(filled, [c], -1, 255, -1)
        masks.append(filled)
    for m in masks:
        m = cv2.morphologyEx(cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((17, 17), np.uint8)), cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
        for c in cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            hull = cv2.convexHull(c); area = cv2.contourArea(hull)
            if not .12 * h * w < area < .985 * h * w: continue
            for e in (.01, .02, .03, .05):
                q = cv2.approxPolyDP(hull, e * cv2.arcLength(hull, True), True)
                if len(q) == 4: break
            if len(q) != 4: continue
            q = q.reshape(4, 2).astype(float); fit = area / max(1, cv2.contourArea(cv2.boxPoints(cv2.minAreaRect(hull)))); clear = edge_contrast(q)
            if fit > .68 and clear > 5 and (sc := (area / (h * w)) ** .5 * fit * min(clear, 30)) > top: best, top = q / k, sc
    if best is not None and find_page:
        s, d = best.sum(1), np.diff(best, axis=1)[:, 0]; q = np.float32([best[s.argmin()], best[d.argmin()], best[s.argmax()], best[d.argmax()]])
        dist = lambda a, b: float(np.linalg.norm(q[a] - q[b])); w2, h2 = int(max(dist(0, 1), dist(3, 2))), int(max(dist(0, 3), dist(1, 2)))
        img = cv2.warpPerspective(img, cv2.getPerspectiveTransform(q, np.float32([[0, 0], [w2, 0], [w2, h2], [0, h2]])), (w2, h2), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    H, W = img.shape[:2]; k = 1700 / W if not 1300 <= W <= 2200 else 1
    if k != 1: img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    tiny = cv2.resize(img, None, fx=.2, fy=.2, interpolation=cv2.INTER_AREA); paper = cv2.GaussianBlur(cv2.dilate(tiny, np.ones((9, 9), np.uint8)), (0, 0), 6)
    flat = cv2.divide(img, cv2.resize(paper, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_LINEAR), scale=248)
    return cv2.addWeighted(flat, 1.5, cv2.GaussianBlur(flat, (0, 0), 1.6), -.5, 0)


def looks_like_photo(img):
    """A scan has a white border; a photo of a page usually shows the table around it."""
    g = img.mean(2); b = max(4, int(min(g.shape) * .015)); edge = np.concatenate([g[:b].ravel(), g[-b:].ravel(), g[:, :b].ravel(), g[:, -b:].ravel()])
    return np.median(edge) < 185


# ================================================================== 2. text
_ocr = None


def _read_image(img):
    global _ocr
    if _ocr is None:
        import logging
        from rapidocr import RapidOCR
        logging.disable(logging.WARNING); _ocr = RapidOCR()
    r = _ocr(img)
    if r.boxes is None: return []
    return [Seg(b[:, 0].min(), b[:, 1].min(), b[:, 0].max(), b[:, 1].max(), t, float(s)) for b, t, s in zip(np.asarray(r.boxes), r.txts, r.scores)]


TOP = r"invoice\s*(no|num|date)|bill\s*(no|num|date)|inv\.?\s*(no|dt)|gst\s*(in|no)|\bdated?\b|tax\s*invoice"
BOTTOM = r"total|payable|[csi]gst\s*@?\s*\d|amount\s*due|signatory|e\.?\s*&\s*o"


def _upside_down(segs):
    a = [s.cy for s in segs if re.search(TOP, s.text, re.I)]; b = [s.cy for s in segs if re.search(BOTTOM, s.text, re.I)]
    return bool(a and b) and np.median(a) > np.median(b)


def read_upright(img):
    """OCR, turning the page if it was scanned or photographed sideways or upside down."""
    segs = _read_image(img); long = [s for s in segs if len(s.text) > 5]
    if long and sum(s.h > 1.4 * (s.x1 - s.x0) for s in long) > len(long) / 2: img = np.ascontiguousarray(np.rot90(img, -1)); segs = _read_image(img)
    if _upside_down(segs): img = np.ascontiguousarray(np.rot90(img, 2)); segs = _read_image(img)
    return img, segs


def _digital(page):
    """Joins the words of a digital PDF into phrases, line by line."""
    words = sorted(page.get_text("words"), key=lambda w: (w[1] + w[3]) / 2); lines = []
    for w in words:
        c, h = (w[1] + w[3]) / 2, w[3] - w[1]
        if lines and abs(lines[-1][0] - c) < .35 * h: lines[-1][1].append(w)
        else: lines.append([c, [w]])
    out = []
    for _, ws in lines:
        s = None
        for x0, y0, x1, y1, t, *_ in sorted(ws, key=lambda w: w[0]):
            char = (x1 - x0) / max(1, len(t))
            if s and -2 < x0 - s.x1 < max(2.5, 1.12 * char if len(t) > 1 else .42 * (y1 - y0)): s.x1, s.text, s.y0, s.y1 = x1, s.text + " " + t, min(s.y0, y0), max(s.y1, y1)
            else: s = Seg(x0, y0, x1, y1, t); out.append(s)
    return out


# ================================================================== 3. fields
MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
DATE = re.compile(rf"(?<!\d)(\d{{4}}-\d{{1,2}}-\d{{1,2}}|\d{{1,2}}(?:st|nd|rd|th)?\s?[-/. ,]\s?{MONTH}\.?\s?[-/. ,']{{1,2}}\s?(?:\d{{4}}|\d{{2}})|{MONTH}\.?\s?\d{{1,2}}(?:st|nd|rd|th)?\s?,?\s?\d{{4}}|\d{{1,2}}\s?[-/.]\s?\d{{1,2}}\s?[-/.]\s?(?:\d{{4}}|\d{{2}}))(?!\d)", re.I)
MONEY = re.compile(r"(?<![\d.,/-])(\d[\d,.]*[.,]\s?\d{2})(?![\d%]|\s?%|[.,/-]\d)")
WHOLE = re.compile(r"(?<![\d.,/-])(\d{1,3}(?:,\d{2,3})+|\d+)(?=\s*/-|\s*/=|\s*only|\s*$)", re.I)
NUMBER = re.compile(r"^[\s:.#\-–]*((?=[A-Z0-9/\\_.-]*\d)[A-Z0-9][A-Z0-9/\\_.-]*)", re.I)
NOT_INVOICE = r"\b(order|p\.?o|l\.?\s?r|lorry|challan|ack|account|a/c|vehicle|truck|phone|ph|mob|pan|gst|e-?way|delivery|dispatch|customer|room|irn|state|hsn|sac|sl|s|sr|batch|bank|ifsc)\b\.?\s*$"
INVOICE_LABELS = [r"(tax\s*)?invoice\s*(no|number|num|#)\.?", r"document\s*(no|number)\b\.?", r"\binv\.?\s*(no|number|#)\.?", r"\bbill\s*(no|number|#)\.?", r"\b(cash|credit)?\s*memo\s*(no|number)\.?", r"\b(receipt|voucher|folio)\s*(no|number)\.?",
                  r"\binvoice\s*[:#]", r"^\s*number\s*[:#]?", r"^\s*no\b\.?\s*:?", r"^\s*(our\s*)?ref(erence)?\b\.?\s*(no)?\.?"]
DATE_LABELS = [r"(invoice|document|bill|inv\.?|memo|receipt)\s*(date|dt|dated)\b\.?", r"date\s*of\s*(issue|invoice|bill|supply)", r"issued?\s*(date|on)", r"\bdated\b", r"^\W*[^\x00-\x7F]*\s*/?\s*date\b", r"(?<![a-z])date\b", r"(?<![a-z])dt\b\.?"]
NOT_DATE = r"\b(due|l\.?\s?r\.?|lorry|ack\.?|challan|delivery|order|arrival|departure|period|expiry|valid|dispatch|payment|e-?way)\s*$"
TOTALS = [(3, r"grand\s*total|invoice\s*total|total\s*invoice|tot(al)?\.?\s*inv|net\s*payable|(amount|amt)\s*(payable|due)|total\s*(amount\s*)?(payable|due)|balance\s*due|(bill|invoice|net)\s*(amount|amt|value)\b|total\s*after\s*tax|total\s*amount\b(?!\s*before)"),
          (2, r"\btotal\b(?!\s*(tax\b|taxable|before|excl|cgst|sgst|igst|gst|qty|quantity|items|pcs))|current.{0,12}charges")]
TAXABLE = r"tax.?a?ble|sub\s*-?\s*total|before\s*tax|exclu\w*\s*(of\s*)?tax|assessable|basic\s*(amount|value|amt)|net\s*(amount|amt|value)\b|gross\s*(amount|amt|value)"
TAXES = {"cgst": r"\bc\s?gst\b|central\s*(gst|tax)", "sgst": r"\b(s|ut)\s?gst\b|state\s*(gst|tax)|\bsgst/utgst", "igst": r"\bi\s?gst\b|integrated\s*(gst|tax)"}
HEAD = r"\b(qty|quantity|rate|amount|amt|hsn|sac|value|charges?|price|weight|freight|total|unit|per|disc)\b"
NAME_WORDS = r"\b(pvt|private|limited|ltd|llp|co|company|traders?|trading|industr\w+|enterprises?|works|suppliers?|services?|station|hotel|electricals?|transport\w*|associates|mart|stores?|house|agenc\w+|solutions|tool\w*|lubricants|steels?|engineer\w+|roadlines|caterers|residency|and co|& co|sons|brothers|corporation|chemicals|polymers|packaging|media|computers|motors|garage|press|printers?)\b"
NOT_NAME = r"invoice|\bbill\b|memo|original|duplicate|recipient|\bgst|sample|receipt|\bdate|total|address|details|\bphone|\bplot\b|\broad\b|@|signator|customer|buyer|consignee|^\W*(to|m/s|from|party|company|guest)\b|description|particulars|amount|payable|terms|subject to"


def to_amount(text):
    d = re.sub(r"\D", "", text); return int(d) / 100 if d else None


def to_date(text):
    t = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", text.strip(), flags=re.I); parts = [p for p in re.split(r"[-/. ,']+", re.sub(r"(?<=\d)(?=[A-Za-z])|(?<=[A-Za-z])(?=\d)", " ", t)) if p]
    if len(parts) != 3: return None
    if parts[0].isalpha(): parts = [parts[1], parts[0], parts[2]]
    if len(parts[0]) == 4: parts = parts[::-1]
    try:
        m = dt.datetime.strptime(parts[1][:3], "%b").month if parts[1][0].isalpha() else int(parts[1]); y = int(parts[2]); return dt.date(y + 2000 if y < 100 else y, m, int(parts[0]))
    except ValueError: return None


_D, _L = str.maketrans("OQDILSBGZT", "0001158627"), str.maketrans("0158624", "OISBGZA")


def fix_gstin(g):
    """OCR often confuses O/0, I/1, S/5. The position says which is right; the check digit confirms it."""
    f = g[:2].translate(_D) + g[2:7].translate(_L) + g[7:11].translate(_D) + g[11].translate(_L) + g[12] + "Z" + g[14]
    for c in {f, f[:12] + f[12].translate(_D) + f[13:], f[:12] + f[12].translate(_L) + f[13:]}:
        if gstin_is_valid(c): return c
    return None


class Page:
    """Looks up labels and values among the phrases of the whole document."""
    def __init__(self, segs): self.segs = sorted(segs, key=lambda s: (s.cy, s.x0))
    def right(self, s): return sorted((o for o in self.segs if o is not s and abs(o.cy - s.cy) < .55 * max(min(o.h, s.h), 6) and o.x0 > s.x1 - 4), key=lambda o: o.x0)
    def below(self, s, reach=3.2): return sorted((o for o in self.segs if .4 * s.h < o.cy - s.cy < reach * max(s.h, 9) and o.x0 < s.x1 + 12 and o.x1 > s.x0 - 12), key=lambda o: (round((o.cy - s.cy) / 4), abs(o.x0 - s.x0)))

    def value(self, labels, pick, avoid, start_only=True):
        """The value after a label, to its right, or under it. Earlier wordings win, then the one higher on the page."""
        for lab in labels:
            for s in self.segs:
                for m in re.finditer(lab, s.text, re.I):
                    if re.search(avoid, s.text[:m.start()].strip(" ./:-"), re.I): continue
                    v = pick(s.text[m.end():])
                    if v: return s, v, s.score * .98
                    if len(s.text[m.end():].strip(" .:#-")) > 3: continue
                    near = self.right(s)[:1]; near += [o for o in self.right(s)[1:2] if near and len(near[0].text.strip(" :.-")) < 2]
                    for o in near:
                        if v := pick(o.text): return o, v, o.score * .97
                    for o in self.below(s)[:1]:
                        if v := pick(o.text): return o, v, o.score * .95
        return None


def _money(s, whole=False):
    """Every amount printed inside a phrase."""
    t = DATE.sub(lambda m: " " * len(m.group()), s.text); out = [(to_amount(m.group(1)), s) for m in MONEY.finditer(t)]
    if not out and whole: out = [(float(m.group(1).replace(",", "")), s) for m in WHOLE.finditer(t)]
    return out


def _amounts(pg, F, rates):
    """Collects the possible figures for each amount, then keeps the set that adds up."""
    whole = not any(_money(s) for s in pg.segs); every = [a for s in pg.segs for a in _money(s, whole)]
    def near(pattern, down):
        got = []
        for s in pg.segs:
            m = re.search(pattern, s.text, re.I)
            if not m: continue
            got += [(v, o) for v, o in _money(Seg(s.x0, s.y0, s.x1, s.y1, " " * 0 + s.text[m.end():], s.score), whole)]
            got = [(v, s if o not in pg.segs else o) for v, o in got]
            row = [a for o in pg.right(s) for a in _money(o, whole)]; got += row
            if not row or down: got += [a for o in pg.segs if s.cy + .4 * s.h < o.cy < s.cy + down * max(s.h, 9) and o.x0 < s.x1 + 14 and o.x1 > s.x0 - 14 for a in _money(o, whole)]
        return list({(v, id(o)): (v, o) for v, o in got}.values())
    totals = [(rank, v, o) for rank, p in TOTALS for v, o in near(p, 4)]; base = near(TAXABLE, 14); tax = {t: near(p, 4) for t, p in TAXES.items()}
    has_tax = any(re.search(p, s.text, re.I) for s in pg.segs for p in TAXES.values()); nil = [(0.0, None)]; best = None
    def offer(score, T, t, c, s, i, conf):
        nonlocal best
        if best is None or score > best[0]: best = (score, dict(total=T, taxable=t, cgst=c, sgst=s, igst=i), conf)
    uniq = lambda xs: list({v: (v, o) for v, o in xs}.values())[:14]
    B = uniq(base); C, S, I = (uniq([x for x in tax[t] if x[0] > 0]) for t in ("cgst", "sgst", "igst"))
    for rank, T, o in {(r, v): (r, v, o) for r, v, o in totals}.values():
        for t in B:
            for c, s, i in itertools.chain(itertools.product(C, S, nil), itertools.product(nil, nil, I)):
                if not 0 < c[0] + s[0] + i[0] < .45 * t[0] or (c[0] and abs(c[0] - s[0]) > .05 * c[0] + .02): continue
                gap = abs(t[0] + c[0] + s[0] + i[0] - T)
                if gap <= 1: offer((T, 2, rank, -gap), (T, o), t, c, s, i, .97)
    if has_tax:                                     # also look for printed figures that fit a GST rate, for tables without labels
        pool = {}
        for v, o in every: pool.setdefault(v, o)
        for T, o in pool.items():
            for r in (5, 12, 18, 28, 40):
                for t, ot in pool.items():
                    if t <= 0 or abs(t * (1 + r / 100) - T) > 1: continue
                    for x, ox in pool.items():
                        if abs(x - t * r / 100) <= .02: offer((T, 1, 0, 0), (T, o), (t, ot), (0.0, None), (0.0, None), (x, ox), .88)
                        if abs(x - t * r / 200) <= .02: offer((T, 1, 1, 0), (T, o), (t, ot), (x, ox), (x, ox), (0.0, None), .88)
    zero_tax = not has_tax or (not any(v for t in TAXES for v, _ in tax[t]) and not rates)
    if not best and zero_tax and totals:
        top = max(r for r, *_ in totals); _, T, o = max((x for x in totals if x[0] == top), key=lambda x: x[1]); 
        plain = re.search(r"reverse\s*charge|\brcm\b|bill\s*of\s*supply|exempt|nil\s*rated|composition|not\s*registered|outside\s*gst|non.?gst", " ".join(s.text for s in pg.segs), re.I)
        sure = not any(abs(v - T) > 1 for v, _ in base) and (plain or F["gstin"].value is None)      # a registered supplier normally charges GST, so ask
        offer((0, T, 0, 0), (T, o), (T, o), *nil * 3, .92 if sure else .6)
    if best:
        if any(r == 3 and v > best[1]["total"][0] + 1 for r, v, _ in totals): best = (*best[:2], .6)        # a larger final total is printed: ask the auditor
        for n, (v, o) in best[1].items(): F[n] = _field(v, best[2] * (o.score if o else 1), o)
        return
    # nothing adds up: give the most likely figures but mark them as unsure
    def last(xs): return max(xs, key=lambda a: a[1].cy) if xs else (None, None)
    T = max(((r, v, o) for r, v, o in totals), key=lambda x: (x[0], x[1]), default=(0, None, None))
    for n, (v, o) in dict(total=T[1:], taxable=last(base), **{t: last(tax[t]) if tax[t] else (0.0 if has_tax else None, None) for t in TAXES}).items(): F[n] = _field(v, .55 if v is not None else 0, o)


def _field(v, conf, s): return Field(v, round(float(conf), 3), (s.x0, s.y0, s.x1, s.y1) if s else None)


def _supplier(pg, F, gst_seg, buyer_name, page_h):
    top = [s for s in pg.segs if s.y1 < page_h]; mid = np.median([s.h for s in top]) if top else 10; best = (0, None, None); names = []
    for s in top:
        raw = re.sub(r"^\W*(supplier|seller|sold by|from)\b\W*", "", s.text, flags=re.I); sign = re.match(r"\s*for\s*[:,]?\s+(?=[A-Z])", raw, re.I); name = re.split(r"[,|:(]|\s-\s", raw[sign.end():] if sign else raw)[0].strip(" .*-")
        if len(re.sub(r"[^A-Za-z]", "", name)) < 4 or re.search(NOT_NAME, name, re.I) or re.search(r"\d{3}", name) or fuzz.partial_ratio(name.upper(), buyer_name.upper()) > 88: continue
        sc = min(1.7, (s.h / mid - 1) * 2) + 1.6 * bool(re.search(NAME_WORDS, name, re.I)) + 1.0 * bool(re.search(r"\b(limited|ltd|llp)\b", name, re.I)) + 1.0 * bool(sign) + .6 * (s.cy < page_h * .16) - .04 * max(0, len(name) - 42)
        if gst_seg and 0 < gst_seg.cy - s.cy < 75 and s.x0 < gst_seg.x1 and s.x1 > gst_seg.x0 - 20: sc += .9
        if any(re.fullmatch(r"\W*(buyer|bill(ed)?\s*to|customer|recipient|consignee|ship\s*to)\W*.{0,12}", o.text, re.I) and 0 < s.cy - o.cy < 60 and abs(o.x0 - s.x0) < 40 for o in top): sc -= 3
        names.append((sc, name, s))
        if sc > best[0]: best = (sc, name, s)
    for c in names:            # a logo often shows a short name; prefer the full legal name if it is printed too
        if best[1] and c[0] > .8 and len(c[1]) > len(best[1]) + 3 and c[1].upper().startswith(best[1].upper()): best = c
    if best[1]: F["supplier"] = _field(best[1], (.95 if best[0] > 1.5 else .75) * best[2].score, best[2])


def _items(pg, F):
    heads = [s for s in pg.segs if re.search(r"\b(description|particulars|product|item|details of|(service|item|work)s?\s*details)\b", s.text, re.I) and len(s.text) < 45 and not re.search(r":\s*(\w|$)", s.text) and not any(o.text.lstrip().startswith(":") for o in pg.right(s)[:1])]
    for hd in sorted(heads, key=lambda s: s.cy):
        row = [s for s in pg.segs if s is not hd and abs(s.cy - hd.cy) < 1.3 * max(hd.h, 8)]
        if not any(re.search(HEAD, s.text, re.I) for s in row): continue
        left = max([s.x1 for s in row if s.x1 <= hd.x0 + 2] or [-1e9]); right = min([s.x0 for s in row if s.x0 >= hd.x1 - 2] or [1e9]); body = [s for s in pg.segs if s.cy > hd.cy + .8 * max(hd.h, 8)]
        stops = [s.cy for s in body if re.search(r"|".join([TAXABLE, *TAXES.values(), *(p for _, p in TOTALS), r"round\s*off", r"amount\s*chargeable|in\s*words"]), s.text, re.I) and (any(_money(o, True) for o in pg.right(s)) or _money(s, True) or any(_money(o) for o in pg.below(s)[:1]) or re.match(r"\W*(add\W*)?([csi]gst|taxable|grand\s*total|sub\s*-?total|bill\s*total)", s.text, re.I))]
        end = min(stops or [1e9]); cell = [s for s in body if s.cy < end - 2 and (s.x0 + min(s.x1, s.x0 + 60)) / 2 > left - 2 and s.x0 < right - 2 and re.search(r"[A-Za-z]{2}", s.text) and not re.search(r"^\W*sample\W*$|dummy", s.text, re.I) and not re.fullmatch(r"(to|till|from|period|[^A-Za-z0-9])*", DATE.sub("", s.text), re.I)]
        if not cell: continue
        F["description"] = _field(re.sub(r"\s+", " ", " ".join(s.text.strip() for s in cell))[:900], .96 * min(s.score for s in cell), cell[0])
        hh = next((s for s in row if re.search(r"\b(hsn|sac)\b", s.text, re.I)), None)
        if hh:
            hs = [s for s in body if s.cy < end and re.fullmatch(r"\d{4}|\d{6}|\d{8}", s.text.strip()) and s.x0 < hh.x1 + 15 and s.x1 > hh.x0 - 15]
            if hs: F["hsn"] = _field(hs[0].text.strip(), .96 * hs[0].score, hs[0])
        break
    for s in pg.segs:
        if F["description"].value is None and (m := re.match(r"\s*(?:product|item|service)\s*(?:name)?\s*[:\-]\s*(.*[A-Za-z]{3}.*)", s.text, re.I)): F["description"] = _field(m.group(1).strip(), .9 * s.score, s)
        if F["description"].value is None and re.fullmatch(r"\s*(product|item|service)\s*(name)?\s*[:\-]?\s*", s.text, re.I) and pg.right(s) and re.search(r"[A-Za-z]{3}", pg.right(s)[0].text): o = pg.right(s)[0]; F["description"] = _field(o.text.strip(" :"), .9 * o.score, o)
        if F["hsn"].value is None and (m := re.search(r"\b(?:hsn|sac)(?:\s*/\s*(?:hsn|sac))?(?:\s*code)?\s*[:\-]?\s*(\d{4}|\d{6}|\d{8})\b", s.text, re.I)): F["hsn"] = _field(m.group(1), .93 * s.score, s)
    if F["hsn"].value is None:
        for hh in (s for s in pg.segs if re.fullmatch(r"\W*(hsn|sac)[\s/]*(hsn|sac)?\s*(code|no)?\W*", s.text, re.I)):
            hs = [s for s in pg.segs if 0 < s.cy - hh.cy < 200 and re.fullmatch(r"\d{4}|\d{6}|\d{8}", s.text.strip()) and s.x0 < hh.x1 + 15 and s.x1 > hh.x0 - 15]
            if hs: F["hsn"] = _field(hs[0].text.strip(), .93 * hs[0].score, hs[0]); break
    if F["description"].value is None:          # no table: the wording beside the first amount
        for s in pg.segs:
            if len(re.sub(r"[^A-Za-z]", "", s.text)) > 12 and any(_money(o) for o in pg.right(s)) and not re.search("|".join([TAXABLE, *TAXES.values()]) + r"|\btotal\b|\brate\b", s.text, re.I):
                F["description"] = _field(re.sub(r"\s*\((?:hsn|sac)[^)]*\)", "", s.text, flags=re.I).strip(), .88 * s.score, s); break


def extract(segs, buyer_gstin, buyer_name, page_h, ocr=False):
    for s in segs: s.text = re.sub(r"\b([CSIU]T?)\.?\s?G\.?\s?S\.?\s?T\b\.?", r"\1GST", s.text, flags=re.I)        # C.G.S.T. -> CGST
    pg = Page(segs); F = {n: Field() for n in ("invoice_no", "date", "gstin", "supplier", "description", "hsn", "taxable", "cgst", "sgst", "igst", "total")}; gst_seg = None
    for s in pg.segs:                             # supplier GSTIN = the first one that is not the client's
        t = re.sub(r"[^0-9A-Z]", "", s.text.upper()); found = re.findall(r"(?=(\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]))", t); fixed = False
        if ocr and not any(gstin_is_valid(g) for g in found):
            m = re.search(r"GST\s*(?:IN)?\s*(?:/\s*UIN)?\s*(?:NO|N0|NUMBER)?", s.text.upper()); part = re.sub(r"[^0-9A-Z]", "", s.text.upper()[m.end():] if m else s.text.upper())
            for k in range(max(0, len(part) - 14)):
                if g := fix_gstin(part[k:k + 15]): found, fixed = [g], True; break
            if not found and m and 14 <= len(part) <= 17: found = [part[:15]]
        for g in found:
            if g == buyer_gstin or fuzz.ratio(g, buyer_gstin) >= 93: continue
            if F["gstin"].value is None or (not gstin_is_valid(F["gstin"].value) and gstin_is_valid(g)): F["gstin"] = _field(g, .98 * (max(s.score, .9) if ocr and gstin_is_valid(g) else s.score) * (.95 if fixed else 1), s); gst_seg = s
    def number(t):
        m = NUMBER.match(t)
        if not m or DATE.match(m.group(1)) or MONEY.fullmatch(m.group(1)) or re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z].*", m.group(1)): return None
        return m.group(1).upper().rstrip(".-_/")
    if h := pg.value(INVOICE_LABELS, number, NOT_INVOICE): F["invoice_no"] = _field(h[1], h[2], h[0])
    def date(t): m = DATE.search(t[:40]); return to_date(m.group(1)) if m else None
    if h := pg.value(DATE_LABELS, date, NOT_DATE): F["date"] = _field(h[1], h[2], h[0])
    else:
        for s in pg.segs:
            m = DATE.search(s.text)
            if m and to_date(m.group(1)) and not re.search(NOT_DATE, s.text[:m.start()].strip(" :"), re.I): F["date"] = _field(to_date(m.group(1)), .86 * s.score, s); break
    rates = {}
    for s in pg.segs:
        for t, p in TAXES.items():
            if m := re.search(rf"(?:{p})[^0-9%]{{0,14}}(\d{{1,2}}(?:\.\d{{1,2}})?)\s*%", s.text, re.I): rates.setdefault(t, float(m.group(m.lastindex)))
    _amounts(pg, F, rates); _supplier(pg, F, gst_seg, buyer_name, page_h); _items(pg, F)
    return F, {t: r for t, r in rates.items() if F[t].value}


# ================================================================== 4. e-invoice QR
def read_qr(img, public_key_path):
    import cv2
    seen = False
    for k in (1, 1.5, 2):
        g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY); g = cv2.resize(g, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC) if k != 1 else g
        for code in zxingcpp.read_barcodes(g):
            seen = True; parts = code.text.split(".")
            if len(parts) != 3: continue
            try:
                dec = lambda s: base64.urlsafe_b64decode(s + "=" * (-len(s) % 4)); data = json.loads(json.loads(dec(parts[1]))["data"])
                data["SellerGstin"], data["DocNo"], data["DocDt"], float(data["TotInvVal"])
            except Exception: continue
            return data, _verify(parts, dec, public_key_path)
        if seen: return None, "Code found, but it is not an e-invoice QR"
    return None, "No QR code found - check applicability"


def _verify(parts, dec, public_key_path):
    if not public_key_path or not Path(public_key_path).exists(): return "QR read - signature not checked (no public key)"
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    try:
        key = serialization.load_pem_public_key(Path(public_key_path).read_bytes()); key.verify(dec(parts[2]), f"{parts[0]}.{parts[1]}".encode(), padding.PKCS1v15(), hashes.SHA256()); return "QR read - signature valid"
    except InvalidSignature: return "QR read - SIGNATURE INVALID"


# ================================================================== the whole invoice
_tmp = None


def _save_pages(images, stem):
    """Straightened or turned pages are kept as a temporary PDF so the app can show and highlight them."""
    global _tmp
    from PIL import Image
    _tmp = _tmp or tempfile.TemporaryDirectory(prefix="vouching_"); out = Path(_tmp.name) / f"{stem}_{abs(hash(stem)) % 9999}_view.pdf"; doc = pymupdf.open()
    for im in images:
        h, w = im.shape[:2]; b = io.BytesIO(); Image.fromarray(im).save(b, "JPEG", quality=88); p = doc.new_page(width=595, height=595 * h / w); p.insert_image(p.rect, stream=b.getvalue())
    doc.save(out); return str(out)


def _pixels(page, dpi):
    p = page.get_pixmap(dpi=dpi, alpha=False, colorspace=pymupdf.csRGB); return np.frombuffer(p.samples, np.uint8).reshape(p.height, p.stride)[:, :p.width * 3].reshape(p.height, p.width, 3).copy()


def read_invoice(path, settings, public_key_path=None):
    path = Path(path); inv = Invoice(path.name, str(path))
    try:
        segs, images, changed, offset, sizes = [], [], False, 0.0, []
        if path.suffix.lower() in IMAGES:
            from PIL import Image, ImageOps
            inv.photo = True; raw = [np.array(ImageOps.exif_transpose(Image.open(path)).convert("RGB"))]; pages = [(None, raw[0])]; doc = None
        else:
            doc = pymupdf.open(path); inv.pages = len(doc); pages = [(doc[k], None) for k in range(min(len(doc), MAX_PAGES))]
            if len(doc) > MAX_PAGES: inv.error = f"Only the first {MAX_PAGES} of {len(doc)} pages were read"
        for page, img in pages:
            if page is not None and len(page.get_text().strip()) >= 40: got, w, h, k = _digital(page), page.rect.width, page.rect.height, 1; view = None
            else:
                inv.scanned = True
                if img is None: img = _pixels(page, 170)
                if page is None or looks_like_photo(img):
                    if page is not None: img = _pixels(page, 250)
                    raw = img; img = straighten(raw); inv.photo = changed = True
                before = img; img, got = read_upright(img)
                if inv.photo:                      # safety net: if the whole picture gives clearly more text, use that
                    img2, got2 = read_upright(straighten(raw, False)); weight = lambda g: sum(len(s.text) * s.score for s in g if s.score > .7)
                    if weight(got2) > 1.12 * weight(got): img, got = img2, got2
                before = img if inv.photo else before; changed |= img is not before; view = img; k = 595 / img.shape[1]; w, h = 595, img.shape[0] * k
                if page is not None and not changed: k = page.rect.width / img.shape[1]; w, h = page.rect.width, page.rect.height
            for s in got: segs.append(Seg(s.x0 * k, s.y0 * k + offset, s.x1 * k, s.y1 * k + offset, s.text, s.score))
            images.append(view if view is not None else (page, None)); sizes.append((offset, h)); offset += h + GAP
            if inv.qr is None:
                q, status = read_qr(view if view is not None else _pixels(page, 200), public_key_path)
                if q or inv.qr_status.startswith("No QR"): inv.qr, inv.qr_status = q, status
        if not segs: inv.error = "No text could be read"
        inv.fields, inv.rates = extract(segs, settings.buyer_gstin, settings.buyer_name, sizes[0][1], inv.scanned)
        for f in inv.fields.values():
            if f.box:
                f.page = max(k for k, (o, _) in enumerate(sizes) if o <= f.box[1] + 1); o = sizes[f.page][0]; x0, y0, x1, y1 = f.box; f.box = (x0, y0 - o, x1, y1 - o)
        if changed: inv.path = _save_pages([v if isinstance(v, np.ndarray) else _pixels(v[0], 170) for v in images], path.stem)
        if doc: doc.close()
    except Exception as e:
        import traceback; traceback.print_exc(); inv.error = f"Could not read: {e}"
    return inv
