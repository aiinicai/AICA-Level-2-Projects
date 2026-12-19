"""Builds the locked Excel reports. Every finding uses condition / criteria / cause / effect / recommendation."""
import os, datetime as dt
import core, rules, manpower
from core import pdate, num

REPORTS = [
 ("coverage", "Coverage: posted / vouched / pending (by type and by month)"),
 ("exceptions", "All exceptions (condition, criteria, cause, effect, recommendation)"),
 ("duplicates", "Possible duplicate invoices"), ("split", "Possible split invoices"),
 ("timing", "ITC 180 days and MSME payment timing (payment dates from GL)"),
 ("dates", "PO / approval dates after invoice; date sequence of documents"),
 ("rate", "Invoice rate vs last purchase rate"),
 ("vendor_gst", "Vendor GST: cancelled, name mismatch, late filers, e-invoice not enabled"),
 ("irn", "E-invoice: IRN above limit (basis GL) and IRN / QR inconsistency by vendor"),
 ("tds", "TDS expected vs booked"), ("rcm", "RCM status and follow-up"),
 ("capital", "Capital vs revenue and GL not in list"), ("advances", "Advances outstanding and ageing"),
 ("creditnotes", "Credit notes receivable (open / closed)"), ("followups", "All follow-ups (RCM, RGP, department queries, cost-saving)"),
 ("entertainment", "Entertainment / food / party without attendee list"), ("pending", "Pending documents list"),
 ("manpower", "Manpower supply reconciliation sheets"),
 ("missing", "Missing document numbers in a series (give pattern and range)"),
]

def _norm_filter(f):
    f = f or {}
    return {"from": pdate(f.get("from")), "to": pdate(f.get("to")), "vendor": (f.get("vendor") or "").strip(), "nature": (f.get("nature") or "").strip(),
            "min": num(f.get("min")) if f.get("min") not in (None, "") else None, "status": (f.get("status") or "All")}

def docs(co, f):
    f = _norm_filter(f); out = []
    for r in co.db.execute("SELECT d.*, COALESCE(v.status,'Not vouched') vstatus, COALESCE(v.nature,'') nature FROM docs d LEFT JOIN vouching v ON v.txn_id=d.txn_id ORDER BY d.date, d.txn_id"):
        x = dict(r); d = pdate(x["date"])
        if f["from"] and (not d or d < f["from"]): continue
        if f["to"] and (not d or d > f["to"]): continue
        if f["vendor"] and x["vendor"] != f["vendor"]: continue
        if f["nature"] and x["nature"] != f["nature"]: continue
        if f["min"] is not None and x["amount"] < f["min"]: continue
        if f["status"] != "All" and x["vstatus"] != f["status"]: continue
        out.append(x)
    return out

def describe(f):
    f = _norm_filter(f); p = []
    if f["from"] or f["to"]: p.append("Posting date %s to %s" % (f["from"] or "start", f["to"] or "end"))
    if f["vendor"]: p.append("Vendor: " + f["vendor"])
    if f["nature"]: p.append("Nature: " + f["nature"])
    if f["min"] is not None: p.append("Amount at least ₹%s" % core.inr(f["min"]))
    if f["status"] != "All": p.append("Status: " + f["status"])
    return "; ".join(p) or "No filter (all vouchers)"

def all_findings(co, rows):
    out = []
    for r in rows:
        if r["vstatus"] == "Not vouched": continue
        try: res = rules.analyze(co, r["txn_id"])
        except Exception: continue
        for fd in res["findings"]: out.append((r, fd))
    return out

def _frows(items, keys):
    return [(r["txn_id"], r["vendor"], r["invoice_no"], r["date"], r["amount"], r["nature"], fd["check"], fd["remark"], fd["condition"], fd["criteria"], fd["cause"], fd["effect"], fd["rec"], "")
            for r, fd in items if fd["key"] in keys]
FHEAD = ["Zoho ID", "Vendor", "Invoice no.", "Date", "Amount", "Nature", "Check", "Detail", "Condition", "Criteria", "Cause", "Effect", "Recommendation", "Auditee response"]

def build(co, keys, outfolder, extra=None, filt=None, password=None):
    rows = docs(co, filt); ids = {r["txn_id"] for r in rows}; items = None
    def F():
        nonlocal items
        if items is None: items = all_findings(co, rows)
        return items
    sheets = []
    for k in keys:
        if k == "coverage":
            t = {}
            for r in rows:
                a = t.setdefault(r["doc_type"], [0, 0, 0, 0.0, 0.0]); a[0] += 1; a[3] += r["amount"]
                if r["vstatus"] == "Completed": a[1] += 1; a[4] += r["amount"]
                if r["vstatus"] == "Pending documents": a[2] += 1
            body = [(k2, v[0], v[1], v[2], v[0] - v[1] - v[2], round(v[3], 2), round(v[4], 2)) for k2, v in sorted(t.items())]
            if body: body.append(("Total",) + tuple(round(sum(x[i] for x in body), 2) if i > 4 else sum(x[i] for x in body) for i in range(1, 7)))
            sheets.append(("Coverage by type", ["Document type", "Posted", "Vouched", "Pending (documents not received)", "Not yet vouched", "Posted value", "Vouched value"], body))
            m = {}
            for r in rows:
                a = m.setdefault((r["date"] or "")[:7], [0, 0, 0]); a[0] += 1
                if r["vstatus"] == "Completed": a[1] += 1
                if r["vstatus"] == "Pending documents": a[2] += 1
            mb = [(k2 or "No date", v[0], v[1], v[2], v[0] - v[1] - v[2]) for k2, v in sorted(m.items())]
            if mb: mb.append(("Total",) + tuple(sum(x[i] for x in mb) for i in range(1, 5)))
            sheets.append(("Coverage by month", ["Month", "Posted", "Vouched", "Pending documents", "Not yet vouched"], mb))
        elif k == "exceptions":
            sheets.append(("Exceptions", FHEAD, [x for x in _frows(F(), set(core.OBS))]))
        elif k == "duplicates":
            sheets.append(("Duplicates", ["Vendor", "Document A", "Invoice A", "Date A", "Document B", "Invoice B", "Date B", "Amount", "Why flagged"],
                [(d["vendor"], d["a"], d["inv_a"], d["date_a"], d["b"], d["inv_b"], d["date_b"], d["amount"], d["why"]) for d in co.duplicates() if d["b"] in ids or d["a"] in ids]))
        elif k == "split":
            vend = {r["vendor"] for r in rows}
            sheets.append(("Split invoices", ["Vendor", "Invoices", "Combined value", "Number", "First date"], [(s["vendor"], s["docs"], s["total"], s["n"], s["first"]) for s in co.split_invoices() if s["vendor"] in vend]))
        elif k == "timing":
            sheets.append(("ITC and MSME timing", ["Test", "Zoho ID", "Vendor", "Invoice no.", "Date", "Amount", "GST in bill", "Days", "Note"],
                [(t["test"], t["txn"], t["vendor"], t["inv"], t["date"], t["amount"], t["tax"], t["days"], t["note"]) for t in co.timing() if t["txn"] in ids]))
        elif k == "dates":
            sheets.append(("Dates", FHEAD, _frows(F(), {"po_after_inv", "po_appr_after_inv", "date_seq"})))
        elif k == "rate":
            sheets.append(("Rate vs last", ["Vendor", "Item", "Invoice no.", "Rate", "Last rate", "Last invoice", "Change %"], [(r["vendor"], r["item"], r["inv"], r["rate"], r["last"], r["last_inv"], r["pct"]) for r in co.rate_vs_last()]))
        elif k == "vendor_gst":
            sheets.append(("Vendor GST findings", FHEAD, _frows(F(), {"gstin_mismatch", "name_mismatch", "gst_cancelled", "gst_cancel_before", "late_filer", "einv_no_irn", "g_gstin", "g_status", "g_filing", "g_irn"})))
            seen = {}
            for r in rows:
                v = co.get_vouching(r["txn_id"])["data"].get("vend") or {}
                if r["vstatus"] != "Not vouched" and any(v.get(x) for x in ("status", "late", "einv", "legal", "trade")): seen[r["vendor"]] = (r["vendor"], v.get("status", ""), v.get("cancel", ""), v.get("legal", ""), v.get("trade", ""), v.get("namediff", ""), v.get("einv", ""), v.get("late", ""), r["date"])
            sheets.append(("Vendor portal results", ["Vendor", "GST status", "Cancellation date", "Legal name on portal", "Trade name on portal", "Name differs?", "E-invoice enabled", "Returns late", "As recorded on invoice dated"], list(seen.values())))
        elif k == "irn":
            thr = float(co.setting("irn_threshold")); per = {}
            for r in rows:
                if r["doc_type"] == "Bill": per.setdefault(r["vendor"], []).append(r)
            tb = []; mixed = []
            for v, lst in per.items():
                total = sum(x["amount"] for x in co.db.execute("SELECT amount FROM docs WHERE vendor=? AND doc_type='Bill'", (v,)))
                yes = no = 0
                for r in lst:
                    ir = (co.get_vouching(r["txn_id"])["data"].get("vend") or {}).get("irn_present", "")
                    yes += ir == "Yes"; no += ir == "No"
                tb.append((v, round(total, 2), "Above limit" if total > thr else "Below limit", yes, no))
                if yes and no: mixed.append((v, yes, no, "Invoices with IRN: %d; without IRN: %d" % (yes, no)))
            sheets.append(("IRN basis GL", ["Vendor", "Billing in GL ₹", "Against limit ₹%s" % core.inr(thr), "Invoices vouched with IRN", "Invoices vouched without IRN"], sorted(tb, key=lambda x: -x[1])))
            sheets.append(("IRN findings", FHEAD, _frows(F(), {"irn_basis", "einv_no_irn", "g_irn"})))
            sheets.append(("IRN QR inconsistency", ["Vendor", "With IRN", "Without IRN", "Observation"], mixed))
        elif k == "tds":
            body = []
            for r in rows:
                if r["vstatus"] == "Not vouched": continue
                a = rules.analyze(co, r["txn_id"])["calc"]
                if "tds_expected" in a: body.append((r["txn_id"], r["vendor"], r["invoice_no"], r["date"], a["tds_base"], a.get("tds_rate"), a["tds_expected"], r["tds"], round(a["tds_expected"] - r["tds"], 2)))
            sheets.append(("TDS check", ["Zoho ID", "Vendor", "Invoice no.", "Date", "Base ₹ (excl. GST)", "Rate %", "Expected TDS ₹", "TDS booked ₹", "Short / (excess) ₹"], body))
            sheets.append(("TDS findings", FHEAD, _frows(F(), {"tds_diff", "tds_section", "t_tds"})))
        elif k == "rcm":
            sheets.append(("RCM status", ["Zoho ID", "Vendor", "Invoice no.", "Date", "Invoice value", "RCM amount", "Paid in month", "Amount paid", "Self-invoice no.", "Zoho document no.", "Status"],
                [(x["txn"], x["vendor"], x["inv"], x["date"], x["amount"], x["rcm_amount"], x["paid_month"], x["paid_amount"], x["self_inv"], x["zoho_doc"], "Done" if x["done"] else "Pending") for x in co.rcm_list() if x["txn"] in ids]))
            sheets.append(("RCM findings", FHEAD, _frows(F(), {"rcm_pending", "t_rcm"})))
        elif k == "capital":
            sheets.append(("Capital vs revenue", FHEAD, _frows(F(), {"gl_capital", "gl_not_listed", "l_cap", "l_gl"})))
        elif k == "advances":
            sheets.append(("Advances ageing", ["Zoho ID", "Vendor", "Document no.", "Date", "Advance ₹", "Adjusted ₹", "Outstanding ₹", "Adjusted on", "Age (days)", "Bucket", "Over limit?"],
                [(a["txn"], a["vendor"], a["inv"], a["date"], a["amount"], a["adjusted"], a["outstanding"], a["adjusted_on"], a["age"], a["bucket"], "Yes" if a["over"] else "") for a in co.advances() if a["txn"] in ids]))
            sheets.append(("Advance findings", FHEAD, _frows(F(), {"advance_age", "a_terms", "a_adjust", "j_support"})))
        elif k in ("followups", "creditnotes"):
            fl = [f for f in co.followups(False) if f["txn_id"] in ids and (k == "followups" or f["kind"].startswith("Credit note"))]
            def fmt(j): return "; ".join("%s: %s" % (a, b) for a, b in (j or {}).items() if b not in ("", None))
            sheets.append(("Credit notes" if k == "creditnotes" else "Follow-ups", ["Zoho ID", "Vendor", "Invoice no.", "Type", "Detail", "Raised data", "Follow up on", "Status", "Overdue?", "Closure details"],
                [(f["txn_id"], f["vendor"], f["invoice_no"], f["kind"], f["detail"], fmt(f["data_j"]), f["due"], f["status"], "Yes" if f["overdue"] else "", fmt(f["closed_detail_j"]) or (f["closed_detail"] or "")) for f in fl]))
        elif k == "entertainment":
            sheets.append(("Entertainment", FHEAD, _frows(F(), {"o_attend"})))
        elif k == "pending":
            sheets.append(("Pending documents", ["Zoho ID", "Vendor", "Invoice no.", "Date", "Amount"], [(r["txn_id"], r["vendor"], r["invoice_no"], r["date"], r["amount"]) for r in rows if r["vstatus"] == "Pending documents"]))
        elif k == "manpower":
            st = {x: co.setting(x) for x in ("wage_due_day", "pf_due_day", "esic_due_day")}; n = 0
            for r in rows:
                mp = co.get_mp(r["txn_id"])
                if not mp: continue
                n += 1
                try: rec = manpower.reconcile(mp, r, st, r.get("last_pay"))
                except ValueError: continue
                sheets.append(("MP%d Voucher info" % n, ["Zoho ID", "Vendor", "Invoice no.", "Date", "Service month", "Employees", "Days per register", "Excess billed ₹", "Days excess ₹", "Rate excess ₹", "Days above licence"],
                    [(r["txn_id"], r["vendor"], r["invoice_no"], r["date"], (mp.get("hdr") or {}).get("service_month"), rec["stats"]["employees"], rec["stats"]["register_days"], rec["stats"]["excess"], rec["stats"]["days_excess"], rec["stats"]["rate_excess"], rec["stats"]["licence_days_over"])]))
                sheets += [(("%d-" % n) + nm[:24], h, b) for nm, h, b in manpower.report_sheets(rec)]
        elif k == "missing" and extra:
            gaps, found = co.missing_numbers(extra["pattern"], extra["lo"], extra["hi"])
            sheets.append(("Missing numbers", ["Series pattern", "Range", "Numbers found", "Missing number"], [(extra["pattern"], "%d-%d" % (extra["lo"], extra["hi"]), found, g) for g in gaps]))
    if not sheets: raise ValueError("Select at least one report.")
    cover = ("About this report", ["Item", "Detail"], [("Company", co.profile["name"]), ("Financial year", co.profile.get("fy", "")), ("Prepared by", co.user["username"]),
             ("Prepared on", core.now()), ("Selection", describe(filt)), ("Vouchers in selection", len(rows)), ("Sheets", ", ".join(s[0] for s in sheets)),
             ("Note", "Findings are drafted by rules from what was recorded at vouching and from the Zoho GL; they need the auditor's judgement before issue.")])
    sheets.insert(0, cover)
    os.makedirs(outfolder, exist_ok=True)
    fn = os.path.join(outfolder, "Report_%s_%s.xlsx" % (co.profile["name"].replace(" ", "_"), dt.datetime.now().strftime("%Y%m%d_%H%M%S")))
    core.write_locked_workbook(fn, sheets, password=password); co.log("report", fn); return fn
