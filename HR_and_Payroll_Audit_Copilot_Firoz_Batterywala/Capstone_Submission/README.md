# HR and Payroll Audit Copilot

**Privacy-by-Design AI for payroll audit under Kuwait Labour Law**

| | |
|---|---|
| **Candidate Name** | Firoz Taherbhai Batterywala |
| **ICAI Membership No.** | 111121 |
| **AICA L2 Batch Code** | AICA – Level2 – Batch130 - Kuwait |
| **Project Title** | HR and Payroll Audit Copilot |

ICAI · AI for Chartered Accountants (AICA) Level 2 · Capstone Project

---

## The problem
Payroll files contain highly sensitive personal data: employee names, Kuwait Civil IDs, salaries and bank IBANs. Generative AI could speed up the monthly check of the payroll register against HR records, but uploading raw payroll to an external AI service creates serious confidentiality and regulatory exposure.

## The solution
This Windows desktop application (Python and PyQt5) follows a strict Privacy-by-Design workflow:

1. **Load data.** Accepts Excel, CSV, JSON, PDF and scanned JPEG/PNG files (OCR). Files are read locally.
2. **Anonymize locally (Agent 1).**
   - Names are replaced with aliases.
   - Civil IDs are hashed with salted SHA-256.
   - IBANs are masked to the last 4 digits, and a local keyed fingerprint still confirms shared accounts.
   - An encrypted offline re-identification key (`.hrkey`) is created for the authorized HR officer.
3. **Deterministic audit engine (Agent 2).** Runs five tests in KWD to 3 decimals:
   - ghost employee;
   - duplicate IBAN;
   - unapproved salary spike;
   - Friday rest-day work paid at 1.5x (Art. 67);
   - End-of-Service Indemnity accrual gap (Arts. 51 and 55, IAS 19).
4. **Query drafting (Agent 3).** Drafts formal HR & Finance audit queries in the 5C format (condition, criteria, cause, effect, recommendation), citing Kuwait Labour Law No. 6/2010, IAS 19, COSO, IIA Standards and ISA 240.
   - Drafting uses offline expert templates, or optionally Claude AI.
   - **Only anonymized exception rows** are ever sent to the AI, and a PII guard checks the outbound prompt.
5. **Human-in-the-loop sign-off.** The HR officer unlocks the key to see real names on screen only and records a decision for every exception. Payroll release is blocked while any exception is pending or a high-severity one is escalated.
6. **Reports (Agent 4).** Exports a draft audit report and a final audit report (Word), plus a three-tab Excel workpaper. Every file is re-checked for personal data.

## Results on the fictional demo data
24 employees, 6 exceptions (5 High, 1 Medium), **KWD 9,748.486** under query. All five seeded anomalies were detected. **44 automated tests pass.**

## Folder contents
| Item | Description |
|---|---|
| `01_Project_Description.docx` | Project description |
| `02_Prompts_Used.docx` | Master prompt, refinement prompts and the in-app AI system prompt (verbatim) |
| `03_Source_Code/` | Application, report module, tests, sample-data generator, requirements, run scripts |
| `04_User_Guide_Manual.pdf` | Step-by-step user guide with screenshots (Word source included) |
| `05_Project_Summary_Report.docx` | Project summary report with charts and diagrams |
| `06_Presentation.pptx` | 16-slide presentation with speaker notes |
| `07_Sample_Data/` | Fictional payroll and HR files (Excel, CSV, PDF, scanned JPEG) |
| `08_Sample_Outputs/` | Draft and final Word reports, Excel workpaper and a demo offline key (password: `DemoKey2026!`) |
| `09_Test_Report.docx`, `09_Test_Log.txt` | Test report and full test log |
| `10_Demo_Video_Script.docx` | Demo video script and recording guide |
| `11_Declaration_of_Originality.docx` | Declaration |

## How to run
Requirements: Windows 10 or 11, and Python 3.10 or later.

```
cd 03_Source_Code
python hr_payroll_audit_copilot.py      # or double-click Run_App.bat
python test_hr_payroll_audit_copilot.py # run the 44 tests
```

The application installs its own libraries on first run. If your network blocks that, run `pip install -r requirements.txt` first. Click **Load Demo Data** to try it without any files.

## Responsible AI
- All data in this repository is **fictional**. No real employee or client data was used.
- AI tools used:
  - Claude Code (Anthropic) as the AI coding assistant during development;
  - the optional Claude API inside the application, which receives anonymized data only.
- Legal references are for educational purposes. Confirm them with Legal Counsel before relying on them.
