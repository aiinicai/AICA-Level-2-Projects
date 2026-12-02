"""
Extraction of audited financial statements into CMA heads.

Supported inputs
  1. The tool's own Excel template (most reliable - one row per CMA head).
  2. Any Excel sheet with particulars in one column and years in others
     (e.g. Tally / trial balance exports) - mapped by keywords.
  3. Audited report PDFs (text-based, not scanned) - Schedule III vertical
     format and the T-format Trading / P&L / Balance Sheet used by
     proprietorships and partnerships - mapped by keywords.

Extraction is never trusted blindly: the GUI shows every figure in an
editable grid, and lists the lines it could not map, for the user to
confirm before any assessment is run.
"""
import os
import re
from .heads import HEAD_KEYS, HEAD_LABEL, ALL_HEADS, blank_statement, derive

# (head, patterns, section, sign, additive)
# section: 'pl', 'bs' or 'any'. First matching rule wins for a line segment.
RULES = [
    # ---- profit & loss -------------------------------------------------
    ("sales", ["revenue from operations", "income from operations", "sales", "turnover"], "pl", 1, False),
    ("other_income", ["other income", "interest received", "interest income", "discount received",
                      "commission received", "misc income", "miscellaneous income"], "pl", 1, True),
    ("raw_material", ["cost of materials consumed", "cost of material consumed", "raw material consumed",
                      "raw materials consumed", "materials consumed", "purchases of stock-in-trade",
                      "purchase of stock-in-trade", "purchases of stock in trade", "purchases", "purchase",
                      "changes in inventories", "change in inventories", "opening stock"], "pl", 1, True),
    ("power_fuel", ["power and fuel", "power & fuel", "electricity"], "pl", 1, True),
    ("wages", ["employee benefits expense", "employee benefit expense", "employee benefits expenses",
               "salaries", "salary", "wages", "staff welfare", "bonus"], "pl", 1, True),
    ("other_mfg_exp", ["freight inward", "carriage inward", "direct expenses", "manufacturing expenses",
                       "consumables", "stores and spares", "stores & spares", "job work", "factory expenses"],
     "pl", 1, True),
    ("depreciation", ["depreciation"], "pl", 1, False),
    ("interest", ["finance costs", "finance cost", "interest on", "interest paid", "interest expense",
                  "bank charges", "bank interest", "interest to partners", "interest on capital"], "pl", 1, True),
    ("tax", ["current tax", "deferred tax", "income tax", "provision for tax", "tax expense",
             "tax of earlier years", "tax for earlier years"], "pl", 1, True),
    ("admin_selling_exp", ["other expenses", "administrative expenses", "selling expenses", "rent",
                           "travelling", "telephone", "printing", "audit fee", "auditor", "advertisement",
                           "repairs", "insurance", "legal", "professional", "commission paid", "freight outward",
                           "carriage outward", "office expenses", "miscellaneous expenses", "sales promotion",
                           "conveyance", "postage", "vehicle expenses", "general expenses", "donation"],
     "pl", 1, True),
    # ---- balance sheet ---------------------------------------------------
    ("current_maturities", ["current maturities", "current maturity"], "bs", 1, False),
    ("share_capital", ["share capital", "partners' capital", "partners capital", "partner's capital",
                       "proprietor's capital", "proprietors capital", "proprietor capital", "capital account",
                       "capital fund"], "bs", 1, False),
    ("reserves", ["reserves and surplus", "reserves & surplus", "other equity"], "bs", 1, False),
    ("unsecured_loans", ["unsecured loan", "loans from directors", "loan from directors", "loans from partners",
                         "loan from partners", "loans from relatives", "loan from relatives"], "bs", 1, True),
    ("other_lt_liab", ["other long-term liabilities", "other long term liabilities", "long-term provisions",
                       "long term provisions", "deferred tax liabilities", "deferred tax liability"], "bs", 1, True),
    ("bank_borrowings_wc", ["short-term borrowings", "short term borrowings", "cash credit", "overdraft",
                            "bank od", "working capital loan"], "bs", 1, True),
    ("creditors", ["trade payables", "sundry creditors", "creditors for goods", "creditors"], "bs", 1, False),
    ("other_current_liab", ["other current liabilities", "short-term provisions", "short term provisions",
                            "duties and taxes", "duties & taxes", "outstanding expenses", "expenses payable",
                            "advance from customers", "statutory dues", "provision for income tax"], "bs", 1, True),
    ("investments", ["non-current investments", "non current investments", "current investments",
                     "investments"], "bs", 1, True),
    ("other_nca", ["long-term loans and advances", "long term loans and advances", "other non-current assets",
                   "other non current assets", "deferred tax assets", "deferred tax asset",
                   "security deposits"], "bs", 1, True),
    ("net_fixed_assets", ["property, plant and equipment", "property, plant & equipment",
                          "property plant and equipment", "capital work-in-progress", "capital work in progress",
                          "intangible assets", "tangible assets", "fixed assets", "net block"], "bs", 1, True),
    ("inventory", ["inventories", "closing stock", "stock-in-trade", "stock in trade", "stock in hand"], "bs", 1, False),
    ("receivables", ["trade receivables", "sundry debtors", "debtors"], "bs", 1, False),
    ("cash_bank", ["cash and cash equivalents", "cash and bank balances", "cash & bank", "cash in hand",
                   "cash on hand", "cash at bank", "balance with banks", "balances with banks",
                   "bank balances"], "bs", 1, True),
    ("other_current_assets", ["short-term loans and advances", "short term loans and advances",
                              "other current assets", "loans and advances", "advances", "gst receivable",
                              "tds receivable", "prepaid", "input tax credit", "balance with revenue"],
     "bs", 1, True),
    ("term_loans", ["long-term borrowings", "long term borrowings", "term loan", "secured loans",
                    "secured loan", "vehicle loan"], "bs", 1, True),
]

# Lines containing any of these are totals / headings, never mapped.
SKIP = ["total", "profit before", "profit after", "profit for the", "gross profit", "net profit",
        "balance c/d", "balance b/d", "c/d", "b/d", "earnings per", "accumulated depreciation",
        "less: depreciation", "nominal value", "authorised", "issued, subscribed",
        "net loss", "loss for the", "as per our report", "for and on behalf", "particulars", "note no",
        "contingent liabilit", "commitments", "basic", "diluted"]

QUAL_PATTERNS = [
    "qualified opinion", "basis for qualified", "adverse opinion", "disclaimer of opinion",
    "emphasis of matter", "material uncertainty related to going concern", "except for the effects",
    "except for the possible effects",
]

NUM_RE = re.compile(r"^\(?-?[\d,]+(?:\.\d+)?\)?-?$")
YEAR_RE = re.compile(r"(?:31(?:st)?[\s.\-/]*(?:03|march|mar)[\s.,\-/]*|march\s*31[,\s]*)(20\d{2})", re.I)
FY_RE = re.compile(r"(20\d{2})\s*[-–/]\s*(\d{2,4})")


def fy_label(year_end):
    return f"FY {year_end - 1}-{str(year_end)[-2:]}"


def parse_number(tok):
    t = tok.strip()
    if t in ("-", "–", "—", "nil", "Nil", "NIL"):
        return 0.0
    if not NUM_RE.match(t):
        return None
    neg = t.startswith("(") or t.startswith("-") or t.endswith("-")
    t = t.strip("()-").replace(",", "")
    if not t or t == ".":
        return None
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


def detect_unit(text):
    """Return multiplier that converts the document's figures into Rs. lakhs."""
    low = text.lower()
    if re.search(r"(in|rs\.?|₹|inr|amount)\s*(in\s*)?lakh", low) or "in lacs" in low or "(lakhs)" in low:
        return 1.0, "Rs. lakhs"
    if re.search(r"(in|rs\.?|₹|inr)\s*(in\s*)?crore", low):
        return 100.0, "Rs. crores"
    if re.search(r"(in|rs\.?|₹|inr)\s*(in\s*)?million", low):
        return 10.0, "Rs. millions"
    if re.search(r"(in\s*)?thousands|'000|’000|in 000", low):
        return 0.01, "Rs. thousands"
    return 0.00001, "Rupees"


def find_qualifications(text):
    out = []
    flat = re.sub(r"\s+", " ", text)
    low = flat.lower()
    for pat in QUAL_PATTERNS:
        i = low.find(pat)
        if i >= 0:
            snippet = flat[max(0, i - 40): i + 200].strip()
            out.append(f"'{pat}' found - ...{snippet}...")
    return out


def find_years(text):
    years = [int(m.group(1)) for m in YEAR_RE.finditer(text[:6000])]
    if not years:
        for m in FY_RE.finditer(text[:6000]):
            a = int(m.group(1))
            b = m.group(2)
            b = int(b) if len(b) == 4 else 2000 + int(b)
            if b == a + 1:
                years.append(b)
    if not years:
        return None
    cur = max(set(years), key=lambda y: (years.count(y) > 0, y))
    return cur


def segment_line(line):
    """Split a line into (label, [numbers]) segments - handles two-sided T-format lines."""
    tokens = line.replace("\t", " ").split()
    segments, label, nums = [], [], []
    for tok in tokens:
        v = parse_number(tok)
        if v is not None and any(ch.isdigit() for ch in tok) or (v == 0.0 and tok in ("-", "–", "—")):
            nums.append((tok, v))
        else:
            if nums and label:
                segments.append((" ".join(label), nums))
                label, nums = [], []
            elif nums and not label:
                nums = []
            label.append(tok)
    if label and nums:
        segments.append((" ".join(label), nums))
    return segments


def pick_values(nums):
    """From numeric tokens of a segment return (current, previous) - drops note numbers."""
    vals = [v for _, v in nums]
    toks = [t for t, _ in nums]
    if len(vals) >= 2 and "," not in toks[0] and "." not in toks[0] and abs(vals[0]) < 100 \
            and (len(vals) >= 3 or "," in toks[1] or abs(vals[1]) >= 1000):
        vals = vals[1:]
        toks = toks[1:]
    if not vals:
        return None, None
    if len(vals) == 1:
        return vals[0], None
    return vals[-2], vals[-1]


def classify(label, section):
    low = label.lower().strip(" :.-")
    low = re.sub(r"^(to|by|less:?|add:?|\(?[ivx]+\)|\(?[a-h]\)|\d+[.)])\s+", "", low)
    if not low or any(s in low for s in SKIP):
        return None
    if "closing stock" in low and section == "pl":
        return "inventory", 1, False, "closing stock"
    for head, pats, sec, sign, additive in RULES:
        if section and sec != "any" and sec != section:
            continue
        for pat in pats:
            if pat in low:
                if head == "sales" and any(x in low for x in ("cost of sales", "sales promotion", "purchase",
                                                               "sales tax", "return")):
                    continue
                if head == "interest" and ("received" in low or "income" in low):
                    continue
                if head == "tax" and ("liabilit" in low or "asset" in low or "before" in low):
                    continue
                if head == "depreciation" and "accumulated" in low:
                    continue
                return head, sign, additive, pat
    return None


def section_of(line, current):
    low = line.lower()
    no_dates = re.sub(r"\d{1,2}[,./-]\d{1,2}[,./-]\d{4}", "", low)
    if re.search(r"\d,\d", no_dates) or len(low) > 120:
        return current  # a figures line, not a heading
    if "balance sheet" in low:
        return "bs"
    if any(k in low for k in ("profit and loss", "profit & loss", "statement of profit", "trading account",
                              "trading and profit", "income and expenditure", "income & expenditure")):
        return "pl"
    return current


def extract_from_text(text, source="document"):
    """Map free text (from a PDF) into current and previous year statements."""
    mult, unit_name = detect_unit(text)
    cur_year = find_years(text)
    cur, prev = blank_statement(), blank_statement()
    seen_cur, seen_prev = {}, {}
    first_line = {}
    matched, unmapped = [], []
    section = None
    in_trading = False
    lines = [ln for ln in text.splitlines() if ln.strip()]
    for idx, line in enumerate(lines):
        section = section_of(line, section)
        low = line.lower()
        if "trading account" in low or "manufacturing account" in low:
            in_trading = True
        if "gross profit" in low:
            in_trading = False
        for label, nums in segment_line(line):
            if all(re.fullmatch(r"(19|20)\d{2}", t) for t, _ in nums):
                continue  # dates / years in headings
            c, p = pick_values(nums)
            if c is None:
                continue
            hit = classify(label, section)
            if hit is None and section == "pl" and re.match(r"^\s*to\s", label, re.I) \
                    and not any(s in label.lower() for s in SKIP):
                hit = ("other_mfg_exp" if in_trading else "admin_selling_exp", 1, True, "catch-all (debit side)")
            if hit is None:
                if section in ("pl", "bs") and abs(c) * mult >= 0.01:
                    unmapped.append(f"{label}  {c:,.0f}")
                continue
            head, sign, additive, pat = hit
            targets = [(head, sign)]
            if head == "inventory" and section == "pl":
                targets = [("inventory", 1), ("raw_material", -1)]
            for h, sg in targets:
                add = additive or h == "raw_material"
                if h in seen_cur and not add:
                    continue
                if add and h in first_line and idx - first_line[h] > 60:
                    continue
                first_line.setdefault(h, idx)
                cur[h] = (cur[h] if h in seen_cur else 0) + sg * c * mult
                seen_cur[h] = True
                if p is not None:
                    prev[h] = (prev[h] if h in seen_prev else 0) + sg * p * mult
                    seen_prev[h] = True
                matched.append((h, label.strip(), c * mult * sg, (p * mult * sg) if p is not None else None))

    has_prev = len(seen_prev) >= max(3, len(seen_cur) // 2)
    labels = [fy_label(cur_year) if cur_year else "Current Year"]
    stmts = [cur]
    if has_prev:
        labels.insert(0, fy_label(cur_year - 1) if cur_year else "Previous Year")
        stmts.insert(0, prev)
    return {
        "source": source, "unit": unit_name, "labels": labels, "statements": stmts,
        "matched": matched, "unmapped": unmapped[:150],
        "qualifications": find_qualifications(text),
        "priority": [1, 2] if has_prev else [2],
    }


def extract_from_pdf(path, settings=None):
    import pdfplumber
    parts = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            t = page.extract_text() or ""
            parts.append(t)
    text = "\n".join(parts)
    figure_lines = sum(1 for ln in text.splitlines() if re.search(r"\d,\d{2,3}", ln))
    if figure_lines >= 8:
        return extract_from_text(text, source=path)
    # scanned / image PDF -> OCR
    from .ocr import ocr_pdf, OcrUnavailable
    try:
        ocr_text, engine = ocr_pdf(path, settings)
    except OcrUnavailable as e:
        raise ValueError(str(e))
    res = extract_from_text(ocr_text, source=path)
    res["ocr"] = engine
    res["unmapped"].insert(0, f"[Read by {engine} - scanned PDF: check every figure carefully]")
    return res


# ------------------------------------------------------------------ Excel
def _year_from_header(h):
    if h is None:
        return None
    s = str(h)
    m = FY_RE.search(s)
    if m:
        b = m.group(2)
        return int(b) if len(b) == 4 else 2000 + int(b)
    m = re.search(r"(20\d{2})", s)
    if m:
        return int(m.group(1))
    return None


def extract_from_excel(path):
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True)
    # 1) our template
    for ws in wb.worksheets:
        for row in ws.iter_rows(min_row=1, max_row=15):
            vals = [c.value for c in row]
            if vals and str(vals[0]).strip().lower() == "key":
                return _read_template(ws, row[0].row)
    # 2) generic sheet
    ws = wb.worksheets[0]
    return _read_generic(ws, path)


def _read_template(ws, header_row):
    header = [c.value for c in ws[header_row]]
    year_cols = [(i, str(h).strip()) for i, h in enumerate(header) if i >= 2 and h not in (None, "")]
    stmts = {lbl: blank_statement() for _, lbl in year_cols}
    filled = {lbl: False for _, lbl in year_cols}
    for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
        key = str(row[0]).strip() if row[0] else ""
        if key not in HEAD_KEYS:
            continue
        for i, lbl in year_cols:
            v = row[i] if i < len(row) else None
            if isinstance(v, (int, float)):
                stmts[lbl][key] = float(v)
                filled[lbl] = True
    labels = [lbl for _, lbl in year_cols if filled[lbl]]
    return {
        "source": "Excel template", "unit": "Rs. lakhs", "labels": labels,
        "statements": [stmts[l] for l in labels], "matched": [], "unmapped": [],
        "qualifications": [], "priority": [3] * len(labels),
    }


def _read_generic(ws, path):
    rows = list(ws.iter_rows(values_only=True))
    text_blob = "\n".join(" ".join(str(c) for c in r if c is not None) for r in rows[:15])
    mult, unit_name = detect_unit(text_blob)
    header_idx, year_cols = None, []
    for i, r in enumerate(rows[:20]):
        cols = [(j, _year_from_header(c)) for j, c in enumerate(r)]
        cols = [(j, y) for j, y in cols if y]
        if cols:
            header_idx, year_cols = i, cols
            break
    if header_idx is None:
        raise ValueError("Could not find year columns in the Excel sheet. Please use the tool's template.")
    stmts = {y: blank_statement() for _, y in year_cols}
    seen = {y: set() for _, y in year_cols}
    matched, unmapped = [], []
    section = None
    for r in rows[header_idx + 1:]:
        label = next((str(c) for c in r if isinstance(c, str) and c.strip()), None)
        if not label:
            continue
        section = section_of(label, section)
        hit = classify(label, section) or classify(label, None)
        if not hit:
            if any(isinstance(r[j], (int, float)) for j, _ in year_cols if j < len(r)):
                unmapped.append(label)
            continue
        head, sign, additive, _ = hit
        for j, y in year_cols:
            v = r[j] if j < len(r) else None
            if not isinstance(v, (int, float)):
                continue
            if head in seen[y] and not additive:
                continue
            stmts[y][head] += sign * float(v) * mult
            seen[y].add(head)
        matched.append((head, label, None, None))
    years = sorted(stmts)
    return {
        "source": path, "unit": unit_name, "labels": [fy_label(y) for y in years],
        "statements": [stmts[y] for y in years], "matched": matched, "unmapped": unmapped[:150],
        "qualifications": [], "priority": [2] * len(years),
    }


def extract_file(path, settings=None):
    low = path.lower()
    if low.endswith(".pdf"):
        return extract_from_pdf(path, settings)
    if low.endswith((".xlsx", ".xlsm")):
        return extract_from_excel(path)
    raise ValueError("Unsupported file type - upload a PDF or an .xlsx file.")


def merge_extractions(results):
    """Combine several files (e.g. 3 years' audit reports) into one ordered set of years.
    A year's own report (current column) beats the comparative column of the next report."""
    best = {}
    quals, unmapped, matched, units, ocr = [], [], [], [], []
    for res in results:
        if res.get("ocr"):
            ocr.append(f"{os.path.basename(str(res['source']))} ({res['ocr']})")
        for lbl, st, pr in zip(res["labels"], res["statements"], res["priority"]):
            if lbl not in best or pr > best[lbl][1]:
                best[lbl] = (st, pr)
        quals += res.get("qualifications", [])
        unmapped += res.get("unmapped", [])
        matched += res.get("matched", [])
        units.append(res.get("unit"))

    def sort_key(lbl):
        m = re.search(r"(20\d{2})", lbl)
        return int(m.group(1)) if m else 0
    labels = sorted(best, key=sort_key)[-3:]
    stmts = [{k: round(v, 4) for k, v in best[l][0].items()} for l in labels]
    return {
        "labels": labels, "statements": stmts,
        "qualifications": list(dict.fromkeys(quals)), "unmapped": unmapped,
        "matched": matched, "units": units, "ocr": ocr,
    }


def write_template(path, labels=None, statements=None):
    """Blank (or pre-filled) audited financials template in Rs. lakhs."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    labels = labels or ["FY 2023-24", "FY 2024-25"]
    wb = Workbook()
    ws = wb.active
    ws.title = "Audited Financials"
    ws["A1"] = "AUDITED FINANCIALS - INPUT TEMPLATE (all amounts in Rs. lakhs)"
    ws["A1"].font = Font(bold=True, size=13, color="1F3864")
    ws["A2"] = ("Fill one column per audited year (oldest first, up to 3). Do not change the Key column. "
                "Blue cells are inputs; the check rows at the bottom must show zero.")
    ws["A2"].font = Font(italic=True, size=9)
    hdr = 4
    ws.cell(row=hdr, column=1, value="Key")
    ws.cell(row=hdr, column=2, value="Particulars")
    for j, l in enumerate(labels):
        ws.cell(row=hdr, column=3 + j, value=l)
    fill = PatternFill("solid", fgColor="1F3864")
    for c in ws[hdr]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = fill
        c.alignment = Alignment(horizontal="center")
    thin = Side(style="thin", color="BFBFBF")
    r = hdr + 1
    section_titles = {"sales": "OPERATING STATEMENT", "share_capital": "LIABILITIES",
                      "net_fixed_assets": "ASSETS"}
    rowmap = {}
    for key, label in ALL_HEADS:
        if key in section_titles:
            ws.cell(row=r, column=2, value=section_titles[key]).font = Font(bold=True, color="1F3864")
            r += 1
        ws.cell(row=r, column=1, value=key).font = Font(color="808080", size=8)
        ws.cell(row=r, column=2, value=label)
        for j in range(len(labels)):
            cell = ws.cell(row=r, column=3 + j)
            if statements:
                cell.value = round(statements[j].get(key, 0), 2)
            cell.font = Font(color="0000FF")
            cell.number_format = "#,##0.00;(#,##0.00);-"
            cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
        rowmap[key] = r
        r += 1
    r += 1
    from openpyxl.utils import get_column_letter
    liab = [k for k, _ in ALL_HEADS if k in ("share_capital", "reserves", "unsecured_loans", "term_loans",
                                              "other_lt_liab", "bank_borrowings_wc", "creditors",
                                              "current_maturities", "other_current_liab")]
    assets = ["net_fixed_assets", "investments", "other_nca", "inventory", "receivables", "cash_bank",
              "other_current_assets"]
    for title, keys in (("Total Liabilities", liab), ("Total Assets", assets)):
        ws.cell(row=r, column=2, value=title).font = Font(bold=True)
        for j in range(len(labels)):
            col = get_column_letter(3 + j)
            ws.cell(row=r, column=3 + j, value="=" + "+".join(f"{col}{rowmap[k]}" for k in keys)).number_format = "#,##0.00"
        r += 1
    ws.cell(row=r, column=2, value="Check: Assets - Liabilities (must be 0)").font = Font(bold=True, color="C00000")
    for j in range(len(labels)):
        col = get_column_letter(3 + j)
        ws.cell(row=r, column=3 + j, value=f"=ROUND({col}{r - 1}-{col}{r - 2},2)").number_format = "#,##0.00"
    ws.column_dimensions["A"].width = 20
    ws.column_dimensions["B"].width = 58
    for j in range(len(labels) + 1):
        ws.column_dimensions[get_column_letter(3 + j)].width = 16
    ws.freeze_panes = ws.cell(row=hdr + 1, column=3)
    wb.save(path)
    return path
