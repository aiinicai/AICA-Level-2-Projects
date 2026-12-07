"""Your Presence - attendance tracker (web + installable mobile app).

Run:  python app.py   then open http://localhost:5050
"""
import csv
import io
import os
import secrets
from datetime import date, datetime, timedelta
from functools import wraps

from flask import (Flask, Response, abort, flash, g, jsonify, redirect, render_template,
                   request, send_from_directory, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import db
import planner as P
import reports as R

app = Flask(__name__, template_folder=os.path.join(db.BASE_DIR, "templates"),
            static_folder=os.path.join(db.BASE_DIR, "static"))
app.secret_key = db.get_secret_key()
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(days=7),
)


# --------------------------------------------------------------------------- plumbing
def get_db():
    if "db" not in g:
        g.db = db.connect()
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def current_user():
    if "user" not in g:
        uid = session.get("uid")
        g.user = get_db().execute(
            "SELECT * FROM employees WHERE id=? AND active=1", (uid,)).fetchone() if uid else None
    return g.user


def login_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        if not current_user():
            return redirect(url_for("login", next=request.path))
        return view(*a, **kw)
    return wrapped


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*a, **kw):
        if current_user()["role"] != "admin":
            abort(403)
        return view(*a, **kw)
    return wrapped


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(24)
    return session["csrf"]


@app.before_request
def check_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf") or request.headers.get("X-CSRF")
        if not sent or sent != session.get("csrf"):
            abort(400, "Invalid or missing form token. Please reload the page.")


@app.context_processor
def inject():
    return {"user": current_user(), "csrf_token": csrf_token, "today": R.today()}


@app.template_filter("dmy")
def fmt_dmy(d):
    if isinstance(d, str):
        d = date.fromisoformat(d)
    return d.strftime("%a, %d %b %Y")


@app.template_filter("initials")
def initials(name):
    return "".join(p[0] for p in name.split()[:2]).upper()


def meta(code):
    if code == "OFF":
        return R.WEEKLY_OFF_META
    return R.TYPE_META.get(code, R.NOT_MARKED)


app.jinja_env.globals.update(meta=meta, TYPES=R.TYPES, TYPE_META=R.TYPE_META, is_workday=R.is_workday,
                             TEAMS=R.TEAMS, TEAM_COLORS=R.TEAM_COLORS,
                             month_label=R.month_label, MIN_WFO=R.MIN_WFO_PER_WEEK)


def arg_month(default=None):
    ym = request.args.get("month") or default or R.month_key(R.today())
    try:
        R.month_bounds(ym)
    except (ValueError, TypeError):
        ym = R.month_key(R.today())
    return ym


def arg_date(name, default):
    try:
        return date.fromisoformat(request.args.get(name, ""))
    except ValueError:
        return default


def csv_response(filename, header, rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


# --------------------------------------------------------------------------- PWA
@app.route("/manifest.webmanifest")
def manifest():
    return send_from_directory(app.static_folder, "manifest.webmanifest",
                               mimetype="application/manifest+json")


@app.route("/sw.js")
def service_worker():
    resp = send_from_directory(app.static_folder, "sw.js", mimetype="application/javascript")
    resp.headers["Service-Worker-Allowed"] = "/"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


# --------------------------------------------------------------------------- auth
@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        return redirect(url_for("home"))
    error = None
    if request.method == "POST":
        ident = request.form.get("ident", "").strip()
        pw = request.form.get("password", "")
        digits = "".join(ch for ch in ident if ch.isdigit())
        conn = get_db()
        user = conn.execute("SELECT * FROM employees WHERE UPPER(emp_code)=UPPER(?) AND active=1",
                            (ident,)).fetchone()
        if not user and len(digits) >= 10:
            for row in conn.execute("SELECT * FROM employees WHERE active=1 AND phone IS NOT NULL"):
                if "".join(ch for ch in row["phone"] if ch.isdigit()).endswith(digits[-10:]):
                    user = row
                    break
        if user and check_password_hash(user["password_hash"], pw):
            session.clear()
            session.permanent = bool(request.form.get("remember"))
            session["uid"] = user["id"]
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("home"))
        error = "Those details don't match our records."
    return render_template("login.html", error=error)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def home():
    return redirect(url_for("admin_dashboard" if current_user()["role"] == "admin" else "me"))


@app.route("/password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        u = current_user()
        old, new, confirm = (request.form.get(k, "") for k in ("old", "new", "confirm"))
        if not check_password_hash(u["password_hash"], old):
            flash("Your current password is incorrect.", "error")
        elif len(new) < 8:
            flash("New password must be at least 8 characters.", "error")
        elif new != confirm:
            flash("New passwords don't match.", "error")
        else:
            get_db().execute("UPDATE employees SET password_hash=? WHERE id=?",
                             (generate_password_hash(new), u["id"]))
            get_db().commit()
            flash("Password updated.", "success")
            return redirect(url_for("home"))
    return render_template("password.html")


# --------------------------------------------------------------------------- employee
def week_view(conn, emp_id, ws):
    days = R.records_by_day(conn, emp_id, ws, ws + timedelta(days=6))
    ev = R.evaluate_week({k: v["type"] for k, v in days.items()}, ws)
    ev["complete"] = ws + timedelta(days=6) < R.today()
    return ev


@app.route("/me")
@login_required
def me():
    u = current_user()
    if u["role"] == "admin":
        return redirect(url_for("admin_dashboard"))
    conn = get_db()
    t = R.today()
    rec = conn.execute("SELECT * FROM attendance WHERE emp_id=? AND day=?", (u["id"], t.isoformat())).fetchone()
    week = week_view(conn, u["id"], R.week_start(t))
    ym = R.month_key(t)
    ms, me_ = R.month_bounds(ym)
    month = R.employee_summary(conn, ms, me_, emp_id=u["id"])[0]
    comp = R.compliance(conn, [ym], emp_id=u["id"]).get(u["id"], {}).get(ym, [])
    hour = datetime.now().hour
    greeting = "Good morning" if hour < 12 else "Good afternoon" if hour < 17 else "Good evening"
    # month-end notice: shown all through the following month if last month fell short
    notice = None
    prev_ym = R.shift_month(ym, -1)
    if R.month_complete(prev_ym):
        rows = R.defaulters(conn, prev_ym, history=6, emp_id=u["id"])["rows"]
        if rows and rows[0]["current"]:
            notice = P.defaulter_notice(rows[0], prev_ym, P.first_week_pattern(conn, ym).get(u["id"]))
    return render_template("me.html", rec=rec, week=week, month=month, ym=ym,
                           month_defaults=sum(w["default"] for w in comp), greeting=greeting,
                           is_off=not R.is_workday(t), next_workday=R.step_workday(t), notice=notice)


def planner_context(conn, emp):
    full = P.build_plan(conn)
    return dict(emp=emp, plan=P.employee_plan(full, emp["id"]), start=full["start"], end=full["end"],
                weeks_count=len(full["weeks"]))


@app.route("/me/planner")
@login_required
def my_planner():
    u = current_user()
    if u["role"] == "admin":
        return redirect(url_for("admin_planner"))
    return render_template("planner.html", **planner_context(get_db(), u))


@app.route("/me/planner.ics")
@app.route("/admin/planner/<int:emp_id>.ics")
@login_required
def planner_ics(emp_id=None):
    u = current_user()
    conn = get_db()
    if emp_id is not None and u["role"] != "admin":
        abort(403)
    emp = u if emp_id is None else conn.execute("SELECT * FROM employees WHERE id=? AND role='employee'", (emp_id,)).fetchone()
    if not emp:
        abort(404)
    full = P.build_plan(conn)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Your Presence//WFO planner//EN", "CALSCALE:GREGORIAN",
             "X-WR-CALNAME:Work from Office plan"]
    for days in full["plan"].get(emp["id"], {}).values():
        for d in days:
            lines += ["BEGIN:VEVENT", f"UID:yp-{emp['emp_code']}-{d:%Y%m%d}@yourpresence", f"DTSTAMP:{stamp}",
                      f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}",
                      "SUMMARY:Work from Office", "TRANSP:TRANSPARENT", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return Response("\r\n".join(lines) + "\r\n", mimetype="text/calendar",
                    headers={"Content-Disposition": f"attachment; filename=wfo_plan_{emp['emp_code']}.ics"})


@app.route("/me/mark", methods=["POST"])
@login_required
def mark():
    u = current_user()
    t = request.form.get("type")
    if t not in R.TYPE_CODES:
        abort(400)
    if not R.is_workday(R.today()):
        flash("Today is a weekly off — no check-in needed. Enjoy your weekend!", "error")
        return redirect(url_for("me"))
    note = (request.form.get("note") or "").strip()[:200] or None
    conn = get_db()
    conn.execute(
        "INSERT INTO attendance(emp_id,day,type,note,marked_at,marked_by) VALUES (?,?,?,?,?, 'self') "
        "ON CONFLICT(emp_id,day) DO UPDATE SET type=excluded.type, note=excluded.note, "
        "marked_at=excluded.marked_at, marked_by='self'",
        (u["id"], R.today().isoformat(), t, note, datetime.now().isoformat(timespec="seconds")))
    conn.commit()
    flash(f"Marked as {R.TYPE_META[t]['label']} for today.", "success")
    return redirect(url_for("me"))


def history_context(conn, emp, view, ym):
    ms, me_ = R.month_bounds(ym)
    days = R.records_by_day(conn, emp["id"], ms, me_)
    summary = R.employee_summary(conn, ms, me_, emp_id=emp["id"])
    summary = summary[0] if summary else None
    weeks = [week_view(conn, emp["id"], w["start"]) for w in R.weeks_for_month(ym) if w["started"]]
    # calendar grid (Mon-first)
    grid_start = R.week_start(ms)
    grid_end = R.week_start(me_) + timedelta(days=6)
    cells = [{"day": d, "in_month": d.month == ms.month, "rec": days.get(d.isoformat()),
              "future": d > R.today(), "weekend": not R.is_workday(d)}
             for d in R.daterange(grid_start, grid_end)]
    daily = [{"day": d, "rec": days.get(d.isoformat())}
             for d in R.daterange(ms, min(me_, R.today())) if R.is_workday(d)]
    daily.reverse()
    trend = R.trend(conn, R.month_bounds(R.shift_month(ym, -5))[0], me_, "month", emp_id=emp["id"])
    return dict(emp=emp, view=view, ym=ym, prev=R.shift_month(ym, -1), next=R.shift_month(ym, 1),
                summary=summary, weeks=weeks, cells=cells, daily=daily, trend=trend,
                defaults=sum(1 for w in weeks if w["complete"] and w["default"]))


@app.route("/me/history")
@login_required
def my_history():
    u = current_user()
    if u["role"] == "admin":
        return redirect(url_for("admin_dashboard"))
    view = request.args.get("view", "monthly")
    if view not in ("daily", "weekly", "monthly"):
        view = "monthly"
    ctx = history_context(get_db(), u, view, arg_month())
    return render_template("history.html", base_url=url_for("my_history"), **ctx)


# --------------------------------------------------------------------------- admin
@app.route("/admin")
@admin_required
def admin_dashboard():
    conn = get_db()
    t = R.today()
    team = request.args.get("team") or None
    if team not in R.departments(conn):
        team = None
    day = arg_date("day", R.last_workday())
    snap = R.daily_snapshot(conn, day, dept=team)
    ym = R.month_key(t)
    ms, me_ = R.month_bounds(ym)
    mrows = R.employee_summary(conn, ms, me_, dept=team)
    mtot = R.totals(mrows)
    # judge the current month once it has a completed week, otherwise the previous month
    focus_ym = ym if R.weeks_for_month(ym)[0]["complete"] else R.shift_month(ym, -1)
    d = R.defaulters(conn, focus_ym, history=1, dept=team)
    trend = R.trend(conn, R.week_start(t) - timedelta(weeks=15), t, "week", dept=team)
    if team:  # breakdown by team member
        breakdown = [{"label": r["emp"]["name"], "sub": r["emp"]["designation"], "totals": dict(r["counts"], NM=r["not_marked"], wfo_pct=r["wfo_pct"]),
                      "href": url_for("admin_employee", emp_id=r["emp"]["id"])}
                     for r in sorted(mrows, key=lambda r: -r["wfo_pct"])]
    else:     # breakdown by team
        breakdown = [{"label": x["dept"], "sub": f'{x["headcount"]} people', "totals": x["totals"],
                      "href": url_for("admin_dashboard", team=x["dept"])}
                     for x in R.department_summary(conn, ms, me_)]
    return render_template(
        "admin_dashboard.html", snap=snap, day=day, mtot=mtot, ym=ym, team=team, teams=R.departments(conn),
        headcount=len(mrows), def_rows=[r for r in d["rows"] if r["current"]][:8],
        def_people=sum(1 for r in d["rows"] if r["current"]), focus_ym=focus_ym,
        comp_rate=R.compliance_rate(conn, focus_ym, dept=team), trend=trend, breakdown=breakdown,
        prev_day=R.step_workday(day, -1), next_day=R.step_workday(day, 1))


@app.route("/admin/teams")
@admin_required
def admin_teams():
    conn = get_db()
    ym = arg_month()
    gran = request.args.get("gran", "week")
    if gran not in ("day", "week", "month"):
        gran = "week"
    end = R.today()
    start = {"day": end - timedelta(days=42), "week": R.week_start(end) - timedelta(weeks=15),
             "month": R.month_bounds(R.shift_month(R.month_key(end), -5))[0]}[gran]
    return render_template("admin_teams.html", ym=ym, gran=gran, cards=R.team_overview(conn, ym),
                           comparison=R.team_trend(conn, start, end, gran),
                           prev=R.shift_month(ym, -1), next=R.shift_month(ym, 1))


@app.route("/admin/today")
@admin_required
def admin_today():
    conn = get_db()
    day = arg_date("day", R.last_workday())
    dept = request.args.get("dept") or None
    status = request.args.get("status") or None
    snap = R.daily_snapshot(conn, day, dept=dept)
    rows = [r for r in snap["rows"] if not status or r["type"] == status]
    return render_template("admin_today.html", snap=snap, rows=rows, day=day, dept=dept, status=status,
                           depts=R.departments(conn),
                           prev_day=R.step_workday(day, -1), next_day=R.step_workday(day, 1))


@app.route("/admin/employees")
@admin_required
def admin_employees():
    conn = get_db()
    ym = arg_month()
    dept = request.args.get("dept") or None
    q = (request.args.get("q") or "").strip().lower()
    ms, me_ = R.month_bounds(ym)
    rows = R.employee_summary(conn, ms, me_, dept=dept)
    comp = R.compliance(conn, [ym], dept=dept)
    for r in rows:
        r["defaults"] = sum(w["default"] for w in comp.get(r["emp"]["id"], {}).get(ym, []))
    if q:
        rows = [r for r in rows if q in r["emp"]["name"].lower() or q in r["emp"]["emp_code"].lower()
                or q in (r["emp"]["phone"] or "").replace(" ", "")]
    sort = request.args.get("sort", "name")
    keyf = {"name": lambda r: r["emp"]["name"], "wfo": lambda r: -r["counts"]["WFO"],
            "defaults": lambda r: -r["defaults"], "wfo_pct": lambda r: -r["wfo_pct"],
            "nm": lambda r: -r["not_marked"]}.get(sort, lambda r: r["emp"]["name"])
    rows.sort(key=keyf)
    if request.args.get("format") == "csv":
        return csv_response(f"employee_summary_{ym}.csv",
                            ["Emp code", "Name", "Department", "Phone"] + [m["label"] for m in R.TYPE_META.values()]
                            + ["Not marked", "WFO %", f"Weeks below {R.MIN_WFO_PER_WEEK} WFO"],
                            [[r["emp"]["emp_code"], r["emp"]["name"], r["emp"]["department"], r["emp"]["phone"]]
                             + [r["counts"][c] for c in R.TYPE_CODES] + [r["not_marked"], r["wfo_pct"], r["defaults"]]
                             for r in rows])
    return render_template("admin_employees.html", rows=rows, ym=ym, dept=dept, q=q, sort=sort,
                           depts=R.departments(conn), tot=R.totals(rows),
                           prev=R.shift_month(ym, -1), next=R.shift_month(ym, 1))


@app.route("/admin/employee/<int:emp_id>")
@admin_required
def admin_employee(emp_id):
    conn = get_db()
    emp = conn.execute("SELECT * FROM employees WHERE id=? AND role='employee'", (emp_id,)).fetchone()
    if not emp:
        abort(404)
    view = request.args.get("view", "monthly")
    if view not in ("daily", "weekly", "monthly"):
        view = "monthly"
    ctx = history_context(conn, emp, view, arg_month())
    return render_template("history.html", base_url=url_for("admin_employee", emp_id=emp_id),
                           admin_view=True, **ctx)


@app.route("/admin/employee/<int:emp_id>/set", methods=["POST"])
@admin_required
def admin_set_attendance(emp_id):
    conn = get_db()
    back = request.form.get("back") or url_for("admin_employee", emp_id=emp_id)
    if not back.startswith("/") or back.startswith("//"):
        back = url_for("admin_employee", emp_id=emp_id)
    try:
        day = date.fromisoformat(request.form.get("day", ""))
    except ValueError:
        abort(400)
    t = request.form.get("type")
    if not R.is_workday(day):
        flash(f"{day:%a %d %b %Y} is a weekly off (Saturday/Sunday) — attendance isn't recorded.", "error")
        return redirect(back)
    if day > R.today():
        flash("You can't record attendance for a future date.", "error")
        return redirect(back)
    if t == "CLEAR":
        conn.execute("DELETE FROM attendance WHERE emp_id=? AND day=?", (emp_id, day.isoformat()))
        flash(f"Cleared attendance for {day:%d %b %Y}.", "success")
    elif t in R.TYPE_CODES:
        conn.execute(
            "INSERT INTO attendance(emp_id,day,type,note,marked_at,marked_by) VALUES (?,?,?,?,?,'admin') "
            "ON CONFLICT(emp_id,day) DO UPDATE SET type=excluded.type, note=excluded.note, "
            "marked_at=excluded.marked_at, marked_by='admin'",
            (emp_id, day.isoformat(), t, (request.form.get("note") or "").strip()[:200] or None,
             datetime.now().isoformat(timespec="seconds")))
        flash(f"Set {day:%d %b %Y} to {R.TYPE_META[t]['label']}.", "success")
    else:
        abort(400)
    conn.commit()
    return redirect(back)


@app.route("/admin/employee/new", methods=["GET", "POST"])
@app.route("/admin/employee/<int:emp_id>/edit", methods=["GET", "POST"])
@admin_required
def admin_employee_form(emp_id=None):
    conn = get_db()
    emp = conn.execute("SELECT * FROM employees WHERE id=? AND role='employee'", (emp_id,)).fetchone() if emp_id else None
    if emp_id and not emp:
        abort(404)
    if request.method == "POST":
        f = {k: (request.form.get(k) or "").strip() for k in
             ("emp_code", "name", "email", "phone", "department", "designation", "password")}
        active = 1 if request.form.get("active") else 0
        if not f["emp_code"] or not f["name"]:
            flash("Employee code and name are required.", "error")
        elif f["department"] not in R.TEAMS:
            flash("Please choose one of the teams.", "error")
        else:
            try:
                if emp:
                    conn.execute("UPDATE employees SET emp_code=?,name=?,email=?,phone=?,department=?,designation=?,active=? WHERE id=?",
                                 (f["emp_code"].upper(), f["name"], f["email"], f["phone"] or None, f["department"],
                                  f["designation"], active, emp_id))
                    if f["password"]:
                        if len(f["password"]) < 8:
                            raise ValueError("New password must be at least 8 characters.")
                        conn.execute("UPDATE employees SET password_hash=? WHERE id=?",
                                     (generate_password_hash(f["password"]), emp_id))
                else:
                    if len(f["password"]) < 8:
                        raise ValueError("Set an initial password of at least 8 characters.")
                    cur = conn.execute(
                        "INSERT INTO employees(emp_code,name,email,phone,department,designation,role,active,password_hash,joined_on)"
                        " VALUES (?,?,?,?,?,?,'employee',?,?,?)",
                        (f["emp_code"].upper(), f["name"], f["email"], f["phone"] or None, f["department"],
                         f["designation"], active, generate_password_hash(f["password"]), R.today().isoformat()))
                    emp_id = cur.lastrowid
                conn.commit()
                flash("Employee saved.", "success")
                return redirect(url_for("admin_employee", emp_id=emp_id))
            except ValueError as e:
                conn.rollback()
                flash(str(e), "error")
            except Exception:  # sqlite IntegrityError (duplicate code/phone)
                conn.rollback()
                flash("That employee code or phone number is already in use.", "error")
    return render_template("employee_form.html", emp=emp, depts=R.departments(conn))


@app.route("/admin/monthly")
@admin_required
def admin_monthly():
    conn = get_db()
    ym = arg_month()
    ms, me_ = R.month_bounds(ym)
    rows = R.employee_summary(conn, ms, me_)
    tot = R.totals(rows)
    depts = R.department_summary(conn, ms, me_)
    months = [R.shift_month(ym, -i) for i in range(5, -1, -1)]
    history = []
    for m in months:
        s, e = R.month_bounds(m)
        if s > R.today():
            continue
        history.append({"ym": m, "tot": R.totals(R.employee_summary(conn, s, e)), "comp": R.compliance_rate(conn, m)})
    if request.args.get("format") == "csv":
        return csv_response(f"monthly_summary_{ym}.csv",
                            ["Department", "Headcount"] + [m["label"] for m in R.TYPE_META.values()] + ["Not marked", "WFO %"],
                            [[d["dept"], d["headcount"]] + [d["totals"][c] for c in R.TYPE_CODES]
                             + [d["totals"]["NM"], d["totals"]["wfo_pct"]] for d in depts]
                            + [["ALL", len(rows)] + [tot[c] for c in R.TYPE_CODES] + [tot["NM"], tot["wfo_pct"]]])
    return render_template("admin_monthly.html", ym=ym, tot=tot, depts=depts, history=history,
                           headcount=len(rows),
                           workdays=R.weekdays_between(ms, min(me_, R.today())) if ms <= R.today() else 0,
                           comp=R.compliance_rate(conn, ym),
                           prev=R.shift_month(ym, -1), next=R.shift_month(ym, 1))


@app.route("/admin/defaulters")
@admin_required
def admin_defaulters():
    conn = get_db()
    ym = arg_month()
    dept = request.args.get("dept") or None
    show = request.args.get("show", "defaulters")
    d = R.defaulters(conn, ym, history=6, dept=dept)
    rows = d["rows"] if show == "all" else [r for r in d["rows"] if r["current"]]
    suggested = P.first_week_pattern(conn, R.shift_month(ym, 1))
    for r in rows:
        r["notice"] = P.defaulter_notice(r, ym, suggested.get(r["emp"]["id"])) if r["current"] else None
    if request.args.get("format") == "notices":
        return csv_response(f"wfo_notices_{ym}.csv", ["Emp code", "Name", "Team", "Email", "Phone", "Severity", "Subject", "Message"],
                            [[r["emp"]["emp_code"], r["emp"]["name"], r["emp"]["department"], r["emp"]["email"], r["emp"]["phone"],
                              r["notice"]["severity"], r["notice"]["subject"], r["notice"]["body"]] for r in rows if r["notice"]])
    if request.args.get("format") == "csv":
        return csv_response(f"wfo_defaulters_{ym}.csv",
                            ["Emp code", "Name", "Department", "Phone"] + [f"Defaults {R.month_label(m)}" for m in d["months"]]
                            + ["Total (6 months)", f"WFO days {R.month_label(ym)}", f"Required {R.month_label(ym)}"],
                            [[r["emp"]["emp_code"], r["emp"]["name"], r["emp"]["department"], r["emp"]["phone"]]
                             + [r["counts"][m] for m in d["months"]] + [r["total"], r["wfo_month"], r["required_month"]]
                             for r in rows])
    return render_template("admin_defaulters.html", d=d, rows=rows, ym=ym, dept=dept, show=show,
                           depts=R.departments(conn), headcount=len(d["rows"]),
                           repeat=sum(1 for r in d["rows"] if r["months_defaulted"] >= 3),
                           month_done=R.month_complete(ym),
                           prev=R.shift_month(ym, -1), next=R.shift_month(ym, 1))


@app.route("/admin/planner")
@admin_required
def admin_planner():
    conn = get_db()
    team = request.args.get("team") or None
    if team not in R.departments(conn):
        team = None
    full = P.build_plan(conn)
    if request.args.get("format") == "csv":
        rows = []
        for e in full["emps"]:
            if team and e["department"] != team:
                continue
            for days in full["plan"][e["id"]].values():
                rows += [[e["emp_code"], e["name"], e["department"], d.isoformat(), P.DAY_NAMES[d.weekday()]] for d in days]
        return csv_response(f"wfo_plan_{full['start']}.csv", ["Emp code", "Name", "Team", "Office date", "Weekday"], rows)
    people = [{"emp": e, "blocks": P.employee_plan(full, e["id"])["blocks"]}
              for e in full["emps"] if not team or e["department"] == team]
    return render_template("admin_planner.html", full=full, team=team, teams=R.departments(conn), people=people,
                           summary=P.plan_load_summary(full, dept=team), team_summary=P.plan_load_summary(full)["team_weekday"])


@app.route("/admin/planner/<int:emp_id>")
@admin_required
def admin_employee_planner(emp_id):
    conn = get_db()
    emp = conn.execute("SELECT * FROM employees WHERE id=? AND role='employee'", (emp_id,)).fetchone()
    if not emp:
        abort(404)
    return render_template("planner.html", admin_view=True, **planner_context(conn, emp))


@app.route("/admin/trends")
@admin_required
def admin_trends():
    conn = get_db()
    return render_template("admin_trends.html", depts=R.departments(conn),
                           emps=R.employees(conn), default_start=(R.today() - timedelta(days=180)).isoformat())


@app.route("/api/trend")
@login_required
def api_trend():
    u = current_user()
    gran = request.args.get("gran", "week")
    if gran not in ("day", "week", "month"):
        gran = "week"
    end = min(arg_date("end", R.today()), R.today())
    start = arg_date("start", end - timedelta(days=180))
    if (end - start).days > 800:
        start = end - timedelta(days=800)
    if u["role"] == "admin":
        emp_id = request.args.get("emp", type=int)
        dept = request.args.get("dept") or None
    else:  # employees only ever see themselves
        emp_id, dept = u["id"], None
    return jsonify(R.trend(get_db(), start, end, gran, emp_id=emp_id, dept=dept))


@app.route("/admin/holiday", methods=["GET", "POST"])
@admin_required
def admin_holiday():
    conn = get_db()
    if request.method == "POST":
        try:
            day = date.fromisoformat(request.form.get("day", ""))
        except ValueError:
            abort(400)
        if not R.is_workday(day):
            flash(f"{day:%a %d %b %Y} is already a weekly off — no holiday needed.", "error")
            return redirect(url_for("admin_holiday"))
        overwrite = bool(request.form.get("overwrite"))
        note = (request.form.get("note") or "Company holiday").strip()[:200]
        now = datetime.now().isoformat(timespec="seconds")
        n = 0
        for e in R.employees(conn):
            if overwrite:
                cur = conn.execute(
                    "INSERT INTO attendance(emp_id,day,type,note,marked_at,marked_by) VALUES (?,?,'HOL',?,?,'admin') "
                    "ON CONFLICT(emp_id,day) DO UPDATE SET type='HOL', note=excluded.note, marked_at=excluded.marked_at, marked_by='admin'",
                    (e["id"], day.isoformat(), note, now))
            else:
                cur = conn.execute(
                    "INSERT OR IGNORE INTO attendance(emp_id,day,type,note,marked_at,marked_by) VALUES (?,?,'HOL',?,?,'admin')",
                    (e["id"], day.isoformat(), note, now))
            n += cur.rowcount
        conn.commit()
        flash(f"Holiday “{note}” applied to {n} employees on {day:%d %b %Y}.", "success")
        return redirect(url_for("admin_holiday"))
    hols = conn.execute(
        "SELECT day, COALESCE(note,'Holiday') AS note, COUNT(*) AS n FROM attendance WHERE type='HOL' "
        "GROUP BY day, note HAVING n >= 20 ORDER BY day DESC LIMIT 30").fetchall()
    return render_template("admin_holiday.html", hols=hols)


@app.route("/admin/export/attendance")
@admin_required
def export_attendance():
    conn = get_db()
    ym = arg_month()
    ms, me_ = R.month_bounds(ym)
    rows = conn.execute(
        "SELECT e.emp_code, e.name, e.department, a.day, a.type, a.note, a.marked_at, a.marked_by "
        "FROM attendance a JOIN employees e ON e.id=a.emp_id WHERE e.role='employee' AND a.day BETWEEN ? AND ? "
        "ORDER BY a.day, e.emp_code", (ms.isoformat(), me_.isoformat())).fetchall()
    return csv_response(f"attendance_{ym}.csv",
                        ["Emp code", "Name", "Department", "Date", "Type", "Note", "Marked at", "Marked by"],
                        [[r[0], r[1], r[2], r[3], R.TYPE_META[r[4]]["label"], r[5] or "", r[6], r[7]] for r in rows])


@app.errorhandler(403)
def forbidden(_e):
    return render_template("error.html", code=403, msg="This page is only for administrators."), 403


@app.errorhandler(404)
def not_found(_e):
    return render_template("error.html", code=404, msg="We couldn't find that page."), 404


@app.errorhandler(400)
def bad_request(e):
    return render_template("error.html", code=400, msg=getattr(e, "description", "Bad request")), 400


db.init_db()
with db.connect() as _c:
    if not _c.execute("SELECT COUNT(*) FROM employees").fetchone()[0]:
        import seed  # first run: create demo data
        seed.seed()

if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", 5050))
    if os.environ.get("FLASK_DEBUG") == "1":
        app.run(host=host, port=port, debug=True)  # developer mode with auto-reload
    else:
        try:
            from waitress import serve  # production-grade WSGI server
        except ImportError:
            print("Tip: `pip install waitress` for a production server. Using Flask's dev server.")
            app.run(host=host, port=port)
        else:
            print(f"Your Presence is running on http://localhost:{port}  (press Ctrl+C to stop)")
            serve(app, host=host, port=port, threads=8)
