# Payroll Consolidation & Analytics Studio - AICA Level 2 Capstone

**Participant:** CA Joginder Singh (Batch L2-B117, Gurugram) &nbsp;|&nbsp; **Course:** AICA Level 2 (5-day course), Module C Capstone
**Demo video:** [https://drive.google.com/file/d/1G7JishjIOmgXR05ihh915VfygrZKFng0/view?usp=sharing
] &nbsp;|&nbsp; **Windows exe (optional):** [paste Drive link]

## What it does

Monthly payroll files arrive in different layouts. This app reads them, maps the columns to one master
layout, cleans and consolidates them, and turns the result into dashboards and leadership reports.
It runs **fully offline** on the user's own computer: no cloud, no external API, no data leaves the machine.

## Main features

| Area | What the user gets |
|---|---|
| Upload and mapping | Several Excel/CSV files; columns auto-mapped to a master layout; the user can correct the mapping and save it as a template |
| Validate and consolidate | Cleaning rules, duplicate and negative-value checks, a data-quality report |
| Executive summary, Comparison, Variance bridge, Trend, Key analysis | Month/quarter/year comparison, drivers of change, trends |
| Custom dashboard | Choose key fields (or all fields plus one primary key, e.g. employee Code), one amount, a coverage % and a status; get the top variance cases |
| Field change check | Lists employees whose chosen field (e.g. bank account) changed between two periods, for reconfirmation by another team |
| Reports and exports | PowerPoint, PDF, Excel and HTML reports; the user chooses which formats to build |
| Privacy | Bank account masking switch, aggregates-only reports by default, optional app password, no personal data in logs, *Clear all data* button |

## Run it

Needs Windows and Python 3.11 or newer. From this folder:

```
run.bat
```

It creates a virtual environment, installs `requirements.txt` and opens the app in the browser.
To generate dummy sample files first: `python -m sample_data.generate` (all names, codes and account
numbers are fictional). To run the automated tests: `run_tests.bat` (260 tests).

## Project layout

```
app.py            page navigation and sidebar
core/             ingestion, mapping, cleaning, consolidation, analytics, report model
ui/               Streamlit pages (upload, mapping, dashboards, reports)
exports/          PowerPoint, PDF, Excel and HTML builders; user manual
sample_data/      dummy data generator
tests/            automated tests
```

## How the AICA Level 2 learning was used

Defining the problem: I wrote a simple prompt in a Word file that described my problem, the solution I wanted and the technology to be used.
Refining the prompt: I asked Claude to improve it into a clearer, more detailed prompt.
Generating the program: Using the refined prompt, Claude generated the application in Python.
Testing it in practice: I used the program myself and noted the gaps, errors and improvements needed.
Iterating: I directed Claude to make the changes, then tested again. I repeated this cycle several times until I got the desired results.

## Notes

- Only dummy data is included in this repository. Real payroll files must never be uploaded.
- The app is not code-signed; on first run Windows may show a SmartScreen warning (More info, Run anyway).
