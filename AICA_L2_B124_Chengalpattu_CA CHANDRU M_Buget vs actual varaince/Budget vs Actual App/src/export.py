"""Formatted Excel export (XlsxWriter): frozen headers, number formats, colour on variance columns."""
from __future__ import annotations

import io
from typing import Iterable

import numpy as np
import pandas as pd
import xlsxwriter
from xlsxwriter.utility import xl_col_to_name

from .budget_build import MONTH_COLS, BuildResult, guardrails, rollup_build
from .format import ADV, FAV, palette

_PCT_HINTS = ("_pct", "share", "cum_share", "achievement", "mape")
_VARIANCE_HINTS = ("variance", "fye_vs_budget", "yoy_abs", "growth_vs_fye_abs", "overshoot", "change")
SHEET_MAX = 31


def _is_pct(col: str) -> bool:
    return any(h in col for h in _PCT_HINTS) and "abs" not in col


def _safe_sheet(name: str) -> str:
    return "".join(ch for ch in name if ch not in '[]:*?/\\')[:SHEET_MAX]


def _cell(v: object) -> object:
    if v is None:
        return ""
    if isinstance(v, (float, np.floating)):
        return "" if np.isnan(v) or np.isinf(v) else float(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (bool, np.bool_)):
        return "Yes" if v else "No"
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime()
    return v


def write_df(wb: xlsxwriter.Workbook, name: str, df: pd.DataFrame, colourblind: bool = False,
             title: str | None = None, widths: dict[str, int] | None = None) -> None:
    """Write one table: bold frozen header, numeric formats, red/green on variance columns."""
    ws = wb.add_worksheet(_safe_sheet(name))
    pal = palette(colourblind)
    hdr = wb.add_format({"bold": True, "bg_color": "#2F3B4A", "font_color": "#FFFFFF", "border": 1, "text_wrap": True, "valign": "top"})
    num = wb.add_format({"num_format": "#,##0.00;-#,##0.00"})
    pct = wb.add_format({"num_format": "0.0%;-0.0%"})
    dat = wb.add_format({"num_format": "mmm-yy"})
    txt = wb.add_format({"text_wrap": False})
    r0 = 0
    if title:
        ws.write(0, 0, title, wb.add_format({"bold": True, "font_size": 12}))
        r0 = 2
    for j, c in enumerate(df.columns):
        ws.write(r0, j, str(c), hdr)
    for i, row in enumerate(df.itertuples(index=False), start=r0 + 1):
        for j, v in enumerate(row):
            v = _cell(v)
            col = df.columns[j]
            if isinstance(v, float):
                ws.write_number(i, j, v, pct if _is_pct(str(col)) else num)
            elif hasattr(v, "year") and not isinstance(v, str):
                ws.write_datetime(i, j, v, dat)
            else:
                ws.write(i, j, v, txt)
    ws.freeze_panes(r0 + 1, 0)
    n = len(df)
    if n:
        ws.autofilter(r0, 0, r0 + n, max(len(df.columns) - 1, 0))
        dircol = next((c for c in df.columns if str(c) in ("direction", "yoy_direction")), None)
        red = wb.add_format({"font_color": pal[ADV], "bg_color": "#FBE9E7" if not colourblind else "#FFF1D6"})
        green = wb.add_format({"font_color": pal[FAV], "bg_color": "#E8F5EE" if not colourblind else "#E3EEF8"})
        vcols = [j for j, c in enumerate(df.columns) if any(h in str(c) for h in _VARIANCE_HINTS)]
        if dircol is not None:
            dl = xl_col_to_name(list(df.columns).index(dircol))
            for j in vcols:
                rng = (r0 + 1, j, r0 + n, j)
                ws.conditional_format(*rng, {"type": "formula", "criteria": f'=${dl}{r0 + 2}="{ADV}"', "format": red})
                ws.conditional_format(*rng, {"type": "formula", "criteria": f'=${dl}{r0 + 2}="{FAV}"', "format": green})
            ws.conditional_format(r0 + 1, list(df.columns).index(dircol), r0 + n, list(df.columns).index(dircol),
                                  {"type": "cell", "criteria": "==", "value": f'"{ADV}"', "format": red})
            ws.conditional_format(r0 + 1, list(df.columns).index(dircol), r0 + n, list(df.columns).index(dircol),
                                  {"type": "cell", "criteria": "==", "value": f'"{FAV}"', "format": green})
    for j, c in enumerate(df.columns):
        w = (widths or {}).get(str(c))
        if w is None:
            lens = [len(str(x)) for x in df[c].head(200).tolist() if x is not None and not (isinstance(x, float) and np.isnan(x))]
            w = min(60, max(10, len(str(c)) + 2, (max(lens) + 2) if lens else 10))
        ws.set_column(j, j, w)


def to_xlsx(sheets: dict[str, pd.DataFrame], colourblind: bool = False, titles: dict[str, str] | None = None) -> bytes:
    """Bytes of a workbook with one formatted sheet per table (the 'Download as Excel' button)."""
    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(buf, {"in_memory": True, "nan_inf_to_errors": False})
    for name, df in sheets.items():
        write_df(wb, name, df, colourblind, (titles or {}).get(name))
    if not sheets:
        wb.add_worksheet("Empty")
    wb.close()
    return buf.getvalue()


def table_xlsx(df: pd.DataFrame, name: str = "Data", colourblind: bool = False) -> bytes:
    return to_xlsx({name: df}, colourblind)


# --------------------------------------------------------------------------- composite workbooks
def month_labels(fy_start_month: int, year: int) -> list[str]:
    start = pd.Timestamp(year, fy_start_month, 1)
    return [f"{p:%b-%y}" for p in pd.date_range(start, periods=12, freq="MS")]


def fy1_workbook(build: BuildResult, driver_grid: pd.DataFrame, rates: pd.DataFrame | None, assumptions_table: pd.DataFrame,
                 scenario_cmp: pd.DataFrame | None, fy_start_month: int, fy1_start_year: int, colourblind: bool = False) -> bytes:
    """Summary, Monthly Phasing, Driver Assumptions, Line-level Build (with formula text), Scenario Comparison."""
    L = build.lines
    summ = pd.concat([rollup_build(L, []).assign(level="Total"), rollup_build(L, ["account_group"]).rename(columns={"account_group": "level"})],
                     ignore_index=True)
    first = [c for c in ["level"] if c in summ.columns]
    summ = summ[first + [c for c in summ.columns if c not in first]]
    gr = guardrails(L)
    if gr:
        extra = pd.DataFrame({"level": [f"WARNING: {g['message']}" for g in gr]})
        summ = pd.concat([summ, extra], ignore_index=True)
    labels = dict(zip(MONTH_COLS, month_labels(fy_start_month, fy1_start_year)))
    mon = build.monthly.merge(L[["entity", "cost_centre", "gl_code", "gl_name", "account_group", "fy1_annual"]], on=["entity", "cost_centre", "gl_code"])
    mon = mon[["entity", "cost_centre", "gl_code", "gl_name", "account_group", *MONTH_COLS, "fy1_annual"]].rename(columns=labels)
    mon["check_sum_equals_annual"] = (mon[list(labels.values())].sum(axis=1) - mon["fy1_annual"].fillna(0)).round(2).abs() < 0.005
    drv = driver_grid.copy()
    if rates is not None:
        drv = drv.merge(rates, on=["entity", "cost_centre", "gl_code"], how="left")
    line = L[["entity", "cost_centre", "gl_code", "gl_name", "account_group", "driver", "ly_actual", "cy_budget", "cy_fye", "rate_used",
              "fy1_annual", "growth_vs_fye_abs", "growth_vs_fye_pct", "filled", "formula"]]
    sheets = {"Summary": summ, "Monthly Phasing": mon, "Driver Assumptions": drv, "Assumptions": assumptions_table, "Line-level Build": line}
    sheets["Scenario Comparison"] = scenario_cmp if scenario_cmp is not None and len(scenario_cmp) else pd.DataFrame({"note": ["No scenarios compared."]})
    titles = {"Summary": "FY+1 budget summary. Base for every line is CY full-year estimate (FYE), not CY budget."}
    return to_xlsx(sheets, colourblind, titles)


def forecast_workbook(fye_lines: pd.DataFrame, rollups: dict[str, pd.DataFrame], backtest: pd.DataFrame | None,
                      method: str, colourblind: bool = False) -> bytes:
    """FYE by line, rollups, back-test and a separate tab of manual overrides."""
    sheets: dict[str, pd.DataFrame] = {"FYE by line": fye_lines}
    sheets.update({f"FYE by {k}": v for k, v in rollups.items()})
    if backtest is not None:
        sheets["Back-test MAPE"] = backtest
    sheets["Manual overrides"] = fye_lines[fye_lines["overridden"]] if "overridden" in fye_lines else pd.DataFrame()
    titles = {"FYE by line": f"ESTIMATE. Method: {method}. Overridden lines excluded from the automatic method."}
    return to_xlsx(sheets, colourblind, titles)


def report_workbook(items: Iterable[dict], colourblind: bool = False) -> bytes:
    """Chat answers 'added to report': an index sheet plus one sheet per answer (figures, filters, label)."""
    items = list(items)
    index = pd.DataFrame([{"no": i + 1, "question": it["question"], "label": it["label"], "filters": it["filters"], "answer": it["text"]}
                          for i, it in enumerate(items)])
    sheets: dict[str, pd.DataFrame] = {"Report index": index if len(index) else pd.DataFrame({"note": ["Nothing added yet."]})}
    for i, it in enumerate(items):
        t = it.get("table")
        if isinstance(t, pd.DataFrame) and len(t):
            sheets[f"A{i + 1} {it['question'][:20]}"] = t
    return to_xlsx(sheets, colourblind)


def chart_bytes(fig, fmt: str = "png") -> bytes:
    """Static chart export (needs kaleido + a Chromium runtime). Raises RuntimeError when unavailable."""
    try:
        return fig.to_image(format=fmt, scale=2)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"Static chart export unavailable: {exc}") from exc
