"""Read the input TB workbook and run data-quality validation (control checks)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

REQUIRED = {
    "TB": ["Period", "Balance Type", "GL Code", "GL Name", "Profit Center", "Debit", "Credit"],
    "Budget": ["Period", "GL Code", "Profit Center", "Amount"],
    "Prior_Year": ["Period", "GL Code", "Profit Center", "Amount"],
    "Mapping": ["GL Code", "GL Name", "Account Type", "FS Statement", "FS Caption", "FS Group", "MIS Line", "MIS Section"],
    "Profit_Centers": ["Profit Center", "Name", "Type"],
    "Config": ["Parameter", "Value"],
}


class ValidationError(Exception):
    pass


@dataclass
class Inputs:
    tb: pd.DataFrame
    budget: pd.DataFrame
    py: pd.DataFrame
    mapping: pd.DataFrame
    pcs: pd.DataFrame
    config: dict
    source: str = ""
    checks: list = field(default_factory=list)      # (name, passed, detail)
    warnings: list = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(ok for _, ok, _ in self.checks)


def _split_period(df: pd.DataFrame) -> pd.DataFrame:
    p = df["Period"].astype(str).str.strip()
    bad = ~p.str.match(r"^\d{4}-(0[1-9]|1[0-2])$")
    if bad.any():
        raise ValidationError(f"Invalid Period values (expected YYYY-MM): {sorted(set(p[bad]))[:5]}")
    df = df.copy()
    df["Year"] = p.str[:4].astype(int)
    df["Month"] = p.str[5:7].astype(int)
    return df


def load_inputs(path: str | Path) -> Inputs:
    path = Path(path)
    if not path.exists():
        raise ValidationError(f"Input file not found: {path}")
    try:
        sheets = pd.read_excel(path, sheet_name=None)
    except Exception as exc:  # corrupt / not an xlsx
        raise ValidationError(f"Cannot read '{path.name}' as an Excel workbook: {exc}") from exc

    for name, cols in REQUIRED.items():
        if name not in sheets:
            raise ValidationError(f"Missing sheet '{name}' in {path.name}")
        miss = [c for c in cols if c not in sheets[name].columns]
        if miss:
            raise ValidationError(f"Sheet '{name}' is missing column(s): {miss}")

    tb = _split_period(sheets["TB"])
    tb["Debit"] = pd.to_numeric(tb["Debit"], errors="coerce").fillna(0)
    tb["Credit"] = pd.to_numeric(tb["Credit"], errors="coerce").fillna(0)
    tb["GL Code"] = tb["GL Code"].astype(int)
    tb["Profit Center"] = tb["Profit Center"].astype(str).str.strip()

    mapping = sheets["Mapping"].copy()
    mapping["GL Code"] = mapping["GL Code"].astype(int)
    mapping["MIS Line"] = mapping["MIS Line"].fillna("")
    mapping["FS Group"] = mapping["FS Group"].fillna("")
    pcs = sheets["Profit_Centers"].copy()
    pcs["Profit Center"] = pcs["Profit Center"].astype(str).str.strip()

    def clean_book(df):
        df = _split_period(df)
        df["GL Code"] = df["GL Code"].astype(int)
        df["Profit Center"] = df["Profit Center"].astype(str).str.strip()
        df["Amount"] = pd.to_numeric(df["Amount"], errors="coerce").fillna(0)
        return df

    budget, py = clean_book(sheets["Budget"]), clean_book(sheets["Prior_Year"])
    config = dict(zip(sheets["Config"]["Parameter"], sheets["Config"]["Value"]))

    inp = Inputs(tb=tb, budget=budget, py=py, mapping=mapping, pcs=pcs, config=config, source=path.name)
    _validate(inp)
    return inp


def _validate(inp: Inputs) -> None:
    add = lambda name, ok, detail="": inp.checks.append((name, bool(ok), detail))
    tb, mp, pcs = inp.tb, inp.mapping, inp.pcs

    # --- hard structural rules (stop the run) ---------------------------------------
    unknown_gl = sorted(set(tb["GL Code"]) - set(mp["GL Code"]))
    if unknown_gl:
        raise ValidationError(f"GL codes in TB with no mapping: {unknown_gl}")
    for nm, df in (("Budget", inp.budget), ("Prior_Year", inp.py)):
        u = sorted(set(df["GL Code"]) - set(mp["GL Code"]))
        if u:
            raise ValidationError(f"GL codes in {nm} with no mapping: {u}")
    unknown_pc = sorted(set(tb["Profit Center"]) - set(pcs["Profit Center"]))
    if unknown_pc:
        raise ValidationError(f"Profit centres in TB not defined in Profit_Centers: {unknown_pc}")
    if (tb[["Debit", "Credit"]] < 0).any().any():
        raise ValidationError("Negative Debit/Credit values found - enter positive amounts in the proper column.")
    if mp["GL Code"].duplicated().any():
        raise ValidationError("Duplicate GL codes in Mapping sheet.")
    if set(tb["Balance Type"]) - {"Movement", "Opening", "Closing"}:
        raise ValidationError("Balance Type must be Movement / Opening / Closing.")

    # --- control checks (reported, and gate the run) ---------------------------------
    op = tb[tb["Balance Type"] == "Opening"]
    cl = tb[tb["Balance Type"] == "Closing"]
    mv = tb[tb["Balance Type"] == "Movement"]
    d_open = op["Debit"].sum() - op["Credit"].sum()
    d_close = (cl["Debit"].sum() + mv["Debit"].sum()) - (cl["Credit"].sum() + mv["Credit"].sum())
    add("Opening balances: total debits = total credits", abs(d_open) < 1, f"difference {d_open:,.0f}")
    add("Closing balances + YTD P&L: total debits = total credits", abs(d_close) < 1, f"difference {d_close:,.0f}")

    typ = mp.set_index("GL Code")["Account Type"]
    bs_in_mv = mv[mv["GL Code"].map(typ).isin(list("ALE"))]
    add("No balance-sheet accounts posted as monthly movements", bs_in_mv.empty, f"{len(bs_in_mv)} rows")
    pl_in_bal = pd.concat([op, cl])
    pl_in_bal = pl_in_bal[pl_in_bal["GL Code"].map(typ).isin(list("IX"))]
    add("No P&L accounts in opening/closing balance rows", pl_in_bal.empty, f"{len(pl_in_bal)} rows")

    inc_dr = mv[(mv["GL Code"].map(typ) == "I") & (mv["Debit"] > 0)]
    add("Income accounts carry credit movements only (no debit postings)", inc_dr.empty, f"{len(inc_dr)} rows")

    months_act = [int(x) for x in sorted(mv["Month"].unique())]
    rep = int(inp.config.get("Reporting month (1-12)", max(months_act)))
    add("Reporting month has actuals", rep in months_act, f"months present: {months_act}")
    add("Actual months are continuous from January",
        months_act == list(range(1, max(months_act) + 1)), f"{months_act}")
    key = ["Month", "GL Code", "Profit Center"]
    act_keys = set(map(tuple, mv[key].drop_duplicates().values))
    bud_keys = set(map(tuple, inp.budget[key].drop_duplicates().values))
    missing = act_keys - bud_keys
    if missing:
        inp.warnings.append(f"{len(missing)} actual GL/PC/month combinations have no budget line.")
    add("Every P&L GL has a MIS line mapping",
        mp[mp["Account Type"].isin(list("IX"))]["MIS Line"].astype(str).str.len().gt(0).all())
    add("Every balance-sheet GL has an FS caption",
        mp[mp["Account Type"].isin(list("ALE"))]["FS Caption"].astype(str).str.len().gt(0).all())
    inp.config["Reporting month (1-12)"] = rep
