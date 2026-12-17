# Debit Note Management System (DMS)

**AICA Level 2 Capstone Project: Geevarghese**

A Windows desktop application that turns intercompany Statements of Account into debit notes for each subsidiary. It reads the statements, groups the lines into Payroll and Other expenses, produces the debit note and its supporting schedule, takes them through approval, and emails them to each subsidiary.

## What it does

- **Reads statements of account** in `.xlsb`, `.xlsx`, `.xlsm`, `.xls` and `.csv` format. It finds the header row (Date, Description, Debit/Credit or Amount) and works out the subsidiary from the heading or the file name.
- **Picks up the right month.** Link the statement folder once, and the app finds the month folders (for example `Nov-26`, `November 2026` or `2026-11`) that match the month on screen, together with the month before for missed items.
- **Carries items over.** Items from an earlier month that are not on any debit note can be added to the current month's note.
- **Removes duplicates.** A line with the same date, reference, description and amount in two files is counted once.
- **Generates the documents:** a debit note in Word (`.docx`), a schedule in Excel (`.xlsx`) and, once approved, a PDF. Edits made to the Word file are kept when the PDF is made.
- **Keeps a master file** for each subsidiary (`Debit Note Master File - <Subsidiary>.xlsx`).
- **Follows an approval workflow:** notes move from Draft to Approved, Sent and Paid, and are locked once approved.
- **Sends emails** with the approved notes (PDF and schedule) through classic Outlook or an SMTP server, including Gmail with an app password. To and CC recipients are kept for each subsidiary. SMTP passwords are encrypted for the Windows user.
- **Handles users and roles:** sign-in is required, passwords are hashed with PBKDF2, and actions are recorded in an audit log.
- **Supports multiple currencies** (KWD, SAR, AED, BHD, QAR, OMR, JOD, USD, EUR, GBP, EGP, INR, IQD), with three decimal places where the currency uses them.
- **Includes a Recycle Bin.** Deleted notes can be restored, and subsidiaries can be hidden and brought back.
- **Offers seven themes:** Light, Dark, Golden, Blue, Solar, Professional and Forest.

## Files in this folder

| File | Description |
|---|---|
| `Debit note Management System.py` | The application (Python and PyQt5) |
| `Geevarghese_Debit note Management System (DMS)Application Prompt.docx` | The prompt used to build the application |
| `Geevarghese_Debit note Management System (DMS)Application User Manual.pdf` | The user manual |

## How to run

Requires Python 3. Missing packages (PyQt5, openpyxl, python-docx, pyxlsb, xlrd and, on Windows, pywin32) are installed automatically the first time it runs.

```
python "Debit note Management System.py"
```

To run the built-in self test:

```
python "Debit note Management System.py" --selftest
```

PDFs are made with Microsoft Word if it is installed, otherwise LibreOffice, otherwise a simplified built-in renderer.

Output is saved to `Output/<Subsidiary>/<YYYY-MM>/`.
