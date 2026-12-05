# MCA Compliance Pro — CA Capstone MVP

## Included modules
- Company Master (create, edit, delete)
- Compliance Tracker (add/edit/delete obligations, status and filing details)
- Dashboard (company count, pending, overdue, filed, upcoming 30-day deadlines)
- Document Vault (copies files into a local application folder)
- Offline AI Assistant (optional Ollama connection)
- CSV export and SQLite backup

## Requirements
- Windows 10/11
- Python 3.10+ (Python 3.11 or 3.12 recommended)
- Tkinter/Tcl-Tk component enabled

## Run
1. Extract this folder to a normal writable folder, e.g. Desktop.
2. Double-click `RUN_MCA_COMPLIANCE_PRO.bat`.
3. The database is created automatically under `%LOCALAPPDATA%\MCACompliancePro`.
4. Add a company in Company Master.
5. Add verified compliance obligations in Compliance Tracker. Dates are entered manually.

## Offline AI setup (optional)
1. Install Ollama for Windows: https://ollama.com/download
2. Open Command Prompt and run: `ollama pull llama3.2:3b`
3. Keep Ollama running.
4. In the AI Assistant tab, enter `llama3.2:3b` and ask a question.
The application calls only the local Ollama endpoint at `http://localhost:11434`.

## Build Windows EXE
Double-click `BUILD_EXE.bat`.
The executable is created under `dist\MCA_Compliance_Pro\`.
Use the entire generated folder when distributing because PyInstaller may create supporting files.

## Data and privacy
- SQLite database and documents are stored locally under `%LOCALAPPDATA%\MCACompliancePro`.
- Use File > Backup database regularly.
- This MVP does not connect to MCA portals, file forms, send emails, or automatically validate legal deadlines.

## Compliance/legal disclaimer
This is a recordkeeping and workflow tool, not a substitute for professional legal review.
The user must verify applicability, due dates, forms, exemptions, extensions and amendments against the latest Companies Act, 2013, rules, MCA notifications/circulars and the facts of each entity before relying on a compliance schedule.
