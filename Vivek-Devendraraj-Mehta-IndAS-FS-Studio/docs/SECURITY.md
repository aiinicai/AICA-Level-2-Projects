# Security and Privacy

IndAS FS Studio is designed for confidential financial data.

## Guarantees

| Area | How it is ensured |
|---|---|
| **No internet use** | The application code imports no networking library. The one exception, `ui/localhost.py`, only checks this PC (127.0.0.1) - is a port free, is the app already open; a test (`TestSecurity.test_localhost_helper_is_local`) checks it can reach nothing else. `TestSecurity.test_no_network_code` fails if networking is added anywhere else. |
| **Local only** | The app listens on `127.0.0.1` only (`ui/main.py`, enforced by `TestSecurity.test_local_only`). Other computers on the network cannot open it. It is shown in its own desktop window (Microsoft Edge WebView2, part of Windows) or your browser. |
| **No telemetry** | NiceGUI sends no usage data; all its scripts, fonts and icons are bundled locally - nothing is loaded from the internet. |
| **No data sharing** | Company data is stored only in a local database file (`data/fs_studio.db`, Python's built-in SQLite). Outputs are written only to the `output` folder and your downloads. Back up or delete the database file yourself. |
| **Formatted text is cleaned** | Text from the on-screen editor is cleaned with **nh3** (allow-list: bold, italic, underline, lists); no other markup or script can be stored. |
| **Excel safety** | Text you type that Excel would read as a formula (=, +, -, @) is written as plain text in exported workbooks. |
| **Tamper-evident audit trail** | Every audit entry is sealed (SHA-256) to the one before it; any change made outside the app breaks the seal and is shown. Exported files are fingerprinted, so you can check that a file is exactly the one issued. |
| **Backups** | Optional password protection with **cryptography** (Fernet, AES-128 with HMAC; key derived with scrypt). A forgotten password cannot be recovered. |
| **No code execution from data** | Ratio formulas use a whitelist parser (`engine/expr.py`, based on Python `ast`); there is no `eval` or `exec` anywhere (also tested). Excel inputs are read as data only; macros are never run. |
| **Trusted packages** | Only well-known packages from the official PyPI index, pinned to exact versions in `requirements.txt`. |
| **Vulnerability scan** | `pip-audit` on the pinned versions reports **no known vulnerabilities** (checked on 16 December 2026). |
| **Offline install** | `3_Download_Packages_For_Offline_PC.bat` + `wheelhouse` lets you install on an air-gapped PC. |
| **No macros, no executables** | Excel templates contain formulas and dropdowns only (no VBA). The app runs from source - no packaged .exe that antivirus could mistake for malware. |
| **Help videos** | The narrated help videos ship as ordinary MP4 files. The voice was made on the developer's PC with an offline text-to-speech model; the app has no speech or AI component and never needs one. |
| **Supporting files** | Files attached to review notes or the report set are stored inside the local database only; they are never opened or run by the app - only saved back out when you ask. |
| **Private install** | Setup installs into a private `.venv` folder inside the app folder; nothing else on the PC is changed. |

Internet is needed only once, to download packages during setup (unless you use the wheelhouse method).

## Verify it yourself

```
python -m unittest discover -s tests -v
python -m pip install -r requirements-dev.txt
python -m pip_audit -r requirements.txt
```

You can also disconnect from the internet and use the app normally; every feature works offline.

## Packages used

| Package | Purpose | Licence |
|---|---|---|
| nicegui (with AG Grid Community, Quasar - bundled) | Local user interface | MIT |
| pywebview (+ pythonnet on Windows) | Desktop window | BSD / MIT |
| rapidfuzz | Similar-name matching (mapping, renumbered GLs) | MIT |
| pandas, numpy | Data handling | BSD |
| openpyxl | Excel with formulas | MIT |
| python-docx | Word output | MIT |
| reportlab | Direct PDF output | BSD |
| docx2pdf (optional, Windows/Mac) | Word → PDF using installed MS Word | MIT |
| pypdf | Merge attached PDFs, stamp page numbers | BSD |
| docxcompose (+ babel) | Merge attached Word files | MIT (BSD) |
| nh3 | Clean formatted text | MIT |
| cryptography | Password-protected backups | Apache 2.0 / BSD |
| xlrd | Read old .xls exports | BSD |
