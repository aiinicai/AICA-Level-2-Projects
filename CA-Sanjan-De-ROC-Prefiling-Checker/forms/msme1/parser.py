"""Field extraction for MSME Form I (MCA V3 PDF), including the supplier table. Deterministic."""
from __future__ import annotations

import re

from core.formdoc import FormDoc, load_form
from core.normalise import parse_date

COLS = ["sno", "name", "pan", "treds_no", "treds_amt", "other_no", "other_amt", "after45_no", "after45_amt",
        "out_le45_no", "out_le45_amt", "out_gt45_no", "out_gt45_amt", "reason"]
NUM_COLS = COLS[3:13]
_WORDS = {"PRIVATE", "LIMITED", "SERVICES", "SHIPPING", "LOGISTICS", "TRANSPORT", "AGENCIES", "INDIA", "TRADING",
          "ENTERPRISES", "SOLUTIONS", "COMPANY", "INDUSTRIES", "CARRIER", "CARRIERS", "GLOBAL", "STORAGE",
          "FREIGHT", "MARITIME", "EXPRESS", "AGENCY", "TRADERS", "HOLDINGS", "MOVERS", "PACKERS", "ROADWAYS",
          "TRAVELS", "ENGINEERING", "MOTORS", "INTERNATIONAL", "CORPORATION", "SYSTEMS", "NETWORK", "SUPPLY"}
_COL_CHARS = 7          # the name column holds about 7-8 characters per line


def _join_name(cell: str) -> str:
    """Rebuild a name wrapped in the narrow MSME-1 column ('LOGISTIC' + 'S' -> 'LOGISTICS')."""
    lines = [x.strip() for x in cell.split("\n") if x.strip()]
    width = max(_COL_CHARS, max((len(x) for x in lines), default=0) - 1)
    out, prev = "", ""
    for ln in lines:
        if not out:
            out = ln
        elif (len(ln) <= 2 and " " not in prev) or (len(prev) >= width and " " not in prev and prev.upper().strip(".,") not in _WORDS):
            out += ln                      # the previous line filled the column: word continues
        else:
            out += " " + ln
        prev = ln
    return out


def _num(cell: str) -> float | None:
    s = re.sub(r"\s+", "", cell or "").replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def parse(src) -> dict:
    d: FormDoc = load_form(src) if not isinstance(src, FormDoc) else src
    v = d.value
    t = d.full_text
    f: dict = {}
    f["cin"] = v(r"Corporate Identity Number")
    f["company_name"] = v(r"\*Name of the Company")
    f["registered_office"] = v(r"Address of the registered office", tol=30)
    f["company_pan"] = v(r"Permanent Account Number \(PAN\) of the company")
    f["return_type"] = v(r"\*Type of Return", tol=20)
    f["period_from"] = v(r"Start Date \(DD/MM/YYYY\)")
    f["period_to"] = v(r"End Date \(DD/MM/YYYY\)")
    rows, total = [], None
    for b in d.boxes:
        if b.page == 0 or not b.text or b.x1 - b.x0 > 120:
            continue
        txt = b.text.strip()
        is_row = re.fullmatch(r"\d{1,4}", txt) and b.x0 < 40
        is_total = txt.lower() == "total"
        if not (is_row or is_total):
            continue
        cells = sorted([c for c in d.boxes if c.page == b.page and abs(c.top - b.top) < 3 and c.x0 >= b.x0 - 1
                        and (c.x1 - c.x0) < 120], key=lambda c: c.x0)
        if is_total:
            rest = cells[1:]
            while rest and _num(rest[0].text) is None:      # skip blank name / PAN cells
                rest = rest[1:]
            nums = [_num(c.text) for c in rest]
            total = dict(zip(NUM_COLS, (nums + [None] * 10)[:10]))
            continue
        if len(cells) < 13:
            continue
        raw = [c.text or "" for c in cells][:14] + [""] * (14 - min(len(cells), 14))
        row = dict(zip(COLS, raw))
        row["sno"] = int(row["sno"])
        row["name"] = _join_name(row["name"])
        row["pan"] = re.sub(r"\s+", "", row["pan"]).upper()
        for k in NUM_COLS:
            row[k] = _num(row[k])
        row["reason"] = re.sub(r"\s+", " ", row["reason"]).strip()
        rows.append(row)
    # total row may be drawn as text only
    if total is None:
        m = re.search(r"\nTotal ([\d.\s]+?)\nAttachments", t)
        if m:
            toks = m.group(1).split()
            total = None  # layout too irregular to trust; recomputed totals are reported instead
    f["suppliers"] = sorted(rows, key=lambda r: r["sno"])
    f["totals"] = total
    m = re.search(r"Service request number \(SRN\)\s*\n?\s*([A-Z]{1,2}\d{6,10})", t)
    f["srn"] = m.group(1) if m else ""
    m = re.search(r"filing date \(DD/MM/YYYY\)\s*\n?\s*(\d{2}/\d{2}/\d{4})", t)
    f["filing_date"] = m.group(1) if m else ""
    f["_from"], f["_to"], f["_filing_date"] = parse_date(f["period_from"]), parse_date(f["period_to"]), parse_date(f["filing_date"])
    return f


FIELD_LABELS = {
    "cin": "1(a) CIN", "company_name": "1(b) Name of the company", "registered_office": "1(c) Registered office",
    "company_pan": "1(e) PAN (masked on MCA)", "return_type": "2(a) Type of return", "period_from": "2(b) Period start",
    "period_to": "2(b) Period end", "suppliers": "3 Supplier rows", "totals": "3 Total row", "srn": "SRN",
    "filing_date": "Filing date",
}
