# MIS Automation Dashboard

**Trial Balance → MIS Pack (Excel) + Financial Statements (Excel) + Management Presentation (PowerPoint)** — a Python desktop application.

> ICAI AICA Level 2 · Module C Capstone Project
> All company names, profit centres and numbers are **fictitious** (Orion Peak Industrial Group SAOC, illustrative data, 15% illustrative tax rate).

## What it does

Import a monthly Trial Balance (`.xlsx`) into the dashboard window and get, in seconds:

| Output | Contents |
|---|---|
| **MIS Pack (.xlsx)** | Formula-driven management report: P&L vs Budget and Prior Year (Fav/(Adv)), profit-centre view, KPIs, selectable reporting month, 13 built-in checks |
| **Financial Statements (.xlsx)** | IAS 1 Statement of Profit or Loss, Financial Position, Changes in Equity, IAS 7 indirect Cash Flow, 16 checks |
| **Management Presentation (.pptx)** | ~11 slides with native editable charts, EBITDA bridge, cash flow and speaker notes |
| **AI Commentary Prompt (.md)** | Ready-to-paste prompt for management commentary |

Each output has a **Download** button (saved to your Downloads folder), plus **Download all (ZIP)**.

## Quick start

1. **Download / clone** this repository, then **extract** it to a normal folder such as `C:\MIS_Automation` (avoid OneDrive; never run from inside a zip).
2. **Windows:** double-click `START_HERE_Windows.bat`
   **macOS / Linux:** double-click `START_HERE_Mac_Linux.command`
3. In the window: **Browse for the TB → Generate outputs → Download each output.**
   No TB handy? Click **Try with built-in sample TB**.

First run installs `pandas`, `openpyxl` and `python-pptx` automatically (internet needed, 1–2 minutes).

**Requirements:** Python 3.9+ with Tk (the standard installer from <https://www.python.org/downloads/> includes it — tick *Add python.exe to PATH*).

Something wrong? Run `4_Executable_Files\CHECK_SETUP_Windows.bat` — it prints your Python version and runs a self-test.

### Command line (optional)

```bash
cd 4_Executable_Files
python main.py --generate-sample          # create a sample TB
python main.py -i ../3_Example_Files/Input/Sample_TB_Nov2026.xlsx -o out
```

## Repository structure

| Folder | What is inside |
|---|---|
| `1_Project_Summary` | Project Summary Document (.docx) |
| `2_Prompt_Files` | Master prompt (Word + Markdown) and eight stage prompts used to build the automation |
| `3_Example_Files` | `Input/` sample TB · `Output/` generated MIS pack, FS, PPT, AI prompt |
| `4_Executable_Files` | `app.py` (dashboard), `main.py` (CLI), `mis_automation/` package, `tests/`, launchers, `requirements.txt` |
| `5_Supporting_Documents` | User guide, test report, video script, architecture diagram, screenshots |

## Architecture

`TB (.xlsx)` → **loader** (9 validation controls) → **engine** (mapping, budget/PY, metrics) → **MIS workbook · FS workbook · PPT** → **dashboard** (Tkinter) with per-file download.
Excel results are reconciled independently against the Python engine.

## Testing

43 automated tests (data validation, engine, outputs, Excel formula recalculation, dashboard logic and window).
Run `4_Executable_Files\RUN_TESTS_Windows.bat` (or `RUN_TESTS_Mac_Linux.sh`). Latest result: `5_Supporting_Documents/Test_Report.txt`.

## Disclaimer

Educational capstone project. Data is fictitious and not a real company's accounts. Not financial, tax or audit advice.
