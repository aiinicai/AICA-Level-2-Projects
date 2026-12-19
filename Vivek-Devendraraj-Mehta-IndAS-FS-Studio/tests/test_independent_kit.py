"""Independent dummy companies (SAP S/4HANA Vindhya, Tally Prime Godavari): import -> chart of accounts -> auto-map -> audit
adjustments -> full set. Totals must match the separately built answer keys; SOCIE must agree to the BS; derived cash flow to cash."""
import sys
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from engine.coa import fill_groups, read_gl_master  # noqa: E402
from engine.compute import build  # noqa: E402
from engine.config import load_config  # noqa: E402
from engine.importer import preview_rows, read_raw  # noqa: E402
from engine.loader import load_pack  # noqa: E402
from engine.mapper import Mapper  # noqa: E402
from engine.tb_layout import build_tb, detect, guess_header_row, merge, normalise_code  # noqa: E402

CFG = load_config()
KIT = ROOT / "sample_data" / "Independent ERP test data"
EXPECTED = {"SAP": (1983.65, 254.20, 190.21), "Tally": (694.28, 88.97, 66.57)}  # answer keys (Rs lakhs)


def imp(f, year=None):
    tbc = CFG["tb_columns"]
    d = f.read_bytes()
    raw = read_raw(d, f.name, None, int(guess_header_row(preview_rows(d, f.name, None), tbc)))
    t = detect(list(raw.columns), tbc, raw)
    cc = next((c for c, x in t.items() if x == "Company Code"), None)
    fv = None
    if cc:
        fq = raw[cc].astype(str).str.strip().value_counts()
        fv = [next(v for v in fq.index if v)]
    return build_tb(raw, t, tbc, filter_col=cc, filter_values=fv, as_year=year)[0]


def company(prefix, master, info):
    base = next(KIT.glob(prefix + "*"))
    ch, _ = read_gl_master(next(base.glob(master)).read_bytes(), "x.xlsx", CFG["tb_columns"])
    cy, py = imp(next(base.glob("01*"))), imp(next(base.glob("02*")), "PY")
    tb = pd.DataFrame(columns=cy.columns)
    tb, _ = merge(tb, fill_groups(cy, ch)[0], ["CY"])
    tb, _ = merge(tb, fill_groups(py, ch)[0], ["PY"])
    demo = load_pack(next((ROOT / "sample_data").glob("*Navya*/Complete*")).read_bytes(), CFG)[0]
    for s in ("Adjustments", "PY_Decisions", "PY_Reported", "PPE_Movement", "Ageing_Receivables", "Ageing_Payables", "CF_Inputs", "Equity_Movements"):
        demo[s] = demo[s].iloc[0:0]
    m = Mapper(CFG)
    demo["TB"], demo["Mapping"] = tb, m.to_mapping(m.suggest(tb))
    a = pd.read_excel(next(base.glob(info)), sheet_name="Audit adjustments", dtype=str)
    codes = set(tb["GL Code"])

    def gl(x):
        x = str(x)
        c = normalise_code(x.split(" ")[0]) if x.split(" ")[0].isdigit() else normalise_code(x)
        return c if c in codes else normalise_code(x)
    demo["Adjustments"] = pd.DataFrame({"Adj No": a["Adj No"], "Type": a["Type"], "GL Code": a["Account / Ledger"].map(gl), "Description": a["Description"],
                                        "Debit": pd.to_numeric(a["Debit (Rs)"]), "Credit": pd.to_numeric(a["Credit (Rs)"])}).reindex(
        columns=demo["Adjustments"].columns).fillna("")
    return build(demo, CFG), m.suggest(tb)


@unittest.skipUnless(KIT.exists(), "independent kit not present")
class TestIndependentKit(unittest.TestCase):
    def check(self, key, prefix, master, info):
        R, sug = company(prefix, master, info)
        self.assertEqual(int((sug["Map ID"] == "").sum()), 0, "every GL auto-mapped")
        keys, v = CFG["layout"]["keys"], R["values"]
        for k, exp in zip(("total_assets", "pbt", "pat"), EXPECTED[key]):
            self.assertAlmostEqual(v[keys[k]]["CY"], exp, delta=0.015, msg=k)
        so = R["socie"]
        for c in so["components"]:
            self.assertAlmostEqual(so["close_cy"][c], so["bs_cy"][c], delta=0.015, msg=c)
        cf = {r["code"]: r for r in R["cashflow"] if r["code"]}
        self.assertAlmostEqual(cf["CF_CLOSE"]["CY"], v[keys["cash"]]["CY"], delta=0.015)

    def test_sap(self):
        self.check("SAP", "SAP", "04*", "07*")

    def test_tally(self):
        self.check("Tally", "Tally", "03*", "06*")


if __name__ == "__main__":
    unittest.main()
