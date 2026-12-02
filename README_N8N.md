# Building the weekly Tally -> Cashflow workflow on n8n

## Design in one paragraph
n8n is the **scheduler, orchestrator and notifier**. The tested Python engine (`weekly_workflow.py`, which calls `tally_cashflow_sync.py`) does the actual work: read Tally, classify and bucket payables by due date, update the cashflow workbook, snapshot it, and build the weekly report. n8n calls it every Monday, reads the result and e-mails the report (or a failure alert). The workbook is edited in place by Python because n8n's spreadsheet nodes cannot update a formatted workbook with its existing formulas.

```
Every Monday 08:00 ─┐
                    ├─> Execute Command ─> Parse result ─> Update succeeded? ─ yes ─> E-mail weekly report
Run now (manual) ───┘   (Python engine)                                      └─ no ──> E-mail failure alert
```

## Prerequisites (on the PC that runs TallyPrime)
1. TallyPrime installed, licensed, with the Unit A/B/C companies loaded and Tally's HTTP/XML port enabled (default 9000). Tally must be open when the workflow runs.
2. Python 3.9+ with `pip install -r requirements.txt` (openpyxl).
3. Node.js (current LTS), then in a Command Prompt: `npm install -g n8n`.
4. The capstone `4_Executable_Files` folder copied to `C:\Finance\CashflowSync`, with `config.json` edited (Tally URL, company names, `weekly_workflow.workbook` = path of the real master cashflow).

Run the engine once by hand first: `python weekly_workflow.py` must finish with "OK - cashflow updated" before n8n is added.

## Build steps
1. **Start n8n with the required settings.** Run `start_n8n.bat` (in this folder). It sets:
   - `N8N_ENABLE_EXECUTE_COMMAND=true` and `NODES_EXCLUDE=[]`. From n8n 2.0 the Execute Command node is blocked by default; `NODES_EXCLUDE=[]` clears the block list.
   - `GENERIC_TIMEZONE=Asia/Muscat`. n8n's default timezone is America/New_York, so without this the schedule fires at the wrong hour.
2. Open http://localhost:5678 and create the owner account.
3. **Import the workflow:** Workflows > the menu next to "Create workflow" > *Import from file* > `n8n_weekly_cashflow_workflow.json`.
4. **Edit the Execute Command node.** Command (Windows, runs in `cmd`):
   `cd /d "C:\Finance\CashflowSync" && python weekly_workflow.py --n8n`
   Change the folder to where you copied the files. If `python` is not on the PATH, use the full path (for example `C:\Python312\python.exe`) or `py`.
   `--n8n` makes the engine print a `RESULT_CODE`/`RESULT_STATUS` line and the report between markers, and always exit 0, so n8n (not the exit code) decides the branch. It also stops the engine sending its own e-mail, to avoid duplicates.
5. **Create the e-mail credential:** Credentials > New > *SMTP* (host, port, user, password of the mailbox, for example your company Microsoft 365 or Gmail app password). Open both **E-mail** nodes, select the credential, and set From and To addresses. Credentials are not stored in the JSON, so this step is always manual.
6. **Check the schedule:** the Schedule Trigger uses cron `0 8 * * 1` (every Monday 08:00) and the workflow's timezone is Asia/Muscat (Workflow settings). Change the cron if you prefer another day or time.
7. **Test:** click *Execute workflow* with the manual trigger. Expected: the Execute Command node returns `RESULT_CODE=0`, Parse result shows `ok: true`, and the weekly report arrives by e-mail. Then stop Tally and run again: the failure alert must arrive instead.
8. **Publish** (called *Activate* in older versions) the workflow with the toggle/Publish button. A schedule only fires for a published workflow while n8n is running.

## Keeping it running
- n8n and TallyPrime must both be running at 08:00 on Monday, and the PC must be awake. Set a no-sleep power plan, auto-start TallyPrime with the companies loaded (F1 Help > Settings > Startup), and start n8n at logon (Task Scheduler "At log on" running `start_n8n.bat`).
- The master workbook must not be open in Excel at run time. The engine retries a locked file 3 times at 15-minute intervals, then reports it.
- Back-ups: the engine writes a timestamped copy of the workbook before each update (`weekly_demo\backups` by default; set a real path in `config.json`).
- Security: Execute Command can run any command on that PC. Keep n8n bound to localhost or the internal network, use a strong owner password, and do not expose port 5678 to the internet.

## Results of testing (sandbox, n8n 2.35.7, mock Tally)
| Scenario | Result |
|---|---|
| Import into n8n | Passed |
| Without the environment settings | Fails with "Unrecognized node type: n8n-nodes-base.executeCommand" (expected: the node is blocked by default) |
| Success: Tally up | Engine updated workbook, report built, routed to **E-mail weekly report** |
| Tally unreachable | Status "FAILED - Tally not reachable", routed to **E-mail failure alert** |
| Command cannot run (wrong folder or Python missing) | Status "The sync command did not finish", routed to **E-mail failure alert** with the shell error |

Not tested here: the Windows `cmd` shell, a live TallyPrime, and actual SMTP delivery (the sandbox has no mail server; the two e-mail nodes were replaced by placeholders for the run). Test these on the real PC (step 7).

## Sources
- n8n docs, block/enable nodes: https://docs.n8n.io/deploy/host-n8n/configure-n8n/security/block-specific-nodes
- n8n docs, timezone: https://docs.n8n.io/deploy/host-n8n/configure-n8n/basic-configuration/configuration-examples/set-the-timezone
- n8n docs, Schedule Trigger: https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.scheduletrigger/common-issues/


## Windows PCs where Execute Command returns nothing - use the HTTP bridge
On some Windows PCs n8n 2.x starts and imports the workflow, but its Execute Command node cannot launch Python or return its output (seen on the demo laptop: even `where python` printed nothing, and a file written by the command was never created). The HTTP Request node works on localhost, so the workaround is a tiny local program, `engine_server.py` (127.0.0.1:9300, this PC only), which runs `weekly_workflow.py --n8n` and returns the same text.

1. Start the bridge: run `start_engine_bridge.bat` (in `4_Executable_Files`). Leave its "Engine Bridge" window open.
2. Import `n8n_demo_workflow_HTTP_bridge.json` (demo, mock Tally on port 9201) or `n8n_weekly_cashflow_workflow_HTTP_bridge.json` (production) instead of the Execute Command versions. The Execute Command nodes are replaced by HTTP Request nodes; Parse result and the e-mail nodes are unchanged.
3. You no longer need `N8N_ENABLE_EXECUTE_COMMAND`; the bridge accepts only a date and a local Tally URL and runs a fixed command (no shell).

Tested on Linux with n8n 2.35.7: week 1 (OMR 84,797.500), week 2 (OMR 92,822.500, +8,025.000), Tally down (failure alert) and bridge not running (failure alert). Not yet tested on Windows.
