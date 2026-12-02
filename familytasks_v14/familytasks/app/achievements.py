"""Monthly achievement stats for one family member (points, streaks, badges, fun titles)."""
from calendar import monthrange
from datetime import date

from .recurrence import is_due

SESSIONS = ("morning", "afternoon", "evening")
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

# (min %, emoji, title, [funny lines])
TIERS = [
    (90, "🦸", "Superhero of the Month", ["Capes are optional, completed tasks are not!", "Even the to-do list is scared of you.", "Is there anything you CAN'T tick off?"]),
    (75, "🏅", "Rockstar", ["Tasks tremble when you walk in.", "Encore! Encore! One more tick, please.", "Almost superhero. Just add a cape."]),
    (50, "🐢", "Steady Turtle", ["Slow and steady still wins the race.", "Shell on, tasks on. Keep going!", "Not fast, but definitely getting there."]),
    (25, "🦥", "Sleepy Sloth", ["Zzz... one task at a time, buddy.", "The tasks are waiting. Politely. For now.", "Even a sloth reaches the tree eventually."]),
    (0, "🙈", "Please Wake Up!", ["The tasks are looking for you...", "Next month is a brand new chance!", "Plot twist: you can still turn this around."]),
]


def _tier(pct, seed):
    for lo, emoji, name, lines in TIERS:
        if pct >= lo:
            return {"emoji": emoji, "name": name, "line": lines[seed % len(lines)]}
    raise AssertionError


def _pct(done, due):
    return round(100 * done / due) if due else None


def _state(due, done, must_due, must_done):
    if due == 0:
        return "none"
    if (must_due > 0 and must_done == must_due) or (must_due == 0 and done == due):
        return "perfect"
    p = done / due
    if p >= 0.7:
        return "good"
    if p >= 0.4:
        return "ok"
    if done > 0:
        return "low"
    return "zero"


def month_stats(conn, member_id: int, name: str, year: int, month: int, today: date) -> dict:
    last = monthrange(year, month)[1]
    first = date(year, month, 1)
    month_end = date(year, month, last)
    tasks = [dict(r) for r in conn.execute(
        "SELECT * FROM tasks WHERE member_id=? AND start_date<=? AND (active=1 OR end_date>=?)",
        (member_id, month_end.isoformat(), first.isoformat()))]
    done_map = {(r["task_id"], r["day"]): r["status"] for r in conn.execute(
        "SELECT c.task_id, c.day, c.status FROM completions c JOIN tasks t ON t.id=c.task_id "
        "WHERE t.member_id=? AND c.day>=? AND c.day<=?",
        (member_id, first.isoformat(), month_end.isoformat()))}

    tot = dict(due=0, done=0, must_due=0, must_done=0, opt_done=0)
    sess = {s: {"due": 0, "done": 0} for s in SESSIONS}
    wk_done = [0] * 7
    days, perfect_days, best, cur = [], 0, 0, 0
    prev_pct, comeback = None, False
    best_day = None

    for n in range(1, last + 1):
        d = date(year, month, n)
        if d > today:
            days.append({"n": n, "state": "future", "done": 0, "due": 0})
            continue
        due = done = must_due = must_done = 0
        for t in tasks:
            if not is_due(t, d):
                continue
            yes = done_map.get((t["id"], d.isoformat())) == "yes"
            due += 1
            sess[t["session"]]["due"] += 1
            if t["must_do"]:
                must_due += 1
            if yes:
                done += 1
                sess[t["session"]]["done"] += 1
                if t["must_do"]:
                    must_done += 1
                else:
                    tot["opt_done"] += 1
        tot["due"] += due
        tot["done"] += done
        tot["must_due"] += must_due
        tot["must_done"] += must_done
        wk_done[d.weekday()] += done
        state = _state(due, done, must_due, must_done)
        days.append({"n": n, "state": state, "done": done, "due": due})
        if due == 0:
            continue
        pct = done / due
        if state == "perfect":
            perfect_days += 1
            cur += 1
            best = max(best, cur)
            if prev_pct is not None and prev_pct < 0.5:
                comeback = True
            if best_day is None or done > best_day[1]:
                best_day = (n, done)
        elif d != today:          # an unfinished today does not break the streak yet
            cur = 0
        if d != today or state == "perfect":
            prev_pct = pct

    points = 10 * tot["must_done"] + 5 * tot["opt_done"] + 20 * perfect_days
    pct = _pct(tot["done"], tot["due"])
    must_pct = _pct(tot["must_done"], tot["must_due"])
    sess_out = {s: {**v, "pct": _pct(v["done"], v["due"])} for s, v in sess.items()}
    best_wd = WEEKDAYS[wk_done.index(max(wk_done))] if max(wk_done) > 0 else None

    def sp(s):
        return sess_out[s]["pct"] is not None and sess_out[s]["due"] >= 5 and sess_out[s]["pct"] >= 80

    badges = [
        ("early", "🌅", "Early Bird", "Finish 80%+ of morning tasks (5+ tasks)", sp("morning")),
        ("owl", "🌙", "Night Owl", "Finish 80%+ of evening tasks (5+ tasks)", sp("evening")),
        ("fire", "🔥", "On Fire", "7 perfect days in a row", best >= 7),
        ("perfect", "💯", "Perfectionist", "10 perfect days in a month", perfect_days >= 10),
        ("master", "🎯", "Must-Do Master", "90%+ of must-do tasks done", must_pct is not None and must_pct >= 90),
        ("bonus", "🎁", "Bonus Hunter", "Complete 10 optional tasks", tot["opt_done"] >= 10),
        ("comeback", "🦸", "Comeback Kid", "A perfect day right after a tough day", comeback),
    ]
    level = points // 150 + 1
    return {
        "id": member_id, "name": name, "year": year, "month": month,
        **tot, "pct": pct, "must_pct": must_pct, "points": points,
        "level": level, "level_progress": round((points % 150) / 150 * 100),
        "perfect_days": perfect_days, "current_streak": cur, "best_streak": best,
        "sessions": sess_out, "best_weekday": best_wd,
        "best_day": best_day[0] if best_day else None,
        "title": _tier(pct if pct is not None else 0, member_id + month) if pct is not None else
                 {"emoji": "😴", "name": "No tasks yet", "line": "Add some tasks and the fun begins!"},
        "first_weekday": first.weekday(), "days": days,
        "badges": [{"id": i, "emoji": e, "name": n, "desc": ds, "earned": bool(ok)} for i, e, n, ds, ok in badges],
    }


def ranking(stats: list[dict]) -> list[int]:
    """Member ids, best first: completion % then points. Members with no tasks are left out."""
    ranked = [s for s in stats if s["pct"] is not None]
    ranked.sort(key=lambda s: (-s["pct"], -s["points"], s["name"].lower()))
    return [s["id"] for s in ranked]
