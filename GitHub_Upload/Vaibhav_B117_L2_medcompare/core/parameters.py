"""Canonical parameter dictionary: exact synonym match, guarded fuzzy match, user aliases."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Optional

from rapidfuzz import fuzz, process

from . import paths

FUZZY_CUTOFF = 90.0
_MODIFIERS = {
    "direct", "indirect", "total", "free", "ldl", "hdl", "vldl", "absolute", "abs", "mean", "non", "fasting", "random",
    "post", "prandial", "urine", "serum", "blood", "igm", "igg", "iga", "ige", "t3", "t4", "a1", "a2", "ratio", "pp",
    "percent", "count", "hours", "hr", "morning", "ionised", "ionized", "bone", "dengue", "anti", "stool", "csf",
    "reverse", "small", "dense", "remnant", "prostatic", "qualitative", "quantitative", "calculated",
}


@dataclass
class ParamDef:
    name: str
    panel: str
    unit: str
    type: str
    plausible_min: Optional[float]
    plausible_max: Optional[float]
    synonyms: list[str]


@dataclass
class Match:
    canonical: Optional[str]
    method: str       # exact | fuzzy | user | none
    score: float


def norm_name(s: str) -> str:
    """Lowercase, unify punctuation and drop bracketed method hints that carry no identity."""
    t = s.lower().replace("&", " and ").replace("µ", "u")
    t = t.replace("haemo", "hemo").replace("leuco", "leuko").replace("oestr", "estr").replace("faeces", "feces")
    t = re.sub(r"\b(serum|plasma)\b", " ", t)
    t = re.sub(r"[^a-z0-9%+]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _strip_hints(s: str) -> str:
    t = re.sub(r"\((?:calculated|calc|direct|method[^)]*|measured|automated|manual|colorimetric|enzymatic|photometry|cmia|clia|eclia|elisa|"
               r"diazo|ifcc|jaffe|uricase|gpo|hplc|nephelometry|turbidimetry|westergren)\)", " ", s, flags=re.I)
    t = re.sub(r"\b(?:method|by)\b.*$", " ", t, flags=re.I)
    return t


class ParameterDB:
    def __init__(self) -> None:
        raw = json.loads(paths.resource_path("data", "parameters.json").read_text(encoding="utf-8"))
        self.defs: dict[str, ParamDef] = {}
        self.index: dict[str, str] = {}
        for p in raw["parameters"]:
            d = ParamDef(p["name"], p["panel"], p.get("unit", ""), p["type"], p.get("plausible_min"), p.get("plausible_max"), p["synonyms"])
            self.defs[d.name] = d
            for s in [d.name, *d.synonyms]:
                self.index.setdefault(norm_name(s), d.name)
        self.pct_abs: dict[str, str] = raw.get("pct_abs_pairs", {})
        self.abs_pct = {v: k for k, v in self.pct_abs.items()}
        self.user_aliases: dict[str, str] = {}
        self._load_user_aliases()
        self._choices = list(self.index.keys())

    # -- user aliases (never contain patient data) -------------------------------------------
    def _alias_file(self):
        return paths.app_data_dir() / "user_aliases.json"

    def _load_user_aliases(self) -> None:
        try:
            data = json.loads(self._alias_file().read_text(encoding="utf-8"))
            self.user_aliases = {norm_name(k): v for k, v in data.items() if v in self.defs}
        except (OSError, ValueError):
            self.user_aliases = {}

    def add_user_alias(self, raw_name: str, canonical: str) -> None:
        if canonical not in self.defs:
            raise KeyError(canonical)
        key = norm_name(raw_name)
        if not key:
            return
        self.user_aliases[key] = canonical
        self._alias_file().write_text(json.dumps(self.user_aliases, indent=1, ensure_ascii=False), encoding="utf-8")

    def clear_user_aliases(self) -> None:
        self.user_aliases = {}
        try:
            self._alias_file().unlink()
        except OSError:
            pass

    # -- matching ------------------------------------------------------------------------------
    def match(self, raw_name: str, unit: str = "", panel: str = "") -> Match:
        key = norm_name(raw_name)
        if not key:
            return Match(None, "none", 0.0)
        # Panel context: "Glucose" under a URINE section is the urine test, not blood glucose.
        pl = panel.lower()
        for fam in ("urine", "stool", "semen"):
            if fam in pl and not key.startswith(fam):
                pref = f"{fam} {key}"
                if pref in self.index:
                    return Match(self.index[pref], "exact", 100.0)
        if key in self.user_aliases:
            return self._unit_adjust(Match(self.user_aliases[key], "user", 100.0), unit)
        if key in self.index:
            return self._unit_adjust(Match(self.index[key], "exact", 100.0), unit)
        stripped = norm_name(_strip_hints(raw_name))
        if stripped and stripped != key:
            if stripped in self.user_aliases:
                return self._unit_adjust(Match(self.user_aliases[stripped], "user", 100.0), unit)
            if stripped in self.index:
                return self._unit_adjust(Match(self.index[stripped], "exact", 100.0), unit)
        # "Gamma GT (GGT)": try the text outside the brackets and the abbreviation inside them,
        # unless the bracket carries a modifier (Absolute, Direct, Total ...) that changes meaning.
        inside = [norm_name(x) for x in re.findall(r"\(([^)]*)\)", raw_name)]
        if not any(w in _MODIFIERS for x in inside for w in x.split()):
            outside = norm_name(re.sub(r"\([^)]*\)", " ", raw_name))
            if outside and outside in self.index:
                return self._unit_adjust(Match(self.index[outside], "exact", 98.0), unit)
        for x in inside:
            if len(x) >= 3 and x in self.index:
                return self._unit_adjust(Match(self.index[x], "exact", 96.0), unit)
        # try dropping trailing 'level(s)'/'test'
        trimmed = re.sub(r"\b(levels?|test|count)$", "", stripped or key).strip()
        if trimmed and trimmed in self.index and trimmed != key:
            return self._unit_adjust(Match(self.index[trimmed], "exact", 98.0), unit)
        # guarded fuzzy match
        base = stripped or key
        best = process.extractOne(base, self._choices, scorer=fuzz.ratio, score_cutoff=FUZZY_CUTOFF)
        if best:
            cand_key, score, _ = best
            if self._modifier_signature(base) == self._modifier_signature(cand_key) and self._digits(base) == self._digits(cand_key):
                return self._unit_adjust(Match(self.index[cand_key], "fuzzy", float(score)), unit)
        return Match(None, "none", 0.0)

    @staticmethod
    def _digits(s: str) -> str:
        return "".join(re.findall(r"\d+", s))

    @staticmethod
    def _modifier_signature(s: str) -> frozenset[str]:
        """Meaning-changing words in a name; a typo of one ('Totall') still counts as that word."""
        sig: set[str] = set()
        for w in s.split():
            if w in _MODIFIERS:
                sig.add(w)
            elif len(w) >= 4:
                best = process.extractOne(w, _MODIFIERS, scorer=fuzz.ratio, score_cutoff=85)
                if best:
                    sig.add(best[0])
        return frozenset(sig)

    def _unit_adjust(self, m: Match, unit: str) -> Match:
        """Differential counts: the same raw name ('Neutrophils') means % or absolute by its unit."""
        if m.canonical is None or not unit:
            return m
        u = unit.lower()
        is_pct = "%" in u
        count_unit = any(t in u for t in ("/cumm", "/ul", "/µl", "10^3", "10^9", "x10", "thou", "cells", "/mm3", "lakh"))
        if m.canonical in self.pct_abs and count_unit and not is_pct:
            return Match(self.pct_abs[m.canonical], m.method, m.score)
        if m.canonical in self.abs_pct and is_pct:
            return Match(self.abs_pct[m.canonical], m.method, m.score)
        return m

    def get(self, canonical: Optional[str]) -> Optional[ParamDef]:
        return self.defs.get(canonical) if canonical else None

    def all_names(self) -> list[str]:
        return sorted(self.defs)


@lru_cache(maxsize=1)
def get_db() -> ParameterDB:
    return ParameterDB()


def reload_db() -> ParameterDB:
    get_db.cache_clear()
    return get_db()


@lru_cache(maxsize=1)
def glossary() -> dict[str, str]:
    d = json.loads(paths.resource_path("data", "glossary.json").read_text(encoding="utf-8"))
    return d["entries"]


@lru_cache(maxsize=1)
def critical_thresholds() -> dict[str, Any]:
    return json.loads(paths.resource_path("data", "critical_values.json").read_text(encoding="utf-8"))
