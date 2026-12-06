"""Orchestrates one full analysis run."""

import time

import pandas as pd

from . import __version__
from .benford import benford
from .config import DEFAULT_PARAMS
from .criteria import run_all
from .loader import combine_tb
from .recon import reconcile


def normalise_params(params):
    p = dict(DEFAULT_PARAMS)
    for k, v in (params or {}).items():
        if k in p and v is not None:
            d = DEFAULT_PARAMS[k]
            try:
                if isinstance(d, bool):
                    v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "yes", "on")
                elif isinstance(d, (int, float)):
                    v = float(v) if str(v).strip() != "" else d
            except ValueError:
                v = d
            p[k] = v
    return p


def run_analysis(tb_open, tb_close, gl, gl_info, params=None, inputs=None, validation=None):
    t = time.time()
    p = normalise_params(params)
    # Blank period -> the financial year containing the median posting date
    dates = gl["Posting_Date"].dropna()
    if len(dates) and (not p["period_start"] or not p["period_end"]):
        try:
            fm, fd = [int(x) for x in str(p["fy_end"]).split("-")]
        except ValueError:
            fm, fd = 3, 31
        med = dates.sort_values().iloc[len(dates) // 2]
        fy_end = pd.Timestamp(med.year, fm, fd)
        if med > fy_end:
            fy_end = pd.Timestamp(med.year + 1, fm, fd)
        fy_start = (fy_end - pd.DateOffset(years=1)) + pd.Timedelta(days=1)
        p["period_start"] = p["period_start"] or fy_start.strftime("%d-%m-%Y")
        p["period_end"] = p["period_end"] or fy_end.strftime("%d-%m-%Y")

    tb = combine_tb(tb_open, tb_close)
    recon_df, recon_summary = reconcile(tb, gl, float(p["tolerance"]))
    results, master = run_all(gl, p, gl_info.get("time_available", False))
    bf = benford(gl["Abs_Amount"])

    return {
        "version": __version__,
        "run_at": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
        "seconds": round(time.time() - t, 2),
        "params": p,
        "inputs": inputs or {},
        "gl_info": gl_info,
        "recon": recon_df,
        "recon_summary": recon_summary,
        "results": results,
        "master": master,
        "benford": bf,
        "gl": gl,
        "validation": validation if validation is not None else pd.DataFrame(columns=["Row_No", "Problem"]),
    }
