# Troubleshooting

Always look first at: `logs\install.log` (in the project folder) and `C:\ProgramData\AIDigitalWorkforce\logs\` (`service.log`, `agent-<user>.log`). Send me these files if something fails.

**"Run this installer as Administrator"** - right-click `install.bat` → Run as administrator.

**"Python ... is not supported" / "64-bit required"** - install 64-bit Python 3.12 from python.org (tick "Add python.exe to PATH"), run `install.bat` again.

**pip install fails (network/proxy)** - the PC needs internet access to pypi.org during install only. Behind a proxy, set `HTTPS_PROXY` in the command window first. Offline PCs: ask me for an offline package bundle.

**Service error 1053 and Python installed "for me only"** - the service runs as SYSTEM and cannot see a per-user Python folder. The installer copies the Python runtime DLLs beside the service host; if it still fails, install Python 3.12 **for all users** (python.org installer → "Install for all users"), delete the `.venv` folder and run `install.bat` again. The installer log then contains a "Foreground service test" section showing the real error.

**Service will not start (error 1053 / "did not respond in time")** - run `.venv\Scripts\python.exe .venv\Scripts\pywin32_postinstall.py -install` as administrator, then `sc start AIDWService`. If it still fails, read `service.log` and the Windows Event Viewer → Windows Logs → Application (source AIDWService / PythonService).

**Service starts but `run.bat` says "never seen"** - `install_info.json` missing: re-run `.venv\Scripts\python.exe -m aidw.cli init --project-dir . --pythonw .venv\Scripts\pythonw.exe` (as administrator).

**selftest FAIL: UI Automation** - some applications expose no UI Automation; recording still works (window/screenshot based). If *every* app fails, reinstall `comtypes`/`pywinauto`: `.venv\Scripts\python.exe -m pip install --force-reinstall pywinauto`.

**selftest FAIL: mouse/keyboard hooks** - security software may block global hooks; add the project's `.venv\Scripts\pythonw.exe` to its allow-list. You must click/type during the 5 seconds.

**selftest FAIL: screen capture** - run it from a normal logged-in desktop, not over a disconnected Remote Desktop session.

**No agent after logon** - `schtasks /Query /TN "AIDW Agent"`; start by hand: `run.bat agent`. Check `agent-<user>.log`.

**"Invalid configuration" message** - fix the named line in `config.json`, or delete the file and run `run.bat` → `python -m aidw.cli init` to recreate defaults.

**Disk filling up** - lower `screenshot_retention_days`, raise `screenshot_interval_sec`, lower `jpeg_quality`/`max_screenshot_width`; `run.bat purge`.

**Antivirus flags the program** - the recorder uses keyboard/mouse hooks (like many monitoring tools). Ask IT to allow-list the install folder.

**selftest FAIL: Screen-text OCR** - Windows needs an OCR language pack: Settings > Time & language > Language & region > your language > Language options > make sure "Optical character recognition" is installed (English is normally present). Until it passes, screenshots are not scanned for card/PIN text - tell your developer.

**selftest FAIL: Browser address bar** - open Chrome or Edge on any website first, then run again. If it still fails, send me the message: banking-site protection then relies on window titles and OCR only.
