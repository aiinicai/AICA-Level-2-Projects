"""Simulation, sensitivity, reverse stress and constrained optimisation."""
import numpy as np
import pandas as pd
from .model import change, forecast, project_arrays

DRIVERS = {
    "growth": (.10, -.95, 1.5), "gross_margin": (.04, -2., 1.),
    "debtor_days": (15., 0., 365.), "opex": (.10, 0., np.inf),
    "interest_rate": (.025, 0., 1.), "capex": (150_000., 0., np.inf),
}


def simulate(opening, assumptions, months, runs, seed, deviations, correlation, dscr_floor):
    from scipy.stats import norm, spearmanr, truncnorm

    if runs not in (1000, 5000, 10000):
        raise ValueError("Select 1,000, 5,000 or 10,000 paths.")
    correlation = np.asarray(correlation, dtype=float)
    shape = (len(DRIVERS), len(DRIVERS))
    if (correlation.shape != shape or not np.isfinite(correlation).all()
            or not np.allclose(correlation, correlation.T) or not np.allclose(correlation.diagonal(), 1)
            or np.linalg.eigvalsh(correlation).min() < -1e-9):
        raise ValueError("Correlation matrix must be symmetric, positive semidefinite and have unit diagonal.")
    if any(not np.isfinite(value) or value < 0 for value in deviations.values()):
        raise ValueError("Simulation standard deviations must be finite and non-negative.")
    draws = np.random.default_rng(seed).multivariate_normal(np.zeros(len(DRIVERS)), correlation, runs)
    uniforms = norm.cdf(draws).clip(1e-10, 1 - 1e-10)
    overrides = {}
    for index, (name, (_, low, high)) in enumerate(DRIVERS.items()):
        center = getattr(assumptions, name)
        sigma = deviations[name]
        if name == "opex":
            sigma *= center
        if sigma and not low <= center <= high:
            raise ValueError(f"{name} is outside the simulation bounds.")
        values = (truncnorm.ppf(uniforms[:, index], (low-center)/sigma, (high-center)/sigma,
                                loc=center, scale=sigma) if sigma else np.full(runs, center))
        overrides[name] = values
    rows = project_arrays(opening, assumptions, months, overrides)

    def matrix(name):
        return np.stack([np.broadcast_to(row[name], (runs,)) for row in rows])

    cash, ebit, dscr = matrix("cash"), matrix("ebit"), matrix("dscr")
    closing = cash[-1]
    profit, operating_cf = matrix("profit").sum(axis=0), matrix("cfo").sum(axis=0)
    sensitivity = {
        name: float(spearmanr(values, closing).statistic)
        for name, values in overrides.items() if np.ptp(values) and np.ptp(closing)
    }
    return dict(probability=float((cash.min(axis=0) < assumptions.reserve).mean()),
                loss=float((ebit < 0).any(axis=0).mean()),
                dscr=float((dscr < dscr_floor).any(axis=0).mean()) if np.isfinite(dscr).any() else None,
                expected_cash=float(closing.mean()), closing=closing, profit=profit, operating_cf=operating_cf,
                fan=np.percentile(cash, [5, 25, 50, 75, 95], axis=1).T, sensitivity=sensitivity)


STRESSES = {
    "Sales decline": ("sales_change", -1), "Additional debtor days": ("debtor_days", 1),
    "Operating cost increase": ("opex", 1), "Interest rate increase": ("interest_rate", 1),
    "Capital expenditure increase": ("capex", 1),
}
FAILURES = ["Negative cash", "Reserve breach", "DSCR breach", "Operating loss", "Borrowing limit"]


def margin(frame, failure, assumptions, threshold):
    if failure == "Negative cash":
        return float(frame.cash.min())
    if failure == "Reserve breach":
        return float(frame.cash.min() - assumptions.reserve)
    if failure == "DSCR breach":
        return float(frame.dscr.min() - threshold)
    if failure == "Operating loss":
        return float(frame.ebit.min())
    return float(threshold - frame.debt.max())


def stress(opening, base, months, weights, failure, threshold):
    from scipy.optimize import brentq

    def at(amount):
        values = {STRESSES[label][0]: getattr(base, STRESSES[label][0])
                  + amount * maximum * STRESSES[label][1] for label, maximum in weights.items()}
        if "sales_change" in values:
            values["sales_change"] = max(-1., values["sales_change"])
        a = change(base, **values)
        return margin(forecast(opening, a, months), failure, a, threshold)

    initial = at(0.)
    result = {"base_margin": initial if np.isfinite(initial) else None, "fraction": None}
    if np.isnan(initial):
        return result | {"status": "Failure measure unavailable"}
    if initial < 0:
        return result | {"status": "Base forecast already fails", "fraction": 0.}
    previous = 0.
    for point in np.linspace(0, 1, 101)[1:]:
        if at(point) < 0:
            root = brentq(at, previous, point)
            return result | {"status": "Threshold found", "fraction": float(root),
                             "shocks": {name: float(root * amount) for name, amount in weights.items()}}
        previous = point
    return result | {"status": "No breach within the selected range"}


ACTIONS = ("Collect sooner (days)", "Pay later (days)", "Reduce operating expenses (INR/month)",
           "Raise price (fraction)", "Reduce inventory (days)", "Defer capex (INR)",
           "Raise funding (INR)")


def optimise(opening, base, months, limits, dscr_floor, objective):
    from scipy.optimize import minimize

    caps = np.array(limits, dtype=float)
    caps[[0, 2, 4, 5]] = np.minimum(caps[[0, 2, 4, 5]],
                                    [base.debtor_days, base.opex, base.inventory_days, base.capex])

    def evaluate(fractions):
        collect, pay, opex, price, stock, defer, debt = fractions * caps
        a = change(base, debtor_days=base.debtor_days - collect, creditor_days=base.creditor_days + pay,
                   opex=base.opex - opex, price=base.price + price,
                   inventory_days=base.inventory_days - stock, capex=base.capex - defer,
                   new_debt=base.new_debt + debt)
        return a, forecast(opening, a, months)

    def constraints(fractions):
        _, frame = evaluate(fractions)
        dscr = frame.dscr.dropna()
        return np.r_[(frame.cash.to_numpy() - base.reserve) / scale,
                     (dscr.min() - dscr_floor) if len(dscr) else 1.]

    def cost(fractions):
        if objective == "Improve profitability":
            return -evaluate(fractions)[1].profit.sum() / scale
        return fractions[-1] * caps[-1] / scale + .001 * fractions[:-1].sum()

    scale = max(base.revenue, base.reserve, 1.)
    bounds = [(0, 1) if cap else (0, 0) for cap in caps]
    feasible = []
    for start in (0., .5, 1.):
        result = minimize(cost, np.full(7, start), method="SLSQP", bounds=bounds,
                          constraints=[{"type": "ineq", "fun": constraints}],
                          options={"maxiter": 85, "ftol": 1e-10})
        if constraints(result.x).min() >= -1e-10:
            feasible.append(result)
    if not feasible:
        return None
    best = min(feasible, key=lambda result: cost(result.x))
    assumptions, frame = evaluate(best.x)
    return dict(actions=dict(zip(ACTIONS, best.x * caps)), assumptions=assumptions,
                frame=frame, solver_converged=bool(best.success))


def tornado(opening, base, months):
    anchor = forecast(opening, base, months).cash.min()
    rows = []
    for name, step in {"sales_change": .10, "gross_margin": .04, "debtor_days": 15.,
                       "opex": base.opex * .1, "interest_rate": .02,
                       "capex": max(base.capex * .1, 500_000.)}.items():
        center = getattr(base, name)
        lower = max(center - step, {"sales_change": -1., "gross_margin": -np.inf}.get(name, 0.))
        upper = min(center + step, 1.) if name == "gross_margin" else center + step
        rows.append({"Driver": name, "Low input": lower, "High input": upper,
                     "Low impact": forecast(opening, change(base, **{name: lower}), months).cash.min() - anchor,
                     "High impact": forecast(opening, change(base, **{name: upper}), months).cash.min() - anchor})
    result = pd.DataFrame(rows)
    return result.iloc[np.argsort(result[["Low impact", "High impact"]].abs().max(axis=1))]
