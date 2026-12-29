#!/usr/bin/env python3
"""
Yadeed (يديد) - the recycle app for clothes and books.
A bilingual (English / Arabic) home pickup and rewards app for Kuwait.

HOW TO RUN
    1. Install Python 3.9 or newer from python.org
    2. In a terminal:   pip install PyQt6
    3. Then:            python yadeed.py

WHAT IS INSIDE
    Household app   sign up, recycle by kg or by number of books, book a pickup, track it,
                    earn points, choose vouchers and gifts, claim books, see impact, certificate
    Team console    "Team sign in" on the first screen. You choose the PIN the first time.
                    Send driver, weigh, then decide where each load goes:
                    donation, industry raw material, or recycling. Edit point rates, export CSV

WHERE DATA LIVES
    One SQLite file on this computer:  <your home folder>/Yadeed/yadeed.db
    (set the environment variable YADEED_DB to use another file)

BEFORE A PUBLIC LAUNCH this needs a server, SMS verification and signed partners.
Reward offers and shelf books that ship with the app are samples.

Fonts: Alexandria (SIL Open Font License 1.1). Icons: Lucide (ISC License).
"""
import base64, csv, hashlib, hmac, json, os, random, re, secrets, shutil, sqlite3, sys, time, zlib
from datetime import date, datetime, timedelta
from pathlib import Path

# ---------------------------------------------------------------- business rules
RATES = {"clothes": 20, "shoes": 20, "linen": 10, "books": 5}   # points per kg, books per piece
FIRST_BONUS, REFERRAL_BONUS = 50, 100
POINTS_PER_KD = 200            # 200 points = 1 KD, so 1 kg of clothes = 100 fils
BOOK_KG = 0.5                  # average weight used only to combine books with kg
MIN_KG = 3
SLOT_CAPACITY = 12
BOOK_CLAIM_COST = 10
GARMENTS_PER_KG, CO2_PER_GARMENT = 4, 3   # 250 g per garment (assumption), 3 kg CO2 (EuRIC study)
LEVELS = [(0, "Starter", 0), (20, "Regular", 5), (60, "Champion", 10), (150, "Hero", 15)]
STATUSES = ["booked", "enroute", "collected", "sorted"]
SLOTS = ["09-12", "16-19", "19-22"]

AREAS = {   # governorate: areas
    ("Capital", "العاصمة"): [("Sharq", "شرق"), ("Dasma", "الدسمة"), ("Kaifan", "كيفان"), ("Shamiya", "الشامية"),
        ("Khaldiya", "الخالدية"), ("Adailiya", "العديلية"), ("Qadsiya", "القادسية"), ("Surra", "السرة"), ("Yarmouk", "اليرموك")],
    ("Hawalli", "حولي"): [("Hawalli", "حولي"), ("Salmiya", "السالمية"), ("Jabriya", "الجابرية"), ("Rumaithiya", "الرميثية"),
        ("Bayan", "بيان"), ("Mishref", "مشرف"), ("Salwa", "سلوى")],
    ("Farwaniya", "الفروانية"): [("Farwaniya", "الفروانية"), ("Khaitan", "خيطان"), ("Andalous", "الأندلس"),
        ("Ardiya", "العارضية"), ("Jleeb Al-Shuyoukh", "جليب الشيوخ"), ("Abdullah Al-Mubarak", "عبدالله المبارك")],
    ("Ahmadi", "الأحمدي"): [("Fahaheel", "الفحيحيل"), ("Mangaf", "المنقف"), ("Abu Halifa", "أبو حليفة"), ("Mahboula", "المهبولة"),
        ("Fintas", "الفنطاس"), ("Ahmadi", "الأحمدي"), ("Sabah Al-Ahmad", "صباح الأحمد")],
    ("Mubarak Al-Kabeer", "مبارك الكبير"): [("Sabah Al-Salem", "صباح السالم"), ("Qurain", "القرين"), ("Adan", "العدان"),
        ("Qusour", "القصور"), ("Abu Fatira", "أبو فطيرة"), ("Mubarak Al-Kabeer", "مبارك الكبير")],
    ("Jahra", "الجهراء"): [("Jahra", "الجهراء"), ("Saad Al-Abdullah", "سعد العبدالله"), ("Sulaibiya", "الصليبية")],
}
AREA_AR = {en: ar for lst in AREAS.values() for en, ar in lst}

REWARDS = [  # id, icon, English, Arabic, points   (sample offers)
    ("coffee", "coffee", "Coffee and a pastry", "قهوة مع معجنات", 200, "Sample cafe", "مقهى (نموذج)"),
    ("books", "book-open", "1 KD at a bookshop", "دينار في مكتبة", 200, "Sample bookshop", "مكتبة (نموذج)"),
    ("coop", "shopping-basket", "2 KD at a co-op", "ديناران في الجمعية", 400, "Sample co-op", "جمعية تعاونية (نموذج)"),
    ("cinema", "film", "Cinema ticket", "تذكرة سينما", 600, "Sample cinema", "سينما (نموذج)"),
]
REWARDS = [r + ("voucher",) for r in REWARDS] + [
    ("tote", "shopping-bag", "Tote bag made from old clothes", "حقيبة قماش من ملابس قديمة", 250, "Yadeed gift", "هدية من يديد", "gift"),
    ("notebook", "book-open", "Recycled paper notebook", "دفتر من ورق معاد تدويره", 150, "Yadeed gift", "هدية من يديد", "gift"),
    ("tree", "sprout", "Plant a tree in your name", "شجرة تُزرع باسمك", 300, "Sample green group", "فريق بيئي (نموذج)", "gift"),
]
SHELF = [("Kalila wa Dimna", "كليلة ودمنة", "ar"), ("One Thousand and One Nights", "ألف ليلة وليلة", "ar"),
         ("Pride and Prejudice", "Pride and Prejudice", "en"), ("Treasure Island", "Treasure Island", "en"),
         ("The Adventures of Sherlock Holmes", "The Adventures of Sherlock Holmes", "en"), ("Alice in Wonderland", "Alice in Wonderland", "en")]


class YadeedError(Exception):
    """A message that is safe to show to the person."""


def norm_phone(s):
    s = (s or "").translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    d = re.sub(r"\D", "", s)
    if len(d) > 8 and d.startswith("00"): d = d[2:]
    if len(d) == 11 and d.startswith("965"): d = d[3:]
    return d if re.fullmatch(r"[4569]\d{7}", d) else None


class Store:
    """All data and rules. No screen code here, so it can be tested alone."""

    def __init__(self, path=":memory:", now=datetime.now):
        self.now = now
        self.db = sqlite3.connect(str(path)); self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT UNIQUE NOT NULL,
          salt TEXT, pw TEXT, area TEXT, block TEXT DEFAULT '', street TEXT DEFAULT '', building TEXT DEFAULT '',
          unit TEXT DEFAULT '', lang TEXT DEFAULT 'en', ref TEXT UNIQUE, referred_by INTEGER, fails INTEGER DEFAULT 0,
          locked_until REAL DEFAULT 0, created TEXT);
        CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
          code TEXT UNIQUE, est TEXT, act TEXT, handover TEXT, note TEXT, area TEXT, address TEXT, day TEXT,
          slot TEXT, status TEXT, est_points INTEGER, points INTEGER DEFAULT 0, reuse INTEGER, industry INTEGER, rating INTEGER,
          created TEXT, t_enroute TEXT, t_collected TEXT, t_sorted TEXT);
        CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
          delta INTEGER, reason TEXT, info TEXT, at TEXT);
        CREATE TABLE IF NOT EXISTS vouchers(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
          reward TEXT, code TEXT UNIQUE, at TEXT, expires TEXT, used TEXT);
        CREATE TABLE IF NOT EXISTS notices(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
          kind TEXT, info TEXT, at TEXT, seen INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS shelf(id INTEGER PRIMARY KEY, title TEXT, title_ar TEXT, lang TEXT,
          claimed_by INTEGER REFERENCES users(id) ON DELETE SET NULL, delivered INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
        """)
        if not self.one("SELECT 1 FROM shelf") and not self.setting("seeded"):
            self.db.executemany("INSERT INTO shelf(title,title_ar,lang) VALUES(?,?,?)", SHELF)
            self.set_setting("seeded", 1)
        self.db.commit()

    # -- helpers
    def one(self, q, *a): return self.db.execute(q, a).fetchone()
    def all(self, q, *a): return self.db.execute(q, a).fetchall()
    def stamp(self): return self.now().isoformat(timespec="seconds")
    def setting(self, k, d=None):
        r = self.one("SELECT v FROM settings WHERE k=?", k); return json.loads(r["v"]) if r else d
    def set_setting(self, k, v):
        self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (k, json.dumps(v))); self.db.commit()
    @property
    def rates(self): return {**RATES, **(self.setting("rates") or {})}
    @staticmethod
    def _hash(pw, salt): return hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000).hex()
    def notify(self, uid, kind, **info):
        self.db.execute("INSERT INTO notices(user_id,kind,info,at) VALUES(?,?,?,?)", (uid, kind, json.dumps(info), self.stamp()))
    def add_points(self, uid, delta, reason, info=""):
        self.db.execute("INSERT INTO ledger(user_id,delta,reason,info,at) VALUES(?,?,?,?,?)", (uid, delta, reason, info, self.stamp()))

    # -- accounts
    def sign_up(self, name, phone, pw, area, ref="", lang="en"):
        name, p = (name or "").strip(), norm_phone(phone)
        if len(name) < 2: raise YadeedError("Please enter your name")
        if not p: raise YadeedError("Enter an 8-digit Kuwait mobile number")
        self._check_pw(pw)
        if area not in AREA_AR: raise YadeedError("Please choose your area")
        if self.one("SELECT 1 FROM users WHERE phone=?", p): raise YadeedError("This number already has an account. Please sign in")
        by = None
        if (ref or "").strip():
            r = self.one("SELECT id FROM users WHERE ref=?", ref.strip().upper())
            if not r: raise YadeedError("That invite code was not found")
            by = r["id"]
        salt = secrets.token_hex(16)
        cur = self.db.execute("INSERT INTO users(name,phone,salt,pw,area,lang,ref,referred_by,created) VALUES(?,?,?,?,?,?,?,?,?)",
            (name[:60], p, salt, self._hash(pw, salt), area, lang, self._code("R", 5), by, self.stamp()))
        self.notify(cur.lastrowid, "welcome"); self.db.commit()
        return cur.lastrowid

    @staticmethod
    def _check_pw(pw):
        if len(pw or "") < 8 or not re.search(r"\d", pw) or not re.search(r"[^\W\d_]", pw):
            raise YadeedError("Use at least 8 characters with a letter and a number")

    def sign_in(self, phone, pw):
        p = norm_phone(phone); u = p and self.one("SELECT * FROM users WHERE phone=?", p)
        if not u: raise YadeedError("The number or password is not right")
        if u["locked_until"] > self.now().timestamp(): raise YadeedError("Too many tries. Please wait one minute")
        if not hmac.compare_digest(u["pw"], self._hash(pw or "", u["salt"])):
            f = u["fails"] + 1; lock = self.now().timestamp() + 60 if f >= 5 else 0
            self.db.execute("UPDATE users SET fails=?,locked_until=? WHERE id=?", (0 if lock else f, lock, u["id"])); self.db.commit()
            raise YadeedError("The number or password is not right")
        self.db.execute("UPDATE users SET fails=0,locked_until=0 WHERE id=?", (u["id"],)); self.db.commit()
        return u["id"]

    def change_password(self, uid, old, new):
        u = self.user(uid)
        if not hmac.compare_digest(u["pw"], self._hash(old or "", u["salt"])): raise YadeedError("Your current password is not right")
        self._check_pw(new); salt = secrets.token_hex(16)
        self.db.execute("UPDATE users SET salt=?,pw=? WHERE id=?", (salt, self._hash(new, salt), uid)); self.db.commit()

    def user(self, uid): return self.one("SELECT * FROM users WHERE id=?", uid)
    def update_user(self, uid, **kw):
        ok = {"name", "area", "block", "street", "building", "unit", "lang"}
        assert set(kw) <= ok
        if "name" in kw and len(kw["name"].strip()) < 2: raise YadeedError("Please enter your name")
        for k, v in kw.items(): self.db.execute(f"UPDATE users SET {k}=? WHERE id=?", (v.strip()[:60], uid))
        self.db.commit()
    def delete_user(self, uid):
        if self.one("SELECT 1 FROM orders WHERE user_id=? AND status='enroute'", uid):
            raise YadeedError("A driver is on the way. You can delete your account after the pickup")
        self.db.execute("UPDATE shelf SET claimed_by=NULL WHERE claimed_by=? AND delivered=0", (uid,))
        self.db.execute("DELETE FROM users WHERE id=?", (uid,)); self.db.commit()

    def _code(self, pre, n):
        abc = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        while True:
            c = pre + "".join(secrets.choice(abc) for _ in range(n))
            if not any(self.one(f"SELECT 1 FROM {t} WHERE {f}=?", c) for t, f in (("users", "ref"), ("orders", "code"), ("vouchers", "code"))): return c

    # -- points, levels, impact
    def balance(self, uid): return self.one("SELECT COALESCE(SUM(delta),0) s FROM ledger WHERE user_id=?", uid)["s"]
    def totals(self, uid):
        t = {"clothes": 0.0, "shoes": 0.0, "linen": 0.0, "books": 0, "reuse": 0.0, "industry": 0.0, "recycle": 0.0, "pickups": 0, "garments": 0.0}
        for o in self.all("SELECT * FROM orders WHERE user_id=? AND act IS NOT NULL", uid):
            a = json.loads(o["act"]); t["pickups"] += 1
            for k in RATES: t[k] += a.get(k, 0)
            if o["reuse"] is not None:
                kg = self.weight(a)
                t["reuse"] += kg * o["reuse"] / 100; t["industry"] += kg * o["industry"] / 100
                t["recycle"] += kg * (100 - o["reuse"] - o["industry"]) / 100
                t["garments"] += a["clothes"] * o["reuse"] / 100 * GARMENTS_PER_KG
        t["kg"] = t["clothes"] + t["shoes"] + t["linen"] + t["books"] * BOOK_KG
        t["co2"] = t["garments"] * CO2_PER_GARMENT
        return t
    def level(self, uid):
        kg = self.totals(uid)["kg"]; i = max(i for i, l in enumerate(LEVELS) if kg >= l[0])
        return i, kg, (LEVELS[i + 1][0] if i + 1 < len(LEVELS) else None)
    def calc_points(self, items, bonus_pct=0):
        base = sum(self.rates[k] * max(0, items.get(k, 0)) for k in RATES)
        return int(base * (100 + bonus_pct) / 100 + 0.5)
    @staticmethod
    def weight(items): return sum(items.get(k, 0) for k in ("clothes", "shoes", "linen")) + items.get("books", 0) * BOOK_KG
    def monthly(self, uid, n=6):
        d = self.now().date().replace(day=1); keys = []
        for _ in range(n): keys.insert(0, d.strftime("%Y-%m")); d = (d - timedelta(days=1)).replace(day=1)
        m = dict.fromkeys(keys, 0.0)
        for o in self.all("SELECT act,t_collected FROM orders WHERE user_id=? AND act IS NOT NULL", uid):
            if o["t_collected"][:7] in m: m[o["t_collected"][:7]] += self.weight(json.loads(o["act"]))
        return list(m.items())
    def areas_board(self):
        m = {}
        for o in self.all("SELECT area,act FROM orders WHERE act IS NOT NULL AND t_collected LIKE ?", self.now().strftime("%Y-%m") + "%"):
            m[o["area"]] = m.get(o["area"], 0) + self.weight(json.loads(o["act"]))
        return sorted(m.items(), key=lambda x: -x[1])

    # -- pickups
    def days(self): return [self.now().date() + timedelta(days=i) for i in range(1, 9)]
    def slots(self, day):
        out = []
        for s in SLOTS:
            if day.weekday() == 4 and s == "09-12": continue      # Friday morning is kept free for prayers
            n = self.one("SELECT COUNT(*) c FROM orders WHERE day=? AND slot=? AND status!='cancelled'", day.isoformat(), s)["c"]
            out.append((s, n < SLOT_CAPACITY))
        return out
    def check_items(self, items):
        if any(v < 0 for v in items.values()) or self.weight(items) < MIN_KG:
            raise YadeedError("A pickup needs at least 3 kg, or 6 books")
    def book(self, uid, items, day, slot, handover="meet", note=""):
        self.check_items(items); u = self.user(uid)
        if not (u["block"] and u["street"] and u["building"]): raise YadeedError("Please complete your address")
        self._check_slot(day, slot)
        pts = self.calc_points(items, LEVELS[self.level(uid)[0]][2])
        addr = json.dumps({k: u[k] for k in ("block", "street", "building", "unit")})
        cur = self.db.execute("""INSERT INTO orders(user_id,code,est,handover,note,area,address,day,slot,status,est_points,created)
            VALUES(?,?,?,?,?,?,?,?,?,'booked',?,?)""", (uid, self._code("K", 6), json.dumps(items), handover, note.strip()[:200],
            u["area"], addr, day.isoformat(), slot, pts, self.stamp()))
        self.notify(uid, "booked", order=cur.lastrowid); self.db.commit(); return cur.lastrowid
    def _check_slot(self, day, slot):
        if day not in self.days() or not dict(self.slots(day)).get(slot): raise YadeedError("That time is no longer free. Please pick another")
    def order(self, oid): return self.one("SELECT * FROM orders WHERE id=?", oid)
    def orders(self, uid): return self.all("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC", uid)
    def _need(self, oid, status):
        o = self.order(oid)
        if not o or o["status"] != status: raise YadeedError("This pickup has already moved on")
        return o
    def reschedule(self, oid, day, slot):
        self._need(oid, "booked"); self._check_slot(day, slot)
        self.db.execute("UPDATE orders SET day=?,slot=? WHERE id=?", (day.isoformat(), slot, oid)); self.db.commit()
    def cancel(self, oid):
        self._need(oid, "booked"); self.db.execute("UPDATE orders SET status='cancelled' WHERE id=?", (oid,)); self.db.commit()
    def rate(self, oid, n):
        self.db.execute("UPDATE orders SET rating=? WHERE id=? AND act IS NOT NULL", (max(1, min(5, n)), oid)); self.db.commit()

    # -- team actions
    def to_bring(self, uid):
        """Gifts and shelf books the driver should bring to this home: (English, Arabic) names."""
        g = [next((r[2], r[3]) for r in REWARDS if r[0] == v["reward"]) for v in
             self.all("SELECT reward FROM vouchers WHERE user_id=? AND used IS NULL AND reward IN ('tote','notebook')", uid)]
        return g + [(b["title"], b["title_ar"]) for b in self.all("SELECT * FROM shelf WHERE claimed_by=? AND delivered=0", uid)]
    def start_trip(self, oid):
        o = self._need(oid, "booked")
        self.db.execute("UPDATE orders SET status='enroute',t_enroute=? WHERE id=?", (self.stamp(), oid))
        self.notify(o["user_id"], "enroute", order=oid); self.db.commit()
    def collect(self, oid, items):
        o = self._need(oid, "enroute"); uid = o["user_id"]
        if self.weight(items) <= 0: raise YadeedError("Enter what was collected")
        first = not self.one("SELECT 1 FROM orders WHERE user_id=? AND act IS NOT NULL", uid)
        pts = self.calc_points(items, LEVELS[self.level(uid)[0]][2])
        with self.db:      # all or nothing
            self.db.execute("UPDATE orders SET status='collected',act=?,points=?,t_collected=? WHERE id=?", (json.dumps(items), pts, self.stamp(), oid))
            self.add_points(uid, pts, "pickup", o["code"])
            if first:
                self.add_points(uid, FIRST_BONUS, "first")
                by = self.user(uid)["referred_by"]
                if by and self.user(by):
                    self.add_points(uid, REFERRAL_BONUS, "invite"); self.add_points(by, REFERRAL_BONUS, "invite")
                    self.notify(by, "invite", n=REFERRAL_BONUS)
            self.db.execute("UPDATE shelf SET delivered=1 WHERE claimed_by=?", (uid,))
            self.db.execute("UPDATE vouchers SET used=? WHERE user_id=? AND used IS NULL AND reward IN ('tote','notebook')", (self.stamp(), uid))
            self.notify(uid, "collected", order=oid, n=pts)
        return pts
    def sort(self, oid, reuse, industry):
        """The team decides: donate or reuse %, industry raw material %, and the rest is recycled."""
        o = self._need(oid, "collected"); reuse, industry = int(reuse), int(industry)
        if reuse < 0 or industry < 0 or reuse + industry > 100: raise YadeedError("The shares cannot pass 100%")
        self.db.execute("UPDATE orders SET status='sorted',reuse=?,industry=?,t_sorted=? WHERE id=?", (reuse, industry, self.stamp(), oid))
        self.notify(o["user_id"], "sorted", order=oid); self.db.commit()
    def team_pin_set(self): return bool(self.setting("pin"))
    def team_login(self, pin):
        if not re.fullmatch(r"\d{4,8}", pin or ""): raise YadeedError("Use a PIN of 4 to 8 digits")
        if self.setting("pin_lock", 0) > self.now().timestamp(): raise YadeedError("Too many tries. Please wait one minute")
        s = self.setting("pin")
        if not s: salt = secrets.token_hex(16); self.set_setting("pin", [salt, self._hash(pin, salt)]); return
        if not hmac.compare_digest(s[1], self._hash(pin, s[0])):
            f = self.setting("pin_fails", 0) + 1
            if f >= 5: self.set_setting("pin_lock", self.now().timestamp() + 60); f = 0
            self.set_setting("pin_fails", f); raise YadeedError("That PIN is not right")
        self.set_setting("pin_fails", 0)
    def export_csv(self, path):
        safe = lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+-@" else v
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f); w.writerow("code status day slot name phone area clothes_kg shoes_kg linen_kg books reuse_pct industry_pct points rating".split())
            rows = self.all("SELECT o.*,u.name,u.phone FROM orders o JOIN users u ON u.id=o.user_id ORDER BY o.id")
            for o in rows:
                i = json.loads(o["act"] or o["est"])
                w.writerow(map(safe, [o["code"], o["status"], o["day"], o["slot"], o["name"], o["phone"], o["area"], i["clothes"], i["shoes"], i["linen"], i["books"], o["reuse"], o["industry"], o["points"], o["rating"]]))
        return len(rows)

    # -- rewards
    def redeem(self, uid, rid):
        r = next(x for x in REWARDS if x[0] == rid)
        with self.db:
            if self.balance(uid) < r[4]: raise YadeedError("You need more points for this one")
            code = self._code("V", 7)
            self.add_points(uid, -r[4], "redeem", rid)
            self.db.execute("INSERT INTO vouchers(user_id,reward,code,at,expires) VALUES(?,?,?,?,?)",
                (uid, rid, code, self.stamp(), (self.now().date() + timedelta(days=60)).isoformat()))
        return code
    def vouchers(self, uid): return self.all("SELECT * FROM vouchers WHERE user_id=? ORDER BY used IS NOT NULL, id DESC", uid)
    def use_voucher(self, uid, vid):
        self.db.execute("UPDATE vouchers SET used=? WHERE id=? AND user_id=? AND used IS NULL", (self.stamp(), vid, uid)); self.db.commit()
    def claim_book(self, uid, bid):
        with self.db:
            if self.balance(uid) < BOOK_CLAIM_COST: raise YadeedError("You need more points for this one")
            c = self.db.execute("UPDATE shelf SET claimed_by=? WHERE id=? AND claimed_by IS NULL", (uid, bid))
            if not c.rowcount: raise YadeedError("Someone has just taken this book")
            self.add_points(uid, -BOOK_CLAIM_COST, "book", str(bid))

    # -- sample household, so the app can be explored full of life
    def sample(self):
        r = self.one("SELECT id FROM users WHERE phone='50000001'")
        if r: return r["id"]
        real, base = self.now, self.now(); rng = random.Random(4)
        def person(name, phone, area):
            uid = self.sign_up(name, phone, secrets.token_hex(8) + "a1", area)
            self.update_user(uid, block="3", street="12", building="24"); return uid
        def past(uid, days, items, reuse):
            self.now = lambda: base - timedelta(days=days + 2)
            day = next(d for d in self.days() if d.weekday() != 4)
            oid = self.book(uid, items, day, "16-19")
            self.now = lambda: base - timedelta(days=days)
            self.start_trip(oid); self.collect(oid, items); self.sort(oid, reuse, (100 - reuse) // 2); self.rate(oid, 5); self.now = real
        me = person("Noura (sample)", "50000001", "Salmiya")
        for d, c, s, l, b, p in ((150, 9, 2, 0, 6, 80), (118, 6, 0, 3, 0, 65), (84, 4, 1, 0, 14, 85), (52, 12, 2, 4, 5, 70), (0, 7, 1, 0, 9, 75)):
            past(me, d, dict(clothes=c, shoes=s, linen=l, books=b), p)
        self.redeem(me, "coffee")
        for i, a in enumerate(("Jabriya", "Mishref", "Fahaheel", "Khaitan", "Jahra")):
            past(person("Sample home", f"5000001{i}", a), 0, dict(clothes=rng.randint(5, 30), shoes=2, linen=1, books=rng.randint(0, 20)), 70)
        day = next(d for d in self.days() if d.weekday() != 4)
        self.book(me, dict(clothes=8, shoes=2, linen=0, books=10), day, "16-19"); self.db.commit(); return me

# ---------------------------------------------------------------- Arabic text
AR = {
"Yadeed": "يديد", "The recycle app for clothes and books": "تطبيق إعادة تدوير الملابس والكتب",
"Old becomes new": "القديم يصير يديد", "Free pickup": "استلام مجاني", "Points per kg": "نقاط لكل كيلو", "Vouchers, gifts": "قسائم وهدايا", "See a sample": "جرّب نموذجاً", "We collect old clothes and books from your door, and you earn points for vouchers and gifts.":
"نستلم الملابس والكتب القديمة من باب بيتك، وتكسب نقاطاً تستبدلها بقسائم وهدايا.",
"Create account": "إنشاء حساب", "Sign in": "تسجيل الدخول", "Team sign in": "دخول فريق العمل",
"Full name": "الاسم الكامل", "Mobile number": "رقم الهاتف", "Password": "كلمة المرور", "Area": "المنطقة", "Choose your area": "اختر منطقتك",
"Invite code (optional)": "رمز الدعوة (اختياري)", "8 characters or more, with a letter and a number": "8 أحرف أو أكثر، مع حرف ورقم",
"I agree that items I hand over belong to Yadeed, which decides their best use, and that Yadeed keeps my address to collect them.":
"أوافق على أن ما أسلّمه يصبح ملكاً لتطبيق يديد الذي يقرر أفضل استخدام له، وأن يحتفظ يديد بعنواني للاستلام.",
"Please tick the box to continue": "يرجى الموافقة للمتابعة", "Show": "إظهار", "Hide": "إخفاء", "Welcome back": "أهلاً بعودتك",
"New here? Create account": "جديد هنا؟ أنشئ حساباً", "Have an account? Sign in": "لديك حساب؟ سجّل الدخول",
"Home": "الرئيسية", "Pickups": "الاستلام", "Recycle": "تدوير", "Rewards": "المكافآت", "Impact": "الأثر",
"Hello, {name}": "مرحباً {name}", "points": "نقطة", "{n} points": "{n} نقطة", "Your shelf is waiting": "رفّك في انتظارك",
"Every load you recycle fills it up": "كل دفعة تدوّرها تملأ الرف", "{kg} kg recycled so far": "دوّرت {kg} كجم حتى الآن",
"Recycle clothes": "تدوير الملابس", "Counted by kg": "تُحسب بالكيلو", "Recycle books": "تدوير الكتب", "Counted by piece": "تُحسب بالعدد",
"Next pickup": "الاستلام القادم", "No pickup booked": "لا يوجد موعد استلام", "Free collection from your door": "استلام مجاني من باب بيتك", "Book a pickup": "احجز موعداً",
"More for you": "المزيد لك", "What we take": "ماذا نستلم", "Book shelf": "رف الكتب", "Invite friends": "ادعُ أصدقاءك", "How it works": "كيف يعمل", "Help": "المساعدة",
"What are you recycling?": "ماذا ستدوّر؟", "A close guess is fine. We weigh everything at your door.": "التقدير يكفي، فنحن نزن كل شيء عند الباب.",
"Clothes": "ملابس", "Shoes and bags": "أحذية وحقائب", "Sheets and towels": "شراشف ومناشف", "Books": "كتب", "kg": "كجم", "pieces": "قطعة",
"{n} points per kg": "{n} نقطة لكل كجم", "{n} points per book": "{n} نقاط لكل كتاب",
"Not sure of the weight?": "لست متأكداً من الوزن؟", "One full supermarket bag is about 3 kg. A big black bag is about 8 kg.": "كيس الجمعية الممتلئ يزن نحو 3 كجم، والكيس الأسود الكبير نحو 8 كجم.",
"+ 1 small bag": "+ كيس صغير", "+ 1 big bag": "+ كيس كبير", "Continue": "متابعة", "About {n} points": "نحو {n} نقطة", "Where do we come?": "أين نأتي؟",
"Block": "القطعة", "Street": "الشارع", "House or building": "المنزل أو العمارة", "Floor or flat (optional)": "الدور أو الشقة (اختياري)",
"How do you want to hand over?": "كيف تفضّل التسليم؟", "Meet the driver": "مقابلة السائق", "Leave at the door": "عند الباب", "Leave with the guard": "عند الحارس",
"Pick a day and time": "اختر اليوم والوقت", "Full": "مكتمل", "9 am - 12 pm": "9 صباحاً - 12 ظهراً", "4 pm - 7 pm": "4 - 7 مساءً", "7 pm - 10 pm": "7 - 10 مساءً",
"Friday mornings are kept free for prayers.": "لا يوجد استلام صباح الجمعة احتراماً لوقت الصلاة.", "Note for the driver (optional)": "ملاحظة للسائق (اختياري)",
"Check and confirm": "راجع وأكّد", "Items": "الأغراض", "Address": "العنوان", "When": "الموعد", "Hand over": "التسليم", "Note": "ملاحظة",
"Estimated points": "النقاط المتوقعة", "Final points follow the weight at your door.": "تُحتسب النقاط النهائية حسب الوزن عند الباب.", "Confirm pickup": "تأكيد الموعد",
"Includes your {n}% level bonus": "تشمل مكافأة مستواك {n}%", "Pickup booked": "تم حجز الموعد", "Write this code on your bags": "اكتب هذا الرمز على الأكياس",
"See my pickup": "عرض الموعد", "Block {b}, Street {s}, {h}": "قطعة {b}، شارع {s}، {h}", "Upcoming": "القادمة", "Past": "السابقة",
"Nothing here yet": "لا يوجد شيء بعد", "Your pickups will show here": "ستظهر مواعيدك هنا",
"Booked": "تم الحجز", "Driver on the way": "السائق في الطريق", "Weighed": "تم الوزن", "Sorted": "تم الفرز", "Cancelled": "ملغي",
"We will message you when the driver sets off": "سنبلغك عند انطلاق السائق", "Please have your bags ready": "يرجى تجهيز الأكياس", "{n} points added": "أضيفت {n} نقطة",
"Our team decides the best use for each load": "فريقنا يقرر أفضل استخدام لكل دفعة", "Where your items went": "أين ذهبت أغراضك",
"Donated or reused": "تبرع أو إعادة استخدام", "Raw material for industry": "مواد خام للصناعة", "Recycled": "أعيد تدويره",
"Change time": "تغيير الموعد", "Cancel pickup": "إلغاء الموعد", "Cancel this pickup?": "إلغاء هذا الموعد؟", "Yes, cancel": "نعم، إلغاء", "Keep it": "إبقاء الموعد",
"Pickup cancelled": "تم إلغاء الموعد", "Time changed": "تم تغيير الموعد", "How was this pickup?": "كيف كانت الخدمة؟", "Thank you for rating": "شكراً لتقييمك", "{n} out of 5": "{n} من 5",
"Vouchers": "قسائم", "Gifts": "هدايا", "My rewards": "مكافآتي", "Your points": "نقاطك", "Points history": "سجل النقاط", "Sample offers, until real partners sign up.": "عروض نموذجية إلى حين التعاقد مع الشركاء.",
"Choose": "اختيار", "{n} more to go": "باقي {n}", "Use {n} points for this?": "استخدام {n} نقطة لهذا؟", "Yes, get it": "نعم، أريده", "Not now": "ليس الآن", "It's yours": "أصبحت لك",
"Valid until {d}": "صالحة حتى {d}", "Used": "مستخدمة", "Expired": "منتهية", "Mark as used": "تم الاستخدام", "Mark this voucher as used?": "هل استخدمت هذه القسيمة؟", "Show this code at the counter": "أظهر هذا الرمز عند الدفع",
"We bring it with your next pickup": "نحضرها مع استلامك القادم", "Delivered": "تم التسليم",
"Pickup {c}": "استلام {c}", "First pickup bonus": "مكافأة أول استلام", "Invite bonus": "مكافأة الدعوة", "Shelf book": "كتاب من الرف", "Your impact": "أثرك",
"recycled in total": "إجمالي ما دوّرته", "books": "كتب", "CO2 avoided (estimate)": "ثاني أكسيد الكربون المتجنَّب (تقديري)", "Last six months, kg": "آخر ستة أشهر، كجم",
"Areas this month": "المناطق هذا الشهر", "you": "أنت", "Badges": "الأوسمة", "First pickup": "أول استلام", "50 kg club": "نادي 50 كجم", "Book hero": "بطل الكتب", "Five pickups": "خمس مرات",
"Get my certificate": "احصل على شهادتي", "Certificate saved": "تم حفظ الشهادة", "Recycle once to unlock your certificate": "دوّر مرة واحدة لتحصل على شهادتك",
"CO2 counts only clothes that were reused: 4 garments per kg (assumed) and 3 kg of CO2 per garment (EuRIC study, Europe).":
"يُحسب الكربون للملابس المعاد استخدامها فقط: 4 قطع لكل كجم (افتراض) و3 كجم لكل قطعة (دراسة EuRIC الأوروبية).",
"Starter": "مبتدئ", "Regular": "منتظم", "Champion": "بطل", "Hero": "أسطورة", "{n} kg to {l}": "باقي {n} كجم إلى مستوى {l}", "Top level reached": "وصلت إلى أعلى مستوى", "+{n}% points on every load": "+{n}% نقاط على كل دفعة",
"Search, for example: abaya": "ابحث، مثلاً: عباية", "Yes, we take it": "نعم، نستلمه", "Sorry, not this": "عذراً، لا نستلمه", "No match. If it is clean and made of fabric or paper, send it.": "لا توجد نتيجة. إن كان نظيفاً ومن القماش أو الورق فأرسله.",
"Shirts, dresses, trousers": "قمصان وفساتين وبناطيل", "Abayas and dishdashas": "عبايات ودشاديش", "Children's clothes": "ملابس أطفال", "Torn or stained clothes, if clean": "ملابس ممزقة أو مبقعة بشرط النظافة",
"School uniforms, cut off the name label": "زي مدرسي، مع إزالة بطاقة الاسم", "Shoes in pairs, bags, belts": "أحذية بالزوج وحقائب وأحزمة", "Bed sheets, towels, curtains": "شراشف ومناشف وستائر", "Novels and children's books": "روايات وقصص أطفال",
"School and university books": "كتب مدرسية وجامعية", "Magazines and notebooks": "مجلات ودفاتر", "Religious books, packed separately": "كتب دينية، في كيس منفصل",
"Wet, mouldy or oily fabric": "أقمشة مبللة أو متعفنة أو زيتية", "Pillows, duvets and mattresses": "مخدات وألحفة ومراتب", "Used underwear and socks": "ملابس داخلية وجوارب مستعملة", "Carpets and rugs": "سجاد", "Papers with bank or ID details": "أوراق فيها بيانات بنكية أو هوية",
"Books looking for a new home. Each costs {n} points and comes with your next pickup.": "كتب تبحث عن بيت جديد. كل كتاب بـ{n} نقاط ويصلك مع استلامك القادم.",
"Arabic": "عربي", "English": "إنجليزي", "Take it": "أريده", "Yours, coming with your next pickup": "لك، يصلك مع استلامك القادم", "The shelf is empty today": "الرف فارغ اليوم",
"You both get {n} points": "لكل منكما {n} نقطة", "Share your code. When a friend finishes their first pickup, you both earn.": "شارك رمزك، وعندما يكمل صديقك أول استلام تكسبان معاً.", "Copy code": "نسخ الرمز", "Code copied": "تم نسخ الرمز",
"Fill a bag": "املأ كيساً", "Clean clothes, shoes, sheets and books. Two bags are better: one for fabric, one for books.": "ملابس وأحذية وشراشف وكتب نظيفة. ويفضّل كيسان: للأقمشة وللكتب.",
"Pick a time": "اختر وقتاً", "Free pickup across Kuwait, evenings too.": "استلام مجاني في أنحاء الكويت، ومساءً أيضاً.", "We weigh it, you earn": "نزنها وتكسب", "Points land in your account at the door.": "تصل النقاط إلى حسابك فوراً عند الباب.",
"We find its best use": "نختار أفضل استخدام", "Good items are donated or reused. The rest becomes raw material for industry or is recycled.": "الجيد يُتبرع به أو يُعاد استخدامه، والباقي يصبح مواد خام للصناعة أو يُعاد تدويره.",
"Choose a treat": "اختر مكافأتك", "Swap points for vouchers or gifts.": "استبدل نقاطك بقسائم أو هدايا.",
"How much are my points worth?": "كم تساوي نقاطي؟", "200 points is about 1 KD in vouchers. 10 kg of clothes earns 200 points.": "كل 200 نقطة تساوي نحو دينار من القسائم، و10 كجم ملابس تمنحك 200 نقطة.",
"Who decides what happens to my items?": "من يقرر مصير أغراضي؟", "The Yadeed team, after sorting. You can see the result in each pickup.": "فريق يديد بعد الفرز، وتظهر النتيجة في تفاصيل كل استلام.",
"Can I get an item back?": "هل يمكنني استرجاع غرض؟", "Please check pockets and pages first. After collection we cannot promise to find an item.": "يرجى تفقد الجيوب والصفحات أولاً، فلا نضمن العثور على غرض بعد الاستلام.",
"Is pickup free?": "هل الاستلام مجاني؟", "Yes, from 3 kg or 6 books.": "نعم، ابتداءً من 3 كجم أو 6 كتب.",
"Messages": "الرسائل", "Welcome to Yadeed. Your first pickup earns {n} bonus points.": "أهلاً بك في يديد. أول استلام يمنحك {n} نقطة إضافية.", "Your pickup is booked.": "تم حجز موعدك.", "Your driver is on the way.": "السائق في الطريق إليك.",
"We weighed your items. {n} points added.": "وزنّا أغراضك وأضفنا {n} نقطة.", "Your items are sorted. See where they went.": "تم فرز أغراضك. شاهد أين ذهبت.", "A friend joined with your code. {n} points added.": "انضم صديق برمزك. أضيفت {n} نقطة.",
"My account": "حسابي", "My details": "بياناتي", "Save": "حفظ", "Saved": "تم الحفظ", "Change password": "تغيير كلمة المرور", "Current password": "كلمة المرور الحالية", "New password": "كلمة المرور الجديدة", "Password changed": "تم تغيير كلمة المرور",
"Sign out": "تسجيل الخروج", "Delete my account": "حذف حسابي", "Delete your account?": "حذف حسابك؟", "This removes your details, points, vouchers and history. It cannot be undone.": "سيُحذف كل من بياناتك ونقاطك وقسائمك وسجلك نهائياً.", "Yes, delete": "نعم، احذف", "Keep my account": "إبقاء الحساب", "Account deleted": "تم حذف الحساب",
"Team console": "لوحة الفريق", "Choose a team PIN": "اختر رمزاً للفريق", "Enter the team PIN": "أدخل رمز الفريق", "4 to 8 digits. You will use it from now on.": "من 4 إلى 8 أرقام، وستستخدمه من الآن.", "PIN": "الرمز", "Open console": "فتح اللوحة",
"To collect": "للاستلام", "To sort": "للفرز", "Done": "مكتمل", "waiting": "بالانتظار", "kg this month": "كجم هذا الشهر", "average rating": "متوسط التقييم",
"Start trip": "بدء الرحلة", "Weigh items": "وزن الأغراض", "Sort load": "فرز الدفعة", "Bring:": "أحضر:", "All clear": "لا يوجد عمل", "No pickups in this list": "لا توجد مواعيد في هذه القائمة",
"Enter the real weight": "أدخل الوزن الفعلي", "This adds points to the home straight away.": "تُضاف النقاط إلى حساب المنزل فوراً.", "Save and add points": "حفظ وإضافة النقاط", "Where does this load go?": "أين تذهب هذه الدفعة؟",
"The rest goes to recycling": "الباقي لإعادة التدوير", "Save decision": "حفظ القرار", "Load sorted": "تم فرز الدفعة", "Trip started": "بدأت الرحلة", "Settings and reports": "الإعدادات والتقارير",
"Points for each kg or book": "النقاط لكل كيلو أو كتاب", "Export all pickups (CSV)": "تصدير كل المواعيد (CSV)", "{n} pickups exported": "تم تصدير {n} موعد", "Add a book to the shelf": "إضافة كتاب إلى الرف", "Book title": "عنوان الكتاب", "Add": "إضافة", "Book added": "تمت إضافة الكتاب", "Leave console": "الخروج من اللوحة",
"Certificate of recycling": "شهادة إعادة تدوير", "This certifies that": "يشهد تطبيق يديد بأن", "has recycled {kg} kg of clothes and books": "أعاد تدوير {kg} كجم من الملابس والكتب", "Back": "رجوع", "Language": "اللغة", "Something went wrong. Please try again": "حدث خطأ. يرجى المحاولة مرة أخرى",
"Less": "أقل", "More": "أكثر", "Ready": "جاهز",
# rule messages
"Please enter your name": "يرجى إدخال اسمك", "Enter an 8-digit Kuwait mobile number": "أدخل رقم هاتف كويتي من 8 أرقام", "Use at least 8 characters with a letter and a number": "استخدم 8 أحرف على الأقل مع حرف ورقم",
"Please choose your area": "يرجى اختيار منطقتك", "This number already has an account. Please sign in": "هذا الرقم مسجل. يرجى تسجيل الدخول", "That invite code was not found": "رمز الدعوة غير موجود", "The number or password is not right": "الرقم أو كلمة المرور غير صحيحة",
"Too many tries. Please wait one minute": "محاولات كثيرة. يرجى الانتظار دقيقة", "Your current password is not right": "كلمة المرور الحالية غير صحيحة", "A driver is on the way. You can delete your account after the pickup": "السائق في الطريق. يمكنك حذف حسابك بعد الاستلام",
"A pickup needs at least 3 kg, or 6 books": "الحد الأدنى للاستلام 3 كجم أو 6 كتب", "Please complete your address": "يرجى إكمال العنوان", "That time is no longer free. Please pick another": "هذا الوقت لم يعد متاحاً. اختر وقتاً آخر", "This pickup has already moved on": "تغيّرت حالة هذا الموعد",
"Enter what was collected": "أدخل ما تم استلامه", "The shares cannot pass 100%": "لا يمكن أن يتجاوز المجموع 100%", "Use a PIN of 4 to 8 digits": "استخدم رمزاً من 4 إلى 8 أرقام", "That PIN is not right": "الرمز غير صحيح",
"You need more points for this one": "تحتاج إلى نقاط أكثر", "Someone has just taken this book": "سبقك شخص إلى هذا الكتاب",
}
MONTHS_AR = "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر".split()
DAYS_AR = "الاثنين الثلاثاء الأربعاء الخميس الجمعة السبت الأحد".split()
LANG = "en"
def rtl(): return LANG == "ar"
def t(s, /, **k):
    s = AR.get(s, s) if LANG == "ar" else s
    return s.format(**k) if k else s
def pick(en, ar): return ar if rtl() else en
def ltr(s): return "\u2066" + str(s) + "\u2069"          # keeps codes and numbers readable inside Arabic
def num(x): return f"{x:,.1f}".rstrip("0").rstrip(".") if isinstance(x, float) else f"{x:,}"
def day_text(d, short=False):
    if isinstance(d, str): d = date.fromisoformat(d[:10])
    if rtl(): return f"{'' if short else DAYS_AR[d.weekday()] + ' '}{d.day} {MONTHS_AR[d.month - 1]}"
    return f"{'' if short else d.strftime('%A') + ' '}{d.day} {d.strftime('%B' if not short else '%b')}"
def slot_text(s): return t({"09-12": "9 am - 12 pm", "16-19": "4 pm - 7 pm", "19-22": "7 pm - 10 pm"}[s])
def area_text(a): return pick(a, AREA_AR.get(a, a))

# ---------------------------------------------------------------- screen toolkit
from PyQt6.QtCore import Qt, QByteArray, QEasingCurve, QMarginsF, QPointF, QPropertyAnimation, QRectF, QSize, QTimer, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPageLayout, QPageSize, QPainter, QPainterPath, QPdfWriter, QPen, QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGraphicsOpacityEffect, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QPushButton, QScrollArea, QSizePolicy, QSlider, QVBoxLayout, QWidget)

# Colour sets. Change COLOURS to "sunrise", "pomegranate" or "cobalt" to repaint the whole app.
COLOURS = os.environ.get("YADEED_COLOURS", "sunrise")
PALETTES = {  # main, deep, deeper, back, mid, alt, alt2, soft, hot, sun, sun hover, ink, grey, line, tint
    "sunrise": "#0B5D57 #07443F #052F2C #094D48 #3C8A82 #8FCFC3 #FF9E7F #FFDCC8 #FF6A45 #FFC247 #FFB41F #0F2B29 #4F6966 #D9E6E3 #EAF4F2",
    "pomegranate": "#8C1D4B #691337 #4A0C26 #7A1740 #B4557D #E9A0BD #FF9C74 #FFD9DF #FF7440 #FFCB52 #FFBC24 #2E0F1D #74566A #EEDDE5 #FBF0F4",
    "cobalt": "#2440D8 #182C9C #101F78 #1C34B8 #4A62E8 #8FA2FF #FF8FA8 #FFC9D6 #FF5436 #FFC53D #FFB40F #12183A #5B6180 #DFE3F3 #EEF1FF"}
MAIN, DEEP, DEEPER, BACK, MID, ALT, ALT2, SOFT, HOT, SUN, SUN2, INK, GREY, LINE, TINT = PALETTES.get(COLOURS, PALETTES["sunrise"]).split(); WHITE = "#FFFFFF"
FONT = "Alexandria"

QSS = f"""
* {{ font-family:'{FONT}','Segoe UI','Arial'; color:{INK}; font-size:14px; outline:0; }}
QMainWindow, #outer {{ background:{DEEP}; }} #phone, #page, #scroll, #body {{ background:{WHITE}; }} QScrollArea {{ border:0; }}
QScrollBar:vertical {{ width:8px; background:transparent; }} QScrollBar::handle:vertical {{ background:{LINE}; border-radius:4px; min-height:40px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height:0; }} QScrollBar::add-page, QScrollBar::sub-page {{ background:transparent; }}
QPushButton {{ border:2px solid transparent; border-radius:16px; padding:0 18px; min-height:48px; font-weight:700; font-size:15px; }}
QPushButton[kind=primary] {{ background:{MAIN}; color:white; }} QPushButton[kind=primary]:hover {{ background:{DEEP}; }}
QPushButton[kind=primary]:disabled {{ background:{LINE}; color:{GREY}; }}
QPushButton[kind=soft] {{ background:{TINT}; color:{MAIN}; }} QPushButton[kind=soft]:hover {{ background:{LINE}; }}
QPushButton[kind=sun] {{ background:{SUN}; }} QPushButton[kind=sun]:hover {{ background:{SUN2}; }}
QPushButton[kind=light] {{ background:white; color:{MAIN}; }} QPushButton[kind=light]:hover {{ background:{TINT}; }}
QPushButton[kind=onblue] {{ background:{DEEP}; color:white; }} QPushButton[kind=onblue]:hover {{ background:{DEEPER}; }}
QPushButton[kind=text] {{ background:transparent; color:{MAIN}; min-height:40px; }} QPushButton[kind=text]:hover {{ background:{TINT}; }}
QPushButton[kind=danger] {{ background:transparent; color:#C2280C; }} QPushButton[kind=danger]:hover {{ background:#FFECE8; }}
QPushButton[kind=ghostwhite] {{ background:transparent; color:white; min-height:40px; }} QPushButton[kind=ghostwhite]:hover {{ background:{DEEP}; }}
QPushButton[kind=icon] {{ background:{TINT}; border-radius:22px; padding:0; min-width:40px; max-width:40px; min-height:40px; max-height:40px; }}
QPushButton[kind=icon]:hover {{ background:{LINE}; }} QPushButton[kind=icon]:disabled {{ background:{TINT}; }}
QPushButton[kind=chip] {{ background:{TINT}; color:{INK}; font-weight:400; padding:0 14px; min-height:42px; font-size:14px; }}
QPushButton[kind=chip]:checked {{ background:{MAIN}; color:white; font-weight:700; }} QPushButton[kind=chip]:disabled {{ color:{GREY}; background:{TINT}; }}
QPushButton:focus {{ border-color:{SUN}; }} QPushButton[kind=sun]:focus {{ border-color:{INK}; }}
QLineEdit, QComboBox {{ background:white; border:2px solid {LINE}; border-radius:14px; min-height:46px; padding:0 14px; font-size:16px; }}
QLineEdit:focus, QComboBox:focus {{ border-color:{MAIN}; }}
QComboBox::drop-down {{ border:0; width:36px; }} QComboBox QAbstractItemView {{ background:white; border:1px solid {LINE}; selection-background-color:{TINT}; selection-color:{INK}; padding:6px; }}
QCheckBox {{ spacing:10px; }} QCheckBox::indicator {{ width:24px; height:24px; border:2px solid {GREY}; border-radius:8px; background:white; }}
QCheckBox::indicator:checked {{ background:{MAIN}; border-color:{MAIN}; }} QCheckBox:focus::indicator {{ border-color:{SUN}; }}
QSlider::groove:horizontal {{ height:8px; background:{LINE}; border-radius:4px; }}
QSlider::handle:horizontal {{ width:28px; height:28px; margin:-10px 0; border-radius:14px; background:{MAIN}; }}
#card {{ background:white; border:2px solid {LINE}; border-radius:20px; }} #card[tone=tint] {{ background:{TINT}; border-color:{TINT}; }}
#card[tone=pink] {{ background:{SOFT}; border-color:{SOFT}; }} #card[tone=sun] {{ background:{SUN}; border-color:{SUN}; }} #card[tone=blue] {{ background:{MAIN}; border-color:{MAIN}; }}
#card[click=yes]:hover, #card[click=yes]:focus {{ border-color:{MAIN}; }}
#nav {{ background:white; border-top:2px solid {LINE}; }} #foot {{ background:white; border-top:2px solid {LINE}; }}
QDialog {{ background:white; }}
"""

_pix = {}
def pix(name, color=INK, size=24, flip=False):
    key = (name, color, size, flip)
    if key not in _pix:
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>'
        p = QPixmap(size * 3, size * 3); p.fill(Qt.GlobalColor.transparent)
        g = QPainter(p); QSvgRenderer(QByteArray(svg.encode())).render(g); g.end()
        if flip: p = QPixmap.fromImage(p.toImage().mirrored(True, False))
        p.setDevicePixelRatio(3); _pix[key] = p
    return _pix[key]

def label(text, size=14, bold=False, color=INK, wrap=True, center=False):
    room = "padding:3px 0 5px 0;" if rtl() else ""        # Arabic marks and dots need more height
    l = QLabel(str(text)); l.setWordWrap(wrap); l.setTextFormat(Qt.TextFormat.PlainText)
    l.setStyleSheet(f"font-size:{size}px; font-weight:{700 if bold else 400}; color:{color}; background:transparent; {room}")
    if center: l.setAlignment(Qt.AlignmentFlag.AlignCenter)
    elif rtl(): l.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignVCenter)
    return l
def ico(name, color=INK, size=24, flip=False):
    l = QLabel(); l.setPixmap(pix(name, color, size, flip)); l.setFixedSize(size, size); l.setStyleSheet("background:transparent"); return l
def disc(name, bg=TINT, fg=MAIN, d=48):
    l = QLabel(); l.setPixmap(pix(name, fg, d // 2)); l.setFixedSize(d, d); l.setAlignment(Qt.AlignmentFlag.AlignCenter)
    l.setStyleSheet(f"background:{bg}; border-radius:{d // 2}px"); return l
def button(text, fn, kind="primary", icon=None, name=None):
    b = QPushButton("  " + text if icon and text else text); b.setProperty("kind", kind); b.setCursor(Qt.CursorShape.PointingHandCursor); b.clicked.connect(lambda *_: fn())
    if icon:
        fg = {"primary": WHITE, "onblue": WHITE, "sun": INK, "danger": "#C2280C"}.get(kind, MAIN)
        b.setIcon(QIcon(pix(icon, fg, 20, icon.startswith("chevron") and rtl()))); b.setIconSize(QSize(20, 20))
    if name: b.setAccessibleName(name); b.setToolTip(name)
    b.setObjectName("b_" + (name or text)); return b
def iconbtn(icon, fn, name): b = button("", fn, "icon", icon, name); return b
def row(*ws, gap=12, margins=(0, 0, 0, 0)):
    h = QHBoxLayout(); h.setSpacing(gap); h.setContentsMargins(*margins); fill(h, ws); return h
def col(*ws, gap=4, margins=(0, 0, 0, 0)):
    v = QVBoxLayout(); v.setSpacing(gap); v.setContentsMargins(*margins); fill(v, ws); return v
def fill(lay, ws):
    for w in ws:
        s = 0
        if isinstance(w, tuple): w, s = w
        if w is None: lay.addStretch(1)
        elif isinstance(w, (QHBoxLayout, QVBoxLayout, QGridLayout)): lay.addLayout(w, s)
        else: lay.addWidget(w, s)

class Card(QFrame):
    clicked = pyqtSignal()
    def __init__(self, *ws, tone="", click=None, gap=8, pad=16, name=""):
        super().__init__(); self.setObjectName("card"); self.setProperty("tone", tone); self.box = col(*ws, gap=gap, margins=(pad, pad, pad, pad)); self.setLayout(self.box)
        self.on = click
        if click:
            self.setProperty("click", "yes"); self.setCursor(Qt.CursorShape.PointingHandCursor); self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.clicked.connect(click); self.setAccessibleName(name)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
    def mouseReleaseEvent(self, e):
        if self.on and e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()): self.clicked.emit()
    def keyPressEvent(self, e):
        if self.on and e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space): self.clicked.emit()
        else: super().keyPressEvent(e)

class Combo(QComboBox):
    def paintEvent(self, e):
        super().paintEvent(e); g = QPainter(self); g.setRenderHint(QPainter.RenderHint.Antialiasing); g.setPen(QPen(QColor(MAIN), 2.4, cap=Qt.PenCapStyle.RoundCap))
        x, y = (24 if rtl() else self.width() - 24), self.height() / 2; g.drawLine(QPointF(x - 5, y - 2.5), QPointF(x, y + 2.5)); g.drawLine(QPointF(x, y + 2.5), QPointF(x + 5, y - 2.5))
    def wheelEvent(self, e): e.ignore()          # scrolling the page must not change the area

class Stepper(QWidget):
    changed = pyqtSignal()
    def __init__(self, value=0, step=1, unit="", top=999, name=""):
        super().__init__(); self.v, self.step, self.unit, self.top = value, step, unit, top
        self.minus = iconbtn("minus", lambda: self.add(-step), t("Less")); self.plus = iconbtn("plus", lambda: self.add(step), t("More"))
        self.lab = label("", 17, True, wrap=False, center=True); self.lab.setMinimumWidth(62); self.setAccessibleName(name)
        self.setLayout(row(self.minus, self.lab, self.plus, gap=4)); self.show_()
        for b in (self.minus, self.plus): b.setAutoRepeat(True); b.setAutoRepeatDelay(450); b.setAutoRepeatInterval(90)
    def add(self, d): self.set(self.v + d)
    def set(self, v): self.v = max(0, min(self.top, v)); self.show_(); self.changed.emit()
    def show_(self): self.lab.setText(f"{num(self.v)} {self.unit}".strip()); self.minus.setEnabled(self.v > 0); self.plus.setEnabled(self.v < self.top)

class Shelf(QWidget):
    """The picture of the app: a shelf that fills with folded clothes and book spines as a home recycles."""
    def __init__(self, clothes=0, books=0, h=230, bag=False):
        super().__init__(); self.c, self.b, self.bag = clothes, books, bag; self.setFixedHeight(h); self.setAccessibleName(t("The recycle app for clothes and books"))
    def paintEvent(self, _):
        g = QPainter(self); g.setRenderHint(QPainter.RenderHint.Antialiasing)
        if rtl(): g.translate(self.width(), 0); g.scale(-1, 1)
        W, H = self.width(), self.height(); g.fillRect(self.rect(), QColor(MAIN)); g.setPen(Qt.PenStyle.NoPen)
        rng = random.Random(7); cols = [SOFT, HOT, SUN, WHITE, ALT, ALT2]
        y1, y2 = H * .47, H * .92; x0, x1 = 24, W - 24
        g.setBrush(QColor(BACK)); g.drawRoundedRect(QRectF(x0, 8, x1 - x0, y2 - 4), 14, 14)
        # empty places, drawn as quiet outlines
        def cloth(x, y, w, c, ghost=False):
            r = QRectF(x, y - 15, w, 14)
            if ghost: g.setBrush(Qt.BrushStyle.NoBrush); g.setPen(QPen(QColor(MID), 1.6, Qt.PenStyle.DashLine)); g.drawRoundedRect(r, 6, 6); g.setPen(Qt.PenStyle.NoPen); return
            q = QColor(c); g.setBrush(q); g.drawRoundedRect(r, 7, 7)
            p = QPainterPath(); p.addRoundedRect(r, 7, 7); g.save(); g.setClipPath(p)
            g.setBrush(q.darker(116)); g.drawRect(QRectF(x, y - 5, w, 5)); g.setBrush(q.lighter(112)); g.drawRect(QRectF(x, y - 15, w, 3)); g.restore()
            g.setPen(QPen(q.darker(135), 1.4)); g.drawLine(QPointF(x + 9, y - 8), QPointF(x + w * .62, y - 8)); g.setPen(Qt.PenStyle.NoPen)
        def book(x, y, w, h, c, ghost=False):
            r = QRectF(x, y - h, w - 2, h)
            if ghost: g.setBrush(Qt.BrushStyle.NoBrush); g.setPen(QPen(QColor(MID), 1.6, Qt.PenStyle.DashLine)); g.drawRoundedRect(r, 2, 2); g.setPen(Qt.PenStyle.NoPen); return
            q = QColor(c); g.setBrush(q); g.drawRoundedRect(r, 2.5, 2.5); g.setBrush(q.darker(118)); g.drawRect(QRectF(x + w - 5, y - h + 2, 3, h - 2))
            d = QColor(INK if q.lightness() > 170 else WHITE); g.setBrush(d); g.drawRect(QRectF(x + 3, y - h + 8, w - 10, 2.5)); g.drawRect(QRectF(x + 3, y - 12, w - 10, 2.5))
        # top shelf: clothes
        w = 74.0; gap = 14; n = max(3, int((x1 - x0 - 24 - (88 if self.bag else 0)) // (w + gap))); left = x0 + 14; i = 0
        for s in range(n):
            tall = 5 - (s % 3 == 1)
            for k in range(tall):
                cloth(left + s * (w + gap) + (k % 2) * 2, y1 - k * 16, w - (k % 2) * 4, cols[(s * 2 + k) % 6], i >= self.c); i += 1
        if self.bag:
            bx, bw, bh = x1 - 90, 74, 62; g.setBrush(Qt.BrushStyle.NoBrush); g.setPen(QPen(QColor(SUN).darker(112), 5)); g.drawArc(QRectF(bx + 20, y1 - bh - 20, 34, 44), 0, 180 * 16)
            g.setPen(Qt.PenStyle.NoPen); g.setBrush(QColor(SUN)); g.drawRoundedRect(QRectF(bx, y1 - bh, bw, bh), 6, 6); g.setBrush(QColor(SUN).darker(112)); g.drawRect(QRectF(bx + bw - 10, y1 - bh + 3, 7, bh - 3))
            g.save(); g.translate(bx + bw / 2 - 4, y1 - bh / 2 + 2)
            if rtl(): g.scale(-1, 1)
            f = QFont(FONT); f.setPixelSize(19); f.setBold(True); g.setFont(f); g.setPen(QColor(INK)); g.drawText(QRectF(-34, -16, 68, 32), Qt.AlignmentFlag.AlignCenter, pick("yadeed", "رف")); g.restore(); g.setPen(Qt.PenStyle.NoPen)
        # lower shelf: books
        x, i = left, 0
        while x < x1 - 36:
            bw = rng.choice((15, 18, 21, 25)); bh = rng.uniform(.62, .95) * (y2 - y1 - 26); book(x, y2, bw, bh, cols[rng.randrange(6)], i >= self.b); x += bw; i += 1
        for y in (y1, y2):
            g.setBrush(QColor(WHITE)); g.drawRoundedRect(QRectF(x0 - 8, y, x1 - x0 + 16, 9), 3, 3); g.setBrush(QColor(DEEP)); g.drawRect(QRectF(x0, y + 9, x1 - x0, 4))

def draw_cloth(g, x, y, w, c, h=15):
    """One folded garment, resting on y."""
    q = QColor(c); r = QRectF(x, y - h, w, h - 1); p = QPainterPath(); p.addRoundedRect(r, h * .48, h * .48); g.setPen(Qt.PenStyle.NoPen); g.fillPath(p, q)
    g.save(); g.setClipPath(p, Qt.ClipOperation.IntersectClip); g.fillRect(QRectF(x, y - h * .34, w, h * .34), q.darker(114)); g.fillRect(QRectF(x, y - h, w, h * .2), q.lighter(110)); g.restore()
    g.setPen(QPen(q.darker(135), 1.4)); g.drawLine(QPointF(x + 9, y - h * .52), QPointF(x + w * .62, y - h * .52)); g.setPen(Qt.PenStyle.NoPen)
def draw_book(g, x, y, w, h, c, tilt=0):
    """One book standing on y; tilt leans it on its neighbour."""
    g.save(); g.translate(x + (w if tilt > 0 else 0), y); g.rotate(tilt); g.translate(-(w if tilt > 0 else 0), 0); q = QColor(c); g.setPen(Qt.PenStyle.NoPen); g.setBrush(q); g.drawRoundedRect(QRectF(0, -h, w - 2, h), 3, 3)
    g.fillRect(QRectF(w - 6, -h + 2, 4, h - 2), q.darker(116)); d = QColor(INK if q.lightness() > 150 else WHITE); g.fillRect(QRectF(4, -h + 10, w - 13, 3), d); g.fillRect(QRectF(4, -h + 16, w - 13, 1.5), d); g.fillRect(QRectF(4, -14, w - 13, 3), d); g.restore()
def poly(g, c, *pts):
    p = QPainterPath(QPointF(*pts[0])); [p.lineTo(QPointF(*k)) for k in pts[1:]]; p.closeSubpath(); g.fillPath(p, QColor(c))

def draw_mark(g, s, arms=(HOT, SUN), stem=WHITE):
    """The logo: a Y made from an open book that is also a shirt collar."""
    k = s / 100; g.save(); g.scale(k, k); g.setRenderHint(QPainter.RenderHint.Antialiasing)
    poly(g, arms[0], (8, 14), (34, 8), (50, 40), (50, 66), (40, 62)); poly(g, arms[1], (92, 14), (66, 8), (50, 40), (50, 66), (60, 62)); poly(g, stem, (40, 62), (50, 66), (60, 62), (60, 92), (50, 96), (40, 92)); g.restore()
def mark(size, **k):
    p = QPixmap(size * 3, size * 3); p.fill(Qt.GlobalColor.transparent); g = QPainter(p); draw_mark(g, size * 3, **k); g.end(); p.setDevicePixelRatio(3); l = QLabel(); l.setPixmap(p); l.setFixedSize(size, size); l.setStyleSheet("background:transparent"); l.setAccessibleName(t("Yadeed")); return l
def app_icon():
    p = QPixmap(256, 256); p.fill(Qt.GlobalColor.transparent); g = QPainter(p); g.setRenderHint(QPainter.RenderHint.Antialiasing); g.setPen(Qt.PenStyle.NoPen); g.setBrush(QColor(MAIN)); g.drawRoundedRect(QRectF(0, 0, 256, 256), 58, 58); g.translate(46, 44); draw_mark(g, 164); g.end(); return QIcon(p)

class LoopArt(QWidget):
    """First-page picture: a bag of clothes and books inside a big recycling loop.
    Everything drops into place once when the page opens."""
    def __init__(self, h=356):
        super().__init__(); self.setFixedHeight(h); self.k = 1.0; self.setAccessibleName(t("The recycle app for clothes and books"))
        self.a = QVariantAnimation(self); self.a.setDuration(1500); self.a.setStartValue(0.0); self.a.setEndValue(1.0); self.a.valueChanged.connect(self.step)
    def step(self, v): self.k = float(v); self.update()
    def play(self): self.a.start()
    def drop(self, i, n=9):
        x = max(0.0, min(1.0, (self.k * (n + 4) - i) / 5)); return -(1 - QEasingCurve(QEasingCurve.Type.OutBounce).valueForProgress(x)) * 260
    def paintEvent(self, _):
        g = QPainter(self); g.setRenderHint(QPainter.RenderHint.Antialiasing); W, H = self.width(), self.height(); g.fillRect(self.rect(), QColor(MAIN)); g.setPen(Qt.PenStyle.NoPen); cx, fl = W / 2, H - 82.0
        # the recycling loop: two arrows chasing each other around a pale disc
        cy, R_ = fl - 124, 104.0; turn = -110 * (1 - QEasingCurve(QEasingCurve.Type.OutCubic).valueForProgress(min(1.0, self.k * 1.3)))
        g.setBrush(QColor(BACK)); g.drawEllipse(QPointF(cx, cy), R_ + 46, R_ + 46); g.setBrush(QColor(SOFT)); g.drawEllipse(QPointF(cx, cy), R_ - 22, R_ - 22)
        for a, span, c in ((-97, 92, HOT), (-8, 68, SUN)):
            g.save(); g.translate(cx, cy); g.rotate(turn + a); g.setBrush(Qt.BrushStyle.NoBrush); g.setPen(QPen(QColor(c), 19, cap=Qt.PenCapStyle.FlatCap)); g.drawArc(QRectF(-R_, -R_, 2 * R_, 2 * R_), 0, span * 16)
            g.setPen(Qt.PenStyle.NoPen); poly(g, c, (R_ - 25, -2), (R_ + 25, -2), (R_, 30)); g.restore()
        def star(x, y, r, c):
            p = QPainterPath(QPointF(x, y - r)); [p.quadTo(QPointF(x, y), QPointF(*q)) for q in ((x + r, y), (x, y + r), (x - r, y), (x, y - r))]; g.fillPath(p, QColor(c))
        if self.k > .8:
            for x, y, r, c in ((-164, -70, 13, SUN), (-142, -98, 6, WHITE), (160, -84, 15, WHITE), (180, -50, 7, HOT)): star(cx + x, cy + y, r, c)
        g.fillRect(QRectF(0, fl, W, 90), QColor(DEEP)); g.fillRect(QRectF(0, fl, W, 13), QColor(WHITE))
        # left: folded clothes. right: books
        lx, y0 = cx - 196, fl
        for i, (c, dx) in enumerate(((HOT, 0), (WHITE, 4), (ALT, 1), (SUN, 5), (SOFT, 2))): draw_cloth(g, lx + dx, y0 - i * 17 + self.drop(i), 88 - dx, c, 18)
        bx = cx + 104
        for i, (w, h, c, a) in enumerate(((22, 84, SUN, 0), (18, 70, WHITE, 0), (25, 92, HOT, 0), (20, 76, ALT, -9))): draw_book(g, bx + (0, 22, 40, 70)[i], y0 + self.drop(i + 2), w, h, c, a)
        # the bag
        d = self.drop(5); bw, bh = 118.0, 96.0; x, y = cx - bw / 2, y0 + d; g.setBrush(Qt.BrushStyle.NoBrush); g.setPen(QPen(QColor(INK), 6, cap=Qt.PenCapStyle.RoundCap)); g.drawArc(QRectF(cx - 27, y - bh - 40, 54, 78), 0, 180 * 16); g.setPen(Qt.PenStyle.NoPen)
        draw_book(g, x + 12, y - 58 , 18, 58, MAIN, -6); draw_book(g, x + 84, y - 58, 20, 52, SUN, 7); draw_cloth(g, x + 28, y - bh + 6, 58, WHITE, 17); draw_cloth(g, x + 32, y - bh - 9, 50, HOT, 16)
        p = QPainterPath(QPointF(x, y - bh)); p.lineTo(x + bw, y - bh); p.lineTo(x + bw - 7, y); p.lineTo(x + 7, y); p.closeSubpath(); g.fillPath(p, QColor(MAIN)); poly(g, DEEP, (x + bw - 18, y - bh), (x + bw, y - bh), (x + bw - 7, y), (x + bw - 19, y)); g.fillRect(QRectF(x, y - bh, bw, 6), QColor(MID))
        f = QFont(FONT); f.setPixelSize(27 if rtl() else 23); f.setBold(True); g.setFont(f); g.setPen(QColor(WHITE)); g.drawText(QRectF(x, y - bh + 14, bw - 12, bh - 24), Qt.AlignmentFlag.AlignCenter, "يديد" if rtl() else "yadeed"); g.setPen(Qt.PenStyle.NoPen)
        # the white sheet below starts here, with round corners
        g.setBrush(QColor(WHITE)); g.drawRoundedRect(QRectF(0, H - 30, W, 80), 30, 30)

class Barcode(QWidget):
    """Real Code 39, so any shop or warehouse scanner can read it."""
    T = dict(zip("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-. *", """000110100 100100001 001100001 101100000 000110001 100110000 001110000 000100101 100100100 001100100
      100001001 001001001 101001000 000011001 100011000 001011000 000001101 100001100 001001100 000011100 100000011 001000011 101000010 000010011 100010010 001010010
      000000111 100000110 001000110 000010110 110000001 011000001 111000000 010010001 110010000 011010000 010000101 110000100 011000100 010010100""".split()))
    def __init__(self, code): super().__init__(); self.code = code; self.setFixedHeight(64); self.setMinimumWidth(200); self.setAccessibleName(code)
    def paintEvent(self, _):
        g = QPainter(self); g.fillRect(self.rect(), QColor(WHITE)); s = "*" + self.code + "*"; units = len(s) * 16 - 1 + 20
        dpr = self.devicePixelRatioF(); u = max(1, int(self.width() * dpr / units)) / dpr; x = (self.width() - (units - 20) * u) / 2
        for ch in s:
            for i, wide in enumerate(self.T[ch]):
                w = u * (3 if wide == "1" else 1)
                if i % 2 == 0: g.fillRect(QRectF(x, 4, w, self.height() - 8), QColor("#000"))
                x += w
            x += u

class Bars(QWidget):
    def __init__(self, data): super().__init__(); self.d = data; self.setFixedHeight(170)
    def paintEvent(self, _):
        g = QPainter(self); g.setRenderHint(QPainter.RenderHint.Antialiasing); n = len(self.d); w = self.width() / n; top = max([v for _, v in self.d] + [1]); H = self.height() - 28
        f = QFont(FONT); f.setPixelSize(13)
        for i, (k, v) in enumerate(self.d):
            j = n - 1 - i if rtl() else i; h = (H - 26) * v / top; x = j * w + 6
            g.setPen(Qt.PenStyle.NoPen); g.setBrush(QColor(HOT if i == n - 1 else MAIN)); g.drawRoundedRect(QRectF(x, H - max(h, 3), w - 12, max(h, 3)), 6, 6)
            g.setPen(QColor(INK)); f.setBold(True); g.setFont(f); g.drawText(QRectF(x - 6, H - h - 24, w, 20), Qt.AlignmentFlag.AlignCenter, num(round(v, 1)) if v else "")
            m = int(k[5:]); f.setBold(False); f.setPixelSize(11 if rtl() else 13); g.setFont(f); g.setPen(QColor(GREY)); g.drawText(QRectF(x - 6, H + 4, w, 22), Qt.AlignmentFlag.AlignCenter, pick(date(2000, m, 1).strftime("%b"), MONTHS_AR[m - 1])); f.setPixelSize(13)

class Split(QWidget):
    """One bar divided into parts: [(share, colour)]"""
    def __init__(self, parts, h=16): super().__init__(); self.p = parts; self.setFixedHeight(h)
    def paintEvent(self, _):
        g = QPainter(self); g.setRenderHint(QPainter.RenderHint.Antialiasing); r = QRectF(self.rect()); c = QPainterPath(); c.addRoundedRect(r, r.height() / 2, r.height() / 2); g.setClipPath(c)
        g.fillRect(r, QColor(LINE)); tot = sum(p[0] for p in self.p) or 1; x = 0
        for v, color in self.p:
            w = r.width() * v / tot; g.fillRect(QRectF(r.width() - x - w if rtl() else x, 0, w + .5, r.height()), QColor(color)); x += w

class Dot(QWidget):
    def __init__(self, done, first, last, now): super().__init__(); self.a = done, first, last, now; self.setFixedWidth(28); self.setMinimumHeight(56)
    def paintEvent(self, _):
        done, first, last, now = self.a; g = QPainter(self); g.setRenderHint(QPainter.RenderHint.Antialiasing); c = QColor(MAIN if done else LINE); g.setPen(QPen(c, 3))
        if not first: g.drawLine(14, 0, 14, 12)
        if not last: g.setPen(QPen(QColor(MAIN if done and not now else LINE), 3)); g.drawLine(14, 12, 14, self.height())
        g.setPen(Qt.PenStyle.NoPen); g.setBrush(QColor(SUN) if now else c); g.drawEllipse(QPointF(14, 14), 10, 10)
        if done: g.drawPixmap(QRectF(7, 7, 14, 14), pix("check", INK if now else WHITE, 14), QRectF(0, 0, 42, 42))

def make_certificate(path, name, kg):
    w = QPdfWriter(str(path)); w.setPageSize(QPageSize(QPageSize.PageSizeId.A4)); w.setPageOrientation(QPageLayout.Orientation.Landscape); w.setPageMargins(QMarginsF(0, 0, 0, 0)); w.setResolution(150); w.setTitle(t("Certificate of recycling"))
    g = QPainter(w); g.setRenderHint(QPainter.RenderHint.Antialiasing); W, H = w.width(), w.height(); g.fillRect(0, 0, W, H, QColor(MAIN))
    if rtl(): g.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    def line(s, y, px, color=WHITE, bold=True):
        f = QFont(FONT); f.setBold(bold); f.setPixelSize(px)
        g.setFont(f)
        while g.fontMetrics().horizontalAdvance(s) > W * .86 and px > 20: px -= 4; f.setPixelSize(px); g.setFont(f)
        g.setPen(QColor(color)); g.drawText(QRectF(0, y, W, px * 1.8), Qt.AlignmentFlag.AlignCenter, s)
    line(t("Certificate of recycling"), H * .10, 92); line(t("This certifies that"), H * .28, 34, SOFT, False); line(name, H * .35, 76, SUN)
    line(t("has recycled {kg} kg of clothes and books", kg=ltr(num(float(kg)))), H * .49, 40); line(day_text(date.today()) + " " + str(date.today().year), H * .57, 28, SOFT, False)
    s = Shelf(99, 99, 230, True); s.resize(620, 230); g.save(); k = W * .62 / 620; g.translate(W * .19, H * .66); g.scale(k, k); s.render(g, flags=QWidget.RenderFlag.DrawChildren); g.restore(); g.end()

# ---------------------------------------------------------------- the app
class Yadeed(QMainWindow):
    TABS = [("home", "house", "Home"), ("pickups", "truck", "Pickups"), ("give", "recycle", "Recycle"), ("rewards", "gift", "Rewards"), ("impact", "leaf", "Impact")]

    def __init__(self, store):
        super().__init__(); self.s = store; self.uid = None; self.team_ok = False; self.trail = []; self.draft = None; self.team_tab = 0; self.prize_tab = "voucher"
        self.setWindowTitle("Yadeed"); self.setMinimumSize(380, 600)
        geo = QApplication.primaryScreen().availableGeometry(); self.resize(430, min(900, geo.height() - 60))
        outer = QWidget(); outer.setObjectName("outer"); self.phone = QWidget(); self.phone.setObjectName("phone"); self.phone.setMaximumWidth(520)
        h = QHBoxLayout(outer); h.setContentsMargins(0, 0, 0, 0); h.addStretch(1); h.addWidget(self.phone, 1000); h.addStretch(1); self.setCentralWidget(outer)
        self.hold = col(gap=0); self.phone.setLayout(self.hold); self.page = None; self.toast_l = None
        self.set_lang(store.setting("lang", "en")); self.go("welcome", reset=True)

    # -- moving around
    def set_lang(self, lang):
        global LANG
        LANG = lang; QApplication.setLayoutDirection(Qt.LayoutDirection.RightToLeft if rtl() else Qt.LayoutDirection.LeftToRight)
        self.s.set_setting("lang", lang); self.setWindowTitle(t("Yadeed"))
        if self.uid: self.s.update_user(self.uid, lang=lang)
    def flip_lang(self): self.set_lang("en" if rtl() else "ar"); self.draw()
    def go(self, name, reset=False, **kw):
        if reset: self.trail = []
        self.trail.append((name, kw)); self.draw()
    def swap(self, name, **kw): self.trail.pop(); self.go(name, **kw)
    def back(self):
        if len(self.trail) > 1: self.trail.pop()
        self.draw()
    def tab(self, name):
        if name == "give": self.start_draft(); return
        self.go("home", reset=True)
        if name != "home": self.go(name)
    def draw(self):
        name, kw = self.trail[-1]; old = self.page; pos = getattr(self, "keep", None); self.keep = None
        self.head, self.foot, self.bg, self.nav = None, None, WHITE, False
        page = QWidget(); page.setObjectName("page"); v = col(gap=0); page.setLayout(v)
        body = QWidget(); body.setObjectName("body"); self.body = col(gap=16, margins=(20, 16, 20, 28)); body.setLayout(self.body)
        getattr(self, "p_" + name)(**kw); self.body.addStretch(1)
        sc = QScrollArea(); sc.setObjectName("scroll"); sc.setWidgetResizable(True); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); sc.setWidget(body); sc.setFocusPolicy(Qt.FocusPolicy.NoFocus); self.scroll = sc
        if self.bg != WHITE: body.setStyleSheet(f"#body{{background:{self.bg}}}"); page.setStyleSheet(f"#page{{background:{self.bg}}} #scroll{{background:{self.bg}}}")
        if self.head: v.addWidget(self.head)
        v.addWidget(sc, 1)
        if self.foot: v.addWidget(self.foot)
        if self.nav: v.addWidget(self.navbar(name))
        if old: self.hold.removeWidget(old); old.hide(); old.deleteLater()
        self.page = page; self.hold.addWidget(page)
        if pos: QTimer.singleShot(0, lambda: sc.verticalScrollBar().setValue(pos))
    def redraw(self): self.keep = self.scroll.verticalScrollBar().value(); self.draw()
    def add(self, *ws): fill(self.body, ws)
    def title(self, text, back=True, extra=None):
        w = QWidget(); l = []
        if back: l.append(iconbtn("chevron-left", self.back, t("Back")))
        l += [(label(text, 22, True), 1)]
        if extra: l.append(extra)
        w.setLayout(row(*l, margins=(20, 14, 20, 10))); self.head = w
    def footer(self, *ws):
        w = QWidget(); w.setObjectName("foot"); w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground); w.setLayout(col(*ws, gap=8, margins=(20, 12, 20, 14))); self.foot = w
    def navbar(self, cur):
        bar = QWidget(); bar.setObjectName("nav"); bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground); h = row(gap=0, margins=(6, 6, 6, 8)); bar.setLayout(h)
        for n, ic, text in self.TABS:
            on = n == cur; mid = n == "give"; b = QPushButton(); b.setObjectName("nav_" + n); b.setAccessibleName(t(text)); b.setCursor(Qt.CursorShape.PointingHandCursor); b.clicked.connect(lambda _, n=n: self.tab(n))
            b.setStyleSheet(f"QPushButton{{background:transparent;padding:0;min-height:58px;border-radius:14px}} QPushButton:hover{{background:{TINT}}} QPushButton:focus{{border-color:{SUN}}}")
            i = disc(ic, MAIN, WHITE, 34) if mid else ico(ic, MAIN if on else GREY, 24); tx = label(t(text), 12, on or mid, MAIN if on or mid else GREY, False, True)
            v = col(gap=2, margins=(0, 4, 0, 4)); v.addWidget(i, 0, Qt.AlignmentFlag.AlignHCenter); v.addWidget(tx); b.setLayout(v)
            for w in (i, tx): w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            h.addWidget(b, 1)
        return bar
    def toast(self, text, bad=False):
        if self.toast_l: self.toast_l.deleteLater()
        l = QLabel(text, self.phone); l.setWordWrap(True); l.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l.setStyleSheet(f"background:{'#C2280C' if bad else INK}; color:white; border-radius:16px; padding:12px 16px; font-size:15px;")
        w = self.phone.width() - 40; l.setFixedWidth(w); l.adjustSize(); l.move(20, 16); l.show(); l.raise_(); self.toast_l = l; self.last_toast = text
        fx = QGraphicsOpacityEffect(l); l.setGraphicsEffect(fx); a = QPropertyAnimation(fx, b"opacity", l); a.setDuration(180); a.setStartValue(0.0); a.setEndValue(1.0); a.setEasingCurve(QEasingCurve.Type.OutCubic); a.start()
        def end():
            if self.toast_l is l: self.toast_l = None; l.deleteLater()
        QTimer.singleShot(3200, end)
    def tried(self, fn, *a, **k):
        """Run a rule; show its message if it refuses."""
        try: return True, fn(*a, **k)
        except YadeedError as e: self.toast(t(str(e)), True); return False, None
    def ask(self, head, text, yes, no, danger=False):
        d = QDialog(self); d.setWindowTitle(t("Yadeed")); d.setMinimumWidth(320); b1 = button(yes, d.accept, "danger" if danger else "primary"); b2 = button(no, d.reject, "soft")
        parts = [label(head, 20, True)] + ([label(text, 15, color=GREY)] if text else []) + [b1, b2]
        d.setLayout(col(*parts, gap=14, margins=(24, 24, 24, 20))); b2.setFocus(); return d.exec() == QDialog.DialogCode.Accepted

    # -- form parts
    def field(self, name, text="", secret=False, hint="", kind=""):
        e = QLineEdit(text); e.setObjectName("f_" + name); e.setAccessibleName(t(name)); e.setMaxLength(200 if name.startswith("Note") else 60)
        if kind == "number": e.setInputMethodHints(Qt.InputMethodHint.ImhDigitsOnly); e.setLayoutDirection(Qt.LayoutDirection.LeftToRight); e.setAlignment(Qt.AlignmentFlag.AlignRight if rtl() else Qt.AlignmentFlag.AlignLeft)
        elif rtl(): e.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute)
        lab = label(t(name), 14, True); lab.setBuddy(e); inner = e
        if secret:
            e.setEchoMode(QLineEdit.EchoMode.Password); b = button(t("Show"), lambda: None, "text")
            def flip(): on = e.echoMode() == QLineEdit.EchoMode.Password; e.setEchoMode(QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password); b.setText(t("Hide" if on else "Show"))
            b.clicked.connect(flip); inner = row((e, 1), b, gap=4)
        return e, col(*([lab, inner] + ([label(hint, 13, color=GREY)] if hint else [])), gap=6)
    def area_box(self, value=None):
        c = Combo(); c.setObjectName("f_Area"); c.setAccessibleName(t("Area")); c.addItem(t("Choose your area"), None); c.setMaxVisibleItems(12)
        for (gen, gar), lst in AREAS.items():
            c.addItem(pick(gen, gar)); it = c.model().item(c.count() - 1); it.setEnabled(False); f = QFont(FONT); f.setBold(True); it.setFont(f)
            for en, ar in lst: c.addItem(pick(en, ar), en)
        if value: c.setCurrentIndex(c.findData(value))
        return c, col(label(t("Area"), 14, True), c, gap=6)
    def langbtn(self, kind="soft"): return button("English" if rtl() else "عربي", self.flip_lang, kind, "globe", None)
    def enter(self, uid): self.uid = uid; self.s.update_user(uid, lang=LANG); self.go("home", reset=True)
    @property
    def u(self): return self.s.user(self.uid)

    # -- first screens
    def art_height(self): return max(384, min(450, self.height() - 462))
    def resizeEvent(self, e):
        super().resizeEvent(e)
        if getattr(self, "trail", None) and self.trail[-1][0] == "welcome": self.art.setFixedHeight(self.art_height())
    def p_welcome(self):
        self.body.setContentsMargins(0, 0, 0, 16); self.body.setSpacing(0); self.art = art = LoopArt(self.art_height()); top = row(mark(34), label(t("Yadeed"), 24, True, WHITE, False), None, self.langbtn("onblue"), gap=10, margins=(20, 12, 16, 0)); v = col(top, None); art.setLayout(v)
        perks = row(gap=8)
        for ic, a, bg in (("truck", "Free pickup", TINT), ("scale", "Points per kg", SUN), ("gift", "Vouchers, gifts", SOFT)):
            h = row(None, disc(ic, bg, INK, 46), None); perks.addLayout(col(h, label(t(a), 13, True, center=True), gap=6), 1)
        links = [button(t("See a sample"), lambda: self.enter(self.s.sample()), "text"), button(t("Team sign in"), lambda: self.go("team_pin"), "text")]
        for b in links: b.setStyleSheet("padding:0 4px; font-size:14px")
        self.add(art, col(label(t("Old becomes new"), 32, True, center=True), label(t("We collect old clothes and books from your door, and you earn points for vouchers and gifts."), 15, color=GREY, center=True), perks,
            col(button(t("Create account"), lambda: self.go("signup")), button(t("Sign in"), lambda: self.go("signin"), "soft"), row((links[0], 1), (links[1], 1), gap=8), gap=8), gap=12, margins=(24, 4, 24, 0)))
        if not getattr(self, "greeted", False): self.greeted = True; art.k = 0.0; QTimer.singleShot(250, art.play)
    def p_signup(self):
        self.title(t("Create account"), extra=self.langbtn())
        n, w1 = self.field("Full name"); p, w2 = self.field("Mobile number", hint=pick("+965", "\u200f" + ltr("+965")), kind="number"); p.setPlaceholderText("5000 0000")
        pw, w3 = self.field("Password", secret=True, hint=t("8 characters or more, with a letter and a number")); a, w4 = self.area_box(); r, w5 = self.field("Invite code (optional)")
        ck = QCheckBox(); ck.setObjectName("f_agree"); terms = t("I agree that items I hand over belong to Yadeed, which decides their best use, and that Yadeed keeps my address to collect them."); ck.setAccessibleName(terms)
        tl = label(terms, 14); tl.mouseReleaseEvent = lambda e: ck.toggle()
        def done():
            if not ck.isChecked(): return self.toast(t("Please tick the box to continue"), True)
            ok, uid = self.tried(self.s.sign_up, n.text(), p.text(), pw.text(), a.currentData(), r.text(), LANG)
            if ok: self.enter(uid)
        k = row(ck, (tl, 1)); k.setAlignment(ck, Qt.AlignmentFlag.AlignTop); self.add(w1, w2, w3, w4, w5, k, button(t("Create account"), done), button(t("Have an account? Sign in"), lambda: self.swap("signin"), "text"))
    def p_signin(self):
        self.title(t("Welcome back"), extra=self.langbtn()); p, w1 = self.field("Mobile number", hint=pick("+965", "\u200f" + ltr("+965")), kind="number"); pw, w2 = self.field("Password", secret=True)
        def done():
            ok, uid = self.tried(self.s.sign_in, p.text(), pw.text())
            if ok: self.enter(uid)
        pw.returnPressed.connect(done); self.add(w1, w2, button(t("Sign in"), done), button(t("New here? Create account"), lambda: self.swap("signup"), "text"))

    # -- home
    def p_home(self):
        self.nav = True; u = self.u; T = self.s.totals(self.uid); self.body.setContentsMargins(0, 0, 0, 24)
        top = QWidget(); top.setObjectName("top"); top.setStyleSheet(f"#top{{background:{MAIN}}}")
        new = self.s.one("SELECT COUNT(*) c FROM notices WHERE user_id=? AND seen=0", self.uid)["c"]
        def round_(ic, fn, name, hot=False):
            b = button("", fn, "icon", None, name); b.setIcon(QIcon(pix(ic, INK if hot else WHITE, 20))); b.setIconSize(QSize(20, 20)); b.setStyleSheet(f"QPushButton{{background:{SUN if hot else DEEP}}}"); return b
        i, kg, nxt = self.s.level(self.uid)
        top.setLayout(col(row(label(t("Hello, {name}", name=u["name"].split()[0]), 20, True, WHITE), None, round_("bell", lambda: self.go("messages"), t("Messages"), new > 0), round_("user", lambda: self.go("account"), t("My account")), gap=8, margins=(24, 14, 20, 0)),
            row(label(num(self.s.balance(self.uid)), 52, True, SUN, False), label(t("points"), 18, True, WHITE, False), None, label(t(LEVELS[i][1]), 14, True, SOFT, False), gap=8, margins=(24, 0, 24, 0)),
            Shelf(int(T["clothes"] / 2.5 + .9), T["books"], 210), label(t("{kg} kg recycled so far", kg=ltr(num(round(T["kg"], 1)))) if T["kg"] else t("Every load you recycle fills it up"), 14, color=WHITE, center=True), gap=6, margins=(0, 0, 0, 16)))
        def big(ic, a, b, tone, item): return Card(disc(ic, WHITE, INK, 44), label(t(a), 17, True), label(t(b), 13), tone=tone, click=lambda: self.start_draft(item), name=t(a))
        inner = [row((big("shirt", "Recycle clothes", "Counted by kg", "pink", "clothes"), 1), (big("book-open", "Recycle books", "Counted by piece", "sun", "books"), 1))]
        o = next((o for o in self.s.orders(self.uid) if o["status"] in ("booked", "enroute", "collected")), None)
        if o: inner += [label(t("Next pickup"), 18, True), self.order_card(o)]
        else: inner += [label(t("Next pickup"), 18, True), Card(row(disc("truck"), (col(label(t("No pickup booked"), 15, True), label(t("Free collection from your door"), 13, color=GREY), gap=2), 1)), button(t("Book a pickup"), self.start_draft, "soft"), gap=12)]
        g = QGridLayout(); g.setSpacing(12)
        for k, (ic, a, page) in enumerate((("search", "What we take", "guide"), ("library", "Book shelf", "shelf"), ("share-2", "Invite friends", "invite"), ("circle-help", "How it works", "how"))):
            g.addWidget(Card(row(ico(ic, MAIN, 22), (label(t(a), 14, True), 1), gap=10), click=lambda p=page: self.go(p), name=t(a), tone="tint"), k // 2, k % 2)
        inner += [label(t("More for you"), 18, True), g]; self.add(top, col(*inner, gap=14, margins=(20, 4, 20, 0)))
    def items_text(self, i):
        out = []
        kg = i["clothes"] + i["shoes"] + i["linen"]
        if kg: out.append(ltr(num(round(kg, 1))) + " " + t("kg"))
        if i["books"]: out.append(ltr(i["books"]) + " " + t("books"))
        return pick(", ", "، ").join(out)
    STATUS = {"booked": ("Booked", "calendar-days", TINT, MAIN), "enroute": ("Driver on the way", "truck", SUN, INK), "collected": ("Weighed", "scale", SOFT, INK), "sorted": ("Sorted", "check", MAIN, WHITE), "cancelled": ("Cancelled", "x", LINE, GREY)}
    def order_card(self, o):
        name, ic, bg, fg = self.STATUS[o["status"]]; i = json.loads(o["act"] or o["est"])
        return Card(row(disc(ic, bg, fg), (col(label(t(name), 16, True), label(day_text(o["day"]) + "\n" + slot_text(o["slot"]), 13, color=GREY), label(self.items_text(i), 13, color=GREY), gap=2), 1), ico("chevron-right", GREY, 20, rtl())), click=lambda: self.go("order", oid=o["id"]), name=t(name))

    # -- book a pickup
    def start_draft(self, item=None):
        self.draft = {"items": dict(clothes=0, shoes=0, linen=0, books=0), "day": None, "slot": None, "hand": "meet", "note": ""}
        if item == "clothes": self.draft["items"]["clothes"] = 6
        if item == "books": self.draft["items"]["books"] = 10
        self.go("give")
    def steps(self, n): return Split([(n, MAIN), (4 - n, LINE)], 6)
    def est(self): return self.s.calc_points(self.draft["items"], LEVELS[self.s.level(self.uid)[0]][2])
    def p_give(self):
        self.title(t("What are you recycling?")); d = self.draft["items"]; R = self.s.rates; self.st = {}
        total = label("", 18, True); self.add(self.steps(1), label(t("A close guess is fine. We weigh everything at your door."), 15, color=GREY))
        def upd():
            for k, s in self.st.items(): d[k] = s.v
            total.setText(t("About {n} points", n=ltr(num(self.est()))))
        def line(k, ic, name, bg):
            bk = k == "books"; s = Stepper(d[k], 1, "" if bk else t("kg"), 500 if bk else 200, t(name)); s.setObjectName("s_" + k); s.changed.connect(upd); self.st[k] = s
            return Card(row(disc(ic, bg, INK, 44), (col(label(t(name), 16, True), label(t("{n} points per book" if bk else "{n} points per kg", n=ltr(R[k])), 13, color=GREY), gap=2), 1)), row(None, s), gap=2, pad=14)
        add = lambda n: self.st["clothes"].add(n)
        self.add(line("clothes", "shirt", "Clothes", SOFT), line("books", "book-open", "Books", SUN), line("shoes", "shopping-bag", "Shoes and bags", TINT), line("linen", "bed-double", "Sheets and towels", TINT),
            Card(label(t("Not sure of the weight?"), 15, True), label(t("One full supermarket bag is about 3 kg. A big black bag is about 8 kg."), 14), row((button(t("+ 1 small bag"), lambda: add(3), "light"), 1), (button(t("+ 1 big bag"), lambda: add(8), "light"), 1)), tone="tint", gap=10))
        def nxt():
            if self.tried(self.s.check_items, d)[0]: self.go("where")
        self.footer(row((total, 1), button(t("Continue"), nxt))); upd()
    def p_where(self):
        u = self.u; self.title(t("Where do we come?")); a, w0 = self.area_box(u["area"]); f = {}; w = {}
        for k, n in (("block", "Block"), ("street", "Street"), ("building", "House or building"), ("unit", "Floor or flat (optional)")): f[k], w[k] = self.field(n, u[k])
        self.add(self.steps(2), w0, row((w["block"], 1), (w["street"], 1)), w["building"], w["unit"], label(t("How do you want to hand over?"), 16, True))
        for k, n, ic in (("meet", "Meet the driver", "user"), ("door", "Leave at the door", "package"), ("guard", "Leave with the guard", "lock")): self.add(self.choice(n, ic, "hand", k))
        def save():
            vals = {k: e.text() for k, e in f.items()}
            if a.currentData(): vals["area"] = a.currentData()
            self.s.update_user(self.uid, **vals); return vals
        self.save_address = save
        def nxt():
            v = save()
            if not a.currentData(): return self.toast(t("Please choose your area"), True)
            if not all(v[k].strip() for k in ("block", "street", "building")): return self.toast(t("Please complete your address"), True)
            self.go("time")
        self.footer(button(t("Continue"), nxt))
    def choice(self, name, ic, key, val):
        on = self.draft[key] == val
        def pickit():
            if key == "hand": self.save_address()
            self.draft[key] = val; self.redraw()
        c = Card(row(ico(ic, MAIN, 22), (label(t(name), 15, on), 1), ico("check", MAIN, 20) if on else label("")), click=pickit, tone="tint" if on else "", pad=14, name=t(name)); c.setObjectName("card"); return c
    def time_picker(self, sel, redo):
        g = QGridLayout(); g.setSpacing(10); days = self.s.days()
        if sel["day"] not in days: sel["day"] = days[0]; sel["slot"] = None
        for i, d in enumerate(days):
            b = button(pick(d.strftime("%a"), DAYS_AR[d.weekday()]) + "\n" + day_text(d, True), lambda d=d: (sel.update(day=d, slot=None), redo()), "chip"); b.setCheckable(True); b.setChecked(d == sel["day"]); b.setStyleSheet("min-height:58px; padding:0 2px; font-size:13px"); b.setObjectName("day_%d" % i); g.addWidget(b, i // 4, i % 4)
        v = col(g, gap=10)
        for s, free in self.s.slots(sel["day"]):
            b = button(slot_text(s) + ("" if free else " · " + t("Full")), lambda s=s: (sel.update(slot=s), redo()), "chip", "clock"); b.setCheckable(True); b.setChecked(s == sel["slot"]); b.setEnabled(free); b.setObjectName("slot_" + s); b.setIcon(QIcon(pix("clock", WHITE if s == sel["slot"] else MAIN, 20))); v.addWidget(b)
        if sel["day"].weekday() == 4: v.addWidget(label(t("Friday mornings are kept free for prayers."), 13, color=GREY))
        return v
    def p_time(self):
        self.title(t("Pick a day and time")); n, w = self.field("Note for the driver (optional)", self.draft["note"]); n.textChanged.connect(lambda x: self.draft.update(note=x))
        self.add(self.steps(3), self.time_picker(self.draft, self.redraw), w); b = button(t("Continue"), lambda: self.go("review")); b.setEnabled(bool(self.draft["slot"])); self.footer(b)
    HAND = {"meet": "Meet the driver", "door": "Leave at the door", "guard": "Leave with the guard"}
    def facts(self, *pairs):
        c = Card(gap=12)
        for ic, k, v in pairs: c.box.addLayout(row(ico(ic, MAIN, 20), (col(label(t(k), 13, color=GREY), label(v, 15, True), gap=1), 1)))
        return c
    def address(self, area, a): return area_text(area) + "\n" + t("Block {b}, Street {s}, {h}", b=ltr(a["block"]), s=ltr(a["street"]), h=ltr(a["building"]) + ((pick(", ", "، ") + ltr(a["unit"])) if a["unit"] else ""))
    def item_lines(self, i):
        names = {"clothes": "Clothes", "shoes": "Shoes and bags", "linen": "Sheets and towels", "books": "Books"}
        return "\n".join(f"{t(n)}: {ltr(num(i[k]))} {t('pieces') if k == 'books' else t('kg')}" for k, n in names.items() if i[k])
    def p_review(self):
        d = self.draft; u = self.u; pct = LEVELS[self.s.level(self.uid)[0]][2]; self.title(t("Check and confirm")); p = [("package", "Items", self.item_lines(d["items"])), ("map-pin", "Address", self.address(u["area"], u)), ("calendar-days", "When", day_text(d["day"]) + "\n" + slot_text(d["slot"])), ("user", "Hand over", t(self.HAND[d["hand"]]))]
        if d["note"].strip(): p.append(("info", "Note", d["note"].strip()))
        parts = [label(t("Estimated points"), 14), label(num(self.est()), 44, True), label(t("Final points follow the weight at your door."), 13)]
        if pct: parts.append(label(t("Includes your {n}% level bonus", n=ltr(pct)), 13, True))
        self.add(self.steps(4), Card(*parts, tone="sun", gap=2), self.facts(*p))
        def done():
            ok, oid = self.tried(self.s.book, self.uid, d["items"], d["day"], d["slot"], d["hand"], d["note"])
            if ok: self.go("home", reset=True); self.go("booked", oid=oid)
        self.footer(button(t("Confirm pickup"), done))
    def p_booked(self, oid):
        o = self.s.order(oid); self.bg = MAIN; tick = disc("check", SUN, INK, 84); h = row(None, tick, None)
        self.add(col(gap=0, margins=(0, 24, 0, 0)), h, label(t("Pickup booked"), 30, True, WHITE, center=True), label(day_text(o["day"]) + "\n" + slot_text(o["slot"]), 16, color=SOFT, center=True),
            Card(label(t("Write this code on your bags"), 15, center=True), label(o["code"], 32, True, center=True), Barcode(o["code"]), gap=10), button(t("See my pickup"), lambda: self.swap("order", oid=oid), "sun"), button(t("Home"), lambda: self.tab("home"), "ghostwhite"))

    # -- pickups
    def p_pickups(self):
        self.nav = True; self.title(t("Pickups"), back=False); L = self.s.orders(self.uid)
        if not L:
            self.add(row(None, disc("truck", SOFT, INK, 96), None, margins=(0, 40, 0, 0)), label(t("Nothing here yet"), 20, True, center=True), label(t("Your pickups will show here"), 15, color=GREY, center=True), button(t("Book a pickup"), self.start_draft))
        for head, keep in (("Upcoming", ("booked", "enroute", "collected")), ("Past", ("sorted", "cancelled"))):
            part = [o for o in L if o["status"] in keep]
            if part: self.add(label(t(head), 18, True), *[self.order_card(o) for o in part])
    def p_order(self, oid):
        o = self.s.order(oid); self.title(t("Pickup {c}", c=ltr(o["code"]))); st = o["status"]
        if st == "cancelled": self.add(Card(row(disc("x", LINE, GREY), (label(t("Pickup cancelled"), 17, True), 1)), tone="tint"))
        else:
            at = STATUSES.index(st); c = Card(gap=0)
            info = [day_text(o["day"]) + "\n" + slot_text(o["slot"]) + ("\n" + t("We will message you when the driver sets off") if at == 0 else ""), t("Please have your bags ready") if at == 1 else "", t("{n} points added", n=ltr(num(o["points"]))) if at >= 2 else "", t("Our team decides the best use for each load") if at < 3 else ""]
            for i, s in enumerate(STATUSES): c.box.addLayout(row(Dot(i <= at, i == 0, i == 3, i == at), (col(*([label(t(self.STATUS[s][0]), 16, i == at, INK if i <= at else GREY)] + ([label(info[i], 13, color=GREY)] if info[i] else []) + [None]), gap=0, margins=(0, 2, 0, 12)), 1)))
            self.add(c)
        if st == "sorted":
            r, n = o["reuse"], o["industry"]; parts = ((r, MAIN, "Donated or reused"), (n, SUN, "Raw material for industry"), (100 - r - n, HOT, "Recycled")); c = Card(label(t("Where your items went"), 17, True), Split([p[:2] for p in parts]), gap=10)
            for v, color, name in parts:
                q = QLabel(); q.setFixedSize(14, 14); q.setStyleSheet(f"background:{color}; border-radius:7px"); c.box.addLayout(row(q, (label(t(name), 14), 1), label(ltr(f"{v}%"), 15, True, wrap=False)))
            self.add(c)
        if o["act"]:
            stars = row(gap=6)
            for i in range(1, 6):
                b = iconbtn("star", lambda i=i: (self.s.rate(oid, i), self.toast(t("Thank you for rating")), self.redraw()), t("{n} out of 5", n=i))
                if (o["rating"] or 0) >= i: b.setStyleSheet(f"QPushButton{{background:{SUN}}}"); b.setIcon(QIcon(pix("star", INK, 20)))
                stars.addWidget(b)
            stars.addStretch(1); self.add(Card(label(t("How was this pickup?"), 16, True), stars, gap=10))
        self.add(self.facts(("package", "Items", self.item_lines(json.loads(o["act"] or o["est"]))), ("map-pin", "Address", self.address(o["area"], json.loads(o["address"]))), ("user", "Hand over", t(self.HAND[o["handover"]]))))
        if st in ("booked", "enroute"): self.add(Card(label(t("Write this code on your bags"), 14, center=True), label(o["code"], 26, True, center=True), Barcode(o["code"])))
        if st == "booked":
            def cancel():
                if self.ask(t("Cancel this pickup?"), "", t("Yes, cancel"), t("Keep it"), True) and self.tried(self.s.cancel, oid)[0]: self.redraw(); self.toast(t("Pickup cancelled"))
            self.add(button(t("Change time"), lambda: (setattr(self, "sel", {"day": date.fromisoformat(o["day"]), "slot": o["slot"]}), self.go("change", oid=oid)), "soft", "calendar-days"), button(t("Cancel pickup"), cancel, "danger"))
    def p_change(self, oid):
        self.title(t("Change time")); self.add(self.time_picker(self.sel, self.redraw))
        def save():
            if self.tried(self.s.reschedule, oid, self.sel["day"], self.sel["slot"])[0]: self.back(); self.toast(t("Time changed"))
        b = button(t("Save"), save); b.setEnabled(bool(self.sel["slot"])); self.footer(b)

    # -- rewards
    def p_rewards(self):
        self.nav = True; self.title(t("Rewards"), back=False); bal = self.s.balance(self.uid); i, kg, nxt = self.s.level(self.uid)
        lv = t("{n} kg to {l}", n=ltr(num(round(nxt - kg, 1))), l=t(LEVELS[i + 1][1])) if nxt else t("Top level reached"); lo = LEVELS[i][0]
        lv += "\n" + t("+{n}% points on every load", n=ltr(LEVELS[i][2])) if LEVELS[i][2] else ""
        c = Card(row((col(label(t("Your points"), 14, color=WHITE), label(num(bal), 46, True, SUN), gap=0), 1), label(t(LEVELS[i][1]), 16, True, WHITE, False)), Split([(kg - lo, SUN), ((nxt - kg) if nxt else 0, DEEP)], 10), label(lv, 13, color=WHITE), tone="blue", gap=10)
        chips = row(gap=10)
        for k, n in (("voucher", "Vouchers"), ("gift", "Gifts")):
            b = button(t(n), lambda k=k: (setattr(self, "prize_tab", k), self.redraw()), "chip"); b.setCheckable(True); b.setChecked(self.prize_tab == k); chips.addWidget(b, 1)
        links = [button(t("My rewards"), lambda: self.go("mine"), "soft", "ticket"), button(t("Points history"), lambda: self.go("history"), "soft", "clock")]
        for b in links: b.setStyleSheet("padding:0 4px; font-size:14px")
        self.add(c, row((links[0], 1), (links[1], 1)), chips)
        for r in (r for r in REWARDS if r[7] == self.prize_tab):
            ok = bal >= r[4]; b = button(t("Choose") if ok else t("{n} more to go", n=ltr(num(r[4] - bal))), lambda r=r: self.redeem(r), "primary" if ok else "soft"); b.setEnabled(ok); b.setObjectName("r_" + r[0])
            self.add(Card(row(disc(r[1], SOFT if self.prize_tab == "voucher" else SUN, INK, 52), (col(label(pick(r[2], r[3]), 16, True), label(pick(r[5], r[6]), 13, color=GREY), label(t("{n} points", n=ltr(num(r[4]))), 14, True, MAIN), gap=2), 1)), b, gap=12))
        self.add(label(t("Sample offers, until real partners sign up."), 13, color=GREY))
    def redeem(self, r):
        if not self.ask(pick(r[2], r[3]), t("Use {n} points for this?", n=ltr(num(r[4]))), t("Yes, get it"), t("Not now")): return
        if self.tried(self.s.redeem, self.uid, r[0])[0]: self.go("mine"); self.toast(t("It's yours"))
    def p_mine(self):
        self.title(t("My rewards")); L = self.s.vouchers(self.uid); today = date.today().isoformat()
        if not L: self.add(row(None, disc("ticket", SOFT, INK, 96), None, margins=(0, 40, 0, 0)), label(t("Nothing here yet"), 20, True, center=True), button(t("Rewards"), self.back))
        for v in L:
            r = next(x for x in REWARDS if x[0] == v["reward"]); bring = r[0] in ("tote", "notebook"); dead = v["used"] or (v["expires"] < today and not bring)
            head = row(disc(r[1], LINE if dead else SOFT, GREY if dead else INK), (col(label(pick(r[2], r[3]), 16, True, GREY if dead else INK), label(t(("Delivered" if bring else "Used") if v["used"] else "Expired" if dead else "We bring it with your next pickup") if dead or bring else t("Valid until {d}", d=day_text(v["expires"])), 13, color=GREY), gap=2), 1))
            c = Card(head, gap=12); self.add(c)
            if not dead and not bring:
                def use(v=v):
                    if self.ask(t("Mark this voucher as used?"), "", t("Mark as used"), t("Not now")): self.s.use_voucher(self.uid, v["id"]); self.redraw()
                fill(c.box, [label(v["code"], 24, True, center=True), Barcode(v["code"]), label(t("Show this code at the counter"), 13, color=GREY, center=True), button(t("Mark as used"), use, "text")])
    def p_history(self):
        self.title(t("Points history")); c = Card(gap=14); L = self.s.all("SELECT * FROM ledger WHERE user_id=? ORDER BY id DESC LIMIT 100", self.uid)
        for e in L:
            r = next((x for x in REWARDS if x[0] == e["info"]), None)
            text = {"pickup": t("Pickup {c}", c=ltr(e["info"])), "first": t("First pickup bonus"), "invite": t("Invite bonus"), "book": t("Shelf book"), "redeem": pick(r[2], r[3]) if r else ""}[e["reason"]]
            c.box.addLayout(row((col(label(text, 15, True), label(day_text(e["at"]), 13, color=GREY), gap=1), 1), label(ltr(f"{e['delta']:+,}"), 17, True, MAIN if e["delta"] > 0 else "#C2280C", False)))
        self.add(c if L else label(t("Nothing here yet"), 16, color=GREY))

    # -- impact
    def p_impact(self):
        self.nav = True; T = self.s.totals(self.uid); self.title(t("Your impact"), back=False)
        self.add(Card(label(ltr(num(round(T["kg"], 1))) + " " + t("kg"), 48, True, WHITE), label(t("recycled in total"), 16, color=SOFT), Split([(T["reuse"], WHITE), (T["industry"], SUN), (T["recycle"], HOT)]), tone="blue", gap=8))
        self.body.addLayout(row(*[(Card(label(v, 24, True), label(t(n), 13), tone=tn, gap=2), 1) for v, n, tn in ((num(T["books"]), "books", "sun"), (ltr(num(round(T["co2"]))) + " " + t("kg"), "CO2 avoided (estimate)", "pink"))]))
        c = Card(gap=8)
        for n, v, color in (("Donated or reused", T["reuse"], MAIN), ("Raw material for industry", T["industry"], "#8A6300"), ("Recycled", T["recycle"], "#C2280C")): c.box.addLayout(row((label(t(n), 14), 1), label(ltr(num(round(v, 1))) + " " + t("kg"), 15, True, color, False)))
        self.add(label(t("Where your items went"), 18, True), c, label(t("Last six months, kg"), 18, True), Bars(self.s.monthly(self.uid)))
        board = self.s.areas_board(); mine = self.u["area"]
        if board:
            c = Card(gap=12); top = board[0][1]
            for a, v in board[:6]: c.box.addLayout(col(row((label(area_text(a) + (" (" + t("you") + ")" if a == mine else ""), 14, a == mine), 1), label(ltr(num(round(v, 1))) + " " + t("kg"), 14, True, wrap=False)), Split([(v, HOT if a == mine else MAIN), (top - v, LINE)], 10), gap=5))
            self.add(label(t("Areas this month"), 18, True), c)
        g = QGridLayout(); g.setSpacing(12)
        for k, (n, ic, on) in enumerate((("First pickup", "truck", T["pickups"] > 0), ("Five pickups", "award", T["pickups"] >= 5), ("50 kg club", "scale", T["kg"] >= 50), ("Book hero", "book-open", T["books"] >= 25))):
            g.addWidget(Card(row(disc(ic, SUN if on else LINE, INK if on else GREY, 40), (label(t(n), 14, on, INK if on else GREY), 1), gap=10), pad=12), k // 2, k % 2)
        self.add(label(t("Badges"), 18, True), g)
        if T["pickups"]: self.add(button(t("Get my certificate"), self.certificate, "sun", "download"))
        else: self.add(label(t("Recycle once to unlock your certificate"), 14, color=GREY))
        self.add(label(t("CO2 counts only clothes that were reused: 4 garments per kg (assumed) and 3 kg of CO2 per garment (EuRIC study, Europe)."), 13, color=GREY))
    def save_as(self, name, kind): return QFileDialog.getSaveFileName(self, t("Save"), str(Path.home() / name), kind)[0]
    def certificate(self):
        p = self.save_as("Yadeed certificate.pdf", "PDF (*.pdf)")
        if p: make_certificate(p, self.u["name"], round(self.s.totals(self.uid)["kg"], 1)); self.toast(t("Certificate saved"))

    # -- extras
    GUIDE = [(1, x) for x in ("Shirts, dresses, trousers", "Abayas and dishdashas", "Children's clothes", "Torn or stained clothes, if clean", "School uniforms, cut off the name label", "Shoes in pairs, bags, belts", "Bed sheets, towels, curtains", "Novels and children's books", "School and university books", "Magazines and notebooks", "Religious books, packed separately")] + \
            [(0, x) for x in ("Wet, mouldy or oily fabric", "Pillows, duvets and mattresses", "Used underwear and socks", "Carpets and rugs", "Papers with bank or ID details")]
    def p_guide(self):
        self.title(t("What we take")); e = QLineEdit(); e.setObjectName("f_search"); e.setPlaceholderText(t("Search, for example: abaya")); e.setAccessibleName(t("What we take")); rows = []; none = label(t("No match. If it is clean and made of fabric or paper, send it."), 15, color=GREY); none.hide(); self.add(e); heads = {}
        for yes, h in ((1, "Yes, we take it"), (0, "Sorry, not this")):
            heads[yes] = label(t(h), 18, True); self.add(heads[yes])
            for y, x in self.GUIDE:
                if y == yes: c = Card(row(disc("check" if y else "x", TINT if y else "#FFECE8", MAIN if y else "#C2280C", 34), (label(t(x), 15), 1)), pad=10); rows.append((yes, x, c)); self.add(c)
        self.add(none)
        def find(q):
            q = q.strip().lower(); hit = {0: 0, 1: 0}
            for y, x, c in rows: on = not q or q in x.lower() or q in AR[x]; c.setVisible(on); hit[y] += on
            for y in hit: heads[y].setVisible(hit[y] > 0)
            none.setVisible(not any(hit.values()))
        e.textChanged.connect(find)
    def p_shelf(self):
        self.title(t("Book shelf")); self.add(label(t("Books looking for a new home. Each costs {n} points and comes with your next pickup.", n=ltr(BOOK_CLAIM_COST)), 15, color=GREY)); L = self.s.all("SELECT * FROM shelf WHERE claimed_by IS NULL OR (claimed_by=? AND delivered=0) ORDER BY claimed_by IS NULL, id DESC", self.uid)
        if not L: self.add(label(t("The shelf is empty today"), 18, True, center=True))
        for n, b in enumerate(L):
            def take(b=b):
                if self.tried(self.s.claim_book, self.uid, b["id"])[0]: self.redraw(); self.toast(t("It's yours"))
            sp = QLabel(); sp.setFixedSize(16, 56); sp.setStyleSheet(f"background:{(MAIN, HOT, SUN, SOFT)[b['id'] % 4]}; border-radius:3px"); mine = b["claimed_by"] == self.uid
            info = col(label(pick(b["title"], b["title_ar"] or b["title"]), 16, True), label(t("Yours, coming with your next pickup") if mine else t("Arabic" if b["lang"] == "ar" else "English"), 13, color=GREY), gap=2)
            btn = button(t("Take it"), take, "soft"); btn.setVisible(not mine); btn.setObjectName(f"take_{b['id']}"); self.add(Card(row(*([sp, (info, 1)] + ([] if mine else [btn]))), pad=14, tone="tint" if mine else ""))
    def p_invite(self):
        self.title(t("Invite friends")); code = self.u["ref"]
        self.add(row(None, disc("gift", SUN, INK, 110), None, margins=(0, 16, 0, 0)), label(t("You both get {n} points", n=ltr(REFERRAL_BONUS)), 26, True, center=True), label(t("Share your code. When a friend finishes their first pickup, you both earn."), 15, color=GREY, center=True), Card(label(code, 34, True, center=True), tone="tint"),
            button(t("Copy code"), lambda: (QApplication.clipboard().setText(code), self.toast(t("Code copied")))))
    def p_how(self):
        self.title(t("How it works"))
        for ic, a, b, bg in (("shopping-bag", "Fill a bag", "Clean clothes, shoes, sheets and books. Two bags are better: one for fabric, one for books.", SOFT), ("calendar-days", "Pick a time", "Free pickup across Kuwait, evenings too.", SUN), ("scale", "We weigh it, you earn", "Points land in your account at the door.", TINT),
            ("recycle", "We find its best use", "Good items are donated or reused. The rest becomes raw material for industry or is recycled.", SOFT), ("gift", "Choose a treat", "Swap points for vouchers or gifts.", SUN)): self.add(row(disc(ic, bg, INK, 56), (col(label(t(a), 17, True), label(t(b), 14, color=GREY), gap=2), 1)))
        self.add(label(t("Help"), 20, True))
        for a, b in (("How much are my points worth?", "200 points is about 1 KD in vouchers. 10 kg of clothes earns 200 points."), ("Who decides what happens to my items?", "The Yadeed team, after sorting. You can see the result in each pickup."), ("Is pickup free?", "Yes, from 3 kg or 6 books."), ("Can I get an item back?", "Please check pockets and pages first. After collection we cannot promise to find an item.")): self.add(Card(label(t(a), 15, True), label(t(b), 14, color=GREY), gap=4))
    def p_messages(self):
        self.title(t("Messages")); L = self.s.all("SELECT * FROM notices WHERE user_id=? ORDER BY id DESC LIMIT 50", self.uid)
        for n in L:
            i = json.loads(n["info"]); ic, text = {"welcome": ("gift", "Welcome to Yadeed. Your first pickup earns {n} bonus points."), "booked": ("calendar-days", "Your pickup is booked."), "enroute": ("truck", "Your driver is on the way."), "collected": ("scale", "We weighed your items. {n} points added."), "sorted": ("recycle", "Your items are sorted. See where they went."), "invite": ("heart", "A friend joined with your code. {n} points added.")}[n["kind"]]
            self.add(Card(row(disc(ic, TINT if n["seen"] else SUN, MAIN if n["seen"] else INK, 42), (col(label(t(text, n=ltr(i.get("n", FIRST_BONUS))), 15, not n["seen"]), label(day_text(n["at"]), 13, color=GREY), gap=2), 1)), pad=14, click=(lambda o=i["order"]: self.go("order", oid=o)) if "order" in i else None, name=t(text, n="")))
        self.s.db.execute("UPDATE notices SET seen=1 WHERE user_id=?", (self.uid,)); self.s.db.commit()
    def p_account(self):
        u = self.u; self.title(t("My account")); n, w1 = self.field("Full name", u["name"]); a, w2 = self.area_box(u["area"])
        def save():
            if self.tried(self.s.update_user, self.uid, name=n.text(), area=a.currentData() or u["area"])[0]: self.toast(t("Saved"))
        def out(): self.uid = None; self.go("welcome", reset=True)
        def kill():
            if self.ask(t("Delete your account?"), t("This removes your details, points, vouchers and history. It cannot be undone."), t("Yes, delete"), t("Keep my account"), True) and self.tried(self.s.delete_user, self.uid)[0]: out(); self.toast(t("Account deleted"))
        self.add(row(disc("user", SOFT, INK, 64), (col(label(u["name"], 20, True), label(ltr("+965 " + u["phone"]), 15, color=GREY), gap=2), 1)), w1, w2, button(t("Save"), save), row((label(t("Language"), 16, True), 1), self.langbtn()),
            button(t("Change password"), lambda: self.go("password"), "soft", "lock"), button(t("Sign out"), out, "soft", "log-out"), button(t("Delete my account"), kill, "danger", "trash-2"))
    def p_password(self):
        self.title(t("Change password")); a, w1 = self.field("Current password", secret=True); b, w2 = self.field("New password", secret=True, hint=t("8 characters or more, with a letter and a number"))
        def save():
            if self.tried(self.s.change_password, self.uid, a.text(), b.text())[0]: self.back(); self.toast(t("Password changed"))
        self.add(w1, w2, button(t("Save"), save))

    # -- team console
    def p_team_pin(self):
        new = not self.s.team_pin_set(); self.title(t("Team console"), extra=self.langbtn()); e, w = self.field("PIN", secret=True, kind="number", hint=t("4 to 8 digits. You will use it from now on.") if new else "")
        def done():
            if self.tried(self.s.team_login, e.text())[0]: self.team_ok = True; self.go("team", reset=True)
        e.returnPressed.connect(done); self.add(row(None, disc("lock", SUN, INK, 96), None, margins=(0, 24, 0, 0)), label(t("Choose a team PIN" if new else "Enter the team PIN"), 22, True, center=True), w, button(t("Open console"), done))
    def p_team(self):
        assert self.team_ok; self.title(t("Team console"), back=False, extra=iconbtn("settings", lambda: self.go("team_settings"), t("Settings and reports"))); q = lambda s: self.s.all(f"SELECT o.*,u.name,u.phone FROM orders o JOIN users u ON u.id=o.user_id WHERE o.status IN ({s}) ORDER BY o.day,o.slot,o.id")
        lists = [q("'booked','enroute'"), q("'collected'"), q("'sorted'")[::-1][:40]]; kg = sum(v for _, v in self.s.areas_board()); rt = self.s.one("SELECT AVG(rating) a FROM orders")["a"]
        k = row(gap=10)
        for v, n, tn in ((num(len(lists[0]) + len(lists[1])), "waiting", "pink"), (num(round(kg, 1)), "kg this month", "sun"), (num(round(rt, 1)) if rt else "-", "average rating", "tint")): k.addWidget(Card(label(v, 24, True, wrap=False), label(t(n), 13), tone=tn, gap=0, pad=12), 1)
        ch = row(gap=8)
        for i, n in enumerate(("To collect", "To sort", "Done")): b = button(f"{t(n)} {ltr(len(lists[i]))}", lambda i=i: (setattr(self, "team_tab", i), self.redraw()), "chip"); b.setObjectName(f"tt_{i}"); b.setStyleSheet("padding:0 4px"); b.setCheckable(True); b.setChecked(i == self.team_tab); ch.addWidget(b, 1)
        self.add(k, ch)
        if not lists[self.team_tab]: self.add(label(t("No pickups in this list"), 16, color=GREY, center=True))
        for o in lists[self.team_tab]:
            nm, ic, bg, fg = self.STATUS[o["status"]]
            c = Card(row(disc(ic, bg, fg, 44), (col(label(o["name"], 16, True), label(ltr("+965 " + o["phone"]), 13, color=GREY), gap=1), 1), label(o["code"], 15, True, MAIN, False)), label(day_text(o["day"]) + " · " + slot_text(o["slot"]), 14), label(self.address(o["area"], json.loads(o["address"])) + "\n" + t(self.HAND[o["handover"]]), 14), label(self.items_text(json.loads(o["act"] or o["est"])), 14, True), gap=8)
            if o["note"]: c.box.addWidget(label(t("Note") + ": " + o["note"], 14))
            bring = self.s.to_bring(o["user_id"])
            if bring and self.team_tab == 0: c.box.addWidget(label(t("Bring:") + " " + pick(", ", "، ").join(pick(*b) for b in bring), 14, True, "#C2280C"))
            def trip(o=o):
                if self.tried(self.s.start_trip, o["id"])[0]: self.redraw(); self.toast(t("Trip started"))
            act = {"booked": ("Start trip", trip, "truck"), "enroute": ("Weigh items", lambda o=o: self.go("weigh", oid=o["id"]), "scale"), "collected": ("Sort load", lambda o=o: self.go("sortload", oid=o["id"]), "recycle")}.get(o["status"])
            if act: b = button(t(act[0]), act[1], "primary", act[2]); b.setObjectName(f"act_{o['id']}"); c.box.addWidget(b)
            elif o["reuse"] is not None: c.box.addWidget(Split([(o["reuse"], MAIN), (o["industry"], SUN), (100 - o["reuse"] - o["industry"], HOT)], 12))
            self.add(c)
        self.add(button(t("Leave console"), lambda: (setattr(self, "team_ok", False), self.go("welcome", reset=True)), "text"))
    def p_weigh(self, oid):
        assert self.team_ok; o = self.s.order(oid); est = json.loads(o["est"]); self.title(t("Enter the real weight")); st = {}; self.st = st; pct = LEVELS[self.s.level(o["user_id"])[0]][2]; tot = label("", 18, True)
        upd = lambda: tot.setText(t("{n} points", n=ltr(num(self.s.calc_points({k: s.v for k, s in st.items()}, pct)))))
        for k, n, ic in (("clothes", "Clothes", "shirt"), ("shoes", "Shoes and bags", "shopping-bag"), ("linen", "Sheets and towels", "bed-double"), ("books", "Books", "book-open")):
            s = Stepper(est[k], 1 if k == "books" else .5, "" if k == "books" else t("kg"), 999, t(n)); s.changed.connect(upd); st[k] = s; self.add(Card(row(ico(ic, MAIN), (label(t(n), 15, True), 1)), row(None, s), pad=12, gap=2))
        def save():
            ok, p = self.tried(self.s.collect, oid, {k: s.v for k, s in st.items()})
            if ok: self.team_tab = 1; self.back(); self.toast(t("{n} points added", n=ltr(num(p))))
        self.add(label(t("This adds points to the home straight away."), 14, color=GREY)); self.footer(tot, button(t("Save and add points"), save)); upd()
    def p_sortload(self, oid):
        assert self.team_ok; o = self.s.order(oid); self.title(t("Where does this load go?")); self.sl = {}; labs = {}
        self.add(Card(label(o["code"], 20, True), label(self.item_lines(json.loads(o["act"])), 14), tone="tint", gap=4)); bar = row(); self.add(bar); names = (("reuse", "Donated or reused", "heart", 60), ("industry", "Raw material for industry", "package", 25))
        def upd(who=None):
            a, b = self.sl["reuse"], self.sl["industry"]
            if a.value() + b.value() > 100: (b if who == "reuse" else a).setValue(100 - (a if who == "reuse" else b).value())
            v = (a.value(), b.value(), 100 - a.value() - b.value())
            for k, x in zip(("reuse", "industry", "recycle"), v): labs[k].setText(ltr(f"{x}%"))
            while bar.count(): bar.takeAt(0).widget().deleteLater()
            bar.addWidget(Split(list(zip(v, (MAIN, SUN, HOT))), 20))
        for k, n, ic, d in names:
            s = QSlider(Qt.Orientation.Horizontal); s.setRange(0, 100); s.setSingleStep(5); s.setPageStep(10); s.setValue(d); s.setAccessibleName(t(n)); s.setMinimumHeight(44); self.sl[k] = s; labs[k] = label("", 18, True, wrap=False); self.add(Card(row(ico(ic, MAIN), (label(t(n), 15, True), 1), labs[k]), s))
        labs["recycle"] = label("", 18, True, wrap=False); self.add(Card(row(ico("recycle", MAIN), (col(label(t("Recycled"), 15, True), label(t("The rest goes to recycling"), 13, color=GREY), gap=1), 1), labs["recycle"])))
        for k in self.sl: self.sl[k].valueChanged.connect(lambda _, k=k: upd(k))
        def save():
            if self.tried(self.s.sort, oid, self.sl["reuse"].value(), self.sl["industry"].value())[0]: self.team_tab = 2; self.back(); self.toast(t("Load sorted"))
        self.footer(button(t("Save decision"), save)); upd()
    def p_team_settings(self):
        assert self.team_ok; self.title(t("Settings and reports")); st = {}; self.st = st; c = Card(gap=8)
        for k, n in (("clothes", "Clothes"), ("shoes", "Shoes and bags"), ("linen", "Sheets and towels"), ("books", "Books")): s = Stepper(self.s.rates[k], 1, "", 500, t(n)); st[k] = s; c.box.addLayout(row((label(t(n), 15), 1), s))
        def rates(): self.s.set_setting("rates", {k: s.v for k, s in st.items()}); self.toast(t("Saved"))
        def csv_():
            p = self.save_as("Yadeed pickups.csv", "CSV (*.csv)")
            if p: self.toast(t("{n} pickups exported", n=ltr(self.s.export_csv(p))))
        e, w = self.field("Book title")
        def book():
            x = e.text().strip()
            if x: self.s.db.execute("INSERT INTO shelf(title,title_ar,lang) VALUES(?,?,?)", (x, x, "ar" if re.search("[\u0600-\u06ff]", x) else "en")); self.s.db.commit(); e.clear(); self.toast(t("Book added"))
        self.add(label(t("Points for each kg or book"), 17, True), c, button(t("Save"), rates), label(t("Add a book to the shelf"), 17, True), w, button(t("Add"), book, "soft", "plus"), button(t("Export all pickups (CSV)"), csv_, "sun", "download"))

def boot(argv=None):
    app = QApplication.instance() or QApplication(argv or sys.argv); app.setApplicationName("Yadeed"); app.setStyle("Fusion")
    for data in FONTS.values(): QFontDatabase.addApplicationFontFromData(QByteArray(zlib.decompress(base64.b85decode(data))))
    app.setFont(QFont(FONT, 11)); app.setStyleSheet(QSS); return app
def main():
    app = boot(); path = Path(os.environ.get("YADEED_DB") or Path.home() / "Yadeed" / "yadeed.db"); path.parent.mkdir(parents=True, exist_ok=True); old = Path.home() / "Raff" / "raff.db"
    if not os.environ.get("YADEED_DB") and old.exists() and not path.exists(): shutil.copy(old, path)      # keep accounts made in the first version
    w = Yadeed(Store(path))
    def oops(kind, err, tb):
        sys.__excepthook__(kind, err, tb); w.toast(t("Something went wrong. Please try again"), True)
    sys.excepthook = oops; w.setWindowIcon(app_icon()); w.show(); sys.exit(app.exec())

# ---------------------------------------------------------------- icons (Lucide, ISC) and fonts (Alexandria, OFL 1.1). Nothing to edit below.
ICONS = {
'house': '<path d="M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8" /> <path d="M3 10a2 2 0 0 1 .709-1.528l7-6a2 2 0 0 1 2.582 0l7 6A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />',
'truck': '<path d="M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2" /> <path d="M15 18H9" /> <path d="M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.624l-3.48-4.35A1 1 0 0 0 17.52 8H14" /> <circle cx="17" cy="18" r="2" /> <circle cx="7" cy="18" r="2" />',
'gift': '<path d="M12 7v14" /> <path d="M20 11v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-8" /> <path d="M7.5 7a1 1 0 0 1 0-5A4.8 8 0 0 1 12 7a4.8 8 0 0 1 4.5-5 1 1 0 0 1 0 5" /> <rect x="3" y="7" width="18" height="4" rx="1" />',
'leaf': '<path d="M11 20a10 10 0 0 0 10-10 25.9 25.9 0 0 0-1.04-7.281 1 1 0 0 0-1.755-.325C15.833 5.5 13 5.5 9.8 6.1A7 7 0 0 0 11 20" /> <path d="M2 21a5 5 0 0 1 2.911-4.544C7.613 15.212 8.351 15.24 11 13" />',
'user': '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" /> <circle cx="12" cy="7" r="4" />',
'shirt': '<path d="M20.38 3.46 16 2a4 4 0 0 1-8 0L3.62 3.46a2 2 0 0 0-1.34 2.23l.58 3.47a1 1 0 0 0 .99.84H6v10c0 1.1.9 2 2 2h8a2 2 0 0 0 2-2V10h2.15a1 1 0 0 0 .99-.84l.58-3.47a2 2 0 0 0-1.34-2.23" />',
'book-open': '<path d="M12 5v16" /> <path d="M20.001 19A2 2 0 0 0 22 17V5a2 2 0 0 0-1.999-2L16 3.002A5 5 0 0 0 12 5a5 5 0 0 0-4-2H4a2 2 0 0 0-2 2v12a2 2 0 0 0 1.999 2H8a5 5 0 0 1 4 2 5 5 0 0 1 4-2z" />',
'footprints': '<path d="M4 16v-2.38C4 11.5 2.97 10.5 3 8c.03-2.72 1.49-6 4.5-6C9.37 2 10 3.8 10 5.5c0 3.11-2 5.66-2 8.68V16a2 2 0 1 1-4 0" /> <path d="M20 20v-2.38c0-2.12 1.03-3.12 1-5.62-.03-2.72-1.49-6-4.5-6C14.63 6 14 7.8 14 9.5c0 3.11 2 5.66 2 8.68V20a2 2 0 1 0 4 0" /> <path d="M16 17h4" /> <path d="M4 13h4" />',
'bed-double': '<path d="M2 20v-8a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v8" /> <path d="M4 10V6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v4" /> <path d="M12 4v6" /> <path d="M2 18h20" />',
'shopping-bag': '<path d="M16 10a4 4 0 0 1-8 0" /> <path d="M3.103 6.034h17.794" /> <path d="M3.4 5.467a2 2 0 0 0-.4 1.2V20a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6.667a2 2 0 0 0-.4-1.2l-2-2.667A2 2 0 0 0 17 2H7a2 2 0 0 0-1.6.8z" />',
'check': '<path d="M20 6 9 17l-5-5" />',
'x': '<path d="M18 6 6 18" /> <path d="m6 6 12 12" />',
'chevron-right': '<path d="m9 18 6-6-6-6" />',
'chevron-left': '<path d="m15 18-6-6 6-6" />',
'bell': '<path d="M10.268 21a2 2 0 0 0 3.464 0" /> <path d="M3.262 15.326A1 1 0 0 0 4 17h16a1 1 0 0 0 .74-1.673C19.41 13.956 18 12.499 18 8A6 6 0 0 0 6 8c0 4.499-1.411 5.956-2.738 7.326" />',
'map-pin': '<path d="M20 10c0 4.993-5.539 10.193-7.399 11.799a1 1 0 0 1-1.202 0C9.539 20.193 4 14.993 4 10a8 8 0 0 1 16 0" /> <circle cx="12" cy="10" r="3" />',
'clock': '<circle cx="12" cy="12" r="10" /> <path d="M12 6v6l4 2" />',
'star': '<path d="M11.525 2.295a.53.53 0 0 1 .95 0l2.31 4.679a2.12 2.12 0 0 0 1.595 1.16l5.166.756a.53.53 0 0 1 .294.904l-3.736 3.638a2.12 2.12 0 0 0-.611 1.878l.882 5.14a.53.53 0 0 1-.771.56l-4.618-2.428a2.12 2.12 0 0 0-1.973 0L6.396 21.01a.53.53 0 0 1-.77-.56l.881-5.139a2.12 2.12 0 0 0-.611-1.879L2.16 9.795a.53.53 0 0 1 .294-.906l5.165-.755a2.12 2.12 0 0 0 1.597-1.16z" />',
'search': '<path d="m21 21-4.34-4.34" /> <circle cx="11" cy="11" r="8" />',
'plus': '<path d="M5 12h14" /> <path d="M12 5v14" />',
'minus': '<path d="M5 12h14" />',
'globe': '<circle cx="12" cy="12" r="10" /> <path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20" /> <path d="M2 12h20" />',
'lock': '<rect width="18" height="11" x="3" y="11" rx="2" ry="2" /> <path d="M7 11V7a5 5 0 0 1 10 0v4" />',
'ticket': '<path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z" /> <path d="M13 5v2" /> <path d="M13 17v2" /> <path d="M13 11v2" />',
'package': '<path d="M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z" /> <path d="M12 22V12" /> <polyline points="3.29 7 12 12 20.71 7" /> <path d="m7.5 4.27 9 5.15" />',
'recycle': '<path d="M7 19H4.815a1.83 1.83 0 0 1-1.57-.881 1.79 1.79 0 0 1-.004-1.784L7.196 9.5" /> <path d="M11 19h8.203a1.83 1.83 0 0 0 1.556-.89 1.78 1.78 0 0 0 0-1.775l-1.226-2.12" /> <path d="m14 16-3 3 3 3" /> <path d="M8.293 13.596 7.196 9.5 3.1 10.598" /> <path d="m9.344 5.811 1.093-1.892A1.83 1.83 0 0 1 11.985 3a1.78 1.78 0 0 1 1.546.888l3.943 6.843" /> <path d="m13.378 9.633 4.096 1.098 1.097-4.096" />',
'heart': '<path d="M2 9.5a5.5 5.5 0 0 1 9.591-3.676.56.56 0 0 0 .818 0A5.49 5.49 0 0 1 22 9.5c0 2.29-1.5 4-3 5.5l-5.492 5.313a2 2 0 0 1-3 .019L5 15c-1.5-1.5-3-3.2-3-5.5" />',
'calendar-days': '<path d="M8 2v3" /> <path d="M16 2v3" /> <rect x="3" y="3" width="18" height="18" rx="2" /> <path d="M3 9h18" /> <path d="M8 13h.01" /> <path d="M12 13h.01" /> <path d="M16 13h.01" /> <path d="M8 17h.01" /> <path d="M12 17h.01" /> <path d="M16 17h.01" />',
'phone': '<path d="M13.832 16.568a1 1 0 0 0 1.213-.303l.355-.465A2 2 0 0 1 17 15h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2A18 18 0 0 1 2 4a2 2 0 0 1 2-2h3a2 2 0 0 1 2 2v3a2 2 0 0 1-.8 1.6l-.468.351a1 1 0 0 0-.292 1.233 14 14 0 0 0 6.392 6.384" />',
'log-out': '<path d="m16 17 5-5-5-5" /> <path d="M21 12H9" /> <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />',
'trash-2': '<path d="M10 11v6" /> <path d="M14 11v6" /> <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6" /> <path d="M3 6h18" /> <path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />',
'coffee': '<path d="M10 2v2" /> <path d="M14 2v2" /> <path d="M16 8a1 1 0 0 1 1 1v8a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4V9a1 1 0 0 1 1-1h14a4 4 0 1 1 0 8h-1" /> <path d="M6 2v2" />',
'film': '<rect width="18" height="18" x="3" y="3" rx="2" /> <path d="M7 3v18" /> <path d="M3 7.5h4" /> <path d="M3 12h18" /> <path d="M3 16.5h4" /> <path d="M17 3v18" /> <path d="M17 7.5h4" /> <path d="M17 16.5h4" />',
'shopping-basket': '<path d="m15 11-1 9" /> <path d="m19 11-4-7" /> <path d="M2 11h20" /> <path d="m3.5 11 1.6 7.4a2 2 0 0 0 2 1.6h9.8a2 2 0 0 0 2-1.6l1.7-7.4" /> <path d="M4.5 15.5h15" /> <path d="m5 11 4-7" /> <path d="m9 11 1 9" />',
'sprout': '<path d="M14 9.536V7a4 4 0 0 1 4-4h1.5a.5.5 0 0 1 .5.5V5a4 4 0 0 1-4 4 4 4 0 0 0-4 4c0 2 1 3 1 5a5 5 0 0 1-1 3" /> <path d="M4 9a5 5 0 0 1 8 4 5 5 0 0 1-8-4" /> <path d="M5 21h14" />',
'library': '<path d="m16 6 4 14" /> <path d="M12 6v14" /> <path d="M8 8v12" /> <path d="M4 4v16" />',
'award': '<path d="m15.477 12.89 1.515 8.526a.5.5 0 0 1-.81.47l-3.58-2.687a1 1 0 0 0-1.197 0l-3.586 2.686a.5.5 0 0 1-.81-.469l1.514-8.526" /> <circle cx="12" cy="8" r="6" />',
'settings': '<path d="M9.671 4.136a2.34 2.34 0 0 1 4.659 0 2.34 2.34 0 0 0 3.319 1.915 2.34 2.34 0 0 1 2.33 4.033 2.34 2.34 0 0 0 0 3.831 2.34 2.34 0 0 1-2.33 4.033 2.34 2.34 0 0 0-3.319 1.915 2.34 2.34 0 0 1-4.659 0 2.34 2.34 0 0 0-3.32-1.915 2.34 2.34 0 0 1-2.33-4.033 2.34 2.34 0 0 0 0-3.831A2.34 2.34 0 0 1 6.35 6.051a2.34 2.34 0 0 0 3.319-1.915" /> <circle cx="12" cy="12" r="3" />',
'users': '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" /> <path d="M16 3.128a4 4 0 0 1 0 7.744" /> <path d="M22 21v-2a4 4 0 0 0-3-3.87" /> <circle cx="9" cy="7" r="4" />',
'download': '<path d="M12 15V3" /> <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" /> <path d="m7 10 5 5 5-5" />',
'info': '<circle cx="12" cy="12" r="10" /> <path d="M12 16v-4" /> <path d="M12 8h.01" />',
'share-2': '<circle cx="18" cy="5" r="3" /> <circle cx="6" cy="12" r="3" /> <circle cx="18" cy="19" r="3" /> <line x1="8.59" x2="15.42" y1="13.51" y2="17.49" /> <line x1="15.41" x2="8.59" y1="6.51" y2="10.49" />',
'scale': '<path d="M12 3v18" /> <path d="m19 8 3 8a5 5 0 0 1-6 0zV7" /> <path d="M3 7h1a17 17 0 0 0 8-2 17 17 0 0 0 8 2h1" /> <path d="m5 8 3 8a5 5 0 0 1-6 0zV7" /> <path d="M7 21h10" />',
'circle-help': '<circle cx="12" cy="12" r="10" /> <path d="M9 9.5a3 2.5 0 0 1 6 0c0 2-2 2-3 3.5" /> <path d="M12 17h.01" />',
}
FONTS = {
'r': (
'c-pjm2Vk4U_4s$6JQBxt?AWqAWXqDQEo(0?S+XSWy+`8h#95AGId&!l2w8+Z3#33xQ$}c^&{81KLTTxsjJA~VYfB4lpk<Vmgb{!Kzq{|#XUTRJ^iPm1J-vJP?%lh0@7}%djzSbgCBa)1MOF9%<(EEo'
'b0S5(eh)>_%@vIeEsojdDvJ8Q(-dWXu%e}{?B}n}*eH~6l%mo{8(NH(y~o^>6!pRlK&8K>)!VxD+6{lDkTMm%8-_LxjOV}Brib4@qo|n4H3PwMTpQ586aFq)vtirn)+aZ;PEjbHq8?v4Ix;XU`z&??'
'MLqp@_}wuIfF;*PGf*Cv%NyM|xz+Ty4WCfdGwBo+-??Ga(7?r~8~#O6PwWT!?HdQSjtk0BGJGEe{M@mDjUxlWD|b@VD^NZvX?#;~a`q0&0`>34zmHFhjE}|~x*UGT_^}jCfgtFA(8s74DvqMORwNe)'
'<SA026gjpb%SE4ky5m;#U1k-1Y{pLqW}ZMX!%(Ik${eMCK_yZmifXYr99BzOnlM>zmkQ;`rj*NKghFY3)&5nz`>UsztESMqL+u@dXae2dv!}9hPY*Nv)Kl<zbhKyt>@3THV1JAff1+aPlPHV25#Xd2'
'0;f5+iojX?y*&OY>X|V7y*&OY>V+`;aUTB@3i^)6ALsEuq3$H``TU%qZdsI{6V%;d^q=GLKc}9h?&a~H<MBVIULtT7e;1Gc1@!~!HXeT$kN*YrICUE(z*vHJpof-G$&?WK2s$V9PaqXZ5p-9q6upZ+'
'WiCY>%)RI!gPKqeV*bh;-SGt4AYg8!kB$6t_%|c;v6VA-q9vU`b0ySu9negoGAJ3)#Qm2V6HDG><kDnhaoBCjSh+AIjr)KORjn;3D=2StPc$&UL0Xr`<9g(gKz)7S5&D?6-dWU|5Z_x-+-{(cF@Loh'
'^3CWe=6U3_nw;oGP<Ki;`#F6WbVd%fDM3XNX<=#(ZM8U@qC{FQGthRMo5p%1qC1qMc3V$CsSNbk?5ow~@~#0(-JT(rYvl5JOMknJj?tP_<*OX_Rpsh@Rh8T(b`D-vQ*+6nBhw_qJt&)1;<`YR$wZQ0'
'QGbKKG->s}pw;ovYG`u~umE-A*1Dm311*;)qa6)<1{{vTy$#Gik<8lRRVd54Y~QDk*?M=^)?VCagOPA=p0CH@?D6L@iMX~@mTF84?j4XV_Z>bZQQ0s)@L*cBu2i&#*@@P$6<*%RR#=v&@Ii&>;xcqG'
'sdIO4Se-rv)CtnWEm=u)g3u5BTZujcC1_{v10|riUI%PF$i9~TCAI@zSxk&DH7yMU&q-dXw8IE?;tn7KSrm)Ahr_Z8QN6iNm)~H?t*OW`NZR|1ZM!SAwH8&e)H_*UyiKW+t<o7QR7#Kf22`A7mdWfn'
'iRp<QE5u2buA=;ETU?yMqi{6mXQXy4Pt7t)ax`g!SZbsNWHhC5qkAbCO@vnh7qM{aB!RQ|dwKj*)PrI8dwKj*)ZsAvaUTB@>QXYgS^RMhKZgEf(_-A5p!P1x%?T<<-N?z`0`gyq<sVCApDbUA{*0Kr'
'kehjC3S|G%F!NW=RwmI;gD#}<wvrPuSWIkb>kHPF7j4mItA;eLz?N*Zj=2f_-9O?=PaR50FE3zZXnGiHFCIZh$OuxMa|{Wr$#Qx~z250qS+2rk#k^MQm-h^s>MtL06|6qcU>WF?tzWZ-Uar)s;b%v0'
'g<36Z&eDoPLn&P^VNNm(SMT>py_$2@8w>T?RZ#Of7mQAo(%)lq4M_^KoBJ#^mkv4#R_|}H40g&ltm#S&uiBpPQI*KTs-9sEcP4UjeuC3;YqB&M$R}e-Podz{6muoWnfX1k&iIjn`9E%4P=6p}590&g'
'6rQ>8sI<b*50PJDL!%}cUMYZOMHj)Sf!7|4KEfo9;6kicAUo-O1*eN%q7{S|fh#%q?X1qtentODus@2$SF!leTV`b7bo^Ir`PrKV2ML~%!@Hf}S<pXOJo-wEHw*JVDki$k)_-dD-LU%i^7Wshd;|{j'
'2FfS8tzdQgaf-(t=db}P1nBHXSW;naJ2CszqHQ|?wh}acmYMwu9Rc})MIA|v0kffU5-VcI(>^+~Wu$ae<&xLu8SS5-wXd!X+KufBb&(V88lgz(o6lN$wL7eIaIW+}MnZP`Nhlr5=>f7La5TVG0X?X{'
'f>BKYz;M-vpbY!b)|oGUjP7FkkS}B>5tNK(^#?5E6f!bB*r1MZzY7}4i~zr<U}XUJM*xa*;FFIIY(&Rv-rWdP73lxK{Sh%1^uo-)+1WFy7e+)1^qCIEgpIS9sySB(Ee6AbQmP6V?9B#yU{|wmw0Ii*'
'O67;|Mq6Mf`F?uK)D*hcR-a!qSS)GZQ{xTRG9?QD^e<*g=8p~(i$@1?0`rsT#+=DXW`hK4|0{8{9k|!V%{(8H<s*c5(HS_$T$X5S%mrOmN7bH=im}pZMzRQ3WMpx+^9ka&I61%NkHnuLH4(UrgMSGA'
'46!GIC7kr;W?{~Xh<M||PLt@y`h6n>1ta_FxxWpzo^qACyvJ(o@vBt+9{LxK!AojtE*o?b^Kt2bV^|e3XcfH<2UsEE5kQ?ptBbgiSW2{=h41Czr>Ns$@Npjg3H4KoT7=FC>KKd;0l<F)ZTb{GiHJsk'
'AC1n@GJ5my%-ciAbFTJ%diu}wNk{)~Fpc0R3_x2i>4P=~R@$+Jg|^!5D+6<F+{N?u1@#9aZ`=?2iI$`hPY+x?xg6AlbMo+K6$<XT_S!wK*rw2mrq0f$mu%p3?AknanT<IG`hQVHbw$9&?67gvt^{hV'
'{#ZDVQEs<##8fJ*g(H1?0)ah!x82mWa%I=eNvpuHb~;9D>NmPp)>KtgtsDl`!BQI)m_ZW~C@EzJ%Ro$mQxroCM9R4|<CHXzC-%vV>JhVVi#F;Ua#ZNd5^;k<-B@`Z8bf%ylxQj6qcB;Yi=&bLe$zSF'
'Kyl1gf%n`Da6bCCLDF%&tVz!a=Q=J~WKEHyt^2OOe&3NPByQ^JYC3Y?<PY|;efLVJ=a{#h%nY`6nX_Ne9`FNUHu8c83LZ#mPBiI1@B&p%GNnU9qC=h_9iyx+%d)vOzNSXM+CN?A9PP=o<~6k_+yQ_!'
'`81wjt$(+f&P*4_tCcccR(iIf!r|_*WLu;IQbW2)C)bJ7vi0STq7IWf7xMrf6J1DbIi7>%poa3LwE1sSe}$QM=3cr3+o&vf+eq{R=8Kkamnqf>{gCCorJ?bbGL7qUzi*H0m!MnQ<w|8<e@?D6dwgaZ'
'*HRBY%e_QPsg_iBqOm4(4TX=-4!5-qPF3!M1!~n4lJtzOS&0raLp_&QR9xPJ4r3nbfWr4edfvi$%y!Wn4I~FTU?vMYc{7Rr0cKKUZ!#3GF3IiKS6en!hkgdO_ZVK?VUCF9sOBt?l2{s24}sTka2>na'
'B=~!I{8QBL!|?a=_@`i$&*6{r_@7XB5R1j)kMsDSz^av6gr5`CcNgX71a%Mbc)_Ehe@Nm4>`V!>@5QgZv4i>7c9;i#PJ6JIMX;js0BbqHlBbXt%%~!GU3@I(*yNKrPi+5S`%iP8*apR}q9@49Pp?8V'
'cXRy~6@c<e;wKP0zzaM%)CmzEqXK2q^{sov;ytbP)4nN9wb@dmozm5s%~k5D*}7?8T}eruZ@LaW$@omw8cnq+{1dJdc%|<M&7vZwRgl8QKn~o0^x%85S3Y^{;4FRYi!Yc5nHx|d^9fqRMNM{wq9&X?'
'h~b<5^|M=<=abD_w!r8+g1Tp3yPkO+>r?&g&Gbz~pH!SafziO~6w9eo<S@iddsbU*cC;96Ws`MvTgs-;A8Ph=IyUs=xH2jll&%i*7If5Hr$+@to|NwWb;t+WmO1lb)6Vj2o3v4^P0w$%(Mh3*#!k|w'
'ot(e=E~hiV6M=Vex+f-m4IUvq8Cu;45x7luB(=~bOgsAF%tPpYW{^JCIP=9wBOMDpK8MYYSH6VEDwI3n6;ZO_FMoOM%{Te-&-b+VfOItAIY-kX7;9?id2E=t6)M;JHU|(=k<e1CimWw6VEF_thts6<'
't5I6U>WYF^!`l7_mwQT;4QivJtj4-#6GEFmkf{{<9Bb}?&8Dw0RJNn$VOya%t6G$kG}OU-7u#7m)Ll<!fF4Llbi$FA7MsS`>kxr|6wCDqxJ%dop`7ZqPJ|q5s%nFt(#>l?n-BthGF54{RTC2vbUN~G'
'Yir%^4eV%a+!|PAXtLQF4TeUWz0uG)^8rYnZSSWb`ChI^o+qP{<psn0IQS_7XYoJg@MGvx!8z=YdF)fvx5KcH^VlEv%wZqru|I}2F13J{82UujLQViW$>R!gc-+so@VErp$3?pC45R!OkNrj89Obuo'
'>@TQ;ByIxOf(JndOyIxx@%YC=4{3lZOcCsy9<UPw>$t{B6(Oy0suW~$i;1O|W*JMQ-NkOrW}mggCzMP!x<E??zEkGbbQ!XXf=+K=mb|~Pd7DSTtemBsB?U%%od}`tA(dCB@#$jT7TeUK(h|KPr$FQJ'
'sw+(ubx3M25NFlrN;N8#rfN^8K&#SNP3BscA)rzQj1;TQf+Nrp7p%+J6>}))vS@RZ;cCq`M-;7!=G$WzI9HTeER_mfou$j?(@$1dyDQSA!A57RY5l72Ag@~iDz7iE(3e7UMoTN!d!m?)NwZX;&1EcV'
'k40<rI!!}?qt#Sj;Bbf?%3^TuP1UU^*#Rx7&dQ0`D3u!5>WW>>nR2B<U#Pd?{^*`PO<ztQ=f_3J*9#jLp-2)Q7<k=)_SH_nfT*on<8Z7o8nKZznyNIKD&~n`kQVv3H#KbYd$zT-Z}apR8f><vd>9ng'
'Mg!8$WP;t1LygHGx9oXR3%3KL&(ZVZT9cttt*$g!8nZlk!5X0J-_}sMNr84`=jwrUL%uY(G~eRi*4Vf$pi>dOQ)23%cbmAV;BG23{u?9Pd6w~y*N7;$dJRARJrg7R_{R+nLQB)V+giEdzs(;p{E-e?'
'DxmV9PCfk|*gF!<X~B+VWD^avDkY==P_IfMihgdxU7h|NE!CS!T&n{G1L@1U_ctB!);D;{8X8Watzu?B{hsC4pAIx_Eh|_P@C`Z)D&IvL6wD))?$X-o5_j!SjusxJI60d@&bc8!aGrLOfFK!EcJxbH'
'QKmChsIl&ql&Ho7&D;I{?G3#XrdXx}net2J`UX4L-qI4CkqFz5>JIfcbG2ybbW+P1d(-J4%8njS@fl5(DqXEb-<a#mpA0nbD)(+}uG;90Vpc|@H3p5kzQEOHRI3V|cK`Oq`mN;%IoDKP+D3X7w+Gv*'
'AZImS;jAg<0K+Fa_-j1eMC@jewWd4gus`Oo0ebNq?r|RX<Ka2n<2>%iYp4Z$fX!@P$OS;#u#JFO6YT~KATj-xd7)PbL%<Ze-rj0RHw)7f<ttL8sT1YM$2>{fN}E&(%Q|D0Eth7_JVjH@K&uvL4FD|x'
'p#?LpY5~3WPd|-|BnL(JM$lr%LJ@6;K1+rbnR(6!bMo$%;_R~{ZTIhNb&r|N%0{!bMl->@Q9fit$T|?H+)!M!ejvYGg%CtQ@&hVWz+N|AqL4O-C8}~0`bQKhnP_YbmUt&?Yc_j3u?JVHgLg}f4$G?>'
'-a28FvU?yf13<Inkx>iuFMn}GQ?6@Gxx334WVQr@NbjydgH=OYot7RC^Aq|w3_j=)?Ag9de+WHtDd~~VGVrK?ZlRu|Q$n%BHkij#W<J39E%39R^dO6W(nX-N1#|`dX%q`pVknH|gWyB4zElg=wb_3|'
'Su4>hw(O}laapJXWfJ{ip`Si?2EKs8JA|*f+E4r#L!X^3pk5-l2U*;79B0E&+=c|$+k}CY#x8qQN|iib6ki!^uXAVzqM{K!Op9m!)Y60KWMb(-wlyGI0Uu!lc_O<L9N}&dV(%Vi|2=Q+KZ?air!d<O'
'cwmDe86*bfsNa)vqzvE^3Bxb75G}O9FR)oLoyuAk&WnF4D=kfuWHTv><r9Z<CCMGxGM|ZV2O1!M!3$uOlDP=?!aiQS*Iz3u3N++8M*<}s#vr=PSLCmka^FsWIWd9sr4{sG<shd6^S+WUrg7bLGpYN`'
'+Vy6Hc1<nRE>2rmTG+q2n)7dNCc97A4%9;(c%C`;Y+3*YuzXi@^F`(57d5lX6*7~;EDBZ@+h8)c<l|W-Kflp#Ys}|t4ePaC%UQg)d5gz-iq~?U;=wTZaSjf4Y=T-q1vIW7Ye~lJopcu+JYRpniDO_9'
't+3$nY$5NrH!~}mBb(A@Y;ii<jK(&nv&Hz(%v@{U;`#VuiuFs};FpNbmk-4^@Jl*oSldHtJWj2^d!;R$R&b^f0vOhmc~$;CyU)#5=;_N22EP+lA$rtkW~;Lpn70J?Fn<oOk62(gcq8fO>5VwQnK#nO'
'wy%xMMIy3-gSk2s501vfcNete=h_B+%qyVqKNNtzMRjd2jRI9ilyLSmdK7rohGuw(Cq)V8%^5aB6z{g}k+;ZYdX1;jt1ejOD4bMl<iolQl}PQWELFR@td`+Cbe%9GGbbZEHBDY@b_Ar#yn2Z|AyX*M'
'6$)jACWlWVCe|A7tM$U1rwPkInA^dgi$~hozw9hnUlMExtSu_F`#Zf;jn-msT~BR-x7P2{xn&dRorWzQQ+rWSZ)!qYRY{+tHDE9Fv;+!WUUjvFNyd_rfL*(kzLwq1n@)}JW|FOVBk(UdSu0ecY)P3+'
'?bl2^iMp91_vj??@hvGriQj={u5HG2DuGTv&`AWH;w>a5gQ>s-{<uV(YXBmW(yocFlP8av^V5Mqdk6YATiy>N!v%Jp*ehHf1Z|xQCP<;@9xW>j)JYseeqt6AgTZ&)oZ&;3m8GbftV3Bkc%<LS*^7^f'
'U0~rK^YBxU12G3b&ci>(KJ)@QU@^vUAK|#e3g9vnGZH|s@`mez&ricF(t++JI)t+uE(M&>4h%tq_zRjkxOaNr{w>c;@7p)U;<IJYb<7x)^1&KwKa`U#9w`ci{J0N-{f@yh&sb*qn73@m8T30{zF?rh'
'Q5Jl|H|+A*Y#!IJ4;3)a7x?`J$QJsG+W<2dodNZPMTb<e@|3JS)7vh(|Is}c@85llPI>%sW`_Cbx#v(4%)wuQUyu$Zpl1W2p@8+oDIjqoWkzRlUXj?GC(YC*toY0H9XAAPN=nnx+A?z_S~{Ltjc#Ro'
'xDaBsDWGXGHikLZ!=Y#qED>OkiAVz<g~_Q=W$ddS-V#Iy%BGvtEj40^V#rwAIf2q)o*HQB-{nS|`cMX=tPi@8FfYA6M?rVhq1V8hV0p&<cQ2<0KjHcnbAjRaaqtg_SHt2T=kQ_P2+Uz0=db~~6H5>*'
'Ir<D*f}=^%I5woPBZUL~n0W~#UVu!@>vRgLX0GW%)o2{6Ls$tmqQsX9MU)~+XFv4N{lENWIE_m>n%XfPs4>dP?Hgv##hb~Duwaf~N(VlHD6}8U+_b;Aq$1ba>%lWU7ndG^P3Fk?o|`G74$;S>xHToU'
'o3@4GID((h*Yfahb8s9h`#1d_z;_Y&F0?iT7aXQP<lrh64u3DDpC@wvjQ$tF15aPjMer^nzh8v>9NvBo?=GI+_xXB4^kS()^cyT4;O`juJ)BM~btR_5@o5X==TbDp(nmW(e9*!$J}za;!|$v3^6s#9'
'9zvTbtP2W=INl6a8{)eyuz^A(AK@RuN>>>p#QiLQp0ZolBg;@#WuIxzYlIH7qRpGpM0q*wF054{O=A%w;5|voXhKM#@HI2d=m%u|C4{zilD@c|?F;m0;*a6CwX~a$;bN=f1PlJv^r;<B9Gl*Y+L-%k'
'_slcscZ~g2yct7UT|o!Vp7&N;vbnxt!X0GZ3!?qiUQaa=qNbX$qN1@H=7%@lh?@Kj4gP-Mi_|ZOgVFL7H@5yri8$F-5ctnH_`eC9#b3hXpQ84J;V<FwPf@qd;nOo5K8(ioJT`&;jI-dEgi(*<u}^GR'
'jF%Iz2ARXI;(7TTVu?B)zlz8I9AvKJdHI5;{>AtlFJJK3UjP*mC7AsjwAT$ivv|gv96>ih#@iv75q^tA%)e17Q(uMh=>IY&x88-!0_G*!-Fr>%4ZXCxi^=*+E4P<c3>24B>9Dfp_R{9k-9((TAml%w'
'-jy5d#saUczl=F~T4OY74jix+7FrL`?mC~*A0Jm=V6ITo?)OzPS>DwrG|D{nZJ^&;*gYu#4UsL(l)+O$Sf&g*DQVWK0@mzoYe1!G&h_cHxjh@3^9?PVJesB|F}hW*&T&*|G!>2<MQ%mDBfn{Vse65+'
'K24L2wOR|&ET{=&_W~Eqx`)qk+X^j>%yE+^r-bFW)s~Gl>hqg6`QHCj<uzxCEq>Jw+O4fyTUxrdPD{HPsn}Ys)mGTV%x-K)^MK|ypt)E^TLk4i6kwh}8cbf_G>*xa5%TICsJIXnpQ#2mlVLgO@p<`d'
'p)U3?bzG+cwsH1z#LyLZA9ExkpDiq|G#5$ZlC4rnHk({gkSi-zX1R-mdiC}ah)PIH)P@4bP?>F1s>rF!b9zd2mz++OXJn|-;#1>W({o@;DX&<!G_gEC->*nZZcRwi$)tHbT!zDPGCKaijnr4k=pg(N'
'_#Zj=uLzvQU&7;`qV|X3FX8YZMlj7|lacxdcKmMQaS4>g{kT`OfD;(K;|uu!XrG9cHTnQ#9hSQ$gxs}j5%V^RVonD^&fo6+C)Oo!HPIhw-&u0kn$2Cs))9G@tXZnF2D6Zz`5n5vu+5m7+_yZ{s%Lf~'
'S1%h8|C}x(<3f3k95NAhe`zFb(`m}>IXU(UjiN<XmR;AZ_H1e~7+WXG+}m`cLqq7h5_yiJQlqVO=HzBIrpZ%610-Mhr#En&cr5y$&I`y}qou8STy3`1uh!S6xkUa(t$SUg-q<=`rfsRt9vx~+46j(P'
'aLa5tp^8%#na?wCR3&iw+{Nj$6*j|wyc0_~h(zFDFz<qpPoA84=0E@8a@JlXql?X1gB2UhI(Xc{UKm<Wep!&SrpCcQ{2ImRz05_uxDfPtBb3pQKK}<BtFmKFAe0F7Ef%^CLmMFqeUBh6ip5o8T$sy0'
'gdJ!$g7q-bPW9})0-9jG#bT|)SpP-WbGd5EFc!`yLxn_#*?LbM7qNZ-+C-piy{ED;F3bl=OLUmU{rLAhj|9r%eoSL1=pgl)AezVhESH;qsMo_<dE$k|T6sc%^?f<4wRV9N7tcN0HQes(mOHY&V!8S`'
'RQO2efI;0Tk?OTb-AC3iv-hG+XDq!bvh?6w>Fs?XYdi?0LvghflDP&;h?PNRFS9d<l206b6wKk9NXoQbj~9!x+z9;@lwz~iKz~*SPcb(EntXuMt=|v}AIe!vW^>jqd*tEE*4|rv4>&c<Av6h|%eR@s'
'Xowl)vPlF-VKjV=oHg{DY^z*VBG)>H%V5iC5^Z9?Yn+2+&NkEJOdjZTm#Rpnt;|oU+UU0TmNHi^0MKO+VrIGT=B$quk(4!HeLYf)t!MrMf@Xr~O5prTCK!@mE8+Sq*=p!biA$mLDYb=b14UidEzGV('
'_#xGEma?1p9G`JM#~r+FZYA&&9Q+8>$y%<fIJuoWTdl`C-eNSijC;MCS`CKQO+JWngAs#hx6hWHZ3A<pZ(Q##UEh?CjYcV$mH|A;YbzZRiK9}BCwsDQ3Uv}a{+t_$6ycGDFX7>*sE6j@WaNC#`E<90'
';m^@IL46DRR{;Mb;I9wmHg!O-_guM6PIRJ`iF^4R&C926nHi-g&by67-k)>wK1}3|`yn6n17|&j=RBqGo>|q#>FJHzgYOo3y+vDS_nO|pjrW1x{MPBT+h5}-Sb@UXGt@kF8w(0H)@==X%E~;GNj;!4'
'ALh5aJw2u_m(%X(Y6KIECAFJ=0DAxHWvD%zZWE_DvUJimO~F8J>^X!dl`7NIs&b^hlJn3K!rQGxGr3+IIiCzQOG}I99BjPB{FJ``eCo$?_H#WYTD-4BR`AyAH|^N5>EhrgxW6vmy7|y$^ZU&D3VA-{'
'3v>c}y8K0Q(-uihL(k-R3PcKn)LB;Mlok$q0+$$#If06te5=&uEptg7gWjSs4SFCYJt141nVXi9t|-cP)M~7nm03!mJU3G+Tp>~v>aEpksTl8Akc@sG_I1J2!Bq%jRa}$if{9L1$or|?v&Gvly(Fu5'
'?S`SUqI|2xm~%~($YU(44x+~3Zbe4Ntwr5+wJTR?6-sT(eSuVQt)C&guQ*HlbuuUL5eXW-`lH~FXm=kYMQ>uehjC63y<0Q`j&@w)^IhW1GmaG&ZZsYS7hp+tZf;I@MrKxe|IDZC4$SAIcTz%e%E%13'
'pVhkE)xnbS`uff8;QRP79@NbIfL*2{yr<X*<tsy@X!;EKZ@&b?t1kn?J6c}YZQX({3kLs*?QWGmrE<(|?{ni>2#An~1Mq`w5n96MAhA9O)I;D)Irt~+s+Qm{;qgyl+r{HA;qgyF-WrdOZ6Jq_Ba=Kn'
'fiLCY2gB&k@pFP(2hZo{1a$=^;_~0hNVFgn%M|SR{*mc_O@kU2qF;fvAi0f#onbR`D3-Z&$K`uAUw+xtGt;{-n_}_VGUy?ufz5go+z92)GnRRyYtZZ4n4Z4D?-_RCSf)Q%;dGV-U-1sRO3daG*RU6@'
'Wo~u`0?xU=Ty`F94tb?>vCQPXmt3;{=Pw<+`s%&lhd%Wb^8xe9i!VZcB0c*hiSuwV5??6KO(>6<yzQ1r=Bwpq?0qsHqvee1niHTkzS(<eBhebwysSwQnYJ&M=Ju0ZmqO!~Yixa`?p}KkZ7UtG&hM_v'
'v<eGLbM$`Y1R7Kn=4vVo%c{mok#o><oN4y2Efi@o>x7aO@)9*V3N9t#l=K_-JQ4MM(w~GQ0uMb;^g8iZ*_O?4_~31p^4J8*J{|P&X59C%Uq{D>R!pJnHZA%q^DqpW6jaX~qusU4hTd9q1IQSs0Er3q'
'8S>!@!%OO(dFHXFpXSTo*j$50pA<cZ8U#xq`T-tv3!e$Z?GZ#|!x7^k6v}@fk>zG(=O-p6l^HFC-s1IfN@coJoSIji=dEm@J4M2@taNdPN^RHb3`p(F&P`hGNKP%by#V#)pkJeHf>?-b!S-#--1Zi?'
'<;16<{LWUd*Vo(X`gQd-waup1SS*5ANQ*L7syi!8mFiN5PVaE&bq;QyuAc0t3vnz0uWeEm-Kl_m<KX<w3fN55p?l}=SOBNs<I^Ja5X5oBc=eB$`P{lOEXO1oB66s!?&8|~`XNVtSDrevJQvcR%xw<l'
'MfBf1bz7OW-kP~0xqr#h%>0~eV-|1#{S0d->c;{b9w$K<aE&7Z+v(@w8(vd+2pmg@3fiF);diT@%nv`F{>#YpvZYIdL5v=hWM<}uXwlEk(W0N7DGt#h@Uzpx=!6z%B}k9@K=3MPWggaH0X(&dqFFfb'
'h2e@wIP(GE+W;;L!B4-z!f`tQE)R##LTnjHaZWKuUkZ@NIk<<w6%p|N06a_ZTOL1t_CIJT2lo)TVh#?nfaeYc#po>@MHnES3DIQIQ}~fC)KRmkQZ5#^q^{7nyV33uU3IV3)UQ*hD<sx{9BpE9@CwE<'
'J1h7tP!WR;z!(e6qofF>2IGhx)(b290Hc|e?7T{{b=t%cZD%>sm3L}K5_MV;NFB|qI3Z7l#LPc^ojP5oPnMSuWILCNntdNydK>VP0DX{)ZQW+O_3ZUa$zZZt=hv%&dYLhJTNYfry4<YH9I(VtBlR)V'
'7|qTuI5r;3k~}o>@u5SQ0D6nb2?jAf^tFZg49gt)f;@XBpwT1~&%u97;Kp$H?EB1TxJ3Xrv2bc{2#)IoxS4~uadfVWpuZGZXP@EV;q*B;(77&*evDvgAOscj)B&1GXkdMzgFNjRWTmn&9BTl98^hsj'
'Z_t0{X~zUE;-EePWogG0UBuJ=kf$97G%|VGAM&(0I7?g5#M6!o><ZB)P?mOF(Jr3$Q#@^iif0RX+E4McIXFjK%F{;mhdF2gfwHub|1geiFxSwx(kTF~=lbpEObZA9g1{TX;ke)62?z{t<ofLwq5h<+'
'3A||z4)Z%lA9gMEkbzrFRZ^`mT9a+cxmgC*7Re|SH4{eW^9k(ISOKe#MBSZXpXFhn>7~Zb5>t;%V;(E;ZfMXkzqJk2=PPR`YT>C7UA<N8%8<*dVo=$NttnYqDe#h~W@e_QWM*DO{$^#N7)Z2DOX`tG'
'RFy+T%$LkHIYn(wQ%|KXs3=j$?Kw-A3@0U_@nDeoJS&AQv??<-H6tSxe_{W^Sq!+vf+R9O#le$NGKeO7sUDn@JYeTX?fEpxc|k&=_iTl+dg=^~%Q|1_1X<&7mL}eR{(_>|kr<&bOQ}mk<2FKH2pq>I'
'BlP70HRb%Z-~t*E9U2S3T^jIY!_UDDkoomOc;jYbde6XL&X>tmWX3*!R@rGJ8jo}=bE1LS5MfZW{Bl!8^a8e}VeBora%Md-`j16&IrA1>%`t>$f(2ZKY8Q~&t4R;0;a#19MXTd@S+tg!UlRrvRKU$Z'
'L_-9UFpCw19tv430&fV1v(g~&ki~k0hgTDL(;S@h1k>oHY}V2MPKL;#MN;hfJ%p+c^oypB_912kdVT#p<7wkr*S@+JbR>$D+76|#%u~UO3?J?Ca3V*34z2rn1SL*(;RM;JGo2<70)Oosf8R&n=iu83'
'ykh}8O;E|<gMHuhERS8uVG}6MjbUK-7iN7}v9+b~{za^*FmuG#=erFFEh;)`=A*!%jjZmNlV}pK1+dSV#`>1gVWkk;%HLnl+{qC@bwp7j=%6@OL2#5EYX6eVi7UAlOrqT^98D7Vss(T}nYmW7Z74n*'
'!Y0sF^Poj!24!*Mth;#JCLR}{*w)PEL>+^6WkGbPbfM=La=a301zB0L@p))GG};;lVa0&f)=xKU6XW~imf3~^<%6~nZSyp0l9t+*`<5Crb8RD*`oBedd&|*(akai%vqD>^tX}7Gt*b^f!&G0~?|3WS'
't}$eab@}hT2VPs~3+Kd9*dop5M7NOsQ&9zw-`k8m;5pwg`Wv-G%Jye;TF8|=t-a8uAps}==WTw?W^z7p3?8R~qol1XAc|&zXLxENTN|=#i!_9^oNXs@o+F#iHB_*PZ|EqtJoG?BTV^ILA?I2d@dGWK'
'Yb3FW^IHIp_hXNRwTv_~+}9VxL%Wh84q(R5vJYH%1K5_IFT>0(+`RMRGGuG<2oW^HxEW@>S9*rJh=oVD5co(qob4+DU(I>DRXjYNz}L*d*%26BPAkD?=20FZ0TRH0@THy18i@i(rE*7+dE+cvEl3#Z'
'iyoqrbSk<4bhFsp>NjQfESI^O#>%TUl*>-b7g6Aj&ZXj<Wx@Bood%h^b7QG?WZhuB!P2?8^!-It7Lxa{%5r1xMc`Qg>ufcrjqL3DwRl&sN*ML!(=*LqqZLt6#MFMR#=I3i#-e1TO>tz5xv4;;&#*|7'
'7Ahw@Af-aimk_MJ=c`Y!#tAHowPx*tH7i{(J?CI7))cI(L_HT-Hw$hC{xiTHTB$<J`-L#fwetM=JiQjT>wH)w%WQ7MlnX2{0yeO7o8UNlmV>`Y;2Xo?Y>yE57z>B3G7c`dnZP&A!Pz~1K@7x_GKj}_'
'hW10YBPbnxSE!lAi4tqgum?ADMn?Z_X3NN;O$s{cnVDP2yaTmdOCnad76tg|tS5Yy+M+qf^4%N%a^`C3!=&TSQacv_qhdK5W8-vH4Ln%!2_fPB)>+u$f*V4>79?B&wZ3y^uD-&Z?Bl$%v++h07Q8mr'
'_ZCPaCA1ljqjR(5qqm)dm9q<o*ECiWKtm=uKlljZJVD%d0N)Z056KhYQylzh9xf&D={Y#JLbK2`M09f~2R`|0;hKkA^gu9qK_Hc2pg_}DnV4JhSUa5(U(pJiVTbwoN16{bnOZj#>j%{O?7E!3wfe3y'
'<{GuPNo`q)*E>a0X@P9nie*Dt*?7StGz~YD4f~`kk_VP7ZT9PmB^-bM0RC(+qg2fC=fqo;>`Ek7<qT!^C(^OdCt+Ntgf<c8B7B5dsc*ErXrRE<Vplhr)ZQ-5DqG9$Dq};xSzA|<XX$itZMZD>*u~<m'
'<-@o2KaC@B*Qm?8Ev_a{p;T-#rKibLlag$y*CwXwTZ&9I#b!~8N@tU*Jc>}8T5ldMYP-lEVcF<eXiYBB^FlTv=oT#2lqk+a2xp$NY)A6ft!cNK+Fiz0!hC;G$E8)~=FzdWS~SUX{4#Jn6Gt>nVlH%~'
'rsN7acJmvZ`EAuD`RNh-5sl+keC@!a2s~-oV$pLxcph5zUA0(0Ptff%_u<+Xc55(V^=A<zf>!S2v@##v$-)0Y;JY}u5W`vd5%@*n_$<!^elZ8HA#`x8?Y9Jeh_kPch2T+M0>6@j-^0`S7J*;I(V=*_'
'pTMu?;NCF$n|b<i^j7LHPk%E{KaO5Q9p>q8=IO^lPU~Tw{$`$j94zV%!#b4EhrU<=Gl2w;&k+!Mr0*dLnLr#QS1fiwpNO7j{vICJHj)+jn<LB#N2{@Xs?t8J%2(Iq8Y(p|XD}EU-e#xoAS4}G=@sR}'
'#kJD`Y3iC(p~|N#?#iNA9;3V*kGc3M$obKGY%jyrR|rqr;3s;m{1_&9B3Oiq04kL6jlknT5E+wiqA$mKJ&v1TAJ9fGSsGQh&Lt~W!_ja><4yRxy34%%`5T){*L%I|Jl;*$+%d03ytW5}u+U3bw%k&t'
'&U5AFI`h;4OCpL-K+!QlSzu$0Z*^h88oz(gt4iX=#kZiH7FeTs@W{QORz!;6d^x8bd}Gg_*9D{54_rsXj))v{eP%U@=7#g)ioqNuT%17>s@eJ=-om^skkR;b9(%}IFXktwL|B#ZlO&IHUNvM-Sk@o6'
'wDRKSri&^^Y(rNL)CWE4%3cTNr`eldsa2I5uVLQy1aIlowy9H8Rnq<g)l~<2Q3dl@=Pf}G%Jv5XuD%L2aHvt0Y1M8yiRu7v4*+l2*HDrb%AA*hE}T{Rji2F3fj(b`L($j^<C|DREYp)<9j@VaH2y|?'
'n}a_<;Ma!3IZZvuTbUTJG9kF1z^~@;DL4y++j#>o=j-jf(NDwnC*FC3x95njl#chp+4aUkYN6#s+`Th*&!fw(7Zy?v?Qn8@0{=G={u5CDY%d3Yj=*o8gL9G7DnSNB{!&T&*~vv3@R}h!)*!TV&mht&'
'l~a@>AS()iT_H^2yxsUvNMYu8co6)+<dY|x`x`C3a_>N?q->(%D)i7W8$O_EK7bGusnU~VrkVm}hs{*uFV}jyjp&t~zuq-792Q+gF9V0%T)X*9j3AcLMJr~AIX_EfWN4C@rl1+>!gktB^3;U#GtDJu'
'V&k1#!@JCOMq!*`7C94-cxQ>sq;uRA;}fSYoI|e1<PqJBPThBYY~wz(h5Gse+rV`yuL9h71N{TTeJgn$j_Ymsej629e>Dp};M-jAby}>rkbYqrF1T+JaR0<|{S(fs2R~i=_4xf}y@VU_O?nEq==3#_'
'y~RdNptnBYtp&R?bV2q)ae+1?)RObG8)1xd*#$2Hzj!tyPfWDT8HzJ<m>aSei}FL?OKLdBV1*e&J!^q8!EE>pzB9+!QD1eik&SR!`#j!W>xi~7_`-tt75&|rRU{ZkB8V1&1L)#NxZ%8`;GD$22uYkN'
'S)^jLZ7#lhW+q+;m+k~`a>2P9lKJtaRO}?&9Ln9G$7ZfObMD4FP$S9RfZA}@J4^D?k#|UOJQs%itO4e3`bzW<Shd5f)?yH_9tvzr#To>xj{={O$`N|59ZrrCkU&Lh%+9E#OQSRLOBKSJzBT4#({Q(M'
'xloxAvotOWO?QgYO@?f%OW7f^xob`K8iP>G+%0Wt2?%x71-WraDRHB5Da)6p<f~Q$TAL-PzCgXwSY4i7;VD$tdsO)~D~;AmDB^A14NrRh10<-2_+#z-v4k#&XA#%Ok9u1*J!Di3U1%%rVf#Nl9Si=#'
'o22FUV`o1Q<dSx!f*mALi8ELU9E9Lo5F6Gm&{<IoyNwtMsJ$I(*y+!3Uz<E;(H!f!e0$V&J>biC?-{C-Rw-6phBV=gV#lqrOf$!|i*Jg*TR#$vPLSDUjmrF_e%=F_{ea#Lt;vP#a0|PtIS;1U7M>@Q'
'Og7Qp^W%$;dod^J`{*9<=^o@(+)C;L7A~kH@Q1?TTz1cg;h9Nzw~@eU0uN;-?L@n=1;g~oZsA#0DU0p`GA9>?;Nd|OV!{M0e?WIB7f<CL1p<9Pb1j@lysWb?en6ls&@lGJcIfbSPoP|_$_So?gV4S#'
'h1aS0O!-`}CRsQaEbRCbXT(7ys*@eRC|+M#v7z|5&n<Q9^d(Yv8J+vxJ0VfnHSD?5T(TxV*O-}U%GHk+v$1LVTA-WBX4s8{B61==^oH9g3OkN7EcjNkwpQmH+EW*A=x?@IS}jViI7iWPJS@#EN9<^F'
'l&mV#ES-oJDIIxogD`ICSbTgAs5yT0DRQTPc@^$(h=Org!tULWz6?FE$3A*$4;_O-OiXygokS)nTo(x=%s3i04>X$0jRU5lK3B<xtC}Bpplwf0rdejI*BR=~a#N;Sr@hMA_wRw-T36m^1zx9bz<SQS'
's;V8UynOV!9<6=A>)+I%3tC!jlKk}2>GsQQEynbGiLy1Pvf<jYeml}=#r^47;qf<^2WA;KuiFWG*ya4}%H~?&=GZOa@rJoGUQ{qLNw`oTWH*LMBaW3{87#N;6zXf768F?S>uPuR+r`Fgaeh`|?*@yq'
'RN3+P4bjV%#pHP92{)d4ctBIx!z7bkQ(e<UdGUxlucSd&vZ=!w%ypEjvW;S~K@7BVgeHx%)|r72jiQ&vY!;fTCcBE;Y#DSYuaMO}@N|Dfo;Sui^9OX4%%$wkDEp)(YvI#G&<;-g^i!U;!VF1`LtCiG'
'ST-Oum$bOLw(FMXnDtmWDvIl?b%Dmb+?rscW^$uKnJ|~B!n{Mrz?o{?e2qO*r~u*{Do_DDv&2GOqR3AEM3|$>Oj^>>GP%NWWt`Zdi;kBXeMY<$%m~;Zy{@7|pQpNNIH;?w2;|WfW3}pe@zPlxpK~dm'
'mvt!$%L8*dt+9L-<^gz4Br9F9ET*8yHJ6e3f+9UjmYbcJ9zSt=NQwe0*sdROnYfQq16&r!wE`u;ALigcfjm5#QqArVbkME92b{CeVNxn_93LOlqgbd#VM8KZi#Yu;L6T)oky)!rKunkl+1K5%Zsgj!'
'2n|~Q-ZRUuJpSEIP@T*33Q7y|CK1H6E}N%6la4NHg!+^Y)`%xki#m3;W4*!t0_OfCaK8-V2aQw*H><Mo@91yR7|uTwJXTaIuSCgOrRH?~*J>Z?U}xJjLw;iL>o=C>eau-#&<!IU=R!2&({;mI%%?$o'
'z46aAIeV_jkCUM9*DweXt;Slq<!jo8P{vTm!hv=8F*yf>)$>$d&to9=eT>)hSYFR#;GBpbo&*06^ql~Il!N~WGE{L)@+5j6;(qb$Dk<zSr!&U(8h_z-jMxW!X^Tc4PX;Yc^c53bK4e94i-a19_j{6_'
'=3<Q^d`e<?tns{9Krdg1CzZF(#z`oocn*eGzX`oBC;{0#%h`<ksP&wmHBI2ZoP!hp=s$uD=mg%Q@^WX;vYrdSunhU{bK62-V~P3+&>t`V`Rb)h`eLH*x~u<++9YL3zNyu#kh|Ngo_(Hzf-#M~F3V7q'
't7-PBwKc1^Gykc%VPmdOk)m*<jE~C;Wy?jWqNHSnrOIllcV-*(eJY8;kf{_4mnGyHd}ec9p)!T67n!F77gN{4-mH$jw`d`!{Gbq|$mVSYMsk@`UMvYQ^yHS}@>q#J;}$#-JT;HGRIymNagGmER@fX9'
'9~%rsDb+J4vE)Faza|omMGee%3H-O1SAhS9gEunMWHiJ_<h;iQ9^;_lIq$Kl0Hv0&y~5K@qL$320DLKy1A2_7odl3~_}uYqo_11S4F}Z_C`&u3t%hg<OFIVBCf|u{;rnmc=+*i1N#X+qQB@FK&JKAn'
'WJj4lS%Dm_KnHif`tA0vyWiY5^3$uE8xQ=Tui~!T+(OTH?tLz|sMTg~E0P4$<*Mb&m3gB0)P(WGw0IcH4(6JudYI)Ucq|9l^HQ)P3P|DyUqdJ+@W(Vsp}6hHb(=lD$!|T-iGIj5t@-i3y6Q`h4v36s'
'H+1h;n`t@;@<SZXCYOA9FfA`XU6h}fhEDVSiQ7VQoBzzowqe!_aKZ_~&%L}Ff-{e>F<t6u;1G}eWHw*GY!A-|e*kLzDeGMDjs(eS{EYq;mL&MI?8@dL@(cxm;}r~nt5|qgKBb!ZENUNK5rOx^=A2A$'
'<*tjMw-k+&XD<jmj2?kU(7P^z-co^?D|Zsg{h6m1gT_hr7z>}HN8l0kP6E9@^Ymf_=DBh>i<6@l2jzAxfU8*ee0t<}mR=mt+l5a-0C*$#VJpb)x)YzOJrMZ}VKUz4QL60hB1IU3zwwI{vRr4=iNe!i'
'1y?$ooJp%<#RjQbojB4v(`6er>V^smhIEEu6y@vCj3jDQ>`x*tVODHc7?!8SC+10UR^H$+TCqHFYto7pNm~<_Gau@^ycjIag9q3E<-PX?ha*#T@iV{BmXDw<G0++XWD1l*G`t<pA#-ulxpc{I+Qg{8'
'ga=cZhc3Lqp;#(jn|-s!v;7~{NLK9c%+DK+`iQ{aT>x(s)baRn^flDB5I%vw%fYYZ;dA&Z7Jq&{d^r_cF7!LT4-|fX2C~x<$R4Mc%sOWf_!+VX!?Uex7LzXRUMyqqD|aX%dx1#PnRl^B7fUFbr&}?Y'
'|L9`iKL+AgGT3MFkk}l*E(&9Qo+d5Q6#2a5@n|)6S(^A}oIViNJo>MTG^*^LFJBASqOjIPHgoZ0smRuGz4r{!lK;-vl4$mcu8$UI&od+gkHZ)All&@zPv9TThlk;-Sor*U_;T}pXP@k(N4Td%m*M9r'
'toR8EA>J9KsgarYXd$zeJW&b{cdmr%PGU%jkND?Gg|LfnWS<trC(6ywtT<DQ`mZCOpgL5_hoToosc~(=@Z5+6!D{y0AmDxzwC)r)=N%#WE-a52{&^&v`2e>z9G^U6is2s-_~(&uRyrJhj6gck%u^3x'
'heJmMgFNkcYMQ!>#~$Qqhv1R(6q#Q`JvM)Sg`S!}e|;D}zlQ7po?p3fWQerReB^817z!IJ^p7IU?zh553bT8jVZ}BRcL7Qc8xpOH=ze4iiOxlHE$HDmb>p4Y^WpW(3EE-LwM7Nb+zRy~Va$55N+r%#'
'D$mxknSY%zzDd7HN@t5zq4tJ(II-Z#JhoVm5;@HM&dG!C(OB?s=E|Mm=_R3qa7O2RxQc}@(2x^6y(B>m{2qtbqtTZ{Z6|w3_?%`f?1Qwx>gqCTA6XBcaX$&~{aA@*ATm~*Plz>z--F=pf^bHhcs;i!'
';!>ua@Q2>DY=IpZ9yv5}`ZP8aPo5)K`@2*{x+Nt(QMe>VzjRre@?g3Wo{!eYEJ;g<Pqm~g<1OT2<#(C%unjM|Xr`He0{(nrz3`ZxGTq}z5K2YM;e7felTd8V&NhpMrX*3ke7Q&}Oz?Qpm1%!Eas)>j'
'3*fY}LvWMovar);h`NR!P=JQ6zV+6tuetTsYdX8SI^jS1>7U+z|4;F&^RoT>_UzfW|1zLu09u#OtIqQ*_Rh||H8p$Ty|#95hZP^UZnZb$=Qq%+>JIdDAFQi8*xhrWZk4Ui>*=@I`aRx08#zJcE4alB'
'^P91N-#LbrsPD2XuDI;7Lx(Oimr1LutE+Oob3AtyPId3yvuAJjR3T6Ce7Wvx!gr!HHSX~HcQhFA-Esyae#cyQcOR^;KiJ)UpsvT(?}d1^y}!)c5BHp7F9M}-_k6)ktH~lcB&SW;en)NqKV-w_8^cKW'
'lJ3M9J}be9o}IEiNq5fNLu+ifr>^7fcw<jiWvSo`Ep9;iE!O|g=pLqvkh{jpP^$nRa(n1fLNOBmTSz};Blw+!y57nRufq4(0lo?(n~860aztDQM9%e$RgnWX%xbf@(6~0=RCIYDu%@uO@SjQO)|pu}'
's%e(!%?5Rw!LDnt+qM*ckT;C4c)<Di=p@MZ9CXv9YO7JRQe&`hD=k@R^VptQj`|rVD#$I%kSo>lR*gaFHyT!3o{|mX;~wyn)Nn)AFV01GN^2`GF^?IIMORc*tS_!D{&G3`$;|s`t)@kyw-_|7M#Asb'
'q7#Z$gkOj&(oJ;l+3Bj#up+<MZWz)VU6=Ua^lQKCou%jyBSgq0^}#Y+0}LB6!=sj`vR5_%-DRL>V(34tWpgLp^9Q=K2O&v;I8q_+;5Ofmw(|WZvu2ImUZd`AT>Wtp+?0l%XMp`1V+UKjBQA}sTc(f{'
'D2j^9KTr>sGmIK)Nq{?HKZgtd&Rz?6LIM@Cc5ZYB>pd6eo0Y3fMz6fSeBkwD<`Hz?d&$T=zYgz*c|+yQj27x>ftC!PXG;!z?Uo4PRAVLR@A=eHbJkkSXRL+BJ|*o4-GV!9hqHx%BEIN(*@qKfW}(0T'
'd2H+lt>|$^ryGWQ>ikebG<!Ro5zCD$QbH<>h0{hv|DAXn-MxBjtQzBYjQju{18nde=q-!UuRas~G@$PV`U^^=@g=ImOW>1Rzk(COkC9WhKv6B>Hz{yW%-PuOBYe=M^G})aM%#+UEgs*tX3v!llYZ1z'
'(c07!Z*baD&@pD09qqM(8uyn}tSi*#b<33HMJ_KAMA2|CBRRd@3_X(%9FqD%TZfBRCz3k<C|asFC)bX<J(CUYeKw<Z*yyjX^CuY{<`w8Z#9U>A8`=?D;rc?oqFb&kFL9M30eF^UBiMR&K>J3|zkR2_'
'Y5TO$zM@e3&RyS&=d4e5w)$ww3GJ%^%bQKkX=C>)L=hKa@W<{7BDXQ<CAlqXf2W2P50sUUI7>FwbnXsR?_X(~(7kQ+%aih)N}VUKnsy0AWm64Sn{(J-xwfF`mi6ODR%WL&e^-?%L?%_bv{dJ=#GKfG'
'lZvm$Npv_Tj*_uOI4RAmVmYa2IavpsY#9F@=Hx9^sZwN811EZS6??PeS8&GX*WyI-zm<stIH~@6oW%YwIYDr`21RF+yKBk$S8@cSD^|V)mcXy?Le3m!+z!WqA8VWW7QNSCy$P4Vwkj1gIkJQZ%`pGo'
'g%lEIza0ivCn;gHkrMdUqD>3x=srgs`h|5wmgt--As||YC7MN^R}A@Fv622aE7kDZ+63Vqsk?Hm%V{jFhU?6lw|eWmmcoM3imK-3>gwi}s?zfE($YYHep=t;vepaJR(jmsW>a^GcU79G!RCZhC-#)O'
'3ca2}mj~%w7K;nNFlQ!iBz_alN-EbDI?bM%vTZHR+sf*E*203dmDMfHH8m|QHKi35r5-qA|7m@r%T|{rT;*~1m@sF(!VqU}SCQ9K1O_mIGd$<6{f3;a`u`#`GiNit31>zBA2_24XJw(0JIy){s)!NG'
'oAnfa_25v!W?eA1S?%wDf!kjez{ae)^Ws4DzLmDkx_7i-#Y!O=6eY=>dtl&B*Uulgv{~xbmsD}17x>V@d{PV^@P+fS@%;G6JwHC$Kpv~VmOO6$pUMOK4`p9V9>M>eJRlB{H+vnr30Y%eXb*J*e2<>J'
'ojQsN;JcT?`6LOmw?h!H7`~U0@5^UzKz?L_?>_2g_`VE&A0qgE^1F2Q8Z<zD50IOH<v@QEvcvas@_h;5R}lOPf{%ZnB)?a}4Z$?wXB^o<E^zl#M;afPh>18EiFHFPp%e~~PD83T$5n#pSmbrMt6R%k'
'`plgrc_o?GsP)NtVuem4j8CZWE=h<@(K#zhJk{&_yn~Jvi4W=|$<j1co=idNW<VBqz@C3PIjb-f?1~Ho{Iz{(s2%RE8fv$>TsB)l0lH&saB!2Q*E=}osr3hHYXkmTm=j=k2_$)#J8K)xVvYWOYYV;%'
'9L^;{_+%N7>z%l!>3J(GvcSR*z&)InC6i>i#ZpC!&RwU^+wcPOo7d6|Nun%qdZ9SCz?2)1kC!^gN#rxoE4SgSz3DWL?=UwFRtY%p8~dWo+g_z<63a!d9F<<Lc8@=R5~e?jE;JWbWu&^((v_0jT>X|J'
'!w$Sw0}h9P|3u6`oDO6a!eibLy_ef>ZM<S@LrF=)^XTyGnl(j3LoTw$h11Xn03V)7nPxrWMf^pGVd6VYoY&~$6?w}l+SFARReP>1vseuLsN!|{<tYB;6>lX(FNyLvbsl+kiaRY!otGn{qXchxa@pJN'
'W<aCvWHlsoI~XJsI3iBaVjonKg#s7Y!1_~kpdvJir9DJNn)~67fjoBxuOg^|=t%q$UPsCXB6WoLAE3X7@n4wf;Wlp&$r4oh{jTrbT8$1D!m;SRZuY**8PMxH$vv#bkT%7pg{5{aP%KsWahU!_saUD+'
'uCMPgs&ZrvKCRKHgO^sJRx9$<YIJ9zB|ASM!KrY1N}UQ<LV_{JRPaxkBv&ra&4D93v$Aq>va%#Zt7l+Daq^n}AC9Q@bBri#T~Ic<3C^bjk%QbM*uEeMb(B5^5HANwKoV3({|q2y9Ar6U2l(m70pjBz'
'%K&GHl=5>BDawSKNiihALF7<s6QNViL6$(N3W8G+hBHZUuro=d1CVk0XRLHu{)f^*Th3*0h<tiMKC_&B`iXo-siSZ!0V|(TBA-!I2j>#A@);%a8A5&m;^ecM$Y&G{ky3sRM~eE<fPm)YGeX)v1UDwc'
'aPnDA<THvYNT~|0lpKw~DM?E>`HT|ztU=>~xc?9G`T4ozLm>uE%ty`OiIW>Fko@!R8KwsZ_^|B2uF?#BEK0>{5~ZSh**tE#4Ci@s7@sbR;m1!!VoAbKtsoda9%B!O@lW=?soCowy9pkorFSg+4)$Oe'
'Zf5%s?16w}i3x`fqNFRY<Zdwi8Qh7*ozmJpLccMiWS^TvzXmvDxdho1JXVNd&&fk(t8m?t_}JKlrQ6qNdJVbqT4jYDBo&*mMA)#}QM7qgW^Y$w(#H6BnJle+W3hc*dj`4P4BESk{yWS965@rDyk_g1'
'1;l&)IMWYbj*!A_9`FaE0Qd!&+mtnun!6%Lzhe2SgcWgFrc$PGq{`f27}4ddkP1h{CO0aUK<eJJ&kFO>{4Q;iBui9MCb4#S^O$FG6H&2yqrbqHrbvDESyjM^4>*Qf*S>`NvEP8XE+6OiklZx^PUo3B'
'd^ja0;tYu#IMbwl)z$(-UEgs2iuRqp#&%toDjg!9)d$Bs#T%~gShcSzzkZ}3MqgvlR~H*{muyZlJJK_xadG3z;^DrK3`c8$z21@@%+#i*D07koSeJpB%R!rx$@wV22lvo|2(H0YSsW^SIy?k4V$#x3'
'+o~%omc^QCSC^Eot}(<et30%FY}K+@Ta!)YwMwI7^LlD-+giK3*9N;zRoiZ>4vqzD$BJa0o`TvTGr5}%-u?k?j>h}75Nk|EJDG>jBlMaer~&&s{W|;}%ia)%kH5|zdoS+4W6Zy{gB-s_uUUW>gxeJ4'
'0;?b&iMFGxvH!-shXoFZ-@-Bm<aYrthujbq=0!#vUkt*I1!3a{bcN-kg@v2y#HHnVMp>Q8<dKRC^X26^bZ(%21gXruWo4@im!_qxUXhY%k>_aB5)!t>#le+&_sn#{IN<ai#=$Td7o5IF#n2<6{7kIp'
'@cU}=ozqSDzJ?0vDlDSONqI(&V{6zx6gDbEPeZw^7EldYXoMh7#}4mEduQJWEf|ie+RI!&^3z<01d{A&I0IEcOEj@b%TTRnYjaI)XJcYU(h5ah`|beq2sR$5E=E%<*OaM(q9rl$OKFfYJP$>$2kB+v'
'(aJqxB!s8nV&#0^Y_c=c2+z@%nzE7(mp`>VO_sbOFCBfTZwaU+4qsmKEzOS&!o@`rM;^0+>$hoWA1FhR%hu$!;_#ITW~+(2cp!YwO$BcF8`gS#e&gB_O@514sguGvo=fwWrphz(47c2!|JW1yCa1=o'
'x;(Aa-dj>~@zlz!fUs_0)MT@WazyZdLCNTkn%AuS*VUEl3gz%0#c2k%M9Xj<eK5oaS}@=|1w(skRy1!c%|vnYM%nPeUQgCUPH~{S7}*vXS{I<ttX{l^$3>8YjV+h08G{?EUz@ot7}As1iQa4o=?&Iv'
'_`Z?YTf^)r>L@iu;=*C>-o~uFyexQ4!Ly)wd1A4gy%UhwYHZ~@!X~TOSh;g+ST22RWClH{0o@U!qPOFmM>wl}J8$^`9yJHwK{OfgX$!TP>>kP^xw4+&^SVr#EE8UTpZ9mOEGttk&&-m||I6-Do}wP5'
'9|p-Kle?eb0)Uh-n%=RL$`mIj2KwQn%qvL8Y~sa%%lAR~EVg`y9D?d8;hXY53@?AzQ7HThx^_;QIOcx}{eb=nIVF4UuHwWflG?*9V8R&^(c`O%yDb?Sy(XhmBv;EtPNUgH_j6UCPgkv0RyoxLI;F}Y'
'*A!^wd3uRKXSFeV!fQ>KU5V}nu1T#Up#?HjXvI~t^GA3y0C{{>QBQcaE<;$g5~#J>L29+i!fHi3`C73KQ2z&Kfeu8$y_2)28JxvpKth1r#z7vyH?1QdbpZW_Kwf744<Mtc6>Q=g7y_A|?_+JH?x)^^'
'D-xE4ttWxiLmG!eqjosZTDwN$bZRtqQs)<d`zUDoK6pwR!HMg)qcZwswzp%!7Kvh2BDoXJ`vJprO)=`q>F&<yLhwP--7V>&Umk^d+-kS48MWK2a2P($D2MeR{ZryU;hmJ_?7eI$_=T^`g_oS(vSj88'
'4Lun<bH&lNj#ji1zo917-h^UdBNh8vurvGK>_K!8awcJ@d-3ht>Otlgg97vEF39FR0l(cKFoWg4A`as|4d44&+!jEUqY^;IxPtG)ufKy|*UkN!AMq<yKD!60;XZ79TQqyXh@6d`!L<UVrOwf!($XUO'
'c-x!1cD~u({^rhIZ?@syDxW=y)Ph9d;A#r*nkCKdp*~@$z%y)Q$jiwZJBbh&1yT`2C{pGq^@$+yY-I$A5oNGnb18Du??8T)4)-tkQFx}p7FCEXI@lRI_T{ja3fbq@$y(f6D@v6FTspfpT`RUrTE+0!'
'u5$$>sUnF44P<7&Y;b0DNR{`?bJK+CF10W%H}5`$tRusf|8jO_7qN=7_aV1nIq1su6yCwh0#5WHPP|Z?iagS$#1FDTV}OHLd_M%o7<+d$W)>w#BzC@jp~NncqzOa3p#f62{C=ghBg1Kcy4C6~;4a^l'
'(IHdZmzSGHYQ7KY1<U`(H6J)<&4_9SU9m$ilNkqJbs&^CzrAzk+w}2{nc5C4rRLcOkex{BX1J*jQK_I8r??XMfh%~Of)e!c)8Fo(AL$?%4^XF|HS;h8%Xy3v1n0NI`MLtO){>JaQF|@aRe~%4zX<BO'
'4YI#yLwMvn)-MXa--z09xh8ze<&DgG)K)_>u%P6PXcu69n`kd!(htvJ(htwn&0)eX81qgZb8Q&r+L@bqOhSWTQj2jjYoi^rQ@CUsF6o&0?ZL9eS39Vb3Pvf(To()PH<D-b6m&F#F~sJJw9I>8%{lLT'
'N7!7uJ?t}maoEIb5Bp4NW@~`i7HX!0Y~3`zO9OtP?jv<CsJY`z)H#Z{TudxW5g;PCpzIFxAheD=FAVRGkXDPpuHS*)B5(@_x8NJw0RJI)wm6!2A9AP4DiV?R1O4mQ_fLArd&dJuk3Ik|JY%wSSo{%!'
'8BN}ij-WEHkv|7QB@pHa=70y;m|?6)uDXI?pa=2Kz*#Z+Ei%A*RY{YlnBe_Z(w_jQZV0WDh4Ny^PCE7pxgq-t>Mm;Id~az@hE$pXuZ_8x_!E9E7D2@7J8;MPhQ++4$vjzZhDa6{<8azzWTK4RoUDYj'
'WkZLECHjK8A7)AwcqVbwXLJnwW$&r}PB<LArALV7lmPxiuv2yhFUCW>5RN^%bDH@GB{7G1HfgGK_ATmRSkIrqi+PYQ4=JfR(@^*$G)cYy3D%$Z0&RpfNCvt8hKm`p`N@JsoR|c<zq!6QOQp(c6-lKc'
'om{D-yE*pIqpd5eD>N>x$^<tUs^uDqQm)rCkA`tuJo^f|9byZlwh=C70u@<Pxuw87=jHYV)#*_;*P6@c*QUtR>rqvxao8iFW<ldF=R6V|op(}yhhAs}2=0Y<NPm3?M)(GpD<6p?GYPsGtY|-I)X(Fv'
'M*SR*@Cf+R1pYJ``Jg3mUecX(KN)?F$kEq;wIoeWw1i%Qu%2XRC8os<T`{lRS+ooN7m7);S@mMa;w0LSZUR2YGidP6>X8TF55bvE3&&Q|s?N?;{mlF1&*Zi2e`IV;Qhy>PxUn@&Fwjl-XQ1dt*P%3e'
'koZbu6ybTx-PU$lTN^$2(n~Ml)&mZ8J;5OuZt_!T%|K1XkhKDSmI>Y;fEz@YM~*uzrS5QR7;d6y{OmvIb^^30i>w-XDGBD$SkF1L$}n0X_Z1xpCrUK_6gb5{fye-k|MD@XMS@PTVbwgDt`v%NS(cun'
'RpaysGP|7mB^jA&Yo?2<`z@JCwIWqtsBu;)SFaLiHDXbGa=J+FuQ6>1@q%v#V!c?<w*wUGs}T<`2K#E%*YeeHY<&{qN%xVSQm|eJp8ZoI10ABsyaW`}0ss9<Tx&8^s@0VSOJkNNFIdxnQyCj7H!0}*'
'o?)t=qGPjj^$j*#L%uY(G~eRi*4Vf$pi|*zARwYo-%VcxH;~E6O{Ye7r+5Cnh>^LH3UJy};Dthehg^fzT5a{9%Q=Am4meFsMq`u7++;R4F)sznCML>)UfScGC@Y)r2I&e-RiD$*SE<od_Bot=Rhk}S'
'y~$W_Fw`4O^~UP}nVAGcC=e`Tz8CaPVEJT%d_00uA|FSXeCFSNxajqVDLA+FQ)P8omd&m4H8uLx{^>gBXiuIsuc<}h4gjplr||@9{kzSA(qGNI@JIScx;S2~l<Bh4vkesvIM6lQA{~$#(oH(KPMnsl'
'FLxAmnAF%FLT}M2U`qsKhmG9!%{{>?OeU#{*4Sj5LxHw2`;fX|jne3?wmEI6mXYkUZ9*3nql=CD_BwY76R`F4*wB;f$aAyUAnf3>LKETXC#orQpIkD@_Qe0DfBo!M=J_Pc)YPx(n3*rh>lkwcb<ezZ'
'J@Y!!6c-ocy(MZ4y+~(rHUK9!0SP%e%CtUIQ-jvko@Vef^Oe-~=zesP#qz@GGbtz*p(#7_2fG~^;14?KVEzan0f6#}#)9YYB5fo0CuFgd!)KZB&!o0L<7Iz_T%N)Gg{n~+gb3hUri{5g^oel%6Z9hb'
'!yL!>AE7~Bf2i48gRL($K<bad*>nnpJsR!`?qlvkM+aJOys7o^eq!0Fm4IW!I9_3NG#pHYUIdgrrj<5^uy9M#0INOx=4dRV*ifw?r-w+*_f?-{dYfx8<ud9^u+{rvjX-%*$z}C&8BDn30d=dzjvg|b'
'GPH`^<*G)rDP60OCaKV+et)uPg^hhDyMEMl=s28N$hT7g8ZAfvuek4kkE+=IpP75NrT5-QLV5z}l>i|P5&{VULI@@F-hwDy5K#dU5fR0Th^T;yN)wTX=tD$AMD!sK6%~;tT}Z<2|2t<ln+A&h-skhr'
'WX{Z<J9qAsGyR-19~nFFiRI<|@uDIV<>5i_**eHP443yKf(ovi)BYe`YyF7asWjgnhwa56>XC5jtGp<7VW!f_dIqqA#+pvThQ^v;(+J#fybHQD`pA0}t>Vmgy!V^*;Lwg<iz9tcspX-04<YvZxOqqU'
'CJbEItK^}P>8aHViett`Mf#Wa2^;kC^e*|cU#%Xz_P#FhebVBx^&+reQisu<Q-|in<VI@7U2B^b7?>UwkscV7vBKXcwntLYyum4{)$@wF&Z<iA4=8jGbnZCinaZjcrsZ_1d42#G5F?`8<6<+%<mZg*'
'>>p~IQ_;3VSa|2~F#KoJiBzy@3v@v{pnv`mQZXF6Mi;~~v{)SRc9vPR?7k#frMGo)Y7?EMs#TM+7}<98oc!!z8HqhBdnU$(M<pbVeqns(;1v+yiYrY8n|nf!emxU{GeeWAOZ|C3<@|!giu9D?)R@>*'
'%%c+9hWDTL-01WH%WDRdhJndEEGH^HKPjeNMnq_8K&NTA-4c5bPY7F#9T4m8r40^gP<tTRykY*MchskKjdYG3TFRp<9_Y(Q^R^kCeG~en)o;Xt?vkuochejE2*$=#sqMbuEIB}>)%$JuZ7Hj%&3N6K'
'R3(2lq9iybIVQh*evE&7Kx|ZERd$D(*pTRfae?i8V{%J!V{+2cW7_x2j2{$xuzgZ+Mo3V!N51Ib=@IPbAL8X1oYBrdIn3ai6cg1YEWB-An-G^k7d-F^PLFGsWAB+75!ETw$H#ax#2=%xbD(Qz4BA65'
'Gl+kSw^0i5G8e;}QK5qfZ!!kzT8)r8%l*9#q|9pyW>zI8Rn07fo0K$QW|xH0cJ0d&Li4?G2e40YD%8jZdt-ywCqF7{WcTRk;t^R{Ba5S>iboid2hPmPn+0tH17_w+cU@c$NV~`Rc}KW;1f>KA<DPog'
'w%&o`V@pP6WQ@Qzx5dSbtT7Mr#^Drs7fZ{0$hlq1)P_4JHrx$ty-BxK4jj9u_j$TSTDv@)Q&5o8qlaWV=+P?S@64Gqqh%sz@ZMQz>77Qc3=atj1?80DgfLx+wDjk#B_^yV`5y;iYa=<x45c6wtP&ZR'
'6cm^gi2tCZ!1!=qpYU)W-*DMi_BSnNo0Vwu4AVKJf8V}Jbp2pStBp@|=4bBa=Q4zG-C5%+#0Qci4B~zBJ*<*nLpFru#3SSP?Hm8`$Kw5?!{x2H!x39!NXO=3<$!4k|1qyMYOOCBHx4u3X0FzVkJT`F'
'X2QaGpr|$NLSMOBaWMV2+4Hp4&ym73^e53+5#jCOf6||{?oJH;eMV;{m&Zrubj^tj_77|u-fMpU^wOCXX+FL4WAnlyJ9X_8=@aW4)xD$p>8@ikqPn$<&5p(PZh%jlFm#0j=k`tQF@0cB=fKRafoY);'
'8PTDkae=;(UP*(pk?xl<xM}DlcpzyG2?uw-rwKCTIN$2XE=b*2Vmu#!-iD-vdfj1Xf1+j3K45XhsfMw-$(UUz{@^vrq(6`8LCY%#EUq#s*vC6G)LZ^EyK;SrH1+zcG)=d}u+8GiG_{Bc=Q3gx+a@lw'
'+^N3DEI1b~E|3E`Itn|4+lnhhqnOjKA3A7;xblz<%_4lUI=b5UY|gY9gT$5i!E$GqL8Cb@$34kJzgU1J>O$_BI(Aau+`f~<rA0%A&?-zoyiW=E>vpv<Fd-lyAuu2@0RQfRf$p$MKtMc@^dBFP8Q|s~'
'5CEc*-wqa4e3&>%5>phTc`_Vg(UT+N<ii|8+u*_iKU-&;634bd7OyzbCabNZo1?F5aHiR%9W=3!hl>N&{k(9Tj2@7T71-ej<1XM2!k6y#)ZLbAJ~-r&BG;I<fk|z=6WzV+gB;x4y}Y#^s$QR{i}m#n'
'ce68e*65rJwhr<n)l7F-L0zKxN*YSvSzN*IYg+j`55EKG_w^|G+Yc%0A`akptsm|EnbU*cbu^n{Vk5hzEC81qGE$l>8M`bu{e~yf_~4b}5b6;YySfi|cJlTX8*`q_w|7X7&&hG~@|HQr{n`t0CyCrs'
'YC>yWEJB*68-y)sAJWv5Ei@g~O1Vd797VT}XR;Y+|7ME4!$H}MmS<o>ON}QaWWB|eF&Up`GfXd;W9oaiF+JNdB1+Q<uE(B~IZbysx%;fei~K~(sAWv1UR-bb+>)ldjA>)2w~RnGMYAjC*^I{_O(6}Z'
'ioNdQy2u68m_tHhTc$LwA>x_0{gUwz(){uN;!DOufBq%@J@RzK`lY6ag-usLP5cXJ0TdcK*z$#`7FQf;DD|1Gs)6!!3wgTS@TI>0hc7wY`9rcTL9z<7V^_15C^Ltn+)FeI1i4eY*II8r#MzM1-Px(F'
'Pn4~1Y;aJd+nk7WPk);LhhXPWCmRQkh>#lLSm5g7-qy!0IX=ig&acSR-_Ev;vv+uuougeo^*bKyYb8_mj-~Q80bRIddPnE@;hts<hS7rpH2uBYqly#5(gJ*H{5>6GdJB(iTfMH0!QUw`E3$)cgnM|D'
'O`wBQfVZRhd}1qlngP_Gp+`vITOk`uEw~qMnZ1b?3_j3X&r+UU*%5Kre8*w0;ILMENr^f{uqe4pP*Q+Ph?9@rUGEnZ<hSUE2#<{Li}29v)1f`b#>Oc>Ki~X?V0OgxqgG1vvs;c5BV2iaa!d_VoWPc='
'Q@|_59jy2tt$1*2aCbAF-BfZV-c{nEQICCX#jmm8!_9a`&vAFKiMiqVY2|=??j~ihgP1>$B-!n^*iF-qDx|iV>n%rfjP*72q_o)+inHF$9B2I$`ep}qQ+%!sqpxWJ2NLC9K_4wg3n?K$CG2S(5*im2'
'BxBvc4UCdZ=;YqX-^ne_!@<W+QiWGQY+{deTRVGO2UjPdoj>2zVAEb_qpHr~u8??+jEw3K)Z5m_(aFKh!QP9?_Hmplx6x8MZ<U+Vd22J#kxb{rhWfrKIwT~R`$BU{8~TF3OyiV4Ng}`Um+5;4<@t-&'
'oUUo~{bSr$JdN+SqwoJM`SefzLb{wEyF0mXO2_wXuXx!q4{5=bAD+;d|7xFDAN>2p`1;29x%vCMx%&C>?|t!8;(_!{@OOp!FE>|z^Sq&wXQ6!2=t|AgT<A?Ox197$?{3B3-bF>;ey*Z2Ekmc}#X_TV'
'bT^;qp<I-5&{ZJm3vgifus<yL0A&eiI8a#H3fpbPue9RPR@nZAc*IR>JbpMwS!9jBuLU1&##^4BrswzJy_NL*mKkr#B)qSzucq%APgtI3QNQv$`vEuH_*hF3wbrUaCj}+?Yt)WfA2)Yz8(oT>vws4A'
'J}|kBy}zTYyR)aCpSNSEO_+0rS8z%om7)^G9>#9pL+Ih<jHK~TYx(U1Ej!&I$2=UIIkVX#IK6lYJM!Dv$Lvd1$CLONK8?S`U*q5L%aBVc6y;*D7$@!%4~WOaYVnr%T5(o-C?l1r%2MSSWu3A^Ij9^{'
'PAQj^dR4EwsflWtI#HdgKBJycZ)n<RVm0ZS8qHkIV$D;Umo>j=E@{2A+1e%A&$ZWeX}WH@vAQL?cXhjU2Xx=+e%4*o)$8?oH+{IiKtE5vTK}&8vfgO0F|;vsG0Zc(Z}_+2E5ixH8N)RjZewTTX%lP{'
'XOnJ|XY;zPy=}hjJ+|{~-?y!`i?thKH^FX(-Gg?^>{i>YvwPcar`<_=oqf6e4EqP|m)k#Q|Casx_Mg~)X@A`QR|nw`;1KPQ=kS2TYYy)@{OWMU!Q^P;=<ZnJ*w1mf<31<h6yQ|l^pw;4PTx71oNb*w'
'u^x<b?&MtMyv+GE=L0T^i=&ILOPEW%OE;GZE-$#e;j-1`BbRSn&brjO+PeC>M!TlEPIjH`y3+Ln*H2x)cKy-yyz31&)y>h(*Dc&F(JkApn_G?Bt8T~LPP@CfcX6+Df8PCd_bu*w+&_2!*8L~<3+^{P'
'96S;|#(TWs@h^{q9;ZF7co;pMJwrX)d1iR#dG_?|?>WMAvgb0-H$C@z{>SsGSDIH3ulu|fcrEkV?{(Dcq}K(nTJJ3HLhsSuk9q&s$KNN{XMxXlpU-^G`P%s=`F8Rx_O0+8<~zxEmhZ#9D}2}a?(x0u'
'=ja#iH_UI6-z>j}{FeK@=J%Pu;vef@;lI#-x&H?LZT^S-PxznlzaAh090Gg-!mzUF9k4p!NWi&(8-Z$|Q=ng91Xl4K1G@$G2^<nQKJdQ41%b-~R|l>O+#I+o@YBE}fj<PE3%n7e2F-4xwsC6X*JebU'
'U2Sd!#|Ebd=LMGr4+y?5_@&^D!P|rP27eKJN=`RI!b0LhvO)?%%0k`@Z5#S{=ue@)ht{>#L7U+Cw%>%MhCLj%BJ9Pm4Po2D&W6W^&kFw_{L}ES!+#7vAJHLVZNznOKBYzGM)rgvfl-lDBkzw~61ggJ'
'ZRA^#JEI(;=12WE+C6$`^oP-(MSm0hQ}pjKE-_tVdc^dP*${IwHa>QB?8~ul#PPT(ar@ip+a<M|-fnZdPuu&nU)cV9e0qEy&M5}OkB)yb{#b%Gp*UenqE}*2Vp-zS#P<{bo%mH!Led+_;mPfiGm{IF'
'dnFG_emeQb<nzflQ;JhormRWXl(Ic#Z_1&R<0-$UTu!M?6{+^AUa5Jhb5a+ju1wvWx-0cy>ao;Qsn^p)nnPMZT2xv}T7Ftt+P3tR^qlmP^vd)R>C@5|rk~2_ol%`JK4W^ugBed|yppjiQ_XbB^vjIM'
'Ov>z-*)6kA=8((@nR7B1Wqy_UeO6Ic->i{YHCc1B9?M$Yp?8Ow9X572nyt_F&W_5?$*#;^n7ujsL`R#B9Xd|zxTfRR9WQj!bPDK{+G%2^S37;**|T$1=a)L4%8Aa&%^8q0E$6YE<6R=VOzZMdt}eGI'
'_p#isa=**{DfevdmE5{KCC@g`HP1J%U*7$BkL7L2`yuZ}eoX$@{JHsi3q*l!fm?xpL0Cb%g0zCp1>FjI6)Z1UU9h%bW5Je!4-57cd|7a;;HSdi!uExo3(E?J7LF~fDV$rlxNv({P1mkn=XQOp>&soY'
'cKyBUA6-q|bln`g_31XZ+um+}6xkN}7KIc=7j-VGDjHQZwP=0OzM|8`A;klWM;1>io?bk^cvbO>#e0fR6<;l`?{3@Or+aeu4&D29pWJ;@_buJ8l(aADT++3qvSe(@y(M!?9x7Q;@@&a#C2yDPD*2@3'
'V9BwPlO-2=1onvOQP`uj$ABKAd(7+cOpn)lZ0WJ5$G1JM^f2|b?HS#(sOS8i+k5Wm`B~4edVb&YY^km^q_kaWVQEF_n9^ybb4s5s-CL%V*_OGM#gZ9S_CYV3Udg>GdyVh4u-7}iKI!#sue0Tv^6>JE'
'^5XLH^5Ny*mH*T`zIR#gcl&tsnb>D_pY?rq^!cLC**<lBZL#Aus_&zHH~0Of@A<xU6^07mih_!X6|*YVR&1zvw_<0--iiYi=lY3$w*A`o>)mfgzZd!)sWen(S5B#Xqw<@|pDNGwckA!pKeB&v|IYnO'
'`w!?prvJ?T3;XZs|3&}rs$8mks|Hmqu6niVovIJ3KCAks>es3(1C#-AX1*Dw@qVV#zJI?#j#<~3qDXCT?E6Pt7Mk5vZH?D%?bm#%&Y+P<n1>`$#3Hcsz(p-9`Ma*_3wIBz65FwZ0jua(6|9@I&_P!P'
'-N!M1>2`$chB(h7jthvx6DK`!us^fJ23Ki=c)yXqO_wcrVRlUy$-M&EI9PEIad{x@23DoM0oMzbH*up7{~fG&3Gc2$m;}r3ukd>U^TBR_K|G3`qd!;);^_XD?q;T_;jm92Pwz5EF&ky{6Z{SCGvM`+'
'wi}DY3@+sFy2=+UQu#Oh>sckv%tFY%4qL)PMKRo5*uQZ3P}Y{`vSM*Rem}=5xgRTn?G4)tXKcN=pXoRF6*J!SD|a>Rl~(jZ*l^fnR;;?R-r!s_+sTNhwe==frc+v^5n85tL+7ZwSjtMkaS@1{J_}K{'
'xvi`{;|j`4+0VL&D25x$AQ!tB_?E6Wi<MTL#SH3~D4Wmly#uT*D8H?;7HI@Omhu7eITz(U815>#u*!I(VKiv}3E=*wt4uZB5K}-KJy{glHSn)N+2<1Nwfjrg9yI+MD?`~wiiLRpJ^YS_1+OIBp3=o$'
'SWjhu{0;hk0(BK_GFhIN!7}n6f~3`c&{Q?v{S<WD7WNjtu?2Q*6L%}Vb0=F&`KUr0HvgUge;8;VWyO!9jooAd?X(#2^!!UV4?WI<%%DgbPh^U4gj~%-sK1tO3=0%pSvx)tQeaQ90MK+L`hW<oLEd9v'
'8(nX>-i@y57ajwvF`a>XMw!nNlr1cQKV&+`Q%&do*T2Pn)Wa{ZPr^UL^1Hsp?_d7pcOm>EU|YCcijK+6=sURT4Hlt6c_^!prb5%XmcKRg@%w!ip*rCASFL|5IS4!35`IAI->BmV@j2{S_@}o1t!i0<'
'8jIbQ2l4y<zy7TZMBGoqT3jpsK9uJ>uohP&18)!fQiR)raJTu*&jWWDzk^Xu1MxcqzdvQwkQ$3n?BL%CdkX#}Ja4Ec%WudZCZLav5RU*S<B`92A>3t4ILmY839JK8!sa&#H{0?)!ixylp^dJx9(HV_'
'Yo(X<Opo7&Ccm3KS7)M5GFVE3%QoU$;ER-2twG#(;a717t9l&vPOcF{e#D(!^esKbaoE3d|7N;0U*h*iEM074;P=G)u(*X;%g3W%-pQ83K7}^!BigVw@R!5(6Wy7uh-CKg_kwj7z45y{^Mt<}tcMtb'
'zOjPE!`~M+3cPBmSeYlmUjmyVGMQe4Qus<(Pca?OX0i5`_~H>ZUQA=r@b{L#!6gyOeuu>BNXV!TL0>rva;OiW&v^plPywV%SHXP(5~Tm1!a-x`HOxyi;s(<w#n^E<3jQNlUIyv4Sd6i?pvTuSzGcI{'
'hVjLL#X|o-S>X;2NEt4?Nw}4;Yfxru&F{!?(Ab*L5S|@_42S%NbibwXFpeF@t#`2eedY;k&rSj-?GlXreIYU84apK|t1y;-&3t*0=`0^)x(4@Oa6jW|EFT=$`EZ@!I`Mw^rrG+E?TYcrY~9FC0<U+2'
'1;?hek|USwXtOJy3GjtcS&VJ8*7Dhhv`Tw~MUv|VI|f>R55XQpJ`Z4TP`aPPJ&ap)4zrGsr?p4^vShxHzf^>Y<)vmz;bATDcEXONCnROEu@jR`Wd&NtzHE#vAKoA1P?{yb4szcYX|BMW<KM7yt{8%H'
'1^+g`jQB3ILW|qd=7@NN_lCvTr|e~+%0bLIVKJ9V7b7v&UqSo$4ZmS|B`f9jtiQCv3-d`>^-augVbLbil&9qBu#{W_=NCgB&3<XIHz;-fARkQ1UD6*Ik}$^QvNS%B<-z*lwy6&6@BF#lWjMJHw$B89'
'R?S7@HKP`NM)SQeOc9tW?nB*3N$5o=N5+cGF4C0%dTR1_KMPXsH?MK@@^^euc|P0Cf{gX%Z>UR&W;)Y~M(S~7kSA2lCyH_x8L3w2Z8xTBG0L(dh*Ap;g>#rmYo~SB`f3BU8QN~zUfMp|3hij^WbJhA'
'9PL8w!`jEStF$j^*J@wWzNy`z-KG6Vdq8_cdsTZg$SKG@2r55=f`h_>=GT?h^{X3QH@<Fm-6M62>mIFpyza@m7wTTC+gSHz-S)a&b*B2^^&{)Y){n2BTwhavZ~gT8#r2QYFRx#5%js6kt&X=Y8|NDr'
'7#A8JHZCzPH7+-<Fs?E_YkbkT*0|pIx^aVXlkqL%yT)zCoyOh9y~cgU1I9zfBgSuy$BjQ2e>R>ro-<xBUNqLrT~FlwMQg6wXgg_(wB^XvVC|SY=IUR_)nV;L?KR}eCCDoXha#3-^{pFOH@0r3C0CEt'
'J%L=kTK5KW^>*C{b+_t=Ay;FNt4YY!G~{X#a`iZJWq&L3R(6wIEkdrAAy+Gn&lsOKt}(8&=4!KXi*bi>mvN8r6XSm4LE~ZLQR6Y=3FArQDdQQ+)n&>RtKV6Fu6|Sf8{|I-`(-`qxc1Z9ZMA!A57&NC'
'yTA5q?a#GWYA@AZuf-Tx2Tr>>+^c?aMFSn3toU(@=6J&|&0)>Anj^F^>p~D?rViQ$H0w04XeMhWk)5C!uenz<4dxztXQ}EdUK1}Xov~tM0zH@#+eoKkBg~uP%|CA%;v4ZFY9UAH{$n#PA0rsr0r?l*'
'@l7-WF&}mTwV7pN1=cg>Co9D>;(3e!=3g&j9AIJ{Mg}G}!0xzXjO*m{roUm=!@e#yiOph5<D1eic8NXE9K2r~#Jw~}#W8V0oD`?T8LZr82tYiUE8a%h4vQbePl(|$+^zPA_!>O0tHlhlSU3n5;URoP'
'fCz^6$S4sf62vS>Ump|SLbi4uIQzhNjeUJr<^ehm#z@%~ykm*Dy)+p;cP98XbHVFafZnbf+HY^jq*S0Md`diu8=_B$SHvxxX-!}gv9n%-z4f_h=ku_`z8HP~QuY{ooUMXX%4*!Z^E~89UV&Ec_3SnF'
'rg%d9CY}_>#TVj!aY%e6z7$80t6xODIE53Z4dTDJmF-ty5~sy?qL1hc-45T2pTz?Z-0ux8qD|PJA0(<#GY0fC8jPf7iAERjwR>T=-w)?Sk}EqF{ZBeLcCygtb_O@eQH(cb&{kgpZpKR7@9-QO!3MJ-'
'Yz!O5MnT$T5}S#WlzXAA|6%A@evmC>Q`j<`7J$zm+GAIUZ`ew<7H0=*Fb2HAo@N_)8y>~O_$NGqALPN1-P+AFcs9@HCA^IH;T60JIz5I#v&J}RU73ng6Wkq$vy}yqE?C9a^7VWJ-^};&eSAN3K07Op'
';v#hX4Hci^ynmVEz+?CpzJu@KNBOtlh?@$%nbUA8F<q<y<-I6g2F<(ydRmY6@v1m0&WVRO)Wh;L-i7Bu1JEOUF<-=spjoJxKL^>P=W)jIGGD{D^6h*Z|A2qUck%x~8@YlTHRLTAwu&Bid3?pc=12Hh'
'{wx0-r+?@8X?~Gk1y}Kx{1BwZl5tv+$vZ&Mv?K4#J3;$RS6;|_Kt{AD@5Ouba_9^h$wz>_ax6|&#zQyH1U{M9@G1NrelJd0rt_J62A|F6@;Q7Se}K>D5AuijLjDA#-d6CZaX-v6{1yHxUx(9}H=qo2'
'BY%@`;_vYH_`Ccw{y9IuZ*e2P$!mEXujha88{4?)!MD^$Wpi+3JLIUN8l<iz8i%AGa(wt@_6u-?@3#0A+)Q-P;#V<`)LZ--=EGwwel76%7QY^IgE1Dr0b!O{{I*zwth4y-;BSc2o(B<Exb!=)B*nwx'
'_ijuN21q-l8|ZK%C~rDwZ8RGRI-H7jn1K6(6JUbS=0@S%DhTvD4(@%d8m(;@g{=m*Cwvn@zr)#3dapC+cPieP2z(8GM^JoI5q}Nx+YV+V-jpHk0o}*pt%;BbYlrrI58_A!t{QJv19Q9YMcx)$2Fysj'
'KaSo_My&BjeS7pB@wid39KA>8ZQqM+@#gJw*gQ-h{E|5vjdV}I)5fpe%@>M*9ga3HOLaQRM3!qlV!Frj&UBm-PDI&MqfCYa6NGZ9Mw!TOHk6~e6vtX(nrexsu_T*^8)<z%4)G1Al#j&M+EKlZraH=}'
'yvW+?1)q%bUP`S@ojJrfxI^)K0)Cm(Wlph-H;8I;IKAB!eOnOgK`ENhEau{7F~k7VvLxfFB;za;cf0R4q^24g7pmbOM|m4ZPwur)RS?x#K5C<s{8Ld5K`qLp264*znFL%7zF0$X#SzVp#Pc3_zxW@$'
'(-&!JXhVv56om%6ggeZaIqCf2)GIJ9b$MMRxlT@4XS7p}F)>i`3lcU82D%H8H;yr}7hrFcBFA_*9#D>e9O;?`I2U6e#|ZKW;9`s%9Am}PfN~t<7zx(`u47Wh{WbO$;M?pS#QYxn0B{#pM;txVA;81X'
'Jiyrr_A}rw>=d5<%8U%Efw>9@l_-F&Sdnq=!TkZ-@DRW-tn)a=mt%n6VgFNLghgzaAshz$UVIOD9&-n-aK#q8hz{UfR#3;uYyn2?y)Xw_!4*jP+Gch`3-d19*~;ENt^-&N$b0SHX7UE!oiLVkBA3V)'
'R@3D263g#Oi<@O}nZ>=w5^kc!wLItfmghg<8+!D~PVl2f#cAaDJF0IcZ^&knd({@BpGJ{)RM{$y7=b+%FU1!er=0nrbcCW}Y}8|HbinxRqPQw<io4>Wcq=}NpW?3sDnUvcB^Y9>p-NjNObJ&aP?qL('
'lMQAVkipH(FD_?p)l;g6u!wQhQzu|9LNZEbjZ~CU4aS+~IOR4tK{#FYkZI#t%#d;Sj%NvDhfkTn(g=1USUA3V%2-x1e(d<Mq=Sc3E8y0Z8Mn9%erEZ)j#haB<C+cKo_WM=sb{h07|*4_D<e0=<iys-'
'NuFmtX}seoHyNJ;wYV}+|3LIaW6&~JVV<;#sCyGaIbg0?B#K3M$k+4`J;gxGMIXbwPtIAubA&xxd8#!~wkE(%1cM325DXv~ie0GAEDXDa@i-aE!>+y)cD^&Aqbw6Uyl&X_azMBQNL)&If#N+1il1RR'
'CVn!VrQaV@+6A*wUPQV!QR?OFtcd}CcecpJY;6c;YHOsw(O{OgiQH|NFYUry&0<6_Kg@r?th&9J)5P>a*g`<FS<(dG(hS3lZmJkVP=;6{mWx&5vQntbQ5GnRlx0${frT1$OwKgyLCdb_mx3%a^h}!B'
'W@Coi3FVlBnM5w6KJqbF?~2*Fd7fKFv-S$m!$6wr4#NmD3iUOCdVlk5cP3`;_tSiR8D{Kqwz~qe-j(RNR-xZ|j^^#JVaB@=Ep{_|7wZdiU9Ps)=A))#RMx+cHq)E%)giUcrr($gY%pvHY$j|LYzNqE'
'*p9HBU^~O+!sfxsxb{<AKO?RR(<S)+OV~?PulrE1-&((Nne^?N;JX3*Wx0|8UAe#p!-l}dBc4pSS+E^ovtgy&cqiD-u(_~#rjv-lgcyEk8Xq%j^Sz00-xN=qzNhru!n4za{~GwKz<*=?^#^`kr?mcI'
'(Y8ASzoqXQd}pn(oj|x+nMbrYsXg9^amLwn9_hxZENlpDyy+CueIDsPk940$y3Zrs=aKI7NcVZ9`#jQpo((izV}oIbzz%~Q0XqtI4D2{qcZ_7=SQ&+*b%m3(Y9?$JYzNqE*p9HBU^~O+!sfvaM7jsV'
'4uKs8I|6nT>=@W_u(ED1BE1)p-it`@MWpp2(s~hTy@<44L|QK*trwBji%9E5r1c`@^%Oy~|0coTnJ^rbt<t96z5?T`f8!vH&`thKSR0%6%li@Ob`XiFC3w;D>!ih%+WIaud-F2vb#v%u_=Y#GH;u1Z'
'h-0w-Y4}28*oHT)*mJjiv$plb1G)Z3e`p(K_u8L?`Ju6F{xZIEcNOaQ#?Z1hOcxsK#2ka^eb_Hdr|(pPw~6yoi{IZ`T$Hlu-z}ciT6y_e#`5c5d__{rQPVM*zJ?kxeb!hv4Rj;R%uFHHaQk7en0_^V'
'0r$(sZ^^WnOV^TfGc;M^IcKpl)M;xjwH8Wfpx7q0(@>Mm%S@KWpVhH7oarA?(T&^SYT5tf&vZtXz@6z2y<)R(Sz6NdzeA4=^wZE9ZkI1>xwfPbE&HGS-L@RBH}Ris(l4E97V5%Xe?;>S({|nb{bv22'
'&;KE>H}59@vgMji+(m5H{y_>(w5tD0ci+?f!(3mz1ODP&zJK{{`o6!6<-$Lt06*+B8K}kmXgQa1V1oeLVrJc<B{cNi|KK}y&HH0(TRzpaJ)=*kZD{|08r#o*XGCg-J91ZVp1iA2w{C;G@_(YF`a6x~'
'f1id-$M5pZKOG%uM7sEY%9HVqEt_NQ&~nw{j2Y<NtXv9ivv%ow+trKQGo9RG4I@t<%=`8aVF$nQ6ykQP8uO{db6BswfRhRHp8i_v3B~JJ?QFn$XA^r9J2Z0D^A2`2wzBuJrvCtYG`raz>|}hx_Obmq'
'`98?Lz<$k_>^OF5F0hO261#zO?OImH>LDLtWF{^*Z3H%4v``M>f;}5|?AUlg)9E3s4u;9SD3p~#(%c#<H?xsD&GKZ!7SNtfIh<hHP-*&7d2*C!5N7r9Fj|ysBKE72U|ea>RchPF!5X>?Oj{~pXjO!9'
'Lpc{<mrItl4NAKk-YtgFqSQ<1#@L>KWiVQ*0bA68yg{vkNx8^M7+ciGK%{*zj6l5%p?nMj904OxM^e6X42+<faz|ZFMh`RvhNGrtBh_<ZG^nxr5#|9H1vU3D;3F^^)ZJpNSeC#zpbnQI%rh{NsI}FQ'
'2YMF93AOheN<-G50d=?*@5=hKLk+ISyRX66p(bBPY;VBW(LR+1wYm}hO)wg&U1zFaff{}X@w^KYgqq%p@5<VCKz)Az{4N+h>U}rh9vD6CW$8f!p8)QI(SsKD1AYz@Ml|6^RN(@;IF2>dFEIX~j|+eo'
'VFExWm$34?0V+{JC$|vN2%|!C7w!a=M8TpY-7r;d)iEznj}{yeI<CX{1E>gR4DQfG8UR}IfZvOI0s3$saQ(;~KX>Hm9-=J`(U!(ybVOy6wlqXr8lo)?=)n<CQkWnLQ;5QF{~D7rP+m;lRN@08kS{;L'
'02o2^2dyZeL50o^1#%ir`>2t$TN+JThhqWdKCU22^#YwH%X_|Hpo<np5WOnY69}SIg(y`JrMeQO+7YE1h*AwisRp7{15v7hDAj>z)PZQ!foN2RQEw2+KvJp>JJQwgOM2B|M|r5!*$$(_zVUGQCGG04'
'e>@U?Nx?eoCXa?+(y<PE{$t@E2ctv(BW0c^(r&M$W@n;iPSk7*T7DQMDtjMWqFo#GKXMm%6^u9S1=|uebE0M&qGlJOW@p+zQ;Cipu|xbS{F0jeh?*UVnpL7^N1|qxsM(RIStV+Ar+rmB>ajRz`8~ub'
'so5FwPEy;sq-GbQW-U>(mZ(`v)T||H))F;qiJG<8tvvvE5XKV}{RQaz1p6L-Nyk2*-5c=V1l8(^Qay=AJ%~nqp=Z(tTu64@4$uMIJ8s+wn!??PcAbc7orr3kh-#fI`_yuW+8aC6=TZBOyN(lRHk<$+'
'q2}grE6m?CA`QEggRuv<6leO+<2-c}zUqX%z@Zq*KIfk!XWxN4*8sWj@4;L4BXl_0^Pl-I;5GXdCw$I=3jw}66&fW&gih$elVl@op)+Cx_)jCD*L*a%>&8NZb+o7f$6PE<aKSr=0pS3RmKi)4E6rbd'
'0`@1a^JIc4rf*H(@^p-mSv-UM9SCL<?2P%;Iq-MMp|(50Qi8n+_A#9_o#Yh+t0=aC1cwkDMlp;eIEvs{g5wBIBshs+4Z*3VgQkQ0UV?M!yY~}(fZzgx4-tHl;IpQ^;9Y-#;EM!bCip7Fww~Y{1m7gM'
'nPPsA{Cg>dpUZPk{v~04C3u$L?*uOqyh89A!9NJzBv?oA7D1DQV0r?do9QjmAO5hIO6Nfecpotr6l1MV4mJxHO5v7+TT0>%Qs_ApI!)>wH%$eNPPMpWDI`a|QsIkx@p~QI>2Sx;PBT%j=UX^C;-2Tw'
'F6nFnJeRJGPd%QOc#myN>Wb&`+{PS+u_iH0kYPMuhxSZCCl`<zr86o=I-_z$4;+DUB^qOYD7arc<7`ZxQDx8>RW~}LDyETm2%S+4qcf@rH11Buxcdmk<;Cn#%%mPePc?)3s0V0<w19e~g>+u^D4kb5'
'MrTw{(HYe`I-`1x&ZyqO>C`2h!Cygd@G+fHeMx6jU(*@Yk90=$6P;0=r8BAvIHURxA1GTre^H)J@t0)V$NoD`r@*Q3ic+kUDHX~<Ws)+@YKJLf$epFkhj|!gsj>o6nJ+>vbA#1xR<@}w$^~VYve)^D'
'vR^r5wMUiX%1Pz4a>0h#XqBr<t*TX-YDY#3>jL9txT*$d7OJ6Yl-gcRQM1$>t1VPZ)N-{_9juN}$H7cd?^EZf3)DsGGIgc;thz~kS6!p7CwGUsTSljTq8?BWtKUL8^k?;qdQrWu)@y`DuL;sPXxubD'
'aKkh)njtU=nlw$erjI69(@oP;Qw3iYu%lc&z!x=DcU?0>bH8SxW{GCGW|ii7&05XtnzuAtG&?nWH2X9MHAghZG(TugY0habYi?+aT2*VKb<%oh{j|Z_2$(pSB=FsJ(&lT6wPoN@8>k(o3k9FrQSCPE'
'B$o)64DB@SEbV-7tS!~9&_1JmQM*pNLAx1GcWL)(_iGO!<Z<mu?P=`=@Z{CfG*zp!)4AxpbOE|hU6ii9E=8B6%h46;N_6GAO5I@H2;Df{6y1HgIl2Y9MY?6WmAW-B&%#J|J<KMUcXjU?4jGQNa(BS&'
')_nq5*#o-6ke59H^Rw=Z?mA38%ta|b3uF1M7clbA0mco+NAKf04rY$)9DNW>7)%UI0!$hVg#YxpFx_B!!t{Zuf*Arc3T6V#4E<Et`}Iro3t^Y*SLvVEuhqY<e@nkbzf-?QzfXTqe?)&w{{ze^m~)We'
'y`jGW8D1Mm@~YA`I2k+)elWo>5ioIvBtwQF!*!YKGD9arzM&XqprOoAVR#tsFvA$bB*QerEW>=5hhbJ2mcl+`coAkD%wEHOvM3|N2E%5<Hp4FK@8gD(hSP=%E~??Gp;pp4dX>pSp0my-__8ts@J)h~'
'm1iWL;AFzgmQYNgkn0GJCpd^;F~P?v<Q#&72o@83fS%qbAvAeP_^HIRrwCpqc!BUH3RzA5rwKkqn3WXI+XVkj@JYfyN&aQz??*6_;4Fgk2yUV<?+~0ta31BwO+FP}DNHs&bM7Wln6(5;2@{Ndnd1g3'
'3Cp3mi1WDwgXPQw_(SC1Nq%$qOXR;q{!hp+;c1HDzXYQR#t|Gqu?;2|O|iuhjHcM)2u4#3aRd|OTj21QrzX4QTWqNe54e-y9)bwT9wq;SG9<60Z&gwZW9eJz^p$jqKb@YY(_1Sj=HKZnFAJ#|_XP?0'
'bb70R-YTHC3MjUZ=-pEU?Fe=um`&mDA!tY8yAX7yr|tw3<;gzpO0Yj}k&^T#VWOg!c!G)GCzN3%w56wQEMfd8j30%$Nnrpn>&m8_N|;J8jNl-8tAt=G#T-U3m0}Jf=qR5uBZVm<u7mvqpOhileu7WR'
'kig#}yasSQy|sqmX$t=>eKCvtE6p(wW(dL27XMB1-=x}?n1|`RgDF*mDLrX~=}%7wQ^>yLZ$mJgV!lSuM3_Q?WdtYDyE6zDQk-Q33n}I@f<g2&ir`1|)+K^Eg6Ra?(bH;zI(jRepf^2@Bp8GnwZPp1'
'2~i1?2reXub6ap1&Xtg~vwsSXOOBg>juPeq^#=0h_YWlmW*1@F5T*^$*ffHY8vh`gDNrQ;%^w8M2+7TNMsX)t2)LEr-6~^K=JB5p{&NYHc}kh|OQ=Rd!VV{`5~`7qHich8{u|*{3Hfh?R|#K%**waV'
';8KDW(61p&Si+?eih6=)3Dbq(0t<dJ;U^P*GT|krUd96sO+oEK!UcpGVu9BQf1U8xsbs({#1|{ju!UKW)U)*-`4=nC5@sbZ+m-WpcNmrbdlEt${ExC{CisDbDE|vo{ud<e@gB17s8ojumFOx6FokcB'
'ZH>#_qU~7Q$QGAK)FMk}KV*hwUsO&Q9X*x&Mk%;UfO9v>i<{B`?@qyr2>efcJJqQ_)v1J2Fhi7lQR^gL#?L+^xLv9P!J1Uk$#$yo?Hp7DJ^wqYpOoobN&dG1t@B{pDRLfcy99D2QV;Cy=E0FP4{ndW'
'h(yeTqpkDc-ZT#$3oby(t2Kz`!9$2&c^u}xPhvLw6wGv*`_7=b?@XHe&Zb%K0-E(Mp;_;0n)N<Uv)=WX^`6Jd`yyt&TWHq%G0l2E#jMvAb6+{@Jxa6Q6Ey4nk!HQ6H0ynWX1yzD*83#QdROvQnh{Fw'
'ovf0eq$$}-E;OukQ$1SQo=P9h6s1ZTVzG_BA<8Ia0`!;6&<1J4q*d;3W){LM(YhICD9e>q%JZ%4TIC1jb+TJv-nz3z3_F!Q%06gFX=#r@XUY$X5qeY3DVJexG%-e1H7rqWR43KLYW&pT25aMC<Do{V'
'Nq4kyuo-G6HQz9!l`U4wG=*w~I<SQW)Vis|)G?Y8t&ciMT1{b7qxAu9nmS9JuRg3URadmK&!{h|>#TNzx>?<(?zNa*Fc!aN9L&#}GwObrL+VlWILt})bOXMXi>(gz0?bvITD6w8?X)lru3Z!3(!zMb'
'1i&=7p)gS}4Q_jw6qp7#3nmA-ZE#C8<(k2o5v|-xi;;er&P6a&H1}EEIWP-g7HO7gR%)KrtkJBoDYGe)`H`++hUOE^dd+UQ2Q-^B@6zubFuMu&3E>Z0%tg(0NQ#`$)N2L#Wtm79zqNX;gS3VjS~t`W'
'C>g!rH?nuYxFg|YXb{63mi$!&A0T)i^&n3XyiAyCg6#+%rPaGRJl$=8y8$E|MKG7(EQ0eWq?<WTXdL9+pZwhky3*H&lRuUq>571Kp8W1o@^>cx#}tnXVR{lwC;SS6O9+|>{zgv=2);<Ltx1l<@e~8`'
'`O$6==b7~NZsboU*n?mZ?E;(cY}ij2XM#@<>_ae{pcjQXPw*CD3JI1G{D`0p!A_>llJAuKVFZKdtp|+fiT71vwi>U>UZ3D934vKonB|07F1c6<pJyy4zr>^&mq|ax;7)PQHC~saI$=JSP$j&)O%Rx`'
'30@?aNAFG`e}4)?9FXEHVb&St9H9&O$D30~a52GGn0Z8!{z0Y$Ij$1sO~Sl^vpB392!23tnDHAqi!}Z!Yt0mmuT+>MckWJtdGuBaK{uIx{?#oBkKEcXOMqftMNhvno{@MX&4x^JhiH|AxRoYd?le)3'
'vMA&Lf<znqAq#&1jf$F{a#YkT!LE<w6P29GjJS$9?f0t0J**)vTOG#2Y1p5B1|#w|P{VP^cU%|346&zs6{KQ^9ohii9&>{%NOzR;O57hi4$>?4L26?TWJ(tCWiabuo`sR_yD+<94)brZH`*jd$RGKL'
'7|a_5c9D@r9x7K`;G&&j#RST+UXdfdzz!JJs*rd(WqsOSK7|C=;|&;gi7?ZfU_OxZRmdS)zk-#f#Ed139q1EyE@yXFF&CBoG<@+r^4oDeVdSjlDrS<F7?im*&*?87pj7=#Cm<*2DQZh`<7WQ}nHTcA'
'U@u*U*+KYEWEiD8`FBu$rQeP{OPKY*yez^9vxqP&B}S3=3Ps5h;7-a!I$<F{`Xx)r03XnhLXk+bJ||@e#gjw$63XKR@|RN{FVNFa!nBu9`APDp$fx9|nAuhf-i~6pCNY+H>?odVw0`LiTC%|jkq1sB'
'xTc3pfjSU7=3EI-XHZ=RHBu%2gkt-F1zY&Nr7mSjj|x$uiqoG-n1e}LlxG>+=nUczD6S9`2Z&R%3phn>V&&;VGZSDjE<~|rV|^d6JxrFxKMoo;ykuUL0mSW0`Bok!zd7G+WXdu7wPM&A>OH=;VAjjB'
'F<vFV%=3E||1!cax7Or)7C+IENzU2(TSAVIbYY3DQqqORUn1+jF;%##=zL>6Q+s!^gbbD6LjNHBQSw_BKh+zR{8r=j#(JZ7M+4KW-lz{9NVyH55P`%K;w1GlQyg}b`!JcaJMzdw=P#3^TarA*fW?go'
'II&~cX9j;YY=y<j@5nRmE==Ba-+{^d+7{qcPeQqxolkggIzJnOb3u8cW`^qtjwPP-0OULh6r6%nksO={mPq<$T}<*`f^4Idu2^7_G8qeua(`sLQLfm%2{T5Hifp#=ErN3WIotF&!FQ~A=GHtH%6{Vi'
'!2K^Zed6L3Cg&TFg=O*vX(?YSB~Rs?0@v`cH5R+xVmHCcn~ZieaSuz~jj*3s{0A)du*FKANy!x@WkY6)JSyKIRK9W_XaOHa<-3#o!|4Xecv%+wL%_!f&L%j=;@?VmDalfe*$Sjoge;Y1T$b`u3)Ipa'
'MoO<tLQC>Pt#@i61t8@BrlC#GN4SS!cVRyB49@1)!EC^p<ThaT$`nKAG*XO_8YzZ88l)1E=n{qyJR(yJ4YWwHlv-hrDe_cgwvtP5jZC*9<z!|<mx_c^2IMgzG1ZXrm#LTjrHV}VGGz(vlHDXsU-GXc'
'D5+)=PUA>kLo8GSn#pT;k-Ww-oVZH<Dc-v*H%QVr_%6LH5*dxs6K2T?H=MqD;5^g|)a=9LJ*EDj+dyW%Tg2P)meS%a*FSkLj_EpA<^{1~T{@Qsv1hxK0UjypTp7geN{VxXcy2lHd{%i`Q4oK(S=yBU'
'N!slG;d}P~@I8lr_@3iGe9!40zUTZ8-*fqs_u5ofkDJQ&4Na&S$_@>!t{Kjb4jnpv5<5=t<gjt0N3t`+CQKa9E{+&Ip_*MEF{OGas~<gK^i;0J!)k6fZo)m|xy!hTL&tG1f&m0W2}TiYPcVgG7QvkH'
'!-tLLg?M!eFPSJ~D4#fG*aTiVN&1IOLDYOy4bsLZ)Qp}mf={g(KXekGQB%`Cp5I?{&yX6vu;!jgHGIib8Gd;a`65odhLT5#S>&z+8M=>|ptJcNIg+$6bBM{`G!8RbRS@55gB+8=D$T^LvkVDotsrj_'
'pkACb{G0C+Bj``x^|aK9FTqfP;RGEB23qfG<MRG7%gz!;0_-Q1D<%3J(7@VYj5aYgLu@A5EU;Mvv)9(o=9I18*3UNEb{5PE+cS1{c5!y)c1!K{*$an4$7dW5Iv#gQa60H*;=J5-n(H)6>0su`XP~z~'
'(1eHV2jU-V$vviU6*C<7CgDyX<WHE_|BChDS$2;2&MxD0`1)-)&*a-0t_MGc9r!SuD5fpwi+5mr_>ldJeT3EMzp*CyjC}>&E8npHV0Y`k;PN<$(d860{GY*!@OPZ+USofNi%rK3*e|r_j@+5MaZm0I'
't-t=bzBiml@@QP*+n4v_{rLbsh*$HW*pGahzt8{0KjI(rfAdfIH`x6;&Cfux`~p@8moXo`&Tl}TyPg|C8jhI7dkS9>C_+Ry?gnWm5^?iVXOSbih+L5etqlc`uIdU-iZQrR{T=bHcn^9Kw&Gsn?a-F+'
'zIYg19Lpd_wF0~xtDvFbS@D8+Nqhi33LlEy;$PxptSwH8-)UcT2Wq&HGclC-5?gX5N{+;GoWwWs8=83x7c}ECH1inViNmldcj0=hDYs&c`F;x?!o!e>Jc=>>80Neua93bM&B}VETIEvSv#|zU&HRJh'
'4_XJppnV_;x&oxWflAUiFc@-d%lKQ+9k3hP1NK5c!9J-&0Q@SyL9+imB>OKxw*MOB=Wjxe{uVdk20eG-E&N3r(N;u?SP?IhMYm@1d!?dG^unp2)Il%<+9jk8iMi0;Fi*@E3&lgw2O%|2JOQl^PeC)p'
'YSK_()=eN~#NLKxiXWk$;=H9LV|AboX7?jc4xk|)oGFAM2MN$!kPXcR-JngN4@u*Vg8qQ1&=_z(bObEn%S9G;PoIb8gx8U~Eqo_(w-1^ZjzFivNl?`VP*W|aNGt51^}-7}FG3-O*j}VSt8)(MrUaUu'
'E5YkCLQFs|<{;fxo*z)rF3`q7XxTUc4I3B4bz#Kp&jItj0L<;;loaf{<|`#iAMhiLz+UP!$mmHay;Zb7x`B8OcEfyveNMU4d0O%qDD}_~EwHO8_ccR_pCAn;yMc=Ur2&aw9zb)6-85_8Lp)D=rMx0&'
'L$2NSk%aPo>cb8LdXxODFO#cRe<o$&0zo(6K?3c_J@FI7A@U<&1n5YvD1V{*B!2~r15F9cqR+`YZ0IJN6wsHz{XBAglELK4A&<+xx+|ADON(fA+#P#9g7x5XrBMn#E&-jDl1s1;muvQZT=EC@=aN5g'
'fYf7&y>)Y*swq!HDNn;GPa`Q$qbW~gDNp0k`w7Tv%bZQ4oZUw`n?X67MLC;8IeUom^eB2q!ERv1BG?O*##bp7uTv^EP%1WY$))%f>C|k86(DXHhwh3b?1?GRkdcO+HU(NNvUmr$9ihddv%J3@bO)|O'
'XtXHAZkhtU8O7MsQ=r?TC-|!rXtyYrw<|-x#R%vcQ*fR#270m-=(v~w31kIYE~fArxc5NI#l3K+gKB5OosAunxp3z}*9CZ7q3>cL_HGnt=U9Y&Cxt)Cm-5HpJ^}p~Pr`i~8ZcJFeGYW~0^FCNvEya9'
'uRtfpt8iZf?Y{wcBlKdt3HKfByu1f@E96tR!~Fm<svpAr47xHthx-Nec6<r<E3}fYar3UDa6)_Ngw~DQ3$Z)n44f-Y$WzhF7C}p#K+ACl&J*n?4Xvga_xlNGknsl2SNMr^^u*moU*LR%KX6#_iwyM5'
'C78bpw753Fg`nMKqPOlL`T-X#+5#6YBG3x+(UVjH7Y5yQTJ-NRq62#LQtT@TwA5JO+M&Hl3EDEb>j7;w;A_ShkR&>y*YAZDfq?#+WbkG!5D%jL?!@nfxVcI|zIX}XMx25RXaxF*crlxEp?g?#!vv6?'
'o3<GJBS}Y0J8<JkT{r3ALCqySHx1n9X1Up_7QE-<n(>^^!(Q#<I16f!kbM)nTN1EyCiTGNKod+i(go8}2h0N8W4na3z&y)ev}%HpJ=%WsXNOTQvYuS1W<01ae5mvTsJw%zgu|#zqo@?)sN52$q#i)Y'
'EQSu9O^v5!xbw#rIS)gwhM=u2#Q5|&#{Pp`o^h+t|0r<6szG1lVqR%0F2MLJXjfS4f(IDuU2qd)<%>3^1etdipgCBeZ$x`jd@UFm#tG+!GBz{Dl`x@AFfzQe643<XMq%1E!MG46qzT58-U=s-&a#go'
'Io{%+Sw*JafkOM!mwYHLKT3x;y%Rv+^QFAX9LT;)>OH{BPwL&l^vWB#QmnHwIiu9lp1{1uG9+$i8{)ZFiMKhPd<)=vgl4zlm=|cRp}U#qcffeiem=KAT1&Dd`kh3-ZJT`8jkF*%rb4EPV-M0gUql@#'
'=Gl*=Zu5BDWHuRub!-aSavIuc2HId2+E+HMuN&SsB1F09O<I*IL_ds&{Y4e6v>QSkM~K_ZxtgZS^cAIRag(>!;jP=u7^p;Kxdl^RTu3ItygG2FI0jnrQ5L-H$2n5a)w+r>fAc!wyCF_yjWv|sj-eRL'
'p}nXsIBOlR7u`B`8+};xMkaf_Np2j#b05G1rL}NlW+KMNn^1$B#Z_re^SGEnHJaKi#U}dVZRWJiLK$UjXzk8u>+Wdj-e~9kXyt9t#@nKWN1}blqIJikZ6`OQ4nc3qzC!jCvY(K>gzO_^4<Y*p**nO-'
'A))y<DXsEN*~iEpM)ohVcaeRI>{(>LB6}6trzABgmlvTSr}@ma>Ds0FEcS;M^H{mAF|SZ=++mHPZMH^fkdpChHP7FPnSSG(evkNw=JmfLjon-H`Aui|&HMk*79&7|#<TR>$|f~vKx-|RRMl!W`~XIz'
'#+fhrVVeE^)U2)a{70pD_Abj&bBB`j`CDb#v(>nFXQ``st=2?$BYD+Y?utgx+mz^oe_Emq6zxnQAHwK&yVZz%@5g3+t<tJB1^+Kb?^fx`YqCnaUHr{gZnyv1vKHTai@vx6-)vmt(bxZcrH3BOV3nv)'
'Fq-(VT<XPe9z%N9-f21y;5RU)gh1!5!0NspFp?Vqqvge4INxp>@(&7mlS0-}$XhZbz9>VYRiX^!47RZcO`z|4U=)`<?As{+`z_}do5?SAB0W#fKCt){w84p>9koF!gl|FXjsS=IB<!)TMVmT=J&UWL'
'elL`D7Rq)MX5G(HI^8TY2F#Ud*0z=0CD?BlaJK`_!>U}6&RV_Phvff7$~W@w00)qE_CeMsKhTpC^yK?yPky2&Khl$v&7Pd1CqL7ZU+4+tm7gZenI@QD3G-VM%sIkbXo5LQnDb3A7YTE@3FddgTxx>3'
'N|@_SFjok3t!YYeVvdvwE}!5;xakuuJyGe2rr8q%J<-t<eX}Qa^u&gq*wPcZ>o*&#u{6|BC%KxED=E2(k}D{zYW88}a;Q}ss{Y%v`M*DxU($3Q|G(a;5$7o%dW&9M2_Z#y@5oV8Nfnczoe^2yI4L5H'
'y6pb}_Q>rr'
),
'b': (
'c-pkR2Yg(`@i_kWor)#PDn4D&^`fh~qU$G}dhfm3ven#suec&Nu#Le6V`FN-5NwJ?5<`LsgirzrH6-~4(g*<pfrR3?>ghkb@7>eMlCeyF{|`vk&CQ#gnVp@Tot?K!A&R1s;a3zzm6w#3ZGYydgrffM'
'7)8-d<qh@CqTL6|DeC?IP?YB<<;|@{&;NeNOQEDkC`vl7zS-&C^=aO6ihAP^Q0ZxIDQsDP$HGbqnUmqOwSRH%GW#D|ZSeiK6cw{-Ztu!vxHX`U@h8n)w0@2~+VK;LLJ1W0(`oZ&_s-Hk9s3GJz3^A~'
'-aiijaV;@FgXi&c>GKw^TK8~z(+3pw3n@h<bSzrh-@8&%44nULH_&fe+`Dd>pbVwJ=XrpyS<<_BcF*Mf2Px`3cs?p>+0vD(hVP}^(Ecj?{jwFam(7dWy92(*_^}i{e2Jn2@$?xghKi@CLJ!gl1bU%X'
'q($auk@3ZsUwigP=m;~HJ~LEI#|&LWlWwADDhRrIhJKYwq(F1cUccYt7K=qGdY@LLM_!{|7b6mBgLMab`);j2&3thhy;fC_UxkF|XxHwls@+}8oQEGqM@t$TOBM_dvm6MH#26{uGqLo4k(9b~c$jU4'
'z-bPih~XUmJ|6!Zb(%WJ<L~3~&ry$IIETNN$N!qTm!f$5y*&Qc)EyW;hM%+4gX8jZmO2{2&zn5{dFs#9eLVh~JpOs=w;0ah-^Sx#pq{6W@%Xp#_!p?3P{$|%#*Z>W4^5_0C=v7#bWZp`fmWhL&|R@w'
'^bKuc_M<vx5Zy5Jn}uj?H1j_5$LD^Bwns6W=`#m*-m?1ueP-{_n@GHa5>O@3)=8k5Or=pepo#l0H71t)j?rsVklXL`8e{b$VfYVpYs0F7!az}N(fVfQI4U;UY{tENGlRj*z4RGdT_DhuG^M8`r^88~'
'Vg6~*YSYn8%*U2=of+K$a!Q83p&tc{(L-BCFpxxAl&YdVZht_MNb7YD+UL!qu@y<^eBDfkxy-9jc+1ST8HR<%p84MTo&CY!oIMTRd0l$+PKH|@sJ7XvgKE2RxjCc>^zW#vy|K@)^c!%$N`@u4Ezn~M'
'(c>lRCHR*nGJgUxCxFZ#u?kp#wy~^v(7c1z>r>E*<~{xXz^uKk%>N;exyU6`cuK7+=`)@gTkGn#&UC{#cu(oCwmYf=N@gBzjb^FF#NfUG&2pdNuVhLIqXQ46aoeKNQDzQW#x{6!+o%T7o>sKyDs6%`'
'u_SAWMG*So|4JfFfa`O>mV@rs(XV4KP^gQE5v7X7pm<L6MxzhLZvb}y8OD-W+&vtYM}%4oLA5^DsH?A%m8SPC4$Qcz##oxE_bN)aw3pv(3z>RsrYxo0E`JQ^Q?yd4L6j^@91v@!y1Vi+D!d6(ocZa&'
'7Kc)@BPCU+5sQ_HH({+23CLIyvtyh3hKw=7D}hTm__qYk;_u_}&r!FLG0)=f<MGc?2ML_T-^=5FO>H1!p2gqG;m6QlZyb-Cv(%Pxxj9R1rS9bP-vIiL!}^b9wXZLs6A*I}Wiv0I2HoF#%P_@xN)P=@'
'u!U6KQ*tT>e~JBUuwYGH$u65UW1hw8dD@8XU>2aas}|>^i4F_XJQ<7!?Y;$5!XxOXWCWS6Ifi0ADSEoe(C^Bq@GDjR$_!(#d7hzvp{rrfoM86+ea+ta-RZ~gxd;8tV9^9?Z1$QgjX||dW|ao|cGlJo'
'^!a5D?M3FZ(d}9$)UMA&TDDgDm0-$dce}V<-a5xuv#r;cJ$G-jZ$S^Vyh{?<bim$cFSA56{S9+yx`@;BZ#X;mq-axsJp9&|oJR7~r<s3%o|(TP^-wWNWWMIc1$BvxJ&X@{r}4anN2MLUeuI1y8y+<&'
'@FN5)JG!6g#y_hu`T?f@0Dg$I3e-q?-@w_Tk5~nvMc_sbevq}%;qwBW;7AmUZ({MGw_GTno4@|XK0ka&@MnT&<nRs>JU6<;;?eh!dF3N$XF9QMw*7O%za_TKw!e>W{~U~LJkLSIfoh0t8(7<Zmg2GZ'
'a@YWs;W_Rbtf>gu&JMpYu54#1HMaQSOT*{U-$8%iQD>*dfZH$yh!^qUNgw@vU|G$2XN$33r8E5pJ@V1=jUoRAlgVm9g%I}Orw@JS)61*5r_EoXN4AbU{m`MX-~Je$j^*qCc@Tsd5U7A1#Qv5soJL!b'
'?)?|Q7=DesLtj6Eo@5%3ChRBE;mK&$e!xSXMixc`{rjh*-1maHWJZARh1eJ%_z{5Nyz=^MuRMUBTJxhH0M&kUH<;K9%nr1X$!F)zsBRb$Lg=#$7!zL3W12<+Av7Kg$fIu+-gHxr&Qq|eu4H!hGiXrZ'
')tg5?U%uz`X>`nzqqCITle_lR7Obpevc>@D=Z6Ze933bYj}8<7=I=*KGk<s=bF1qFFfUF<7lHdvlbK0jUA{zkmt2K&>^df^14di1!CSJvseEDXPnj&tl{r^uDRYc4fkzhSJAXr>mH-#EyhfrK(h`9O'
'Irs+<%@BVgn8ImqWESSUh=g}8>@<mPYuYn6D{JnarpBA_zc)3T%6%%8zszJR^(vL#Qu<YY-;K3(JNg482pH(~A5mvj+ikU38ckNM&0d|QCJ_O&Nvt}=jYKoCb{4*mho7TfAtQ{1@8#iNQ%_LTICRcZ'
'Pr>LA0Q^@V(>M4pVi6EUqiaY;H?LyiS0eAV<oo9G@91;>o^7=?H}?Ady*Jj>ZtwOVRRyXtY*j(EI#^}Ps0yff-frW0yFk53^o{%BHew}W66ZmHr`Lm-a3LQ4+l1EbJalO1ZyHXcj9_kV@RtoRxoum$'
'aZdyD1(?ts!GO=-!0c?`sNDtBSo?8v@uJ@6;fR?`*a}y6?I<tb(Y1X8rnWKdAUM|E>_s*8EA#ed`#izDU0^y`YtsaoU<p$wEqF?5HgO37Nepoi!fWYoYN}5uEzlI0m-?#LYlYX)qf=*9NSCEsI&0`('
'UDIL+Z@Y<=@;wTZ^|frZW7VqcYp{U~OuwMu+6-_J`qQB4cwX0}=R_kNCz5!CdbDNlop<gXIE_MCxw%;bvj!i2lkK|~!#(%MTIM2ni{#<|(u*MqbO0@gKOz1|RYjBDgBZ{hAQL)>5gm>LX_KM3R;e|c'
'iW=&Q%r#r<LaXOn%hRWIrCXflqWbzGQ|XqL+Cu^KFNs!|CX;E!VwJNhP~Pj3d-VG>nR2xXU?Qcx!e7|yv+1$FjRl!{h$qK0upW$1A4_+>bNVg%%%P#*(-!QZV2+^gAXWi?HAe<au>m~)mp#<h{!oP{'
'=jN))o3noembKn!v6yaBX?4o&LkDmxL5Ns>L~N95PGzSVPYNd}{Q2+tP^j{B?f%~01NEnowxprH6dhw`u`5$_j6`if;pwoIH*@i_PclLSVqMQy>Y%}1WbhVmXe?ip^9*_goTSlOkZ!AXPMxu@zG!Vd'
'`UNbS&)}6E=7{)>D$f5Tuq#U34uMy5@KhfDBjT5;IKOm)UEvb^eLVg-@IME6{JlK>*VG|)g-h`F^7vm<ck%E@e$Ijy8;_r})O}?3XFw@`COHDC7|)YPPrvlUlg~0=oB<=F5rbnaf)zC#u#yOtUPyjm'
'K9vXn{T}l@Pu*v}``Is^J!(DnEKD9hqHD-cF`a>ie#iFPw^3#AJVYLatg21C!c)SXFzU~!va%Z*>Ibyi8ygxnm7mrG()9t&X-&31-KTsSB{prTEDr|DE4MVECzwV<NUIGQBL9LmA(KLX5S~LN0gpha'
'H^u6Osqfu5@P|(>y?^^{zq>%6`PHwOQ_OAezmI0K`4ak6IA6kP13SIw)5jk;%?wKFaTLkCjhsXK|H=HCwWdS#6U3TKSFxtiqYz8>Z%ww*lB@UREvu<omVX*O-*{_pa9OXeQeIN2b5&VRqn{YFG{zF!'
'q-i^=i`O+E>Col&fhw6pb%R(VG!$geTqc7)Mf$UYi&Q`7`WZMP@J`O|;>fy24*0vn>lzV)fXRonW_lW|D%TAiL@O9@{cD)2TUVpg;Gssa*|Ew$A%TAa9+7_3lXeu%T>5%wh^KJVn)z!%JF?;Pw1G~C'
'k!FTD0J|k_b;_y7>jzRMl2nQ{k#&XyW|#z{!Kjzp)zN9<p0ey_+rnA*q<B5L7Mm-hvBkE0BYNUvxl*Z}suk4-vTZf4+BVcZ+hh}q*9hf_b7wI30sqqB3-oMS5B91id5Q3B#;u7Z5o=}ew?^!JP*Q2X'
'-`iVKvm!5d*+#ujsr2df9+k?|FgQr-i#N8mZZ0X?+|s<EbiXdo0v)K&wOI0WyM{gjtrJNF2(&(v>y2NK(Mb3p@NN$N1%b1gxya$i(C2!2Yy$1(e8Aoa>>(cetHu%RAs+iH>V^?)o|hQ<Y~5H+0J?qz'
'*U9sJp4t_`x09!R9=y>AC+B$D7v_&}a*oHoK;2IAC4em$g#OQjxCQ3C*(!m@9qxQngbn!EIl#ou2yDC>t2KlTCSWpf(QGX36o|A|X+>~`bzQZmrAVY+R+rn6xp4M=+UL@DIxR)pvP08V+7|D$ZG}<H'
'RtA=$W}QB3DnbJ?yGr3uM*k^QFG~z`Ib1S#dLU$}ao0AY)O530yjH1FD;27`eLVuTQf1I;@|v_Rh1{)WEm`m|ND`!qxs`I*fX0)@WQ;UvRvt;TDVi6^M-Rni8q+;8b(W<ff0ko&mAkD(s$Eu_+v!@|'
'e+#1hnff-X%hB9y1!;8C{q?H~X=Yav^QFmP(i`*QQCGUjP++x`WfXPzgK6&cV3xJkQ`?FX3}%UFjYyt=Maf&;Frz024;G`+1N~7sd=ci~k0&}R$g1XO&GP)*r8On}K5wr?i${f)j1A^#7#6zHO|6YL'
'loW4lY1>r12L^;WU#HJAoAdOjc1Q+ZM+z;b(>k0j8>O{KA3!=C-9Oc**SO?zmnPkpa-(KzTl3~p7;cT5^=O)0sm(FNQc9(%&Mhvvp{Zq4X<-hrI|-%^cDIzv1}-OdhwX9B#O1_`LzG<F7ask~H*ljL'
'$90Wl^xx1j{^&=IASSdZf^ktse+izB<ZzmCI5}EC2W=9D`yU!L86?pkEPk-FYUlL&HHE=BrJ3#0=+<40XYBrf-4O_!NB3%(Ui!<7TYl8vIZ%;3zr46Fppj=U>e4U|xHB?*UTcQ;PtTQ}p*Ss9f|g-n'
'T<9OqI5{R@Q2Eedl;%+BU2;vxR1uhASzFVwt+Z@wOZTQw3^NbqYMnAeVTQBB5a_bISzXuP);E)Dr5Jpw<~#e+PfQ&hig#-DZn-AQm|m)y<=j-$F;G#urLAdQDa|YtpqYkrU4he4V$^9n0|98Jc~cq6'
'TiMV*i}fcU5AjtiIj{L56^0iR_$m(m3J<R&esd-3P5XFk0$s&I=ZxSE@wi_#jo=RPxL>u6<pX?X{a7vl+KeLsm@&~qU;!kL-+V>F6_O7yZ_WzL3@Jltk|cHFRC)5LN|-vqZRIp&Opf0XGbuqX9Qp$-'
'SOv6Tm4|KsS^`1~o-~c2SBJ#RXTreD97QNioUBevQ6!&&hmVJ;O_2dLb}R(wD(JNoSc$nvjwT{WgToPn|GP&AT~#&EQNGEMXK1rovel=UQ^nn`%o#<+^Fvv4SAmCAxU?GlJF{k4u35b<O(DzFqW{F8'
'{FU_$tMdz2*VnEn7=W0^n5|)dgM^i!vXwAG*<BBa0H96%75S7G+*VgshJO}pJh%p#-GhTj@9?8if7hl0&y0NL1pV<4&UaDyB;S<^{jr_&$G5U@zVIxq;PZv2PSJ{?kGQM`sw4f!;{Vr8pu>K8j{rrn'
'P$P!INWKYWaZ%J_vVZh9c(#++6#MMCw=wiAKud}Bu+VQ_xC&o@`yb3#MC)gt!_XIo{nTZGdlQR`&51zIgA7w(HxoKU%r16JMw4Q4>g3?yylF+AfFKGSk9g><)?NfF3<1&X8qlnO&#8enkuLzjZzZU('
'`!#0E<G+7rH&!04U>3bKiMbE6kDr75>c?Sy0WQ%me3K3N!5Q#PB1NrDWt|Ea-2O|RDpn@>-L5w8;Hye`(g8_EXEAMJSGa;dz<im)<+R84@c4cH<4lV)X!Z3KhuSj-(Q^0{$lyK=sZO0jdZ#bK0<QQ-'
'I+)F4EGBJV-L{@}Tisb!e}8GHGxOAVwl!iaKnq7Uw{Vfoy=1=$`+&LNaq$du?Rhl6b4OLxj?T^<m6ba>$*iI$GYqXOxuLmvQ)%g@=H?qp_K}H2ry~;!=V#^;OSzTvcJJ}tZZ5IGTe&E4RRny9gM$y_'
'ed!1lu(w{;EBp{}S57=WhOE~pDU4ZKZI;o5^BO;BW#p}+McHC3cGydd#uB@u*!b3vpXcrz&&P!uC=!w6K}4dPC?AIZAtJePNQZllZSiAjD&8Ay=B$Eqijacv2(M`JlDyHwHt20u3=Xc0Xb`<;G_lQ@'
'4a_;gBg|8g?GY{KK^$^@tB~&(hwK93h~=XP!SeB{4d&=@_BR^Seb85*0RyXuxetu}#u!y@#-xtT#go9yasKE6`X@YR4bSY5KZ+7vF;jRQQGBrWn7czKR$2-x3eBOp#U-2FLFX)cN?MY+pd#NK>Msbb'
'a-&r;MatBvBB9uj>kQPHjmG5~{iLJ>p(I6Y$Z-a1&1yBt43PcKFYyi(Uu`h5TRoC}^s)c4vtO`iV{`rLLa#Nq8alvb%E~Fq6?%Mjt2#qGi2hZ-vcTP$>z$UC+*wf2<KLWV&9H59JM5Vd@-sM5MNI{t'
'_8@&HyLUG`RUC+jVp2SK+YcqmB#AnqPFZXAHaSmSM!T7H&#M(Ee$vLNLQ`!JeS7;VOeqT}Z2?M&U{Sn(#Dq9H|5QqqI-Rn{)G+7C!zi8k;8!~BR3OpahCXL0cp+MC0WVMd6{Y~n_V5{m5S^m`*lEu6'
'S-m~Q+29AC9UQy>zN*YO9eh<+K5At>6`?}L`F)(X_>kh^#9Q3Qd5dik@F5=l6^@<9&;ft3nC$WZqvgP3I7=jeoXGMOgRh^4Ib<i=fUStsKKvMP5;z=!2AeL?KVG!p(S?g1fBDI|^PU9!185ok8Ttq{'
'GB{7;g|*fF@SJWWI*H5;g_C^TAA<X{=a=QIP^*^ZmM;iBnQ1mTpLCmz&L{s_u_!kuGczZ5Q3dia?^(TGE6ND}i!BXiHo6<yxgsBw^y~JSFP=F4o1TTge417qIl^3EK0kgO!5-!Cw-6IFz!T83rQyMV'
'<K2LO<c8*{7SuRu4OQvsVr~4Czn<Q<@|3^2Qm$OD5{YDV5_1pgWBWHi&j2dP#N)7XaQz!j5W(Ugyldw97>7M}Z*N)Gl0me#a$Ad~vss;Cnq|qZIE5Sze`#p?mf~gINW&;<Ru`bD8qo%+x+nk}ka(XE'
'b4+^ghnyAsjO$h4fxsW-;D4rgd}0MZWao@39-BZPWue#xF!yv4$Pt-A(r2JQGM8bGR*0f5(Tau4dpj3mZ3`l>M`w`q638Cm3{vEiX}|sLi+}zz|9nILw0??2FjUk4w>zjD$t#mtV9dN8OZWZ}vdvxK'
'-j=#D?A{D-Pa%#Rx%~4X*eM%5$8)n|)I;>gQQQiW+Df~*x%9l?cl4b+{2mStVVS@~e+lqS1ilIF55uEU1*sg|#KPg<?E)Fm_qPHs!Gp+N@I1lWOupZY`dK{sWfqVAD^JhHw-crpOYIf7SUSV!qjco^'
'NIJ39K1_#wp57V3&vvwzrH_t>`JiV;@UfkJ9=_kiKYw?GoO{s^D2mjZ9HKu3Zw-0eX4obnnjaMt!phbN6=EK?r+l7Ss9=3-)2ckV2+BizZg-m}(`L5!^_{A$q`jeL8*+CQG3DXd5k03jAf!|KS24TM'
'x>cByWax<>lAbum^+Ys|z=r<|zYfsFY_1k|c(JDmfQ5Z|>Z{X-k3D%0b}n@B&>3_mGw+X^@HotYU(@Njv6XH5k;*ntPSJ*@=8eTCUOkCc1srz&tEdU4;=C0#%;Vd)qb64<<Z6a-Ls}Q8VT3%#ji=vJ'
'c&CoELEt~<;D5z%4qwXSpQF}B;7fV@b5Mmcf-mRrVFb<@!ItybUs1~<u+=>F+4<w~a+X>Vf!)gUa-O=IGV=JXJpOs=VGQT+Q+etaHjYqF<*_eN1C$CX+F*SnxB>cQ{E9X`?j)#ayAyrDyoH3!7bwUm'
'dQd_1x1S9D6jekq&(OsK(+9c+=;9lhg3m~dSPL!90E$VJ6xOiZZrMmVTQt9A7XAY*oU_hn_ZMW%En|L%Qe|qjZ2o+m*{qvS7dI5yN~R>#2VE6ry7=#MiA2`_SEWoUUx2M!Is7fma&@F??uu#{?5-oK'
'VbDj4>U5RIC>9$%DqXdz-?_7>XjzNh(YmrEqoYBImZfJ%tU-v8trCM~fhW)2w6w5baid-4&|s@pLgoru0`0xQWv*@|>k2IE4v=+p9h-hs9a~NL%4VCrb#=uB6s2;(hKA9rZlsGXwF?Rh7uH(nVy0MZ'
'$%3S(Rm{AGqfqP%=;Cp!)<#j5qAun^<Rj!;*0SW&F?me`Dz8T6S7`weu3e<hN7by=qW7VbQ<;CEEJnfgD`2ZZ%VxR(?^ezpRkJn{83#u4W?Vs4Dydkr$Sh)+L!m6n7Zp19Rze7<3YaXe(Bi86bw<Cg'
'(O`F3<#+xwL7WW1=oE3nMupB=<JD(pB&3vOWR@G!Qg291kxRvrP0$B~Ycf9G;l}DaWK0tN2>e|>%cSD*r9A#Qc06(TQVt(-0&_>O<s3GQ;NB5jIgk5QyJ`$4Fn;^T@&V9J6{qWD&~;pduJyI(Mdni!'
'#auoCYF;()3RqGh81#9%>N~2_3InrCa#op4#&(_Bcv6SDnfuYk{23n6)P2dKbTxS3@&Rm<3gDxij0)p5s>Gm33|#4d)eT0C-y#-U0vctVrccv4&04&&)#++qTUNZoao53vXp2%W&B)T~vNNPA={m7K'
')!wwYs1SyS%lxa)ahrG~c0ijGuS`SdxMoF0x5`|a)F`fKv*#~ru({gSl-j2^sqZ?tNgUa*)6iwg)rT7vo8>PvZ`TMp4X@&?*(37!fP4U^h}sixpE!Zu0S$lh$<UcU{DH-U{7i8;XHt9O1fFrQ&w`u>'
'+DE<_Q<G*wbC{#}XC_7;U|t%)4?%xdz%$LHzyHSOrAX}up+uk`ve2a%S^-h|S%Er=#WiAF!2A-Ga@nf?BbI3zJ}&4aSRb-jOEK2J(T})VG(VXSK86-%68mM_J@<QJeE_|KK-qTBC2?~H<j&+g?pH65'
'@F?eTzZzC?c{WPm=5fDOV+t3s&LX5d`|5a7o<-Q!qhVbNlla)$G9Rujdtzlz(L!sTwn&nud<Ct1zI&d>u}rH`s{XqNV)x6##~~kEe3iPihgS3yFMwwYrD@7n(aOa$=X)H>bsCitRqhG<VH{m>IW$p#'
')TP0Kq4vbfFEOi6ptdi5bC53n=RcY1{b&Jm$KP3NKwrQ!Y(<&}{NIVQOb<BAnp-%l`kZ+7a6MWIsYk1Q`taeW4{u$z^)O&Qhl(I#>A;nb%p=^~CwLCV!S|_0do0x`S7fAFy)z4fEzZZ$ED`x^@yyH*'
'wmKgh$^mn3P}$QIZf$J+ib7vc0kdlifG!z&mg9ak=XE?nT#klWzwN@^2hZOPeE$rU0^h~VnXv8_6P~}L4h=moF)Oq#xz*oS1X229%s#@6O*W=+&OfduvBtMttZ|I@$cqX5EC;_IVi4A29p<!l?K-q+'
'C9B$;&bC!0rK?&qGh0`cE4^lk#0*Ink5MEtdgwZP<Kn`?B~5mF(~`oXMUD0Y5^FZ`A<~R&oi^Jl0bWR(#DdRrv&L71M;0#S;peCW5pX#V|B8+L#?Uznd18pG0R9fhv@Be;)DB7AYgH|o5!25^{pK3t'
'Ip}+a`sf=bE@LXs+XbjaQE@$92-bn?nIfy1gnUHSx_slt<ugtUn`|~y3thaZcixI)U^gFF%?8VT9EB>N@ZGg%Ej3F+p`|smXQo>$>D`i>z+^7CrsYEo(srvc-Lk!E=nT=+3VINF|9jP*p<hoiON1U-'
'wzkJsI6E!%8p^Y#X~n|1iu9U7y8fCPB)r{AER*ZS*%PTfGtHjuxdt1Tm<Q=6Cel9E^K7oCu3C8}(W9=_+qSKqbpj>f4x5#KeD^Qt;)Q*YomTos?A}wM@=OV_oPC_ivvCT~(4UnRC23;0)?Zi{&=xH!'
's=hr~sIIM7DYV)E2IVZSEZUlhc289blcx%$DO089JbPY~#cjJ$W|4|SLTPe})EKe{o9zZXLuBD~EJQi!B*wu_h+<8gP$Q|sfFvCEWZk)|V4-E1wR`cZ6(ts<)oPr&Z;Ci%&nrEF?7QyJ%GT~Jn^s%X'
'y;UujtGZ7tN>!8>FfU_C5q524M&R=h2n|1a;!(PI4^xJIir1u<;g^nB9?Uw$W9r+YLi?+#_T|_-tMdz1xo?H(KVGX(*KU!?6=^G&DBMa8iM8-JU~`FA)VF<_ZMFDM7OiV)T3>SV->y)$8?`VeYnJEb'
'Ew4c>z+e$P-xnT7Yp+t>_HT(r&bi)Dr|U7a^2CX+S+_r_c2xm*UP$Pjp-BZW;RkyoG>Oj}VJ}76A@Df9`bfp&OL_crkY5<Vm-6`MsGB43<vjjZ)RG8%IgkGpwJ`#JgrBqQ3U~}ZXCZF^_Az_`dSnsF'
'5`^=Xv8Q+Kc=E$jV8=_*t>7<6ZJXc;c4i)xx1>+cpa1ZJc~89bWdEEeS$y^xyl)GAl{@^c;0N&B1oM_Z$eCMGuvDQ~Tv)sy_oT;Ya-D>_m&}uYFI|+EWwT}FEh<Gl%zakB-#YRy6(PeFdCQnr`g&jg'
'`CD%+UGnN1bn)TC%;(HI4?ToTV25A96Q$wYNHKnftz%0%xpmVChN*R)JV_US@dYD)kYU&i<#D=>Sk1UqY`*cT*#085Dphuw#XTcGr^|f;Erp#Q=gekRkt7(Bo3gYg&?31-0yQ^u)snox?Bb7^=~c_}'
'QVo(-$<irM<$)f+`A5Pj>9_E^LQj(ZBpeaAgx~v8@%VBMA0o|y5o|e!jd#AVZ%_el2ES4YSG=Ji=FiAH^bOK6pTb1MJicQQYGU6ap|c70l@)JXzA^w${s~#wCv_ix{Pz3r^Uu#%(6s>cn2KIPvjtNj'
'?*VUKH1pLy+<w5QYB%B>L?ZpERIx~ys+pWLCD-oDEh*?tP^rZMrNYu;sAybEH>V^egC~RuFlckSP#`3dPMKVnoRSxOhqU)Hx=D}%87;^%HjnHsahpqgvB?|R%}!@?R_h!`OHh%Xu280@3sNjqZg;h1'
'dbPXC(q++UEf%fL!tKb-C;R3ioP)sY8sT_*60ku$=rlY1R&Q@nsEuq(z^17V{p`xU3E&g7L3h$p$V4dcnjbIjx%Fa19Z592VTyLoIMD2FUy|$Uwd6_*6#fRgqtVaYO?$nbIW;-mg?fqPw%AEhOPbW0'
'1`I$i<0{vW1bui7wi1S0)los;<$K^0z|mX+kHtIJD}4}<!}lH^nH~PTnmKoLY24(=gM%1<Fw<;tQDJKI-$$s?e;-nYsS)@!s9}7T8rUUN%OXvb7wj?}Td^RSN<tbAK9|4^qv6btkw(x5a9tRF`3MJ}'
'OW^uQ_%OW0g-Qgk@bt9+`40!5OW=l4@OSZBM^PpoKVkS?w1k7tC2+$C9JB#BZ^0up!Wo2K5}goRCcTBFN2{ARG#J(Dbtx&vnrw9JXlCQQpl?B@UtgfK=4w&>&@f)Zqz(^9r2!QMRDn8SC*=xC2JBBj'
'pI}|FT5KC0_Vq*;t6S93ys_S-!HpQ8kzBJS=}7j{2GrTGH2X-B)g%YCBWKg7h7%2%%a@y1<)Ylx%^E}EAlo5P!~X&~Uj<I4fMsj2uUqc(e0S?wGMGF8vpJb<wQ&h)H62=Iis4t>;JA&sEaprc5#Sax'
'p~Yx+-It>Ed16_ThmSCC9X^aH&}e9QaF9F!eeGu6$2y0;aFD*B(d~>9;Hk{}Sc?F6a`3enKKw7{eJm5eGg&xwBM;9ca2E$}BXr!%mQnQMQ1kHr5&Bz3(T_tu3<o+}BIw5m;tImhN}f7Eg_s6wFVFC_'
'V^A~IgJ}~Bc!sAPgM1jy^~X0n?=e&Xb(Di|A#fK5uflMazMzVy9}o2Bhv^fzlY{#(oTV=q;OWN${RhMJ3EaiOt1z6SpU2ZjXvXk5o_-!rAEA5<=jgBFb%Uy&;-IStl+_Jt1}J4^w$M+}L4ekA{r5c6'
'%)$j?0<VvR<Nl-nMBoiv|Gg9LS9$}1H;%wzrpNSuLI+{5(gyXmIgm|i0blF$MwHgVIzxoQnKRMo`aPjf8!KQflNf#=;%|M#-{@OwLzcBgUF2C2Dqh#+W!}qLHqB@29O%rO<}y}!Q*=og^6V+dr0JAu'
'G*bAnrfD>3X<F^w+`qk#rUx{_#Df}*rFL2Qql`*dGOIW+uf;Q{^(xb>vZ$!z@$qQe;2`swTAHR-r%BbT)M+w}MutDI|5B5P-W(vW0Ad_5#9$7{cuvRl$Gtv&^iD(|!F8#K-g7Gq*?(R|H04BfGst?0'
'?~oAbC#oiPG>)>BIO;%n?2fV(0tbz8w#eDaby$f2R4~Q@{+PRbx_3lMxmOY})(b$&F+Hs>omChiLQKrP$w^oQ3j8BC4uCr`@Z`lil(;7i*Tow*AJco*Gha`XOLpF#Ft6-f5{*YW);Y01C1e`REWg}@'
'5j}?O=m_?5_YMWH=SM%|m~^iU6|bG)9Xd&G;P}DQLE~tidc%#wE*oxr1L;9A-qV>qZgU(j<F+z%95c{6rUl$?*jov@M!XgE8TvBptq8n663%Laz{B3^6c67(;Ef}2hzN0YK!DC+E0ub2`GbmvS}uqH'
'??&ajdbQin%tu3?qrWXUzC?OldEdVdf{{d#rw+qYSm&vDUn^p)>m!N0_&iAW?@^RE<wX(%c?chZ9^kKy<L`F#H3vUT;O%4J0l`xoKKS+-U-H;bao7Zk^99U5kP7C0Shux8Du-Rj$9l4)N1-xyIZCyt'
'Y0=Q<b*l=aaFm3xkJGqHB?-UHi6hMDk*5$V<i$IgB^&{?IzB#raBvhIBquTgN0^#LU;vJ~IR4k8(;WObfzKEN?;~?o7b`*GQ#|%M4m%RMh|Hc{-0T@3vnPu^z|$shkjFfn7QK_kZy?!mP3)ENUpN3u'
'qzz<+$z}LSNTwYH!J0sayY_TB;^Pj*#@M?nD`$C+xO(@Yz0Qu@m`;I5sqq}morz-LV{B)XTdDCL$(i{{!SXxWO|=GvCQn_xAP`tk_m6*c9$sGXiFI13!(g=8U;n6azB~NkGV?in!X63uj!7f^XM#La'
'HPwWp;E@P1`hSu`%XVn=Um=V=nq)B<F5PzBf}u39axUupK0<QdBnFSts9YlHRLG>cVdtiLw5(yTHjWq(0kmE_R&Z9#s3=~{-;<E{cUZ2DC{C`+|Ak%Lq@y^%o|D<mN$5G6Gn4KZkq~>P!7BuS*!$?w'
'=GD2Qgp7#x1rLE#DX^F2!gYqd*UvsH_e9xcoLIPt@EDHv$=DF=fH5<R9W#PCWGoTeBk<XgaJHuid=3}s-WY}p9wP9$BXDl)eM{GZzf6bN7i)l|a3F!n&KQXTD51)W;^vHTEE@ZtL|U+{XJO0=L5f*V'
'4;(d>XIfjTvNYS1O?h1#>zmfsnJ)cc9OK=vG%igsd2lFDVNho^&dsqeTrt1J<)68}cxbG(;@26ly>jDjC-5wQmA09)MRsQWUc4K)k@m=ImznP&MbuU@AAc`lJ{dK_juDyS$q37%O2>;AMu{}mIN9N-'
'6>)Kd;Po??)?teitT&ZAGg_*G+U+UE{OO!DUyQ6;OJ`=TgjFkj<7z&*7*`Z*tgpWg#yV=@%#NifA@H9DzR*KuW8SZaVNS}4^LgnDEZ0O>j2ubd3YNnNSj5h3QC+lv8%a9}d~qb4?GXZB!oul|JX}cN'
'OGn^%B*6&lfP7LKiT17{zgA=bqobb-8&_MBF4(lV9E*AREkWjx?Z}8oi<a{u4bG!44jm+O4z%)DlC{FE7$81pt>imei{^~M^bqs))!U_?AU*#b&7WmEJC^v8ZwL?AR?WbJ2cQ2D5o>)XJ8V~r09#OW'
'H^eB+r&s5Sc?)-Qh>Oj>i#cMlWTim(TR2)r%de#)mZ=bZ$F+F*ZWVFSF>4FhMplK_?5wSk-ox<Kk#J6<7`}#szstiH68PE?IJPy2zUyfbWOY@PAD`?scE!Ujc_5)YCY?$!(89{KZFXDdj*h%(nU*@g'
'EGsArxz?zDa;9~Ev%76sPG-NQSY9Nrt5cR`Gh0j*eWAd7yxQ@|(`@qCDRFlwlz6%0%$(Cu&{Lohi*ApN4OpaxRF1#%z@Hc9l=2b&0(ircU5CV)0^wTzL^>AwB!X*Ucq2i}=lB*htZ%TmS{7y7D>BUG'
'ndzk_<@A~6>HhXzHLix9Ohd6(Wv&ZwG7PN$<qp-#gzDwxNQ~2PTWmEm-NETq1uBU-JtbM5JSEZUzH`b{M{BmTu_PoHnamjyxl<Vys{Nk%p|W{dky$}F+D!x*K^yDaa8@u+FrFw;T#OLOJm=d!(NtE1'
'^yW&Zx!j=XoME03oVKgR)4FKIVjDWV{>7cjRSA_VN|7Eo9-2%nZK^6=KP5>vH8C;W4(vjL-q}%8;7A+AA8~K&dao6Dlt2`%8!v~>r_jTTz5}iMTRd$`bD^J0WJQWv($CB2)}a%)@v+@H$gll~^$D`T'
'DsSMd(t=*+;O7Z^69=D+;jI1$eDjrXx|P7UaBx4N1LIXNB*+K&Ue3clh2Cc2Q8y9zJ`R2w!wH=a34A|CCy9r56ZkD0+!Lk)^zY&6$J5KHGd%r!c>3}5Y7FP--^0_7r+&l3y9xXj4*nH&23DbjJ}rk>'
'ISnF97@xC2>7%0$N!SVEG`V5C1NbEL{mh$@nQafa%6RnB5$2?=+*-T6F0>>g-&U`;=IL;{Xmn<soxlf?n^8<kshAsT*;KAiy(=|U=~kOcQz(|lsGB$*HB|H1{5|%Uk>)Fc_iF<1Ca8xW!vs$vhMgpU'
'igdgXcpM1eY{LlNbLcm)SzEAW1$wP92?^0H^Ih^xjm9naEN+jPoDgH~^6mcn@#$r2D=OBOSKM&lsVgMnjeT%1N`R&$Og6gJaAuv%lBV*S;?a~uB#0W+SFWfpTbP@(sJwh`sX2uk7axM0Zdjoe;E{V>'
'QjAu?L^-F|@WM`<*N9yKmg{cdIvVyw^qA|bn+Z2_p_h&_C+$#y%NmBgUYC)lHENj`2p3l|gq_?j1dQBg1UEu^a$FBnI9{YI!I83Xlvjy7De}Ep_bv@3Cmxs_SGuvO<%Y5&p{4h&ZrfUBtDhIj27cP|'
'%pt8RWVx4lreezvdp)xq3P+=^XP~5X+cdOD$UNNl!z~r4ykdQ2sK3&xPrb*Yu*vWi9=28BE-C@I!|{fZtWriI4Rrm?(ia)rKfj$Q%i&z?^>R);BIs3+03PB1yH5cg`Y9G3l|bOPM#4EylfZkL81OVt'
'@t!7u_cSr!X`Tx2zd@w){r2DJCt)KLv<g(BTqItS;;K$|)iIV@cu~>u(on}0blFwISnA<y6UQg;e+S`z3R*wBorU9;0e*M{&gD)Q3pPUTFO_7V16;PjCy~I+$}fsUKJLXs+GGkyR06WB5cmutA(uz>'
'HNqYsLdh0m`q0C8Bs}iO*Cg57DvD;7Rn99?*X(G!1%1}Q<`7~MXq7gBbDgQW)I>!_sn@;F>u;@Tbk#1;LznOV@cE%qHY#ApXdLj!&A7|2#tUM39k=D7b7Xj4y)iOCqe$HNF0_TcwTslOiS$>SQLe%U'
'o%e2Jr}g34<Z*kxHp$*zQPj=yw6pa9`ur+$$<=s-oh9HdDiFb44&DvFeh#@#(?@nRo%P1VxW;|xXdu0vWHlJBQwXkCM~r|Qb6|szQ9MfCgyZ@fKEpX$+)C`-C>1Yt*7uRw6df>3xMzOKy!{NyyiU<x'
'X}`M-Y7$5vjpDX|s{6hi|4%)|O7Xw-7Z&Q$hgb9&n?<1)gOp*v!R``WkLQRGZ-U+f<oPLbUXKrn;GSJw&~Z^JGP|*FPyh?)8f>C^(kkme#$`*eowRa|!3%SUdDuyR4c=cqe&(Ick)gen+k1l~^JVKO'
'ES%{+8tmWpc5va5UUMDJYbk3N1pEtY>Dz{u^xd^6NRiB<Q?Li<;_SHN+L`fDxi~>nBS{CF(;4wN4WoNUvc6Ym;_b+)jwgYWE2}!Vt&^))b=bpM+zu`~Ey3xEY2m64ddAQXzN@ao3~iFS4rmYB;)w1)'
'%KU*)z!M}vr>O$w0R0%92&;LR>6#q^Hg18<s#u4Bja=YwWb%jKaEFtl1SElx8q*myX;QQ%x6Pkg-m@%6?V2;aBuQkF#Y~EeLR$~Y<Q9X(?bGZ^%Pwp4Wp!k$)XV{WQ)8(pYfgiGN}5KrH(rzym+G<#'
'i<_JEsI}1AlUbN63p%D5s`E|GrbT&qyV)4*fWQhIPJwY%O4VF3s?c?@EaAr2*VPNNc2A;{E$Qh)8BuYQqBJ?}AV&AHT(x`l^pa$eDJ?oKPJp%@l7kphmrt`>24Z-#+e0e#eb5!4_|!OwLY**p{X!}E'
'ecIu_2%2e{_zWMLuNdEB;Oqo1Lu`a(V78JNc6TwHYm<R!dt$L@hRY-bw}#wu=!5n^uq|7qkl!YeS`2C4Y^|en7M(Mx|F*@ghB>;vn~<8dY)&k8^vZ%3;M?eITAUx;7AP=Ja}?$(^W3HF*29A_iN<W>'
'BE3HLHa;#H{tNwckVgac<8F4vGXcI?At%V?&|irGPmC`<|H^zSNTHvASno-0HC~DeIrt+4eku~q)y^0q>z43NB!TA;c(`t9FPun-IQrxq!@{fkvGH~XnNM+o-bj3ix@LhNd<a_4?CQX~4FZlo1Uu1e'
'wv~HP$Rk2mZ-ujhWeYYZ-XSpi(iy>cdv_0j78mxKjPk+n-~dUv96OC$hx6p?!J}XqJrPHR1V)_`VnV3<-NIFMwQCB8f?kCuJ>8@5`sw<?$I2Jw<}NCGOy+4b%HX{Kvn;*ML$SGQI0>^J@`<DZZ+19e'
'C*c!wSjy;#<2XkaVAY`o4UXJJx3<Lir<WKsdDirNMX_xbGKF{aKuU`$)EO$CTV@g*rG;9DQf8Q%IOS%M*aD`Gs+gaQs=;I4q`#sAFcx#!y&ck<;g|W?mr{M<6H$n#i4;9Rw1T)!5{+`_==SUtGqXMI'
'D~l?Y7M5;&sP`9tuUl6twW%{J%+?CK#wJZS7aT8Mf?`%2cDEYVRO4l$44XRhrnPxp{f^mp&G+XngtZ==vSBXGNJ~!*ET6tJvnE4qQR-_IJ#7!v&I=%yOLs`BjF=8!HW+3Eli)O+e5#C}W!X9mERN3|'
'nT_BIsJ-OGKzLamOA^HjZs6qjxcc@DRl)9%qduf9-g<gv!$6N$46hpN#hEP&Lm2`2w4dJ@o0K$3k*gIxh^D-_Ftcgi(1&DS)zPuJzGQi+xuiX_WMgk|Q0)q-B=D#~nqHQr6B^~dnvh~L9fP9dq92ra'
'8@Kcpb>}E(F7wA(ASif{yp4?Q<{#*DGOx0`r|g@Utg{zm2g-E;{dQSzi9()Z)!NnK_(Nh(ac55NcKZ~m73WFP8%s+<`t0&_ckTLC`{w0ZP23>w&zSq^0ctQjcjJf^8h{Ll3CsXbGPo_tsE($W$&4<I'
'D1Pz0Tg4^6PO((@9MSsRt^(YbL%Y~4zQ1#Ez?M0<X|R3sj0#O$%dJcD21n;$n2UU6rs9g)Ord|IN-PlY#E#Tz9?J4&8nvFpxQ3S6k-AOhKeR`0aAsJ9+N6PBQejOB?gcM4$W`n<OzmZN2<Q*+>8$7}'
'4t|2#i8VdEQSdQ+JMaQ;O|~12AhQV0?};^xF{Z27QUFJfiL`@`ijg?$Lf)X1rt89XRF|X8UiJ9Og$HXS28k$L#F^2Gv#*HmVovu#_3Vz6?DDcu`XEw-oHt%+M95of8f8TO8P&=s#f81QXJYFi@x$=O'
's7=8CWXLfzQ0?3t%g(UT-(MUqUW_U!nC@68m}=G<F1_?UB}9wZsTb<&;|Kp2acSO@!Kl9nMm?^YXu_xMM##(;Onh%&z|App3a2?2(NoR3^vi2V$=LUC4x?np2K%G$=_kUK?O~4xp5n*Uh`kr`_8tTG'
'Eq%h<dx*F980rZ1;WhC8LH`Nhr#bi&)Qu#A`4OE4Il=^T@`x|u#i*<10h<R){YOe}XvvRA`n42<^OPSAW?0b$Cbn^HK2nTi_cGOP1spK&5E~PJL_fggB_;Um#K^qlgjhi5u+tcN_PaO<rysAu5Q(Hf'
'2ZCLon_qIi<6deN2Y-OTUmAhq^Lm&+2{uEGU^bp(*^_D6ScYG8hQs=iO(gKQWaJ6ZpZ2{xZ&J+unCSh7r>zYM4PKqKso1P9?8z(KoLAwTp>yR4^-iU&tt>-VJZlH@r|ze=YRilYy;r<;vBo7!l1bB&'
'gc*S<x4o&rU^VYnh|*QbGKn}b)gG+OG&fWPwd9;2<`KaWIN?Cc#<Syb%KHO>P)GLOM!I1%m+D-b&D>Vy&=vRZ{Kup13*$2K^~>-U;UnEoZPAq(l{${ORHZWI_7qF7)@yC5%+jEa*3GfW@q^)frf%q8'
'SaYD!SBXYr;nn8H2>dkW72v<(;iL|HIB`^sd~Cs+95k{<K2``&Y7*NkJndv^(y$QVaaa%NB2PORAfNDY@)DkQa?^AUx|l#&+R4+WWBxeWF_<>_OmqvMf5qmwCdwzt8_1&8A~miqEgji^=1*ZD$1u=G'
'_Wa}Fu9=U2aiIUHo9gR#KhaZq>`;!X@S&3*>x+AG@_LH&r=~*LOuRytGAU`&eTm`(vKrnPwH{`CH6F{Q?8z$F5Cx=Agl~cKfb^F-bx6^A^62`q%1!qVcAy_IHQkTiSY5IC{?1e@+6UeH_LDT7Y$)t4'
'DeWsXBn_r&3@It;npE^oxIc+3^fHj}cbslR!(I3kB+Lm-1N`@4IP-5d_e*^V9O99m!d4f!e36yoe}q>5&ITHMP(dmn-xrW~F6bz3t@90e=YqfmCJt_5;av6QGh_t6ADxcZNOTPQoZu7gxh<pU#i3K='
'T@3<{phw`N=xrHAFHZ0f_uM~#-nTrx7+90t6^2L9Bk)o5J_UN;^7LW^4@Eq;lcyIC&pk8-ZernA(j(u;aMf)O!S~Vlxo9KAWK+prd;p)d-5dGVAt~B}DB0v=7cC-g(Sj?E01_ME%a0;TXQNyVvpq2j'
'1ZhEs(VTR2&E?+~Z_DxDSYEL$kh2xp>zBYX#%!c%BNQR6y?irQUh9}v=txr~;+K1v&)2N^LOAsqkwhZ?=~Uqtd8?Z)UnWZ$T#EG3nl)F{^2QQ5o&z~zKoSGg6y!t3ybaGEBYD-4!pi?qyy!={R4ZAG'
'F}uExu;ENA7V3Ko&h~q>5!(^^gs(1shJ!yx;Gd3x8wJ~W{CGh$bw7{4oyU)dIN<&<_$C&AOgrJ{Ozd;v@9}*Q@ckyJVw*yCLJLV9#Z{Djl`6xCitL?ZHES`@JC8<`xP=P~FW$&0`U-7cyoj|qUX|Nu'
'lZqjnGr)NaWU+Lx15-e9bo{C)g6%8pXB;8)qf5)9KZ8`;kboE9a$JO9g0ykOX*hFH9BDbcB$48cTe~+np2ch;mhtZ~mcbDCf5yN!k%}n}U+@o7dBx%{AHk1+kKmhF_?ULW&t367``#!03ilQ%)baP?'
'JTES?!Bu{aBSSaRo0ya%<PFk6diKy=6n;~U5;XDeor++8-^sp9N}ju-=HhC3>OUNTD<d}}9PzXHX#16~JxXwMgOOzuV>8wuAItxbLB4a`40nurfQ18>7=C^<ocS@9Hxi$`feLUeRU|$OXZ6G3#|X6R'
'R`Arr*bz{`eT1i-K=o4p=CL2)X@}vXXC*S5hWqTw*%bQf%Gt#fIh%$@Kb}pwG2|HSkGb*VxnlgFk#QnWjB>Q|B1Q=lyuy*PZW0d%Tzmq<fq7umfF4geVsX*jT>AvaWggbfMEJaV>2}1sZqdnC6=CT8'
'aZ;GAMz<TzDR5m?tf5O+O>7Dz<WZB+%}W~*$;3j$^5%GbNwhHXJ*N%6FJmE+8F{Xmr<aU=K^2UFn^^c5+i2$LB@2E6-^b&1XUvkQPstt<KC9UZyCBWfLRfq5BI~}Z?kC}$AF}(y_K{&CsZ}B0k=$Jn'
'fl=o|kF0&TQfd?YL%%8v?^bnkn`h!>N4FihjNJpX;aW-B3$TW)NuCrZjEgCWpQ3OcQD!O<<4a;E3F9Uu*C-vR2Kx{68sm@L@uHPOF8=lSi6nUi7I}uetZ>RynIt(qK_m1_Gyyo-MI-SGH3{j-64}%#'
'g=K(p@uin=e$fJFf*+<|1kXBh77a1i$ioXz@9p>BfBWJ4?>}4^3KbTFLiCGIpFH`@Gbc|zy>sr`we#k!T|1YY7<ZB0OV6C(iR`U2_tw_#ojGG~ef{1U27K9`!5C1f0`$z9JzZTl)z;qB)wQQ)m!-z%'
'tF>5aeZCqCv{4FetR?)Wjp28MVI%6^ec-_EJ-6PrTW1kwxZO6PWrXKl_TKt6^X9Fo@3jNPGD5L?f?RjEZZ0j|+}g6GtZYk*&ZAIxbUL>};ikK5_jFCaxwiJ^>2QVPW?Mrr*l4pg27?VYI6nl=%s@`='
'hA+5bHASLNLV2efeoyZGUf%#~J-F8xWzn4&qnX8^QQ&mLTXg5p!?YOR4Y(D$D?fZQ7KekcwAhB)PB;7;p`SBFgxtmkrhh-+!=@r!OVBwAA0L3X8?~Qq_z!vx&@pXE1M|v$yi1L5hRcDwbY=Jk6K)5K'
'J0ydg_8Du!w_u=jmC<U<n3Gvna$9ZrlKk4xt5UcR`7?wztMesFO{RIk6|gr2vsQ;*58k>K=tAr0BHcsI$G9q8-vx<MAv1K?O7eD;<@aS3dyk7yK4U-)Vn<49s#QN=%QTm}JaaRTdH3VYN&&gO;^pt='
')`vP&W}C@2&s|z_du_$ig4)nK60~dRL$pPmF9l{T1FoRGIgqtB^k&xnwO9+VHwmX6_FPK~)iPbW#?qZxQn<Iecz#ZK@a04_i-|(0PU1`vimdt@Z7#yE`%uQstATDD+)k4Xy@zdV<g|PKV0ZS2Bpjc_'
'n$YIv`DI($Yj5|I*!$fkpCT``=1&rszCODsM0Y35YAl+U?KEyR7)549hOPg1!JFoPLJs<iAHIWD(H#?NV?}i@9J5=oKeO1}W7j#Pe)o!Zq;R$M+aF0#RziP6@!V`@`Zk>fw~^8NyTDEJJ}bv<6oMQp'
'CMd^`TjrN-ZLdA#DY5l?jDAIa_S!#7;DpQ1E~I{^9EotkaXwh?MB3QSwsE_=*gmF>tgE&`<9UkC3*UM>*9YefLC2C)@m_iS11EZqVIFzp&JE}Uqb%P8CjnNHyAy|x!CeB}h+2!E0T$per<4z#cmv(p'
'{ph3Kjp$Kk_Dy#}=9HZNNpB6eur{KF!dD-A--&)ZUJFy9g+^#$%rjF*xblvA2F~<=9;t_R;5?B+Q#KuWnF9AB9X4XT8;wVQ0HIoW(4Nq=v8a4YN7)@&CDuNdH#?Y};12my(C?XT4QNS&uO|=g$j&rv'
'(`C3U7CVg)+J9>Udp_?W;#Ej%ZnytCo0C9ulxwQhFu8GEQQ79!(nEnV%M6Dn;P)iDvwbP(4aDqeK=BR8-<?;rBq!6n!)(dSuw;ZAL{vU!ZxfX+9ZNU4c|&pe)^;LYuiKjyz|sYhuPvPnq^o76Yo0)B'
'!`Eyq{%VcUR2oQD3jS6}PHtoOBP63P!{86#6^!1hK;I~<&4CIXN^8t2nH7M`jk|VM)ZfyZy&>bgHdC6AW|C=aX&yRBEU~v{r(3e-lvXVYwcNF6+41QrIrF^Ct`zDONfNup;lWmiZ_cXuew>_F)>r}+'
'dX(0bRW>_Vw7OyD?y81^{h=FdLpmqnL~WOP=y<UtqcNa0Wz8<BS{!NxP9B=B22Rp!N}*PsB*{?Q-I$YN;AH9d;)GVJsw{rONw9QQpm1f~jGg6m2YQH3oM{O%qnvOuQJolplcw*-3B_|Vx_8#w&J&#&'
'<=4?W_@o>>FP~v&aS>bs1EVTdKZSNO=YN5;PUh|gbU%G&)6nzu>dJ;eik#VcjJARmkA5PWHZaT!D9y<{+z3x}Mm|wZ&N8^NjcVM+3rLg69BV`mjBY~+Z4_P6hDa~up1@o^5YYsCJ6k2_Q%>Gq498iq'
'qoZzCr;&HG2_mCVN6pe4yD?AzmzcFe{FQBW=Pa%EWo7w%*;#(O%Vmcj`j_y|k-b)&HZzph<#A8X&FM)?t9JyO?92kEHN)YsW;l@w>J822bfX3De!x8>a0|!(#+kczdA`$}Ra~*Hqhot{MXt@8x4br('
'lM}>0PLIb4KfqZ_$X+9n&J5+xaJ#4Hg?go7&VVb2JtM<`lxCJQGr6M}I9vBWa@JL|G}mDa6qaF~m6l~^xO11(__DLT{_JeO&E>K=GBdAVXByzF^?&3nE0VLaa>5zu&HsTjd@B^31|1%^YuS*&H2Ma<'
'utyi_Ms3B-S5=t<<$5G-$|}agwsyu2JZ!Vp+b*hYQny3zz+?AuxJIxAkJ`B<Rg1El@u=<6$mnQ^O>6gZLl^Ur3NuL_#F5v>hY9$Y&G7-wo#SJmqK>$aOW1=sz=xm&si|rrjL=jK=wr=w>jU#~w-WeZ'
'9csxeKU_-R#p^?5m%5!gM;e-_LTD--^ihA^`oR6NdP4m&A$361Cmy~H-HWngV(0?u4){zDAEVwtdGNWAItHI(hmWCtR0N-k$mh7>gQyF^ejc1lc$oWsfZ&&q??uD6pw%b~K9`d3G5t;C`!e!52JrjH'
'=W>FNzh|GXpbnE;O>aZnP#);T8rBO*N5qUeA&HGZ+~I;O&`#sj428o@)8d$rFTb{{dfFT~W7<@$_<=&1kS3HV<ndDy9X8nUi;~%^bBpSi_Z0O7Qj=bhi(v;aElnbYw#CDjK^G6fj=q$fT^LSqjb8k}'
'KW)K+X>dOD!fE&*TKIvJyZic9!qqN)E4uRn{``C>eq>j$pvecgv$x@FR{GbQ>d^ztOjN|)O%8fJj$2xL#kz_ttMJQkPbQ1SLRp?F(>B9Z)aEoaJkC7zNwPj6DOo9PQ)_eF`Z9g}j2g0<x(vN?Kd#bS'
'E9Ur)h|pktpvTLDv-a$+I_Gq?M+(O|DwWF0uDg(B?zz|;XHKnB(gkO}LJqB<v%RE`<8T1@PsIGgIYAzLg9>Eo^}fC9HrKDt&Rz}Doo#P#Z)+p5BFt#e^AF%RQ`WNA%#IT(LZk?c=mU={;zg;kwO#hc'
'fUVtZllv8lbd@qbGcyqxUzh$Tg^r?&vuq^>xvWkok;_DBh(=$}B)6rBhcAIe9cL{hd^Z@B3;0K!q{Y6prVA%4u!AilCL%!M*laM7={22mz1{hy8aZzw$dNe3ZjVihi;_9uR@b^^J;i-~Ve-pz$rK5;'
'ku(ZtYALYa2jH|XJkJaCLQqKz>N>XL&e==Q15M16s5A%92$;(O;8Mb7+nXb92;qvj#u%0<;_qKqwJRh#bAL-qzb##+Zm(49bZYz~S19E0gO2BU(;SJ3S-N0xQ9z%anCz6fbIwU55~)-omi|zjDuk1X'
'Q^jONU4jvH{Qv!kTA4TnMpWX6wu<^$ZLuRN4UcXlLHE+n!zIa(pFnc#Uyz)7gFXY0LJks(<fxy10U$*jBo3bHqMrpwaRkl)d8&kih>#GiCXiANB1U4giO?zIATjV%AHgY)z!@Mo_+|q+)($|n(J!#t'
'Y5sqx9kl-%>LK12^`d(Pah!f;6aCDi-Vnrd`k6;$pNIMdiJX4s5&iU|F2N*DKXW;p0rFG{ha*BgXf>f+%0a~N)Fwd^r=NL5Kl9*(rFc$1VVnWd7S_)^qMzAln;`lB2mSo%TKa)JA)G;lmeXh0+bod&'
'zZ;pv8*ow&>kj;@U^;y!%EVd{Wuj-IN^&x95#F`oFlxrdDB-G6;2d5^9b=4Q9^){JL5m4S>hLb=E$RW7pEi#D4E|siib3h<HNqjd$XU;$m|y-9;4QdbLm&^I+S+ndAiw+%_WenEvOs}rSXSaHBC<y^'
'`ki?w*AuOboice+a{T^vnTrBueWkI&A2%g-(v(T!ibb^rH_TSd?M+HK3{|X#)afg-3KliVxEns`cLWxg1=J)8B~{Fx5f6xW^>HB|0)~X#mO;cBQE1p&m90IRBuy0SlcwxSN=?va)eK!a8VvOWj_Slo'
'X-P+Q+0`h=SlpiZ?z<_<<e=Blp*5$KRU2~V)!CR|3KW+=LOC_t8+-xy_T6_g+e(bsW1AqO8~|NNaja9yR;CGXvChb0#KM?S=SisO0P35wJ<r`TcZo~Zw6374E~6>k=vnHmzhiA#;o5t<r*AGal=S4p'
'c-sA*_A<XA?%qVJBUPk`pL9RG?A$6)gt~G=Eq>Wyi5^}=5>FQ3m<yQs8JydkLQYEoKDd_@Bx2amaQjX8w0J1=jS-8{(z$omOrGRxT~b)Ow8<TtP=Dv_8Fd2MR+*{K%1}f{D{7k`+1hsVY+v@=n;N!1'
'(l}Vz+^{652sHVMn$odd;Jy$+KS$#oTFA|%ppDE)^d-Gu@bX9D?=QjkvFuG@LVO(dLvM=Td64<`Ie}v64tl{Dyp?d6fL;J8FckkBN_g-c@tauT^n#%~u#U+oa0+;zN5@yJv6sBZj=mT>7L<)&)Gcn='
'QdzZQ8ob1!%~v*<T$L7MiBsW`BVmRA2%1{By1Hg<S-dFuU}7>{&Mmh}qGKM8ie|o~zZk-`VVvE=IG9Do1!wP3G4yQm*-as^b0vH~2gdPm*f!zwTyh^eKHK^=K@vGL&&hG@iP(K2HTBp|!_}&8DA(16'
'M+jOn`#{an`i|aS8Y-9DjxnuAe{HR_1*ZF9I}ZNW*e9nZprWRu3p;9Ob|uS%k_^kz2RoVP1WA{_LOTTJe519*v>c@+#3scftY;TFEl`g0+$&SK7mGyj23)M3uZ>M{>GImWna#O6+x-ik`>8~mGS!%d'
'&iUrHxh>@#&VnP`emp~{7An13CJrcK34ba`#FSTZ)tKBC9KJ@u<;mo(BEZs44f{|}Ow5IxE*Mvv>a((@<!RE>rHaI;VAK?4n%?r@!-c>8gSWfTQJLnKR~4+ND7s<EG);%9y1C7q;S$NkV!6ofn*LP%'
'{XNXk-Srzv%^4YH);7?GAlqbIGruy-$Jim4leg$VldNfew&a^DhS}-|7FVn9)#X?96`}fZ#@58`8CTiH3h+4t)Jl>tw(Yok9?}ZrLx;)x>l_`hlSNecbAWtaO#H23_&oUEACP=-M7X!Xn3-ubWM=-r'
'X~cgSo$O5z#8>09t=nTpCac(3ec-mBH`AcQMf0t7F|<c#jI5L=ZJ=MrnCJ~a#sa6eZy53Y=+{vr@QuWl9mD6~F2?0#&rm;_FV9u}ULe!yWbpIXEB;-slgspanOt|}zu1pDfv*o}yd$4NZUBNS0fdqC'
'f2dxlZUQA3Kn3(OPr)T;sm$HHLTJh}+(-Qt?$jmEx9cIDE{xoY|A0JCuro97d5YYU)}P5fp2<eu=h1ug^W@a*k$Z|0qevkSw}gpgNQ^ctEbjHCnQUh1j#PEJTBOq%jHra`EA+?3>n(LbV^)UIXjd77'
'7Of^dO{20onAb*nk%kpx7kUY}Caum6FOi`^4{n;BK_bO~1MfF3DDLx0%^Bvj9jO|<CRML7m{2L#Y!TaP&}J|>l%}9rr#48TRXYmst>W7@sh6mC(bg!qe{%R6W)Xp01jvs$2(JA?a3=G!=raQOfO!uf'
'4e%ye0!?8EmBIWA+beYt8POqfQ$mDl9?Ghy$O=|ephM-stjfx)U^%us>UV(q2e9>BP-loB8ruvfyuZozb}aZJNvuht55Va^;Fxafq#NxmEq2%*fj^p?;g2`FUA1;+t!rkttHx=s!$%$9)f@c|iJ<Tv'
'N)leR#A=232X2%=@S~t_PaIn4B)@;SwS6n<#=lZGplutG61Goqv;`jgkFYNPkst%dGllr(ZPgvjvv&wGF3-g`aKU$P3Npa=-%Rd^e*!-5VR4%QwG@>AGRB3<Uo`w0eEZ<Yw>_i2g}aLf;5Pe@$!*c>'
'aU*&*dxkm#MMZ)8@`{S`=#M-8vSGttI@sU1x3Y#GL!E*o;NTXxoegeA0V*1nO0$Q}#p&4u{k@pLy>PM1C?e!G6`-Mk8R<Ko5hRUz24~l{1Gk?-O;rZ&Ux=jeT!lTVh#cPzvj>jmu$79~S{bq$_vELh'
'XzL40Jn6E4z0|bG9+0JbN($?>DXAtCT9+z0?aNgRDD|r|obrU+UAYM|XU1y1azLK%IV~0LVsC>z0TQQxtsJB*WT$L9Y7TQ!2(6jOD{Mym;u;789K_-qBRIy`yQ?v?2vQiOwji`$T3Dw`ahIA*!W3Oy'
'VJYwyMC+h!Ioq}(*LPZynwz^zC_U}Tm$Tf-$oM>g$^|Lc-?9d`9FXh1rA4)T%e6(NUcEek9@rh(@=v5fc!5?Z{fRf+vK)G>2zt2#dO3Xm4dhIUka*oX<}>=^fuZ9A6uE`vanvD520a~y6%5`>9Y6;5'
'nL_+}6<ocB49q{*t)oA_e9r(qZGhlBjtsEo8G|E8#yFij04G3QLIr3cv0}2(7RQ`J3ztEQ0i=R&Zh;o>qV)JPi%C9XJEP$9o$Qm1_})vn3>F?F6-n^qooGK`-UIUp!K8PLVA4B=HjZGzHyHCi9&>&K'
'=KP_<VN8|=!KB9HX4p$t4&RQSY{gGj4xL`uJN~){&aQeO%1GwCSor-cc^@woy^i*RK1sDm^A#_t1+Mtql;z1ZXuV|C-5Y*wt-iGmDi<PNR%^WS%{8tKn0KLVSmBb^;a`Nmq23~`k7+xyt<m&Ziuk#h'
'Se7EuQxp0Oy$JG=cZK2i-zZjp0{}lu;BF4?2Dy^~{~~%3=29Gq=mRE?L_&VwcVOYd1MBA>Sg_#0x~8X}dFE;O0sJ_i^EEol;?E|S(d0MUKv0>7$v*?(ClKK%j<kTizeI0ZPbi}o@z?m?A@m5^4r^B<'
'P2N|6-_MgC1vvGK@R~VApR;o(eTMlQf0GV39sZm;^#4`&Ch$?!+8_8$?wy%V_fGeHy6-^uLV=dj($bAm3KS@neW&c3?2CYah=PcSh^WXWAfh57q7Qk<Lli`wB7z_yA|N6l(st(m&6(T1DEfQ<&;Rpp'
'nv+a!Zf=&7<Rm%gq%rL@E+{H0C?Gm|Rb)_LR8(M4q=j}`gSgK$M>{>95E~un-@-<pTac~cEsTND;UP|b_7irBT#0Y|n=L_Gy@@@tyIc#`f<J5Ohl6(7L--Si_-Ao$RzuV1g2L*P5OG`mNBI}48RWf|'
'-nwNvT$@cn(Oi?h<$1LfO>(?@eNy1t+PCqB%hF$eWv!zF#mj+$48^YLeYTtr1Lsso&0SqWqDPQ3vW1*+t)CbD$nu_py+cF2r@Q$1x_Ei`_-0bl*a3dN|EMmVLz5yyqWr=WLj42WJ>5e>On=nNX|nko'
'dynT^zBO1)5}%28QI`abh?w_Al$Q?j3Jdj`4#6N7Pfu@OmZ=tG8$Om3mJ|^h<r|h5LLUnbW!l=35oIESGWkHIOtz8~+o#eYHVh$ef+{#A?$Z`6B0YmSbB`6>uZ`WH8GJDC>7bRsr-P!0Hwgcb!at;*'
'FZ$jv=>x3xn(2GF77Veq0)}u-C=wQG@UsJoG<>f)%);7DU>5riZ)psS3J=D66L*R-VF7%cZAU&x)(r51WRX#y!2V#{o9S7r7WL}2Xs~G?ITO~s@WMJ+x;Jftbe-N%d)AOerKO7ov+d$BQcPu2SU==Y'
'wyb6>cP*vPn6Y{0Og{L=jT@r$h$Fp2aVQ3!;!(}oL3&wBYX-{=_0qT4S#l8j{0(dAk=6;ZAs7LzFhXr^Fy_(u&=;W9Jy0f)R6Xlo4$&x;nw3wxdgEP84JFG?(%L3Eyf$5&?y?hTTR++juHAvMY(XW|'
'--6QBL;V9->A6RHC-zStJ)JF%NQw!z^YJjY^6spz7H;}Pg*drJr$T%!V%lgH9`5ey;O1fQOv;EUs83a^6fJP>amhlr5w)ikber^#=r(8&GY{dxd_T2Th@~|^2?RMe-1cy9$fNMv0{rbTBnBB{y>atb'
'aH7+E<D4GdW@UAnRnm1<5a0iUY4VTkwzqFU+wkzVfqq78QD)94E}5Ctp)Jk;Jh0+>6*A(^n0>`9s4Xq0zKw59Y{)Aa0`lD%mesiBNsnYlL}Wjblt^xQQb3B)hzq*Kzp1KXU<LjM^2mV|g9cR$9K$ms'
'vil|__RS6t&+eO;)Hgd~DL7e;Nk;sGpY=b8Y<f+7VW4R@eu~<0MD2{0i>Y>!EcBVE9oG0}#AdHXw0#VJ%sZr8fp0)~SVmD{MtJ_5!qiE_BeR2hmjy?(4A1D&B_k|rc1gjiWV!gB$*PJkbPsU$^zsUD'
'bMtGNo1EQ0);m7v380F<AHrOHV{(#kH)eE@z(rs-k3m1C`@k)CfUDA~u1>_R7_W0mNb&{`Sr68>-PnlC4(&q1ida!~)w-ftY+43;B06GWMpTq(aM6+_MeN0~)5VHM3<__ne4+M`c9Ob^>+>wP&B^NZ'
')bDKC_>O6}dzW|K`GCh)e@ga!(+Q|ITK<#i7|ZOC&_NRVOop*@JX9SA)Vq?6f>ZRhapTzRvCQ3+A<EH4nuistttDOusGxCXI>sgynLaKmVySSrZ5PwWU05ms;unxQA?40=vx2vpcD?Ra-%sB=k4YvF'
'Ghl$~ijTL67E@1PP_*f}D2p$O^87M82mJ`Oc@~D!Ap7&Up<~g{j8Y!HFJyPXRTmPHsBty2JlyDYAaCY^`Lp&tDN&q`h?6Daba2&ZaP0{@hbVdAlg+A$B?JH6*k`;){adBQy^=b(L2SFJ<c++%H-yW!'
'=H4}x7w1bvJ6~f**m|rOqz*20iG5HYCS4LqkB>`aM_RY`3itQ6^`F|hjc2&g%g&!YSK8gd#UaK5B`W7)uE7{yTh0(_n;%TxZ19{pZ2Q=;rn8n(Ead@c8?BfdaD$?AJP(*Tf5FUs%a?*-@B*8QQAoXC'
'4jYa}$#N!MCI5#X1g(-@dn)i2%{l2jhUOf1^GJCb#+*(<hHh}(+57|V1Sd^6w8Pivkl$TscxX6I@C~kxt|1;V-5)LJG^0EruGiG8sG*T9e2aR9_E|SEJ#*@dWo7HecZlne64TzA`xZu~3`~pf(>^FU'
'L^u74Po#%?lph!YJYv>+xkYqtnLVQ{KCygycBd(&t$d9|ZUKh0v1@wwUOzb_ef+wz+%fG!BJ3hV+YHM}ADQmvYnw2{m}m@a9T<TBM5Cw;ck^5FG+B!=`T`_B(0b+zd<%LlRBm+;MO1fV5^ANjbuE;7'
'8cmg2J<EJf!0^X%vqra%D=aOH3-Iv^ihAVv3B89uKRn$#u6Mh(y%S>ddltlcxA1M%vy%&R?Kw9qu`D$yKPf6AF32k&%r~&8;<=GM2d|k>nje~w9}%9@A}%{2GBP&EC(^xLMK)%S`{rlBRdre1RoX2u'
'FsMe=fnfHAIj^<TwJnM<v>H{)`Yaf*fMrCa<@hEKXkWEc>}m_D-n^OH@wb7YS#@X2ehRJSo8i2rf+jcMe5==x?32Wv{=UZO%>2w~&uG5@|CGU<GUg=4#SMyd^K*#mnAb5fIX1#KabU;R<5KPi1$jqf'
'PIXM>Hs0PYjxIR!4rv?Xn-FH_92M50b7WX(MPQ({leM##i)UzRbjwVGTPy#Tog@7HO_yB_4xV<_23vPuy2V$|_wzSU2eG0QgB#$WJrAol3+kH8kvjE;-x@?_!?LHB#V3?a&w-ne(06*r*ut0=MR7qn'
'9<h$muAUJdxcJZ|+9}p6Co;J_J1neIc~WwDR#<4KzItF?R@RJiOj*-A3HSBryjHDpqy0VGxVU*ldU;2Bx;Q0x2lT<rmnf#S8W(g~T^Yok#7W|gmL}x@h1WQ@VNUTiw+GkWwA-WvHfdc7);7v(=OyV`'
'S?R4?i_`ViO)`FP%9M)6nXF*#TPG!_^;+ZO=^@UMOL!K`kmJ<xys6Yg?aBUsa2O>1#k?Kh>gVU`>gy}VAw-?Y69ck*T?NhW>MO>t?&g)!*K%OZYOec&1#)23I57s*J<(a7xmuo!7^bb?o3`R@gE@=0'
'<nO6B#>ZRk2u_SYyzAX}ckS83-#fOV`ZD)gL3CkFOoxVX#gwVW-vi;B?`vN&9aw?U0q4!ill)^PROpeD!kE9TG4H`h`Mm6D{;2l(5j;<6`W!h-G=C4S-(2zb;6E8nnhqvGUZrEwQ~M@Hq<8KR;Q@>a'
'$e-J<r1!j@@vh}v61qf(r{$!Dy9Bw0WhdKT%o)}?sxU65eN13LxVMYDkGoe|&zZft_MBCo)6PGmFtA-%WNK89G0e-w-zm0NGV=WxCbu*?87>zWDPs;8#J$Z0$oU|g9)61&YsCk##k|@gDb(!&`}{Kk'
'qM`y|F9;XwGhQv6Xk$QhjVsoM{5Q5jUiRlHEl^XqsJim9s6b<Mv{5YjEUvgU7kOInS9zKf7#SIeRKBjwQ*?kOg&J4vTVqXrL3U}pZ#_REF);#Gc1er~PfQGtNEBz<yeDfVGs02OwTDMcpD(iw))PpI'
'2G4xzo;|+usYhj&JV6M-NRE5}Tg2~M@E6OlcwNxU7e>z+UN&M5zrSYkWIFTU9htY>@~`{Vs{u*={z(DGWPkr;qruzT;Oylkw=~xED`T#g!Qdq<tzLN#HXV09dlC(z5+Pbag{WjmQX-oUIUDz|0B;*d'
'+rchTL2lsz-qwzG{I}Tb5PO52n@e1$P~kd@^t607OU2Bi?gv5}i|If7@=&o-G`r)hNH4xL#a-7t1AWlqfiBUZ!Knd0tv!8gz3dEb{%#rvMXyiMNBaasx!CBtC>mR9TU%hJig#E;{YunIBx*QZX83*Q'
'Ud``B`hAypOk9z(T<o4{`F-N}Q}cu0l|;)(d^gVD4uk6r1?ie77`@b+fWzWLLvdW}-OVw~t!46?k1$ts9lpExqyCOgo!S-`d-^fvM>|yqq+PhPMC>co!?sdYRP#UssY`RHw9EXZR>(g}rlBO~<sz*B'
'Eo{Nr2OONO2=@;N4-fDUuW>o^kBIO$hKGNwx{@Wm72sc_lzKjFO55?W5s4g9U8)oI2}?u|u;l3hCwbS!m&J=}4%jE;7}cL}MM~y0+*<mXnx}_J3HHMXKVw9M(J!LLrQ6t;j64O`oHBNMh>IlG`h|!4'
'`G<uiG)kYz6zuO8{#3ZX_=2bni)*>}Z4>f*_<!*w)247=@g?8z74*BFwUp@~%5<UjOZDX!>-mG~`PW)99zIS@X`$-!3x83jf1ym@*L<nx|KUr%VSXZQzc74=g2HQD!kjPBJKsfL5_)x2o=35xXc3-q'
'rJk>?y%kYtWXkq&b!`=p<Pg{<Dk9NqV?t-&5W7%Av|9^TJA+Sr%qsR}9}f>~Qg~*jMTE2s>gOBkU?1fc5SQfW?9iL`@VTS(hde@zkX^-X1G+Gk#G{k_Fn5dku9m|C^&`E#;(E2i1rDBz0=*3J1G!^&'
'TfIkwb%;wyr`U48828KsyKqP6AU`Kc7re0fd<2~;U{uIwuR=za`fvy6dJyvGI9;q>M`MT&Gsw=C8xXq%HX<;^7%kX7-^}V6ks0a{;}T%wWfK$`8T=+Qa9rXYoake1lgkxXJ6qR2q%}w~Glrcit&r-M'
's(v8pG#}PY>8^yzjz+;jAc&)x&4i1=eU=&?Ex#zj?L|0L!m+@baK%Rr53__zmgg_xxig-JC<)@ZvyjF%N}+54NpVkN(dK&!<hLdJsvj&VR?*2p_1y+fD9y@`EooMDq;JNuXkMue6(P_);3Lf>+&_U6'
'yZ^!`qz0&l-D{_Xx<!SUE|P0Fgi(|Esb0B3o}O(zY@GFuPTnnjB2rTOw$|&d^_ZL3l?@x*ZEbR_Y&cZYx%#y5Np9J)bND1{H(NVfds`b<s@um{wA4jQ`K&In<g@w&;gQJaOiO!1h$WiG=I0YmTXI@6'
'8vJD*7yVflPyA*6UPFEUrnTg2GJXFGR=~I6`z`7Fe@jyRl4lFw0tYK=gOx7R+TN$-THlsFcGj6%y$~}mfSCCg4<{c^`8Xt9#|e;y7HPz(9~M_v{>inpyx{!u^mKw{hw9TJ`5sON4-bQ*r=|ZEvfij)'
'P~KfFq%QO)Sb9$T4&KGZK3-jly!@PbVMexI$IH0Z%E`-e3W$1<p9Ws}ljZ<>X$}il!@J2Bfy4evO<%F84gXPu%Qbz)p*EeU+H`zyy7hW(_+~Xc%o1*S&LZh~G1_GdJvUjx%>i^~_LXR_`tO-uQ=bRZ'
'xH6x4;N04)wieN9O&WArczUo_Q=;>A_wcc^>TK^8+@8%3&4_diK~uST`}_MEVr=4EbNnL(mm$@o90@6JYv@O?A*!VAPpkg+f)r{2^db%hx6VxIahz|xgc7|AUXK$v7ma7b!NI-(=W1uzuRN7!^KQ5k'
'WhA8G=keuyE#JvcK|4dCJVc%#KOsMd+YR59Kb60he~@p=m5NSrR^pVdN`*2@c~1FO`CVhwL~Bws<2AE1OEjxB8#R|SH?{8CcG{)dW7^xgBwdbfxNeDVx9))MsP44xqV9(7zLnO>U=?DOWi{Jsjnx}g'
'H>~dKwR&HDx_+kqE&Yf3PxW8vFX?~LS6XYa72s<fVVz)|ZvCo_l}!hmu{JYo-m<xE8)jQ(JIr>X?QGj6w$IpZu-#_+w(VIvZdYJ8!ETn_QoGf5TkQ7OePDOg?n}Gx?C#sU*$3ITv!8DNlKt!U=k0&C'
'|J{K**g14^=<2Y<;h@7kM;FIp$0r<jJAUDK*NHpXJ9#;UI3+uEb6VuI!RcR4e;70dCxee6%+TJ@&+wGt1;ZA@TZT^z-x{tPs-5keeVrqm2RK(aFLHj}`CaFaoliJ_>wLxewzJvA#>L$w$fbo#8<&AD'
'Yg|5c`Px->O>oU~ebV)L*VkO%bUonuiR&rX^R8E2P0%FS*X?<?U2gBY{nzcH+jV!z-PzsGJ;FV~J<UDWy}Nrq_gU^QxWD6m*!_Y>h)1f&Adj&gGd$k*_{ih9#~F{yp5dMep4~mCdw$}j_lorz=e5ae'
'uh-XJe|QIY$9T8)&hqZ+-Pe1#_ayJR-YdO#dVlX-<>TVh)u*q|aG!}jvwc?k?De_n>*bs2JKlGe?{mJd`X2N>=KGcJCEuIARen}}E`CP8j(&^%KJ+`|ciHcjpUL0a-_1YJKgK`BKhwX+zs!FaZquIQ'
'zs!G)|118x{NM9G?0?e#oc~q-yT%IR?EopjHlRnqj)3cdzJU>eiGdvg3j&7)J{9;v;FiEWfgc2(4y+E+L(ae$6cv;l)G_GAV3*+8!6$;h4gM+kP6!L>6Y_CrNa*Cyd7;Zg*M@Ei{W{D$Y-HH>u)Sf2'
'!aff>8y+3LGW>@K?})I7_=vQKyojC=10%*nOpjO;u`=Sth;0$ok>etdMJZ9;qIN~?k2(@{D(bsvIXWRaJvu*nee|iApqS+`t7F#3+-Wha#YZi9%N8vsw0yngp;oS~=C!&Sn-rT7TNv9rc1Y~gvHy)z'
';&S8m#CyaW<BQ{$$G;!{N&J@yi3vLsV-gb+J0un)_DUR__+sLZiN7V9lZunpC2daHlk`E-(WKK!7n80h-Ak5|t&*LS{gU&N7bLGpUYEQ#`B3ty<nNNNC0C_brMRR7r?g6Go06YWnzFxjO6$zlMXk$P'
'4{JTO_2Sk)wCUQWZ=2z5CbgN{=BYL>wb_@-QteVbQ$tc?Q`@Fyr*=zyBz0u!^wdSE$5YR=&1&1VZU45T+fHlyc-v>%6}6k(Zgaa6?dA3^?L*qPYu~;7-1ghsf0d@BC8Z5ZTbp()?Q&Xmx_f$T`mpp3'
'>HqCu*P*z>vmMT61Z1?y=$0`mV?oA=j(#0ScHG;sDl<KELFSRn&ojTu{4VoK=FQA|SyGl&mSa|7)}*WjS=+L{%(~twpi{q26Fa@z>Gy0YTc2&n_RbE@j>%5SPRq{8UX;Be`?>6m+1s-BWWS$%IQz5g'
'uX5aTLUNLFvU5sv`sEDEnV2&tXGhNc&h0x-?7X1!n$FuhU+R3V^X<-6xk_$+?xfs(x!3ZfJjXnbJY!x`UU6P|-iW;Qc?a^&<$LCr<oC@Vl0PPYYX0*4)%kn#&*opvzg55r91Eff;tL82h8Db1u)W}?'
'!qCE$!t}!8!a;@O3a1s$EnHr>y71+~ZH0Ra4;CINJXLtM@Jbi2E@53dcFFHj+GS9e8C{;~@@khix*X_os>{tTRYg`sVMU#aW)!_yw7=-%qECyyF8ZM>>+0JzqH9Li;;w_bj_o?N>#D8?yPAu2#SX<0'
'WCj-R?WXM(+pR~p5#8o@+tuw~-M;L0rG%FRm!y>BmK2u^Ecv?RLid*4yL5k}hjWinJ=XMiwZ}U>j`g_G<6cjzo+Uj8_gvC*XU|hTulBrGsx9>>%`6>NI<54j(k-QLl)hW~Vd*EOS9?jl^u1d2>eg#&'
'uNQiq?5*qFw)fcHTYI1GeX;k?eVqIF^a<~i&?mi5QJ=Ct!}~ni=dnH?_Br0?Oqo-eS6O-4lCn)@yUPxg9W6UucDd|UU*0!H<>=9Pu66l+<H|=I+TM|5S!jBb&OdHgXmQtsnC0qsv<sojN5~Ix%ajDJ'
'g>dYJRbmyN@^@XO816AC6Fd~|WKHm!Bu@5a_~%OAf9XB~x22TAf5iK+;NZ$+X|R=2OpPn|mNFGL@!NdK5^lb&y1xk*J7Se&uOqE^DO28t_|L*M;CEF$HyG(Z!1B$A^9JICtG`d-_d@Iq4Z&X9PV66D'
'M;@zS|H?gUHYvSeXTg6_Quub{>qq!&+*eR$VS7nle2e7qcU}2o$xA)}{|>1$xP3jy?u6}&9hN?DOJM)P1qT&moupL07{6bWI<wYN8f>PpxDgPp`2y@6OSt(aOEG^aET4wBnXtX3Hi{kMZdC0or1Kyv'
'@+mCx$aWyE26g(Zl!B8i1MUE8&DUVJu(3@uSIV!$o`Qd%B=a2eZSaXDG;yP(Kw%Z=#Zu0oZmz(3N#05~$y>$_lQI#0Bg*+P>U*6e_Qkw~mG>bJi_CYCkG6l;m3NwN^7&E$FP41CZiIg$$~h2jyyX9v'
'ZcDftsRMA!hcCnXA4&x*3w957rL&|Q;mV0pj{J)FZN7}({&4TA&okk_PySye4ZCTs0*`J1H24+BDN+FroeM;IsOvg+55Dst+a1sQ!0uOn&xAh{dy+HIE*z2*{z!i%%Dz*|_)B+?`44$JbYFibwG)1x'
'Wd4<}MjJJDb0t6YsTj5d960Oot=EAYv!oF4Fz2#vuyw8jT!%W>e3f;BZDGdh!Tbf<I!@6bjXmaTY@GSp|N1vSiXF@!U_XI>GoDLQByg+tH+G96v3L03-vfc0^I;pg3=%5rY1jw2n)jt}Ep*)}5%}ge'
'=4*|AYa{V{Jbo`WUsF0a{VgxYczz7_Jp3;;{mmbf!uciGYw%BK`ddkmqLs-~G(V2t&;0do`CX)a4_0++!_T2UeWkb>m-j+=8s66<uR(~{-0uXu7mjo$N#SfA+Myg_-%IJT8^REm-@)@7_*db1O}nYT'
'A;TWckHGyFVMvF5pTO_2YI~~Bk(Y2~INn)OFWwRLeG$J4?D9HSeoG3JAA?oh+V5_btmKi9fvox6=((~5-x(~Wt8S`v263>HAgsm_={|&CQwDb{?1NnJG-|Fs*u}h;D??A>U%G!YU)sH>n-8Q2^j%+!'
'9a(|{fvqzC%2s0D-!IL9U5xq23FDnL{OPdS7-#h0V-UYPz}oXi%x2sW;H3UGVBYb8OqNJ54c3cKmOL>oxWeBNHdN@Qg><9_{ybP`J_XO_;Jy8rQ}#<n+*s>@^jzT2hYiO3;>I+PW1Ru1)bVJi1#p)`'
'9`#v-_mjk3c5d){{eKltnrfDT=Um3lmb@0{GQVNh5|%B7Oj{3}<F-bhF$<m#*z-~_Z;N>$$YMb=g;BiTYP>%X_B-e#NO^(Ah!O8lyp~dQO?>GNxYEQognJwH)K6-`aIOU#&(0uEXFwDFjD1sK-v{Sr'
'8Kg+^FfI!_Q*z_qN%m}@`3!pwbJ0NaPPj)|FR3-+wT3I=GjM);sMY|hWkaP5)!LJt0<QELy9VPOEXE&;9d2>OGcKfKMP2Nwv$geeU+Aq9;vLxixsUo4TUQ65_tymbJ!C5{BA#%+M_lmrQu($Z-Wi<j'
'qFmB7@St7<{j=0!DgH%Dm%&C$m2lUhzutlsb@eNFCw~Jzok5vU4^(DRUhFvw3%zb0;PUbyS}_6i#oLrOBWxSht+ThJAh^lEV<V)fjbiSTFG_Cm3ecRe*wahqPe4jF1ZjPN->__&RDwCMyReWSHVCVn'
'0DTJ!`Xf>PMw}5#LTkM^`A&cZ_o0yQ6}-sUDU-x*rMM?m@E(C*bgR?~oUf6r9JUmA*+JYC_&5HXA2OcU2RmX0Z>x4M)*Y4Fg^l*YK-Pgeeg=INarhF{qlBJKF7g%!+P~i49LXrpv8-{d#P8U=l1|bF'
'$!Mywd_!5z!Br@9yCE%SE;xgY#Dm94GES6Vrng-rMcWVVDI}?dwCF6!thLp;YQ44o+BVu;Z8vQXZK-y+cAR#ac9wRbcCq#;?HcV%+E=t&v^%x?v<I~R!mimV?QQKJMn|Ko(aY#(3^axs=T&yC>{U6u'
'a&+a)%Ev30Rz6YrROK_3FIH};e7$mK<-3&!D$P}ctA<vMtQuW4u4+Qnl&Wb}ORJu!db(;=wPSU3bz1c;(>&7x(?Zi?(=yX?)6=F^rZuK@rVXZ7Oq)$xP1{X7OuI~bOnXiHO$SYfOh-(|OrM)hnZ7ce'
'HGOBgWV&LyX1ZazX{w@qPouP<wp0PybZwrt1f}Yy9r3_YeTY(>)ZWzIL8%Nz52KIKsFtc{<<QEJmDANyJz2RDrFyM$8%p&?<@=S@RfABf5h&GIlxi|cwFISl3Z=5Ej;L;5uT)D=sud{JYSUWNdecVJ'
'rrJ{NHoa}yXF6c|$aL6r)O6f*(sbH%#&phf(RA5#l}dGsN+nh8uew&XqiP%ZkHem*LL1-z<o@3Khwh)e|JnVc_kX^B>Hcr`f4zVAz6qxv!1zksynb<24IW)Az3{f?Y|SstNzGT9Q?xN_Ac!M69dr<A'
'HfdhfjMI!ITcH`PnWC8tGl||=u6Tp*>}9zFe+lUI4A3j44o`8H;p^C+-TCKTga4O*O+Dlk-HvPt>%^yuen9>u4}4Q-8=VKcfcne|z6$Fl%ahgE8D5W-h~?J?tT83NiGxbu+l2)115?~2p4a~kyBT&X'
'-@$i-gSGZe;pYeVNBl59%8x^u?=(Nd&*6^o%ls<8K`{XFWHx^Tc{|C!<KH8NC;3zSasDNr&Yy=av!&dg8@L<yf=0|h9twSEEqENC!Dk|^ulUz|F6d}*WMJ%amfV2Hff&g{z(E#|ku4D;T&k1-UY<_S'
'2bu#ez!IrDZd59j%AhOv3H}^%^D4Mb%B2cv40hHhU~hdk`uSY!urHOCNz0`trKhAd(puc$uufW!@#9r#leAgdBJJcW`A-;&&hpQo8}f7h1wX-0p;SNcDt;L<PTTpn{006aH}fm}8{UKW<R*TeU*hv|'
'e$k!zqo(>{hrT~rMvrku1HN&Kl%oOs?H-uxeJ}<K{_GfxKUh;^rfP?=sy#mqeW}Gb!z{$jP`x2*`GPb=>L(45Mo5FCVbUmRtTbJkBu$Z~;XGkJ#`%TPcxeSr3!au%LQByqoYkzBUcuSHMo1!W!~H?8'
'vj7$e+0DZ&95M=lEDq<|ZCHEOi523Eqz5a7cAj!J2$B?|*jP4^O=UCK9Go&NU{6Eh>lK_hY-hXKA#lYW#R-Fx?7(mG0em3;4{HI=AbS?g-e&vQN9;8FivOEW<ddMoYAT<GyMWdM<6Z{NYy&=RM*nz?'
'|IDxPMJ$=MW+|+r5WZxOv!!ea%VPyBpS=JLN9);3>}9r*y~EyRd)fQ!19pIY4V~mNZqX1o8`#KJxWD5IoMfM3KeHd%FVJRwja^|k*=_b2&H_KjNl7A0V5zJfYs=DD2S}7<v(7Asbzxmu5$ndfvl8eH'
'8Ony>L}er!!A7$&tb&bW6WDm1uuNf-*)%qtJqkTOvmp^M7w19q*kf!FTgX<jXV@zC9DAOvWv{Z=*e14xZDU*6>ue|6!QNzVu|1Fm`;;AH)yxFBkNd2WRk7dMy}iu**e>M>iRRwJV%EV5N0PSFJS6<!'
'`H{A(evaAfpz4=_;YU=z0=%hG{Tk4eUaDU!`LP7mZ-uo+vFg_&&P3I3gSF9e)o%;`+p6D=8QD42Z;y4jN%ecy<p&d_EqDhlejVklBYM(U;NN&@xHJ?vIT3v_4%9{*j1m2B7|yVaz~xbJr$Re@1u$2{'
'?T^qR_{IR22TKF#y$-<TiFjiS!YAN&IHflc=}!RfdP|t0cvHlfgg(#$Z;g>gBQzVo2V(>nfK<oBwruu$5zU5XAdOM@m5B6Wk?&R*L1Lj-u>@mCYO`;|)V|YvscN3~z%x;f;rLyF@VYPjd8&E%JsAC5'
')ZR3dUDRJEJe#D(o`#dbF{p$7DEnZ97*YQID7*MtO?_EvYowaeL^Ykd8fzGDXzlwgkltX*^H6-PCAHshYKu-(3eig4;1g+1q1qO?v&0w$cOZUO;Fl#|mK=+8jnry`>Fv%K&x}$R%27pwl=B;;5RH(='
'br?%^*h0mu=Du5#oBq;d*x`68$~KCgOi{7NNbS@K?a-C{6HyPwMs+d)X^NH^i?9j!;si>o1>xpUJnw?{^Z(I1J&~81z9L&@PVj=oJ%C0QI!PQzOPg3vfVRbL8=Pdv9Z2`Li;%yEOskOK5}}cjkm8F%'
'*%;=*Zh|uxwa73Bjs_I7o{%b=0XQ4;9>c8hIN(yu77X))kZc!oAH(eT3g9N(y~r^C?E-v5dJ`$Xg*6ffAKfv89ESuMlTJ$C0G^XB0sbIe#?v3M)`GfRrT{`Y3ZOH1=NL3t`2q$oNCIOHdIoR}R!xk3'
'!|kvy@Ht0npbAa`p2v!o@#~-$z)U9F;H<(P`hsM%aiX*UGxZ^uV@=>H<ouNec6%eU2Qq<;ZS!dz!wP`oi*HEc?%n+`YCcg)l#36rxNM^Odz<RMs=7;6_k<d6lIlL9x^peA+!f!j!Z_@RxM)%S6UNpc'
'RVyFv#|C#6lWZ{KX=HI1m5uCxS=U|mkiBKW(Fl%J%!dl*Lo3XO_L!5w-6XrnuCkl#DSOF2vM+cjjB<b+2qhfBa)^vOhU9S6rDd&T4XOeXX_=k!OC*>6<NFVg!bkO=SONNj<dcAV8j7jF)iw%~n+f9-'
'rt3do@@Oe~z^EysrMQuU$5%)x1k(xTjP5^vq*OS1<mi$3x+NvcH!Q0$rn)tLN&UKxR(3){*_!UkJma$5W2?szk88oRqBgWhYI(cWMVc=e*-%Q)o_bs{u)iE5(FpX+r$OHd+}?_|hXg(7%RJ~%F5rdG'
'a#_U7L4Q68T2Ig^yU`ktnt`9#Ey*O<g<uH5M1p<<10*Y~x*f4%7c2KXlKjrXjusA0p`XkJyA|$;7Y7+&0e>ZUlTtqdynodE3IE>wGyOhJCE$`Zc6^w$gUTT2vU&!2OyMb@(*}S>+bH~X2K3nu@|A;L'
'+6y{NHQ*IH#?Ejbly+)8Q-qiqfEKf`UU*|u&MROB5fm{N;=YKd`87F1o+{6h7syMH+hP?bbdsPk?10gN&(5gQ=BY%}wg+vSj<G2NbVDYjK01L)?+iNKLg5w@y<Q5eC?_g+5ayX-XtfHO11xmzbkOW`'
'h*DnxT3yh&t3dCr#`v`cqt^>Wv2Ovb`#SpVZfOrz7M2!$zP3%DFrTNo{tERR3oWaULK4;vI^wTEw&0o+2pa^O3fmU89c+78>@MS$lxxtVe+~M5ui-w6Yn0Y;N=u9trI59J)O@M7MgLu!{&mz#thpM#'
'ZxQ~LSiK<302>G!1RD#iNQK)LwjFGH*fiL5*bcCnuvzBoNC9gm^Op_MJ4e6nAuoUM=ghY#Cx77CPZWL?;lCsNM(wXV_*F%D|DAGp6LBw-Po#gLHnp3GS1n2>#wmpThIz&b=@?)GVS`}tHu8M~`M!aC'
'-$1@^Am2BT?;FVX4dnX<@_j=pH{X%^!47~O1Um$F80-kxQLwI<$rP-H6wG1@xc3y`i$bGNJJ|NHX|U<A9bhwIvtY~3caiE{q<R;r-bJc+k?LKfdKanQrB=Oz{N6!+?;yW-kk>oN>mB6v4)S^jdA)<Y'
'-a%gPAg_0j*E>|!9|_(fXbHirt3NLKqji;CDdtz-x=9)}UGL8f?FQx#&A2nmd`}IjCisi`>!Rx3hP~e4O{4=IHPwxY0P_{qy{o$So5a8kT;?y#f7A=9BKT{gcz2t9v$`qaQIq$-`&XOC>wgmG*2AYy'
'_euVBtXp-lsTQx-wTUGKv$$*b6ZHIgE%Fy>-fZ;yr0R;6{jkxqn)Ku*sa*PtuLx}U)_jxlch2%%^Xd9Iu(YbBg!S7~<iUK$e90{CCp}d6Es+;X?V?xL!MkcYm(>!8Sm$d~lvPZ)*R=I(>Y-tsiP|v#'
'{t&hJkMO9ulpm(e9yV?B<p<|W)JXkrsXeJm{dM`FzjL!`e``>$*B^l4vh+XuYdTUitXnGU-RA1teBq%#!vA63sv3_^=(Fzshq6{S6ZS`w5YcPCe~8p>|AQQS-#7)b_nL2q|4|FyeL(mx5BdJ>|3$BT'
'n315_ya!?D(}A$?N6DfS!Ck`HHD-Lj#y#OdCH;G2kQgItG5)9ey$@qTb#rrOlhnR_sBhkAChR|dAB+ALwqO0<juj7=ljds7eCi?Jyz-YL=pX;5GF3gWWf)csjn^wqpg<pH&63^Bs-<VM>lU#$I<C>`'
'MVvTT_Uad5*S_xLp}F;p<s{+-tXN;fX@q4T|CQQPiLF@YY{yDxhqMzrG-AE;CRVlYNbg}y|33C;4oV+kC*v@7jgLaB(sAiC?AM%-&SID5hIA9>*7u}8pewQxJIU49u`x5TX~VJMqJ>%z1NLlOv18-G'
'ys$6BQ6@&Z_GOae)=<4!jM!Zkrx`YYc674g2opfH=}q-1v|AX_*JEL{s9A8ip>`ASES2`DGGKyHyB)E%7B$RJ$DQyV*3a1G5_N5j+Rnwh`9huxwO$BV1fxam7t=XycYMDmj6d3;6#m{YHfWD><h>sZ'
'N4pH5ats0-0>jZpLUZ^C7)~wainbbuJ%jNu3@tSixt<N9L5s~nocS;^T5d7m<1iYu-BPSrmciJg4TXIAT9^p5+VdF6*1<TU^<F@2h!)hN4PU{#qWx^qf}8Q~78qN!<W{7%4aS!CsWfQS*Wup*qoLMy'
'qW0xz;Wv@a9vCB9`W<{%w6;Ck`+bBTfDya$2LV5Vv7)^!E8xIkz#}kLz=flLpTdL^PWTX37=RaNaR&7Rj4$xx2H;H?Kj6u)Soz%pmMFlJYQ!|b;38I-aDf!y69C>wirA_HZ-<s?B~M_G4rdO)BAhF@'
'GFO~SK&L(Y9?Sz!oLJb=j-M;aG>LFaL%5|;jgGKP;FgAPOGCJ&0X{eY3Jl|fVKQMDbiPXB4gn8I+>hZU34M<~Fu2nRh7<mA)OHZ!i}OOEYdDPdQ6p%#RLG>qNa9vWv5(6MQ$2vEi9+ffhT~MOwa~Z)'
'e3fY=;Do6%VJas~btX);B}~;5rs@e(^@OQ<!c;wBsy*STJ>jT5;iyh}L=roL0#kL^k?s$_z*il1lm`m!?Jzp*8xMwG;I0n)$3kXXV6YCm$;06nc&x*o|48^p!RRpl2wCSbwA(AN*@>{35jNWZmlvZ('
'#pq*0xND8^N9+Qxf$^lhU>m|_M%Zjk*lZwdcA_0Lh49z`JH)TSFR<B%u-SpISs`q8AZ%6$n;i(76~bm$+E=xu5sLwr-$I%Ko1Gxzv>#Alvw^T#OW3R>Y}OJsYYCgRgw0yQW-WGWj{zQsaR)|!2K+uJ'
'orhoGu@`Xn9{hg*Ypn=V-3dqC2uHn{HM0hHk1ewWv<JtI3v*<SfC6_N32Pk*YaIz|9o2nmu|w^N9qQ|7{kmPp3fc#alTPxK`j)q9xKH=@jl5dkDj$$f%Gc!Ea+RVewn7UGb^!-sD*KduijsZ9&Vq~S'
'96K-BunX)Wdf6rR1NdTpWY8qf8TfSra9fE+3gS9$1-%K@+y<OqL%?er0j)yA!I?S|x~!w1gK{!B#IVbUKF|iTs5imi9cQk>%`J%plgvMve*)(>`Uq=d{@(mOYe%p>LF|u#zp*n`rgvBY!L9_m6YPPN'
'`E^!GuncR`yWrpyZ~(zUl=4u5!w8NfIEvsHf@96Un15jt2u?KrVE%zkAvl}TpJTpdzQyL7e>eXQX;=Xl5qyTi*O|XDe*@`R0XLX0fQS8Mg0Gp+LF?gW%KtWkJLy}y&F9VM*;^EHh;sNTPNkyR2@3g<'
';`~hT7lOYM{EhN<hv4rN^ACcR1gi;}1;liFjA)VncWYUs_W$Qv7J2xY;4cLKZY|4#bI|;6($l_@PXyeEun};7<0ApzqbKLpc$Qy%Dc%<FpNX*Z6#IFK-B0Lu$9Wy27&zsj&@FH$Tj)ygol0i#5keM1'
'GEb*94UG*RorGRrk9ipN=;TKl&3)>gy0;PG?j;!Y1Q~XwCXTu)vZSDhI3DTX&g671<Ul-pE^x&Opfl#TaLn3Kpsa$Si>L!m9>ob@8#)2Zr4zt>qH_k&3E&_)0jwaZW*n%R$3gWhm7V~d`XuIoM`;F_'
'PxR*k8t)g<Y2Xud8u%og06t46fSc$9a0{IPzKOHHU!{HEhcrna(+S`SIsyEWP5>{^3E=m10{AnX0N%g};Mc5NjHzscIQzo|hZtFLu7R^Z@P521=i`3+Qn_3nB#$6FR+%MFmS-qa<$3aAc{$7~n6>f-'
'd6T?d-YxGXdq6%UAC*6sPb(hsS^1)2gnUK5LH4$MUjd7sVyhSw59=k?E0m3jpAxJ@Dy?9Wl(tHSk^@s{JxeK3dMo{uA<8IayfPKivcfJ<mMANf)p)uNZ*Eq0!0b`>DF>Cq$}#1n@|AK<xujfGZYp<`'
'Dh=0IY3vPah0(ZZydY^C3R&AYNZYp8WNLCXMVeun9-1=E0Js&JiJG@z9@WgzEYvL1Jgr%yS+99TvsJSTq5BQnH6Lk?XpU=6Y0hZA(_GeE)7;YB)0ni1)>`YRb<_H21GVAW7TN^xDW+>XY4f$k;OQ&Z'
'4gy!-SnXu(4DCFa#oFcCRob=M4cblG?b_Yiz2NOTq&=!D(FN-~w4WOe7(UmY)}GZ~)Lzlv02kwZ5Mo-Lt<IqH(D@-wq^=btg4^mcAQfDQw|eXP!3@!j(v8<m)y>i^fTZvW-D=%B-A3JJ-45Lz-9Ftx'
'-C^A^-AUb7x^ucqx~saIy1Q1~itDO$Rl>CrfA%mgR$kV<t@|}`jaH#n(N=L*DOT;RGOcp0imZBAm01n2s(_gYGYm$!HNPK)nFF&BW*N-WFl%7e!@L5s6=oOA+c5iKK7u&{a~$Rr%o&*PU@pU4gSiEB'
'&&p(F(ksvn;0WWU_t6LH!}Trn3HmmWdhVpp*B9$c_2v3OFe6~b>L=@Gz$}NEr(aC&D*amh2AEAS+x5Hkd-VtOhxCVBLR~`jNA;iUPs3c%pVeQqHo(21zpcM-EkS}B3U#avFn-n^u))@mFs)z;txL$F'
'j;xcc+gfK>=hXflVm-=wy!BMWTI*TX3k05HRGH5O-}W?uJ7w_OqJIfEpWrlti`9@V6e3`S2tf}OZ>=UcgkWES<ph_|TT2P{C0I^yAi+TdS5VBy2|gvDR88=hcq(lmSWVE9E194z#djn)isG*$xPd}e'
'Qk<vBf574=xQ5_*3SUJ2CFCDSFr8p2!6^i16MUIsZX-B_;B1032`->|h!HXAK6jk`6P!m+DgUfHg+yay7wHSwOJ?*gqwsSSevbT?$S+_V^x=z|6fj!Wi*SMg6p~Ny5~X&QU>w2Tlx8`>7)mpaV2qlk'
'fbsNh3c*D2mh=MT+nDr;cnkh>1TPU3QlBpqTu*SNh>3g2#J74<3TfmYMPE##Z>7;!vgm0ZJx!o@H_}&b(HGwW2dYSO4V6X2nMx_-QwsT%LNTTAH9h^AU<kp^1iMoFNd!YEerJO2^wfu722S2ZY8?q<'
'{iy{7%#b}qIKd3u=OX+9dePG$HBL(kZ%KX^@&od4O05^c_5|Azj3+pp-YqBCj?#}O*pAYVC+JE~tqJxOZ%N+}+$ds7-w@m=V#4oDe%wbSJu2c$yXh^7;@_Yz7Lxx(O9~V+(2^62pK?B&U>Suhq7=#~'
'S7mChL`ZLXT1GL8$sa{9fuJoxXM(u|dlH;P@6IEbOKJ8bm`f@5Bp5(XTM+y&y>*kI55aVT+4OW2K_7Z6onRO}O(K}aMa`^%EE%9YfZ)F=Bn(flGx)*XDd2VJFoIt|)a`G8mjq<j<y;XiAnI1!mT*Zx'
'gtw>g_7pyq!lx3RPa!Ny0n`)BkcGsGUO;G5X)B=IkDyqyp5USfosdHaP9=!+p~pnXMfwV;NRan}UqEFK<dYcqh6{vW9w+<+Jt#bipa+FS35dJ?T&aBpTuyMV+?rZhz~ush8z>FXK|nT?;8F^)k=IlB'
'dJ11p;UdI_dy8-Zq1{@*r2_I@7AV_Nd|QfdOLYq#2X;h;E^>BWK$LO12vH(M2qb5j^k1a}?{1<tIz#Xq0ofsLFUC@WUyIs6cnH-tAh>&%Qa|cU^FlIUE6CHKUqd4>14nLm#5^zFg1){N32(uf#*?|2'
'#rp7PC?u7hcA(MVTf!g0B6$(soyIc=I@5P6=(_?=!^$2|`i`)L5w-|;h>0F|2>TI$d@Mon^&T{y_oor&3G%-PSWA)HED#jA&3Z|29tAZ^kw*|k-U@q8@u0|~YAN#WM3IjKx2NFAdxR+R0mO?w3RL(r'
'pv#|ynMPFjqeO*ICn|g<(ccS*{$57(_wz)5uP6F@GwAQ@*kQQ|`ulC7zdt7W`xDUL&Y;2t{e7C~?{h?dUm*IsE79L8iT++i^!GDFf3L<o8Yibb(6*N|<y^T)?jfJi<TSBm@&I|5Tp>?XZJlqT{HU^B'
'o+B^RMr-4Qm7lIP%V5{YYcxZ&MtQyb3U)nqHL-6a_5H%iAITpn8??p;S^YBkh<sdgQa;t#%4g*7<jYDv_ET=j_vCxl3+oI*P5SlNW3g5OYm8==;#gx9Hy9s;KFEeEEtCY!F{O>>WD}dNbkc?@`I?&z'
'Ex}@CgHo!LYlbL;gjGf~Fk@jRD>IaN%3@`?vZ{$)i?=t`SnF_QJ4&)wHM?O{zh=C0LvvGeS2>^@QjRL0E2ovS%0=Z$O?VSmtI;aAVeTvUX=@h0HMTG{uA!dsXk`3gf?;ahNSIbIHEt42TbLR*113jP'
'SnHN(dTWMgMm2H!sYdw6!>opx3jIYj?gE%4Fe~tT9W)wk)@-&OWIaffhuo8zW11bB!zACcN3)N9AA~tfVaF)^oNB7H92$|XYOS>P<QH`USNztxXuX8hFVh;ep#qaJLd+1O1ElhVB1GbfWRnT@GYguo'
'g8WknE+)80@RYL0X-wHbu$sb05&V+&6uOfCX|v#~eVY8M2*wlaMsNzj*%Y7jeL%n5OJas6zb$=zAo)`WmeaRhAb$?|Pt&^&6w-r2){)<y{J)St&Mf9n5AwGom``slB7X+KX!=%r@|O@SCBE5><S!&h'
'DRUZ0AuTB&@q)54f>{KE3DT|#b0nBcuqVO)67(gQXMRJ_FO<(UrnhJpTZCUXeIsUj0i|yU?x2wCrr8ueo5E*PIEBz#krZcuDWCizd?>+4dg@GHdCv5MnBl1ulm~@whJYpu5$8AZYso*7-Yq4+r5*nu'
'+_2R17bZc!3?=_?OP&cHA$Xp?Whv=0b4xMDQpgDkIci28*c$}DCisl$Gl35#w7ay;1c_DtG2zUw1oP;vRs=f}3^NHj`rB$T&!4M)N7M$TZz;vMCNZy`Gi?^(W_uAXAov2k0N0uXEl@x)`x9JFaIO%7'
'tC=A+MPi23EW=)u;0+es=@N00Guq=<h+|wsoYgwai<5CCu@*Z@d$Fs37IHjyIk!OU<KM<aZHrxbKh}yRL7pcEvOB$TE!!waDNTiR&Me3dEnzEQHp8rg5$+zCgD@xASJ)4)mm=iMym&NkFKz}Cd1R4d'
'1t%v1)`Y~0d0$@1#W|8e=w{>M4yT%@G2$uYz1Gx**iy*8x)9uu47vh(qdV5d(Nf4p3bAFOBAkgkNb~q@@`LhJ(#UVitSCgRMDpr#r8vot&<gr3%GD)0^*TpSuOhcEGBf$HwvsoH-+=QI5oaHT9~N=s'
'dF0<G;*j4~T1O#hX{8-#Q4z9)LRO0qP^8dYA!-2kjlD&uYUIbgGHT5rymL(s`E;THL!bdcq?1A6g;a_#@|TD*lHV3Pl_I1S)qqU?B&q?qCS_3Ca&5|aayOzv!)j|IO@y!)AW^B{jLH#o7urA@C~}~&'
'#hrvqeq6DvUAxp_CHCD#TU-WxX5sONJ_N!?nJ`hoiQiah9!|wJfFj%tT1%WVora8DA@B_l^d7LWz7^+34NS0VaB@`ZuYDgd2_{4JkFUcx8W~m+R~40BUO|4#(?ELKp<W215N9=Hv#24AUBbUZ)Q#$2'
'LE*D&+cQn|6E=yxZ1$9iun#ATzz#LF-U2&Rf1$vFx?JIwxwq<Cn|ghS8Z%gY3!{YaM~ZK$eri3-*oBd^w)N=U7fe?gww?&p*izYOUL;v>t&ovGERlvS^{!B9$)89^K+7}Duq{-n_cpM&Cj;lTk|gG='
'V%3U~xg6=_fY*d!^ob=HM)EMR^c9SA*d51g0E*lK4-y<katMAXb0jc03EUzXI0G&e_zfOxu|uC@5~s9l&1nLfHqpHCFOjBM@I5>(ST3YzP2&9f+3LFjnja(hT5V}rZE17F*zkXl_z*f>$HNNRW0trt'
'4pzt!3k+KgD`w=4s@<$wF%O9Q&-T@Gzk(GvxE)sg;tcDg>K9gUu?kL9j7HK^VpWG47OU_a8uiyQsu7$A3%{uMP$p{maVF|z3&Cdzu2cQ*Q@B`#Pi94cuQRdA-zs!0AY8!LED-z)0*W>IGUkBtwn2M0'
'l>ZPCAd|7u5`B9y>?-7B1Lm9U=;eFS&kv!W3z?>;pl2NUW@62lLu<*kycfY>f<gv46sJPSw=C9}TNJTkeO9bhrDqkf>$Q&dE}n(%asg+GIFQCg{)7yIG?@#Ds@E+c^3$R`(DQ&e1YeV*2yUkMTL=pI'
'qGfz#joc1jsQ5LI+wmZ|ofSBF7g9Z}dvT^wU_0FhYmv;UlcKRm(750f-VNvC9yslXPAo~>_3npNtL1JPPxURi(Ob@c@?Hx`*P(ZoQ5w{-Ly1vZ*RdGzR9=VPMrK=>pJ`;7B?xCTN{aK0&`?!BZ}R^n'
'Z?^yNJ-dJSp8Y?3&*2}w=lBobbNYwx8UEzGfd2hQO_YudjGHh}`g~yj34^860|$;CE1e~HanPvYL#3;OD#nbKZVnk<(O<edWPJaDQq}N^;S-q_5BoFQQ5BO$GsCDc14l6rf_?;p2}TlZMKFnATY?#*'
'2M-#~a`5VSRyanaP%>uxpbFM|tnd#QkEGeK3CJ6(m@vFz2%9)z^uV#~(Fqe;#j-gQCJmUt7EYKnb^=>AQN(|`o}3vYo>RfACaLmwoDALOP0)#85OJnjI0eP;0D_?ez3R!c>1(ChSS{s2H!u*?sq<LP'
'-Fu8Qu`rS=0f&m(Cf)>T9VB#b3yC#?{shAb+7YDH1llJ;Dv=AV_UW(I8k2Rj^#JR!I0f1WbI8WW`ZDzJ`q;FG9^M%?t8A{?+S<0TEwNp0d&G|0=Qyl&IPP%PG0yS0Q=!w-&Xb)dtF;4als$?W;8;Cg'
'!taQWurU`QE_DE%?piP2ImG-PwEmCMPtYH9jrb35;T-#JGaQKGZ4I*mUyd#KaU3b7w=p{J182|&(udN&pauEg(kIe?q%Wi|u{Qb|YnE@p?Q;>c&SmKe=AG+UtNsSvJimjRQHQ%pZI~T%U{1`1xie4Z'
'&3tj4a~O+YQ7ne_WW87))|WlP`m=%TDfR|?kA2Agh0D4Bjk^{8i`}s+xL5TWyMa~1E$9`v%kDvzzlxcF8V=AT<IcUgKM&$z*u!nf<8kv=2guZQ<e8xQJ3%vZ4(@rHz(+tg^P7ARe+xP?-r;-syI3W>'
'#}`9e^9sn(t%7cjHPFtnj=#uX;_pL;#s~Z$|B!zSO&S;ZFG30yrFW>up&Cs5sg1c)1!rmrcp&TePA$Bq3mR~nT6j$##A#Ze%XBmNvfcql)_aY3Nl!vH_B7`DGnjGD;daZKmKE(vt;&SlZ(R#ITlh$s'
'4>V4MLi0o<^h5|<6TL~>L_bI}u3)>MH{u{<6%Ro-#Sx)D0(?v0uEAbEI6k1);SO{s`~e*b)y&MDxGVR>9(w=};So5Ii{*(tw}BjIS6&RA*yBn6#G}wGBJ_vMhUSjB(2%{5FM=)*p><>>G<rM>tsu{n'
'b_$DL3Lz!<2DFk~fNqlOYEQ<BLFosb<yw@+1?4cJ6w%O~kpj&bnJgEYBzllM<}m1vm<VkVbD$q$8BQhJVs~{tv}SBY>E34hQMx10x^W8nG%f<GZUCF^1B<lW78*}HpzkCY@|mr85^oC(%0Wp=cyH(p'
'83LKh$$S>_y&QP59{Jn>EII((I1UXf=b&BX2EWTqpa|_j1Nwp9Yau6LZ?+ROfcF6B#1QPbPKJyoq%_6ODt1-36Q{&Mn8Vl!6?>sqh&Q4NoMjyQn_`DEn0O*mVA>0A2*C>>iFMck=0~)|L89S5BHp({'
'LShxTA=Yz8NK*YMjbSGNJxPw*8~DO8wh5U_f8Y&x(SSQ*&-@(mvRnWR2Of!4<_~mN>W_defK#}?2zUiOUBE348e7OWrVs~A8;l-Y$`VIp&^Rje)#lNPxd8lpT<XFEhg?@CRv+D%;1=z{#La2FnBWub'
'!vvpbU*>}{J))MWKb2`9m1!`QX(*LxIF)H6m1#6aKMuKlQL@QYvZ++EN2z2psARLKWQ(XwPhfQ9(mk9maOp+L<7<?Qt(1%Hl#3lqaI5YTd0{QFw-F0B9$HHh;U)veTEk7nen&gFY0zK-4pit%fu2ve'
'+1Lfa?TpZwl8>Dj8G22Mu*W1rvq=fgP-L8>3<13@L%YccaqBkpn^dqdaK}Nv$ppBQpy6Z++-bnt>2POa7iBiwxzKY0UT5e!S&02f8Jby^;KW8|Pq5|eNw_Pa`viA!L;uNI=&O@)p0l342=^suYk3*&'
'tI&t?8r&_w{cUhxhfb88aNopk%v*5Zfpqe_aNmbUmk;3n2lC0E!u<@VdMDt1fnM?@?kaNNj_42R=-nlf*s*a!m@{|5Nl*v$_wEQY;A~8bQP_iIne%bOBZu}NPlS0x-nlhK;sV|iVP4p!(_*AH@-`To'
'3!z1fqsIjxEC~HB6{B?*Q1~1=he8k*hO^(c7{7~nZ-j;N2!uspx2PRP^sdlU$k9_{5Y`g?wLSW3F)u?{3l9Ev%mL6(i&4KDG#qm1E=mL!*#iC;`tN@HUWmKPIOM690lv<GYtRPuFXG8<D2?Ez>IL#6'
'9Y-OU{Ub;}P)n>yg`T6<;6=_P9Y-}%2o}ldvPLopqZ-H_%*C0}Q#dQCk&)gBy*+W*i4Zz~GN1)0m-GNN*8j7BEf(V$MzeLeb)ZHIkQmX9Vmv#Eb`kAlpq6o?w(z3b_oMm_q#6#TI*p`SY(e!FM>RDc'
'HM11@lXlddsxbp<zz3s35y~+UGuIldYW7RVnc%QhaFZOz9-0PYjlr_|hL%c>RWJG#*1zBd#~K)1<yZ})kI6>MUW4oozaP%4x$Lcmh&YaND5Yizai);qdLbgd6Eu$2g}6|hka{5o3JIzg;!bacQHW06'
')eyXSEu;j>y*<VDr7w9=T0WEyPkP6XzUNJ46(ta3m(YI!%1`KA0(s?$QpvScnV=}Ov`;X%t`3Ro-I`=C6ykA@CEo)09w+KH40M6EHg>LszC(zcSZ7jd%Tx^!OiG~N3G~~h-gjMSSHCV7B2NrDY-{O7'
'w2^F~egt+~=Hq(Qq!H`bB=qGJ^wT!zgKg2j+Viw}@0$>#gm)*6TBW=f=EFX?SEO&f7-tcq8JeqpzHmb|Q#EqbytN5$HA68_jfi>+q_P-DHpQ|!aHTZLYr`Yea50WE<e+oyD#G&3yA+<wyQz8=MXJH{'
'b~L46iS0pc!K9|?iYM01=|ZD7Qqha+N@EY%3qR&Btjaf<iWHx!hYc>Os}N1|6lD4t-EUhz$7cFsGc;|3SSGrY&Ji@23#c#;&|yBH#EhWDf<cXigC2_pMb-*5SprXNfE}FP6k~-LDa1G-MhP)Sh!H}J'
'4`Or>V?$iSZ&F^xn_`R+Ba9ed#ONZ%7BRAjaYc+OVoXV>S1%i&DXAglT7T`*kc$1T5gjYmHI^01y$7sOv<=oMHPTW(P3Zjnp!Dl#`j7a(h_3$yc`Rr&=GUk28;<|Mjb?xvZFjAkl~JqFe%Dk!t*i+('
'JRdVs9p#I0n5f_H8}yZ;e^iS<KV&^>9#E5Bf2%Hwn#_9-mcE<YWKHxi5_nDJ?`Q^XrbZw8(;BV8XeWxf2(w>vs}b?ug$84-+@v=J{x4?lCi%*$w@Pa+{e~;I=D)V0(f4-I7x&?tb!$BO`k$}#FoNl8'
'C2M5NCSF1l4@NPZ(U8u)H|x^@>>lQnAn54jSlw3vMljqn0p2!@zAUCe%-<>I9~85aVpfZo;=Bwo(JN60f`Y9ZLF4HA&@)aW>>H^6IqE6KZt@G=SnKK8`>Iby9~=YRQEH@vplQzu@Am*!E&&!DK>rcv'
'NLt`}B<TA>)Z{#zi)&~f(?T(TRwk<L9degp51zw)7jQ0C<s2bGdz6q_!cDKBvT@#ny$q~Bpl7P)$#?YR96dST;K}#&<N`gp*x<=!dUA=L{6J5rtn3PfT&)-KBZd4_FXS49+^84wGlg8Q7jlzAZq*C<'
'g+hL<7jm0I?$!(WjY96!&#5>YWUqsV3r}!LT>pudo+$K0)8L7op6KX_Rf8wC^u(H;*w7QP>o*gtu@tmWx>!w#m6TXTi4_!9HAk>=`MgOV>i@T?`M*!gFRM?-|F3syKqoM@L=sUCl8~mHGIZEPX3_az'
'Vaw2wCS~dW0X>~A-v'
),
}

if __name__ == "__main__":
    main()
