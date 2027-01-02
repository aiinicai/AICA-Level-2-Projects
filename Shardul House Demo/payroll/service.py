"""Monthly work: joins the stored data with the calculation rules."""
import json
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from . import engine, security
from .database import to_date
from .engine import D

LONG_AGO = date(2000, 1, 1)
KINDS = {"incentive": "Incentive", "arrears": "Arrears",
         "lic": "LIC / reimbursement", "other": "Other amount", "short": "Short hours deduction"}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
NUMBERS = ("opening", "allotted", "sundays", "adjustment", "normal", "discretionary",
           "proposed", "unpaid", "closing", "encash_days", "next_opening", "pay_days")


class Problem(Exception):
    """A message meant for the user."""


def month_name(year, month):
    return f"{MONTHS[month - 1]} {year}"


def previous(year, month):
    return (year - 1, 12) if month == 1 else (year, month - 1)


def following(year, month):
    return (year + 1, 1) if month == 12 else (year, month + 1)


def number(text, what="Amount"):
    try:
        value = Decimal(str(text).replace(",", "").strip() or "0")
    except InvalidOperation:
        raise Problem(f"{what}: '{text}' is not a number.")
    if not value.is_finite():
        raise Problem(f"{what}: '{text}' is not a number.")
    return value


def half_steps(value, what):
    if value * 2 != int(value * 2):
        raise Problem(f"{what} must be in full or half days.")
    return value


class Payroll:
    def __init__(self, db, master_key=None):
        self.db, self.master = db, master_key
        self.store = None           # Employee Services, when it is used
        self.time_notes = []

    # ------------------------------------------------------- employees
    def save_employee(self, emp, fields, details, secret, rates, timings, photo=None):
        """
        fields: name, designation, joined, left_on, leave_on, hours_on, bonus_on,
        opening_leave. rates: {(year, month): {firm: amount}}.
        timings: [(from date, start, finish)].
        """
        name = (fields.get("name") or "").strip()
        if not name:
            raise Problem("Please enter the employee's name.")
        same = self.db.one("SELECT id FROM employees WHERE name=? COLLATE NOCASE", name)
        if same and same["id"] != emp:
            raise Problem(f"An employee named {name} already exists.")
        joined, left = fields.get("joined"), fields.get("left_on")
        if not joined and not emp:
            raise Problem("Please enter the joining date.")
        if joined and left and left < joined:
            raise Problem("The last working date is before the joining date.")
        if not any(D(a) > 0 for rate in rates.values() for a in rate.values()):
            raise Problem("Please enter the monthly salary from at least one firm.")
        if any(D(a) < 0 for rate in rates.values() for a in rate.values()):
            raise Problem("Salary cannot be negative.")
        if joined and min(rates) > (joined.year, joined.month):
            raise Problem("The first salary rate must apply from the joining month.")
        for _, start, finish in timings:
            if finish <= start:
                raise Problem("In special timings, closing time must be after opening time.")
        self._check_secret(secret)
        opening = half_steps(number(fields.get("opening_leave", 0), "Opening leave"), "Opening leave")
        values = (name, fields.get("designation", ""), joined and joined.isoformat(),
                  left and left.isoformat(), int(fields["leave_on"]), int(fields["hours_on"]),
                  int(fields["bonus_on"]), str(opening), json.dumps(details),
                  security.lock_away(self.master, secret) if any(secret.values()) else "", photo)
        with self.db.con as con:
            if emp:
                con.execute("UPDATE employees SET name=?,designation=?,joined=?,left_on=?,"
                            "leave_on=?,hours_on=?,bonus_on=?,opening_leave=?,details=?,"
                            "secret=?,photo=? WHERE id=?", values + (emp,))
            else:
                emp = con.execute("INSERT INTO employees(name,designation,joined,left_on,"
                                  "leave_on,hours_on,bonus_on,opening_leave,details,secret,"
                                  "photo) VALUES(?,?,?,?,?,?,?,?,?,?,?)", values).lastrowid
            con.execute("DELETE FROM rates WHERE employee=?", (emp,))
            for (y, m), rate in rates.items():
                for firm, amount in rate.items():
                    con.execute("INSERT INTO rates VALUES(?,?,?,?,?)", (emp, y, m, firm, str(amount)))
            con.execute("DELETE FROM timings WHERE employee=?", (emp,))
            for start_date, start, finish in timings:
                con.execute("INSERT OR REPLACE INTO timings VALUES(?,?,?,?)",
                            (emp, start_date.isoformat(), start, finish))
        self.db.log("Employee saved", name)
        return emp

    @staticmethod
    def _check_secret(s):
        if s.get("pan") and not re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", s["pan"]):
            raise Problem("PAN should look like ABCDE1234F.")
        if s.get("aadhaar") and not re.fullmatch(r"\d{12}", s["aadhaar"]):
            raise Problem("Aadhaar should have 12 digits.")
        if s.get("ifsc") and not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", s["ifsc"]):
            raise Problem("IFSC should look like SBIN0001234.")

    def api_key(self):
        """Key of the register reading service, stored encrypted."""
        return security.bring_back(self.master, self.db.get("reader_key", "")).get("key", "")

    def save_api_key(self, key):
        self.db.put("reader_key", security.lock_away(self.master, {"key": key}) if key else "")

    def secret(self, emp):
        return security.bring_back(self.master, self.db.employee(emp)["secret"])

    def employed(self, row, year, month):
        return engine.days_employed(to_date(row["joined"]) or LONG_AGO,
                                    to_date(row["left_on"]), year, month) > 0

    @staticmethod
    def in_service(row, day):
        joined, left = to_date(row["joined"]) or LONG_AGO, to_date(row["left_on"])
        return joined <= day and (not left or day <= left)

    def staff(self, year, month):
        """Employees to show for a month."""
        if self.db.is_locked(year, month):
            ids = {r["employee"] for r in self.db.rows(
                "SELECT employee FROM results WHERE year=? AND month=?", year, month)}
            return [e for e in self.db.employees() if e["id"] in ids]
        return [e for e in self.db.employees() if self.employed(e, year, month)]

    # ------------------------------------------------------ attendance
    def must_be_open(self, year, month):
        if self.db.is_locked(year, month):
            raise Problem(f"{month_name(year, month)} is locked. Reopen it from the Salary screen first.")

    def days(self, year, month):
        first = date(year, month, 1)
        return [first + timedelta(d) for d in range(engine.month_days(year, month))]

    def entries(self, emp, year, month):
        like = f"{year:04d}-{month:02d}-%"
        return {to_date(r["day"]): r for r in self.db.rows(
            "SELECT * FROM attendance WHERE employee=? AND day LIKE ?", emp, like)}

    def save_attendance(self, emp, year, month, entries):
        """entries: {day: dict(time_in, time_out, leave_days, leave_type, discretionary, note)}"""
        self.must_be_open(year, month)
        for day, e in entries.items():
            i, o = e.get("time_in"), e.get("time_out")
            if (day.year, day.month) != (year, month):
                raise Problem(f"{day:%d-%m-%Y} is not in {month_name(year, month)}.")
            if i is not None and o is not None and o <= i:
                raise Problem(f"{day:%d %b}: out time must be after in time.")
            if D(e.get("leave_days", 0)) == 1 and (i is not None or o is not None):
                raise Problem(f"{day:%d %b}: a full day's leave cannot have in or out times.")
        with self.db.con as con:
            con.execute("DELETE FROM attendance WHERE employee=? AND day LIKE ?",
                        (emp, f"{year:04d}-{month:02d}-%"))
            for day, e in entries.items():
                leave = D(e.get("leave_days", 0))
                if e.get("time_in") is None and e.get("time_out") is None and not leave and not e.get("note"):
                    continue
                con.execute("INSERT INTO attendance VALUES(?,?,?,?,?,?,?,?)",
                            (emp, day.isoformat(), e.get("time_in"), e.get("time_out"), str(leave),
                             (e.get("leave_type") or "Leave") if leave else "",
                             int(bool(e.get("discretionary")) and leave > 0), e.get("note", "")))

    def take_times(self, year, month):
        """
        Brings Day Beginning and Day End from Employee Services into attendance.
        Times or leave you entered yourself in Payroll are never overwritten.
        """
        self.time_notes = []
        if self.store is None or self.db.is_locked(year, month):
            return
        holidays = {r["day"] for r in self.db.rows("SELECT day FROM holidays")}
        staff = {e["id"]: e for e in self.staff(year, month)}
        for d in self.store.month(year, month):
            day, e = to_date(d["day"]), staff.get(d["employee"])
            if e is None or not self.in_service(e, day):
                continue
            x = self.db.one("SELECT * FROM attendance WHERE employee=? AND day=?", e["id"], d["day"])
            have = (x["time_in"], x["time_out"]) if x else (None, None)
            sent, new = (d["sent_begin"], d["sent_finish"]), (d["begin"], d["finish"])
            say = lambda text: self.time_notes.append((e["name"], f"{day:%d %b}: {text}"))
            untouched = have == (None, None) or have == sent
            if day.weekday() == 6 or d["day"] in holidays:
                if d["approved"] is None:
                    say("worked on a Sunday or holiday; please approve it in Employee times")
                if not d["approved"]:
                    new = (None, None)
            if x and D(x["leave_days"]) == 1:
                if new != (None, None):
                    say("marked present in Employee Services but full day's leave in Payroll; leave kept")
                continue
            if new[0] is not None and new[1] is None and day < date.today():
                say("Day End was not marked; please enter the out time in Employee times")
            if have != new:
                if not untouched:
                    say("times entered in Payroll differ from Employee Services; Payroll's times kept")
                    continue
                with self.db.con as con:
                    if x:
                        con.execute("UPDATE attendance SET time_in=?,time_out=? WHERE employee=? AND day=?",
                                    (*new, e["id"], d["day"]))
                    elif new != (None, None):
                        con.execute("INSERT INTO attendance(employee,day,time_in,time_out) VALUES(?,?,?,?)",
                                    (e["id"], d["day"], *new))
                    con.execute("DELETE FROM attendance WHERE employee=? AND day=? AND time_in IS NULL AND "
                                "time_out IS NULL AND leave_days='0' AND note=''", (e["id"], d["day"]))
            if sent != new:
                self.store.run("UPDATE days SET sent_begin=?,sent_finish=? WHERE user=? AND day=?", *new, d["user"], d["day"])
        for r in self.store.waiting():
            if r["day"].startswith(f"{year:04d}-{month:02d}-"):
                self.time_notes.append((r["name"], f"{to_date(r['day']):%d %b}: a correction request is waiting for you"))

    def timing(self, emp, day):
        for who in (emp, 0):
            row = self.db.one("SELECT start,finish FROM timings WHERE employee=? AND from_date<=? "
                              "ORDER BY from_date DESC LIMIT 1", who, day.isoformat())
            if row:
                start, finish = row["start"], row["finish"]
                break
        early = self.db.one("SELECT finish FROM early_close WHERE day=?", day.isoformat())
        if early:
            finish = max(start, min(finish, early["finish"]))
        return start, finish

    def day_hours(self, emp, day, entry):
        """None when the day has no complete pair of times."""
        if entry is None or entry["time_in"] is None or entry["time_out"] is None:
            return None
        start, finish = self.timing(emp, day)
        holiday = self.db.one("SELECT 1 FROM holidays WHERE day=?", day.isoformat())
        return engine.hours_for_day(entry["time_in"], entry["time_out"], start, finish,
                                    sunday=day.weekday() == 6 or bool(holiday),
                                    half_day=D(entry["leave_days"]) > 0)

    def check_month(self, year, month):
        """Things to correct or look at before locking: [(employee, message)]."""
        self.take_times(year, month)
        found = list(self.time_notes)
        holidays = {to_date(r["day"]) for r in self.db.rows("SELECT day FROM holidays")}
        for e in self.staff(year, month):
            joined, left = to_date(e["joined"]) or LONG_AGO, to_date(e["left_on"])
            entries = self.entries(e["id"], year, month)
            blank = []
            for day in self.days(year, month):
                x = entries.get(day)
                off = day.weekday() == 6 or day in holidays
                if day < joined or (left and day > left):
                    if x:
                        found.append((e["name"], f"{day:%d %b}: entry outside the working period"))
                    continue
                if x is None or (x["time_in"] is None and x["time_out"] is None and not D(x["leave_days"])):
                    if e["hours_on"] and not off:
                        blank.append(day.day)
                    continue
                if D(x["leave_days"]) < 1 and e["hours_on"] and None in (x["time_in"], x["time_out"]):
                    found.append((e["name"], f"{day:%d %b}: {'in' if x['time_in'] is None else 'out'} time is missing"))
                if off and D(x["leave_days"]):
                    found.append((e["name"], f"{day:%d %b}: leave marked on a Sunday or holiday"))
                if day in holidays and day.weekday() != 6 and x["time_in"] is not None:
                    found.append((e["name"], f"{day:%d %b}: worked on a holiday; earns one day of leave"))
            if blank:
                found.append((e["name"], "no entry on " + ", ".join(map(str, blank))))
            if left and (left.year, left.month) == (year, month):
                c = self.counter(e["id"], year, month)
                if c and c["closing"]:
                    found.append((e["name"], f"leaving with {engine.minutes_to_days(c['closing'], c['per_day'])} "
                                             "days of shortfall leave still to be settled"))
        return found

    # ----------------------------------------------- monthly calculation
    def decision(self, emp, year, month):
        row = self.db.one("SELECT * FROM decisions WHERE employee=? AND year=? AND month=?", emp, year, month)
        return dict(row) if row else dict(adjustment="0", adjustment_reason="", deduct=None,
                                          deduct_reason="", carry_negative=1)

    def save_decision(self, emp, year, month, adjustment=0, adjustment_reason="",
                      deduct=None, deduct_reason="", carry_negative=True):
        self.must_be_open(year, month)
        adjustment = half_steps(number(adjustment, "Leave adjustment"), "Leave adjustment")
        if adjustment and not adjustment_reason.strip():
            raise Problem("Please give a reason for the leave adjustment.")
        if deduct is not None:
            deduct = half_steps(number(deduct, "Days to deduct"), "Days to deduct")
            if not deduct_reason.strip():
                raise Problem("Please give a reason for changing the deduction.")
        old = self.decision(emp, year, month)
        new = (emp, year, month, str(adjustment), adjustment_reason.strip(),
               None if deduct is None else str(deduct), deduct_reason.strip(), int(carry_negative))
        self.db.run("INSERT OR REPLACE INTO decisions VALUES(?,?,?,?,?,?,?,?)", *new)
        try:
            self.result(emp, year, month)
        except Problem:
            self.db.run("INSERT OR REPLACE INTO decisions VALUES(?,?,?,?,?,?,?,?)", emp, year, month,
                        old["adjustment"], old["adjustment_reason"], old["deduct"],
                        old["deduct_reason"], old["carry_negative"])
            raise

    def opening(self, row, year, month):
        joined = to_date(row["joined"]) or LONG_AGO
        if (joined.year, joined.month) >= (year, month):
            return Decimal(0)
        before = previous(year, month)
        stored = self.db.one("SELECT data FROM results WHERE employee=? AND year=? AND month=?",
                             row["id"], *before)
        if stored:
            return D(json.loads(stored["data"])["next_opening"])
        start = tuple(self.db.get("start_month", (year, month)))
        if before < start or self.db.is_locked(*before):
            return D(row["opening_leave"])
        return self.result(row["id"], *before)["next_opening"]

    def month_hours(self, emp, year, month):
        """Extra and short minutes of the month, from the timings."""
        row = self.db.employee(emp)
        hours = dict(early_arrival=0, late_sitting=0, late_arrival=0, early_leaving=0, sunday=0)
        if row["hours_on"]:
            for day, x in self.entries(emp, year, month).items():
                h = self.day_hours(emp, day, x) if self.in_service(row, day) else None
                if h:
                    for key in ("early_arrival", "late_sitting", "late_arrival", "early_leaving"):
                        hours[key] += getattr(h, key)
                    hours["sunday"] += h.sunday_minutes
        return hours

    def result(self, emp, year, month):
        """Everything calculated for one employee for one month."""
        row = self.db.employee(emp)
        if self.db.is_locked(year, month):
            stored = self.db.one("SELECT data FROM results WHERE employee=? AND year=? AND month=?",
                                 emp, year, month)
            if not stored:
                return None
            data = json.loads(stored["data"])
            data.update({k: D(data[k]) for k in NUMBERS})
            if "rate" not in data:      # months loaded from the old sheet
                data["rate"] = engine.rate_for_month(self.db.rates(emp), year, month)
            for part in ("salary", "encashment", "rate"):
                data[part] = {int(f): a for f, a in data[part].items()}
            return data

        joined, left = to_date(row["joined"]) or LONG_AGO, to_date(row["left_on"])
        total_days = engine.month_days(year, month)
        decided = self.decision(emp, year, month)
        deduct = None if decided["deduct"] is None else D(decided["deduct"])
        resigned = bool(left) and (left.year, left.month) == (year, month)
        normal = special = sundays = Decimal(0)
        special_days = []
        holidays = {to_date(r["day"]) for r in self.db.rows("SELECT day FROM holidays")}
        for day, x in sorted(self.entries(emp, year, month).items()):
            if day < joined or (left and day > left):
                continue
            leave = D(x["leave_days"])
            if leave and x["discretionary"]:
                special += leave
                special_days.append([day.isoformat(), x["leave_type"], str(leave)])
            else:
                normal += leave
            # a Sunday or holiday worked earns one day (one only, if both fall together)
            if (day.weekday() == 6 or day in holidays) and (x["time_in"] is not None or x["time_out"] is not None):
                sundays += 1

        hours = self.month_hours(emp, year, month)
        zero = Decimal(0)
        encash = zero
        if row["leave_on"]:
            try:
                lv = engine.leave_for_month(
                    self.opening(row, year, month), engine.credit_for_month(joined, left, year, month),
                    sundays, decided["adjustment"], normal, deduct, resigned)
            except ValueError as error:
                raise Problem(f"{row['name']}: {error}")
            closing, next_opening = lv.closing, lv.closing
            if resigned:
                encash, next_opening = max(zero, closing), zero
            elif month == 3:
                encash, next_opening = engine.close_leave_year(closing, bool(decided["carry_negative"]))
            leave_part = dict(opening=lv.opening, allotted=lv.allotted, sundays=lv.sundays,
                              adjustment=lv.adjustment, proposed=lv.proposed_unpaid, unpaid=lv.unpaid,
                              closing=closing, encash_days=encash, next_opening=next_opening)
        else:       # salary only: leave marked is unpaid unless you decide otherwise
            unpaid = normal if deduct is None else deduct
            leave_part = dict(opening=zero, allotted=zero, sundays=zero, adjustment=zero,
                              proposed=normal, unpaid=unpaid, closing=zero, encash_days=zero,
                              next_opening=zero)
        days = engine.pay_days(joined, left, year, month, leave_part["unpaid"])
        try:
            rate = engine.rate_for_month(self.db.rates(emp), year, month)
        except ValueError as error:
            raise Problem(f"{row['name']}: {error}")
        salary, cash = engine.salary_with_encashment(rate, days, total_days, encash)
        monthly = sum(D(a) for a in rate.values())
        return dict(leave_part, normal=normal, discretionary=special, pay_days=days,
                    month_days=total_days, rate={f: str(a) for f, a in rate.items()}, salary=salary, encashment=cash, hours=hours,
                    special_days=special_days, special_cost=engine.rupee(monthly * special / total_days),
                    adjustment_reason=decided["adjustment_reason"], deduct_reason=decided["deduct_reason"],
                    overridden=leave_part["unpaid"] != leave_part["proposed"])

    # ---------------------------------------------------------- amounts
    def amounts(self, emp, year, month):
        found = {k: {} for k in KINDS}
        for r in self.db.rows("SELECT * FROM amounts WHERE employee=? AND year=? AND month=?", emp, year, month):
            found[r["kind"]][r["firm"]] = r["amount"]
        return found

    def save_amounts(self, emp, year, month, amounts):
        self.must_be_open(year, month)
        salary = self.result(emp, year, month)["salary"]
        for firm, amount in amounts.get("short", {}).items():
            if amount > 0:
                raise Problem("The short hours deduction must reduce the salary.")
            if -amount > salary.get(firm, 0):
                raise Problem(f"{self.db.firms()[firm]}: the short hours deduction is more than the salary.")
        with self.db.con as con:
            con.execute("DELETE FROM amounts WHERE employee=? AND year=? AND month=?", (emp, year, month))
            for kind, by_firm in amounts.items():
                for firm, amount in by_firm.items():
                    if amount:
                        con.execute("INSERT INTO amounts VALUES(?,?,?,?,?,?)",
                                    (emp, year, month, kind, firm, engine.rupee(amount)))

    def pay(self, emp, year, month, result=None):
        r = result or self.result(emp, year, month)
        a = self.amounts(emp, year, month)
        other = {f: a["lic"].get(f, 0) + a["other"].get(f, 0) for f in set(a["lic"]) | set(a["other"])}
        return engine.MonthPay(r["salary"], r["encashment"], a["arrears"], a["incentive"], other, a["short"])

    # -------------------------------------------------- shortfall leave
    def day_length(self, emp, year, month):
        """Minutes that make one day for this employee: 8 hours on standard timings."""
        last = date(year, month, engine.month_days(year, month)).isoformat()
        for who in (emp, 0):
            row = self.db.one("SELECT start,finish FROM timings WHERE employee=? AND from_date<=? "
                              "ORDER BY from_date DESC LIMIT 1", who, last)
            if row:
                return row["finish"] - row["start"]
        return engine.STANDARD_OUT - engine.STANDARD_IN

    def counter(self, emp, year, month, result=None):
        """
        The running count of extra (+) and short (-) time, in minutes.
        It carries forward every month until you settle it.
        """
        row = self.db.employee(emp)
        if not row["hours_on"]:
            return None
        if self.db.is_locked(year, month):
            stored = self.db.one("SELECT data FROM results WHERE employee=? AND year=? AND month=?", emp, year, month)
            if stored and json.loads(stored["data"]).get("counter"):
                return json.loads(stored["data"])["counter"]
        result = result or self.result(emp, year, month)
        hours = result["hours"] if result else dict(early_arrival=0, late_sitting=0, late_arrival=0, early_leaving=0)
        before, opening = previous(year, month), 0
        joined = to_date(row["joined"]) or LONG_AGO
        if before >= tuple(self.db.get("start_month", (year, month))) and before >= (joined.year, joined.month):
            earlier = self.counter(emp, *before)
            opening = earlier["closing"] if earlier else 0
        extra = hours["early_arrival"] + hours["late_sitting"]
        short = hours["late_arrival"] + hours["early_leaving"]
        decided = self.db.one("SELECT * FROM counter WHERE employee=? AND year=? AND month=?", emp, year, month)
        balance = opening + extra - short
        return dict(opening=opening, extra=extra, short=short, balance=balance,
                    closing=decided["closing"] if decided and decided["closing"] is not None else balance,
                    action=decided["action"] if decided else "", reason=decided["reason"] if decided else "",
                    per_day=self.day_length(emp, year, month))

    def settle_counter(self, emp, year, month, action, days, reason=""):
        """The counter starts again from this many days. action '' removes the decision."""
        self.must_be_open(year, month)
        if not action:
            self.db.run("DELETE FROM counter WHERE employee=? AND year=? AND month=?", emp, year, month)
            return
        # None keeps the balance running
        minutes = None if days is None else engine.rupee(number(days, "Counter") * self.day_length(emp, year, month))
        if minutes is not None and abs(minutes) > 400 * 1440:
            raise Problem("This counter figure is too large. Please enter it in days.")
        if action == "Counter changed" and not reason.strip():
            raise Problem("Please give a reason for changing the counter.")
        self.db.run("INSERT OR REPLACE INTO counter VALUES(?,?,?,?,?,?)", emp, year, month, action, minutes, reason.strip())

    def value_of_days(self, result, days):
        """Salary value of some days, firm by firm: a guide for incentive or deduction."""
        return {f: engine.rupee(D(a) * D(days) / result["month_days"]) for f, a in result["rate"].items()}

    # ---------------------------------------------------------- locking
    def lock_month(self, year, month):
        self.must_be_open(year, month)
        before = previous(year, month)
        start = tuple(self.db.get("start_month", (year, month)))
        if before >= start and not self.db.is_locked(*before):
            raise Problem(f"Please lock {month_name(*before)} first.")
        if date.today() < date(year, month, 1):
            raise Problem(f"{month_name(year, month)} has not started yet.")
        staff = self.staff(year, month)
        if not staff:
            raise Problem("There are no employees for this month.")
        results = []
        for e in staff:
            r = self.result(e["id"], year, month)
            self.save_check(e, r, year, month)
            results.append((e["id"], dict(r, counter=self.counter(e["id"], year, month, r))))
        with self.db.con as con:
            for emp, r in results:
                con.execute("INSERT OR REPLACE INTO results VALUES(?,?,?,?)",
                            (emp, year, month, json.dumps(r, default=str)))
            con.execute("INSERT INTO locked VALUES(?,?,?)", (year, month, date.today().isoformat()))
        self.db.log("Month locked", month_name(year, month))

    def save_check(self, e, result, year, month):
        """A deduction entered earlier may no longer fit if leave was changed later."""
        for firm, amount in self.amounts(e["id"], year, month)["short"].items():
            if -amount > result["salary"].get(firm, 0):
                raise Problem(f"{e['name']}: the short hours deduction is more than the salary.")

    def unlock_month(self, year, month, password, reason):
        if not self.db.is_locked(year, month):
            raise Problem("This month is not locked.")
        if not reason.strip():
            raise Problem("Please give a reason for reopening the month.")
        if self.db.is_locked(*following(year, month)):
            raise Problem(f"Please reopen {month_name(*following(year, month))} first.")
        if self.db.get("loaded_until") and (year, month) <= tuple(self.db.get("loaded_until")):
            raise Problem("This month was loaded from your old sheet, as actually paid. It cannot be reopened.")
        try:
            security.open_with_password(self.db.get("security"), password)
        except security.WrongPassword:
            raise Problem("The password is not correct.")
        with self.db.con as con:
            con.execute("DELETE FROM results WHERE year=? AND month=?", (year, month))
            con.execute("DELETE FROM locked WHERE year=? AND month=?", (year, month))
        self.db.log("Month reopened", f"{month_name(year, month)}: {reason.strip()}")

    # ------------------------------------------------------------ bonus
    def bonus(self, start_year):
        """October of start_year to the next September, locked months only."""
        period = [(start_year, m) for m in (10, 11, 12)] + [(start_year + 1, m) for m in range(1, 10)]
        ready = [p for p in period if self.db.is_locked(*p)]
        lines = []
        for e in self.db.employees():
            if not e["bonus_on"]:
                continue
            months = [self.pay(e["id"], y, m, r).bonus_base() for y, m in ready
                      for r in [self.result(e["id"], y, m)] if r]
            if months:
                total, split = engine.yearly_bonus(months)
                paid = sum(sum(x.values()) for x in months)
                lines.append(dict(employee=e, paid=paid, bonus=total, split=split))
        return lines, ready, period
