"""
Share Tracker
=============
Reads a Geojit "Contract Note cum Tax Invoice" PDF (password protected or not),
adds the purchase to your Excel file (same layout as before), rebuilds the
"Average price" and "Status as on date" sheets, and fetches the closing price
from the NSE website.

The only internet connection the program makes is to nsearchives.nseindia.com
(NSE's own daily closing-price file).  Nothing else is sent or received.
"""
import base64
import csv
import datetime as dt
import io
import json
import os
import re
import secrets
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from copy import copy

import openpyxl

try:
    import pymupdf
except ImportError:  # older PyMuPDF versions
    import fitz as pymupdf

APP_NAME = "Share Tracker"
PD = "Purchase details"
AP = "Average price"
ST = "Status as on date"

# Names used in your Excel for the shares you already hold.  Keyed by ISIN
# (the ISINs are the ones printed on the Geojit contract note).  New shares
# are added to settings.json automatically the first time they are bought.
DEFAULT_STOCKS = {
    "INE951I01027": {"purchase_name": "V-guard", "avg_name": "V-Guard",
                     "status_name": "V-Guard Ind", "nse_symbol": "VGUARD"},
    "INE377N01017": {"purchase_name": "Waree", "avg_name": "Waree Energy",
                     "status_name": "Waree Energy", "nse_symbol": "WAAREEENER"},
}

UDIFF_URL = ("https://nsearchives.nseindia.com/content/cm/"
             "BhavCopy_NSE_CM_0_0_0_{ymd}_F_0000.csv.zip")
SECBHAV_URL = ("https://nsearchives.nseindia.com/products/content/"
               "sec_bhavdata_full_{dmy}.csv")


# --------------------------------------------------------------------------
# Settings (stored next to the program)
# --------------------------------------------------------------------------
def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def settings_path():
    return os.path.join(app_dir(), "settings.json")


def load_settings():
    s = {"excel_path": "", "pdf_folder": "", "saved_password": "", "stocks": {},
         "auto_run": True, "close_with_dashboard": True}
    try:
        with open(settings_path(), "r", encoding="utf-8") as f:
            s.update(json.load(f))
    except (OSError, ValueError):
        pass
    stocks = dict(DEFAULT_STOCKS)
    stocks.update(s.get("stocks") or {})
    s["stocks"] = stocks
    return s


def save_settings(s):
    try:
        with open(settings_path(), "w", encoding="utf-8") as f:
            json.dump(s, f, indent=2)
    except OSError:
        pass


# --- password kept encrypted for this Windows user only (Windows DPAPI) -----
def _dpapi(data, protect):
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = BLOB()
    fn = (ctypes.windll.crypt32.CryptProtectData if protect
          else ctypes.windll.crypt32.CryptUnprotectData)
    if not fn(ctypes.byref(blob_in), None, None, None, None, 0,
              ctypes.byref(blob_out)):
        raise OSError("DPAPI call failed")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def remember_password(settings, password):
    """Store the PDF password encrypted.  Returns True if stored."""
    try:
        blob = _dpapi(password.encode("utf-8"), True)
        settings["saved_password"] = base64.b64encode(blob).decode("ascii")
        save_settings(settings)
        return True
    except Exception:
        settings["saved_password"] = ""
        return False


def recall_password(settings):
    try:
        if not settings.get("saved_password"):
            return None
        blob = base64.b64decode(settings["saved_password"])
        return _dpapi(blob, False).decode("utf-8")
    except Exception:
        return None


# --------------------------------------------------------------------------
# Reading the Geojit contract note
# --------------------------------------------------------------------------
class NeedPassword(Exception):
    pass


class NotAContractNote(Exception):
    pass


def read_pdf_text(path, passwords):
    """Return the text of the PDF, line by line.  Tries each saved password."""
    doc = pymupdf.open(path)
    try:
        if doc.needs_pass:
            if not any(pw and doc.authenticate(pw) for pw in passwords):
                raise NeedPassword(path)
        lines = []
        for page in doc:
            words = sorted(page.get_text("words"),
                           key=lambda w: ((w[1] + w[3]) / 2, w[0]))
            rows = []
            for w in words:
                yc = (w[1] + w[3]) / 2
                if rows and abs(yc - rows[-1][0]) <= 3:
                    rows[-1][1].append(w)
                else:
                    rows.append([yc, [w]])
            for _, row in rows:
                row.sort(key=lambda w: w[0])
                lines.append(" ".join(w[4] for w in row))
        return "\n".join(lines)
    finally:
        doc.close()


def _num(tok):
    return float(tok.replace(",", ""))


_EQ_LINE = re.compile(
    r"^(INE[0-9A-Z]{9})\s+(.+?)\s+((?:-?\d[\d,]*\.?\d*\s+){11}-?\d[\d,]*\.?\d*)\s*$")


def parse_contract_note(text, source_name=""):
    """Parse the text of a Geojit contract note into a dict."""
    if "CONTRACT NOTE" not in text.upper() or "GEOJIT" not in text.upper():
        raise NotAContractNote(source_name)
    cn = re.search(r"CONTRACT NOTE NO\s*:\s*(\w+)", text)
    td = re.search(r"TRADE DATE\s*:\s*(\d{2})\.(\d{2})\.(\d{4})", text)
    if not cn or not td:
        raise NotAContractNote(source_name)
    trade_date = dt.datetime(int(td.group(3)), int(td.group(2)), int(td.group(1)))

    trades, has_sale = [], False
    all_lines = [ln.strip() for ln in text.splitlines()]
    for i, line in enumerate(all_lines):
        m = _EQ_LINE.match(line)
        if not m and re.match(r"^INE[0-9A-Z]{9}\s", line):
            for extra in (1, 2):  # name / numbers wrapped onto next line(s)
                joined = " ".join(all_lines[i:i + 1 + extra])
                m = _EQ_LINE.match(joined)
                if m:
                    break
        if not m:
            continue
        t = [_num(x) for x in m.group(3).split()]
        buy_qty, wap, brokerage = t[0], t[1], t[2]
        sell_qty = t[5]
        if sell_qty > 0:
            has_sale = True
        if buy_qty > 0:
            trades.append({"isin": m.group(1), "name": m.group(2).strip(),
                           "qty": buy_qty, "wap": wap, "brokerage": brokerage})
    if not trades and not has_sale:
        raise NotAContractNote(source_name)

    net = None
    components = None
    for line in text.splitlines():
        if line.strip().upper().startswith("TOTAL(NET)"):
            nums = re.findall(r"-?\d[\d,]*\.?\d*", line.split(")", 1)[1])
            vals = [_num(x) for x in nums]
            if len(vals) >= 11:
                net = vals[-1]
                components = vals[:-1]
            break
    if net is None:
        m = re.search(r"Net Amount\s+(-?\d[\d,]*\.?\d*)", text)
        if m:
            net = _num(m.group(1))
    if net is None:
        raise ValueError("Could not find the net amount on the contract note.")

    gross = sum(t["qty"] * t["wap"] for t in trades)
    charges = round(abs(net) - gross, 2)

    warn = []
    if components is not None:
        # pay-in/out obligation already contains brokerage; others are levies
        check = round(abs(components[0]) - gross + sum(components[1:]), 2)
        if abs(check - charges) > 0.10:
            warn.append("Charges on the note add up to %.2f but net amount "
                        "implies %.2f - please check." % (check, charges))
    return {"contract_note": cn.group(1), "date": trade_date, "trades": trades,
            "charges": charges, "gross": round(gross, 2), "net": net,
            "has_sale": has_sale, "warnings": warn, "source": source_name}


def allocate(note):
    """Same method as your Excel: charges are shared by trade value."""
    rows = []
    for t in note["trades"]:
        value = t["qty"] * t["wap"]
        extra = note["charges"] * value / note["gross"]
        rows.append({**t, "value": value, "charges": extra,
                     "rate": (value + extra) / t["qty"]})
    return rows


# --------------------------------------------------------------------------
# Excel
# --------------------------------------------------------------------------
def _is_date(v):
    return isinstance(v, (dt.datetime, dt.date))


def recorded_notes(wb):
    """Contract-note numbers already recorded in the Purchase details sheet."""
    found = set()
    ws = wb[PD]
    for r in range(1, ws.max_row + 1):
        v = ws.cell(r, 9).value
        if isinstance(v, str):
            m = re.search(r"Contract note\s+(\w+)", v)
            if m:
                found.add(m.group(1))
    return found


def purchase_blocks(ws):
    """[(date_row, [equity rows], total_row)] for every block in the sheet."""
    blocks, r, last = [], 1, ws.max_row
    while r <= last:
        if _is_date(ws.cell(r, 1).value):
            eq, rr = [], r + 1
            while rr <= last and not (isinstance(ws.cell(rr, 4).value, str)
                                      and ws.cell(rr, 4).value.upper().startswith("=SUM")):
                if ws.cell(rr, 2).value not in (None, "") and ws.cell(rr, 8).value:
                    eq.append(rr)
                rr += 1
            blocks.append((r, eq, rr))
            r = rr
        r += 1
    return blocks


def _copy_style(src, dst):
    dst._style = copy(src._style)


def append_block(wb, note, stocks):
    ws = wb[PD]
    blocks = purchase_blocks(ws)
    if blocks:
        last_date, last_eq, last_total = blocks[-1]
        start = last_total + 2
        t_date, t_eq, t_total = last_date, last_eq[0], last_total
    else:
        start, t_date, t_eq, t_total = 3, None, None, None

    rows = allocate(note)
    first, last = start + 1, start + len(rows)
    tot = last + 1

    def style(row, tmpl_row):
        if tmpl_row is None:
            return
        for c in range(1, 14):
            _copy_style(ws.cell(tmpl_row, c), ws.cell(row, c))

    style(start, t_date)
    ws.cell(start, 1).value = note["date"]
    ws.cell(start, 9).value = "Contract note %s" % note["contract_note"]
    for i, t in enumerate(rows):
        r = first + i
        style(r, t_eq)
        info = stocks[t["isin"]]
        qty = int(t["qty"]) if float(t["qty"]).is_integer() else t["qty"]
        wap = int(t["wap"]) if float(t["wap"]).is_integer() else round(t["wap"], 4)
        ws.cell(r, 2).value = qty
        ws.cell(r, 3).value = wap
        ws.cell(r, 4).value = "=B%d*C%d" % (r, r)
        ws.cell(r, 5).value = "=E%d*D%d/D%d" % (tot, r, tot)
        ws.cell(r, 6).value = "=D%d+E%d" % (r, r)
        ws.cell(r, 7).value = "=F%d/B%d" % (r, r)
        ws.cell(r, 7).number_format = "0.00"
        ws.cell(r, 8).value = info["purchase_name"]
    style(tot, t_total)
    ws.cell(tot, 4).value = "=SUM(D%d:D%d)" % (first, last)
    ws.cell(tot, 5).value = note["charges"]
    ws.cell(tot, 6).value = "=SUM(F%d:F%d)" % (first, last)
    return start


def _name_key(s):
    return str(s).strip().lower()


def equities_from_purchases(wb, stocks):
    """Ordered list of equities with their purchase rows."""
    ws = wb[PD]
    by_name = {_name_key(v["purchase_name"]): (isin, v) for isin, v in stocks.items()}
    order, data = [], {}
    for date_row, eq_rows, _ in purchase_blocks(ws):
        for r in eq_rows:
            nm = str(ws.cell(r, 8).value).strip()
            key = _name_key(nm)
            if key not in data:
                isin, info = by_name.get(key, ("", {"purchase_name": nm, "avg_name": nm,
                                                    "status_name": nm, "nse_symbol": ""}))
                data[key] = {"isin": isin, "info": info, "rows": []}
                order.append(key)
            data[key]["rows"].append((date_row, r))
    return [data[k] for k in order]


def rebuild_average_price(wb, equities):
    ws = wb[AP]
    cols = range(2, 7)  # B..F

    def grab(row):
        return [copy(ws.cell(row, c)._style) for c in cols]

    t_title, t_hdr, t_row, t_tot, t_avg = grab(3), grab(4), grab(5), grab(10), grab(12)
    hdr_vals = [ws.cell(4, c).value for c in cols]
    avg_label = ws.cell(12, 3).value or "Average price"
    d_fmt = (ws.cell(12, 4).number_format, ws.cell(10, 4).number_format,
             ws.cell(5, 5).number_format)

    for row in ws.iter_rows(min_row=1, max_row=max(ws.max_row, 100),
                            min_col=2, max_col=14):
        for c in row:
            c.value = None
            c._style = copy(ws["A1"]._style)

    def put(row, styles):
        for c, s in zip(cols, styles):
            ws.cell(row, c)._style = copy(s)

    refs, s = {}, 3
    for eq in equities:
        n = len(eq["rows"])
        put(s, t_title)
        ws.cell(s, 3).value = eq["info"]["avg_name"]
        put(s + 1, t_hdr)
        for c, v in zip(cols, hdr_vals):
            ws.cell(s + 1, c).value = v
        first = s + 2
        last = first + n - 1
        for i, (date_row, eq_row) in enumerate(eq["rows"]):
            r = first + i
            put(r, t_row)
            ws.cell(r, 2).value = "='%s'!A%d" % (PD, date_row)
            ws.cell(r, 2).number_format = "d-mmm-yyyy"
            ws.cell(r, 3).value = "%d purchase" % (i + 1)
            ws.cell(r, 4).value = "='%s'!B%d" % (PD, eq_row)
            ws.cell(r, 5).value = "='%s'!G%d" % (PD, eq_row)
            ws.cell(r, 6).value = "=D%d*E%d" % (r, r)
        put(last + 1, t_row)  # spare grey row, as in your sheet
        ws.cell(last + 1, 2)._style = copy(ws["A1"]._style)
        tot = last + 3
        put(tot, t_tot)
        ws.cell(tot, 4).value = "=SUM(D%d:D%d)" % (first, tot - 1)
        ws.cell(tot, 6).value = "=SUM(F%d:F%d)" % (first, tot - 1)
        avg = tot + 2
        put(avg, t_avg)
        ws.cell(avg, 3).value = avg_label
        ws.cell(avg, 4).value = "=F%d/D%d" % (tot, tot)
        refs[id(eq)] = (tot, avg)
        s = avg + 3
    return refs


def rebuild_status(wb, equities, refs, prices):
    """prices: {isin_or_name_key: price}.  Old closing price kept if none."""
    ws = wb[ST]
    cols = range(1, 11)  # A..J

    def grab(row):
        return [copy(ws.cell(row, c)._style) for c in cols]

    t_row, t_tot = grab(2), grab(4)
    old_close = {}
    for r in range(2, 4):
        nm = ws.cell(r, 2).value
        if nm:
            old_close[_name_key(nm)] = ws.cell(r, 7).value
    tot_label = ws.cell(4, 2).value or "Total value of portfolio"

    for r in range(2, max(4, len(equities) + 3) + 1):
        for c in cols:
            ws.cell(r, c).value = None

    for i, eq in enumerate(equities):
        r = 2 + i
        for c, s in zip(cols, t_row):
            ws.cell(r, c)._style = copy(s)
        tot, avg = refs[id(eq)]
        name = eq["info"]["status_name"]
        ws.cell(r, 1).value = i + 1
        ws.cell(r, 2).value = name
        ws.cell(r, 3).value = eq["isin"]
        ws.cell(r, 4).value = "='%s'!D%d" % (AP, tot)
        ws.cell(r, 5).value = "='%s'!D%d" % (AP, avg)
        ws.cell(r, 6).value = "=D%d*E%d" % (r, r)
        price = prices.get(eq["isin"]) if eq["isin"] else None
        if price is None:
            price = old_close.get(_name_key(name))
        ws.cell(r, 7).value = price
        ws.cell(r, 8).value = "=D%d*G%d" % (r, r)
        ws.cell(r, 9).value = "=H%d-F%d" % (r, r)
        ws.cell(r, 10).value = "=I%d/F%d" % (r, r)
    tr = 2 + len(equities)
    for c, s in zip(cols, t_tot):
        ws.cell(tr, c)._style = copy(s)
    ws.cell(tr, 2).value = tot_label
    for col in ("F", "H", "I"):
        ws["%s%d" % (col, tr)] = "=SUM(%s2:%s%d)" % (col, col, tr - 1)
    return tr


def write_price_note(wb, tr, price_date):
    ws = wb[ST]
    cell = ws.cell(tr + 2, 2)
    text = ("Closing prices as on %s (NSE)" % price_date.strftime("%d-%b-%Y")
            if price_date else "")
    try:
        cell.value = text or None
    except AttributeError:  # merged cell
        ws.cell(1, 12).value = text or None


def update_workbook(excel_path, notes, stocks, prices=None, price_date=None,
                    backup=True):
    """Add the notes (list) and refresh the sheets.  Returns a log list."""
    log = []
    if backup:
        bdir = os.path.join(os.path.dirname(excel_path), "Backups")
        os.makedirs(bdir, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        base = os.path.splitext(os.path.basename(excel_path))[0]
        shutil.copy2(excel_path, os.path.join(bdir, "%s_%s.xlsx" % (base, stamp)))
        old = sorted(n for n in os.listdir(bdir) if n.startswith(base + "_"))
        for n in old[:-20]:
            try:
                os.remove(os.path.join(bdir, n))
            except OSError:
                pass
        log.append("Backup saved in the Backups folder.")
    wb = openpyxl.load_workbook(excel_path)
    for note in notes:
        start = append_block(wb, note, stocks)
        log.append("Added contract note %s (%s) at row %d of '%s'." % (
            note["contract_note"], note["date"].strftime("%d-%b-%Y"), start, PD))
    equities = equities_from_purchases(wb, stocks)
    refs = rebuild_average_price(wb, equities)
    tr = rebuild_status(wb, equities, refs, prices or {})
    if prices:
        write_price_note(wb, tr, price_date)
    wb.calculation.fullCalcOnLoad = True
    wb.save(excel_path)
    return log


def holdings_isins(excel_path, stocks):
    wb = openpyxl.load_workbook(excel_path)
    return [e["isin"] for e in equities_from_purchases(wb, stocks) if e["isin"]]


# --------------------------------------------------------------------------
# NSE closing price
# --------------------------------------------------------------------------
def fetch_bytes(url, timeout=25):
    req = urllib.request.Request(url, headers={
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"),
        "Accept": "*/*", "Accept-Language": "en-US,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _parse_udiff(data, isins):
    out = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        name = [n for n in z.namelist() if n.lower().endswith(".csv")][0]
        rd = csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig"))
        for row in rd:
            row = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
            isin = row.get("ISIN")
            if isin in isins and row.get("ClsPric"):
                series = row.get("SctySrs", "")
                if isin not in out or series == "EQ":
                    out[isin] = float(row["ClsPric"])
    return out


def _parse_secbhav(data, symbol_to_isin):
    out = {}
    rd = csv.DictReader(io.StringIO(data.decode("utf-8-sig", "replace")))
    for row in rd:
        row = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
        isin = symbol_to_isin.get(row.get("SYMBOL"))
        if isin and row.get("CLOSE_PRICE") and row.get("SERIES") == "EQ":
            out[isin] = float(row["CLOSE_PRICE"])
    return out


def get_closing_prices(isins, stocks, today=None, max_back=10, log=print):
    """Return ({isin: price}, price_date).  Empty dict if NSE not reachable."""
    isins = set(isins)
    if not isins:
        return {}, None
    sym = {v["nse_symbol"]: k for k, v in stocks.items()
           if k in isins and v.get("nse_symbol")}
    day = today or dt.date.today()
    for _ in range(max_back + 1):
        if day.weekday() < 5:
            tries = [(UDIFF_URL.format(ymd=day.strftime("%Y%m%d")),
                      lambda d: _parse_udiff(d, isins))]
            if sym:
                tries.append((SECBHAV_URL.format(dmy=day.strftime("%d%m%Y")),
                              lambda d: _parse_secbhav(d, sym)))
            for url, parser in tries:
                try:
                    prices = parser(fetch_bytes(url))
                except urllib.error.HTTPError:
                    continue  # no file for that day (holiday / not yet published)
                except (urllib.error.URLError, OSError) as e:
                    log("Could not reach NSE: %s" % e)
                    return {}, None
                except Exception as e:  # unexpected file layout
                    log("NSE file could not be read (%s)." % e)
                    continue
                if prices:
                    return prices, day
        day -= dt.timedelta(days=1)
    log("No NSE closing-price file found for the last %d days." % max_back)
    return {}, None


# --------------------------------------------------------------------------
# Dashboard (a self-contained web page, opened in your browser - works offline)
# --------------------------------------------------------------------------
def _grp(n):
    """Indian digit grouping for a non-negative integer string."""
    if len(n) <= 3:
        return n
    head, tail = n[:-3], n[-3:]
    head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
    return head + "," + tail


def inr(x, dec=0, sign=False):
    neg = x < 0
    s = "%.*f" % (dec, abs(x))
    ip, _, fp = s.partition(".")
    out = "₹" + _grp(ip) + ("." + fp if fp else "")
    if neg:
        return "−" + out
    return ("+" + out) if sign and x > 0 else out


def pct(x):
    return ("−" if x < 0 else "+") + "%.1f%%" % abs(x * 100)


def load_broker_views(excel_path):
    """Broker views snapshot (broker_views.json), if present next to the Excel or the program."""
    for folder in (os.path.dirname(os.path.abspath(excel_path)), app_dir()):
        try:
            with open(os.path.join(folder, "broker_views.json"), "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            continue
    return {}


def portfolio_data(excel_path, stocks):
    """Read the workbook and work out everything the dashboard shows."""
    wb = openpyxl.load_workbook(excel_path)
    ws = wb[PD]
    total_row = {d: t for d, _, t in purchase_blocks(ws)}
    equities = equities_from_purchases(wb, stocks)

    prices, note_date = {}, None
    st = wb[ST]
    for r in range(2, st.max_row + 1):
        nm, g = st.cell(r, 2).value, st.cell(r, 7).value
        if isinstance(nm, str) and isinstance(g, (int, float)):
            prices[_name_key(nm)] = float(g)
        if isinstance(nm, str) and nm.startswith("Closing prices as on"):
            m = re.search(r"\d{2}-[A-Za-z]{3}-\d{4}", nm)
            if m:
                note_date = m.group(0)

    holdings, purchases = [], []
    for eq in equities:
        qty = cost = 0.0
        for date_row, r in eq["rows"]:
            t = total_row[date_row]
            vals = [ws.cell(rr, 2).value * ws.cell(rr, 3).value
                    for rr in range(date_row + 1, t) if ws.cell(rr, 2).value]
            block_value = sum(vals) or 1
            q, w = ws.cell(r, 2).value, ws.cell(r, 3).value
            charges = float(ws.cell(t, 5).value or 0) * (q * w) / block_value
            qty += q
            cost += q * w + charges
            purchases.append({"date": ws.cell(date_row, 1).value,
                              "name": eq["info"]["status_name"], "qty": q, "wap": w,
                              "charges": charges, "cost": q * w + charges,
                              "rate": (q * w + charges) / q})
        price = prices.get(_name_key(eq["info"]["status_name"]))
        value = qty * price if price is not None else None
        holdings.append({
            "name": eq["info"]["status_name"], "isin": eq["isin"], "qty": qty,
            "cost": cost, "avg": cost / qty if qty else 0, "price": price,
            "value": value, "pl": None if value is None else value - cost,
            "pct": None if value is None else (value - cost) / cost})
    purchases.sort(key=lambda p: p["date"])
    have = [h for h in holdings if h["value"] is not None]
    tot = {"cost": sum(h["cost"] for h in holdings),
           "charges": sum(p["charges"] for p in purchases),
           "value": sum(h["value"] for h in have) if have else None}
    tot["complete"] = len(have) == len(holdings) and bool(holdings)
    if tot["complete"]:
        tot["pl"] = tot["value"] - tot["cost"]
        tot["pct"] = tot["pl"] / tot["cost"] if tot["cost"] else 0
    return {"holdings": holdings, "purchases": purchases, "totals": tot,
            "price_date": note_date, "views": load_broker_views(excel_path)}


def _esc(s):
    import html
    return html.escape(str(s), quote=True)


def _bar(x0, y, length, h, r, positive):
    """Horizontal bar from baseline x0, 4px rounded data-end, square baseline."""
    if length <= 0:
        return ""
    r = min(r, length, h / 2.0)
    if positive:
        x1 = x0 + length
        return ("M%.1f,%.1f H%.1f a%.1f,%.1f 0 0 1 %.1f,%.1f V%.1f a%.1f,%.1f 0 0 1 %.1f,%.1f H%.1f Z"
                % (x0, y, x1 - r, r, r, r, r, y + h - r, r, r, -r, r, x0))
    x1 = x0 - length
    return ("M%.1f,%.1f H%.1f a%.1f,%.1f 0 0 0 %.1f,%.1f V%.1f a%.1f,%.1f 0 0 0 %.1f,%.1f H%.1f Z"
            % (x0, y, x1 + r, r, r, -r, r, y + h - r, r, r, r, r, x0))


def _pl_chart(holdings):
    rows = [h for h in holdings if h["pl"] is not None]
    if not rows:
        return "<p class='muted'>Closing prices are needed for this chart.</p>"
    W, left_pad, right_pad = 500, 125, 125
    lo = min(0, min(h["pl"] for h in rows))
    hi = max(0, max(h["pl"] for h in rows))
    span = (hi - lo) or 1
    inner = W - left_pad - right_pad
    x0 = left_pad + (-lo / span) * inner
    row_h, bar_h = 58, 22
    H = row_h * len(rows) + 8
    out = ['<svg viewBox="0 0 %d %d" role="img" aria-label="Profit or loss by share">' % (W, H)]
    out.append('<line class="base" x1="%.1f" y1="0" x2="%.1f" y2="%d"/>' % (x0, x0, H - 8))
    for i, h in enumerate(rows):
        top = i * row_h
        by = top + 24
        pos = h["pl"] >= 0
        length = abs(h["pl"]) / span * inner
        cls = "gain" if pos else "loss"
        arrow = "▲" if pos else "▼"
        tip = "%s|%s|%s on cost of %s" % (h["name"], inr(h["pl"], 0, True) + " (" + pct(h["pct"]) + ")",
                                          "Profit" if pos else "Loss", inr(h["cost"]))
        out.append('<g class="mark" tabindex="0" data-tip="%s">' % _esc(tip))
        out.append('<rect class="hit" x="0" y="%d" width="%d" height="%d"/>' % (top, W, row_h))
        out.append('<text class="lbl" x="0" y="%d">%s</text>' % (top + 14, _esc(h["name"])))
        out.append('<path class="%s" d="%s"/>' % (cls, _bar(x0, by, length, bar_h, 4, pos)))
        tx = x0 + length + 8 if pos else x0 - length - 8
        anchor = "start" if pos else "end"
        out.append('<text class="val %s" x="%.1f" y="%d" text-anchor="%s">%s %s  %s</text>' % (
            cls, tx, by + 16, anchor, arrow, inr(h["pl"], 0, True), pct(h["pct"])))
        out.append("</g>")
    out.append("</svg>")
    return "".join(out)


def _cv_chart(holdings):
    rows = [h for h in holdings if h["value"] is not None]
    if not rows:
        return "<p class='muted'>Closing prices are needed for this chart.</p>"
    W, left_pad, right_pad = 500, 0, 85
    mx = max(max(h["cost"], h["value"]) for h in rows) or 1
    inner = W - left_pad - right_pad
    row_h, bh = 78, 18
    H = row_h * len(rows) + 8
    out = ['<svg viewBox="0 0 %d %d" role="img" aria-label="Cost against market value by share">' % (W, H)]
    out.append('<line class="base" x1="0" y1="0" x2="0" y2="%d"/>' % (H - 8))
    for i, h in enumerate(rows):
        top = i * row_h
        out.append('<g class="mark" tabindex="0" data-tip="%s">' % _esc(
            "%s|Cost %s|Market value %s" % (h["name"], inr(h["cost"]), inr(h["value"]))))
        out.append('<rect class="hit" x="0" y="%d" width="%d" height="%d"/>' % (top, W, row_h))
        out.append('<text class="lbl" x="0" y="%d">%s</text>' % (top + 14, _esc(h["name"])))
        for j, (key, cls) in enumerate((("cost", "s1"), ("value", "s2"))):
            y = top + 22 + j * (bh + 2)
            ln = h[key] / mx * inner
            out.append('<path class="%s" d="%s"/>' % (cls, _bar(0.0, y, ln, bh, 4, True)))
            out.append('<text class="val" x="%.1f" y="%d">%s</text>' % (ln + 8, y + 14, inr(h[key])))
        out.append("</g>")
    out.append("</svg>")
    return "".join(out)


DASH_CSS = """
:root{color-scheme:light;--page:#f3f5fa;--surface:#fff;--ink:#14213d;--ink2:#5b6478;--grid:#e8ebf2;--base:#c9cfdc;
--s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#f2a600;--other:#9aa3b5;--gain:#0aac23;--loss:#dc3c3d;
--gain-t:#006c10;--loss-t:#b3202a;--ring:rgba(20,33,61,.08);--shadow:0 6px 24px rgba(20,33,61,.08);
--buy-bg:#e3f6e6;--buy-t:#006c10;--hold-bg:#fff1d0;--hold-t:#7a5200;--sell-bg:#fde4e4;--sell-t:#b3202a;--chip:rgba(255,255,255,.14)}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--page:#0b1020;--surface:#151c32;--ink:#eef1f8;--ink2:#9aa5bd;
--grid:#232c47;--base:#3a4565;--s1:#338ced;--s2:#e76624;--s3:#00a888;--s4:#d28e05;--other:#6b7690;--gain:#0aac23;--loss:#dc3c3d;
--gain-t:#53c556;--loss-t:#f28b8b;--ring:rgba(255,255,255,.08);--shadow:0 6px 24px rgba(0,0,0,.35);
--buy-bg:#12351b;--buy-t:#53c556;--hold-bg:#3d3011;--hold-t:#f0c14b;--sell-bg:#3e1a1d;--sell-t:#f28b8b}}
*{box-sizing:border-box}body{margin:0;background:var(--page);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:0 22px}
.band{background:linear-gradient(135deg,#0d1a3f 0%,#1b2f78 60%,#27439a 100%);color:#fff;padding:26px 0 86px}
.band .top{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;flex-wrap:wrap}
.band h1{margin:0;font-size:19px;font-weight:600;letter-spacing:.2px}.band .asof{margin:2px 0 0;color:#b9c6ee;font-size:13px}
.band .stamp{color:#b9c6ee;font-size:12.5px;background:var(--chip);padding:5px 12px;border-radius:999px}
.heroline{margin-top:22px}.heroline .lab{color:#c9d4f5;font-size:14px}
.heroline .big{font-size:60px;font-weight:700;line-height:1.1;margin:4px 0 8px;letter-spacing:-.5px}
.heroline .big.gain{color:#8ef0a3}.heroline .big.loss{color:#ffa3a3}.heroline .arr{font-size:.5em;vertical-align:.16em;margin-right:6px}
.chip{display:inline-block;background:var(--chip);border-radius:999px;padding:4px 14px;font-size:14px;font-weight:600;margin-right:8px}
.heroline .det{color:#c9d4f5;font-size:14px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:16px;margin-top:-58px}
.tile{background:var(--surface);border-radius:16px;padding:18px 20px;box-shadow:var(--shadow);display:flex;gap:14px;align-items:center;border:1px solid var(--ring)}
.tile .ico{flex:none;width:44px;height:44px;border-radius:12px;display:grid;place-items:center;background:linear-gradient(135deg,#e7eeff,#d4e0ff)}
.tile .ico svg{width:22px;height:22px;stroke:#1b2f78;fill:none;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
@media (prefers-color-scheme:dark){.tile .ico{background:linear-gradient(135deg,#22305e,#1a2650)}.tile .ico svg{stroke:#9db8ff}}
.tile .lab{color:var(--ink2);font-size:13px}.tile .v{font-size:26px;font-weight:650;line-height:1.2}
section{margin-top:26px}h2.sec{font-size:17px;margin:0 0 4px;font-weight:650}.sec-cap{color:var(--ink2);font-size:13px;margin:0 0 14px}
.card{background:var(--surface);border-radius:16px;padding:20px 22px;box-shadow:var(--shadow);border:1px solid var(--ring)}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(440px,1fr));gap:16px}
.card h3{font-size:15px;margin:0 0 2px;font-weight:650}.card .cap{color:var(--ink2);font-size:12.5px;margin:0 0 14px}
svg{width:100%;height:auto;display:block;overflow:visible}svg text{font-family:inherit;fill:var(--ink)}
.base{stroke:var(--base);stroke-width:1}.lbl{font-size:12.5px;fill:var(--ink2)!important}.val{font-size:13px;font-weight:600}
.val.gain{fill:var(--gain-t)!important}.val.loss{fill:var(--loss-t)!important}
path.gain{fill:var(--gain)}path.loss{fill:var(--loss)}path.s1{fill:var(--s1)}path.s2{fill:var(--s2)}
.hit{fill:transparent}.mark{outline:none}.mark:hover path,.mark:focus path,.mark:hover rect.seg,.mark:focus rect.seg{opacity:.82}
.mark:focus .hit{stroke:var(--base)}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:12.5px;color:var(--ink2);margin:0 0 10px}
.legend i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.stock{margin-bottom:16px}.stock .head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap}
.stock .nm{font-size:19px;font-weight:650}.stock .isin{color:var(--ink2);font-size:12.5px}
.pl-chip{font-weight:650;font-size:14px;padding:6px 14px;border-radius:999px}
.pl-chip.gain{background:var(--buy-bg);color:var(--buy-t)}.pl-chip.loss{background:var(--sell-bg);color:var(--sell-t)}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:12px;margin:16px 0 6px}
.facts div{background:var(--page);border-radius:12px;padding:10px 14px}.facts .k{color:var(--ink2);font-size:12px}.facts .x{font-size:17px;font-weight:650}
.ladder-t{font-size:13px;color:var(--ink2);margin:14px 0 2px}
.brokers{margin-top:18px;border-top:1px solid var(--grid);padding-top:16px}
.brokers h4{margin:0 0 2px;font-size:14.5px;font-weight:650}.brokers .sum{color:var(--ink2);font-size:13px;margin:0 0 12px}
table{width:100%;border-collapse:collapse;font-size:13.5px}th{font-weight:600;color:var(--ink2);text-align:right;padding:8px 10px;border-bottom:1px solid var(--base);font-size:12.5px}
td{text-align:right;padding:9px 10px;border-bottom:1px solid var(--grid);font-variant-numeric:tabular-nums}
th:first-child,td:first-child,.l{text-align:left}tfoot td{font-weight:650;border-bottom:0;border-top:1px solid var(--base)}
td.gain{color:var(--gain-t)}td.loss{color:var(--loss-t)}.muted{color:var(--ink2)}.scroll{overflow-x:auto}
.pill{display:inline-block;padding:3px 11px;border-radius:999px;font-size:12.5px;font-weight:650;white-space:nowrap}
.pill.buy{background:var(--buy-bg);color:var(--buy-t)}.pill.hold{background:var(--hold-bg);color:var(--hold-t)}.pill.sell{background:var(--sell-bg);color:var(--sell-t)}
.note{color:var(--ink2);font-size:12px;margin-top:10px}
.disc{margin:28px 0 8px;color:var(--ink2);font-size:12.5px;line-height:1.55;border-left:3px solid var(--base);padding:2px 0 2px 14px}
.disc a{color:inherit}
#tip{position:fixed;pointer-events:none;background:var(--surface);color:var(--ink);border:1px solid var(--base);border-radius:10px;padding:8px 12px;font-size:12.5px;box-shadow:var(--shadow);display:none;z-index:9;max-width:300px}
#tip b{display:block;font-size:14px;margin:1px 0}#tip span{color:var(--ink2);display:block}
footer{height:36px}
.lad{overflow-x:auto}.lad svg{min-width:620px}
"""

ICONS = {
    "wallet": '<svg viewBox="0 0 24 24"><rect x="3" y="6" width="18" height="13" rx="3"/><path d="M3 10h18M16 14.5h2"/></svg>',
    "chart": '<svg viewBox="0 0 24 24"><path d="M5 20V10M12 20V4M19 20v-7"/></svg>',
    "receipt": '<svg viewBox="0 0 24 24"><path d="M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6"/></svg>',
}

RATING_BUCKET = {"buy": "buy", "add": "buy", "accumulate": "buy", "outperform": "buy", "overweight": "buy",
                 "strong buy": "buy", "long": "buy",
                 "hold": "hold", "neutral": "hold", "reduce": "sell", "sell": "sell", "underperform": "sell",
                 "underweight": "sell", "equal-weight": "hold", "market perform": "hold"}


def bucket(rating):
    return RATING_BUCKET.get(str(rating).strip().lower(), "hold")


def tip_text(*parts):
    return "|".join(str(p).replace("|", "/") for p in parts)


def _ladder(h, avg_target):
    """Closing price against your average price and the brokers' average target."""
    pts = [("Your average", h["avg"], "sq", "var(--s1)"),
           ("Closing", h["price"], "ci", "var(--ink)")]
    if avg_target:
        pts.append(("Broker avg target", avg_target, "di", "var(--gain)"))
    pts = [p for p in pts if p[1] is not None]
    if len(pts) < 2:
        return ""
    W, L, R, y = 980, 100, 100, 56
    lo, hi = min(p[1] for p in pts), max(p[1] for p in pts)
    span = (hi - lo) or 1
    xs = lambda v: L + (v - lo) / span * (W - L - R)
    out = ['<svg viewBox="0 0 %d 108" role="img" aria-label="Closing price against your average price and broker target">' % W]
    out.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="var(--grid)" stroke-width="4" stroke-linecap="round"/>' % (L - 20, y, W - R + 20, y))
    if h["price"] is not None and h["avg"]:
        a, b = sorted((xs(h["price"]), xs(h["avg"])))
        col = "var(--loss)" if h["price"] < h["avg"] else "var(--gain)"
        out.append('<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="%s" stroke-width="4" stroke-linecap="round" opacity=".85"/>' % (a, y, b, y, col))
    for i, (name, v, shape, col) in enumerate(sorted(pts, key=lambda p: p[1])):
        x = xs(v)
        above = i % 2 == 0
        tx = min(max(x, 70), W - 70)
        ny, vy = (y - 30, y - 15) if above else (y + 28, y + 44)
        out.append('<g class="mark" tabindex="0" data-tip="%s">' % _esc(tip_text(name, inr(v, 2), "")))
        out.append('<rect class="hit" x="%.1f" y="%d" width="40" height="%d"/>' % (x - 20, y - 40, 80))
        if shape == "ci":
            out.append('<circle cx="%.1f" cy="%d" r="7" fill="%s" stroke="var(--surface)" stroke-width="2"/>' % (x, y, col))
        elif shape == "sq":
            out.append('<rect x="%.1f" y="%d" width="13" height="13" rx="2" fill="%s" stroke="var(--surface)" stroke-width="2"/>' % (x - 6.5, y - 6.5, col))
        else:
            out.append('<path d="M%.1f,%d l7.5,7.5 l-7.5,7.5 l-7.5,-7.5 z" fill="%s" stroke="var(--surface)" stroke-width="2"/>' % (x, y - 7.5, col))
        out.append('<text class="lbl" x="%.1f" y="%d" text-anchor="middle">%s</text>' % (tx, ny, _esc(name)))
        out.append('<text class="val" x="%.1f" y="%d" text-anchor="middle">%s</text>' % (tx, vy, inr(v, 2)))
        out.append("</g>")
    out.append("</svg>")
    return "".join(out)


def _seg_bar(counts, labels=("Buy", "Hold", "Sell")):
    total = sum(counts.values()) or 1
    W, H = 980, 12
    order = (("buy", "var(--gain)"), ("hold", "#f2a600"), ("sell", "var(--loss)"))
    out = ['<svg viewBox="0 0 %d %d" role="img" aria-label="Broker ratings split">' % (W, H)]
    x = 0.0
    for key, col in order:
        n = counts.get(key, 0)
        if not n:
            continue
        w = n / total * W
        out.append('<g class="mark" tabindex="0" data-tip="%s"><rect class="seg" x="%.1f" y="0" width="%.1f" height="%d" rx="6" fill="%s"/></g>' % (
            _esc(tip_text(key.capitalize(), "%d of %d brokers" % (n, total), "")), x + 1, max(w - 2, 2), H, col))
        x += w
    out.append("</svg>")
    return "".join(out)


def _views_block(h, info):
    views = info.get("views") or []
    if not views:
        return ""
    price = h["price"]
    tg = [v["target"] for v in views if v.get("target")]
    avg_t = sum(tg) / len(tg) if tg else None
    cons = info.get("consensus") or {}
    counts = cons.get("counts")
    if not counts:
        counts = {}
        for v in views:
            counts[bucket(v["rating"])] = counts.get(bucket(v["rating"]), 0) + 1
        basis = "the %d brokers shown" % len(views)
    else:
        basis = cons.get("label", "all brokers")
    n = sum(counts.values())
    line = ("%d of %d rate it Buy, %d Hold, %d Sell (%s)." % (
        counts.get("buy", 0), n, counts.get("hold", 0), counts.get("sell", 0), basis))
    if avg_t and price:
        line += " Average target of the brokers shown: %s, %s the closing price." % (
            inr(avg_t), ("%.1f%% above" % ((avg_t / price - 1) * 100)) if avg_t >= price
            else ("%.1f%% below" % ((1 - avg_t / price) * 100)))
    rows = []
    for v in views:
        b = bucket(v["rating"])
        sym = {"buy": "▲", "hold": "●", "sell": "▼"}[b]
        up = ""
        if v.get("target") and price:
            u = v["target"] / price - 1
            up = "<td class='%s'>%s</td>" % ("gain" if u >= 0 else "loss", pct(u))
        else:
            up = "<td>&mdash;</td>"
        try:
            d = dt.datetime.strptime(v["date"], "%Y-%m-%d").strftime("%d-%b-%Y")
        except (KeyError, ValueError):
            d = _esc(v.get("date", ""))
        note = "<br><span class='muted' style='font-size:12px'>%s</span>" % _esc(v["note"]) if v.get("note") else ""
        src = v.get("source", "")
        name = _esc(v["broker"])
        if src.startswith("http"):
            name = "<a href='%s' target='_blank' rel='noopener' style='color:inherit'>%s</a>" % (_esc(src), name)
        rows.append("<tr><td>%s%s</td><td><span class='pill %s'>%s %s</span></td><td>%s</td>%s<td>%s</td></tr>" % (
            name, note, b, sym, _esc(v["rating"]), inr(v["target"]) if v.get("target") else "&mdash;", up, d))
    legend = ('<div class="legend"><span><i style="background:var(--gain)"></i>Buy</span>'
              '<span><i style="background:#f2a600"></i>Hold</span><span><i style="background:var(--loss)"></i>Sell</span></div>')
    return ('<div class="brokers"><h4>What brokers say</h4><p class="sum">%s</p>%s%s'
            '<div class="scroll" style="margin-top:12px"><table><thead><tr><th>Broker</th><th>Rating</th>'
            '<th>Target</th><th>vs closing</th><th>Date</th></tr></thead><tbody>%s</tbody></table></div></div>') % (
        _esc(line), legend, _seg_bar(counts), "".join(rows)), avg_t


def _stock_card(h, views_by_isin):
    info = views_by_isin.get(h["isin"], {})
    block = _views_block(h, info) if info.get("views") else ("", None)
    vblock, avg_t = block if isinstance(block, tuple) else (block, None)
    if h["pl"] is None:
        chip = ""
    else:
        c = "gain" if h["pl"] >= 0 else "loss"
        a = "▲" if h["pl"] >= 0 else "▼"
        chip = "<span class='pl-chip %s'>%s %s &nbsp;%s</span>" % (c, a, inr(h["pl"], 0, True), pct(h["pct"]))
    facts = [("Quantity", "%g" % h["qty"]), ("Your average price", inr(h["avg"], 2)),
             ("Closing price", inr(h["price"], 2) if h["price"] is not None else "&mdash;"),
             ("Invested", inr(h["cost"])), ("Market value", inr(h["value"]) if h["value"] is not None else "&mdash;")]
    fx = "".join("<div><div class='k'>%s</div><div class='x'>%s</div></div>" % (k, v) for k, v in facts)
    lad = _ladder(h, avg_t) if h["price"] is not None else ""
    lad_t = "<div class='ladder-t'>Where the price stands</div>" if lad else ""
    lad = '<div class="lad">%s</div>' % lad if lad else ""
    return ('<div class="card stock"><div class="head"><div><div class="nm">%s</div><div class="isin">%s</div></div>%s</div>'
            '<div class="facts">%s</div>%s%s%s</div>') % (_esc(h["name"]), _esc(h["isin"]), chip, fx, lad_t, lad, vblock)


def _alloc_bar(holdings):
    rows = [(h["name"], h["value"] if h["value"] is not None else h["cost"]) for h in holdings]
    total = sum(v for _, v in rows) or 1
    rows.sort(key=lambda r: -r[1])
    if len(rows) > 5:
        rows = rows[:4] + [("Other", sum(v for _, v in rows[4:]))]
    cols = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--other)"]
    W, H = 1000, 12
    out = ['<svg viewBox="0 0 %d %d" role="img" aria-label="Share of portfolio by value">' % (W, H)]
    x = 0.0
    leg = []
    for i, (nm, v) in enumerate(rows):
        w = v / total * W
        out.append('<g class="mark" tabindex="0" data-tip="%s"><rect class="seg" x="%.1f" y="0" width="%.1f" height="%d" rx="6" fill="%s"/></g>' % (
            _esc(tip_text(nm, "%.1f%% of portfolio" % (v / total * 100), inr(v))), x + 1, max(w - 2, 2), H, cols[i]))
        x += w
        leg.append('<span><i style="background:%s"></i>%s &middot; %.0f%%</span>' % (cols[i], _esc(nm), v / total * 100))
    out.append("</svg>")
    return '<div class="legend" style="margin-top:2px">%s</div>%s' % ("".join(leg), "".join(out))


DASH_JS = """
(function(){var tip=document.getElementById('tip');
function show(el,x,y){var p=el.getAttribute('data-tip').split('|');tip.textContent='';
var b=document.createElement('b');b.textContent=p[1]||'';tip.appendChild(b);
[p[0]].concat(p.slice(2)).forEach(function(t){if(!t)return;var s=document.createElement('span');s.textContent=t;tip.appendChild(s);});
tip.style.display='block';var w=tip.offsetWidth,h=tip.offsetHeight;
tip.style.left=Math.min(x+14,window.innerWidth-w-8)+'px';tip.style.top=Math.max(8,y-h-10)+'px';}
function hide(){tip.style.display='none';}
document.querySelectorAll('.mark').forEach(function(m){
m.addEventListener('pointermove',function(e){show(m,e.clientX,e.clientY)});
m.addEventListener('pointerleave',hide);
m.addEventListener('focus',function(){var r=m.getBoundingClientRect();show(m,r.left+r.width/2,r.top+10)});
m.addEventListener('blur',hide);});})();
(function(){if(location.protocol!=='http:')return;
var id=Math.random().toString(36).slice(2);
function ping(){try{fetch('ping?id='+id,{method:'POST',cache:'no-store',keepalive:true}).catch(function(){});}catch(e){}}
function bye(){try{navigator.sendBeacon('bye?id='+id);}catch(e){}}
ping();setInterval(ping,2000);
window.addEventListener('pageshow',ping);
window.addEventListener('pagehide',bye);
})();
"""


def build_dashboard_html(data):
    t, hs = data["totals"], data["holdings"]
    views = data.get("views") or {}
    vs = views.get("stocks") or {}
    now = dt.datetime.now().strftime("%d-%b-%Y %H:%M")
    asof = ("Closing prices as on %s (NSE)" % data["price_date"]
            if data["price_date"] else "Closing prices as entered in the Excel")
    if t["complete"]:
        cls = "gain" if t["pl"] >= 0 else "loss"
        arrow = "▲" if t["pl"] >= 0 else "▼"
        word = "Profit" if t["pl"] >= 0 else "Loss"
        hero = ('<div class="heroline"><div class="lab">%s on your current holdings</div>'
                '<div class="big %s"><span class="arr">%s</span>%s</div>'
                '<span class="chip">%s</span><span class="det">on %s invested &middot; market value %s</span></div>') % (
            word, cls, arrow, inr(t["pl"], 0, True), pct(t["pct"]), inr(t["cost"]), inr(t["value"]))
    else:
        hero = ('<div class="heroline"><div class="lab">Profit / (loss)</div><div class="big">&mdash;</div>'
                '<span class="det">Closing prices are missing for some shares. Run the program again with internet access.</span></div>')
    tiles = ('<div class="tiles">'
             '<div class="tile"><div class="ico">%s</div><div><div class="lab">Invested (incl. all charges)</div><div class="v">%s</div></div></div>'
             '<div class="tile"><div class="ico">%s</div><div><div class="lab">Market value</div><div class="v">%s</div></div></div>'
             '<div class="tile"><div class="ico">%s</div><div><div class="lab">Charges and taxes paid</div><div class="v">%s</div></div></div>'
             '</div>') % (ICONS["wallet"], inr(t["cost"]), ICONS["chart"],
                          inr(t["value"]) if t["value"] is not None else "&mdash;", ICONS["receipt"], inr(t["charges"]))

    alloc = ('<section><div class="card"><h3>Where your money is</h3><p class="cap">Share of the portfolio by market value.</p>%s</div></section>'
             % _alloc_bar(hs))

    cards = "".join(_stock_card(h, vs) for h in hs)
    stocks = ('<section><h2 class="sec">Your shares</h2><p class="sec-cap">Each share with the latest broker views.</p>%s</section>' % cards)

    charts = ('<section><div class="grid2"><div class="card"><h3>Profit / (loss) by share</h3>'
              '<p class="cap">Market value less total cost.</p>%s</div>'
              '<div class="card"><h3>Cost against market value</h3><p class="cap">What you paid, and what it is worth now.</p>'
              '<div class="legend"><span><i style="background:var(--s1)"></i>Cost</span>'
              '<span><i style="background:var(--s2)"></i>Market value</span></div>%s</div></div></section>') % (
        _pl_chart(hs), _cv_chart(hs))

    def hrow(h):
        if h["pl"] is None:
            tail = "<td>&mdash;</td><td>&mdash;</td><td>&mdash;</td><td>&mdash;</td>"
        else:
            c = "gain" if h["pl"] >= 0 else "loss"
            a = "▲" if h["pl"] >= 0 else "▼"
            tail = ("<td>%s</td><td>%s</td><td class='%s'>%s %s</td><td class='%s'>%s</td>" % (
                inr(h["price"], 2), inr(h["value"]), c, a, inr(h["pl"], 0, True), c, pct(h["pct"])))
        return "<tr><td>%s</td><td>%g</td><td>%s</td><td>%s</td>%s</tr>" % (
            _esc(h["name"]), h["qty"], inr(h["avg"], 2), inr(h["cost"]), tail)

    foot = "<tr><td>Total</td><td></td><td></td><td>%s</td><td></td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        inr(t["cost"]), inr(t["value"]) if t["value"] is not None else "&mdash;",
        inr(t["pl"], 0, True) if t["complete"] else "&mdash;", pct(t["pct"]) if t["complete"] else "&mdash;")
    holdings = ('<section><div class="card"><h3>Holdings</h3><p class="cap">Average price includes brokerage, taxes and all charges.</p>'
                '<div class="scroll"><table><thead><tr><th>Share</th><th>Qty</th><th>Average price</th><th>Cost</th>'
                '<th>Closing price</th><th>Market value</th><th>Profit / (loss)</th><th>%%</th></tr></thead>'
                '<tbody>%s</tbody><tfoot>%s</tfoot></table></div></div></section>') % ("".join(hrow(h) for h in hs), foot)

    prow = "".join("<tr><td>%s</td><td class='l'>%s</td><td>%g</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        p["date"].strftime("%d-%b-%Y"), _esc(p["name"]), p["qty"], inr(p["wap"], 2), inr(p["rate"], 2), inr(p["cost"], 2))
        for p in reversed(data["purchases"]))
    hist = ('<section><div class="card"><h3>Purchase history</h3><p class="cap">Latest first.</p><div class="scroll"><table><thead><tr>'
            '<th>Date</th><th class="l">Share</th><th>Qty</th><th>Price</th><th>Cost per share</th><th>Total cost</th></tr></thead>'
            '<tbody>%s</tbody></table></div></div></section>') % prow

    disc = ""
    if vs:
        disc = ('<div class="disc"><b>About the broker views.</b> %s Compiled %s from public sources, '
                'and not updated by this program, so check the dates. They are other people’s opinions, '
                'not advice from this dashboard. Please speak to your own adviser before acting on them.</div>') % (
            _esc(views.get("note", "")), _esc(views.get("as_of", "")))

    return ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width,initial-scale=1"><title>Share portfolio dashboard</title><style>%s</style></head><body>'
            '<header class="band"><div class="wrap"><div class="top"><div><h1>Share portfolio</h1><p class="asof">%s</p></div>'
            '<div class="stamp">Updated %s</div></div>%s</div></header>'
            '<main class="wrap">%s%s%s%s%s%s%s</main><footer></footer><div id="tip" role="tooltip"></div><script>%s</script></body></html>') % (
        DASH_CSS, asof, now, hero, tiles, alloc, stocks, charts, holdings, hist, disc, DASH_JS)


class DashServer:
    """Shows Dashboard.html from this computer only (127.0.0.1, never the internet).

    The page tells this server it is still open (and when it is closed), so the
    program window can close itself when the dashboard is closed.
    """
    TIMEOUT = 150   # seconds of silence before a page counts as closed (safety net)
    GRACE = 5       # seconds after the page says goodbye (a reload pings again)

    def __init__(self, html_path):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from urllib.parse import urlparse, parse_qs
        self.html_path = html_path
        self.token = secrets.token_urlsafe(9)
        self.clients = {}            # page id -> {"seen": time, "gone": time or None}
        self.lock = threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):      # no console in the windowed program
                pass

            def _reply(self, code, body=b"", ctype="text/plain"):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                if body:
                    self.wfile.write(body)

            def _route(self):
                u = urlparse(self.path)
                parts = u.path.strip("/").split("/")
                if len(parts) != 2 or parts[0] != outer.token:
                    return self._reply(404)
                what, q = parts[1], parse_qs(u.query)
                cid = (q.get("id") or [""])[0][:40]
                if what == "Dashboard.html" and self.command == "GET":
                    try:
                        with open(outer.html_path, "rb") as f:
                            return self._reply(200, f.read(), "text/html; charset=utf-8")
                    except OSError:
                        return self._reply(404)
                if what in ("ping", "bye") and cid:
                    outer.note(cid, what == "bye")
                    return self._reply(204)
                return self._reply(404)

            def do_GET(self):
                self._route()

            def do_POST(self):
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    if n:
                        self.rfile.read(min(n, 4096))
                except (ValueError, OSError):
                    pass
                self._route()

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def url(self):
        return "http://127.0.0.1:%d/%s/Dashboard.html" % (self.port, self.token)

    def note(self, cid, gone):
        with self.lock:
            c = self.clients.setdefault(cid, {"seen": 0.0, "gone": None})
            if gone:
                c["gone"] = time.time()
            else:
                c["seen"], c["gone"] = time.time(), None

    def refresh_all(self):
        """After the computer slept, give every open page time to ping again."""
        with self.lock:
            for c in self.clients.values():
                if c["gone"] is None:
                    c["seen"] = time.time()

    def everything_closed(self):
        """True once a dashboard page has been open and none is open any more."""
        now = time.time()
        with self.lock:
            if not self.clients:
                return False
            for c in self.clients.values():
                if c["gone"] is not None:
                    if now - c["gone"] <= self.GRACE:
                        return False
                elif now - c["seen"] <= self.TIMEOUT:
                    return False
            return True

    def stop(self):
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except Exception:
            pass


def write_dashboard(excel_path, stocks, open_it=True, server=None):
    data = portfolio_data(excel_path, stocks)
    path = os.path.join(os.path.dirname(os.path.abspath(excel_path)), "Dashboard.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(build_dashboard_html(data))
    if open_it:
        import webbrowser
        webbrowser.open(server.url() if server else "file:///" + path.replace("\\", "/"))
    return path


# --------------------------------------------------------------------------
# Command line (used for testing; the normal way is the window)
# --------------------------------------------------------------------------
def collect_notes(files, passwords, already, log, ask_password=None):
    """Parse PDFs.  Returns list of new notes."""
    notes, seen = [], set(already)
    for path in files:
        name = os.path.basename(path)
        pws = list(passwords)
        while True:
            try:
                text = read_pdf_text(path, pws)
                break
            except NeedPassword:
                pw = ask_password(name) if ask_password else None
                if not pw:
                    log("%s: password needed - skipped." % name)
                    text = None
                    break
                pws.append(pw)
                passwords.append(pw)
            except Exception as e:
                log("%s: could not be opened (%s) - skipped." % (name, e))
                text = None
                break
        if text is None:
            continue
        try:
            note = parse_contract_note(text, name)
        except NotAContractNote:
            log("%s: not a Geojit contract note - skipped." % name)
            continue
        except Exception as e:
            log("%s: %s - skipped." % (name, e))
            continue
        if note["has_sale"]:
            log("%s: contains a SALE - this program only records purchases, skipped." % name)
            continue
        if note["contract_note"] in seen:
            log("%s: contract note %s is already in the Excel - skipped." % (
                name, note["contract_note"]))
            continue
        seen.add(note["contract_note"])
        notes.append(note)
    return notes


def ensure_stocks(notes, settings):
    changed = False
    for n in notes:
        for t in n["trades"]:
            if t["isin"] not in settings["stocks"]:
                nice = re.sub(r"\b(LIMITED|LTD\.?)\b", "", t["name"], flags=re.I).strip().title()
                settings["stocks"][t["isin"]] = {
                    "purchase_name": nice, "avg_name": nice, "status_name": nice,
                    "nse_symbol": ""}
                changed = True
    if changed:
        save_settings(settings)


def cli(argv):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--excel", required=True)
    ap.add_argument("--pdf", nargs="+", required=True)
    ap.add_argument("--password", default="")
    ap.add_argument("--price", nargs="*", default=[], help="ISIN=price")
    a = ap.parse_args(argv)
    s = load_settings()
    wb = openpyxl.load_workbook(a.excel)
    done = recorded_notes(wb)
    notes = collect_notes(a.pdf, [a.password], done, print)
    ensure_stocks(notes, s)
    prices = {k: float(v) for k, v in (p.split("=") for p in a.price)}
    for line in update_workbook(a.excel, notes, s["stocks"], prices,
                                dt.date.today() if prices else None):
        print(line)


# --------------------------------------------------------------------------
# The window
# --------------------------------------------------------------------------
class Controller:
    """Everything the window does, kept apart from the screen code."""

    def __init__(self, log, ask_password, ask_price):
        self.log = log
        self.ask_password = ask_password
        self.ask_price = ask_price
        self.settings = load_settings()
        self.passwords = []
        saved = recall_password(self.settings)
        if saved:
            self.passwords.append(saved)
        self.pending = []
        self.interactive = True
        self.dash_server = None

    def find_files(self, folder):
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            self.log("Cannot open folder: %s" % folder)
            return []
        return [os.path.join(folder, n) for n in names if n.lower().endswith(".pdf")]

    def scan(self, excel, files):
        wb = openpyxl.load_workbook(excel)
        done = recorded_notes(wb)
        n_before = len(self.passwords)

        def asker(name):
            pw = self.ask_password(name)
            return pw

        self.pending = collect_notes(files, self.passwords, done, self.log, asker)
        if len(self.passwords) > n_before:
            self.offer_remember = self.passwords[-1]
        else:
            self.offer_remember = None
        return self.pending

    def preview_rows(self):
        rows = []
        for n in self.pending:
            for t in allocate(n):
                rows.append((n["date"].strftime("%d-%b-%Y"), n["contract_note"],
                             t["name"], "%g" % t["qty"], "%.2f" % t["wap"],
                             "%.2f" % t["charges"], "%.2f" % t["rate"]))
        return rows

    def open_dashboard(self, excel):
        import webbrowser
        path = write_dashboard(excel, self.settings["stocks"], open_it=False)
        server = None
        if self.settings.get("close_with_dashboard", True):
            try:
                if self.dash_server is None:
                    self.dash_server = DashServer(path)
                server = self.dash_server
            except Exception as e:
                self.log("Note: this window will not close by itself (%r)." % (e,))
        webbrowser.open(server.url() if server else "file:///" + path.replace("\\", "/"))
        self.log("Dashboard opened in your browser (%s)." % path)
        if server:
            self.log("This window will close by itself when you close the dashboard.")

    def commit(self, excel, want_prices, want_dashboard=True):
        ensure_stocks(self.pending, self.settings)
        stocks = self.settings["stocks"]
        prices, pdate = {}, None
        if want_prices:
            isins = set(holdings_isins(excel, stocks))
            for n in self.pending:
                isins.update(t["isin"] for t in n["trades"])
            self.log("Fetching closing prices from NSE ...")
            prices, pdate = get_closing_prices(isins, stocks, log=self.log)
            for isin in sorted(isins):
                if isin not in prices:
                    nm = stocks.get(isin, {}).get("status_name", isin)
                    p = self.ask_price(nm) if self.interactive else None
                    if not self.interactive:
                        self.log("No new NSE price for %s - the previous price is kept." % nm)
                    if p:
                        prices[isin] = p
                        pdate = pdate or dt.date.today()
            if prices and pdate:
                for isin, p in prices.items():
                    self.log("Closing price %s: %.2f" % (
                        stocks.get(isin, {}).get("status_name", isin), p))
                self.log("Prices dated %s." % pdate.strftime("%d-%b-%Y"))
        lines = update_workbook(excel, self.pending, stocks, prices, pdate)
        for line in lines:
            self.log(line)
        self.pending = []
        self.log("Excel updated.")
        if want_dashboard:
            self.open_dashboard(excel)


def main():
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog, ttk

    root = tk.Tk()
    root.title(APP_NAME)
    root.geometry("940x620")

    log_path = os.path.join(app_dir(), "share_tracker_log.txt")

    def log(msg):
        text.configure(state="normal")
        text.insert("end", msg + "\n")
        text.see("end")
        text.configure(state="disabled")
        root.update_idletasks()
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write("%s  %s\n" % (dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg))
        except OSError:
            pass

    def ask_password(name):
        return simpledialog.askstring(
            APP_NAME, "%s is password protected.\nEnter the password:" % name,
            show="*", parent=root)

    def ask_price(name):
        return simpledialog.askfloat(
            APP_NAME, "Could not get the NSE closing price for %s.\n"
            "Type the closing price, or Cancel to keep the old one:" % name,
            parent=root, minvalue=0.0)

    ctl = Controller(log, ask_password, ask_price)
    s = ctl.settings

    excel_var = tk.StringVar(value=s.get("excel_path") or "")
    if not excel_var.get():
        for n in sorted(os.listdir(app_dir())):
            if n.lower().startswith("shares") and n.lower().endswith(".xlsx"):
                excel_var.set(os.path.join(app_dir(), n))
                break
    pdf_var = tk.StringVar(value=s.get("pdf_folder") or app_dir())
    prices_var = tk.BooleanVar(value=True)
    dash_var = tk.BooleanVar(value=True)
    auto_var = tk.BooleanVar(value=bool(s.get("auto_run", True)))
    close_var = tk.BooleanVar(value=bool(s.get("close_with_dashboard", True)))

    frm = ttk.Frame(root, padding=10)
    frm.pack(fill="both", expand=True)

    ttk.Label(frm, text="Excel file").grid(row=0, column=0, sticky="w")
    ttk.Entry(frm, textvariable=excel_var, width=80).grid(row=0, column=1, sticky="we", padx=6)
    ttk.Button(frm, text="Browse...", command=lambda: browse_excel()).grid(row=0, column=2)
    ttk.Label(frm, text="Folder with PDFs").grid(row=1, column=0, sticky="w", pady=4)
    ttk.Entry(frm, textvariable=pdf_var, width=80).grid(row=1, column=1, sticky="we", padx=6)
    ttk.Button(frm, text="Browse...", command=lambda: browse_pdf()).grid(row=1, column=2)
    frm.columnconfigure(1, weight=1)

    bar = ttk.Frame(frm)
    bar.grid(row=2, column=0, columnspan=3, sticky="w", pady=6)
    b_scan = ttk.Button(bar, text="1. Read contract notes in folder")
    b_pick = ttk.Button(bar, text="1. Choose PDF file(s)...")
    b_add = ttk.Button(bar, text="2. Add to Excel", state="disabled")
    b_px = ttk.Button(bar, text="Update closing prices only")
    b_dash = ttk.Button(bar, text="Open dashboard")
    for b in (b_scan, b_pick, b_add, b_px, b_dash):
        b.pack(side="left", padx=4)
    opts = ttk.Frame(frm)
    opts.grid(row=2, column=2, sticky="e")
    ttk.Checkbutton(frm, text="Also fetch closing prices from NSE",
                    variable=prices_var).grid(row=5, column=0, columnspan=2, sticky="w")
    ttk.Checkbutton(frm, text="Open the dashboard after updating Excel",
                    variable=dash_var).grid(row=6, column=0, columnspan=2, sticky="w")
    ttk.Checkbutton(frm, text="Run everything automatically when this program opens",
                    variable=auto_var).grid(row=7, column=0, columnspan=2, sticky="w")
    ttk.Checkbutton(frm, text="Close this window when I close the dashboard",
                    variable=close_var).grid(row=8, column=0, columnspan=2, sticky="w")

    cols = ("Date", "Contract note", "Share", "Qty", "Price", "Charges", "Cost per share")
    tree = ttk.Treeview(frm, columns=cols, show="headings", height=7)
    for c, w in zip(cols, (90, 100, 260, 60, 90, 90, 110)):
        tree.heading(c, text=c)
        tree.column(c, width=w, anchor="w")
    tree.grid(row=3, column=0, columnspan=3, sticky="nsew")
    text = tk.Text(frm, height=14, state="disabled", wrap="word")
    text.grid(row=4, column=0, columnspan=3, sticky="nsew", pady=(8, 0))
    frm.rowconfigure(3, weight=1)
    frm.rowconfigure(4, weight=2)

    def guard(fn):
        def run(*a, **k):
            try:
                return fn(*a, **k)
            except PermissionError:
                messagebox.showerror(APP_NAME, "The Excel file is open in Excel.\n"
                                     "Please close it and try again.")
            except Exception as e:
                log("ERROR: %r" % (e,))
                try:
                    import traceback
                    with open(os.path.join(app_dir(), "error_log.txt"), "a") as f:
                        f.write(traceback.format_exc() + "\n")
                except OSError:
                    pass
                messagebox.showerror(APP_NAME, "Something went wrong:\n%s" % e)
        return run

    def save_paths():
        ctl.settings["excel_path"] = excel_var.get()
        ctl.settings["pdf_folder"] = pdf_var.get()
        ctl.settings["auto_run"] = bool(auto_var.get())
        ctl.settings["close_with_dashboard"] = bool(close_var.get())
        save_settings(ctl.settings)

    def browse_excel():
        p = filedialog.askopenfilename(filetypes=[("Excel", "*.xlsx")])
        if p:
            excel_var.set(p)

    def browse_pdf():
        p = filedialog.askdirectory()
        if p:
            pdf_var.set(p)

    def show(files, auto=False):
        if not os.path.isfile(excel_var.get()):
            messagebox.showerror(APP_NAME, "Please choose your Excel (.xlsx) file first.")
            return
        save_paths()
        for i in tree.get_children():
            tree.delete(i)
        notes = ctl.scan(excel_var.get(), files)
        if ctl.offer_remember and messagebox.askyesno(
                APP_NAME, "Remember this password on this computer?\n"
                "(Stored encrypted, usable only by your Windows login.)"):
            if not remember_password(ctl.settings, ctl.offer_remember):
                log("Could not store the password; you will be asked again next time.")
        for row in ctl.preview_rows():
            tree.insert("", "end", values=row)
        for n in notes:
            for w in n["warnings"]:
                log("WARNING (contract note %s): %s" % (n["contract_note"], w))
        if notes:
            b_add.configure(state="normal")
            if auto and not any(n["warnings"] for n in notes):
                log("Found %d new contract note(s). Adding automatically "
                    "(a backup copy is saved first)." % len(notes))
                add_now()
            else:
                log("Found %d new contract note(s). Check the table, then click 'Add to Excel'." % len(notes))
        else:
            b_add.configure(state="disabled")
            if prices_var.get():
                log("Nothing new to add - refreshing closing prices and the dashboard.")
                ctl.pending = []
                ctl.commit(excel_var.get(), True, dash_var.get())
            else:
                log("Nothing new to add.")
                if dash_var.get():
                    ctl.open_dashboard(excel_var.get())

    def do_scan(auto=False):
        ctl.interactive = not auto
        try:
            show(ctl.find_files(pdf_var.get()), auto)
        finally:
            ctl.interactive = True

    def do_pick():
        files = filedialog.askopenfilenames(filetypes=[("PDF", "*.pdf *.PDF")])
        if files:
            show(list(files))

    def add_now():
        ctl.commit(excel_var.get(), prices_var.get(), dash_var.get())
        for i in tree.get_children():
            tree.delete(i)
        b_add.configure(state="disabled")

    def do_add():
        if not messagebox.askyesno(APP_NAME, "Add %d contract note(s) to the Excel file?\n"
                                   "A backup copy is saved first." % len(ctl.pending)):
            return
        add_now()

    def do_prices():
        if not os.path.isfile(excel_var.get()):
            messagebox.showerror(APP_NAME, "Please choose your Excel (.xlsx) file first.")
            return
        save_paths()
        ctl.pending = []
        ctl.commit(excel_var.get(), True, dash_var.get())

    b_scan.configure(command=guard(do_scan))
    b_pick.configure(command=guard(do_pick))
    b_add.configure(command=guard(do_add))
    b_px.configure(command=guard(do_prices))

    def do_dash():
        if not os.path.isfile(excel_var.get()):
            messagebox.showerror(APP_NAME, "Please choose your Excel (.xlsx) file first.")
            return
        save_paths()
        ctl.open_dashboard(excel_var.get())

    b_dash.configure(command=guard(do_dash))
    def auto_start():
        if not auto_var.get():
            log("Ready. Click '1. Read contract notes in folder' to begin.")
            return
        if not os.path.isfile(excel_var.get()):
            log("Please choose your Excel (.xlsx) file above, then click '1. Read contract notes in folder'.")
            return
        log("Starting automatically ...")
        guard(do_scan)(True)

    watch = {"t": time.time()}

    def watch_dashboard():
        now = time.time()
        if now - watch["t"] > 20:          # the computer slept or was busy
            if ctl.dash_server:
                ctl.dash_server.refresh_all()
        watch["t"] = now
        srv = ctl.dash_server
        if srv and close_var.get() and srv.everything_closed():
            log("Dashboard closed - closing this window.")
            srv.stop()
            root.destroy()
            return
        root.after(1000, watch_dashboard)

    log("Ready.")
    root.after(400, auto_start)
    root.after(1000, watch_dashboard)
    root.mainloop()


if __name__ == "__main__":
    if "--cli" in sys.argv:
        sys.argv.remove("--cli")
        cli(sys.argv[1:])
    else:
        main()
