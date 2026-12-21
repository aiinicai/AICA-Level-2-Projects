# exe_build – the setup that makes the Windows program

| File | Purpose |
|---|---|
| `build_exe.bat` | **Setup file.** Double-click it: finds Python, makes `.venv_build`, installs the packages and PyInstaller, builds `dist\CA_Notice_Intake\CA_Notice_Intake.exe`. |
| `ca_notice_intake.spec` | PyInstaller recipe: bundles the Django apps, migrations, templates, static files and `sample_data`. |
| `launcher.py` | The program the .exe runs: makes the `CA_Notice_Data` folder, SQLite database, sample data, starts the worker and the web server on `127.0.0.1:8765`, opens the browser. |
| `run_from_source.bat` | Runs `launcher.py` without building (after `build_exe.bat` has installed the packages once). |

The finished program is a folder (about 150–300 MB), too large for GitHub, so it is **not** committed
(`dist/` is in `.gitignore`). Anyone can rebuild it with `build_exe.bat`. To share it, zip
`dist\CA_Notice_Intake` and send it, or attach the zip to a GitHub *Release*.

The demo uses SQLite (`CA_DB_ENGINE=sqlite`) so no database server is needed. The office installation uses
PostgreSQL (see `../INSTALLATION_GUIDE.md`, Option C).
