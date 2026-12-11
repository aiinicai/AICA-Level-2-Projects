from datetime import date

from tax_msme.matching import normalize_name
from tax_msme.rules import analyze_exposure, compute_days_overdue, indicative_disallowance


def test_normalize_name():
    assert normalize_name("Acme Pvt Ltd") == normalize_name("ACME PRIVATE LIMITED")


def test_days_overdue_from_age():
    assert compute_days_overdue({"age_days": 20}, date.today()) == 20


def test_indicative_disallowance():
    assert indicative_disallowance(100000, 0.309) == 30900.0