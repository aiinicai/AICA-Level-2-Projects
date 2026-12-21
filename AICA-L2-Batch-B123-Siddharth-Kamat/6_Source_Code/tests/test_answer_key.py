"""Does the tool find the nine problems planted in the sample data? (See ANSWER_KEY.md.)
Honest limit: the author wrote both the data and the rules, so this proves the logic works, not that real data behaves the same."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import engine as E
from pipeline import run_pipeline

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")


class AnswerKey(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = E.read_raw(open(os.path.join(HERE, "data", "erp_extract_sample.csv"), "rb").read(), "erp_extract_sample.csv")
        cls.b = run_pipeline(raw, E.suggest_mapping(raw.columns), E.load_config(os.path.join(ROOT, "config.json")), {}, "erp_extract_sample.csv")
        cls.r = cls.b.res

    def test_0_financial_year_april_to_march(self):
        h, cfg = self.r["headline"], self.r["config"]
        self.assertEqual((cfg["current_year"], cfg["last_closed_month"], h["months_left"]), (2026, 9, 3))
        self.assertEqual(E.period_text(cfg), "April to December 2026 (FY 2026-27)")
        self.assertEqual(E.remaining_text(cfg), "January to March 2027")
        self.assertEqual(E.month_names(cfg)[0], "April"); self.assertEqual(E.month_names(cfg)[11], "March")
        df = self.b.df
        def fm(y, m):
            r = df[(df["Posting Date"].dt.year == y) & (df["Posting Date"].dt.month == m)].iloc[0]
            return int(r["Year"]), int(r["Month"])
        self.assertEqual(fm(2026, 4), (2026, 1)); self.assertEqual(fm(2026, 12), (2026, 9))
        self.assertEqual(fm(2026, 3), (2025, 12)); self.assertEqual(fm(2025, 4), (2025, 1))
        self.assertEqual(self.b.story["headline"].split(" are ")[0], "Orders for April to December 2026 (FY 2026-27)")

    def test_1_growth_with_a_small_miss(self):
        o = self.r["headline"]["oi"]
        self.assertGreater(o["growth"], 0)
        self.assertTrue(-40 < o["landing_vs_target"] < -5)           # up on last year, still a little short of target

    def test_2_key_client_masks_decline(self):
        k = self.r["key_client"]
        self.assertGreater(k["oi_share"], 0.19); self.assertLess(k["oi_rest_growth"], 0)

    def test_3_stopped_customer(self):
        ar = self.r["at_risk"].set_index("Group")
        self.assertEqual(ar.loc["Greenfield Hypermarkets", "status"], "No orders this year")

    def test_4_collapsing_customer(self):
        ar = self.r["at_risk"].set_index("Group")
        self.assertIn("Silverline Trading", ar.index)
        self.assertLess(ar.loc["Silverline Trading", "oi_growth"], -0.5)
        self.assertEqual(len(ar), 2)

    def test_5_one_region_goes_backwards(self):
        reg = self.r["regions"].set_index("Region")
        self.assertLess(reg.loc["East", "oi_change"], -50)
        self.assertEqual(int((reg["oi_change"] < 0).sum()), 1)

    def test_6_weak_and_strong_category(self):
        sc = self.r["scorecard"].set_index("Category")
        self.assertLess(sc.loc["Small Appliances", "oi_growth"], -0.05)
        self.assertGreater(sc.loc["Air Purifiers", "oi_growth"], 0.2)
        self.assertEqual(self.r["scorecard"].sort_values("oi_gap").iloc[0]["Category"], "Small Appliances")

    def test_7_channel_split(self):
        ch = self.r["channels"].set_index("Channel")
        self.assertGreater(ch.loc["E-commerce", "oi_growth"], 0.2); self.assertLess(ch.loc["Distributor", "oi_growth"], -0.08)

    def test_8_sales_people_mixed(self):
        s = self.r["sales"].set_index("Sales Person")
        for p in ("P. Nair", "A. Verma", "K. Desai"):
            self.assertEqual(s.loc[p, "pace"], "Ahead of pace")
        self.assertEqual(s.loc["M. D'Souza", "pace"], "Near pace")
        for p in ("B. Roy", "N. Sharma"):
            self.assertEqual(s.loc[p, "pace"], "Behind pace")

    def test_9_status_mix(self):
        sc = self.r["scorecard"]["status"].value_counts().to_dict()
        self.assertEqual(sc, {"On track": 4, "Needs attention": 3, "Off track": 2})
        seg = self.r["segments"].set_index("Segment")["status"].to_dict()
        self.assertEqual(seg["Kitchen"], "Off track"); self.assertEqual(seg["Wellness"], "On track")
        self.assertEqual(seg["Lighting"], "Needs attention")


class ProblemFile(unittest.TestCase):
    def test_deliberate_errors_are_caught(self):
        raw = E.read_raw(open(os.path.join(HERE, "data", "erp_extract_with_problems.xlsx"), "rb").read(), "erp_extract_with_problems.xlsx")
        b = run_pipeline(raw, E.suggest_mapping(raw.columns), E.load_config(os.path.join(ROOT, "config.json")), {"last_closed_month": 6}, "x.xlsx")
        flagged = {c["check"] for c in b.checks if c["level"] in ("warn", "fail")}
        for want in ("Nothing posted after the last closed month", "Every segment/category has a target", "Every row has a sales person",
                     "No exact duplicate lines", "One customer code, one customer name", "File reading"):
            self.assertIn(want, flagged)


if __name__ == "__main__":
    unittest.main(verbosity=2)
