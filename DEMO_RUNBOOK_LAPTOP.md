# QUICK START (one double-click)
1. Extract the whole capstone ZIP to a short local folder, for example `C:\Demo` (not Google Drive, not a folder with a long name).
2. Open `C:\Demo\4_Executable_Files` and double-click **START_DEMO.bat**. It resets the demo workbook, starts the mock Tally and the engine bridge, loads the demo workflow into n8n, starts n8n and opens http://localhost:5678.
3. In n8n open the workflow named "... DEMO (mock Tally, HTTP bridge)" and click **Week 1 - click to run**; open the **Weekly report** node to read the report.
4. For Week 2 double-click **demo_week2_restart_mock.bat**, then click **Week 2 - click to run**.
5. Retake: double-click **STOP_DEMO.bat**, then **START_DEMO.bat** again. Close the workbook in Excel first.
Needs Node.js (the portable copy in Downloads is found automatically) and Python on the PATH.

---

# Demo runbook: everything on your laptop with the mock Tally

Nothing here touches your organisation's Tally or its data. The "Tally" is a small mock server (`mock_tally_server.py`) that answers like Tally does, with 21 dummy vouchers for three fictitious units.

## A. One-time set-up (about 15 minutes)
1. **Extract the capstone ZIP** to `C:\Users\<your name>\CashflowDemo` so that this exists: `C:\Users\<your name>\CashflowDemo\4_Executable_Files`. Keep it in your user folder, not Desktop or OneDrive, and no admin rights are needed. (The n8n demo workflow looks in `%USERPROFILE%\CashflowDemo`; if you use another folder, edit the two Execute Command nodes.)
2. **Python:** open Command Prompt and run `python --version`. If that fails, try `py --version`, and if you only have `py`, replace `python` with `py` in the two Execute Command nodes and in the `.bat` files. Then run `pip install --user openpyxl`.
3. **n8n (optional but this is the point of the demo):** it needs Node.js. If `node --version` fails, install Node.js LTS (its Windows zip download needs no admin rights; unzip it and add its folder to PATH for this window). Then run `n8n\start_n8n_demo.bat`. The first start downloads n8n and takes a few minutes; keep that window open. Open http://localhost:5678 and create the owner account.
4. In n8n: Workflows > menu > Import from file > `n8n\n8n_demo_workflow_mock_tally.json`.

## B. Before you record (every time)
1. Double-click `demo_reset_and_start.bat`. It resets the workbook (`weekly_demo\Cashflow_MASTER.xlsx`, plus `BEFORE_original_cashflow.xlsx` untouched) and opens the mock Tally window (week-1 data, port 9201).
2. Open `weekly_demo\BEFORE_original_cashflow.xlsx` in Excel for the "before" shot. Close `Cashflow_MASTER.xlsx` if it is open: the sync cannot write to a file that is open in Excel.
3. Do one dry run, then repeat step 1 to reset.

## C. During the recording
| Step | Action | Expect |
|---|---|---|
| Week 1 | In n8n click **Week 1 - click to run** (Execute workflow). Open the "Weekly report" node output. | `RESULT_CODE=0`; **17 open items, OMR 84,797.500**; a High exception for Vendor 311 (due Jan-28, outside the model). |
| Show the result | Open `weekly_demo\Cashflow_MASTER.xlsx`: tabs `Tally_Feed`, `Tally_Exceptions`, then the Unit A Trade Payables formula. | New rows, an Overdue row, a Settled row, double-count flags. |
| Week 2 | Double-click `demo_week2_restart_mock.bat` (restarts the mock with 3 extra vouchers). In n8n click **Week 2 - click to run**. | **OMR 92,822.500 open (+8,025.000)**, 2 new items, 2 settled. |
| Failure case | Close the "Mock Tally" window, click **Week 2** (or Week 1) again. | The Failure alert node runs: "FAILED - Tally not reachable". The workbook is untouched. |

The Schedule Trigger node (Every Monday 08:00) is in the workflow to show the weekly schedule; it is not published in the demo, so nothing runs on its own.

## D. If n8n will not run on your laptop
Run the same chain without n8n and say that n8n is the scheduler in production (the workflow file and its test results are in the ZIP):
- `python run_weekly_demo.py` runs both weeks and prints the weekly reports.
- Or run each step by hand: `python weekly_workflow.py --n8n --fast --as-of 2026-11-30 --tally-url http://127.0.0.1:9201`, then restart the mock with `--second-wave` and repeat with `--as-of 2026-12-07`.

## D2. n8n with the HTTP bridge (use this if Execute Command returns nothing on Windows)
1. Close old windows (Mock Tally, Engine Bridge, n8n) and the workbook in Excel.
2. Command Prompt: `cd C:\Users\User\CashflowDemo\4_Executable_Files`, then `demo_reset_and_start.bat` (resets the demo, starts the mock Tally, Week 1 data).
3. `start_engine_bridge.bat` (starts the bridge in its own window; leave it open).
4. In n8n (started from a fresh window with Node on the PATH): import `n8n\n8n_demo_workflow_HTTP_bridge.json`.
5. Click **Week 1 - click to run**: the nodes turn green; open **Run sync - Week 1**, then **Parse result** and the **Weekly report** node to read the report (17 open items, OMR 84,797.500).
6. Run `demo_week2_restart_mock.bat`, click **Week 2 - click to run**: OMR 92,822.500 (+8,025.000). Check the output says `vouchers read 24` inside the stdout.
7. Failure case: close the Mock Tally window and click Week 2 again: the **Failure alert** node runs and the workbook is unchanged.

## E. What was tested
The demo workflow was imported into n8n 2.35.7 on Linux and both branches were run against the mock: week 1 gave 17 items / OMR 84,797.500 and week 2 gave 18 items / OMR 92,822.500 (+8,025.000); the failure branch was tested earlier. **Not tested on Windows:** the `.bat` files, `cmd` handling of `%USERPROFILE%` inside n8n, and `npx` start-up. If one of them misbehaves, use the commands in section D.
