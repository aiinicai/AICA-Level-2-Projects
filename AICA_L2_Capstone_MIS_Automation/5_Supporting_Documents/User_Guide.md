# User Guide - MIS Automation Dashboard

## 1. Start the dashboard
| Step | Windows | macOS / Linux |
|---|---|---|
| 1 | Right-click the ZIP -> **Extract All** | Unzip |
| 2 | Double-click **START_HERE_Windows.bat** (top folder) | Double-click `START_HERE_Mac_Linux.command` (or `bash START_HERE_Mac_Linux.command`) |
| 3 | First run only: a private environment is created and **pandas, openpyxl, python-pptx install automatically** (internet, 1-2 min) | same |
| 4 | The **dashboard window** opens (the black console window can be minimised - do not close it while you work) | same |

Python 3.9+ must be installed (https://www.python.org/downloads/ - tick "Add python.exe to PATH" on Windows).
Alternative: double-click `4_Executable_Files\app.py` or run `python app.py` - it opens the same window. It needs Python with Tk (the default python.org installer includes it).

## 2. Use the dashboard (desktop window)
1. **Browse...** and select your TB `.xlsx`. No file yet? Press **Try with built-in sample TB**, or **Save sample TB template** (top right) to get the layout.
2. Optional: untick the PPT; choose a folder to **also save copies**.
3. Press **Generate outputs** (about 2 seconds; the window stays responsive).
4. Review the results in the window: KPI tiles, charts, tabs for P&L, Profit centres, Cash & KPIs, Checks, Actions (scroll down if your screen is small).
5. **Download** under each output saves it to your **Downloads folder** (then offers to open it) - or press **Download all outputs (ZIP)**.
6. Press **Exit** when finished.

If the TB fails validation, the window lists the failed controls and produces nothing until the TB is corrected.

## 3. Outputs
| File | Content |
|---|---|
| `<Company>_<FY>_<MM>_MIS_Pack.xlsx` | 10 sheets - Cover, Dashboard, PnL_Summary, PC_Matrix, Monthly_Trend, BS_KPIs, Commentary, Checks, Data, Data_BS |
| `..._Financial_Statements.xlsx` | Cover, SOFP, SOPL, SOCE, SOCF, Notes, TB_Mapped, Checks |
| `..._Management_Presentation.pptx` | 11 slides, editable charts, speaker notes |
| `..._AI_Commentary_Prompt.md` | Verified figures + instructions to paste into an AI assistant |

## 4. Your own trial balance - required layout
Same six sheets as the sample (see its README sheet): **TB** (Period YYYY-MM, Balance Type Opening/Movement/Closing, GL Code, GL Name, Profit Center, Debit, Credit), **Budget**, **Prior_Year**, **Mapping**, **Profit_Centers**, **Config**. Every GL must be in Mapping and every profit centre in Profit_Centers.

## 5. Reading the MIS pack
* **Cover** - change *Reporting month* to see any month-to-date / YTD view; everything recalculates.
* Blue = input / source data, black = formula, green = link to another sheet.
* **Fav/(Adv)** - positive = favourable to profit, (negative) = adverse, for income and cost lines alike.
* **Checks** - must read ALL CHECKS PASSED.

## 6. Command-line mode and tests
| Task | Command |
|---|---|
| Batch run on the sample (no dashboard) | `RUN_BATCH_Windows.bat` or `python main.py` |
| Your TB, chosen output folder | `python main.py --input your_tb.xlsx --output your_folder` |
| Setup check + self-test | `CHECK_SETUP_Windows.bat` or `python app.py --check` |
| 43 automated tests | `RUN_TESTS_Windows.bat` -> `tests/test_report.txt` |
(The Excel-recalculation tests need LibreOffice; they are skipped automatically if it is not installed.)

## 7. Troubleshooting
| Problem | Fix |
|---|---|
| Double-clicking `app.py` / `main.py` does nothing or the window flashes | Use **START_HERE_Windows.bat** instead; if it still fails run **CHECK_SETUP_Windows.bat** and read the message |
| "Run from INSIDE the zip" message | Right-click the ZIP -> Extract All, then open the extracted folder |
| "Python 3.9 or newer was NOT found" | Install Python from python.org and tick "Add python.exe to PATH"; if the Microsoft Store opens, close it |
| `No module named 'pip._vendor...'` or pip errors | The folder is inside **OneDrive**, which can corrupt the Python environment. The launcher now keeps its environment in `%LOCALAPPDATA%\MIS_Automation_Dashboard` and repairs it automatically. If it still fails: delete that folder, and move the extracted project to `C:\MIS_Automation` (outside OneDrive), then run START_HERE again |
| Libraries fail to install | Check internet / company proxy; or run `python -m pip install -r requirements.txt` |
| 'no Tk window support (tkinter)' message | Run the Python installer again -> Modify -> tick **tcl/tk and IDLE** -> Install |
| The window does not appear | Look for it in the taskbar; or run `CHECK_SETUP_Windows.bat` |
| "GL codes in TB with no mapping" | Add the GL to the Mapping sheet |
| Closing balances + YTD P&L debits = credits FAIL | The TB does not balance - correct the source extract |
| Cash-flow does not reconcile | Equity moved in a way the tool does not model - post it as a dividend or extend the logic |

## 8. Assumptions
* Income tax = configurable rate x monthly profit before tax (illustrative; confirm the statutory rate before real use).
* Days ratios use YTD P&L; the opening column uses prior-year YTD and is indicative.
* Unaudited management accounts, nature-of-expense presentation (IAS 1). IFRS 18 replaces IAS 1 for annual periods beginning on or after 1 January 2027.
