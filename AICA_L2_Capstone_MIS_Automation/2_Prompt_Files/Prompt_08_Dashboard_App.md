# Prompt 08 - Desktop dashboard (Python application window)

```text
Add a desktop dashboard to the `mis_automation` package: `gui.py` (Tkinter window) and `summary.py` (GUI-independent logic),
plus a tiny entry file `app.py`. Tkinter ships with Python, so nothing extra must install.
It must be a real application window - NOT a web page, localhost server or link.

WORKFLOW
1. The user opens the application (double-click the launcher, or `python app.py`); the "MIS Automation Dashboard" window appears.
2. User clicks Browse and selects the TB .xlsx (or presses "Try with built-in sample TB"), optionally unticks the PPT,
   optionally chooses a folder to also save copies in, and presses Generate outputs.
3. summary.generate() validates the workbook, runs the pipeline and returns a plain dict. It runs in a background thread
   (progress bar) and hands the result to the window through a queue.
4. The window shows: KPI tiles, revenue-by-month line chart and revenue/EBITDA-by-profit-centre bar chart (drawn on Tk canvases),
   headlines, and tabs P&L (Fav/(Adv)), Profit centres, Cash & KPIs, Checks (PASS/FAIL) and Actions.
5. Every output file has its own Download button (copies to the user's Downloads folder, unique file name, then offers to open it)
   and an Open button, plus "Download all outputs (ZIP)". Header buttons: Save sample TB template, Exit.

ROBUSTNESS
- Failed validation: show the failed controls in the window and produce no reports.
- Wrong file type / unreadable file / missing sheet: plain-English message, nothing crashes.
- Optional copy-to-folder errors must not break the run - report them in the message line.
- Scrollable body for small screens; window size adapts to the screen; high-DPI aware on Windows.
- Temporary run folders are removed on Exit; the worker thread never touches Tk objects.

ENTRY FILE app.py
- Prints the Python version, installs libraries (bootstrap), checks tkinter is present (explain how to add "tcl/tk" if not),
  supports --check (self-test), --demo and --skip-install, keeps the console open with the error if something fails.
- Windows launcher (.bat, CRLF): find Python 3.9+ (prefer 3.13/3.12/3.11), explain how to install it if missing, stop if run
  from inside a zip, create the private environment under %LOCALAPPDATA% (never inside a OneDrive folder), verify pip with
  an install check and rebuild the environment if broken, then run app.py.

TESTS: logic tests (outputs, numbers equal the engine, wrong file type, unbalanced TB, downloads folder helper) and, when a display
is available, a test that drives the real window: generate, tabs populated, every Download button, Download-all ZIP, bad file.
```
