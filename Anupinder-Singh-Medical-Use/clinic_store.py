"""Encrypted storage and authorised ClinicOne operations."""
import ctypes
from ctypes import wintypes
from contextlib import contextmanager
from functools import wraps
import hashlib
import msvcrt
import secrets
import hmac
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
import os
from pathlib import Path
import sqlite3
import tempfile
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HEADER = b"ClinicOne database v1\x00"
BACKUP = b"ClinicOne backup v1\x00"
TODAY = lambda: date.today().isoformat()


class Blob(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("data", ctypes.c_void_p)]


def dpapi(data, protect):
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.addressof(buffer))
    result = Blob()
    api = ctypes.windll.crypt32
    operation = api.CryptProtectData if protect else api.CryptUnprotectData
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise OSError("Windows could not unlock the clinic encryption key for this account.")
    try:
        return ctypes.string_at(result.data, result.length)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(result.data))


def atomic_write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        finally:
            output.close()
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def digest(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**17, r=8, p=1, dklen=32, maxmem=256*1024**2)


def require_password(password):
    if len(password) < 14 or len(password) > 256:
        raise ValueError("Use a passphrase between 14 and 256 characters.")


def money(value):
    try:
        amount = Decimal(value)
        if amount.is_finite() and 0 <= amount <= 100000000 and amount == amount.quantize(Decimal(".01")):
            return int(amount * 100)
    except InvalidOperation:
        pass
    raise ValueError("Enter a non-negative amount with up to two decimal places.")


SCHEMA = """
CREATE TABLE users(id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE,
 role TEXT NOT NULL CHECK(role IN ('Doctor','Receptionist')), salt BLOB NOT NULL, hash BLOB NOT NULL,
 active INTEGER NOT NULL DEFAULT 1, temporary INTEGER NOT NULL DEFAULT 0,
 failures INTEGER NOT NULL DEFAULT 0, locked_until REAL NOT NULL DEFAULT 0);
CREATE TABLE patients(id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL,
 dob TEXT, gender TEXT, locality TEXT, city TEXT, referral TEXT, consent TEXT, created TEXT NOT NULL);
CREATE INDEX patient_name ON patients(name);
CREATE INDEX patient_phone ON patients(phone);
CREATE TABLE visits(id INTEGER PRIMARY KEY, patient INTEGER NOT NULL REFERENCES patients(id),
 day TEXT NOT NULL, slot TEXT, source TEXT NOT NULL, category TEXT NOT NULL, status TEXT NOT NULL,
 token INTEGER, arrival TEXT, started TEXT, ended TEXT, reason TEXT, UNIQUE(day,token));
CREATE INDEX visit_day ON visits(day,status);
CREATE UNIQUE INDEX booking ON visits(day,slot) WHERE slot IS NOT NULL AND status NOT IN ('Cancelled','No-show');
CREATE TABLE vitals(id INTEGER PRIMARY KEY, visit INTEGER NOT NULL REFERENCES visits(id),
 bp TEXT, pulse TEXT, temperature TEXT, height TEXT, weight TEXT, bmi TEXT, spo2 TEXT,
 recorded TEXT NOT NULL, actor INTEGER REFERENCES users(id));
CREATE TABLE notes(id INTEGER PRIMARY KEY, visit INTEGER NOT NULL REFERENCES visits(id),
 complaint TEXT, diagnosis TEXT, findings TEXT, plan TEXT, allergies TEXT, follow_up TEXT, state TEXT,
 recorded TEXT NOT NULL, reason TEXT);
CREATE TABLE documents(id INTEGER PRIMARY KEY, visit INTEGER NOT NULL REFERENCES visits(id),
 kind TEXT, title TEXT, body TEXT, data BLOB, created TEXT NOT NULL);
CREATE TABLE bills(id INTEGER PRIMARY KEY, visit INTEGER NOT NULL UNIQUE REFERENCES visits(id),
 billed TEXT NOT NULL, service TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>=0));
CREATE TABLE payments(id INTEGER PRIMARY KEY, bill INTEGER NOT NULL REFERENCES bills(id),
 paid TEXT NOT NULL, mode TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0), reference TEXT);
CREATE TABLE expenses(id INTEGER PRIMARY KEY, day TEXT NOT NULL, category TEXT NOT NULL,
 description TEXT, amount INTEGER NOT NULL CHECK(amount>0), paid INTEGER NOT NULL);
CREATE TABLE medicines(id INTEGER PRIMARY KEY, name TEXT NOT NULL, generic TEXT, strength TEXT, form TEXT);
CREATE TABLE audit(id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, actor INTEGER, event TEXT NOT NULL, record INTEGER);
CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
PRAGMA user_version=1;
"""


@contextmanager
def database_lock(path):
    # Windows releases the byte-range lock when its owner exits.
    with path.open("a+b") as lock:
        deadline = time.monotonic() + 15
        while True:
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError as error:
                if time.monotonic() >= deadline:
                    raise OSError("Medical Use data is busy. Please try again.") from error
                time.sleep(0.05)
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def shared_operation(method):
    @wraps(method)
    def run(self, *args, **kwargs):
        if self._inside_operation:
            return method(self, *args, **kwargs)
        with database_lock(self._lock_path):
            self._inside_operation = True
            try:
                self._reload()
                return method(self, *args, **kwargs)
            finally:
                self._inside_operation = False
    return run


class Clinic:
    def __init__(self, root, passphrase_prompt=None):
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / "clinic.dat"
        self._lock_path = root / "clinic.lock"
        self._inside_operation = False
        self._revision = None
        self._epoch = 0
        self.actor = None
        with database_lock(self._lock_path):
            self._initialise(root, passphrase_prompt)

    def _initialise(self, root, passphrase_prompt):
        key_file = root / "key.dat"
        if self.path.exists() and not key_file.exists():
            raise OSError("The clinic encryption key is missing.")
        marker = b"ClinicOne recovery key v1\x00"
        if key_file.exists():
            protected = key_file.read_bytes()
            if protected.startswith(marker):
                if not passphrase_prompt:
                    raise PermissionError("Enter the local storage passphrase.")
                passphrase = passphrase_prompt() or ""
                require_password(passphrase)
                salt = protected[len(marker):len(marker)+16]
                key = self._open(AESGCM(digest(passphrase,salt)),marker+salt,protected)
            else:
                key = dpapi(protected,False)
        else:
            key = AESGCM.generate_key(bit_length=256)
            try:
                protected = dpapi(key,True)
            except OSError:
                if not passphrase_prompt:
                    raise
                passphrase = passphrase_prompt() or ""
                require_password(passphrase)
                salt = os.urandom(16)
                protected = self._seal(AESGCM(digest(passphrase,salt)),marker+salt,key)
            atomic_write(key_file,protected)
        self._cipher = AESGCM(key)

        self._db = sqlite3.connect(":memory:")
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA temp_store=MEMORY")
        self._db.executescript(SCHEMA)
        self._reload()
        self._db.execute("PRAGMA foreign_keys=ON")
        self._backfill_tokens()

    def revision(self):
        try:
            stat = self.path.stat()
            return stat.st_ino, stat.st_mtime_ns, stat.st_size
        except FileNotFoundError:
            return None

    def _reload(self):
        revision = self.revision()
        if revision == self._revision:
            return
        if revision is None:
            self.actor = None
            raise OSError("The shared Medical Use database is missing.")
        self._db.deserialize(self._open(self._cipher, HEADER, self.path.read_bytes()))
        self._db.execute("PRAGMA foreign_keys=ON")
        epoch = self._db.execute("PRAGMA application_id").fetchone()[0]
        if epoch != self._epoch:
            self.actor = None
        self._epoch = epoch
        self._revision = revision

    @shared_operation
    def session_active(self):
        return self._db.execute(
            "SELECT 1 FROM users WHERE id=? AND active=1 AND temporary=0", (self.actor,)
        ).fetchone() is not None



    @staticmethod
    def _open(cipher, prefix, data):
        if not data.startswith(prefix):
            raise ValueError("Unrecognised encrypted file.")
        start = len(prefix)
        return cipher.decrypt(data[start:start+12], data[start+12:], prefix)

    @staticmethod
    def _seal(cipher, prefix, data):
        nonce = os.urandom(12)
        return prefix + nonce + cipher.encrypt(nonce, data, prefix)

    def _change(self, action, event, record=None):
        before = self._db.serialize()
        try:
            with self._db:
                result = action()
                self._db.execute("INSERT INTO audit(timestamp,actor,event,record) VALUES(?,?,?,?)",
                                 (datetime.now().isoformat(), self.actor, event, record or (result if isinstance(result,int) else None)))
            atomic_write(self.path, self._seal(self._cipher, HEADER, self._db.serialize()))
        except Exception:
            self._db.deserialize(before)
            self._db.execute("PRAGMA foreign_keys=ON")
            raise
        return result

    def _insert(self, sql, values):
        return self._db.execute(sql, values).lastrowid

    @shared_operation
    def first_run(self):
        return self._db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0

    @shared_operation
    def new_user(self, name, password, owner=False):
        if owner:
            if not self.first_run():
                raise PermissionError("Owner setup is already complete.")
        else:
            self._permit(doctor=True)
        if not name.strip():
            raise ValueError("Enter an account name.")
        require_password(password)
        salt = os.urandom(16)
        return self._change(lambda: self._insert(
            "INSERT INTO users(name,role,salt,hash,temporary) VALUES(?,?,?,?,?)",
            (name.strip(), "Doctor" if owner else "Receptionist", salt, digest(password,salt), int(not owner))),
            "Account created")

    @shared_operation
    def login(self, name, password):
        self.actor = None
        user = self._db.execute("SELECT * FROM users WHERE name=?", (name.strip(),)).fetchone()
        computed = digest(password[:256], user["salt"] if user else bytes(16))
        valid = user and len(password) <= 256 and user["active"] and user["locked_until"] <= time.time()
        if valid and hmac.compare_digest(computed,user["hash"]):
            self.actor = user["id"]
            self._change(lambda: self._db.execute("UPDATE users SET failures=0,locked_until=0 WHERE id=?", (self.actor,)), "Signed in", self.actor)
            return user["role"], bool(user["temporary"])
        def fail():
            if user and user["locked_until"] <= time.time():
                failures = user["failures"] + 1
                until = time.time() + min(900, 30 * 2**min(failures-5,5)) if failures >= 5 else 0
                self._db.execute("UPDATE users SET failures=?,locked_until=? WHERE id=?", (failures,until,user["id"]))
        self._change(fail, "Sign-in rejected", user["id"] if user else None)
        raise PermissionError("Sign-in failed. Check your credentials or try again later.")

    def _permit(self, doctor=False, temporary=False):
        user = self._db.execute("SELECT * FROM users WHERE id=? AND active=1", (self.actor,)).fetchone()
        if not user or (doctor and user["role"] != "Doctor") or (user["temporary"] and not temporary):
            raise PermissionError("This action requires an authorised account.")
        return user

    @shared_operation
    def reauth(self, password):
        user = self._permit(doctor=True)
        if not hmac.compare_digest(digest(password[:256], user["salt"]), user["hash"]):
            raise PermissionError("Doctor password verification failed.")

    @shared_operation
    def password(self, old, new):
        user = self._permit(temporary=True)
        if not hmac.compare_digest(digest(old[:256],user["salt"]), user["hash"]):
            raise PermissionError("Current password is incorrect.")
        require_password(new)
        if old == new:
            raise ValueError("Choose a different password.")
        salt = os.urandom(16)
        self._change(lambda: self._db.execute("UPDATE users SET salt=?,hash=?,temporary=0 WHERE id=?",
                                              (salt,digest(new,salt),self.actor)), "Password changed", self.actor)

    @shared_operation
    def account(self, record, active, password=""):
        self._permit(doctor=True)
        if password:
            require_password(password)
            salt = os.urandom(16)
            self._change(lambda: self._db.execute(
                "UPDATE users SET active=?,salt=?,hash=?,temporary=1,failures=0,locked_until=0 WHERE id=? AND role='Receptionist'",
                (active,salt,digest(password,salt),record)), "Account reset", record)
        else:
            self._change(lambda: self._db.execute("UPDATE users SET active=? WHERE id=? AND role='Receptionist'",
                                                 (active,record)), "Account access changed", record)

    @staticmethod
    def validate_patient(fields):
        if not fields[0].strip():
            raise ValueError("Enter the patient name.")
        if fields[1] and not fields[1].replace("+","").replace(" ","").replace("-","").isdigit():
            raise ValueError("Enter a valid telephone number.")
        if fields[2] and date.fromisoformat(fields[2]) > date.today():
            raise ValueError("Date of birth cannot be in the future.")
    @shared_operation
    def patient(self, fields, record=None):
        self._permit()
        self.validate_patient(fields)
        if record:
            return self._change(lambda: self._db.execute(
                "UPDATE patients SET name=?,phone=?,dob=?,gender=?,locality=?,city=?,referral=?,consent=? WHERE id=?",
                (*fields,record)), "Patient updated", record)
        return self._change(lambda: self._insert(
            "INSERT INTO patients(name,phone,dob,gender,locality,city,referral,consent,created) VALUES(?,?,?,?,?,?,?,?,?)",
            (*fields,TODAY())), "Patient registered")

    @shared_operation
    def import_patients(self, entries):
        self._permit()
        seen=set()
        for row,fields in entries:
            try:
                self.validate_patient(fields)
                key=(fields[0].casefold(),fields[1],fields[2])
                if key in seen or any(name.casefold()==key[0] for (name,) in self._db.execute(
                    "SELECT name FROM patients WHERE phone=? AND COALESCE(dob,'')=?",key[1:])):
                    raise ValueError("Possible duplicate patient (same name, mobile and date of birth).")
                seen.add(key)
            except ValueError as error:
                raise ValueError(f"Excel row {row}: {error}") from error
        if not entries:
            raise ValueError("The workbook contains no patient records.")
        self._change(lambda:self._db.executemany(
            "INSERT INTO patients(name,phone,dob,gender,locality,city,referral,consent,created) VALUES(?,?,?,?,?,?,?,?,?)",
            [(*fields,TODAY()) for _,fields in entries]), f"Imported {len(entries)} patients from Excel")

    @shared_operation
    def visit(self, patient, day, slot, source, category, fee=None):
        self._permit()
        date.fromisoformat(day)
        booked=source=="Booked"
        if booked:
            slot=datetime.strptime(slot,"%H:%M").strftime("%H:%M")
            if day<TODAY():
                raise ValueError("Choose today or a future appointment date.")
            if fee is None:
                raise ValueError("Enter the appointment fee in rupees. Enter 0 for a free visit.")
            amount=money(fee)
        elif day!=TODAY():
            raise ValueError("Walk-ins must be registered for today.")
        try:
            return self._change(lambda:self._create_visit(patient,day,slot,source,category,amount if booked else None),
                                "Visit booked and billed" if booked else "Walk-in registered")
        except sqlite3.IntegrityError as error:
            raise ValueError("Check the patient and choose an available appointment time.") from error

    def _create_visit(self, patient, day, slot, source, category, amount):
        booked=source=="Booked"
        record=self._insert("""INSERT INTO visits(patient,day,slot,source,category,status,token,arrival)
                               VALUES(?,?,?,?,?,?,?,?)""",
                            (patient,day,slot if booked else None,source,category,"Booked" if booked else "Waiting",
                             self._next_token(day),None if booked else datetime.now().isoformat()))
        if booked:
            self._insert("INSERT INTO bills(visit,billed,service,amount) VALUES(?,?,?,?)",
                         (record,TODAY(),"Appointment",amount))
        return record

    @shared_operation
    def complete_visit(self, record, remarks, days="", fee=""):
        self._permit(doctor=True)
        if days and (not days.isascii() or not days.isdecimal() or len(days)>4 or not 1<=int(days)<=3650):
            raise ValueError("Enter a whole number of days from 1 to 3650.")
        if fee and not days:
            raise ValueError("Enter the number of days to schedule the follow-up.")
        def complete():
            visit=self._db.execute("""SELECT v.status,v.patient,v.slot,b.amount FROM visits v
                                      LEFT JOIN bills b ON b.visit=v.id WHERE v.id=?""",(record,)).fetchone()
            if not visit or visit["status"] not in ("Waiting","In Consultation"):
                raise ValueError("Check the patient in before completing the appointment.")
            now=datetime.now()
            follow_up=None
            if days:
                amount=money(fee) if fee else visit["amount"]
                if amount is None:
                    raise ValueError("Enter the follow-up fee. Enter 0 for a free visit.")
                day=(now.date()+timedelta(days=int(days))).isoformat()
                occupied={row[0] for row in self._db.execute(
                    "SELECT slot FROM visits WHERE day=? AND slot IS NOT NULL AND status NOT IN ('Cancelled','No-show')",(day,))}
                start=datetime.strptime(visit["slot"] or "09:00","%H:%M")
                end=max(start,start.replace(hour=17,minute=59))
                slots=((start+timedelta(minutes=offset)).strftime("%H:%M")
                       for offset in range(0,int((end-start).total_seconds()/60)+1,15))
                slot=next((slot for slot in slots if slot not in occupied),None)
                if slot is None:
                    raise ValueError("No follow-up slot is available that day. Choose a different number of days.")
                self._create_visit(visit["patient"],day,slot,"Booked","Follow-up",amount)
                follow_up=(day,slot)
            stamp=now.isoformat()
            self._db.execute("UPDATE visits SET status='Completed',started=COALESCE(started,?),ended=? WHERE id=?",
                             (stamp,stamp,record))
            if remarks.strip():
                self._insert("""INSERT INTO notes(visit,plan,state,recorded)
                                VALUES(?,?,'Appointment remarks',?)""",(record,remarks.strip(),stamp))
            return follow_up
        return self._change(complete,"Completed appointment and booked follow-up" if days else "Completed appointment",record)

    @shared_operation
    def delete_appointment(self, record):
        self._permit()
        def delete():
            visit=self._db.execute("""SELECT v.source,v.status,EXISTS(SELECT 1 FROM bills b JOIN payments p
                                     ON p.bill=b.id WHERE b.visit=v.id) AS paid FROM visits v WHERE v.id=?""",
                                   (record,)).fetchone()
            if not visit or visit["source"]!="Booked" or visit["status"] not in ("Booked","Confirmed","Waiting","Unavailable"):
                raise ValueError("Select an appointment that has not been completed, cancelled or started.")
            if visit["paid"]:
                raise ValueError("Appointments with a recorded payment cannot be deleted.")
            self._db.execute("UPDATE visits SET status='Cancelled',reason='Deleted appointment' WHERE id=?",(record,))
        self._change(delete,"Deleted appointment",record)

    def _backfill_tokens(self):
        records=self._db.execute("""SELECT id,day FROM visits WHERE token IS NULL
                                     AND status IN ('Booked','Confirmed') ORDER BY id""").fetchall()
        if records:
            def update():
                for record,day in records:
                    self._db.execute("UPDATE visits SET token=? WHERE id=?",(self._next_token(day),record))
            self._change(update,"Assigned tokens to existing appointments")

    def _next_token(self, day):
        return self._db.execute("SELECT COALESCE(MAX(token),0)+1 FROM visits WHERE day=?", (day,)).fetchone()[0]

    @shared_operation
    def visit_status(self, record, target, reason=""):
        self._permit(doctor=target in ("In Consultation","Completed"))
        visit = self._db.execute("SELECT * FROM visits WHERE id=?", (record,)).fetchone()
        transitions = {"Booked": {"Confirmed","Waiting","Cancelled","No-show"},
                       "Confirmed": {"Waiting","Cancelled","No-show"},
                       "Waiting": {"In Consultation","Unavailable","Cancelled"},
                       "Unavailable": {"Waiting","Cancelled"},
                       "In Consultation": {"Completed","Waiting"}}
        if not visit or target not in transitions.get(visit["status"],set()):
            raise ValueError("This status change is unavailable for the selected visit.")
        if target == "Completed":
            return self.complete_visit(record, "")
        now = datetime.now().isoformat()
        token, arrival, started, ended = (visit[key] for key in ("token","arrival","started","ended"))
        if target == "Waiting" and not arrival:
            if visit["day"] != TODAY():
                raise ValueError("Check in appointments on the scheduled date.")
            token, arrival = token or self._next_token(visit["day"]), now
        if target == "In Consultation":
            started = now
        if target == "Cancelled" and not reason.strip():
            raise ValueError("Record a cancellation reason.")
        self._change(lambda: self._db.execute("UPDATE visits SET status=?,token=?,arrival=?,started=?,ended=?,reason=? WHERE id=?",
                                              (target,token,arrival,started,ended,reason,record)), "Visit status changed", record)

    @shared_operation
    def reschedule(self, record, day, slot):
        self._permit()
        date.fromisoformat(day)
        slot=datetime.strptime(slot,"%H:%M").strftime("%H:%M")
        if day<TODAY():
            raise ValueError("Choose today or a future appointment date.")
        try:
            def update():
                result = self._db.execute(
                    """UPDATE visits SET token=CASE WHEN day=? AND token IS NOT NULL THEN token ELSE ? END,
                       day=?,slot=? WHERE id=? AND status IN ('Booked','Confirmed')""",
                    (day,self._next_token(day),day,slot,record))
                if not result.rowcount:
                    raise ValueError("Select a booked or confirmed appointment.")
            self._change(update,"Appointment rescheduled",record)
        except sqlite3.IntegrityError as error:
            raise ValueError("This appointment slot is taken.") from error

    @shared_operation
    def vital(self, visit, fields):
        self._permit()
        for value, lower, upper in zip(fields[1:], (1,20,20,0.1,1), (350,50,300,750,100)):
            if value and not lower <= float(value) <= upper:
                raise ValueError("Check the measurement and its unit.")
        bp,pulse,temp,height,weight,spo2 = fields
        bmi = f"{float(weight)/(float(height)/100)**2:.1f}" if height and weight else ""
        return self._change(lambda: self._insert(
            "INSERT INTO vitals(visit,bp,pulse,temperature,height,weight,bmi,spo2,recorded,actor) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (visit,bp,pulse,temp,height,weight,bmi,spo2,datetime.now().isoformat(),self.actor)), "Vitals recorded")

    @shared_operation
    def note(self, visit, fields):
        self._permit(doctor=True)
        if fields[5]:
            date.fromisoformat(fields[5])
        prior = self._db.execute("SELECT 1 FROM notes WHERE visit=? AND state='Finalised'",(visit,)).fetchone()
        if prior and not fields[-1].strip():
            raise ValueError("Enter a reason for amending the finalised consultation.")
        return self._change(lambda: self._insert(
            """INSERT INTO notes(visit,complaint,diagnosis,findings,plan,allergies,follow_up,state,reason,recorded)
               VALUES(?,?,?,?,?,?,?,?,?,?)""", (visit,*fields,datetime.now().isoformat())), "Consultation recorded")

    @shared_operation
    def bill(self, visit, service, amount):
        self._permit()
        return self._change(lambda: self._insert("INSERT INTO bills(visit,billed,service,amount) VALUES(?,?,?,?)",
                                                 (visit,TODAY(),service,money(amount))), "Bill issued")

    @shared_operation
    def payment(self, bill, mode, amount, reference):
        self._permit()
        value = money(amount)
        def insert():
            balance = self._db.execute("""SELECT b.amount-COALESCE((SELECT SUM(amount) FROM payments WHERE bill=b.id),0),
                                                v.arrival,v.status FROM bills b JOIN visits v ON v.id=b.visit WHERE b.id=?""",
                                       (bill,)).fetchone()
            if balance and (not balance[1] or balance[2] in ("Cancelled","No-show")):
                raise ValueError("Check the patient in before receiving payment.")
            if not balance or not 0 < value <= balance[0]:
                raise ValueError("Payment must be positive and within the outstanding balance.")
            return self._insert("INSERT INTO payments(bill,paid,mode,amount,reference) VALUES(?,?,?,?,?)",
                                (bill,TODAY(),mode,value,reference))
        return self._change(insert,"Payment recorded")

    @shared_operation
    def expense(self, day, category, description, amount, paid):
        self._permit(doctor=True)
        date.fromisoformat(day)
        value = money(amount)
        if not value:
            raise ValueError("Enter a positive expense amount.")
        return self._change(lambda: self._insert("INSERT INTO expenses(day,category,description,amount,paid) VALUES(?,?,?,?,?)",
                                                 (day,category,description,value,paid)), "Expense recorded")

    @shared_operation
    def medicine(self, fields):
        self._permit(doctor=True)
        return self._change(lambda: self._insert("INSERT INTO medicines(name,generic,strength,form) VALUES(?,?,?,?)",
                                                 fields), "Medicine recorded")

    @shared_operation
    def document(self, visit, kind, title, body, data=None):
        self._permit(doctor=True)
        return self._change(lambda: self._insert("INSERT INTO documents(visit,kind,title,body,data,created) VALUES(?,?,?,?,?,?)",
                                                 (visit,kind,title,body,data,TODAY())), "Document recorded")

    @shared_operation
    def file_data(self, record):
        self._permit(doctor=True)
        return self._db.execute("SELECT data FROM documents WHERE id=?", (record,)).fetchone()[0]

    @shared_operation
    def set_settings(self, fields):
        self._permit(doctor=True)
        self._change(lambda: self._db.executemany("INSERT OR REPLACE INTO settings VALUES(?,?)", fields.items()),"Settings updated")

    @shared_operation
    def profile(self):
        self._permit()
        return dict(self._db.execute("SELECT key,value FROM settings WHERE key IN ('Clinic name','Address','Doctor name','Registration number')"))

    @shared_operation
    def export_event(self, label):
        self._permit()
        self._change(lambda: None, "Exported " + label)

    @shared_operation
    def backup(self, path, password, recovery):
        self.reauth(password)
        require_password(recovery)
        salt = os.urandom(16)
        self._change(lambda: None,"Encrypted backup created")
        atomic_write(path, self._seal(AESGCM(digest(recovery,salt)), BACKUP+salt,self._db.serialize()))

    @shared_operation
    def restore(self, path, password, recovery):
        original = self.actor
        if not self.first_run():
            self.reauth(password)
        payload = path.read_bytes()
        salt = payload[len(BACKUP):len(BACKUP)+16]
        data = self._open(AESGCM(digest(recovery,salt)), BACKUP+salt,payload)
        candidate = sqlite3.connect(":memory:")
        try:
            candidate.deserialize(data)
            if (candidate.execute("PRAGMA user_version").fetchone()[0] != 1
                or candidate.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
                or candidate.execute("PRAGMA foreign_key_check").fetchone()
                or not candidate.execute("SELECT 1 FROM users WHERE role='Doctor' AND active=1").fetchone()):
                raise ValueError("Backup integrity validation failed.")
            if self.path.exists():
                backup_path = self.path.with_name("before-restore-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".dat")
                atomic_write(backup_path,self.path.read_bytes())
            candidate.execute("INSERT INTO audit(timestamp,event) VALUES(?,?)",(datetime.now().isoformat(),"Encrypted backup restored"))
            candidate.execute(f"PRAGMA application_id={secrets.randbelow(2**31 - 1) + 1}")
            candidate.commit()
            atomic_write(self.path,self._seal(self._cipher,HEADER,candidate.serialize()))
        finally:
            candidate.close()
        self._reload()
        self.actor = None
        self._backfill_tokens()

    @shared_operation
    def rows(self, module, search="", start=None, end=None, page=0):
        doctor = module in {"Doctor Today","Consultations","Documents","Medicines","Expenses","Analytics","Accounts","Audit"}
        user=self._permit(doctor=doctor)
        if module=="Appointments" and start:
            start=max(start,(date.today()+timedelta(days=1)).isoformat())
        remarks=(", (SELECT plan FROM notes WHERE visit=v.id AND state='Appointment remarks' ORDER BY id DESC LIMIT 1) AS doctor_remarks"
                 if user["role"]=="Doctor" else "")
        exact = search.strip()
        search = "%" + exact + "%"
        queries = {
            "Patients": ("SELECT id,name,phone,dob,gender,locality,city,referral,consent FROM patients WHERE name LIKE ? OR phone LIKE ? OR CAST(id AS TEXT) LIKE ? ORDER BY id DESC", (search,search,search)),
            "Appointments": (f"""SELECT v.id AS appointment_id,p.id AS patient_id,p.name,v.day,v.slot,v.source,v.category,v.status,v.token{remarks}
                                 FROM visits v JOIN patients p ON p.id=v.patient
                                 WHERE v.day BETWEEN ? AND ? AND (p.name LIKE ? OR CAST(p.id AS TEXT)=?) AND COALESCE(v.reason,'') NOT IN ('Deleted by doctor','Deleted appointment') ORDER BY v.day,v.token,v.slot,v.id""", (start,end,search,exact)),
            "Doctor Today": ("""SELECT v.id AS appointment_id,v.token,p.name,v.source,v.status,v.slot,substr(v.arrival,12,5) AS arrival,p.id AS patient_id,v.day
                                  FROM visits v JOIN patients p ON p.id=v.patient WHERE v.day=?
                                  AND v.status NOT IN ('Cancelled','No-show') ORDER BY v.token IS NULL,v.token,v.id""",(TODAY(),)),
            "Queue": ("""SELECT v.id AS appointment_id,v.token,p.name,v.source,v.status,v.slot,substr(v.arrival,12,5) AS arrival,p.id AS patient_id,v.day,
                            CASE WHEN v.started IS NULL THEN MAX(0,CAST(ROUND((julianday('now','localtime')-julianday(v.arrival))*1440) AS INTEGER)) END AS waiting_minutes
                         FROM visits v JOIN patients p ON p.id=v.patient WHERE v.day=? AND v.status IN
                         ('Booked','Confirmed','Waiting','Unavailable','In Consultation') ORDER BY v.token IS NULL,v.token,v.id""", (TODAY(),)),
            "Today": ("SELECT status,source,COUNT(*) AS visits,COUNT(arrival) AS checked_in FROM visits WHERE day=? GROUP BY status,source", (TODAY(),)),
            "Billing": ("""SELECT b.id AS bill_id,b.visit AS appointment_id,p.id AS patient_id,p.name,v.day,b.service,b.amount AS billed_paise,
                          COALESCE(SUM(m.amount),0) AS received_paise,b.amount-COALESCE(SUM(m.amount),0) AS due_paise,
                          CASE WHEN v.status IN ('Cancelled','No-show') AND COUNT(m.id)=0 THEN v.status
                               WHEN b.amount=0 THEN 'No charge'
                               WHEN COALESCE(SUM(m.amount),0)>=b.amount THEN 'Payment received'
                               WHEN COUNT(m.id)>0 THEN 'Partially paid' ELSE 'Pending' END AS payment_status
                          FROM bills b JOIN visits v ON v.id=b.visit JOIN patients p ON p.id=v.patient
                          LEFT JOIN payments m ON m.bill=b.id WHERE (?='' OR p.name LIKE ? OR CAST(p.id AS TEXT)=?)
                          AND ((?='Upcoming Billing' AND v.day>?) OR (?='Billing' AND v.day<=?))
                          GROUP BY b.id HAVING v.status NOT IN ('Cancelled','No-show') OR COUNT(m.id)>0
                          ORDER BY CASE WHEN ?='Upcoming Billing' THEN v.day END ASC,v.day DESC,b.id DESC""",
                        (exact,search,exact,module,TODAY(),module,TODAY(),module)),
            "Payments": ("""SELECT m.id,m.bill,p.name,m.paid,m.mode,m.amount AS amount_paise,m.reference FROM payments m
                           JOIN bills b ON b.id=m.bill JOIN visits v ON v.id=b.visit JOIN patients p ON p.id=v.patient WHERE m.bill=?""",
                           (start,)),
            "Follow-ups": ("""SELECT v.id AS appointment_id,p.id AS patient_id,p.name,v.day,v.slot,v.status,v.token FROM visits v JOIN patients p ON p.id=v.patient
                              WHERE v.category='Follow-up' AND v.day BETWEEN ? AND ? AND p.name LIKE ? AND COALESCE(v.reason,'') NOT IN ('Deleted by doctor','Deleted appointment') ORDER BY v.day""",(start,end,search)),
            "Expenses": ("SELECT id,day,category,description,amount AS amount_paise,paid FROM expenses WHERE day BETWEEN ? AND ? ORDER BY day DESC",(start,end)),
            "Accounts": ("SELECT id,name,role,active,temporary FROM users ORDER BY id",()),
            "Audit": ("SELECT a.id,a.timestamp,COALESCE(u.name,'') AS account,a.event,a.record FROM audit a LEFT JOIN users u ON u.id=a.actor ORDER BY a.id DESC",()),
        }
        sql, parameters = queries["Billing" if module=="Upcoming Billing" else module]
        cursor = (self._db.execute(sql,parameters) if module=="Doctor Today"
                  else self._db.execute(sql+" LIMIT 100 OFFSET ?", (*parameters,page*100)))
        return [item[0] for item in cursor.description],cursor.fetchall()

    @shared_operation
    def analytics(self, start, end):
        self._permit(doctor=True)
        visits = self._db.execute("""SELECT v.*,p.locality,p.city,p.gender,p.referral,p.dob FROM visits v
                                   JOIN patients p ON p.id=v.patient WHERE day BETWEEN ? AND ?""",(start,end)).fetchall()
        return visits

