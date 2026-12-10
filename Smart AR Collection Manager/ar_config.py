"""Persistent, user-editable local preferences."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

DEFAULTS = {
    "boundaries": [30, 60, 90, 120],
    "company": "Your Company Name",
    "payment": "",
    "contact": "",
    "logo": "",
    "currency": "",
    "day_first": True,
}
DIRECTORY = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".config") / "SmartAR"
CONFIG = DIRECTORY / "settings.json"


def load():
    if not CONFIG.exists():
        return DEFAULTS.copy()
    with CONFIG.open(encoding="utf-8") as file:
        stored = json.load(file)
    if not isinstance(stored, dict):
        raise ValueError("Settings must be a JSON object.")
    settings = DEFAULTS | stored
    for key, default in DEFAULTS.items():
        if type(settings[key]) is not type(default):
            raise ValueError(f"Invalid setting: {key}")
    return settings


def save(settings):
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=DIRECTORY, delete=False, mode="w", encoding="utf-8") as file:
            temporary = Path(file.name)
            json.dump(settings, file, indent=2, ensure_ascii=False)
        temporary.replace(CONFIG)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
