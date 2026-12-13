"""
GSTR-2B reader: portal JSON or portal Excel (.xlsx). No AI.
Returns (meta, docs). Each doc:
  kind: "INV" (B2B invoice) | "CN" (supplier credit note) | "DN" (supplier debit note)
  gstin, name, number, date (datetime.date), value, pos, rcm (bool), itc (bool),
  items: [{rate, txval, igst, cgst, sgst, cess}], source
"""
import json
import re
from datetime import datetime, date


def _f(x):
    if x is None or x == "":
        return 0.0
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).replace(",", "").replace("₹", "").strip()
    try:
        return float(s)
    except ValueError:
        return 0.0


def _date(x):
    if isinstance(x, datetime):
        return x.date()
    if isinstance(x, date):
        return x
    s = str(x or "").strip()
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%Y-%m-%d", "%d-%b-%Y", "%d-%b-%y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def _yes(x, default=False):
    s = str(x or "").strip().upper()
    if not s:
        return default
    return s in ("Y", "YES", "TRUE")


# ---------------- JSON ----------------
def _find_key(obj, key):
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            r = _find_key(v, key)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find_key(v, key)
            if r is not None:
                return r
    return None


def _items(lst):
    out = []
    for it in lst or []:
        it = it.get("itm_det", it)  # some versions nest
        out.append({"rate": _f(it.get("rt")), "txval": _f(it.get("txval")), "igst": _f(it.get("igst")),
                    "cgst": _f(it.get("cgst")), "sgst": _f(it.get("sgst")), "cess": _f(it.get("cess"))})
    return out


def read_json(path):
    with open(path, encoding="utf-8-sig") as fh:
        j = json.load(fh)
    meta = {"gstin": _find_key(j, "gstin") or "", "period": _find_key(j, "rtnprd") or ""}
    docdata = _find_key(j, "docdata") or j
    docs = []
    for sup in (docdata.get("b2b") or []):
        for inv in sup.get("inv", []):
            docs.append({"kind": "INV", "gstin": sup.get("ctin", "").upper(), "name": sup.get("trdnm", ""),
                         "number": str(inv.get("inum", "")).strip(), "date": _date(inv.get("dt")),
                         "value": _f(inv.get("val")), "pos": str(inv.get("pos", "")),
                         "rcm": _yes(inv.get("rev")), "itc": _yes(inv.get("itcavl"), True),
                         "items": _items(inv.get("items")), "source": "B2B", "period": sup.get("supprd", "")})
    for sup in (docdata.get("cdnr") or []):
        for nt in sup.get("nt", []):
            typ = str(nt.get("typ", "C")).upper()
            docs.append({"kind": "CN" if typ.startswith("C") else "DN", "gstin": sup.get("ctin", "").upper(),
                         "name": sup.get("trdnm", ""), "number": str(nt.get("ntnum", "")).strip(),
                         "date": _date(nt.get("dt")), "value": abs(_f(nt.get("val"))), "pos": str(nt.get("pos", "")),
                         "rcm": _yes(nt.get("rev")), "itc": _yes(nt.get("itcavl"), True),
                         "items": [{k: abs(v) for k, v in i.items()} for i in _items(nt.get("items"))],
                         "source": "CDNR", "period": sup.get("supprd", "")})
    meta["skipped_sections"] = [k for k in ("b2ba", "cdnra", "isd", "isda", "impg", "impgsez", "ecom", "ecoma")
                                if docdata.get(k)]
    return meta, docs


# ---------------- Excel ----------------
def _norm(s):
    return re.sub(r"[^a-z0-9%/]", "", str(s or "").lower())


COLMAP = {  # our key: list of header keywords (normalised, 'startswith' match)
    "gstin": ["gstinofsupplier"],
    "name": ["trade/legalname", "tradename", "legalname"],
    "number": ["invoicenumber", "notenumber", "debit/creditnotenumber"],
    "type": ["notetype"],
    "date": ["invoicedate", "notedate"],
    "value": ["invoicevalue", "notevalue"],
    "pos": ["placeofsupply"],
    "rcm": ["supplyattractreversecharge"],
    "rate": ["rate%", "rate"],
    "txval": ["taxablevalue"],
    "igst": ["integratedtax"],
    "cgst": ["centraltax"],
    "sgst": ["state/uttax", "statetax"],
    "cess": ["cess"],
    "itc": ["itcavailability"],
    "period": ["gstr1/iff/gstr5period", "gstr1/iffperiod"],
}


def _sheet_rows(ws):
    rows = list(ws.iter_rows(values_only=True))
    hdr_i = None
    for i, r in enumerate(rows[:20]):
        if any(_norm(c).startswith("gstinofsupplier") for c in r if c):
            hdr_i = i
            break
    if hdr_i is None:
        return []
    main = rows[hdr_i]
    sub = rows[hdr_i + 1] if hdr_i + 1 < len(rows) else ()
    is_sub = any(_norm(c).startswith(("integratedtax", "invoicenumber", "notenumber", "centraltax")) for c in sub if c)
    width = max(len(main), len(sub) if is_sub else 0)
    heads = []
    for c in range(width):
        s = _norm(sub[c]) if is_sub and c < len(sub) and sub[c] else ""
        m = _norm(main[c]) if c < len(main) and main[c] else ""
        heads.append(s or m)
    col = {}
    for key, kws in COLMAP.items():
        for c, h in enumerate(heads):
            if h and any(h.startswith(k) for k in kws) and c not in col.values():
                col[key] = c
                break
    data = []
    for r in rows[hdr_i + (2 if is_sub else 1):]:
        if "gstin" not in col or not r or col["gstin"] >= len(r) or not r[col["gstin"]]:
            continue
        g = str(r[col["gstin"]]).strip().upper()
        if not re.match(r"^[0-9]{2}[A-Z0-9]{13}$", g):
            continue
        data.append({k: (r[c] if c < len(r) else None) for k, c in col.items()})
    return data


def read_excel(path):
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    meta = {"gstin": "", "period": ""}
    # GSTIN of taxpayer / period from first sheets' top rows
    for ws in wb.worksheets[:3]:
        for r in ws.iter_rows(min_row=1, max_row=12, values_only=True):
            cells = [c for c in r if c not in (None, "")]
            for i, c in enumerate(cells[:-1]):
                n = _norm(c)
                if n.startswith("gstin") and not meta["gstin"]:
                    meta["gstin"] = str(cells[i + 1]).strip().upper()
                if (n.startswith("taxperiod") or n.startswith("returnperiod")) and not meta["period"]:
                    meta["period"] = str(cells[i + 1]).strip()
    docs = {}
    order = []
    names = {ws.title.strip().upper(): ws for ws in wb.worksheets}
    for sheet, src in (("B2B", "B2B"), ("B2B-CDNR", "CDNR")):
        ws = names.get(sheet)
        if ws is None:
            continue
        for r in _sheet_rows(ws):
            g = str(r["gstin"]).strip().upper()
            num = str(r.get("number") or "").strip()
            if src == "CDNR":
                t = str(r.get("type") or "Credit Note").upper()
                kind = "DN" if t.startswith("D") else "CN"
            else:
                kind = "INV"
            key = (kind, g, num)
            if key not in docs:
                docs[key] = {"kind": kind, "gstin": g, "name": str(r.get("name") or "").strip(), "number": num,
                             "date": _date(r.get("date")), "value": abs(_f(r.get("value"))),
                             "pos": str(r.get("pos") or ""), "rcm": _yes(r.get("rcm")),
                             "itc": _yes(r.get("itc"), True), "items": [], "source": src,
                             "period": str(r.get("period") or "")}
                order.append(key)
            docs[key]["items"].append({k: abs(_f(r.get(k))) for k in ("rate", "txval", "igst", "cgst", "sgst", "cess")})
    meta["skipped_sections"] = [n for n in ("B2BA", "B2B-CDNRA", "ISD", "IMPG", "IMPGSEZ")
                                if n in names and _sheet_rows(names[n])]
    return meta, [docs[k] for k in order]


def read_2a_xls(path):
    """Reconciliation-software export of GSTR-2A (.xls): sheets 'invoice' and 'note'. Multi-rate invoice =
    several lines with the same Invoice No; invoice value only on the first line."""
    import xlrd
    wb = xlrd.open_workbook(path)
    head = wb.sheet_by_index(0).cell_value(0, 0) if wb.nsheets else ""
    m = re.search(r"\(([0-9]{2}[A-Z0-9]{13})\)", str(head))
    meta = {"gstin": m.group(1) if m else "", "period": "", "skipped_sections": []}
    docs, order = {}, []
    for sh_name, kind_default in (("invoice", "INV"), ("note", "CN")):
        if sh_name not in wb.sheet_names():
            continue
        sh = wb.sheet_by_name(sh_name)
        hdr_i = next((i for i in range(min(sh.nrows, 10)) if str(sh.cell_value(i, 0)).strip().lower() == "sno"), None)
        if hdr_i is None:
            continue
        h = {_norm(c): i for i, c in enumerate(sh.row_values(hdr_i)) if c}
        g = lambda row, k: row[h[k]] if k in h else ""
        for r in range(hdr_i + 1, sh.nrows):
            row = sh.row_values(r)
            gstin = str(g(row, "gstin")).strip().upper()
            if not re.match(r"^[0-9]{2}[A-Z0-9]{13}$", gstin):
                continue
            if kind_default == "INV":
                kind, num, dt, val = "INV", str(g(row, "invoiceno")).strip(), g(row, "invoicedate"), g(row, "invoicevalue")
            else:
                t = str(g(row, "notetype")).upper()
                kind = "DN" if t.startswith("D") else "CN"
                num, dt, val = str(g(row, "noteno")).strip(), g(row, "notedate"), g(row, "notevalue")
            key = (kind, gstin, num)
            if key not in docs:
                docs[key] = {"kind": kind, "gstin": gstin, "name": str(g(row, "suppliername")).strip(),
                             "number": num, "date": _date(dt), "value": abs(_f(val)), "pos": str(g(row, "pos")),
                             "rcm": _yes(g(row, "rc")),
                             "itc": str(g(row, "3bstatus")).strip().lower() == "filed",
                             "items": [], "source": "2A", "period": str(g(row, "getinperiod"))}
                order.append(key)
            elif not docs[key]["value"] and _f(val):
                docs[key]["value"] = abs(_f(val))
            docs[key]["items"].append({"rate": _f(g(row, "rate")), "txval": abs(_f(g(row, "taxablevalue"))),
                                       "igst": abs(_f(g(row, "igst"))), "cgst": abs(_f(g(row, "cgst"))),
                                       "sgst": abs(_f(g(row, "sgst"))), "cess": abs(_f(g(row, "cess")))})
    return meta, [docs[k] for k in order]


def read_2b(path):
    p = path.lower()
    if p.endswith(".xls"):
        return read_2a_xls(path)
    if p.endswith(".json"):
        return read_json(path)
    if p.endswith((".xlsx", ".xlsm")):
        return read_excel(path)
    raise ValueError("Only GSTR-2B/2A .json, .xlsx or .xls files are supported")
