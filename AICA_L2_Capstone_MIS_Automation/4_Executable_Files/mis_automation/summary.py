"""Pure (GUI-independent) logic: run the pipeline on a trial balance and summarise the model for the desktop dashboard."""
from __future__ import annotations

import time
from pathlib import Path

FILE_LABELS = {
    "MIS_Pack.xlsx": ("MIS Excel pack", "Dashboard, P&L, profit-centre matrix, trend, KPIs, checks"),
    "Financial_Statements.xlsx": ("Financial statements", "SOFP, SOPL, SOCE, cash flow, notes, checks"),
    "Management_Presentation.pptx": ("Management presentation", "11 slides, editable charts, speaker notes"),
    "AI_Commentary_Prompt.md": ("AI commentary prompt", "Verified figures + instructions for an AI narrative"),
}


def label_for(name: str):
    for suffix, (title, desc) in FILE_LABELS.items():
        if name.endswith(suffix):
            return title, desc
    return name, ""


def _num(v) -> float:
    return float(v) if v is not None else 0.0


def build_summary(model, inp, com) -> dict:
    """Plain-JSON summary of the model for the dashboard (all numbers come from the engine)."""
    x = model.metrics
    A, B, P = x["ytd"]["Actual"], x["ytd"]["Budget"], x["ytd"]["PY"]
    cf, k0, k1 = x["cf"], x["kpi_open"], x["kpi_close"]

    def line(label, key, cost=False):
        a, b, p = _num(A[key]), _num(B[key]), _num(P[key])
        sign = -1 if cost else 1
        return {"label": label, "actual": a, "budget": b, "py": p,
                "var_b": sign * (a - b), "var_b_pct": (sign * (a - b) / abs(b)) if b else None,
                "var_p": sign * (a - p), "var_p_pct": (sign * (a - p) / abs(p)) if p else None}

    pnl = [line("Revenue", "REV"), line("Total direct costs", "TDC", True), line("Gross profit", "GP"),
           line("Overheads (excl. D&A)", "TOH", True), line("EBITDA", "EBITDA"), line("EBIT", "EBIT"),
           line("Profit before tax", "PBT"), line("Profit after tax", "PAT")]

    names = {r["Profit Center"]: r["Name"] for _, r in inp.pcs.iterrows()}
    types = {r["Profit Center"]: r["Type"] for _, r in inp.pcs.iterrows()}
    pcs = []
    for code, d in x["pc"].items():
        a, b, p = d["Actual"], d["Budget"], d["PY"]
        pcs.append({"code": code, "name": names.get(code, code), "type": types.get(code, ""),
                    "rev": _num(a["REV"]), "rev_b": _num(b["REV"]), "rev_p": _num(p["REV"]),
                    "ebitda": _num(a["EBITDA"]), "ebitda_b": _num(b["EBITDA"]), "ebitda_p": _num(p["EBITDA"]),
                    "margin": (_num(a["EBITDA"]) / _num(a["REV"])) if _num(a["REV"]) else None})

    months = list(range(1, model.rep_month + 1))
    series = {"months": [f"M{m:02d}" for m in months],
              "rev_actual": [_num(v) for v in model.monthly_series("REV", "Actual")],
              "rev_budget": [_num(v) for v in model.monthly_series("REV", "Budget")],
              "rev_py": [_num(v) for v in model.monthly_series("REV", "PY")],
              "ebitda_actual": [_num(v) for v in model.monthly_series("EBITDA", "Actual")],
              "ebitda_budget": [_num(v) for v in model.monthly_series("EBITDA", "Budget")]}

    def pct(a, b):
        return (a / b - 1) if b else None

    kpis = [
        {"label": "Revenue YTD", "value": _num(A["REV"]), "fmt": "m", "sub_b": pct(_num(A["REV"]), _num(B["REV"])), "sub_p": pct(_num(A["REV"]), _num(P["REV"]))},
        {"label": "Gross margin", "value": _num(A["GPP"]), "fmt": "pct", "sub_b": None, "sub_p": None,
         "note": f"Budget {_num(B['GPP']) * 100:.1f}%"},
        {"label": "EBITDA YTD", "value": _num(A["EBITDA"]), "fmt": "m", "sub_b": pct(_num(A["EBITDA"]), _num(B["EBITDA"])), "sub_p": pct(_num(A["EBITDA"]), _num(P["EBITDA"]))},
        {"label": "Profit after tax", "value": _num(A["PAT"]), "fmt": "m", "sub_b": pct(_num(A["PAT"]), _num(B["PAT"])), "sub_p": pct(_num(A["PAT"]), _num(P["PAT"]))},
        {"label": "Closing cash", "value": _num(cf["Closing cash"]), "fmt": "m", "sub_b": None, "sub_p": None,
         "note": f"Opening {_num(cf['Opening cash']) / 1e6:,.2f}m"},
        {"label": "DSO (days)", "value": _num(k1["DSO"]), "fmt": "days", "sub_b": None, "sub_p": None,
         "note": f"Opening {_num(k0['DSO']):.0f} days"},
    ]

    cash = [("Profit before tax", cf["PBT"]), ("Depreciation", cf["Depreciation"]), ("EOSB movement", cf["EOSB movement"]),
            ("Receivables", cf["Receivables"]), ("Inventories", cf["Inventories"]), ("Payables", cf["Payables"]),
            ("Tax paid", cf["Tax paid"]), ("Net cash from operations", cf["Net cash from operations"]),
            ("Capex", cf["Capex"]), ("Net cash from financing", cf["Net cash from financing"]),
            ("Net change in cash", cf["Net change in cash"]), ("Closing cash", cf["Closing cash"])]
    ratio_rows = [("DSO (days)", k0["DSO"], k1["DSO"], "d"), ("DIO (days)", k0["DIO"], k1["DIO"], "d"),
                  ("DPO (days)", k0["DPO"], k1["DPO"], "d"), ("Cash conversion cycle (days)", k0["CCC"], k1["CCC"], "d"),
                  ("Current ratio", k0["Current ratio"], k1["Current ratio"], "x"), ("Quick ratio", k0["Quick ratio"], k1["Quick ratio"], "x"),
                  ("Net debt", k0["Net debt"], k1["Net debt"], "n"), ("Gearing", k0["Gearing"], k1["Gearing"], "p"),
                  ("Net debt / EBITDA (annualised)", k0["Net debt / EBITDA (annualised)"], k1["Net debt / EBITDA (annualised)"], "x"),
                  ("Interest cover", k0["Interest cover"], k1["Interest cover"], "x")]

    return {
        "company": model.company, "currency": model.currency, "fy": model.fy, "rep_month": model.rep_month,
        "period": com.get("label", ""), "kpis": kpis, "pnl": pnl, "pcs": pcs, "series": series,
        "cash": [{"label": k, "value": _num(v)} for k, v in cash],
        "ratios": [{"label": k, "open": _num(o), "close": _num(c), "kind": kind} for k, o, c, kind in ratio_rows],
        "headlines": list(com.get("headlines", [])),
        "actions": [{"issue": i, "action": a} for i, a in com.get("actions", [])],
    }


def generate(src, out_dir, make_ppt: bool = True, source_name: str = "") -> dict:
    """Validate the workbook and run the pipeline. Never raises for data problems - returns {"ok": False, "message", "checks"}."""
    from . import commentary, engine, loader, pipeline

    src = Path(src)
    t0 = time.time()
    if not src.exists():
        return {"ok": False, "message": f"File not found: {src}", "checks": []}
    if src.suffix.lower() != ".xlsx":
        return {"ok": False, "message": "Please choose an Excel workbook (.xlsx). Old .xls and .csv files are not supported - "
                                        "open the file in Excel and use Save As > Excel Workbook (.xlsx).", "checks": []}
    try:
        inp = loader.load_inputs(src)
    except loader.ValidationError as exc:
        return {"ok": False, "message": str(exc), "checks": []}
    checks = [{"name": n, "ok": bool(ok), "detail": d} for n, ok, d in inp.checks]
    if not inp.passed:
        failed = [c["name"] for c in checks if not c["ok"]]
        return {"ok": False, "checks": checks, "warnings": list(inp.warnings),
                "message": "The trial balance failed input validation, so no reports were produced.\nFailed: " + "; ".join(failed)}
    try:
        res = pipeline.run(src, out_dir, make_ppt=make_ppt, verbose=False)
    except loader.ValidationError as exc:
        return {"ok": False, "message": str(exc), "checks": checks}
    model = res["model"]
    com = commentary.build_commentary(model)
    order = list(FILE_LABELS)
    paths = sorted((p for p in Path(out_dir).iterdir() if p.is_file()),
                   key=lambda p: next((i for i, suf in enumerate(order) if p.name.endswith(suf)), 99))
    files = []
    for p in paths:
        title, desc = label_for(p.name)
        files.append({"name": p.name, "title": title, "desc": desc, "size": p.stat().st_size, "path": str(p)})
    return {"ok": True, "seconds": round(time.time() - t0, 1), "source_name": source_name or src.name, "checks": checks,
            "warnings": list(inp.warnings), "files": files, "summary": build_summary(model, inp, com)}
