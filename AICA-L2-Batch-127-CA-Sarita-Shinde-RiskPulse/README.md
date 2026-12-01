# RiskPulse Forensic Engine

**Risk-directed forensic analytics: the risk register decides how deep the forensic tests go, the findings flow back into the register, and the audit programme refreshes.**

AICA Level 2 capstone project · Author: CA Sarita Shinde, Membership No. 123952, Batch 127

> All companies, people and figures in this repository are **fictional demo data**. Findings are indicators for a Chartered Accountant to inquire into. They are not conclusions about any person.

## The problem

Internal auditors keep a risk register and build the audit programme from residual risk. But the register is a static document, forensic tests usually look only for known red flags in one data source at a time, and nothing carries what the tests find back into the register or the programme. Patterns that span HR, finance, IT, operations and data protection (for example, a new bank account that appears only while the key approver is on leave, and that is a buyer's salary account; or a contractor's VPN account that fails 14 logins at 3 a.m., then exports 18,400 customer records) stay invisible, because no single report shows them.

RiskPulse closes the loop on the auditor's own laptop.

## How the loop works

1. **Register sets the depth.** Each risk's residual score (likelihood × impact) sets its testing depth: Low = *Baseline* (single-source red flags, annual), Medium = *Standard* (two sources joined, quarterly), High/Critical = *Deep* (three or more sources joined, monthly). Every risk keeps its baseline tests, so low risk never means no testing.
2. **Tests run at that depth.** 32 fixed Python tests (15 baseline, 8 standard, 9 deep) across 12 risks, including **cybersecurity** (R11) and **personal-data protection** (R12). Each test is tagged a **control signal** (11 tests) or a **forensic indicator** (21 tests).
3. **Deeper tests clear shallower flags.** A flag is cleared only with a recorded reason (a written delegation, approved sick leave, a documented MFA exception, a legal hold).
4. **Findings connect into cases.** Findings that share an account, vendor or acting person become one case, with a narrative, a network graph and a timeline of activity against approver leave.
5. **Alerts** go to a local log file (never emailed).
6. **Register proposals.** RiskPulse proposes likelihood changes with reasons and evidence. The risk owner and the Head of Internal Audit approve or reject each one; every change is logged. It cools a risk when tests find nothing, and ignores evidence it has already counted.
7. **Audit programme refresh.** Priority, quarter and hours follow the approved ratings; special reviews are added for severe connected cases; low-risk areas are pushed later, never dropped.
8. **Run the next cycle.** The higher ratings unlock deeper tests, which reveal what the first cycle could not.

## Control signals and forensic indicators

Every test carries one of two tags, shown in the app, the workpaper and the CSV:

* **Control signal**: a control is missing or did not operate (for example no call-back on a bank change, no MFA, a late breach notice, conflicting access rights).
* **Forensic indicator**: the data shows what happened and who is connected (for example POs kept just under a limit, a vendor account that is an employee's account, a login at 2 a.m. while the owner was on leave, 18,400 records exported).

Controls show where the door is unlocked; forensics shows whether anyone walked through. When a case pairs both, it is tagged **"Control gap with evidence of misuse"**: the weak control and the evidence that it was exploited sit in the same story, and that is what moves a risk rating.

How this differs from controls testing (ICOFR-style): it reads **every record, not a sample**; it joins **different sources** (HR, finance, IT, data protection) to find behaviour no single report shows; it **connects people, accounts and vendors** into one case and counts the exposure once; and it **clears flags only with a recorded reason**. Of the 32 tests, 11 are control signals and 21 are forensic indicators, which we state openly.

## What is tested (12 risks, 32 tests, 24 data sheets)

Vendor bank changes · purchase-order splitting · duplicate payments · payroll and ghost employees · inventory write-offs · conflicting access rights · credit-limit overrides · expense claims · licences · **account security (MFA, failed-login bursts, leavers' accounts, logins from new places or while the owner is on leave)** · **data protection (unapproved bulk exports, late data-subject requests, over-retention, late breach notification and detection)**. The full list with each rule and the data it checks is in [docs/PROJECT_MAP.md](docs/PROJECT_MAP.md).

## Result on the demo company (Northgate Manufacturing & Trading Ltd, fictional)

| | Cycle 1 | Cycle 2 (after approved changes) |
|---|---|---|
| Tests that ran | 24 of 32 | 32 of 32 |
| Findings flagged / cleared with a reason | 31 / 4 | 38 / 8 |
| Connected cases | 12 | 10 |
| Money exposure (USD, label only) | 250,700 | 215,400 |
| Personal records involved | 21,350 | 21,350 |

Cycle 2 reveals the cross-source patterns, removes two false positives with recorded reasons, and the main case grows from 9 findings to 13 across six risks, with cyber evidence (an admin account with no MFA, used from a new place at 02:14 on the night of the bank change) joining the fraud story. The planted items and expected results are in [docs/ANSWER_KEY.md](docs/ANSWER_KEY.md). This proves the logic on test data; it is not an accuracy claim for real books.

## Look and feel

A blue and teal design. The banner is the RiskPulse heat map with a pulse line through it: **red dots come in from the left (risk in) and teal dots go out to the right (control out)**, while risks move up the grid. The navigation steps are large coloured tabs. The risk register is a colour-coded table (rating pills, score bars, depth badges) under four cards that count the Critical, High, Medium and Low risks. Teal means low risk, amber and orange rising risk, red critical. The same banner appears in the main app and the pocket app (`riskpulse/theme.py` draws it once). Nothing is loaded from the internet: no web fonts, images or scripts.

## Pocket app: installable, offline web app (Day 4)

`pwa/` holds a progressive web app for the Audit Committee or the approver: heat map, connected cases with network and timeline charts, register proposals and programme changes to approve, alerts, and an export of the decisions. Plain HTML, CSS and JavaScript, no libraries, no cloud database, no network calls; decisions are saved on the device. Python is the back end that writes its data.

```bash
python export_pwa_data.py     # refresh the data from the engine
python serve_pwa.py           # local hosting at http://localhost:8000 (install it from the browser)
```

It can also be published free on GitHub Pages. See [docs/POCKET_APP.md](docs/POCKET_APP.md) for the install and deployment steps and an honest Day 4 mapping (built with AI assistance, not Lovable; Supabase not used by design; Android APK not built).

## Currency

Amounts default to **USD**, a neutral label for a global audience. Choose OMR, AED, SAR, INR, GBP or EUR in the sidebar. This changes the label only: the demo amounts are dummy and are not converted.

## Privacy by design

* **No data leaves the laptop.** Python reads one Excel workbook from a folder on this computer and writes the reports there. The app runs on `localhost`.
* **No AI runs inside the tool, and no data is ever given to an AI platform.** Every finding is a fixed Python rule that can be re-performed in Excel. AI only helped write the code, using fictional data.
* **Independence respected.** The tool proposes; people decide; every decision is logged.
* **You can prove it.** `python check_offline.py` scans the code for networking or AI-service imports, then runs both cycles, all reports and the full app with all network access blocked. You can also simply switch Wi-Fi off.
* Streamlit usage statistics are switched off in `.streamlit/config.toml`. Files are fingerprinted (SHA-256).

## Run it (Windows)

**Easiest:** extract the zip, open the `riskpulse_ai` folder (the one that contains `app.py`), and double-click **`START_HERE.bat`**. For the pocket app, double-click **`START_POCKET_APP.bat`**. No typing needed.

Or from a terminal opened inside that folder:

```bash
pip install -r requirements.txt
streamlit run app.py --browser.gatherUsageStats false
```

Press **Load**, then **Run forensic cycle 1**, and follow the numbered pages. Command line (for Task Scheduler or n8n):

```bash
python run_riskpulse.py demo_data/northgate_dummy_data.xlsx --approve-all --out output
```

Self-checks: `python tests_answer_key.py` (24 checks against the answer key), `python tests_app.py` (headless full-loop UI test), `python tests_pwa.py` (pocket app), `python check_offline.py` (no network used). Regenerate the data with `python make_demo_data.py`. To use your own data, copy the sheet and column layout of `demo_data/northgate_dummy_data.xlsx`, keep it on your computer, and choose **A workbook on this computer** on page ①.

## Outputs

| File | For |
|---|---|
| Excel workpaper | Risk register with proposals (live formulas), test plan, findings, cases (with personal-record counts), alerts, audit-programme before/after, change log, evidence fingerprints |
| Word memo | Assurance update for the Audit Committee with sign-off lines |
| HTML dashboard | One self-contained page with the heat map, networks and timelines; opens on a phone or can be published on GitHub Pages |
| CSV | Findings, ready for a dashboard in The Bricks |
| Alert log | Plain text, local |
| Pocket app | `pwa/`: installable, offline dashboard with decisions saved on the device; data from `export_pwa_data.py` |

Samples for the demo company are in `sample_output/`.

## How it maps to the five days

| Day | Used in this project | Status |
|---|---|---|
| 1 · AI agents, prompting, data confidentiality and governance | A six-agent pipeline (Planner → Tester → Clearer → Case builder → Alert maker → Proposer) with human approval gates; confidentiality designed in: no AI at run time, everything local, offline proof | Built |
| 2 · Bricks | CSV is dashboard-ready | Export built |
| 3 · Python | The whole engine, app and reports, written with AI assistance (Claude). Antigravity was not used to build it | Built |
| 4 · Full-stack web app, PWA, local hosting, deployment | **Pocket app** (`pwa/`): HTML front end with a Python back end, installable and offline (manifest, service worker), local hosting with `serve_pwa.py`, ready for GitHub Pages. Not built with Lovable or Google AI Studio; Supabase not used (privacy); Android APK not built | Built; web deployment is a documented step |
| 5 · n8n, Tally MCP | `run_riskpulse.py` is ready to be called by a scheduler or n8n; a ledger feed from Tally by MCP is the next step | Hook built; MCP is roadmap |

## Limitations (stated plainly)

* Rule-based: it finds the cross-source patterns it has been written to look for; it does not discover unknown ones.
* Findings are indicators needing inquiry. Fraud, or a breach, cannot be proven from records alone.
* Risk R09 (production cost) has no automated tests; RiskPulse flags the gap rather than hiding it.
* The pocket app stores decisions on one device (no sharing) and does not re-run the engine; Supabase and an Android APK are not part of it.
* The demo uses one workbook; a live version needs exports from each system in the same layout (the access log, in particular, must come from your identity system).
* Breach-notification and data-subject deadlines are parameters, not legal advice: set them to your regulator's rules.
* The proposal rules (severity, materiality, one step per cycle) are transparent and adjustable but are policy choices, not truths.

## Roadmap

More deep tests (production yield, treasury, change management, backups) · scheduled monthly runs with n8n · ledger feed from Tally by MCP · fuzzy matching of name variants · scanned-document evidence by computer vision.

## Built with

Python · Streamlit · pandas · Plotly · openpyxl · python-docx. Written with AI assistance (Claude) using fictional data only, then reviewed and tested by the author. No AI is used when the tool runs.

## How many cycles does the demo have?

Three. Cycle 1 runs the baseline tests. You approve the register changes (page 5) and the programme changes (page 6), press Apply, and cycle 2 runs all 32 tests. You approve again and press Apply, and cycle 3 finds the same results and proposes nothing: the app shows **Settled** and offers **Go to Reports**. Anything you leave unapproved is proposed again in the next cycle, so approving only some changes in a round means more cycles.
