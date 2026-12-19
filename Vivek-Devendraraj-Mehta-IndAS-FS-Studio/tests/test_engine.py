"""Automated tests. Run:  python -m unittest discover -s tests -v"""
import re
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.compute import build  # noqa: E402
from engine.config import load_config  # noqa: E402
from engine.docx_writer import render_docx  # noqa: E402
from engine.excel_writer import write_excel  # noqa: E402
from engine.forms import read_company_workbook  # noqa: E402
from engine.importer import read_raw  # noqa: E402
from engine.tb_layout import build_tb, detect, merge, signed_amount as _signed_num  # noqa: E402
from engine.loader import empty_pack, load_pack, normalise_sheet, pack_to_bytes  # noqa: E402
from engine.mapper import Mapper  # noqa: E402
from engine.pdf_writer import render_pdf  # noqa: E402
from engine.report_model import build_document  # noqa: E402
from engine.utils import fmt, rnd  # noqa: E402

CFG = load_config()
KITS = sorted(p for p in (ROOT / "sample_data").iterdir() if any(p.glob("Complete*")))
COMPREHENSIVE = next(k for k in KITS if "Bharat" in k.name)


def complete(kit):
    return load_pack(next(kit.glob("Complete*")).read_bytes(), CFG)[0]


def import_tb(path, year=None):
    """The ERP import path: read the raw file, detect column identifiers, keep company code 1000 (SAP demo), build the standard TB."""
    raw = read_raw(path.read_bytes(), path.name)
    tags = detect(list(raw.columns), CFG["tb_columns"], raw)
    cc = next((c for c, t in tags.items() if t == "Company Code"), None)
    return build_tb(raw, tags, CFG["tb_columns"], filter_col=cc, filter_values=["1000"] if cc else None, as_year=year)


def ok(R):
    return [c for c in R.checks if c["Status"] not in ("OK", "Rounding")]


class TestUtils(unittest.TestCase):
    def test_round_and_format(self):
        self.assertEqual(rnd(2.345, 2), 2.35)
        self.assertEqual(fmt(12345678.9, 2), "1,23,45,678.90")
        self.assertEqual(fmt(-1500, 2), "(1,500.00)")

    def test_signed_number_formats(self):
        self.assertEqual(_signed_num("1,234.50-"), -1234.5)
        self.assertEqual(_signed_num("(500)"), -500)
        self.assertEqual(_signed_num("700 Cr"), -700)


class TestMaster(unittest.TestCase):
    def test_master_is_consistent(self):
        ids = [x["id"] for x in CFG["master"]["leaves"]]
        self.assertEqual(len(ids), len(set(ids)))
        lines = {it["code"] for s in CFG["layout"]["statements"].values() for it in s["items"] if it["type"] == "line"}
        self.assertTrue(all(x["line_code"] in lines for x in CFG["master"]["leaves"]))
        self.assertGreaterEqual(len(CFG["master"]["notes"]), 55)
        self.assertGreaterEqual(len(CFG["forms"]["forms"]), 30)


class TestDemoCompanies(unittest.TestCase):
    def test_every_demo_casts_and_outputs(self):
        for kit in KITS:
            pack = complete(kit)
            R = build(pack, CFG)
            self.assertEqual(ok(R), [], kit.name)
            doc = build_document(R, pack, CFG)
            self.assertTrue(render_pdf(doc, CFG)[:4] == b"%PDF")
            self.assertTrue(render_docx(doc, CFG)[:2] == b"PK")
            self.assertGreater(write_excel(R, pack, CFG)[1], 40)

    def test_build_from_scratch_with_kit_files(self):
        """The user's path: blank company -> company master -> TB PY + CY -> auto-map -> JEs -> notes workbook."""
        kit = COMPREHENSIVE
        p = empty_pack(CFG)
        co, pe = read_company_workbook((kit / "1 Company master.xlsx").read_bytes())
        p["Company"], p["People"] = normalise_sheet(co, "Company", CFG), normalise_sheet(pe, "People", CFG)
        for f, per in (("2 TB FY2024-25 (previous year).xlsx", "PY"), ("3 TB FY2025-26 (current year).xlsx", "CY")):
            imp, info = import_tb(kit / f, per)
            self.assertEqual(info["issues"], [])
            self.assertTrue(info["supplied"][per]["opening"] and info["supplied"][per]["period"] and info["supplied"][per]["closing"])
            self.assertTrue(all(len(c) == 10 for c in imp["GL Code"]))
            p["TB"] = normalise_sheet(merge(p["TB"], imp, [per], True)[0], "TB", CFG)
        mp = Mapper(CFG)
        sug = mp.suggest(p["TB"], None, None, [])
        self.assertEqual(int((sug["Map ID"] == "").sum()), 0)
        p["Mapping"] = normalise_sheet(mp.to_mapping(sug), "Mapping", CFG)
        p["Adjustments"] = normalise_sheet(pd.read_excel(kit / "4 Audit JEs FY2025-26.xlsx", dtype=object), "Adjustments", CFG)
        from engine.template import apply_section, read_template
        res = read_template((kit / "5 Checklist and note forms FY2025-26.xlsx").read_bytes(), p, CFG)
        for sec in ("notes", "schedules"):
            for sh, df in apply_section(p, sec, res[sec]["data"], CFG, mp).items():
                p[sh] = normalise_sheet(df, sh, CFG)
        R, R0 = build(p, CFG), build(complete(kit), CFG)
        self.assertEqual([c for c in ok(R) if c["Area"] != "Ratios"], [])
        self.assertEqual(R["values"]["BS_TOTAL_ASSETS"], R0["values"]["BS_TOTAL_ASSETS"])
        self.assertEqual(R["values"]["PL_PAT"], R0["values"]["PL_PAT"])

    def test_auto_mapping_all_kit_tbs(self):
        mp = Mapper(CFG)
        for kit in KITS:
            truth = complete(kit)["Mapping"].set_index("GL Code")["Map ID"]
            imp, info = import_tb(next(kit.glob("3 TB*")))
            self.assertEqual(info["issues"], [], kit.name)
            sug = mp.suggest(imp, None, None, [])
            self.assertEqual(int((sug["Map ID"] != sug["GL Code"].map(truth)).sum()), 0, kit.name)


class TestBehaviour(unittest.TestCase):
    def setUp(self):
        self.p = complete(KITS[-1])

    def test_saved_mapping_has_priority(self):
        tb = pd.DataFrame({"GL Code": ["900001"], "GL Name": ["Sales domestic"], "CY Closing": [-10.0], "PY Closing": [0.0]})
        saved = pd.DataFrame({"GL Code": ["900001"], "Map ID": ["N47.09"]})
        self.assertEqual(Mapper(CFG).suggest(tb, saved, None, []).iloc[0]["Source"], "Saved")

    def test_questionnaire_switches_forms_off(self):
        q = self.p["Questionnaire"].copy()
        q.loc[q["ID"] == "Q22", "Answer"] = "No"
        self.p["Questionnaire"] = q
        R = build(self.p, CFG)
        self.assertNotIn("Payment to auditors", [d["title"] for d in R.disclosure_notes])

    def test_form_tie_detects_wrong_figure(self):
        import json
        d = self.p["Disclosures"].copy()
        i = d.index[d["Form ID"] == "F_AUDITORS"][0]
        t = json.loads(d.at[i, "Table"])
        t["rows"][-1][1] = "999.99"
        d.at[i, "Table"] = json.dumps(t)
        self.p["Disclosures"] = d
        self.assertTrue(any(c["Area"] == "Note forms" and c["Status"] == "Error" for c in build(self.p, CFG).checks))

    def test_unbalanced_adjustment_flagged(self):
        self.p["Adjustments"].loc[0, "Debit"] += 1000
        self.assertTrue(any(i[0] == "Error" and "does not balance" in i[2] for i in build(self.p, CFG).issues))

    def test_roll_forward(self):
        from engine.rollforward import roll_forward
        R = build(self.p, CFG)
        nxt, fy = roll_forward(self.p, R, CFG)
        nxt = {k: normalise_sheet(v, k, CFG) for k, v in nxt.items()}
        nxt["TB"]["CY Closing"] = nxt["TB"]["PY Closing"]
        R2 = build(nxt, CFG)
        self.assertEqual(fy, "2027-03-31")
        self.assertAlmostEqual(R2["values"]["BS_TOTAL_ASSETS"]["PY"], R["values"]["BS_TOTAL_ASSETS"]["CY"], places=6)

    def test_database_round_trip(self):
        from engine.db import Store
        with tempfile.TemporaryDirectory() as d:
            st_ = Store(Path(d) / "t.db")
            yid = st_.create_year(st_.create_company("X"), "2026-03-31", self.p)
            self.assertEqual(build(st_.load_pack(yid, CFG), CFG)["values"]["BS_TOTAL_ASSETS"], build(self.p, CFG)["values"]["BS_TOTAL_ASSETS"])

    def test_pack_round_trip_and_blank(self):
        again, _ = load_pack(pack_to_bytes(self.p, CFG), CFG)
        self.assertEqual(build(again, CFG)["values"]["PL_PAT"], build(self.p, CFG)["values"]["PL_PAT"])
        self.assertTrue(any(i[0] == "Error" for i in build(empty_pack(CFG), CFG).issues))


class TestNewFeatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = complete(COMPREHENSIVE)

    def test_master_template_round_trip_and_blank(self):
        from engine.template import export_template, read_template
        full = read_template(export_template(self.p, CFG, "full"), self.p, CFG)
        self.assertEqual(set(full), {"company", "tb", "jes", "notes", "schedules", "texts"})
        self.assertTrue(all(not v["errors"] for v in full.values()))
        self.assertIn("0 new, 0 changed, 0 not in file", full["tb"]["diff"])
        self.assertEqual(read_template(export_template(self.p, CFG, "blank"), self.p, CFG), {}, "blank template = no input")

    def test_route_a_master_template_builds_same_fs(self):
        from engine.loader import normalise_sheet as ns_
        from engine.template import apply_section, read_template
        for kit in KITS:
            if not kit.is_dir() or not list(kit.glob("A Master*")):
                continue
            target = build(complete(kit), CFG)
            pack = empty_pack(CFG)
            res = read_template(next(kit.glob("A Master*")).read_bytes(), pack, CFG)
            for sec in ("company", "tb", "jes", "notes", "schedules", "texts"):
                self.assertFalse(res[sec]["errors"], (kit.name, sec, res[sec]["errors"][:3]))
                for sh, df in apply_section(pack, sec, res[sec]["data"], CFG, Mapper(CFG)).items():
                    pack[sh] = ns_(df, sh, CFG)
            R = build(pack, CFG)
            self.assertEqual(ok(R), [], kit.name)
            for k in ("BS_TOTAL_ASSETS", "PL_PAT", "PL_TCI"):
                if k in target["values"]:
                    self.assertEqual(R["values"][k], target["values"][k], (kit.name, k))

    def test_tb_arithmetic_and_continuity_checks(self):
        R = build(self.p, CFG)
        self.assertTrue(R.tb_detail)
        self.assertEqual((R.tb_arith_fail, R.tb_cont_fail), ([], []))
        p = {k: v.copy() for k, v in self.p.items()}
        p["TB"].loc[0, "Opening"] += 100.0
        p["TB"].loc[1, "Period Cr"] += 50.0
        R2 = build(p, CFG)
        self.assertEqual(len(R2.tb_arith_fail), 2)
        self.assertGreaterEqual(len(R2.tb_cont_fail), 1)

    def test_first_year_hides_comparatives(self):
        p = {k: v.copy() for k, v in self.p.items()}
        p["Company"].loc[p["Company"]["Field"] == "First Financial Year", "Value"] = "Yes"
        if not (p["Company"]["Field"] == "First Financial Year").any():
            p["Company"] = pd.concat([p["Company"], pd.DataFrame([{"Field": "First Financial Year", "Value": "Yes"}])])
        R = build(p, CFG)
        doc = build_document(R, p, CFG, ["Balance Sheet"])
        tbl = next(b for b in doc if b.get("t") == "table")
        self.assertEqual(len(tbl["header"][0]), 3, "previous-year column removed")

    def test_library_line_row_and_form_flow_everywhere(self):
        from engine.db import Store
        from engine.forms import sync_disclosures
        from engine.library import KIND_FORM, KIND_LINE, KIND_ROW, effective_cfg, new_form_id, new_line_code, new_row_id
        with tempfile.TemporaryDirectory() as d:
            st = Store(Path(d) / "t.db")
            code = new_line_code(CFG, "BS")
            st.save_template(KIND_LINE, code, {"code": code, "statement": "BS", "insert_after": "BS_C_OA", "label": "Carbon credits held",
                                               "nature": "debit", "note_title": "Carbon credits", "cf_wc": True})
            cfg = effective_cfg(CFG, st)
            rid = new_row_id(cfg, code)
            st.save_template(KIND_ROW, rid, {"id": rid, "line_code": code, "row": "Certified emission reductions", "detail": "", "keywords": "carbon credit"})
            cfg = effective_cfg(CFG, st)
            fid = new_form_id(cfg, "Green bonds")
            st.save_template(KIND_FORM, fid, {"id": fid, "title": "Green bonds", "attach_to": "", "question_text": "Green bonds issued?", "text": "x",
                                              "columns": ["Particulars", "Current year"], "rows": [["Issued", ""]], "ties": []})
            cfg = effective_cfg(CFG, st)
            p = {k: v.copy() for k, v in self.p.items()}
            row = {c: 0.0 for c in p["TB"].columns}
            row.update({"GL Code": "9990001", "GL Name": "Carbon credit - CER", "Group": "", "CY Closing": 5e6, "PY Closing": 0.0, "Period Dr": 5e6})
            row2 = dict(row, **{"GL Code": "9990002", "GL Name": "Suspense", "CY Closing": -5e6, "Period Dr": 0.0, "Period Cr": 5e6})
            p["TB"] = pd.concat([p["TB"], pd.DataFrame([row, row2])], ignore_index=True)
            m = Mapper(cfg)
            sug = m.suggest(p["TB"], p["Mapping"], None, [])
            self.assertEqual(sug.loc[sug["GL Code"] == "9990001", "Map ID"].iloc[0], rid, "auto-mapped to the custom row by keyword")
            sug.loc[sug["GL Code"] == "9990002", "Map ID"] = next(x["id"] for x in cfg["master"]["leaves"] if x["line_code"] == "BS_C_OL")
            p["Mapping"] = m.to_mapping(sug)
            p["Disclosures"], n = sync_disclosures(p["Disclosures"], p, cfg)
            self.assertEqual(n, 1)
            R = build(p, cfg)
            self.assertEqual(ok(R), [])
            self.assertIn("Carbon credits", [x["title"] for x in R.notes])
            self.assertIn("Green bonds", [x["title"] for x in R.disclosure_notes])
            write_excel(R, p, cfg)
            render_pdf(build_document(R, p, cfg), cfg, "x")

    def test_excel_formulas_have_no_typed_categories(self):
        from openpyxl import load_workbook
        import io
        R = build(self.p, CFG)
        wb = load_workbook(io.BytesIO(write_excel(R, self.p, CFG)[0]))
        for ws in wb:
            for row in ws.iter_rows():
                for cell in row:
                    v = cell.value
                    if isinstance(v, str) and v.startswith("=") and "SUMIFS" in v:
                        self.assertNotRegex(v, r'"=[^"]', f"{ws.title}!{cell.coordinate} has a typed-in criterion")
                        self.assertNotRegex(v, r"/\d{3,}", f"{ws.title}!{cell.coordinate} has a typed-in divisor")
        self.assertIn("Unit_Divisor", wb.defined_names)
        self.assertEqual(wb.defined_names["Unit_Divisor"].attr_text.split("!")[0], "Company")


class TestAdjustmentsAndPreviousYear(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = complete(COMPREHENSIVE)
        cls.R = build(cls.p, CFG)

    def test_split_gl_moves_amount_both_years(self):
        from engine.adjust import split_gl
        mp = Mapper(CFG)
        gl = self.p["Mapping"][self.p["Mapping"]["Line Code"] == "BS_NC_BORR"]["GL Code"].iloc[0]
        upd = split_gl(self.p, gl, [("N38.02", -1000000.0, -500000.0)], mp)
        p = {**self.p, **{k: normalise_sheet(v, k, CFG) for k, v in upd.items()}}
        R = build(p, CFG)
        self.assertEqual(ok(R), [])
        self.assertEqual(set(upd["Adjustments"]["Type"]) >= {"RJE", "PYR"}, True)
        new = R.tb[R.tb["GL Code"] == f"{gl}-P1"].iloc[0]
        self.assertEqual((new["Final CY"], new["Final PY"], new["Map ID"]), (-1000000.0, -500000.0, "N38.02"))
        self.assertIn("Previous year figures", [d["title"] for d in R.disclosure_notes], "regrouping footnote added")

    def test_opposite_balance_detected_and_fixed(self):
        from engine.adjust import fix_opposite, opposite_balances
        p = {k: v.copy() for k, v in self.p.items()}
        tr = p["Mapping"][p["Mapping"]["Line Code"] == "BS_TR"]["GL Code"]
        i = p["TB"].index[p["TB"]["GL Code"].isin(tr)][0]
        tb = p["TB"]
        tb = pd.concat([tb, pd.DataFrame([{**tb.loc[i].to_dict(), "GL Code": "CUSTADV", "GL Name": "Debtor - Kiran Traders",
                                           "Opening": 0.0, "Period Dr": 0.0, "Period Cr": 250000.0, "CY Closing": -250000.0,
                                           "PY Opening": 0.0, "PY Period Dr": 0.0, "PY Period Cr": 0.0, "PY Closing": 0.0}])], ignore_index=True)
        tb.loc[i, ["Period Dr", "CY Closing"]] = [tb.loc[i, "Period Dr"] + 250000.0, tb.loc[i, "CY Closing"] + 250000.0]
        p["TB"] = tb
        p["Mapping"] = pd.concat([p["Mapping"], pd.DataFrame([{**p["Mapping"][p["Mapping"]["GL Code"] == tb.loc[i, "GL Code"]].iloc[0].to_dict(),
                                                               "GL Code": "CUSTADV"}])], ignore_index=True)
        R = build(p, CFG)
        sug = [s for s in opposite_balances(R, CFG) if s["GL Code"] == "CUSTADV"]
        self.assertEqual(len(sug), 1)
        upd = fix_opposite(p, sug[0], Mapper(CFG))
        p.update({k: normalise_sheet(v, k, CFG) for k, v in upd.items()})
        R2 = build(p, CFG)
        # receivables now exclude the advance: only the (typed) ageing and contract-balance tables need updating
        self.assertEqual({x["Area"] for x in ok(R2)}, {"Ageing", "Note forms"})
        self.assertEqual(opposite_balances(R2, CFG) and [s for s in opposite_balances(R2, CFG) if s["GL Code"] == "CUSTADV"], [])

    def test_roll_forward_keeps_erp_continuity_and_reported_comparatives(self):
        """Booked entries (AJE / MJE) join last year's closing; presentation entries (RJE) come forward as PYA."""
        from engine.rollforward import roll_forward
        nxt, _ = roll_forward(self.p, self.R, CFG)
        nxt = {k: normalise_sheet(v, k, CFG) if k in CFG["schema"]["sheets"] else v for k, v in nxt.items()}
        R2 = build(nxt, CFG)
        last = self.R.tb.set_index("GL Code")
        now_ = R2.tb.set_index("GL Code")
        for g in last.index:
            self.assertAlmostEqual(float(now_.at[g, "Final PY"]), float(last.at[g, "Final CY"]), places=2)
        rje = self.R.adjustments[self.R.adjustments["Type"] == "RJE"]
        self.assertEqual(len(R2.adjustments[R2.adjustments["Type"] == "PYA"]), len(rje))
        for g in rje["GL Code"]:
            booked = float(last.at[g, "CY Closing"]) + float(last.at[g, "AJE adj"]) + float(last.at[g, "MJE adj"])
            self.assertAlmostEqual(float(now_.at[g, "PY Closing"]), booked, places=2)
        self.assertFalse(R2.py_regrouped)

    def test_previous_year_cross_check_and_alignment(self):
        from engine import pycheck
        from engine.rollforward import roll_forward
        nxt, _ = roll_forward(self.p, self.R, CFG)
        nxt = {k: normalise_sheet(v, k, CFG) if k in CFG["schema"]["sheets"] else v for k, v in nxt.items()}
        # client's ERP never posted last year's audit adjustments: uploaded PY = ERP closing, CY opening = ERP closing
        erp = self.R.tb.set_index("GL Code")["CY Closing"]
        nxt["TB"]["PY Closing"] = nxt["TB"]["GL Code"].map(erp).fillna(0.0)
        nxt["TB"][["PY Opening", "PY Period Dr", "PY Period Cr"]] = 0.0
        nxt["Adjustments"] = nxt["Adjustments"].iloc[0:0]
        R2 = build(nxt, CFG)
        res = pycheck.compare(R2, self.R, None, CFG)
        self.assertEqual(res["source"], "app")
        adj_gls = set(self.R.tb[self.R.tb["Adj CY"].abs() > 0.5]["GL Code"])
        self.assertEqual({g["Key"][3:] for g in res["gl"]}, adj_gls)
        self.assertTrue(all("not posted" in g["Reason"] for g in res["gl"]))
        dec = pycheck.merge_decisions(res, pd.DataFrame())
        self.assertEqual(pycheck.unresolved(dec), len(adj_gls))
        dec["Decision"] = pycheck.ALIGN
        new_adj, msg = pycheck.alignment_entry(nxt, dec, res, R2, CFG)
        self.assertIsNotNone(new_adj, msg)
        nxt["Adjustments"] = normalise_sheet(new_adj, "Adjustments", CFG)
        nxt["PY_Decisions"] = dec
        R3 = build(nxt, CFG)
        res3 = pycheck.compare(R3, self.R, None, CFG)
        self.assertEqual(res3["gl"] + res3["rows"], [], "comparatives now agree to last year's reported figures")

    def test_linked_cell_takes_value_from_books(self):
        p = {k: v.copy() for k, v in self.p.items()}
        d = p["Disclosures"]
        d = pd.concat([d, pd.DataFrame([{c: "" for c in d.columns} | {"Order": 999, "Title": "Linked test", "Text": "",
                                                                     "Table": '{"columns": ["Particulars", "Current year", "Previous year"], '
                                                                              '"rows": [["Receivables", "=BS_TR", "=BS_TR"]]}'}])], ignore_index=True)
        p["Disclosures"] = normalise_sheet(d, "Disclosures", CFG)
        R = build(p, CFG)
        item = next(x for x in R.disclosure_notes if x["title"] == "Linked test")
        self.assertEqual(item["table"]["rows"][0][1], fmt(R["values"]["BS_TR"]["CY"], R.dec))
        self.assertEqual(item["table"]["rows"][0][2], fmt(R["values"]["BS_TR"]["PY"], R.dec))


class TestSecurity(unittest.TestCase):
    FILES = list((ROOT / "engine").glob("*.py")) + list((ROOT / "ui").rglob("*.py"))

    def test_no_network_code(self):
        pattern = re.compile(r"^\s*(import|from)\s+(requests|urllib|http|socket|ftplib|smtplib|aiohttp|httpx)\b", re.M)
        for f in self.FILES:
            if f.name == "localhost.py":
                continue
            self.assertIsNone(pattern.search(f.read_text(encoding="utf-8")), f.name)

    def test_localhost_helper_is_local(self):
        """The one networking helper may only talk to this PC."""
        src = (ROOT / "ui" / "localhost.py").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", src)), {"127.0.0.1"})
        self.assertNotRegex(src, r"https?://|getaddrinfo|gethostbyname|0\.0\.0\.0")
        self.assertIn("LOCAL = \"127.0.0.1\"", src)
        self.assertEqual(len(re.findall(r"create_connection\(\(LOCAL|bind\(\(LOCAL", src)), 2)

    def test_no_eval_exec(self):
        for f in self.FILES:
            self.assertIsNone(re.search(r"\b(eval|exec)\s*\(", f.read_text(encoding="utf-8")), f.name)

    def test_local_only(self):
        main = (ROOT / "ui" / "main.py").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'host="([^"]+)"', main), ["127.0.0.1"], "the app must listen on this PC only")


if __name__ == "__main__":
    unittest.main()
