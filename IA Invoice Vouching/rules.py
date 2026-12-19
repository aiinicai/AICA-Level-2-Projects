"""Rules engine: turns what the assistant recorded (plus Zoho data) into findings in the
condition / criteria / cause / effect / recommendation format. No network, no AI: plain rules."""
import datetime as dt, calendar
import core
from core import pdate, num, inr

TICKS = [("match", "Three-way match (PR-PO-GRN-invoice)"), ("vendor", "Vendor GST and e-invoice checks"), ("eway", "E-way bill"),
         ("tds", "TDS"), ("rcm", "RCM (reverse charge GST)"), ("prepaid", "Prepaid expense"), ("freight", "Freight"),
         ("capital", "Capital vs revenue review"), ("benefit", "Government benefit passed on (department query)"),
         ("rgp", "Repair / RGP tracking"), ("creditnote", "Credit note receivable from vendor"),
         ("entertain", "Entertainment / food / party / gift"), ("manpower", "Manpower supply testing"),
         ("advance", "Advance payment to vendor"), ("journal", "Journal entry support"), ("proforma", "Booked on proforma invoice"),
         ("unclear", "Nature unclear - raise query"), ("costsave", "Cost-saving idea")]

TICK_KEYS = {"match": ["m_item", "m_qty", "m_rate", "m_gst", "m_calc", "d_stamp", "d_lr", "a_po"], "vendor": ["g_gstin", "g_status", "g_filing", "g_irn"],
             "eway": ["d_eway"], "tds": ["t_tds"], "rcm": ["t_rcm"], "prepaid": ["l_prepaid"], "freight": ["l_freight"], "capital": ["l_cap"],
             "benefit": ["o_benefit"], "creditnote": ["o_credit"], "entertain": ["o_attend"], "advance": ["a_terms", "a_adjust"],
             "journal": ["j_support"], "proforma": ["x_proforma"], "unclear": ["x_unclear"]}
ALWAYS_KEYS = ["d_docs", "a_level", "l_gl", "t_itc"]

NATURE_TICKS = [  # (keyword in nature, ticks to suggest) - suggestions only; the assistant can change them
    ("manpower", ["manpower", "vendor", "tds"]), ("raw", ["match", "vendor", "eway", "freight"]), ("consumables", ["match", "vendor", "eway", "freight"]),
    ("capital", ["match", "vendor", "eway", "capital", "freight"]), ("contract", ["vendor", "tds"]), ("professional", ["vendor", "tds"]),
    ("repair", ["match", "vendor", "tds", "rgp", "capital"]), ("rent", ["vendor", "tds", "rcm", "prepaid"]), ("freight", ["vendor", "tds", "rcm", "freight"]),
    ("amc", ["vendor", "tds", "prepaid"]), ("insurance", ["vendor", "prepaid"]), ("import", ["vendor", "rcm", "match"]),
    ("advance", ["advance", "vendor"]), ("journal", ["journal"]), ("reimbursement", []), ("food", ["entertain", "vendor"]),
    ("csr", ["entertain", "vendor"]), ("security", ["vendor", "tds", "rcm"]), ("software", ["vendor", "tds", "prepaid"]),
    ("royalty", ["vendor", "tds", "rcm"]), ("other expenses", ["unclear", "vendor"]), ("printing", ["match", "vendor"]),
    ("electricity", ["vendor"]), ("advertisement", ["vendor", "tds"]), ("website", ["vendor", "tds"]), ("staff transportation", ["vendor", "tds"]),
    ("waste", ["vendor", "tds"]), ("laundry", ["vendor", "tds"]), ("postage", ["vendor"]), ("office", ["vendor"]), ("rates", [])]

def suggest_ticks(nature):
    n = (nature or "").lower(); out = []
    for kw, t in NATURE_TICKS:
        if kw in n:
            out = t; break
    return out

DOCS_GOODS = ["Original tax invoice", "PO copy (approved)", "GRN", "Delivery challan", "LR / consignment note", "E-way bill copy", "Security inward stamp / gate entry"]
DOC_REQ = [("manpower", ["Original tax invoice", "Agreement / PO", "Attendance register", "Wage register / payslips", "Bank proof of wages", "PF challan and ECR", "ESIC challan and return", "PT challan", "Labour licence"]),
           ("capital", DOCS_GOODS + ["Installation / commissioning certificate"]), ("repair", ["Original tax invoice", "PO / work order", "RGP out and in", "Job completion report"]),
           ("advance", ["Proforma / invoice for advance", "PO / agreement showing advance terms", "Approval for advance", "Bank guarantee (if any)"]),
           ("journal", ["Journal voucher", "Calculation sheet", "Approval", "Supporting documents"]),
           ("reimbursement", ["Original bills", "Claim form", "Approval", "Travel / expense policy compliance"]),
           ("food", ["Original tax invoice", "Attendee list", "Approval / business purpose"]), ("csr", ["Original tax invoice", "Attendee list", "Approval / business purpose"]),
           ("raw", DOCS_GOODS), ("consumables", DOCS_GOODS), ("printing", DOCS_GOODS), ("import", DOCS_GOODS + ["Bill of entry", "Import invoice"]),
           ("professional", ["Original tax invoice", "Engagement letter / PO", "Deliverable / work evidence", "Approval"]),
           ("contract", ["Original tax invoice", "Work order / agreement", "Completion / measurement certificate", "Approval"]),
           ("rent", ["Original tax invoice / rent bill", "Rent agreement", "Approval"]), ("freight", ["Original tax invoice", "LR / consignment note", "Rate agreement"]),
           ("amc", ["Original tax invoice", "AMC / subscription agreement", "Approval"]), ("insurance", ["Original tax invoice", "Policy copy", "Approval"])]
DOCS_DEFAULT = ["Original tax invoice", "PO / approval", "Proof of service or receipt"]

def required_docs(nature):
    n = (nature or "").lower()
    for kw, docs in DOC_REQ:
        if kw in n: return list(docs)
    return list(DOCS_DEFAULT)

def prepaid_schedule(amount, start, end):
    """Spread amount over start..end (both included) by days. Returns None if dates are not valid."""
    a, b = pdate(start), pdate(end); amt = num(amount)
    if not a or not b or b < a or amt <= 0: return None
    days = (b - a).days + 1; per = amt / days; rows = []; cur = a; used = 0.0
    while cur <= b:
        last = dt.date(cur.year, cur.month, calendar.monthrange(cur.year, cur.month)[1]); stop = min(last, b)
        n = (stop - cur).days + 1; e = round(per * n, 2); used += e
        rows.append({"month": cur.strftime("%b-%Y"), "from": cur.isoformat(), "to": stop.isoformat(), "days": n, "expense": e})
        cur = stop + dt.timedelta(days=1)
    diff = round(amt - used, 2)
    if rows: rows[-1]["expense"] = round(rows[-1]["expense"] + diff, 2)
    bal = amt
    for r in rows: bal = round(bal - r["expense"], 2); r["prepaid_after"] = bal
    return {"days": days, "per_day": round(per, 2), "rows": rows, "total": round(amt, 2)}

AUTO_LABEL = {"tds_diff": "TDS booked vs expected", "tds_section": "TDS section", "po_after_inv": "PO date vs invoice date", "po_appr_after_inv": "PO approval vs invoice date",
    "date_seq": "Date sequence of documents", "gstin_mismatch": "GSTIN on invoice vs master", "name_mismatch": "Vendor name vs GST legal name",
    "gst_cancelled": "Vendor GST status", "gst_cancel_before": "Invoice after GST cancellation", "late_filer": "Vendor return filing",
    "einv_no_irn": "E-invoice: IRN missing", "irn_basis": "E-invoice limit from GL", "irn_mixed": "IRN consistency", "rcm_pending": "RCM payment follow-up",
    "gl_not_listed": "GL account in approved list", "gl_capital": "Capital vs revenue (GL type)", "qty_diff": "Quantity difference", "rate_diff": "Rate difference",
    "doc_missing": "Supporting documents", "eway_missing": "E-way bill", "freight_diff": "Freight vs PO", "rgp_overdue": "RGP return overdue",
    "cn_open": "Credit note receivable", "advance_age": "Advance ageing", "unclear_open": "Unclear nature query", "approval_missing": "Approval details", "approval_low": "Approval level below DoA",
    "mp_attendance": "Manpower: attendance days", "mp_rate": "Manpower: rate / amount", "mp_wages": "Manpower: wage payment", "mp_pf": "Manpower: PF",
    "mp_esic": "Manpower: ESIC", "mp_pt": "Manpower: professional tax", "mp_licence": "Manpower: licence headcount", "mp_other": "Manpower: other checks"}
core.OBS.update({
 "approval_low": ("The invoice was approved at a level lower than the level required by the Delegation of Authority.", "Approval must be taken at the level prescribed in the DoA for the amount.", "DoA not followed or not known to the approver.", "Unauthorised commitment; control weakness.", "Obtain ratification from the competent authority and remind process owners of the DoA."),
 "mp_attendance": ("Days declared / billed by the contractor exceed the days counted from the attendance register.", "Bill only for days actually worked as per the register.", "Weak verification of man-days before payment.", "Overbilling.", "Recover the excess; verify attendance before approving bills."),
 "mp_rate": ("Rate billed differs from the final agreed PO rate or amount billed exceeds payable at PO rate.", "Bill at the final agreed PO rate.", "Rate not verified against PO.", "Overpayment.", "Recover the difference."),
 "mp_wages": ("Wages were paid late, short or excess compared with the register, or workers are missing in payroll / register.", "Wages must be paid as per attendance within the statutory date.", "Weak contractor monitoring.", "Principal employer is liable if wages are not paid.", "Obtain proof and follow up."),
 "mp_pf": ("PF deducted does not agree with the ECR / challan, or the deposit was late.", "PF must be deposited for all covered workers by the due date.", "Contractor non-compliance.", "Principal employer exposure.", "Obtain correct challan and ECR."),
 "mp_esic": ("ESIC deducted does not agree with the return / challan, or the deposit was late.", "ESIC must be deposited for covered workers by the due date.", "Contractor non-compliance.", "Principal employer exposure.", "Obtain correct challan and return."),
 "mp_pt": ("Professional tax was deposited after the due date entered, or amounts differ.", "PT to be deposited by the due date.", "Contractor non-compliance.", "Interest and penalty.", "Obtain proof of deposit."),
 "mp_licence": ("Workers present on one or more days exceed the number allowed by the labour licence.", "Contract labour on any day must not exceed the licensed number.", "Licence limit not monitored.", "Violation of labour law; penalties.", "Increase the licence limit or reduce deployment."),
 "mp_other": ("Other manpower checks (service charge, overtime, weekly rest, duplicates, headcount) show differences.", "Contract terms and labour laws.", "Weak review of the contractor bill.", "Overbilling or compliance exposure.", "Resolve each difference."),
})
KEYLABEL = {k: l for k, g, l, w in core.CHECKS}

def _d(s): return pdate(s)
def _f(s):
    x = pdate(s)
    return x.strftime("%d-%m-%Y") if x else str(s or "")

STATE = {"27": "Maharashtra", "19": "West Bengal", "24": "Gujarat", "29": "Karnataka", "33": "Tamil Nadu", "07": "Delhi", "36": "Telangana", "09": "Uttar Pradesh",
         "08": "Rajasthan", "23": "Madhya Pradesh", "03": "Punjab", "06": "Haryana", "10": "Bihar", "32": "Kerala", "37": "Andhra Pradesh", "21": "Odisha", "30": "Goa"}
EW_EXEMPT = ["None", "Non-motorised conveyance / hand carried", "Goods in the exempt list of Rule 138(14)", "Maharashtra intra-state job work of hank, yarn, fabric, garments", "Other exemption (give reason)"]

def eway_required(co, d, prof, vend, ew):
    """Is an e-way bill needed? Rule 138 CGST: consignment value above Rs 50,000 for inter-state movement; for movement within a state the
    state's own notified limit (Maharashtra: Rs 1,00,000, any goods) - see Admin > e-way table."""
    sup = ((vend.get("gstin_inv") or prof.get("gstin") or "")[:2]).strip()
    dl = (ew.get("ship_state") or (co.profile.get("gstin") or "")[:2]).strip()
    inter_lim = num(co.setting("eway_inter")); states = {}
    for ln in (co.setting("eway_states") or "").splitlines():
        p = [x.strip() for x in ln.split("|")]
        if len(p) >= 3 and p[0]: states[p[0]] = (p[1], num(p[2]))
    val = round(d["amount"] + num(ew.get("other_value")), 2)
    if not sup.isdigit() or not dl.isdigit():
        lim, where, intra = inter_lim, "State not known (GSTIN missing) - the inter-state limit is applied; enter the ship-to state code if needed.", False
    elif sup == dl:
        nm, lim = states.get(sup, (STATE.get(sup, "State " + sup), inter_lim)); intra = True
        where = "Movement within %s (limit ₹%s)." % (nm, inr(lim))
    else:
        lim, intra = inter_lim, False; where = "Inter-state movement %s to %s (limit ₹%s)." % (STATE.get(sup, sup), STATE.get(dl, dl), inr(lim))
    ex = ew.get("exempt") or "None"; mode = ew.get("mode") or ""
    exempt = ex != "None" or mode.startswith("Not by vehicle")
    if ex.startswith("Maharashtra") and sup != "27": exempt = False
    req = (val > lim) and not exempt
    basis = "%s Consignment value ₹%s%s %s limit%s" % (where, inr(val), " (incl. ₹%s of other invoices in the same vehicle)" % inr(num(ew.get("other_value"))) if num(ew.get("other_value")) else "",
                                                 "exceeds" if val > lim else "does not exceed", ("; exemption: " + ex) if exempt else "")
    return {"required": req, "limit": lim, "value": val, "intra": intra, "supplier_state": sup, "delivery_state": dl, "basis": basis + "."}

def analyze(co, txn, data=None, nature=None):
    """Return findings and calculated values for a voucher (saved or unsaved data)."""
    d = co.doc(txn)
    if not d: raise ValueError("Voucher not found.")
    v = co.get_vouching(txn)
    data = v["data"] if data is None else data
    nature = v["nature"] if nature is None else nature
    app = data.get("app") or {}; checks = data.get("checks") or {}; vend = data.get("vend") or {}; proc = data.get("proc") or {}
    F = []; calc = {}; today = dt.date.today(); inv = _d(d["date"])
    def add(key, remark="", source="auto", label=None):
        o = core.OBS[key]
        F.append({"key": key, "source": source, "check": label or AUTO_LABEL.get(key) or KEYLABEL.get(key, key), "remark": remark,
                  "condition": o[0], "criteria": o[1], "cause": o[2], "effect": o[3], "rec": o[4]})
    # manual Issue statuses
    for key, c in checks.items():
        if c.get("status") == "Issue" and key in core.OBS: add(key, c.get("remark", ""), "manual", KEYLABEL.get(key))
    # dates
    po, pa, pr = _d(proc.get("po_date")), _d(proc.get("po_appr_date")), _d(proc.get("pr_date"))
    grn, gate, chal = _d(proc.get("grn_date")), _d(proc.get("gate_date")), _d(proc.get("challan_date"))
    if inv and po and po > inv: add("po_after_inv", "PO %s dated %s; invoice dated %s." % (proc.get("po_no", ""), proc.get("po_date"), _f(d["date"])))
    if inv and pa and pa > inv: add("po_appr_after_inv", "PO approved on %s; invoice dated %s." % (proc.get("po_appr_date"), _f(d["date"])))
    seq = []
    if pr and po and pr > po: seq.append("PR (%s) is after PO (%s)" % (proc.get("pr_date"), proc.get("po_date")))
    if po and chal and chal < po: seq.append("Challan (%s) is before PO (%s)" % (proc.get("challan_date"), proc.get("po_date")))
    if chal and gate and gate < chal: seq.append("Gate entry (%s) is before challan (%s)" % (proc.get("gate_date"), proc.get("challan_date")))
    if gate and grn and grn < gate: seq.append("GRN (%s) is before gate entry (%s)" % (proc.get("grn_date"), proc.get("gate_date")))
    if po and grn and grn < po: seq.append("GRN (%s) is before PO (%s)" % (proc.get("grn_date"), proc.get("po_date")))
    if seq: add("date_seq", "; ".join(seq) + ".")
    # vendor
    prof = co.vendor_profile(d["vendor"], txn) if d["vendor"] else {}
    calc["vendor"] = prof
    mg = (prof.get("gstin") or "").strip().upper(); ig = (vend.get("gstin_inv") or "").strip().upper()
    if mg and ig and mg != ig: add("gstin_mismatch", "Master %s; invoice %s." % (mg, ig))
    if str(vend.get("namediff", "")).startswith("Yes"): add("name_mismatch", "Zoho name '%s'; portal legal name '%s'; trade name '%s'." % (d["vendor"], vend.get("legal", ""), vend.get("trade", "")))
    st = vend.get("status", ""); cd = _d(vend.get("cancel"))
    if st in ("Cancelled", "Suspended"):
        if cd and inv and cd <= inv: add("gst_cancel_before", "Registration %s w.e.f. %s; invoice dated %s." % (st.lower(), vend.get("cancel"), _f(d["date"])))
        else: add("gst_cancelled", "Registration %s%s." % (st.lower(), (" w.e.f. " + vend.get("cancel")) if vend.get("cancel") else ""))
    if vend.get("late") in ("2 months", "3+ months"): add("late_filer", "Returns filed %s late." % vend.get("late"))
    irn = vend.get("irn_present", "")
    if vend.get("einv") == "Enabled" and irn == "No": add("einv_no_irn", "Portal shows vendor enabled; invoice has no IRN/QR.")
    thr = float(co.setting("irn_threshold"))
    if prof.get("billed_total", 0) > thr and irn == "No":
        add("irn_basis", "Vendor billing in GL ₹%s exceeds limit ₹%s; no IRN on this invoice." % (inr(prof["billed_total"]), inr(thr)))
    # TDS (Income-tax Act 2025, section 393 table; rates and thresholds come from the Admin table)
    base = num((data.get("tds") or {}).get("base")) or round(d["amount"] - d["tax"], 2)
    calc["tds_base"] = base; calc["tds_booked"] = d["tds"]
    if app.get("tds"):
        t = data.get("tds") or {}; sec = core.tds_code(t.get("section", ""))
        if not sec: add("tds_section", "TDS is marked applicable but no section is selected.")
        else:
            row = next((x for x in co.tds_table() if x["code"] == sec), {})
            rate = num(t.get("rate")) if t.get("rate") not in (None, "") else row.get("rate", 0)
            cum = co.fy_cumulative(d["vendor"], d["date"]) if d["vendor"] else base
            single, annual = row.get("single", 0), row.get("annual", 0)
            below = (bool(single) or bool(annual)) and (not single or base <= single) and (not annual or cum <= annual)
            exp = 0 if below else round(base * rate / 100)
            calc.update(tds_rate=rate, tds_expected=exp, tds_diff=round(exp - d["tds"], 2), tds_ref=row.get("ref", ""), tds_cum=cum)
            calc["tds_note"] = ("Below threshold (single ₹%s / yearly ₹%s; vendor billing this year ₹%s) - no TDS expected." % (inr(single), inr(annual), inr(cum))) if below else ""
            if not (prof.get("pan") or "").strip(): calc["tds_note"] += " PAN not in vendor master - higher rate may apply if PAN is not available; confirm."
            if abs(exp - d["tds"]) > 1: add("tds_diff", "Expected ₹%s (%s%% on ₹%s) under %s; booked ₹%s; difference ₹%s.%s" % (inr(exp), rate, inr(base), row.get("ref") or sec, inr(d["tds"]), inr(exp - d["tds"]), (" " + calc["tds_note"]) if below else ""))
    # RCM
    rc = data.get("rcm") or {}
    if app.get("rcm") and rc.get("applicable") == "Yes" and not (rc.get("paid_month") and rc.get("paid_amount")):
        add("rcm_pending", "RCM applicable; payment month / amount / Zoho document not yet recorded.")
    # GL
    if co.glcount() and d["account"]:
        g = co.glcode(d["account"])
        if not g: add("gl_not_listed", "Account '%s' is not in the GL list." % d["account"])
        elif g.get("gtype"):
            cap = "capital" in g["gtype"].lower(); n = (nature or "").lower()
            if "capital" in n and not cap: add("gl_capital", "Nature is capital but GL '%s' is type '%s'." % (d["account"], g["gtype"]))
            elif n and cap and not any(w in n for w in ("capital", "repair")): add("gl_capital", "GL '%s' is a capital account but nature is '%s'." % (d["account"], nature))
    cv = (data.get("gl") or {}).get("capital_view", "")
    if cv.startswith("Looks capital") or cv.startswith("Repair adds"): add("l_cap", cv, "manual", KEYLABEL["l_cap"])
    # match differences
    df = (data.get("match") or {}).get("diff") or {}
    iq, gq, pq = num(df.get("inv_qty")), num(df.get("grn_qty")), num(df.get("po_qty"))
    if df.get("inv_qty") not in (None, "") and df.get("grn_qty") not in (None, "") and iq > gq + 1e-9:
        add("qty_diff", "Invoice qty %s vs GRN qty %s (excess %s)." % (iq, gq, round(iq - gq, 3)))
    elif df.get("inv_qty") not in (None, "") and df.get("po_qty") not in (None, "") and iq > pq + 1e-9:
        add("qty_diff", "Invoice qty %s exceeds PO qty %s." % (iq, pq))
    pr_, ir_ = num(df.get("po_rate")), num(df.get("inv_rate"))
    if df.get("po_rate") not in (None, "") and df.get("inv_rate") not in (None, "") and abs(pr_ - ir_) > 1e-9:
        add("rate_diff", "PO rate %s vs invoice rate %s%s." % (pr_, ir_, (" (extra ₹%s on %s units)" % (inr((ir_ - pr_) * iq), iq)) if iq and ir_ > pr_ else ""))
    # documents, e-way, freight, entertainment
    miss = [k for k, val in (data.get("docs") or {}).items() if val == "Not received"]
    if miss: add("doc_missing", "Not received: " + "; ".join(miss) + ".")
    if app.get("eway"):
        ew = data.get("eway") or {}; r_ = eway_required(co, d, prof, vend, ew); calc["eway"] = r_
        if r_["required"] and ew.get("available") != "Yes": add("eway_missing", "%s E-way bill %s." % (r_["basis"], "not available" if ew.get("available") == "No" else "status not recorded"))
    fr = data.get("freight") or {}
    if app.get("freight") and fr.get("billed") not in (None, "") and fr.get("po_amount") not in (None, "") and abs(num(fr["billed"]) - num(fr["po_amount"])) > 0.5:
        add("freight_diff", "Freight billed ₹%s vs PO ₹%s." % (inr(num(fr["billed"])), inr(num(fr["po_amount"]))))
    if app.get("entertain") and (data.get("entertain") or {}).get("list") == "Not provided": add("o_attend", "Attendee list was not provided with the invoice.", "auto", KEYLABEL["o_attend"])
    rg = data.get("rgp") or {}; er = _d(rg.get("expected_return"))
    if app.get("rgp") and er and er < today and not rg.get("returned_date"): add("rgp_overdue", "RGP %s expected back on %s; not returned." % (rg.get("rgp_no", ""), rg.get("expected_return")))
    for f in co.followups(True):
        if f["txn_id"] == txn and f["kind"].startswith("Credit note") and f["overdue"]: add("cn_open", "Credit note ₹%s expected; follow-up date %s passed." % ((f["data_j"] or {}).get("amount", ""), f["due"]))
    # advance and unclear
    if (nature or "").lower().startswith("advance") or app.get("advance"):
        a = data.get("adv") or {}; out_amt = round(d["amount"] - num(a.get("adjusted_amount")), 2); age = (today - inv).days if inv else None
        calc["adv_outstanding"] = out_amt; calc["adv_age"] = age
        if out_amt > 0.5 and age is not None and age > int(co.setting("advance_days")): add("advance_age", "₹%s outstanding for %d days." % (inr(out_amt), age))
    un = data.get("unclear") or {}
    if app.get("unclear") and un.get("query") and not un.get("answer"): add("unclear_open", "Query: " + un["query"])
    # manpower
    if app.get("manpower"):
        import manpower
        mp = co.get_mp(txn)
        if mp: 
            for key, remark in manpower.summary_findings(co, txn, mp, d): add(key, remark)
    ap = data.get("approval") or {}; req = co.doa_level(d["amount"])
    if req and ap.get("level"):
        lv = co.doa_levels()
        if req in lv and ap["level"] in lv and lv.index(ap["level"]) < lv.index(req):
            add("approval_low", "Amount ₹%s needs approval at '%s'; approved by '%s'%s." % (inr(d["amount"]), req, ap["level"], (" (" + ap["by"] + ")") if ap.get("by") else ""))
    elif req and app.get("match") is not None and not ap.get("level") and (checks.get("a_level") or {}).get("status") == "OK":
        pass
    # calculations for the screen
    calc["doa_level"] = co.doa_level(d["amount"]); calc["req_docs"] = required_docs(nature)
    keys = list(ALWAYS_KEYS) + [k for t, ks in TICK_KEYS.items() if app.get(t) for k in ks]
    calc["pending_checks"] = [KEYLABEL[k] for k in keys if (checks.get(k) or {}).get("status", "Not checked") in ("Not checked", "Pending")]
    return {"findings": F, "calc": calc}
