"""Month status, month lock, missing card statements and late lines in locked months."""
from datetime import date, timedelta

from .config import BACKLOG_START
from .util import add_months, clamp_day, month_bounds, month_range, now_iso, ym

STATUSES = ("not started", "under review", "claimed", "addendum pending", "locked")

ELIGIBLE_SQL = """
    SELECT t.* FROM transactions t
    WHERE t.kind='expense' AND t.direction='debit' AND t.review_status='reviewed'
      AND t.firm_personal='Firm' AND t.txn_date BETWEEN ? AND ?
      AND t.id NOT IN (SELECT txn_id FROM claim_lines)
      AND t.late_decision IS NULL
    ORDER BY t.txn_date, t.id
"""


def is_locked(con, y, m) -> bool:
    return con.execute("SELECT 1 FROM month_locks WHERE ym=?", (ym(y, m),)).fetchone() is not None


def eligible_lines(con, y, m):
    return con.execute(ELIGIBLE_SQL, month_bounds(y, m)).fetchall()


def month_status(con, y, m) -> str:
    if is_locked(con, y, m):
        return "locked"
    if con.execute("SELECT 1 FROM claims WHERE ym=?", (ym(y, m),)).fetchone():
        return "addendum pending" if eligible_lines(con, y, m) else "claimed"
    lo, hi = month_bounds(y, m)
    if con.execute("SELECT 1 FROM transactions WHERE txn_date BETWEEN ? AND ?", (lo, hi)).fetchone():
        return "under review"
    return "not started"


def backlog(con, today: date | None = None) -> list[dict]:
    """Every month from the backlog start to the current month, oldest first."""
    t = today or date.today()
    out = []
    for y, m in month_range(BACKLOG_START, (t.year, t.month)):
        lo, hi = month_bounds(y, m)
        c = con.execute(
            "SELECT COUNT(*) n, SUM(review_status='pending') p FROM transactions WHERE txn_date BETWEEN ? AND ?",
            (lo, hi)).fetchone()
        out.append({"y": y, "m": m, "ym": ym(y, m), "status": month_status(con, y, m),
                    "lines": c["n"] or 0, "pending": c["p"] or 0})
    return out


def next_to_process(con, today=None):
    for row in backlog(con, today):
        if row["status"] in ("not started", "under review", "addendum pending"):
            return row
    return None


def lock_month(con, y, m, confirmation: str) -> None:
    """Irreversible. The user must type 'LOCK YYYY-MM'."""
    if confirmation.strip() != f"LOCK {ym(y, m)}":
        raise ValueError(f"Type exactly: LOCK {ym(y, m)}")
    if is_locked(con, y, m):
        raise ValueError("Month is already locked.")
    con.execute("INSERT INTO month_locks (ym, locked_at) VALUES (?, ?)", (ym(y, m), now_iso()))
    con.commit()


def late_unclaimed(con, y, m):
    """Firm expense lines dated in a locked month that are in no claim: listed for the user's decision."""
    if not is_locked(con, y, m):
        return []
    lo, hi = month_bounds(y, m)
    return con.execute(
        "SELECT * FROM transactions WHERE kind='expense' AND direction='debit' AND txn_date BETWEEN ? AND ? "
        "AND (firm_personal='Firm' OR firm_personal IS NULL) AND id NOT IN (SELECT txn_id FROM claim_lines) "
        "ORDER BY txn_date", (lo, hi)).fetchall()


def _covered(intervals, start: date, end: date) -> bool:
    """True when the union of [from, to] intervals covers start..end fully."""
    cursor = start
    for a, b in sorted(intervals):
        if a > cursor:
            break
        if b >= cursor:
            cursor = b + timedelta(days=1)
        if cursor > end:
            return True
    return cursor > end


def card_statement_check(con, y, m, today: date | None = None) -> list[dict]:
    """For each card, the statement cycles that include days of the month and whether each is imported."""
    t = today or date.today()
    first, last = (date.fromisoformat(d) for d in month_bounds(y, m))
    out = []
    for card in con.execute("SELECT * FROM cards WHERE active=1 ORDER BY issuer"):
        d = card["statement_day"]
        periods = [(date.fromisoformat(r["period_from"]), date.fromisoformat(r["period_to"]))
                   for r in con.execute("SELECT period_from, period_to FROM imports WHERE source_type='card' "
                                        "AND source_id=?", (card["id"],))]
        stmt_dates = []
        for k in (0, 1):
            yy, mm = add_months(y, m, k)
            s = clamp_day(yy, mm, d)
            py, pm = add_months(yy, mm, -1)
            start = clamp_day(py, pm, d) + timedelta(days=1)
            if start <= last and s >= first:
                stmt_dates.append((start, s))
        for start, s in stmt_dates:
            if _covered(periods, start, s):
                status = "received"
            elif s >= t:
                status = "not yet generated"
            else:
                status = "missing"
            out.append({"card": f"{card['issuer']} XX{card['last4']}", "cycle_from": start.isoformat(),
                        "statement_date": s.isoformat(), "status": status})
    return out
