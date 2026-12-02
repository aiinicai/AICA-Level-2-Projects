# Tally -> Cashflow sync: how to run

## 1. One-click demo (no Tally needed) - 2 minutes
```
pip install openpyxl
python run_demo.py            (Windows: double-click run_demo.bat)
```
It copies the anonymised cashflow, starts a mock Tally, runs the sync, "posts" three more vouchers, syncs again, and
prints the before/after Consolidated figures. If LibreOffice is installed it also runs the independent verification.
Open `demo_output/Cashflow_LIVE.xlsx` and look at the tabs **Tally_Summary, Tally_Feed, Tally_Exceptions, Tally_Sync_Log**,
then at **Unit A (Categorywise)** rows *Trade Payables / Freelancers / Admin Costs*.

## 2. Tests
```
python -m unittest test_engine -v                  # 15 engine tests, no extras needed
python verify_sync.py --original <original.xlsx> --linked <linked.xlsx>     # needs LibreOffice
```

## 3. Connect to your real Tally (one-time set-up, about 30 minutes)
1. In TallyPrime enable the HTTP server (default port 9000). Depending on release this is under
   *Help > Settings > Advanced Configuration* or *Exchange > Data Synchronization*. Keep the company loaded.
   Reference: https://help.tallysolutions.com/xml-integration/ and https://help.tallysolutions.com/pre-requisites-for-integrations/
2. Edit `config.json`: `tally.url`, and the `companies` map (exact Tally company name -> Unit A / B / C).
3. Test the connection and read one company:
   `python tally_cashflow_sync.py --workbook Copy_of_cashflow.xlsx --output test_out.xlsx --source tally --dry-run`
4. **Validate the field names once.** The voucher request in `voucher_request()` asks Tally for ledger entries and bill
   allocations (including `BillCreditPeriod`). Tally releases differ slightly in these names. Use *Tally Connector*
   (in TallyPrime Developer) to send the request and compare the response with `3_Example_Files/sample_tally_response_UnitA.xml`.
   The parser already accepts both `ALLLEDGERENTRIES.LIST` and `LEDGERENTRIES.LIST`. If a field differs, change the FETCH list only.
5. Run on a **copy** of the cashflow first. Then agree `Tally_Feed` to Tally's Bills Payable report for one unit.

**No HTTP access?** Export the vouchers to CSV in the layout of `3_Example_Files/tally_export_example.csv` and run with
`--source csv --csv your_file.csv`. The engine and the workbook update are identical.

## 4. Daily use
```
python tally_cashflow_sync.py --workbook "C:\Finance\Cashflow\Consolidated_Cashflow.xlsx" --source tally
```
* Close the workbook in Excel first (the script says so if the file is locked).
* A timestamped backup is saved to `backups/` before every write.
* If any company cannot be read, the sync **stops without changing the workbook** (override: `--allow-partial`).
* Schedule it: Windows Task Scheduler -> action = `sync_now.bat` (edit the paths inside), trigger = e.g. hourly 08:00-18:00.

## 5. Optional AI classification
Rules classify most vouchers. For the rest, `--ai-classify` asks Claude (prompt: `2_Prompt_Files/02_classification_prompt.md`).
`pip install anthropic`, set `ANTHROPIC_API_KEY`. Only the ledger names and narration are sent; the party name is not
(`ai.send_party_name` = false). Anything below 0.7 confidence stays "defaulted - review". This path was tested with a stub
in `test_engine.py`; it has not been exercised against the live API in the build environment.

## 6. Files
| File | Purpose |
|---|---|
| `tally_cashflow_sync.py` | The sync (read Tally -> recognise -> classify -> date -> write workbook) |
| `config.json` | Companies, credit days, category rules, horizon |
| `mock_tally_server.py`, `mock_data.py` | Test double for Tally + 21 dummy vouchers (each tagged with the case it proves) |
| `run_demo.py` | One-click demo |
| `test_engine.py`, `verify_sync.py` | Unit tests + independent workbook tie-out |
| `sync_now.bat` | Scheduler template |

---

# 7. Weekly automated workflow (unattended)

`weekly_workflow.py` is the one command the scheduler runs each week:

1. **Waits for Tally** (5 tries, 2 minutes apart) - TallyPrime must be open with the companies loaded and the HTTP server on.
2. **Syncs** the master cashflow (backup first; stops without changing anything if a company cannot be read).
   If the workbook is open in Excel it retries 3 times, 15 minutes apart.
3. **Snapshots** the updated cashflow to `snapshots/Cashflow_<year>-W<week>_<date>.xlsx` (audit trail by week).
4. **Reports**: `reports/weekly_report_*.md` - open payables by unit and due month, new/settled/overdue, exceptions.
5. **E-mails** the report (optional) and always writes a log to `logs/`.

Exit codes: 0 ok, 2 Tally unreachable / company unreadable, 3 workbook locked, 4 e-mail failed (sync itself fine).

### Set-up on the PC/server where TallyPrime runs (about 20 minutes)
1. **Tally starts ready.** In TallyPrime: F1 (Help) > Settings > Startup > select the three companies to load on startup
   (https://help.tallysolutions.com/?p=133089). Keep the HTTP server enabled (section 3 above). Keep Tally open or log in to the PC before the run time.
2. **Edit `config.json` > `weekly_workflow`**: set `workbook` to the real master cashflow path (a local or synced folder), and the
   snapshot/report/log/backup folders.
3. **Test by hand** on a copy of the cashflow: `python weekly_workflow.py --workbook "D:\Copy\Cashflow.xlsx"`. Read the report and log.
4. **Schedule it**: `powershell -ExecutionPolicy Bypass -File .\install_weekly_task.ps1 -DayOfWeek Monday -Time 08:00`
   (creates a weekly task that also runs at the next opportunity if the PC was off). Test: `Start-ScheduledTask -TaskName "Cashflow Weekly Tally Sync"`.
   The task runs while you are logged on, because TallyPrime is a desktop application. `uninstall_weekly_task.ps1` removes it.
   *The PowerShell scripts were not run on Windows in the build environment: do the manual test in step 3 and the "Start-ScheduledTask" test.*
5. **E-mail (optional)**: set `notify.enabled` true, fill the SMTP details, and put the password in the environment variable named by `password_env`
   (never in config.json). Only the report text is sent, not the workbook.

### Try it without Tally
`python run_weekly_demo.py` simulates two weekly runs (mock Tally), prints week 2's report and runs the verification.
`python -m unittest test_weekly -v` tests: success, week-on-week change, Tally down (workbook untouched), Excel lock (retry), e-mail success/failure.

### Why it runs on the Tally PC, not in the cloud
Tally listens on a local port (localhost:9000). A cloud service cannot reach it unless you expose Tally through a tunnel, which adds a security risk
for little gain. The workflow therefore runs on the machine that already has Tally and the workbook.

## 8. Running the weekly workflow from n8n (alternative to Task Scheduler)
See `n8n/README_N8N.md`. Import `n8n/n8n_weekly_cashflow_workflow.json`, start n8n with `n8n/start_n8n.bat`, set the SMTP credential and publish. n8n only schedules and notifies; the Python engine does the update, so use either Task Scheduler (section 7) or n8n, not both.

## 9. Demo companies in a real TallyPrime
`DEMO_COMPANY_SETUP.md` and `load_demo_companies.py` fill three empty demo companies (created by hand) with the same dummy ledgers and vouchers, so the whole chain can be shown against a live Tally instead of the mock. `--dry-run` only writes the XML.

## 10. Laptop demo with the mock Tally
`DEMO_RUNBOOK_LAPTOP.md` explains how to run the whole chain (mock Tally, weekly workflow, n8n) on one laptop for the video: `demo_reset_and_start.bat`, `demo_week2_restart_mock.bat`, `n8n\n8n_demo_workflow_mock_tally.json` and `n8n\start_n8n_demo.bat`.

## 11. n8n on Windows: the HTTP bridge and the one-click demo
On some Windows PCs n8n's Execute Command node runs but returns no output. Use the bridge instead:
- `engine_server.py` is a tiny local service (127.0.0.1:9300, this PC only) that runs `weekly_workflow.py --n8n` when n8n calls it; `start_engine_bridge.bat` starts it.
- `n8n\n8n_demo_workflow_HTTP_bridge.json` (demo, mock Tally on port 9201) and `n8n\n8n_weekly_cashflow_workflow_HTTP_bridge.json` (production) use an HTTP Request node instead of Execute Command.
- **One click for the demo:** extract the ZIP to a short local folder (for example `C:\Demo`), open `4_Executable_Files` and double-click `START_DEMO.bat`. It resets the demo workbook, starts the mock Tally and the bridge, loads the workflow into n8n, starts n8n and opens http://localhost:5678. Then click "Week 1 - click to run"; for week 2 run `demo_week2_restart_mock.bat` and click "Week 2 - click to run". `STOP_DEMO.bat` stops everything.
- Tests: `python -m unittest test_engine test_weekly test_loader test_bridge` (40 tests).
