from datetime import date
from pathlib import Path

import yaml

APP_DIR = Path(__file__).resolve().parent.parent


def load_rules(path=None):
    with open(path or APP_DIR / "rules.yaml", encoding="utf-8") as fh:
        rules = yaml.safe_load(fh)
    for key, val in rules["periods"].items():
        if key != "assessment_year":
            rules["periods"][key] = date.fromisoformat(val)
    return rules
