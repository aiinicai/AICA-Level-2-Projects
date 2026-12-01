"""Simulated journeys against the local Postgres copy of the Location Diary database."""
import json, math, random, subprocess, sys, datetime as dt

PSQL = ["psql", "-h", "/tmp/pg", "-p", "5499", "-U", "postgres", "-qAt", "-v", "ON_ERROR_STOP=1"]
ME = "11111111-1111-1111-1111-111111111111"
OTHER = "22222222-2222-2222-2222-222222222222"
MUSCAT = dt.timezone(dt.timedelta(hours=4))
random.seed(7)


def sql(q, role=None, uid=None, ok=True):
    pre = ""
    if role:
        pre += f"set role {role};"
    if uid:
        pre += f"set request.jwt.claim.sub = '{uid}';"
    r = subprocess.run(PSQL + ["-c", pre + q], capture_output=True, text=True)
    if ok and r.returncode:
        raise SystemExit("SQL FAILED: " + r.stderr + "\n" + q[:300])
    return r.stdout.strip() if r.returncode == 0 else "ERROR: " + r.stderr.strip()


def ms(d):
    return int(d.timestamp() * 1000)


A = (23.5996, 58.5450)   # Ruwi
B = (23.5880, 58.4120)   # Al Khuwair
C = (23.6130, 58.4900)   # Qurum
E = (23.5700, 58.3800)   # Ghala


def jitter(p, m=15):
    return (p[0] + random.uniform(-m, m) / 111000, p[1] + random.uniform(-m, m) / 102000)


def lerp(p, q, f):
    return (p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f)


class Plan:
    def __init__(self, day, start_hm, end_hm):
        self.day = day
        self.w0 = dt.datetime.combine(day, dt.time(*start_hm), MUSCAT)
        self.w1 = dt.datetime.combine(day, dt.time(*end_hm), MUSCAT) if end_hm else \
            dt.datetime.combine(day + dt.timedelta(days=1), dt.time(0, 0), MUSCAT)
        self.sess = f"{ms(self.w0)}-{ms(self.w1)}"
        self.t = self.w0
        self.pts = []

    def add(self, p):
        self.pts.append({"t": ms(self.t), "la": p[0], "lo": p[1], "ac": 12, "sp": 0, "s": self.sess})

    def stay(self, p, minutes):
        for _ in range(minutes):
            self.add(jitter(p)); self.t += dt.timedelta(minutes=1)

    def drive(self, p, q, minutes):
        for k in range(minutes):
            self.add(lerp(p, q, k / minutes)); self.t += dt.timedelta(minutes=1)

    def skip(self, minutes):
        self.t += dt.timedelta(minutes=minutes)


def report(day):
    rows = sql(f"""select kind, to_char(start_at at time zone tz,'HH24:MI'), to_char(end_at at time zone tz,'HH24:MI'),
                  coalesce(place_code,'-'), coalesce(to_code,'-'), continued, ongoing, bridged
                  from report_rows where day='{day}' order by start_at""", "authenticated", ME)
    return [r.split("|") for r in rows.splitlines() if r]


def show(title, rows):
    print("\n== " + title)
    for r in rows:
        print("   ", " ".join(f"{c:<8}" for c in r))


def check(cond, msg):
    print(("  PASS " if cond else "  FAIL ") + msg)
    if not cond:
        check.failed += 1
check.failed = 0

# ---------------------------------------------------------------- device registration
reg = json.loads(sql("select register_device('Samsung A54', false)", "authenticated", ME))
check(reg["status"] == "ok", "first phone registers")
DEV, SEC = reg["device_id"], reg["secret"]
reg2 = json.loads(sql("select register_device('Second phone', false)", "authenticated", ME))
check(reg2["status"] == "another_device", "second phone is refused while first is active")
cfg = json.loads(sql(f"select device_get_config('{DEV}','{SEC}')", "anon"))
check(cfg["distance_m"] == 2000 and cfg["halt_min"] == 5 and cfg["mode"] == "business",
      "defaults: Business Hours, 2 km, 5 min")
bad = sql(f"select device_get_config('{DEV}','wrong')", "anon", ok=False)
check("DEVICE_NOT_AUTHORISED" in bad, "wrong device key rejected")
check("ERROR" in sql("select * from points", "anon", ok=False), "anonymous user cannot read points table")


def submit(pts, dev=DEV, sec=SEC):
    body = json.dumps(pts).replace("'", "''")
    return json.loads(sql(f"select device_submit_points('{dev}','{sec}','{body}'::jsonb,'Asia/Muscat')", "anon"))

# ---------------------------------------------------------------- Scenario 1: brief example
d1 = dt.date(2026, 11, 22)   # a Sunday in the past
p = Plan(d1, (8, 0), (17, 0))
p.drive(A, B, 20)            # 08:00-08:20 transit A->B
p.stay(B, 100)               # 08:20-10:00 at B
S = lerp(B, C, 0.6)
p.drive(B, S, 6)             # 10:00-10:06
p.stay(S, 3)                 # 10:06-10:09 temporary stop (traffic / shop)
p.drive(S, C, 6)             # 10:09-10:15
p.stay(C, 4)                 # 10:15-10:19 short stay (below 5 min)
p.drive(C, E, 20)            # 10:19-10:39
p.stay(E, 81)                # 10:39-12:00 at E
p.skip(30)                   # 12:00-12:30 no data (phone problem)
p.stay(E, 270)               # 12:30-17:00 at E
# upload in random-sized batches, with one batch sent twice (duplicate test)
batches, i = [], 0
while i < len(p.pts):
    n = random.randint(3, 40); batches.append(p.pts[i:i + n]); i += n
total = 0
for b in batches:
    total += submit(b)["accepted"]
dup = submit(batches[3])["accepted"]
check(total == len(p.pts) and dup == 0, f"all {total} points stored once; resent batch ignored")
rows = report(d1)
show("Scenario 1 (2 km / 5 min)", rows)
check(rows[0][:3] == ["transit", "08:00", "08:20"], "transit A->B 08:00-08:20")
check(rows[1][:3] == ["halt", "08:20", "10:00"], "arrival at B recorded 08:20 (not 08:25)")
kinds = [r[0] for r in rows]
check("stop" in kinds, "temporary stop detected and kept inside the timeline")
check(not any(r[0] == "halt" and r[1] == "10:15" for r in rows), "4-minute stay at C is NOT a qualifying halt")
check(any(r[0] == "halt" and r[1] <= "12:00" and r[2] >= "12:30" and r[7] == "t" for r in rows), "30-min gap while still at the same place joins the halt, marked phone asleep")
check(rows[-1][2] == "17:00", "timeline runs to end of tracking window 17:00")
# continuity: no unexplained gaps
gaps = [(a[2], b[1]) for a, b in zip(rows, rows[1:]) if a[2] != b[1]]
check(not gaps, f"continuous timeline, no gaps {gaps}")

# ---------------------------------------------------------------- Scenario 2: same day with 10-min halting time
sql(f"update settings set halt_min = 10, distance_m = 500 where user_id='{ME}'", "authenticated", ME)
d2 = dt.date(2026, 11, 23)
p = Plan(d2, (8, 0), (17, 0))
p.stay(A, 30)                # at Ruwi 08:00-08:30
p.drive(A, B, 20)            # 08:30-08:50
p.stay(B, 7)                 # 08:50-08:57 (7 min < 10 min -> not a halt)
p.drive(B, E, 10)            # 08:57-09:07
p.stay(E, 473)               # 09:07-17:00
for k in range(0, len(p.pts), 25):
    submit(p.pts[k:k + 25])
rows = report(d2)
show("Scenario 2 (500 m / 10 min)", rows)
check(rows[0][:3] == ["halt", "08:00", "08:30"], "starts with halt at Ruwi from start of tracking")
check(not any(r[0] == "halt" and r[1] == "08:50" for r in rows), "7-min stay below 10-min threshold not a halt")
check(any(r[0] == "halt" and r[1] == "09:07" for r in rows), "halt at Ghala from actual arrival 09:07")
check(rows[0][3] == report(d1)[0][3], "Ruwi re-uses the same place identifier on another day")

# ---------------------------------------------------------------- Scenario 3: overnight (All Day) continuation
sql(f"update settings set mode='all_day', halt_min = 5, distance_m = 2000 where user_id='{ME}'", "authenticated", ME)
d3 = dt.date(2026, 11, 24)
p = Plan(d3, (20, 0), None)
p.stay(A, 240)               # 20:00-24:00 at home
submit(p.pts)
p2 = Plan(d3 + dt.timedelta(days=1), (0, 0), (8, 0))
p2.stay(A, 480)
submit(p2.pts)
rows = report(d3 + dt.timedelta(days=1))
show("Scenario 3 next morning", rows)
check(rows and rows[0][0] == "halt" and rows[0][5] == "t", "overnight halt marked as continued after midnight")

# ---------------------------------------------------------------- Scenario 4: live day, pending qualification
now = dt.datetime.now(MUSCAT).replace(second=0, microsecond=0)
start = now - dt.timedelta(minutes=40)
p = Plan(now.date(), (0, 0), None)
p.t = start
p.stay(B, 20)
p.drive(B, C, 17)
p.stay(C, 3)                 # arrived 3 minutes ago
submit(p.pts)
rows = report(now.date())
show("Scenario 4 live (now)", rows)
check(rows[-1][0] == "pending" and rows[-1][6] == "t", "arrival under qualification shown as pending")

# ---------------------------------------------------------------- Privacy and device replacement
other_rows = sql("select count(*) from report_rows", "authenticated", OTHER)
check(other_rows == "0", "another account sees none of these rows")
rep = json.loads(sql("select register_device('New phone', true)", "authenticated", ME))
check(rep["status"] == "ok", "controlled replacement registers new phone")
old = sql(f"select device_get_config('{DEV}','{SEC}')", "anon", ok=False)
check("DEVICE_NOT_AUTHORISED" in old, "old phone can no longer submit")
secret_leak = sql("select secret_hash from devices", "authenticated", ME, ok=False)
check("ERROR" in secret_leak, "device key hash not readable from the app")
srch = sql("select count(*), count(distinct day) from search_visits('LOC-0002')", "authenticated", ME)
print("  search LOC-0002 ->", srch)
srch2 = sql(f"select count(*) from search_visits('{E[0]}, {E[1]}')", "authenticated", ME)
check(int(srch2) >= 2, f"coordinate search finds visits near Ghala ({srch2})")

# ---------------------------------------------------------------- Scenario 5: settings changed in the middle of a window
DEV2, SEC2 = rep["device_id"], rep["secret"]
d5 = dt.date(2026, 11, 26)
p = Plan(d5, (8, 0), (17, 0))
p.stay(A, 60); p.drive(A, B, 20); p.stay(B, 340)     # 08:00-15:00 under Business Hours
q = Plan(d5, (0, 0), None)                            # switched to All Day at 15:00 -> window 00:00-24:00
q.t = p.t
q.stay(B, 60); q.drive(B, E, 15); q.stay(E, 105)      # 15:00-18:00
submit(p.pts + q.pts, DEV2, SEC2)
rows = report(d5)
show("Scenario 5 mode change at 15:00", rows)
over = [(a, b) for a, b in zip(rows, rows[1:]) if a[2] > b[1]]
check(not over and rows[0][1] == "08:00", "no overlapping rows after a mid-day settings change")

# ---------------------------------------------------------------- Scenario 6: two places only 1.5 km apart (2 km threshold)
d6 = dt.date(2026, 11, 19)
X = (23.5880, 58.4120); Y = (23.5880, 58.4267)          # about 1.5 km apart
p = Plan(d6, (8, 0), (17, 0))
p.stay(A, 30); p.drive(A, X, 20); p.stay(X, 65); p.drive(X, Y, 5); p.stay(Y, 120); p.drive(Y, X, 5); p.stay(X, 295)
submit(p.pts, DEV2, SEC2)
rows = report(d6)
show("Scenario 6 two nearby places", rows)
halts = [r for r in rows if r[0] == "halt"]
check(len(halts) == 4 and halts[2][1] == "10:00", "both nearby places recorded as separate halts (arrival at second place 10:00)")

# ---------------------------------------------------------------- Scenario 7: phone asleep at home overnight (a reading every ~15 min)
d7 = dt.date(2026, 11, 18)
p = Plan(d7, (0, 0), (8, 0))
for k in range(32):                      # one reading every 15 minutes, sometimes two
    p.add(jitter(A)); p.t += dt.timedelta(minutes=1)
    if k % 3 == 0: p.add(jitter(A))
    p.t += dt.timedelta(minutes=14)
submit(p.pts, DEV2, SEC2)
rows = report(d7)
show("Scenario 7 night at home, phone asleep", rows)
check(len(rows) == 1 and rows[0][0] == "halt" and rows[0][7] == "t", "a quiet night at home is ONE halt, marked 'phone asleep at times'")

# ---------------------------------------------------------------- Scenario 8: phone off while moving -> one No Location Data row
d8 = dt.date(2026, 11, 17)
p = Plan(d8, (8, 0), (17, 0))
p.stay(A, 60)                            # 08:00-09:00 at A
p.skip(25)                               # nothing until 09:25
p.add(lerp(A, C, 0.5)); p.t += dt.timedelta(minutes=1)   # one lonely point half-way
p.skip(34)                               # nothing until 10:00
p.stay(C, 420)                           # 10:00-17:00 at C
submit(p.pts, DEV2, SEC2)
rows = report(d8)
show("Scenario 8 phone off while travelling", rows)
un = [r for r in rows if r[0] == "unavailable"]
check(len(un) == 1 and un[0][1] == "08:59" and un[0][2] == "10:00", "missing data while travelling = ONE 'No Location Data' row, never a halt")
print("\nFAILURES:", check.failed)
sys.exit(1 if check.failed else 0)
