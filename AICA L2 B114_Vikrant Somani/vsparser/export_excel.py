"""Excel export (openpyxl): Invoices, Line Items, Bank Transactions, Exceptions, Audit, Reconciliation."""
import datetime as dt
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HDR_FILL = PatternFill("solid", fgColor="1F4E78")
LEVEL_FILL = {"error": "F8CBAD", "warn": "FFE699", "info": "DDEBF7"}

from . import bank_parsers


def split_text(text, widths, keep_words=False):
    """Cut text into len(widths) pieces of at most widths[i] characters; the LAST piece takes all that is left,
    so nothing is lost. keep_words=True moves a cut back to the previous space instead of splitting a word."""
    text = " ".join(str(text or "").split())
    out = []
    for i, w in enumerate(widths):
        if i == len(widths) - 1 or len(text) <= w:
            out.append(text if i == len(widths) - 1 else text)
            text = ""
            out += [""] * (len(widths) - len(out))
            break
        cut = w
        if keep_words and text[w] != " ":
            sp = text.rfind(" ", 0, w)
            if sp > 0:
                cut = sp
        out.append(text[:cut].strip())
        text = text[cut:].strip()
    return out[:len(widths)]


def _sheet(wb, title, headers, rows, money_cols=(), total_cols=(), split_col=None, split=None):
    if split_col is not None and split and split.get("widths"):
        wd = split["widths"]
        k = len(wd)
        cols_ = [split_col] if isinstance(split_col, int) else list(split_col)
        for sc in sorted(cols_, reverse=True):          # last first, so earlier indexes stay valid
            headers = headers[:sc] + [f"{headers[sc]} {n + 1}" for n in range(k)] + headers[sc + 1:]
            rows = [list(r[:sc]) + split_text(r[sc], wd, split.get("keep_words")) + list(r[sc + 1:]) for r in rows]
            sh = lambda cols, sc=sc: tuple(c if c <= sc + 1 else c + k - 1 for c in cols)
            money_cols, total_cols = sh(money_cols), sh(total_cols)
    ws = wb.create_sheet(title)
    ws.append(headers)
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), HDR_FILL
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for r in rows:
        ws.append(r)
    n = len(rows)
    for ci in money_cols:
        for row in ws.iter_rows(min_row=2, max_row=n + 1, min_col=ci, max_col=ci):
            row[0].number_format = "#,##0.00"
    if total_cols and n:
        ws.append(["Total"] + [""] * (len(headers) - 1))
        for ci in total_cols:
            L = get_column_letter(ci)
            ws.cell(row=n + 2, column=ci, value=f"=SUM({L}2:{L}{n + 1})").number_format = "#,##0.00"
        for c in ws[n + 2]:
            c.font = Font(bold=True)
    for i, h in enumerate(headers, 1):
        width = max([len(str(h))] + [len(str(r[i - 1])) for r in rows[:200] if i - 1 < len(r)]) + 2
        ws.column_dimensions[get_column_letter(i)].width = min(max(width, 10), 60)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(n + 1, 2)}"
    return ws


# ---- GSTR-2B style sheets (layout of the portal's B2B sheet; filing/ITC columns cannot be known from an invoice, so left blank)
B2B_HEAD = ["GSTIN of supplier", "Trade/Legal name", "Invoice number", "Invoice type", "Invoice Date", "Invoice Value(\u20b9)",
            "Place of supply", "Supply Attract Reverse Charge", "Rate(%)", "Taxable Value (\u20b9)", "Integrated Tax(\u20b9)",
            "Central Tax(\u20b9)", "State/UT Tax(\u20b9)", "Cess(\u20b9)", "GSTR-1/IFF/GSTR-5 Period",
            "GSTR-1/IFF/GSTR-5 Filing Date", "ITC Availability", "Reason", "Applicable % of Tax Rate", "Source", "IRN", "IRN Date"]


def _ddmmyyyy(v):
    try:
        return dt.datetime.strptime(str(v)[:10], "%Y-%m-%d").strftime("%d-%m-%Y")
    except Exception:
        return v or ""


def _pos_text(x):
    from .gst import state_name
    code = str(x.get("place_of_supply") or "")[:2]
    n = state_name(code)
    return f"{code}-{n}" if n else code


def _taxes(taxable, rate, inter):
    t = round(taxable * rate / 100, 2)
    return (t, 0.0, 0.0) if inter else (0.0, round(t / 2, 2), round(t - round(t / 2, 2), 2))


def _inv_rate(x):
    base = x.get("taxable_value") or 0
    tax = (x.get("cgst") or 0) + (x.get("sgst") or 0) + (x.get("igst") or 0)
    return round(tax / base * 100, 2) if base else 0.0


def _rate_groups(x):
    """[(rate, taxable)] - from the line items when they cover the invoice, else one group for the whole invoice."""
    groups = {}
    for ln in x.get("lines") or []:
        r = ln.get("gst_rate")
        r = float(r) if r is not None else _inv_rate(x)
        groups[r] = round(groups.get(r, 0) + (ln.get("taxable") or 0), 2)
    base = x.get("taxable_value") or 0
    if not groups or abs(sum(groups.values()) - base) > 1:
        return [(_inv_rate(x), base)]
    return sorted(groups.items())


_CANON = [
    ("serial", "Sr. No.", re.compile(r"^(?:sr|s|sl)\.?\s*(?:no|num)?\.?$|^s\.?\s*no|^sl\.?\s*no|^sr\.?\s*no|^serial", re.I)),
    ("hsn", "HSN/SAC", re.compile(r"hsn|^sac\b", re.I)),
    ("qty", "Qty", re.compile(r"^qty|^quantity|^qnty|^nos\b|^pcs\b", re.I)),
    ("uom", "UOM", re.compile(r"^uom$|^unit$|^units?\s*of", re.I)),
    ("rate", "Rate / Unit price", re.compile(r"^(?:unit\s*)?(?:rate|price)\b(?!.*%)", re.I)),
    ("taxable", "Taxable Value", re.compile(r"taxable|assessable", re.I)),
    ("gstpct", "GST %", re.compile(r"^(?:i|c|s)?gst\s*%|^tax\s*%|^gst\s*rate", re.I)),
]


def _printed_rows(inv, split):
    """One sheet with EVERY column printed in the invoices' item tables, whatever each supplier calls it.
    Common columns with different names (Qty / Quantity, HSN / HSN Code ...) share one column; every other printed
    column keeps its own printed heading. Invoices without a readable table fall back to the standard line fields."""
    heads, keys = [], {}
    norm = lambda h: re.sub(r"[^a-z0-9%]", "", h.lower())

    def key_of(h, is_desc):
        if is_desc:
            return "desc", "Description"
        for k, label, rx in _CANON:
            if rx.search(h.strip()):
                return k, label
        return "raw:" + norm(h), h

    prepared = []
    for d in inv:
        x = d["data"]
        t = x.get("raw_table")
        if t:
            hh, rr, dh = t["headers"], t["rows"], t.get("desc_header", "")
        else:
            hh = ["Description", "HSN/SAC", "Qty", "Rate", "Taxable Value", "GST %"]
            rr = [[ln.get("desc"), ln.get("hsn"), ln.get("qty"), ln.get("rate"), ln.get("taxable"), ln.get("gst_rate")]
                  for ln in (x.get("lines") or [])]
            dh = "Description"
        cmap, used = [], set()
        for h in hh:
            k, label = key_of(h, bool(dh) and h == dh)
            while k in used:                         # two printed columns of one kind in the same invoice stay separate
                k, label = k + "+", label + " (2)"
            used.add(k)
            if k not in keys:
                keys[k] = len(heads)
                heads.append(label)
            cmap.append(keys[k])
        prepared.append((d, x, cmap, rr))
    rows = []
    for d, x, cmap, rr in prepared:
        for n, r in enumerate(rr, 1):
            vals = [""] * len(heads)
            for ci, v in zip(cmap, r):
                vals[ci] = v
            rows.append([d["name"], x.get("invoice_no"), x.get("supplier_name"), n] + vals)
    dk = [keys["desc"]] if "desc" in keys else []
    return ["File", "Invoice No", "Supplier", "Line no."] + heads, rows, dk


def _b2b_rows(inv):
    rows = []
    for d in inv:
        x = d["data"]
        inter = (x.get("igst") or 0) > 0
        grp = _rate_groups(x)
        for rate, taxable in grp:
            if len(grp) == 1:
                ig, cg, sg = x.get("igst") or 0, x.get("cgst") or 0, x.get("sgst") or 0
            else:
                ig, cg, sg = _taxes(taxable, rate, inter)
            rows.append([x.get("supplier_gstin"), x.get("supplier_name"), x.get("invoice_no"), "Regular",
                         _ddmmyyyy(x.get("invoice_date")), x.get("total"), _pos_text(x), "No", rate, taxable, ig, cg, sg,
                         x.get("cess") or 0, "", "", "", "", "", "", x.get("irn") or "", "", d["name"],
                         "Approved" if d["approved"] else d["status"]])
    return rows


def _b2b_line_rows(inv):
    rows = []
    for d in inv:
        x = d["data"]
        inter = (x.get("igst") or 0) > 0
        lines = x.get("lines") or []
        grp = _rate_groups(x)
        use_lines = lines and abs(sum((ln.get("taxable") or 0) for ln in lines) - (x.get("taxable_value") or 0)) <= 1
        if not use_lines:
            lines = [{"desc": "(line items could not be read - invoice total shown)", "hsn": "", "qty": None, "rate": None,
                      "taxable": x.get("taxable_value"), "gst_rate": grp[0][0]}]
        for n, ln in enumerate(lines, 1):
            r = ln.get("gst_rate")
            r = float(r) if r is not None else _inv_rate(x)
            tx = ln.get("taxable") or 0
            ig, cg, sg = _taxes(tx, r, inter)
            rows.append([x.get("supplier_gstin"), x.get("supplier_name"), x.get("invoice_no"), "Regular",
                         _ddmmyyyy(x.get("invoice_date")), x.get("total"), _pos_text(x), "No", n, ln.get("desc"), ln.get("hsn"),
                         ln.get("qty"), ln.get("rate"), r, tx, ig, cg, sg, 0, d["name"],
                         "Approved" if d["approved"] else d["status"]])
    return rows


def export_excel(path, docs, audit=(), recon=None, client_name="", new_ledgers=(), split=None):
    wb = Workbook()
    wb.remove(wb.active)
    inv = [d for d in docs if d["kind"] == "invoice"]
    bank = [d for d in docs if d["kind"] == "bank"]
    rows = []
    for d in inv:
        x = d["data"]
        rows.append([d["name"], x.get("invoice_date"), x.get("invoice_no"), x.get("supplier_name"), x.get("supplier_gstin"),
                     x.get("buyer_gstin"), x.get("place_of_supply"), x.get("taxable_value"), x.get("cgst"), x.get("sgst"),
                     x.get("igst"), x.get("cess"), x.get("round_off"), x.get("total"), x.get("party_ledger"),
                     x.get("purchase_ledger"), "Approved" if d["approved"] else d["status"]])
    _sheet(wb, "Invoices", ["File", "Date", "Invoice No", "Supplier", "Supplier GSTIN", "Buyer GSTIN", "POS", "Taxable",
                            "CGST", "SGST", "IGST", "Cess", "Round off", "Total", "Tally party ledger",
                            "Purchase ledger", "Status"], rows, money_cols=range(8, 15), total_cols=range(8, 15))
    rows = []
    for d in inv:
        for ln in d["data"].get("lines") or []:
            rows.append([d["name"], d["data"].get("invoice_no"), ln.get("desc"), ln.get("hsn"), ln.get("qty"),
                         ln.get("rate"), ln.get("taxable"), ln.get("gst_rate")])
    _sheet(wb, "Line Items", ["File", "Invoice No", "Description", "HSN/SAC", "Qty", "Rate", "Taxable", "GST %"],
           rows, money_cols=(6, 7), split_col=2 if (split and split.get("items")) else None, split=split)
    if inv:
        ph, pr, dk = _printed_rows(inv, split)
        _sheet(wb, "Invoice Items (as printed)", ph, pr,
               split_col=[4 + i for i in dk] if (split and split.get("items") and dk) else None, split=split)
        _sheet(wb, "GSTR-2B Invoice-wise", B2B_HEAD + ["File", "Status"], _b2b_rows(inv), money_cols=(6, 10, 11, 12, 13, 14))
        _sheet(wb, "GSTR-2B Line-wise",
               ["GSTIN of supplier", "Trade/Legal name", "Invoice number", "Invoice type", "Invoice Date", "Invoice Value(\u20b9)",
                "Place of supply", "Supply Attract Reverse Charge", "Line no.", "Item description", "HSN/SAC", "Qty", "Unit rate",
                "Rate(%)", "Taxable Value (\u20b9)", "Integrated Tax(\u20b9)", "Central Tax(\u20b9)", "State/UT Tax(\u20b9)",
                "Cess(\u20b9)", "File", "Status"], _b2b_line_rows(inv), money_cols=(6, 13, 15, 16, 17, 18, 19),
               split_col=9 if (split and split.get("items")) else None, split=split)
    rows = []
    take_refs = bool(split and split.get("refs"))
    for d in bank:
        x = d["data"]
        for t in x.get("txns", []):
            narr, rtype, rno = bank_parsers.find_refs(t.get("narration"), t.get("ref"))
            rows.append([d["name"], x.get("bank"), x.get("account_no"), t.get("date"), narr if take_refs else t.get("narration"),
                         rtype, rno if take_refs else (t.get("ref") or rno),
                         t.get("debit") or None, t.get("credit") or None, t.get("balance"), t.get("vtype"),
                         t.get("ledger")])
    _sheet(wb, "Bank Transactions", ["File", "Bank", "Account", "Date", "Narration", "Ref type", "Ref no (Cheque / UTR / IMPS / UPI)",
                                     "Debit", "Credit", "Balance", "Voucher type", "Tally ledger"], rows,
           money_cols=(8, 9, 10), total_cols=(8, 9),
           split_col=4 if (split and split.get("bank")) else None, split=split)
    rows = []
    for d in docs:
        for i in d["issues"]:
            rows.append([d["name"], d["kind"], i["level"].upper(), i["field"], i["msg"]])
    rows.sort(key=lambda r: {"ERROR": 0, "WARN": 1, "INFO": 2}.get(r[2], 3))
    ws = _sheet(wb, "Exceptions", ["File", "Type", "Level", "Field", "Issue"], rows)
    for row in ws.iter_rows(min_row=2, max_row=len(rows) + 1):
        f = LEVEL_FILL.get(str(row[2].value).lower())
        if f:
            row[2].fill = PatternFill("solid", fgColor=f)
    if new_ledgers:
        _sheet(wb, "Ledgers to create", ["Ledger name", "Note"],
               [[n, "Not in the Tally ledger list - will be created when you export Tally XML / post to Tally"] for n in new_ledgers])
    if recon:
        _sheet(wb, "GSTR-2B Recon",
               ["Supplier GSTIN", "Supplier", "Invoice No (books)", "Date", "Taxable (books)", "Tax (books)",
                "Total (books)", "Invoice No (2B)", "Taxable (2B)", "Tax (2B)", "Tax diff", "Status", "Action"],
               [[r["gstin"], r["supplier"], r["inv_no"], r["date"], r["books_taxable"], r["books_tax"], r["books_total"],
                 r["b2b_inv_no"], r["b2b_taxable"], r["b2b_tax"], r["diff_tax"], r["status"], r["action"]] for r in recon],
               money_cols=(5, 6, 7, 9, 10, 11))
    if audit:
        _sheet(wb, "Audit Log", ["Time", "Action", "Detail"],
               [[dt.datetime.fromtimestamp(a["ts"]).strftime("%Y-%m-%d %H:%M:%S"), a["action"], a["detail"]] for a in audit])
    ws = wb.create_sheet("About", 0)
    ws.append(["VS Invoice & Bank Parser export"])
    ws.append(["Client", client_name])
    ws.append(["Generated", dt.datetime.now().strftime("%Y-%m-%d %H:%M")])
    ws.append(["Invoices", len(inv)])
    ws.append(["Bank statements", len(bank)])
    ws["A1"].font = Font(bold=True, size=14)
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 36
    wb.save(path)
    return path
