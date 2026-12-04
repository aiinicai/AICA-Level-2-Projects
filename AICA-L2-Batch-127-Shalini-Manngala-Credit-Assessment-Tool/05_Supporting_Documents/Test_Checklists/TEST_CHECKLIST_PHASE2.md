# Phase 2 test checklist (short version)

Everything is installed, tested and loaded by `UPDATE.bat`. Just tick the lines below.
If something fails: screenshot + what you clicked. Log: `%LOCALAPPDATA%\InnovativeCreditAssessmentTool\logs\app.log`.

## 0. Written by UPDATE.bat (check the black window before the app opens)
- [ ] Test result line says **233 passed** (no "failed").
- [ ] Load report shows financials added for Al Noor and Gulf Steel (or "skipped ... already present" on later runs).
- [ ] Menu: Dashboard, Customer Master, **Financial Information**, **Financial Analysis**, Audit Trail.

## 1. Financial Information
- [ ] Customer Master -> select **Al Noor** -> **Open financials**. Statements tab: 2024, 2023, 2022, all **Verified**.
- [ ] Bank facilities tab: Bank Muscat term loan (available 100,000) and Sohar overdraft (available **-15,000** and overdue 15,000, both red).
- [ ] Receivables ageing: two dates (2023, 2024), 2024 overdue **60.7%** shown red. Payables ageing: one row (overdue 100,000 = 33.3%).
- [ ] **Add ageing** (receivables): type any six amounts; Total and Overdue % update live; Save.

## 2. Verification gate (Gulf Steel)
- [ ] Switch customer to **Gulf Steel**. 2024 is **Draft**. Open it -> Checks -> **Run checks**: red error **BS_BALANCE**.
- [ ] Tick "I have verified..." and Save -> blocked with a message about the unexplained error.
- [ ] Type any explanation in the BS_BALANCE row (last column) and Save -> accepted, status **Verified**.
- [ ] Reopen, change Trade receivables to **810000**, Run checks -> the error is gone.

## 3. Entry and input checks (Desert Logistics, any customer works)
- [ ] **Add statement**: period end `31/12/2024` -> clear date message, nothing saved. Use `2024-12-31`, enter a few figures only, leave the rest empty, Save as Draft (appears as Draft).
- [ ] On a figure tab click **Fill empty boxes on this tab with 0** -> confirmation appears.

## 4. Excel import (Desert Logistics)
- [ ] **Download Excel template...** saves a file you can open (Instructions + Financials sheets).
- [ ] **Import from Excel...** -> choose `C:\ICAT\test_data\Desert_Logistics_import.xlsx`.
      Expected report: **2 imported as DRAFT** (2022, 2023) and **1 skipped** (Column E: invalid date).
- [ ] Open the 2023 draft, check figures, tick verified, Save (no errors expected).
- [ ] Import the same file again -> all skipped (already exist), nothing overwritten.

## 5. Financial Analysis (Al Noor)
- [ ] Ratios tab, latest column (2024): current ratio **1.67x**, quick **1.22x**, debt-to-equity **0.67x**,
      interest coverage **6.00x**, EBITDA margin **12.0%**, net margin **6.0%**, receivable days **82**.
- [ ] Hover over an N/A (if any) to see the reason. Headings and columns fully visible.
- [ ] Trends tab: blue lines (revenue / EBITDA / profit up 11.1%), red lines (**debt-to-equity rose 0.42x to 0.67x**,
      **receivable days rose 27 days**), and a two-panel chart.
- [ ] Validation tab: Gulf Steel findings appear; filter works; **Add / edit explanation** saves.
- [ ] Facilities and ageing tab: OMR totals (sanctioned 700,000; outstanding 615,000; overdue 15,000), warnings for the overdue
      amount and the overdraft over its limit, and receivable ageing deterioration notes.
- [ ] Count line shows draft statements are excluded.

## 6. Safety
- [ ] Audit Trail shows statements, facilities and ageing changes with your name.
- [ ] Close and restart: everything is still there.
