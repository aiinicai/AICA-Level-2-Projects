"""
Employee Services: everything kept on the server.

The rules are here: who may do what, and when. Times always come from the
server's own clock. Employees reach this only through server.py.
"""
import hashlib
import hmac
import secrets
import sqlite3
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

from payroll.service import Problem

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, employee INTEGER UNIQUE NOT NULL, name TEXT NOT NULL,
  login TEXT UNIQUE NOT NULL COLLATE NOCASE, salt TEXT, hash TEXT, active INTEGER DEFAULT 1,
  new_password INTEGER DEFAULT 1, failed INTEGER DEFAULT 0, wait_until TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS days(
  user INTEGER, day TEXT, begin INTEGER, finish INTEGER, last_finish INTEGER,
  begin_pc TEXT DEFAULT '', finish_pc TEXT DEFAULT '', note TEXT DEFAULT '',
  approved INTEGER,                         -- Sunday or holiday: 1 counts, 0 does not
  sent_begin INTEGER, sent_finish INTEGER,  -- what Payroll was last given
  PRIMARY KEY(user, day));
CREATE TABLE IF NOT EXISTS works(
  id INTEGER PRIMARY KEY, user INTEGER, day TEXT, client TEXT, area TEXT, details TEXT);
CREATE TABLE IF NOT EXISTS lists(
  kind TEXT, name TEXT COLLATE NOCASE, active INTEGER DEFAULT 1, PRIMARY KEY(kind, name));
CREATE TABLE IF NOT EXISTS requests(
  id INTEGER PRIMARY KEY, user INTEGER, day TEXT, begin INTEGER, finish INTEGER, reason TEXT,
  made_at TEXT, status TEXT DEFAULT 'Waiting', answer TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS history(at TEXT, who TEXT, action TEXT, detail TEXT);
"""
TRIES, WAIT = 5, 5                  # wrong passwords allowed, then minutes to wait
SHORTEST = 8
OFFICE = "Office work (no client)"
CLIENT, AREA = "client", "area"


def clock(now):
    return now.hour * 60 + now.minute


def _hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 200_000).hex()


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.con = sqlite3.connect(str(path), check_same_thread=False, timeout=15)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.executescript(SCHEMA)
        with self.con:
            if not self.get("ready"):
                self.con.execute("INSERT OR IGNORE INTO lists VALUES(?,?,1)", (CLIENT, OFFICE))
                for area in ("GST", "Income Tax", "Professional Tax"):
                    self.con.execute("INSERT OR IGNORE INTO lists VALUES(?,?,1)", (AREA, area))
                self.con.execute("INSERT INTO meta VALUES('ready','1')")
            self.con.execute("INSERT OR IGNORE INTO meta VALUES('control',?)", (secrets.token_hex(16),))

    def rows(self, sql, *args):
        with self.lock:
            return self.con.execute(sql, args).fetchall()

    def one(self, sql, *args):
        with self.lock:
            return self.con.execute(sql, args).fetchone()

    def run(self, sql, *args):
        with self.lock, self.con:
            return self.con.execute(sql, args)

    def get(self, key):
        row = self.one("SELECT value FROM meta WHERE key=?", key)
        return row["value"] if row else None

    def log(self, who, action, detail=""):
        self.run("INSERT INTO history VALUES(?,?,?,?)", datetime.now().isoformat(timespec="seconds"), who, action, detail)

    def close(self):
        self.con.close()

    def backup(self, target):
        copy = sqlite3.connect(str(target))
        with self.lock, copy:
            self.con.backup(copy)
        copy.close()
        return target

    def restore(self, source):
        other = sqlite3.connect(Path(source).resolve().as_uri() + "?mode=ro", uri=True)
        try:
            with self.lock:
                other.backup(self.con)
        finally:
            other.close()

    # ---------------------------------------------------------- logins
    def users(self, active_only=False):
        return self.rows("SELECT * FROM users " + ("WHERE active=1 " if active_only else "") + "ORDER BY name")

    def user(self, user):
        return self.one("SELECT * FROM users WHERE id=?", user)

    def add_user(self, employee, name):
        """Returns (login name, temporary password). The employee must change it."""
        if self.one("SELECT 1 FROM users WHERE employee=?", employee):
            raise Problem(f"{name} already has a login.")
        first = "".join(ch for ch in name.split()[0].lower() if ch.isalnum()) or "user"
        login, n = first, 1
        while self.one("SELECT 1 FROM users WHERE login=?", login):
            n += 1
            login = f"{first}{n}"
        user = self.run("INSERT INTO users(employee,name,login) VALUES(?,?,?)", employee, name, login).lastrowid
        self.log("Office", "Login added", name)
        return login, self.reset_password(user)

    def rename_login(self, user, login):
        """The password, past times and work entries stay with the employee."""
        login, u = login.strip(), self.user(user)
        if not 2 <= len(login) <= 30 or not all(ch.isalnum() or ch in "._-@" for ch in login):
            raise Problem("Please use 2 to 30 letters or digits, without spaces. Dot, dash, underscore and @ are allowed.")
        other = self.one("SELECT name FROM users WHERE login=? AND id<>?", login, user)
        if other:
            raise Problem(f"{login} is already the login name of {other['name']}.")
        if login != u["login"]:
            self.run("UPDATE users SET login=? WHERE id=?", login, user)
            self.log("Office", "Login name changed", f"{u['name']}: {u['login']} to {login}")
        return login

    def reset_password(self, user):
        letters = "abcdefghjkmnpqrstuvwxyz23456789"
        password = "".join(secrets.choice(letters) for _ in range(10))
        self._set_password(user, password, temporary=True)
        self.log("Office", "Password reset", self.user(user)["name"])
        return password

    def _set_password(self, user, password, temporary=False):
        salt = secrets.token_hex(16)
        self.run("UPDATE users SET salt=?,hash=?,new_password=?,failed=0,wait_until='' WHERE id=?",
                 salt, _hash(password, salt), int(temporary), user)

    def set_active(self, user, active):
        self.run("UPDATE users SET active=? WHERE id=?", int(active), user)
        self.log("Office", "Login allowed" if active else "Login stopped", self.user(user)["name"])

    def follow_payroll(self, employees):
        """Keeps names the same as Payroll, and stops the login of those who have left."""
        today = date.today().isoformat()
        for e in employees:
            u = self.one("SELECT * FROM users WHERE employee=?", e["id"])
            if u and u["name"] != e["name"]:
                self.run("UPDATE users SET name=? WHERE id=?", e["name"], u["id"])
            if u and u["active"] and e["left_on"] and e["left_on"] < today:
                self.set_active(u["id"], False)

    def check_login(self, login, password, now=None):
        now = now or datetime.now()
        with self.lock:
            u = self.one("SELECT * FROM users WHERE login=?", login.strip())
            if not u:
                _hash(password, "00" * 16)      # same time taken, so names cannot be guessed
                raise Problem("The login name or password is not correct.")
            if u["wait_until"] > now.isoformat():
                raise Problem(f"Too many wrong passwords. Please try again after {WAIT} minutes.")
            if not hmac.compare_digest(_hash(password, u["salt"]), u["hash"]):
                failed = u["failed"] + 1
                wait = (now + timedelta(minutes=WAIT)).isoformat() if failed >= TRIES else ""
                self.run("UPDATE users SET failed=?,wait_until=? WHERE id=?", 0 if wait else failed, wait, u["id"])
                raise Problem("The login name or password is not correct.")
            if not u["active"]:
                raise Problem("This login has been stopped. Please speak to the office.")
            self.run("UPDATE users SET failed=0,wait_until='' WHERE id=?", u["id"])
            return u

    def change_password(self, user, old, new):
        u = self.user(user)
        if not hmac.compare_digest(_hash(old, u["salt"]), u["hash"]):
            raise Problem("The present password is not correct.")
        if len(new) < SHORTEST:
            raise Problem(f"Please choose a password of at least {SHORTEST} characters.")
        if new == old:
            raise Problem("Please choose a password different from the present one.")
        self._set_password(user, new)
        self.log(u["name"], "Password changed")

    # ------------------------------------------------- clients and areas
    def names(self, kind, all_=False):
        return [r["name"] for r in self.rows("SELECT name FROM lists WHERE kind=? " + ("" if all_ else "AND active=1 ")
                                             + "ORDER BY name COLLATE NOCASE", kind)]

    def add_names(self, kind, names):
        added = 0
        with self.lock, self.con:
            for name in names:
                name = " ".join(str(name).split())[:120]
                if not name:
                    continue
                before = self.one("SELECT active FROM lists WHERE kind=? AND name=?", kind, name)
                if before is None:
                    self.con.execute("INSERT INTO lists VALUES(?,?,1)", (kind, name))
                elif not before["active"]:
                    self.con.execute("UPDATE lists SET active=1 WHERE kind=? AND name=?", (kind, name))
                else:
                    continue
                added += 1
        return added

    def remove_name(self, kind, name):
        """Past work entries keep the name; it is only not offered any more."""
        self.run("UPDATE lists SET active=0 WHERE kind=? AND name=?", kind, name)

    # ------------------------------------------------------ employee's day
    def day(self, user, day):
        return self.one("SELECT * FROM days WHERE user=? AND day=?", user, day)

    def works(self, user, day):
        return self.rows("SELECT * FROM works WHERE user=? AND day=? ORDER BY id", user, day)

    def unfinished(self, user, today):
        """Earlier days begun but not ended, whose work list was never given."""
        return [r["day"] for r in self.rows(
            "SELECT day FROM days d WHERE user=? AND day<? AND finish IS NULL AND NOT EXISTS "
            "(SELECT 1 FROM works w WHERE w.user=d.user AND w.day=d.day) ORDER BY day", user, today)]

    def state(self, user, now=None):
        now = now or datetime.now()
        today = now.date().isoformat()
        d = self.day(user, today)
        pending = self.unfinished(user, today)
        return dict(now=now.isoformat(timespec="seconds"), today=today, begin=d["begin"] if d else None,
                    finish=d["finish"] if d else None, pending=pending,
                    works={day: [dict(w) for w in self.works(user, day)] for day in [today] + pending},
                    clients=self.names(CLIENT), areas=self.names(AREA))

    def begin(self, user, computer, now=None):
        now = now or datetime.now()
        today = now.date().isoformat()
        with self.lock:
            if self.day(user, today):
                raise Problem("Day Beginning is already marked for today.")
            self.run("INSERT INTO days(user,day,begin,begin_pc) VALUES(?,?,?,?)", user, today, clock(now), computer[:60])

    def finish(self, user, computer, now=None):
        now = now or datetime.now()
        today = now.date().isoformat()
        with self.lock:
            d = self.day(user, today)
            if not d:
                raise Problem("Please mark Day Beginning first.")
            if d["finish"] is not None:
                raise Problem("Day End is already marked for today.")
            if self.unfinished(user, today):
                raise Problem("Please enter the work of the earlier day shown on the screen first.")
            if not self.works(user, today):
                raise Problem("Please enter the work done today before Day End.")
            self.run("UPDATE days SET finish=?,last_finish=?,finish_pc=? WHERE user=? AND day=?",
                     max(clock(now), d["begin"] + 1), max(clock(now), d["begin"] + 1), computer[:60], user, today)

    def back(self, user, now=None):
        """Returned to work the same day: the last Day End will count."""
        today = (now or datetime.now()).date().isoformat()
        with self.lock:
            d = self.day(user, today)
            if not d or d["finish"] is None:
                raise Problem("Day End has not been marked today.")
            self.run("UPDATE days SET finish=NULL WHERE user=? AND day=?", user, today)

    def _may_write(self, user, day, now):
        today = (now or datetime.now()).date().isoformat()
        d = self.day(user, day)
        if day == today and d and d["finish"] is None:
            return
        if day < today and d and d["finish"] is None:
            return
        raise Problem("Work can be entered only between Day Beginning and Day End.")

    def add_work(self, user, day, client, area, details, now=None):
        with self.lock:
            self._may_write(user, day, now)
            if client not in self.names(CLIENT):
                raise Problem("Please choose the client from the list.")
            if area not in self.names(AREA):
                raise Problem("Please choose the area of work from the list.")
            details = "".join(ch for ch in details if ch >= " " or ch == "\n").strip()
            if not details:
                raise Problem("Please write the details of the work.")
            self.run("INSERT INTO works(user,day,client,area,details) VALUES(?,?,?,?,?)",
                     user, day, client, area, details[:2000])

    def remove_work(self, user, work, now=None):
        with self.lock:
            w = self.one("SELECT * FROM works WHERE id=? AND user=?", work, user)
            if not w:
                raise Problem("This entry was not found.")
            self._may_write(user, w["day"], now)
            self.run("DELETE FROM works WHERE id=?", work)

    def past(self, user, year, month):
        like = f"{year:04d}-{month:02d}-%"
        return dict(days=[dict(d) for d in self.rows("SELECT day,begin,finish,note FROM days WHERE user=? AND day LIKE ? "
                                                     "ORDER BY day DESC", user, like)],
                    works=[dict(w) for w in self.rows("SELECT day,client,area,details FROM works WHERE user=? AND day LIKE ? "
                                                      "ORDER BY day DESC,id", user, like)],
                    requests=[dict(r) for r in self.rows("SELECT day,begin,finish,reason,status,answer FROM requests "
                                                         "WHERE user=? ORDER BY id DESC LIMIT 30", user)])

    # ------------------------------------------------------- corrections
    def ask_correction(self, user, day, begin, finish, reason, now=None):
        now = now or datetime.now()
        try:
            when = date.fromisoformat(day)
        except ValueError:
            raise Problem("The date is not correct.")
        if when > now.date() or (now.date() - when).days > 45:
            raise Problem("A correction can be asked for the last 45 days only.")
        for t in (begin, finish):
            if not isinstance(t, int) or not 0 <= t < 1440:
                raise Problem("Please enter both times.")
        if finish <= begin:
            raise Problem("The out time must be after the in time.")
        if when == now.date() and finish > clock(now):
            raise Problem("The out time has not come yet. Please use Day End when you leave.")
        if not reason.strip():
            raise Problem("Please give the reason.")
        with self.lock:
            if self.one("SELECT 1 FROM requests WHERE user=? AND day=? AND status='Waiting'", user, day):
                raise Problem("A request for this day is already waiting.")
            self.run("INSERT INTO requests(user,day,begin,finish,reason,made_at) VALUES(?,?,?,?,?,?)",
                     user, day, begin, finish, reason.strip()[:500], now.isoformat(timespec="seconds"))

    def waiting(self):
        return self.rows("SELECT r.*,u.name FROM requests r JOIN users u ON u.id=r.user WHERE status='Waiting' ORDER BY r.day")

    def answer_request(self, request, approve, answer=""):
        with self.lock:
            r = self.one("SELECT * FROM requests WHERE id=?", request)
            if r["status"] != "Waiting":
                raise Problem("This request has already been answered.")
            if not approve and not answer.strip():
                raise Problem("Please give a reason for not approving.")
            if approve:
                self.set_day(r["user"], r["day"], r["begin"], r["finish"], f"Corrected on request: {r['reason']}")
            self.run("UPDATE requests SET status=?,answer=? WHERE id=?",
                     "Approved" if approve else "Not approved", answer.strip(), request)

    def set_day(self, user, day, begin, finish, note):
        """Times entered or corrected by the office."""
        if begin is None or (finish is not None and finish <= begin):
            raise Problem("Please enter the in time, and an out time after it.")
        if not note.strip():
            raise Problem("Please give a reason.")
        with self.lock:
            old = self.day(user, day)
            if old:
                self.run("UPDATE days SET begin=?,finish=?,last_finish=?,note=? WHERE user=? AND day=?",
                         begin, finish, finish, note.strip(), user, day)
            else:
                self.run("INSERT INTO days(user,day,begin,finish,last_finish,note) VALUES(?,?,?,?,?,?)",
                         user, day, begin, finish, finish, note.strip())
            self.log("Office", "Times entered", f"{self.user(user)['name']}, {day}: "
                     f"{old['begin'] if old else None}-{old['finish'] if old else None} to {begin}-{finish}; {note.strip()}")

    def approve_day(self, user, day, count):
        self.run("UPDATE days SET approved=? WHERE user=? AND day=?", int(count), user, day)
        self.log("Office", "Sunday or holiday " + ("counted" if count else "not counted"), f"{self.user(user)['name']}, {day}")

    def month(self, year, month):
        return self.rows("SELECT d.*,u.name,u.employee FROM days d JOIN users u ON u.id=d.user WHERE day LIKE ? "
                         "ORDER BY day,u.name", f"{year:04d}-{month:02d}-%")

    def work_done(self, year, month):
        return self.rows("SELECT w.*,u.name FROM works w JOIN users u ON u.id=w.user WHERE day LIKE ? ORDER BY day,u.name,w.id",
                         f"{year:04d}-{month:02d}-%")
