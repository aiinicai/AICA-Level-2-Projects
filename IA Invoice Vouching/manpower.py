"""Manpower supply (contract labour) reconciliation. Pure Python; reads the contractor's Excel files."""
import datetime as dt, calendar, re
from core import pdate, num, inr

PRESENT = {"P": 1.0, "PR": 1.0, "PRESENT": 1.0, "1": 1.0, "1.0": 1.0, "HD": 0.5, "H": 0.5, "P/2": 0.5, "0.5": 0.5, "½": 0.5}
def code_value(c):
    if c is None: return 0.0
    if isinstance(c, (int, float)): return float(c) if c in (0, 0.5, 1) else 0.0
    return PRESENT.get(str(c).strip().upper(), 0.0)

def _norm(h): return re.sub(r"[^a-z0-9]", "", str(h or "").lower())

def _rows(path):
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True); ws = wb.active
    rows = [list(r) for r in ws.iter_rows(values_only=True)]; wb.close(); return rows

def _header(rows, must):
    for i, r in enumerate(rows[:15]):
        h = [_norm(x) for x in r]
        if any(m in h for m in must): return i, h
    raise ValueError("Header row not found (expected a column like: %s)." % ", ".join(must))

def _col(h, *names):
    for n in names:
        for i, x in enumerate(h):
            if x == n: return i
    for n in names:
        for i, x in enumerate(h):
            if n in x and x: return i
    return None

def _sid(v):
    s = str(v if v is not None else "").strip()
    return s[:-2] if s.endswith(".0") else s

def parse_attendance(path):
    rows = _rows(path); hi, h = _header(rows, ["empid", "employeeid", "empcode", "employeecode", "code"])
    ci = {"id": _col(h, "empid", "employeeid", "empcode", "employeecode", "code"), "name": _col(h, "name", "employeename"),
          "cat": _col(h, "category", "skill", "grade"), "uan": _col(h, "uan"), "bank": _col(h, "bankaccount", "accountno", "bank"),
          "ot": _col(h, "othours", "overtime", "ot"), "sum": _col(h, "dayspresent", "presentdays", "totaldays")}
    daycols = {}
    for i, x in enumerate(rows[hi]):
        s = str(x if x is not None else "").strip()
        if re.fullmatch(r"\d{1,2}(\.0)?", s) and 1 <= int(float(s)) <= 31: daycols[int(float(s))] = i
    out = []
    for r in rows[hi + 1:]:
        eid = _sid(r[ci["id"]]) if ci["id"] is not None and ci["id"] < len(r) else ""
        if not eid: continue
        g = lambda k: (r[ci[k]] if ci[k] is not None and ci[k] < len(r) else None)
        days = {str(dn): ("" if r[c] is None else str(r[c]).strip()) for dn, c in sorted(daycols.items()) if c < len(r)}
        out.append({"emp_id": eid, "name": str(g("name") or "").strip(), "category": str(g("cat") or "").strip(), "uan": _sid(g("uan")),
                    "bank": _sid(g("bank")), "ot_hours": num(g("ot")), "days": days, "days_sum": num(g("sum")) if not daycols else None})
    if not out: raise ValueError("No employees found in the attendance file.")
    return out

def parse_payroll(path):
    rows = _rows(path); hi, h = _header(rows, ["empid", "employeeid", "empcode", "employeecode", "code"])
    spec = {"id": ("empid", "employeeid", "empcode", "employeecode", "code"), "name": ("name", "employeename"), "cat": ("category", "skill", "grade"),
            "days": ("dayspaid", "paiddays", "days", "payabledays"), "rate": ("rate", "dailyrate", "rateperday"), "gross": ("gross", "grosswages", "grosspay"),
            "pf": ("pfemployee", "pfee", "pf"), "pfer": ("pfemployer", "pfer"), "esic": ("esicemployee", "esicee", "esic"), "esicer": ("esicemployer", "esicer"),
            "pt": ("pt", "professionaltax"), "net": ("netpaid", "netpay", "net", "wagespaid"), "paid": ("paidon", "paymentdate", "dateofpayment"),
            "uan": ("uan",), "bank": ("bankaccount", "accountno", "bank"), "mode": ("mode", "paymentmode")}
    ci = {k: _col(h, *v) for k, v in spec.items()}
    out = []
    for r in rows[hi + 1:]:
        eid = _sid(r[ci["id"]]) if ci["id"] is not None and ci["id"] < len(r) else ""
        if not eid: continue
        g = lambda k: (r[ci[k]] if ci[k] is not None and ci[k] < len(r) else None)
        pd_ = pdate(g("paid"))
        out.append({"emp_id": eid, "name": str(g("name") or "").strip(), "category": str(g("cat") or "").strip(), "days": num(g("days")), "rate": num(g("rate")),
                    "gross": num(g("gross")), "pf": num(g("pf")), "pf_er": num(g("pfer")), "esic": num(g("esic")), "esic_er": num(g("esicer")), "pt": num(g("pt")),
                    "net": num(g("net")), "paid_on": pd_.isoformat() if pd_ else "", "uan": _sid(g("uan")), "bank": _sid(g("bank")), "mode": str(g("mode") or "").strip().lower()})
    if not out: raise ValueError("No employees found in the payroll file.")
    return out

def parse_idlist(path):
    rows = _rows(path); ids = set()
    if not rows: return []
    try: hi, h = _header(rows, ["empid", "employeeid", "empcode", "uan", "memberid", "ipnumber", "ipno"])
    except ValueError: hi, h = 0, []
    cols = [0]
    for grp in (("empid", "employeeid", "empcode"), ("uan", "memberid"), ("ipnumber", "ipno")):   # use only the best identifier column present
        found = [i for i, x in enumerate(h) if x in grp]
        if found: cols = found[:1]; break
    for r in rows[hi + 1:]:
        for c in cols:
            if c < len(r) and r[c] not in (None, ""): ids.add(_sid(r[c]))
    return sorted(ids)

def parse_empmaster(path):
    """Contractual employee master: emp_id, name, category, agreed daily wage (minimum wage agreed with the vendor), optional uan, esic ip, joining date."""
    rows = _rows(path); hi, h = _header(rows, ["empid", "employeeid", "empcode", "employeecode", "code"])
    ci = {"id": _col(h, "empid", "employeeid", "empcode", "employeecode", "code"), "name": _col(h, "name", "employeename"), "cat": _col(h, "category", "skill", "grade"),
          "rate": _col(h, "agreeddailywage", "agreedwage", "agreedrate", "minimumwage", "minwage", "dailywage", "rate"), "uan": _col(h, "uan"), "ip": _col(h, "ipnumber", "ipno", "esic"), "doj": _col(h, "dateofjoining", "joining", "doj")}
    out = []
    for r in rows[hi + 1:]:
        eid = _sid(r[ci["id"]]) if ci["id"] is not None and ci["id"] < len(r) else ""
        if not eid: continue
        g = lambda k: (r[ci[k]] if ci[k] is not None and ci[k] < len(r) else None)
        d = pdate(g("doj"))
        out.append({"emp_id": eid, "name": str(g("name") or "").strip(), "category": str(g("cat") or "").strip(), "rate": num(g("rate")), "uan": _sid(g("uan")), "ip": _sid(g("ip")), "doj": d.isoformat() if d else ""})
    if not out: raise ValueError("No employees found in the employee master file.")
    return out

def parse_pf_amounts(path):
    """From the PF ECR file: employee contribution per member, keyed by emp_id and by UAN. Returns {} when the file has no amount column."""
    rows = _rows(path)
    try: hi, h = _header(rows, ["empid", "employeeid", "empcode", "uan", "memberid"])
    except ValueError: return {}
    ca = _col(h, "epfcontributionee", "epfcontribution", "contributionee", "pfemployee", "employeecontribution", "epfee")
    if ca is None: return {}
    ke = _col(h, "empid", "employeeid", "empcode"); ku = _col(h, "uan", "memberid"); out = {}
    for r in rows[hi + 1:]:
        if ca >= len(r) or r[ca] in (None, ""): continue
        for k in (ke, ku):
            if k is not None and k < len(r) and r[k] not in (None, ""): out[_sid(r[k])] = num(r[ca])
    return out

def _month_days(sm):
    try: y, m = [int(x) for x in sm.split("-")]
    except Exception: raise ValueError("Service month must be like 2026-10.")
    return y, m, calendar.monthrange(y, m)[1]

def _due(y, m, day):
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return dt.date(ny, nm, min(day, calendar.monthrange(ny, nm)[1]))

def _ok(issues): return ("OK", "") if not issues else ("Issue", "; ".join(issues))

def reconcile(mp, doc, settings, our_payment=None):
    """settings: dict with wage_due_day, pf_due_day, esic_due_day. Returns dict of sheets + summary."""
    hdr = mp.get("hdr") or {}; cats = mp.get("cats") or []; att = mp.get("att") or []; pay = mp.get("pay") or []
    y, m, dim = _month_days(hdr.get("service_month", ""))
    basis = hdr.get("rate_basis", "po")
    catmap = {}
    for c in cats: catmap.setdefault(c["name"].strip().lower(), c)
    def rate_of(cat):
        c = catmap.get((cat or "").strip().lower())
        if not c: return 0.0
        return num(c.get("inv_rate")) if basis == "invoice" else num(c.get("po_rate"))
    # ---- register counts
    reg = {}; emp_cat = {}; day_present = {str(d): set() for d in range(1, dim + 1)}
    for e in att:
        if e.get("days"):
            tot = 0.0
            for dn, c in e["days"].items():
                v = code_value(c); tot += v
                if v > 0 and dn in day_present: day_present[dn].add(e["emp_id"])
        else: tot = num(e.get("days_sum"))
        reg[e["emp_id"]] = tot; emp_cat[e["emp_id"]] = e["category"]
    paymap = {p["emp_id"]: p for p in pay}
    emaster = {e["emp_id"]: e for e in (mp.get("emp_master") or [])}
    # ---- sheet 1: categories
    s1 = []; tot_ex = 0.0; tot_days_ex = 0.0; tot_rate_ex = 0.0
    seen_c = set(); dup_c = []; cat_names = []
    for c in cats:
        k = c["name"].strip().lower()
        if k in seen_c: dup_c.append(c["name"])
        else: seen_c.add(k); cat_names.append(c["name"])
    for n in sorted({(e["category"] or "").strip() for e in att} | {(p["category"] or "").strip() for p in pay}, key=str.lower):
        if n.lower() not in [x.lower() for x in cat_names]: cat_names.append(n)
    for n in cat_names:
        c = catmap.get(n.strip().lower(), {})
        ids = [e["emp_id"] for e in att if (e["category"] or "").strip().lower() == n.strip().lower()]
        rdays = sum(reg[i] for i in ids); pdays = sum(p["days"] for p in pay if (p["category"] or "").strip().lower() == n.strip().lower())
        decl = num(c.get("declared_days")); bil = num(c.get("billed_days")); por = num(c.get("po_rate")); ir = num(c.get("inv_rate")); use = rate_of(n)
        billed_amt = bil * ir; payable = rdays * use; days_ex = max(0.0, bil - rdays) * use; rate_ex = (ir - use) * bil
        iss = []
        if c:
            if abs(decl - rdays) > 1e-9: iss.append("Declared %g days vs %g counted from register" % (decl, rdays))
            if abs(bil - rdays) > 1e-9: iss.append("Billed %g days vs %g counted" % (bil, rdays))
        else: iss.append("Category not in the invoice / PO table")
        if abs(pdays - rdays) > 1e-9: iss.append("Payroll %g days vs %g counted" % (pdays, rdays))
        if c and abs(ir - use) > 1e-9: iss.append("Invoice rate ₹%s vs PO rate ₹%s" % (inr(ir), inr(use)))
        mw = num(c.get("min_wage"))
        if mw and por < mw: iss.append("PO rate ₹%s below minimum wage ₹%s" % (inr(por), inr(mw)))
        ex = billed_amt - payable; tot_ex += ex; tot_days_ex += days_ex; tot_rate_ex += rate_ex
        st, why = _ok(iss)
        s1.append([n, len(ids), rdays, decl, pdays, bil, por, ir, round(billed_amt, 2), round(payable, 2), round(ex, 2), st, why])
    # ---- sheet 2: employee-wise
    due_w = _due(y, m, int(settings.get("wage_due_day", 7))); s2 = []; wage_issues = 0
    ids_all = list(dict.fromkeys([e["emp_id"] for e in att] + [p["emp_id"] for p in pay]))
    for i in ids_all:
        p = paymap.get(i); inatt = i in reg; cat = emp_cat.get(i) or (p or {}).get("category", ""); name = next((e["name"] for e in att if e["emp_id"] == i), (p or {}).get("name", ""))
        em = emaster.get(i); rate = num(em["rate"]) if em and num(em.get("rate")) else rate_of(cat); rd = reg.get(i, 0.0); payable = rd * rate; iss = []
        if emaster and not em: iss.append("Not in the contractual employee master")
        if em and p and p.get("uan") and em.get("uan") and p["uan"] != em["uan"]: iss.append("UAN in payroll %s differs from master %s" % (p["uan"], em["uan"]))
        if em and p and num(em.get("rate")) and p.get("rate") and p["rate"] + 1e-9 < num(em["rate"]): iss.append("Daily rate paid ₹%s is below the rate agreed with the vendor ₹%s (employee master)" % (inr(p["rate"]), inr(num(em["rate"]))))
        if not inatt: iss.append("In payroll but not in attendance register")
        if not p: iss.append("In attendance register but not in payroll (no wages paid)")
        else:
            if inatt and abs(p["days"] - rd) > 1e-9: iss.append("Payroll %g days vs %g counted" % (p["days"], rd))
            if inatt and rate and abs(p["gross"] - payable) > 1: iss.append("Gross ₹%s vs payable ₹%s on register days at %s rate (%s ₹%s)" % (inr(p["gross"]), inr(payable), "agreed (employee master)" if em and num(em.get("rate")) else "PO", "excess" if p["gross"] > payable else "short", inr(abs(p["gross"] - payable))))
            ded = p["pf"] + p["esic"] + p["pt"]
            if abs(p["net"] - (p["gross"] - ded)) > 1: iss.append("Net paid ₹%s vs gross less deductions ₹%s" % (inr(p["net"]), inr(p["gross"] - ded)))
            po_ = pdate(p["paid_on"])
            if po_ is None: iss.append("Wage payment date not available")
            elif po_ > due_w: iss.append("Paid %d day(s) after the due date %s" % ((po_ - due_w).days, due_w.strftime("%d-%m-%Y")))
            if p["mode"] and p["mode"] not in ("bank", "neft", "rtgs", "imps", "upi", "cheque", "online"): iss.append("Paid by '%s' (not bank)" % p["mode"])
            c = catmap.get((cat or "").strip().lower(), {}); mw = num(c.get("min_wage"))
            if mw and p["days"] and p["gross"] / p["days"] + 1e-9 < mw: iss.append("Daily wage ₹%s below minimum wage ₹%s" % (inr(p["gross"] / p["days"]), inr(mw)))
        st, why = _ok(iss); wage_issues += (st == "Issue")
        s2.append([i, name, cat, rd, (p or {}).get("days", ""), rate, round(payable, 2), (p or {}).get("gross", ""), (p or {}).get("net", ""), (p or {}).get("paid_on", ""), st, why])
    # ---- sheet 3: statutory
    pfids, esids = set(mp.get("pf_ids") or []), set(mp.get("esic_ids") or []); s3 = []; pf_iss = esic_iss = 0
    for p in pay:
        iss = []
        key_ok = lambda S: (p["emp_id"] in S) or (p["uan"] and p["uan"] in S)
        if p["pf"] > 0 and pfids and not key_ok(pfids): iss.append("PF deducted ₹%s but employee not in ECR" % inr(p["pf"])); pf_iss += 1
        if p["esic"] > 0 and esids and not key_ok(esids): iss.append("ESIC deducted ₹%s but employee not in ESIC return" % inr(p["esic"])); esic_iss += 1
        pa = mp.get("pf_amt") or {}; got = pa.get(p["emp_id"], pa.get(p["uan"]))
        if p["pf"] > 0 and got is not None and key_ok(pfids) and abs(got - p["pf"]) > 1: iss.append("PF deducted ₹%s but ECR shows ₹%s (employee share short by ₹%s; employer share is normally equal)" % (inr(p["pf"]), inr(got), inr(p["pf"] - got))); pf_iss += 1
        note = [] if (pfids or not p["pf"]) else ["ECR list not provided"]
        if not esids and p["esic"]: note.append("ESIC list not provided")
        st, why = _ok(iss)
        s3.append([p["emp_id"], p["name"], p["gross"], p["pf"], "Yes" if key_ok(pfids) else ("No" if pfids else "n/a"), p["esic"], "Yes" if key_ok(esids) else ("No" if esids else "n/a"), p["pt"], st, why or "; ".join(note)])
    payroll_ids = {p["emp_id"] for p in pay}; payroll_uan = {p["uan"] for p in pay if p["uan"]}
    for x in sorted(pfids):
        if pay and x not in payroll_ids and x not in payroll_uan: s3.append([x, "", "", "", "In ECR", "", "", "", "Issue", "In ECR but not in payroll"]); pf_iss += 1
    for x in sorted(esids):
        if pay and x not in payroll_ids and x not in payroll_uan: s3.append([x, "", "", "", "", "", "In ESIC list", "", "Issue", "In ESIC list but not in payroll"]); esic_iss += 1
    # totals table
    def dd(a, b): return (a - b).days if a and b else None
    pf_pay = sum(p["pf"] + p["pf_er"] for p in pay); es_pay = sum(p["esic"] + p["esic_er"] for p in pay); pt_pay = sum(p["pt"] for p in pay)
    pf_due = _due(y, m, int(settings.get("pf_due_day", 15))); es_due = _due(y, m, int(settings.get("esic_due_day", 15))); pt_due = pdate(hdr.get("pt_due")) or _due(y, m, int(settings.get("pt_due_day") or 30))
    tot = []; tot_iss = {"pf": False, "esic": False, "pt": False}
    for key, label, pay_tot, ch_key, paid_key, due in (("pf", "PF (employee + employer)", pf_pay, "pf_challan_total", "pf_paid_on", pf_due), ("esic", "ESIC (employee + employer)", es_pay, "esic_challan_total", "esic_paid_on", es_due), ("pt", "Professional tax", pt_pay, "pt_challan_total", "pt_paid_on", pt_due)):
        ch = hdr.get(ch_key); paid = pdate(hdr.get(paid_key)); iss = []
        if ch in (None, ""): iss.append("Challan amount not entered")
        elif abs(num(ch) - pay_tot) > 1: iss.append("Payroll ₹%s vs challan ₹%s (%s ₹%s)" % (inr(pay_tot), inr(num(ch)), "short deposit" if num(ch) < pay_tot else "excess", inr(abs(pay_tot - num(ch)))))
        if due is None: iss.append("Due date not entered")
        if not paid: iss.append("Date of deposit not entered")
        elif due and paid > due: iss.append("Deposited %d day(s) after due date %s" % ((paid - due).days, due.strftime("%d-%m-%Y")))
        if key in ("pf", "esic") and key == "pf" and pf_iss: iss.append("%d employee(s) with an ECR problem (missing, extra or amount differs)" % pf_iss)
        if key == "esic" and esic_iss: iss.append("%d employee(s) missing in ESIC list / extra" % esic_iss)
        st, why = _ok(iss); tot_iss[key] = (st == "Issue")
        tot.append([label, round(pay_tot, 2), "" if ch in (None, "") else num(ch), due.strftime("%d-%m-%Y") if due else "", paid.strftime("%d-%m-%Y") if paid else "", st, why])
    # ---- sheet 4: licence by day
    lim = num(hdr.get("licence_limit")); lbasis = hdr.get("licence_basis", "max_day"); s4 = []; over = 0
    if lbasis == "distinct":
        dist = len({e for s in day_present.values() for e in s}); st, why = _ok(["%d different individuals worked vs licence for %g" % (dist, lim)] if lim and dist > lim else [])
        s4.append(["Whole month", dist, lim, max(0, dist - lim), st, why]); over = 1 if st == "Issue" else 0
    else:
        for d in range(1, dim + 1):
            n = len(day_present[str(d)]); ex = max(0, n - lim) if lim else 0
            st, why = _ok(["%d workers present vs licence limit %g (%g above)" % (n, lim, ex)] if ex else [])
            over += (st == "Issue"); s4.append([dt.date(y, m, d).strftime("%d-%m-%Y"), n, lim, ex, st, why])
    # ---- sheet 5: other checks
    s5 = []; other_issues = 0
    def line(name, iss): 
        nonlocal other_issues
        st, why = _ok(iss); other_issues += (st == "Issue"); s5.append([name, st, why or "No difference found"])
    line("Category table has no repeated names", ["Category entered twice: " + ", ".join(dup_c) + " (only the first row is used)"] if dup_c else [])
    base = sum(rate_of(n) * sum(reg[e["emp_id"]] for e in att if (e["category"] or "").strip().lower() == n.strip().lower()) for n in cat_names)
    spc = num(hdr.get("svc_pct")); sb = hdr.get("svc_billed")
    if sb not in (None, "") and spc:
        exp = round(base * spc / 100, 2); line("Service charge (%g%% on payable wages)" % spc, ["Billed ₹%s vs ₹%s recomputed on payable wages ₹%s (difference ₹%s)" % (inr(num(sb)), inr(exp), inr(base), inr(num(sb) - exp))] if abs(num(sb) - exp) > 1 else [])
    else: line("Service charge", ["Service charge % or amount billed not entered"])
    ot = sum(e.get("ot_hours") or 0 for e in att); otb = hdr.get("ot_hours_billed")
    if otb in (None, ""): line("Overtime hours", [] if not ot else ["Register shows %g OT hours but billed hours not entered" % ot])
    else: line("Overtime hours", ["Billed %g hours vs %g in register" % (num(otb), ot)] if num(otb) > ot + 1e-9 else [])
    few = [e["emp_id"] for e in att if e.get("days") and reg[e["emp_id"]] > dim - 4]
    line("Weekly off (fewer than 4 off days in the month)", ["%d worker(s) worked more than %d days: %s" % (len(few), dim - 4, ", ".join(few[:8]) + ("…" if len(few) > 8 else ""))] if few else [])
    dupu, dupb = {}, {}
    for p in pay:
        if p["uan"]: dupu.setdefault(p["uan"], []).append(p["emp_id"])
        if p["bank"]: dupb.setdefault(p["bank"], []).append(p["emp_id"])
    dd_ = ["UAN %s used by %s" % (k, ", ".join(v)) for k, v in dupu.items() if len(v) > 1] + ["Bank a/c %s used by %s" % (k, ", ".join(v)) for k, v in dupb.items() if len(v) > 1]
    line("Duplicate UAN / bank account (ghost workers)", dd_)
    hc = num(hdr.get("approved_headcount")); n_ind = len(payroll_ids or {e["emp_id"] for e in att})
    lf, lt = pdate(hdr.get("_lic_from")), pdate(hdr.get("_lic_to"))
    if lf or lt:
        ms, me = dt.date(y, m, 1), dt.date(y, m, dim)
        line("Labour licence valid for the whole service month", ["Licence valid %s to %s; service month %s-%02d" % (lf.strftime("%d-%m-%Y") if lf else "?", lt.strftime("%d-%m-%Y") if lt else "?", y, m)] if ((lf and lf > ms) or (lt and lt < me)) else [])
    line("Headcount vs headcount approved in PO", ["%d individuals vs %g approved" % (n_ind, hc)] if hc and n_ind > hc else [])
    wp = pdate(hdr.get("wages_paid_on")) or max([pdate(p["paid_on"]) for p in pay if pdate(p["paid_on"])] or [None]); our = pdate(our_payment)
    tl = []
    if our and wp and our < wp: tl.append("Contractor paid on %s, before wages were paid on %s" % (our.strftime("%d-%m-%Y"), wp.strftime("%d-%m-%Y")))
    for lab, k in (("PF", "pf_paid_on"), ("ESIC", "esic_paid_on")):
        pp = pdate(hdr.get(k))
        if our and pp and our < pp: tl.append("Contractor paid before %s deposit (%s)" % (lab, pp.strftime("%d-%m-%Y")))
    line("Our payment to contractor made after proof of wages and statutory deposit", tl)
    for k, lab in (("welfare", "Welfare / uniform / PPE billed only as allowed"), ("rate_dates", "Rates changed from the effective date if revised"), ("paymode", "Wages paid through bank"), ("tds_gst", "TDS and GST on the manpower bill correct"), ("category_mix", "Category billed matches work done (appointment letters)"), ("gate", "Gate / biometric log agrees with attendance")):
        mm = (mp.get("manual") or {}).get(k) or {}
        s = mm.get("status", "Not checked"); line(lab, [] if s in ("OK", "Not applicable") else [("Marked Issue: " + mm.get("remark", "")) if s == "Issue" else "Not checked yet"])
        if s == "Not checked": s5[-1][1] = "Not checked"; other_issues -= 1
    # ---- summary
    days_diff = [r for r in s1 if r[11] == "Issue" and any(w in r[12] for w in ("Declared", "Billed", "Payroll"))]
    summary = []
    if days_diff: summary.append(("mp_attendance", "; ".join("%s: %s" % (r[0], r[12]) for r in days_diff)[:600]))
    if tot_ex > 1 or any("Invoice rate" in r[12] for r in s1): summary.append(("mp_rate", "Billed ₹%s vs payable at %s rate on register days ₹%s: excess ₹%s (days ₹%s + rate ₹%s)." % (inr(sum(r[8] for r in s1)), "PO" if basis != "invoice" else "invoice", inr(sum(r[9] for r in s1)), inr(tot_ex), inr(tot_days_ex), inr(tot_rate_ex))))
    if wage_issues: summary.append(("mp_wages", "%d of %d workers have wage differences (late / short / excess / missing)." % (wage_issues, len(ids_all))))
    if tot_iss["pf"] or pf_iss:
        det = "; ".join("%s (%s): %s" % (r[1], r[0], r[9]) for r in s3 if r[8] == "Issue" and r[1])
        summary.append(("mp_pf", (next((r[6] for r in tot if r[0].startswith("PF")), "") + ((" | " + det) if det else ""))[:900]))
    if tot_iss["esic"] or esic_iss: summary.append(("mp_esic", next((r[6] for r in tot if r[0].startswith("ESIC")), "")))
    if tot_iss["pt"]: summary.append(("mp_pt", next((r[6] for r in tot if r[0].startswith("Prof")), "")))
    if over: summary.append(("mp_licence", "%d day(s) above the licence limit of %g." % (over, lim) if lbasis != "distinct" else s4[0][5]))
    if other_issues: summary.append(("mp_other", "; ".join("%s: %s" % (r[0], r[2]) for r in s5 if r[1] == "Issue")[:600]))
    return {"s1": s1, "s2": s2, "s3": s3, "s3_tot": tot, "s4": s4, "s5": s5, "summary": summary,
            "stats": {"employees": len(ids_all), "register_days": sum(reg.values()), "excess": round(tot_ex, 2), "days_excess": round(tot_days_ex, 2), "rate_excess": round(tot_rate_ex, 2), "licence_days_over": over, "wage_issues": wage_issues}}

def summary_findings(co, txn, mp, doc):
    st = {k: co.setting(k) for k in ("wage_due_day", "pf_due_day", "esic_due_day")}
    try: return reconcile(mp, doc, st, doc.get("last_pay"))["summary"]
    except ValueError: return []

SHEET_HEADS = {
 "s1": ["Category", "Individuals", "Days per register (tool count)", "Declared by auditee", "Payroll days", "Billed days", "PO rate ₹", "Invoice rate ₹", "Billed ₹", "Payable at selected rate on register days ₹", "Excess ₹", "Status", "Exact issue"],
 "s2": ["Emp ID", "Name", "Category", "Days (register)", "Days (payroll)", "Rate ₹/day", "Payable on register days ₹", "Gross wages ₹", "Net paid ₹", "Paid on", "Status", "Exact issue"],
 "s3": ["Emp ID", "Name", "Gross ₹", "PF employee ₹", "In PF ECR", "ESIC employee ₹", "In ESIC return", "PT ₹", "Status", "Exact issue"],
 "s3_tot": ["Statutory total", "Per payroll ₹", "Per challan ₹", "Due date", "Deposited on", "Status", "Exact issue"],
 "s4": ["Date", "Workers present", "Licence limit", "Above limit", "Status", "Exact issue"],
 "s5": ["Check", "Status", "Exact issue"]}

def report_sheets(rec, label=""):
    p = (label + " ") if label else ""
    return [(p + "MP1 Attendance count", SHEET_HEADS["s1"], rec["s1"]), (p + "MP2 Employee-wise", SHEET_HEADS["s2"], rec["s2"]),
            (p + "MP3 Statutory", SHEET_HEADS["s3"], rec["s3"]), (p + "MP3b Statutory totals", SHEET_HEADS["s3_tot"], rec["s3_tot"]),
            (p + "MP4 Licence headcount", SHEET_HEADS["s4"], rec["s4"]), (p + "MP5 Other checks", SHEET_HEADS["s5"], rec["s5"])]
