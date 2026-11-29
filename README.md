# Nundi Staff Desk

**Nundi & Associates (Chartered Accountants)**  
**Prepared for:** CA Chintu Paul, Partner  

A single-file Windows desktop application (`Nundi_Staff_Desk.py`) built with Python and Tkinter to manage daily staff attendance, daily work tracking, optional work-proof screenshots, idle-time monitoring, and PDF/Excel reporting.

---

## Features

### 1. Attendance Management
- **Excel Sync**: Load any `.xlsx` attendance workbook via **Upload / Select Excel File** or create a ready-to-use workbook with **New Excel Template**.
- **Auto-Watch & Manual Refresh**: Automatically detects external saves to the `.xlsx` file every 2 seconds and reloads, with a manual **Refresh** button as well.
- **Persistent Settings**: Remembers the last opened Excel file and toggle preferences in `nundi_staff_desk_settings.json`.
- **Views & Filters**:
  - View attendance for any date using the built-in calendar picker, **Prev / Today / Next** controls, or **All Dates** toggle.
  - Search by attendee name.
  - Live **Present / Absent / Total** counts and **Monthly Summary** per person (`Days Present`, `Days Absent`, `Attendance %`).
- **In-App Editing**: Add or update attendance entries directly in the app and save them back to the `Attendance` sheet.

### 2. Daily Work Tracker
- **Dedicated Sheet**: Reads and writes work logs in a second sheet named `Daily Work` (created automatically if missing, without altering the `Attendance` sheet).
- **Fields**: `Sl.No`, `Date`, `Name`, `Role` (`Partner`, `Staff`, `Employee`, `Article`), `Client Name`, `Work Category` (`Audit`, `GST`, `Income Tax`, `TDS`, `ROC/Company Law`, `Accounting`, `Banking/Loan`, `Others`), `Task Description`, `Start Time`, `End Time`, `Hours` (auto-calculated), `Status` (`Pending`, `In Progress`, `Done`), `Remarks`, and `Work Proof`.
- **Filters & Highlights**: Filter by Date, Person, Role, Client, and Status; `Pending` tasks are highlighted in amber and `Done` tasks in green, with a live **Hours / Person / Day** summary panel.
- **Work Proof (Optional)**: Capture a screenshot using `mss` + `Pillow` (saved under `work_proofs/`) and attach it to a work entry. Can be toggled on/off in the bottom bar.
- **Idle Check (Optional)**: Tracks keyboard and mouse idle time using `pynput`. Can be toggled on/off in the bottom bar.

### 3. Save / Export Reports
- Filter reports by **Date Range** (`From Date` – `To Date`), **Person**, and **Role**, and group Daily Work by **Person** or **Day**.
- **Save as PDF**: Generates a formatted PDF using `reportlab` with:
  - **Cover Page**: `Nundi Staff Desk`, `Nundi & Associates`, `CA Chintu Paul, Partner`, timestamp, report period, total people, total working days, and total work entries.
  - **Attendance Pages**: Attendance table and Monthly Summary.
  - **Daily Work Pages**: Grouped work tables with total hours and scaled `Work Proof` screenshots where attached.
  - **Page Footers**: Firm branding, author, and `Page X of Y` on every page.
  - Automatically writes `report_data.json` next to the PDF and opens the PDF when finished.
- **Save as Excel**: Exports a styled `.xlsx` workbook with `Cover`, `Attendance`, `Monthly Summary`, and `Daily Work` sheets.

---

## Excel File Format

- **Sheet 1 (`Attendance`)**:  
  `Sl.No` | `Name of Attendee` | `Date` | `Attendance (Yes/No)`
- **Sheet 2 (`Daily Work`)**:  
  `Sl.No` | `Date` | `Name` | `Role` | `Client Name` | `Work Category` | `Task Description` | `Start Time` | `End Time` | `Hours` | `Status` | `Remarks` | `Work Proof`

Supports flexible date formats including `YYYY-MM-DD`, `DD-MM-YYYY`, `DD.MM.YYYY`, `DD/MM/YYYY`, and Excel date cells.

---

## Project Files

- [Nundi_Staff_Desk.py](Nundi_Staff_Desk.py) — Main single-file Windows desktop application.
- [Run_Nundi_Staff_Desk.bat](Run_Nundi_Staff_Desk.bat) — Windows batch launcher that installs dependencies and starts the app.
- `nundi_staff_desk_settings.json` — Auto-generated settings file storing the last selected Excel file and toggle states.

---

## Requirements & Installation

### Required Libraries
```bat
pip install openpyxl Pillow mss pynput reportlab
```

### Optional Libraries
The application runs normally even if these are not installed:
```bat
pip install pywin32 uiautomation
```

---

## How to Run

1. **Quick Launch (Recommended)**: Double-click `Run_Nundi_Staff_Desk.bat` to install required packages and launch the application.
2. **Command Line**:
   ```bat
   python Nundi_Staff_Desk.py
   ```
