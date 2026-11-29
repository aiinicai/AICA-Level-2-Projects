"""Create the database and fill it with 110 dummy employees and ~6 months of history.

Usage:  python seed.py            (refuses if data exists)
        python seed.py --reset    (wipes and re-seeds)

All names, phone numbers and e-mails are fictitious.
Saturday and Sunday are weekly offs, so no attendance is generated for them.
"""
import os
import random
import sys
from datetime import date, datetime, time, timedelta

from werkzeug.security import generate_password_hash

import db
from reports import is_workday, month_bounds, month_key, shift_month

# Demo credentials (change in production!)
EMPLOYEE_PASSWORD = "welcome@123"
ADMIN_CODE = "ADMIN"
ADMIN_PASSWORD = "admin@123"
EMPLOYEE_COUNT = 110

FIRST = ["Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Krishna", "Ishaan", "Rohan",
         "Kabir", "Ananya", "Diya", "Aadhya", "Saanvi", "Myra", "Anika", "Kiara", "Isha", "Meera",
         "Priya", "Neha", "Kavya", "Riya", "Tara", "Nikhil", "Rahul", "Siddharth", "Karan", "Varun",
         "Pooja", "Sneha", "Shreya", "Aditi", "Nandini", "Harsh", "Yash", "Dev", "Aryan", "Manav",
         "Zara", "Sara", "Farhan", "Imran", "Ayesha", "Gurpreet", "Simran", "Jaspreet", "Tanvi", "Lakshmi"]
LAST = ["Sharma", "Verma", "Gupta", "Mehta", "Iyer", "Nair", "Reddy", "Patel", "Shah", "Joshi",
        "Kapoor", "Malhotra", "Chopra", "Banerjee", "Mukherjee", "Das", "Rao", "Pillai", "Kulkarni", "Desai",
        "Singh", "Khan", "Bose", "Menon", "Agarwal", "Saxena", "Bhat", "Chauhan", "Thakur", "Sinha"]
# The five teams (see reports.TEAMS) with typical roles and relative sizes
DEPTS = {
    "Sales": ["Sales Executive", "Key Account Manager", "Regional Sales Manager", "Sales Coordinator"],
    "Accounts & Finance": ["Accounts Executive", "Accountant", "Financial Analyst", "Finance Manager"],
    "Commercial": ["Commercial Executive", "Procurement Specialist", "Contracts Analyst", "Commercial Manager"],
    "Quality": ["Quality Inspector", "QA Engineer", "Quality Analyst", "Quality Manager"],
    "Production": ["Machine Operator", "Production Supervisor", "Production Planner", "Shift Engineer", "Plant Manager"],
}
DEPT_WEIGHTS = [22, 16, 14, 18, 30]
# + makes a team more remote-leaning, - more office-leaning (production floor is mostly on site)
TEAM_SHIFT = {"Sales": 0.10, "Accounts & Finance": 0.04, "Commercial": 0.0, "Quality": -0.06, "Production": -0.15}

# Company holiday calendar (all on working days). Past ones appear in history; upcoming ones
# are pre-declared so the WFO planner can plan around them.
COMPANY_HOLIDAYS = {
    "2026-06-26": "Company holiday", "2026-07-17": "Company holiday", "2026-08-28": "Raksha Bandhan",
    "2026-09-14": "Ganesh Chaturthi", "2026-10-02": "Gandhi Jayanti", "2026-10-20": "Dussehra",
    "2026-11-09": "Diwali", "2026-11-24": "Guru Nanak Jayanti", "2026-12-25": "Christmas",
    "2027-01-01": "New Year's Day", "2027-01-26": "Republic Day", "2027-03-04": "Holi",
}


def iso(d):
    return d.isoformat()


def seed(reset=False):
    if reset and os.path.exists(db.DB_PATH):
        os.remove(db.DB_PATH)
    db.init_db()
    rnd = random.Random(2026)
    with db.connect() as conn:
        if conn.execute("SELECT COUNT(*) FROM employees").fetchone()[0]:
            print("Database already has data. Run with --reset to start over.")
            return

        today = date.today()
        history_start, _ = month_bounds(shift_month(month_key(today), -5))
        emp_hash = generate_password_hash(EMPLOYEE_PASSWORD)

        conn.execute(
            "INSERT INTO employees(emp_code,name,email,phone,department,designation,role,password_hash,joined_on)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (ADMIN_CODE, "Administrator", "admin@yourpresence.example", "+91 90000 00000",
             "Administration", "System Administrator", "admin",
             generate_password_hash(ADMIN_PASSWORD), iso(history_start)))

        used_names, used_phones = set(), set()
        dept_names = list(DEPTS)
        for i in range(1, EMPLOYEE_COUNT + 1):
            while True:
                name = f"{rnd.choice(FIRST)} {rnd.choice(LAST)}"
                if name not in used_names:
                    used_names.add(name)
                    break
            while True:
                phone = f"+91 9{rnd.randint(1000, 9999)} {rnd.randint(10000, 99999)}"
                if phone not in used_phones:
                    used_phones.add(phone)
                    break
            dept = rnd.choices(dept_names, weights=DEPT_WEIGHTS)[0]
            code = f"EMP{i:03d}"
            email = name.lower().replace(" ", ".") + f"{i}@yourpresence.example"
            # ~8 people joined during the window, the rest before it
            if i > EMPLOYEE_COUNT - 8:
                joined = history_start + timedelta(days=rnd.randint(20, 120))
            else:
                joined = history_start - timedelta(days=rnd.randint(30, 2000))
            conn.execute(
                "INSERT INTO employees(emp_code,name,email,phone,department,designation,role,password_hash,joined_on)"
                " VALUES (?,?,?,?,?,?,'employee',?,?)",
                (code, name, email, phone, dept, rnd.choice(DEPTS[dept]), emp_hash, iso(joined)))

        # ---- attendance history (up to yesterday, so "today" is left for the live demo)
        emps = conn.execute("SELECT id, joined_on, department FROM employees WHERE role='employee'").fetchall()
        rows = []
        for e in emps:
            # Each person has preferred office weekdays and shows up on them most of the time.
            # Teams differ a little so the team trends are worth comparing.
            profile = min(0.999, rnd.random() + TEAM_SHIFT.get(e["department"], 0))
            if profile < 0.77:      # comfortably compliant: 3-4 anchor days
                anchors, p_show = rnd.sample(range(5), rnd.choice([3, 3, 4])), rnd.uniform(0.88, 0.98)
            elif profile < 0.92:    # borderline: exactly 2 anchor days, sometimes skips
                anchors, p_show = rnd.sample(range(5), 2), rnd.uniform(0.82, 0.95)
            else:                   # habitual remote / defaulter
                anchors, p_show = rnd.sample(range(5), rnd.choice([0, 1, 1])), rnd.uniform(0.5, 0.8)
            p_extra = 0.08
            p_forget = rnd.uniform(0.0, 0.03)
            joined = date.fromisoformat(e["joined_on"])
            d = max(history_start, joined)
            leave_left = 0
            while d < today:
                if is_workday(d):  # Saturday/Sunday are weekly offs: nothing is recorded
                    day = iso(d)
                    t = None
                    if day in COMPANY_HOLIDAYS:
                        t = "HOL"
                    elif leave_left > 0:
                        t, leave_left = "LV", leave_left - 1
                    else:
                        r = rnd.random()
                        if r < 0.025:
                            t = "SL"
                        elif r < 0.045:
                            t, leave_left = "LV", rnd.choice([0, 0, 1, 2, 4])
                        elif r < 0.045 + p_forget:
                            t = None  # forgot to mark
                        else:
                            p = p_show if d.weekday() in anchors else p_extra
                            t = "WFO" if rnd.random() < p else "WFH"
                    if t:
                        mins = rnd.randint(0, 150) if t in ("WFO", "WFH") else rnd.randint(0, 600)
                        at = datetime.combine(d, time(8, 15)) + timedelta(minutes=mins)
                        note = COMPANY_HOLIDAYS.get(day) if t == "HOL" else None
                        rows.append((e["id"], day, t, note, at.isoformat(timespec="seconds"), "self"))
                d += timedelta(days=1)
            # upcoming company holidays, declared in advance by the admin
            for day, name in COMPANY_HOLIDAYS.items():
                hd = date.fromisoformat(day)
                if today < hd <= today + timedelta(days=120) and is_workday(hd):
                    rows.append((e["id"], day, "HOL", name,
                                 datetime.combine(today, time(9, 0)).isoformat(timespec="seconds"), "admin"))
        conn.executemany(
            "INSERT INTO attendance(emp_id,day,type,note,marked_at,marked_by) VALUES (?,?,?,?,?,?)", rows)
        print(f"Seeded {len(emps)} employees and {len(rows)} attendance records "
              f"from {history_start} to {today - timedelta(days=1)}.")


if __name__ == "__main__":
    seed(reset="--reset" in sys.argv)
