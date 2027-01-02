# User Guide

For a step-by-step guide with pictures, see [How to Run the Fraud Scanner](How_to_Run_the_Fraud_Scanner.pdf).

Open `AI_Fraud_Red_Flag_Scanner.html` in Chrome or Edge. The demo company is already loaded.

## Use your own ledger

![Your Data](images/4_your_data.png)

1. Open **Your Data** and click **Load payment ledger** (`.xlsx` or `.csv`).
2. Check the company name and the columns. Only the date, vendor and amount are needed.
3. Click **Run the checks**. Rows that could not be tested are listed on the same page.
4. Click **Load staff list** to compare vendor accounts with staff accounts.

| Extra column | Switches on |
|---|---|
| Invoice number | Better duplicate checking |
| Vendor bank account | Bank change and staff account checks |
| Entered by, approved by | Maker-checker and Connect the Dots |
| Vendor created by, vendor created on | Creator and same-day checks |
| GSTIN, PAN, GSTIN status | GSTIN checks |

Text dates are read as day, month, year. Column choices are remembered on your computer for the next file with the same headings.

**To practise,** load `Practice_Payment_Ledger.xlsx` and then `Practice_Staff_List.xlsx` from the `sample` folder. The columns are matched for you. You should see 61 of 63 rows tested and 5 red flags, with Divya holding all four steps for Gale Consultants.

**For a larger test,** use `Large_Practice_Payment_Ledger.xlsx` and `Large_Practice_Staff_List.xlsx`. They hold 1,619 payment rows, 66 vendors and 24 employees over nine months. You should see 1,611 rows tested, 38 red flags and a score of 70. `Large_Practice_Answer_Key.xlsx` lists what was planted, so you can compare.

## Review the results

![Exceptions](images/3_exceptions.png)

- Click a flag to see the payments and the audit procedure.
- Add a note and mark it **Reviewed** or **False positive**. False positives leave the totals and the score.
- Change the limits and windows under **Method**.

## AI second opinion (optional)

On the Dashboard, click **Get an AI second opinion**. Copy the prompt into an AI assistant you are allowed to use, paste the reply back, check it, and keep it in the report.

## Reports and saving

- **Names on the reports:** under Your Data, fill in **Report details** (company, firm, prepared by) and click **Save details**.
- **PDF report:** check the preview, click **Save as PDF**, and choose "Save as PDF" as the printer.
- **Excel:** downloads the full working.
- **Save work** (under Your Data) keeps your ledger and notes. The file holds client data, so store it safely.

## For developers

With Node.js installed, in the `source` folder: `npm install`, `npm run build`, `npm test`.
