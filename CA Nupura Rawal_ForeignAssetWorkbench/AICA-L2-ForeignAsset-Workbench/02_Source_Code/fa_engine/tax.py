"""Average rate of Indian income-tax for AY 2026-27 (individuals).

Average rate = income-tax (after rebate, with surcharge and cess) / total income.
It is used only to limit foreign tax credit. It is an estimate for review, not a return computation.
Source: incometaxindia.gov.in rate pages (read December 2026).
"""
from decimal import ROUND_HALF_UP, Decimal

from .reports import rs

D = Decimal
L = D(100000)

NEW_SLABS = [(4, 0), (8, 5), (12, 10), (16, 15), (20, 20), (24, 25), (None, 30)]
OLD_SLABS = {"Below 60": [(2.5, 0), (5, 5), (10, 20), (None, 30)],
             "60 to 79 (resident)": [(3, 0), (5, 5), (10, 20), (None, 30)],
             "80 or more (resident)": [(5, 0), (10, 20), (None, 30)]}


def _round(x, places="1"):
    return x.quantize(D(places), rounding=ROUND_HALF_UP)


def _slabs(income, slabs):
    rows, lower, tax = [], D(0), D(0)
    for upper, rate in slabs:
        top = None if upper is None else D(str(upper)) * L
        part = max(D(0), (income if top is None else min(income, top)) - lower)
        amount = part * D(rate) / 100
        label = f"Above {rs(int(lower))}" if top is None else f"{rs(int(lower))} to {rs(int(top))}"
        rows.append({"Slab (Rs)": label, "Rate %": rate, "Income in slab (Rs)": int(part),
                     "Tax (Rs)": int(_round(amount))})
        tax += amount
        lower = top if top is not None else lower
    return rows, tax


def _tax_before_surcharge(normal, ltcg112a, stcg111a, ltcg_other, regime, age, resident):
    slabs = NEW_SLABS if regime == "New" else OLD_SLABS[age if resident else "Below 60"]
    exemption = D(str(slabs[0][0])) * L
    rows, slab_tax = _slabs(normal, slabs)
    # resident: unused basic exemption is first set against special-rate gains
    spare = max(D(0), exemption - normal) if resident else D(0)
    gains = {}
    for name, value in (("stcg", stcg111a), ("ltcg_other", ltcg_other), ("ltcg112a", ltcg112a)):
        used = min(spare, value)
        gains[name], spare = value - used, spare - used
    taxable112a = max(D(0), gains["ltcg112a"] - D("125000"))
    special = {"STCG u/s 111A @ 20%": gains["stcg"] * D("0.20"),
               "Other LTCG u/s 112 @ 12.5%": gains["ltcg_other"] * D("0.125"),
               "LTCG u/s 112A @ 12.5% above 1,25,000": taxable112a * D("0.125")}
    total = normal + ltcg112a + stcg111a + ltcg_other

    rebate = D(0)
    if resident:
        if regime == "New":
            if total <= 12 * L:
                rebate = min(slab_tax, D(60000))
            else:                                       # marginal relief just above Rs 12 lakh
                rebate = max(D(0), slab_tax - (total - 12 * L))
        elif total <= 5 * L:
            rebate = min(slab_tax + special["STCG u/s 111A @ 20%"] + special["Other LTCG u/s 112 @ 12.5%"], D(12500))
    return rows, slab_tax, special, rebate


def _surcharge_rates(total, excluding_capped, regime):
    if total <= 50 * L:
        return D(0), D(0)
    if total <= 100 * L:
        return D("0.10"), D("0.10")
    if regime == "Old" and excluding_capped > 500 * L:
        return D("0.37"), D("0.15")
    if excluding_capped > 200 * L:
        return D("0.25"), D("0.15")
    return D("0.15"), D("0.15")


def average_rate(salary_and_other=0, dividend=0, ltcg112a=0, stcg111a=0, ltcg_other=0,
                 regime="New", age="Below 60", resident=True):
    """All inputs are taxable amounts after deductions. `dividend` is part of normal income."""
    other, dividend = D(str(salary_and_other)), D(str(dividend))
    l112a, stcg, lother = D(str(ltcg112a)), D(str(stcg111a)), D(str(ltcg_other))
    normal = other + dividend
    total = normal + l112a + stcg + lother

    def upto_surcharge(n, a, s, o, div):
        rows, slab_tax, special, rebate = _tax_before_surcharge(n, a, s, o, regime, age, resident)
        tax = slab_tax + sum(special.values()) - rebate
        tot = n + a + s + o
        main_rate, capped_rate = _surcharge_rates(tot, n - div, regime)
        capped_tax = sum(special.values()) + ((slab_tax - rebate) * div / n if n else D(0))
        surcharge = (tax - capped_tax) * main_rate + capped_tax * capped_rate
        return rows, slab_tax, special, rebate, tax, surcharge, main_rate

    rows, slab_tax, special, rebate, tax, surcharge, main_rate = upto_surcharge(normal, l112a, stcg, lother, dividend)

    relief = D(0)                                        # marginal relief on surcharge
    thresholds = [50, 100, 200] + ([500] if regime == "Old" else [])
    crossed = [t * L for t in thresholds if total > t * L]
    if crossed and surcharge:
        limit = crossed[-1]
        excess = total - limit
        cut_n = min(excess, normal)
        cut_s = excess - cut_n
        a, s, o = l112a, stcg, lother
        take = min(cut_s, o); o -= take; cut_s -= take
        take = min(cut_s, a); a -= take; cut_s -= take
        s -= min(cut_s, s)
        n = normal - cut_n
        at = upto_surcharge(n, a, s, o, min(dividend, n))
        ceiling = at[4] + at[5] + excess
        relief = max(D(0), tax + surcharge - ceiling)

    cess = (tax + surcharge - relief) * D("0.04")
    payable = _round((tax + surcharge - relief + cess) / 10) * 10            # s.288B
    rate = _round(payable / total, "0.0001") if total else D(0)

    summary = [("Total income", total), ("Tax at slab rates", slab_tax)]
    summary += [(k, v) for k, v in special.items() if v]
    summary += [("Less: rebate u/s 87A / marginal relief", -rebate), (f"Add: surcharge ({int(main_rate * 100)}% band)", surcharge),
                ("Less: marginal relief on surcharge", -relief), ("Add: health and education cess 4%", cess),
                ("Tax payable (rounded to Rs 10)", payable)]
    return {"slabs": rows, "summary": [{"Step": k, "Amount (Rs)": int(_round(v))} for k, v in summary],
            "total_income": int(total), "tax": int(payable), "rate": rate}
