"""Banking NIM calculations. Rates and shares use decimal fractions."""

from dataclasses import dataclass
from math import isclose, isfinite


ASSUMPTIONS = (
    "All earning assets reprice by the full policy shock in month 1.",
    "Interest-bearing funding reprices by the full shock in month 7.",
    "CASA is zero-cost. Total funding and earning assets stay constant.",
    "Monthly interest uses one twelfth of the applicable annual rate.",
    "The forecast uses signed rates with no floor and excludes non-interest items.",
)


@dataclass(frozen=True)
class Asset:
    name: str
    balance: float
    yield_rate: float


@dataclass(frozen=True)
class Baseline:
    months: int
    income: float
    expense: float
    assets: float
    liabilities: float
    casa: float
    policy: float
    total_if_all_casa: float | None = None
    mix: tuple[Asset, ...] = ()
    reported_yield: float | None = None
    reported_cof: float | None = None
    reported_nim: float | None = None
    reported_cof_blended: bool = False


@dataclass(frozen=True)
class Scenario:
    name: str
    shock_bp: float
    casa: float
    balances: tuple[float, ...] = ()
    new_funding_rate: float | None = None


@dataclass(frozen=True)
class Metrics:
    income: float
    expense: float
    nii: float
    nim: float
    asset_yield: float
    funding_cost: float | None
    blended_cost: float


@dataclass(frozen=True)
class Month:
    number: int
    metrics: Metrics
    cumulative_nii: float


@dataclass(frozen=True)
class Forecast:
    scenario: Scenario
    policy: float
    casa_balance: float
    liabilities: float
    mix_shift: float
    months: tuple[Month, ...]
    year: Metrics


@dataclass(frozen=True)
class Analysis:
    baseline: Baseline
    total_funding: float
    actual: Metrics
    weighted_yield: float | None
    reconciliation: tuple[tuple[str, float | None, float | None], ...]
    forecasts: tuple[Forecast, ...]


def metrics(income, expense, assets, liabilities, funding, factor):
    nii = income - expense
    nim = nii / assets * factor
    asset_yield = income / assets * factor
    funding_cost = expense / liabilities * factor if liabilities else None
    blended_cost = expense / funding * factor
    results = (income, expense, nii, nim, asset_yield, funding_cost, blended_cost)
    if any(value is not None and not isfinite(value) for value in results):
        raise ValueError("Calculated results exceed the supported numeric range.")
    return Metrics(*results)


def validate_balances(balances, assets):
    if any(not isfinite(balance) or balance < 0 for balance in balances):
        raise ValueError("Asset category balances must be finite and nonnegative.")
    if not isclose(sum(balances), assets, rel_tol=1e-9, abs_tol=1e-9):
        raise ValueError("Asset category balances must sum to total earning assets.")


def analyze(baseline: Baseline, scenarios: tuple[Scenario, ...]) -> Analysis:
    b = baseline
    numbers = (b.income, b.expense, b.assets, b.liabilities, b.casa, b.policy)
    if not all(isfinite(value) for value in numbers):
        raise ValueError("Baseline inputs must be finite numbers.")
    for value in (b.reported_yield, b.reported_cof, b.reported_nim):
        if value is not None and not isfinite(value):
            raise ValueError("Reported ratios must be finite numbers.")
    if not isinstance(b.months, int) or b.months < 1:
        raise ValueError("Enter a positive whole number of reporting months.")
    if b.assets <= 0 or b.liabilities < 0:
        raise ValueError("Earning assets must be positive and liabilities nonnegative.")
    if not 0 <= b.casa <= 1:
        raise ValueError("Baseline CASA must be between 0% and 100%.")
    if b.casa == 1:
        funding = b.total_if_all_casa
        if funding is None or not isfinite(funding) or funding <= 0:
            raise ValueError("Enter positive total funding for a 100% CASA baseline.")
        if b.liabilities or b.expense:
            raise ValueError("A 100% CASA baseline requires zero liabilities and expense.")
    else:
        if b.liabilities <= 0:
            raise ValueError("A CASA share below 100% requires interest-bearing liabilities.")
        funding = b.liabilities / (1 - b.casa)
    if not isfinite(funding):
        raise ValueError("Total funding exceeds the supported numeric range.")
    actual = metrics(b.income, b.expense, b.assets, b.liabilities, funding, 12 / b.months)
    yields = tuple(asset.yield_rate for asset in b.mix)
    weighted = None
    if b.mix:
        if any(not asset.name.strip() or not isfinite(asset.yield_rate) for asset in b.mix):
            raise ValueError("Each asset category needs a name and a finite yield.")
        balances = tuple(asset.balance for asset in b.mix)
        validate_balances(balances, b.assets)
        weighted = sum(balance / b.assets * rate for balance, rate in zip(balances, yields))
    cof_label = "Blended cost of funds" if b.reported_cof_blended else "Interest-bearing funding cost"
    cof = actual.blended_cost if b.reported_cof_blended else actual.funding_cost
    reconciliation = (
        ("Earning asset yield", b.reported_yield, actual.asset_yield),
        (cof_label, b.reported_cof, cof),
        ("NIM", b.reported_nim, actual.nim),
        ("Asset mix yield", weighted, actual.asset_yield),
    )
    forecasts = []
    for s in scenarios:
        if not s.name.strip():
            raise ValueError("Each scenario must have a name.")
        try:
            forecasts.append(forecast(b, s, actual, funding, weighted, yields))
        except ValueError as error:
            raise ValueError(f"{s.name} — {error}") from error
    return Analysis(b, funding, actual, weighted, reconciliation, tuple(forecasts))


def forecast(b, s, actual, funding, weighted, yields):
    if not isfinite(s.shock_bp) or not 0 <= s.casa <= 1:
        raise ValueError("Enter a finite rate shock and a CASA share between 0% and 100%.")
    mix_shift = 0.0
    if s.balances:
        if len(s.balances) != len(yields):
            raise ValueError("Scenario asset balances must match the baseline categories.")
        validate_balances(s.balances, b.assets)
        mix_shift = sum(balance / b.assets * rate for balance, rate in zip(s.balances, yields)) - weighted
    liabilities = funding * (1 - s.casa)
    starting_rate = actual.funding_cost
    if liabilities and starting_rate is None:
        starting_rate = s.new_funding_rate
        if starting_rate is None or not isfinite(starting_rate):
            raise ValueError("Enter a starting rate for new interest-bearing funding.")
    shock = s.shock_bp / 10_000
    income = b.assets * (actual.asset_yield + mix_shift + shock) / 12
    rows = []
    cumulative = 0.0
    for month in range(1, 13):
        expense = 0.0
        if liabilities:
            rate = starting_rate + (shock if month >= 7 else 0)
            expense = liabilities * rate / 12
        monthly = metrics(income, expense, b.assets, liabilities, funding, 12)
        cumulative += monthly.nii
        rows.append(Month(month, monthly, cumulative))
    annual = metrics(sum(row.metrics.income for row in rows),
                     sum(row.metrics.expense for row in rows),
                     b.assets, liabilities, funding, 1)
    return Forecast(s, b.policy + shock, funding * s.casa, liabilities,
                    mix_shift, tuple(rows), annual)


SAMPLE_BASELINE = Baseline(
    12, 80, 30, 1000, 600, 0.25, 0.065,
    mix=(Asset("Retail loans", 600, 0.09), Asset("Corporate loans", 400, 0.065)),
    reported_yield=0.08, reported_cof=0.05, reported_nim=0.05,
)
SAMPLE_SCENARIOS = (
    Scenario("Base", 0, 0.25),
    Scenario("Optimistic", 100, 0.25),
    Scenario("Adverse", -100, 0.25),
)
