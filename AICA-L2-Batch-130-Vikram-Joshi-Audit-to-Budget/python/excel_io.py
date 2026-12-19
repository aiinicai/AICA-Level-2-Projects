"""Excel in and out: sample statements, reading uploaded accounts, and the budget workbook with live formulas."""
import csv
import io
import os
import re
import shutil
import zipfile
from datetime import datetime

from openpyxl import Workbook, load_workbook
from openpyxl.drawing.image import Image as XImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as col

import engine as E

INK, BLUE = "152226", "1B4FB0"
NUM, PCT, DAY = '#,##0;(#,##0);"–"', "0.0%;(0.0%)", "0.0"
THIN = Side(style="thin", color="8A9593")


class Book:
    """openpyxl workbook that also remembers each formula's value, so previews without Excel show numbers."""

    def __init__(self):
        self.wb = Workbook()
        self.wb.remove(self.wb.active)
        self.cache = {}

    def sheet(self, name, widths):
        ws = self.wb.create_sheet(name)
        ws.sheet_view.showGridLines = False
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[col(i)].width = w
        ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        return ws

    def put(self, ws, r, c, v, fmt=None, bold=False, formula=None, blue=False, wrap=False, total=False):
        x = ws.cell(r, c, "=" + formula if formula else v)
        x.font = Font(name="Segoe UI", size=10, bold=bold or total, color=BLUE if blue else INK)
        if fmt:
            x.number_format = fmt
        if wrap:
            x.alignment = Alignment(wrap_text=True, vertical="top")
        if total:
            x.border = Border(top=THIN, bottom=THIN)
        if formula:
            self.cache[(ws.title, x.coordinate)] = 0 if v is None else v
        return x

    def head(self, ws, r, vals):
        for i, v in enumerate(vals, 1):
            x = ws.cell(r, i, v)
            x.font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
            x.fill = PatternFill("solid", fgColor=INK)
            x.alignment = Alignment(horizontal="left" if i == 1 else "right", wrap_text=True, vertical="center")

    def save(self, path):
        tmp = path + ".tmp"
        self.wb.save(tmp)
        names = {f"xl/worksheets/sheet{i}.xml": ws.title for i, ws in enumerate(self.wb.worksheets, 1)}
        with zipfile.ZipFile(tmp) as a, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as b:
            for n in a.namelist():
                d = a.read(n)
                if n in names:
                    t = names[n]
                    d = re.sub(r'(<c r="([A-Z]+\d+)"[^>]*><f>[^<]*</f>)<v\s*/?>(?:</v>)?',
                               lambda m: f"{m[1]}<v>{self.cache.get((t, m[2]), 0)!r}</v>", d.decode("utf8")).encode("utf8")
                b.writestr(n, d)
        os.remove(tmp)


# ---------------------------------------------------------------- sample files: the four statements only, no notes or schedules
def sample_name(i):
    y = 2023 + i
    return f"FY{y} {'Estimate' if i == 3 else 'Audited'} financial statements - sample.xlsx"


def write_sample(i, folder):
    yr, est = 2023 + i, i == 3
    row = lambda j: dict(E.SAMPLE_EST) if j == 3 else {k: E.SAMPLE[k][j] for k in E.KEYS}
    prev = {**{k: 0 for k in E.KEYS}, **E.OPENING} if i == 0 else row(i - 1)
    y = E.derive(row(i), prev)
    pro = E.SAMPLE_PROCEEDS.get(yr, 0)
    b = Book()
    end = f"31 December {yr}"
    T = lambda label, spec: ("t", label, spec)
    n = lambda k, sign=1: (E.LABEL[k], sign * y[k])
    sheets = [
        ("Profit or loss", f"Statement of profit or loss for the year {'ending' if est else 'ended'} {end}",
         [n("rev"), n("cogs", -1), T("Gross profit", (0, 1)), n("oi"), n("emp", -1), n("rent", -1), n("sm", -1), n("admin", -1), n("dep", -1), n("gain"), n("restr", -1),
          T("Operating profit", (2, 3, 4, 5, 6, 7, 8, 9, 10)), n("fin", -1), T("Profit before tax", (11, 12)), n("tax", -1), T("Profit for the year", (13, 14))]),
        ("Financial position", f"Statement of financial position at {end}",
         ["Non-current assets", n("nfa"), "Current assets", n("inv"), n("ar"), n("oca"), n("cash"), T("Total assets", (1, 3, 4, 5, 6)),
          "Equity", n("cap"), n("re"), "Non-current liabilities", n("debtl"), "Current liabilities", n("debtc"), n("ap"), n("ocl"), T("Total equity and liabilities", (9, 10, 12, 14, 15, 16))]),
        ("Cash flows", f"Statement of cash flows for the year {'ending' if est else 'ended'} {end}",
         ["Operating activities", ("Profit before tax", y["pbt"]), ("Depreciation", y["dep"]), ("Interest on borrowings", y["fin"]), ("Gain on disposal of equipment", -y["gain"]),
          ("Change in inventories", -y["dinv"]), ("Change in trade receivables", -y["dar"]), ("Change in other current assets", -y["doca"]), ("Change in trade payables", y["dap"]),
          ("Change in other current liabilities", y["docl"]), ("Income tax paid", -y["tax"]), T("Net cash from operating activities", tuple(range(1, 11))),
          "Investing activities", ("Purchase of equipment", -(y["capn"] + pro)), ("Proceeds from sale of equipment", pro), T("Net cash used in investing activities", (13, 14)),
          "Financing activities", ("Net borrowings raised", y["ddebt"]), ("Interest paid", -y["fin"]), ("Dividends paid", -y["divd"]), T("Net cash from financing activities", (17, 18, 19)),
          T("Net change in cash", (11, 15, 20)), ("Cash at start of year", y["ocash"]), T("Cash at end of year", (21, 22))]),
        ("Changes in equity", f"Statement of changes in equity for the year {'ending' if est else 'ended'} {end}",
         ["Share capital", ("At start of year", y["ocap"]), ("Shares issued", y["dcap"]), T("Share capital at end of year", (1, 2)), "Retained earnings", ("At start of year", y["ore"]),
          ("Profit for the year", y["pat"]), ("Dividends", -y["divd"]), T("Retained earnings at end of year", (5, 6, 7)), T("Total equity", (3, 8))])]
    for name, title, lines in sheets:
        ws = b.sheet(name, [48, 18])
        b.put(ws, 1, 1, E.SAMPLE_COMPANY, bold=True).font = Font(name="Segoe UI", size=14, bold=True, color=INK)
        b.put(ws, 2, 1, title)
        b.put(ws, 3, 1, f"Figures in {E.SAMPLE_CCY}")
        b.put(ws, 4, 1, "Management estimate, not audited. Fictional company, for training only." if est else "Audited accounts. Fictional company, for training only.")
        b.head(ws, 6, ["Line item", f"{yr} {'Estimate' if est else 'Audited'}"])
        vals = []
        for j, ln in enumerate(lines):
            r = 7 + j
            if isinstance(ln, str):
                vals.append(0)
                b.put(ws, r, 1, ln, bold=True)
            elif ln[0] == "t":
                v = sum(vals[q] for q in ln[2])
                vals.append(v)
                b.put(ws, r, 1, ln[1], total=True)
                b.put(ws, r, 2, v, NUM, formula="+".join(f"B{7 + q}" for q in ln[2]), total=True)
            else:
                vals.append(ln[1])
                b.put(ws, r, 1, ln[0])
                b.put(ws, r, 2, ln[1], NUM)
    path = os.path.join(folder, sample_name(i))
    b.save(path)
    return path


def write_template(path, last):
    b = Book()
    ws = b.sheet("Accounts", [46, 16, 16, 16, 16])
    b.head(ws, 1, ["Line item"] + [f"{last - 2 + i} Audited" for i in range(3)] + [f"{last + 1} Estimate"])
    for r, k in enumerate(E.KEYS, 2):
        b.put(ws, r, 1, E.LABEL[k])
        for c in range(2, 6):
            b.put(ws, r, c, 0, NUM, blue=True)
    b.save(path)


# ---------------------------------------------------------------- reading accounts
EXACT = {l.lower(): k for k, l in E.PL + E.BS}
SYN = [(k, re.compile(p)) for k, p in [
    ("restr", r"restructuring|exceptional|non.?recurring (cost|expense)"), ("gain", r"(gain|profit) on (disposal|sale)"),
    ("oi", r"other (operating )?income|interest income"), ("cogs", r"cost of (goods|sales|revenue)|direct cost"),
    ("ap", r"trade (and other )?payable|accounts payable|creditors"), ("ar", r"receivable|debtors"), ("oca", r"other current asset|prepa(id|y)"),
    ("debtc", r"current portion|short.?term (debt|loan|borrowing)|overdraft"), ("debtl", r"long.?term (debt|loan|borrowing)"),
    ("debt", r"borrowing|loan|\bdebt\b"), ("ocl", r"accru|other.*liabilit|provision|end of service"), ("dep", r"depreciation|amorti[sz]ation"),
    ("fin", r"finance (cost|charge|expense)|interest (expense|paid|cost|on)"), ("tax", r"income tax|tax expense|taxation|zakat"),
    ("emp", r"employee|staff|salar|wages|payroll|personnel"), ("rent", r"\brent|occupancy|premises"), ("sm", r"selling|marketing|advertis|distribution"),
    ("admin", r"admin|general (expense|and)|office"), ("nfa", r"property.*equipment|fixed asset|\bppe\b"), ("inv", r"inventor|stock in|^stock"),
    ("cash", r"^cash|bank balance"), ("cap", r"share capital|common stock|paid.?up|issued capital"), ("re", r"retained|reserves"),
    ("rev", r"^(net )?(revenue|sales|turnover)")]]
TOTAL = re.compile(r"^(total|gross|net (profit|income|loss|assets|current|cash|change)|profit|ebit|loss|operating (profit|income)|earnings|check|income before)")
OTHER_STATEMENT = re.compile(r"cash flow|changes in equity|stockholders.? equity|shareholders.? equity")


def number(v):
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v).strip()
    if not t:
        return None
    if re.fullmatch(r"[-–—]", t):
        return 0.0
    neg = bool(re.match(r"^\(.*\)$|^[-−]", t))
    t = re.sub(r"[^\d.]", "", t)
    try:
        return -float(t) if neg else float(t)
    except ValueError:
        return None


def year_of(v):
    if isinstance(v, datetime):
        return v.year
    if isinstance(v, (int, float)):
        return int(v) if float(v).is_integer() and 1990 <= v <= 2100 else None
    t = str(v or "")
    if len(t) > 40 or re.search("budget|forecast", t, re.I):
        return None
    m = re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", t)
    return int(m[-1]) if m else None


def read_sheet(rows):
    hi, cols = None, []
    for i, r in enumerate(rows):
        cols = [(y, j, bool(re.search("estimate|unaudited|provisional|management", str(v), re.I))) for j, v in enumerate(r) if j and (y := year_of(v))]
        if cols:
            hi = i
            break
    if hi is None:
        raise ValueError('No year heading was found. The heading row needs a year above each column of figures, such as "Line item, 2025".')
    if len({c[0] for c in cols}) < len(cols):
        raise ValueError("The same year appears above two columns.")
    exact, fuzzy, skip, section = {}, {}, [], ""
    for r in rows[hi + 1:]:
        label = str(r[0] or "").strip() if r else ""
        if not label:
            continue
        lo = label.lower()
        v = [number(r[j]) if j < len(r) else None for _, j, _ in cols]
        if all(x is None for x in v):
            if OTHER_STATEMENT.search(lo):
                break
            section = "debtl" if re.search("non.?current liab|long.?term liab", lo) else "debtc" if "current liab" in lo else section
            continue
        if lo in EXACT:
            exact.setdefault(EXACT[lo], []).append((label, v))
        elif not TOTAL.match(lo):
            k = next((k for k, p in SYN if p.search(lo)), None)
            if k == "debt":
                k = section or "debtl"
            fuzzy.setdefault(k, []).append((label, v)) if k else skip.append(label)
    found = {}
    for k in E.KEYS:
        src = exact.get(k) or fuzzy.get(k)
        if k in exact and k in fuzzy:
            skip += [x[0] for x in fuzzy[k]]
        if src:
            found[k] = [sum(x[1][i] or 0 for x in src) if any(x[1][i] is not None for x in src) else None for i in range(len(cols))]
    top = [str(r[0]).strip() for r in rows[:hi] if r and r[0]]
    cur = next((m[1].strip() for t in top if (m := re.search(r"(?:figures|amounts|expressed|stated) in (.{1,20})$", t, re.I))), "")
    name = top[0] if top and len(top[0]) < 80 and not re.search("statement|profit|position|balance|template|income", top[0], re.I) else ""
    return cols, found, skip, name, cur


def map_sheets(sheets, fname=""):
    """sheets: [(sheet name, rows)] -> dict(years={2025: {est, vals, file}}, ...)"""
    out, err = dict(years={}, skip=[], flip=False, company="", currency=""), None
    for title, rows in sheets:
        intro = " ".join(str(r[0] or "") for r in rows[:5] if r).lower()
        if OTHER_STATEMENT.search(title.lower()) or (OTHER_STATEMENT.search(intro) and not re.search("profit or loss|income statement|financial position|balance sheet", intro)):
            continue
        try:
            cols, found, skip, name, cur = read_sheet(rows)
        except ValueError as e:
            err = err or e
            continue
        if not found:
            continue
        out["company"], out["currency"] = out["company"] or name, out["currency"] or cur
        out["skip"] += skip
        for i, (y, _, est) in enumerate(cols):
            Y = out["years"].setdefault(y, dict(est=est, vals={}, file=fname))
            Y["est"] = Y["est"] or est
            for k, v in found.items():
                if v[i] is not None and k not in Y["vals"]:
                    Y["vals"][k] = v[i]
    ys = [y for y in out["years"].values() if y["vals"]]
    if not ys:
        raise err or ValueError("None of the row names matched. Use the template, or rename rows to match it.")
    # These lines are never negative in practice, so a minus is only the file's style. Tax and reserves can be, so they follow the others.
    neg = lambda k: bool(v := [y["vals"][k] for y in ys if y["vals"].get(k)]) and all(x < 0 for x in v)
    pl = [*E.COSTS, "dep", "fin"]
    a, b = [k for k in pl if neg(k)], [k for k in ("cap", "debtl", "debtc", "ap", "ocl") if neg(k)]
    if len(a) > sum(any(y["vals"].get(k) for y in ys) for k in pl) / 2:
        a.append("tax")
    if "cap" in b:
        b.append("re")
    for k in a + b + (["restr"] if neg("restr") else []):
        for y in ys:
            if y["vals"].get(k):
                y["vals"][k] = -y["vals"][k]
    out["flip"] = bool(b)
    out["years"] = {y: v for y, v in out["years"].items() if v["vals"]}
    return out


def parse_text(t):
    t = t.lstrip("﻿").strip()
    d = "\t" if "\t" in t else ";" if ";" in t.split("\n")[0] else ","
    return [list(r) for r in csv.reader(io.StringIO(t), delimiter=d)]


def read_file(path):
    """Read one upload. Returns a list of mapped files (a .zip can hold several)."""
    name, ext = os.path.basename(path), os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        raise ValueError('This app cannot read PDFs. Use an AI assistant to turn the PDF into a table first: see "Using your own company\'s accounts" on the Start page.')
    if ext == ".zip":
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.lower().endswith((".xlsx", ".csv")) and not n.startswith("__MACOSX")]
            if not names:
                raise ValueError("The .zip has no Excel or CSV files in it.")
            return [_read(z.read(n), os.path.basename(n)) for n in names]
    with open(path, "rb") as f:
        return [_read(f.read(), name)]


def _read(data, name):
    if name.lower().endswith((".csv", ".txt")):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1252", "replace")
        return map_sheets([("", parse_text(text))], name)
    if not name.lower().endswith(".xlsx"):
        raise ValueError("Use an .xlsx, .csv or .zip file. Save older .xls files as .xlsx first.")
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        sheets = [(ws.title, [list(r) for r in ws.iter_rows(values_only=True)]) for ws in wb.worksheets]
        wb.close()
    except Exception:
        raise ValueError("The file is damaged, password-protected or not a real .xlsx file.") from None
    return map_sheets(sheets, name)


def assemble(years):
    """Decide which uploaded years can be used."""
    aud = sorted(y for y, v in years.items() if not v["est"])
    if len(aud) < 3:
        n = 3 - len(aud)
        return dict(ok=False, msg=(f"{len(aud)} of 3 audited years added. " if aud else "") + f"Add {['', 'one more audited year', 'two more audited years', 'three audited years'][n]}, so that you have three years in a row.")
    last = aud[-1]
    need = [last - 2, last - 1, last]
    miss = [f"FY{y}" for y in need if y not in aud]
    if miss:
        return dict(ok=False, msg=f"Still needed: audited accounts for {' and '.join(miss)}.")
    est = last + 1 if years.get(last + 1, {}).get("est") else None
    return dict(ok=True, need=need, est=est, last=last, budget=last + (2 if est else 1), unused=[y for y in sorted(years) if y not in need + [est]])


# ---------------------------------------------------------------- budget workbook
def export(s, path, logo=None):
    r = E.run(s)
    d, x, n, L = r["d"], r["x"], len(r["years"]), r["labels"]
    b = Book()
    bc, pc = col(n + 1), col(n)                                # budget column and the year before it
    heads = [f"{l} {t}" for l, t in zip(L, r["tags"])]

    def top(ws, title, sub=""):
        for rr, h in ((1, 40), (2, 18), (3, 24), (4, 18)):
            ws.row_dimensions[rr].height = h
        b.put(ws, 2, 1, E.PREPARED, bold=True)
        b.put(ws, 3, 1, title).font = Font(name="Segoe UI", size=14, bold=True, color=INK)
        b.put(ws, 4, 1, f"{s['company']}. {s['currency']}. {dict(E.SCEN)[s['active']]} scenario. {sub}".strip())
        _logo(ws, 1)

    def _logo(ws, r_):
        if logo and os.path.exists(logo):
            im = XImage(logo)
            im.width, im.height = 150, 46
            ws.add_image(im, f"A{r_}")

    def bottom(ws, r_):
        ws.row_dimensions[r_ + 1].height = 40
        _logo(ws, r_ + 1)

    order = [fw for fw in E.STATEMENTS]
    stmts = [(fw, *st) for fw in order for st in E.STATEMENTS[fw]]
    short = {"pl": {"IFRS": "Profit or loss", "US GAAP": "Income stmt"}, "bs": {"IFRS": "Fin position", "US GAAP": "Balance sheet"},
             "cf": {"IFRS": "Cash flows", "US GAAP": "Cash flows"}, "eq": {"IFRS": "Equity", "US GAAP": "Equity"}}
    sheets = [(f"{fw.split()[0]} {short[k][fw]}", fw, title, rows) for fw, title, k, rows in stmts]
    ws_of = {name: b.sheet(name, [46] + [17] * n) for name, *_ in sheets}
    for ws in ws_of.values():                                  # each statement prints on one page, both logos included
        ws.page_setup.orientation, ws.page_setup.fitToHeight = "portrait", 1

    # assumptions
    wa = b.sheet("Assumptions", [46] + [13] * (n - 1) + [30, 15, 60])
    top(wa, "Assumptions", "Blue budget cells are inputs: change them and every statement updates.")
    b.head(wa, 6, ["Assumption"] + heads[:-1] + ["Basis", f"{L[-1]} budget", "Reason or note"])
    ac, ar, rr = col(n + 2), {}, 7
    for D in E.DRIVERS:
        if len(D) == 1:
            b.put(wa, rr, 1, D[0], bold=True)
        else:
            k, fmt = D[0], {"pct": PCT, "day": DAY, "amt": NUM}[D[2]]
            b.put(wa, rr, 1, E.driver_label(s, k))
            for i in range(n - 1):
                v = E.hist(s, k, i)
                b.put(wa, rr, 2 + i, "n/a" if v is None else v, fmt).alignment = Alignment(horizontal="right")
            b.put(wa, rr, n + 1, E.basis_text(s, k))
            b.put(wa, rr, n + 2, d[k] + (x[k] if k in ("g", "dso") else 0), fmt, blue=True)
            b.put(wa, rr, n + 3, s["drv"][k]["note"], wrap=True)
            ar[k] = rr
        rr += 1
    for k, l in (("xc", "Scenario: extra cost of goods sold, % of revenue"), ("xo", "Scenario: overhead change, %")):
        b.put(wa, rr, 1, l)
        b.put(wa, rr, n + 1, "Scenario")
        b.put(wa, rr, n + 2, x["cogs"] if k == "xc" else x["opex"], PCT, blue=True)
        ar[k] = rr
        rr += 1
    bottom(wa, rr)
    wa.freeze_panes = "B7"

    # model: one row per figure
    wm = b.sheet("Model", [46] + [17] * n)
    top(wm, "Model behind the statements", "Blue: audited and estimate figures. Black: formulas.")
    b.head(wm, 6, ["Figure (costs shown as positive)"] + heads)
    extra = [("gp", "Gross profit"), ("op", "Operating profit"), ("pbt", "Profit before income taxes"), ("pat", "Profit for the year"), ("ta", "Total assets"),
             ("tl", "Total equity and liabilities"), ("chk", "Check: should be zero"), ("capn", "Capital spending, net of disposal proceeds"), ("divd", "Dividends"),
             ("dinv", "Change in inventories"), ("dar", "Change in trade receivables"), ("doca", "Change in other current assets"), ("dap", "Change in trade payables"),
             ("docl", "Change in other current liabilities"), ("dcap", "Change in share capital"), ("ddebt", "Change in borrowings"),
             ("ocash", "Opening cash"), ("ocap", "Opening share capital"), ("ore", "Opening retained earnings"), ("net", "Net change in cash")]
    mr = {k: 7 + i for i, k in enumerate(E.KEYS + [k for k, _ in extra])}
    A = lambda k: f"Assumptions!${ac}${ar[k]}"

    def calc(k, c, p):
        q, w = (lambda z: f"{c}{mr[z]}"), (lambda z: f"{p}{mr[z]}")
        diff = {"dinv": "inv", "dar": "ar", "doca": "oca", "dap": "ap", "docl": "ocl", "dcap": "cap"}
        if k in diff:
            return f"{q(diff[k])}-{w(diff[k])}"
        return {"gp": f"{q('rev')}-{q('cogs')}", "op": f"{q('gp')}+{q('oi')}-{q('emp')}-{q('rent')}-{q('sm')}-{q('admin')}-{q('dep')}+{q('gain')}-{q('restr')}",
                "pbt": f"{q('op')}-{q('fin')}", "pat": f"{q('pbt')}-{q('tax')}", "ta": f"SUM({q('nfa')}:{q('cash')})", "tl": f"SUM({q('cap')}:{q('ocl')})",
                "chk": f"ROUND({q('ta')}-{q('tl')},2)", "capn": f"{q('nfa')}-{w('nfa')}+{q('dep')}-{q('gain')}",
                "divd": f"{w('re')}+{q('pat')}-{q('re')}", "ddebt": f"{q('debtl')}+{q('debtc')}-{w('debtl')}-{w('debtc')}",
                "ocash": w("cash"), "ocap": w("cap"), "ore": w("re"),
                "net": f"{q('pat')}+{q('dep')}-{q('gain')}-{q('dinv')}-{q('dar')}-{q('doca')}+{q('dap')}+{q('docl')}-{q('capn')}+{q('ddebt')}+{q('dcap')}-{q('divd')}"}[k]

    def plan(k):
        q, w = (lambda z: f"{bc}{mr[z]}"), (lambda z: f"{pc}{mr[z]}")
        cost = lambda z: f"{q('rev')}*{A(z)}" if s["drv"][z]["mode"] == "pct" else f"{w(z)}*(1+{A(z)})"
        d0 = f"({w('debtl')}+{w('debtc')})"
        d1 = f"MAX(0,{d0}+{A('debt')})"
        return {"rev": f"{w('rev')}*(1+{A('g')})", "cogs": f"{cost('cogs')}+{q('rev')}*{A('xc')}", "oi": f"{w('oi')}*(1+{A('oi')})",
                **{z: f"{cost(z)}*(1+{A('xo')})" for z in E.COSTS[1:]}, "dep": f"{w('nfa')}*{A('dep')}", "fin": f"({d0}+{d1})/2*{A('fin')}",
                "tax": f"MAX(0,{q('pbt')})*{A('tax')}", "nfa": f"{w('nfa')}+{q('rev')}*{A('capex')}-{q('dep')}", "inv": f"{q('cogs')}*{A('dio')}/365",
                "ar": f"{q('rev')}*{A('dso')}/365", "oca": f"{q('rev')}*{A('oca')}", "cash": f"{w('cash')}+{q('net')}", "cap": w("cap"),
                "re": f"{w('re')}+{q('pat')}-MAX(0,{q('pat')})*{A('pay')}", "debtc": f"IF({d0}=0,0,{d1}*{w('debtc')}/{d0})", "debtl": f"{d1}-{q('debtc')}",
                "ap": f"{q('cogs')}*{A('dpo')}/365", "ocl": f"{q('rev')}*{A('ocl')}"}.get(k)

    for k in E.KEYS:
        b.put(wm, mr[k], 1, E.LABEL[k])
        for i, y in enumerate(r["years"]):
            f = plan(k) if i == n - 1 else None
            b.put(wm, mr[k], i + 2, y[k], NUM, formula=f, blue=i < n - 1)
    for k, l in extra:
        b.put(wm, mr[k], 1, l, bold=True)
        for i, y in enumerate(r["years"]):
            if k in y:
                b.put(wm, mr[k], i + 2, round(y[k], 2) if k == "chk" else y[k], NUM, formula=calc(k, col(i + 2), col(i + 1)))
    bottom(wm, 7 + len(mr))
    wm.freeze_panes = "B7"

    # statements read the model
    for name, fw, title, rows in sheets:
        ws = ws_of[name]
        top(ws, f"{title}: {L[-1]} budget ({fw})")
        b.head(ws, 6, [s["currency"]] + heads)
        for j, (kind, label, terms) in enumerate(rows):
            q = 7 + j
            b.put(ws, q, 1, label, bold=kind == "h", total=kind == "t")
            if kind == "h":
                continue
            for i, y in enumerate(r["years"]):
                v, c = E.value(y, terms), col(i + 2)
                f = "".join(f"{'+' if z > 0 else '-'}Model!{c}{mr[k]}" for k, z in terms.items() if z).lstrip("+")
                if v is None:
                    b.put(ws, q, i + 2, "n/a", total=kind == "t").alignment = Alignment(horizontal="right")
                else:
                    b.put(ws, q, i + 2, v, NUM, formula=f or None, total=kind == "t")
        bottom(ws, 7 + len(rows))
        ws.freeze_panes = "B7"

    # monthly
    wn = b.sheet("Monthly (IFRS)", [44] + [11] * 12 + [13])
    top(wn, f"Monthly budget: {L[-1]}")
    b.head(wn, 6, [s["currency"]] + E.month_names(s) + ["Total"])
    b.put(wn, 7, 1, "Sales pattern weight")
    w, m = E.weights(s), E.monthly(s, r["bud"])
    for i, v in enumerate(w):
        b.put(wn, 7, i + 2, v, DAY, blue=True)
    b.put(wn, 7, 14, sum(w), DAY, formula="SUM(B7:M7)")
    pl = E.STATEMENTS["IFRS"][0][2]
    own = {next(iter(t)): 8 + j for j, (kd, _, t) in enumerate(pl) if kd == "r" and t}       # row holding each model key
    for j, (kind, label, terms) in enumerate(pl):
        q = 8 + j
        b.put(wn, q, 1, label, bold=kind == "h", total=kind == "t")
        if kind == "h":
            continue
        for i, y in enumerate(m):
            c = col(i + 2)
            if kind == "t":
                f = "".join(f"+{c}{own[k]}" for k, z in terms.items()).lstrip("+")
            elif not terms:
                f = None
            else:
                (k, z), = terms.items()
                sg = "-" if z < 0 else ""
                if k == "tax":
                    pbt = "+".join(f"{c}{own[g]}" for g in E._PBT)
                    f = f"IF(Model!${bc}${mr['pbt']}>0,-Model!${bc}${mr['tax']}*({pbt})/Model!${bc}${mr['pbt']},0)"
                else:
                    f = f"{sg}Model!${bc}${mr[k]}" + (f"*{c}$7/$N$7" if E.follows(s, k) else "/12")
            b.put(wn, q, i + 2, E.value(y, terms), NUM, formula=f, total=kind == "t")
        b.put(wn, q, 14, sum(E.value(y, terms) for y in m), NUM, formula=f"SUM(B{q}:M{q})", total=True)
    bottom(wn, 8 + len(pl))
    wn.freeze_panes = "B8"

    # scenarios and basis
    wc = b.sheet("Scenarios", [44, 17, 17, 17])
    top(wc, f"Scenario comparison: {L[-1]}", "Fixed values at the time of export.")
    b.head(wc, 6, [s["currency"]] + [l for _, l in E.SCEN])
    res = [E.run(s, s["scen"][k])["bud"] for k, _ in E.SCEN]
    for j, (k, l) in enumerate((("rev", "Revenue"), ("gp", "Gross profit"), ("op", "Operating profit"), ("pbt", "Profit before income taxes"), ("pat", "Profit for the year"), ("cash", "Closing cash"))):
        b.put(wc, 7 + j, 1, l)
        for i, y in enumerate(res):
            b.put(wc, 7 + j, 2 + i, y[k], NUM)
    bottom(wc, 13)
    wb_ = b.sheet("Basis", [34, 60, 60])
    top(wb_, "How IFRS and US GAAP are applied")
    b.head(wb_, 6, ["Area", "IFRS", "US GAAP"])
    q = 7
    for row in E.GAAP_DIFF:
        for i, v in enumerate(row):
            b.put(wb_, q, i + 1, v, wrap=True, bold=i == 0)
        q += 1
    q += 1
    for t in E.LIMITS:
        b.put(wb_, q, 1, t, wrap=True)
        wb_.merge_cells(start_row=q, start_column=1, end_row=q, end_column=3)
        wb_.row_dimensions[q].height = 30
        q += 1
    bottom(wb_, q)
    b.wb.calculation.fullCalcOnLoad = True
    b.save(path)
    return path


if __name__ == "__main__":                                      # rebuild the sample folder
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Sample files")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    for n_ in range(4):
        print(os.path.basename(write_sample(n_, out)))
