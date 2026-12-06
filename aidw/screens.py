"""Generic, automatic recognition of work INSIDE a program (Stage 6b).

Problem: one program can hold many processes (a voucher screen vs a sales screen) while its
window title never changes. Solution used here, with no program-specific rules:

  1. The recorder stores, every few seconds, a bag of CAPTION WORDS of the visible screen
     (tab names, labels, buttons from UI Automation; plus the OCR words of screenshots).
  2. Words that appear on almost every screen of that program (menus, boilerplate) get no
     weight; rare words (typed data, names) are dropped. What is left identifies the SCREEN.
  3. Consecutive samples that look alike form a STATE; brief navigation states are absorbed
     into the screen they lead to; consecutive states of the same kind form a RUN.
  4. Each state is matched to a learned GROUP (same program, similar words) or starts a new
     one. Groups are named from their most telling words. An administrator confirms, renames,
     merges or ignores a group ONCE and that applies to every past and future run.

Everything here is explainable: a run's reason lists the words it was grouped by, and every
group shows its words. Limits (also in the README): back-to-back entries on the SAME screen
form one long run unless there is a pause or a screen change; programs that expose no
captions rely on OCR words, which are noisier.
"""
from __future__ import annotations

import json
import math
import sqlite3
import time
from collections import Counter
from dataclasses import dataclass, field

from .config import Config
from .discovery import context_of, display_name, is_transient
from .privacy import ocr_terms

TOP_NAME_TERMS = 3
MIN_APP_SAMPLES = 4          # below this a program has too little data to tell screens apart
DOMINANT_APP_SHARE = 0.70    # a coarse run is split by screen only if one program dominates it


# ------------------------------------------------------------------ small vector helpers
def _cos(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    dot = sum(v * b.get(k, 0.0) for k, v in a.items())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def _unit(v: dict[str, float]) -> dict[str, float]:
    n = math.sqrt(sum(x * x for x in v.values()))
    return {k: x / n for k, x in v.items()} if n else {}


# ------------------------------------------------------------------------------ samples
@dataclass
class Sample:
    ts: float
    user: str
    seg_id: int | None
    app: str
    terms: frozenset[str]


def _row_terms(text: str | None) -> set[str]:
    return set((text or "").split())


def load_samples(conn: sqlite3.Connection, a: float, b: float) -> list[Sample]:
    """Every screen sample (caption words and screenshot OCR words, plus window-title words)
    between two timestamps, for all employees (statistics need the whole picture)."""
    out: list[Sample] = []
    for r in conn.execute(
            "SELECT x.ts, lower(se.username) u, x.segment_id sid, s.app_name app, s.window_title title, x.terms "
            "FROM screen_samples x JOIN sessions se ON se.id = x.session_id "
            "LEFT JOIN app_segments s ON s.id = x.segment_id WHERE x.ts >= ? AND x.ts < ?", (a, b)):
        if r["app"]:
            out.append(Sample(r["ts"], r["u"], r["sid"], r["app"].lower(),
                              frozenset(_row_terms(r["terms"]) | set(ocr_terms(r["title"])))))
    for r in conn.execute(
            "SELECT sh.ts, lower(se.username) u, e.segment_id sid, s.app_name app, s.window_title title, sh.ocr_terms terms "
            "FROM screenshots sh JOIN sessions se ON se.id = sh.session_id "
            "JOIN events e ON e.id = sh.event_id JOIN app_segments s ON s.id = e.segment_id "
            "WHERE sh.ts >= ? AND sh.ts < ? AND s.excluded = 0", (a, b)):
        out.append(Sample(r["ts"], r["u"], r["sid"], r["app"].lower(),
                          frozenset(_row_terms(r["terms"]) | set(ocr_terms(r["title"])))))
    out.sort(key=lambda s: (s.user, s.ts))
    return out


@dataclass
class Stats:
    """Per program: how many samples, and in how many each word appears."""
    n: Counter = field(default_factory=Counter)
    df: dict[str, Counter] = field(default_factory=dict)
    _w: dict[str, dict[str, float]] = field(default_factory=dict, repr=False)

    @classmethod
    def build(cls, samples: list[Sample]) -> "Stats":
        st = cls()
        for s in samples:
            st.n[s.app] += 1
            c = st.df.setdefault(s.app, Counter())
            c.update(s.terms)
        return st

    @classmethod
    def from_db(cls, conn: sqlite3.Connection, days: int = 90) -> "Stats":
        """Statistics over the most recent `days` of recorded screen samples."""
        row = conn.execute("SELECT MAX(m) m FROM (SELECT MAX(ts) m FROM screen_samples "
                           "UNION ALL SELECT MAX(ts) FROM screenshots)").fetchone()
        end = (row["m"] or time.time()) + 1
        return cls.build(load_samples(conn, end - days * 86400.0, end))

    def weights(self, app: str) -> dict[str, float]:
        """Word -> weight for one program. 0 for words on (nearly) every screen, none for
        words seen too rarely (typed data, names)."""
        cached = self._w.get(app)
        if cached is not None:
            return cached
        n = self.n.get(app, 0)
        out: dict[str, float] = {}
        if n >= MIN_APP_SAMPLES:
            min_df = 2 if n < 60 else max(2, int(0.01 * n))
            for t, d in self.df.get(app, {}).items():
                if d >= min_df and d < n:
                    out[t] = math.log(n / d)
        self._w[app] = out        # Stats is not changed after it is built, so this is safe
        return out


# --------------------------------------------------------------------------- state building
@dataclass
class State:
    app: str
    start: float
    last: float
    vec: Counter = field(default_factory=Counter)      # summed weights
    counts: Counter = field(default_factory=Counter)   # word -> samples containing it
    n: int = 0
    seg_ids: set[int] = field(default_factory=set)
    end: float = 0.0
    kind: int | None = None
    sim: float = 0.0
    fresh: bool = False

    def add(self, s: Sample, w: dict[str, float]) -> None:
        self.last = s.ts
        self.n += 1
        if s.seg_id is not None:
            self.seg_ids.add(s.seg_id)
        for t in s.terms:
            if t in w:
                self.vec[t] += w[t]
                self.counts[t] += 1

    def weighted(self, w: dict[str, float]) -> dict[str, float]:
        return {t: w[t] * c / self.n for t, c in self.counts.items() if t in w} if self.n else {}


def build_states(samples: list[Sample], stats: Stats, cfg: Config) -> list[State]:
    """Group consecutive, similar samples of one employee into states (screens)."""
    states: list[State] = []
    cap = min(float(cfg.screens_run_gap_sec), max(2.0 * cfg.screen_sample_sec, 45.0))
    cur: State | None = None
    for s in samples:
        w = stats.weights(s.app)
        sv = {t: w[t] for t in s.terms if t in w}
        if not sv:
            continue                                # nothing distinctive: no evidence of a change
        new = (cur is None or cur.app != s.app or s.ts - cur.last > cfg.screens_run_gap_sec
               or _cos(sv, dict(cur.vec)) < cfg.screens_state_sim)
        if new:
            cur = State(s.app, s.ts, s.ts)
            states.append(cur)
        cur.add(s, w)
    for i, st in enumerate(states):
        nxt = states[i + 1].start if i + 1 < len(states) else None
        st.end = min(nxt, st.last + cap) if nxt is not None else st.last + cap
        if nxt is not None and nxt - st.last > cfg.screens_run_gap_sec:
            st.end = st.last + cap
    return states


# ------------------------------------------------------------------------- learned groups
class GroupCache:
    """The learned groups (process types that came from screens) of one program, with
    their word profiles rebuilt from stored runs and administrator 'teach' examples."""

    def __init__(self, conn: sqlite3.Connection, stats: Stats) -> None:
        self.conn, self.stats = conn, stats
        self.profiles: dict[int, tuple[str, list[dict[str, float]]]] = {}   # type -> (app, unit vectors)
        self.apps: dict[int, str] = {}
        rows = conn.execute(
            "SELECT i.process_type_id tid, t.app app, i.terms FROM process_instances i "
            "JOIN process_types t ON t.id = i.process_type_id WHERE i.terms IS NOT NULL AND t.app IS NOT NULL")
        live: set[int] = set()
        for r in rows:
            live.add(r["tid"])
            self._add(r["tid"], r["app"], json.loads(r["terms"]))
        for r in conn.execute("SELECT process_type_id tid, app, terms FROM process_type_seeds"):
            self._add(r["tid"], r["app"], json.loads(r["terms"]))
        for r in conn.execute("SELECT id, app, profile FROM process_types WHERE app IS NOT NULL"):
            self.apps[r["id"]] = r["app"]
            self.profiles.setdefault(r["id"], (r["app"], []))
            if r["id"] not in live and r["profile"]:      # no live runs (day being rebuilt): use the snapshot
                self._add(r["id"], r["app"], json.loads(r["profile"]))

    def _vec(self, app: str, packed: dict) -> dict[str, float]:
        w = self.stats.weights(app)
        n = packed.get("n") or 1
        return _unit({t: w[t] * c / n for t, c in packed.get("c", {}).items() if t in w})

    def _add(self, tid: int, app: str, packed: dict) -> None:
        v = self._vec(app, packed)
        if v:
            self.profiles.setdefault(tid, (app, []))[1].append(v)

    def centroid(self, tid: int) -> dict[str, float]:
        acc: Counter = Counter()
        for v in self.profiles.get(tid, ("", []))[1]:
            acc.update(v)
        return _unit(dict(acc))

    def best(self, app: str, vec: dict[str, float]) -> tuple[int | None, float]:
        best_id, best_sim = None, 0.0
        for tid, (a, vs) in self.profiles.items():
            if a != app or not vs:
                continue
            # a group can have several looks (after a merge or a taught example): compare with its
            # average AND with its most recent individual examples, and take the closest
            sim = max([_cos(vec, self.centroid(tid))] + [_cos(vec, v) for v in vs[-40:]])
            if sim > best_sim:
                best_id, best_sim = tid, sim
        return best_id, best_sim

    def create(self, app: str, packed: dict) -> int:
        n = 1
        while True:
            name = f"New screen group {n} ({display_name(app)})"
            if not self.conn.execute("SELECT 1 FROM process_types WHERE name=?", (name,)).fetchone():
                break
            n += 1
        tid = int(self.conn.execute(
            "INSERT INTO process_types(name, signature, source, created_at, status, app) "
            "VALUES (?,NULL,'auto',?, 'auto', ?)", (name, time.time(), app)).lastrowid)
        self.profiles[tid] = (app, [])
        self.apps[tid] = app
        self._add(tid, app, packed)
        return tid

    def learn(self, tid: int, app: str, packed: dict) -> None:
        self._add(tid, app, packed)


def pack(state_counts: Counter, n: int) -> dict:
    return {"n": n, "c": dict(state_counts)}


def top_terms(app: str, centroid: dict[str, float], k: int = TOP_NAME_TERMS) -> list[str]:
    return [t for t, _ in sorted(centroid.items(), key=lambda kv: (-kv[1], kv[0]))[:k]]


# ------------------------------------------------------------------------------- refining
@dataclass
class SubRun:
    type_id: int
    start: float
    end: float
    states: list[State]
    counts: Counter
    n: int
    sim: float
    fresh: bool

    def terms_json(self) -> str:
        return json.dumps(pack(self.counts, self.n))


def refine(inst, segs: dict[int, dict], user_states: list[State], cfg: Config, cache: GroupCache,
           stats: Stats) -> list[SubRun] | None:
    """Split one coarse run by on-screen content. Returns None to keep the coarse run
    (several programs mixed, too little screen data, or nothing distinctive)."""
    states = [s for s in user_states if s.seg_ids & set(inst.seg_ids)
              and inst.start - 1 <= s.start <= inst.end + 1]
    if not states:
        return None
    by_app = Counter()
    for s in states:
        by_app[s.app] += s.n
    app, top = by_app.most_common(1)[0]
    if top / sum(by_app.values()) < DOMINANT_APP_SHARE or sum(by_app.values()) < cfg.screens_min_samples:
        return None
    states = [s for s in states if s.app == app]
    if is_transient(app, ""):
        return None
    w = stats.weights(app)
    if not w:
        return None

    # a state counts as 'navigation' (a step on the way) if it is very brief
    for i, s in enumerate(states):
        s.fresh = False
    long_idx = [i for i, s in enumerate(states) if s.end - s.start >= cfg.screens_nav_max_sec]
    if not long_idx:
        return None
    # substantive states: match a learned group; start a NEW group only from a state that lasted
    # long enough to be trusted (a short, unmatched state joins its neighbour instead)
    has_big = any(states[i].end - states[i].start >= cfg.screens_new_group_sec for i in long_idx)
    for i in long_idx:
        s = states[i]
        dwell = s.end - s.start
        tid, sim = cache.best(app, _unit(s.weighted(w)))
        if tid is not None and sim >= cfg.screens_match_sim:
            s.kind, s.sim, s.fresh = tid, sim, False
            cache.learn(tid, app, pack(s.counts, s.n))
        elif dwell >= cfg.screens_new_group_sec or not has_big:
            s.kind = cache.create(app, pack(s.counts, s.n))
            s.sim, s.fresh = 0.0, True
    # brief states join the screen they lead to (or the previous one at the end)
    for i, s in enumerate(states):
        if s.kind is None:
            nxt = next((states[j] for j in range(i + 1, len(states)) if states[j].kind is not None
                        and states[j].start - s.end <= cfg.screens_run_gap_sec), None)
            prv = next((states[j] for j in range(i - 1, -1, -1) if states[j].kind is not None
                        and s.start - states[j].end <= cfg.screens_run_gap_sec), None)
            pick = nxt or prv
            if pick is not None:
                s.kind, s.sim = pick.kind, pick.sim
    states = [s for s in states if s.kind is not None]
    if not states:
        return None

    # runs: consecutive states of the same kind (and no long pause between them)
    groups: list[list[State]] = []
    for s in states:
        if groups and groups[-1][-1].kind == s.kind and s.start - groups[-1][-1].end <= cfg.screens_run_gap_sec:
            groups[-1].append(s)
        else:
            groups.append([s])
    out: list[SubRun] = []
    for i, g in enumerate(groups):
        start = inst.start if i == 0 else g[0].start
        end = inst.end if i == len(groups) - 1 else groups[i + 1][0].start
        counts, n = Counter(), 0
        for s in g:
            counts.update(s.counts)
            n += s.n
        sims = [s.sim for s in g if not s.fresh]
        out.append(SubRun(g[0].kind, start, end, g, counts, n,
                          sum(sims) / len(sims) if sims else 0.0, all(s.fresh for s in g)))
    return out


# ------------------------------------------------------------------------------ naming
def title_case(words: list[str]) -> str:
    return " ".join(w.capitalize() for w in words)


def rename_auto_groups(conn: sqlite3.Connection, stats: Stats) -> None:
    """Give unconfirmed screen groups a name made of their most telling words. Confirmed,
    ignored and administrator-named groups are never renamed."""
    cache = GroupCache(conn, stats)
    rows = conn.execute("SELECT id, name, app FROM process_types WHERE app IS NOT NULL AND status='auto' "
                        "AND source='auto'").fetchall()
    for r in rows:
        words = top_terms(r["app"], cache.centroid(r["id"]))
        if not words:
            continue
        base = f"{display_name(r['app'])}: {title_case(words)}"
        name, n = base, 1
        while True:
            clash = conn.execute("SELECT id FROM process_types WHERE name=?", (name,)).fetchone()
            if clash is None or clash["id"] == r["id"]:
                break
            n += 1
            name = f"{base} ({n})"
        if name != r["name"]:
            conn.execute("UPDATE process_types SET name=? WHERE id=?", (name, r["id"]))


def snapshot_profiles(conn: sqlite3.Connection) -> None:
    """Remember each group's word profile so it keeps its identity (and its documents) when a
    day is rebuilt and the group momentarily has no runs."""
    agg: dict[int, tuple[int, Counter]] = {}
    for r in conn.execute("SELECT process_type_id tid, terms FROM process_instances WHERE terms IS NOT NULL "
                          "UNION ALL SELECT process_type_id, terms FROM process_type_seeds"):
        d = json.loads(r["terms"])
        n, c = agg.setdefault(r["tid"], (0, Counter()))
        c.update(d.get("c", {}))
        agg[r["tid"]] = (n + (d.get("n") or 0), c)
    for tid, (n, c) in agg.items():
        conn.execute("UPDATE process_types SET profile=? WHERE id=?", (json.dumps(pack(c, n)), tid))


def drop_empty_groups(conn: sqlite3.Connection) -> None:
    conn.execute(
        "DELETE FROM process_types WHERE app IS NOT NULL AND status='auto' AND source='auto' "
        "AND id NOT IN (SELECT process_type_id FROM process_instances) "
        "AND id NOT IN (SELECT process_type_id FROM process_type_seeds) "
        "AND id NOT IN (SELECT process_type_id FROM process_rules) "
        "AND id NOT IN (SELECT process_type_id FROM process_docs)")


# ----------------------------------------------------------------- review by group
def list_groups(conn: sqlite3.Connection, stats: Stats | None = None, min_sec: float = 0) -> list[dict]:
    """Every screen group with how much evidence it has - the page an administrator reviews."""
    stats = stats or Stats.from_db(conn)
    cache = GroupCache(conn, stats)
    out = []
    for t in conn.execute("SELECT * FROM process_types WHERE app IS NOT NULL ORDER BY name"):
        r = conn.execute("SELECT COUNT(*) n, COUNT(DISTINCT lower(username)) u, COALESCE(SUM(active_sec),0) s, "
                         "COALESCE(AVG(confidence),0) c FROM process_instances WHERE process_type_id=? "
                         "AND active_sec >= ?", (t["id"], min_sec)).fetchone()
        if r["n"] == 0 and t["status"] == "auto":
            continue
        cen = cache.centroid(t["id"])
        out.append({"id": t["id"], "name": t["name"], "app": display_name(t["app"]), "status": t["status"],
                    "runs": r["n"], "employees": r["u"], "total_sec": r["s"], "avg_confidence": r["c"],
                    "words": top_terms(t["app"], cen, 8)})
    return out


def _get_group(conn: sqlite3.Connection, gid: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM process_types WHERE id=?", (gid,)).fetchone()
    if row is None:
        raise ValueError(f"No process group with number {gid}.")
    return row


def confirm_group(conn: sqlite3.Connection, gid: int, actor: str, name: str | None = None) -> None:
    from .audit import log_action
    g = _get_group(conn, gid)
    if name is not None:
        name = " ".join(name.split())
        if not 2 <= len(name) <= 120:
            raise ValueError("Process name must be 2 to 120 characters.")
        clash = conn.execute("SELECT id FROM process_types WHERE name=? COLLATE NOCASE AND id<>?",
                             (name, gid)).fetchone()
        if clash:
            raise ValueError(f"A process called '{name}' already exists (number {clash['id']}). "
                             f"Use merge to combine them.")
        conn.execute("UPDATE process_types SET name=? WHERE id=?", (name, gid))
    conn.execute("UPDATE process_types SET status='confirmed' WHERE id=?", (gid,))
    conn.commit()
    log_action(conn, actor, "group_confirmed", {"id": gid, "was": g["name"], "name": name or g["name"]})


def ignore_group(conn: sqlite3.Connection, gid: int, actor: str, ignore: bool = True) -> None:
    from .audit import log_action
    g = _get_group(conn, gid)
    conn.execute("UPDATE process_types SET status=? WHERE id=?", ("ignored" if ignore else "confirmed", gid))
    conn.commit()
    log_action(conn, actor, "group_ignored" if ignore else "group_unignored", {"id": gid, "name": g["name"]})


def merge_groups(conn: sqlite3.Connection, source: int, target: int, actor: str) -> None:
    """Make `source` part of `target`: its runs, examples and rules move over."""
    from .audit import log_action
    if source == target:
        raise ValueError("Choose two different groups.")
    s, t = _get_group(conn, source), _get_group(conn, target)
    if s["profile"] and s["app"]:     # keep what the merged group looked like, even when its runs are rebuilt
        conn.execute("INSERT INTO process_type_seeds(process_type_id, app, terms, created_by, created_at) "
                     "VALUES (?,?,?,?,?)", (target, s["app"], s["profile"], actor, time.time()))
    conn.execute("UPDATE process_instances SET process_type_id=? WHERE process_type_id=?", (target, source))
    conn.execute("UPDATE process_type_seeds SET process_type_id=? WHERE process_type_id=?", (target, source))
    conn.execute("UPDATE process_rules SET process_type_id=? WHERE process_type_id=?", (target, source))
    conn.execute("UPDATE quality_records SET process_type_id=? WHERE process_type_id=?", (target, source))
    if t["app"] is None and s["app"] is not None:
        conn.execute("UPDATE process_types SET app=? WHERE id=?", (s["app"], target))
    conn.execute("DELETE FROM process_types WHERE id=?", (source,))
    if t["status"] == "auto":
        conn.execute("UPDATE process_types SET status='confirmed' WHERE id=?", (target,))
    conn.commit()
    log_action(conn, actor, "groups_merged", {"from": s["name"], "into": t["name"]})


def teach_instance(conn: sqlite3.Connection, instance_id: int, name: str, actor: str) -> int:
    """Administrator: 'this run belongs to THIS process'. The run's screen words become an
    example of that process, so it and all similar runs (past and future) are grouped there."""
    from .audit import log_action
    name = " ".join(name.split())
    if not 2 <= len(name) <= 120:
        raise ValueError("Process name must be 2 to 120 characters.")
    inst = conn.execute("SELECT * FROM process_instances WHERE id=?", (instance_id,)).fetchone()
    if inst is None:
        raise ValueError(f"No process instance with id {instance_id}.")
    if not inst["terms"]:
        raise ValueError("This run was grouped by program and document (no screen words were recorded), "
                         "so it can only be corrected with the usual rule-based correction.")
    app = conn.execute("SELECT app FROM process_types WHERE id=?", (inst["process_type_id"],)).fetchone()["app"]
    row = conn.execute("SELECT id FROM process_types WHERE name=? COLLATE NOCASE", (name,)).fetchone()
    if row:
        tid = row["id"]
        conn.execute("UPDATE process_types SET app=COALESCE(app, ?) WHERE id=?", (app, tid))
    else:
        tid = int(conn.execute(
            "INSERT INTO process_types(name, signature, source, created_at, status, app) "
            "VALUES (?,NULL,'admin',?, 'confirmed', ?)", (name, time.time(), app)).lastrowid)
    conn.execute("INSERT INTO process_type_seeds(process_type_id, app, terms, created_by, created_at) "
                 "VALUES (?,?,?,?,?)", (tid, app, inst["terms"], actor, time.time()))
    conn.execute("UPDATE process_instances SET process_type_id=?, label_source='rule', confidence=1.0 WHERE id=?",
                 (tid, instance_id))
    conn.commit()
    log_action(conn, actor, "run_taught", {"instance": instance_id, "to": name})
    return tid


# ------------------------------------------------------------------------- diagnosis
def diagnose(conn: sqlite3.Connection, cfg: Config) -> dict:
    """Plain facts about WHY groups do or do not exist - shown when the groups list is empty."""
    caps = conn.execute("SELECT COUNT(*) c FROM screen_samples").fetchone()["c"]
    shots = conn.execute("SELECT COUNT(*) c FROM screenshots WHERE ocr_terms IS NOT NULL AND ocr_terms <> ''"
                         ).fetchone()["c"]
    all_shots = conn.execute("SELECT COUNT(*) c FROM screenshots").fetchone()["c"]
    stats = Stats.from_db(conn, cfg.perf_benchmark_days)
    programs = []
    for app, n in sorted(stats.n.items(), key=lambda kv: -kv[1]):
        w = stats.weights(app)
        programs.append({"program": display_name(app), "samples": n, "usable": n >= MIN_APP_SAMPLES and bool(w),
                         "distinctive_words": len(w)})
    runs = conn.execute("SELECT COUNT(*) c FROM process_instances").fetchone()["c"]
    screen_runs = conn.execute("SELECT COUNT(*) c FROM process_instances WHERE terms IS NOT NULL").fetchone()["c"]
    groups = conn.execute("SELECT COUNT(*) c FROM process_types WHERE app IS NOT NULL").fetchone()["c"]
    notes: list[str] = []
    if caps == 0 and shots == 0:
        notes.append("No screen words have been recorded yet. Captions need the new recorder (reinstall, then "
                     "work for a few minutes); screenshot words need OCR to be working (run.bat selftest).")
    if all_shots and not shots:
        notes.append(f"{all_shots} screenshot(s) exist but none has stored words. OCR may be off "
                     "(ocr_enabled / store_ocr_terms in config.json) or failing.")
    if not runs:
        notes.append("Nothing has been grouped yet: click 'Analyse all days' (or run.bat discover --all).")
    elif not screen_runs and any(p["usable"] for p in programs):
        notes.append("Runs exist but none was split by screen. A run is split only when one program has at least "
                     f"{int(DOMINANT_APP_SHARE * 100)}% of its samples and at least {cfg.screens_min_samples} "
                     "distinctive samples, and the screens last long enough. Try 'Analyse all days' again.")
    if programs and not any(p["usable"] for p in programs):
        notes.append(f"No program has {MIN_APP_SAMPLES}+ samples with distinctive words yet - work longer in one "
                     "program (several different screens), then analyse again.")
    return {"caption_samples": caps, "screenshot_word_samples": shots, "screenshots": all_shots,
            "programs": programs[:12], "runs": runs, "screen_runs": screen_runs, "groups": groups, "notes": notes}


def diagnosis_text(d: dict) -> str:
    L = [f"Screen words recorded: {d['caption_samples']} caption sample(s) and {d['screenshot_word_samples']} "
         f"screenshot(s) with words (of {d['screenshots']} screenshots).",
         f"Runs: {d['runs']} total, {d['screen_runs']} split by screen; groups: {d['groups']}."]
    for p in d["programs"]:
        L.append(f"  {p['program']}: {p['samples']} samples, {p['distinctive_words']} distinctive words"
                 + ("" if p["usable"] else "  (too little to tell screens apart)"))
    L += [f"* {n}" for n in d["notes"]]
    return "\n".join(L)
