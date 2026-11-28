# AI Digital Workforce - Stages 1-9: Recorder, Viewer, Discovery, Documents, Performance, Dashboard, Automation, Schedules, Demo mode (built by CA Sandeep Goenka)

Stage 1 records, on each authorised computer: which application and window is in use, when it changed, periodic and event-based screenshots, click and key-press **counts** (never what was typed), idle time, lock/unlock, and gaps/interruptions. Everything is stored locally. No internet or API key is needed.

**Monitoring must be disclosed and authorised under your company policy.** The recorder shows a notice when it starts (editable in `config.json`). It is not hidden and does not bypass any security control.

## What was actually tested (honest status)

| Part | Status |
|---|---|
| Recording logic, database, privacy rules, retention, watchdog logic, config, CLI, installer helpers | **Tested** - 36 automated tests passed (on Linux, with simulated Windows inputs) |
| Windows calls (window detection, idle, lock, screenshot, UI Automation, mouse/keyboard hooks) | **Written, NOT yet run on Windows.** Run `run.bat selftest` to verify each one |
| Windows service, logon task, folder permissions, `install.bat` | **Written, NOT yet run on Windows.** The first real install is the test - send me `logs\install.log` if anything fails |
| Viewer (Stage 2): data queries and the window logic | **Tested** with simulated data in an invisible Qt window. Its look on real Windows is not yet confirmed - please open it and tell me |
| Stage 3 process discovery (grouping rules, corrections, database upgrade) | **Tested** - 92 automated tests passed in total |
| Stage 3 privacy safeguards: address-bar domain check and OCR card/PIN scan | Logic **tested** with simulated inputs. The Windows parts (reading the browser address bar, Windows OCR) are **NOT yet run on Windows** - `run.bat selftest` now has two new lines for them. Until they show PASS you are protected by title rules only |
| Stage 4 process documents (Word + PDF generation, detail editing) | **Tested** - 98 automated tests passed; sample PDF and Word output was rendered and inspected. Not yet seen on your PC |
| Stage 5 performance analysis (benchmarks, pauses, software delay, reports, contests) | **Tested** - 115 automated tests passed, with synthetic employees; sample PDF rendered and inspected. **Not yet run on real data** - benchmarks need at least 2 colleagues doing the same process |
| Stage 6 administrator dashboard (health, attention list, employees, processes, 14-day activity, audit trail, alert acknowledgement) | **Tested** - 122 automated tests passed with synthetic data; page rendered and inspected. Not yet seen on your PC |
| Screen-based recognition of processes inside one program (words on screen -> groups, review by group) | Logic **tested** - 139 automated tests with a synthetic program whose window title never changes (incl. noisy OCR, similar screens, merge/teach/ignore). **The Windows caption reader is NOT yet run on Windows** - see `run.bat selftest`. Accuracy on your real programs is **unknown until you try it** |
| EXE (`build_exe.bat`) | **Experimental, untested.** Use the normal install |
| Integration with specific business programs | Not built. Use `run.bat inspect --app ...` to check any program first; nothing is assumed |

## Install (Windows 10/11, about 5-10 minutes)

1. Copy the whole `ai_digital_workforce` folder to the PC, e.g. `C:\AIDW\ai_digital_workforce` (not a network drive).
2. Right-click **`install.bat`** → **Run as administrator**.
3. Wait for `INSTALLATION COMPLETE`. If Python is missing it will offer to install it - then close the window and run `install.bat` again.
4. Double-click **`run.bat selftest`** (or type `run.bat selftest` in a command window opened in that folder). Click the mouse and press some keys when asked. Every line should say `PASS`.
5. Sign out and sign in again. The monitoring notice appears and recording starts by itself.

One-command install: `install.bat`   One-command check: `run.bat`

## Everyday commands (command window opened in the folder)

| Command | What it does |
|---|---|
| `run.bat viewer` | **Opens the viewer window** (timeline, screenshots, time per app, events, alerts). Open Command Prompt **as administrator** first |
| `run.bat discover --date 2026-11-27` | Groups a day into business processes (`--all` = every day, `--user NAME`). Also the **Analyse this day** button in the viewer |
| `run.bat types` | Lists discovered processes (runs, employees, average time, how many detail fields are filled in) |
| `run.bat document --all` | Writes a **Word and a PDF** document for every process into `C:\ProgramData\AIDigitalWorkforce\reports` (`--process NAME` for one, `--screenshots` to add a picture per step). Also the **Documentation** tab in the viewer |
| `run.bat employee NAME --role "Accountant" --department Finance` | Saves an employee's role (colleagues with the same role are compared first) |
| `run.bat performance --period week --date 2026-11-27` | Writes a **Word + PDF performance review** per employee (`--user NAME`, `--period month`). Also the **Performance** tab |
| `run.bat quality NAME --start 2026-11-23 --end 2026-11-29 --items 40 --errors 2 --rework 1` | Enters a reviewer's accuracy check (the only source of accuracy/rework) |
| `run.bat contest add --user NAME --date 2026-11-25 --subject Invoices --comment "why"` | Records an employee's objection; `contest list`; `contest adjusted --id 1 --note "reason"` (or `upheld`/`withdrawn`) |
| `run.bat dashboard` | Prints the administrator dashboard (`--period month`, `--date 2026-11-27`, `--json`). Also the first tab of the viewer |
| `run.bat alerts --ack all` | Marks alerts as acknowledged (`--ack 12` for one). Audited |
| `run.bat groups` | Lists the processes recognised **inside programs** from on-screen words, with the words used and their status |
| `run.bat group confirm 3 --name "Receipt Voucher"` | Confirms/renames a group once; applies to all past and future runs. Also `group merge 5 --into 3`, `group ignore 7`, `group unignore 7` |
| `run.bat processes` | Lists the discovered processes with the reason for each grouping |
| `run.bat` | Shows health: service alive? agent running? counts |
| `run.bat timeline` | Today's application timeline (add `--date 2026-11-26` or `--user alice`) |
| `run.bat alerts` | Interruption/tamper alerts |
| `run.bat agent` | Runs the recorder in the window for testing |
| `run.bat purge` | Applies retention now (also runs daily) |

Settings are in `C:\ProgramData\AIDigitalWorkforce\config\config.json` (administrators only): screenshot interval, idle limit, excluded apps and window-title patterns, retention days, notice text. Invalid values are rejected with a clear message. Screenshots are in `...\screenshots\<date>\<user>\`; logs in `...\logs\`.

## What it will never capture
(Button/field CAPTIONS are kept for step learning - see Stage 7. Values never.)
- Which keys you press (only how many).
- Windows of excluded apps (password managers by default) or whose title contains password/OTP/credential/incognito/InPrivate - only the time is recorded as `[excluded]`.
- Screenshots while a password field is focused, while the screen is locked, or while idle.
- Long number sequences and e-mail addresses in window titles are masked.
Add your own exclusions (e.g. internet banking) in `config.json`.

## Stage 3 - what it does and does not do
- **Privacy**: banking/payment sites are recognised by domain (only the domain is stored, never the page address). Every screenshot is read by Windows OCR *before saving*; if it shows card numbers, PIN/OTP/password prompts or banking words, it is discarded and never written to disk. Only a bag of distinct words (no numbers, no e-mails, no sentences) is kept for classification - switch off with `store_ocr_terms` in `config.json`.
- **Process discovery** groups by document (Excel/Word), website domain, or application; tolerates interruptions; links windows you flip between repeatedly (e.g. Excel and Tally). Every grouping shows its reason and a confidence score. Administrators correct it in the viewer (Processes tab) and the correction is remembered.
- **Limits**: one document used for two jobs is not separated yet; Tally/Excellon titles not yet inspected (grouped as one application); employees cannot correct yet (administrator only); no Word/PDF process documents yet (Stage 4).

## Automatic recognition inside programs (generic - no program-specific rules)
**Problem solved:** one program can hold many processes while its window title never changes (a receipt screen vs a payment screen). The recorder now also notes, every 10 seconds, **which screen is showing** as a bag of caption words (tab names, labels, button names via UI Automation; plus the OCR words of screenshots). Words found on nearly every screen of a program get no weight; words seen too rarely (typed data, names) are dropped. Consecutive alike samples form a screen; very brief navigation screens join the screen they lead to; each screen is matched to a learned **group** or starts a new one. Groups are named from their most telling words.
**If the Process groups tab is empty:** nothing has been grouped yet - click **Analyse all days** (or `run.bat discover --all`). If it is still empty the tab (and `run.bat groups --why`) lists what the screen data looks like and why.
**Your work is review by group, not by run:** viewer > **Process groups** (or `run.bat groups`). Confirm or rename each group once, merge duplicates, ignore things that are not business processes (Task Manager, Terminal...). That applies to every past and future run, on every employee. 'Teach' (Processes tab > Correct process) moves one run and makes similar runs follow it.
**Privacy:** only words (letters, no digits, no order, no typed values - edit boxes are never read) are stored, only when the screen passes the same card/PIN/banking checks; they are deleted with the screenshots (retention). Switch off with `screen_labels_enabled: false` in `config.json`. Rare words are ignored by the analysis.
**Honest limits:** (1) Back-to-back entries on the *same* screen form one long run - the number of vouchers entered is not counted; a pause or a different screen starts a new run. (2) Programs that draw their own screens may expose few captions; recognition then relies on OCR words (every 30 s), which are noisier. (3) Names are the most telling words, not business names, until you confirm them. (4) Runs that mix several programs (e.g. Excel + Tally copying) stay one flow and are not split. (5) Only new recordings carry captions; older days improve only through their screenshot OCR words. (6) Real accuracy is unmeasured - judge it on your own screens first.
Settings (`config.json`): `screen_sample_sec` 10, `screens_nav_max_sec` 15, `screens_new_group_sec` 45, `screens_state_sim` 0.45, `screens_match_sim` 0.5, `screens_run_gap_sec` 120.

## Tidy lists (Stage 4 fix)
File Explorer is one activity (not one process per folder), Windows system programs are ignored, and runs shorter than `discovery_min_instance_sec` (default 30 s, set in `config.json`) are hidden from the Documentation list, the `types`/`document` commands and (by a tick box) the Processes tab. After installing this update, click **Analyse this day** again, or run `run.bat discover --all`, so older days are regrouped.

## Stage 4 - process documents
Each document has 13 sections. **Filled automatically from what was observed:** applications and time share, the step-by-step sequence of a typical run, timings, clicks/keystroke counts, documents and sites handled, how runs differed, possible conditional steps, performance statistics. **Never invented - left for you to write** (viewer > Documentation > Edit details): objective, inputs, outputs, business rules, decisions and conditions, exceptions, expected results, approval requirements. Until filled, the document says "Not determined automatically". Documents are marked as auto-generated drafts and must not be used for disciplinary or pay decisions. Window titles appear in the steps table, so review before sharing outside the company.

## Stage 5 - performance reports
**How benchmarks work (observed data only):** for each process, the employee's median processing time is compared with other employees' runs of the same process over the last 90 days (same role if at least 2 colleagues and 6 runs share it, otherwise all colleagues) and with the employee's own previous week/month. "Similar" = within 15%.
**Idle/pause time is judged by the kind of work:** a pause is no input for the idle limit while a task is open. Normal share of pauses is about 10% for data entry, 20% mixed, 30% reading/review (decided from inputs per minute), or the colleagues' 75th-percentile level if higher; flagged only 10 points above that. These are initial judgements - printed in every report so you can challenge and tune them (`perf_*` in config.json).
**Software delay:** time in windows Windows marks "Not Responding" is removed from processing time and listed separately.
**Never:** a single score, a ranking, productivity from keyboard/mouse counts, accuracy guessed from screens (accuracy comes only from `run.bat quality` records), or any automatic disciplinary/pay decision. With fewer than 3 runs the report says "insufficient data". Every observation shows its evidence; employees can contest items and a person records the outcome.

## Stage 6 - administrator dashboard
First tab of the viewer. Shows: **Needs attention** (each item says why and what to check), **system health** (service heartbeat, recorder agents, open alerts, storage), totals for the week/month, **employees and processes listed alphabetically**, last 14 days of active time, and the latest administrator actions from the audit log.
It deliberately has **no score, no ranking and no best/worst list**. It shows coverage and follow-up items, not comparisons. Items include: service or recorder silent, unacknowledged alerts, contests open more than 7 days, software "Not Responding" time over 10 minutes (an IT matter), employees with no role set, processes with no details written. The dashboard does not know who is *supposed* to be working, so a missing recording is shown as a fact, not as an accusation.
Also fixed: the **Process details** window now scrolls and always shows Save/Cancel on small screens.

## Stage 7 - suggestions and automation (generic, per process - never per person)
**Suggestions** (`run.bat suggestions`, or the Automation tab): for each recognised process, an estimate of how much time
could be saved by automating it, with reasons, plus optimisation hints (transfer between programs, software delays, method
differences, interruptions, variants). They are estimates from observed time and screen behaviour. Accept / reject (reason
required) / defer with `run.bat suggestions accept|reject|defer NUMBER --kind automate --note "why"`.

**Automation engine**: runs a workflow YOU define. It does NOT replay recordings (keystrokes are never recorded).
1. `run.bat workflow new "Name" --app program.exe --data C:\path\rows.csv [--from-process NUMBER]`
2. `run.bat workflow edit "Name"` (Notepad). Script lines:
   `expect screen: words` / `fill "Field" with {Column}` / `click "Button"` / `press Tab` / `wait 2s` / `approve "text"`
3. `run.bat workflow validate "Name"`, then `run.bat workflow dryrun "Name"` (touches nothing), then `approve`.
4. Open the program on its first screen, then `run.bat workflow run "Name"` (add `--approve-all` to approve risky clicks once).
Safety: any edit makes it a draft again; acts only in the named program; stops on any other window, private/bank/password
screens, password fields, missing buttons, wrong screen; save/post/submit/delete/pay clicks ask YES (per row);
stop key Ctrl+Alt+Q; row and time limits; typed values are never logged; `run.bat workflow log "Name"` shows what happened.

**Honest status:** the logic (safety rules, approvals, dry run, limits, logging) is tested with a fake screen. The Windows
screen driver (`uia_driver.py`) is UNTESTED on a real PC: first try a harmless workflow with ONE data row and watch it.

## Stage 8 - fewer manual steps, schedules, and inspecting a program
**Fewer clicks (Automation tab):** *Create workflow from a process...* drafts the steps from what was learned;
*Create data template* makes an empty Excel-ready CSV with the right column names; *Schedule...* sets when it runs.
**Inspect any program first:** `run.bat inspect --app program.exe` (program open on a normal screen). It reads only names of
boxes and buttons and says GOOD / PARTIAL / NOT SUITABLE. Nothing is assumed about a program until this has been run on it.
**Schedules** (Windows Task Scheduler, only while the user is signed in; the window is visible; stop key works):
`run.bat workflow schedule NAME --daily 18:30` | `--every 30` | `--inbox C:\folder` (drop a data file in the folder; it is
processed and moved to `done`, or to `failed` with a `.why.txt`). `run.bat workflow unschedule NAME` removes it.
Default: it asks YES before risky steps. `--unattended --grant-standing` skips the questions for that exact approved version
only (any edit cancels it); workflows with 'approve' steps can never run unattended.
Safety: the program must already be open (else the run is recorded as failed and shows on the Dashboard); a failed run is
NEVER retried automatically (could create duplicates); only one run of a workflow at a time.
**Not tested on a real PC:** creating the Windows task (`schtasks`), finding the program's window, the Windows reading in
`inspect`. The rules around them are tested. First try: `--every 5` on the harmless Notepad test, watch it.

## Presenting / training with sample data (Stage 9)
`run.bat demo` (about 1 minute) writes an INVENTED firm, 6 invented staff, 10 days and about 1,000 drawn screenshots of an
invented accounting program into a separate folder (C:\ProgramData\AIDigitalWorkforceDemo). It never touches real recordings
and refuses to overwrite any folder that is not a demo folder. The analysis you then see (process groups, performance,
suggestions, workflows) is produced by the real code. Open it with `run.bat viewer --demo` (no administrator needed; a
SAMPLE DATA tag shows at the top). Run `run.bat demo` again any time for a fresh copy.

## Known limits (please read)
- An employee can end their own agent process. They cannot stop/uninstall the service or change settings. The service notices within ~1-2 minutes, restarts the agent and raises an alert (`run.bat alerts`). See ARCHITECTURE.md §4.
- Performance reports show differences, not causes: a slower week can come from harder cases, training duty or waiting on others. Real-data tuning of the pause levels is still needed.
- Screenshots can contain on-screen secrets in non-excluded windows.
- The viewer is read-only and needs Administrator rights on Windows; each opening is written to the audit log.

## Manual acceptance checklist (do on a test PC first)
- [ ] `install.bat` finishes; `run.bat selftest` all PASS
- [ ] Reboot: `sc query AIDWService` shows RUNNING before anyone logs in
- [ ] Log in as a **standard** user: notice appears; `run.bat` shows the agent running
- [ ] As that user, `sc stop AIDWService` is refused (Access denied)
- [ ] Use Excel/Tally/Notepad for a few minutes: `run.bat timeline` lists them with correct times; screenshots appear
- [ ] Open a KeePass/“password” window: no screenshot, title shows `[excluded]`
- [ ] Lock (Win+L) and unlock: `locked`/`unlocked` events, no screenshots in between
- [ ] End `pythonw.exe` in Task Manager: within ~2 minutes it restarts and an alert appears

## Uninstall
Run `scripts\uninstall.bat` as administrator. Recorded data stays until you delete `C:\ProgramData\AIDigitalWorkforce`.

## For developers
`pip install -r requirements-dev.txt` then `python -m pytest`. Architecture: ARCHITECTURE.md.
