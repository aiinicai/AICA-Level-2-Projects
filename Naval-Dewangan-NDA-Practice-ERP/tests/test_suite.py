"""Run from the project folder:  python -m unittest discover tests

Uses a temporary database. Your own data is not touched.
"""
import io
import os
import re
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

os.environ["NDA_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app as suite  # noqa: E402
import billing  # noqa: E402
import db  # noqa: E402
import duedates  # noqa: E402
import insights  # noqa: E402
import rules  # noqa: E402

H = {"X-Requested-With": "nda"}
TODAY = date.today()


def day(n):
    return (TODAY + timedelta(days=n)).isoformat()


class Session:
    def __init__(self):
        self.c = suite.app.test_client()

    def __call__(self, method, path, data=None, code=200):
        r = self.c.open("/api" + path, method=method, json=data, headers=H)
        assert r.status_code == code, f"{method} {path}: {r.status_code} {r.get_data(as_text=True)[:200]}"
        return r.get_json() if r.is_json else r.data


proprietor, staff = Session(), Session()


def setUpModule():
    proprietor("POST", "/setup", {"name": "Test Proprietor", "username": "proprietor", "password": "test-pass-1"})
    proprietor("POST", "/team", {"name": "Test Staff", "username": "staff1", "password": "test-pass-2", "role": "staff"})
    staff("POST", "/login", {"username": "staff1", "password": "test-pass-2"})


def new_client(name, **more):
    return proprietor("POST", "/clients", {"name": name, "entity_type": "Company", "assigned_to": "Test Staff", **more})["id"]


class DueDates(unittest.TestCase):
    def test_monthly(self):
        for code, period, want in [("GSTR1", "2026-11", (2026, 12, 11)), ("GSTR3B", "2026-12", (2027, 1, 20)), ("TDSPAY", "2026-11", (2026, 12, 7)),
                                   ("TDSPAY", "2027-03", (2027, 4, 30)), ("PFESI", "2026-11", (2026, 12, 15))]:
            self.assertEqual(duedates.due(code, period), date(*want), (code, period))

    def test_quarter_and_year(self):
        for code, period, want in [("TDSRET", "FY2026-Q1", (2026, 7, 31)), ("TDSRET", "FY2026-Q2", (2026, 10, 31)), ("TDSRET", "FY2026-Q3", (2027, 1, 31)),
                                   ("TDSRET", "FY2026-Q4", (2027, 5, 31)), ("ADVTAX", "FY2026-Q3", (2026, 12, 15)), ("ADVTAX", "FY2026-Q4", (2027, 3, 15)),
                                   ("GSTR9", "FY2025", (2026, 12, 31)), ("TAXAUDIT", "FY2025", (2026, 9, 30)), ("GSTR1Q", "FY2026-Q3", (2027, 1, 13)),
                                   ("LLP11", "FY2025", (2026, 5, 30)), ("CMP08", "FY2026-Q4", (2027, 4, 18))]:
            self.assertEqual(duedates.due(code, period), date(*want), (code, period))

    def test_itr_depends_on_client(self):
        self.assertEqual(duedates.due("ITR", "FY2025", "Individual"), date(2026, 7, 31))
        self.assertEqual(duedates.due("ITR", "FY2025", "Partnership"), date(2026, 8, 31))
        self.assertEqual(duedates.due("ITR", "FY2025", "Partnership", True), date(2026, 10, 31))

    def test_pmt06_skips_quarter_end(self):
        self.assertNotIn("2026-12", duedates.periods("PMT06", 2026))
        self.assertEqual(len(duedates.periods("PMT06", 2026)), 8)

    def test_no_period_is_lost_or_repeated(self):
        for code in duedates.SERVICES:
            got = [p for m in range(48) for y, k in [duedates.shift(2026, 4, m)] for p, _ in duedates.falling_in(code, f"{y}-{k:02d}", "Company")]
            self.assertEqual(len(got), len(set(got)), code)
            self.assertTrue(set(duedates.periods(code, 2027)) <= set(got), code)


class AdvanceTax(unittest.TestCase):
    ON = date(2027, 7, 15)

    def test_nothing_paid(self):
        r = duedates.advance_tax(2026, 100000, 0, [0, 0, 0, 0], self.ON)
        self.assertEqual([x["interest"] for x in r["rows"]], [450, 1350, 2250, 1000])
        self.assertEqual((r["deferment"], r["months"], r["default"]), (5050, 4, 4000))

    def test_paid_in_full_and_on_time(self):
        r = duedates.advance_tax(2026, 120000, 20000, [15000, 30000, 30000, 25000], self.ON)
        self.assertEqual((r["deferment"], r["default"], r["balance"]), (0, 0, 0))

    def test_tolerance(self):
        r = duedates.advance_tax(2026, 100000, 0, [12000, 24000, 39000, 25000], self.ON)
        self.assertEqual(r["deferment"], 0)
        r = duedates.advance_tax(2026, 100000, 0, [11900, 33100, 30000, 25000], self.ON)
        self.assertEqual(r["deferment"], 93)

    def test_below_limit(self):
        self.assertFalse(duedates.advance_tax(2026, 9999, 0, [0] * 4, self.ON)["liable"])

    def test_ninety_percent(self):
        self.assertEqual(duedates.advance_tax(2026, 100000, 0, [15000, 30000, 30000, 15000], self.ON)["default"], 0)


class Checks(unittest.TestCase):
    """The four compliance checks of the first version."""
    def test_tds_interest(self):
        r = rules.tds([{"deductee": "A", "tds_amount": 10000, "deductible_date": "10-08-2026", "deduction_date": "10-08-2026", "deposit_date": "08-09-2026"}], date(2026, 12, 1))[0]
        self.assertEqual((r["i1"], r["i2"]), (0, 300))

    def test_cash_same_day_total(self):
        rows = [{"date": "02-11-2026", "party": "X", "type": "payment", "mode": "cash", "amount": a} for a in (8000, 2001)]
        self.assertEqual(rules.cash_scan(rows)[0]["status"], "Violation")
        self.assertEqual(rules.cash_scan(rows[:1])[0]["status"], "Within limit")

    def test_invoice_number_formats_match(self):
        line = {"gstin": "22AAAFS1111A1Z5", "taxable_value": 100, "cgst": 9, "sgst": 9}
        self.assertEqual(rules.recon_2b([{**line, "invoice_no": "SST/0101"}], [{**line, "invoice_no": "SST-101"}])[0]["status"], "Matched")

    def test_msme_without_agreement(self):
        r = rules.msme([{"vendor": "V", "category": "Micro", "amount": 1000, "acceptance_date": "01-08-2026"}], date(2026, 12, 1), date(2027, 3, 31))[0]
        self.assertEqual((r["due"], r["disallow"]), ("16-08-2026", 1000))


class Filings(unittest.TestCase):
    def test_maker_checker_extension_and_billing(self):
        cid = new_client("Filing Test Pvt Ltd")
        staff("PUT", f"/clients/{cid}/services", {"services": []}, 403)
        proprietor("PUT", f"/clients/{cid}/services", {"services": [{"code": "GSTR3B", "fee": 2000}, {"code": "TDSPAY", "fee": 500}]})
        self.assertIsNone(staff("GET", f"/clients/{cid}/services")[0]["fee"])
        month = TODAY.strftime("%Y-%m")
        self.assertEqual(staff("POST", "/filings/generate", {"month": month})["created"], 2)
        self.assertEqual(staff("POST", "/filings/generate", {"month": month})["created"], 0)
        rows = [f for f in staff("GET", f"/filings?month={month}")["rows"] if f["client_id"] == cid]
        g, t = (next(f["id"] for f in rows if f["code"] == c) for c in ("GSTR3B", "TDSPAY"))
        proprietor("PUT", f"/filings/{g}", {"status": "Filed", "ack_no": "A1"}, 400)           # not reviewed
        staff("PUT", f"/filings/{g}", {"status": "Ready for review"})
        staff("PUT", f"/filings/{g}", {"status": "Filed", "ack_no": "A1"}, 403)             # staff cannot file
        proprietor("PUT", f"/filings/{g}", {"status": "In progress", "remark": ""}, 400)       # sent back without a reason
        proprietor("PUT", f"/filings/{g}", {"status": "Filed"}, 400)                           # no acknowledgement
        proprietor("PUT", f"/filings/{g}", {"status": "Filed", "ack_no": "A1", "filed_on": day(1)}, 400)
        proprietor("PUT", f"/filings/{g}", {"status": "Filed", "ack_no": "A1"})
        f = db.one("SELECT * FROM filings WHERE id=?", (g,))
        self.assertEqual((f["prepared_by"], f["reviewed_by"]), ("Test Staff", "Test Proprietor"))
        staff("PUT", f"/filings/{g}", {"status": "In progress"}, 403)                       # staff cannot reopen
        staff("POST", "/extensions", {"filing_id": t, "due": "2099-01-01", "notification": "N"}, 403)
        proprietor("POST", "/extensions", {"filing_id": t, "due": "2099-01-01", "notification": ""}, 400)
        self.assertEqual(proprietor("POST", "/extensions", {"filing_id": t, "due": "2099-01-01", "notification": "N 1/2026"})["moved"], 1)
        staff("PUT", f"/filings/{t}", {"status": "Filed", "ack_no": "C1"})                   # no review needed

        iid = proprietor("POST", "/invoices/from-work", {"client_id": cid})["id"]
        inv = proprietor("GET", f"/invoices/{iid}")["invoice"]
        self.assertEqual((inv["taxable"], inv["cgst"], inv["sgst"], inv["total"]), (2500, 225, 225, 2950))
        proprietor("POST", "/invoices/from-work", {"client_id": cid}, 400)                     # not billed twice
        proprietor("PUT", f"/filings/{g}", {"status": "In progress"}, 400)                     # billed work stays closed
        proprietor("POST", f"/invoices/{iid}/cancel", {})
        proprietor("POST", "/invoices/from-work", {"client_id": cid})                          # free again


class Billing(unittest.TestCase):
    def test_gst_split_and_words(self):
        self.assertEqual(billing.gst(1000, "22AAAAN0000A1Z5", "22", 18), (90, 90, 0))
        self.assertEqual(billing.gst(1000, "22AAAAN0000A1Z5", "27", 18), (0, 0, 180))
        self.assertEqual(billing.gst(1000, "", "22", 18), (0, 0, 0))
        self.assertEqual(billing.rupees(1234567.5), "Rupees Twelve Lakh Thirty Four Thousand Five Hundred Sixty Seven and Fifty Paise only")
        self.assertEqual(billing.rupees(20000000), "Rupees Two Crore only")

    def test_invoice_life(self):
        cid = new_client("Billing Test Pvt Ltd", gstin="27ABCDE1234F1Z5")
        line = {"client_id": cid, "date": TODAY.isoformat(), "lines": [{"description": "Audit fee", "amount": 10000}]}
        staff("GET", "/billing", code=403)
        staff("POST", "/invoices", line, 403)
        a, b = (proprietor("POST", "/invoices", line)["id"] for _ in range(2))
        first, second = (proprietor("POST", f"/invoices/{i}/issue")["no"] for i in (a, b))
        self.assertEqual(int(second[-3:]), int(first[-3:]) + 1)
        self.assertLessEqual(len(first), 16)
        proprietor("PUT", f"/invoices/{a}", line, 400)                                         # issued cannot be edited
        old = proprietor("POST", "/invoices", {**line, "date": day(-1)})["id"]
        if duedates.fy_of(TODAY) == duedates.fy_of(TODAY - timedelta(days=1)):
            proprietor("POST", f"/invoices/{old}/issue", code=400)                             # numbers follow dates
        self.assertEqual(proprietor("GET", f"/invoices/{a}")["invoice"]["igst"], 1800)
        proprietor("POST", "/receipts", {"invoice_id": a, "date": TODAY.isoformat(), "amount": 11801, "tds": 0}, 400)
        proprietor("POST", "/receipts", {"invoice_id": a, "date": TODAY.isoformat(), "amount": 10800, "tds": 1000})
        row = next(i for i in proprietor("GET", "/billing")["invoices"] if i["id"] == a)
        self.assertEqual((row["state"], row["due"]), ("Paid", 0))
        proprietor("POST", f"/invoices/{a}/cancel", {"reason": "x"}, 400)                      # has a receipt
        proprietor("POST", f"/invoices/{b}/cancel", {"reason": ""}, 400)
        proprietor("POST", f"/invoices/{b}/cancel", {"reason": "Wrong client"})
        proprietor("DELETE", f"/clients/{cid}", code=400)                                      # issued invoices protect the client


class Registers(unittest.TestCase):
    def test_udin_rules(self):
        cid = new_client("UDIN Test")
        base = {"client_id": cid, "document": "Certificate", "signed_by": "Test Proprietor"}
        yy = f"{TODAY.year % 100:02d}"
        staff("POST", "/reg/udin", {**base, "signed_on": day(0), "udin": "123"}, 400)
        staff("POST", "/reg/udin", {**base, "signed_on": day(-59), "udin": yy + "000000ABCDEF1234"})
        staff("POST", "/reg/udin", {**base, "signed_on": day(-60), "udin": yy + "000000ABCDEF1234"}, 400)
        rid = staff("POST", "/reg/udin", {**base, "signed_on": day(-60)})["id"]
        self.assertEqual(next(r for r in staff("GET", "/reg/udin") if r["id"] == rid)["state"], "Time over")

    def test_documents_checklist_once(self):
        cid = new_client("Checklist Test")
        d = {"client_id": cid, "checklist": "GST monthly", "needed_by": day(3)}
        self.assertEqual(staff("POST", "/checklists", d)["created"], 5)
        self.assertEqual(staff("POST", "/checklists", d)["created"], 0)
        rid = next(r["id"] for r in staff("GET", "/reg/documents") if r["client_id"] == cid)
        staff("PUT", f"/reg/documents/{rid}", {"status": "Received"})
        self.assertEqual(next(r for r in staff("GET", "/reg/documents") if r["id"] == rid)["received_on"], day(0))
        staff("DELETE", f"/reg/documents/{rid}", code=403)

    def test_timesheets_are_private(self):
        cid = new_client("Time Test")
        mine = proprietor("POST", "/reg/timesheets", {"client_id": cid, "date": day(0), "hours": 2, "work": "Review"})["id"]
        staff("POST", "/reg/timesheets", {"client_id": cid, "date": day(0), "hours": 1.5, "work": "Working"})
        staff("POST", "/reg/timesheets", {"client_id": cid, "date": day(1), "hours": 1, "work": "Future"}, 400)
        self.assertEqual({r["person"] for r in staff("GET", "/reg/timesheets")}, {"Test Staff"})
        self.assertGreaterEqual(len(proprietor("GET", "/reg/timesheets")), 2)
        staff("PUT", f"/reg/timesheets/{mine}", {"hours": 9}, 403)

    def test_lead_becomes_client(self):
        lid = staff("POST", "/reg/leads", {"name": "Lead Test", "stage": "New"})["id"]
        staff("POST", f"/leads/{lid}/convert", code=403)
        proprietor("POST", f"/leads/{lid}/convert")
        proprietor("POST", f"/leads/{lid}/convert", code=400)
        self.assertTrue(db.one("SELECT 1 FROM clients WHERE name='Lead Test'"))

    def test_unknown_register(self):
        proprietor("GET", "/reg/users", code=404)
        proprietor("DELETE", "/reg/users/1", code=404)


class Drafting(unittest.TestCase):
    def test_letters(self):
        cid = new_client("Draft Test Pvt Ltd", contact_person="Mr Sample Person", pan="ABCDE1234F")
        for kind in ("notice", "documents", "findings", "status"):
            staff("POST", "/drafts", {"client_id": cid, "kind": kind}, 400)                 # nothing recorded yet
        nid = staff("POST", "/reg/notices", {"client_id": cid, "law": "GST", "section": "61", "ref_no": "ZD1", "notice_date": day(-2), "reply_by": day(5),
                                             "demand": 125000, "notes": "Tax was paid in the next month."})["id"]
        r = staff("POST", "/drafts", {"client_id": cid, "kind": "notice", "notice_id": nid, "extra": "Challan is attached."})
        for text in ("Draft Test Pvt Ltd", "ABCDE1234F", "ZD1", "section 61", "₹1,25,000", "2.1 Tax was paid in the next month.", "2.2 Challan is attached.",
                     "Naval Dewangan & Associates"):
            self.assertIn(text, r["text"])
        self.assertGreater(r["to_confirm"], 0)
        other = new_client("Other Draft Client")
        staff("POST", "/drafts", {"client_id": other, "kind": "notice", "notice_id": nid}, 400)  # not this client's notice
        staff("POST", "/checklists", {"client_id": cid, "checklist": "GST monthly", "needed_by": day(3)})
        self.assertIn("5. E-way bill report", staff("POST", "/drafts", {"client_id": cid, "kind": "documents"})["text"])

    def test_nothing_leaves_the_server(self):
        root = Path(__file__).resolve().parent.parent
        for f in [*root.glob("*.py"), *(root / "static").glob("*.js"), root / "static/index.html"]:
            text = f.read_text(encoding="utf-8")
            for bad in ("import requests", "urllib", "http.client", "smtplib", "anthropic", "openai", "gemini", "api_key"):
                self.assertNotIn(bad, text.lower(), f.name)
            links = {x for x in re.findall(r"https?://[^\s\"'`<>{}$]+", text) if not x.startswith("http://localhost")}
            self.assertLessEqual(links, {"https://wa.me/"}, f.name)                         # opened only when the user clicks
        with proprietor.c.get("/") as page:
            self.assertIn("default-src 'self'", page.headers["Content-Security-Policy"])


class Whole(unittest.TestCase):
    def test_health_score(self):
        self.assertEqual(insights.health(0, 0, 0, 0, 0, 0)["score"], 100)
        self.assertEqual(insights.health(1, 2, 0, 0, 0, 0)["score"], 78)
        self.assertEqual(insights.health(99, 99, 99, 99, 99, 99)["score"], 0)

    def test_access(self):
        out = Session()
        for rule in suite.app.url_map.iter_rules():
            path = str(rule)
            if not path.startswith("/api/") or path in ("/api/session", "/api/login", "/api/setup", "/api/logout"):
                continue
            for p, v in (("<kind>", "gst"), ("<name>", "leads"), ("<int:cid>", "1"), ("<int:uid>", "1"), ("<int:tid>", "1"), ("<int:fid>", "1"),
                         ("<int:iid>", "1"), ("<int:rid>", "1"), ("<int:lid>", "1")):
                path = path.replace(p, v)
            for method in rule.methods - {"HEAD", "OPTIONS"}:
                self.assertEqual(out.c.open(path, method=method, json={}, headers=H).status_code, 401, f"{method} {path}")
        for path in ("/mis", "/activity", "/backup", "/mis/export", "/billing"):
            staff("GET", path, code=403)
        self.assertEqual(proprietor.c.post("/api/clients", json={"name": "X"}).status_code, 403)  # no page header
        self.assertNotIn("cost_rate", staff("GET", "/team")[0])

    def test_demo_twice_keeps_real_data(self):
        cid = new_client("Real Client")
        proprietor("PUT", f"/clients/{cid}/services", {"services": [{"code": "GSTR1", "fee": 1}]})
        real = db.one("SELECT COUNT(*) n FROM filings WHERE client_id=?", (cid,))["n"]
        proprietor("POST", "/demo")
        tables = ["clients", "tasks", "filings", "invoices", "receipts", "leads", "documents", "notices", "udin", "dsc", "timesheets"]
        one = {t: db.one(f"SELECT COUNT(*) n FROM {t}")["n"] for t in tables}
        self.assertTrue(all(one.values()), one)
        proprietor("POST", "/demo")
        self.assertEqual(one, {t: db.one(f"SELECT COUNT(*) n FROM {t}")["n"] for t in tables})
        self.assertEqual(db.one("SELECT COUNT(*) n FROM filings WHERE client_id=?", (cid,))["n"], real)
        demo_id = db.one("SELECT id FROM clients WHERE name LIKE '%(Demo)'")["id"]
        self.assertIn("health", staff("GET", f"/clients/{demo_id}/360"))
        self.assertEqual(staff("GET", f"/clients/{demo_id}/360")["invoices"], [])            # staff do not see fees
        self.assertTrue(proprietor("GET", "/alerts"))
        m = proprietor("GET", "/mis")
        self.assertEqual(m["billed"], round(sum(c["fees"] for c in m["clients"]), 2))
        b = proprietor("GET", "/billing")
        self.assertAlmostEqual(m["outstanding"], sum(a["total"] for a in b["ageing"]), places=2)
        self.assertFalse([r for r in b["receipts"] if r["date"] > TODAY.isoformat()])
        self.assertFalse([f for f in db.query("SELECT * FROM filings WHERE filed_on>?", (TODAY.isoformat(),))])

    def test_exports(self):
        from openpyxl import load_workbook
        self.assertIn("Clients", load_workbook(io.BytesIO(proprietor("GET", "/mis/export"))).sheetnames)
        self.assertTrue(proprietor("GET", "/backup").startswith(b"SQLite format 3"))


if __name__ == "__main__":
    unittest.main()
