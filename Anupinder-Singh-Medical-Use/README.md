# Medical Use

**AICA Level 2 project by Anupinder Singh**

Medical Use is an offline Windows desktop application for small clinics. Doctors and receptionists sign in separately and share the same local clinic database on one PC.

## Features

- Register, search, and edit patients. Import patients using the app's Excel template.
- Book, check in, reschedule, and complete appointments. View the daily queue and upcoming appointments, and schedule follow-ups.
- Record payments and generate receipts and token PDFs.
- Give doctors access to operational analytics, expenses, user management, and encrypted backup and restore.
- Use a white-and-grey interface with green completed rows and grey booked or confirmed rows on the Today screen.

## Run from source

Extract the ZIP and double-click **MedicalUse.exe** for the bundled Windows app. For a source setup, use **Start-MedicalUse.cmd** in a checkout without the bundled EXE. The source launcher needs 64-bit Python 3.12 with Tcl/Tk. Internet access is needed for the first-time dependency installation. For a Windows PC without Python, use the separately distributed **MedicalUse.exe**.

To run from PowerShell instead, open it in this project folder and run:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\pythonw.exe MedicalUse.pyw
```

On a fresh Windows profile, create a Doctor account with a passphrase of at least 14 characters. Sign in as Doctor and open **Accounts** to add a Receptionist. Run the last command a second time for a separate window. Use fictional patient records for the assessment.

The app uses `%LOCALAPPDATA%\ClinicOne` for encrypted local data. The historical directory name preserves compatibility with existing installations. If you already use Medical Use or ClinicOne under the same Windows profile, use a separate Windows profile for a clean assessment database.

## Project files

| File | Purpose |
| --- | --- |
| `MedicalUse.pyw` | Tkinter desktop interface and application entry point |
| `clinic_store.py` | Local storage, account permissions, and clinic operations |
| `MedicalUse.ico` | Application icon |
| `Launcher.cs` | Windows launcher source used in the packaged desktop release |
| `Start-MedicalUse.cmd` | Double-click launcher for the source version |
| `requirements.txt` | Python dependencies for running from source |

The folder includes the standalone Windows EXE and the source used to build it. For the AICA submission, upload the extracted folder to your fork and open a pull request to aiinicai/AICA-Level-2-Projects.
