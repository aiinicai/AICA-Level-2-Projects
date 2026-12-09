"""Command-line runner: ``python -m core.cli report.pdf [more.pdf ...] [--json] [--password X]``.

Prints a plain table of what was read. Intended for testing the pipeline without the GUI.
"""
from __future__ import annotations

import argparse
import json
import sys

from . import netguard
from .models import to_dict
from .pipeline import collect_pdfs, process_file
from .settings import load_settings


def main(argv: list[str] | None = None) -> int:
    netguard.install()
    ap = argparse.ArgumentParser(prog="medcompare-cli")
    ap.add_argument("inputs", nargs="+", help="PDF files or folders")
    ap.add_argument("--json", action="store_true", help="dump full JSON instead of a table")
    ap.add_argument("--password", default=None, help="password for protected PDFs (used once, never stored)")
    args = ap.parse_args(argv)
    pdfs, rejected = collect_pdfs(args.inputs)
    for r in rejected:
        print(f"Skipped (not a PDF): {r}", file=sys.stderr)
    s = load_settings()
    code = 0
    for i, f in enumerate(pdfs):
        rep = process_file(f, args.password, s, sequence=i)
        if args.json:
            print(json.dumps(to_dict(rep), indent=1, ensure_ascii=False))
            continue
        p = rep.patient
        print(f"\n== {rep.file_name}  [{rep.status}]  layout={rep.layout_adapter}")
        if rep.error:
            print("  ERROR:", rep.error)
            code = 1
            continue
        print(f"  patient: {p.name!r} age={p.age_years} sex={p.sex} id={p.patient_id} lab={p.lab!r}")
        print(f"  date used: {rep.dates.used} ({rep.dates.used_source})   pages: {rep.page_count} "
              f"({', '.join(pg.kind for pg in rep.pages)})")
        for w in rep.warnings:
            print("  warning:", w)
        for x in rep.parameters:
            val = x.value_text
            print(f"  {x.panel[:22]:22} | {x.raw_name[:34]:34} | {(x.canonical or '??')[:24]:24} | {x.operator}{val:>8} {x.unit:10} | "
                  f"ref={x.ref_text[:28]:28} | pf={x.flag_printed or '-'} cf={x.flag_computed or '-'} | conf={x.confidence:.2f}")
        for n in rep.narratives:
            print(f"  narrative [{n.title}]: {n.text[:120]}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
