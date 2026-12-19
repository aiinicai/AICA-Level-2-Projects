# Computer Activity Tracker

A transparent, local desktop utility to record foreground application usage and file activity in folders explicitly selected by the user.

## Features

- Start and stop tracking from a Tkinter desktop interface.
- Records the foreground application and (where supported) its window title.
- Monitors create, modify, delete, and move events inside folders you select.
- Stores events locally in SQLite (`activity_log.db`).
- Displays the latest events in the application.
- Exports the activity log to CSV.
- Generates a Microsoft Word (`.docx`) activity report.
- Filters common system, cache, temporary, and development folders/files.

## Privacy and scope

- This application is intended for monitoring your own computer or a device for which you have explicit authorization.
- It does **not** record keystrokes, screenshots, clipboard contents, passwords, browser page contents, or audio.
- File monitoring is limited to folders manually selected in the app.
- Data is stored locally in the project folder. No network transmission or cloud upload is implemented.
- Stop tracking before closing the application; the app also stops its background observers on normal window close.

## Requirements

- Python 3.9 or newer.
- Windows, macOS, or Linux.
- Tkinter (usually included with standard Python installations).
- On Linux, install `xdotool` if you want foreground window details:
  - Debian/Ubuntu: `sudo apt install xdotool`
- On Windows, the foreground application is read using the Windows API.
- macOS may require granting Accessibility permission to Terminal/Python for the active-application name.

## Installation

```bash
python -m venv .venv
```

Activate the environment:

**Windows**
```powershell
.venv\Scripts\activate
```

**macOS / Linux**
```bash
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## Run

```bash
python main.py
```

1. Click **Add folder** and select only the work folders you want monitored.
2. Click **Start tracking**.
3. Use **Refresh** to update the visible activity table.
4. Click **Stop tracking** when finished.
5. Export CSV or generate a Word report as required.

## How application usage is estimated

The tracker checks the foreground application every five seconds and records a sample when the foreground app/window changes. The report counts these samples; it is an estimate, not a precise measurement of active seconds. If you need duration reporting, calculate sample counts × polling interval and treat it as approximate.

## Data files

- `activity_log.db` — local SQLite database, created automatically on first run.
- CSV and Word reports — saved to the location you choose.

Do not commit your personal activity database or exported reports to a public repository.

## Project structure

```text
Computer_Activity_Tracker/
├── activity_tracker/
│   ├── __init__.py
│   └── tracker.py
├── main.py
├── requirements.txt
├── README.md
├── .gitignore
└── LICENSE
```

## Known limitations

- Window title availability depends on operating system permissions and desktop environment.
- File event monitoring requires `watchdog`; install dependencies before use.
- The application reports file events, not file contents or the identity of the person making a change.
- Very large folders may generate many events. Select focused work folders rather than an entire drive.
- Some operating systems may coalesce file-system events or report temporary intermediate filenames.

## GitHub submission checklist

Before uploading:
- Keep the project inside one clearly named folder.
- Include this `README.md`.
- Do not include a nested `.git` directory.
- Do not include private logs, databases, credentials, or files over 100 MB.
- Upload to your fork of `aiinicai/AICA-Level-2-Projects`, commit, and open a Pull Request against the original repository's `main` branch.

Repository: https://github.com/aiinicai/AICA-Level-2-Projects
