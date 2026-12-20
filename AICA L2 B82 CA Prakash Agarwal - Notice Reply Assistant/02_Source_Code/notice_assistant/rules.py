"""Identifies the notice type from the knowledge base in data/notice_rules.json."""

from __future__ import annotations

import json
import re
from pathlib import Path

RULES_FILE = Path(__file__).resolve().parent.parent / "data" / "notice_rules.json"


def load_rules(path: Path = RULES_FILE) -> list[dict]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)["rules"]


def _pattern_regex(pattern: str) -> re.Pattern:
    # Treat the pattern literally, but don't let "DRC-01" match inside "DRC-01A"
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(pattern) + r"(?![A-Za-z0-9])", re.I)


def identify_notice(text: str, law: str, rules: list[dict] | None = None) -> dict | None:
    """Return the best-matching rule, or None.

    Score = number of times a pattern appears, plus a bonus if it appears in the
    heading area (first 800 characters). Ties go to the rule listed first.
    """
    rules = rules if rules is not None else load_rules()
    head = text[:800]
    best, best_score = None, 0
    for rule in rules:
        if law != "Unknown" and rule["law"] != law:
            continue
        score = 0
        for p in rule["patterns"]:
            rx = _pattern_regex(p)
            score += len(rx.findall(text))
            if rx.search(head):
                score += 5
        if score > best_score:
            best, best_score = rule, score
    return best
