"""Automated test-suite for the Orion Peak MIS Automation.

Run:  python tests/run_tests.py
Tests that need LibreOffice (to recalculate Excel formulas) are skipped automatically when it is
not installed; every other test runs anywhere.
"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

from mis_automation import config as C  # noqa: E402
from mis_automation import engine, loader, pipeline, sample_data  # noqa: E402

SOFFICE = shutil.which("soffice") or shutil.which("libreoffice")
TMP = Path(tempfile.mkdtemp(prefix="mis_tests_"))
ERRORS = ("#REF!", "#NAME?", "#VALUE!", "#DIV/0!", "#N/A", "#NUM!", "#NULL!", "Err:")


def recalc(path: Path) -> Path:
    """Recalculate an xlsx with LibreOffice; returns the recalculated copy."""
    out = TMP / ("recalc_" + path.stem)
    out.mkdir(exist_ok=True)
    subprocess.run([SOFFICE, "--headless", f"-env:UserInstallation=file://{out}/profile",
                    "--convert-to", "xlsx", "--outdir", str(out), str(path)],
                   capture_output=True, timeout=180, check=True)
    return out / path.name


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sample = sample_data.write_sample(TMP / "Sample_TB.xlsx", seed=2026)
        cls.inp = loader.load_inputs(cls.sample)
        cls.model = engine.build_model(cls.inp)


class TestSampleData(Base):
    def test_tb_balances(self):
        tb = self.inp.tb
        op, cl, mv = (tb[tb["Balance Type"] == t] for t in ("Opening", "Closing", "Movement"))
        self.assertEqual(op.Debit.sum(), op.Credit.sum())
        self.assertEqual(cl.Debit.sum() + mv.Debit.sum(), cl.Credit.sum() + mv.Credit.sum())

    def test_deterministic(self):
        a = sample_data.build_frames(2026)["TB"]
        b = sample_data.build_frames(2026)["TB"]
        pd.testing.assert_frame_equal(a, b)

    def test_other_seeds_also_balance(self):
        for seed in (1, 7, 99):
            p = sample_data.write_sample(TMP / f"s{seed}.xlsx", seed=seed)
            inp = loader.load_inputs(p)
            self.assertTrue(inp.passed, f"seed {seed}")

    def test_company_is_fictitious_orion_peak(self):
        self.assertEqual(self.model.company, "Orion Peak Industrial Group SAOC")
        self.assertEqual(set(self.inp.pcs["Profit Center"]), set(C.PC_ORDER))


class TestValidation(Base):
    def _mutate(self, fn, name):
        sheets = pd.read_excel(self.sample, sheet_name=None)
        fn(sheets)
        p = TMP / name
        with pd.ExcelWriter(p) as xw:
            for k, v in sheets.items():
                v.to_excel(xw, sheet_name=k, index=False)
        return p

    def test_valid_file_passes_all_checks(self):
        self.assertTrue(self.inp.passed)
        self.assertGreaterEqual(len(self.inp.checks), 9)

    def test_unbalanced_tb_is_flagged(self):
        def f(s):
            idx = s["TB"].index[s["TB"]["Balance Type"] == "Closing"][0]
            s["TB"].loc[idx, "Debit"] += 5000
        inp = loader.load_inputs(self._mutate(f, "unbalanced.xlsx"))
        self.assertFalse(inp.passed)
        with self.assertRaises(loader.ValidationError):
            pipeline.run(TMP / "unbalanced.xlsx", TMP / "o_unbal", verbose=False)

    def test_unmapped_gl_rejected(self):
        def f(s):
            s["TB"].loc[0, "GL Code"] = 9999
        with self.assertRaises(loader.ValidationError):
            loader.load_inputs(self._mutate(f, "unmapped.xlsx"))

    def test_unknown_profit_center_rejected(self):
        def f(s):
            s["TB"].loc[0, "Profit Center"] = "XYZ"
        with self.assertRaises(loader.ValidationError):
            loader.load_inputs(self._mutate(f, "badpc.xlsx"))

    def test_missing_sheet_rejected(self):
        def f(s):
            del s["Budget"]
        with self.assertRaises(loader.ValidationError):
            loader.load_inputs(self._mutate(f, "nosheet.xlsx"))

    def test_bad_period_rejected(self):
        def f(s):
            s["TB"].loc[0, "Period"] = "Jan-26"
        with self.assertRaises(loader.ValidationError):
            loader.load_inputs(self._mutate(f, "badperiod.xlsx"))

    def test_negative_amount_rejected(self):
        def f(s):
            s["TB"].loc[0, "Debit"] = -10
        with self.assertRaises(loader.ValidationError):
            loader.load_inputs(self._mutate(f, "neg.xlsx"))

    def test_missing_file(self):
        with self.assertRaises(loader.ValidationError):
            loader.load_inputs(TMP / "does_not_exist.xlsx")


class TestEngine(Base):
    def test_revenue_equals_tb_credits_on_income_accounts(self):
        tb = self.inp.tb
        mv = tb[tb["Balance Type"] == "Movement"]
        rev_gl = [4010, 4020, 4030, 4040, 4050]
        self.assertEqual(self.model.metrics["ytd"]["Actual"]["REV"], mv[mv["GL Code"].isin(rev_gl)].Credit.sum())

    def test_pat_equals_net_of_all_pl_postings(self):
        mv = self.inp.tb[self.inp.tb["Balance Type"] == "Movement"]
        self.assertAlmostEqual(self.model.metrics["ytd"]["Actual"]["PAT"], mv.Credit.sum() - mv.Debit.sum(), places=2)

    def test_subtotal_identities(self):
        for s in ("Actual", "Budget", "PY"):
            t = self.model.metrics["ytd"][s]
            self.assertAlmostEqual(t["GP"], t["REV"] - t["TDC"], 2)
            self.assertAlmostEqual(t["EBITDA"], t["GP"] - t["TOH"] + t["OOI"], 2)
            self.assertAlmostEqual(t["PBT"], t["EBIT"] + t["FIN_INC"] - t["FIN_COST"], 2)
            self.assertAlmostEqual(t["PAT"], t["PBT"] - t["TAX"], 2)

    def test_profit_centres_sum_to_company(self):
        for key in ("REV", "EBITDA", "PAT"):
            s = sum(self.model.metrics["pc"][pc]["Actual"][key] for pc in C.PC_ORDER)
            self.assertAlmostEqual(s, self.model.metrics["ytd"]["Actual"][key], 2)

    def test_monthly_sums_to_ytd(self):
        self.assertAlmostEqual(sum(self.model.monthly_series("REV")), self.model.metrics["ytd"]["Actual"]["REV"], 2)

    def test_cash_flow_reconciles_to_tb_cash(self):
        cf = self.model.metrics["cf"]
        self.assertAlmostEqual(cf["Closing cash"], self.model.metrics["tb_cash_close"], 2)

    def test_balance_sheet_balances_with_profit(self):
        bs = self.model.bs
        self.assertAlmostEqual(bs["Closing"].sum(), self.model.metrics["ytd"]["Actual"]["PAT"], 2)
        self.assertAlmostEqual(bs["Opening"].sum(), 0, 2)

    def test_kpis_sane(self):
        k = self.model.metrics["kpi_close"]
        self.assertTrue(30 < k["DSO"] < 120)
        self.assertTrue(k["Current ratio"] > 1)

    def test_no_real_company_names_in_data(self):
        text = " ".join(self.inp.mapping["GL Name"].astype(str)) + self.model.company
        for banned in ("Oman Arab Bank", "OAB", "PDO", "SOS", "Special Oilfield"):
            self.assertNotIn(banned, text)


class TestOutputs(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.out = TMP / "out"
        cls.res = pipeline.run(cls.sample, cls.out, verbose=False)

    def test_files_created(self):
        for k in ("mis", "fs", "ppt", "prompt"):
            self.assertTrue(Path(self.res[k]).exists(), k)
            self.assertGreater(Path(self.res[k]).stat().st_size, 2000)

    def test_ppt_structure(self):
        from pptx import Presentation
        prs = Presentation(str(self.res["ppt"]))
        self.assertEqual(len(prs.slides), 11)
        charts = sum(1 for s in prs.slides for sh in s.shapes if sh.has_chart)
        self.assertEqual(charts, 7)
        for s in prs.slides:
            self.assertTrue(s.has_notes_slide)

    def test_ppt_numbers_match_engine(self):
        from pptx import Presentation
        prs = Presentation(str(self.res["ppt"]))
        txt = " ".join(sh.text_frame.text for s in prs.slides for sh in s.shapes if sh.has_text_frame)
        rev = self.model.metrics["ytd"]["Actual"]["REV"] / 1e6
        self.assertIn(f"OMR {rev:.2f}m", txt)

    def test_workbooks_have_formulas_and_names(self):
        wb = load_workbook(self.res["mis"])
        n = sum(1 for ws in wb.worksheets for row in ws.iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("="))
        self.assertGreater(n, 1500)
        self.assertEqual(wb.sheetnames[:3], ["Cover", "Dashboard", "PnL_Summary"])
        self.assertGreaterEqual(len(wb["Dashboard"]._charts), 4)
        wb2 = load_workbook(self.res["fs"])
        self.assertEqual(wb2.sheetnames[:5], ["Cover", "SOFP", "SOPL", "SOCE", "SOCF"])

    def test_ai_prompt_contains_numbers(self):
        txt = Path(self.res["prompt"]).read_text(encoding="utf-8")
        self.assertIn("Headline figures", txt)
        self.assertIn(f"{self.model.metrics['ytd']['Actual']['REV']:,.0f}", txt)

    def test_cli_main_returns_zero(self):
        r = subprocess.run([sys.executable, str(ROOT / "main.py"), "--input", str(self.sample), "--output",
                            str(TMP / "cli_out"), "--skip-install", "--no-ppt"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_cli_returns_error_code_on_bad_input(self):
        bad = TMP / "bad.xlsx"
        bad.write_text("not an excel file")
        r = subprocess.run([sys.executable, str(ROOT / "main.py"), "--input", str(bad), "--output", str(TMP / "x"),
                            "--skip-install"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("ERROR", r.stdout)


@unittest.skipUnless(SOFFICE, "LibreOffice not installed - Excel formula recalculation tests skipped")
class TestExcelFormulas(Base):
    """Recalculate the generated workbooks and compare every key figure with the Python engine."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.res = pipeline.run(cls.sample, TMP / "out_xl", verbose=False)
        cls.mis_rc = recalc(Path(cls.res["mis"]))
        cls.fs_rc = recalc(Path(cls.res["fs"]))

    def test_no_formula_errors_anywhere(self):
        for p in (self.mis_rc, self.fs_rc):
            wb = load_workbook(p, data_only=True)
            for ws in wb.worksheets:
                for row in ws.iter_rows():
                    for c in row:
                        if isinstance(c.value, str) and c.value.startswith(ERRORS):
                            self.fail(f"{p.name}!{ws.title}!{c.coordinate} = {c.value}")

    def test_all_in_workbook_checks_pass(self):
        mis = load_workbook(self.mis_rc, data_only=True)["Checks"]
        fs = load_workbook(self.fs_rc, data_only=True)["Checks"]
        self.assertEqual(mis["C4"].value, "ALL CHECKS PASSED")
        self.assertEqual(fs["C5"].value, "ALL CHECKS PASSED")

    def test_pnl_summary_matches_engine_for_every_line(self):
        ws = load_workbook(self.mis_rc, data_only=True)["PnL_Summary"]
        keys = {lbl: k for k, lbl, _d, kind, _e in C.MIS_SPEC if kind != "section"}
        ytd = self.model.metrics["ytd"]
        checked = 0
        for r in range(6, 45):
            lbl = ws.cell(row=r, column=1).value
            if lbl in keys:
                k = keys[lbl]
                for col, scen in ((10, "Actual"), (11, "Budget"), (14, "PY")):
                    self.assertAlmostEqual(ws.cell(row=r, column=col).value, ytd[scen][k], places=4, msg=f"{lbl} {scen}")
                    checked += 1
        self.assertGreaterEqual(checked, 70)

    def test_pc_matrix_matches_engine(self):
        ws = load_workbook(self.mis_rc, data_only=True)["PC_Matrix"]
        # first block: Actual. row of REV is 6 (header rows 4-5)
        self.assertEqual(ws.cell(row=6, column=1).value, "Revenue")
        for i, pc in enumerate(C.PC_ORDER):
            self.assertAlmostEqual(ws.cell(row=6, column=3 + i).value, self.model.metrics["pc"][pc]["Actual"]["REV"], 4)

    def test_fs_statements_match_engine(self):
        wb = load_workbook(self.fs_rc, data_only=True)
        cf = self.model.metrics["cf"]
        vals = {ws_.cell(row=r, column=1).value: ws_.cell(row=r, column=3).value
                for ws_ in (wb["SOCF"],) for r in range(6, 40)}
        self.assertAlmostEqual(vals["Net cash from operating activities"], cf["Net cash from operations"], 3)
        self.assertAlmostEqual(vals["Purchase of property, plant and equipment"], cf["Capex"], 3)
        pl = {wb["SOPL"].cell(row=r, column=1).value: wb["SOPL"].cell(row=r, column=3).value for r in range(6, 25)}
        self.assertAlmostEqual(pl["Profit for the period"], self.model.metrics["ytd"]["Actual"]["PAT"], 3)

    def test_bs_kpis_match_engine(self):
        ws = load_workbook(self.mis_rc, data_only=True)["BS_KPIs"]
        rows = {ws.cell(row=r, column=1).value: (ws.cell(row=r, column=2).value, ws.cell(row=r, column=3).value) for r in range(1, 60)}
        k1, k0 = self.model.metrics["kpi_close"], self.model.metrics["kpi_open"]
        self.assertAlmostEqual(rows["DSO - days sales outstanding"][1], k1["DSO"], 6)
        self.assertAlmostEqual(rows["DSO - days sales outstanding"][0], k0["DSO"], 6)
        self.assertAlmostEqual(rows["Current ratio"][1], k1["Current ratio"], 6)
        self.assertAlmostEqual(rows["Net debt / annualised EBITDA"][1], k1["Net debt / EBITDA (annualised)"], 6)

    def test_changing_reporting_month_recalculates(self):
        wb = load_workbook(self.res["mis"])
        wb["Cover"]["C7"] = 6
        p = TMP / "MIS_month6.xlsx"
        wb.save(p)
        rc = load_workbook(recalc(p), data_only=True)
        ws = rc["PnL_Summary"]
        exp = self.model.pnl_table("Actual", range(1, 7))
        self.assertAlmostEqual(ws["J6"].value, exp["REV"], 4)
        self.assertAlmostEqual(ws["C6"].value, self.model.pnl_table("Actual", [6])["REV"], 4)
        self.assertIn("June", rc["Cover"]["C8"].value)


class TestDashboardLogic(unittest.TestCase):
    """GUI-independent logic of the desktop dashboard (runs everywhere)."""

    @classmethod
    def setUpClass(cls):
        from mis_automation import summary
        cls.summary = summary
        cls.tb = TMP / "dash_tb.xlsx"
        sample_data.write_sample(cls.tb, 2026)

    def test_generate_outputs_and_summary_match_engine(self):
        r = self.summary.generate(self.tb, TMP / "dash_out1", make_ppt=True)
        self.assertTrue(r["ok"])
        self.assertEqual([f["title"] for f in r["files"]],
                         ["MIS Excel pack", "Financial statements", "Management presentation", "AI commentary prompt"])
        self.assertEqual(len(r["checks"]), 9)
        eng = engine.build_model(loader.load_inputs(self.tb)).metrics["ytd"]["Actual"]
        s = r["summary"]
        self.assertAlmostEqual(s["pnl"][0]["actual"], eng["REV"], places=2)
        self.assertAlmostEqual(s["pnl"][-1]["actual"], eng["PAT"], places=2)
        self.assertAlmostEqual(sum(p["rev"] for p in s["pcs"]), eng["REV"], places=2)
        for f in r["files"]:
            self.assertTrue(Path(f["path"]).exists())

    def test_without_ppt(self):
        r = self.summary.generate(self.tb, TMP / "dash_out2", make_ppt=False)
        self.assertTrue(r["ok"])
        self.assertEqual(len(r["files"]), 3)

    def test_rejects_wrong_file_type_and_missing_file(self):
        csv = TMP / "x.csv"
        csv.write_text("a,b\n1,2\n")
        r = self.summary.generate(csv, TMP / "dash_out3")
        self.assertFalse(r["ok"])
        self.assertIn(".xlsx", r["message"])
        self.assertFalse(self.summary.generate(TMP / "nope.xlsx", TMP / "dash_out4")["ok"])

    def test_unbalanced_tb_reports_failed_checks(self):
        wb = load_workbook(self.tb)
        ws = wb["TB"]
        di = [c.value for c in ws[1]].index("Debit") + 1
        ws.cell(row=2, column=di).value = (ws.cell(row=2, column=di).value or 0) + 5000
        bad = TMP / "dash_bad.xlsx"
        wb.save(bad)
        r = self.summary.generate(bad, TMP / "dash_out5")
        self.assertFalse(r["ok"])
        self.assertTrue(any(not c["ok"] for c in r["checks"]))
        self.assertFalse((TMP / "dash_out5").exists() and any((TMP / "dash_out5").iterdir()))

    def test_downloads_helpers(self):
        import os
        try:
            from mis_automation import gui
        except ImportError:
            self.skipTest("tkinter not installed in this Python")
        d = TMP / "dl_helper"
        os.environ["MIS_DOWNLOADS_DIR"] = str(d)
        try:
            self.assertEqual(gui.downloads_dir(), d)
            (d / "a.xlsx").write_text("x")
            self.assertEqual(gui.unique_path(d, "a.xlsx").name, "a (1).xlsx")
        finally:
            del os.environ["MIS_DOWNLOADS_DIR"]


def _tk_available():
    try:
        import tkinter
        r = tkinter.Tk()
        r.destroy()
        return True
    except Exception:  # noqa: BLE001 - no Tk or no display
        return False


@unittest.skipUnless(_tk_available(), "Tk / display not available (the GUI test auto-skips; it runs on a normal desktop)")
class TestGuiWindow(unittest.TestCase):
    """Drive the real desktop window: generate, check the tabs, download each output."""

    @classmethod
    def setUpClass(cls):
        import os
        from mis_automation import gui
        cls.gui = gui
        cls.dl = TMP / "gui_downloads"
        os.environ["MIS_DOWNLOADS_DIR"] = str(cls.dl)
        cls._orig = (gui.messagebox.askyesno, gui.messagebox.showinfo, gui.messagebox.showerror)
        gui.messagebox.askyesno = lambda *a, **k: False       # never block on dialogs during tests
        gui.messagebox.showinfo = lambda *a, **k: None
        gui.messagebox.showerror = lambda *a, **k: None
        cls.tb = TMP / "gui_tb.xlsx"
        sample_data.write_sample(cls.tb, 2026)

    @classmethod
    def tearDownClass(cls):
        import os
        cls.gui.messagebox.askyesno, cls.gui.messagebox.showinfo, cls.gui.messagebox.showerror = cls._orig
        os.environ.pop("MIS_DOWNLOADS_DIR", None)

    def _wait(self, app, secs=120):
        import time
        t0 = time.time()
        while app._busy and time.time() - t0 < secs:
            app.update()
            time.sleep(0.05)
        app.update()

    def test_full_flow_with_downloads(self):
        app = self.gui.MISApp()
        try:
            app.file_path.set(str(self.tb))
            app.copy_dir.set(str(TMP / "gui_copies"))
            app.start_generation(False)
            self._wait(app)
            self.assertIsNotNone(app.result, "generation succeeded")
            self.assertEqual(len(app.result["files"]), 4)
            self.assertEqual(len(app.nb.tabs()), 6)
            self.assertEqual(len(app.tree_pnl.get_children()), 8)
            self.assertEqual(len(app.tree_pc.get_children()), 6)
            self.assertEqual(len(app.tree_checks.get_children()), 9)
            self.assertTrue(all((TMP / "gui_copies" / f["name"]).exists() for f in app.result["files"]))
            for f in app.result["files"]:
                dest = app.download(f["path"])
                self.assertTrue(dest and dest.exists() and dest.parent == self.dl)
            z = app.download_all()
            import zipfile
            self.assertEqual(len(zipfile.ZipFile(z).namelist()), 4)
        finally:
            app.on_exit()
            del app
            import gc
            gc.collect()

    def test_bad_file_shows_message_and_no_results(self):
        app = self.gui.MISApp()
        try:
            bad = TMP / "gui_bad.xlsx"
            bad.write_bytes(b"not an excel file")
            app.file_path.set(str(bad))
            app.start_generation(False)
            self._wait(app)
            self.assertIsNone(app.result)
            self.assertIn("Cannot read", app.msg.cget("text"))
        finally:
            app.on_exit()
            del app
            import gc
            gc.collect()

    def test_sample_button_flow(self):
        app = self.gui.MISApp()
        try:
            app.make_ppt.set(False)
            app.start_generation(True)
            self._wait(app)
            self.assertEqual(len(app.result["files"]), 3)
        finally:
            app.on_exit()
            del app
            import gc
            gc.collect()


if __name__ == "__main__":
    unittest.main(verbosity=2)
