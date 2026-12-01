# RiskPulse: project map, the 32 tests, and the step-by-step build

## 1. Where is everything? (inside the unzipped `riskpulse_ai` folder)

| What | File or folder | What it is |
|---|---|---|
| **Problem statement** | `README.md` ("The problem", "How the loop works"); also pages ① and ⑤ of the app | The gap, the loop, results, limits |
| **Input data** | `demo_data/northgate_dummy_data.xlsx` | One workbook, 24 sheets, fictional company |
| **How the data was made + answer key** | `make_demo_data.py`, `docs/ANSWER_KEY.md` | What was planted, and what the tool must find |
| **Processing** | `riskpulse/` (`config.py`, `loader.py`, `tests.py`, `engine.py`) | Rules, the 32 tests, the cycle, the proposals |
| **Visuals** | `riskpulse/graphs.py` | Moving heat map, network graph, leave-versus-activity timeline |
| **Outputs** | `riskpulse/report.py` and `sample_output/` | Excel, Word, HTML, CSV, alert log |
| **The app you demo** | `app.py` | Seven pages that follow the loop |
| **Proof it works** | `tests_answer_key.py`, `tests_app.py`, `check_offline.py` | 24 answer-key checks, full-loop UI test, offline proof |
| **Command line** | `run_riskpulse.py` | Same engine without a screen (scheduler / n8n) |
| **Pocket app (Day 4 web app)** | `pwa/`, `riskpulse/pwa.py`, `export_pwa_data.py`, `serve_pwa.py`, `tests_pwa.py`, `docs/POCKET_APP.md` | Installable, offline dashboard (HTML front end, Python back end), local hosting, GitHub Pages steps |
| **GitHub upload helper** | `prepare_for_github.py`, `docs/GITHUB_UPLOAD.md` | Clean upload copy with limit checks |
| **Your recording guide** | `docs/PLAYBOOK.md` | Two-day plan, video script, jury questions, ICAI GPT use |

## 2. Inputs (all fictional, one workbook, 24 sheets)

| Group | Sheets (rows) |
|---|---|
| Assurance | **Risks** (12: register with owner, likelihood, impact, last tested), **AuditPlan** (12 engagements: quarter, priority, hours) |
| HR | Employees (62, with exit dates), Leave (81), Delegations (1), Payroll (734), Badge (734) |
| Finance | Vendors (40), VendorChanges (14), POs (136), Payments (149), Expenses (154) |
| Operations | InvAdjustments (44), StockCounts (4), SalesOrders (162), CreditNotes (14), Licences (7) |
| IT and security | Users (19: rights, primary approver roles, compensating controls), **Accounts** (28: type, privileged, MFA, exceptions, status), **AccessLog** (1,645 logins) |
| Data protection | **DataAccess** (43 views and exports), **Incidents** (9), **DSR** (14 data-subject requests), **Retention** (7 datasets) |

## 3. The 32 tests: rule, parameter and data checked

Every test reads **every row** of the sheets it names (no sampling). **Type**: *Control* = a control signal (11 tests); *Forensic* = a forensic indicator (21 tests). Controls show where the door is unlocked; forensics shows whether anyone walked through. Parameters are in `config.Params` (28 settings; the sidebar exposes 9).

**Baseline: one source (15)**

| Test | Type | Rule and parameters | Data checked | Demo result |
|---|---|---|---|---|
| B1 | Control | Vendor bank change without call-back verification | VendorChanges (14) | 2 flagged |
| B2 | Forensic | POs at 90–100% of the 10,000 limit, same buyer and vendor, within 14 days, at least 3 | POs (136) | 1 burst, 6 POs, 57,400 |
| B3 | Forensic | Same vendor and amount paid twice within 14 days | Payments (149) | 1, 6,200 |
| B4 | Forensic | Two active employees paid into one bank account | Employees (62) | 1 account |
| B5 | Forensic | Write-offs of 5,000 or more | InvAdjustments (44) | 2 posters, 8 write-offs |
| B6 | Control | Conflicting rights (5 pair rules); cleared if a compensating control is documented | Users (19) | 2 flagged, 1 cleared |
| B7 | Control | 3 or more credit-limit overrides for one customer | SalesOrders (162) | 1 customer, 82,200 |
| B8 | Forensic | Duplicate expense claim (same person, date, amount, merchant) | Expenses (154) | 2 claims, 800 |
| B9 | Control | Licence expired or due within 60 days | Licences (7) | 0 (clean) |
| **B10** | Control | Privileged or contractor account with no MFA; cleared by a documented exception | Accounts (28) | 2 flagged, 1 cleared |
| **B11** | Forensic | 8 or more failed logins within 15 minutes; severity 3 if a success follows within 30 minutes | AccessLog (1,645) | 1 burst |
| **B12** | Forensic | Export of 1,000 or more personal records with no approved ticket | DataAccess (43) | 2 exports, 20,500 records |
| **B13** | Control | Data-subject request answered after its due date; cleared by a documented extension | DSR (14) | 3 late, 1 cleared |
| **B14** | Control | Personal data held past its retention period; cleared by a legal hold | Retention (7) | 2 datasets (850 records), 1 cleared |
| **B15** | Control | Personal-data incident notified to the regulator more than 72 hours after detection | Incidents (9) | 1 (INC-09, 171 hours) |

**Standard: two sources joined (8)**

| Test | Type | Rule and parameters | Data checked | Demo result |
|---|---|---|---|---|
| S1 | Control | Bank change made by a user outside Finance | VendorChanges + Employees | 1 |
| S2 | Forensic | Payment to the new account within 7 days of the change | VendorChanges × Payments | 2 changes, 75,900 |
| S3 | Forensic | Paid with 3 or more months of zero badge days | Payroll (734) + Badge (734) | 2 people, 47,800 |
| S4 | Forensic | Write-off of 2,500 or more by someone who handles the goods | InvAdjustments + Users | 1 user, 38,600 |
| S5 | Forensic | Override order reversed by 80% or more of credit notes within 45 days | SalesOrders + CreditNotes | 1 customer, 82,200 |
| **S6** | Control | Active account of a person who has left | Accounts + Employees | 2 accounts |
| **S7** | Forensic | Privileged login from a place the account has never used (after 10 prior logins) | AccessLog + Accounts | 1 |
| **S8** | Control | Bulk export by an account outside the data's owning departments (CRM: Sales; HRIS: HR; Payroll: HR or Finance; contractors never) | DataAccess + Accounts + Employees | 1 |

**Deep: three or more sources joined (9)**

| Test | Type | Rule and parameters | Data checked | Demo result |
|---|---|---|---|---|
| D1 | Forensic | Bank change approved by a non-primary approver while the primary was on leave; cleared if a written delegation and call-back exist | VendorChanges + Leave + Delegations + Users | 1 flagged, 1 cleared |
| D2 | Forensic | Vendor bank account equals an employee's salary account | Vendors + VendorChanges + Employees | 1 |
| D3 | Forensic | Near-limit PO burst approved by a non-primary approver while the primary was on leave | POs + Leave + Users | 1 burst, 57,400 |
| D4 | Forensic | Zero attendance 3 or more months: leave covering under 80% = ghost profile; 80% or more = cleared | Payroll + Badge + Leave + Employees + Vendors | 1 flagged (31,000), 1 cleared |
| D5 | Forensic | 2 or more write-offs at night (22:00 to 04:59) within 5 days before a stock count, by a goods handler | InvAdjustments + StockCounts + Users | 1 user, 38,600 |
| **D6** | Forensic | Successful login after the owner's exit date | AccessLog + Accounts + Employees | 1 |
| **D7** | Forensic | Login to ERP, CRM, HRIS or Payroll while the owner is on leave, at night or from a new place | AccessLog + Accounts + Leave | 1 account |
| **D8** | Forensic | Bulk export within 6 hours of a login from a new place, after a failed-login burst, or while the owner was on leave | DataAccess + AccessLog + Leave + Accounts | 2 exports |
| **D9** | Forensic | Personal-data incident detected more than 7 days after the linked bulk export | Incidents + DataAccess + AccessLog | 1 (12 days) |

Proposal rules (not tests): a severity-3 finding adds one likelihood step; money exposure at or above 25,000 **or** 1,000 personal records adds one step; nothing found cools one step; likelihood is capped at 5; evidence already counted is not counted again. Rating bands: Low 1–7, Medium 8–14, High 15–19, Critical 20–25.

## 4. Processing: one cycle, in order

1. **Planner** (`engine.plan_tests`): residual score → depth → which of the 32 tests may run. Every risk keeps its baseline tests.
2. **Tester** (`tests.py`): runs the allowed tests.
3. **Clearer**: a deeper test can clear a shallower flag, and the reason is recorded.
4. **Case builder**: links findings that share an account, vendor or acting person (approvers link weakly), counts money and personal records once per underlying transaction, writes the story, questions for management and next audit steps.
5. **Alert maker**: CRITICAL/HIGH for severe connected cases, DUE when testing frequency has lapsed, GAP when a risk has no automated test. Written to a local log.
6. **Proposer**: proposes likelihood changes and an audit-programme refresh. **People approve.**
7. **Next cycle**: approved ratings change the depth, so previously held-back tests can run.

## 5. Outputs

On screen: the moving heat map, test plan, findings with reasons, cases, alerts, proposals, programme before/after. As files: Excel workpaper (live formulas), Word memo, HTML dashboard, CSV, alert log.

Demo result: cycle 1 has 12 cases (USD 250,700; 21,350 personal records); cycle 2 has 10 cases (USD 215,400; 21,350 records), with the main case growing from 9 to 13 linked findings and two false alarms cleared with reasons.

## 6. What was used

| Type | Item | Used for |
|---|---|---|
| Language | Python | Everything |
| Libraries | Streamlit · pandas · Plotly · openpyxl · python-docx | App · data · charts · Excel · Word |
| AI (build time only) | Claude (in chat) | Wrote the code and tests, using fictional data only. **No AI is used when the tool runs** |
| Data | Generated by `make_demo_data.py` | No real or client data, no external datasets |
| Network | None at run time | The app talks only to your own laptop (localhost) |
| **Not used** | Lovable, Google AI Studio, Antigravity, Supabase, n8n, Tally MCP, computer vision, offline LLMs, an Android APK | Not part of this build (the pocket app is hand-coded HTML/JavaScript) |

## 7. Step by step: how the project was done

1. **Defined the idea.** A closed loop: risk register → forensic depth → findings → register proposals → audit-programme refresh. Dropped "no tool exists" and "finds unknown patterns" as claims a jury could challenge.
2. **Chose the sector.** A manufacturing and trading company, because HR, Finance, IT and Operations records naturally produce cross-source patterns and every CA audits one.
3. **Designed the answer key before any code.** One connected network, standalone items, decoys and near misses, so the tool could be tested honestly.
4. **Generated the data** (`make_demo_data.py`) and **wrote the rules** (`config.py`).
5. **Wrote the first 19 tests** (`tests.py`), ran each alone against the data, then built the cycle (`engine.py`): planner, clearer, case builder, alerts, proposals, programme refresh.
6. **Tested against the answer key.** Testing caught two problems of mine, which I fixed: two planted POs had identical amounts and triggered the duplicate-payment test by accident, and a separator in the "already counted" memory broke the signatures so old evidence was counted as new.
7. **Built the visuals** (`graphs.py`), the reports (`report.py`) and the app (`app.py`), with approval gates and a change log.
8. **Extended it to IT security and data protection:** added risks R11 and R12, six data sheets (accounts, access log, data access, incidents, data-subject requests, retention) and 13 tests. The new data was generated with a separate random generator so the original data stayed identical, and every original test was checked to return the same results as before. The cyber evidence joins the fraud case through the IT admin account.
9. **Added personal-record counts** beside money exposure, since a breach is measured in records, not currency, and a **currency label** (USD default; OMR and others selectable; amounts are not converted).
10. **Tested again:** 24 answer-key checks, a headless click-through of both cycles, and the offline proof. The extension exposed one stale assumption: the UI test had the old count of approvals hard-coded; it now derives it.
11. **Built the pocket app (Day 4).** A dependency-free web app in `pwa/`: renderers that draw the heat map, relationship network and leave timeline as SVG; tabs for the register, programme and alerts; decisions saved on the device; a manifest, icons and service worker so it installs and works offline. The programme rule was moved into one function (`audit_outcome`) so the app reuses Python's logic instead of rewriting it. Tests: charts rendered as images and checked, all 45 charts validated, a 15-step click-through in a simulated browser, and a check that the app files name no external address. The tests exposed two real gaps, a case with no questions for management and a case drawn as unconnected dots, which I fixed.
12. **Wrote the documentation** and packaged the zip.

## 8. What was verified and what was not

Verified here: the 24 answer-key checks, the full-loop headless UI test, the offline proof, the app server starting with no network, Excel formulas recalculating cleanly.
Not verified: how the Streamlit charts and the pocket app look in a real browser or on a phone (the pocket app's charts were checked as images and its logic in a simulated browser); the service worker's offline behaviour; GitHub Pages publishing; behaviour on Python 3.14 (tested on 3.12).
