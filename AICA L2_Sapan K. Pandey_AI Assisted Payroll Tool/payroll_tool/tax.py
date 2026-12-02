"""Income-tax (s.392 TDS on salary) maths. Pure functions on Decimal."""
from .money import D, ZERO, rnd


def slab_tax(income, slabs):
    tax, lower = ZERO, ZERO
    for upper, rate in slabs:
        up = D(upper) if upper is not None else None
        if income <= lower:
            break
        top = income if up is None else min(income, up)
        tax += (top - lower) * D(rate)
        if up is None:
            break
        lower = up
    return tax


def annual_tax(taxable, tp, cess_rate):
    """Slab tax -> rebate / marginal relief -> surcharge -> cess. Returns a breakdown."""
    t = slab_tax(taxable, tp["slabs"])
    limit, rmax = D(tp["rebate_limit"]), D(tp["rebate_max"])
    rebate = ZERO
    if taxable <= limit:
        rebate = min(t, rmax)
        t -= rebate
    elif tp.get("marginal_relief"):
        capped = min(t, taxable - limit)
        rebate = t - capped
        t = capped
    rate = ZERO
    for thr, r in tp["surcharge"]:
        if taxable > D(thr):
            rate = D(r)
    surcharge = t * rate
    cess = (t + surcharge) * cess_rate
    return {"slab_tax": rnd(slab_tax(taxable, tp["slabs"]), 2), "rebate": rnd(rebate, 2),
            "surcharge": rnd(surcharge, 2), "cess": rnd(cess, 2),
            "total": rnd(t + surcharge + cess, 0)}


def monthly_tds(annual_total, ytd_tds, prev_tds, months_left, rounding="rupee"):
    rem = annual_total - ytd_tds - prev_tds
    if rem <= 0:
        return ZERO
    m = rem / D(months_left)
    return rnd(m, 0) if rounding == "rupee" else rnd(m, 2)
