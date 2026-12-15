from datetime import date
from pathlib import Path

import pytest

from pfwage.engine import Settings, analyse
from pfwage.loader import load_register
from pfwage.wages import DEFAULT_COMPONENT_MAP

SAMPLES = Path(__file__).resolve().parent.parent / "sample_data"
DEFAULT_MAP = {name: treatment for name, (treatment, _) in DEFAULT_COMPONENT_MAP.items()}


def _load(name):
    return load_register(name, (SAMPLES / name).read_bytes())


@pytest.fixture(scope="session")
def sep_register():
    return _load("Salary_Register_Sep_2026.xlsx")


@pytest.fixture(scope="session")
def oct_register():
    return _load("Salary_Register_Oct_2026.csv")


@pytest.fixture(scope="session")
def oct_analysis(oct_register):
    return analyse(oct_register.records, Settings(date(2026, 10, 1), date(2026, 12, 31), DEFAULT_MAP))


@pytest.fixture(scope="session")
def sep_analysis(sep_register):
    return analyse(sep_register.records, Settings(date(2026, 9, 1), date(2026, 12, 31), DEFAULT_MAP))


def by_id(analysis, emp_id):
    return next(r for r in analysis.results if r.record.emp_id == emp_id)
