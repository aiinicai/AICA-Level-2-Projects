"""Bank statement parsing: ruled tables, text lines (direction from running balance), CSV/XLSX."""
import csv
import os
import re

from .utils import find_amounts, parse_amount, parse_date, r2

BANKS = [("HDFC", r"hdfc"), ("ICICI", r"icici"), ("SBI", r"state bank of india|\bsbi\b"), ("Axis", r"axis bank"),
         ("Kotak", r"kotak"), ("Yes Bank", r"yes bank"), ("IDFC FIRST", r"idfc"), ("PNB", r"punjab national"),
         ("Bank of Baroda", r"bank of baroda"), ("Canara", r"canara"), ("Union Bank", r"union bank"),
         ("IndusInd", r"indusind"), ("Federal", r"federal bank"), ("Bank of India", r"bank of india"),
         ("Central Bank", r"central bank"), ("IDBI", r"idbi"), ("RBL", r"\brbl\b"), ("Saraswat", r"saraswat"),
         ("Standard Chartered", r"standard chartered")]

H = {
    "date": re.compile(r"^(?:txn|tran(?:saction)?|posting|book(?:ing)?)?\s*date$|^date$|^dt$", re.I),
    "vdate": re.compile(r"value\s*(?:date|dt)", re.I),
    "narration": re.compile(r"narration|description|particulars|details|remarks|transaction\s*remarks", re.I),
    "ref": re.compile(r"chq|cheque|ref|utr|instrument", re.I),
    "debit": re.compile(r"withdraw|debit|\bdr\b|paid\s*out|payment", re.I),
    "credit": re.compile(r"deposit|credit|\bcr\b|paid\s*in|receipt", re.I),
    "balance": re.compile(r"balance|^bal\.?(?:\s*\(.*\))?$", re.I),
    "amount": re.compile(r"^amount", re.I),
    "drcr": re.compile(r"^(?:dr\s*/\s*cr|cr\s*/\s*dr|type|dr\.?\s*cr\.?|cr\.?\s*dr\.?)$", re.I),
}
_DATE_START = re.compile(r"^\s*(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}[\s\-][A-Za-z]{3,9}[\s\-,]+\d{2,4})")
_SKIP_LINE = re.compile(r"opening\s*balance|closing\s*balance|statement\s*(?:of|period|summary)|page\s*\d|"
                        r"brought\s*forward|carried\s*forward|total\b|generated|computer\s*generated|"
                        r"this\s*is\s*a|registered\s*office|customer\s*id|ifsc|micr|branch|date\s+narration|"
                        r"txn\s*date|particulars\s+", re.I)


def _map_cols(row):
    cols = {}
    for i, c in enumerate(row):
        c = (c or "").strip()
        if not c:
            continue
        if H["drcr"].search(c) and "drcr" not in cols:     # separate Dr/Cr marker column
            cols["drcr"] = i
            continue
        # one column holding both ("Withdrawal (Dr)/Deposit (Cr)"): amount with a Dr/Cr marker
        if re.search(r"(withdraw|debit|\bdr\b).*(deposit|credit|\bcr\b)", c, re.I) and "amount" not in cols:
            cols["amount"] = i
            continue
        for k in ("vdate", "drcr", "date", "ref", "debit", "credit", "balance", "amount", "narration"):
            if k not in cols and H[k].search(c):
                if k == "ref" and re.search(r"narration|description|particulars", c, re.I):
                    continue
                cols[k] = i
                break
    return cols


def _is_header(cols):
    return "date" in cols and "balance" in cols and (("debit" in cols and "credit" in cols) or "amount" in cols)


def _txn(date, narr, debit, credit, balance, ref=""):
    return {"date": date, "narration": re.sub(r"\s+", " ", narr or "").strip(), "ref": ref or "",
            "debit": r2(debit) if debit else 0.0, "credit": r2(credit) if credit else 0.0,
            "balance": balance, "ledger": "", "vtype": "", "kind": ""}


def _rows_to_txns(rows, cols):
    out = []
    for r in rows:
        g = lambda k: (r[cols[k]] if k in cols and cols[k] < len(r) else "") or ""
        d = parse_date(g("date"))
        if not d:
            if out and g("narration").strip() and not g("balance").strip() and not g("debit").strip() and not g("credit").strip():
                out[-1]["narration"] += " " + re.sub(r"\s+", " ", g("narration")).strip()
            continue
        bal_raw = g("balance")
        bal = parse_amount(bal_raw)
        deb = parse_amount(g("debit")) if "debit" in cols else None
        cre = parse_amount(g("credit")) if "credit" in cols else None
        if "amount" in cols and deb is None and cre is None:
            a = parse_amount(g("amount"))
            side = (g("drcr") or g("amount") or "").lower()
            if a is not None:
                if "cr" in side and "dr" not in side:
                    cre = a
                else:
                    deb = a
        out.append(_txn(d, g("narration"), abs(deb or 0), abs(cre or 0), bal, g("ref")))
    return out


def _grid_parse(grid):
    """grid = list of row-lists (from PDF tables, CSV or XLSX) -> txns."""
    cols, data, txns = None, [], []
    for row in grid:
        row = [str(c or "").replace("\n", " ").strip() for c in row]
        c = _map_cols(row)
        if _is_header(c):
            if cols and data:
                txns += _rows_to_txns(data, cols)
            cols, data = c, []
        elif cols:
            data.append(row)
    if cols and data:
        txns += _rows_to_txns(data, cols)
    return txns


def _text_parse(text, opening):
    # 1) glue wrapped physical lines into logical records (a record starts at a line that begins with a date)
    recs, cur = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if _DATE_START.match(line) and not _SKIP_LINE.search(line[:40]):
            cur = [line]
            recs.append(cur)
        elif _SKIP_LINE.search(line):
            cur = None
        elif cur is not None:
            cur.append(line)
    # 2) parse each record
    txns = []
    money = re.compile(r"-?(?:\d{1,3}(?:,\d{2,3})+|\d+)\.\d{2}\b")
    for r in recs:
        full = " ".join(r)
        m = _DATE_START.match(full)
        amts = find_amounts(full, require_decimals=True)
        if len(amts) < 2:
            continue
        d = parse_date(m.group(1))
        rest = full[m.end():].strip()
        m2 = _DATE_START.match(rest)
        if m2:
            rest = rest[m2.end():].strip()
        ms = list(money.finditer(rest))
        if len(ms) < 2:
            continue
        before = rest[:ms[0].start()].strip()
        after = rest[ms[-1].end():].strip()
        before = re.sub(r"\s+\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}\s*$", "", before).strip()   # value-date column
        narr = (before + " " + after).strip()
        txns.append({**_txn(d, narr, 0, 0, amts[-1]), "_amt": amts[-2], "_line": full})
    # 3) debit/credit from the running balance (first row falls back to keywords if opening is unknown)
    p = opening
    for t in txns:
        amt = t.pop("_amt")
        line = t.pop("_line")
        if p is not None:
            if abs(r2(p + amt) - t["balance"]) <= 0.01:
                t["credit"] = amt
            elif abs(r2(p - amt) - t["balance"]) <= 0.01:
                t["debit"] = amt
            elif t["balance"] > p:
                t["credit"] = amt
            else:
                t["debit"] = amt
        elif re.search(r"\bCR\b|deposit|salary|credit|\bBY\b|received", line, re.I):
            t["credit"] = amt
        else:
            t["debit"] = amt
        p = t["balance"]
    return txns


def _header_info(text):
    info = {"bank": "", "account_no": "", "opening": None, "closing": None}
    low = text.lower()
    best = None
    for name, rx in BANKS:
        m0 = re.search(rx, low[:1500])  # the bank's own name appears at the top; narrations mention other banks
        if m0 and (best is None or m0.start() < best[0]):
            best = (m0.start(), name)
    if best is None:
        for name, rx in BANKS:
            if re.search(rx, low):
                best = (0, name); break
    if best:
        info["bank"] = best[1]
    m = re.search(r"a/?c(?:count)?\s*(?:no|number|#)?\.?[\s:\-,]*(?:[A-Za-z ]{0,12})?(\d[\d ]{7,20}\d)", text, re.I)
    if m:
        info["account_no"] = re.sub(r"\s", "", m.group(1))
    for key, pat in (("opening", r"opening\s*balance"), ("closing", r"closing\s*balance")):
        m = re.search(pat + r"[^\d\-\n]{0,20}(-?[\d,]+\.\d{2})", text, re.I)
        if m:
            info[key] = parse_amount(m.group(1))
    return info


# ---- reference numbers inside a narration (cheque no, UTR, IMPS/UPI RRN) ----
_REF_PATTERNS = [
    # (type, regex with the id in group 1; the whole match is removed from the narration)
    ("CHEQUE", re.compile(r"(?i)\b(?:CHQ|CHEQUE|CHK|INSTRUMENT)\b\.?(?:[\s:/\-.#]*(?:NO|NUM|NUMBER|DEP|DEPOSIT|PAID|RTN|RETURN)\b)*[\s:/\-.#]*(\d{6,7})\b")),
    ("CHEQUE", re.compile(r"(?i)\b(?:CLG|CLEARING)\s*[:/\-]?\s*(\d{6})\b")),
    ("UTR", re.compile(r"(?i)\bUTR\s*(?:NO|NUM|NUMBER|#)?\.?\s*[:/\-]?\s*([A-Z0-9]{10,22})\b(?<=\d)")),
    ("UTR", re.compile(r"\b([A-Z]{4}R[0-9A-Z]{17})\b")),                      # RTGS UTR - 22 characters
    ("UTR", re.compile(r"\b((?=[A-Z]{4}N[0-9A-Z]*\d{6})[A-Z]{4}N[0-9A-Z]{11})\b")),   # NEFT UTR - 16 characters
    ("IMPS", re.compile(r"(?i)\bIMPS\b(?:[\s:/\-]+(?:REF|RRN|NO)\b\.?)?(?:[\s:/\-]+[A-Za-z0-9]{1,4}\b){0,2}?[\s:/\-]+(\d{12})\b")),
    ("UPI", re.compile(r"(?i)\bUPI\b(?:[\s:/\-]+(?:REF|RRN|NO)\b\.?)?(?:[\s:/\-]+[A-Za-z0-9]{1,4}\b){0,2}?[\s:/\-]+(\d{12})\b")),
    ("RRN", re.compile(r"(?i)\b(?:RRN|UPI\s*REF|REF(?:ERENCE)?\s*(?:NO|NUM|NUMBER)?)\.?\s*[:/\-]?\s*(\d{9,16})\b")),
    ("REF", re.compile(r"(?i)\bREF(?:ERENCE)?\s*(?:NO|NUM|NUMBER)?\.?\s*[:/\-]?\s*([A-Z0-9]{6,22})\b(?<=\d)")),
]


def find_refs(narr, existing=""):
    """-> (narration without the reference numbers, type, number).
    Types: CHEQUE (6 digits), UTR (NEFT 16 / RTGS 22 characters), IMPS and UPI (12-digit RRN), RRN/REF (other labelled refs).
    If a statement already has a Ref/Chq column, that value is kept as the number and only its type is guessed."""
    n = re.sub(r"\s+", " ", narr or "").strip()
    found = []
    rest = n
    for typ, rx in _REF_PATTERNS:
        m = rx.search(rest)
        if m:
            found.append((typ, m.group(1)))
            a, b = (m.start(1), m.end(1)) if typ in ("UPI", "IMPS", "CHEQUE") else (m.start(), m.end())   # keep UPI / IMPS / CHQ in the text
            rest = rest[:a] + " " + rest[b:]
    if not found:
        m = re.search(r"(?<![\d.])(\d{9,16})(?![\d.])", rest)          # last resort: a long bare number
        if m:
            kw = next((k for k in ("UPI", "IMPS", "NEFT", "RTGS") if re.search(r"\b%s\b" % k, rest, re.I)), "REF")
            found.append(("UTR" if kw in ("NEFT", "RTGS") else kw, m.group(1)))
            rest = rest[:m.start()] + " " + rest[m.end():]
    rest = re.sub(r"(?:\s*[/\-:]\s*){2,}", "/", rest)                      # tidy "//" left behind
    rest = re.sub(r"\s+", " ", rest).strip(" /-:")
    types = []
    nums = []
    for typ, v in found:
        if v not in nums:
            nums.append(v)
            types.append(typ)
    ex = str(existing or "").strip()
    if ex and ex not in nums:
        nums.insert(0, ex)
        types.insert(0, types[0] if types else "REF")
    return rest, "/".join(dict.fromkeys(types)), " | ".join(nums)



def classify_narration(narr):
    """-> {kind, party, ref}"""
    n = narr or ""
    u = n.upper()
    ref = find_refs(n)[2].split(" | ")[0]
    party, kind = "", "OTHER"
    parts = [p.strip() for p in re.split(r"[/\-]", n) if p.strip()]
    if re.search(r"\bUPI\b", u):
        kind = "UPI"
        for p in parts[1:]:
            if re.search(r"[A-Za-z]{3,}", p) and "@" not in p and not re.match(r"(?i)(upi|payment|paid|pay|to|from|ref|ok|sent|received)\b", p):
                party = re.sub(r"\d+", "", p).strip()
                break
    elif re.search(r"\bNEFT\b", u):
        kind = "NEFT"
    elif re.search(r"\bRTGS\b", u):
        kind = "RTGS"
    elif re.search(r"\bIMPS\b", u):
        kind = "IMPS"
    elif re.search(r"\b(?:CHQ|CHEQUE|CLG|CLEARING)\b", u):
        kind = "CHEQUE"
    elif re.search(r"\bATM\b|CASH\s*(?:WDL|WITHDRAWAL|DEP)|CASH\s*DEPOSIT", u):
        kind = "CASH"
    elif re.search(r"INT(?:EREST)?\.?\s*(?:PD|PAID|CR|CREDIT|CAPITALI)|INTEREST", u):
        kind = "INTEREST"
    elif re.search(r"CHARGES|CHGS?\b|\bFEE\b|SMS\s*ALERT|\bAMC\b|PROCESSING|GST\s*ON|SERVICE\s*TAX|DEBIT\s*CARD\s*ANNUAL", u):
        kind = "CHARGES"
    if kind in ("NEFT", "RTGS", "IMPS") and not party:
        for p in parts[1:]:
            if re.search(r"[A-Za-z]{4,}", p) and not re.match(r"(?i)(cr|dr|neft|rtgs|imps|p2a|p2p|p2m|ref|ifsc)\b", p) \
                    and not re.search(r"\d{6,}", p) and not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", p.strip()):
                party = p
                break
    return {"kind": kind, "party": party.strip(), "ref": ref}


def parse_bank_file(path, ext, passwords=()):
    """ext = extract_document() result for pdf/image; for csv/xlsx pass ext=None."""
    e = os.path.splitext(path)[1].lower()
    grid_txns, text = [], ""
    if e in (".csv", ".txt"):
        with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
            grid = list(csv.reader(f))
        grid_txns, text = _grid_parse(grid), "\n".join(",".join(r) for r in grid)
    elif e in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        grid = []
        for ws in wb.worksheets:
            for r in ws.iter_rows(values_only=True):
                grid.append(["" if c is None else (c.strftime("%d/%m/%Y") if hasattr(c, "strftime") else str(c)) for c in r])
        grid_txns, text = _grid_parse(grid), "\n".join(" ".join(r) for r in grid[:40])
    else:
        text = ext["text"]
        grid = [row for tb in ext.get("tables", []) for row in tb["rows"]]
        grid_txns = _grid_parse(grid) if grid else []
    info = _header_info(text)
    txns = grid_txns
    method = "table"
    if len(txns) < 1 and ext is not None:
        method = "text"
        txns = _text_parse(ext["text"], info["opening"])
        if info["opening"] is None and txns:
            pass
    # statement-level numbers
    if info["closing"] is None and txns and txns[-1]["balance"] is not None:
        info["closing"] = txns[-1]["balance"]
    if info["opening"] is None and txns and txns[0]["balance"] is not None:
        t0 = txns[0]
        info["opening"] = r2(t0["balance"] - t0["credit"] + t0["debit"])
        info["opening_derived"] = True
    for t in txns:
        a = classify_narration(t["narration"])
        t["kind"], t["party"], t["ref"] = a["kind"], a["party"], t["ref"] or a["ref"]
        t["vtype"] = "Payment" if t["debit"] else "Receipt"
        if a["kind"] == "CASH":
            t["vtype"] = "Contra"
    dates = [t["date"] for t in txns if t["date"]]
    return {**info, "method": method, "txns": txns,
            "period_from": min(dates) if dates else None, "period_to": max(dates) if dates else None}
