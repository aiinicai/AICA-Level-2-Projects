"""Helpers so published sample outputs and screenshots carry no personal machine details.

* neutral_home() - a throw-away data folder inside the project's build/ directory
  (so paths do not contain the Windows profile name).
* neutralise_account() - replaces the Windows account name recorded in reports/logs by
  a placeholder. Used ONLY by these documentation scripts; the application itself always
  records the real Windows account.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLACEHOLDER_ACCOUNT = "DEMO-PC\\demo.user"


def neutral_home(name: str) -> Path:
    home = ROOT / "build" / name
    if home.exists():
        shutil.rmtree(home)
    home.mkdir(parents=True)
    return home


def neutralise_account() -> None:
    for mod_name, mod in list(sys.modules.items()):
        if mod_name.startswith("docvault") and mod is not None and hasattr(mod, "current_user"):
            setattr(mod, "current_user", lambda: PLACEHOLDER_ACCOUNT)
