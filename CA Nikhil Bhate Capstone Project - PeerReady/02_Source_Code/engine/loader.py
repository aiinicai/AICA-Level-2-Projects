"""Loads a practice unit's data folder and the configuration files."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import yaml
from docx import Document

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


def load_config():
    with open(CONFIG_DIR / "checklist.yaml", encoding="utf-8") as f:
        checklist = yaml.safe_load(f)
    with open(CONFIG_DIR / "rules.yaml", encoding="utf-8") as f:
        rules = yaml.safe_load(f)
    return checklist, rules


def _d(x):
    """Excel/pandas value -> datetime.date or None."""
    if x is None or (isinstance(x, float) and pd.isna(x)) or x is pd.NaT:
        return None
    if isinstance(x, dt.datetime):
        return x.date()
    if isinstance(x, dt.date):
        return x
    try:
        v = pd.to_datetime(x)
        return None if pd.isna(v) else v.date()
    except Exception:
        return None


@dataclass
class Dataset:
    folder: Path
    profile: dict
    register: pd.DataFrame
    staff: pd.DataFrame
    acceptance: pd.DataFrame
    restricted: pd.DataFrame
    manual_sections: list[tuple[str, str]]
    file_indexes: dict[str, pd.DataFrame] = field(default_factory=dict)

    @property
    def manual_text(self) -> str:
        return "\n\n".join(f"{h}\n{b}" for h, b in self.manual_sections)


def read_manual(path: Path) -> list[tuple[str, str]]:
    """Return [(heading, body)] from a .docx QC manual (or .txt/.md)."""
    if path.suffix.lower() in {".txt", ".md"}:
        return [("Manual", path.read_text(encoding="utf-8"))]
    doc = Document(path)
    sections, head, body = [], "Preamble", []
    for p in doc.paragraphs:
        if p.style.name.lower().startswith(("heading", "title")):
            if body:
                sections.append((head, " ".join(body)))
            head, body = p.text.strip(), []
        elif p.text.strip():
            body.append(p.text.strip())
    if body:
        sections.append((head, " ".join(body)))
    return sections


def load_dataset(folder: str | Path) -> Dataset:
    folder = Path(folder)
    with open(folder / "firm_profile.yaml", encoding="utf-8") as f:
        profile = yaml.safe_load(f)
    register = pd.read_excel(folder / "engagement_register.xlsx", dtype={"udin": str})
    register["udin"] = register["udin"].fillna("")
    for c in ("fieldwork_start", "report_date", "udin_date"):
        register[c] = register[c].map(_d)
    staff = pd.read_excel(folder / "staff_register.xlsx")
    acceptance = pd.read_excel(folder / "acceptance_log.xlsx")
    acceptance["acceptance_form_date"] = acceptance["acceptance_form_date"].map(_d)
    restricted = pd.read_excel(folder / "restricted_entities.xlsx")
    manual_path = next(iter(sorted(folder.glob("*.docx"))), None) or next(iter(folder.glob("*.txt")), None)
    manual = read_manual(manual_path) if manual_path else []
    idx = {}
    for p in sorted((folder / "engagement_files").glob("*_file_index.xlsx")):
        df = pd.read_excel(p)
        df["date"] = df["date"].map(_d)
        if "review_date" in df:
            df["review_date"] = df["review_date"].map(_d)
        idx[p.name.split("_")[0]] = df
    return Dataset(folder, profile, register, staff, acceptance, restricted, manual, idx)
