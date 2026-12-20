# Personal Portfolio Manager (PPM): demo

An offline Windows desktop app for keeping a family's financial records in one encrypted place, on your own PC:
- family members and identity documents
- bank accounts and statements
- investments, insurance, gold and property
- home loans and credit cards, salary and pay slips
- spending, income and investment charts you can click into, down to the source statement
- regular payments, upcoming due dates, and reminders
- net worth over time, and supporting documents
- a dashboard you can click into, goals, an insurance check, missing nominees and an emergency file
- export of any screen to PDF, Excel, Word, JSON or CSV

![Home dashboard](images/02_home_dashboard.png)

## What's in this repository

| Item | What it is |
|---|---|
| [USER_MANUAL.md](USER_MANUAL.md) | Step-by-step guide: install, first PIN, recovery key, every screen, a sample walk-through, backup, security, FAQ |
| [sample_data/](sample_data/) | Made-up statements, documents and reference lists for trying the app |
| [images/](images/) | Screenshots used in the manual |
| [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) | Open-source components bundled in the app, and their licences |

The app itself, **`PPM-Windows-v0.3.1-demo.zip`** (about 77 MB), is in this folder, next to this README.

## Quick start

1. Download `PPM-Windows-v0.3.1-demo.zip` from this folder (click the file, then the download button), and optionally check it against `SHA256SUMS.txt` in this folder.
2. Extract it. In the extracted folder open PowerShell (**File → Open Windows PowerShell**) and run `powershell -ExecutionPolicy Bypass -File .\Install-PPM.ps1`, then open **Personal Portfolio Manager** from the Start menu. (Or just double-click `ppm\ppm.exe`.)
3. If Windows shows "Windows protected your PC", click **More info → Run anyway**. The app isn't code-signed yet.
4. Choose a 4-digit PIN and save the recovery key the app shows you.
5. Follow [section 6 of the manual](USER_MANUAL.md#6-try-it-import-the-sample-bank-statements) to import the sample statements.

## Key facts

- **Offline:** the app never connects to the internet. No updates, prices, rates or telemetry.
- **Encrypted:** AES-256. The key needs your 4-digit PIN **and** your Windows account on that PC. A recovery key opens the data on another PC.
- **Demo build:** opens a demo vault with a made-up family. **Use synthetic data only;** don't enter real account numbers, passwords or documents.
- **Requirements:** Windows 10 or 11, 64-bit, about 250 MB of disk space. No Python, internet or admin rights needed.

## Feedback

Please send feedback to the person who shared this repository with you. Open an issue here if they've asked you to.

## Licence

© 2026. All rights reserved by the owner of this repository. You may install and run this demo to evaluate it. It bundles open-source components under their own licences; see [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
