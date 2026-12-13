"""Named scenario presets and deterministic comparisons."""
import pandas as pd

from .model import change, forecast, summary


def presets(base, concentration):
    return {
        "Base case": base,
        "Optimistic": change(base, growth=.12, price=.03),
        "Pessimistic": change(base, sales_change=-.10, material_increase=.08),
        "Recession": change(base, sales_change=-.25, debtor_days=base.debtor_days + 20),
        "Customer default": change(base, customer_loss=concentration, debtor_days=base.debtor_days + 15),
        "Business expansion": change(base, capex=3_000_000, extra_staff=5, staff_salary=40_000,
                                     additional_sales=1_000_000, start_month=4),
        "Working capital crisis": change(base, debtor_days=base.debtor_days + 95),
        "Interest rate shock": change(base, interest_rate=base.interest_rate + .05),
    }


def compare(opening, scenarios, months):
    return pd.DataFrame({
        name: summary(forecast(opening, assumptions, months), assumptions.reserve)
        for name, assumptions in scenarios.items()
    }).T
