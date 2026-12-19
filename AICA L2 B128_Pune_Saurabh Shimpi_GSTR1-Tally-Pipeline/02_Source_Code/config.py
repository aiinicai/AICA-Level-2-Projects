"""Centralized application configuration and path resolution.

Supports both direct Python execution from source and frozen single-click
PyInstaller executable execution inside the project root folder.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def resolve_project_root() -> Path:
    """Resolve the root directory containing prompts, sample data, and database."""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        # If running from dist/, climb one level if 01_Prompts lives there
        if (exe_dir / "01_Prompts").exists():
            return exe_dir
        if (exe_dir.parent / "01_Prompts").exists():
            return exe_dir.parent
        return exe_dir
    return Path(__file__).resolve().parent.parent


def resolve_bundle_dir() -> Path:
    """Resolve bundled internal assets directory (PyInstaller _MEIPASS or source dir)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


PROJECT_ROOT: Path = resolve_project_root()
BUNDLE_DIR: Path = resolve_bundle_dir()
SOURCE_DIR: Path = PROJECT_ROOT / "02_Source_Code"
PROMPTS_DIR: Path = PROJECT_ROOT / "01_Prompts"
SAMPLE_DATA_DIR: Path = PROJECT_ROOT / "03_Sample_Data"
SAMPLE_INVOICES_DIR: Path = SAMPLE_DATA_DIR / "sample_invoices"
EXPECTED_OUTPUTS_DIR: Path = SAMPLE_DATA_DIR / "expected_outputs"
DB_DIR: Path = PROJECT_ROOT / "05_Database"
DB_PATH: Path = DB_DIR / "gstr1_tally.db"
EXPORTS_DIR: Path = PROJECT_ROOT / "06_Exports"

DEFAULT_APP_NAME: str = "GSTR-1 & TallyPrime Pipeline"
DEFAULT_APP_TAGLINE: str = "CA Workbench Login & Software License Verification"
DEFAULT_TALLY_URL: str = os.environ.get("TALLY_URL", "http://localhost:9000")
DEFAULT_OLLAMA_URL: str = os.environ.get("OLLAMA_URL", "http://localhost:11434")
DEFAULT_OLLAMA_MODEL: str = os.environ.get("OLLAMA_MODEL", "llama3.2")
DEFAULT_GEMINI_MODEL: str = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

B2CL_THRESHOLD_INR: float = 250_000.0
ARITHMETIC_TOLERANCE_INR: float = 1.0

INDIAN_STATE_CODES: dict[str, str] = {
    "01": "Jammu & Kashmir",
    "02": "Himachal Pradesh",
    "03": "Punjab",
    "04": "Chandigarh",
    "05": "Uttarakhand",
    "06": "Haryana",
    "07": "Delhi",
    "08": "Rajasthan",
    "09": "Uttar Pradesh",
    "10": "Bihar",
    "11": "Sikkim",
    "12": "Arunachal Pradesh",
    "13": "Nagaland",
    "14": "Manipur",
    "15": "Mizoram",
    "16": "Tripura",
    "17": "Meghalaya",
    "18": "Assam",
    "19": "West Bengal",
    "20": "Jharkhand",
    "21": "Odisha",
    "22": "Chhattisgarh",
    "23": "Madhya Pradesh",
    "24": "Gujarat",
    "25": "Daman & Diu",
    "26": "Dadra & Nagar Haveli",
    "27": "Maharashtra",
    "28": "Andhra Pradesh (Old)",
    "29": "Karnataka",
    "30": "Goa",
    "31": "Lakshadweep",
    "32": "Kerala",
    "33": "Tamil Nadu",
    "34": "Puducherry",
    "35": "Andaman & Nicobar Islands",
    "36": "Telangana",
    "37": "Andhra Pradesh",
    "38": "Ladakh",
    "97": "Other Territory",
}

VALID_GST_RATES: tuple[float, ...] = (0.0, 0.1, 0.25, 1.0, 1.5, 3.0, 5.0, 6.0, 7.5, 12.0, 18.0, 28.0)


def format_state_code_name(code: str | None) -> str:
    """Return '27 - Maharashtra' for a known 2-digit Indian state code."""
    raw = (code or "").strip()
    if not raw:
        return ""
    sc = extract_state_code(raw)
    name = INDIAN_STATE_CODES.get(sc, "")
    return f"{sc} - {name}" if name else sc


def extract_state_code(value: str | None) -> str:
    """Extract clean 2-digit state code from '27 - Maharashtra', '27', or state name."""
    raw = (value or "").strip()
    if not raw:
        return ""
    digits = ""
    for ch in raw:
        if ch.isdigit():
            digits += ch
            if len(digits) == 2:
                break
        elif digits:
            break
    if digits:
        return digits.zfill(2)
    upper = raw.upper()
    for code, name in INDIAN_STATE_CODES.items():
        if name.upper() == upper:
            return code
    return raw[:2].zfill(2)


def state_code_choices() -> list[str]:
    """Sorted list of 'Code - State Name' options for dropdown selectors."""
    return [f"{code} - {name}" for code, name in sorted(INDIAN_STATE_CODES.items())]


def ensure_runtime_dirs() -> None:
    """Create runtime folders if they do not exist."""
    DB_DIR.mkdir(parents=True, exist_ok=True)
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)


def get_schema_path() -> Path:
    """Locate schema.sql across source and frozen bundle layouts."""
    candidate = SOURCE_DIR / "database" / "schema.sql"
    if candidate.exists():
        return candidate
    bundled = BUNDLE_DIR / "database" / "schema.sql"
    if bundled.exists():
        return bundled
    return Path(__file__).resolve().parent / "database" / "schema.sql"


def get_prompt_text(filename: str) -> str:
    """Load an external prompt template from 01_Prompts or bundled fallback."""
    external = PROMPTS_DIR / filename
    if external.exists():
        return external.read_text(encoding="utf-8")
    bundled = BUNDLE_DIR / "01_Prompts" / filename
    if bundled.exists():
        return bundled.read_text(encoding="utf-8")
    return ""


def get_asset_path(filename: str) -> Path:
    """Locate an icon or UI asset across source and frozen bundle layouts."""
    source_candidate = Path(__file__).resolve().parent / "assets" / filename
    if source_candidate.exists():
        return source_candidate
    bundled = BUNDLE_DIR / "assets" / filename
    if bundled.exists():
        return bundled
    return SOURCE_DIR / "assets" / filename
