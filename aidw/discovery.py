"""Process discovery: turns raw application segments into business-process instances.

Design goals (from the product brief): do NOT treat a whole application as one
process; group fragmented work (interruptions, resumptions); explainable and
correctable by an administrator.

HOW IT WORKS (all rules, no black box - every instance stores a plain-English reason)
 1. Each segment gets a CONTEXT KEY: the document for Office/other document apps
    ("excel:sales.xlsx"), the web domain for browsers ("web:mail.google.com"),
    otherwise the application ("app:tally.exe").
 2. Segments of the same context belong to one RUN; a run ends when the context is
    not touched for `discovery_resume_gap_min` minutes. Time spent elsewhere in the
    middle is an interruption, tolerated and reported.
 3. Two runs are LINKED into one process when the person flips between them at
    least `discovery_link_switches` times in quick succession (e.g. copying figures
    from an Excel file into Tally).
 4. Each linked group is an INSTANCE. Instances with the same generalised
    signature (dates/numbers ignored) share a PROCESS TYPE with an auto name.
 5. An administrator can reassign an instance to a named process. That becomes a
    RULE for its contexts and is applied on every later run.

KNOWN LIMITS (be honest): one document used for two different jobs cannot be
separated from titles alone (screen-text terms will be used for that later); Tally
and Excellon window titles have not been inspected yet, so they are grouped at
application level for now; frequent flipping between two unrelated windows can link
them wrongly - the reason text shows the evidence so it can be corrected.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
import time
from dataclasses import dataclass, field

from .audit import log_action
from .config import Config
from .privacy import BROWSER_PROCESSES

TRANSIENT_PROCESSES = frozenset({
    "searchhost.exe", "searchapp.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe",
    "textinputhost.exe", "lockapp.exe", "dwm.exe", "pythonw.exe", "applicationframehost.exe",
    # Windows system programs - never a business process
    "csrss.exe", "winlogon.exe", "logonui.exe", "consent.exe", "sihost.exe", "fontdrvhost.exe",
    "runtimebroker.exe", "searchindexer.exe", "widgets.exe", "ctfmon.exe", "taskhostw.exe",
    "securityhealthsystray.exe", "smartscreen.exe", "systemsettingsbroker.exe", "dllhost.exe"})
TRANSIENT_EXPLORER_TITLES = frozenset({"", "task switching", "task view", "search", "start",
                                       "program manager", "system tray overflow window."})
DISPLAY = {"excel.exe": "Excel", "winword.exe": "Word", "powerpnt.exe": "PowerPoint",
           "tally.exe": "Tally", "tallyprime.exe": "Tally", "chrome.exe": "Chrome",
           "msedge.exe": "Edge", "firefox.exe": "Firefox", "code.exe": "VS Code",
           "notepad.exe": "Notepad", "acrord32.exe": "Acrobat", "outlook.exe": "Outlook"}
_OFFICE_TAIL = re.compile(r"\s*[-–—]\s*(excel|word|powerpoint)\s*$", re.I)
_OFFICE_FLAGS = re.compile(
    r"(\s*[-–—]\s*(protected view|compatibility mode|saved|read-only|repaired|safe mode))"
    r"|(\s*\[(read-only|compatibility mode|group)\])", re.I)
_MONTHS = ("january|february|march|april|june|july|august|september|october|november|december|"
           "jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec")
_MONTH_RE = re.compile(rf"(?<![a-z])({_MONTHS})(?![a-z])", re.I)


# --------------------------------------------------------------------- context keys
@dataclass(frozen=True)
class Context:
    key: str
    label: str
    level: str           # 'document' | 'web' | 'app'


def is_transient(app: str, title: str) -> bool:
    a = (app or "").lower()
    if a in TRANSIENT_PROCESSES:
        return True
    return a == "explorer.exe" and (title or "").strip().lower() in TRANSIENT_EXPLORER_TITLES


def display_name(app: str) -> str:
    a = (app or "").lower()
    return DISPLAY.get(a) or (a[:-4] if a.endswith(".exe") else a).title() or "Unknown"


def context_of(app: str, title: str, domain: str | None) -> Context:
    a = (app or "").lower()
    disp = display_name(a)
    if a in BROWSER_PROCESSES:
        if domain:
            return Context(f"web:{domain}", f"Web: {domain}", "web")
        return Context("web:unknown", "Web: (site not identified)", "web")
    t = (title or "").strip()
    if a == "explorer.exe":            # every folder is the same activity: browsing files
        return Context("app:explorer.exe", "File Explorer", "app")
    if a in ("excel.exe", "winword.exe", "powerpnt.exe"):
        doc = _OFFICE_TAIL.sub("", t)
        doc = _OFFICE_FLAGS.sub("", doc).strip()
        if doc and doc.lower() not in ("excel", "word", "powerpoint"):
            return Context(f"{a[:-4]}:{doc.lower()}", f"{disp}: {doc}", "document")
        return Context(f"app:{a}", disp, "app")
    parts = re.split(r"\s[-–—]\s", t)
    if len(parts) >= 2 and a.endswith(".exe") and a[:-4][:5] in parts[-1].lower():
        doc = " - ".join(parts[:-1]).strip()
        if doc:
            return Context(f"{a[:-4]}:{doc.lower()}", f"{disp}: {doc}", "document")
    return Context(f"app:{a}", disp, "app")


def normalise_key(key: str) -> str:
    """Ignore dates and numbers so 'sales 27-nov.xlsx' and 'sales 28-nov.xlsx' match."""
    k = _MONTH_RE.sub("<m>", key.lower())
    k = re.sub(r"\d+", "#", k)
    k = re.sub(r"(#|<m>)([^a-z<#]{0,2}(#|<m>))+", "#", k)
    return k


def generalise_label(label: str) -> str:
    g = _MONTH_RE.sub("", label)
    g = re.sub(r"\d+", "", g)
    g = re.sub(r"[\s_\-./]+(?=\.[A-Za-z0-9]{1,5}$)", "", g)
    g = re.sub(r"\s{2,}", " ", g).strip(" -_./")
    return g if len(g) >= 3 else label


# ------------------------------------------------------------------ pure discovery
@dataclass
class Instance:
    seg_ids: list[int]
    contexts: dict[str, Context]
    start: float
    end: float
    active: float
    interrupted: float
    interruptions: int
    switches: int
    link_evidence: list[str] = field(default_factory=list)

    def confidence(self) -> float:
        score = 0.5
        if all(c.level != "app" for c in self.contexts.values()):
            score += 0.2
        if len(self.seg_ids) >= 3:
            score += 0.1
        if self.active >= 120:
            score += 0.1
        return min(0.95, round(score, 2))

    def reason(self) -> str:
        labels = ", ".join(c.label for c in list(self.contexts.values())[:3])
        n = len(self.seg_ids)
        parts = [f"{n} segment{'s' if n != 1 else ''} in {labels}",
                 f"{int(self.active // 60)} min {int(self.active % 60)} s active"]
        if self.interruptions:
            parts.append(f"resumed after {self.interruptions} interruption(s) "
                         f"({int(self.interrupted // 60)} min elsewhere)")
        parts.extend(self.link_evidence)
        return "; ".join(parts)


def _dur(s: dict) -> float:
    return max(0.0, s["end_ts"] - s["start_ts"])


def discover(segments: list[dict], resume_gap_sec: float, link_switches: int,
             quick_gap_sec: float = 60.0) -> list[Instance]:
    """segments: dicts with id,start_ts,end_ts,app_name,window_title,url_domain,excluded."""
    segs = sorted((s for s in segments if not s["excluded"]
                   and not is_transient(s["app_name"], s["window_title"])),
                  key=lambda s: s["start_ts"])
    ctx = {s["id"]: context_of(s["app_name"], s["window_title"], s.get("url_domain")) for s in segs}

    # 1-2. runs per context
    run_of: dict[int, int] = {}
    runs: list[list[dict]] = []
    last_run_for: dict[str, int] = {}
    for s in segs:
        k = ctx[s["id"]].key
        ri = last_run_for.get(k)
        if ri is None or s["start_ts"] - runs[ri][-1]["end_ts"] > resume_gap_sec:
            runs.append([])
            ri = last_run_for[k] = len(runs) - 1
        runs[ri].append(s)
        run_of[s["id"]] = ri

    # 3. link runs that are flipped between quickly and repeatedly
    parent = list(range(len(runs)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    flips: dict[tuple[int, int], int] = {}
    for a, b in zip(segs, segs[1:]):
        ra, rb = run_of[a["id"]], run_of[b["id"]]
        if ra != rb and b["start_ts"] - a["end_ts"] <= quick_gap_sec:
            pair = (min(ra, rb), max(ra, rb))
            flips[pair] = flips.get(pair, 0) + 1
    for (ra, rb), n in flips.items():
        if n >= link_switches:
            parent[find(ra)] = find(rb)

    groups: dict[int, list[int]] = {}
    for ri in range(len(runs)):
        groups.setdefault(find(ri), []).append(ri)

    # 4. instances
    all_ids = {s["id"] for s in segs}
    out: list[Instance] = []
    for run_ids in groups.values():
        members = sorted((s for ri in run_ids for s in runs[ri]), key=lambda s: s["start_ts"])
        ids = {s["id"] for s in members}
        start, end = members[0]["start_ts"], max(s["end_ts"] for s in members)
        foreign = [s for s in segs if s["id"] not in ids and start <= s["start_ts"] < end]
        # an interruption = a continuous stretch of foreign segments between member segments
        interruptions, prev_foreign = 0, False
        for s in segs:
            if not start <= s["start_ts"] < end:
                continue
            is_f = s["id"] not in ids
            if is_f and not prev_foreign:
                interruptions += 1
            prev_foreign = is_f
        contexts: dict[str, Context] = {}
        for s in members:
            contexts.setdefault(ctx[s["id"]].key, ctx[s["id"]])
        evidence = []
        for (ra, rb), n in flips.items():
            if n >= link_switches and ra in run_ids and rb in run_ids:
                la, lb = ctx[runs[ra][0]["id"]].label, ctx[runs[rb][0]["id"]].label
                if la != lb:
                    evidence.append(f"linked {la} <-> {lb} ({n} quick switches)")
        switches = sum(1 for a, b in zip(members, members[1:])
                       if ctx[a["id"]].key != ctx[b["id"]].key)
        out.append(Instance([s["id"] for s in members], contexts, start, end,
                            sum(_dur(s) for s in members), sum(_dur(s) for s in foreign),
                            interruptions, switches, evidence))
    assert {i for inst in out for i in inst.seg_ids} == all_ids
    return sorted(out, key=lambda i: i.start)


# ------------------------------------------------------------------ persistence
def _signature(inst: Instance) -> str:
    return "|".join(sorted({normalise_key(k) for k in inst.contexts}))


def _type_name(inst: Instance) -> str:
    labels = []
    for c in inst.contexts.values():
        g = generalise_label(c.label)
        if g not in labels:
            labels.append(g)
    return " + ".join(labels[:3]) + (" + ..." if len(labels) > 3 else "")


def _get_or_create_type(conn: sqlite3.Connection, inst: Instance) -> tuple[int, str]:
    sig = _signature(inst)
    # a rule set by an administrator wins (use the context with the most time)
    keys = list(inst.contexts)
    marks = ",".join("?" * len(keys))
    rule = conn.execute(
        f"SELECT r.process_type_id FROM process_rules r WHERE r.context_key IN ({marks}) "
        "ORDER BY r.created_at DESC LIMIT 1", keys).fetchone()
    if rule:
        return rule["process_type_id"], "rule"
    row = conn.execute("SELECT id FROM process_types WHERE signature=? AND source='auto'",
                       (sig,)).fetchone()
    if row:
        return row["id"], "auto"
    name, n = _type_name(inst), 1
    while conn.execute("SELECT 1 FROM process_types WHERE name=?", (name,)).fetchone():
        n += 1
        name = f"{_type_name(inst)} ({n})"
    cur = conn.execute("INSERT INTO process_types(name, signature, source, created_at) "
                       "VALUES (?,?,'auto',?)", (name, sig, time.time()))
    return int(cur.lastrowid), "auto"


def _rule_type_id(conn: sqlite3.Connection, inst: Instance) -> int | None:
    keys = list(inst.contexts)
    marks = ",".join("?" * len(keys))
    row = conn.execute(f"SELECT process_type_id FROM process_rules WHERE context_key IN ({marks}) "
                       "ORDER BY created_at DESC LIMIT 1", keys).fetchone()
    return row["process_type_id"] if row else None


def _store_screen_runs(conn, cfg, user, day, inst, sub, seg_map, live, cache) -> int:
    """Insert the screen-based runs that replace one coarse run."""
    from . import screens
    members = [seg_map[i] for i in inst.seg_ids]
    n = 0
    for sr in sub:
        clipped = [(s, min(sr.end, s["end_ts"]) - max(sr.start, s["start_ts"])) for s in members]
        clipped = [(s, d) for s, d in clipped if d > 0]
        if not clipped:
            continue
        active = sum(d for _, d in clipped)
        ids = {s["id"] for s, _ in clipped}
        foreign = sum(max(0.0, min(sr.end, s["end_ts"]) - max(sr.start, s["start_ts"]))
                      for s in live if s["id"] not in {m["id"] for m in members}
                      and s["start_ts"] < sr.end and s["end_ts"] > sr.start)
        ctxs = {}
        for s, _ in clipped:
            c = context_of(s["app_name"], s["window_title"], s.get("url_domain"))
            ctxs.setdefault(c.key, c)
        ordered = sorted((s for s, _ in clipped), key=lambda s: s["start_ts"])
        switches = sum(1 for x, y in zip(ordered, ordered[1:])
                       if context_of(x["app_name"], x["window_title"], x.get("url_domain")).key
                       != context_of(y["app_name"], y["window_title"], y.get("url_domain")).key)
        status = conn.execute("SELECT status, name FROM process_types WHERE id=?", (sr.type_id,)).fetchone()
        confirmed = status["status"] == "confirmed"
        words = screens.top_terms(sr.states[0].app, cache.centroid(sr.type_id), 4)
        samples = sum(s.n for s in sr.states)
        conf = 1.0 if confirmed else round(min(0.95, 0.45 + 0.5 * sr.sim) * min(1.0, 0.5 + samples / 8), 2)
        if sr.fresh and not confirmed:
            conf = min(conf, 0.6)
        reason = (f"Screen-based: grouped by on-screen words ({', '.join(words)}); {samples} sample(s)"
                  + (f"; match {sr.sim:.2f} to the group" if not sr.fresh else "; starts a new group")
                  + ("; group confirmed by an administrator" if confirmed else ""))
        states = json.dumps([{"s": round(st.start - sr.start, 1), "d": round(max(0.0, st.end - st.start), 1),
                              "w": screens.top_terms(st.app, screens._unit(st.weighted(cache.stats.weights(st.app))), 3)}
                             for st in sr.states])
        cur = conn.execute(
            "INSERT INTO process_instances(username, day, process_type_id, start_ts, end_ts, active_sec,"
            " interrupted_sec, switches, contexts, confidence, reason, label_source, terms, states)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (user, day.isoformat(), sr.type_id, sr.start, sr.end, active, foreign, switches,
             json.dumps(list(ctxs)), conf, reason, "rule" if confirmed else "auto", sr.terms_json(), states))
        iid = int(cur.lastrowid)
        conn.executemany("INSERT INTO process_instance_segments(segment_id, instance_id, weight) VALUES (?,?,?)",
                         [(s["id"], iid, min(1.0, d / max(1e-9, s["end_ts"] - s["start_ts"])))
                          for s, d in clipped])
        n += 1
    return n


def run_discovery(conn: sqlite3.Connection, cfg: Config, day: dt.date,
                  username: str | None = None) -> dict:
    """(Re)build the process instances for one day. Safe to run repeatedly."""
    from . import screens
    from .viewer.queries import day_bounds
    a, b = day_bounds(day)
    all_samples = screens.load_samples(conn, a - cfg.perf_benchmark_days * 86400.0, b)
    sstats = screens.Stats.build(all_samples)
    users = [username] if username else [r["username"] for r in conn.execute(
        "SELECT DISTINCT se.username FROM app_segments s JOIN sessions se ON se.id=s.session_id "
        "WHERE s.start_ts >= ? AND s.start_ts < ?", (a, b))]
    stats = {"users": 0, "instances": 0, "segments": 0, "excluded_sec": 0.0, "transient_sec": 0.0}
    for user in users:
        rows = conn.execute(
            "SELECT s.id, s.start_ts, s.end_ts, s.app_name, s.window_title, s.url_domain, s.excluded "
            "FROM app_segments s JOIN sessions se ON se.id=s.session_id "
            "WHERE s.start_ts >= ? AND s.start_ts < ? AND se.username = ? COLLATE NOCASE",
            (a, b, user)).fetchall()
        segs = [dict(r) for r in rows]
        conn.execute("DELETE FROM process_instances WHERE day=? AND username=? COLLATE NOCASE",
                     (day.isoformat(), user))
        stats["users"] += 1
        stats["excluded_sec"] += sum(_dur(s) for s in segs if s["excluded"])
        stats["transient_sec"] += sum(_dur(s) for s in segs if not s["excluded"]
                                      and is_transient(s["app_name"], s["window_title"]))
        seg_map = {s["id"]: s for s in segs}
        live = [s for s in segs if not s["excluded"] and not is_transient(s["app_name"], s["window_title"])]
        cache = screens.GroupCache(conn, sstats)
        states = screens.build_states([x for x in all_samples if x.user == user.lower() and a <= x.ts < b],
                                      sstats, cfg)
        for inst in discover(segs, cfg.discovery_resume_gap_min * 60, cfg.discovery_link_switches):
            sub = None
            if _rule_type_id(conn, inst) is None:
                sub = screens.refine(inst, seg_map, states, cfg, cache, sstats)
            if sub:
                made = _store_screen_runs(conn, cfg, user, day, inst, sub, seg_map, live, cache)
                stats["instances"] += made
                stats["segments"] += len(inst.seg_ids)
                stats["screen_runs"] = stats.get("screen_runs", 0) + made
                continue
            type_id, source = _get_or_create_type(conn, inst)
            conf = 1.0 if source == "rule" else inst.confidence()
            reason = inst.reason() + ("; process assigned by an administrator rule"
                                      if source == "rule" else "")
            cur = conn.execute(
                "INSERT INTO process_instances(username, day, process_type_id, start_ts, end_ts,"
                " active_sec, interrupted_sec, switches, contexts, confidence, reason, label_source)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (user, day.isoformat(), type_id, inst.start, inst.end, inst.active,
                 inst.interrupted, inst.switches, json.dumps(list(inst.contexts)), conf, reason,
                 source))
            iid = int(cur.lastrowid)
            conn.executemany("INSERT INTO process_instance_segments(segment_id, instance_id) "
                             "VALUES (?,?)", [(sid, iid) for sid in inst.seg_ids])
            stats["instances"] += 1
            stats["segments"] += len(inst.seg_ids)
    screens.drop_empty_groups(conn)
    screens.rename_auto_groups(conn, sstats)
    screens.snapshot_profiles(conn)
    conn.commit()
    return stats


def reassign_instance(conn: sqlite3.Connection, cfg: Config, instance_id: int,
                      process_name: str, actor: str) -> dict:
    """Administrator correction: 'these documents/sites belong to THIS process'."""
    name = " ".join(process_name.split())
    if not 2 <= len(name) <= 120:
        raise ValueError("Process name must be 2 to 120 characters.")
    inst = conn.execute("SELECT * FROM process_instances WHERE id=?", (instance_id,)).fetchone()
    if inst is None:
        raise ValueError(f"No process instance with id {instance_id}.")
    row = conn.execute("SELECT id FROM process_types WHERE name=?", (name,)).fetchone()
    if row:
        type_id = row["id"]
    else:
        type_id = int(conn.execute(
            "INSERT INTO process_types(name, signature, source, created_at) VALUES (?,NULL,'admin',?)",
            (name, time.time())).lastrowid)
    contexts = json.loads(inst["contexts"])
    now = time.time()
    for key in contexts:
        conn.execute(
            "INSERT INTO process_rules(context_key, process_type_id, created_by, created_at) "
            "VALUES (?,?,?,?) ON CONFLICT(context_key) DO UPDATE SET "
            "process_type_id=excluded.process_type_id, created_by=excluded.created_by, "
            "created_at=excluded.created_at", (key, type_id, actor, now))
    conn.commit()
    log_action(conn, actor, "process_reassigned",
               {"instance": instance_id, "to": name, "contexts": contexts})
    return run_discovery(conn, cfg, dt.date.fromisoformat(inst["day"]), inst["username"])


def list_instances(conn: sqlite3.Connection, day: dt.date, user: str | None = None,
                   min_sec: float = 0) -> list[sqlite3.Row]:
    sql = ("SELECT i.*, t.name AS process_name, t.status AS process_status FROM process_instances i "
           "JOIN process_types t ON t.id=i.process_type_id WHERE i.day=? AND i.active_sec >= ? "
           "AND t.status <> 'ignored'")
    params: list = [day.isoformat(), min_sec]
    if user:
        sql += " AND i.username = ? COLLATE NOCASE"
        params.append(user)
    return conn.execute(sql + " ORDER BY i.start_ts", params).fetchall()


def list_process_types(conn: sqlite3.Connection) -> list[str]:
    return [r["name"] for r in conn.execute("SELECT name FROM process_types ORDER BY name")]
