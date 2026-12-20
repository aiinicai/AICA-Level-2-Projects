"""Drafting skills: reusable practitioner playbooks applied on top of any AI engine.

A skill is a Markdown file in the skills/ folder. Its first lines carry a small
header:

    ---
    name: GST ASMT-10 scrutiny reply
    applies_to: GST_ASMT10
    ---

applies_to lists rule ids from data/notice_rules.json (comma-separated, or ALL).
The rest of the file is the playbook the AI follows. A CA can add a skill by
dropping a .md file in the folder, or upload one for a single draft.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

SKILLS_DIR = Path(__file__).resolve().parent.parent / "skills"
MAX_SKILL_CHARS = 20000


@dataclass
class Skill:
    name: str
    applies_to: list[str]
    body: str
    file: str = ""

    def fits(self, rule_id: str | None) -> bool:
        return "ALL" in self.applies_to or (rule_id is not None and rule_id in self.applies_to)


def parse_skill(text: str, file: str = "") -> Skill:
    text = text.replace("\r\n", "\n")[:MAX_SKILL_CHARS]
    name, applies, body = Path(file).stem or "Uploaded skill", ["ALL"], text
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if m:
        body = m.group(2)
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                if k.strip() == "name":
                    name = v.strip()
                elif k.strip() == "applies_to":
                    applies = [x.strip() for x in v.split(",") if x.strip()]
    return Skill(name, applies, body.strip(), file)


def load_skills(folder: Path = SKILLS_DIR) -> list[Skill]:
    if not folder.exists():
        return []
    return [parse_skill(p.read_text(encoding="utf-8"), p.name) for p in sorted(folder.glob("*.md"))]


def suggest(skills: list[Skill], rule_id: str | None) -> Skill | None:
    """Best skill for the notice: a specific match first, then a general one."""
    specific = [s for s in skills if rule_id and rule_id in s.applies_to]
    if specific:
        return specific[0]
    general = [s for s in skills if "ALL" in s.applies_to]
    return general[0] if general else None
