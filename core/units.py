"""Unit normalisation and conversion to each parameter's canonical unit."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional

from . import paths


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads(paths.resource_path("data", "units.json").read_text(encoding="utf-8"))


def unit_key(raw: str) -> str:
    k = raw.lower().replace(" ", "")
    for ch in ".^*()":
        k = k.replace(ch, "")
    return (k.replace("µ", "u").replace("μ", "u").replace("³", "3").replace("²", "2").replace("⁶", "6")
             .replace("µ", "u"))


def normalise_unit(raw: str) -> str:
    """Map a printed unit onto our canonical symbol; unknown units are returned cleaned."""
    if not raw:
        return ""
    r = raw.strip().strip("()[]")
    r = re.sub(r"\s+", " ", r)
    canon = _data()["aliases"].get(unit_key(r))
    return canon if canon else r


def is_known_unit(raw: str) -> bool:
    return bool(raw) and unit_key(raw.strip().strip("()[]")) in _data()["aliases"]


def repair_unit(raw: str) -> Optional[str]:
    """OCR noise in a unit ('g/dl' read as 'gldl'): fuzzy-match against known unit spellings."""
    from rapidfuzz import fuzz, process

    key = unit_key(raw)
    if not key:
        return None
    keys = list(_data()["aliases"].keys())
    best = process.extractOne(key, keys, scorer=fuzz.ratio, score_cutoff=80)
    return _data()["aliases"][best[0]] if best else None


@dataclass
class Conversion:
    status: str                 # same | converted | incompatible | unknown
    factor: float = 1.0
    offset: float = 0.0
    note: str = ""

    def apply(self, x: Optional[float]) -> Optional[float]:
        if x is None:
            return None
        if self.status in ("same", "unknown"):
            return x
        if self.status == "converted":
            return x * self.factor + self.offset
        return None


def _fmt(f: float) -> str:
    return f"{f:.6g}"


def conversion_for(param: str | None, canonical_unit: str, from_unit: str) -> Conversion:
    """How to turn a value printed in *from_unit* into *canonical_unit* for *param*."""
    cu = canonical_unit
    fu = normalise_unit(from_unit)
    if not cu:
        return Conversion("same")
    if not fu:
        return Conversion("unknown", note=f"No unit printed; shown as {cu} without conversion.")
    if fu == cu:
        return Conversion("same")
    d = _data()
    entry = None
    if param and param in d["by_param"] and fu in d["by_param"][param]:
        entry = d["by_param"][param][fu]
    elif cu in d["by_unit"] and fu in d["by_unit"][cu]:
        entry = d["by_unit"][cu][fu]
    if entry is None:
        return Conversion("incompatible", note=f"Unit {fu} cannot be converted to {cu}; values are not compared numerically.")
    f, o = float(entry[0]), float(entry[1])
    if f == 1.0 and o == 0.0:
        note = f"Unit {fu} is numerically identical to {cu}."
    elif o:
        note = f"Converted from {fu} to {cu} (value × {_fmt(f)} + {_fmt(o)})."
    elif f < 1:
        note = f"Converted from {fu} to {cu} (value ÷ {_fmt(1 / f)})."
    else:
        note = f"Converted from {fu} to {cu} (value × {_fmt(f)})."
    return Conversion("converted", f, o, note)
