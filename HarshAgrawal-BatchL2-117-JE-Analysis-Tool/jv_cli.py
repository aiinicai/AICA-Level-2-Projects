"""Command-line runner (no browser needed).

Examples
  python jv_cli.py --tb-open TB_Opening.csv --tb-close TB_Closing.csv --gl GL_Dump.csv
  python jv_cli.py --tb TB_Combined.xlsx --gl GL_Dump.xlsx --out JV_Report.xlsx \
                   --param large_amount_threshold=1000000 --param weekend_days=Sun
"""

import argparse
import sys
from pathlib import Path

from jvtool.analysis import run_analysis
from jvtool.loader import InputError, load_gl, load_tb
from jvtool.report import build_workbook


def main(argv=None):
    ap = argparse.ArgumentParser(description="Offline JE analysis & TB reconciliation")
    ap.add_argument("--tb-open", help="Opening trial balance (Account_Code, Account_Name, Debit, Credit)")
    ap.add_argument("--tb-close", help="Closing trial balance (same columns)")
    ap.add_argument("--tb", help="Combined TB with Opening_/Closing_ Debit/Credit columns (instead of the two above)")
    ap.add_argument("--gl", required=True, help="GL entry dump")
    ap.add_argument("--out", default="JE_Analysis_Report.xlsx")
    ap.add_argument("--param", action="append", default=[], help="key=value (see jvtool/config.py DEFAULT_PARAMS)")
    a = ap.parse_args(argv)
    try:
        if a.tb:
            tb_o, i_o = load_tb(Path(a.tb).read_bytes(), Path(a.tb).name, "Combined TB")
            tb_c, i_c = None, None
        else:
            if not (a.tb_open and a.tb_close):
                ap.error("give --tb-open and --tb-close, or --tb")
            tb_o, i_o = load_tb(Path(a.tb_open).read_bytes(), Path(a.tb_open).name, "Opening TB")
            tb_c, i_c = load_tb(Path(a.tb_close).read_bytes(), Path(a.tb_close).name, "Closing TB")
        gl, gi, val = load_gl(Path(a.gl).read_bytes(), Path(a.gl).name)
    except InputError as e:
        print("INPUT ERROR:", e)
        return 2
    params = dict(kv.split("=", 1) for kv in a.param)
    inputs = {"Opening TB" if i_c else "Combined TB": i_o, "GL Dump": gi}
    if i_c:
        inputs["Closing TB"] = i_c
    for i in inputs.values():
        for w in i.get("warnings", []):
            print(f"  ! {i['file']}: {w}")
    res = run_analysis(tb_o, tb_c, gl, gi, params, inputs, val)
    Path(a.out).write_bytes(build_workbook(res))
    rs = res["recon_summary"]
    print(f"\nTB reconciliation: {rs['status']}  ({rs['accounts_with_difference']} account(s) with "
          f"difference, net {rs['net_difference']:,.2f})")
    for c in rs["checks"]:
        print(f"  [{'OK ' if c['ok'] else 'FAIL'}] {c['check']}: difference {c['difference']:,.2f}")
    print("\nCriteria:")
    for r in res["results"]:
        st = r.stats(gl)
        extra = f"{st['journals']:>6,} journals  {st['amount']:>18,.2f}" if r.kind == "exception" else f"{st['rows']:>6,} rows"
        print(f"  {r.id} {r.name[:55]:<55} {extra}  {r.note[:60]}")
    print(f"\nExceptions master: {len(res['master']):,} journals. Report written: {a.out}  ({res['seconds']} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
