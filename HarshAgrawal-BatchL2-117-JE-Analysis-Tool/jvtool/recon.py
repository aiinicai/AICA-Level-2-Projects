"""Trial balance reconciliation: Opening TB + GL movement = Closing TB.

    Opening GL Balance     = Opening Debit - Opening Credit
    GL Movement            = GL Debit Movement - GL Credit Movement
    Derived Closing Bal.   = Opening GL Balance + GL Movement
    Closing TB Balance     = Closing Debit - Closing Credit
    Difference             = Derived Closing Balance - Closing TB Balance   (expected 0)
"""

import numpy as np
import pandas as pd


def reconcile(tb: pd.DataFrame, gl: pd.DataFrame, tolerance: float = 1.0):
    mv = gl.groupby("Account_Code").agg(
        GL_Debit_Movement=("Debit", "sum"),
        GL_Credit_Movement=("Credit", "sum"),
        GL_Lines=("Debit", "size"),
        GL_Name=("Account_Name", "first"),
    ).reset_index()

    r = tb.merge(mv, on="Account_Code", how="outer", indicator=True)
    r["Account_Name"] = r["Account_Name"].fillna("")
    r["Account_Name"] = r["Account_Name"].where(r["Account_Name"].ne(""), r["GL_Name"].fillna(""))
    num = ["Opening_Debit", "Opening_Credit", "Closing_Debit", "Closing_Credit",
           "GL_Debit_Movement", "GL_Credit_Movement", "GL_Lines"]
    r[num] = r[num].fillna(0)

    r["Opening_Balance"] = r["Opening_Debit"] - r["Opening_Credit"]
    r["GL_Movement"] = r["GL_Debit_Movement"] - r["GL_Credit_Movement"]
    r["Derived_Closing"] = r["Opening_Balance"] + r["GL_Movement"]
    r["Closing_TB_Balance"] = r["Closing_Debit"] - r["Closing_Credit"]
    r["Difference"] = (r["Derived_Closing"] - r["Closing_TB_Balance"]).round(2)

    fl = r.select_dtypes("float").columns
    r[fl] = r[fl].round(2) + 0.0          # removes -0.00
    ok = r["Difference"].abs() <= tolerance
    in_tb = r["_merge"].isin(["both", "left_only"])
    in_gl = r["_merge"].isin(["both", "right_only"])
    status = np.select(
        [~in_tb & ok, ~in_tb, ok & ~in_gl & (r["Opening_Balance"] == 0) & (r["Closing_TB_Balance"] == 0),
         ok, ~in_gl],
        ["In GL only - not in TB (nets to zero)", "In GL only - not in TB",
         "Matched (no balance, no movement)", "Matched",
         "Difference - TB moved but no GL entries"],
        default="Difference")
    r["Status"] = status
    r["GL_Lines"] = r["GL_Lines"].astype(int)
    cols = ["Account_Code", "Account_Name", "Opening_Debit", "Opening_Credit", "Opening_Balance",
            "GL_Debit_Movement", "GL_Credit_Movement", "GL_Movement", "Derived_Closing",
            "Closing_Debit", "Closing_Credit", "Closing_TB_Balance", "Difference", "Status",
            "GL_Lines"]
    r = r[cols].copy()
    r["_abs"] = r["Difference"].abs()
    r = r.sort_values(["_abs", "Account_Code"], ascending=[False, True]).drop(columns="_abs")
    r = r.reset_index(drop=True)

    def tot(c):
        return float(round(r[c].sum(), 2))

    checks = [
        _check("Opening TB is balanced (Total Dr = Total Cr)",
               tot("Opening_Debit"), tot("Opening_Credit"), tolerance),
        _check("Closing TB is balanced (Total Dr = Total Cr)",
               tot("Closing_Debit"), tot("Closing_Credit"), tolerance),
        _check("GL dump is balanced (Total Dr = Total Cr)",
               float(round(gl["Debit"].sum(), 2)), float(round(gl["Credit"].sum(), 2)), tolerance),
        _check("Net TB movement (Closing - Opening) = Net GL movement",
               round(tot("Closing_TB_Balance") - tot("Opening_Balance"), 2),
               tot("GL_Movement"), tolerance),
    ]
    diff_rows = r[r["Difference"].abs() > tolerance]
    summary = {
        "accounts_total": int(len(r)),
        "accounts_matched": int((r["Difference"].abs() <= tolerance).sum()),
        "accounts_with_difference": int(len(diff_rows)),
        "accounts_gl_not_in_tb": int(r["Status"].str.startswith("In GL only").sum()),
        "accounts_tb_moved_no_gl": int((r["Status"] == "Difference - TB moved but no GL entries").sum()),
        "net_difference": float(round(r["Difference"].sum(), 2)),
        "absolute_difference": float(round(r["Difference"].abs().sum(), 2)),
        "totals": {c: tot(c) for c in ["Opening_Debit", "Opening_Credit", "GL_Debit_Movement",
                                       "GL_Credit_Movement", "Closing_Debit", "Closing_Credit",
                                       "Difference"]},
        "checks": checks,
        "status": "RECONCILED" if diff_rows.empty and all(c["ok"] for c in checks) else "NOT RECONCILED",
    }
    return r, summary


def _check(name, left, right, tol):
    left, right = round(float(left), 2) + 0.0, round(float(right), 2) + 0.0   # + 0.0 removes -0.00
    diff = round(left - right, 2) + 0.0
    return {"check": name, "left": left, "right": right, "difference": diff,
            "ok": abs(diff) <= tol}
