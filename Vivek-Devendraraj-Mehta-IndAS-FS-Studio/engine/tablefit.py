"""Table layout shared by the PDF and Word writers: every table uses the same text size, column widths are worked out from
the actual text in the actual font (numbers and headings never break, no word is split across lines), and a table only
gets smaller text - never below the minimum - when it cannot fit even on a landscape page."""
import re

from reportlab.pdfbase.pdfmetrics import stringWidth

from .richtext import plain

NUM = re.compile(r"^\(?-?[\d,]+(\.\d+)?\)?%?$|^-$|^N\.A\.$")
PAD = 7.0  # points of left + right padding in a cell


def _w(text, font, size):
    return stringWidth(plain(str(text)), font, size)


def _longest_word(text, font, size):
    words = re.split(r"\s+", plain(str(text)).strip())
    return max((stringWidth(w, font, size) for w in words if w), default=0.0)


def _split2(text, font, size):
    """Width needed to show a heading on at most two lines (best split between words)."""
    words = plain(str(text)).split()
    if len(words) < 2:
        return stringWidth(" ".join(words), font, size)
    best = None
    for k in range(1, len(words)):
        w = max(stringWidth(" ".join(words[:k]), font, size), stringWidth(" ".join(words[k:]), font, size))
        best = w if best is None else min(best, w)
    return best


def _measure(block, font, bold_font, s):
    cols, n = block["cols"], len(block["cols"])
    rows = [r["cells"] for r in block["rows"]]
    heads = block["header"]
    out = []
    for i in range(n):
        cells = [str(r[i]) if i < len(r) else "" for r in rows]
        hdr = [str(h[i]) if i < len(h) else "" for h in heads]
        numeric = cols[i]["align"] in ("R", "C") and all(NUM.match(plain(c).strip()) or not plain(c).strip() for c in cells)
        body_w = max((_w(c, bold_font, s) for c in cells), default=0.0)
        head_word = max((_longest_word(h, bold_font, s) for h in hdr), default=0.0)
        head_one = max((_w(h, bold_font, s) for h in hdr), default=0.0)
        head_two = max((_split2(h, bold_font, s) for h in hdr), default=0.0)
        if numeric:
            mn = max(body_w, head_word) + PAD                       # cannot be narrower than this
            pref = max(body_w, head_two, s * 5) + PAD               # heading on at most two lines
            nat = max(body_w, head_one) + PAD                       # everything on one line
        else:
            indent = 9.1 * max([r.get("indent", 0) or 0 for r in block["rows"]] + [0]) if i == 0 else 0.0
            mn = max(max((_longest_word(c, bold_font, s) for c in cells), default=0.0), head_word) + PAD + indent
            nat = max(body_w, head_one) + PAD + indent
            pref = mn
        out.append({"num": numeric, "min": mn, "pref": max(pref, mn), "nat": max(nat, mn)})
    return out


def fit(block, avail_pt, font, bold_font, size, min_size):
    """Returns (column widths in points, text size) for one table block."""
    s = size
    while True:
        m = _measure(block, font, bold_font, s)
        if sum(c["min"] for c in m) <= avail_pt or s <= min_size:
            break
        s = round(s - 0.5, 1)
    n = len(m)
    if sum(c["nat"] for c in m) <= avail_pt:  # all on one line: spare room to the first (label) column
        w = [c["nat"] for c in m]
        w[0] += avail_pt - sum(w)
        return w, s
    # numbers at their preferred width (headings on two lines at most), text columns share the rest
    for num_key in ("pref", "min"):
        w = [c[num_key] if c["num"] else c["min"] for c in m]
        spare = avail_pt - sum(w)
        if spare >= 0:
            text = [i for i in range(n) if not m[i]["num"]]
            want = {i: max(m[i]["nat"] - m[i]["min"], 0.0) for i in text}
            tot = sum(want.values())
            if tot > 0:
                for i in text:
                    w[i] += min(spare * want[i] / tot, want[i])
            left = avail_pt - sum(w)
            if left > 0.5:  # text columns are satisfied: widen numbers towards one-line headings, then the first column
                for i in range(n):
                    if m[i]["num"] and left > 0:
                        add = min(m[i]["nat"] - w[i], left)
                        if add > 0:
                            w[i] += add
                            left -= add
                w[0] += max(left, 0.0)
            return w, s
    k = avail_pt / sum(c["min"] for c in m)  # still too wide at the smallest size (very rare - wide tables go landscape)
    return [c["min"] * k for c in m], s


def needs_more_than(block, avail_pt, font, bold_font, size):
    """True when the table cannot fit this width at the normal text size (used to choose a landscape page)."""
    return sum(fit(block, 10 ** 6, font, bold_font, size, size)[0]) > avail_pt and \
        fit(block, avail_pt, font, bold_font, size, size)[1] == size and _min_total(block, font, bold_font, size) > avail_pt


def _min_total(block, font, bold_font, size):
    n = len(block["cols"])
    rows = [r["cells"] for r in block["rows"]]
    tot = 0.0
    for i in range(n):
        tot += max([_longest_word(r[i] if i < len(r) else "", bold_font, size) for r in rows] +
                   [_longest_word(h[i] if i < len(h) else "", bold_font, size) for h in block["header"]] + [0.0]) + PAD
    return tot
