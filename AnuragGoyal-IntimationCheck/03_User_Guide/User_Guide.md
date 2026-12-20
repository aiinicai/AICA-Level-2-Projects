# IntimationCheck: User Guide

## 1. Install (once)

1. Install Python 3.10 or later from python.org. Tick **Add Python to PATH** during setup.
2. Open the `02_Source_Code` folder.
3. Double-click **run_app.bat** (Windows). It installs the packages and opens the app in your browser.
   On Mac or Linux, open a terminal in `02_Source_Code` and run:
   ```
   pip install -r requirements.txt
   streamlit run app.py
   ```
4. The app opens at http://localhost:8501. Your data stays on your computer in `02_Source_Code/data/cases.json`.

## 2. Try it with sample data

In the sidebar, click **Load 7 fictional sample cases**. The dashboard fills with seven cases covering every status.

## 3. Upload the documents (fastest)

1. Download from the e-filing portal (Login → e-File → Income Tax Returns → View Filed Returns):
   the **ITR JSON** or **ITR-V** for the year, and the **intimation u/s 143(1)** PDF
   (also e-mailed to the taxpayer).
2. In the app, open **Upload documents**.
3. If you upload the ITR JSON, skip this step: the PAN and date of birth are read from the JSON and used to open the PDFs.
   Otherwise enter the client's **PAN** and **date of birth / incorporation**. The app uses them to build the PDF password
   (PAN in lower case + DDMMYYYY). If the password is different, type it in **Or type the PDF password**.
   These are used only to open the files and are cleared straight after; they are never saved.
   **Portal helper (optional):** open **Get the files from the income-tax portal** and click
   **Open portal and watch downloads**. The portal opens in a new tab of your normal browser. Log in as usual
   (PAN, password, OTP), go to e-File → Income Tax Returns → View Filed Returns and download the JSON / ITR-V and
   the intimation for the year. Back in the app, click **Refresh**: the new files show under **Files caught**.
   Click **Stop watching**, then **Read documents** (no need to use the upload boxes). Check that the Downloads
   folder shown is the one your browser saves to.
4. Or upload the ITR JSON (preferred, as it has every head) or the ITR-V PDF, and the intimation PDF.
5. Click **Read documents**. The figures appear in a table, with notes on anything not found.
6. Check the figures against the documents, correct any cell, and click **Save case and compare**.
   The case is saved under the masked PAN (for example AAXXXXXX9Z).

Try it with the fictional files in `02_Source_Code/sample_data/` (PAN AAAPZ9999Z, date of birth 01/01/1980).

## 3A. Or add a client's return by hand

1. Go to **Entry** and choose **New case**.
2. Enter a short **client reference** (for example `CL-101`). Do not use the PAN.
3. Enter the assessment year, ITR form and filing date.
4. In the left column type the figures **as filed** (from the ITR computation / ITR-V).
5. In the right column type the figures **as processed** (from the section 143(1) intimation).
6. Refund is a positive number; tax payable is a negative number.
7. Click **Save case**. The status is shown at once.

To load many clients at once, fill `sample_data/sample_cases.csv` (same columns) and use **Import clients from CSV** in the sidebar.

## 4. Review the comparison

Go to **Comparison & action note** and pick the client.

- Each head with a difference above ₹10 is flagged **adverse** (against the client) or **favourable**.
- Each flag shows a likely reason, a suggested action and the source to check (Form 26AS, AIS, challan, Form 16 and so on).
- Turn off **Show flagged heads only** to see all 18 heads.
- **Suggested next steps** lists the distinct actions for the case.
- **Action note (draft)** gives a rectification request under section 154 with the figures filled in. Add your name, then edit and review the text before using it.
- When the matter is resolved, add a closing note and click **Mark as closed**.

## 5. Track the refund

Go to **Refund tracker**. The table shows each case's expected refund, refund per intimation, amount credited and any short credit. To record a bank credit, pick the client, enter the amount, date and interest received, and click **Save credit**. The status changes to Refund received or Short credit.

## 6. Dashboard

The dashboard counts cases by status and lists every case that needs action with its next step, plus the total refunds due, refunds credited and demands raised.

## 7. Export

On **Export**:
- **Excel working paper**: a summary sheet, one sheet per client with flagged rows highlighted, and the rule table.
- **CSV** of all cases, for backup or re-import.
- **Client note**: a plain-language one-page summary for the client.
- **Action note draft**: the rectification request as a text file.

## 8. Status meanings

| Status | Meaning | What to do |
|---|---|---|
| Matched | Intimation agrees with the return | Nothing |
| Adjusted, action needed | At least one head differs by more than ₹10 | Review the flags and act |
| Refund pending | Refund due, not yet credited | Watch the portal; check the bank account is pre-validated |
| Refund received | Full refund credited | Nothing |
| Short credit | Less credited than the intimation refund | Check the refund status; raise a re-issue request or grievance |
| Closed | Marked done by the CA | Nothing |

## 9. Good practice

- Never enter a PAN, name or bank details; use a client reference.
- The rule table is a guide. Check every suggestion against the Act, the intimation and the portal before acting.
- Section numbers refer to the Income-tax Act, 1961 (AY 2026-27 and earlier). For later tax years, check the Income-tax Act, 2025.
