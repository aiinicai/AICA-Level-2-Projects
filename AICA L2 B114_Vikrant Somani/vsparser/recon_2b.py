"""GSTR-2B reconciliation: books (approved invoices) vs GSTR-2B (JSON from portal or Excel)."""
import json
import re

from .utils import norm_inv, parse_amount, parse_date, name_similarity, r2

TOL = 1.0


def load_2b(path):
    if path.lower().endswith(".json"):
        return _from_json(path)
    return _from_excel(path)


def _from_json(path):
    with open(path, encoding="utf-8") as f:
        j = json.load(f)
    data = j.get("data", j)
    period = data.get("rtnprd", "")
    docs = data.get("docdata", data)
    rows = []
    for sup in docs.get("b2b", []):
        for inv in sup.get("inv", []):
            items = inv.get("items") or []
            f = lambda k: float(inv.get(k) or 0) if not items else sum(float(i.get(k) or 0) for i in items)
            tx = f("txval")
            rows.append({"ctin": sup.get("ctin", ""), "trade_name": sup.get("trdnm", ""), "inv_no": inv.get("inum", ""),
                         "inv_date": parse_date(inv.get("dt")), "taxable": tx, "igst": f("igst"), "cgst": f("cgst"),
                         "sgst": f("sgst"), "cess": f("cess"), "total": float(inv.get("val") or 0),
                         "itc": inv.get("itcavl", ""), "period": period})
    for sup in docs.get("cdnr", []):
        for nt in sup.get("nt", []):
            sign = -1 if (nt.get("typ") or nt.get("ntty") or "C").upper().startswith("C") else 1
            items = nt.get("items") or []
            f = lambda k: float(nt.get(k) or 0) if not items else sum(float(i.get(k) or 0) for i in items)
            rows.append({"ctin": sup.get("ctin", ""), "trade_name": sup.get("trdnm", ""),
                         "inv_no": "CN:" + str(nt.get("ntnum", "")), "inv_date": parse_date(nt.get("dt")),
                         "taxable": sign * f("txval"), "igst": sign * f("igst"), "cgst": sign * f("cgst"),
                         "sgst": sign * f("sgst"), "cess": sign * f("cess"), "total": sign * float(nt.get("val") or 0),
                         "itc": nt.get("itcavl", ""), "period": period})
    return rows


def _from_excel(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    rows = []
    for ws in wb.worksheets:
        grid = [["" if c is None else str(c).strip() for c in r] for r in ws.iter_rows(values_only=True)]
        hi = next((i for i, r in enumerate(grid) if any(re.search(r"gstin\s*of\s*supplier|supplier\s*gstin|^gstin$", c, re.I) for c in r)), None)
        if hi is None:
            continue
        # portal sheets sometimes have a 2-row header; merge next row into headers when it has text
        hdr = [c.lower() for c in grid[hi]]
        nxt = [c.lower() for c in grid[hi + 1]] if hi + 1 < len(grid) else []
        if nxt and sum(1 for c in nxt if re.search(r"[a-z]", c)) >= 3 and not any(parse_date(c) for c in nxt):
            hdr = [(a + " " + b).strip() for a, b in zip(hdr, nxt + [""] * (len(hdr) - len(nxt)))]
            start = hi + 2
        else:
            start = hi + 1

        def col(*pats):
            for i, h in enumerate(hdr):
                if all(re.search(p, h) for p in pats):
                    return i
        c = {"ctin": col(r"gstin"), "name": col(r"trade|legal|name"), "no": col(r"invoice\s*(number|no)|note\s*(number|no)") or col(r"invoice|number"),
             "date": col(r"date"), "val": col(r"invoice\s*value|note\s*value|value"),
             "tx": col(r"taxable"), "ig": col(r"integrated"), "cg": col(r"central"), "sg": col(r"state"), "ce": col(r"cess")}
        if c["ctin"] is None or c["no"] is None:
            continue
        g = lambda r, k: r[c[k]] if c[k] is not None and c[k] < len(r) else ""
        for r in grid[start:]:
            if not re.fullmatch(r"\d{2}[A-Z0-9]{13}", g(r, "ctin").upper()):
                continue
            rows.append({"ctin": g(r, "ctin").upper(), "trade_name": g(r, "name"), "inv_no": g(r, "no"),
                         "inv_date": parse_date(g(r, "date")), "taxable": parse_amount(g(r, "tx")) or 0,
                         "igst": parse_amount(g(r, "ig")) or 0, "cgst": parse_amount(g(r, "cg")) or 0,
                         "sgst": parse_amount(g(r, "sg")) or 0, "cess": parse_amount(g(r, "ce")) or 0,
                         "total": parse_amount(g(r, "val")) or 0, "itc": "", "period": ""})
        if rows:
            break
    return rows


def reconcile(books, b2b):
    """books: list of invoice dicts (approved). b2b: rows. -> list of result rows."""
    idx = {}
    for r in b2b:
        idx.setdefault((r["ctin"], norm_inv(r["inv_no"])), []).append(r)
    used, out = set(), []
    for inv in books:
        key = ((inv.get("supplier_gstin") or "").upper(), norm_inv(inv.get("invoice_no")))
        cand = [r for r in idx.get(key, []) if id(r) not in used]
        how = "Matched"
        if not cand:   # same supplier, same total, near date -> invoice number typed differently
            cand = [r for r in b2b if r["ctin"] == key[0] and id(r) not in used
                    and abs(r["total"] - float(inv.get("total") or 0)) <= TOL]
            how = "Invoice no. differs"
        base = {"gstin": key[0], "supplier": inv.get("supplier_name"), "inv_no": inv.get("invoice_no"),
                "date": inv.get("invoice_date"), "books_taxable": inv.get("taxable_value"),
                "books_tax": r2(sum(float(inv.get(k) or 0) for k in ("cgst", "sgst", "igst", "cess"))),
                "books_total": inv.get("total")}
        if not cand:
            out.append({**base, "status": "Not in GSTR-2B", "b2b_inv_no": "", "b2b_taxable": None, "b2b_tax": None,
                        "b2b_total": None, "diff_tax": None,
                        "action": f"ITC of {base['books_tax']:,.2f} not available yet - follow up with supplier"})
            continue
        r = cand[0]
        used.add(id(r))
        b2b_tax = r2(r["igst"] + r["cgst"] + r["sgst"] + r["cess"])
        diff = r2(base["books_tax"] - b2b_tax)
        status = how
        action = ""
        if abs(diff) > TOL or abs((base["books_taxable"] or 0) - r["taxable"]) > TOL:
            status = "Value mismatch"
            action = f"Tax differs by {diff:,.2f} - verify invoice vs supplier's filing"
        elif how != "Matched":
            action = f"2B shows invoice no. '{r['inv_no']}'"
        if (r.get("itc") or "").upper() == "N":
            status = "ITC not available (2B)"
            action = "2B marks ITC as not available"
        out.append({**base, "status": status, "b2b_inv_no": r["inv_no"], "b2b_taxable": r["taxable"],
                    "b2b_tax": b2b_tax, "b2b_total": r["total"], "diff_tax": diff, "action": action})
    for r in b2b:
        if id(r) not in used:
            tax = r2(r["igst"] + r["cgst"] + r["sgst"] + r["cess"])
            out.append({"gstin": r["ctin"], "supplier": r["trade_name"], "inv_no": "", "date": r["inv_date"],
                        "books_taxable": None, "books_tax": None, "books_total": None, "status": "Not in books",
                        "b2b_inv_no": r["inv_no"], "b2b_taxable": r["taxable"], "b2b_tax": tax,
                        "b2b_total": r["total"], "diff_tax": None,
                        "action": "Booked? ITC available in 2B but invoice not entered"})
    return out
