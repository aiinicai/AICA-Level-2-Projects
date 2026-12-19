"""Starting situations (config/situations.json): what to ask at company creation and the extra to-do items for each."""
import json
from pathlib import Path

import pandas as pd

from .utils import clean_str

CONFIG = Path(__file__).resolve().parent.parent / "config" / "situations.json"


def load(cfg=None):
    return (cfg or {}).get("situations") or json.loads(CONFIG.read_text(encoding="utf-8"))


def by_id(sid, cfg=None):
    return next((s for s in load(cfg)["situations"] if s["id"] == sid), None)


def of_company(company, cfg=None):
    """The company's situation (stored by its label in the Company sheet); older companies: worked out from First Financial Year."""
    lab = clean_str(company.get("Starting Situation"))
    sits = load(cfg)["situations"]
    hit = next((s for s in sits if s["label"] == lab), None)
    if hit:
        return hit
    first = clean_str(company.get("First Financial Year")).lower() == "yes"
    return next((s for s in sits if bool(s.get("first_year")) == first and not s.get("roll_forward")), None)


def _amounts(df, cols):
    cols = [c for c in cols if c in df.columns]
    return float(df[cols].apply(pd.to_numeric, errors="coerce").abs().sum().sum()) if cols and len(df) else 0.0


def _year_rows(df, year):
    return df[df["Year"].astype(str).str.upper() == year] if "Year" in df.columns else df.iloc[0:0]


def _num_cols(df, skip):
    return [c for c in df.columns if c not in skip]


# each check returns True when the to-do item should show
CHECKS = {
    "period_start_missing": lambda R, p, prior: not (clean_str(R.company.get("Period Start Date")) or clean_str(R.company.get("Date of Incorporation"))),
    "equity_opening_present": lambda R, p, prior: _amounts(p["Equity_Movements"], ["PY"]) > 0,
    "py_tb_missing": lambda R, p, prior: len(R.tb) > 0 and R.tb["PY ERP"].abs().sum() == 0,
    "cy_tb_missing": lambda R, p, prior: not len(R.tb) or R.tb["CY Closing"].abs().sum() == 0,
    "py_reported_missing": lambda R, p, prior: prior is None and not len(p["PY_Reported"]),
    "ppe_py_missing": lambda R, p, prior: _amounts(_year_rows(p["PPE_Movement"], "PY"), _num_cols(p["PPE_Movement"], ("Year", "Asset Class"))) == 0,
    "equity_py_missing": lambda R, p, prior: len(p["Equity_Movements"]) == 0,
    "ageing_py_missing": lambda R, p, prior: all(_amounts(_year_rows(p[s], "PY"), _num_cols(p[s], ("Year", "Category"))) == 0
                                                 for s in ("Ageing_Receivables", "Ageing_Payables") if s in p),
    # carried texts are reviewed with the notes: the reminder stays until every note is signed off as Reviewed
    "texts_not_reviewed": lambda R, p, prior: int((p["Note_Settings"]["Status"] == "Reviewed").sum()) < len(R.notes),
}


def todo(R, pack, prior=None, cfg=None):
    """[(level, text, link)] for the company's situation; unknown checks are skipped, never fail."""
    s = of_company(R.company, cfg)
    out = []
    for t in (s or {}).get("todo", []):
        fn = CHECKS.get(t.get("when"))
        try:
            if fn and fn(R, pack, prior):
                out.append((t.get("level", "warn"), t["text"], t.get("link", "/home")))
        except Exception:  # noqa: BLE001 - a missing sheet or column just hides the hint
            continue
    return out
