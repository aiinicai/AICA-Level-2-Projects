# COMPLY360 - Enterprise Compliance Management System

AICA Level 2 Project | CA Tapish Ghai

Video walkthrough and executable (comply360.exe): [Google Drive folder](https://drive.google.com/drive/folders/1Tmu48KiFiuXwUf3fgQPOAhEb4kPo9uqY?usp=sharing)

## In one line

An offline-first Windows desktop application that tracks every statutory compliance (GST, Direct Tax, Payroll & HR, ROC & Corporate Law) for a CA firm and its client entities, with a Maker - Checker - Reviewer workflow, automatic due dates, dashboards and a full audit trail.

## The problem

CA firms track GST returns, TDS, payroll and ROC filings for many entities in spreadsheets and e-mail. Due dates get missed, nobody knows where a task is stuck, and there is no record of who prepared, checked and approved a filing.

## The solution

| Area | What COMPLY360 does |
|---|---|
| Masters | Organisation, departments, users and roles, entities and clients, compliance master with due-date rules and holidays |
| Tasks | Create, allocate, reallocate and bulk-update compliance tasks; next period created automatically after filing |
| Workflow | Maker prepares, Checker reviews, Reviewer (Department Head) gives the final decision, then filing is recorded |
| Controls | Permission enforcement, maker-checker separation, administrator override with reason, complete audit trail |
| Reports | Compliance Board Pack (health score, overdue ageing, deadline load, risk heat map, maker workload, entity scorecard), Complete Compliance Register in Excel/PDF |
| Bulk import | Excel import template for users, entities, clients and compliance tasks, with row-level validation |
| Security | Hashed passwords, forced change on first login, encrypted secret storage (Windows DPAPI), local SQLite database |

## Files in this folder

| File | Contents |
|---|---|
| comply360.py | Complete application source (Python 3.12+, PySide6, SQLAlchemy, pandas, openpyxl, reportlab, APScheduler, matplotlib) |
| run_comply360.bat | Windows launcher: creates the virtual environment, installs dependencies, verifies and starts the app |
| COMPLY360_User_Manual_v1.23.2.docx | User manual |
| COMPLY360_Import_Template.xlsx | Excel template for bulk import (synthetic sample data) |
| Complete_Compliance_Register.xlsx | Sample register report produced by the app |
| MIS_Dashboard.png | Sample Compliance Board Pack dashboard |

The packaged comply360.exe and the video walkthrough are larger than GitHub's 100 MB file limit and are not included here.

## Run it

On Windows, double-click run_comply360.bat (first run needs internet to install dependencies; afterwards it works offline).

Or from a terminal: python comply360.py (add --check to verify dependencies, --selftest to run the automated tests).

Default first login: admin / Admin@123 (you are forced to change it immediately).

## Data confidentiality

The application runs fully offline on the office PC. All names, PANs and figures in the sample files are synthetic; no real client is identifiable.
