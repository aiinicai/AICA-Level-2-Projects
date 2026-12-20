"""Seven fictional cases. No real taxpayer data. Figures use the old-regime slab
rates for an individual below 60 (0-2.5L nil, 2.5-5L 5%, 5-10L 20%, above 10L 30%)
plus 4% cess."""
from .core import Case, _blank


def _fig(**kw):
    d = _blank()
    d.update({k: float(v) for k, v in kw.items()})
    return d


def sample_cases():
    cases = []

    # A - filed and processed identical, nothing to pay or receive -> Matched
    a = _fig(gross_total_income=850000, deductions_via=150000, total_income=700000,
             tax_on_total_income=52500, cess=2100, total_tax=54600, tds=54600, refund=0)
    cases.append(Case("CL-A01", "2025-26", "ITR-1", "2025-07-20", a, dict(a)))

    # B - deduction cut from 1,50,000 to 1,00,000 -> Adjusted, action needed
    bf = _fig(gross_total_income=1200000, deductions_via=150000, total_income=1050000,
              tax_on_total_income=127500, cess=5100, total_tax=132600, tds=140000, refund=7400)
    bp = _fig(gross_total_income=1200000, deductions_via=100000, total_income=1100000,
              tax_on_total_income=142500, cess=5700, total_tax=148200, tds=140000, refund=-8200)
    cases.append(Case("CL-B02", "2025-26", "ITR-1", "2025-07-28", bf, bp))

    # C - TDS credit allowed 70,000 against 80,000 claimed -> Adjusted, action needed
    cf = _fig(gross_total_income=900000, deductions_via=150000, total_income=750000,
              tax_on_total_income=62500, cess=2500, total_tax=65000, tds=80000, refund=15000)
    cp = dict(cf, tds=70000.0, refund=5000.0)
    cases.append(Case("CL-C03", "2025-26", "ITR-2", "2025-09-10", cf, cp))

    # D - refund of 24,600 reduced by an old demand of 18,000 set off -> Adjusted
    df = _fig(gross_total_income=1000000, deductions_via=200000, total_income=800000,
              tax_on_total_income=72500, cess=2900, total_tax=75400, tds=100000, refund=24600)
    dp = dict(df, refund=6600.0, demand_set_off=18000.0)
    cases.append(Case("CL-D04", "2025-26", "ITR-2", "2025-07-15", df, dp,
                      refund_credited=6600, credit_date="2025-11-02"))

    # E - intimation refund 11,200 but only 9,200 credited -> Short credit
    ef = _fig(gross_total_income=700000, deductions_via=100000, total_income=600000,
              tax_on_total_income=32500, cess=1300, total_tax=33800, tds=45000, refund=11200)
    cases.append(Case("CL-E05", "2025-26", "ITR-1", "2025-07-30", ef, dict(ef),
                      refund_credited=9200, credit_date="2025-10-18"))

    # F - refund in the intimation, nothing credited yet -> Refund pending
    ff = _fig(gross_total_income=650000, deductions_via=50000, total_income=600000,
              tax_on_total_income=32500, cess=1300, total_tax=33800, tds=40000, refund=6200)
    cases.append(Case("CL-F06", "2025-26", "ITR-1", "2025-08-05", ff, dict(ff)))

    # G - refund credited in full (difference of Rs 5 is within tolerance) -> Refund received
    gf = _fig(gross_total_income=780000, deductions_via=150000, total_income=630000,
              tax_on_total_income=38500, cess=1540, total_tax=40040, tds=52000, refund=11960)
    gp = dict(gf, refund=11960.0, interest_on_refund=240.0)
    gf["interest_on_refund"] = 240.0
    cases.append(Case("CL-G07", "2025-26", "ITR-1", "2025-07-11", gf, gp,
                      refund_credited=11955, credit_date="2025-09-25",
                      refund_interest_received=240))
    return cases
