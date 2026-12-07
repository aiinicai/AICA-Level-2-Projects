# Innovative Credit Assessment Tool (ICAT)

**AICA Level 2 Capstone Project** - Shalini Manngala, Chartered Accountant  
ICAI membership no.: 089494  |  Batch: AICA-L2-Batch-127  |  Version 0.5.5

## What it is
An offline Windows desktop application that helps a credit analyst assess corporate customers. It records customers and their verified financial statements, calculates 12 financial ratios, scores each customer (60% financial, 40% non-financial, 15 scorecard factors), gives a grade A-E with automatic red flags, recommends a credit limit, tracks approved limits, ageing of balances and review dates, and produces credit assessment reports (Word, PDF, Excel) and management reports (Word, PDF, PowerPoint, Excel). Built with Python, PyQt6 and SQLite; all data stays on the user's computer.

## What is in this folder
| Folder | Contents |
|---|---|
| 01_Project_Summary | Project Summary Document |
| 02_Prompt_Files | Master prompt and prompt log used to build the tool with Claude |
| 03_Example_Files | Sample reports and Excel import files (made-up demonstration data) |
| 04_Executable_Files | Complete source code (ZIP), Start_Review_Mode.bat and run instructions. The EXE itself is in the ZIP submitted through the Google Form (too large for the GitHub web upload) |
| 05_Supporting_Documents | User guide, scoring method, change log, test checklists and self-test reports |
| 06_Video | Video script (the video is submitted as a link) |

## How a reviewer can try it
1. Unzip `ICAT_Source_Code_v0.5.5.zip`, install Python 3.10-3.13, double-click `setup_windows.bat`, then `REVIEW_MODE.bat`.  
   (With the EXE from the submitted ZIP: double-click `Start_Review_Mode.bat`.)
2. Sign in with username `reviewer`, password `Review2026`. The made-up demonstration portfolio is already loaded.
3. Suggested tour: Dashboard, Customer Master, Financial Information, Financial Analysis, Credit Assessment, Exceptions, Management Reports.

See `REVIEWER_QUICK_START.txt` for more.
