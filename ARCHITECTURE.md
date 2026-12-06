# AI Digital Workforce - Architecture (Stage 1 baseline)

## 1. Architecture

```
 Windows PC (administrator-installed)
 ┌────────────────────────────────────────────────────────────────────┐
 │ AIDWService (LocalSystem, Session 0, auto-start, auto-restart)       │
 │   - watches agent heartbeats  -> alerts + restarts agent             │
 │   - restarts agent in the USER'S session with the USER'S token       │
 │   - daily retention purge                                            │
 │   - does NOT capture anything (Session 0 cannot see the desktop)     │
 └───────────────┬──────────────────────────────────────────────────────┘
                 │ SQLite (WAL)  C:\ProgramData\AIDigitalWorkforce\data\aidw.db
 ┌───────────────┴──────────────────────────────────────────────────────┐
 │ Recorder agent (one per logged-in user, normal user rights)           │
 │   started at logon by Scheduled Task "AIDW Agent"                     │
 │   RecorderCore  <-- Providers (foreground window, idle, lock,         │
 │                     screen capture, UI Automation, input counters)    │
 │   privacy rules: exclusions, masking, password-field skip             │
 └───────────────────────────────────────────────────────────────────────┘
```

Key decisions
- **Service + agent split** because a Windows service runs in Session 0 and cannot capture a user's desktop.
- **Core logic is OS-independent** (`aidw/recorder/core.py`) and receives Windows access through injected `Providers`; this is why it is unit-tested on any OS.
- **SQLite** in WAL mode so the service and several agents can write at once.
- **No cloud, no API key** is needed for the recorder.
- **Privacy by design**: key *identities* are never read (count only); excluded apps/windows/password fields are never captured; titles are masked; monitoring notice shown at agent start; audit log for config load/purge.

## 2. Folder structure

```
ai_digital_workforce/
  install.bat  run.bat  build_exe.bat  setup_installer.py  aidw_service.py
  requirements.txt  requirements-dev.txt
  README.md  ARCHITECTURE.md  TROUBLESHOOTING.md
  scripts/        install_service.bat  uninstall.bat
  aidw/
    config.py  paths.py  db.py  audit.py  privacy.py  retention.py  cli.py
    recorder/     core.py (logic)  providers.py (Windows APIs)  agent.py (entry point)
    service/      watchdog.py (logic)
  tests/
Data (created at install):  C:\ProgramData\AIDigitalWorkforce\
    config\config.json  data\aidw.db  screenshots\<date>\<user>\*.jpg  logs\  reports\
```
Later stages add `aidw/process_discovery/`, `aidw/docs/`, `aidw/performance/`, `aidw/dashboard/` (PySide6), `aidw/automation/`.

## 3. Database schema (version 1)

| Table | Purpose |
|---|---|
| `sessions` | one row per agent run: user, host, Windows session, start/end, last_heartbeat, end_reason (`shutdown`/`interrupted`/`crashed`), config hash |
| `app_segments` | continuous foreground window periods: app, (masked) title, excluded flag, start/end, click and key counts. **Main input to Stage 3 process discovery** |
| `events` | timeline: `agent_start/stop`, `app_switch`, `screenshot`, `screenshot_skipped`, `click`, `key_summary`, `idle_start/end`, `locked/unlocked`, `time_gap`, `interruption` (JSON `detail`) |
| `screenshots` | file path (relative), size, dimensions, trigger (`interval`/`app_switch`/`click`) |
| `alerts` | monitoring-health alerts (severity, kind, acknowledged) |
| `audit_log` | admin/system actions |
| `kv`, `schema_version` | service heartbeat, last purge, migrations |

All foreign keys enforced; timestamps are UTC epoch seconds.

## 4. Windows-specific limitations (honest list)

1. **Session 0 isolation** - the service cannot capture; the agent must run in the user session (done via logon task + service restarts).
2. **Standard users can kill their own processes.** They cannot stop/uninstall the service or edit config (default service ACL + folder ACLs), but they *can* end the agent. Mitigation in Stage 1: the service detects it, restarts the agent and raises an alert. It cannot be made impossible.
3. **Data folder write access**: the agent runs as the employee, so the employee account needs write access to `data/`, `screenshots/` and `logs/`. A determined user could delete or alter recordings. Planned hardening (Stage 9): agent sends data to the service over a named pipe and the service alone writes.
4. **Lock screen / UAC prompts** use the secure desktop; recording pauses there (both look the same to `OpenInputDesktop`).
5. **Elevated (administrator) windows**: process names/paths may be unreadable by a non-elevated agent (shown as `pid-NNN`); UI Automation across integrity levels is restricted (UIPI). Input hooks do not see input sent to elevated windows from a non-elevated agent.
6. **Screenshots are pixels**: they can show secrets in non-excluded windows. Only OCR-based redaction (Stage 3) can reduce that, and never completely.
7. **UI Automation quality depends on the application.** Excel/Office are well supported; Tally Prime and Excellon have **not been inspected** - their UIA exposure is unknown until tested on a machine that has them.
8. **pywin32 services inside a virtual environment** sometimes need the post-install step (done by the installer) - see TROUBLESHOOTING.
9. **Remote Desktop sessions** are supported by the service logic (it enumerates active sessions) but untested.

## 5. Dependencies

Python 3.10-3.15 (64-bit), pywin32, pywinauto, mss, Pillow, psutil, pynput - all installed automatically by `install.bat`. System tools used: `schtasks`, `sc`, `icacls` (built into Windows). `winget` is used to install Python only if it is missing. Not yet needed: PySide6, PaddleOCR, python-docx, ReportLab, openpyxl, PyAutoGUI (added in later stages when used).

## 6. Testing strategy

| Level | What | Where |
|---|---|---|
| Unit (automated) | config validation, DB schema/FKs, privacy rules, retention (incl. path-escape protection), watchdog, installer helpers, task XML | `python -m pytest` - runs on any OS |
| Core simulation (automated) | RecorderCore with fake providers + fake clock: segments, screenshots, idle, lock, sleep gaps, crashes, password skip, exclusions | same |
| On-PC self test | each real Windows capability (window, idle, lock, capture, UIA, input hooks, pywin32) | `run.bat selftest` |
| Manual acceptance | install on a clean Windows 10/11 PC, log in as a standard user, verify service auto-start after reboot, standard user cannot stop the service, kill agent -> restart + alert, lock/unlock, password field, excluded app | checklist in README |
| Later stages | packaging on a clean VM, load/soak test (8h run, disk growth) | Stage 9 |


## Stage 3 additions (schema version 2)
- `app_segments.url_domain` (domain only), `screenshots.ocr_terms` (distinct words, no digits/e-mails).
- `process_types`, `process_instances`, `process_instance_segments`, `process_rules` (administrator corrections).
- `aidw/discovery.py`: rule-based, explainable grouping (context key -> runs -> linked instances -> process types).
- Screenshot pipeline order: title/process exclusion -> focused-field check -> browser domain check (fresh) -> capture -> OCR scan (discard if sensitive) -> save.
- OCR engine: Windows.Media.Ocr via `winrt` packages (PaddleOCR/onnxruntime have no Windows build for Python 3.15). Language pack required.
- Windows limitation: browser address-bar reading depends on browser UI Automation exposure; if it fails, a one-time `agent_note` event is recorded and protection falls back to title + OCR.


## Stage 4 additions (schema version 3)
- `process_docs`: administrator-written fields per process type (objective, inputs, outputs, business rules, decisions, exceptions, expected results, approvals).
- `aidw/docgen.py`: `build_model` (observed facts only) -> `render_docx` (python-docx) / `render_pdf` (ReportLab). Runs are compared using generalised names so daily files ('Sales 20-Nov', 'Sales 21-Nov') count as one document.
- PDF uses Segoe UI when installed (Unicode); otherwise Helvetica, which may show boxes for non-Latin window titles.
- Every generation and every details edit is written to `audit_log`.

## Stage 5 additions (schema version 4)
Tables: `employee_profiles` (role/department), `quality_records` (reviewer-entered items/errors/rework), `assessment_contests` (open/upheld/adjusted/withdrawn, resolution note required), `performance_reports` (JSON snapshot of each generated report).
`aidw/performance.py` loads process runs (idle-pause overlap from `idle_start/idle_end` events, "Not Responding" window time, inputs per minute) and builds an explainable assessment dict: indicators with confidence, per-process peer/own-trend comparison, pause expectation by work type, method adherence, and observations that each carry evidence. No composite score or ranking exists by design. `aidw/perf_report.py` renders it to Word and PDF. Changes to profiles, quality records, contests and report generation are audited.

## Stage 6 additions (no schema change)
`aidw/dashboard.py` builds one dict (health, per-employee coverage, process catalogue, 14-day totals, attention items with reasons, recent audit entries) from existing tables; `to_text`/`to_json` serve the CLI and the viewer renders the same dict. Lists are alphabetical by design. `acknowledge_alerts` is the only write and is audited. Thresholds (service heartbeat = 3x `watchdog_stale_sec`, contests overdue after 7 days, software delay over 600 s) are constants at the top of the module.

## Screen-based recognition (schema version 5)
New: `screen_samples` (ts, segment, caption word bag), `process_types.status/app/profile`, `process_instances.terms/states`, `process_type_seeds` (administrator examples, merged profiles), and `process_instance_segments` now has a `weight` (a long segment can be shared by several screen runs; key/click counts and time are scaled and clipped to each run).
Flow (`aidw/screens.py`, called from `discovery.run_discovery`): load samples (captions + screenshot OCR words + title words) -> per-program word statistics (weight = log(program samples / samples containing the word); words on every screen = 0; rare words dropped) -> states (consecutive alike samples) -> a coarse run is refined only if one program has >= 70% of its samples and administrator rules do not apply -> each substantive state matches a learned group (cosine against the group's average and its recent examples, same program) or starts one (only from a state lasting >= `screens_new_group_sec`) -> brief states join the next screen -> consecutive same-group states form a run. Unconfirmed groups are renamed from their top words; confirmed/ignored are never renamed. Group profiles are snapshotted so ids (and their documents) survive a rebuild. Review actions: confirm/rename, merge (keeps the merged look as an example), ignore (hidden from lists, documents, dashboard, performance), teach (a run becomes an example).

## Stage 7 (schema version 6)
- `optimize.py`: process-level automation/optimisation suggestions; decisions in `suggestion_decisions` (audited).
- `automation.py`: workflow script parser, validation, store (`workflows`, version + approval hash), dry run, `Runner`
  (all safety checks, independent of the driver), `StopSwitch`. `uia_driver.py`: Windows driver (pywinauto; unverified).
  Runs logged in `workflow_runs` / `workflow_log` (labels and counts only, never typed values).

## Stage 7d (schema version 7)
- Recorder `_maybe_actions` -> `ui_actions(kind click|field, control_type, label)`: captions only, filtered by
  `privacy.action_label` (length, no digit runs/@/quotes, no card/PIN text) and the existing sensitive-field checks.
  Provider `get_click_target` (UI Automation, unverified on Windows). Purged with screenshot retention.
- `automation.learn_steps`: per recognised run, ordered first-occurrences; keep steps present in >= learn_min_share of runs
  (needs learn_min_runs); order by mean relative position; reports order agreement. `draft_script` writes the workflow
  from it (TODO lines only when there is not enough data).

## Stage 8 (schema version 8)
- `workflow_schedules` (daily | interval | inbox, unattended + standing_hash bound to the approved version), `workflow_runs`
  gets trigger_kind and source_file. `automation.py`: make_template, set_schedule, install_task (schtasks /IT, wrapper .bat in
  workflows/schedules), claim/finish_inbox_file, run_scheduled (skips if busy/disabled/empty; never retries), record_failed_run.
  Runner(unattended, standing_ok): no 'approve' steps, risky steps only with a valid standing approval.
- `uia_driver.py`: bind(app), analyse_controls / read_controls for `run.bat inspect` (names only; data-like names hidden).
- Dashboard attention lists failed scheduled runs from the last 3 days.
