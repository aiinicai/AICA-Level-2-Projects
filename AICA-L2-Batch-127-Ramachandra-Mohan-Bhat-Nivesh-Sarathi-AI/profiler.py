"""Step 1 - Investor profiling and the suitability gate (the 'Golden Eight')."""
from dataclasses import dataclass, field

HORIZONS = {"Less than 3 years": 2, "3-5 years": 4, "5-10 years": 7, "10+ years": 12}
FALL_REACTIONS = {
    "Sell everything": 0,
    "Sell some": 1,
    "Hold and wait": 2,
    "Buy more": 3,
}
EXPERIENCE = {"New to stocks": 0, "Some experience": 1, "Experienced": 2}
GOALS = ["Wealth creation", "Regular income", "Child's education", "Retirement", "Other"]


@dataclass
class Investor:
    age: int
    lump_sum: float           # rupees available today
    monthly: float            # rupees per month (SIP)
    horizon: str              # key of HORIZONS
    goal: str                 # one of GOALS
    fall_reaction: str        # key of FALL_REACTIONS
    emergency_fund: bool
    experience: str           # key of EXPERIENCE
    residency: str = "Resident Indian"   # or "NRI"
    exclude_sectors: list = field(default_factory=list)


@dataclass
class Profile:
    risk_profile: str          # Conservative / Moderate / Aggressive
    risk_points: int
    suitable: bool
    warnings: list
    horizon_years: int
    core_index_share: float    # share of money suggested for a Nifty index fund core
    n_stocks: int


def profile_investor(inv: Investor) -> Profile:
    warnings = []
    years = HORIZONS[inv.horizon]

    # Risk capacity + tolerance points (0-12)
    pts = 0
    pts += 3 if inv.age < 35 else 2 if inv.age < 50 else 1 if inv.age < 60 else 0
    pts += {2: 0, 4: 1, 7: 2, 12: 3}[years]
    pts += FALL_REACTIONS[inv.fall_reaction]          # tolerance counts most
    pts += EXPERIENCE[inv.experience]
    pts += 1 if inv.emergency_fund else 0
    if inv.goal == "Regular income":
        pts -= 1

    if pts <= 4:
        risk = "Conservative"
    elif pts <= 8:
        risk = "Moderate"
    else:
        risk = "Aggressive"

    # Suitability gate
    suitable = True
    if not inv.emergency_fund:
        suitable = False
        warnings.append("No emergency fund: build 6 months of expenses in a safe, liquid "
                        "place before investing in direct stocks.")
    if years < 3:
        suitable = False
        warnings.append("Horizon under 3 years: direct equity is too volatile for money "
                        "needed this soon. Consider debt funds or deposits.")
    if FALL_REACTIONS[inv.fall_reaction] == 0:
        suitable = False
        warnings.append("You would sell everything after a 20% fall. Direct stocks regularly "
                        "fall that much; an index fund or hybrid fund suits you better for now.")
    if inv.residency == "NRI":
        warnings.append("NRI: invest through a PIS-enabled NRE/NRO account; tax and "
                        "repatriation rules differ from residents.")

    total_first_year = inv.lump_sum + 12 * inv.monthly
    if total_first_year < 100_000:
        core, n = 0.6, 8
        warnings.append("Small amount: most of the money goes to a Nifty index fund core; "
                        "a few selected stocks act as satellites.")
    elif total_first_year < 500_000:
        core, n = 0.3, 10
    elif total_first_year < 2_500_000:
        core, n = 0.2, 15
    else:
        core, n = 0.1, 20
    if inv.experience == "New to stocks":
        core = max(core, 0.4)

    return Profile(risk, pts, suitable, warnings, years, core, n)
