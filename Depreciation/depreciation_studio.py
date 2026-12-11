#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Depreciation Studio
===================
Stand-alone desktop application (Python standard library only) that computes
depreciation under:

  A. Companies Act, 2013 - Schedule II (book depreciation, SLM / WDV, useful
     life, residual value, extra-shift depreciation, brought-forward assets,
     prospective revisions, retirements and gain / loss on disposal).

  B. Income-tax Act, 2025 - section 33 read with rule 25 and Appendix I of the
     Income-tax Rules, 2026 (block of assets, 180-day rule, additional
     depreciation u/s 33(8)/(9), section 200 regime cap, unabsorbed
     depreciation u/s 33(11), s.74 capital gains on depreciable assets, s.42
     foreign-exchange capitalisation, MAT u/s 206 and DTAA treatment of
     foreign assets).

Both engines are fed by one Asset Master and one Transaction Ledger stored in
a local SQLite database.  The full schedule for any company / financial year
can be exported to a genuine Excel 97-2003 (.xls, BIFF8) workbook with two
sheets: "Income-tax Act 2025" and "Companies Act 2013".

Only built-in libraries are used: tkinter, sqlite3, struct, csv, datetime ...

Run:      python depreciation_studio.py
Tests:    python depreciation_studio.py --selftest
CLI xls:  python depreciation_studio.py --export "<Company>" 2026 out.xls [--db file]

DISCLAIMER: This is a computational aid.  Rates and provisions are as
understood at the release date (December 2026).  Verify with the bare Act,
Rules and professional advice before filing or finalising accounts.
"""

import os
import sys
import csv
import math
import struct
import sqlite3
import datetime as dt
import traceback

try:  # GUI is optional so that the engines and tests run headless
    import tkinter as tk
    from tkinter import ttk, messagebox, filedialog
except Exception:  # pragma: no cover
    tk = None

APP_NAME = "Depreciation Studio"
APP_VERSION = "1.1.0 (Dec 2026)"
CRORE = 10_000_000.0
EPS = 0.005

# =============================================================================
# 1. LAW TABLES
# =============================================================================

# Income-tax Rules, 2026 - Appendix I (blocks = same class + same rate)
IT_BLOCKS = {
    "B5":   ("Buildings - residential (other than hotels & boarding houses)", 5.0, "Building"),
    "B10":  ("Buildings - other than residential (factory, office, hotel)", 10.0, "Building"),
    "B40":  ("Buildings - temporary erections / water supply & treatment infrastructure", 40.0, "Building"),
    "F10":  ("Furniture & fittings including electrical fittings", 10.0, "Furniture"),
    "PM15": ("Plant & machinery @15% - general, motor cars (not on hire)", 15.0, "Plant & Machinery"),
    "PM30": ("Plant & machinery @30% - hire vehicles, moulds, semiconductor machinery", 30.0, "Plant & Machinery"),
    "PM40": ("Plant & machinery @40% - computers & software, energy-saving, pollution control, "
             "life-saving medical, aircraft, books, refill containers", 40.0, "Plant & Machinery"),
    "S20":  ("Ships, vessels, dredgers, tugs, speed boats", 20.0, "Plant & Machinery"),
    "I25":  ("Intangibles - know-how, patents, copyrights, trademarks, licences, franchises", 25.0, "Intangible"),
    "NA":   ("Not depreciable under Income-tax (land, goodwill)", 0.0, "Non-depreciable"),
}
BLOCK_ORDER = ["B5", "B10", "B40", "F10", "PM15", "PM30", "PM40", "S20", "I25"]

# Asset types -> block and whether additional depreciation u/s 33(8) can apply
IT_TYPES = {
    "BLD_RES":      ("Residential building", "B5", False),
    "BLD_OTH":      ("Factory / office / other building", "B10", False),
    "BLD_TEMP":     ("Temporary erection (wooden structure)", "B40", False),
    "BLD_WATER":    ("Building - water supply / treatment infrastructure", "B40", False),
    "FUR":          ("Furniture & fittings / electrical fittings", "F10", False),
    "PM_GEN":       ("Plant & machinery - general (manufacturing)", "PM15", True),
    "PM_CAR":       ("Motor car / road transport vehicle (not on hire)", "PM15", False),
    "PM_OFFICE":    ("Office appliances / equipment", "PM15", False),
    "PM_HIRE_VEH":  ("Bus / lorry / taxi used in business of hire", "PM30", False),
    "PM_MOULD":     ("Moulds used in rubber & plastic goods factories", "PM30", True),
    "PM_SEMI":      ("Semiconductor industry machinery", "PM30", True),
    "PM_COMP":      ("Computers incl. computer software", "PM40", False),
    "PM_ENERGY":    ("Energy-saving / renewable energy devices", "PM40", True),
    "PM_POLLUTION": ("Pollution control equipment", "PM40", True),
    "PM_MEDICAL":   ("Life-saving medical equipment", "PM40", True),
    "PM_CONTAINER": ("Glass / plastic refill containers", "PM40", True),
    "PM_AIRCRAFT":  ("Aeroplanes / aero-engines", "PM40", False),
    "PM_BOOKS":     ("Books (professionals / lending libraries)", "PM40", False),
    "SHIP":         ("Ships / vessels / dredgers / speed boats", "S20", False),
    "INTANG":       ("Know-how, patents, copyrights, trademarks, licences, franchises", "I25", False),
    "LAND":         ("Land (not depreciable)", "NA", False),
    "GOODWILL":     ("Goodwill (not depreciable from TY 2021-22 onwards)", "NA", False),
}

# Companies Act, 2013 - Schedule II Part C useful lives (single shift)
# code: (description, useful life years, extra shift applicable, kind)
SCH2 = {
    "LAND":         ("Freehold land (not depreciated)", 0, False, "LAND"),
    "BLD_RCC":      ("Buildings (other than factory) - RCC frame structure", 60, False, "TANGIBLE"),
    "BLD_NONRCC":   ("Buildings (other than factory) - other than RCC frame", 30, False, "TANGIBLE"),
    "BLD_FACTORY":  ("Factory buildings", 30, False, "TANGIBLE"),
    "BLD_FENCE":    ("Fences, wells, tube wells", 5, False, "TANGIBLE"),
    "BLD_TEMP":     ("Other buildings incl. temporary structures", 3, False, "TANGIBLE"),
    "ROAD_RCC":     ("Carpeted roads - RCC", 10, False, "TANGIBLE"),
    "ROAD_OTH":     ("Carpeted roads - other than RCC", 5, False, "TANGIBLE"),
    "ROAD_NC":      ("Non-carpeted roads", 3, False, "TANGIBLE"),
    "PM_GEN":       ("Plant & machinery - general (other than continuous process)", 15, True, "TANGIBLE"),
    "PM_CPP":       ("Plant & machinery - continuous process plant", 25, False, "TANGIBLE"),
    "PM_MOULD":     ("Moulds, dies, jigs (special P&M)", 8, True, "TANGIBLE"),
    "MEDICAL":      ("Medical & surgical equipment", 13, True, "TANGIBLE"),
    "LAB":          ("Laboratory equipment - general", 10, True, "TANGIBLE"),
    "ELEC":         ("Electrical installations & equipment", 10, False, "TANGIBLE"),
    "COMP_END":     ("Computers - end-user devices (desktops, laptops)", 3, False, "TANGIBLE"),
    "COMP_SRV":     ("Computers - servers & networks", 6, False, "TANGIBLE"),
    "FUR":          ("Furniture & fittings - general", 10, False, "TANGIBLE"),
    "FUR_HOTEL":    ("Furniture used in hotels, restaurants, schools, theatres", 8, False, "TANGIBLE"),
    "OFFICE":       ("Office equipment", 5, False, "TANGIBLE"),
    "VEH_2W":       ("Motor cycles, scooters, mopeds", 10, False, "TANGIBLE"),
    "VEH_CAR":      ("Motor cars, buses, lorries (not used for hire)", 8, False, "TANGIBLE"),
    "VEH_HIRE":     ("Motor buses, lorries, cars, taxis used for hire", 6, False, "TANGIBLE"),
    "SHIP":         ("Ships - bulk carriers & liner vessels", 25, False, "TANGIBLE"),
    "AIRCRAFT":     ("Aircraft / helicopters", 20, False, "TANGIBLE"),
    "INTANG":       ("Intangible asset - AS 26 / Ind AS 38 (life as assessed)", 5, False, "INTANGIBLE"),
}

LAW_NOTES = [
    "COMPANIES ACT, 2013 - SCHEDULE II",
    "* Depreciable amount = cost - residual value; residual value normally not more than 5% of original cost "
    "(a higher value needs justification and disclosure in the financial statements).",
    "* Useful lives follow Part C (single-shift).  A different life or residual value needs technical advice "
    "and disclosure.",
    "* SLM: (carrying amount - residual) spread over remaining useful life.  WDV: rate = 1 - (residual / "
    "carrying amount) ^ (1 / remaining life).",
    "* Extra shift: depreciation goes up by 50% for days worked double shift and 100% for days worked triple "
    "shift, except assets marked NESD (no extra shift depreciation).",
    "* Additions and disposals are depreciated pro rata (from the date put to use up to the date of disposal).",
    "* Brought-forward assets: opening carrying amount and remaining useful life are carried forward.  "
    "Revisions of remaining life or residual value apply prospectively from the start of the year of revision.",
    "* On retirement or scrapping, the carrying amount is removed and the gain or loss goes to the Statement "
    "of Profit and Loss.  No depreciation is charged after disposal or once the asset is down to residual value.",
    "",
    "INCOME-TAX ACT, 2025 (from tax year 2026-27) - s.33 with rule 25 & Appendix I of the IT Rules, 2026",
    "* Depreciation is on the WDV of each block of assets (same class and same rate) - s.33(3), s.41(1)(c).",
    "* Block value = opening WDV + actual cost of additions (s.39) +/- s.42 exchange capitalisation - moneys "
    "payable on sale / discard / destruction (including scrap value).",
    "* 180-day rule - s.33(4): an addition put to use for less than 180 days in the year gets 50% of the rate.  "
    "Sale proceeds are first reduced from opening WDV and full-rate additions.",
    "* Additional depreciation - s.33(8)/(9): 20% of the actual cost of new plant & machinery of a manufacturing "
    "or power business (10% now + 10% next year if used < 180 days).  Excludes ships, aircraft, second-hand "
    "assets, office appliances / computers, road transport vehicles and residential / office installations.",
    "* Section 200 regime (22% + 10% surcharge): no additional depreciation; the rate is capped at 40% "
    "(rule 25(2)); unabsorbed depreciation attributable to additional depreciation cannot be set off; "
    "MAT does not apply.",
    "* Negative block (proceeds > block value) = short-term capital gain u/s 74.  If the block ceases to exist "
    "with a balance left = short-term capital loss u/s 74.  No depreciation in either case.",
    "* Unabsorbed depreciation - s.33(11): carried forward without time limit and set off against any income "
    "after brought-forward business loss (8 years).",
    "* MAT - s.206: from tax year 2026-27, 14% of book profit (plus surcharge and cess) as a final tax under "
    "the regular regime.  No fresh MAT credit.  MAT credit brought forward from the 1961 Act can be used only "
    "on moving to s.200, limited to 25% of the tax liability.  Up to FY 2025-26: 15% with credit (s.115JB / "
    "115JAA of the 1961 Act).",
    "* Foreign assets: cost is converted to INR at the rate on the date of acquisition.  Under a DTAA with the "
    "credit method the asset stays in the Indian computation (foreign tax credit separately).  Where the "
    "DTAA exempts the PE's income, depreciation on PE assets is tracked separately and excluded from "
    "depreciation allowed against Indian income.",
    "* Before tax year 2026-27, the corresponding provisions of the Income-tax Act, 1961 apply (ss.32, 43A, "
    "50, 115BAA, 115JB).  The mechanics are the same.",
]


# =============================================================================
# 2. GENERAL HELPERS
# =============================================================================

def parse_date(s):
    if s is None:
        return None
    if isinstance(s, dt.date):
        return s
    s = str(s).strip()
    if not s:
        return None
    for f in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y"):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    raise ValueError("Invalid date '%s' (use DD-MM-YYYY)" % s)


def fmt_date(d):
    d = parse_date(d) if d and not isinstance(d, dt.date) else d
    return d.strftime("%d-%m-%Y") if d else ""


def fy_of(d):
    return d.year if d.month >= 4 else d.year - 1


def fy_bounds(fy):
    return dt.date(fy, 4, 1), dt.date(fy + 1, 3, 31)


def fy_label(fy):
    return "%d-%02d" % (fy, (fy + 1) % 100)


def fy_from_label(s):
    return int(str(s).strip()[:4])


def days_in_fy(fy):
    s, e = fy_bounds(fy)
    return (e - s).days + 1


def num(v, default=0.0):
    if v is None:
        return default
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace(",", "").strip()
    if s == "":
        return default
    return float(s)


def opt_num(v):
    if v is None or (isinstance(v, str) and v.strip() == ""):
        return None
    return num(v)


def fmt_inr(x, dec=2):
    """Indian digit grouping: 12,34,56,789.00"""
    if x is None:
        return ""
    neg = x < 0
    x = abs(x)
    s = ("%." + str(dec) + "f") % x
    if dec:
        ip, fp = s.split(".")
    else:
        ip, fp = s, ""
    if len(ip) > 3:
        head, tail = ip[:-3], ip[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        ip = ",".join(parts) + "," + tail
    out = ip + ("." + fp if dec else "")
    return "(" + out + ")" if neg else out


def law_name(fy):
    return "Income-tax Act, 2025" if fy >= 2026 else "Income-tax Act, 1961"


# =============================================================================
# 3. DATABASE  (Asset Master + Transaction Ledger)
# =============================================================================

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies(
  id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, cin TEXT, pan TEXT,
  base_fy INTEGER NOT NULL, method TEXT DEFAULT 'SLM', accounting TEXT DEFAULT 'Ind AS',
  manufacturing INTEGER DEFAULT 0, regime TEXT DEFAULT 'NORMAL', small_turnover INTEGER DEFAULT 1,
  bf_loss REAL DEFAULT 0, bf_loss_fy INTEGER, bf_unabs REAL DEFAULT 0, bf_unabs_addl REAL DEFAULT 0,
  bf_cap_loss REAL DEFAULT 0, mat_credit REAL DEFAULT 0, mat_credit_fy INTEGER,
  book_loss REAL DEFAULT 0, book_unabs REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS assets(
  id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL, code TEXT, description TEXT,
  sch2 TEXT, it_type TEXT, acq_date TEXT, ptu_date TEXT, cost REAL DEFAULT 0,
  method TEXT, life REAL, residual_pct REAL DEFAULT 5, residual_note TEXT,
  nesd INTEGER DEFAULT 0, addl_eligible INTEGER DEFAULT 0, second_hand INTEGER DEFAULT 0,
  is_opening INTEGER DEFAULT 0, opening_carrying REAL DEFAULT 0, opening_rem_life REAL DEFAULT 0,
  opening_tax_wdv REAL DEFAULT 0, foreign_asset INTEGER DEFAULT 0, country TEXT, currency TEXT,
  fc_cost REAL DEFAULT 0, fx_rate REAL DEFAULT 0, dtaa TEXT DEFAULT 'NONE', location TEXT);
CREATE TABLE IF NOT EXISTS txns(
  id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL, asset_id INTEGER NOT NULL,
  ttype TEXT NOT NULL, tdate TEXT NOT NULL, amount REAL DEFAULT 0, v1 REAL, v2 REAL, note TEXT);
CREATE TABLE IF NOT EXISTS block_open(
  company_id INTEGER NOT NULL, block TEXT NOT NULL, wdv REAL DEFAULT 0, pending_addl REAL DEFAULT 0,
  PRIMARY KEY(company_id, block));
CREATE TABLE IF NOT EXISTS tax_inputs(
  company_id INTEGER NOT NULL, fy INTEGER NOT NULL, pgbp REAL DEFAULT 0, other REAL DEFAULT 0,
  book_pbdt REAL DEFAULT 0, mat_adj REAL DEFAULT 0, PRIMARY KEY(company_id, fy));
"""

COMPANY_FIELDS = ["name", "cin", "pan", "base_fy", "method", "accounting", "manufacturing", "regime",
                  "small_turnover", "bf_loss", "bf_loss_fy", "bf_unabs", "bf_unabs_addl", "bf_cap_loss",
                  "mat_credit", "mat_credit_fy", "book_loss", "book_unabs"]
ASSET_FIELDS = ["code", "description", "sch2", "it_type", "acq_date", "ptu_date", "cost", "method", "life",
                "residual_pct", "residual_note", "nesd", "addl_eligible", "second_hand", "is_opening",
                "opening_carrying", "opening_rem_life", "opening_tax_wdv", "foreign_asset", "country",
                "currency", "fc_cost", "fx_rate", "dtaa", "location"]
TXN_TYPES = {
    "DISPOSAL": "Sale / scrapping / retirement",
    "REVISION": "Revision of remaining life / residual value",
    "SHIFT": "Extra-shift working (days)",
    "FXADJ": "Exchange-rate capitalisation (s.42)",
}


def default_db_path():
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        folder = os.path.join(base, "DepreciationStudio")
    else:
        folder = os.path.join(os.path.expanduser("~"), ".depreciation_studio")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "depreciation.db")


class DB:
    def __init__(self, path):
        self.path = path
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)
        self.con.commit()

    def q(self, sql, args=()):
        return [dict(r) for r in self.con.execute(sql, args).fetchall()]

    def x(self, sql, args=()):
        cur = self.con.execute(sql, args)
        self.con.commit()
        return cur.lastrowid

    # companies
    def companies(self):
        return self.q("SELECT * FROM companies ORDER BY name")

    def company(self, cid):
        r = self.q("SELECT * FROM companies WHERE id=?", (cid,))
        return r[0] if r else None

    def company_by_name(self, name):
        r = self.q("SELECT * FROM companies WHERE name=?", (name,))
        return r[0] if r else None

    def save_company(self, data, cid=None):
        vals = [data.get(k) for k in COMPANY_FIELDS]
        if cid:
            self.x("UPDATE companies SET %s WHERE id=?" % ",".join(k + "=?" for k in COMPANY_FIELDS),
                   vals + [cid])
            return cid
        return self.x("INSERT INTO companies(%s) VALUES(%s)" % (",".join(COMPANY_FIELDS),
                                                               ",".join("?" * len(COMPANY_FIELDS))), vals)

    def delete_company(self, cid):
        for t in ("assets", "txns", "block_open", "tax_inputs"):
            self.con.execute("DELETE FROM %s WHERE company_id=?" % t, (cid,))
        self.con.execute("DELETE FROM companies WHERE id=?", (cid,))
        self.con.commit()

    # assets
    def assets(self, cid):
        return self.q("SELECT * FROM assets WHERE company_id=? ORDER BY code, id", (cid,))

    def save_asset(self, cid, data, aid=None):
        vals = [data.get(k) for k in ASSET_FIELDS]
        if aid:
            self.x("UPDATE assets SET %s WHERE id=?" % ",".join(k + "=?" for k in ASSET_FIELDS), vals + [aid])
            return aid
        return self.x("INSERT INTO assets(company_id,%s) VALUES(?,%s)" % (
            ",".join(ASSET_FIELDS), ",".join("?" * len(ASSET_FIELDS))), [cid] + vals)

    def delete_asset(self, aid):
        self.con.execute("DELETE FROM txns WHERE asset_id=?", (aid,))
        self.con.execute("DELETE FROM assets WHERE id=?", (aid,))
        self.con.commit()

    # transactions
    def txns(self, cid):
        return self.q("SELECT * FROM txns WHERE company_id=? ORDER BY tdate, id", (cid,))

    def add_txn(self, cid, aid, ttype, tdate, amount=0.0, v1=None, v2=None, note=""):
        return self.x("INSERT INTO txns(company_id,asset_id,ttype,tdate,amount,v1,v2,note) VALUES(?,?,?,?,?,?,?,?)",
                      (cid, aid, ttype, tdate, amount, v1, v2, note))

    def delete_txn(self, tid):
        self.x("DELETE FROM txns WHERE id=?", (tid,))

    # block openings / tax inputs
    def openings(self, cid):
        return {r["block"]: r for r in self.q("SELECT * FROM block_open WHERE company_id=?", (cid,))}

    def save_opening(self, cid, block, wdv, pending):
        self.x("INSERT OR REPLACE INTO block_open(company_id,block,wdv,pending_addl) VALUES(?,?,?,?)",
               (cid, block, wdv, pending))

    def inputs(self, cid):
        return {r["fy"]: r for r in self.q("SELECT * FROM tax_inputs WHERE company_id=?", (cid,))}

    def save_inputs(self, cid, fy, pgbp, other, book_pbdt, mat_adj):
        self.x("INSERT OR REPLACE INTO tax_inputs(company_id,fy,pgbp,other,book_pbdt,mat_adj) VALUES(?,?,?,?,?,?)",
               (cid, fy, pgbp, other, book_pbdt, mat_adj))


# =============================================================================
# 4. ENGINE A - COMPANIES ACT, 2013 (SCHEDULE II)
# =============================================================================

def _first_disposal(tx):
    d = [t for t in tx if t["ttype"] == "DISPOSAL"]
    if not d:
        return None
    d.sort(key=lambda t: parse_date(t["tdate"]))
    return d[0]


def book_engine(company, assets, txns, upto_fy):
    """Asset-wise Schedule II computation rolled forward to upto_fy.
    Returns (rows_by_fy, warnings)."""
    base = int(company["base_fy"])
    by_asset = {}
    for t in txns:
        by_asset.setdefault(t["asset_id"], []).append(t)
    out, warnings = {}, []
    for a in assets:
        try:
            _simulate_book(a, by_asset.get(a["id"], []), base, upto_fy, out, warnings)
        except Exception as e:  # keep going for other assets
            warnings.append("%s: book computation error - %s" % (a.get("code"), e))
    return out, warnings


def _simulate_book(a, tx, base, upto, out, warnings):
    code = a.get("code") or ("#%s" % a.get("id"))
    cat = SCH2.get(a.get("sch2") or "", SCH2["PM_GEN"])
    acq = parse_date(a.get("acq_date"))
    ptu = parse_date(a.get("ptu_date")) or acq
    if acq is None:
        warnings.append("%s: date of acquisition missing - asset skipped" % code)
        return
    cost = num(a.get("cost"))
    life = num(a.get("life"), cat[1])
    res_pct = num(a.get("residual_pct"), 5.0)
    method = (a.get("method") or "SLM").upper()
    disp = _first_disposal(tx)
    disp_date = parse_date(disp["tdate"]) if disp else None
    non_dep = cat[3] == "LAND" or life <= 0

    if res_pct > 5.0 + 1e-9 and not (a.get("residual_note") or "").strip():
        warnings.append("%s: residual value %.2f%% exceeds 5%% of cost - justification / disclosure required "
                        "(Schedule II)" % (code, res_pct))
    if cat[3] == "TANGIBLE" and abs(life - cat[1]) > 1e-9 and not (a.get("residual_note") or "").strip():
        warnings.append("%s: useful life %.2f yrs differs from Schedule II (%s yrs) - disclose the technical "
                        "basis" % (code, life, cat[1]))

    if a.get("is_opening"):
        start_fy = base
        gross = cost
        carrying = num(a.get("opening_carrying"))
        acc = gross - carrying
        remaining = num(a.get("opening_rem_life"))
        if acq and acq >= fy_bounds(base)[0]:
            warnings.append("%s: marked brought-forward but acquired on/after the base year start" % code)
    else:
        start_fy = fy_of(acq)
        gross = carrying = acc = 0.0
        remaining = life
    residual = cost * res_pct / 100.0
    shift_ok = bool(cat[2]) and not a.get("nesd")

    if disp_date and fy_of(disp_date) < start_fy:
        return
    if method == "WDV" and residual <= 0 and not non_dep:
        warnings.append("%s: WDV method with nil residual value - a notional Rs.1 residual is used" % code)

    for fy in range(start_fy, upto + 1):
        fs, fe = fy_bounds(fy)
        nd = days_in_fy(fy)
        o_gross, o_acc, o_carry = gross, acc, carrying
        addition = 0.0
        if not a.get("is_opening") and fy == fy_of(acq):
            addition += cost
            gross += cost
            carrying += cost
        fy_tx = [t for t in tx if fy_of(parse_date(t["tdate"])) == fy]
        for t in fy_tx:
            if t["ttype"] == "FXADJ" and num(t.get("v1")) == 1:
                amt = num(t.get("amount"))
                addition += amt
                gross += amt
                carrying += amt
        for t in sorted((t for t in fy_tx if t["ttype"] == "REVISION"), key=lambda t: parse_date(t["tdate"])):
            if opt_num(t.get("v1")) is not None and num(t.get("v1")) > 0:
                remaining = num(t.get("v1"))
            if opt_num(t.get("v2")) is not None and num(t.get("v2")) >= 0:
                residual = num(t.get("v2"))
        disposed_now = disp_date is not None and fy_of(disp_date) == fy
        dep_n = dep_s = 0.0
        rate_disp = 0.0
        if (not non_dep) and ptu <= fe and carrying > residual + EPS and remaining > 1e-9:
            ps = max(fs, ptu)
            pe = min(fe, disp_date) if disposed_now else fe
            used = max(0, (pe - ps).days + 1)
            if used > 0:
                frac = used / nd
                dd = sum(num(t.get("v1")) for t in fy_tx if t["ttype"] == "SHIFT")
                td = sum(num(t.get("v2")) for t in fy_tx if t["ttype"] == "SHIFT")
                if (dd or td) and not shift_ok:
                    warnings.append("%s: shift working ignored for %s (asset category not eligible or NESD)"
                                    % (code, fy_label(fy)))
                    dd = td = 0.0
                if dd + td > used:
                    k = used / (dd + td)
                    dd, td = dd * k, td * k
                extra = (0.5 * dd + 1.0 * td) / nd
                consumed = frac + extra
                depreciable = carrying - residual
                if method == "WDV":
                    R = max(residual, 1.0)
                    rate_disp = 1 - (R / carrying) ** (1.0 / remaining) if carrying > R else 1.0
                    if consumed >= remaining - 1e-9 or carrying <= R:
                        total = depreciable
                        normal = total * frac / consumed
                    else:
                        total = carrying * (1 - (R / carrying) ** (consumed / remaining))
                        normal = carrying * (1 - (R / carrying) ** (frac / remaining))
                else:
                    rate_disp = (depreciable / remaining) / gross if gross else 0.0
                    if consumed >= remaining - 1e-9:
                        total = depreciable
                    else:
                        total = depreciable * consumed / remaining
                    normal = total * frac / consumed
                total = min(total, depreciable)
                normal = min(normal, total)
                dep_n, dep_s = normal, total - normal
                remaining = max(0.0, remaining - consumed)
                carrying -= total
                acc += total
        del_gross = del_acc = proceeds = gain = 0.0
        if disposed_now:
            proceeds = num(disp.get("amount"))
            gain = proceeds - carrying
            del_gross, del_acc = gross, acc
            gross = acc = carrying = 0.0
        row = {
            "asset_id": a.get("id"), "code": code, "description": a.get("description") or "",
            "sch2": a.get("sch2"), "category": cat[0], "it_type": a.get("it_type"),
            "block": IT_TYPES.get(a.get("it_type") or "", ("", "NA", False))[1],
            "method": method if not non_dep else "-", "life": life, "residual": residual,
            "ptu": ptu, "rate": rate_disp, "open_gross": o_gross, "addition": addition,
            "del_gross": del_gross, "close_gross": gross, "open_acc": o_acc, "dep_normal": dep_n,
            "dep_shift": dep_s, "dep_total": dep_n + dep_s, "del_acc": del_acc, "close_acc": acc,
            "open_nbv": o_carry, "close_nbv": carrying, "rem_life": remaining if not non_dep else 0.0,
            "disp_date": disp_date if disposed_now else None, "proceeds": proceeds, "gain": gain,
            "nondep": non_dep, "foreign": bool(a.get("foreign_asset")),
        }
        out.setdefault(fy, []).append(row)
        if disposed_now:
            break


# =============================================================================
# 5. ENGINE B - INCOME-TAX ACT, 2025 (SECTION 33, BLOCK OF ASSETS)
# =============================================================================

def asset_block(a):
    return IT_TYPES.get(a.get("it_type") or "", ("", "NA", False))[1]


def tax_engine(company, assets, txns, openings, upto_fy):
    """Block-wise computation rolled forward from base FY to upto_fy."""
    base = int(company["base_fy"])
    regime = company.get("regime") or "NORMAL"
    manuf = bool(company.get("manufacturing"))
    by_asset = {}
    for t in txns:
        by_asset.setdefault(t["asset_id"], []).append(t)
    disp = {a["id"]: _first_disposal(by_asset.get(a["id"], [])) for a in assets}
    state = {}
    for b in BLOCK_ORDER:
        o = openings.get(b) or {}
        state[b] = {"wdv": num(o.get("wdv")), "pending": num(o.get("pending_addl"))}
    dtaa_state = {}
    res = {"rows": {}, "details": {}, "dtaa": {}, "warnings": []}

    for fy in range(base, upto_fy + 1):
        fs, fe = fy_bounds(fy)
        rows, details, dtaa_rows = [], [], []
        eff_rates = {}
        for b in BLOCK_ORDER:
            rate = IT_BLOCKS[b][1]
            eff = min(rate, 40.0) if regime == "S200" else rate
            eff_rates[b] = eff
            st = state[b]
            open_wdv, pend_bf = st["wdv"], st["pending"]
            adds_full = adds_half = addl_cur = pend_next = fx = ded = 0.0
            b_assets = [a for a in assets if asset_block(a) == b]
            for a in b_assets:
                if a.get("is_opening"):
                    continue
                ptu = parse_date(a.get("ptu_date")) or parse_date(a.get("acq_date"))
                if ptu is None or fy_of(ptu) != fy:
                    continue
                d = disp[a["id"]]
                c = num(a.get("cost"))
                days = (fe - ptu).days + 1
                half = days < 180
                if half:
                    adds_half += c
                else:
                    adds_full += c
                allowed_type = IT_TYPES.get(a.get("it_type") or "", ("", "", False))[2]
                elig = (manuf and regime != "S200" and allowed_type and bool(a.get("addl_eligible"))
                        and not a.get("second_hand"))
                if bool(a.get("addl_eligible")) and not elig:
                    why = ("company is not engaged in manufacture / power" if not manuf else
                           "section 200 regime" if regime == "S200" else
                           "second-hand asset" if a.get("second_hand") else "asset type excluded by s.33(8)")
                    res["warnings"].append("%s: additional depreciation not allowed (%s)" % (a.get("code"), why))
                addl = 0.20 * c if elig else 0.0
                cur = addl / 2 if half else addl
                addl_cur += cur
                pend_next += addl - cur
                details.append({"block": b, "kind": "Addition", "code": a.get("code"),
                                "description": a.get("description"), "acq": parse_date(a.get("acq_date")),
                                "ptu": ptu, "days": days, "amount": c,
                                "test": "< 180 days (50%)" if half else ">= 180 days (100%)",
                                "addl_elig": "Yes" if elig else "No", "addl_cur": cur, "addl_cf": addl - cur,
                                "disposed": fmt_date(parse_date(d["tdate"])) if d else ""})
            for a in b_assets:
                for t in by_asset.get(a["id"], []):
                    if t["ttype"] == "FXADJ" and fy_of(parse_date(t["tdate"])) == fy:
                        amt = num(t.get("amount"))
                        fx += amt
                        details.append({"block": b, "kind": "s.42 FX capitalisation", "code": a.get("code"),
                                        "description": a.get("description"), "acq": parse_date(t["tdate"]),
                                        "ptu": None, "days": None, "amount": amt, "test": "full rate",
                                        "addl_elig": "No", "addl_cur": 0.0, "addl_cf": 0.0, "disposed": ""})
            had_disposal = False
            for a in b_assets:
                d = disp[a["id"]]
                if d and fy_of(parse_date(d["tdate"])) == fy:
                    had_disposal = True
                    amt = num(d.get("amount"))
                    ded += amt
                    details.append({"block": b, "kind": "Deduction (sale/scrap)", "code": a.get("code"),
                                    "description": a.get("description"), "acq": parse_date(d["tdate"]),
                                    "ptu": None, "days": None, "amount": amt, "test": "moneys payable",
                                    "addl_elig": "", "addl_cur": 0.0, "addl_cf": 0.0, "disposed": fmt_date(d["tdate"])})
            listed = [a for a in b_assets if parse_date(a.get("acq_date")) and parse_date(a.get("acq_date")) <= fe]
            alive = [a for a in listed if not (disp[a["id"]] and parse_date(disp[a["id"]]["tdate"]) <= fe)]
            ceased = bool(listed) and not alive and had_disposal

            value = open_wdv + adds_full + adds_half + fx - ded
            stcg = stcl = n_full = n_half = 0.0
            lapsed = 0.0
            pend_use = pend_bf
            if regime == "S200":
                lapsed, pend_use = pend_bf, 0.0
            if value < -EPS:
                stcg = -value
                lapsed += pend_use + addl_cur + pend_next
                pend_use = addl_cur = pend_next = 0.0
                closing = 0.0
            elif ceased:
                stcl = max(0.0, value)
                lapsed += pend_use + addl_cur + pend_next
                pend_use = addl_cur = pend_next = 0.0
                closing = 0.0
            else:
                value = max(0.0, value)
                full_base = open_wdv + adds_full + fx - ded
                half_base = adds_half
                if full_base < 0:
                    half_base += full_base
                    full_base = 0.0
                n_full = full_base * eff / 100.0
                n_half = half_base * eff / 200.0
                room = max(0.0, value - n_full - n_half)
                if addl_cur + pend_use > room + EPS:
                    k = room / (addl_cur + pend_use) if (addl_cur + pend_use) else 0
                    lapsed += (addl_cur + pend_use) * (1 - k)
                    addl_cur, pend_use = addl_cur * k, pend_use * k
                closing = value - n_full - n_half - addl_cur - pend_use
            st["wdv"], st["pending"] = closing, pend_next
            rows.append({"block": b, "desc": IT_BLOCKS[b][0], "rate": IT_BLOCKS[b][1], "eff_rate": eff,
                         "open": open_wdv, "adds_full": adds_full, "adds_half": adds_half, "fx": fx, "ded": ded,
                         "value": max(0.0, open_wdv + adds_full + adds_half + fx - ded),
                         "dep_full": n_full, "dep_half": n_half, "addl_cur": addl_cur, "addl_bf": pend_use,
                         "dep_total": n_full + n_half + addl_cur + pend_use, "close": closing, "stcg": stcg,
                         "stcl": stcl, "addl_cf": pend_next, "lapsed": lapsed, "ceased": ceased})

        # DTAA: notional ledger for assets of a foreign PE whose income is DTAA-exempt
        for a in assets:
            if not (a.get("foreign_asset") and (a.get("dtaa") or "NONE") == "EXEMPTION"):
                continue
            b = asset_block(a)
            if b == "NA":
                continue
            ptu = parse_date(a.get("ptu_date")) or parse_date(a.get("acq_date"))
            st = dtaa_state.get(a["id"])
            addition = 0.0
            if st is None:
                if (a.get("is_opening") or fy_of(ptu) < base) and fy == base:
                    st = {"wdv": num(a.get("opening_tax_wdv")), "first": False}
                elif not a.get("is_opening") and fy_of(ptu) == fy and fy >= base:
                    st = {"wdv": 0.0, "first": True}
                    addition = num(a.get("cost"))
                else:
                    continue
                dtaa_state[a["id"]] = st
            o = st["wdv"]
            d = disp[a["id"]]
            if d and fy_of(parse_date(d["tdate"])) == fy:
                dep, close, note = 0.0, 0.0, "Disposed - removed from PE ledger"
                del dtaa_state[a["id"]]
            else:
                half = st["first"] and ((fy_bounds(fy)[1] - ptu).days + 1) < 180
                dep = (o + addition) * eff_rates[b] / 100.0 * (0.5 if half else 1.0)
                close = o + addition - dep
                st["wdv"], st["first"] = close, False
                note = "Excluded - PE income exempt under DTAA"
            dtaa_rows.append({"code": a.get("code"), "description": a.get("description"),
                              "country": a.get("country"), "currency": a.get("currency"),
                              "fc_cost": num(a.get("fc_cost")), "fx_rate": num(a.get("fx_rate")),
                              "cost": num(a.get("cost")), "block": b, "open": o, "addition": addition,
                              "dep": dep, "close": close, "note": note})
        res["rows"][fy] = rows
        res["details"][fy] = details
        res["dtaa"][fy] = dtaa_rows
    return res


# =============================================================================
# 6. TAX COMPUTATION, SET-OFF, MAT
# =============================================================================

def _tax_with_surcharge(income, rate, slabs):
    """slabs: list of (threshold, surcharge_rate) ascending; applies marginal relief."""
    tax = income * rate
    sur_rate, th, prev = 0.0, None, 0.0
    for t, r in slabs:
        if income > t:
            prev = sur_rate
            sur_rate, th = r, t
    sur = tax * sur_rate
    if th is not None:
        cap = th * rate * (1 + prev) + (income - th)
        if tax + sur > cap:
            sur = max(0.0, cap - tax)
    return tax, sur


def normal_tax(ti, regime, small, fy):
    ti = max(0.0, ti)
    if regime == "S200":
        base, sur = ti * 0.22, ti * 0.22 * 0.10
        rate = 0.22
    else:
        rate = 0.25 if small else 0.30
        base, sur = _tax_with_surcharge(ti, rate, [(1 * CRORE, 0.07), (10 * CRORE, 0.12)])
    cess = (base + sur) * 0.04
    return {"rate": rate, "tax": base, "surcharge": sur, "cess": cess, "total": base + sur + cess}


def mat_tax(bp, fy):
    bp = max(0.0, bp)
    rate = 0.14 if fy >= 2026 else 0.15
    base, sur = _tax_with_surcharge(bp, rate, [(1 * CRORE, 0.07), (10 * CRORE, 0.12)])
    cess = (base + sur) * 0.04
    return {"rate": rate, "tax": base, "surcharge": sur, "cess": cess, "total": base + sur + cess}


def tax_computation(company, book_rows, tax_res, inputs, upto_fy):
    base = int(company["base_fy"])
    regime = company.get("regime") or "NORMAL"
    small = bool(company.get("small_turnover"))
    bf_loss = []
    if num(company.get("bf_loss")) > 0:
        bf_loss.append([int(company.get("bf_loss_fy") or base - 1), num(company.get("bf_loss"))])
    unabs = num(company.get("bf_unabs"))
    unabs_addl = min(num(company.get("bf_unabs_addl")), unabs)
    cap_loss = num(company.get("bf_cap_loss"))
    mat_cr = []
    if num(company.get("mat_credit")) > 0:
        mat_cr.append([int(company.get("mat_credit_fy") or base - 1), num(company.get("mat_credit"))])
    book_loss, book_unabs = num(company.get("book_loss")), num(company.get("book_unabs"))
    out = {}
    for fy in range(base, upto_fy + 1):
        inp = inputs.get(fy) or {}
        pgbp, other = num(inp.get("pgbp")), num(inp.get("other"))
        book_pbdt, mat_adj = num(inp.get("book_pbdt")), num(inp.get("mat_adj"))
        rows = tax_res["rows"].get(fy, [])
        dep_normal = sum(r["dep_full"] + r["dep_half"] for r in rows)
        dep_addl = sum(r["addl_cur"] + r["addl_bf"] for r in rows)
        dep_total = dep_normal + dep_addl
        dtaa_dep = min(sum(r["dep"] for r in tax_res["dtaa"].get(fy, [])), dep_normal)
        dep_allow = dep_total - dtaa_dep
        stcg = sum(r["stcg"] for r in rows)
        stcl = sum(r["stcl"] for r in rows)
        L = {"fy": fy, "pgbp": pgbp, "other": other, "dep_normal": dep_normal, "dep_addl": dep_addl,
             "dep_total": dep_total, "dtaa_dep": dtaa_dep, "dep_allow": dep_allow, "stcg": stcg, "stcl": stcl,
             "cap_loss_bf": cap_loss, "bf_loss_open": sum(l for _, l in bf_loss), "unabs_open": unabs,
             "unabs_addl_open": unabs_addl, "mat_credit_open": sum(c for _, c in mat_cr),
             "book_loss_open": book_loss, "book_unabs_open": book_unabs}
        cg = stcg - stcl
        cap_set = 0.0
        if cg > 0:
            cap_set = min(cap_loss, cg)
            cg -= cap_set
            cap_loss -= cap_set
        elif cg < 0:
            cap_loss += -cg
            cg = 0.0
        L["cap_loss_set"], L["cg_net"] = cap_set, cg
        bus = pgbp - dep_allow
        L["bus_after_dep"] = bus
        cur_loss_cf = cur_unabs_cf = 0.0
        if bus < 0:
            loss = -bus
            dep_part = min(dep_allow, loss)
            non_dep = loss - dep_part
            pool = max(0.0, other) + cg
            a1 = min(non_dep, pool)
            pool -= a1
            a2 = min(dep_part, pool)
            pool -= a2
            cur_loss_cf, cur_unabs_cf = non_dep - a1, dep_part - a2
            L["intra_setoff"] = a1 + a2
            bus_inc, others_inc = 0.0, pool
        else:
            L["intra_setoff"] = 0.0
            bus_inc, others_inc = bus, max(0.0, other) + cg
        expired = sum(l for o, l in bf_loss if fy - o > 8)
        bf_loss = [x for x in bf_loss if fy - x[0] <= 8]
        bl_set = 0.0
        for item in sorted(bf_loss, key=lambda x: x[0]):
            x = min(item[1], bus_inc - bl_set)
            if x <= 0:
                break
            item[1] -= x
            bl_set += x
        bf_loss = [x for x in bf_loss if x[1] > EPS]
        bus_inc -= bl_set
        L["bf_loss_set"], L["bf_loss_expired"] = bl_set, expired
        lapsed_ud = 0.0
        if regime == "S200" and unabs_addl > 0:
            lapsed_ud = unabs_addl
            unabs -= unabs_addl
            unabs_addl = 0.0
        gti = bus_inc + others_inc
        ud_set = min(unabs, gti)
        if unabs > 0:
            unabs_addl -= ud_set * unabs_addl / unabs
        unabs -= ud_set
        L["unabs_lapsed"], L["unabs_set"], L["gti"] = lapsed_ud, ud_set, gti
        ti = max(0.0, gti - ud_set)
        ti = float(int((ti + 5) // 10 * 10))  # rounded to nearest Rs.10
        L["total_income"] = ti
        if cur_loss_cf > 0:
            bf_loss.append([fy, cur_loss_cf])
        if cur_unabs_cf > 0:
            share = dep_addl / dep_allow if dep_allow else 0.0
            unabs += cur_unabs_cf
            unabs_addl += min(cur_unabs_cf, cur_unabs_cf * share)
        L["cur_loss_cf"], L["cur_unabs_cf"] = cur_loss_cf, cur_unabs_cf

        nt = normal_tax(ti, regime, small, fy)
        L["normal_tax"] = nt
        # ---- MAT / book profit
        bdep = sum(r["dep_total"] for r in book_rows.get(fy, []))
        bgain = sum(r["gain"] for r in book_rows.get(fy, []))
        pbt = book_pbdt - bdep + bgain
        lower = min(book_loss, book_unabs) if (book_loss > 0 and book_unabs > 0) else 0.0
        bp = pbt + mat_adj - lower
        L.update({"book_pbdt": book_pbdt, "book_dep": bdep, "book_gain": bgain, "pbt": pbt, "mat_adj": mat_adj,
                  "mat_lower_of": lower, "book_profit": bp})
        if pbt < 0:
            if book_pbdt + bgain >= 0:
                book_unabs += -pbt
            else:
                book_unabs += bdep
                book_loss += -(book_pbdt + bgain)
        else:
            p = pbt
            x = min(book_unabs, p)
            book_unabs -= x
            p -= x
            book_loss -= min(book_loss, p)
        mt = mat_tax(bp, fy)
        L["mat"] = mt
        mat_cr = [c for c in mat_cr if fy - c[0] <= 15]
        credit_bal = sum(c for _, c in mat_cr)
        credit_gen = credit_used = 0.0
        mat_applies = False
        if regime == "S200":
            payable = nt["total"]
            if fy >= 2026 and credit_bal > 0:
                credit_used = min(credit_bal, 0.25 * nt["total"])
            L["mat_note"] = "MAT not applicable - section 200 regime"
        else:
            mat_applies = mt["total"] > nt["total"] + EPS
            payable = max(nt["total"], mt["total"])
            if fy < 2026:
                if mat_applies:
                    credit_gen = mt["total"] - nt["total"]
                elif credit_bal > 0:
                    credit_used = min(credit_bal, nt["total"] - mt["total"])
                L["mat_note"] = "s.115JB / 115JAA of the 1961 Act - MAT credit regime"
            else:
                L["mat_note"] = ("MAT is a final tax from TY 2026-27 (s.206 as amended by Finance Act 2026) - "
                                 "no fresh credit; old credit usable only under s.200")
        rem = credit_used
        for c in sorted(mat_cr, key=lambda c: c[0]):
            x = min(c[1], rem)
            c[1] -= x
            rem -= x
        mat_cr = [c for c in mat_cr if c[1] > EPS]
        if credit_gen > 0:
            mat_cr.append([fy, credit_gen])
        L.update({"mat_applies": mat_applies, "tax_before_credit": payable, "credit_used": credit_used,
                  "credit_gen": credit_gen, "tax_payable": payable - credit_used})
        L.update({"bf_loss_close": sum(l for _, l in bf_loss), "unabs_close": unabs,
                  "unabs_addl_close": unabs_addl, "cap_loss_close": cap_loss,
                  "mat_credit_close": sum(c for _, c in mat_cr), "book_loss_close": book_loss,
                  "book_unabs_close": book_unabs})
        out[fy] = L
    return out


# =============================================================================
# 7. REPORT (shared by GUI and .xls export)
# =============================================================================

BLOCK_SHORT = {
    "B5": "Buildings - residential", "B10": "Buildings - non-residential",
    "B40": "Buildings - temporary / water infrastructure", "F10": "Furniture & fittings",
    "PM15": "Plant & machinery - general / cars", "PM30": "Plant & machinery - hire vehicles / moulds",
    "PM40": "Plant & machinery - computers / special", "S20": "Ships & vessels",
    "I25": "Intangible assets", "NA": "Not depreciable (land, goodwill)",
}


def build_report(db, company_id, fy):
    c = db.company(company_id)
    if c is None:
        raise ValueError("Company not found")
    if fy < int(c["base_fy"]):
        raise ValueError("Selected year %s is before the company's base year %s"
                         % (fy_label(fy), fy_label(int(c["base_fy"]))))
    assets = db.assets(company_id)
    txns = db.txns(company_id)
    book, bw = book_engine(c, assets, txns, fy)
    tax = tax_engine(c, assets, txns, db.openings(company_id), fy)
    comp = tax_computation(c, book, tax, db.inputs(company_id), fy)
    rows = book.get(fy, [])
    trows = tax["rows"].get(fy, [])
    L = comp[fy]
    book_nbv = sum(r["close_nbv"] for r in rows if r["block"] != "NA")
    tax_wdv = sum(r["close"] for r in trows)
    nt = L["normal_tax"]
    if c.get("regime") == "S200":
        eff = 0.22 * 1.10 * 1.04
    else:
        sur = 0.0
        if L["total_income"] > 10 * CRORE:
            sur = 0.12
        elif L["total_income"] > CRORE:
            sur = 0.07
        eff = nt["rate"] * (1 + sur) * 1.04
    diff = book_nbv - tax_wdv
    dt_info = {"book_nbv": book_nbv, "tax_wdv": tax_wdv, "diff": diff, "rate": eff, "dtl": diff * eff}
    warnings = sorted(set(bw + tax["warnings"]))
    amap = {a["id"]: a for a in assets}
    fy_txns = []
    for t in txns:
        d = parse_date(t["tdate"])
        if fy_of(d) == fy:
            a = amap.get(t["asset_id"], {})
            fy_txns.append(dict(t, date=d, code=a.get("code", "?"), description=a.get("description", "")))
    disposals = {}
    for t in txns:
        if t["ttype"] == "DISPOSAL" and t["asset_id"] not in disposals:
            disposals[t["asset_id"]] = t
    return {"company": c, "fy": fy, "book_rows": rows, "tax_rows": trows,
            "details": tax["details"].get(fy, []), "dtaa": tax["dtaa"].get(fy, []), "comp": L,
            "deferred": dt_info, "warnings": warnings, "asset_count": len(assets), "assets": assets,
            "fy_txns": fy_txns, "disposals": disposals}


def computation_lines(rep):
    """List of (label, amount or None, style, statutory reference) for the tax computation.
    style: h = heading, b = bold sub-total, t = grand total, n = note, '' = normal line."""
    L, c, fy = rep["comp"], rep["company"], rep["fy"]
    nt, mt = L["normal_tax"], L["mat"]
    new = fy >= 2026
    s33 = "s.33" if new else "s.32"
    s = []
    A = s.append
    A(("COMPUTATION OF TOTAL INCOME - tax year %s (%s)" % (fy_label(fy), law_name(fy)), None, "h", ""))
    A(("Profits & gains of business before tax depreciation", L["pgbp"], "", "Input"))
    A(("Less: normal depreciation on blocks (incl. 180-day restriction)", L["dep_normal"], "",
       s33 + "(3), (4); Rule 25" if new else "s.32(1)(ii)"))
    A(("Less: additional depreciation (current year + balance b/f)", L["dep_addl"], "",
       "s.33(8), (9)" if new else "s.32(1)(iia)"))
    A(("Add back: depreciation on assets of DTAA-exempt foreign PE", L["dtaa_dep"], "", "DTAA"))
    A(("Depreciation allowed against Indian income", L["dep_allow"], "b", "Section A"))
    A(("Income / (loss) from business after depreciation", L["bus_after_dep"], "b", ""))
    A(("Short-term capital gain on depreciable assets (negative block)", L["stcg"], "",
       "s.74" if new else "s.50"))
    A(("Short-term capital loss on depreciable assets (block ceased)", L["stcl"], "",
       "s.74" if new else "s.50"))
    A(("Brought-forward capital loss set off", L["cap_loss_set"], "", "Set-off"))
    A(("Income from other sources / other heads", L["other"], "", "Input"))
    A(("Current-year business loss / depreciation set off against other heads", L["intra_setoff"], "",
       "Inter-head set-off"))
    A(("Brought-forward business loss set off (8-year limit)", L["bf_loss_set"], "", "Set-off"))
    A(("Brought-forward business loss lapsed (older than 8 years)", L["bf_loss_expired"], "", "Lapse"))
    A(("Gross total income", L["gti"], "b", ""))
    A(("Less: unabsorbed depreciation b/f set off", L["unabs_set"], "",
       "s.33(11)" if new else "s.32(2)"))
    A(("Unabsorbed additional depreciation not allowed (s.200 regime)", L["unabs_lapsed"], "",
       "s.200" if new else "s.115BAA"))
    A(("TOTAL INCOME (rounded to the nearest Rs.10)", L["total_income"], "t", ""))
    reg = ("Section 200 regime: 22% + 10% surcharge + 4% cess" if c.get("regime") == "S200" else
           "Regular regime: %d%% (%s) + surcharge + 4%% cess" % (
               int(nt["rate"] * 100), "turnover up to Rs.400 crore" if c.get("small_turnover") else "others"))
    A(("TAX ON TOTAL INCOME - " + reg, None, "h", ""))
    A(("Income-tax on total income", nt["tax"], "", "Rates"))
    A(("Surcharge (after marginal relief)", nt["surcharge"], "", "Rates"))
    A(("Health & Education cess @ 4%", nt["cess"], "", "Rates"))
    A(("Tax under the normal provisions", nt["total"], "b", ""))
    A(("BOOK PROFIT AND MINIMUM ALTERNATE TAX (MAT)", None, "h", ""))
    A(("Profit before depreciation & tax as per books", L["book_pbdt"], "", "Input"))
    A(("Less: depreciation as per Schedule II (Companies Act sheet)", L["book_dep"], "", "Sch II"))
    A(("Add: gain / (loss) on disposal of assets as per books", L["book_gain"], "", "Sch II"))
    A(("Net profit before tax as per Statement of Profit and Loss", L["pbt"], "b", ""))
    A(("Add / (less): other book-profit adjustments", L["mat_adj"], "", "Input"))
    A(("Less: lower of b/f loss and unabsorbed depreciation as per books", L["mat_lower_of"], "",
       "s.206" if new else "s.115JB"))
    A(("Book profit", L["book_profit"], "b", "s.206" if new else "s.115JB"))
    if c.get("regime") == "S200":
        A(("MAT - not applicable to a company under section 200", 0.0, "", "s.206"))
    else:
        A(("MAT @ %.0f%% of book profit incl. surcharge & cess" % (mt["rate"] * 100), mt["total"], "",
           "s.206" if new else "s.115JB"))
    A(("Tax payable before MAT credit (higher of normal tax and MAT)", L["tax_before_credit"], "b", ""))
    A(("Less: MAT credit utilised", L["credit_used"], "", "s.206" if new else "s.115JAA"))
    A(("NET TAX PAYABLE", L["tax_payable"], "t", ""))
    A(("MAT credit generated in the year", L["credit_gen"], "", "s.115JAA" if not new else "Nil from TY 2026-27"))
    A(("Note: " + L.get("mat_note", ""), None, "n", ""))
    A(("CARRY FORWARD TO THE NEXT YEAR", None, "h", ""))
    A(("Business loss c/f (opening balance %s)" % fmt_inr(L["bf_loss_open"]), L["bf_loss_close"], "",
       "8 years"))
    A(("Unabsorbed depreciation c/f (no time limit)", L["unabs_close"], "", "s.33(11)" if new else "s.32(2)"))
    A(("   of which attributable to additional depreciation", L["unabs_addl_close"], "", ""))
    A(("Short-term capital loss c/f", L["cap_loss_close"], "", "8 years"))
    A(("MAT credit c/f (credit of the 1961 Act)", L["mat_credit_close"], "", "15 years"))
    A(("Loss as per books c/f (for MAT)", L["book_loss_close"], "", "Books"))
    A(("Unabsorbed depreciation as per books c/f (for MAT)", L["book_unabs_close"], "", "Books"))
    return s


# =============================================================================
# 8. NATIVE EXCEL 97-2003 (.xls / BIFF8) WRITER - standard library only
# =============================================================================

def _rec(rtype, data=b""):
    if len(data) > 8224:
        raise ValueError("BIFF record too long")
    return struct.pack("<HH", rtype, len(data)) + data


def _ustr16(s):
    enc = str(s).encode("utf-16-le")
    return struct.pack("<HB", len(enc) // 2, 1) + enc


def _ustr8(s):
    enc = str(s).encode("utf-16-le")[:510]
    return struct.pack("<BB", len(enc) // 2, 1) + enc


def wrap_text(text, width):
    """Split text into lines of at most `width` characters at word boundaries."""
    out = []
    for para in str(text).split("\n"):
        line = ""
        for w in para.split(" "):
            if line and len(line) + 1 + len(w) > width:
                out.append(line)
                line = "   " + w if para.startswith("*") else w
            else:
                line = (line + " " + w) if line else w
        out.append(line)
    return out


class XlsSheet:
    def __init__(self, name):
        self.name = name[:31]
        self.cells = {}
        self.widths = {}
        self.heights = {}
        self.merges = []
        self.footer = ""
        self.landscape = True

    def write(self, r, c, v, style="text"):
        if isinstance(v, bool):
            v = "Yes" if v else "No"
        elif isinstance(v, dt.date):
            v = fmt_date(v)
        self.cells[(r, c)] = (v, style)

    def row(self, r, values, styles=None, start=0):
        for i, v in enumerate(values):
            st = styles[i] if isinstance(styles, (list, tuple)) else (styles or "text")
            self.write(r, start + i, v, st)

    def merge(self, r1, c1, r2, c2, v, style="text"):
        for r in range(r1, r2 + 1):
            for c in range(c1, c2 + 1):
                self.cells[(r, c)] = (None, style)
        self.write(r1, c1, v, style)
        if (r1, c1) != (r2, c2):
            self.merges.append((r1, r2, c1, c2))

    def width(self, c, chars):
        self.widths[c] = chars

    def height(self, r, twips):
        self.heights[r] = int(twips)


class XlsWriter:
    # (height twips, bold, italic, colour index, name).  Font index 4 does not exist in BIFF.
    FONTS = [(200, 0, 0, 0x7FFF, "Arial"), (200, 1, 0, 0x7FFF, "Arial"), (200, 0, 1, 0x7FFF, "Arial"),
             (200, 0, 0, 0x7FFF, "Arial"), (300, 1, 0, 0x0C, "Arial"), (180, 0, 1, 0x17, "Arial"),
             (220, 1, 0, 0x7FFF, "Arial"), (220, 1, 0, 0x09, "Arial"), (180, 0, 0, 0x7FFF, "Arial")]
    FORMATS = {164: "#,##0.00;[Red](#,##0.00);\"-\"", 165: "0.00%", 166: "0.00"}
    # name: (font index, format, h-align, wrap, border, fill colour, v-align)
    STYLES = {
        "title":   (5, 0, 1, False, False, None, 1),
        "sub":     (7, 0, 1, False, False, None, 1),
        "header":  (1, 0, 2, True, True, 0x2C, 1),
        "colref":  (2, 0, 2, True, True, 0x2A, 1),
        "text":    (0, 0, 1, False, True, None, 1),
        "textw":   (0, 0, 1, True, True, None, 1),
        "blabelw": (1, 0, 1, True, True, None, 1),
        "textc":   (0, 0, 2, False, True, None, 1),
        "num":     (0, 164, 3, False, True, None, 1),
        "pct":     (0, 165, 3, False, True, None, 1),
        "dec":     (0, 166, 3, False, True, None, 1),
        "ttext":   (1, 0, 1, False, True, 0x16, 1),
        "tnum":    (1, 164, 3, False, True, 0x16, 1),
        "klabel":  (1, 0, 1, False, True, 0x2A, 1),
        "kvalue":  (0, 0, 1, False, True, None, 1),
        "blabel":  (1, 0, 1, False, True, None, 1),
        "bnum":    (1, 164, 3, False, True, None, 1),
        "glabel":  (1, 0, 1, False, True, 0x2B, 1),
        "gnum":    (1, 164, 3, False, True, 0x2B, 1),
        "hlabel":  (1, 0, 1, False, True, 0x2C, 1),
        "note":    (9, 0, 1, False, False, None, 1),
        "notei":   (6, 0, 1, False, False, None, 1),
        "section": (8, 0, 1, False, False, 0x1E, 1),
        "sign":    (1, 0, 1, False, False, None, 2),
    }

    def __init__(self):
        self.sheets = []
        self.style_names = list(self.STYLES.keys())

    def add_sheet(self, name):
        s = XlsSheet(name)
        self.sheets.append(s)
        return s

    def _xf(self, font, fmt, style=False, halign=0, wrap=False, border=False, fill=None, valign=2):
        type_prot = 0xFFF5 if style else 0x0001
        align = (halign & 7) | (0x08 if wrap else 0) | ((valign & 7) << 4)
        used = 0xF4 if style else 0xFC
        b1 = b2 = 0
        if border:
            b1 = 1 | (1 << 4) | (1 << 8) | (1 << 12) | (0x16 << 16) | (0x16 << 23)
            b2 = 0x16 | (0x16 << 7)
        if fill is not None:
            b2 |= (1 << 26)
            pal = (fill & 0x7F) | (0x41 << 7)
        else:
            pal = 0x40 | (0x41 << 7)
        return struct.pack("<HHHBBBBIIH", font, fmt, type_prot, align, 0, 0, used, b1, b2, pal)

    # ---- shared string table ------------------------------------------------
    def _collect_strings(self):
        self.sst, self.sst_index, self.sst_total = [], {}, 0
        for sh in self.sheets:
            for (r, c), (v, st) in sh.cells.items():
                if isinstance(v, str) and v != "":
                    self.sst_total += 1
                    if v not in self.sst_index:
                        self.sst_index[v] = len(self.sst)
                        self.sst.append(v)

    def _sst_bodies(self):
        LIMIT = 8224
        bodies, cur, pos = [], bytearray(struct.pack("<II", self.sst_total, len(self.sst))), []
        for s in self.sst:
            enc = s.encode("utf-16-le")
            hdr = struct.pack("<HB", len(enc) // 2, 1)
            if len(cur) + len(hdr) + 2 > LIMIT:
                bodies.append(cur)
                cur = bytearray()
            pos.append((len(bodies), len(cur)))
            cur += hdr
            p = 0
            while p < len(enc):
                room = LIMIT - len(cur)
                room -= room % 2
                chunk = enc[p:p + room]
                cur += chunk
                p += len(chunk)
                if p < len(enc):
                    bodies.append(cur)
                    cur = bytearray(b"\x01")
        bodies.append(cur)
        return bodies, pos

    def _globals(self, offsets):
        out = [_rec(0x0809, struct.pack("<HHHHII", 0x0600, 0x0005, 0x0DBB, 0x07CC, 0, 6)),
               _rec(0x00E1, struct.pack("<H", 0x04B0)), _rec(0x00E2),
               _rec(0x005C, _ustr16(APP_NAME).ljust(112, b" ")),
               _rec(0x0042, struct.pack("<H", 1200)),
               _rec(0x003D, struct.pack("<HHHHHHHHH", 0, 0, 0x4000, 0x2000, 0x0038, 0, 0, 1, 0x0258)),
               _rec(0x0022, struct.pack("<H", 0))]
        for h, b, i, col, name in self.FONTS:
            out.append(_rec(0x0031, struct.pack("<HHHHHBBBB", h, 0x02 if i else 0, col, 700 if b else 400,
                                                0, 0, 0, 0, 0) + _ustr8(name)))
        for idx, f in self.FORMATS.items():
            out.append(_rec(0x041E, struct.pack("<H", idx) + _ustr16(f)))
        for _ in range(15):
            out.append(_rec(0x00E0, self._xf(0, 0, style=True)))
        out.append(_rec(0x00E0, self._xf(0, 0)))
        for n in self.style_names:
            f, fmt, ha, wr, bd, fill, va = self.STYLES[n]
            out.append(_rec(0x00E0, self._xf(f, fmt, False, ha, wr, bd, fill, va)))
        out.append(_rec(0x0293, struct.pack("<HBB", 0x8000, 0, 0xFF)))
        for s, off in zip(self.sheets, offsets):
            out.append(_rec(0x0085, struct.pack("<IBB", off, 0, 0) + _ustr8(s.name)))
        prefix = b"".join(out)
        bodies, pos = self._sst_bodies()
        recs, starts, p = [], [], len(prefix)
        for i, b in enumerate(bodies):
            starts.append(p)
            r = _rec(0x00FC if i == 0 else 0x003C, bytes(b))
            recs.append(r)
            p += len(r)
        dsst = max(8, len(self.sst) // 1000 + 1)
        ext = struct.pack("<H", dsst)
        for k in range(0, len(self.sst), dsst):
            ri, off = pos[k]
            ext += struct.pack("<IHH", starts[ri] + 4 + off, 4 + off, 0)
        return prefix + b"".join(recs) + _rec(0x00FF, ext) + _rec(0x000A)

    def _auto_layout(self, s):
        widths = {}
        for (r, c), (v, st) in s.cells.items():
            if v is None or v == "" or st in ("title", "sub", "section", "note", "notei", "sign", "header",
                                               "colref"):
                continue
            if any(m[0] <= r <= m[1] and m[2] <= c <= m[3] for m in s.merges):
                continue
            if isinstance(v, (int, float)):
                n = len("{:,.2f}".format(v)) + 2
            else:
                n = min(len(str(v)) + 2, 22)
            widths[c] = max(widths.get(c, 0), n)
        for (r, c), (v, st) in s.cells.items():
            if st == "header" and isinstance(v, str):
                n = max(len(w) for w in v.split()) + 2 if v.split() else 6
                widths[c] = max(widths.get(c, 0), n)
        for c, n in widths.items():
            if c not in s.widths:
                s.widths[c] = min(48, max(7, n))
        wrap_map = {"text": "textw", "textc": "textw", "blabel": "blabelw"}
        merged = set()
        for (r1, r2, c1, c2) in s.merges:
            for rr in range(r1, r2 + 1):
                for cc in range(c1, c2 + 1):
                    merged.add((rr, cc))
        for (r, c), (v, st) in list(s.cells.items()):
            if isinstance(v, str) and st in wrap_map and (r, c) not in merged:
                w = s.widths.get(c, 10)
                if len(v) > w - 1:
                    lines = len(wrap_text(v, max(4, int(w) - 1)))
                    s.cells[(r, c)] = (v, wrap_map[st])
                    s.heights[r] = max(s.heights.get(r, 0), 40 + 240 * lines)
        for (r, c), (v, st) in s.cells.items():
            if st in ("header", "colref") and isinstance(v, str) and v and (r, c) not in merged:
                w = max(6, s.widths.get(c, 10))
                lines = max(len(wrap_text(v, int(w) - 1)), math.ceil(len(v) / max(1.0, w - 1)))
                s.heights[r] = max(s.heights.get(r, 0), 60 + 250 * lines)
            elif st == "title":
                s.heights[r] = max(s.heights.get(r, 0), 440)
            elif st in ("sub", "section"):
                s.heights[r] = max(s.heights.get(r, 0), 330)

    def _sheet(self, s, first):
        xf_of = {n: 16 + i for i, n in enumerate(self.style_names)}
        out = [_rec(0x0809, struct.pack("<HHHHII", 0x0600, 0x0010, 0x0DBB, 0x07CC, 0, 6)),
               _rec(0x002A, struct.pack("<H", 0)), _rec(0x002B, struct.pack("<H", 0)),
               _rec(0x0082, struct.pack("<H", 1)), _rec(0x0080, b"\x00" * 8),
               _rec(0x0225, struct.pack("<HH", 0, 0x00FF)),
               _rec(0x0081, struct.pack("<H", 0x05C1))]                        # WSBOOL: fit to page
        if s.footer:
            out.append(_rec(0x0015, _ustr16(s.footer)))
        out += [_rec(0x0083, struct.pack("<H", 1)), _rec(0x0084, struct.pack("<H", 0)),
                _rec(0x0026, struct.pack("<d", 0.3)), _rec(0x0027, struct.pack("<d", 0.3)),
                _rec(0x0028, struct.pack("<d", 0.5)), _rec(0x0029, struct.pack("<d", 0.6)),
                _rec(0x00A1, struct.pack("<HHHHHHHHddH", 8, 100, 1, 1, 0, 0 if s.landscape else 2,
                                         600, 600, 0.3, 0.3, 1)),
                _rec(0x0055, struct.pack("<H", 10))]
        for c in sorted(s.widths):
            w = min(255, max(1, int(round(s.widths[c]))))
            out.append(_rec(0x007D, struct.pack("<HHHHHH", c, c, w * 256 + 180, 15, 0, 0)))
        rows = sorted(set(r for r, _ in s.cells)) or [0]
        maxc = max([c for _, c in s.cells] or [0])
        out.append(_rec(0x0200, struct.pack("<IIHHH", 0, max(rows) + 1, 0, maxc + 1, 0)))
        by_row = {}
        for (r, c), v in s.cells.items():
            by_row.setdefault(r, []).append((c, v))
        row_list = sorted(by_row)
        for i in range(0, len(row_list), 32):
            blk = row_list[i:i + 32]
            for r in blk:
                cols = [c for c, _ in by_row[r]]
                h = s.heights.get(r)
                out.append(_rec(0x0208, struct.pack("<HHHHHHI", r, min(cols), max(cols) + 1, h or 0x00FF, 0, 0,
                                                    0x000F0100 | (0x40 if h else 0))))
            for r in blk:
                for c, (v, st) in sorted(by_row[r], key=lambda t: t[0]):
                    xf = xf_of.get(st, 15)
                    if isinstance(v, dt.date):
                        v = fmt_date(v)
                    if isinstance(v, bool):
                        v = "Yes" if v else "No"
                    if v is None or v == "":
                        out.append(_rec(0x0201, struct.pack("<HHH", r, c, xf)))
                    elif isinstance(v, (int, float)):
                        fv = float(v)
                        if math.isnan(fv) or math.isinf(fv):
                            fv = 0.0
                        out.append(_rec(0x0203, struct.pack("<HHHd", r, c, xf, fv)))
                    else:
                        out.append(_rec(0x00FD, struct.pack("<HHHI", r, c, xf, self.sst_index[str(v)])))
        opts = 0x06B6 if first else 0x00B6
        out.append(_rec(0x023E, struct.pack("<HHHHHHHI", opts, 0, 0, 0x40, 0, 0, 0, 0)))
        for i in range(0, len(s.merges), 1000):
            chunk = s.merges[i:i + 1000]
            out.append(_rec(0x00E5, struct.pack("<H", len(chunk)) +
                            b"".join(struct.pack("<HHHH", *m) for m in chunk)))
        out.append(_rec(0x000A))
        return b"".join(out)

    def _workbook_stream(self):
        for s in self.sheets:
            self._auto_layout(s)
        self._collect_strings()
        sheets = [self._sheet(s, i == 0) for i, s in enumerate(self.sheets)]
        glen = len(self._globals([0] * len(self.sheets)))
        offs, pos = [], glen
        for sb in sheets:
            offs.append(pos)
            pos += len(sb)
        return self._globals(offs) + b"".join(sheets)

    @staticmethod
    def _ole2(stream):
        ENDC, FREE, FATS, NOS = 0xFFFFFFFE, 0xFFFFFFFF, 0xFFFFFFFD, 0xFFFFFFFF
        if len(stream) < 4096:
            stream += b"\x00" * (4096 - len(stream))
        if len(stream) % 512:
            stream += b"\x00" * (512 - len(stream) % 512)
        n = len(stream) // 512
        nfat = 1
        while n + 1 + nfat > nfat * 128:
            nfat += 1
        if nfat > 109:
            raise ValueError("Workbook too large for this writer (> 6.8 MB)")
        dir_sec = n
        fat = list(range(1, n)) + [ENDC, ENDC] + [FATS] * nfat
        fat += [FREE] * (nfat * 128 - len(fat))
        hdr = (b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1" + b"\x00" * 16 +
               struct.pack("<HHHHH", 0x003E, 0x0003, 0xFFFE, 9, 6) + b"\x00" * 6 +
               struct.pack("<IIIIIIIII", 0, nfat, dir_sec, 0, 4096, ENDC, 0, ENDC, 0))
        difat = [n + 1 + i for i in range(nfat)] + [FREE] * (109 - nfat)
        hdr += struct.pack("<109I", *difat)

        def ent(name, typ, child, start, size):
            nm = (name.encode("utf-16-le") + b"\x00\x00") if name else b""
            return (nm.ljust(64, b"\x00") + struct.pack("<HBBIII", len(nm), typ, 1 if typ else 0, NOS, NOS, child)
                    + b"\x00" * 16 + b"\x00" * 4 + b"\x00" * 16 + struct.pack("<IQ", start, size))

        dirs = (ent("Root Entry", 5, 1, ENDC, 0) + ent("Workbook", 2, NOS, 0, len(stream)) +
                ent("", 0, NOS, 0, 0) + ent("", 0, NOS, 0, 0))
        return hdr + stream + dirs + struct.pack("<%dI" % len(fat), *fat)

    def save(self, path):
        data = self._ole2(self._workbook_stream())
        with open(path, "wb") as f:
            f.write(data)
        return path


# ---------------------------------------------------------------------------
# Report layout helpers
# ---------------------------------------------------------------------------

class _Cursor:
    def __init__(self, sheet, ncols):
        self.s, self.r, self.n = sheet, 0, ncols

    def skip(self, k=1):
        self.r += k

    def title(self, text, style="title"):
        self.s.merge(self.r, 0, self.r, self.n - 1, text, style)
        self.r += 1

    def section(self, text):
        self.r += 1
        self.s.merge(self.r, 0, self.r, self.n - 1, text, "section")
        self.r += 1

    def note(self, text, style="note", width=None):
        width = width or 150
        for line in wrap_text(text, width):
            self.s.merge(self.r, 0, self.r, self.n - 1, line, style)
            self.r += 1

    def kv(self, pairs, lspan=3, vspan=None):
        """Key / value block: label merged over lspan columns, value over vspan columns."""
        vspan = vspan or min(self.n - lspan, 9)
        for k, v in pairs:
            self.s.merge(self.r, 0, self.r, lspan - 1, k, "klabel")
            self.s.merge(self.r, lspan, self.r, lspan + vspan - 1, v, "kvalue")
            self.r += 1

    def table(self, headers, colrefs, rows, styles, total=None, refs2=None):
        self.s.row(self.r, headers, "header")
        self.r += 1
        if colrefs:
            self.s.row(self.r, colrefs, "colref")
            self.r += 1
        if refs2:
            self.s.row(self.r, refs2, "colref")
            self.r += 1
        for vals in rows:
            self.s.row(self.r, vals, styles)
            self.r += 1
        if total is not None:
            self.s.row(self.r, total, ["tnum" if isinstance(v, (int, float)) and not isinstance(v, bool)
                                       else "ttext" for v in total])
            self.r += 1

    def empty_row(self, text):
        self.s.merge(self.r, 0, self.r, self.n - 1, text, "notei")
        self.r += 1

    def signoff(self, company):
        self.r += 2
        for i, lbl in enumerate(["Prepared by:", "Reviewed by:", "For %s" % company]):
            c = min(self.n - 1, [0, max(4, self.n // 3), max(8, 2 * self.n // 3)][i])
            self.s.write(self.r, c, lbl, "sign")
        self.r += 3
        for i, lbl in enumerate(["Name / Date", "Name / Date", "Authorised signatory"]):
            c = min(self.n - 1, [0, max(4, self.n // 3), max(8, 2 * self.n // 3)][i])
            self.s.write(self.r, c, lbl, "notei")
        self.r += 1


def _company_block(cur, rep, law_line):
    c, fy = rep["company"], rep["fy"]
    s, e = fy_bounds(fy)
    regime = ("Section 200 - concessional 22%% (%s)" % ("Income-tax Act, 2025" if fy >= 2026 else "s.115BAA")
              if c.get("regime") == "S200" else "Regular provisions (MAT applicable)")
    cur.kv([("Name of the company", c["name"]),
            ("Corporate Identity Number (CIN)", c.get("cin") or "-"),
            ("Permanent Account Number (PAN)", c.get("pan") or "-"),
            ("Financial year / tax year", "%s  (%s to %s)" % (fy_label(fy), fmt_date(s), fmt_date(e))),
            ("Law applied", law_line),
            ("Income-tax regime", regime),
            ("Manufacturing / power business", "Yes - eligible for additional depreciation"
             if c.get("manufacturing") else "No"),
            ("Accounting framework / book method", "%s / %s (policy); method per asset as recorded"
             % (c.get("accounting") or "-", c.get("method") or "SLM")),
            ("Assets in register / base year", "%d assets  /  base year %s" % (rep["asset_count"],
                                                                             fy_label(int(c["base_fy"])))),
            ("Amounts", "Indian Rupees (Rs.); negative figures in brackets"),
            ("Report generated", "%s by %s %s" % (dt.date.today().strftime("%d-%m-%Y"), APP_NAME, APP_VERSION))])


def export_xls(rep, path):
    c, fy = rep["company"], rep["fy"]
    new = fy >= 2026
    wb = XlsWriter()
    it = wb.add_sheet("Income-tax Act 2025")
    ca = wb.add_sheet("Companies Act 2013")
    it.footer = "&L&8%s - Income-tax depreciation %s&R&8Page &P of &N" % (c["name"], fy_label(fy))
    ca.footer = "&L&8%s - Schedule II depreciation %s&R&8Page &P of &N" % (c["name"], fy_label(fy))
    amap = {a["id"]: a for a in rep["assets"]}

    # ======================= SHEET 1 : INCOME-TAX =======================
    NC = 21
    cur = _Cursor(it, NC)
    cur.title("STATEMENT OF DEPRECIATION AS PER THE %s" % law_name(fy).upper())
    cur.title(("Section 33 read with rule 25 and Appendix I of the Income-tax Rules, 2026" if new else
               "Section 32 read with rule 5 and Appendix I of the Income-tax Rules, 1962") +
              "  -  tax year %s" % fy_label(fy), "sub")
    cur.skip()
    _company_block(cur, rep, "%s - %s" % (law_name(fy), "s.33, s.39, s.41(1)(c), s.42, s.74, s.200, s.206; "
                                          "Rule 25 & Appendix I, IT Rules 2026" if new else
                                          "s.32, s.43(1), s.43(6), s.43A, s.50, s.115BAA, s.115JB"))

    cur.section("A.  BLOCK-WISE COMPUTATION OF DEPRECIATION (block of assets)")
    hdr = ["Sl", "Block", "Class / description of block", "Rate as per Appendix I", "Rate applied",
           "Opening WDV", "Additions put to use >= 180 days", "Additions put to use < 180 days",
           "FX capitalisation s.42", "Deductions - moneys payable on sale / scrap", "WDV before depreciation",
           "Depreciation at full rate", "Depreciation at half rate", "Additional depreciation - current year",
           "Additional depreciation - balance b/f", "Total depreciation", "Closing WDV",
           "Short-term capital gain s.74", "Short-term capital loss s.74", "Additional depreciation c/f",
           "Additional depreciation lapsed"]
    refs = ["", "", "", "", "", "(1)", "(2)", "(3)", "(4)", "(5)", "(6)=(1)+(2)+(3)+(4)-(5)",
            "(7)", "(8)", "(9)", "(10)", "(11)=(7) to (10)", "(12)=(6)-(11)", "(13)", "(14)", "(15)", "(16)"]
    refs2 = ["", "", "", "Rule 25", "", "s.41(1)(c)", "s.39", "s.33(4)", "s.42", "s.41(1)(c)", "",
             "Rule 25", "s.33(4)", "s.33(8),(9)", "s.33(9)", "", "s.41(1)(c)", "s.74", "s.74", "s.33(9)", "s.200"]
    if not new:
        refs2 = ["", "", "", "Rule 5", "", "s.43(6)", "s.43(1)", "s.32(1) prov.", "s.43A", "s.43(6)", "",
                 "Rule 5", "s.32(1)", "s.32(1)(iia)", "s.32(1)(iia)", "", "s.43(6)", "s.50", "s.50",
                 "s.32(1)(iia)", "s.115BAA"]
    keys = ["open", "adds_full", "adds_half", "fx", "ded", "value", "dep_full", "dep_half", "addl_cur",
            "addl_bf", "dep_total", "close", "stcg", "stcl", "addl_cf", "lapsed"]
    tot = dict.fromkeys(keys, 0.0)
    rows = []
    for i, t in enumerate(rep["tax_rows"], 1):
        rows.append([i, t["block"], BLOCK_SHORT.get(t["block"], t["desc"]), t["rate"] / 100.0, t["eff_rate"] / 100.0]
                    + [t[k] for k in keys])
        for k in keys:
            tot[k] += t[k]
    cur.table(hdr, refs, rows, ["textc", "textc", "text", "pct", "pct"] + ["num"] * len(keys),
              ["", "TOTAL", "", "", ""] + [tot[k] for k in keys], refs2)

    cur.section("B.  ADDITIONS, EXCHANGE ADJUSTMENTS AND DEDUCTIONS DURING THE YEAR (asset-wise)")
    hdr = ["Sl", "Block", "Nature of entry", "Asset code", "Description", "Date of acquisition / entry",
           "Date put to use", "Days used in the year", "Amount (Rs.)", "180-day test (s.33(4))",
           "Eligible for additional depreciation", "Additional depreciation - this year",
           "Additional depreciation - c/f", "Date of sale / discard"]
    rows = [[i, d["block"], d["kind"], d["code"], d["description"], fmt_date(d["acq"]), fmt_date(d["ptu"]),
             d["days"] if d["days"] is not None else "", d["amount"], d["test"], d["addl_elig"], d["addl_cur"],
             d["addl_cf"], d["disposed"]] for i, d in enumerate(rep["details"], 1)]
    cur.table(hdr, None, rows, ["textc", "textc", "text", "text", "text", "textc", "textc", "textc", "num", "text",
                                "textc", "num", "num", "textc"],
              ["", "TOTAL", "", "", "", "", "", "", sum(d["amount"] for d in rep["details"]), "", "",
               sum(d["addl_cur"] for d in rep["details"]), sum(d["addl_cf"] for d in rep["details"]), ""]
              if rep["details"] else None)
    if not rep["details"]:
        cur.empty_row("No additions, exchange adjustments or deductions in this year.")

    cur.section("C.  ASSET REGISTER MAPPED TO INCOME-TAX BLOCKS (all assets)")
    hdr = ["Sl", "Asset code", "Description", "Asset type (Income-tax)", "Block", "Rate %", "Date of acquisition",
           "Date put to use", "Actual cost (Rs.) s.39", "Brought forward (in opening WDV)",
           "Additional depreciation claimed", "Second-hand", "Foreign asset / DTAA", "Status at year end"]
    rows = []
    fe = fy_bounds(fy)[1]
    for i, a in enumerate(rep["assets"], 1):
        itt = IT_TYPES.get(a.get("it_type") or "", ("?", "NA", False))
        dsp = rep["disposals"].get(a["id"])
        if dsp and parse_date(dsp["tdate"]) <= fe:
            status = "Sold / discarded %s for Rs.%s" % (fmt_date(dsp["tdate"]), fmt_inr(num(dsp["amount"])))
        elif parse_date(a["acq_date"]) > fe:
            status = "Acquired after year end"
        else:
            status = "In use"
        fx = ("%s, %s %s @ %g, DTAA: %s" % (a.get("country") or "-", a.get("currency") or "",
                                            fmt_inr(num(a.get("fc_cost"))), num(a.get("fx_rate")),
                                            a.get("dtaa") or "NONE")) if a.get("foreign_asset") else "-"
        rows.append([i, a["code"], a["description"], itt[0], itt[1], IT_BLOCKS[itt[1]][1], fmt_date(a["acq_date"]),
                     fmt_date(a["ptu_date"]), num(a["cost"]), "Yes" if a.get("is_opening") else "No",
                     "Yes" if a.get("addl_eligible") else "No", "Yes" if a.get("second_hand") else "No", fx,
                     status])
    cur.table(hdr, None, rows, ["textc", "text", "text", "text", "textc", "dec", "textc", "textc", "num", "textc",
                                "textc", "textc", "text", "text"],
              ["", "TOTAL", "", "", "", "", "", "", sum(num(a["cost"]) for a in rep["assets"]), "", "", "", "",
               ""])

    cur.section("D.  FOREIGN ASSETS - TREATMENT UNDER DOUBLE TAXATION AVOIDANCE AGREEMENT (DTAA)")
    hdr = ["Sl", "Asset code", "Description", "Country", "Currency", "Cost in foreign currency",
           "Exchange rate", "Cost in INR", "Block", "Notional opening WDV", "Addition", "Depreciation excluded",
           "Notional closing WDV", "Treatment"]
    rows = [[i, d["code"], d["description"], d["country"], d["currency"], d["fc_cost"], d["fx_rate"], d["cost"],
             d["block"], d["open"], d["addition"], d["dep"], d["close"], d["note"]]
            for i, d in enumerate(rep["dtaa"], 1)]
    cur.table(hdr, None, rows, ["textc", "text", "text", "text", "textc", "num", "dec", "num", "textc", "num",
                                "num", "num", "num", "text"],
              ["", "TOTAL", "", "", "", "", "", "", "", "", "", sum(d["dep"] for d in rep["dtaa"]), "", ""]
              if rep["dtaa"] else None)
    if not rep["dtaa"]:
        cur.empty_row("No foreign assets of a permanent establishment whose income is exempt under a DTAA.")
    cur.note("Foreign assets under the DTAA credit method (or where no DTAA applies) remain in the Indian blocks "
             "in Section A; relief for foreign tax is claimed separately as a foreign tax credit.", "notei")

    cur.section("E.  COMPUTATION OF TOTAL INCOME, TAX PAYABLE, MAT AND CARRY FORWARD")
    LBL0, LBL1, REFC, AMTC = 1, 8, 9, 10
    it.row(cur.r, ["Sl"], "header")
    it.merge(cur.r, LBL0, cur.r, LBL1, "Particulars", "header")
    it.write(cur.r, REFC, "Reference", "header")
    it.write(cur.r, AMTC, "Amount (Rs.)", "header")
    cur.r += 1
    n = 0
    for label, amt, st, ref in computation_lines(rep):
        r = cur.r
        if st == "h":
            it.merge(r, 0, r, AMTC, label, "hlabel")
        elif st == "n":
            it.merge(r, 0, r, AMTC, label, "notei")
        else:
            n += 1
            lab_st = {"b": "blabel", "t": "glabel"}.get(st, "text")
            num_st = {"b": "bnum", "t": "gnum"}.get(st, "num")
            it.write(r, 0, n, "textc")
            it.merge(r, LBL0, r, LBL1, label, lab_st)
            it.write(r, REFC, ref, "textc" if st == "" else lab_st)
            it.write(r, AMTC, amt if amt is not None else "", num_st)
        cur.r += 1

    cur.section("F.  BASIS OF COMPUTATION AND LEGAL NOTES")
    for line in LAW_NOTES[9:]:
        if line:
            cur.note(line)
    cur.note("Disclaimer: computational aid. Verify with the bare Act, the Rules and professional advice before "
             "filing.", "notei")
    cur.signoff(c["name"])
    it.width(0, 5)
    it.width(1, 9)
    it.width(2, 42)
    it.width(REFC, 16)

    # ======================= SHEET 2 : COMPANIES ACT =======================
    NC = 28
    cur = _Cursor(ca, NC)
    cur.title("SCHEDULE OF PROPERTY, PLANT & EQUIPMENT AND DEPRECIATION")
    cur.title("Schedule II to the Companies Act, 2013 (section 123)  -  financial year %s" % fy_label(fy), "sub")
    cur.skip()
    _company_block(cur, rep, "Companies Act, 2013 - section 123 & Schedule II (Part A, B & C); %s"
                   % ("Ind AS 16 / Ind AS 38" if "Ind" in (c.get("accounting") or "") else "AS 10 / AS 26"))

    cur.section("A.  ASSET-WISE DEPRECIATION SCHEDULE (full asset register)")
    hdr = ["Sl", "Asset code", "Description", "Schedule II category", "Location", "Method", "Useful life (yrs)",
           "Residual value %", "Residual value (Rs.)", "Date put to use", "Effective rate",
           "Gross block - opening", "Additions / FX adjustments", "Deletions", "Gross block - closing",
           "Accumulated depreciation - opening", "Depreciation - single shift", "Extra-shift depreciation",
           "Total depreciation for the year", "Depreciation on deletions", "Accumulated depreciation - closing",
           "Net block - opening", "Net block - closing", "Remaining useful life (yrs)", "Date of disposal",
           "Sale proceeds", "Gain / (loss) on disposal", "Income-tax block"]
    refs = ["", "", "", "", "", "", "", "", "", "", "", "(1)", "(2)", "(3)", "(4)=(1)+(2)-(3)", "(5)", "(6)",
            "(7)", "(8)=(6)+(7)", "(9)", "(10)=(5)+(8)-(9)", "(11)=(1)-(5)", "(12)=(4)-(10)", "", "", "(13)",
            "(14)", ""]
    nk = ["open_gross", "addition", "del_gross", "close_gross", "open_acc", "dep_normal", "dep_shift",
          "dep_total", "del_acc", "close_acc", "open_nbv", "close_nbv"]
    tot = dict.fromkeys(nk + ["proceeds", "gain"], 0.0)
    rows = []
    for i, b in enumerate(rep["book_rows"], 1):
        a = amap.get(b["asset_id"], {})
        rp = num(a.get("residual_pct"))
        rows.append([i, b["code"], b["description"], b["category"], a.get("location") or "", b["method"],
                     b["life"], rp / 100.0, b["residual"], fmt_date(b["ptu"]), b["rate"]] + [b[k] for k in nk] +
                    [b["rem_life"], fmt_date(b["disp_date"]), b["proceeds"], b["gain"], b["block"]])
        for k in nk + ["proceeds", "gain"]:
            tot[k] += b[k]
    cur.table(hdr, refs, rows, ["textc", "text", "text", "text", "text", "textc", "dec", "pct", "num", "textc",
                                "pct"] + ["num"] * len(nk) + ["dec", "textc", "num", "num", "textc"],
              ["", "TOTAL", "", "", "", "", "", "", "", "", ""] + [tot[k] for k in nk] +
              ["", "", tot["proceeds"], tot["gain"], ""])

    cur.section("B.  CATEGORY-WISE SUMMARY (for the note on Property, Plant & Equipment / Intangible assets)")
    hdr = ["Sl", "Schedule II category", "", "", "Useful life (yrs)", "Gross block - opening", "Additions",
           "Deletions", "Gross block - closing", "Accumulated depreciation - opening",
           "Depreciation - single shift", "Extra-shift depreciation", "Total depreciation",
           "Depreciation on deletions", "Accumulated depreciation - closing", "Net block - opening",
           "Net block - closing"]
    ca.row(cur.r, hdr, "header")
    ca.merge(cur.r, 1, cur.r, 3, "Schedule II category", "header")
    cur.r += 1
    groups = {}
    for b in rep["book_rows"]:
        g = groups.setdefault(b["category"], dict({k: 0.0 for k in nk}, life=SCH2.get(b["sch2"], ("", 0))[1]))
        for k in nk:
            g[k] += b[k]
    for i, name in enumerate(sorted(groups), 1):
        ca.write(cur.r, 0, i, "textc")
        ca.merge(cur.r, 1, cur.r, 3, name, "text")
        ca.write(cur.r, 4, groups[name]["life"], "dec")
        for j, k in enumerate(nk):
            ca.write(cur.r, 5 + j, groups[name][k], "num")
        cur.r += 1
    ca.write(cur.r, 0, "", "ttext")
    ca.merge(cur.r, 1, cur.r, 3, "TOTAL", "ttext")
    ca.write(cur.r, 4, "", "ttext")
    for j, k in enumerate(nk):
        ca.write(cur.r, 5 + j, tot[k], "tnum")
    cur.r += 1

    cur.section("C.  DISPOSALS / RETIREMENTS DURING THE YEAR")
    disp_rows = [b for b in rep["book_rows"] if b["disp_date"]]
    hdr = ["Sl", "Asset code", "Description", "Date of disposal", "Gross block", "Accumulated depreciation incl. "
           "current year", "Carrying amount on disposal", "Sale proceeds / scrap value", "Gain / (loss) to P&L"]
    rows = [[i, b["code"], b["description"], fmt_date(b["disp_date"]), b["del_gross"], b["del_acc"],
             b["proceeds"] - b["gain"], b["proceeds"], b["gain"]] for i, b in enumerate(disp_rows, 1)]
    cur.table(hdr, ["", "", "", "", "(a)", "(b)", "(c)=(a)-(b)", "(d)", "(e)=(d)-(c)"], rows,
              ["textc", "text", "text", "textc", "num", "num", "num", "num", "num"],
              ["", "TOTAL", "", "", sum(b["del_gross"] for b in disp_rows), sum(b["del_acc"] for b in disp_rows),
               sum(b["proceeds"] - b["gain"] for b in disp_rows), sum(b["proceeds"] for b in disp_rows),
               sum(b["gain"] for b in disp_rows)] if disp_rows else None)
    if not disp_rows:
        cur.empty_row("No disposals or retirements during the year.")

    cur.section("D.  EXTRA-SHIFT WORKING, REVISIONS OF ESTIMATES AND EXCHANGE ADJUSTMENTS DURING THE YEAR")
    ev = [t for t in rep["fy_txns"] if t["ttype"] in ("SHIFT", "REVISION", "FXADJ")]
    hdr = ["Sl", "Asset code", "Description", "Date", "Nature", "Details", "Amount (Rs.)", "Note"]
    rows = []
    for i, t in enumerate(ev, 1):
        if t["ttype"] == "SHIFT":
            det = "Double shift %g days; triple shift %g days" % (num(t.get("v1")), num(t.get("v2")))
        elif t["ttype"] == "REVISION":
            det = "Remaining life %s; residual value %s (prospective)" % (
                "unchanged" if t.get("v1") is None else "%g yrs" % t["v1"],
                "unchanged" if t.get("v2") is None else "Rs." + fmt_inr(t["v2"]))
        else:
            det = "Exchange difference capitalised - %s" % ("books and tax" if num(t.get("v1")) == 1 else "tax only")
        rows.append([i, t["code"], t["description"], fmt_date(t["date"]), TXN_TYPES[t["ttype"]], det,
                     num(t.get("amount")) if t["ttype"] == "FXADJ" else "", t.get("note") or ""])
    cur.table(hdr, None, rows, ["textc", "text", "text", "textc", "text", "text", "num", "text"])
    if not ev:
        cur.empty_row("No shift working, revisions or exchange adjustments recorded for this year.")

    D, L = rep["deferred"], rep["comp"]
    cur.section("E.  RECONCILIATION OF BOOK DEPRECIATION WITH INCOME-TAX AND DEFERRED TAX (AS 22 / Ind AS 12)")
    ca.row(cur.r, ["Sl"], "header")
    ca.merge(cur.r, 1, cur.r, 5, "Particulars", "header")
    ca.write(cur.r, 6, "Amount (Rs.)", "header")
    cur.r += 1
    recon = [("Depreciation as per Schedule II (books) for the year", L["book_dep"], "text", "num"),
             ("Depreciation allowed under the Income-tax Act for the year", L["dep_allow"], "text", "num"),
             ("Excess / (short) of tax depreciation over book depreciation", L["dep_allow"] - L["book_dep"],
              "blabel", "bnum"),
             ("Net block of depreciable assets as per books (closing, excluding land)", D["book_nbv"], "text", "num"),
             ("Written down value of blocks as per Income-tax (closing)", D["tax_wdv"], "text", "num"),
             ("Temporary difference (books minus tax)", D["diff"], "blabel", "bnum"),
             ("Effective tax rate applied (incl. surcharge & cess)", D["rate"], "text", "pct"),
             ("Deferred tax liability / (asset) on depreciation - closing", D["dtl"], "glabel", "gnum")]
    for i, (lab, v, ls, vs) in enumerate(recon, 1):
        ca.write(cur.r, 0, i, "textc")
        ca.merge(cur.r, 1, cur.r, 5, lab, ls)
        ca.write(cur.r, 6, v, vs)
        cur.r += 1

    cur.section("F.  STATEMENT OF PROFIT AND LOSS - IMPACT")
    ca.row(cur.r, ["Sl"], "header")
    ca.merge(cur.r, 1, cur.r, 5, "Particulars", "header")
    ca.write(cur.r, 6, "Amount (Rs.)", "header")
    cur.r += 1
    pl = [("Profit before depreciation & tax (input)", L["book_pbdt"], "text", "num"),
          ("Depreciation & amortisation expense - single shift", tot["dep_normal"], "text", "num"),
          ("Additional depreciation for extra-shift working", tot["dep_shift"], "text", "num"),
          ("Total depreciation & amortisation expense", tot["dep_total"], "blabel", "bnum"),
          ("Net gain / (loss) on disposal / retirement of assets", tot["gain"], "text", "num"),
          ("Net profit before tax", L["pbt"], "glabel", "gnum")]
    for i, (lab, v, ls, vs) in enumerate(pl, 1):
        ca.write(cur.r, 0, i, "textc")
        ca.merge(cur.r, 1, cur.r, 5, lab, ls)
        ca.write(cur.r, 6, v, vs)
        cur.r += 1

    cur.section("G.  VALIDATION MESSAGES")
    if not rep["warnings"]:
        cur.note("No exceptions noted.", "notei")
    for w in rep["warnings"]:
        cur.note("* " + w)
    cur.section("H.  BASIS OF COMPUTATION AND ACCOUNTING POLICY NOTES")
    for line in LAW_NOTES[1:8]:
        cur.note(line)
    cur.note("Disclaimer: computational aid. Verify with the Act, the Rules, the applicable accounting standards "
             "and professional advice.", "notei")
    cur.signoff(c["name"])
    ca.width(0, 5)
    ca.width(1, 10)
    ca.width(2, 30)
    ca.width(3, 34)
    return wb.save(path)


# =============================================================================
# 9. DEMO DATA
# =============================================================================

def load_demo(db):
    for n in ("Demo Precision Components Pvt Ltd", "Demo Cloud Services Ltd"):
        old = db.company_by_name(n)
        if old:
            db.delete_company(old["id"])
    c1 = db.save_company({"name": "Demo Precision Components Pvt Ltd", "cin": "U29100KA2015PTC000001",
                          "pan": "AAACD0001A", "base_fy": 2026, "method": "SLM", "accounting": "Ind AS",
                          "manufacturing": 1, "regime": "NORMAL", "small_turnover": 1, "bf_loss": 0,
                          "bf_loss_fy": None, "bf_unabs": 1500000, "bf_unabs_addl": 300000, "bf_cap_loss": 0,
                          "mat_credit": 800000, "mat_credit_fy": 2023, "book_loss": 0, "book_unabs": 0})
    A = lambda **k: db.save_asset(c1, k)
    a_land = A(code="LND-001", description="Factory land, Peenya", sch2="LAND", it_type="LAND",
               acq_date="2015-06-01", ptu_date="2015-06-01", cost=25000000, method="SLM", life=0, residual_pct=0,
               is_opening=1, opening_carrying=25000000, opening_rem_life=0)
    a_bld = A(code="BLD-001", description="Factory building", sch2="BLD_FACTORY", it_type="BLD_OTH",
              acq_date="2016-04-01", ptu_date="2016-04-01", cost=40000000, method="SLM", life=30, residual_pct=5,
              is_opening=1, opening_carrying=27333333.33, opening_rem_life=20)
    a_cnc = A(code="PM-001", description="CNC machining centre", sch2="PM_GEN", it_type="PM_GEN",
              acq_date="2021-07-15", ptu_date="2021-08-01", cost=12000000, method="SLM", life=15, residual_pct=5,
              is_opening=1, opening_carrying=8700000, opening_rem_life=10.33)
    a_press = A(code="PM-002", description="Hydraulic press (new)", sch2="PM_GEN", it_type="PM_GEN",
                acq_date="2026-05-10", ptu_date="2026-06-01", cost=6000000, method="SLM", life=15, residual_pct=5,
                addl_eligible=1)
    a_robot = A(code="PM-003", description="Robotic welding cell (new)", sch2="PM_GEN", it_type="PM_GEN",
                acq_date="2026-11-20", ptu_date="2026-12-15", cost=9000000, method="SLM", life=15,
                residual_pct=5, addl_eligible=1)
    A(code="PM-004", description="Used lathe (second-hand)", sch2="PM_GEN", it_type="PM_GEN",
      acq_date="2026-09-01", ptu_date="2026-09-01", cost=1500000, method="WDV", life=10, residual_pct=5,
      addl_eligible=1, second_hand=1, residual_note="Remaining life 10 yrs per technical evaluation")
    a_old = A(code="PM-005", description="Old compressor", sch2="PM_GEN", it_type="PM_GEN",
              acq_date="2014-04-01", ptu_date="2014-04-01", cost=2000000, method="SLM", life=15, residual_pct=5,
              is_opening=1, opening_carrying=480000, opening_rem_life=3)
    A(code="CMP-001", description="Laptops (25 nos)", sch2="COMP_END", it_type="PM_COMP",
      acq_date="2026-04-20", ptu_date="2026-04-20", cost=1750000, method="SLM", life=3, residual_pct=5)
    A(code="ETP-001", description="Effluent treatment plant", sch2="PM_GEN", it_type="PM_POLLUTION",
      acq_date="2026-08-01", ptu_date="2026-08-01", cost=3000000, method="WDV", life=15, residual_pct=5,
      addl_eligible=1)
    a_car = A(code="VEH-001", description="Staff car", sch2="VEH_CAR", it_type="PM_CAR",
              acq_date="2022-04-01", ptu_date="2022-04-01", cost=1200000, method="WDV", life=8, residual_pct=5,
              is_opening=1, opening_carrying=620000, opening_rem_life=4)
    A(code="FUR-001", description="Office furniture", sch2="FUR", it_type="FUR", acq_date="2026-10-05",
      ptu_date="2026-10-05", cost=800000, method="SLM", life=10, residual_pct=5)
    A(code="SW-001", description="ERP licence (perpetual)", sch2="INTANG", it_type="INTANG",
      acq_date="2026-04-01", ptu_date="2026-04-01", cost=2400000, method="SLM", life=6, residual_pct=0)
    db.add_txn(c1, a_old, "DISPOSAL", "2026-12-31", 350000, note="Sold as scrap")
    db.add_txn(c1, a_car, "DISPOSAL", "2027-01-15", 700000, note="Sold to dealer")
    db.add_txn(c1, a_cnc, "SHIFT", "2026-04-01", 0, 120, 60, "Double shift 120 days, triple shift 60 days")
    db.add_txn(c1, a_bld, "REVISION", "2027-04-01", 0, 18, 2000000,
               "Technical evaluation: remaining life 18 yrs, residual Rs.20 lakh")
    db.add_txn(c1, a_press, "FXADJ", "2027-03-31", 120000, 0, None, "Exchange loss on ECB for press - s.42")
    for b, w, p in [("B10", 23500000, 0), ("PM15", 14800000, 250000), ("PM40", 350000, 0),
                    ("F10", 900000, 0), ("I25", 0, 0)]:
        db.save_opening(c1, b, w, p)
    db.save_inputs(c1, 2026, 18500000, 650000, 26000000, 150000)
    db.save_inputs(c1, 2027, 21000000, 500000, 29000000, 0)

    c2 = db.save_company({"name": "Demo Cloud Services Ltd", "cin": "U72900KA2019PLC000002",
                          "pan": "AAACD0002B", "base_fy": 2026, "method": "SLM", "accounting": "Ind AS",
                          "manufacturing": 0, "regime": "S200", "small_turnover": 1, "bf_loss": 2500000,
                          "bf_loss_fy": 2021, "bf_unabs": 900000, "bf_unabs_addl": 200000, "bf_cap_loss": 0,
                          "mat_credit": 600000, "mat_credit_fy": 2022, "book_loss": 3000000,
                          "book_unabs": 1200000})
    B = lambda **k: db.save_asset(c2, k)
    B(code="SRV-001", description="Data-centre servers", sch2="COMP_SRV", it_type="PM_COMP",
      acq_date="2023-04-01", ptu_date="2023-04-01", cost=15000000, method="SLM", life=6, residual_pct=5,
      is_opening=1, opening_carrying=7875000, opening_rem_life=3)
    B(code="SRV-002", description="GPU cluster (new)", sch2="COMP_SRV", it_type="PM_COMP",
      acq_date="2026-10-01", ptu_date="2026-10-15", cost=20000000, method="WDV", life=6, residual_pct=5,
      addl_eligible=1)
    B(code="SG-001", description="Singapore branch office fit-out", sch2="FUR", it_type="FUR",
      acq_date="2026-07-01", ptu_date="2026-07-01", cost=3000000, method="SLM", life=10, residual_pct=5,
      foreign_asset=1, country="Singapore", currency="SGD", fc_cost=46000, fx_rate=65.2174,
      dtaa="EXEMPTION", location="Singapore PE")
    B(code="UK-001", description="London office laptops", sch2="COMP_END", it_type="PM_COMP",
      acq_date="2026-05-01", ptu_date="2026-05-01", cost=1100000, method="SLM", life=3, residual_pct=5,
      foreign_asset=1, country="United Kingdom", currency="GBP", fc_cost=10000, fx_rate=110,
      dtaa="CREDIT", location="UK branch")
    B(code="OFF-001", description="Office building, Whitefield", sch2="BLD_RCC", it_type="BLD_OTH",
      acq_date="2020-01-10", ptu_date="2020-01-10", cost=60000000, method="SLM", life=60, residual_pct=5,
      is_opening=1, opening_carrying=54300000, opening_rem_life=53.75)
    for b, w, p in [("B10", 48000000, 0), ("PM40", 5200000, 150000), ("F10", 0, 0)]:
        db.save_opening(c2, b, w, p)
    db.save_inputs(c2, 2026, 9000000, 400000, 14000000, 0)
    return [c1, c2]


# =============================================================================
# 10. GUI (tkinter)
# =============================================================================

def _combo_items(table, fmt):
    return [fmt(k, v) for k, v in table.items()]


SCH2_ITEMS = _combo_items(SCH2, lambda k, v: "%s | %s (%s yrs)" % (k, v[0], v[1]))
ITT_ITEMS = _combo_items(IT_TYPES, lambda k, v: "%s | %s [%s @%g%%]" % (k, v[0], v[1], IT_BLOCKS[v[1]][1]))
FY_ITEMS = [fy_label(y) for y in range(2020, 2041)]


def _code(sel):
    return str(sel).split(" | ")[0].strip()


if tk is not None:

    class FormDialog(tk.Toplevel):
        """Generic two-column form. fields: list of (key, label, kind, options)."""

        def __init__(self, master, title, fields, values=None, validate=None, columns=2):
            super().__init__(master)
            self.title(title)
            self.transient(master)
            self.resizable(False, False)
            self.result = None
            self.validate = validate
            self.vars = {}
            values = values or {}
            body = ttk.Frame(self, padding=12)
            body.pack(fill="both", expand=True)
            per_col = math.ceil(len(fields) / columns)
            for i, (key, label, kind, opts) in enumerate(fields):
                col, row = (i // per_col) * 2, i % per_col
                v = values.get(key)
                if kind == "check":
                    var = tk.IntVar(value=1 if v else 0)
                    ttk.Checkbutton(body, text=label, variable=var).grid(row=row, column=col + 1, sticky="w",
                                                                         pady=2)
                else:
                    ttk.Label(body, text=label).grid(row=row, column=col, sticky="e", padx=(8, 4), pady=2)
                    var = tk.StringVar(value="" if v is None else str(v))
                    if kind == "combo":
                        w = ttk.Combobox(body, textvariable=var, values=opts, width=48, state="readonly")
                    else:
                        w = ttk.Entry(body, textvariable=var, width=30)
                    w.grid(row=row, column=col + 1, sticky="w", pady=2)
                self.vars[key] = (var, kind)
            bar = ttk.Frame(self, padding=(12, 0, 12, 12))
            bar.pack(fill="x")
            ttk.Button(bar, text="Save", command=self._ok).pack(side="right", padx=4)
            ttk.Button(bar, text="Cancel", command=self.destroy).pack(side="right")
            self.bind("<Return>", lambda e: self._ok())
            self.bind("<Escape>", lambda e: self.destroy())
            self.grab_set()
            self.wait_window(self)

        def _ok(self):
            data = {k: (var.get() if kind != "check" else int(var.get())) for k, (var, kind) in self.vars.items()}
            try:
                if self.validate:
                    data = self.validate(data)
            except Exception as e:
                messagebox.showerror("Check input", str(e), parent=self)
                return
            self.result = data
            self.destroy()

    class App:
        def __init__(self, root, db):
            self.root, self.db = root, db
            self.report = None
            root.title("%s - Companies Act 2013 & Income-tax Act 2025  [%s]" % (APP_NAME, APP_VERSION))
            root.geometry("1280x760")
            try:
                ttk.Style().theme_use("clam")
            except Exception:
                pass
            top = ttk.Frame(root, padding=(8, 6))
            top.pack(fill="x")
            ttk.Label(top, text="Company:").pack(side="left")
            self.company_var = tk.StringVar()
            self.cbo_company = ttk.Combobox(top, textvariable=self.company_var, state="readonly", width=38)
            self.cbo_company.pack(side="left", padx=4)
            self.cbo_company.bind("<<ComboboxSelected>>", lambda e: self.on_company())
            ttk.Label(top, text="Financial / tax year:").pack(side="left", padx=(10, 0))
            self.fy_var = tk.StringVar()
            self.cbo_fy = ttk.Combobox(top, textvariable=self.fy_var, state="readonly", width=9, values=FY_ITEMS)
            self.cbo_fy.pack(side="left", padx=4)
            self.cbo_fy.bind("<<ComboboxSelected>>", lambda e: self.refresh_all())
            ttk.Button(top, text="Download .xls schedule", command=self.export).pack(side="left", padx=(12, 2))
            ttk.Button(top, text="Recalculate", command=self.refresh_all).pack(side="left", padx=2)
            bar2 = ttk.Frame(root, padding=(8, 0, 8, 2))
            bar2.pack(fill="x")
            for txt, cmd in [("New company", self.new_company), ("Edit company", self.edit_company),
                             ("Delete company", self.delete_company), ("Load demo data", self.demo)]:
                ttk.Button(bar2, text=txt, command=cmd).pack(side="left", padx=2)
            ttk.Label(bar2, foreground="#555", text="  All figures in Rs.  |  Books: Schedule II, Companies Act "
                      "2013  |  Tax: s.33 Income-tax Act 2025, rule 25 & Appendix I, IT Rules 2026").pack(side="left")

            self.nb = ttk.Notebook(root)
            self.nb.pack(fill="both", expand=True, padx=6, pady=4)
            self._build_assets_tab()
            self._build_ledger_tab()
            self._build_inputs_tab()
            self._build_book_tab()
            self._build_tax_tab()
            self._build_law_tab()
            self.status = tk.StringVar(value="Ready")
            ttk.Label(root, textvariable=self.status, relief="sunken", anchor="w", padding=4).pack(fill="x")
            self.refresh_companies()

        # ---------- widgets ----------
        def _tree(self, parent, cols, widths=None, height=18):
            frm = ttk.Frame(parent)
            frm.pack(fill="both", expand=True)
            tv = ttk.Treeview(frm, columns=cols, show="headings", height=height)
            for i, c in enumerate(cols):
                tv.heading(c, text=c)
                tv.column(c, width=(widths[i] if widths else 110), anchor="w", stretch=False)
            vs = ttk.Scrollbar(frm, orient="vertical", command=tv.yview)
            hs = ttk.Scrollbar(frm, orient="horizontal", command=tv.xview)
            tv.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
            tv.grid(row=0, column=0, sticky="nsew")
            vs.grid(row=0, column=1, sticky="ns")
            hs.grid(row=1, column=0, sticky="ew")
            frm.rowconfigure(0, weight=1)
            frm.columnconfigure(0, weight=1)
            return tv

        def _build_assets_tab(self):
            f = ttk.Frame(self.nb, padding=6)
            self.nb.add(f, text="Asset Master")
            bar = ttk.Frame(f)
            bar.pack(fill="x", pady=(0, 4))
            for t, cmd in [("Add asset", self.add_asset), ("Edit asset", self.edit_asset),
                           ("Delete asset", self.delete_asset), ("Import CSV", self.import_csv),
                           ("Save CSV template", self.csv_template)]:
                ttk.Button(bar, text=t, command=cmd).pack(side="left", padx=2)
            cols = ("Code", "Description", "Sch II category", "IT type / block", "Acquired", "Put to use",
                    "Cost (Rs.)", "Method", "Life", "Residual %", "B/F", "NESD", "Addl dep", "Foreign / DTAA",
                    "Status")
            w = (80, 220, 200, 200, 85, 85, 125, 55, 45, 70, 40, 45, 60, 140, 140)
            self.tv_assets = self._tree(f, cols, w)
            self.tv_assets.bind("<Double-1>", lambda e: self.edit_asset())

        def _build_ledger_tab(self):
            f = ttk.Frame(self.nb, padding=6)
            self.nb.add(f, text="Transaction Ledger")
            bar = ttk.Frame(f)
            bar.pack(fill="x", pady=(0, 4))
            for t, cmd in [("Disposal / scrapping", lambda: self.add_txn("DISPOSAL")),
                           ("Revise life / residual", lambda: self.add_txn("REVISION")),
                           ("Shift working", lambda: self.add_txn("SHIFT")),
                           ("FX capitalisation (s.42)", lambda: self.add_txn("FXADJ")),
                           ("Delete entry", self.delete_txn)]:
                ttk.Button(bar, text=t, command=cmd).pack(side="left", padx=2)
            cols = ("Date", "FY", "Type", "Asset", "Amount (Rs.)", "Value 1", "Value 2", "Note")
            self.tv_txn = self._tree(f, cols, (85, 65, 230, 260, 120, 120, 120, 360))

        def _build_inputs_tab(self):
            f = ttk.Frame(self.nb, padding=6)
            self.nb.add(f, text="Tax Openings & Inputs")
            left = ttk.LabelFrame(f, text="Opening WDV of blocks at the start of the base year", padding=6)
            left.pack(side="left", fill="both", expand=True)
            self.tv_open = self._tree(left, ("Block", "Description", "Rate %", "Opening WDV",
                                             "B/f additional dep (50% balance)"), (60, 330, 60, 130, 170))
            self.tv_open.bind("<Double-1>", lambda e: self.edit_opening())
            ttk.Button(left, text="Edit selected block", command=self.edit_opening).pack(anchor="w", pady=4)
            right = ttk.LabelFrame(f, text="Year inputs (selected year)", padding=10)
            right.pack(side="left", fill="y", padx=(8, 0))
            self.inp_vars = {}
            for i, (k, lbl) in enumerate([
                    ("pgbp", "Business profit before tax depreciation (Rs.)"),
                    ("other", "Other income / other heads (Rs.)"),
                    ("book_pbdt", "Book profit before depreciation & tax (Rs.)"),
                    ("mat_adj", "Other MAT adjustments +/- (Rs.)")]):
                ttk.Label(right, text=lbl).grid(row=i, column=0, sticky="w", pady=3)
                v = tk.StringVar()
                ttk.Entry(right, textvariable=v, width=20).grid(row=i, column=1, pady=3, padx=4)
                self.inp_vars[k] = v
            ttk.Button(right, text="Save inputs & recalculate", command=self.save_inputs).grid(
                row=5, column=0, columnspan=2, pady=8, sticky="w")
            ttk.Label(right, wraplength=330, foreground="#555", text=(
                "Business profit = profits from the business before claiming tax depreciation (after all other "
                "disallowances).  Book PBDT excludes gains/losses on asset disposals.  The app adds the "
                "Schedule II depreciation and disposal gains to work out book profit.  The brought-forward "
                "loss, unabsorbed depreciation and MAT credit are set on the company form.")).grid(
                row=6, column=0, columnspan=2, sticky="w")

        def _build_book_tab(self):
            f = ttk.Frame(self.nb, padding=6)
            self.nb.add(f, text="Companies Act Schedule")
            cols = ("Code", "Description", "Method", "Life", "Put to use", "Gross open", "Additions",
                    "Deletions", "Gross close", "Acc dep open", "Dep (1 shift)", "Extra shift", "Dep on del",
                    "Acc dep close", "NBV open", "NBV close", "Rem. life", "Proceeds", "Gain/(loss)")
            w = (75, 200, 50, 45, 80) + (105,) * 11 + (60, 100, 100)
            self.tv_book = self._tree(f, cols, w, height=20)
            self.lbl_book = ttk.Label(f, text="", padding=(0, 4), font=("TkDefaultFont", 9, "bold"))
            self.lbl_book.pack(anchor="w")

        def _build_tax_tab(self):
            f = ttk.Frame(self.nb, padding=6)
            self.nb.add(f, text="Income-tax Schedule & Computation")
            pw = ttk.PanedWindow(f, orient="vertical")
            pw.pack(fill="both", expand=True)
            up = ttk.Frame(pw)
            dn = ttk.Frame(pw)
            pw.add(up, weight=1)
            pw.add(dn, weight=1)
            cols = ("Block", "Rate %", "Opening WDV", "Add >=180d", "Add <180d", "FX s.42", "Deductions",
                    "Dep full", "Dep half", "Addl current", "Addl b/f", "Total dep", "Closing WDV", "STCG",
                    "STCL", "Addl c/f")
            self.tv_tax = self._tree(up, cols, (60, 55) + (108,) * 14, height=10)
            self.txt_comp = tk.Text(dn, height=18, font=("Courier New", 9), wrap="none")
            self.txt_comp.pack(fill="both", expand=True)

        def _build_law_tab(self):
            f = ttk.Frame(self.nb, padding=6)
            self.nb.add(f, text="Law & Rates")
            t = tk.Text(f, wrap="word", font=("Courier New", 9))
            t.pack(fill="both", expand=True)
            t.insert("end", "\n".join(LAW_NOTES) + "\n\nAPPENDIX I - INCOME-TAX RULES, 2026 (blocks)\n")
            for k in BLOCK_ORDER + ["NA"]:
                d, r, cl = IT_BLOCKS[k]
                t.insert("end", "  %-5s %5.1f%%  %-18s %s\n" % (k, r, cl, d))
            t.insert("end", "\nSCHEDULE II - COMPANIES ACT, 2013 (useful lives, single shift)\n")
            for k, (d, life, sh, kind) in SCH2.items():
                t.insert("end", "  %-12s %4s yrs  %-6s %s\n" % (k, life, "shift" if sh else "", d))
            t.configure(state="disabled")

        # ---------- helpers ----------
        def cid(self):
            c = self.db.company_by_name(self.company_var.get())
            return c["id"] if c else None

        def fy(self):
            try:
                return fy_from_label(self.fy_var.get())
            except Exception:
                return None

        def refresh_companies(self, select=None):
            names = [c["name"] for c in self.db.companies()]
            self.cbo_company["values"] = names
            if select:
                self.company_var.set(select)
            elif self.company_var.get() not in names:
                self.company_var.set(names[0] if names else "")
            self.on_company()

        def on_company(self):
            c = self.db.company_by_name(self.company_var.get())
            if c:
                base = int(c["base_fy"])
                cur = self.fy()
                self.cbo_fy["values"] = [fy_label(y) for y in range(base, base + 15)]
                if cur is None or cur < base or cur > base + 14:
                    self.fy_var.set(fy_label(base))
            self.refresh_all()

        def refresh_all(self):
            for tv in (self.tv_assets, self.tv_txn, self.tv_open, self.tv_book, self.tv_tax):
                tv.delete(*tv.get_children())
            self.txt_comp.delete("1.0", "end")
            self.lbl_book.configure(text="")
            cid, fy = self.cid(), self.fy()
            if not cid:
                self.status.set("Create a company or click 'Load demo data' to begin.")
                return
            assets = self.db.assets(cid)
            amap = {a["id"]: a for a in assets}
            txns = self.db.txns(cid)
            disp = {t["asset_id"]: t for t in txns if t["ttype"] == "DISPOSAL"}
            for a in assets:
                st = "Disposed %s" % fmt_date(disp[a["id"]]["tdate"]) if a["id"] in disp else "In use"
                fx = ""
                if a.get("foreign_asset"):
                    fx = "%s / %s" % (a.get("country") or "?", a.get("dtaa") or "NONE")
                itt = IT_TYPES.get(a.get("it_type") or "", ("?", "NA", False))
                self.tv_assets.insert("", "end", iid=str(a["id"]), values=(
                    a["code"], a["description"], SCH2.get(a.get("sch2") or "", ("?",))[0],
                    "%s [%s]" % (itt[0], itt[1]), fmt_date(a["acq_date"]), fmt_date(a["ptu_date"]),
                    fmt_inr(num(a["cost"])), a.get("method"), a.get("life"), a.get("residual_pct"),
                    "Yes" if a.get("is_opening") else "", "Yes" if a.get("nesd") else "",
                    "Yes" if a.get("addl_eligible") else "", fx, st))
            for t in txns:
                a = amap.get(t["asset_id"], {})
                v1, v2 = t.get("v1"), t.get("v2")
                if t["ttype"] == "SHIFT":
                    v1s, v2s = "double: %g days" % num(v1), "triple: %g days" % num(v2)
                elif t["ttype"] == "REVISION":
                    v1s = "rem. life: %s" % ("-" if v1 is None else "%g yrs" % v1)
                    v2s = "residual: %s" % ("-" if v2 is None else fmt_inr(v2))
                elif t["ttype"] == "FXADJ":
                    v1s, v2s = ("books + tax" if num(v1) == 1 else "tax only"), ""
                else:
                    v1s = v2s = ""
                d = parse_date(t["tdate"])
                self.tv_txn.insert("", "end", iid=str(t["id"]), values=(
                    fmt_date(d), fy_label(fy_of(d)), TXN_TYPES.get(t["ttype"], t["ttype"]),
                    "%s - %s" % (a.get("code", "?"), a.get("description", "")), fmt_inr(num(t["amount"])),
                    v1s, v2s, t.get("note") or ""))
            ops = self.db.openings(cid)
            for b in BLOCK_ORDER:
                o = ops.get(b) or {}
                self.tv_open.insert("", "end", iid=b, values=(b, IT_BLOCKS[b][0], IT_BLOCKS[b][1],
                                                              fmt_inr(num(o.get("wdv"))),
                                                              fmt_inr(num(o.get("pending_addl")))))
            inp = self.db.inputs(cid).get(fy) or {}
            for k, v in self.inp_vars.items():
                v.set("%.2f" % num(inp.get(k)))
            try:
                rep = build_report(self.db, cid, fy)
            except Exception as e:
                self.report = None
                self.status.set("Computation error: %s" % e)
                return
            self.report = rep
            for b in rep["book_rows"]:
                self.tv_book.insert("", "end", values=(
                    b["code"], b["description"], b["method"], "%g" % b["life"], fmt_date(b["ptu"]),
                    *[fmt_inr(b[k]) for k in ("open_gross", "addition", "del_gross", "close_gross", "open_acc",
                                              "dep_normal", "dep_shift", "del_acc", "close_acc", "open_nbv",
                                              "close_nbv")],
                    "%.2f" % b["rem_life"], fmt_inr(b["proceeds"]), fmt_inr(b["gain"])))
            tb = rep["book_rows"]
            self.lbl_book.configure(text=(
                "Total depreciation: Rs.%s  (single shift %s + extra shift %s)   |   Gain/(loss) on disposal: "
                "Rs.%s   |   Closing NBV: Rs.%s   |   Deferred tax liability/(asset): Rs.%s" % (
                    fmt_inr(sum(b["dep_total"] for b in tb)), fmt_inr(sum(b["dep_normal"] for b in tb)),
                    fmt_inr(sum(b["dep_shift"] for b in tb)), fmt_inr(sum(b["gain"] for b in tb)),
                    fmt_inr(sum(b["close_nbv"] for b in tb)), fmt_inr(rep["deferred"]["dtl"]))))
            for t in rep["tax_rows"]:
                self.tv_tax.insert("", "end", values=(
                    t["block"], "%g" % t["eff_rate"],
                    *[fmt_inr(t[k]) for k in ("open", "adds_full", "adds_half", "fx", "ded", "dep_full",
                                              "dep_half", "addl_cur", "addl_bf", "dep_total", "close", "stcg",
                                              "stcl", "addl_cf")]))
            lines = []
            for label, amt, st, _ref in computation_lines(rep):
                if st == "h":
                    lines.append("")
                    lines.append(label)
                    lines.append("-" * len(label))
                elif amt is None:
                    lines.append(label)
                else:
                    lines.append("%-82s %22s%s" % (label, fmt_inr(amt), "  <==" if st == "t" else ""))
            if rep["warnings"]:
                lines += ["", "VALIDATION MESSAGES", "-------------------"] + ["* " + w for w in rep["warnings"]]
            self.txt_comp.insert("end", "\n".join(lines))
            self.status.set("%s | %s | %d assets | tax payable Rs.%s | book dep Rs.%s | tax dep Rs.%s" % (
                rep["company"]["name"], fy_label(fy), rep["asset_count"], fmt_inr(rep["comp"]["tax_payable"]),
                fmt_inr(rep["comp"]["book_dep"]), fmt_inr(rep["comp"]["dep_total"])))

        # ---------- company ----------
        def _company_fields(self):
            return [("name", "Company name", "entry", None), ("cin", "CIN", "entry", None),
                    ("pan", "PAN", "entry", None), ("base_fy", "Base (first) year in app", "combo", FY_ITEMS),
                    ("method", "Policy method (books)", "combo", ["SLM", "WDV"]),
                    ("accounting", "Accounting framework", "combo", ["Ind AS", "AS (Companies (AS) Rules)"]),
                    ("regime", "Income-tax regime", "combo",
                     ["NORMAL | Regular regime (MAT applies)", "S200 | Section 200 - 22% concessional"]),
                    ("manufacturing", "Engaged in manufacture / power (s.33(8))", "check", None),
                    ("small_turnover", "Turnover <= Rs.400 crore (25% rate)", "check", None),
                    ("bf_loss", "B/f business loss (Rs.)", "entry", None),
                    ("bf_loss_fy", "  ...year in which the loss arose", "combo", FY_ITEMS),
                    ("bf_unabs", "B/f unabsorbed depreciation (Rs.)", "entry", None),
                    ("bf_unabs_addl", "  ...of which from additional dep.", "entry", None),
                    ("bf_cap_loss", "B/f short-term capital loss (Rs.)", "entry", None),
                    ("mat_credit", "MAT credit b/f (1961 Act) (Rs.)", "entry", None),
                    ("mat_credit_fy", "  ...year in which credit arose", "combo", FY_ITEMS),
                    ("book_loss", "B/f loss as per books (Rs.)", "entry", None),
                    ("book_unabs", "B/f unabsorbed dep. as per books (Rs.)", "entry", None)]

        def _company_validate(self, cid):
            def v(d):
                d["name"] = d["name"].strip()
                if not d["name"]:
                    raise ValueError("Company name is required")
                other = self.db.company_by_name(d["name"])
                if other and other["id"] != cid:
                    raise ValueError("A company with this name already exists")
                if not d["base_fy"]:
                    raise ValueError("Select the base year")
                d["base_fy"] = fy_from_label(d["base_fy"])
                d["regime"] = _code(d["regime"]) or "NORMAL"
                d["method"] = d["method"] or "SLM"
                for k in ("bf_loss", "bf_unabs", "bf_unabs_addl", "bf_cap_loss", "mat_credit", "book_loss",
                          "book_unabs"):
                    d[k] = num(d[k])
                    if d[k] < 0:
                        raise ValueError("%s cannot be negative" % k)
                if d["bf_unabs_addl"] > d["bf_unabs"]:
                    raise ValueError("Additional-depreciation portion cannot exceed unabsorbed depreciation")
                for k in ("bf_loss_fy", "mat_credit_fy"):
                    d[k] = fy_from_label(d[k]) if d[k] else None
                return d
            return v

        def _company_values(self, c):
            d = dict(c)
            d["base_fy"] = fy_label(int(c["base_fy"]))
            d["regime"] = ("S200 | Section 200 - 22% concessional" if c.get("regime") == "S200"
                           else "NORMAL | Regular regime (MAT applies)")
            for k in ("bf_loss_fy", "mat_credit_fy"):
                d[k] = fy_label(int(c[k])) if c.get(k) else ""
            return d

        def new_company(self):
            dlg = FormDialog(self.root, "New company", self._company_fields(),
                             {"base_fy": fy_label(2026), "method": "SLM", "accounting": "Ind AS",
                              "regime": "NORMAL | Regular regime (MAT applies)", "small_turnover": 1},
                             self._company_validate(None))
            if dlg.result:
                self.db.save_company(dlg.result)
                self.refresh_companies(dlg.result["name"])

        def edit_company(self):
            c = self.db.company_by_name(self.company_var.get())
            if not c:
                return
            dlg = FormDialog(self.root, "Edit company", self._company_fields(), self._company_values(c),
                             self._company_validate(c["id"]))
            if dlg.result:
                self.db.save_company(dlg.result, c["id"])
                self.refresh_companies(dlg.result["name"])

        def delete_company(self):
            c = self.db.company_by_name(self.company_var.get())
            if c and messagebox.askyesno("Delete", "Delete '%s' with all its assets and ledger?" % c["name"]):
                self.db.delete_company(c["id"])
                self.company_var.set("")
                self.refresh_companies()

        def demo(self):
            if messagebox.askyesno("Demo data", "Load two demo companies? (existing demo companies will be "
                                                "replaced)"):
                load_demo(self.db)
                self.refresh_companies("Demo Precision Components Pvt Ltd")

        # ---------- assets ----------
        def _asset_fields(self):
            return [("code", "Asset code", "entry", None), ("description", "Description", "entry", None),
                    ("sch2", "Schedule II category", "combo", SCH2_ITEMS),
                    ("it_type", "Income-tax asset type / block", "combo", ITT_ITEMS),
                    ("acq_date", "Date of acquisition (DD-MM-YYYY)", "entry", None),
                    ("ptu_date", "Date put to use (DD-MM-YYYY)", "entry", None),
                    ("cost", "Actual cost in INR (s.39)", "entry", None),
                    ("method", "Book method", "combo", ["SLM", "WDV"]),
                    ("life", "Useful life (yrs, blank = Sch II)", "entry", None),
                    ("residual_pct", "Residual value % of cost", "entry", None),
                    ("residual_note", "Justification (life / residual > 5%)", "entry", None),
                    ("location", "Location", "entry", None),
                    ("nesd", "NESD - no extra-shift depreciation", "check", None),
                    ("addl_eligible", "New P&M - claim additional dep. s.33(8)", "check", None),
                    ("second_hand", "Second-hand / previously used", "check", None),
                    ("is_opening", "Brought-forward asset (before base year)", "check", None),
                    ("opening_carrying", "B/F: opening carrying amount (books)", "entry", None),
                    ("opening_rem_life", "B/F: remaining useful life (yrs)", "entry", None),
                    ("opening_tax_wdv", "B/F: notional tax WDV (DTAA PE only)", "entry", None),
                    ("foreign_asset", "Foreign asset", "check", None),
                    ("country", "Country", "entry", None), ("currency", "Currency", "entry", None),
                    ("fc_cost", "Cost in foreign currency", "entry", None),
                    ("fx_rate", "FX rate (INR per unit) on acquisition", "entry", None),
                    ("dtaa", "DTAA treatment", "combo",
                     ["NONE | Not applicable", "CREDIT | Credit method (asset in Indian block)",
                      "EXEMPTION | PE income exempt - exclude depreciation"])]

        def _asset_validate(self, cid):
            c = self.db.company(cid)
            base_start = fy_bounds(int(c["base_fy"]))[0]

            def v(d):
                d["code"] = d["code"].strip()
                if not d["code"]:
                    raise ValueError("Asset code is required")
                if not d["sch2"] or not d["it_type"]:
                    raise ValueError("Select the Schedule II category and the income-tax asset type")
                d["sch2"], d["it_type"] = _code(d["sch2"]), _code(d["it_type"])
                d["dtaa"] = _code(d["dtaa"]) or "NONE"
                acq = parse_date(d["acq_date"])
                if acq is None:
                    raise ValueError("Date of acquisition is required")
                ptu = parse_date(d["ptu_date"]) or acq
                if ptu < acq:
                    raise ValueError("Date put to use cannot be before date of acquisition")
                d["acq_date"], d["ptu_date"] = acq.isoformat(), ptu.isoformat()
                for k in ("cost", "residual_pct", "opening_carrying", "opening_rem_life", "opening_tax_wdv",
                          "fc_cost", "fx_rate"):
                    d[k] = num(d[k])
                    if d[k] < 0:
                        raise ValueError("%s cannot be negative" % k)
                if d["foreign_asset"] and d["fc_cost"] > 0 and d["fx_rate"] > 0:
                    d["cost"] = round(d["fc_cost"] * d["fx_rate"], 2)
                if d["cost"] <= 0 and d["sch2"] != "LAND":
                    raise ValueError("Cost must be more than zero")
                d["life"] = num(d["life"], SCH2[d["sch2"]][1])
                d["method"] = d["method"] or c.get("method") or "SLM"
                if d["residual_pct"] > 100:
                    raise ValueError("Residual % cannot exceed 100")
                if d["is_opening"]:
                    if acq >= base_start:
                        raise ValueError("A brought-forward asset must be acquired before the base year start %s"
                                         % fmt_date(base_start))
                    if d["opening_carrying"] > d["cost"] + EPS:
                        raise ValueError("Opening carrying amount cannot exceed cost")
                    if d["opening_rem_life"] <= 0 and SCH2[d["sch2"]][3] != "LAND" and \
                            d["opening_carrying"] > d["cost"] * d["residual_pct"] / 100 + EPS:
                        raise ValueError("Enter the remaining useful life for a brought-forward asset")
                return d
            return v

        def add_asset(self):
            cid = self.cid()
            if not cid:
                return messagebox.showinfo("Asset", "Select or create a company first")
            c = self.db.company(cid)
            dlg = FormDialog(self.root, "Add asset", self._asset_fields(),
                             {"method": c.get("method") or "SLM", "residual_pct": 5,
                              "dtaa": "NONE | Not applicable"}, self._asset_validate(cid))
            if dlg.result:
                self.db.save_asset(cid, dlg.result)
                self.refresh_all()

        def _sel(self, tv):
            s = tv.selection()
            return int(s[0]) if s else None

        def edit_asset(self):
            cid, aid = self.cid(), self._sel(self.tv_assets)
            if not (cid and aid):
                return
            a = [x for x in self.db.assets(cid) if x["id"] == aid][0]
            vals = dict(a)
            vals["sch2"] = next((s for s in SCH2_ITEMS if _code(s) == a.get("sch2")), "")
            vals["it_type"] = next((s for s in ITT_ITEMS if _code(s) == a.get("it_type")), "")
            vals["acq_date"], vals["ptu_date"] = fmt_date(a["acq_date"]), fmt_date(a["ptu_date"])
            vals["dtaa"] = next((s for s in self._asset_fields()[-1][3] if _code(s) == (a.get("dtaa") or "NONE")), "")
            dlg = FormDialog(self.root, "Edit asset %s" % a["code"], self._asset_fields(), vals,
                             self._asset_validate(cid))
            if dlg.result:
                self.db.save_asset(cid, dlg.result, aid)
                self.refresh_all()

        def delete_asset(self):
            aid = self._sel(self.tv_assets)
            if aid and messagebox.askyesno("Delete", "Delete the selected asset and its ledger entries?"):
                self.db.delete_asset(aid)
                self.refresh_all()

        def csv_template(self):
            p = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="asset_import_template.csv",
                                             filetypes=[("CSV", "*.csv")])
            if p:
                with open(p, "w", newline="", encoding="utf-8") as f:
                    w = csv.writer(f)
                    w.writerow(ASSET_FIELDS)
                    w.writerow(["PM-101", "Sample machine", "PM_GEN", "PM_GEN", "01-05-2026", "15-05-2026",
                                "500000", "SLM", "15", "5", "", "", "0", "1", "0", "0", "0", "0", "0", "0", "", "",
                                "0", "0", "NONE", "Plant 1"])
                messagebox.showinfo("Template", "Template saved.  Codes for sch2 / it_type are listed on the "
                                                "'Law & Rates' tab.")

        def import_csv(self):
            cid = self.cid()
            if not cid:
                return
            p = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
            if not p:
                return
            ok, errs = 0, []
            validate = self._asset_validate(cid)
            with open(p, newline="", encoding="utf-8-sig") as f:
                for i, row in enumerate(csv.DictReader(f), 2):
                    try:
                        d = {k: (row.get(k) or "").strip() for k in ASSET_FIELDS}
                        for k in ("nesd", "addl_eligible", "second_hand", "is_opening", "foreign_asset"):
                            d[k] = 1 if d[k].lower() in ("1", "y", "yes", "true") else 0
                        if d["sch2"] not in SCH2 or d["it_type"] not in IT_TYPES:
                            raise ValueError("unknown sch2 / it_type code")
                        d["dtaa"] = d["dtaa"] or "NONE"
                        self.db.save_asset(cid, validate(d))
                        ok += 1
                    except Exception as e:
                        errs.append("Line %d: %s" % (i, e))
            self.refresh_all()
            messagebox.showinfo("Import", "%d assets imported.%s" % (ok, ("\n\n" + "\n".join(errs[:15])) if errs
                                                                     else ""))

        # ---------- ledger ----------
        def add_txn(self, ttype):
            cid = self.cid()
            if not cid:
                return
            assets = self.db.assets(cid)
            if not assets:
                return messagebox.showinfo("Ledger", "Add assets first")
            items = ["%s | %s" % (a["code"], a["description"]) for a in assets]
            amap = {a["code"]: a for a in assets}
            sel = self._sel(self.tv_assets)
            pre = next((i for i, a in zip(items, assets) if a["id"] == sel), items[0])
            spec = {"DISPOSAL": [("amount", "Sale proceeds / scrap value (Rs.)")],
                    "REVISION": [("v1", "New remaining life from that year (yrs; blank = no change)"),
                                 ("v2", "New residual value Rs. (blank = no change)")],
                    "SHIFT": [("v1", "Days worked double shift in that year"),
                              ("v2", "Days worked triple shift in that year")],
                    "FXADJ": [("amount", "Exchange difference Rs. (+ increase / - decrease)")]}[ttype]
            fields = [("asset", "Asset", "combo", items), ("tdate", "Date (DD-MM-YYYY)", "entry", None)]
            fields += [(k, l, "entry", None) for k, l in spec]
            if ttype == "FXADJ":
                fields.append(("books", "Also adjust books (AS 11 para 46A / Ind AS 101 D13AA)", "check", None))
            fields.append(("note", "Note", "entry", None))

            def v(d):
                a = amap[_code(d["asset"])]
                td = parse_date(d["tdate"])
                if td is None:
                    raise ValueError("Date is required")
                if ttype != "REVISION" and td < parse_date(a["acq_date"]):
                    raise ValueError("Date cannot be before the asset's acquisition date")
                if ttype == "DISPOSAL" and any(t for t in self.db.txns(cid)
                                               if t["asset_id"] == a["id"] and t["ttype"] == "DISPOSAL"):
                    raise ValueError("This asset is already disposed")
                d["asset_id"], d["tdate"] = a["id"], td.isoformat()
                d["amount"] = num(d.get("amount"))
                d["v1"], d["v2"] = opt_num(d.get("v1")), opt_num(d.get("v2"))
                if ttype == "DISPOSAL" and d["amount"] < 0:
                    raise ValueError("Proceeds cannot be negative")
                if ttype == "SHIFT":
                    d["v1"], d["v2"] = d["v1"] or 0.0, d["v2"] or 0.0
                    if d["v1"] < 0 or d["v2"] < 0 or d["v1"] + d["v2"] > days_in_fy(fy_of(td)):
                        raise ValueError("Shift days must be between 0 and the days in the year")
                if ttype == "REVISION" and d["v1"] is None and d["v2"] is None:
                    raise ValueError("Enter a revised life and/or residual value")
                if ttype == "FXADJ":
                    d["v1"] = 1.0 if d.get("books") else 0.0
                return d
            dlg = FormDialog(self.root, TXN_TYPES[ttype], fields, {"asset": pre}, v, columns=1)
            if dlg.result:
                r = dlg.result
                self.db.add_txn(cid, r["asset_id"], ttype, r["tdate"], r["amount"], r["v1"], r["v2"], r["note"])
                self.refresh_all()

        def delete_txn(self):
            tid = self._sel(self.tv_txn)
            if tid and messagebox.askyesno("Delete", "Delete the selected ledger entry?"):
                self.db.delete_txn(tid)
                self.refresh_all()

        # ---------- openings & inputs ----------
        def edit_opening(self):
            cid = self.cid()
            s = self.tv_open.selection()
            if not (cid and s):
                return
            b = s[0]
            o = self.db.openings(cid).get(b) or {}

            def v(d):
                d["wdv"], d["pending"] = num(d["wdv"]), num(d["pending"])
                if d["wdv"] < 0 or d["pending"] < 0:
                    raise ValueError("Values cannot be negative")
                return d
            dlg = FormDialog(self.root, "Opening - %s" % b, [
                ("wdv", "Opening WDV at the start of the base year (Rs.)", "entry", None),
                ("pending", "Balance additional depreciation b/f (Rs.)", "entry", None)],
                {"wdv": num(o.get("wdv")), "pending": num(o.get("pending_addl"))}, v, columns=1)
            if dlg.result:
                self.db.save_opening(cid, b, dlg.result["wdv"], dlg.result["pending"])
                self.refresh_all()

        def save_inputs(self):
            cid, fy = self.cid(), self.fy()
            if not (cid and fy):
                return
            try:
                vals = [num(self.inp_vars[k].get()) for k in ("pgbp", "other", "book_pbdt", "mat_adj")]
            except ValueError as e:
                return messagebox.showerror("Inputs", str(e))
            self.db.save_inputs(cid, fy, *vals)
            self.refresh_all()

        # ---------- export ----------
        def export(self):
            if not self.report:
                return messagebox.showinfo("Export", "Select a company and year first")
            c = self.report["company"]
            safe = "".join(ch if ch.isalnum() or ch in " _-" else "_" for ch in c["name"]).strip().replace(" ", "_")
            p = filedialog.asksaveasfilename(defaultextension=".xls", filetypes=[("Excel 97-2003", "*.xls")],
                                             initialfile="%s_Depreciation_%s.xls" % (safe, fy_label(self.fy())))
            if not p:
                return
            try:
                export_xls(self.report, p)
            except Exception as e:
                return messagebox.showerror("Export failed", str(e))
            self.status.set("Saved %s" % p)
            if messagebox.askyesno("Export", "Schedule saved:\n%s\n\nOpen it now?" % p):
                try:
                    if os.name == "nt":
                        os.startfile(p)  # type: ignore[attr-defined]
                    elif sys.platform == "darwin":
                        os.system('open "%s"' % p)
                    else:
                        os.system('xdg-open "%s" >/dev/null 2>&1 &' % p)
                except Exception:
                    pass


# =============================================================================
# 11. SELF-TESTS
# =============================================================================

def run_selftest(verbose=True):
    import tempfile
    failures = []

    def check(name, got, exp, tol=0.5):
        ok = abs(got - exp) <= tol
        if verbose:
            print("  [%s] %-62s got %16.2f expected %16.2f" % ("PASS" if ok else "FAIL", name, got, exp))
        if not ok:
            failures.append(name)

    def truth(name, cond):
        if verbose:
            print("  [%s] %s" % ("PASS" if cond else "FAIL", name))
        if not cond:
            failures.append(name)

    comp = {"base_fy": 2026, "regime": "NORMAL", "manufacturing": 1, "small_turnover": 1}
    mk = lambda **k: dict({"id": k.pop("id", 1), "code": "T", "sch2": "PM_GEN", "it_type": "PM_GEN",
                           "method": "SLM", "residual_pct": 5, "life": 10}, **k)
    print("Companies Act engine") if verbose else None
    a = mk(acq_date="2026-04-01", ptu_date="2026-04-01", cost=100000)
    rows, _ = book_engine(comp, [a], [], 2026)
    check("SLM full year: (1,00,000 - 5%) / 10", rows[2026][0]["dep_total"], 9500)
    a = mk(acq_date="2026-10-01", ptu_date="2026-10-01", cost=100000)
    rows, _ = book_engine(comp, [a], [], 2027)
    check("SLM pro-rata 182/365 days", rows[2026][0]["dep_total"], 9500 * 182 / 365)
    check("SLM next full year unchanged", rows[2027][0]["dep_total"], 9500)
    a = mk(acq_date="2026-04-01", ptu_date="2026-04-01", cost=100000, method="WDV")
    rows, _ = book_engine(comp, [a], [], 2036)
    check("WDV: closing NBV after 10 yrs = residual", rows[2035][0]["close_nbv"], 5000)
    check("WDV rate = 1-(0.05)^(1/10)", rows[2026][0]["rate"] * 100, (1 - 0.05 ** 0.1) * 100, 0.001)
    check("WDV: no depreciation after useful life", rows[2036][0]["dep_total"], 0)
    a = mk(acq_date="2026-04-01", ptu_date="2026-04-01", cost=100000)
    tx = [{"asset_id": 1, "ttype": "SHIFT", "tdate": "2026-04-01", "amount": 0, "v1": 0, "v2": 365}]
    rows, _ = book_engine(comp, [a], tx, 2026)
    check("Triple shift full year doubles depreciation", rows[2026][0]["dep_total"], 19000)
    check("  ...extra-shift component", rows[2026][0]["dep_shift"], 9500)
    a = mk(acq_date="2026-04-01", ptu_date="2026-04-01", cost=100000, nesd=1)
    rows, _ = book_engine(comp, [a], tx, 2026)
    check("NESD asset ignores shift", rows[2026][0]["dep_total"], 9500)
    a = mk(acq_date="2026-04-01", ptu_date="2026-04-01", cost=100000)
    tx = [{"asset_id": 1, "ttype": "DISPOSAL", "tdate": "2027-09-30", "amount": 80000, "v1": None, "v2": None}]
    rows, _ = book_engine(comp, [a], tx, 2028)
    dep2 = 9500 * 183 / 366
    check("Disposal: depreciation up to the date of sale", rows[2027][0]["dep_total"], dep2)
    check("Disposal: gain = proceeds - carrying amount", rows[2027][0]["gain"], 80000 - (100000 - 9500 - dep2))
    truth("Disposed asset not in later schedule", 2028 not in rows)
    a = mk(acq_date="2016-04-01", ptu_date="2016-04-01", cost=200000, is_opening=1, opening_carrying=110000,
           opening_rem_life=5)
    tx = [{"asset_id": 1, "ttype": "REVISION", "tdate": "2027-04-01", "amount": 0, "v1": 8, "v2": None}]
    rows, _ = book_engine(comp, [a], tx, 2027)
    check("B/F asset: (1,10,000 - 10,000) / 5", rows[2026][0]["dep_total"], 20000)
    check("Prospective revision: (90,000 - 10,000) / 8", rows[2027][0]["dep_total"], 10000)

    print("Income-tax engine") if verbose else None
    assets = [mk(id=1, acq_date="2026-11-01", ptu_date="2026-11-01", cost=200000, addl_eligible=1),
              mk(id=2, acq_date="2020-04-01", ptu_date="2020-04-01", cost=300000)]
    tx = [{"asset_id": 2, "ttype": "DISPOSAL", "tdate": "2026-06-30", "amount": 100000, "v1": None, "v2": None}]
    ops = {"PM15": {"wdv": 1000000, "pending_addl": 30000}}
    r = tax_engine(comp, assets, tx, ops, 2027)
    pm = [x for x in r["rows"][2026] if x["block"] == "PM15"][0]
    check("Normal dep: 9,00,000 x 15% + 2,00,000 x 7.5%", pm["dep_full"] + pm["dep_half"], 150000)
    check("Additional dep < 180 days: 10% now", pm["addl_cur"], 20000)
    check("Additional dep b/f claimed", pm["addl_bf"], 30000)
    check("Additional dep c/f to next year", pm["addl_cf"], 20000)
    check("Closing WDV", pm["close"], 1100000 - 150000 - 50000)
    pm2 = [x for x in r["rows"][2027] if x["block"] == "PM15"][0]
    check("Next year: balance additional dep claimed", pm2["addl_bf"], 20000)
    r = tax_engine(dict(comp, regime="S200"), assets, tx, ops, 2026)
    pm = [x for x in r["rows"][2026] if x["block"] == "PM15"][0]
    check("S.200: no additional depreciation", pm["addl_cur"] + pm["addl_bf"], 0)
    check("S.200: b/f additional dep lapses", pm["lapsed"], 30000)
    tx2 = [{"asset_id": 2, "ttype": "DISPOSAL", "tdate": "2026-06-30", "amount": 1500000, "v1": None, "v2": None}]
    r = tax_engine(comp, [assets[1]], tx2, {"PM15": {"wdv": 1000000}}, 2026)
    pm = [x for x in r["rows"][2026] if x["block"] == "PM15"][0]
    check("Negative block -> STCG u/s 74", pm["stcg"], 500000)
    tx3 = [{"asset_id": 2, "ttype": "DISPOSAL", "tdate": "2026-06-30", "amount": 400000, "v1": None, "v2": None}]
    r = tax_engine(comp, [assets[1]], tx3, {"PM15": {"wdv": 1000000}}, 2026)
    pm = [x for x in r["rows"][2026] if x["block"] == "PM15"][0]
    check("Block ceases -> STCL u/s 74", pm["stcl"], 600000)
    check("  ...no depreciation on ceased block", pm["dep_total"], 0)
    fa = mk(id=3, acq_date="2026-04-01", ptu_date="2026-04-01", cost=1000000, it_type="FUR", sch2="FUR",
            foreign_asset=1, dtaa="EXEMPTION", country="SG")
    r = tax_engine(comp, [fa], [], {}, 2026)
    check("DTAA-exempt PE asset: depreciation tracked separately", r["dtaa"][2026][0]["dep"], 100000)

    print("Tax computation") if verbose else None
    check("Normal tax 25% + cess on Rs.50 lakh", normal_tax(5000000, "NORMAL", True, 2026)["total"], 1300000)
    t = normal_tax(10100000, "NORMAL", True, 2026)
    check("Marginal relief at Rs.1.01 crore", t["tax"] + t["surcharge"], 2500000 + 100000)
    check("S.200 effective 25.168%", normal_tax(10000000, "S200", True, 2026)["total"], 2516800)
    check("MAT 14% from TY 2026-27 (Rs.50 lakh)", mat_tax(5000000, 2026)["total"], 5000000 * 0.14 * 1.04)
    check("MAT 15% for FY 2025-26", mat_tax(5000000, 2025)["total"], 5000000 * 0.15 * 1.04)
    c2 = dict(comp, base_fy=2026, bf_unabs=500000, bf_unabs_addl=0)
    res = tax_computation(c2, {}, {"rows": {2026: []}, "dtaa": {2026: []}},
                          {2026: {"pgbp": 300000, "other": 100000, "book_pbdt": 0, "mat_adj": 0}}, 2026)
    check("Unabsorbed dep set off against total income", res[2026]["unabs_set"], 400000)
    check("Unabsorbed dep carried forward", res[2026]["unabs_close"], 100000)
    res = tax_computation(dict(comp, base_fy=2025), {2025: [{"dep_total": 0, "gain": 0}]},
                          {"rows": {2025: []}, "dtaa": {2025: []}},
                          {2025: {"pgbp": 0, "other": 0, "book_pbdt": 1000000, "mat_adj": 0}}, 2025)
    check("FY 2025-26: MAT credit generated", res[2025]["credit_gen"], 156000)
    res = tax_computation(comp, {2026: [{"dep_total": 0, "gain": 0}]}, {"rows": {2026: []}, "dtaa": {2026: []}},
                          {2026: {"pgbp": 0, "other": 0, "book_pbdt": 1000000, "mat_adj": 0}}, 2026)
    check("TY 2026-27: MAT final - no credit generated", res[2026]["credit_gen"], 0)
    check("TY 2026-27: MAT payable", res[2026]["tax_payable"], 145600)

    print("Database, demo companies and .xls export") if verbose else None
    tmp = tempfile.mkdtemp()
    db = DB(os.path.join(tmp, "t.db"))
    ids = load_demo(db)
    for cid in ids:
        for fy in (2026, 2027):
            rep = build_report(db, cid, fy)
            p = os.path.join(tmp, "out_%d_%d.xls" % (cid, fy))
            export_xls(rep, p)
            with open(p, "rb") as f:
                head = f.read(8)
            truth("XLS written (%s, %s) - OLE2 signature, %d bytes" % (rep["company"]["name"][:22], fy_label(fy),
                                                                      os.path.getsize(p)),
                  head == b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1")
            book_close = sum(b["close_nbv"] for b in rep["book_rows"])
            book_open_plus = sum(b["open_nbv"] + b["addition"] - b["dep_total"] - (b["open_nbv"] + b["addition"]
                                 - b["dep_total"] if b["disp_date"] else 0) for b in rep["book_rows"])
            check("Book roll-forward ties (%s %s)" % (rep["company"]["name"][:12], fy_label(fy)), book_close,
                  book_open_plus, 1.0)
            for t in rep["tax_rows"]:
                if not (t["stcg"] or t["stcl"]):
                    if abs(t["value"] - t["dep_total"] - t["close"]) > 1:
                        failures.append("block tie %s" % t["block"])
    try:
        import xlrd  # optional, only used if installed
        bk = xlrd.open_workbook(p)
        truth("xlrd reads 2 sheets: %s" % bk.sheet_names(),
              bk.sheet_names() == ["Income-tax Act 2025", "Companies Act 2013"])
    except ImportError:
        pass
    db.con.close()
    print("\n%s - %d failure(s)" % ("ALL TESTS PASSED" if not failures else "TESTS FAILED", len(failures)))
    for f in failures:
        print("   FAILED:", f)
    return not failures


# =============================================================================
# 12. ENTRY POINT
# =============================================================================

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    db_path = default_db_path()
    if "--db" in argv:
        i = argv.index("--db")
        db_path = argv[i + 1]
        del argv[i:i + 2]
    if argv and argv[0] == "--selftest":
        return 0 if run_selftest() else 1
    if argv and argv[0] == "--demo":
        load_demo(DB(db_path))
        print("Demo companies loaded into", db_path)
        return 0
    if argv and argv[0] == "--export":
        db = DB(db_path)
        c = db.company_by_name(argv[1])
        if not c:
            print("Company not found:", argv[1])
            return 2
        rep = build_report(db, c["id"], int(argv[2]))
        print("Saved", export_xls(rep, argv[3]))
        return 0
    if tk is None:
        print("tkinter is not available - run with --selftest or --export")
        return 1
    root = tk.Tk()
    db = DB(db_path)
    if not db.companies():
        load_demo(db)
    try:
        App(root, db)
    except Exception:
        messagebox.showerror(APP_NAME, traceback.format_exc())
        raise
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
