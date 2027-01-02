"""Loads the past months, as actually paid, from the starter data file."""
import json

from . import engine
from .engine import D


def load(db, path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    db.first_setup(data["firms"])
    firm = {name: i for i, name in db.firms().items()}
    with db.con as con:
        for e in data["employees"]:
            emp = con.execute("INSERT INTO employees(name,joined,left_on,leave_on,hours_on,bonus_on) "
                              "VALUES(?,?,?,?,?,?)", (e["name"], e["joined"], e["left"], e["leave"],
                                                      e["hours"], e["bonus"])).lastrowid
            for y, m, name, amount in e["rates"]:
                con.execute("INSERT INTO rates VALUES(?,?,?,?,?)", (emp, y, m, firm[name], str(amount)))
            for y, m, kind, name, amount in e["amounts"]:
                con.execute("INSERT INTO amounts VALUES(?,?,?,?,?,?)", (emp, y, m, kind, firm[name], amount))
            for y, m, r in e["results"]:
                r["salary"] = {firm[n]: a for n, a in r["salary"].items()}
                con.execute("INSERT INTO results VALUES(?,?,?,?)", (emp, y, m, json.dumps(r)))
        for y, m in data["months"]:
            con.execute("INSERT INTO locked VALUES(?,?,?)", (y, m, "from old sheet"))
    db.put("start_month", data["months"][0])
    db.put("loaded_until", data["months"][-1])
    db.log("Past data loaded", f"{len(data['employees'])} employees")
    add_discretionary(db, data)


def add_discretionary(db, data):
    """
    Adds paid discretionary days and office holidays to past months, once, for
    reporting only. Salary and leave balances of those months are not touched.
    """
    total = len(data.get("discretionary", [])) + len(data.get("holidays", []))
    if db.get("past_additions", 0) >= total or not db.get("loaded_until"):
        return
    added = 0
    with db.con as con:
        for name, year, month, kind, days in data.get("discretionary", []):
            row = db.one("SELECT r.employee, r.data FROM results r JOIN employees e ON e.id=r.employee "
                         "WHERE e.name=? AND r.year=? AND r.month=?", name, year, month)
            if not row:
                continue
            result = json.loads(row["data"])
            if result["special_days"]:
                continue
            monthly = sum(D(a) for a in engine.rate_for_month(db.rates(row["employee"]), year, month).values())
            result["discretionary"] = len(days)
            result["special_days"] = [[day, kind, "1"] for day in days]
            result["special_cost"] = engine.rupee(monthly * len(days) / result["month_days"])
            con.execute("UPDATE results SET data=? WHERE employee=? AND year=? AND month=?",
                        (json.dumps(result), row["employee"], year, month))
            added += len(days)
        for day, name in data.get("holidays", []):
            con.execute("INSERT OR IGNORE INTO holidays VALUES(?,?)", (day, name))
    db.put("past_additions", total)
    db.log("Past discretionary leave and holidays added", f"{added} days of leave, for reporting only")


def update_existing(db, path):
    """For software already in use when a newer version is opened."""
    if path.exists() and db.get("security"):
        with open(path, encoding="utf-8") as f:
            add_discretionary(db, json.load(f))
