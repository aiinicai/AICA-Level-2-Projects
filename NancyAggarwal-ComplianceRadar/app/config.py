"""Application configuration, constants, and paths for ComplianceRadar."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "ComplianceRadar"
APP_SUBTITLE = "Indian Business Applicability Checker"
APP_VERSION = "1.0.0"


def get_base_dir() -> Path:
    """Return the root directory of the application (supports PyInstaller frozen bundles)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


def get_data_dir() -> Path:
    """Return writable user data directory for SQLite DB and user-edited rules."""
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_NAME
    else:
        base = Path(__file__).resolve().parent.parent / "data"
    base.mkdir(parents=True, exist_ok=True)
    return base


BASE_DIR = get_base_dir()
DATA_DIR = get_data_dir()
RULES_DIR = BASE_DIR / "rules"
RESOURCES_DIR = BASE_DIR / "resources"
DB_PATH = DATA_DIR / "complianceradar.db"

SUPPORTED_FYS = ["2024-25", "2025-26", "2026-27"]
DEFAULT_FY = "2025-26"

CONSTITUTIONS = [
    "Proprietorship",
    "Partnership",
    "LLP",
    "Private Ltd",
    "Public Ltd (Unlisted)",
    "Listed",
    "OPC",
    "Section 8",
    "Trust/Society",
    "HUF",
    "AOP",
]

COMPANY_CONSTITUTIONS = {
    "Private Ltd",
    "Public Ltd (Unlisted)",
    "Listed",
    "OPC",
    "Section 8",
}

CORPORATE_OR_LLP = COMPANY_CONSTITUTIONS | {"LLP"}

INDIAN_STATES = [
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chhattisgarh",
    "Delhi",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jammu & Kashmir",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Ladakh",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
    "Chandigarh",
    "Puducherry",
    "Andaman & Nicobar Islands",
    "Dadra & Nagar Haveli and Daman & Diu",
    "Lakshadweep",
]

SPECIAL_CATEGORY_STATES = {
    "Arunachal Pradesh",
    "Assam",
    "Himachal Pradesh",
    "Jammu & Kashmir",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Sikkim",
    "Tripura",
    "Uttarakhand",
}

BUSINESS_NATURES = [
    "Manufacturing",
    "Trading",
    "Services",
    "E-Commerce Operator",
    "E-Commerce Seller",
    "Import/Export",
]

REGISTRATION_KEYS = [
    ("PAN", "Permanent Account Number (PAN)"),
    ("TAN", "Tax Deduction & Collection Account Number (TAN)"),
    ("GSTIN", "GST Registration (GSTIN)"),
    ("UDYAM", "Udyam Registration (MSME)"),
    ("EPF", "EPFO Registration"),
    ("ESIC", "ESIC Registration"),
    ("PT", "Professional Tax (PT)"),
    ("SHOPS_EST", "Shops & Establishment Registration"),
    ("IEC", "Import Export Code (IEC)"),
    ("MCA_ROC", "MCA / ROC Company Incorporation"),
    ("LLP", "MCA LLP Incorporation"),
]

BORDERLINE_RATIO = 0.10  # 10% proximity triggers Review / Borderline
STALE_RULE_DAYS = 180    # ~6 months
