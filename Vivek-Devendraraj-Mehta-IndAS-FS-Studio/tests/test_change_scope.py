"""Library changes apply to the chosen companies, from the current year on - earlier years keep what they were prepared with."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from engine.config import load_config  # noqa: E402
from engine.db import Store  # noqa: E402
from engine.library import KIND_EDIT, KIND_FORM, KIND_ROW, effective_cfg, in_scope  # noqa: E402

CFG = load_config()


class TestChangeScope(unittest.TestCase):
    def setUp(self):
        self.st = Store(Path(tempfile.mkdtemp()) / "t.db")
        self.leaf = CFG["master"]["leaves"][0]

    def line(self, cid, fy):
        c = effective_cfg(CFG, self.st, cid, fy)
        return next(x["line_code"] for x in c["master"]["leaves"] if x["id"] == self.leaf["id"])

    def test_edit_applies_from_current_year_for_chosen_company_only(self):
        tgt = next(x["line_code"] for x in CFG["master"]["leaves"] if x["line_code"] != self.leaf["line_code"] and x["line_code"].startswith("BS_"))
        self.st.save_template(KIND_EDIT, f"row:{self.leaf['id']}|1", {"line_code": tgt, "companies": [1], "from": {"1": "2026-03-31"}})
        self.assertEqual(self.line(1, "2026-03-31"), tgt)                    # current year
        self.assertEqual(self.line(1, "2027-03-31"), tgt)                    # later years
        self.assertEqual(self.line(1, "2025-03-31"), self.leaf["line_code"])  # earlier year unchanged
        self.assertEqual(self.line(2, "2026-03-31"), self.leaf["line_code"])  # other company unchanged

    def test_all_companies_and_deletion(self):
        self.st.save_template(KIND_ROW, "N01.C01", {"id": "N01.C01", "line_code": self.leaf["line_code"], "row": "Own row", "detail": "",
                                                    "companies": None, "from": {"1": "2026-03-31"}, "to": {"1": "2028-03-31", "*": "0000-00-00"}})
        ids = lambda cid, fy: {x["id"] for x in effective_cfg(CFG, self.st, cid, fy)["master"]["leaves"]}  # noqa: E731
        self.assertIn("N01.C01", ids(1, "2027-03-31"))
        self.assertNotIn("N01.C01", ids(1, "2025-03-31"))   # before it was made
        self.assertNotIn("N01.C01", ids(1, "2028-03-31"))   # deleted from FY 2027-28 on
        self.assertNotIn("N01.C01", ids(9, "2027-03-31"))   # a company created after the deletion

    def test_retired_disclosure(self):
        fid = CFG["forms"]["forms"][0]["id"]
        self.st.save_template(KIND_EDIT, f"form:{fid}|1", {"retired": True, "companies": [1], "from": {"1": "2026-03-31"}})
        forms = lambda fy: {f["id"] for f in effective_cfg(CFG, self.st, 1, fy)["forms"]["forms"]}  # noqa: E731
        self.assertNotIn(fid, forms("2026-03-31"))
        self.assertIn(fid, forms("2025-03-31"))

    def test_scope_rules(self):
        self.assertTrue(in_scope({"company": 3}, 3, "2026-03-31"))  # items saved before scopes existed
        self.assertFalse(in_scope({"companies": [1, 2]}, 3, None))
        _ = KIND_FORM


if __name__ == "__main__":
    unittest.main()
