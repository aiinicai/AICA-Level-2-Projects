"""Keeps every draft reply as a version, so drafts from different engines can be compared.

Each version records the engine, model and skill used, when it was made, and the
text. One version can be marked final; the Paper Book is built from it. A case
(versions + annexure list + cover details) can be saved to a local folder and
opened again later.
"""

from __future__ import annotations

import difflib
import html
import json
import re
from dataclasses import dataclass, asdict, field
from datetime import datetime
from pathlib import Path

CASES_DIR = Path(__file__).resolve().parent.parent / "saved_cases"


@dataclass
class DraftVersion:
    vid: str
    engine: str
    model: str
    skill: str
    created: str
    text: str
    final: bool = False
    note: str = ""

    @property
    def label(self) -> str:
        skill = f" + {self.skill}" if self.skill else ""
        return f"{self.vid} · {self.engine}{skill} · {self.created}"

    @property
    def words(self) -> int:
        return len(self.text.split())


@dataclass
class DraftStore:
    versions: list[DraftVersion] = field(default_factory=list)

    def add(self, engine: str, model: str, skill: str, text: str) -> DraftVersion:
        v = DraftVersion(f"V{len(self.versions) + 1}", engine, model or "-", skill or "",
                         datetime.now().strftime("%d.%m.%Y %H:%M"), text)
        self.versions.append(v)
        return v

    def get(self, vid: str) -> DraftVersion | None:
        return next((v for v in self.versions if v.vid == vid), None)

    def latest_by_engine(self) -> dict[str, DraftVersion]:
        out: dict[str, DraftVersion] = {}
        for v in self.versions:
            out[v.engine + (f" + {v.skill}" if v.skill else "")] = v
        return out

    def mark_final(self, vid: str) -> None:
        for v in self.versions:
            v.final = v.vid == vid

    @property
    def final(self) -> DraftVersion | None:
        return next((v for v in self.versions if v.final), None)

    def to_list(self) -> list[dict]:
        return [asdict(v) for v in self.versions]

    @classmethod
    def from_list(cls, rows: list[dict]) -> "DraftStore":
        return cls([DraftVersion(**r) for r in rows])


# ---------------------------------------------------------------- comparison


def diff_html(old: str, new: str) -> str:
    """Word-level differences: deletions struck through in red, additions in green."""
    a, b = re.findall(r"\S+|\n", old), re.findall(r"\S+|\n", new)
    out = []

    def words(seq):
        return " ".join(html.escape(w) if w != "\n" else "<br>" for w in seq)

    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(words(a[i1:i2]))
        if op in ("delete", "replace"):
            out.append(f"<del>{words(a[i1:i2])}</del>")
        if op in ("insert", "replace"):
            out.append(f"<ins>{words(b[j1:j2])}</ins>")
    return " ".join(out)


def similarity(old: str, new: str) -> float:
    return difflib.SequenceMatcher(a=old.split(), b=new.split(), autojunk=False).ratio()


# ---------------------------------------------------------------- saving cases


def safe_case_name(name: str) -> str:
    name = re.sub(r"[^A-Za-z0-9 _.-]", "", name).strip()
    return name[:80] or "Untitled case"


def save_case(name: str, payload: dict, folder: Path = CASES_DIR) -> Path:
    target = folder / safe_case_name(name)
    target.mkdir(parents=True, exist_ok=True)
    (target / "case.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    for v in payload.get("drafts", []):
        (target / f"{v['vid']}_{re.sub(r'[^A-Za-z0-9]+', '_', v['engine'])}.md").write_text(v["text"], encoding="utf-8")
    return target


def list_cases(folder: Path = CASES_DIR) -> list[str]:
    if not folder.exists():
        return []
    return sorted(p.name for p in folder.iterdir() if (p / "case.json").exists())


def load_case(name: str, folder: Path = CASES_DIR) -> dict:
    return json.loads((folder / safe_case_name(name) / "case.json").read_text(encoding="utf-8"))
