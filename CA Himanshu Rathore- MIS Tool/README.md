# FIMS — Financial Intelligence & MIS

AICA Level 2 Capstone Project | Public, session-only edition

## Project overview
FIMS is a Python desktop application for Chartered Accountants and finance teams to analyse authorised Tally accounting data and prepare management information system (MIS) reports. It uses deterministic financial calculations and rule-based classification, with reconciliation flags and explicit review of limitations. It is not a statutory audit or a generative AI model.

## Features
- Read-only Tally XML extraction from an explicitly authorised local or private-network Tally instance.
- Trial balance, P&L, balance sheet, ratios, working capital, inventory, cash flow, budgets, variance analysis and management reporting.
- Reconciliation, exception review, ledger mapping and drill-down working schedules.
- Monthly and comparative MIS, P&L notes and CA/management comments.
- In-memory SQLite session with no startup password, database files, automatic backups, persistent logs or disk cache.
- Optional user-initiated HTML, PDF, Excel, Word and PowerPoint report exports.
- Built-in fictional demo records; no live Tally connection is needed to demonstrate core functionality.

## Setup and use
Python 3.10 or newer is recommended. Install the dependencies in your Python environment:

```sh
python -m pip install -r requirements.txt
python FIMS_AICA_Capstone.py
```

Click **Load demo data** to load the synthetic April 2025 example. Select any financial schedule from the sidebar. The fictional example has revenue of INR 50,000, gross profit of INR 25,000, calculated profit of INR 20,000 and total assets of INR 120,000. Native Tally statement coverage is deliberately marked incomplete in demo mode; the software does not fabricate authoritative native reports.

For a real authorised Tally connection, open the Tally connection panel, enter the connection parameters, discover companies, choose the reporting period, and explicitly initiate read-only extraction. The default is localhost, port 9000; no client server or account is configured. HTTP to Tally is not encrypted.

## Data privacy and limitations
The source contains no bundled client database, client credentials or real transaction dataset. Demo company, product and customer names are fictional. All working records, settings, notes, report history and audit events stay within the current application's in-memory SQLite database and are discarded on close. No existing production vault is opened or modified. The session has no persistent backups or recovery. This is an educational edition, not a production secure-storage solution. Operating-system swap, crash dumps and browser history are outside its control.

Explicitly exported reports are files and may contain confidential data if you connect to live Tally. The application does not anonymise data imported from a live company. Use the fictional demo for public submission and screenshots; do not upload real reports, Tally data, backups or credentials. Exports are unencrypted and are generated only at a destination selected by the user. Nothing is sent to an AI or cloud service by the financial engine.

## Self-test
```sh
python FIMS_AICA_Capstone.py --self-test
```
The headless test verifies in-memory storage, fictional import, expected financial totals, scenario calculation, the five report builders, comparative MIS, transaction rollback and independent empty sessions. The desktop GUI and live Tally connection require separate testing in the target environment.

## Submission
Upload this single project folder (Python source, README, requirements and .gitignore) to your fork of the AICA-Level-2-Projects repository, then create a pull request as described in the supplied upload guide. Rename the folder to include your name if required. Do not include a nested .git folder or generated reports.
