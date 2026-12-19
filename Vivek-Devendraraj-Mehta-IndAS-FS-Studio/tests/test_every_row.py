"""Every-row test: a trial balance with one GL on EVERY row of the mapping library (both years).
The full set must hold together: balance sheet balances, SOCIE agrees to the balance sheet, the derived cash flow agrees to cash,
no row lands on the wrong statement, and no error check fails."""
import sys
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.compute import build  # noqa: E402
from engine.config import load_config  # noqa: E402
from engine.loader import load_pack  # noqa: E402
from engine.mapper import Mapper  # noqa: E402
from engine.tb_layout import AMOUNT_COLS  # noqa: E402

CFG = load_config()


def every_row_pack():
    demo = next((ROOT / "sample_data").glob("*Navya*/Complete*"))
    pack = load_pack(demo.read_bytes(), CFG)[0]
    leaves = CFG["master"]["leaves"]
    rows, maps = [], []
    for i, x in enumerate(leaves):
        sign = 1 if x["normal"] == "Dr" else -1
        if x.get("detail") == "Accumulated depreciation":
            sign = -1
        cy, py = sign * 100000.0 * (10 + i), sign * 100000.0 * (9 + i)
        if x.get("flow"):  # a one-year flow account (dividend): last year's flow was closed into retained earnings
            py = 0.0
        code = f"T{i:04d}"
        rows.append({c: 0.0 for c in AMOUNT_COLS} | {"GL Code": code, "GL Name": x["row"], "ERP Group": "", "GL Type": "ERP",
                                                      "CY Closing": float(cy), "PY Closing": float(py)})
        maps.append({"GL Code": code, "Map ID": x["id"], "Source": "Test"})
    tb = pd.DataFrame(rows)
    # equity as real books keep it: reserves change only through movement GLs; the retained earnings / OCI reserve GLs
    # carry last year's closing plus last year's profit / OCI (the ERP closes the P&L at year end)
    lc = {m["GL Code"]: leaves[i] for i, m in enumerate(maps)}
    eq = CFG["layout"]["equity"]
    is_pl = tb["GL Code"].map(lambda g: lc[g]["line_code"].startswith("PL_"))
    is_oci = tb["GL Code"].map(lambda g: lc[g]["line_code"].startswith("PL_OCI"))
    pat_py, oci_py = tb.loc[is_pl & ~is_oci, "PY Closing"].sum(), tb.loc[is_oci, "PY Closing"].sum()
    for i, g in enumerate(tb["GL Code"]):
        x = lc[g]
        if x["line_code"] in (eq["share_capital_line"], eq["other_equity_line"]) and not x.get("flow") and not x.get("detail"):
            add = pat_py if x["row"] == eq["profit_subhead"] and x["id"] == next(
                y["id"] for y in leaves if y["row"] == eq["profit_subhead"] and not y.get("detail")) else (
                oci_py if x["row"] == eq["oci_subhead"] and not x.get("detail") else 0.0)
            tb.at[i, "CY Closing"] = tb.at[i, "PY Closing"] + add
        elif x["line_code"] == eq["other_equity_line"] and x.get("detail"):  # movement GLs: this year's flow only
            tb.at[i, "PY Closing"] = 0.0
    cash = next(x for x in leaves if x["line_code"] == "BS_CASH")
    plug = {c: -tb[c].sum() for c in ("CY Closing", "PY Closing")}
    tb = pd.concat([tb, pd.DataFrame([{c: 0.0 for c in AMOUNT_COLS} | {"GL Code": "TCASH", "GL Name": "Bank - balancing", "ERP Group": "",
                                                                        "GL Type": "ERP", **plug}])], ignore_index=True)
    maps.append({"GL Code": "TCASH", "Map ID": cash["id"], "Source": "Test"})
    pack["TB"] = tb
    pack["Mapping"] = Mapper(CFG).to_mapping(pd.DataFrame(maps))
    for s in ("Adjustments", "CF_Inputs", "Equity_Movements", "PPE_Movement", "PY_Decisions", "PY_Reported"):
        pack[s] = pack[s].iloc[0:0]
    return pack


class TestEveryRow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.R = build(every_row_pack(), CFG)

    def test_every_row_reaches_its_statement(self):
        mp = self.R.tb
        self.assertEqual(int((mp["Line Code"] == "").sum()), 0)
        lines = {it["code"] for s in CFG["layout"]["statements"].values() for it in s["items"] if it.get("type") == "line"}
        self.assertTrue(set(mp["Line Code"]) <= lines)

    def test_balance_sheet_balances(self):
        v = self.R["values"]
        keys = CFG["layout"]["keys"]
        for y in ("CY", "PY"):
            self.assertAlmostEqual(v[keys["total_assets"]][y], v[keys["total_eq_liab"]][y], delta=0.05, msg=y)

    def test_socie_agrees_to_balance_sheet(self):
        so = self.R["socie"]
        for c in so["components"]:
            self.assertAlmostEqual(so["close_cy"][c], so["bs_cy"][c], delta=0.05, msg=c)

    def test_cash_flow_agrees_to_cash(self):
        cf = {r["code"]: r for r in self.R["cashflow"] if r["code"]}
        cash = self.R["values"][CFG["layout"]["keys"]["cash"]]["CY"]
        self.assertAlmostEqual(cf["CF_CLOSE"]["CY"], cash, delta=0.05)

    def test_no_error_checks(self):
        # figures typed in for the demo company (shareholding, ageing, note forms) cannot agree to synthetic balances; the
        # previous-year cash flow comes from last year's statements / inputs, not from a single trial balance
        skip = ("Note forms", "Share capital", "Ageing")
        bad = [c for c in self.R.checks if c["Status"] == "Error" and c["Area"] not in skip and not (c["Area"] == "Cash flow" and c["Year"] == "PY")]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
