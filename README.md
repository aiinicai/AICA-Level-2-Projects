# Tally to Cashflow Automation - AICA Level 2 Capstone (Module C)

**Participant:** Hasna Gaffoor (Membership No. 212801), Finance Manager, Oman
**Currency / context:** a group of three units (A, B, C) reporting in Omani Rial (OMR); accounting in Tally; cashflow in Excel.

## What it does
Accountants post supplier invoices, freelancer bills and admin bills in Tally. Today those payables reach the cashflow workbook only when someone re-keys them. This project reads the open payables from Tally (XML over HTTP, read-only), works out each due date (the credit period recorded in Tally, otherwise invoice date + 30 days), and writes them into a feed tab of the Assistant Manager's existing cashflow workbook. The unit tabs pick them up through SUMIFS formulas, so the Consolidated cashflow updates by itself. Anything doubtful (due date outside the model, possible duplicate, overdue item, unrecognised category) goes to an exceptions tab for a person to review. A weekly run, scheduled with n8n or Windows Task Scheduler, produces a report.

## Folder guide (matches the capstone submission)
| Folder | Contents |
|---|---|
| `1_Project_Summary` | Project Summary document (problem, design, results, testing, limitations) |
| `2_Prompt_Files` | The prompts used with Claude and the human review checklist |
| `3_Example_Files` | Example output workbook, weekly report, sample Tally XML, test results |
| `4_Executable_Files` | The Python engine, weekly workflow, mock Tally, tests, n8n workflows, demo scripts |
| `5_Supporting_Data` | Anonymised cashflow workbook used as the input |

## Quick start
1. Install Python 3 and run `pip install -r 4_Executable_Files/requirements.txt`.
2. In `4_Executable_Files`, run `python run_weekly_demo.py` for the two-week demonstration against a mock Tally, or `python -m unittest test_engine test_weekly test_loader test_bridge` for the 40 unit tests.
3. For the n8n demonstration on Windows, see `4_Executable_Files/README_RUN.md` and `DEMO_RUNBOOK_LAPTOP.md` (one-click `START_DEMO.bat`).

## Results on the demonstration data
Week 1: 17 open payables, OMR 84,797.500. Week 2: OMR 92,822.500 (+8,025.000). One High exception (Unit B item due Jan-28, outside the cashflow model) and the medium exceptions are flagged, not dropped silently.

## Data and safety
All Tally data in this repository is fictitious. The cashflow workbook in `5_Supporting_Data` is anonymised. The solution only reads from Tally and never writes to it. No client or vendor data was shared with any AI tool.

## Note on this repository copy
The optional manual-import files for Tally are packed as `4_Executable_Files/Tally_Manual_Import.zip` to keep the number of files low. The submitted ZIP contains them as a folder.

## Tools
Claude (design, code, test data, documentation), Python (openpyxl), Tally XML over HTTP, n8n (orchestration), LibreOffice (independent recalculation check).
