"""Compare pipeline output with the ground-truth JSON that sits beside each synthetic PDF."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from core.models import Report
from core.units import normalise_unit


@dataclass
class FileScore:
    file: str
    kind: str
    n_truth: int = 0
    n_param_ok: int = 0
    n_flag_ok: int = 0
    name_ok: Optional[bool] = None
    date_ok: Optional[bool] = None
    failures: list[str] = field(default_factory=list)


def _close(a: Optional[float], b: Optional[float]) -> bool:
    if a is None or b is None:
        return False
    return math.isclose(a, b, rel_tol=2e-3, abs_tol=2e-3)


def score(report: Report, truth: dict) -> FileScore:
    fs = FileScore(truth["file"], truth["kind"])
    tp = truth["patient"]
    fs.name_ok = report.patient.name == tp["name"]
    if not fs.name_ok:
        fs.failures.append(f"name: got {report.patient.name!r}, want {tp['name']!r}")
    fs.date_ok = (report.dates.used_date == truth["dates"]["used"])
    if not fs.date_ok:
        fs.failures.append(f"date: got {report.dates.used} ({report.dates.used_source}), want {truth['dates']['used']}")
    by_canon: dict[str, list] = {}
    for p in report.parameters:
        if p.canonical:
            by_canon.setdefault(p.canonical, []).append(p)
    for t in truth["parameters"]:
        fs.n_truth += 1
        cands = by_canon.get(t["canonical"], [])
        got = cands[0] if cands else None
        if got is None:
            fs.failures.append(f"missing: {t['canonical']} ({t['printed_name']})")
            continue
        ok_val = False
        if t.get("qualitative") is not None and t.get("value") is None:
            a = (got.qualitative or got.value_text or "").lower().replace(" ", "")
            b = str(t["qualitative"]).lower().replace(" ", "")
            ok_val = a == b
        else:
            ok_val = _close(got.value_std, t["value_std"])
        unit_want = normalise_unit(t.get("unit_std") or "")
        ok_unit = (normalise_unit(got.unit_std or got.unit) == unit_want) or not unit_want
        if ok_val and ok_unit:
            fs.n_param_ok += 1
        else:
            fs.failures.append(f"value/unit: {t['canonical']} got {got.value_std}/{got.value_text!r} {got.unit_std!r}, want {t['value_std']}/{t.get('qualitative')} {unit_want!r}")
        gf = got.flag_computed
        wf = t["flag"]
        if wf == "A":
            flag_ok = gf in ("A", "H", "L")
        else:
            flag_ok = gf == wf
        if flag_ok:
            fs.n_flag_ok += 1
        else:
            fs.failures.append(f"flag: {t['canonical']} got {gf!r} want {wf!r} (ref text {got.ref_text!r})")
    return fs


def load_truth(pdf: Path) -> dict:
    return json.loads(pdf.with_suffix(".json").read_text(encoding="utf-8"))
