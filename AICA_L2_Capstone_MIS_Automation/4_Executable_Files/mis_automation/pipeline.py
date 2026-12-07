"""End-to-end pipeline: load -> validate -> model -> MIS.xlsx + FS.xlsx + PPTX (+ AI prompt)."""
from __future__ import annotations

import time
from pathlib import Path

from . import commentary, engine, fs_workbook, loader, mis_workbook, ppt_deck, sample_data


def run(input_path: Path | str, out_dir: Path | str, make_ppt: bool = True, verbose: bool = True) -> dict:
    t0 = time.time()
    log = (lambda *a: print(*a)) if verbose else (lambda *a: None)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    log(f"[1/5] Loading and validating {Path(input_path).name} ...")
    inp = loader.load_inputs(input_path)
    for name, ok, detail in inp.checks:
        log(f"      [{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if not ok else ""))
    for w in inp.warnings:
        log(f"      [WARN] {w}")
    if not inp.passed:
        raise loader.ValidationError("Input validation failed - fix the TB before reports are produced (see FAIL lines above).")

    log("[2/5] Building model and independent KPI engine ...")
    model = engine.build_model(inp)
    cf = model.metrics["cf"]
    if abs(cf["Closing cash"] - model.metrics["tb_cash_close"]) > 1:
        raise loader.ValidationError(
            f"Cash-flow does not reconcile to TB cash (difference {cf['Closing cash'] - model.metrics['tb_cash_close']:,.0f}). "
            "Check for equity movements (reserves / retained earnings) not modelled.")

    tag = f"{model.company.split()[0]}_{model.fy}_{model.rep_month:02d}"
    mis_path = out / f"{tag}_MIS_Pack.xlsx"
    fs_path = out / f"{tag}_Financial_Statements.xlsx"
    ppt_path = out / f"{tag}_Management_Presentation.pptx"
    prompt_path = out / f"{tag}_AI_Commentary_Prompt.md"

    log("[3/5] Writing MIS workbook ...")
    mis_workbook.build_mis(model, mis_path)
    log("[4/5] Writing Financial Statements workbook ...")
    fs_workbook.build_fs(model, fs_path)
    if make_ppt:
        log("[5/5] Writing PowerPoint presentation ...")
        ppt_deck.build_ppt(model, ppt_path, {"input_checks": len(inp.checks), "mis_checks": 13, "fs_checks": 16})
    com = commentary.build_commentary(model)
    prompt_path.write_text(commentary.ai_prompt(model, com), encoding="utf-8")

    result = {"model": model, "mis": mis_path, "fs": fs_path, "ppt": ppt_path if make_ppt else None,
              "prompt": prompt_path, "seconds": time.time() - t0}
    log(f"\nDone in {result['seconds']:.1f}s. Files written to: {out.resolve()}")
    return result
