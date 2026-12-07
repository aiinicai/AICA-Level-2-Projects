"""The 18 forensic tests. Each is a fixed, inspectable Python rule.

Depth = how many sources a test has to join:
  1 Baseline  single-source 'known red flag' tests (what traditional forensic tests do)
  2 Standard  two sources joined
  3 Deep      three or more sources joined: behavioural, cross-source patterns
The risk register decides which depth runs for each risk.
"""
import pandas as pd

from .config import CONFLICTS, SYSTEM_OWNERS, cur


def mny(x):
    return f"{cur()} {x:,.0f}"


def dstr(t):
    return pd.Timestamp(t).strftime("%d %b %Y")


class Ctx:
    def __init__(self, book, p):
        self.b, self.p = book, p
        self.emp = book["Employees"].set_index("emp_id")
        self.vend = book["Vendors"].set_index("vendor_id")
        u = book["Users"]
        self.u2e = dict(zip(u.user_id, u.emp_id))
        self.rights = {r.emp_id: set(str(r.rights).split(";")) if pd.notna(r.rights) else set() for r in u.itertuples()}
        self.primary = {}
        for r in u.itertuples():
            if pd.notna(r.primary_for):
                for s in str(r.primary_for).split(";"):
                    if s:
                        self.primary.setdefault(s, []).append(r.emp_id)
        self.leave = book["Leave"]
        self.acc = book["Accounts"].set_index("account_id")
        self.owner = {a: r.emp_id for a, r in self.acc.iterrows() if pd.notna(r.emp_id) and str(r.emp_id).strip()}
        self._log = None

    def e(self, user):
        return self.u2e.get(user, user)

    def label(self, key):
        kind, ident = key.split(":", 1)
        if kind == "emp":
            return f"{self.emp.loc[ident, 'name']} ({self.emp.loc[ident, 'job']})" if ident in self.emp.index else ident
        if kind == "vendor":
            return self.vend.loc[ident, "name"] if ident in self.vend.index else ident
        if kind == "sys":
            if ident in self.acc.index:
                e = self.owner.get(ident)
                return f"{ident} ({self.emp.loc[e, 'name']})" if e in self.emp.index else f"{ident} ({self.acc.loc[ident, 'type']} account)"
            return ident
        return ident

    def leave_on(self, emp, d):
        lv = self.leave[(self.leave.emp_id == emp) & (self.leave.start <= d) & (self.leave.end >= d)]
        return lv.iloc[0] if len(lv) else None


def F(test, sev, title, detail, entities, money=None, dates=None, edges=None, events=None, bars=None, records=None):
    return dict(test=test, sev=sev, title=title, detail=detail, entities=entities, money=money or {}, records=records or {},
                dates=dates or [], edges=edges or [], events=events or [], bars=bars or [],
                status="flagged", reason="")


def _yes(s):
    return str(s).strip().upper() == "Y"


# =============================================================== BASELINE (depth 1)
def b1(c):
    vc, out = c.b["VendorChanges"], []
    for r in vc[(vc.field == "bank_account") & (~vc.callback_verified.map(_yes))].itertuples():
        ch, ap = c.e(r.changed_by), c.e(r.approved_by)
        v = f"vendor:{r.vendor_id}"
        out.append(F("B1", 2, "Bank change without call-back",
                     f"Bank details of {c.label(v)} were changed on {dstr(r.date)} ({r.change_id}) without call-back verification.",
                     [(v, "vendor"), (f"emp:{ch}", "changer"), (f"emp:{ap}", "approver")], dates=[r.date],
                     edges=[(f"emp:{ch}", v, "changed bank details"), (f"emp:{ap}", v, "approved the change")],
                     events=[dict(lane="Bank-detail change", date=r.date, label=r.change_id, amount=0)]))
    return out, []


def po_bursts(c):
    po, p = c.b["POs"], c.p
    near = po[(po.amount >= p.near_band * p.po_limit) & (po.amount < p.po_limit)].copy()
    near["buyer_emp"] = near.buyer.map(c.e)
    res = []
    for (v, b), g in near.groupby(["vendor_id", "buyer_emp"]):
        g = g.sort_values("date")
        idx, dates, start = list(g.index), list(g.date), 0
        for k in range(1, len(g) + 1):
            if k == len(g) or (dates[k] - dates[k - 1]).days > p.burst_window_days:
                seg = g.loc[idx[start:k]]
                if len(seg) >= p.burst_min:
                    res.append((v, b, seg))
                start = k
    return res


def b2(c):
    out, lim = [], c.p.po_limit
    for v, b, seg in po_bursts(c):
        ap = sorted(set(seg.approved_by.map(c.e)))
        vk, bk = f"vendor:{v}", f"emp:{b}"
        out.append(F("B2", 2, "POs bunched just below the approval limit",
                     f"{c.label(bk)} raised {len(seg)} POs to {c.label(vk)} between {dstr(seg.date.min())} and {dstr(seg.date.max())}, "
                     f"each at {seg.amount.min() / lim:.0%} to {seg.amount.max() / lim:.0%} of the {mny(lim)} approval limit, "
                     f"{mny(seg.amount.sum())} in total.",
                     [(vk, "vendor"), (bk, "buyer")] + [(f"emp:{a}", "approver") for a in ap],
                     money=dict(zip(seg.po_no, seg.amount)), dates=list(seg.date),
                     edges=[(bk, vk, f"raised {len(seg)} POs just below limit")] + [(f"emp:{a}", vk, "approved POs") for a in ap],
                     events=[dict(lane="POs just below the limit", date=r.date, label=r.po_no, amount=r.amount) for r in seg.itertuples()]))
    return out, []


def b3(c):
    pay, out = c.b["Payments"].sort_values("date"), []
    for (v, a), g in pay.groupby(["vendor_id", "amount"]):
        rows = list(g.sort_values("date").itertuples())
        for prev, cur in zip(rows, rows[1:]):
            if (cur.date - prev.date).days <= c.p.dup_window_days:
                same = pd.notna(cur.po_no) and cur.po_no == prev.po_no
                vk = f"vendor:{v}"
                out.append(F("B3", 2, "Duplicate payment",
                             f"Two payments of {mny(a)} were made to {c.label(vk)} {(cur.date - prev.date).days} days apart "
                             f"({prev.pay_id}, {cur.pay_id}){' against the same purchase order ' + str(cur.po_no) if same else ''}.",
                             [(vk, "vendor")], money={cur.pay_id: a}, dates=[prev.date, cur.date],
                             events=[dict(lane="Duplicate payments", date=x.date, label=x.pay_id, amount=a) for x in (prev, cur)]))
    return out, []


def b4(c):
    e = c.b["Employees"]
    e = e[e.status.astype(str).str.lower() == "active"]
    out = []
    for acct, g in e[e.bank_account.duplicated(keep=False)].groupby("bank_account"):
        names = " and ".join(c.label(f"emp:{i}") for i in g.emp_id)
        out.append(F("B4", 3, "Employees paid into one bank account", f"{names} are paid into the same bank account {acct}.",
                     [(f"acct:{acct}", "account")] + [(f"emp:{i}", "subject") for i in g.emp_id],
                     edges=[(f"emp:{i}", f"acct:{acct}", "salary account") for i in g.emp_id]))
    return out, []


def _adj(c):
    a = c.b["InvAdjustments"].copy()
    a["emp"] = a.posted_by.map(c.e)
    return a


def b5(c):
    a, out = _adj(c), []
    big = a[a.value >= c.p.writeoff_threshold]
    for emp, g in big.groupby("emp"):
        k = f"emp:{emp}"
        out.append(F("B5", 1, "Large stock write-offs",
                     f"{c.label(k)} posted {len(g)} write-offs of {mny(c.p.writeoff_threshold)} or more, {mny(g.value.sum())} in total.",
                     [(k, "poster")], money=dict(zip(g.adj_id, g.value)), dates=list(g.timestamp)))
    return out, []


def b6(c):
    out = []
    for r in c.b["Users"].itertuples():
        rights, conf = c.rights[r.emp_id], []
        for A, B in CONFLICTS:
            if rights & A and rights & B:
                conf.append((sorted(rights & A), sorted(rights & B)))
        if not conf:
            continue
        txt = "; ".join(f"{' + '.join(a)} with {' + '.join(b)}" for a, b in conf)
        k = f"emp:{r.emp_id}"
        sev = 3 if any("system_admin" in a + b for a, b in conf) else 2
        f = F("B6", sev, "Conflicting access rights", f"{c.label(k)} holds conflicting rights: {txt}.", [(k, "subject")])
        comp = str(r.compensating_control).strip() if pd.notna(r.compensating_control) else ""
        if comp:
            f["status"], f["reason"] = "cleared", f"Compensating control documented: {comp}"
        out.append(f)
    return out, []


def b7(c):
    so, out = c.b["SalesOrders"], []
    ov = so[so.credit_limit_override.map(_yes)]
    for cust, g in ov.groupby("customer"):
        if len(g) >= c.p.override_repeat:
            ap = sorted(set(g.approved_by.map(c.e)))
            k = f"cust:{cust}"
            out.append(F("B7", 2, "Repeated credit-limit overrides",
                         f"{cust} had its credit limit overridden {len(g)} times ({mny(g.amount.sum())} of orders).",
                         [(k, "customer")] + [(f"emp:{a}", "approver") for a in ap], money=dict(zip(g.so_no, g.amount)),
                         dates=list(g.date), edges=[(f"emp:{a}", k, "approved overrides") for a in ap],
                         events=[dict(lane="Credit-limit overrides", date=r.date, label=r.so_no, amount=r.amount) for r in g.itertuples()]))
    return out, []


def b8(c):
    ex, out = c.b["Expenses"].sort_values("date"), []
    for r in ex[ex.duplicated(["emp_id", "date", "amount", "merchant"], keep="first")].itertuples():
        k = f"emp:{r.emp_id}"
        out.append(F("B8", 1, "Duplicate expense claim",
                     f"{c.label(k)} claimed {mny(r.amount)} at {r.merchant} on {dstr(r.date)} twice (second claim {r.claim_id}).",
                     [(k, "subject")], money={r.claim_id: r.amount}, dates=[r.date]))
    return out, []


def b9(c):
    lic, out = c.b["Licences"], []
    for r in lic.itertuples():
        days = (r.expiry_date - pd.Timestamp(c.p.as_of)).days
        if days <= c.p.licence_warning_days:
            out.append(F("B9", 2, "Licence expired or expiring",
                         f"{r.name} ({r.authority}) {'expired' if days < 0 else 'expires'} on {dstr(r.expiry_date)}.",
                         [(f"event:{r.licence_id}", "subject")]))
    return out, []


# =============================================================== STANDARD (depth 2)
def s1(c):
    out = []
    for r in c.b["VendorChanges"].itertuples():
        if r.field != "bank_account":
            continue
        ch = c.e(r.changed_by)
        dept = c.emp.loc[ch, "dept"] if ch in c.emp.index else ""
        if dept != "Finance":
            v = f"vendor:{r.vendor_id}"
            out.append(F("S1", 3, "Bank change made outside Finance",
                         f"{c.label(f'emp:{ch}')} ({dept}) changed the bank details of {c.label(v)} on {dstr(r.date)} ({r.change_id}); "
                         f"vendor bank changes should be made by Finance.",
                         [(v, "vendor"), (f"emp:{ch}", "changer")], dates=[r.date],
                         edges=[(f"emp:{ch}", v, "changed bank details")]))
    return out, []


def s2(c):
    pay, out = c.b["Payments"], []
    for r in c.b["VendorChanges"].itertuples():
        if r.field != "bank_account":
            continue
        w = pay[(pay.vendor_id == r.vendor_id) & (pay.date >= r.date) & ((pay.date - r.date).dt.days <= c.p.bank_change_pay_days)
                & (pay.bank_account == r.new_value)]
        if not len(w):
            continue
        v, a = f"vendor:{r.vendor_id}", f"acct:{r.new_value}"
        ap = sorted(set(w.approved_by.map(c.e)))
        money = {(x.po_no if pd.notna(x.po_no) else x.pay_id): x.amount for x in w.itertuples()}
        out.append(F("S2", 3, "Payments to a new account right after a bank change",
                     f"{len(w)} payments totalling {mny(w.amount.sum())} went to the new account {r.new_value} of {c.label(v)} "
                     f"within {c.p.bank_change_pay_days} days of the bank change on {dstr(r.date)} ({r.change_id}); first payment {dstr(w.date.min())}.",
                     [(v, "vendor"), (a, "account")] + [(f"emp:{x}", "approver") for x in ap], money=money, dates=list(w.date),
                     edges=[(v, a, f"{len(w)} payments after change")] + [(f"emp:{x}", v, "approved payments") for x in ap],
                     events=[dict(lane="Payments to new account", date=x.date, label=x.pay_id, amount=x.amount) for x in w.itertuples()]
                            + [dict(lane="Bank-detail change", date=r.date, label=r.change_id, amount=0)]))
    return out, []


def zero_runs(c):
    res = []
    for emp, g in c.b["Badge"].sort_values(["emp_id", "month"]).groupby("emp_id"):
        cur, runs = [], []
        for m, dv in zip(g.month, g.days_present):
            if dv == 0:
                cur.append(m)
            else:
                if len(cur) >= c.p.ghost_months:
                    runs.append(cur)
                cur = []
        if len(cur) >= c.p.ghost_months:
            runs.append(cur)
        res += [(emp, r) for r in runs]
    return res


def _payroll_money(c, emp, months):
    pr = c.b["Payroll"]
    x = pr[(pr.emp_id == emp) & (pr.month.isin(months))]
    return dict(zip(x.pay_id, x.net_pay))


def s3(c):
    out = []
    for emp, months in zero_runs(c):
        money = _payroll_money(c, emp, months)
        if not money:
            continue
        k = f"emp:{emp}"
        out.append(F("S3", 2, "On payroll with no attendance",
                     f"{c.label(k)} was paid {mny(sum(money.values()))} for {len(months)} months ({months[0]} to {months[-1]}) with zero badge days.",
                     [(k, "subject")], money=money))
    return out, []


def _conflicted(c):
    return {e for e, r in c.rights.items() if r & {"receive_goods", "issue_goods"}}


def s4(c):
    a, out, conf = _adj(c), [], _conflicted(c)
    x = a[(a.value >= c.p.writeoff_threshold / 2) & (a.emp.isin(conf))]
    for emp, g in x.groupby("emp"):
        k = f"emp:{emp}"
        out.append(F("S4", 2, "Write-offs posted by a user who handles the goods",
                     f"{c.label(k)} can receive and issue goods and also posted {len(g)} write-offs of {mny(c.p.writeoff_threshold / 2)} or more, "
                     f"{mny(g.value.sum())} in total.", [(k, "poster")], money=dict(zip(g.adj_id, g.value)), dates=list(g.timestamp)))
    return out, []


def s5(c):
    so, cn, out = c.b["SalesOrders"], c.b["CreditNotes"], []
    ov = so[so.credit_limit_override.map(_yes)]
    for cust, g in ov.groupby("customer"):
        rev, notes_used = [], []
        for r in g.itertuples():
            n = cn[(cn.so_ref == r.so_no) & (cn.date >= r.date) & ((cn.date - r.date).dt.days <= c.p.reversal_days)]
            if len(n) and n.amount.sum() >= c.p.reversal_share * r.amount:
                rev.append(r)
                notes_used += list(n.itertuples())
        if rev:
            ap = sorted(set(pd.Series([x.approved_by for x in rev]).map(c.e)))
            k = f"cust:{cust}"
            out.append(F("S5", 3, "Credit-limit overrides reversed by credit notes",
                         f"{len(rev)} orders from {cust} ({mny(sum(x.amount for x in rev))}) were released by a credit-limit override and then "
                         f"reversed by credit notes within {c.p.reversal_days} days.",
                         [(k, "customer")] + [(f"emp:{a}", "approver") for a in ap], money={x.so_no: x.amount for x in rev},
                         dates=[x.date for x in rev], edges=[(f"emp:{a}", k, "approved overrides") for a in ap],
                         events=[dict(lane="Credit-limit overrides", date=x.date, label=x.so_no, amount=x.amount) for x in rev]
                                + [dict(lane="Credit notes", date=n.date, label=n.cn_no, amount=n.amount) for n in notes_used]))
    return out, []


# =============================================================== DEEP (depth 3)
def d1(c):
    out, clear = [], []
    dl = c.b["Delegations"]
    for r in c.b["VendorChanges"].itertuples():
        if r.field != "bank_account":
            continue
        ap = c.e(r.approved_by)
        for pr in c.primary.get("vendor_change", []):
            lv = c.leave_on(pr, r.date)
            if lv is None or ap == pr:
                continue
            v = f"vendor:{r.vendor_id}"
            ok_del = dl[(dl.primary_emp == pr) & (dl.delegate_emp == ap) & (dl.scope == "vendor_change")
                        & (dl.valid_from <= r.date) & (dl.valid_to >= r.date)]
            verified = _yes(r.callback_verified)
            bars = [dict(lane="Finance Manager on leave", start=lv.start, end=lv.end, label=f"{c.emp.loc[pr, 'name']} on leave")]
            if len(ok_del) and verified:
                f = F("D1", 3, "Bank change approved during approver leave", f"The bank change for {c.label(v)} ({r.change_id}, {dstr(r.date)}) "
                      f"fell during {c.emp.loc[pr, 'name']}'s leave but was approved by an authorised delegate under {ok_del.iloc[0].deleg_id} "
                      f"and was call-back verified.", [(v, "vendor"), (f"emp:{ap}", "approver")], dates=[r.date], bars=bars)
                f["status"], f["reason"] = "cleared", (f"Written delegation {ok_del.iloc[0].deleg_id} to {c.emp.loc[ap, 'name']} covered the leave "
                                                      f"and the bank details were call-back verified")
                out.append(f)
                clear.append(dict(entity=v, tests=["B1", "S1", "S2"], by="D1", reason=f["reason"]))
            else:
                why = []
                if not len(ok_del):
                    why.append("no written delegation exists")
                if not verified:
                    why.append("no call-back verification")
                ch = c.e(r.changed_by)
                out.append(F("D1", 3, "Bank change approved during approver leave",
                             f"The bank change for {c.label(v)} ({r.change_id}, {dstr(r.date)}) was approved by {c.label(f'emp:{ap}')} while "
                             f"{c.label(f'emp:{pr}')} was on leave ({dstr(lv.start)} to {dstr(lv.end)}); {' and '.join(why)}.",
                             [(v, "vendor"), (f"emp:{ap}", "approver"), (f"emp:{pr}", "primary"), (f"emp:{ch}", "changer")], dates=[r.date],
                             edges=[(f"emp:{ap}", v, "approved change while manager on leave")], bars=bars,
                             events=[dict(lane="Bank-detail change", date=r.date, label=r.change_id, amount=0)]))
    return out, clear


def d2(c):
    emp, vend, vc, out = c.b["Employees"], c.b["Vendors"], c.b["VendorChanges"], []
    for v in vend.itertuples():
        accts = {v.bank_account} | set(vc[vc.vendor_id == v.vendor_id].new_value)
        for a in accts:
            m = emp[emp.bank_account == a]
            if len(m):
                vk = f"vendor:{v.vendor_id}"
                names = " and ".join(c.label(f"emp:{i}") for i in m.emp_id)
                out.append(F("D2", 3, "Vendor bank account is an employee's account",
                             f"The bank account {a} of vendor {c.label(vk)} is also the salary account of {names}.",
                             [(vk, "vendor"), (f"acct:{a}", "account")] + [(f"emp:{i}", "owner") for i in m.emp_id],
                             edges=[(vk, f"acct:{a}", "vendor bank account")] + [(f"emp:{i}", f"acct:{a}", "salary account") for i in m.emp_id]))
    return out, []


def d3(c):
    out = []
    for v, b, seg in po_bursts(c):
        ap = set(seg.approved_by.map(c.e))
        for pr in c.primary.get("po_approval", []):
            on = [c.leave_on(pr, d) is not None for d in seg.date]
            if sum(on) >= max(2, 0.5 * len(seg)) and any(a != pr for a in ap):
                lv = c.leave_on(pr, seg.date.iloc[[i for i, x in enumerate(on) if x][0]])
                vk, bk = f"vendor:{v}", f"emp:{b}"
                out.append(F("D3", 3, "POs below the limit approved while the manager was on leave",
                             f"{len(seg)} POs just below the limit to {c.label(vk)} were approved by "
                             f"{' and '.join(c.label(f'emp:{a}') for a in sorted(ap))} while {c.label(f'emp:{pr}')} was on leave "
                             f"({dstr(lv.start)} to {dstr(lv.end)}).",
                             [(vk, "vendor"), (bk, "buyer")] + [(f"emp:{a}", "approver") for a in sorted(ap)] + [(f"emp:{pr}", "primary")],
                             money=dict(zip(seg.po_no, seg.amount)), dates=list(seg.date),
                             edges=[(f"emp:{a}", vk, "approved POs during leave") for a in sorted(ap)],
                             bars=[dict(lane="Procurement Manager on leave", start=lv.start, end=lv.end, label=f"{c.emp.loc[pr, 'name']} on leave")],
                             events=[dict(lane="POs just below the limit", date=x.date, label=x.po_no, amount=x.amount) for x in seg.itertuples()]))
    return out, []


def d4(c):
    out, clear = [], []
    emp = c.b["Employees"]
    vend_accts = set(c.b["Vendors"].bank_account) | set(c.b["VendorChanges"].new_value)
    for e, months in zero_runs(c):
        start = pd.Timestamp(months[0] + "-01")
        end = pd.Timestamp(months[-1] + "-01") + pd.offsets.MonthEnd(0)
        days = set(pd.date_range(start, end))
        lv = c.leave[c.leave.emp_id == e]
        covered, best = set(), None
        for r in lv.itertuples():
            ov = set(pd.date_range(max(r.start, start), min(r.end, end))) if r.start <= end and r.end >= start else set()
            if len(ov) > (len(covered & ov) if False else 0):
                best = best if best is not None and len(best[1]) >= len(ov) else (r, ov)
            covered |= ov
        pct = len(covered & days) / len(days)
        k = f"emp:{e}"
        money = _payroll_money(c, e, months)
        if not money:
            continue
        if pct >= c.p.ghost_leave_cover:
            r = best[0]
            f = F("D4", 2, "Zero attendance explained by approved leave",
                  f"{c.label(k)} had no attendance for {len(months)} months, but approved {r.type} leave {r.leave_id} ({dstr(r.start)} to {dstr(r.end)}) covers {pct:.0%} of the period.",
                  [(k, "subject")], money=money)
            f["status"], f["reason"] = "cleared", f"Approved {r.type} leave {r.leave_id} ({dstr(r.start)} to {dstr(r.end)}) covers {pct:.0%} of the zero-attendance months"
            out.append(f)
            clear.append(dict(entity=k, tests=["S3"], by="D4", reason=f["reason"]))
        else:
            acct = emp.loc[emp.emp_id == e, "bank_account"].iloc[0]
            shared = emp[(emp.bank_account == acct) & (emp.emp_id != e)]
            notes = []
            if len(shared):
                notes.append(f"shares its bank account with {', '.join(c.label(f'emp:{i}') for i in shared.emp_id)}")
            if acct in vend_accts:
                notes.append("its bank account also belongs to a vendor")
            ents = [(k, "subject")] + ([(f"acct:{acct}", "account")] if notes else [])
            out.append(F("D4", 3, "Ghost-employee profile",
                         f"{c.label(k)} has been paid {mny(sum(money.values()))} over {len(months)} months ({months[0]} to {months[-1]}) with no attendance and "
                         f"no leave covering it ({pct:.0%} covered)" + (f"; the salary account {'; '.join(notes)}." if notes else "."),
                         ents, money=money, edges=[(k, f"acct:{acct}", "salary account")] if notes else []))
    return out, clear


def d5(c):
    a, out, conf = _adj(c), [], _conflicted(c)
    counts = list(c.b["StockCounts"].date)
    p = c.p

    def night(ts):
        return ts.hour >= p.night_start or ts.hour < p.night_end

    def before_count(ts):
        for cd in counts:
            d = (cd.normalize() - ts.normalize()).days
            if 0 < d <= p.precount_days:
                return cd
        return None
    rows = [(r, before_count(r.timestamp)) for r in a.itertuples() if r.emp in conf and night(r.timestamp)]
    rows = [(r, cd) for r, cd in rows if cd is not None]
    for emp in sorted({r.emp for r, _ in rows}):
        mine = [(r, cd) for r, cd in rows if r.emp == emp]
        if len(mine) < 2:
            continue
        cd = mine[0][1]
        k, ek = f"emp:{emp}", f"event:Stock count {dstr(cd)}"
        out.append(F("D5", 3, "Night-time write-offs before a stock count",
                     f"{len(mine)} write-offs totalling {mny(sum(r.value for r, _ in mine))} were posted at night "
                     f"({min(r.timestamp.strftime('%H:%M') for r, _ in mine)} to {max(r.timestamp.strftime('%H:%M') for r, _ in mine)}) in the "
                     f"{p.precount_days} days before the {dstr(cd)} stock count by {c.label(k)}, who can also receive and issue goods.",
                     [(k, "poster"), (ek, "context")], money={r.adj_id: r.value for r, _ in mine}, dates=[r.timestamp for r, _ in mine],
                     edges=[(k, ek, "wrote off stock before the count")],
                     events=[dict(lane="Night-time write-offs", date=r.timestamp, label=r.adj_id, amount=r.value) for r, _ in mine]
                            + [dict(lane="Stock count", date=cd, label="Stock count", amount=0)]))
    return out, []


# =============================================================== CYBERSECURITY AND DATA PROTECTION
def _yn(v):
    return str(v).strip().upper() == "Y"


def _blank(v):
    return v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() in ("", "nan", "NaT", "None")


def _night(c, ts):
    return ts.hour >= c.p.night_start or ts.hour < c.p.night_end


def log_enriched(c):
    """Access log with: ok (successful) and new_loc (first time this account is seen at this place, after enough history)."""
    if c._log is not None:
        return c._log
    df = c.b["AccessLog"].sort_values("timestamp").reset_index(drop=True)
    df["ok"] = df.result.astype(str).str.lower().eq("success")
    flags, seen, nok = [], {}, {}
    for r in df.itertuples():
        s, k = seen.setdefault(r.account_id, set()), nok.get(r.account_id, 0)
        flags.append(bool(r.ok and k >= c.p.new_location_min_logins and r.location not in s))
        if r.ok:
            s.add(r.location)
            nok[r.account_id] = k + 1
    df["new_loc"] = flags
    c._log = df
    return df


def _sys_ents(c, acct):
    ents = [(f"sys:{acct}", "subject")]
    if acct in c.owner:
        ents.append((f"emp:{c.owner[acct]}", "subject"))
    return ents


def b10(c):
    out = []
    for r in c.b["Accounts"].itertuples():
        priv, ext = _yn(r.privileged), str(r.type).lower() == "contractor"
        if _yn(r.mfa_enabled) or not (priv or ext) or str(r.status).lower() != "active":
            continue
        k = f"sys:{r.account_id}"
        f = F("B10", 3 if priv else 2, "Privileged or external account without MFA",
              f"{c.label(k)} is {'a privileged account' if priv else 'an external (contractor) account'} with no multi-factor authentication.",
              _sys_ents(c, r.account_id))
        if not _blank(r.mfa_exception):
            f["status"], f["reason"] = "cleared", f"Documented exception: {r.mfa_exception}"
        out.append(f)
    return out, []


def b11(c):
    df, out = log_enriched(c), []
    fails = df[~df.ok]
    for acct, g in fails.groupby("account_id"):
        ts, i = list(g.timestamp), 0
        while i < len(ts):
            k = i
            while k + 1 < len(ts) and (ts[k + 1] - ts[i]).total_seconds() <= c.p.failed_burst_minutes * 60:
                k += 1
            if k - i + 1 >= c.p.failed_burst_count:
                t0, t1 = ts[i], ts[k]
                after = df[(df.account_id == acct) & df.ok & (df.timestamp > t1) & (df.timestamp <= t1 + pd.Timedelta(minutes=30))]
                ev = [dict(lane="Failed-login burst", date=t0, label=f"{k - i + 1} failed logins", amount=0)]
                txt = f"{k - i + 1} failed logins on {c.label(f'sys:{acct}')} between {t0:%H:%M} and {t1:%H:%M} on {dstr(t0)}"
                if len(after):
                    a = after.iloc[0]
                    txt += f", then a successful login at {a.timestamp:%H:%M} from {a.location}"
                    ev.append(dict(lane="Login from a new location" if a.new_loc else "Login after the burst", date=a.timestamp, label="Success", amount=0))
                out.append(F("B11", 3 if len(after) else 2, "Failed-login burst", txt + ".", _sys_ents(c, acct), dates=[t0], events=ev))
                i = k + 1
            else:
                i += 1
    return out, []


def s6(c):
    emp = c.b["Employees"]
    if "exit_date" not in emp.columns:
        return [], []
    gone = emp[emp.exit_date.notna()].set_index("emp_id")
    rows = [r for r in c.b["Accounts"].itertuples() if not _blank(r.emp_id) and r.emp_id in gone.index and str(r.status).lower() == "active"]
    if not rows:
        return [], []
    ents, lines, ev = [], [], []
    for r in rows:
        ex = gone.loc[r.emp_id, "exit_date"]
        days = (pd.Timestamp(c.p.as_of) - ex).days
        lines.append(f"{r.account_id} ({c.emp.loc[r.emp_id, 'name']}, left {dstr(ex)}, {days} days ago)")
        ents += _sys_ents(c, r.account_id)
        ev.append(dict(lane="Leaver exit date", date=ex, label=f"{r.account_id} left", amount=0))
    return [F("S6", 2, "Accounts of leavers still active", f"{len(rows)} accounts of people who have left are still active: " + "; ".join(lines) + ".", ents, dates=[e["date"] for e in ev], events=ev)], []


def s7(c):
    df, out = log_enriched(c), []
    priv = {a for a, r in c.acc.iterrows() if _yn(r.privileged)}
    for r in df[df.new_loc & df.account_id.isin(priv)].itertuples():
        out.append(F("S7", 3, "Privileged login from a new location",
                     f"{c.label(f'sys:{r.account_id}')} (privileged) logged in to {r.system} from a place never used before ({r.location}) at {r.timestamp:%H:%M} on {dstr(r.timestamp)}.",
                     _sys_ents(c, r.account_id), dates=[r.timestamp],
                     events=[dict(lane="Login from a new location", date=r.timestamp, label=f"{r.account_id} from {r.location}", amount=0)]))
    return out, []


def d6(c):
    emp, df, out = c.b["Employees"], log_enriched(c), []
    if "exit_date" not in emp.columns:
        return out, []
    gone = emp[emp.exit_date.notna()].set_index("emp_id")
    for acct, e in c.owner.items():
        if e not in gone.index:
            continue
        ex = gone.loc[e, "exit_date"]
        use = df[(df.account_id == acct) & df.ok & (df.timestamp >= ex + pd.Timedelta(days=1))]
        if len(use):
            out.append(F("D6", 3, "Leaver's account used after leaving",
                         f"{c.label(f'sys:{acct}')} had {len(use)} successful login(s) after {c.emp.loc[e, 'name']} left on {dstr(ex)}, the latest at {use.timestamp.max():%H:%M} on {dstr(use.timestamp.max())}.",
                         _sys_ents(c, acct), dates=list(use.timestamp),
                         events=[dict(lane="Leaver exit date", date=ex, label="Left", amount=0)] +
                                [dict(lane="Login after leaving", date=x.timestamp, label=f"{acct} login", amount=0) for x in use.itertuples()]))
    return out, []


def d7(c):
    df, out, sens = log_enriched(c), [], set(c.p.sensitive_systems)
    hits = {}
    for r in df[df.ok & df.system.isin(sens)].itertuples():
        e = c.owner.get(r.account_id)
        if not e:
            continue
        lv = c.leave_on(e, r.timestamp.normalize())
        if lv is not None and (_night(c, r.timestamp) or r.new_loc):
            hits.setdefault(r.account_id, []).append((r, lv))
    for acct, items in hits.items():
        e, lv = c.owner[acct], items[0][1]
        why = sorted({("at night" if _night(c, r.timestamp) else "") + (" and " if _night(c, r.timestamp) and r.new_loc else "") + ("from a new location" if r.new_loc else "") for r, _ in items})
        out.append(F("D7", 3, "Login to a sensitive system while the owner was on leave",
                     f"{c.label(f'sys:{acct}')} logged in to {', '.join(sorted({r.system for r, _ in items}))} {len(items)} time(s) while {c.emp.loc[e, 'name']} was on leave "
                     f"({dstr(lv.start)} to {dstr(lv.end)}): {'; '.join(why)}, e.g. {items[0][0].timestamp:%H:%M} on {dstr(items[0][0].timestamp)} from {items[0][0].location}.",
                     _sys_ents(c, acct), dates=[r.timestamp for r, _ in items],
                     bars=[dict(lane="Owner on leave", start=lv.start, end=lv.end, label=f"{c.emp.loc[e, 'name']} on leave")],
                     events=[dict(lane="Login while owner on leave", date=r.timestamp, label=f"{acct} {r.system}", amount=0) for r, _ in items]))
    return out, []


def _exports(c):
    da = c.b["DataAccess"]
    return da[(da.action.astype(str).str.lower() == "export") & (da.records >= c.p.bulk_export_records)]


def _export_finding(c, test, sev, title, detail, r, extra_ents=None, events=None, extra_edges=None):
    ents = _sys_ents(c, r.account_id) + [(f"data:{r.dataset}", "context")] + (extra_ents or [])
    return F(test, sev, title, detail, ents, records={f"export:{r.access_id}": int(r.records)}, dates=[r.timestamp],
             edges=[(f"sys:{r.account_id}", f"data:{r.dataset}", f"exported {int(r.records):,} records")] + (extra_edges or []),
             events=(events or []) + [dict(lane="Bulk export", date=r.timestamp, label=f"{int(r.records):,} records", amount=r.records)])


def b12(c):
    out = []
    for r in _exports(c).itertuples():
        if _blank(r.ticket):
            out.append(_export_finding(c, "B12", 3 if r.records >= 10 * c.p.bulk_export_records else 2, "Bulk export of personal data with no approval",
                                       f"{c.label(f'sys:{r.account_id}')} exported {int(r.records):,} {r.dataset} records from {r.system} at {r.timestamp:%H:%M} on {dstr(r.timestamp)} with no approved ticket.", r))
    return out, []


def s8(c):
    out = []
    for r in _exports(c).itertuples():
        e = c.owner.get(r.account_id)
        dept = c.emp.loc[e, "dept"] if e in c.emp.index else ""
        allowed = SYSTEM_OWNERS.get(r.system)
        if allowed and dept not in allowed:
            who = f"a {c.acc.loc[r.account_id, 'type'].lower()} account" if not e else f"the {dept} department"
            out.append(_export_finding(c, "S8", 3, "Bulk export by an account outside the data's business owners",
                                       f"{c.label(f'sys:{r.account_id}')} ({who}) exported {int(r.records):,} {r.system} records, but only {', '.join(sorted(allowed))} own that data.", r))
    return out, []


def d8(c):
    df, out = log_enriched(c), []
    fails = df[~df.ok]
    for r in _exports(c).itertuples():
        prior = df[(df.account_id == r.account_id) & df.ok & (df.timestamp <= r.timestamp) & (df.timestamp >= r.timestamp - pd.Timedelta(hours=c.p.export_window_hours))]
        if not len(prior):
            continue
        lg = prior.iloc[-1]
        why = []
        if lg.new_loc:
            why.append(f"the login came from a new location ({lg.location})")
        nf = len(fails[(fails.account_id == r.account_id) & (fails.timestamp < lg.timestamp) & (fails.timestamp >= lg.timestamp - pd.Timedelta(hours=1))])
        if nf >= c.p.failed_burst_count:
            why.append(f"it followed {nf} failed logins")
        e = c.owner.get(r.account_id)
        lv = c.leave_on(e, lg.timestamp.normalize()) if e else None
        if lv is not None:
            why.append(f"the owner was on leave ({dstr(lv.start)} to {dstr(lv.end)})")
        if why:
            bars = [dict(lane="Owner on leave", start=lv.start, end=lv.end, label=f"{c.emp.loc[e, 'name']} on leave")] if lv is not None else []
            f = _export_finding(c, "D8", 3, "Bulk export right after an anomalous login",
                                f"{int(r.records):,} records were exported from {r.system} at {r.timestamp:%H:%M} on {dstr(r.timestamp)}, "
                                f"{(r.timestamp - lg.timestamp).total_seconds() / 60:.0f} minutes after a login by {c.label(f'sys:{r.account_id}')}: " + "; ".join(why) + ".", r,
                                events=[dict(lane="Login from a new location" if lg.new_loc else "Login while owner on leave", date=lg.timestamp, label=f"{r.account_id} login", amount=0)])
            f["bars"] = bars
            out.append(f)
    return out, []


def b13(c):
    d, out = c.b["DSR"], []
    asof = pd.Timestamp(c.p.as_of)
    late, lines = [], []
    for r in d.itertuples():
        end = r.closed_date if pd.notna(r.closed_date) else asof
        if end > r.due_date:
            days = (end - r.due_date).days
            state = f"closed {days} days late" if pd.notna(r.closed_date) else f"still open, {days} days overdue"
            if not _blank(r.extension_note):
                f = F("B13", 2, "Data-subject request answered late", f"Request {r.request_id} was {state}.", [("data:DSR register", "subject")])
                f["status"], f["reason"] = "cleared", f"Documented extension: {r.extension_note}"
                out.append(f)
            else:
                late.append(r)
                lines.append(f"{r.request_id} ({state})")
    if late:
        out.append(F("B13", 2, "Data-subject requests answered late",
                     f"{len(late)} of {len(d)} data-subject requests missed the deadline: " + "; ".join(lines) + ".",
                     [("data:DSR register", "subject")], dates=[x.due_date for x in late],
                     events=[dict(lane="Request deadline missed", date=x.due_date, label=x.request_id, amount=0) for x in late]))
    return out, []


def b14(c):
    r_, out = c.b["Retention"], []
    asof = pd.Timestamp(c.p.as_of)
    bad = []
    for r in r_.itertuples():
        age = (asof - r.oldest_record_date).days / 365.25
        if r.records_over_retention > 0 and age > r.retention_years:
            if not _blank(r.hold_note):
                f = F("B14", 2, "Personal data kept beyond retention", f"{r.dataset}: {int(r.records_over_retention):,} records past the {r.retention_years:g}-year retention.", [("data:Retention schedule", "subject")])
                f["status"], f["reason"] = "cleared", f"Retention suspended: {r.hold_note}"
                out.append(f)
            else:
                bad.append((r, age))
    if bad:
        out.append(F("B14", 2, "Personal data kept beyond retention",
                     "Personal data is held past its retention period: " + "; ".join(f"{r.dataset} ({int(r.records_over_retention):,} records, oldest {dstr(r.oldest_record_date)}, retention {r.retention_years:g} years)" for r, _ in bad) + ".",
                     [("data:Retention schedule", "subject")], records={f"retention:{r.dataset}": int(r.records_over_retention) for r, _ in bad}))
    return out, []


def b15(c):
    inc, out = c.b["Incidents"], []
    for r in inc[inc.personal_data.map(_yn)].itertuples():
        end = r.regulator_notified_at if pd.notna(r.regulator_notified_at) else pd.Timestamp(c.p.as_of)
        hrs = (end - r.detected_at).total_seconds() / 3600
        if hrs > c.p.notify_hours:
            ents = [(f"incident:{r.incident_id}", "context")]
            ents += _sys_ents(c, r.linked_account) if not _blank(r.linked_account) else [(f"incident:{r.incident_id}", "subject")]
            out.append(F("B15", 3 if r.records_affected >= c.p.records_material else 2, "Personal-data breach notified late",
                         f"Incident {r.incident_id} ({r.type}, {int(r.records_affected):,} records) was notified to the regulator {hrs:.0f} hours after detection; the limit is {c.p.notify_hours} hours.",
                         ents, dates=[r.detected_at],
                         edges=[(f"sys:{r.linked_account}", f"incident:{r.incident_id}", "incident linked to this account")] if not _blank(r.linked_account) else [],
                         events=[dict(lane="Incident detected", date=r.detected_at, label=r.incident_id, amount=0)] +
                                ([dict(lane="Regulator notified", date=r.regulator_notified_at, label=f"{hrs:.0f} h later", amount=0)] if pd.notna(r.regulator_notified_at) else [])))
    return out, []


def d9(c):
    inc, da, out = c.b["Incidents"], c.b["DataAccess"], []
    for r in inc[inc.personal_data.map(_yn)].itertuples():
        if _blank(r.linked_account):
            continue
        ex = da[(da.account_id == r.linked_account) & (da.action.astype(str).str.lower() == "export") & (da.records >= c.p.bulk_export_records) & (da.timestamp <= r.detected_at)]
        if not len(ex):
            continue
        e = ex.sort_values("timestamp").iloc[-1]
        lag = (r.detected_at - e.timestamp).days
        if lag > c.p.detect_days:
            note = ""
            if pd.notna(r.regulator_notified_at):
                note = f"; it was then notified to the regulator {(r.regulator_notified_at - r.detected_at).total_seconds() / 3600:.0f} hours after detection"
            out.append(_export_finding(c, "D9", 3, "Breach detected long after the data left",
                                       f"Incident {r.incident_id} was detected {lag} days after {c.label(f'sys:{r.linked_account}')} exported {int(e.records):,} {e.dataset} records ({dstr(e.timestamp)}){note}.", e,
                                       extra_ents=[(f"incident:{r.incident_id}", "context")],
                                       extra_edges=[(f"sys:{r.linked_account}", f"incident:{r.incident_id}", "incident linked to this account")],
                                       events=[dict(lane="Incident detected", date=r.detected_at, label=r.incident_id, amount=0)]))
    return out, []


# id, name, risk, depth, sources, function
TESTS = [
    ("B1", "Bank change without call-back", "R02", 1, ["Vendor changes"], b1),
    ("B2", "POs bunched just below the approval limit", "R01", 1, ["Purchase orders"], b2),
    ("B3", "Duplicate payment to a vendor", "R08", 1, ["Payments"], b3),
    ("B4", "Employees sharing a bank account", "R03", 1, ["Employees"], b4),
    ("B5", "Large stock write-offs", "R04", 1, ["Inventory adjustments"], b5),
    ("B6", "Conflicting access rights", "R07", 1, ["Users"], b6),
    ("B7", "Repeated credit-limit overrides", "R05", 1, ["Sales orders"], b7),
    ("B8", "Duplicate expense claims", "R06", 1, ["Expenses"], b8),
    ("B9", "Licences expired or expiring", "R10", 1, ["Licences"], b9),
    ("S1", "Bank change made outside Finance", "R02", 2, ["Vendor changes", "Employees"], s1),
    ("S2", "Payments right after a bank change", "R08", 2, ["Vendor changes", "Payments"], s2),
    ("S3", "On payroll with no attendance", "R03", 2, ["Payroll", "Badge"], s3),
    ("S4", "Write-offs by a user who handles the goods", "R04", 2, ["Inventory adjustments", "Users"], s4),
    ("S5", "Overrides reversed by credit notes", "R05", 2, ["Sales orders", "Credit notes"], s5),
    ("D1", "Bank change approved during approver leave", "R02", 3, ["Vendor changes", "Leave", "Delegations", "Users"], d1),
    ("D2", "Vendor account is an employee's account", "R01", 3, ["Vendors", "Vendor changes", "Employees"], d2),
    ("D3", "PO burst approved during manager leave", "R01", 3, ["Purchase orders", "Leave", "Users"], d3),
    ("D4", "Ghost-employee profile", "R03", 3, ["Payroll", "Badge", "Leave", "Employees", "Vendors"], d4),
    ("D5", "Night write-offs before a stock count", "R04", 3, ["Inventory adjustments", "Stock counts", "Users"], d5),
    ("B10", "Privileged or external account without MFA", "R11", 1, ["Accounts"], b10),
    ("B11", "Failed-login burst", "R11", 1, ["Access log"], b11),
    ("S6", "Accounts of leavers still active", "R11", 2, ["Accounts", "Employees"], s6),
    ("S7", "Privileged login from a new location", "R11", 2, ["Access log", "Accounts"], s7),
    ("D6", "Leaver's account used after leaving", "R11", 3, ["Access log", "Accounts", "Employees"], d6),
    ("D7", "Sensitive-system login while the owner was on leave", "R11", 3, ["Access log", "Accounts", "Leave"], d7),
    ("B12", "Bulk personal-data export with no approval", "R12", 1, ["Data access"], b12),
    ("B13", "Data-subject requests answered late", "R12", 1, ["Data-subject requests"], b13),
    ("B14", "Personal data kept beyond retention", "R12", 1, ["Retention schedule"], b14),
    ("B15", "Personal-data breach notified late", "R12", 1, ["Incidents"], b15),
    ("S8", "Bulk export by an account outside the data's owners", "R12", 2, ["Data access", "Accounts", "Employees"], s8),
    ("D8", "Bulk export right after an anomalous login", "R12", 3, ["Data access", "Access log", "Leave", "Accounts"], d8),
    ("D9", "Breach detected long after the data left", "R12", 3, ["Incidents", "Data access", "Access log"], d9),
]


# Is the test about a CONTROL (did it exist or operate?) or about FORENSIC evidence (does the data show misuse, and who is connected)?
# Control signals show where the door is unlocked; forensic indicators show whether anyone walked through.
KIND = {t: "Control signal" for t in ("B1", "B6", "B7", "B9", "B10", "B13", "B14", "B15", "S1", "S6", "S8")}
KIND.update({t[0]: "Forensic indicator" for t in TESTS if t[0] not in KIND})
