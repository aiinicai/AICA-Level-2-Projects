"""Run the pipeline over a fixture folder and print scores.  python -m tests.run_eval DIR [text|scan|all] [--write ACCURACY.md]"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from core import netguard
from core.pipeline import process_file
from core.settings import Settings
from tests.evaluate import load_truth, score


def run(folder: Path, which: str = "text", verbose: bool = True):
    netguard.install()
    s = Settings()
    results = []
    for pdf in sorted(folder.glob("*.pdf")):
        tp = pdf.with_suffix(".json")
        if not tp.exists():
            continue
        t = load_truth(pdf)
        if t["kind"] in ("locked",):
            continue
        is_scan = t["kind"] == "scan"
        if which == "text" and is_scan or which == "scan" and not is_scan:
            continue
        if t["kind"] in ("narrative",):
            continue
        t0 = time.time()
        rep = process_file(str(pdf), None, s)
        dt_ = time.time() - t0
        fs = score(rep, t)
        results.append((fs, dt_, rep))
        if verbose:
            print(f"{pdf.name:50} params {fs.n_param_ok}/{fs.n_truth} flags {fs.n_flag_ok}/{fs.n_truth} name={'ok' if fs.name_ok else 'BAD'} "
                  f"date={'ok' if fs.date_ok else 'BAD'} {dt_:.1f}s")
            for f in fs.failures[:12]:
                print("      -", f)
    return results


def summarise(results):
    n = sum(r[0].n_truth for r in results)
    ok = sum(r[0].n_param_ok for r in results)
    fl = sum(r[0].n_flag_ok for r in results)
    nm = sum(1 for r in results if r[0].name_ok)
    dt_ = sum(1 for r in results if r[0].date_ok)
    return dict(files=len(results), params=n, param_ok=ok, flag_ok=fl, name_ok=nm, date_ok=dt_,
                param_pct=100 * ok / max(n, 1), flag_pct=100 * fl / max(n, 1), name_pct=100 * nm / max(len(results), 1),
                date_pct=100 * dt_ / max(len(results), 1))


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    which = sys.argv[2] if len(sys.argv) > 2 else "text"
    res = run(folder, which)
    print(json.dumps(summarise(res), indent=1))
