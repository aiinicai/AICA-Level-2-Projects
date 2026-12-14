"""Load and save versioned JSON rule files by Financial Year."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, List, Tuple

from app.config import DATA_DIR, DEFAULT_FY, RULES_DIR
from app.models.rule import ComplianceRule

logger = logging.getLogger(__name__)


def _user_rules_dir(fy: str) -> Path:
    return DATA_DIR / "rules" / fy


def _bundled_rules_dir(fy: str) -> Path:
    fy_dir = RULES_DIR / fy
    if fy_dir.exists():
        return fy_dir
    return RULES_DIR / DEFAULT_FY


def list_rule_files(fy: str) -> Dict[str, Path]:
    """Return mapping of stem -> Path, preferring user-edited overrides in data/rules/<fy>."""
    bundled = _bundled_rules_dir(fy)
    user_dir = _user_rules_dir(fy)

    files: Dict[str, Path] = {}
    if bundled.exists():
        for p in sorted(bundled.glob("*.json")):
            files[p.stem] = p
    if user_dir.exists():
        for p in sorted(user_dir.glob("*.json")):
            files[p.stem] = p
    return files


def load_rules_for_fy(fy: str) -> Tuple[List[ComplianceRule], Dict[str, List[ComplianceRule]]]:
    """Load all rules for the given FY. Returns (flat_list, by_file_stem)."""
    all_rules: List[ComplianceRule] = []
    by_stem: Dict[str, List[ComplianceRule]] = {}

    for stem, path in list_rule_files(fy).items():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            parsed = [ComplianceRule.model_validate(item) for item in raw]
            by_stem[stem] = parsed
            all_rules.extend(parsed)
        except Exception as exc:
            logger.error("Failed to load rules from %s: %s", path, exc)

    return all_rules, by_stem


def save_rules_for_act(fy: str, file_stem: str, rules: List[ComplianceRule]) -> Path:
    """Persist edited rules for an act/file_stem into user data/rules/<fy>/<file_stem>.json."""
    target_dir = _user_rules_dir(fy)
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / f"{file_stem}.json"
    payload = [r.model_dump(mode="json") for r in rules]
    target_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return target_path
