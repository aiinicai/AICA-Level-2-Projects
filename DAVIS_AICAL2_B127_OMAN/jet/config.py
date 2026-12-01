"""Test settings, with strict validation so a typo can never silently change a result."""
from __future__ import annotations

import datetime as dt
from dataclasses import asdict, dataclass, field, fields

DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

DEFAULT_KEYWORDS = [
    "adjustment", "adj", "reversal", "reverse", "write off", "write-off", "writeoff",
    "suspense", "plug", "balancing", "as per director", "as per md", "as instructed",
    "override", "correction", "cash", "gift", "donation", "settlement", "fraud",
]

DEFAULT_GENERIC = ["na", "n/a", "nil", "none", "test", "misc", "entry", "jv", "journal",
                   "-", ".", "adjustment entry", "being", "xxx"]


@dataclass
class Settings:
    entity_name: str = "Sample Entity"
    currency: str = "INR"
    decimals: int = 2                      # use 3 for OMR, KWD, BHD
    weekend_days: list = field(default_factory=lambda: ["Saturday", "Sunday"])
    holidays: list = field(default_factory=list)          # "YYYY-MM-DD"
    business_start_hour: int = 7
    business_end_hour: int = 20            # entries at or after this hour are off-hours
    balance_tolerance: float = 0.0
    duplicate_window_days: int = 7
    backdate_days: int = 7
    round_unit: float = 1000.0
    round_minimum: float = 10000.0
    approval_thresholds: list = field(default_factory=lambda: [100000.0, 500000.0])
    threshold_band_pct: float = 5.0
    min_description_length: int = 5
    generic_descriptions: list = field(default_factory=lambda: list(DEFAULT_GENERIC))
    keywords: list = field(default_factory=lambda: list(DEFAULT_KEYWORDS))
    rare_user_max_entries: int = 5
    rare_account_max_entries: int = 2
    rare_pair_min_population: int = 100
    outlier_z: float = 3.5
    outlier_min_lines: int = 20
    period_end_days: int = 3
    fiscal_year_end_month: int = 3         # 3 = March; informational and used in reasons
    large_amount: float = 0.0              # 0 = use the 95th percentile of entry amounts
    manual_source_values: list = field(default_factory=lambda: ["manual", "man", "jv"])
    ml_enabled: bool = True
    ml_top_pct: float = 1.0
    ml_min_entries: int = 200
    high_risk_score: int = 6
    medium_risk_score: int = 3
    sample_medium: int = 25
    sample_random: int = 10
    random_seed: int = 42
    disabled_tests: list = field(default_factory=list)

    def validate(self) -> "Settings":
        errors = []

        def number(name, lo, hi, integer=False):
            v = getattr(self, name)
            ok = isinstance(v, (int, float)) and not isinstance(v, bool)
            if ok and integer:
                ok = float(v).is_integer()
            if not ok or not (lo <= v <= hi):
                kind = "a whole number" if integer else "a number"
                errors.append(f"{name} must be {kind} between {lo} and {hi}; got {v!r}")
            elif integer:
                setattr(self, name, int(v))

        number("decimals", 0, 4, True)
        number("business_start_hour", 0, 23, True)
        number("business_end_hour", 1, 24, True)
        number("balance_tolerance", 0, 1e9)
        number("duplicate_window_days", 0, 366, True)
        number("backdate_days", 0, 366, True)
        number("round_unit", 0.0001, 1e12)
        number("round_minimum", 0, 1e13)
        number("threshold_band_pct", 0.01, 50)
        number("min_description_length", 0, 100, True)
        number("rare_user_max_entries", 0, 10000, True)
        number("rare_account_max_entries", 0, 10000, True)
        number("rare_pair_min_population", 1, 10**7, True)
        number("outlier_z", 1, 20)
        number("outlier_min_lines", 5, 10**6, True)
        number("period_end_days", 1, 15, True)
        number("fiscal_year_end_month", 1, 12, True)
        number("large_amount", 0, 1e13)
        number("ml_top_pct", 0.1, 10)
        number("ml_min_entries", 50, 10**7, True)
        number("high_risk_score", 1, 100, True)
        number("medium_risk_score", 1, 100, True)
        number("sample_medium", 0, 100000, True)
        number("sample_random", 0, 100000, True)
        number("random_seed", 0, 2**31 - 1, True)

        for name in ("weekend_days", "holidays", "approval_thresholds", "generic_descriptions",
                     "keywords", "manual_source_values", "disabled_tests"):
            if not isinstance(getattr(self, name), list):
                errors.append(f"{name} must be a list")
        if not isinstance(self.ml_enabled, bool):
            errors.append("ml_enabled must be true or false")

        if not errors:
            bad = [d for d in self.weekend_days if d not in DAY_NAMES]
            if bad:
                errors.append(f"weekend_days has unknown day names: {bad}")
            for h in self.holidays:
                try:
                    dt.date.fromisoformat(str(h))
                except ValueError:
                    errors.append(f"holiday {h!r} is not a valid YYYY-MM-DD date")
            for t in self.approval_thresholds:
                if not isinstance(t, (int, float)) or isinstance(t, bool) or not 0 < t <= 1e13:
                    errors.append(f"approval threshold {t!r} must be a positive number")
            if self.business_start_hour >= self.business_end_hour:
                errors.append("business_start_hour must be earlier than business_end_hour")
            if self.medium_risk_score > self.high_risk_score:
                errors.append("medium_risk_score cannot exceed high_risk_score")
        if errors:
            raise ValueError("Invalid settings:\n- " + "\n- ".join(errors))
        return self

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Settings":
        if not isinstance(data, dict):
            raise ValueError("Settings file must contain a JSON object")
        known = {f.name for f in fields(cls)}
        unknown = sorted(set(data) - known)
        if unknown:
            raise ValueError(f"Unknown setting(s): {', '.join(unknown)}")
        return cls(**data).validate()
