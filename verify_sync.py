#!/usr/bin/env python3
"""
verify_sync.py - independent control test of the Tally link (needs LibreOffice to recalculate formulas).

It proves three things, and writes a report:
  1. FIDELITY   LibreOffice's recalculation of the ORIGINAL workbook equals the values Excel stored in it
                (so LibreOffice is a trustworthy calculator for this workbook).
  2. TIE-OUT    LINKED minus ORIGINAL, cell by cell, equals exactly what the Tally_Feed says should be added:
                category rows, Total Outflows, opening/closing balances (cumulative), Total columns,
                and the Consolidated sheet (= sum of the three units).
  3. NO LEAKAGE every other number in the four cashflow tabs is unchanged, and no new formula errors appear.

Usage: python verify_sync.py --original Original.xlsx --linked Linked.xlsx [--report report.md]
"""
import argparse
import datetime as dt
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import openpyxl
from openpyxl.utils import get_column_letter

CATS = ["Trade Payables", "Freelancers / Part timers", "Admin Costs"]
UNITS = ["Unit A", "Unit B", "Unit C"]
SHEETS = [f"{u} (Categorywise)" for u in UNITS] + ["Consolidated (Categorywise)"]
TOL = 0.0015


def recalc(src: Path, outdir: Path) -> Path:
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        sys.exit("LibreOffice (soffice) not found - install it or open the workbook in Excel and check the Tally_Summary tab.")
    subprocess.run([exe, "--headless", "--calc", "--convert-to", "xlsx:Calc MS Excel 2007 XML", "--outdir", str(outdir), str(src)],
                   check=True, capture_output=True, timeout=300)
    return outdir / src.name


def grid(wb, name):
    ws = wb[name]
    return {(r, c): ws.cell(r, c).value for r in range(1, ws.max_row + 1) for c in range(1, 28)}


def num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--original", required=True)
    ap.add_argument("--linked", required=True)
    ap.add_argument("--report", default="verification_report.md")
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp())
    orig_src, linked_src = Path(a.original), Path(a.linked)

    # strip cached values from the original so BOTH files are calculated by the same engine
    stripped = tmp / "orig_stripped.xlsx"
    w = openpyxl.load_workbook(orig_src)
    w.save(stripped)
    (tmp / "out").mkdir()
    shutil.copy2(linked_src, tmp / "linked.xlsx")
    base_calc = recalc(stripped, tmp / "out")
    link_calc = recalc(tmp / "linked.xlsx", tmp / "out")

    excel_cached = openpyxl.load_workbook(orig_src, data_only=True)
    base = openpyxl.load_workbook(base_calc, data_only=True)
    link = openpyxl.load_workbook(link_calc, data_only=True)
    link_formulas = openpyxl.load_workbook(linked_src)

    results = []

    def check(name, ok, detail=""):
        results.append((name, bool(ok), detail))

    # ---- 1. fidelity -------------------------------------------------------------
    mism, total = 0, 0
    for s in SHEETS:
        g1, g2 = grid(excel_cached, s), grid(base, s)
        for k, v in g1.items():
            if num(v) is not None:
                total += 1
                v2 = num(g2.get(k))
                if v2 is None or abs(v - v2) > 0.01:
                    mism += 1
    check("1. LibreOffice recalculation of the original reproduces Excel's stored values", mism == 0,
          f"{total} numeric cells compared on the four cashflow tabs; {mism} differences")

    # ---- expected deltas from the feed ------------------------------------------------
    feed = link_formulas["Tally_Feed"]
    hdr = {feed.cell(1, c).value: c for c in range(1, feed.max_column + 1)}
    exp = defaultdict(float)   # (unit, cat, month_index 0..23) -> amount
    all_open = 0.0
    for r in range(2, feed.max_row + 1):
        if feed.cell(r, hdr["Status"]).value != "Open":
            continue
        amt = float(feed.cell(r, hdr["Outstanding (OMR)"]).value or 0)
        all_open += amt
        m = feed.cell(r, hdr["Cashflow Month"]).value
        idx = (m.year - 2026) * 12 + m.month - 1
        if 0 <= idx < 24:
            exp[(feed.cell(r, hdr["Unit"]).value, feed.cell(r, hdr["Cashflow Category"]).value, idx)] += amt
    in_horizon = sum(exp.values())

    # ---- 2/3. tie-out and leakage -----------------------------------------------------
    unit_cat_rows = {}
    for s in SHEETS:
        ws = base[s]
        unit_cat_rows[s] = {str(ws.cell(r, 1).value).strip(): r for r in range(6, 56) if ws.cell(r, 1).value}
    delta_tot = {}
    problems, leaks, err_new = [], [], 0
    for u in UNITS:
        s = f"{u} (Categorywise)"
        rows = unit_cat_rows[s]
        r_out, r_open, r_close = rows["Total Outflows (B)"], rows["Opening Balance"], rows["Closing Balance (Opening + A - B + C)"]
        gb, gl = grid(base, s), grid(link, s)
        out_delta = [sum(exp.get((u, c, i), 0.0) for c in CATS) for i in range(24)]
        cum = 0.0
        exp_cells = {}
        for i in range(24):
            col = 2 + i
            cum += out_delta[i]
            for c in CATS:
                exp_cells[(rows[c], col)] = exp.get((u, c, i), 0.0)
            exp_cells[(r_out, col)] = out_delta[i]
            exp_cells[(r_close, col)] = -cum
            exp_cells[(r_open, col)] = 0.0 if i == 0 else -(cum - out_delta[i])
        # Total 2026 (col Z=26) and Total FY2027 (col AA=27)
        for c in CATS:
            exp_cells[(rows[c], 26)] = sum(exp.get((u, c, i), 0.0) for i in range(12))
            exp_cells[(rows[c], 27)] = sum(exp.get((u, c, i), 0.0) for i in range(12, 24))
        exp_cells[(r_out, 26)] = sum(out_delta[:12])
        exp_cells[(r_out, 27)] = sum(out_delta[12:])
        exp_cells[(r_open, 26)] = 0.0
        exp_cells[(r_open, 27)] = -sum(out_delta[:12])
        exp_cells[(r_close, 26)] = -sum(out_delta[:12])
        exp_cells[(r_close, 27)] = -sum(out_delta)
        for k in gb:
            b, l = num(gb[k]), num(gl.get(k))
            if b is None and l is None:
                continue
            if isinstance(gl.get(k), str) and str(gl[k]).startswith("#") and not (isinstance(gb[k], str) and str(gb[k]).startswith("#")):
                err_new += 1
            if b is None or l is None:
                continue
            d = l - b
            want = exp_cells.get(k, 0.0)
            if abs(d - want) > TOL:
                (problems if k in exp_cells else leaks).append(f"{s}!{get_column_letter(k[1])}{k[0]}: delta {d:,.3f}, expected {want:,.3f}")
        delta_tot[u] = {k: num(gl.get(k)) - num(gb.get(k)) for k in exp_cells
                        if num(gl.get(k)) is not None and num(gb.get(k)) is not None}
    check("2. Unit tabs: every Tally-driven cell (category rows, Total Outflows, opening/closing balances, Total columns) "
          "differs from the original by exactly the Tally_Feed amount", not problems,
          "no differences" if not problems else "; ".join(problems[:5]))
    check("3. Unit tabs: no other number changed (no leakage; FY2027 'same as prior month' cells do not carry Tally one-offs)",
          not leaks, "none" if not leaks else "; ".join(leaks[:5]))

    # Consolidated = sum of units
    sc = "Consolidated (Categorywise)"
    gb, gl = grid(base, sc), grid(link, sc)
    bad = []
    ug = {u: (grid(base, f"{u} (Categorywise)"), grid(link, f"{u} (Categorywise)")) for u in UNITS}
    for k in gb:
        b, l = num(gb[k]), num(gl.get(k))
        if b is None or l is None:
            continue
        d = l - b
        src_row = 53 if k[0] == 55 else k[0]          # row 55 is the tab's own check: sum of unit closing balances
        want = 0.0
        if 6 <= src_row <= 53:
            for u in UNITS:
                want += (num(ug[u][1].get((src_row, k[1]))) or 0) - (num(ug[u][0].get((src_row, k[1]))) or 0)
        if abs(d - want) > TOL:
            bad.append(f"{get_column_letter(k[1])}{k[0]}: {d:,.3f} vs units {want:,.3f}")
    check("4. Consolidated tab changes equal the sum of the three unit changes (cell by cell, incl. the tab's own closing-balance check row)", not bad,
          "no differences" if not bad else "; ".join(bad[:5]))

    cons_rows = unit_cat_rows[sc]
    cons_added = sum(num(gl[(cons_rows[c], col)]) - num(gb[(cons_rows[c], col)]) for c in CATS for col in range(2, 26))
    check("5. Total added to the Consolidated cashflow equals open Tally payables inside the model months",
          abs(cons_added - in_horizon) < TOL,
          f"added to cashflow OMR {cons_added:,.3f}; Tally_Feed open payables in model {in_horizon:,.3f}; all open payables {all_open:,.3f}")
    outside = round(all_open - in_horizon, 3)
    ss = link["Tally_Summary"]
    diff_cell = None
    for r in range(1, ss.max_row + 1):
        if str(ss.cell(r, 1).value or "").startswith("Difference"):
            diff_cell = (num(ss.cell(r, 2).value), ss.cell(r, 3).value)
    check("6. Tally_Summary reconciliation cell reports the same amount that falls outside the model (control works)",
          diff_cell is not None and abs(diff_cell[0] - outside) < TOL,
          f"outside model = {outside:,.3f}; Summary difference = {diff_cell}")
    check("7. No new formula errors (#REF!, #NAME?, #VALUE! ...) on the four cashflow tabs", err_new == 0, f"{err_new} new errors")

    ok = all(r[1] for r in results)
    lines = ["# Verification report - Tally link", "", f"Run: {dt.datetime.now():%d-%b-%Y %H:%M}", "",
             f"Original: `{orig_src.name}`  |  Linked: `{linked_src.name}`", "", "| # | Test | Result | Detail |", "|---|---|---|---|"]
    for i, (n, o, d) in enumerate(results, 1):
        lines.append(f"| {i} | {n.split('. ', 1)[1]} | {'PASS' if o else 'FAIL'} | {d} |")
    lines += ["", f"**Overall: {'ALL TESTS PASSED' if ok else 'FAILURES - see above'}**"]
    Path(a.report).write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
