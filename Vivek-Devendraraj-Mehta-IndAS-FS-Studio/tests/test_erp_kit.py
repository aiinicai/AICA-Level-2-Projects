"""Raw SAP and Tally exports (tools/make_erp_test_kit.py): every file imports to exactly the answer-key statements."""
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import make_erp_test_kit as K  # noqa: E402
from engine.compute import build  # noqa: E402
from engine.config import load_config  # noqa: E402
from engine.importer import preview_rows, read_raw, sheet_names  # noqa: E402
from engine.loader import normalise_sheet  # noqa: E402
from engine.mapper import Mapper  # noqa: E402
from engine.tb_layout import STD_COLS, build_tb, detect, guess_header_row, merge, normalise_code  # noqa: E402

CFG = load_config()
TBC = CFG["tb_columns"]
OUT = Path(tempfile.mkdtemp())
K.main(OUT)
SAP, TAL = OUT / K.SAP["kit"], OUT / K.TALLY["kit"]


def imp(path, year="CY", keep=None, strip=False):
    data = path.read_bytes()
    sh = sheet_names(data, path.name)
    hdr = guess_header_row(preview_rows(data, path.name, sh[0]), TBC)
    raw = read_raw(data, path.name, sh[0], hdr)
    tags = detect(list(raw.columns), TBC, raw)
    cc = next((c for c, t in tags.items() if t == "Company Code"), None)
    tb, info = build_tb(raw, tags, TBC, strip_zeros=strip, filter_col=cc if keep else None, filter_values=keep, as_year="PY" if year == "PY" else None)
    return tb, info


def statements(pack, tb, ids):
    p = {k: v.copy() for k, v in pack.items()}
    p["TB"] = tb
    p["Adjustments"] = p["Adjustments"].iloc[0:0]
    p["Mapping"] = Mapper(CFG).to_mapping(pd.DataFrame({"GL Code": list(ids), "Map ID": list(ids.values())}))
    return build(p, CFG)


def figures(R):
    return {(k, r["label"]): (round(r.get("CY") or 0, 2), round(r.get("PY") or 0, 2))
            for k in ("BS", "PL") for r in R.statements[k]["rows"] if isinstance(r.get("CY"), (int, float))}


class TestERPKit(unittest.TestCase):
    def check(self, pack, cy, py, truth):
        self.assertFalse([i for i in cy[1]["issues"] if i[0] == "Error"], cy[1]["issues"])
        self.assertFalse([i for i in py[1]["issues"] if i[0] == "Error"], py[1]["issues"])
        tb, _ = merge(pd.DataFrame(columns=STD_COLS), cy[0], ["CY"])
        tb, _ = merge(tb, py[0], ["PY"])
        tb = normalise_sheet(tb, "TB", CFG)
        base = {k: v.copy() for k, v in pack.items()}
        base["Adjustments"] = base["Adjustments"].iloc[0:0]
        self.assertEqual(figures(statements(pack, tb, truth)), figures(build(base, CFG)))
        sug = Mapper(CFG).suggest(tb)
        got = dict(zip(sug["GL Code"].astype(str), sug["Map ID"].astype(str)))
        self.assertGreaterEqual(sum(got.get(g) == m for g, m in truth.items()) / len(truth), 0.95)

    def test_sap(self):
        pack, _, _ = K.base_rows(K.SAP, CFG)
        truth = {g.lstrip("0"): m for g, m in zip(pack["Mapping"]["GL Code"], pack["Mapping"]["Map ID"])}
        py = imp(SAP / "2 SAP Fiori Trial Balance FY2024-25.xlsx", "PY")
        for f, keep in (("1 SAP S_ALR_87012277 GL balances FY2025-26 (company codes 1000 and 2000).xlsx", ["1000"]),
                        ("3 SAP local file (unconverted text) FY2025-26.txt", None)):
            with self.subTest(f):
                cy = imp(SAP / f, "CY", keep, True)
                self.assertEqual(len(cy[0]), 86)
                self.check(pack, cy, py, truth)

    def test_tally(self):
        pack, gtb, _ = K.base_rows(K.TALLY, CFG)
        gmap = dict(zip(pack["Mapping"]["GL Code"].astype(str), pack["Mapping"]["Map ID"]))
        truth = {normalise_code(x["Ledger"]): gmap[str(x["GL"])] for x in K.tally_ledgers(gtb)}
        py = imp(TAL / "2 Tally Prime Trial Balance 2024-25 (ledger-wise, closing only).xlsx", "PY")
        for f in ("1 Tally Prime Trial Balance 2025-26 (detailed, with groups).xlsx", "3 Tally ledger list 2025-26 with Under column (CSV).csv"):
            with self.subTest(f):
                cy = imp(TAL / f)
                self.assertEqual(len(cy[0]), len(truth))
                self.check(pack, cy, py, truth)

    def test_group_rows_need_a_total(self):
        """A flat list where two ledgers happen to be equal is never mistaken for a group."""
        raw = pd.DataFrame({"Particulars": ["Input CGST", "Input SGST", "Sales"], "Closing Balance": ["100.00 Dr", "100.00 Dr", "200.00 Cr"]})
        tb, info = build_tb(raw, detect(list(raw.columns), TBC, raw), TBC)
        self.assertEqual(len(tb), 3)


if __name__ == "__main__":
    unittest.main()
