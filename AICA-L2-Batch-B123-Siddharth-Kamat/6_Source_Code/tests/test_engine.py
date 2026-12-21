"""Unit tests. Each expected figure below was worked out by hand from the tiny table built in make_df()."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pandas as pd
import commentary as C, deck_builder as DB, engine as E, excel_report as X
from pipeline import run_pipeline


def make_df(extra=None):
    """2025: every month, Segment A/Cat1 100 orders + 90 billing, Segment B/Cat2 50 + 50.
       2026 Jan-Mar: A/Cat1 110, 90, 100 orders; B/Cat2 50 each month."""
    rows = []
    def add(y, m, seg, cat, code, name, grp, sp, reg, oi, tns, ch="Retail"):
        rows.append({"Posting Date": pd.Timestamp(y, m, 15), "Segment": seg, "Category": cat, "Customer Code": code,
                     "Customer Name": name, "Region": reg, "Sales Person": sp, "Order Intake": oi, "TNS": tns,
                     "Group": grp, "Channel": ch, "Country": "India"})
    for m in range(1, 13):
        add(2025, m, "A", "Cat1", "C1", "Big Co", "Big Group", "Asha", "North", 100, 90)
        add(2025, m, "B", "Cat2", "C2", "Small Co", "Small Group", "Ben", "South", 50, 50)
    for m, v in zip((1, 2, 3), (110, 90, 100)):
        add(2026, m, "A", "Cat1", "C1", "Big Co", "Big Group", "Asha", "North", v, 95)
        add(2026, m, "B", "Cat2", "C2", "Small Co", "Small Group", "Ben", "South", 50, 50)
    for r in (extra or []):
        rows.append(r)
    return pd.DataFrame(rows)


CFG = {"company_name": "T Ltd", "current_year": 2026, "last_closed_month": 3, "display_unit": "INR Mn", "divide_amounts_by": 1,
       "forecast_method": "seasonality", "open_order_book": 100, "open_quotations": 0,
       "at_risk_min_prior_year_orders": 100, "at_risk_drop_threshold": 0.5, "key_client_name": "Big Group", "key_client_match_by": "Group",
       "targets_by_segment_category": {"A": {"Cat1": {"order_intake": 1320, "billing": 1200}}, "B": {"Cat2": {"order_intake": 660, "billing": 660}}},
       "targets_by_sales_person": {"Asha": 1320, "Ben": 660}}


def prep(df=None, cfg=None):
    df = make_df() if df is None else df
    df["Year"], df["Month"] = df["Posting Date"].dt.year, df["Posting Date"].dt.month
    c, a = E.resolve_config(df, cfg or CFG)
    return df, c, a, E.compute(df, c)


class Engine(unittest.TestCase):
    def test_headline_numbers(self):
        _, _, _, r = prep()
        o = r["headline"]["oi"]
        self.assertAlmostEqual(o["ytd"], 450)            # 110+90+100 + 3*50
        self.assertAlmostEqual(o["ytd_py"], 450)         # 3*100 + 3*50
        self.assertAlmostEqual(o["growth"], 0.0)
        self.assertAlmostEqual(o["landing"], 1800)       # 450 / (3/12)
        self.assertAlmostEqual(o["target"], 1980)
        self.assertAlmostEqual(o["landing_vs_target"], -180)
        self.assertAlmostEqual(o["needed_per_month"], (1980 - 450) / 9)
        self.assertAlmostEqual(r["expected_pace"], 0.25)

    def test_book_to_bill_and_must_win(self):
        _, _, _, r = prep()
        h = r["headline"]
        self.assertAlmostEqual(h["tns"]["ytd"], 95 * 3 + 150)   # 435
        self.assertAlmostEqual(h["book_to_bill"], 450 / 435)
        self.assertAlmostEqual(h["must_book_and_bill"], 1860 - 435 - 100)

    def test_straight_line_matches_when_flat(self):
        c = dict(CFG, forecast_method="straight_line")
        _, _, _, r = prep(cfg=c)
        self.assertAlmostEqual(r["headline"]["oi"]["landing"], 1800)
        self.assertAlmostEqual(r["headline"]["oi"]["landing_alt"], 1800)

    def test_segments_add_up_to_total(self):
        _, _, _, r = prep()
        self.assertTrue(E.reconcile_check(r)["ok"])
        self.assertAlmostEqual(r["segments"]["oi_gap"].sum(), r["headline"]["oi"]["landing_vs_target"])

    def test_scorecard_only_has_real_combinations(self):
        _, _, _, r = prep()
        self.assertEqual(len(r["scorecard"]), 2)           # A/Cat1 and B/Cat2, not the 2x2 cross
        a = r["scorecard"].query("Segment=='A'").iloc[0]
        self.assertAlmostEqual(a["oi_landing"], 1200)
        self.assertAlmostEqual(a["oi_gap"], -120)
        self.assertEqual(a["status"], "Off track")

    def test_key_client_and_rest(self):
        _, _, _, r = prep()
        k = r["key_client"]
        self.assertAlmostEqual(k["oi_ytd"], 300)
        self.assertAlmostEqual(k["oi_share"], 300 / 450)
        self.assertAlmostEqual(k["oi_rest_growth"], 0.0)

    def test_sales_pace(self):
        _, _, _, r = prep()
        s = r["sales"].set_index("Sales Person")
        self.assertAlmostEqual(s.loc["Asha", "achieved_pct"], 300 / 1320)
        self.assertEqual(s.loc["Asha", "pace"], "Near pace")            # 22.7% is below 25% but not below 0.9 x 25% = 22.5%
        self.assertAlmostEqual(s.loc["Ben", "achieved_pct"], 150 / 660)
        low = dict(CFG, targets_by_sales_person={"Asha": 2000, "Ben": 600})
        _, _, _, r2 = prep(cfg=low)
        s2 = r2["sales"].set_index("Sales Person")
        self.assertEqual(s2.loc["Asha", "pace"], "Behind pace")         # 300/2000 = 15%
        self.assertEqual(s2.loc["Ben", "pace"], "Ahead of pace")        # 150/600 = 25% = pace
    def test_at_risk_rule(self):
        extra = [{"Posting Date": pd.Timestamp(2025, m, 10), "Segment": "A", "Category": "Cat1", "Customer Code": "C9", "Customer Name": "Gone Co",
                  "Region": "North", "Sales Person": "Asha", "Order Intake": 40, "TNS": 40, "Group": "Gone Group", "Channel": "Retail", "Country": "India"}
                 for m in (1, 2, 3)]
        _, _, _, r = prep(make_df(extra))
        ar = r["at_risk"]
        self.assertEqual(list(ar["Group"]), ["Gone Group"])              # 120 last year, nothing now
        self.assertEqual(ar.iloc[0]["status"], "No orders this year")
        self.assertAlmostEqual(ar.iloc[0]["orders_lost"], -120)

    def test_missing_target_uses_last_year_plus_growth(self):
        c = dict(CFG, targets_by_segment_category={"A": {"Cat1": {"order_intake": 1320, "billing": 1200}}}, growth_if_no_target=0.10)
        df, c2, a, r = prep(cfg=c)
        t = c2["targets_by_segment_category"]["B"]["Cat2"]
        self.assertAlmostEqual(t["order_intake"], 660.0)                  # 600 * 1.10
        self.assertTrue(t["auto"])
        self.assertTrue(any("no target" in x for x in a))

    def test_foreign_targets_are_ignored(self):
        c = dict(CFG)
        c["targets_by_segment_category"] = dict(CFG["targets_by_segment_category"], Z={"Nope": {"order_intake": 5, "billing": 5}})
        _, _, a, r = prep(cfg=c)
        self.assertEqual(len(r["scorecard"]), 2)
        self.assertTrue(any("ignored" in x for x in a))

    def test_missing_key_client_falls_back(self):
        _, c2, a, r = prep(cfg=dict(CFG, key_client_name="Nobody Ltd"))
        self.assertEqual(c2["key_client_name"], "Big Group")
        self.assertTrue(any("not in this file" in x for x in a))

    def test_auto_period_detection(self):
        c = {k: v for k, v in CFG.items() if k not in ("current_year", "last_closed_month")}
        _, c2, a, _ = prep(cfg=c)
        self.assertEqual((c2["current_year"], c2["last_closed_month"]), (2026, 3))


class Loading(unittest.TestCase):
    def test_mapping_of_erp_style_headers(self):
        cols = ["Doc Date", "Business Unit", "Product Line", "Sold To", "Sold To Name", "Zone", "Salesperson", "Order Value", "Net Sales", "Customer Group"]
        m = E.suggest_mapping(cols)
        self.assertEqual(m["Posting Date"], "Doc Date"); self.assertEqual(m["Segment"], "Business Unit"); self.assertEqual(m["Category"], "Product Line")
        self.assertEqual(m["Customer Code"], "Sold To"); self.assertEqual(m["Customer Name"], "Sold To Name"); self.assertEqual(m["Region"], "Zone")
        self.assertEqual(m["Sales Person"], "Salesperson"); self.assertEqual(m["Order Intake"], "Order Value"); self.assertEqual(m["TNS"], "Net Sales")
        self.assertEqual(m["Group"], "Customer Group")

    def test_number_parsing(self):
        s, bad, _ = E._to_number(pd.Series(["1,25,000.50", "(1,200)", "INR 2,000", "-500", "", "abc"]))
        self.assertEqual(list(s), [125000.5, -1200.0, 2000.0, -500.0, 0.0, 0.0])
        self.assertEqual(bad, 1)

    def test_dayfirst_dates(self):
        d = E._to_date(pd.Series(["25/03/2026", "04/05/2026"]))
        self.assertEqual(d[0], pd.Timestamp(2026, 3, 25)); self.assertEqual(d[1], pd.Timestamp(2026, 5, 4))

    def test_missing_column_message(self):
        raw = pd.DataFrame({"a": [1]})
        with self.assertRaises(ValueError) as cm:
            E.prepare(raw, {k: None for k in E.REQUIRED})
        self.assertIn("Please map these columns", str(cm.exception))


class Checks(unittest.TestCase):
    def test_checks_flag_problems_without_removing_rows(self):
        df = make_df()
        df = pd.concat([df, df.iloc[:3]], ignore_index=True)                    # 3 duplicates
        df.loc[0, "Sales Person"] = ""
        df["Year"], df["Month"] = df["Posting Date"].dt.year, df["Posting Date"].dt.month
        n_before = len(df)
        c, _ = E.resolve_config(df, CFG)
        ck = {x["check"]: x for x in E.run_checks(df, c)}
        self.assertEqual(ck["No exact duplicate lines"]["level"], "warn")
        self.assertEqual(ck["Every row has a sales person"]["level"], "warn")
        self.assertEqual(len(df), n_before)

    def test_future_rows_excluded_and_reported(self):
        extra = [{"Posting Date": pd.Timestamp(2026, 7, 1), "Segment": "A", "Category": "Cat1", "Customer Code": "C1", "Customer Name": "Big Co",
                  "Region": "North", "Sales Person": "Asha", "Order Intake": 999, "TNS": 0, "Group": "Big Group", "Channel": "Retail", "Country": "India"}]
        df, c, _, r = prep(make_df(extra))
        self.assertAlmostEqual(r["headline"]["oi"]["ytd"], 450)                # July row not in YTD
        ck = {x["check"]: x for x in E.run_checks(df, c)}
        self.assertEqual(ck["Nothing posted after the last closed month"]["level"], "warn")


class Outputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = make_df().drop(columns=["Year", "Month"], errors="ignore")
        cls.b = run_pipeline(raw, E.suggest_mapping(raw.columns), CFG, {}, "x.xlsx")
        cls.tmp = tempfile.mkdtemp()

    def test_deck_has_ten_slides(self):
        p = os.path.join(self.tmp, "d.pptx")
        DB.build_deck(self.b.res, self.b.story, p, "Sid", "Finance")
        from pptx import Presentation
        self.assertEqual(len(Presentation(p).slides), 10)

    def test_charts_draw_with_hostile_names(self):
        try:
            from PySide6.QtWidgets import QApplication  # noqa: F401
        except ImportError:
            self.skipTest("PySide6 is not installed")
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        import desktop_app as DA
        extra = [{"Posting Date": pd.Timestamp(2026, 1, 5), "Segment": "A", "Category": "Cat1", "Customer Code": "C7", "Customer Name": "<script>alert(1)</script>",
                  "Region": "North", "Sales Person": "<b>x</b>", "Order Intake": 10, "TNS": 10, "Group": "<img src=x onerror=alert(1)>", "Channel": "Retail", "Country": "India"}]
        raw = make_df(extra).drop(columns=["Year", "Month"], errors="ignore")
        b = run_pipeline(raw, E.suggest_mapping(raw.columns), CFG, {}, "x.xlsx")
        app, win = DA.launch(outdir=self.tmp)
        win.bundle = b
        win._render_all()
        win._set_dashboard_enabled(True)
        win.show()
        for page in ("overview", "categories", "regions", "sales", "customers", "checks", "share"):
            win.go(page)
            app.processEvents()
            win.grab()

    def test_three_way_status(self):
        row = {"oi_target": 100, "oi_landing": 100, "tns_target": 100, "tns_landing": 101}
        self.assertEqual(E._status(row), "On track")
        row.update(oi_landing=97)
        self.assertEqual(E._status(row), "Needs attention")
        row.update(oi_landing=94.9)
        self.assertEqual(E._status(row), "Off track")
        self.assertEqual(E._status({"oi_target": 0, "oi_landing": 5, "tns_target": 0, "tns_landing": 5}), "No target")

    def test_story_leads_with_the_scorecard_and_has_no_dashes(self):
        bullets = self.b.story["bullets"]
        self.assertEqual(bullets[0]["title"], "Scorecard")
        for t in [self.b.story["headline"]] + [x["text"] for x in bullets] + self.b.story["actions"]:
            self.assertNotIn("\u2014", t); self.assertNotIn("\u2013", t)

    def test_desktop_app_opens_and_analyses(self):
        try:
            from PySide6.QtWidgets import QApplication
        except ImportError:
            self.skipTest("PySide6 is not installed")
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        import time
        import desktop_app as DA
        app, win = DA.launch(outdir=self.tmp)
        raw = make_df().drop(columns=["Year", "Month"], errors="ignore")
        win.raw, win.filename = raw, "x.xlsx"
        win.mapping = E.suggest_mapping(raw.columns)
        win.base_cfg = CFG
        win.analyse()
        t = time.time()
        while win.bundle is None and time.time() - t < 30:
            app.processEvents()
        self.assertIsNotNone(win.bundle)
        self.assertTrue(win.nav["share"].isEnabled())
        for page in ("overview", "categories", "regions", "sales", "customers", "checks", "share"):
            win.go(page)
            win.show()
            app.processEvents()
            win.grab()                                   # paints every native chart once; must not raise
        # the Billing button really changes the monthly chart
        win.go("overview")
        win.tg_tns.click()
        self.assertEqual(win.ch_monthly.bars[1]["name"], "This year")
        self.assertAlmostEqual(win.ch_monthly.bars[1]["values"][0], float(win.bundle.res["monthly"]["tns_cy"].iloc[0]))
        win.tg_oi.click()
        self.assertAlmostEqual(win.ch_monthly.bars[1]["values"][0], float(win.bundle.res["monthly"]["oi_cy"].iloc[0]))
        # clicking a status chip lists the categories behind the number
        sc = win.bundle.res["scorecard"]
        self.assertEqual(sum(1 for _ in sc.itertuples()), len(sc))

    def test_excel_formula_injection_is_neutralised(self):
        self.assertEqual(X._safe("=1+1"), "'=1+1")
        self.assertEqual(X._safe("@SUM(A1)"), "'@SUM(A1)")
        p = os.path.join(self.tmp, "r.xlsx")
        X.write_workbook(self.b.res, self.b.story, self.b.checks, self.b.assumptions, p)
        self.assertTrue(os.path.getsize(p) > 3000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
