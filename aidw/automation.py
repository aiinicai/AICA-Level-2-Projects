"""Automation engine (Stage 7b): administrator-defined workflows, run safely.

WHAT THIS IS NOT: it does not replay recordings. The recorder never stores which keys were
pressed (privacy), so a workflow is DEFINED by an administrator in a small plain-text script:
which screen to expect, what to click, which field to fill from which column of a data file.
A draft can be pre-built from what was observed for a recognised process.

SAFETY RULES (enforced by the runner, independent of the screen driver; all tested)
  * A workflow runs live only if an administrator APPROVED its exact current version.
    Any edit makes it a draft again. New workflows are dry-run first (no screen is touched).
  * It acts only in the one named program. If another window is in front, or the screen is
    private/excluded or looks like banking/password/card content, it STOPS.
  * It never fills password/PIN/OTP/card fields, and refuses to be defined that way.
  * Risky clicks (save, post, submit, pay, delete, send, confirm...) need a human 'yes' - for
    each row, or once for the whole run when the administrator chooses that explicitly.
  * Any failure stops the whole run (it never guesses or skips). A stop key
    (default Ctrl+Alt+Q), a row limit and a time limit always apply.
  * Every run is logged. The log records WHAT was done (labels, counts), never typed values.
  * No credentials are stored. It runs as the signed-in user, in a visible session.
"""
from __future__ import annotations

import csv
import hashlib
import re
import sqlite3
import statistics
import sys
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

from . import privacy
from .audit import log_action
from .config import Config

SENSITIVE_LABEL = re.compile(
    r"\b(pass(word|code|phrase)?|pin|otp|cvv|cvc|card( number)?|secret|token|aadhaar|ssn|security code)\b", re.I)
IRREVERSIBLE_LABEL = re.compile(
    r"\b(save|post|submit|send|pay|payment|confirm|delete|remove|approve|accept|finish|finali[sz]e|commit|issue|"
    r"authori[sz]e|transfer|ok)\b", re.I)
ALLOWED_KEYS = {"enter", "tab", "shift+tab", "esc", "down", "up", "left", "right", "ctrl+s"}
MATCH_SHARE = 0.7                    # share of expected words that must be on screen
MAX_WAIT_SEC = 60


# ---------------------------------------------------------------------------- script
@dataclass
class Step:
    kind: str                                   # expect | click | fill | press | wait | approve | todo
    label: str = ""
    value: str = ""
    words: tuple[str, ...] = ()
    seconds: float = 0.0
    key: str = ""
    message: str = ""
    irreversible: bool = False

    def describe(self) -> str:
        if self.kind == "expect":
            return f"expect screen: {' '.join(self.words)}" + (f" within {self.seconds:g}s" if self.seconds else "")
        if self.kind == "click":
            return f'click "{self.label}"' + (" irreversible" if self.irreversible else "")
        if self.kind == "fill":
            return f'fill "{self.label}" with {self.value}'
        if self.kind == "press":
            return f"press {self.key}" + (" irreversible" if self.irreversible else "")
        if self.kind == "wait":
            return f"wait {self.seconds:g}s"
        if self.kind == "approve":
            return f'approve "{self.message}"'
        return f"todo: {self.message}"


_Q = r'"([^"]{1,80})"'
_RX = [
    ("expect", re.compile(r"^expect screen\s*:\s*(.+?)(?:\s+within\s+(\d+)\s*s)?$", re.I)),
    ("click", re.compile(rf"^click\s+{_Q}(\s+irreversible)?$", re.I)),
    ("fill", re.compile(rf"^fill\s+{_Q}\s+with\s+(.+)$", re.I)),
    ("press", re.compile(r"^press\s+([A-Za-z+]+?)(\s+irreversible)?$", re.I)),
    ("wait", re.compile(r"^wait\s+(\d+(?:\.\d+)?)\s*s$", re.I)),
    ("approve", re.compile(rf"^approve\s+{_Q}$", re.I)),
    ("todo", re.compile(r"^todo\s*:\s*(.+)$", re.I)),
]
_TEMPLATE = re.compile(r"\{([^{}]+)\}")


def parse_script(text: str) -> tuple[list[Step], list[str]]:
    steps: list[Step] = []
    errors: list[str] = []
    for no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        for kind, rx in _RX:
            m = rx.match(line)
            if not m:
                continue
            g = m.groups()
            if kind == "expect":
                words = tuple(w for w in re.findall(r"[A-Za-z]{3,}", g[0].lower()))
                if not words:
                    errors.append(f"Line {no}: 'expect screen' needs at least one word of 3+ letters.")
                    break
                steps.append(Step("expect", words=words, seconds=float(g[1]) if g[1] else 0.0))
            elif kind == "click":
                steps.append(Step("click", label=g[0], irreversible=bool(g[1]) or bool(IRREVERSIBLE_LABEL.search(g[0]))))
            elif kind == "fill":
                steps.append(Step("fill", label=g[0], value=g[1].strip()))
            elif kind == "press":
                key = g[0].lower()
                if key not in ALLOWED_KEYS:
                    errors.append(f"Line {no}: key '{g[0]}' is not allowed. Allowed: {', '.join(sorted(ALLOWED_KEYS))}.")
                    break
                steps.append(Step("press", key=key, irreversible=bool(g[1]) or key == "ctrl+s"))
            elif kind == "wait":
                secs = float(g[0])
                if secs > 30:
                    errors.append(f"Line {no}: wait at most 30 seconds.")
                    break
                steps.append(Step("wait", seconds=secs))
            elif kind == "approve":
                steps.append(Step("approve", message=g[0]))
            else:
                steps.append(Step("todo", message=g[0]))
            break
        else:
            errors.append(f"Line {no}: not understood: {line[:60]!r}")
    return steps, errors


def format_script(steps: list[Step]) -> str:
    return "\n".join(s.describe() for s in steps) + "\n"


def columns_used(steps: list[Step]) -> set[str]:
    return {c.strip() for s in steps if s.kind == "fill" for c in _TEMPLATE.findall(s.value)}


def render(template: str, row: dict[str, str] | None) -> str:
    def sub(m: re.Match) -> str:
        if row is None or m.group(1).strip() not in row:
            raise KeyError(m.group(1).strip())
        return str(row[m.group(1).strip()])
    return _TEMPLATE.sub(sub, template)


# ------------------------------------------------------------------------------ data
def load_rows(path: str | None, max_rows: int) -> tuple[list[str], list[dict[str, str]]]:
    """Read the data file (CSV or Excel). Refuses files larger than the row limit instead of cutting them."""
    if not path:
        return [], []
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"Data file not found: {path}")
    ext = p.suffix.lower()
    if ext == ".csv":
        with p.open(newline="", encoding="utf-8-sig") as f:
            rd = csv.DictReader(f)
            cols = [c.strip() for c in (rd.fieldnames or [])]
            rows = [{k.strip(): (v or "").strip() for k, v in r.items() if k} for r in rd]
    elif ext in (".xlsx", ".xlsm"):
        try:
            import openpyxl
        except ImportError as exc:
            raise ValueError("Reading Excel files needs 'openpyxl' (run install.bat again) - or save as CSV.") from exc
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        it = wb.worksheets[0].iter_rows(values_only=True)
        head = next(it, None) or ()
        cols = [str(c).strip() for c in head if c is not None]
        rows = [{c: ("" if v is None else str(v).strip()) for c, v in zip(cols, r)} for r in it
                if any(v not in (None, "") for v in r)]
        wb.close()
    else:
        raise ValueError("Data file must be .csv or .xlsx")
    if len(rows) > max_rows:
        raise ValueError(f"The data file has {len(rows)} rows but this workflow's limit is {max_rows}. Raise the "
                         "limit on purpose, or split the file.")
    return cols, rows


# ------------------------------------------------------------------------- validation
@dataclass
class Problem:
    level: str            # error | warning
    text: str


def validate(wf: dict, steps: list[Step], parse_errors: list[str], columns: list[str] | None) -> list[Problem]:
    out = [Problem("error", e) for e in parse_errors]
    if not (wf.get("app") or "").strip():
        out.append(Problem("error", "The program (for example tally.exe) is not set."))
    if not steps:
        out.append(Problem("error", "The script has no steps."))
    for i, s in enumerate(steps, 1):
        if s.kind == "todo":
            out.append(Problem("error", f"Step {i} is still a TODO: {s.message}"))
        if s.kind in ("fill", "click") and SENSITIVE_LABEL.search(s.label):
            out.append(Problem("error", f"Step {i}: '{s.label}' looks like a password/PIN/card field. "
                                        "Automation never touches those."))
        if s.kind == "fill" and not s.value:
            out.append(Problem("error", f"Step {i}: nothing to fill in."))
    if steps and steps[0].kind != "expect":
        out.append(Problem("warning", "Start with 'expect screen: ...' so the run stops if the wrong screen is open."))
    if columns is not None:
        for c in sorted(columns_used(steps) - set(columns)):
            out.append(Problem("error", f"The data file has no column '{c}'."))
    elif columns_used(steps) and not wf.get("data_path"):
        out.append(Problem("error", "The script uses {columns} but no data file is set."))
    if any(s.irreversible for s in steps):
        out.append(Problem("warning", "This workflow has risky steps (save/post/submit...). Each will ask for a "
                                      "human 'yes' when run."))
    return out


# --------------------------------------------------------------------------- storage
def _hash(wf: dict) -> str:
    raw = "|".join(str(wf.get(k) or "") for k in ("app", "script", "data_path", "max_rows", "version"))
    return hashlib.sha256(raw.encode()).hexdigest()


def get_workflow(conn: sqlite3.Connection, ref: int | str) -> dict:
    row = (conn.execute("SELECT * FROM workflows WHERE id=?", (ref,)) if isinstance(ref, int)
           else conn.execute("SELECT * FROM workflows WHERE name=? COLLATE NOCASE", (ref,))).fetchone()
    if row is None:
        raise ValueError(f"No workflow '{ref}'.")
    return dict(row)


def list_workflows(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM workflows ORDER BY name")]


def create_workflow(conn, name: str, app: str, script: str, actor: str, *, description: str = "",
                    process_type_id: int | None = None, data_path: str | None = None,
                    max_rows: int = 200) -> int:
    name = " ".join(name.split())
    if not 2 <= len(name) <= 80:
        raise ValueError("Workflow name must be 2 to 80 characters.")
    if conn.execute("SELECT 1 FROM workflows WHERE name=? COLLATE NOCASE", (name,)).fetchone():
        raise ValueError(f"A workflow called '{name}' already exists.")
    cur = conn.execute(
        "INSERT INTO workflows(name, description, process_type_id, app, script, data_path, max_rows, created_by,"
        " created_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (name, description.strip()[:300], process_type_id, app.strip().lower(), script, data_path or None,
         max_rows, actor, time.time()))
    conn.commit()
    log_action(conn, actor, "workflow_created", {"name": name, "app": app})
    return int(cur.lastrowid)


def update_workflow(conn, ref: int | str, actor: str, *, script: str | None = None, app: str | None = None,
                    data_path: str | None = None, max_rows: int | None = None) -> None:
    wf = get_workflow(conn, ref)
    new = dict(wf)
    if script is not None:
        new["script"] = script
    if app is not None:
        new["app"] = app.strip().lower()
    if data_path is not None:
        new["data_path"] = data_path or None
    if max_rows is not None:
        new["max_rows"] = max_rows
    if all(new[k] == wf[k] for k in ("script", "app", "data_path", "max_rows")):
        return
    conn.execute("UPDATE workflows SET script=?, app=?, data_path=?, max_rows=?, version=version+1, "
                 "status='draft', approved_by=NULL, approved_at=NULL, approved_hash=NULL, updated_by=?, "
                 "updated_at=? WHERE id=?",
                 (new["script"], new["app"], new["data_path"], new["max_rows"], actor, time.time(), wf["id"]))
    conn.commit()
    log_action(conn, actor, "workflow_edited", {"name": wf["name"], "version": wf["version"] + 1})


def _check(wf: dict, override: str | None = None) -> tuple[list[Step], list[Problem], list[str] | None, list[dict]]:
    steps, perr = parse_script(wf["script"])
    cols, rows = None, []
    source = override or wf.get("data_path")
    if source:
        try:
            cols, rows = load_rows(source, wf["max_rows"])
        except ValueError as exc:
            return steps, validate(wf, steps, perr, None) + [Problem("error", str(exc))], None, []
    return steps, validate(wf, steps, perr, cols), cols, rows


def check_workflow(conn, ref: int | str) -> list[Problem]:
    return _check(get_workflow(conn, ref))[1]


def approve_workflow(conn, ref: int | str, actor: str) -> None:
    wf = get_workflow(conn, ref)
    errs = [p for p in _check(wf)[1] if p.level == "error"]
    if errs:
        raise ValueError("Cannot approve - fix these first:\n  " + "\n  ".join(p.text for p in errs))
    if not conn.execute("SELECT 1 FROM workflow_runs WHERE workflow_id=? AND version=? AND mode='dry' "
                        "AND status='completed'", (wf["id"], wf["version"])).fetchone():
        raise ValueError("Run a dry run of this version first (workflow dryrun NAME), and read its plan.")
    conn.execute("UPDATE workflows SET status='approved', approved_by=?, approved_at=?, approved_hash=? WHERE id=?",
                 (actor, time.time(), _hash(wf), wf["id"]))
    conn.commit()
    log_action(conn, actor, "workflow_approved", {"name": wf["name"], "version": wf["version"]})


def disable_workflow(conn, ref: int | str, actor: str) -> None:
    wf = get_workflow(conn, ref)
    conn.execute("UPDATE workflows SET status='disabled' WHERE id=?", (wf["id"],))
    conn.commit()
    log_action(conn, actor, "workflow_disabled", {"name": wf["name"]})


@dataclass
class Learned:
    steps: list[tuple[str, str]]          # ("field"|"click", caption) in the usual order
    runs_total: int
    runs_with_actions: int
    agreement: float                      # 0-1: how often runs followed this order
    support: dict[str, float]             # caption -> share of runs containing it


def learn_steps(conn: sqlite3.Connection, cfg: Config, type_id: int) -> Learned:
    """Learn the usual order of steps of a process from what was observed: the captions of
    fields entered and buttons clicked in each recognised run. A step counts only if it
    appears in at least learn_min_share of the runs (so one-off data like names drops out)."""
    runs = conn.execute("SELECT i.id, i.start_ts, i.end_ts, i.username FROM process_instances i "
                        "WHERE i.process_type_id=?", (type_id,)).fetchall()
    seqs: list[list[tuple[str, str]]] = []
    for r in runs:
        rows = conn.execute(
            "SELECT a.kind, a.label FROM ui_actions a JOIN sessions s ON s.id=a.session_id "
            "WHERE s.username=? AND a.ts>=? AND a.ts<=? ORDER BY a.ts, a.id", (r["username"], r["start_ts"], r["end_ts"]))
        seen, seq = set(), []
        for k, label in rows:
            if (k, label) not in seen and not SENSITIVE_LABEL.search(label):
                seen.add((k, label))
                seq.append((k, label))
        if seq:
            seqs.append(seq)
    if len(seqs) < cfg.learn_min_runs:
        return Learned([], len(runs), len(seqs), 0.0, {})
    count = Counter(t for seq in seqs for t in seq)
    keep = [t for t, n in count.items() if n / len(seqs) >= cfg.learn_min_share]
    rank = {t: statistics.mean(seq.index(t) / max(len(seq) - 1, 1) for seq in seqs if t in seq) for t in keep}
    keep.sort(key=lambda t: (rank[t], t))
    agree = total = 0
    for seq in seqs:
        pos = {t: i for i, t in enumerate(seq)}
        present = [t for t in keep if t in pos]
        for i in range(len(present)):
            for j in range(i + 1, len(present)):
                total += 1
                agree += pos[present[i]] < pos[present[j]]
    return Learned(keep, len(runs), len(seqs), agree / total if total else 1.0,
                   {f"{k}:{l}": count[(k, l)] / len(seqs) for k, l in keep})


def draft_script(conn: sqlite3.Connection, type_id: int, cfg: Config | None = None) -> tuple[str, str]:
    """A starting script for a recognised process, built from what was observed: the program,
    the screen words, and (when enough runs were seen) the usual fields and buttons in order.
    Fields use a column of the same name in your data file. Review before approving."""
    cfg = cfg or Config()
    t = conn.execute("SELECT * FROM process_types WHERE id=?", (type_id,)).fetchone()
    if t is None:
        raise ValueError(f"No process with number {type_id}.")
    runs = conn.execute("SELECT id, active_sec FROM process_instances WHERE process_type_id=?", (type_id,)).fetchall()
    apps = Counter(r["a"].lower() for r in conn.execute(
        "SELECT s.app_name a FROM process_instance_segments l JOIN process_instances i ON i.id=l.instance_id "
        "JOIN app_segments s ON s.id=l.segment_id WHERE i.process_type_id=?", (type_id,)))
    app = (t["app"] or (apps.most_common(1)[0][0] if apps else "")).lower()
    words: list[str] = []
    if t["app"]:
        from . import screens
        grp = next((g for g in screens.list_groups(conn) if g["id"] == type_id), None)
        words = grp["words"][:6] if grp else []
    learned = learn_steps(conn, cfg, type_id)
    lines = [f"# Draft for '{t['name']}' built from {len(runs)} observed run(s)"
             + (f", typically {statistics.median(r['active_sec'] for r in runs):.0f}s each" if runs else "")]
    if words:
        lines.append(f"expect screen: {' '.join(words)}")
    if learned.steps:
        lines.append(f"# Learned steps: seen in {learned.runs_with_actions} run(s); order agreed in "
                     f"{learned.agreement:.0%} of comparisons. Check the order and the data columns.")
        for kind, label in learned.steps:
            lines.append(f'fill "{label}" with {{{label}}}' if kind == "field" else f'click "{label}"')
    else:
        lines.append(f"# Not enough observed fields/buttons yet ({learned.runs_with_actions} run(s) with steps; "
                     f"need {cfg.learn_min_runs}). Programs that hide control names cannot be learned.")
        lines += ['todo: add fill "Field name" with {Column} for each field to enter',
                  'todo: add click "Button name" for the step that moves on (save/post steps ask for approval)']
    return "\n".join(lines) + "\n", app


# ------------------------------------------------------------------------------ run
class Driver(Protocol):
    def foreground(self) -> tuple[str, str]: ...          # (process name, window title)
    def screen_words(self) -> set[str]: ...
    def click(self, label: str) -> None: ...              # raise LookupError if not found
    def fill(self, label: str, text: str) -> None: ...    # raise LookupError if not found
    def press(self, key: str) -> None: ...
    def is_password_field(self, label: str) -> bool: ...
    def refocus(self) -> None: ...


class StopSwitch:
    def __init__(self) -> None:
        self._ev = threading.Event()
        self._listener = None

    def request(self) -> None:
        self._ev.set()

    def is_set(self) -> bool:
        return self._ev.is_set()

    def start_hotkey(self, combo: str) -> bool:
        """Global stop key (Windows/pynput). Returns False if it could not be installed."""
        try:
            from pynput import keyboard
            self._listener = keyboard.GlobalHotKeys({combo: self.request})
            self._listener.start()
            return True
        except Exception:  # noqa: BLE001
            return False

    def close(self) -> None:
        if self._listener is not None:
            self._listener.stop()


class Aborted(Exception):
    def __init__(self, status: str, message: str) -> None:
        super().__init__(message)
        self.status, self.message = status, message


@dataclass
class RunResult:
    run_id: int
    status: str
    rows_total: int
    rows_done: int
    message: str
    report: dict = field(default_factory=dict)


def dry_run(conn, cfg: Config, ref: int | str, actor: str) -> RunResult:
    """Explain what a live run WOULD do. Touches no screen. Needed before approval."""
    wf = get_workflow(conn, ref)
    steps, problems, cols, rows = _check(wf)
    errors = [p for p in problems if p.level == "error"]
    run_id = int(conn.execute(
        "INSERT INTO workflow_runs(workflow_id, version, mode, started_by, started_at, rows_total) "
        "VALUES (?,?,?,?,?,?)", (wf["id"], wf["version"], "dry", actor, time.time(), len(rows) or 1)).lastrowid)
    n_rows = len(rows) if wf.get("data_path") else 1
    risky = sum(1 for s in steps if s.irreversible)
    preview = []
    if not errors:
        for r in (rows[:3] if rows else [None]):
            preview.append([_describe_with(s, r) for s in steps])
    est = n_rows * len(steps) * (cfg.automation_step_delay_sec + 0.3)
    report = {"workflow": wf["name"], "version": wf["version"], "app": wf["app"], "rows": n_rows,
              "steps_per_row": len(steps), "risky_steps_per_row": risky, "approvals_needed":
              risky * n_rows, "estimated_seconds": est, "problems": [(p.level, p.text) for p in problems],
              "preview_first_rows": preview, "columns": cols or []}
    status = "failed" if errors else "completed"
    msg = "; ".join(p.text for p in errors) if errors else "dry run complete - no screen was touched"
    for i, s in enumerate(steps, 1):
        conn.execute("INSERT INTO workflow_log(run_id, ts, row_no, step_no, action, result, detail) VALUES (?,?,?,?,?,?,?)",
                     (run_id, time.time(), None, i, s.kind, "planned", s.describe()[:200]))
    conn.execute("UPDATE workflow_runs SET ended_at=?, status=?, message=?, rows_done=0 WHERE id=?",
                 (time.time(), status, msg[:500], run_id))
    conn.commit()
    log_action(conn, actor, "workflow_dry_run", {"name": wf["name"], "status": status, "rows": n_rows})
    return RunResult(run_id, status, n_rows, 0, msg, report)


def _describe_with(step: Step, row: dict | None) -> str:
    if step.kind == "fill":
        try:
            return f'fill "{step.label}" with "{render(step.value, row)}"'
        except KeyError:
            return step.describe()
    return step.describe()


class Runner:
    def __init__(self, conn: sqlite3.Connection, cfg: Config, driver: Driver, approver: Callable[[str], bool],
                 stop: StopSwitch | None = None, *, actor: str = "system", sleep=time.sleep, clock=time.monotonic,
                 unattended: bool = False, standing_ok: bool = False) -> None:
        self.unattended, self.standing_ok = unattended, standing_ok
        self.conn, self.cfg, self.driver, self.approver = conn, cfg, driver, approver
        self.stop, self.actor, self.sleep, self.clock = stop or StopSwitch(), actor, sleep, clock
        self._run_id = 0
        self._deadline = 0.0
        self._app = ""
        self._batch_ok = False

    # -- logging never contains typed values
    def _log(self, row: int | None, step: int | None, action: str, result: str, detail: str = "") -> None:
        self.conn.execute("INSERT INTO workflow_log(run_id, ts, row_no, step_no, action, result, detail) "
                          "VALUES (?,?,?,?,?,?,?)", (self._run_id, time.time(), row, step, action, result, detail[:200]))

    def _guard(self, row: int | None, step_no: int | None) -> None:
        if self.stop.is_set():
            raise Aborted("stopped", "Stopped by the stop key.")
        if self.clock() > self._deadline:
            raise Aborted("stopped", f"Time limit of {self.cfg.automation_max_minutes} minutes reached.")
        proc, title = self.driver.foreground()
        if proc.lower() != self._app:
            self.driver.refocus()
            proc, title = self.driver.foreground()
            if proc.lower() != self._app:
                raise Aborted("failed", f"Unexpected window in front ({proc or 'unknown'}), expected {self._app}.")
        if privacy.is_excluded(proc, title, self.cfg):
            raise Aborted("failed", "A private/excluded window is in front - stopped without touching it.")
        if privacy.ocr_is_sensitive(" ".join(sorted(self.driver.screen_words()))):
            raise Aborted("failed", "The screen looks like banking/password/card content - stopped.")

    def _confirm(self, text: str, row: int | None, step_no: int | None) -> None:
        if not self.approver(text):
            self._log(row, step_no, "approve", "declined", text)
            raise Aborted("declined", "A person declined the approval - stopped.")
        self._log(row, step_no, "approve", "approved", text)

    def _do(self, step: Step, no: int, row_no: int | None, row: dict | None) -> None:
        d = self.driver
        if step.kind == "expect":
            need = set(step.words)
            end = self.clock() + (step.seconds or self.cfg.automation_step_timeout_sec)
            while True:
                have = d.screen_words()
                if len(need & {w.lower() for w in have}) / len(need) >= MATCH_SHARE:
                    break
                if self.clock() > end:
                    raise Aborted("failed", f"Step {no}: the expected screen did not appear ({' '.join(step.words)}).")
                self.sleep(0.5)
                self._guard(row_no, no)
            self._log(row_no, no, "expect", "ok", " ".join(step.words))
        elif step.kind == "click":
            if step.irreversible and not self._batch_ok:
                self._confirm(f'About to click "{step.label}" (row {row_no or 1}). Continue?', row_no, no)
            try:
                d.click(step.label)
            except LookupError:
                raise Aborted("failed", f'Step {no}: button "{step.label}" was not found.') from None
            self._log(row_no, no, "click", "ok", step.label)
        elif step.kind == "fill":
            if d.is_password_field(step.label):
                raise Aborted("failed", f'Step {no}: "{step.label}" is a password field - never filled.')
            try:
                text = render(step.value, row)
            except KeyError as exc:
                raise Aborted("failed", f"Step {no}: no data for column {exc}.") from None
            try:
                d.fill(step.label, text)
            except LookupError:
                raise Aborted("failed", f'Step {no}: field "{step.label}" was not found.') from None
            self._log(row_no, no, "fill", "ok", f'{step.label}: {len(text)} character(s)')      # never the value
        elif step.kind == "press":
            if step.irreversible and not self._batch_ok:
                self._confirm(f"About to press {step.key} (row {row_no or 1}). Continue?", row_no, no)
            d.press(step.key)
            self._log(row_no, no, "press", "ok", step.key)
        elif step.kind == "wait":
            self.sleep(min(step.seconds, MAX_WAIT_SEC))
            self._log(row_no, no, "wait", "ok", f"{step.seconds:g}s")
        elif step.kind == "approve":
            if self.unattended:
                raise Aborted("declined", f"Step {no} needs a person to approve it, so an unattended run stops here.")
            self._confirm(step.message, row_no, no)

    def run(self, ref: int | str, *, approve_all: bool = False, data_override: str | None = None,
            trigger: str = "manual") -> RunResult:
        wf = get_workflow(self.conn, ref)
        steps, problems, cols, rows = _check(wf, data_override)
        errors = [p.text for p in problems if p.level == "error"]
        has_data = bool(data_override or wf.get("data_path"))
        run_id = int(self.conn.execute(
            "INSERT INTO workflow_runs(workflow_id, version, mode, started_by, started_at, rows_total, trigger_kind,"
            " source_file) VALUES (?,?,?,?,?,?,?,?)",
            (wf["id"], wf["version"], "live", self.actor, time.time(), len(rows) if has_data else 1, trigger,
             Path(data_override).name if data_override else None)).lastrowid)
        self._run_id = run_id
        total = len(rows) if has_data else 1
        done = 0
        status, msg = "completed", "finished"
        log_action(self.conn, self.actor, "workflow_run_started", {"name": wf["name"], "run": run_id, "rows": total})
        try:
            if wf["status"] != "approved" or wf["approved_hash"] != _hash(wf):
                raise Aborted("failed", "This workflow is not approved in its current version.")
            if errors:
                raise Aborted("failed", "; ".join(errors))
            self._app = wf["app"].lower()
            self._deadline = self.clock() + self.cfg.automation_max_minutes * 60
            risky = sum(1 for s in steps if s.irreversible)
            if self.unattended and risky:
                if not self.standing_ok:
                    raise Aborted("failed", "This workflow has risky steps and no standing approval for an unattended run.")
                self._log(None, None, "approve", "approved", f"standing approval for {risky * total} risky action(s)")
                self._batch_ok = True
            elif approve_all and risky:
                self._confirm(f"Approve ALL {risky * total} risky action(s) across {total} row(s) without asking "
                              f"again? (stop key: {self.cfg.automation_stop_hotkey})", None, None)
                self._batch_ok = True
            self._guard(None, None)
            for ri in range(total):
                row = rows[ri] if rows else None
                for si, step in enumerate(steps, 1):
                    self._guard(ri + 1, si)
                    self._do(step, si, ri + 1, row)
                    self.sleep(self.cfg.automation_step_delay_sec)
                done += 1
        except Aborted as ab:
            status, msg = ab.status, ab.message
            self._log(None, None, "run", status, msg)
        except Exception as exc:  # noqa: BLE001 - an unexpected error must stop the run, not continue
            status, msg = "failed", f"{type(exc).__name__}: {exc}"
            self._log(None, None, "run", "failed", msg)
        self.conn.execute("UPDATE workflow_runs SET ended_at=?, status=?, rows_done=?, message=? WHERE id=?",
                          (time.time(), status, done, msg[:500], run_id))
        self.conn.commit()
        log_action(self.conn, self.actor, "workflow_run_ended", {"name": wf["name"], "run": run_id,
                                                                  "status": status, "rows_done": done})
        return RunResult(run_id, status, total, done, msg)


def run_log(conn: sqlite3.Connection, run_id: int) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM workflow_log WHERE run_id=? ORDER BY id", (run_id,)).fetchall()


# ======================================================================= Stage 8
# Templates, schedules and "inbox" folders. A scheduled run uses the SAME safety rules as a manual one.
# Extra rules for unattended runs: a standing approval for the exact approved version, no 'approve' steps,
# never an automatic retry (a half-finished run could create duplicates), and the file that failed is
# moved aside for a person to look at.
_TASK_PREFIX = "AIDW-"
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def make_template(conn: sqlite3.Connection, ref: int | str, dest_dir: Path | str, actor: str = "system") -> Path:
    """An empty data file (CSV) with the column names this workflow needs - one row per job."""
    wf = get_workflow(conn, ref)
    steps, _ = parse_script(wf["script"])
    cols: list[str] = []
    for s in steps:
        for c in (x.strip() for x in _TEMPLATE.findall(s.value)) if s.kind == "fill" else []:
            if c not in cols:
                cols.append(c)
    if not cols:
        raise ValueError("This workflow has no {columns}, so it needs no data file.")
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", wf["name"]).strip("_") or "workflow"
    out = dest / f"{safe}_data.csv"
    if out.exists():
        out = dest / f"{safe}_data_{time.strftime('%Y%m%d_%H%M%S')}.csv"
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerow(cols)
    if not wf.get("data_path"):
        update_workflow(conn, wf["id"], actor, data_path=str(out))
    log_action(conn, actor, "workflow_template_created", {"name": wf["name"], "columns": len(cols)})
    return out


def get_schedule(conn: sqlite3.Connection, wf_id: int) -> dict | None:
    r = conn.execute("SELECT * FROM workflow_schedules WHERE workflow_id=?", (wf_id,)).fetchone()
    return dict(r) if r else None


def set_schedule(conn: sqlite3.Connection, ref: int | str, actor: str, kind: str, *, at_time: str | None = None,
                 every_min: int | None = None, inbox_dir: str | None = None, unattended: bool = False,
                 grant_standing: bool = False) -> dict:
    wf = get_workflow(conn, ref)
    if wf["status"] != "approved" or wf["approved_hash"] != _hash(wf):
        raise ValueError("Only an approved workflow can be scheduled (dry run, then approve).")
    steps, _ = parse_script(wf["script"])
    risky = any(s.irreversible for s in steps)
    if kind == "daily":
        if not at_time or not _TIME.match(at_time):
            raise ValueError("Give the time as HH:MM, for example 18:30.")
    elif kind == "interval":
        if not every_min or not 5 <= every_min <= 1440:
            raise ValueError("Repeat every 5 to 1440 minutes.")
    elif kind == "inbox":
        if not inbox_dir:
            raise ValueError("Give the folder to watch.")
        d = Path(inbox_dir)
        for sub in ("", "done", "failed"):
            (d / sub).mkdir(parents=True, exist_ok=True)
        if not every_min:
            every_min = 10
        if not 5 <= every_min <= 1440:
            raise ValueError("Check the folder every 5 to 1440 minutes.")
    else:
        raise ValueError("Kind must be daily, interval or inbox.")
    if any(s.kind == "approve" for s in steps) and unattended:
        raise ValueError("This workflow has 'approve' steps that need a person, so it cannot run unattended.")
    standing = None
    if unattended and risky:
        if not grant_standing:
            raise ValueError("This workflow has risky steps (save/post/submit...). To run it unattended you must "
                             "give a standing approval on purpose (--grant-standing).")
        standing = _hash(wf)
    name = _TASK_PREFIX + re.sub(r"[^A-Za-z0-9_-]+", "_", wf["name"]).strip("_")
    conn.execute("DELETE FROM workflow_schedules WHERE workflow_id=?", (wf["id"],))
    conn.execute("INSERT INTO workflow_schedules(workflow_id, kind, at_time, every_min, inbox_dir, unattended,"
                 " standing_hash, standing_by, standing_at, task_name, created_by, created_at) "
                 "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                 (wf["id"], kind, at_time, every_min, inbox_dir, int(unattended), standing,
                  actor if standing else None, time.time() if standing else None, name, actor, time.time()))
    conn.commit()
    log_action(conn, actor, "workflow_scheduled", {"name": wf["name"], "kind": kind, "unattended": unattended,
                                                   "standing_approval": bool(standing)})
    return get_schedule(conn, wf["id"])  # type: ignore[return-value]


def clear_schedule(conn: sqlite3.Connection, ref: int | str, actor: str) -> None:
    wf = get_workflow(conn, ref)
    conn.execute("DELETE FROM workflow_schedules WHERE workflow_id=?", (wf["id"],))
    conn.commit()
    log_action(conn, actor, "workflow_unscheduled", {"name": wf["name"]})


def schtasks_args(sched: dict, wrapper: Path | str, *, create: bool = True) -> list[str]:
    """The Windows Task Scheduler command. Runs only while the user is signed in (/IT), with
    normal rights, so the program is visible and the stop key works."""
    if not create:
        return ["schtasks", "/Delete", "/TN", sched["task_name"], "/F"]
    args = ["schtasks", "/Create", "/TN", sched["task_name"], "/TR", f'"{wrapper}"', "/IT", "/RL", "LIMITED", "/F"]
    if sched["kind"] == "daily":
        args += ["/SC", "DAILY", "/ST", sched["at_time"]]
    else:
        args += ["/SC", "MINUTE", "/MO", str(int(sched["every_min"]))]
    return args


def install_task(conn: sqlite3.Connection, ref: int | str, paths, run_bat: Path | str,
                 runner: Callable = None) -> str:
    """Create the Windows scheduled task for this workflow's schedule (Windows only)."""
    import subprocess
    wf = get_workflow(conn, ref)
    sched = get_schedule(conn, wf["id"])
    if sched is None:
        raise ValueError("Set a schedule first.")
    if runner is None and sys.platform != "win32":
        raise ValueError("Creating the Windows scheduled task works only on Windows.")
    wrap_dir = paths.workflows_dir / "schedules"
    wrap_dir.mkdir(parents=True, exist_ok=True)
    wrapper = wrap_dir / f"{sched['task_name']}.bat"
    wrapper.write_text(f'@echo off\r\ncd /d "{Path(run_bat).parent}"\r\ncall "{run_bat}" workflow scheduled "{wf["name"]}"\r\n'
                       "if errorlevel 1 pause\r\n", encoding="ascii", errors="replace")
    res = (runner or subprocess.run)(schtasks_args(sched, wrapper), capture_output=True, text=True)
    if res.returncode != 0:
        raise ValueError(f"Windows refused to create the task: {(res.stdout or '') + (res.stderr or '')}".strip())
    conn.execute("UPDATE workflow_schedules SET enabled=1 WHERE workflow_id=?", (wf["id"],))
    conn.commit()
    log_action(conn, "system", "workflow_task_installed", {"name": wf["name"], "task": sched["task_name"]})
    return sched["task_name"]


def remove_task(conn: sqlite3.Connection, ref: int | str, runner: Callable = None) -> None:
    import subprocess
    wf = get_workflow(conn, ref)
    sched = get_schedule(conn, wf["id"])
    if sched is None:
        return
    if runner is None and sys.platform != "win32":
        return
    (runner or subprocess.run)(schtasks_args(sched, "", create=False), capture_output=True, text=True)


def claim_inbox_file(folder: str | Path) -> Path | None:
    """The oldest data file waiting in the folder (ignores 'done', 'failed' and half-copied files)."""
    d = Path(folder)
    files = sorted((f for f in d.iterdir() if f.is_file() and f.suffix.lower() in (".csv", ".xlsx", ".xlsm")
                    and not f.name.startswith(("~", "."))), key=lambda f: (f.stat().st_mtime, f.name))
    return files[0] if files else None


def finish_inbox_file(path: Path, ok: bool, note: str) -> Path:
    dest_dir = path.parent / ("done" if ok else "failed")
    dest_dir.mkdir(exist_ok=True)
    dest = dest_dir / f"{time.strftime('%Y%m%d_%H%M%S')}_{path.name}"
    path.rename(dest)
    if not ok:
        dest.with_name(dest.name + ".why.txt").write_text(note + "\nNothing was retried automatically. Fix the cause, "
                                                          "remove rows already done, and put the file back.\n", encoding="utf-8")
    return dest


def run_scheduled(conn: sqlite3.Connection, cfg: Config, ref: int | str, driver: Driver, stop: StopSwitch | None = None,
                  approver: Callable[[str], bool] | None = None, *, actor: str = "scheduler",
                  sleep=time.sleep, clock=time.monotonic) -> RunResult | None:
    """Run a scheduled workflow once. Returns None when there is nothing to do (no file waiting, or already running)."""
    wf = get_workflow(conn, ref)
    sched = get_schedule(conn, wf["id"])
    if sched is None or not sched["enabled"]:
        return None
    busy = conn.execute("SELECT 1 FROM workflow_runs WHERE workflow_id=? AND mode='live' AND status='running' "
                        "AND started_at>?", (wf["id"], time.time() - (cfg.automation_max_minutes + 5) * 60)).fetchone()
    if busy:
        return None
    override, claimed = None, None
    if sched["kind"] == "inbox":
        claimed = claim_inbox_file(sched["inbox_dir"])
        if claimed is None:
            return None
        override = str(claimed)
    unattended = bool(sched["unattended"])
    standing_ok = bool(sched["standing_hash"]) and sched["standing_hash"] == _hash(wf)
    runner = Runner(conn, cfg, driver, approver or (lambda _m: False), stop, actor=actor, sleep=sleep, clock=clock,
                    unattended=unattended, standing_ok=standing_ok)
    res = runner.run(wf["id"], data_override=override, trigger=sched["kind"])
    if claimed is not None:
        finish_inbox_file(claimed, res.status == "completed", f"{res.status}: {res.message} "
                          f"({res.rows_done} of {res.rows_total} rows were done)")
    return res


def record_failed_run(conn: sqlite3.Connection, ref: int | str, trigger: str, message: str, actor: str = "scheduler") -> int:
    """A scheduled run that could not even start (program not open, screen locked...) is still recorded."""
    wf = get_workflow(conn, ref)
    now = time.time()
    rid = int(conn.execute(
        "INSERT INTO workflow_runs(workflow_id, version, mode, started_by, started_at, ended_at, status, rows_total,"
        " rows_done, message, trigger_kind) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (wf["id"], wf["version"], "live", actor, now, now, "failed", 0, 0, message[:500], trigger)).lastrowid)
    conn.commit()
    log_action(conn, actor, "workflow_run_ended", {"name": wf["name"], "run": rid, "status": "failed"})
    return rid
