"""Deterministic payroll rule engine (EPF, ESIC, TDS). No AI, no floats."""
import calendar
from datetime import date

from .money import D, ZERO, rnd, ceil_rupee
from .tax import annual_tax, monthly_tds
from .validation import E, W

EARN_HEADS = ["basic", "da", "hra", "special_allowance", "conveyance", "incentive", "bonus"] + \
             [f"other_earning_{i}" for i in range(1, 6)]
NON_PRORATED = ("incentive", "bonus")   # paid as entered for the month; not reduced for days worked
DED_HEADS = [f"other_deduction_{i}" for i in range(1, 4)]

DEFAULT_CONFIG = {
    "proration": "calendar",        # "calendar" (days in month) or "fixed30"
    "pf_wage_mode": "basic_da",     # "basic_da" (PF on Basic only) or "labour_code" (>= 50% of gross)
    # Professional Tax slabs on the month's gross: (upper limit inclusive, tax). None = no upper limit.
    "pt_slabs": [["15000", "0"], ["20000", "150"], [None, "200"]],
    "pf_heads": ["basic"],       # EPF is on Basic salary only (DA excluded)
    "tds_rounding": "rupee",        # "rupee" or "paise"
    "variance_threshold": "0.4",
    "verify_grace_days": 30,
}


def months_remaining(month, exiting=False):
    """Months left in the FY including the current one (Apr = 12 ... Mar = 1)."""
    if exiting:
        return 1
    return 16 - month if month >= 4 else 4 - month


def esic_period(year, month):
    """Contribution period key: 'YYYY-04' (Apr-Sep) or 'YYYY-10' (Oct-Mar)."""
    if 4 <= month <= 9:
        return f"{year}-04"
    return f"{year if month >= 10 else year - 1}-10"


def fy_start_year(year, month):
    return year if month >= 4 else year - 1


def compute_employee(emp, m, ctx):
    """Returns (result dict | None, [Msg]). `ctx` carries year, month, rates, config,
    ytd_gross, ytd_tds (before this month), esic_locked (covered earlier this period)."""
    code, msgs = emp["code"], []
    y, mo, rt, cfg = ctx["year"], ctx["month"], ctx["rates"], ctx["config"]
    dim = calendar.monthrange(y, mo)[1]
    first, last = date(y, mo, 1), date(y, mo, dim)

    # ---- attendance & employment window --------------------------------
    doj, dol = m["doj"], m["dol"]
    if (doj and doj > last) or (dol and dol < first):
        if emp["days"] > 0:
            msgs.append(E("E-07", code, "days_worked", "employee was not employed in this pay month but days > 0"))
            return None, msgs
    start = max(first, doj) if doj else first
    end = min(last, dol) if dol else last
    window = max(0, (end - start).days + 1)
    days = emp["days"]
    if days > dim:
        msgs.append(E("E-05", code, "days_worked", f"days worked {days} exceeds {dim} days in month"))
        return None, msgs
    paid = days
    if days > window:
        paid = D(window)
        msgs.append(W("W-06", code, "days_worked", f"days worked {days} clamped to {window} (joining/exit window)"))
    if paid == 0:
        msgs.append(W("W-05", code, "days_worked", "zero paid days"))
    exiting = bool(dol and first <= dol <= last)
    base = D(dim) if cfg["proration"] == "calendar" else D(30)
    factor_days = min(paid, base)

    # ---- earnings ------------------------------------------------------
    full = {h: emp["earn"].get(h, ZERO) for h in EARN_HEADS}
    earned = {h: (rnd(v, 0) if h in NON_PRORATED else rnd(v * factor_days / base, 0)) for h, v in full.items()}
    gross = sum(earned.values(), ZERO)
    full_recurring = sum((v for h, v in full.items() if h not in NON_PRORATED), ZERO)
    full_gross = full_recurring   # one-off incentive/bonus does not decide ESIC cover or the TDS projection
    extra_pay = sum((earned[h] for h in NON_PRORATED), ZERO)
    if extra_pay > 0 and paid == 0:
        msgs.append(W("W-15", code, "incentive/bonus", "incentive/bonus given for an employee with zero paid days"))

    on = last
    # ---- EPF -----------------------------------------------------------
    epf = {"pf_wage": ZERO, "epf_base": ZERO, "eps_wage": ZERO, "epf_emp": ZERO, "eps": ZERO,
           "epf_er_diff": ZERO, "edli": ZERO, "admin": ZERO}
    if m["pf_applicable"] == "Y" and gross > 0:
        ceiling = rt.param("epf_ceiling", on)
        pf_sum = sum((earned.get(h, ZERO) for h in cfg["pf_heads"]), ZERO)
        pf_wage = pf_sum
        if cfg["pf_wage_mode"] == "labour_code":
            floor = rt.param("pf_wage_floor_pct", on) * gross
            if floor > pf_sum:
                pf_wage = floor
                if rt.param("pf_wage_floor_pct", on) > 0:
                    msgs.append(W("W-09", code, "pf_wage", "PF wage raised to 50% of gross (Labour Code rule)"))
        pf_wage = rnd(pf_wage, 0)
        capped = min(pf_wage, ceiling)
        base_w = pf_wage if m["pf_option"] == "ACTUAL" else capped
        epf_emp = rnd(rt.param("epf_employee_rate", on) * base_w, 0)
        er_total = rnd(rt.param("epf_employer_rate", on) * base_w, 0)
        eps = rnd(rt.param("eps_rate", on) * capped, 0) if m["eps_member"] == "Y" else ZERO
        eps = min(eps, er_total)
        epf.update(pf_wage=pf_wage, epf_base=base_w, eps_wage=capped, epf_emp=epf_emp, eps=eps,
                   epf_er_diff=er_total - eps,
                   edli=rnd(rt.param("edli_rate", on) * capped, 0),
                   admin=rnd(rt.param("epf_admin_rate", on) * capped, 0))
        if not m["uan"]:
            msgs.append(W("W-02", code, "uan", "UAN missing for PF member"))

    # ---- ESIC ----------------------------------------------------------
    esic = {"covered": False, "wages": ZERO, "emp": ZERO, "er": ZERO, "reason": "", "period": esic_period(y, mo)}
    ceil_ = rt.param("esic_ceiling_disability" if m["disability"] == "Y" else "esic_ceiling", on)
    eligible = full_gross <= ceil_ and full_gross > 0
    if eligible or ctx["esic_locked"]:
        esic["covered"] = True
        esic["reason"] = "ELIGIBLE" if eligible else "PERIOD_LOCK"
        if not eligible:
            msgs.append(W("W-07", code, "esic", f"full-month gross {full_gross} exceeds ceiling {ceil_}; "
                                                 "cover continues until the contribution period ends"))
        wages = gross
        if extra_pay > 0:
            msgs.append(W("W-16", code, "esic", f"incentive/bonus {extra_pay} is included in ESIC wages; "
                                                  "confirm this treatment"))
        esic["wages"] = wages
        if wages > 0:
            esic["er"] = ceil_rupee(rt.param("esic_employer_rate", on) * wages)
            exempt = paid > 0 and (wages / paid) <= rt.param("esic_daily_exempt", on)
            if exempt:
                esic["reason"] += "+EMPLOYEE_EXEMPT"
            else:
                esic["emp"] = ceil_rupee(rt.param("esic_employee_rate", on) * wages)
        if not m["esic_ip"]:
            msgs.append(W("W-03", code, "esic_ip", "ESIC IP number missing for covered employee"))

    # ---- Professional Tax ----------------------------------------------
    pt = ZERO
    if gross > 0:
        for limit, amt in cfg["pt_slabs"]:
            if limit is None or gross <= D(limit):
                pt = D(amt)
                break

    # ---- TDS -----------------------------------------------------------
    if emp.get("tds_input") is not None:
        tds = rnd(emp["tds_input"], 2)   # taken as given in the salary file
        tds_calc = {"source": "INPUT"}
    else:
        mr = months_remaining(mo, exiting)
        tp = rt.tax_params(m["regime"], on)
        projected = ctx["ytd_gross"] + gross + (mr - 1) * full_gross + m["prev_income"]
        ded = D(tp["std_deduction"])
        if m["regime"] == "OLD":
            ded += min(m["ded_80c"], D(tp["cap_80c"])) + m["ded_other"]
        taxable = max(ZERO, projected - ded)
        at = annual_tax(taxable, tp, rt.param("cess_rate", on))
        tds = monthly_tds(at["total"], ctx["ytd_tds"], m["prev_tds"], mr, cfg["tds_rounding"])
        if gross == 0:
            tds = ZERO
        tds = min(tds, gross - epf["epf_emp"] - esic["emp"] - pt) if gross > 0 else ZERO
        tds = max(tds, ZERO)
        tds_calc = {"source": "COMPUTED", "months_remaining": mr, "projected_annual": projected,
                    "deductions": ded, "taxable": taxable, "annual_tax": at["total"], "regime": m["regime"]}
    if tds > 0 and not m["pan"]:
        msgs.append(W("W-01", code, "pan", "PAN missing for an employee with TDS"))

    # ---- net pay ------------------------------------------------------
    other_ded = sum(emp["ded"].values(), ZERO)
    total_ded = epf["epf_emp"] + esic["emp"] + pt + tds + other_ded
    net = gross - total_ded
    if net < 0:
        msgs.append(E("E-10", code, "net_pay", f"deductions {total_ded} exceed gross {gross}"))
    if net > 0:
        if not m["bank_account"] or not m["ifsc"]:
            msgs.append(E("E-08", code, "bank", "bank account / IFSC missing"))

    res = {"code": code, "name": emp["name"] or m["name"], "dim": dim, "paid": paid, "ncp": D(dim) - paid,
           "earned": earned, "full": full, "full_gross": full_gross, "gross": gross, "epf": epf, "esic": esic,
           "other_ded": other_ded, "ded_detail": dict(emp["ded"]),
           "tds": tds, "tds_calc": tds_calc, "pt": pt,
           "total_ded": total_ded, "net": net}
    return res, msgs
