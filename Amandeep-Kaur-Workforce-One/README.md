# Workforce One

Workforce One is a Windows desktop capstone application for employee records, biometric attendance, payroll and Punjab labour-compliance reporting. It supports Admin, HR and Accounts roles and keeps working data in a local SQLite database.

## Set up and run on Windows

Use a 64-bit Python 3.12 installation. From PowerShell in the extracted project folder, run the following commands. Internet access is needed to download dependencies.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Extract the entire ZIP first. After the setup commands finish, double-click `Workforce One.exe` in the extracted folder. The EXE launches the included `Workforce_One.py` using your local Python installation. Keep both files together.

On first launch, create an administrator account, then sign in and configure your company and establishment. The app creates its database at `%LOCALAPPDATA%\Workforce One\workforce.sqlite3`. An existing installation uses the database at the same location. Use **Settings** for backup and restore.

## Workflows

- **Employees** maintains employee records, statutory particulars and dated salary versions. Generate the employee import template in the app. Employee imports accept .xlsx and .csv files. Appointment letters export to Word.
- **Attendance** imports biometric punches from .csv, .txt, .xlsx and legacy .xls files. Review unmatched IDs and missed punches before payroll.
- **Payroll** automatically creates or refreshes a draft from salary and payable attendance when you open Payroll. Statutory inputs shows calculated PF and ESI and lets authorized users save overrides on a draft. Reviewed runs show a read-only summary. Confirm establishment PF and ESI coverage in **Payroll coverage**, inspect **Review checks** and **Statutory inputs**, and resolve blockers before HR review, Accounts approval and locking.
- **Reports** exports salary registers, PDF payslips, payroll journals, bank batches, PF ECR, ESIC monthly contribution and Punjab LWF and statutory working files. XLSX bank batches use the built-in beneficiary layout when the optional bank-specific template is absent.
- **Compliance** displays the legal coverage register. **Updates** connects to online sources when refreshing notices.

## Data and payroll review

Keep live employee, payroll and banking data and all backups and exports outside the repository. The application source includes built-in sample records for its demo feature.

PF and ESI estimates depend on establishment coverage, wage inputs and employee membership history. Review statutory assumptions, exceptions and export fields before approving live payroll or filing.
