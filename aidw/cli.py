"""Command line tools.   python -m aidw.cli <command>

  init       create folders, default config, database (and lock down folders on Windows)
  status     show recorder health summary
  timeline   show the application timeline for a day (default: today)
  alerts     show monitoring alerts
  purge      apply retention now
  discover   group a day's activity into business processes (--date, --user, --all)
  processes  list the discovered processes for a day
  types      list discovered processes (with run counts)
  document   write Word + PDF process documents (--all, --process NAME, --screenshots)
  selftest   Windows only: check every recorder capability on this PC
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes
import datetime as dt
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import __version__
from .audit import log_action
from .config import Config, ConfigError
from .db import init_db
from .paths import Paths
from .retention import purge

ADMINS = "*S-1-5-32-544"
USERS = "*S-1-5-32-545"
SYSTEM = "*S-1-5-18"


def is_admin() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


def _icacls(*args: str) -> None:
    result = subprocess.run(["icacls", *args], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"icacls {' '.join(args)} failed: {result.stdout} {result.stderr}")


def apply_folder_permissions(paths: Paths) -> None:
    """Admins/SYSTEM: full. Standard users: read config, write recordings/logs.

    LIMITATION (documented): the agent runs as the employee, so the employee's
    account must be able to write recordings; a determined user could therefore
    delete or alter recordings. Stage 9 hardening moves writes behind the service.
    """
    root = str(paths.root)
    _icacls(root, "/inheritance:r", "/grant", f"{ADMINS}:(OI)(CI)F", f"{SYSTEM}:(OI)(CI)F",
            f"{USERS}:(RX)")
    _icacls(str(paths.config_dir), "/grant", f"{USERS}:(OI)(CI)RX")
    for d in (paths.data_dir, paths.screenshots_dir, paths.logs_dir):
        _icacls(str(d), "/grant", f"{USERS}:(OI)(CI)M")


def cmd_init(args: argparse.Namespace) -> int:
    paths = Paths()
    paths.ensure_dirs()
    wrote = Config.write_default(paths.config_file)
    print(("Created default config: " if wrote else "Config already exists: ") + str(paths.config_file))
    Config.load(paths.config_file)  # validate
    conn = init_db(paths.db_file)
    log_action(conn, "installer", "init", {"version": __version__, "config_written": wrote})
    conn.close()
    print(f"Database ready: {paths.db_file}")
    if args.project_dir:
        info = {"project_dir": str(Path(args.project_dir).resolve()),
                "pythonw": str(Path(args.pythonw).resolve()) if args.pythonw else "",
                "version": __version__}
        paths.install_info.write_text(json.dumps(info, indent=2), encoding="utf-8")
        print(f"Wrote {paths.install_info}")
    if args.apply_acl:
        if sys.platform != "win32":
            print("Skipping folder permissions (not Windows).")
        elif not is_admin():
            print("ERROR: folder permissions need Administrator rights.", file=sys.stderr)
            return 1
        else:
            apply_folder_permissions(paths)
            print("Folder permissions applied (admins full; users limited).")
    return 0


def _fmt(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def cmd_status(_args: argparse.Namespace) -> int:
    paths = Paths()
    conn = init_db(paths.db_file)
    now = time.time()
    print(f"AI Digital Workforce {__version__}   data: {paths.root}")
    hb = conn.execute("SELECT value FROM kv WHERE key='service_heartbeat'").fetchone()
    print("Service heartbeat:", f"{now - float(hb['value']):.0f}s ago" if hb else "never seen")
    rows = conn.execute("SELECT * FROM sessions WHERE ended_at IS NULL").fetchall()
    if not rows:
        print("No recorder agent is currently running.")
    for r in rows:
        print(f"Agent running: user={r['username']} since {_fmt(r['started_at'])} "
              f"last heartbeat {now - r['last_heartbeat']:.0f}s ago")
    n_ev = conn.execute("SELECT COUNT(*) c FROM events").fetchone()["c"]
    n_sh = conn.execute("SELECT COUNT(*) c FROM screenshots").fetchone()["c"]
    n_al = conn.execute("SELECT COUNT(*) c FROM alerts WHERE acknowledged=0").fetchone()["c"]
    print(f"Events: {n_ev}   Screenshots: {n_sh}   Unacknowledged alerts: {n_al}")
    return 0


def cmd_timeline(args: argparse.Namespace) -> int:
    paths = Paths()
    conn = init_db(paths.db_file)
    day = dt.date.fromisoformat(args.date) if args.date else dt.date.today()
    start = dt.datetime.combine(day, dt.time.min).timestamp()
    end = start + 86400
    q = ("SELECT s.*, se.username FROM app_segments s JOIN sessions se ON se.id=s.session_id "
         "WHERE s.start_ts >= ? AND s.start_ts < ?")
    params: list = [start, end]
    if args.user:
        q += " AND se.username = ? COLLATE NOCASE"
        params.append(args.user)
    rows = conn.execute(q + " ORDER BY s.start_ts", params).fetchall()
    if not rows:
        print(f"No activity recorded on {day}.")
        return 0
    print(f"Timeline for {day}")
    for r in rows:
        secs = max(0, r["end_ts"] - r["start_ts"])
        print(f"{dt.datetime.fromtimestamp(r['start_ts']):%H:%M:%S}  {secs:7.0f}s  "
              f"{r['username']:<12} {r['app_name']:<22} {r['window_title'][:60]}"
              f"  (clicks {r['click_count']}, keys {r['key_count']})")
    return 0


def cmd_alerts(args: argparse.Namespace) -> int:
    conn = init_db(Paths().db_file)
    if args.ack:
        from .dashboard import acknowledge_alerts
        import getpass
        try:
            aid = None if args.ack.lower() == "all" else int(args.ack)
        except ValueError:
            print("Use  --ack all  or  --ack NUMBER", file=sys.stderr)
            return 1
        n = acknowledge_alerts(conn, f"cli:{getpass.getuser()}", aid)
        print(f"{n} alert(s) acknowledged.")
        return 0
    rows = conn.execute("SELECT * FROM alerts ORDER BY ts DESC LIMIT 50").fetchall()
    if not rows:
        print("No alerts.")
    for r in rows:
        print(f"#{r['id']:<4}{_fmt(r['ts'])}  {r['severity'].upper():<8} {r['kind']:<22} "
              f"{r['username'] or '-':<12} {r['message']}" + ("" if r["acknowledged"] else "  [open]"))
    return 0


def cmd_dashboard(args: argparse.Namespace) -> int:
    from . import dashboard
    paths = Paths()
    conn = init_db(paths.db_file)
    cfg = Config.load(paths.config_file)
    try:
        day = _parse_day(args.date)
    except ValueError:
        print("Date must look like 2026-11-27", file=sys.stderr)
        return 1
    d = dashboard.build(conn, cfg, args.period, day, db_file=paths.db_file, screenshots_dir=paths.screenshots_dir)
    print(dashboard.to_json(d) if args.json else dashboard.to_text(d))
    return 0


def cmd_purge(_args: argparse.Namespace) -> int:
    paths = Paths()
    cfg = Config.load(paths.config_file)
    conn = init_db(paths.db_file)
    print(purge(conn, cfg, paths.screenshots_dir, actor="cli"))
    return 0


def cmd_discover(args: argparse.Namespace) -> int:
    from .discovery import run_discovery
    from .viewer.queries import days_with_data
    paths = Paths()
    cfg = Config.load(paths.config_file)
    conn = init_db(paths.db_file)
    if args.all:
        days = days_with_data(conn, args.user)
    else:
        days = [dt.date.fromisoformat(args.date) if args.date else dt.date.today()]
    if not days:
        print("No recorded days found.")
        return 0
    for day in days:
        st = run_discovery(conn, cfg, day, args.user)
        print(f"{day}: {st['instances']} processes from {st['segments']} segments "
              f"({st['users']} employee(s); {st.get('screen_runs', 0)} split by screen; "
              f"excluded time {st['excluded_sec']:.0f}s ignored)")
    print("\nNext:  run.bat groups   (add --why to see what the screen data looks like)")
    return 0


def cmd_processes(args: argparse.Namespace) -> int:
    from .discovery import list_instances
    from .viewer.queries import fmt_duration
    conn = init_db(Paths().db_file)
    day = dt.date.fromisoformat(args.date) if args.date else dt.date.today()
    paths = Paths()
    rows = list_instances(conn, day, args.user, Config.load(paths.config_file).discovery_min_instance_sec)
    if not rows:
        print(f"No processes for {day}. Run:  run.bat discover --date {day}")
        return 0
    for r in rows:
        print(f"{dt.datetime.fromtimestamp(r['start_ts']):%H:%M}  {fmt_duration(r['active_sec']):>8}  "
              f"{r['username']:<10} {r['process_name'][:42]:<42} conf {r['confidence']:.2f}  "
              f"[{r['label_source']}]\n        why: {r['reason']}")
    return 0


def cmd_types(_args: argparse.Namespace) -> int:
    from .discovery import list_process_types  # noqa: F401
    from .docgen import list_types_summary
    from .viewer.queries import fmt_duration
    paths = Paths()
    rows = list_types_summary(init_db(paths.db_file), min_sec=Config.load(paths.config_file).discovery_min_instance_sec)
    if not rows:
        print("No processes yet. Run:  run.bat discover --all")
    for r in rows:
        avg = fmt_duration(r["avg_sec"]) if r["avg_sec"] else "-"
        print(f"{r['id']:>4}  {r['name'][:50]:<50} runs {r['runs']:>3}  employees {r['employees']:>2}  "
              f"avg {avg:>8}  details {r['filled']}/{r['of']}")
    return 0


def cmd_document(args: argparse.Namespace) -> int:
    from .docgen import generate, list_types_summary
    paths = Paths()
    conn = init_db(paths.db_file)
    cfg = Config.load(paths.config_file)
    min_sec = cfg.discovery_min_instance_sec
    rows = [r for r in list_types_summary(conn, min_sec=min_sec) if r["runs"] > 0]
    if args.process:
        rows = [r for r in rows if r["name"].lower() == args.process.lower() or str(r["id"]) == args.process]
        if not rows:
            print(f"No process named or numbered {args.process!r}. List them with:  run.bat types",
                  file=sys.stderr)
            return 1
    elif not args.all:
        print("Choose --all or --process NAME  (see:  run.bat types)", file=sys.stderr)
        return 1
    if not rows:
        print("No processes with observed runs. Run:  run.bat discover --all")
        return 0
    import getpass
    for r in rows:
        files = generate(conn, r["id"], paths.reports_dir, paths.screenshots_dir, min_sec=min_sec,
                         include_screenshots=args.screenshots, actor=f"cli:{getpass.getuser()}")
        for f in files:
            print(f"Written: {f}")
    return 0


def _parse_day(v: str | None) -> dt.date:
    return dt.date.fromisoformat(v) if v else dt.date.today()


def cmd_performance(args: argparse.Namespace) -> int:
    from . import performance as perf
    from .perf_report import generate_report
    import getpass
    paths = Paths()
    conn = init_db(paths.db_file)
    cfg = Config.load(paths.config_file)
    try:
        day = _parse_day(args.date)
    except ValueError:
        print("Date must look like 2026-11-27", file=sys.stderr)
        return 1
    start, end = perf.period_bounds(args.period, day)
    users = [args.user] if args.user else [
        r[0] for r in conn.execute(
            "SELECT DISTINCT username FROM process_instances WHERE day >= ? AND day <= ? ORDER BY 1",
            (start.isoformat(), end.isoformat()))]
    if not users:
        print("No process runs in that period. Run:  run.bat discover --all")
        return 0
    for u in users:
        files, a = generate_report(conn, cfg, paths.reports_dir, u, args.period, day,
                                   actor=f"cli:{getpass.getuser()}")
        print(f"{u}: {a['totals']['runs']} run(s), {len(a['processes'])} process(es)")
        for f in files:
            print(f"  Written: {f}")
    return 0


def cmd_employee(args: argparse.Namespace) -> int:
    from . import performance as perf
    import getpass
    conn = init_db(Paths().db_file)
    try:
        perf.set_profile(conn, args.user, display_name=args.name or "", role=args.role or "",
                         department=args.department or "", actor=f"cli:{getpass.getuser()}")
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"Saved profile for {args.user}.")
    return 0


def cmd_quality(args: argparse.Namespace) -> int:
    from . import performance as perf
    import getpass
    conn = init_db(Paths().db_file)
    try:
        d1, d2 = _parse_day(args.start), _parse_day(args.end)
        tid = None
        if args.process:
            row = conn.execute("SELECT id FROM process_types WHERE name = ? COLLATE NOCASE", (args.process,)).fetchone()
            if row is None:
                print(f"No process named {args.process!r}. See:  run.bat types", file=sys.stderr)
                return 1
            tid = row["id"]
        perf.add_quality_record(conn, args.user, d1, d2, args.items, args.errors, args.rework, tid,
                                args.note or "", actor=f"cli:{getpass.getuser()}")
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    print("Review record saved.")
    return 0


def cmd_contest(args: argparse.Namespace) -> int:
    from . import performance as perf
    import getpass
    conn = init_db(Paths().db_file)
    actor = f"cli:{getpass.getuser()}"
    try:
        if args.action == "list":
            rows = perf.list_contests(conn, args.user)
            for r in rows:
                print(f"#{r['id']} [{r['status']}] {r['username']} {r['period_kind']} {r['period_start']}: "
                      f"{r['subject']} - {r['comment']}")
            if not rows:
                print("No contests.")
        elif args.action == "add":
            kind = args.period
            start, _ = perf.period_bounds(kind, _parse_day(args.date))
            cid = perf.add_contest(conn, args.user, kind, start, args.subject or "", args.comment or "", actor)
            print(f"Contest #{cid} recorded.")
        else:
            perf.resolve_contest(conn, args.id, args.action, args.note or "", actor)
            print(f"Contest #{args.id} marked {args.action}.")
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    return 0


def cmd_groups(args: argparse.Namespace) -> int:
    from . import screens
    conn = init_db(Paths().db_file)
    cfg = Config.load(Paths().config_file)
    rows = screens.list_groups(conn, min_sec=cfg.discovery_min_instance_sec)
    if args.why or not rows:
        print(screens.diagnosis_text(screens.diagnose(conn, cfg)), "\n")
    if not rows:
        print("No screen groups yet. Run:  run.bat discover --all   then   run.bat groups")
        return 0
    from .viewer.queries import fmt_duration
    print(f"{'No.':<5}{'Status':<10}{'Runs':<6}{'Staff':<6}{'Time':<9}Name   [recognised by words]")
    for g in rows:
        print(f"{g['id']:<5}{g['status']:<10}{g['runs']:<6}{g['employees']:<6}{fmt_duration(g['total_sec']):<9}"
              f"{g['name']}   [{', '.join(g['words'][:6])}]")
    print("\nStatus 'auto' = named by the system and may still change. Confirm or rename with:  "
          "run.bat group confirm NUMBER --name \"Receipt Voucher\"")
    return 0


def cmd_group(args: argparse.Namespace) -> int:
    import getpass
    from . import screens
    conn = init_db(Paths().db_file)
    actor = f"cli:{getpass.getuser()}"
    try:
        if args.action == "confirm":
            screens.confirm_group(conn, args.id, actor, args.name)
        elif args.action == "ignore":
            screens.ignore_group(conn, args.id, actor, True)
        elif args.action == "unignore":
            screens.ignore_group(conn, args.id, actor, False)
        elif args.action == "merge":
            if args.into is None:
                print("Use  --into NUMBER  (the group to keep)", file=sys.stderr)
                return 1
            screens.merge_groups(conn, args.id, args.into, actor)
        elif args.action == "teach":
            if not args.name:
                print('Use  --name "Process name"', file=sys.stderr)
                return 1
            screens.teach_instance(conn, args.id, args.name, actor)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    print("Done. Run  run.bat discover --all  to apply to all days." if args.action in ("merge", "teach", "confirm")
          else "Done.")
    return 0


def cmd_suggestions(args: argparse.Namespace) -> int:
    import getpass
    from . import optimize
    from .viewer.queries import fmt_duration
    conn = init_db(Paths().db_file)
    cfg = Config.load(Paths().config_file)
    if args.action in ("accept", "reject", "defer"):
        if args.id is None or not args.kind:
            print('Use:  run.bat suggestions accept NUMBER --kind automate|optimize:transfer --note "why"', file=sys.stderr)
            return 1
        try:
            optimize.decide(conn, args.id, args.kind, {"accept": "accepted", "reject": "rejected",
                            "defer": "deferred"}[args.action], args.note or "", f"cli:{getpass.getuser()}")
        except ValueError as e:
            print(e, file=sys.stderr)
            return 1
        print("Saved.")
        return 0
    import datetime as _dt
    print(optimize.to_text(optimize.candidates(conn, cfg, _dt.date.today())))
    return 0


def cmd_workflow(args: argparse.Namespace) -> int:
    import getpass
    from . import automation as A
    conn = init_db(Paths().db_file)
    cfg = Config.load(Paths().config_file)
    actor = f"cli:{getpass.getuser()}"
    try:
        if args.action == "list" or not args.name:
            rows = A.list_workflows(conn)
            if not rows:
                print("No workflows yet. Create one:  run.bat workflow new \"Name\" --app tally.exe [--from-process NUMBER]")
            for w in rows:
                print(f"{w['name']:<30}{w['status']:<10}v{w['version']:<4}{w['app']:<16}{w['data_path'] or '(no data file)'}")
            return 0
        if args.action == "new":
            script, app = ("", args.app or "")
            if args.from_process:
                script, app2 = A.draft_script(conn, args.from_process, cfg)
                app = args.app or app2
            if not app:
                print("Use  --app program.exe", file=sys.stderr)
                return 1
            A.create_workflow(conn, args.name, app, script or '# expect screen: words that identify the first screen\n',
                              actor, data_path=args.data, process_type_id=args.from_process or None)
            print(f"Created (draft). Edit its script:  run.bat workflow edit \"{args.name}\"")
            return 0
        wf = A.get_workflow(conn, args.name)
        if args.action == "show":
            print(f"{wf['name']}  [{wf['status']}, version {wf['version']}]  program: {wf['app']}  "
                  f"data: {wf['data_path'] or '-'}  row limit: {wf['max_rows']}\n\n{wf['script']}")
        elif args.action == "edit":
            import os
            import tempfile
            with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
                f.write(wf["script"])
            os.startfile(f.name) if sys.platform == "win32" else print("Edit this file then re-run with --script:", f.name)  # noqa: S606
            if sys.platform == "win32":
                input("Edit and SAVE the file in Notepad, close it, then press Enter here... ")
                A.update_workflow(conn, wf["id"], actor, script=Path(f.name).read_text(encoding="utf-8"))
                print("Saved. The workflow is a draft again; run a dry run, then approve.")
        elif args.action == "set":
            A.update_workflow(conn, wf["id"], actor, script=Path(args.script).read_text(encoding="utf-8") if args.script else None,
                              app=args.app, data_path=args.data, max_rows=args.max_rows)
            print("Saved. The workflow is a draft again if anything changed.")
        elif args.action == "validate":
            ps = A.check_workflow(conn, wf["id"])
            for p in ps:
                print(f"{p.level.upper():<8}{p.text}")
            print("OK - no errors." if not any(p.level == "error" for p in ps) else "Fix the errors above.")
            return 0 if not any(p.level == "error" for p in ps) else 1
        elif args.action == "dryrun":
            res = A.dry_run(conn, cfg, wf["id"], actor)
            r = res.report
            print(f"Dry run {res.status}: {res.message}")
            if res.status == "completed":
                print(f"Rows: {r['rows']}  Steps per row: {r['steps_per_row']}  Risky steps per row: "
                      f"{r['risky_steps_per_row']}  Approvals you will be asked: {r['approvals_needed']}  "
                      f"Estimated time: {r['estimated_seconds'] / 60:.1f} min")
                for p in r["problems"]:
                    print(f"  {p[0].upper()}: {p[1]}")
                for i, row in enumerate(r["preview_first_rows"], 1):
                    print(f"\nRow {i} would do:")
                    for s in row:
                        print("   ", s)
            return 0 if res.status == "completed" else 1
        elif args.action == "approve":
            A.approve_workflow(conn, wf["id"], actor)
            print(f"Approved version {wf['version']}. Any later edit needs a new dry run and approval.")
        elif args.action == "disable":
            A.disable_workflow(conn, wf["id"], actor)
            print("Disabled.")
        elif args.action == "log":
            last = conn.execute("SELECT id FROM workflow_runs WHERE workflow_id=? ORDER BY id DESC LIMIT 1",
                                (wf["id"],)).fetchone()
            for r in (A.run_log(conn, last[0]) if last else []):
                print(f"{time.strftime('%H:%M:%S', time.localtime(r['ts']))} row {r['row_no'] or '-'} step "
                      f"{r['step_no'] or '-'} {r['action']} {r['result']} {r['detail'] or ''}")
        elif args.action == "template":
            out = A.make_template(conn, wf["id"], Paths().workflows_dir / "templates", actor)
            print(f"Created: {out}\nOpen it in Excel, fill one row per job (keep the first line), save it as CSV or Excel.")
        elif args.action == "schedule":
            kind = "daily" if args.daily else "inbox" if args.inbox else "interval" if args.every else None
            if kind is None:
                print("Use one of:  --daily 18:30   |   --every 30   |   --inbox C:\\path\\folder", file=sys.stderr)
                return 1
            sched = A.set_schedule(conn, wf["id"], actor, kind, at_time=args.daily, every_min=args.every,
                                   inbox_dir=args.inbox, unattended=args.unattended, grant_standing=args.grant_standing)
            msg = f"Schedule saved ({kind})."
            if sys.platform == "win32":
                task = A.install_task(conn, wf["id"], Paths(), Path(__file__).resolve().parents[1] / "run.bat")
                msg += f" Windows task created: {task}. It runs only while the user is signed in."
            else:
                msg += " (The Windows task is created only on Windows.)"
            print(msg + ("\nUNATTENDED: it will not ask for YES. A standing approval was recorded." if sched["unattended"] and sched["standing_hash"]
                         else "\nIt will open a visible window and ask YES before risky steps."))
        elif args.action == "unschedule":
            A.remove_task(conn, wf["id"])
            A.clear_schedule(conn, wf["id"], actor)
            print("Schedule removed.")
        elif args.action == "scheduled":
            return _run_scheduled(conn, cfg, wf, actor)
        elif args.action == "run":
            return _run_workflow_live(conn, cfg, wf, actor, args)
    except (ValueError, OSError) as e:
        print(e, file=sys.stderr)
        return 1
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    from . import demo
    paths = demo.demo_paths()
    try:
        info = demo.generate(paths, days=args.days, shot_rate=0.12 if args.quick else 0.3)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"\nDemo data ready in {info['folder']}\n{info['staff']} fictional staff, {info['days']} days, "
          f"{info['screenshots']} sample screenshots.\nOpen it with:  run.bat viewer --demo")
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    if sys.platform != "win32":
        print("Inspecting a program works only on Windows.", file=sys.stderr)
        return 1
    from . import uia_driver as U
    try:
        rep = U.analyse_controls(args.app, U.read_controls(args.app))
    except LookupError as e:
        print(f"{e}. Open the program on a normal screen first, then run this again.", file=sys.stderr)
        return 1
    print(U.inspect_text(rep))
    return 0


def _run_scheduled(conn, cfg, wf, actor) -> int:
    from . import automation as A
    from .uia_driver import UiaDriver
    sched = A.get_schedule(conn, wf["id"])
    if sched is None or not sched["enabled"]:
        print("No active schedule.")
        return 0
    if sys.platform != "win32":
        print("Scheduled runs work only on Windows.", file=sys.stderr)
        return 1
    if sched["kind"] == "inbox" and A.claim_inbox_file(sched["inbox_dir"]) is None:
        print("Nothing waiting in the inbox folder.")
        return 0
    drv = UiaDriver()
    try:
        drv.bind(wf["app"])
    except LookupError as e:
        A.record_failed_run(conn, wf["id"], sched["kind"], f"{e}. Open it before the scheduled time.")
        print(f"Scheduled run could not start: {e}", file=sys.stderr)
        return 1
    stop = A.StopSwitch()
    if not stop.start_hotkey(cfg.automation_stop_hotkey):
        A.record_failed_run(conn, wf["id"], sched["kind"], "The stop key could not be installed.")
        return 1
    print(f"AI Digital Workforce is running the workflow '{wf['name']}' automatically ({sched['kind']} schedule).\n"
          f"STOP KEY: {cfg.automation_stop_hotkey}. Everything is logged.")

    def ask(msg: str) -> bool:
        print("\n" + msg)
        ok = input("Type YES to continue, anything else stops: ").strip().upper() == "YES"
        drv.refocus()
        return ok
    try:
        res = A.run_scheduled(conn, cfg, wf["id"], drv, stop, ask, actor=actor)
    finally:
        stop.close()
    if res is None:
        print("Nothing to do.")
        return 0
    print(f"\nRun {res.status}: {res.rows_done}/{res.rows_total} rows. {res.message}")
    return 0 if res.status == "completed" else 1


def _run_workflow_live(conn, cfg, wf, actor, args) -> int:
    from . import automation as A
    from .uia_driver import UiaDriver
    if sys.platform != "win32":
        print("Live runs work only on Windows.", file=sys.stderr)
        return 1
    print(f"WORKFLOW: {wf['name']}  (program {wf['app']})\nOpen the program on the first screen, "
          f"and leave this window visible.\nSTOP KEY at any time: {cfg.automation_stop_hotkey}  "
          "(or close this window)\nThe run is logged. Typed values are not logged.")
    input("Press Enter here, then click into the program within 10 seconds... ")
    for n in range(10, 0, -1):
        print(f"  starting in {n}...", end="\r")
        time.sleep(1)
    drv = UiaDriver()
    drv.bind()
    stop = A.StopSwitch()
    if not stop.start_hotkey(cfg.automation_stop_hotkey):
        print("Could not install the stop key - not running.", file=sys.stderr)
        return 1

    def ask(msg: str) -> bool:
        print("\n" + msg)
        ok = input("Type YES to continue, anything else stops: ").strip().upper() == "YES"
        drv.refocus()
        return ok
    try:
        res = A.Runner(conn, cfg, drv, ask, stop, actor=actor).run(wf["id"], approve_all=args.approve_all)
    finally:
        stop.close()
    print(f"\nRun {res.status}: {res.rows_done}/{res.rows_total} rows. {res.message}")
    return 0 if res.status == "completed" else 1


def cmd_selftest(_args: argparse.Namespace) -> int:
    if sys.platform != "win32":
        print("selftest checks Windows capabilities and must be run on Windows.")
        return 2
    from .recorder import providers as p
    results: list[tuple[str, bool, str]] = []

    def check(name: str, fn) -> None:
        try:
            ok, msg = fn()
        except Exception as exc:  # noqa: BLE001
            ok, msg = False, f"{type(exc).__name__}: {exc}"
        results.append((name, ok, msg))
        label = "FAIL" if not ok else "SKIP" if msg.startswith("SKIP:") else "PASS"
        print(f"[{label}] {name}: {msg}")

    p.set_dpi_aware()
    check("Foreground window + process name", lambda: (lambda w: (w is not None, repr(w)))(p.get_foreground()))
    check("Idle time", lambda: (True, f"{p.get_idle_seconds():.1f}s since last input"))
    check("Lock detection", lambda: (True, "locked" if p.is_desktop_locked() else "unlocked (expected)"))

    def shot():
        img = p.capture_screen()
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "t.jpg"
            img.convert("RGB").save(f, "JPEG", quality=60)
            return f.stat().st_size > 1000, f"{img.width}x{img.height}, jpeg {f.stat().st_size} bytes"
    check("Screen capture (mss)", shot)

    def ui():
        u = p.get_focused_ui()
        return u is not None, repr(u)
    check("UI Automation focused element (pywinauto)", ui)

    def inp():
        m = p.InputMonitor()
        m.start()
        print("      ...click the mouse and press a few keys within 5 seconds")
        time.sleep(5)
        clicks, keys = m.drain()
        m.stop()
        return (bool(clicks) or keys > 0), f"{len(clicks)} clicks, {keys} key presses counted"
    check("Mouse/keyboard hooks (pynput)", inp)

    def ocr_check():
        from PIL import Image, ImageDraw, ImageFont
        engine = p.WindowsOcr()
        img = Image.new("RGB", (900, 200), "white")
        ImageDraw.Draw(img).text((30, 60), "Selftest invoice sales report", fill="black",
                                 font=ImageFont.load_default(size=48))
        text = engine(img)
        return "selftest" in text.lower(), f"read back: {text.strip()[:60]!r}"
    check("Screen-text OCR (Windows built-in)", ocr_check)

    def url_check():
        from pywinauto import Desktop
        from .recorder.core import WindowInfo
        from .privacy import BROWSER_PROCESSES, extract_domain
        import psutil
        for w in Desktop(backend="uia").windows():
            try:
                name = psutil.Process(w.element_info.process_id).name().lower()
            except Exception:  # noqa: BLE001
                continue
            if name in BROWSER_PROCESSES and w.is_visible():
                dom = extract_domain(p.get_browser_address(WindowInfo(0, name, "", hwnd=w.handle)))
                return dom is not None, f"{name}: site domain read = {dom!r}"
        return True, "SKIP: no browser window is open - open Chrome or Edge on any website and run again"
    check("Browser address bar (UI Automation)", url_check)

    def labels_check():
        import psutil
        from pywinauto import Desktop
        from .recorder.core import WindowInfo
        for w in Desktop(backend="uia").windows():
            try:
                name = psutil.Process(w.element_info.process_id).name().lower()
            except Exception:  # noqa: BLE001
                continue
            if w.is_visible() and name not in ("explorer.exe", "python.exe", "pythonw.exe", "cmd.exe") \
                    and (w.window_text() or "").strip():
                t0 = time.monotonic()
                labs = p.get_screen_labels(WindowInfo(0, name, w.window_text(), hwnd=w.handle))
                took = time.monotonic() - t0
                if labs:
                    return True, f"{name}: {len(labs)} caption(s) read in {took:.2f}s, e.g. {labs[:3]!r}"
        return True, ("SKIP: no open program exposed readable captions - screen recognition will rely on OCR "
                      "words. Open Notepad or Excel and run again to confirm")
    check("Screen captions (UI Automation)", labels_check)

    def click_check():
        pt = ctypes.wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        hit = p.get_click_target(pt.x, pt.y)
        if hit and hit[1]:
            return True, f"control under the mouse: type {hit[0]!r}, name {hit[1][:20]!r} (names only, never values)"
        return True, ("SKIP: nothing with a name under the mouse - put the mouse over a button of any open "
                      "program, run again to confirm")
    check("Click target names (UI Automation)", click_check)

    def svc():
        import win32service  # noqa: F401
        import win32ts  # noqa: F401
        return True, "pywin32 modules import correctly"
    check("pywin32 (service support)", svc)

    failed = [n for n, ok, _ in results if not ok]
    print("\nAll checks passed." if not failed else f"\nFAILED: {', '.join(failed)} - see TROUBLESHOOTING.md")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aidw", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init")
    p.add_argument("--apply-acl", action="store_true")
    p.add_argument("--project-dir")
    p.add_argument("--pythonw")
    p.set_defaults(fn=cmd_init)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    p = sub.add_parser("timeline")
    p.add_argument("--date", help="YYYY-MM-DD (default today)")
    p.add_argument("--user")
    p.set_defaults(fn=cmd_timeline)
    p = sub.add_parser("alerts")
    p.add_argument("--ack", help="acknowledge alert NUMBER, or  all")
    p.set_defaults(fn=cmd_alerts)
    p = sub.add_parser("dashboard")
    p.add_argument("--period", choices=["week", "month"], default="week")
    p.add_argument("--date", help="any day in the period (default today)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_dashboard)
    sub.add_parser("types").set_defaults(fn=cmd_types)
    p = sub.add_parser("document")
    p.add_argument("--all", action="store_true")
    p.add_argument("--process")
    p.add_argument("--screenshots", action="store_true",
                   help="include one screenshot per step (they are already scrubbed, but check before sharing)")
    p.set_defaults(fn=cmd_document)
    p = sub.add_parser("discover")
    p.add_argument("--date")
    p.add_argument("--user")
    p.add_argument("--all", action="store_true")
    p.set_defaults(fn=cmd_discover)
    p = sub.add_parser("processes")
    p.add_argument("--date")
    p.add_argument("--user")
    p.set_defaults(fn=cmd_processes)
    p = sub.add_parser("performance")
    p.add_argument("--period", choices=["week", "month"], default="week")
    p.add_argument("--date", help="any day in the period, e.g. 2026-11-27 (default today)")
    p.add_argument("--user", help="one employee (default: everyone with runs)")
    p.set_defaults(fn=cmd_performance)
    p = sub.add_parser("employee")
    p.add_argument("user"); p.add_argument("--name"); p.add_argument("--role"); p.add_argument("--department")
    p.set_defaults(fn=cmd_employee)
    p = sub.add_parser("quality")
    p.add_argument("user"); p.add_argument("--start", required=True); p.add_argument("--end", required=True)
    p.add_argument("--items", type=int, required=True); p.add_argument("--errors", type=int, required=True)
    p.add_argument("--rework", type=int, default=0); p.add_argument("--process"); p.add_argument("--note")
    p.set_defaults(fn=cmd_quality)
    p = sub.add_parser("contest")
    p.add_argument("action", choices=["list", "add", "upheld", "adjusted", "withdrawn"])
    p.add_argument("--user"); p.add_argument("--id", type=int); p.add_argument("--period", choices=["week", "month"], default="week")
    p.add_argument("--date"); p.add_argument("--subject"); p.add_argument("--comment"); p.add_argument("--note")
    p.set_defaults(fn=cmd_contest)
    p = sub.add_parser("groups")
    p.add_argument("--why", action="store_true", help="explain what the screen data looks like")
    p.set_defaults(fn=cmd_groups)
    p = sub.add_parser("group")
    p.add_argument("action", choices=["confirm", "ignore", "unignore", "merge", "teach"])
    p.add_argument("id", type=int, help="group number (teach: run number)")
    p.add_argument("--name"); p.add_argument("--into", type=int)
    p.set_defaults(fn=cmd_group)
    p = sub.add_parser("suggestions")
    p.add_argument("action", nargs="?", default="list", choices=["list", "accept", "reject", "defer"])
    p.add_argument("id", nargs="?", type=int)
    p.add_argument("--kind")
    p.add_argument("--note")
    p.set_defaults(fn=cmd_suggestions)
    p = sub.add_parser("workflow")
    p.add_argument("action", nargs="?", default="list", choices=["list", "new", "show", "edit", "set", "validate",
                                                                  "dryrun", "approve", "disable", "log", "run", "template", "schedule",
                                                                  "unschedule", "scheduled"])
    p.add_argument("name", nargs="?")
    p.add_argument("--app")
    p.add_argument("--data")
    p.add_argument("--script")
    p.add_argument("--max-rows", type=int, dest="max_rows")
    p.add_argument("--from-process", type=int, dest="from_process")
    p.add_argument("--approve-all", action="store_true", dest="approve_all")
    p.add_argument("--daily")
    p.add_argument("--every", type=int)
    p.add_argument("--inbox")
    p.add_argument("--unattended", action="store_true")
    p.add_argument("--grant-standing", action="store_true", dest="grant_standing")
    p.set_defaults(fn=cmd_workflow)
    p = sub.add_parser("demo")
    p.add_argument("--days", type=int, default=10)
    p.add_argument("--quick", action="store_true")
    p.set_defaults(fn=cmd_demo)
    p = sub.add_parser("inspect")
    p.add_argument("--app", required=True)
    p.set_defaults(fn=cmd_inspect)
    sub.add_parser("purge").set_defaults(fn=cmd_purge)
    sub.add_parser("selftest").set_defaults(fn=cmd_selftest)
    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
