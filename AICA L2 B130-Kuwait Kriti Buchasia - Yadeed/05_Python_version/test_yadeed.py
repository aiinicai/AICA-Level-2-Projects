"""Tests for yadeed.py.   Run:  python test_yadeed.py     (needs PyQt6; opens no windows)"""
import csv, os, re, sys, tempfile, unittest
from datetime import datetime, timedelta
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import yadeed as R
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QCheckBox, QComboBox, QLabel, QLineEdit, QPushButton

NOW = datetime(2026, 12, 29, 10)          # a Tuesday
LOAD = dict(clothes=5, shoes=0, linen=0, books=0)

class Rules(unittest.TestCase):
    def setUp(self): self.t = NOW; self.s = R.Store(now=lambda: self.t)
    def person(self, phone="55512345", **k):
        u = self.s.sign_up("Sara Ali", phone, "secret123", "Salmiya", **k); self.s.update_user(u, block="1", street="2", building="3"); return u
    def bad(self, text, fn, *a, **k):
        with self.assertRaises(R.YadeedError) as e: fn(*a, **k)
        self.assertIn(text, str(e.exception))
    def finish(self, u, load=LOAD, day=1):
        d = self.s.days()[day]; o = self.s.book(u, load, d, "16-19"); self.s.start_trip(o); self.s.collect(o, load); return o

    def test_phone_numbers(self):
        for x in ("55512345", "+965 5551 2345", "00965-55512345", "٥٥٥١٢٣٤٥"): self.assertEqual(R.norm_phone(x), "55512345")
        for x in ("", "1234", "15512345", "555123456", "abc"): self.assertIsNone(R.norm_phone(x))
    def test_sign_up_rules(self):
        self.bad("name", self.s.sign_up, " ", "55512345", "secret123", "Salmiya"); self.bad("8-digit", self.s.sign_up, "Sara", "123", "secret123", "Salmiya")
        for p in ("short1", "allletters", "12345678"): self.bad("8 characters", self.s.sign_up, "Sara", "55512345", p, "Salmiya")
        self.bad("area", self.s.sign_up, "Sara", "55512345", "secret123", None); self.bad("invite", self.s.sign_up, "Sara", "55512345", "secret123", "Salmiya", "NOPE")
        self.person(); self.bad("already", self.person, "+96555512345")
    def test_password_is_hashed_and_locks(self):
        u = self.person(); self.assertNotIn("secret123", str(tuple(self.s.user(u)))); self.assertEqual(self.s.sign_in("55512345", "secret123"), u)
        for _ in range(5): self.bad("not right", self.s.sign_in, "55512345", "wrong")
        self.bad("wait", self.s.sign_in, "55512345", "secret123"); self.t += timedelta(seconds=61); self.assertEqual(self.s.sign_in("55512345", "secret123"), u)
        self.bad("current", self.s.change_password, u, "x", "newpass12"); self.s.change_password(u, "secret123", "newpass12"); self.assertEqual(self.s.sign_in("55512345", "newpass12"), u)
    def test_points_maths(self):
        self.assertEqual(self.s.calc_points(dict(clothes=10, shoes=1, linen=2, books=4)), 200 + 20 + 20 + 20); self.assertEqual(self.s.calc_points(LOAD, 10), 110)
        self.s.set_setting("rates", {"clothes": 30}); self.assertEqual(self.s.calc_points(LOAD), 150)
    def test_minimum_load(self):
        for l in (dict(clothes=2, shoes=0, linen=0, books=1), dict(clothes=9, shoes=-1, linen=0, books=0)): self.bad("at least", self.s.check_items, l)
        self.s.check_items(dict(clothes=0, shoes=0, linen=0, books=6))
    def test_address_and_time_rules(self):
        u = self.s.sign_up("Sara", "55512345", "secret123", "Salmiya"); d = self.s.days(); self.bad("address", self.s.book, u, LOAD, d[0], "16-19")
        self.s.update_user(u, block="1", street="2", building="3"); fri = next(x for x in d if x.weekday() == 4)
        self.assertNotIn("09-12", dict(self.s.slots(fri))); self.bad("no longer", self.s.book, u, LOAD, fri, "09-12"); self.bad("no longer", self.s.book, u, LOAD, NOW.date(), "16-19")
        for _ in range(R.SLOT_CAPACITY): last = self.s.book(u, LOAD, d[0], "16-19")
        self.bad("no longer", self.s.book, u, LOAD, d[0], "16-19"); self.s.cancel(last); self.s.book(u, LOAD, d[0], "16-19")
    def test_journey_order_and_credit_once(self):
        u = self.person(); o = self.s.book(u, LOAD, self.s.days()[0], "16-19"); self.bad("moved on", self.s.collect, o, LOAD); self.assertEqual(self.s.balance(u), 0)
        self.s.start_trip(o); self.bad("moved on", self.s.cancel, o); self.bad("driver", self.s.delete_user, u); self.bad("Enter", self.s.collect, o, dict.fromkeys(LOAD, 0))
        self.s.collect(o, dict(LOAD, clothes=7.5)); self.assertEqual(self.s.balance(u), 150 + R.FIRST_BONUS); self.bad("moved on", self.s.collect, o, LOAD); self.assertEqual(self.s.balance(u), 200)
    def test_team_decides_the_use(self):
        u = self.person(); o = self.finish(u, dict(LOAD, clothes=10)); self.bad("100%", self.s.sort, o, 80, 30); self.s.sort(o, 50, 30); x = self.s.totals(u)
        self.assertEqual((x["reuse"], x["industry"], x["recycle"], x["co2"]), (5, 3, 2, 60))
    def test_invite_pays_both_once(self):
        a = self.person(); b = self.person("66612345", ref=self.s.user(a)["ref"]); self.assertEqual(self.s.balance(a), 0); self.finish(b); self.finish(b, day=2)
        self.assertEqual(self.s.balance(a), 100); self.assertEqual(self.s.balance(b), 100 + 50 + 100 + 100)
    def test_level_bonus(self):
        u = self.person(); self.finish(u, dict(LOAD, clothes=20)); b = self.s.balance(u); self.assertEqual(self.s.level(u)[0], 1); self.finish(u, dict(LOAD, clothes=10), 2); self.assertEqual(self.s.balance(u) - b, 210)
    def test_rewards(self):
        u = self.person(); self.bad("more points", self.s.redeem, u, "coffee"); self.finish(u, dict(LOAD, clothes=20)); self.assertEqual(self.s.balance(u), 450); self.s.redeem(u, "coffee"); self.s.redeem(u, "notebook")
        self.assertEqual(self.s.balance(u), 100); self.bad("more points", self.s.redeem, u, "coffee"); self.assertEqual(self.s.balance(u), 100); self.assertEqual(self.s.to_bring(u)[0][0], "Recycled paper notebook")
        self.finish(u, day=2); self.assertEqual(self.s.to_bring(u), []); self.assertEqual(sum(1 for v in self.s.vouchers(u) if v["used"]), 1)
    def test_book_goes_to_one_home(self):
        a, b = self.person(), self.person("66612345"); self.bad("more points", self.s.claim_book, a, 1); self.finish(a); self.finish(b); self.s.claim_book(a, 1); n = self.s.balance(b); self.bad("just taken", self.s.claim_book, b, 1); self.assertEqual(self.s.balance(b), n)
    def test_team_pin(self):
        self.bad("4 to 8", self.s.team_login, "12"); self.s.team_login("2468")
        for _ in range(5): self.bad("not right", self.s.team_login, "1111")
        self.bad("wait", self.s.team_login, "2468"); self.t += timedelta(seconds=61); self.s.team_login("2468")
    def test_delete_account_removes_everything(self):
        u = self.person(); self.finish(u); self.s.claim_book(u, 1); self.s.db.execute("UPDATE shelf SET delivered=0"); self.s.delete_user(u)
        for q in ("users", "orders", "ledger", "vouchers", "notices"): self.assertEqual(self.s.one(f"SELECT COUNT(*) c FROM {q}")["c"], 0)
        self.assertIsNone(self.s.one("SELECT claimed_by FROM shelf WHERE id=1")["claimed_by"])
    def test_export_is_safe_for_excel(self):
        u = self.s.sign_up("=HYPERLINK(1)", "55512345", "secret123", "Salmiya"); self.s.update_user(u, block="1", street="2", building="3"); self.finish(u)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.s.export_csv(Path(d) / "x.csv"), 1); rows = list(csv.reader(open(Path(d) / "x.csv", encoding="utf-8-sig"))); self.assertEqual(len(rows[0]), len(rows[1])); self.assertEqual(rows[1][4], "'=HYPERLINK(1)")
    def test_data_survives_restart(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "r.db"; s = R.Store(p, lambda: NOW); u = s.sign_up("Sara", "55512345", "secret123", "Salmiya"); s.db.close(); s = R.Store(p, lambda: NOW); self.assertEqual(s.sign_in("55512345", "secret123"), u); s.db.close()

class Screens(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app = R.boot([]); cls.errors = []; sys.excepthook = lambda *e: cls.errors.append(e)
    def setUp(self): self.s = R.Store(); self.w = R.Yadeed(self.s); self.w.show(); self.errors.clear(); QTest.qWait(5)
    def tearDown(self): self.w.close(); self.w.deleteLater(); self.assertEqual(self.errors, [])
    def find(self, kind, name): return next(x for x in self.w.page.findChildren(kind) if x.objectName() == name)
    def press(self, name):
        b = self.find(QPushButton, name); self.assertTrue(b.isEnabled(), name); self.w.scroll.ensureWidgetVisible(b); QTest.mouseClick(b, Qt.MouseButton.LeftButton); QTest.qWait(5)
    def tap(self, text): self.press("b_" + R.t(text))
    def write(self, name, text): e = self.find(QLineEdit, "f_" + name); e.clear(); QTest.keyClicks(e, text)
    def shown(self): return "\n".join(x.text() for x in self.w.page.findChildren(QLabel))

    def whole_journey(self, lang):
        w = self.w; w.ask = lambda *a, **k: True
        if lang == "ar": self.press("b_عربي"); self.assertTrue(w.layoutDirection() == Qt.LayoutDirection.RightToLeft)
        self.tap("Create account"); self.tap("Create account"); self.assertEqual(w.last_toast, R.t("Please tick the box to continue"))
        self.write("Full name", "Mariam Test"); self.write("Mobile number", "6555 4321"); self.write("Password", "secret123"); c = self.find(QComboBox, "f_Area"); c.setCurrentIndex(c.findData("Jabriya")); self.find(QCheckBox, "f_agree").click(); self.tap("Create account")
        self.assertEqual(w.trail[-1][0], "home"); self.assertIn("Mariam", self.shown())
        self.press("nav_give"); self.tap("Continue"); self.assertEqual(w.trail[-1][0], "give")                # empty load is refused
        self.tap("+ 1 big bag"); s = w.st["books"]; [QTest.mouseClick(s.plus, Qt.MouseButton.LeftButton) for _ in range(12)]; self.tap("Continue")
        self.tap("Continue"); self.assertEqual(w.trail[-1][0], "where")                                            # address is required
        self.write("Block", "4"); self.write("Street", "101"); self.write("House or building", "7"); self.tap("Continue"); self.assertFalse(self.find(QPushButton, "b_" + R.t("Continue")).isEnabled())
        self.press("day_1"); self.press("slot_19-22"); self.tap("Continue"); self.assertIn("220", self.shown()); self.tap("Confirm pickup"); self.assertEqual(w.trail[-1][0], "booked"); self.tap("See my pickup"); o = self.s.orders(w.uid)[0]
        self.assertEqual(R.json.loads(o["est"]), dict(clothes=8, shoes=0, linen=0, books=12)); self.tap("Change time"); self.press("day_2"); self.press("slot_16-19"); self.tap("Save"); self.assertEqual(self.s.order(o["id"])["slot"], "16-19")
        uid = w.uid; w.go("account"); self.tap("Sign out"); self.tap("Team sign in"); self.write("PIN", "2468"); self.tap("Open console"); act = f"act_{o['id']}"; self.press(act); self.press(act); QTest.mouseClick(w.st["clothes"].plus, Qt.MouseButton.LeftButton); self.tap("Save and add points")
        self.press(act); w.sl["reuse"].setValue(70); w.sl["industry"].setValue(50); self.assertEqual(w.sl["reuse"].value(), 50); self.tap("Save decision"); self.assertEqual(self.s.balance(uid), 8.5 * 20 + 60 + 50); self.tap("Leave console")
        self.tap("Sign in"); self.write("Mobile number", "65554321"); self.write("Password", "secret123"); self.tap("Sign in"); self.press("nav_rewards"); self.press("r_coffee"); self.assertEqual(w.trail[-1][0], "mine"); self.assertEqual(self.s.balance(uid), 80); self.tap("Mark as used")
        w.go("order", oid=o["id"]); self.press("b_" + R.t("{n} out of 5", n=4)); self.assertEqual(self.s.order(o["id"])["rating"], 4); w.go("shelf"); self.press("take_1"); self.assertEqual(self.s.balance(uid), 70)
        with tempfile.TemporaryDirectory() as d:
            p = str(Path(d) / "c.pdf"); w.save_as = lambda *a: p; w.go("impact"); self.tap("Get my certificate"); self.assertGreater(os.path.getsize(p), 2000)
        w.go("account"); self.tap("Delete my account"); self.assertEqual(w.trail[-1][0], "welcome"); self.assertIsNone(self.s.user(uid))
    def test_whole_journey_english(self): self.w.set_lang("en"); self.w.draw(); self.whole_journey("en")
    def test_whole_journey_arabic(self): self.w.set_lang("en"); self.w.draw(); self.whole_journey("ar")
    def test_every_screen_fits_the_smallest_window(self):
        w = self.w; w.resize(380, 600)
        for lang in ("en", "ar"):
            w.uid = None; w.set_lang(lang); u = self.s.sample(); w.team_ok = True; o = self.s.orders(u); w.uid = u; w.sel = {"day": self.s.days()[0], "slot": None}
            w.start_draft("clothes"); w.draft.update(day=self.s.days()[0], slot="16-19")
            for n in [x[2:] for x in dir(R.Yadeed) if x.startswith("p_")]:
                w.go(n, **({"oid": o[0]["id"]} if n in ("booked", "order", "change", "weigh") else {"oid": o[1]["id"]} if n == "sortload" else {})); QTest.qWait(5)
                self.assertLessEqual(w.scroll.widget().minimumSizeHint().width(), 372, f"{lang} {n} is too wide"); self.assertLessEqual(w.width(), 380, f"{lang} {n} widens the window")
        w.go("order", oid=o[1]["id"]); self.assertIn("75%", self.shown())
    def test_guide_search(self):
        for lang, q, yes in (("en", "abaya", "Abayas and dishdashas"), ("ar", "سجاد", "Carpets and rugs")):
            self.w.set_lang(lang); self.w.go("guide"); self.write("search", ""); self.find(QLineEdit, "f_search").setText(q); QTest.qWait(10); self.assertEqual([x.text() for x in self.w.page.findChildren(QLabel) if x.isVisible() and x.text() in (R.t(g) for _, g in R.Yadeed.GUIDE)], [R.t(yes)])
    def test_everything_is_translated(self):
        src = Path(R.__file__).read_text(encoding="utf-8").split("class Yadeed(")[1].split("\nICONS = {")[0]; keys = set(re.findall(r'\bt\("((?:[^"\\]|\\.)+)"', src)) | {x for _, x in R.Yadeed.GUIDE} | {l[1] for l in R.LEVELS}
        keys |= set(re.findall(r'YadeedError\("([^"]+)"', Path(R.__file__).read_text(encoding="utf-8"))); self.assertGreater(len(keys), 150); self.assertEqual(sorted(k for k in keys if k not in R.AR), [])
        for k, v in R.AR.items(): self.assertEqual(sorted(re.findall(r"{\w+}", k)), sorted(re.findall(r"{\w+}", v)), k)

if __name__ == "__main__": unittest.main(verbosity=2, warnings="ignore")
