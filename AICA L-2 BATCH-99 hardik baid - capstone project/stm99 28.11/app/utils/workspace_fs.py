"""Client and Financial Year local working folder management."""
import re
from pathlib import Path

FY_SUBFOLDERS = [
    "Trial_Balance",
    "Adjustments",
    "Inventory",
    "Fixed_Assets",
    "Working_Papers",
    "Financial_Statements",
    "PDF",
    "Excel",
]


def sanitize_folder_name(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", name.strip())
    cleaned = re.sub(r"\s+", "_", cleaned)
    return cleaned[:60] or "Client"


def ensure_client_fy_folders(clients_root: Path, client_code: str, fy_label: str) -> dict[str, Path]:
    """Create Client_XXX/FY_YYYY_YY/ subfolder tree per Section 20."""
    fy_safe = sanitize_folder_name(fy_label.replace("-", "_"))
    if not fy_safe.upper().startswith("FY"):
        fy_safe = f"FY_{fy_safe}"
    base = clients_root / sanitize_folder_name(client_code) / fy_safe
    base.mkdir(parents=True, exist_ok=True)
    result = {"base": base}
    for sub in FY_SUBFOLDERS:
        p = base / sub
        p.mkdir(parents=True, exist_ok=True)
        result[sub] = p
    return result
