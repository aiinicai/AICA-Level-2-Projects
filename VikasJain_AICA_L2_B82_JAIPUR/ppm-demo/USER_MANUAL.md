# Personal Portfolio Manager (PPM): User Manual

**Version:** 0.3.1 demo · **For:** Windows 10 or 11 (64-bit) · **Tested on:** Windows 11

PPM keeps a family's financial records in one place, on your own PC:
- family members and their identity documents
- bank accounts and statements
- investments, insurance, gold and property
- home loans, other loans and credit cards
- salary and pay slips, checked against the bank
- where the money goes: spending, income and investment charts you can click into
- regular payments such as subscriptions, a calendar of due dates, and reminders
- a dashboard you can click into, like a business dashboard
- goals, an insurance check, missing nominees, and an emergency file for your family
- export of any screen to PDF, Excel, Word, JSON or CSV
- net worth, and documents such as statements and invoices

Everything is stored **encrypted** on your PC. The app **never connects to the internet**: it sends nothing and fetches nothing, including prices, rates and updates.

> **This is a demo build.** It opens a **demo vault** that already holds a made-up family. Use only the demo data and the sample files that come with it. **Do not enter real account numbers, passwords or documents.** The orange "DEMO MODE" bar at the top of every screen is a reminder.

---

## Contents
1. [Before you start](#1-before-you-start)
2. [Install and open the app](#2-install-and-open-the-app)
3. [Create your vault and choose a PIN](#3-create-your-vault-and-choose-a-pin)
4. [Save your recovery key](#4-save-your-recovery-key)
5. [A tour of the screens](#5-a-tour-of-the-screens)
6. [Try it: import the sample bank statements](#6-try-it-import-the-sample-bank-statements)
7. [Everyday tasks](#7-everyday-tasks)
8. [Backup and restore test](#8-backup-and-restore-test)
9. [Security: PIN, lock and recovery key](#9-security-pin-lock-and-recovery-key)
10. [Remove the app](#10-remove-the-app)
11. [Questions and problems](#11-questions-and-problems)

---

## 1. Before you start

You need:
- a Windows 10 or 11 PC (64-bit) and about **250 MB** of free disk space;
- the app download **`PPM-Windows-v0.3.1-demo.zip`** (about 77 MB);
- the **`sample_data`** folder from this repository (see [section 6](#6-try-it-import-the-sample-bank-statements)).

You do **not** need Python, an internet connection or administrator rights.

---

## 2. Install and open the app

1. **Download** `PPM-Windows-v0.3.1-demo.zip` from this project folder on GitHub (click the file, then the download button).
2. **(Optional) Check the download.** Open PowerShell in your Downloads folder and run:
   ```powershell
   Get-FileHash .\PPM-Windows-v0.3.1-demo.zip -Algorithm SHA256
   ```
   The result must match the SHA-256 value in `SHA256SUMS.txt` in this project folder. If it doesn't, don't run the file; download it again.
3. **Unzip it.** Right-click the zip → **Extract All...** → choose a folder, for example `C:\PPM`. Use a normal folder on your own disk. Don't run the app from inside the zip.
4. **Install it (recommended).** In the extracted folder click **File → Open Windows PowerShell** and run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\Install-PPM.ps1
   ```
   It checks every file, copies the app to `%LOCALAPPDATA%\Programs\PPM`, runs a 30-second self-test on made-up data, and adds **Personal Portfolio Manager** to the Start menu. No administrator rights are needed. It ends with `Installed: ...`. If a check fails it stops and changes nothing.
   **Or run it without installing:** open the `ppm` folder and double-click **`ppm.exe`**.
   - Keep `ppm.exe` together with the `_internal` folder next to it; the app needs both.
   - **Tip:** right-click `ppm.exe` → **Send to → Desktop (create shortcut)** to start it from your desktop.
5. **If Windows says "Windows protected your PC":** this app is not code-signed yet, so Windows doesn't recognise it. Click **More info**, then **Run anyway**. You only need to do this once.

---

## 3. Create your vault and choose a PIN

The first time you open the app, it asks you to create the **demo vault**: the encrypted store for your data.

![Create the demo vault](images/01_create_vault.png)

1. In **PIN (4 digits)**, type a 4-digit PIN that you'll remember, for example one you don't use for your bank cards.
2. Type the same PIN in **Type the PIN again**.
3. Click **Create demo vault**.
4. The app shows your **recovery key**. Go to [section 4](#4-save-your-recovery-key) before you click anything else.

**About your PIN:**
- It must be exactly **4 digits (0–9)**. Letters and spaces are not accepted.
- It works **only under your Windows account on this PC**. Somebody who copies the vault files to another PC can't open them with the PIN.
- The app asks for the **same PIN again** before sensitive actions: showing a full account number or password, copying it, exporting, deleting for good and checking the vault.

---

## 4. Save your recovery key

Right after you create the vault, the app shows your **recovery key** once. It never shows it again.

1. Write the key down on paper, **or** click **Save recovery sheet as text file...** and save it somewhere safe (a USB stick you keep locked away, not the same PC).
2. Tick **I have stored my recovery key safely**.
3. Click **Continue**.

**You need the recovery key when:**
- you forget your PIN;
- you move to a new PC or a different Windows account;
- you restore a backup on another PC.

> **If you lose both your PIN and your recovery key, the data can't be opened by anyone, including the app's maker.** There is no "forgot password" email, because the app never goes online.

---

## 5. A tour of the screens

After the vault is created you see the main window. Across the top:
- **DEMO MODE** bar: a reminder that this is synthetic data.
- **Status line:** "Unlocked" and where the vault is stored.
- **Member** and **Financial year:** every screen follows these two choices. **All members (family)** shows the whole family; pick one person to see only their accounts, assets, loans and goals. The financial year runs from 1 April to 31 March; until you pick one, the app shows the latest year that has transactions.
- **Red reminder line:** for example "Backup overdue". These go away when you act on them.
- **Large print:** makes all text bigger. Click again for normal size.
- **Lock (Ctrl+L):** locks the app at once. It also locks itself after **5 minutes** without use (you can change this on **Home → Security**).
- **Export this page...** (right of the tabs): saves what you are looking at as **PDF, Excel, Word, JSON or CSV**. It asks for your PIN, never includes passwords, and shows account and identity numbers masked. The saved file is not protected by the app; delete it when you are done.

![Member and year chosen](images/17_scope_one_member.png)

Below these are the tabs.

### Home
Home has six parts, as tabs inside it.

**Dashboard**

![Home: dashboard](images/02_home_dashboard.png)

Six cards (net worth, assets, liabilities, income, spending, savings rate) and five charts: spending by category, income and spending by month, top payees, net worth at each month end, and what the assets are.
- **Click** a slice or bar to filter all the other charts by it, for example only "Groceries". **Clear filters** undoes it.
- **Double-click** a category to open it: category → payee → the transactions, and from a transaction **Open source document** shows the statement it came from. **< Up one level** goes back. Double-click a month to keep only that month.
- The table under the charts holds the figures behind them, and they go into any export.

![Dashboard: one category opened](images/16_dashboard_drill_category.png)

**To do**

![Home: to do](images/03_home_to_do.png)

A list of **things that need your attention**, most urgent first: overdue backups, values that are out of date, payments the app wants you to check, documents to confirm, bills and EMIs due soon, a salary credit that differs from the pay slip, regular payments to review, and accounts with no activity for a long time. Each row has a button that takes you straight to the fix. The shaded box says **what changed since you last opened the app**.

**Upcoming** (was the Calendar tab)

![Home: upcoming](images/04_home_upcoming.png)

Everything that falls due: EMIs, card payments, insurance premiums, maturities, expected regular payments and your own reminders. Dates with something due are bold; click a date and tick **Only the day I click** to see just that day.
- **Add reminder**, **Edit reminder**, **Delete reminder**; a reminder can repeat monthly, quarterly, half-yearly or yearly. **Mark done** moves a repeating one to its next date.
- **Reminder settings:** how many days ahead Home shows things due (7 at first), and after how many days without a transaction an account counts as inactive (365 at first).
- Reminders never leave the PC. Windows may show a short notice such as "2 item(s) due in the next 7 days", without names or amounts.

**Family members**

![Home: family members](images/05_home_family_members.png)

Name, relationship, date of birth, contact details and residential status. **Add member**, **Edit**, **Delete**.

**Backup** and **Security**: see [section 8](#8-backup-and-restore-test) and [section 9](#9-security-pin-lock-and-recovery-key).

### Identity
Identity documents for each member, such as PAN or passport. Numbers are shown masked (for example `XXXX1234`). **Reveal (PIN)** and **Copy (PIN)** ask for your PIN first.

### Accounts
![Accounts tab](images/09_accounts.png)

Bank accounts: holders and their shares, bank, branch, type, currency, opening balance, today's balance and nominees.
- **Add account (PIN):** add a new account. The full account number and net-banking details are stored encrypted. A card's CVV is never stored.
- **Edit details:** change non-secret details such as branch or nominees.
- **Credentials (PIN):** view or change the account number, net-banking IDs and locker details.
- **Exchange rates...:** rates you type yourself (INR per 1 unit of a foreign currency, and the date), used to count foreign accounts in INR. Nothing is fetched.
- **Credit cards** are accounts too: choose the type **Credit card** and fill in **Credit limit**, **Statement day** and **Payment due day** (days of the month). Card spending is a negative balance, which counts as money owed. The card then appears in **Loans and cards**.

### Transactions
![Transactions tab](images/10_transactions.png)

Every bank entry, with its source. Buttons:
- **Import statement...:** bring in a bank statement (CSV, Excel or PDF). See [section 6](#6-try-it-import-the-sample-bank-statements).
- **Add entry (incl. cash)...:** type an entry by hand, including cash spending.
- **Set category...** and **Category rules...:** label entries, for example "Groceries", and teach the app to label similar entries automatically.
- **Transfers...:** match money moved between two family accounts so it isn't counted twice.
- **Statements...:** list imported statements, undo an import, or show mismatches.
- **Show source:** show where an entry came from.
- **Export...:** save a copy (asks for your PIN). **Export this page...** at the top does the same in any of the five formats.

### Assets
![Assets tab](images/11_assets.png)

Investments and other things you own or owe: mutual funds, shares, FDs, PPF, EPF, NPS, insurance policies, gold, property, loans and so on.
- **Add item...**, **Edit...**, **Delete**
- **Add value...:** record today's value. The app never fetches prices; you type them.
- **Values and history...:** past values and the change history.
- **Documents...** and **Fill from a document...:** link an invoice or statement, or copy details from it.

### Net worth
![Net worth tab](images/12_net_worth.png)

What the family owns minus what it owes, on any date, for the whole family or one member.
- Choose **As on** (date) and **For** (family or a member), then click **Show**.
- **Flags** warn you about anything doubtful, for example a value older than 90 days.
- **Export balance sheet...**, **Export asset register...**, **Export history...:** save as PDF or JSON (asks for your PIN).
- The line chart and the lower table show net worth at each month end. Click a point on the chart to see the balance sheet on that date.
- Home loans and credit cards are counted under **Liabilities**.

### Analysis
![Analysis: spending](images/18_analysis_spending.png)

Where the money goes and comes from. Five tabs inside: **Dashboard** (the same as on Home), then:
- **Spending** and **Income:** choose the dates (or **Quick dates...**) and the person, then click **Show**. The columns show each month; the bars show each category.
  - **Click a bar** to go one level down: category → payee → the transactions themselves. **< Back** goes up again.
  - **Click a month** column to look at that month only; click it again to see all months.
  - Select a transaction and click **Open source document** to see the statement it came from (two clicks from any figure), or **Show in Transactions**.
  - Money moved between two family accounts (confirmed transfers) is left out, so nothing is counted twice.

- **Investments:** the value of each investment, what you paid in, what was paid back, the gain, and the **return a year (XIRR)**. Click a bar to see one class only; select an item to see its payments below. The return can be worked out only for items with payments linked to them (from Home or Transactions) and a value.

![Analysis: investments](images/19_analysis_investments.png)

- **Regular payments:** payments the app found repeating to the same payee at a steady interval (monthly, quarterly, half-yearly, yearly), with what they cost a year. Select one and click **Keep**, **Cancel it** (a reminder for you to stop it with the bank or provider; the app warns if it is still charged later) or **Ignore**. **Undo decision** clears your choice.

![Analysis: regular payments](images/20_analysis_regular_payments.png)

### Loans and cards
![Loans and cards tab](images/21_loans_and_cards.png)

- **Add loan:** copy the figures from the sanction letter: lender, borrowers and their shares, loan amount, interest rate, number of EMIs, disbursal date, first EMI date, and the EMI if the letter gives it. Choose the account the EMIs are paid from and a few words that appear in the EMI debit (for example `HOUSING`): the app then checks that each EMI shows up in the bank.
- **Schedule:** every EMI split into interest and principal, the balance after each one, and this financial year's interest and principal, for your tax adviser to compare with the lender's certificate.
- **What if I prepay?** shows the interest saved and the new end date or EMI. Nothing is saved. **Record a prepayment** saves one you have made.
- **Lender check:** type the balance from the lender's statement. If it differs from the app's figure, the app flags the difference and never changes either figure.
- The lower table shows each **credit card**: what is owed, the limit and how much of it is used, the last bill, what is still to pay and by when.

The app works out interest monthly on the reducing balance, the usual method. Some lenders calculate differently; "Lender check" shows any difference.

### Salary
![Salary tab](images/22_salary.png)

- **Add pay slip:** choose the person, the month (YYYY-MM), the account the salary goes into, and type each line as printed. The form starts from your last pay slip, so usually only a few lines change.
- The **Check** column says whether the bank shows a salary credit equal to the net pay in that month (or up to 10 days after). **DIFFERENT** or **NOT FOUND** also appears on Home. **Link bank credit** lets you choose the credit yourself.
- **Pay slip components:** add or remove lines (allowances, deductions) to match your own pay slip.
- The box below shows the **annual summary** for the chosen financial year: each component, gross, deductions, net pay and what was credited.

### Planning
![Planning: goals](images/23_planning_goals.png)

Four tabs inside:
- **Goals:** for example a child's college or retirement. Type what it would cost **today**, the target date and the person; link the investments set aside for it. The app shows what it will cost then (after inflation), what the linked savings may grow to, what is still to save, and the **saving needed each month**. Select a goal to see the working. **Assumptions...** sets inflation and return (6% and 8% at first: your own figures, not forecasts). Nothing here is advice.
- **Insurance check:** finds the same policy entered twice, two policies of one kind for the same person, people with no cover by your own rules (**Change the cover rules...**), and renewal dates that have passed.

![Planning: insurance check](images/24_planning_insurance.png)

- **Nominees and documents:** accounts and assets with no nominee, assets with no document, members with no identity record. **Fix it (open the item)** takes you there.

![Planning: nominees and documents](images/25_planning_gaps.png)

- **Emergency dossier:** a file for your family if something happens to you: whom to call, instructions, and what you hold where. Type your notes, **Save my notes**, then **Make the PDF...** (asks for your PIN). Choose **Large print** if needed. Numbers are masked unless you tick full numbers. You can give the PDF its own password; this uses the older RC4 128-bit method, which keeps casual eyes out but is not strong encryption. Passwords and net-banking details are never included.

![Planning: emergency dossier](images/26_planning_dossier.png)

### Documents
![Documents tab](images/13_documents.png)

Statements, invoices, policies and other files, stored encrypted inside the vault.
- **Add files...:** add documents from your PC. The app reads them, guesses what they are and files them.
- **Import drop folder now** and **Open drop folder:** put files in the drop folder and the app picks them up.
- **Open:** view a document inside the app.
- **Confirm / edit details** and **Teach the app...:** check the app's guess or correct it.
- **PDF password...:** for password-protected PDFs. The password is not stored.
- **Save a copy (PIN):** save an unencrypted copy outside the vault.
- **Import transactions...:** import a statement's entries straight from here.

### Recycle bin
![Recycle bin tab](images/14_recycle_bin.png)

Anything you delete goes here first. Select it and click **Restore** to bring it back, or **Delete permanently (PIN)** to remove it for good.

---

## 6. Try it: import the sample bank statements

This walk-through uses the files in **`sample_data/statements/`** from this repository. All names, numbers and amounts in them are made up.

| File | What it is |
|---|---|
| `sample_statement_salary_account.csv` | 23 entries for Jan–Mar 2026 on a made-up salary account. Opening balance ₹1,25,000.00, closing ₹1,45,350.00. |
| `sample_statement_spouse_account.csv` | 1 entry on a second made-up account: the ₹25,000 transfer from the salary account. Opening ₹50,000.00, closing ₹75,000.00. |

### Step 1: add the two accounts
1. Go to the **Accounts** tab and click **Add account (PIN)**. Type your PIN when asked.
2. Fill in:
   - **Holders:** Demo Owner
   - **Bank:** Example Bank
   - **Account type:** Savings
   - **Currency:** INR
   - **Status:** Active
   - **Opening balance:** `1,25,000.00`
   - **Opening balance as on:** 2026-01-01
   - **Full account number:** `TEST00000001` (a made-up number)
3. Click **Save**. The app may remind you that no nominee is recorded; that's fine for this test.
4. Add the second account the same way, with these changes:
   - **Holders:** Demo Spouse
   - **Opening balance:** `50,000.00`
   - **Full account number:** `TEST00000002`

### Step 2: add the statements to the vault
1. Go to the **Documents** tab and click **Add files...**.
2. Open the `sample_data/statements` folder, select **both** CSV files and click **Open**.
3. They appear in the list as bank statements.

### Step 3: import the salary account statement
1. Go to the **Transactions** tab and click **Import statement...**.
2. **Statement document:** choose `sample_statement_salary_account.csv`.
3. **Into account:** choose the **Example Bank** account held by Demo Owner.
4. Click **Read the statement**. The app shows:
   - the file as it read it;
   - which column it thinks is the date, description, money out, money in and balance. Check these.
5. Check the summary line. It should say **23 rows read** and **RECONCILED**, which means every running balance in the file matches the app's own sum to the last paisa.
6. Click **Import**.

![Transactions after import](images/27_transactions_after_sample_import.png)

**If the columns are wrong:** pick the right column for each item (Date, Description, Money out, Money in, Balance), check **Date order** and click **Preview with this mapping**. The app remembers your choice for the next statement in the same layout.

**If it says DOES NOT RECONCILE:** the app shows which rows don't match. The PDF sample below shows this on purpose. You can still import, and those rows are flagged. Nothing is changed or "adjusted" behind your back.

### Step 4: import the spouse account statement and match the transfer
1. Click **Import statement...** again.
2. Choose `sample_statement_spouse_account.csv`, and the Example Bank account held by **Demo Spouse**.
3. Click **Read the statement**, check it says **RECONCILED**, and click **Import**.
4. Click **Transfers...** → **Look for transfers**. The app suggests the ₹25,000 on 3 Jan 2026 as one transfer between the two accounts and explains why.
5. Select it and click **Confirm**. That money now counts as moved within the family, not as spending or income.

### Step 5: see the result
- **Accounts:** the salary account shows ₹1,45,350.00 and the spouse account ₹75,000.00.
- **Home:** the app may ask about some entries, such as whether a premium is an investment. Use the buttons there to decide.
- **Net worth:** click **Show** to see the totals with the new accounts included.

### The other sample files
- **`sample_data/documents/`** holds made-up PDFs: a bank statement, a gold invoice, a PPF statement and a ULIP statement. Add them in **Documents → Add files...** to see how the app recognises, files and shows them.
- **Try the PDF statement to see how the app reports a mismatch.** `bank_statement_synthetic_2page.pdf` is the salary account's statement as a 2-page PDF, with one entry deliberately missing (the ₹7,800 on 5 Feb 2026). Add an empty savings account for it (opening ₹1,25,000.00 as on 2026-01-01), then use **Import statement...**:
  - The app reads all **22 entries** from both pages and splits each line into date, description, money out, money in and balance.
  - It says **DOES NOT RECONCILE** and points to the 8 Feb 2026 row, where the balance is ₹7,800.00 short.
  - It also lists the page headings and footers it skipped.
  - Click **Cancel**, or import it to see the flagged row. Nothing is adjusted behind your back.
  - Don't import it into the account you used in Steps 1–4; that would bring in the same entries twice.
- **`sample_data/reference/`** holds the made-up family, accounts, policies, gold, property and values as plain CSV lists. They're for reference: you can type any of them in by hand, or compare them with what the app shows. The app doesn't import these lists directly.

---

## 7. Everyday tasks

| To... | Do this |
|---|---|
| Record a cash expense | **Transactions → Add entry (incl. cash)...** |
| Update the value of an investment | **Assets** → select it → **Add value...** |
| See net worth on a past date | **Net worth** → set **As on** → **Show** |
| Find where a figure came from | Select it → **Show source** |
| Undo a statement imported into the wrong account | **Transactions → Statements...** → select it → **Undo import** |
| Bring back something you deleted | **Recycle bin** → select it → **Restore** |
| Make text bigger | **Large print** (top right) |
| Lock the app now | **Lock (Ctrl+L)** |
| See where the money went last month | **Analysis → Spending** → **Quick dates... → This month**, then click a bar |
| Stop a subscription you no longer want | **Analysis → Regular payments** → select it → **Cancel it**, then cancel it with the provider |
| Record this month's pay slip | **Salary → Add pay slip** |
| Check a loan against the lender | **Loans and cards** → select it → **Lender check** |
| Be reminded of something | **Home → Upcoming → Add reminder** |
| See one person's figures for one year | Choose them in **Member** and **Financial year** at the top |
| Save any screen as Excel, Word or PDF | **Export this page...** (top right) |
| Plan for a goal | **Planning → Goals → Add goal** |

---

## 8. Backup and restore test

Your data lives in one place on this PC. A backup protects you if the disk fails or the PC is lost.

1. Go to **Home → Backup**.

![Home: backup](images/06_home_backup.png)

2. **Change backup folder...:** choose a USB drive or external disk. Don't choose a folder on the same disk.
3. **Back up now:** writes one encrypted backup file. The app keeps the **last 12** backups in that folder.
4. **Restore test:** asks for your PIN, opens the latest backup in a temporary folder and checks every record, every document and the audit trail. It should end with **RESULT: PASS**. Your live data isn't touched.

The app reminds you on the Home tab when a backup is **older than 7 days** or a restore test is **older than 90 days**.

**Restoring on a new PC:** install the app there and open it. As there is no vault yet, the first screen shows **New or replacement PC? Restore a backup file here...**. Choose the backup file, type your **recovery key** (not your PIN), then choose a PIN for that PC. The app checks every record and document before it opens, and never overwrites an existing vault.

---

## 9. Security: PIN, lock and recovery key

**How your data is protected:**
- Everything in the vault is encrypted with AES-256.
- The key that opens it needs **both** your PIN **and** your Windows account on this PC.
- Sensitive details, such as full account numbers and passwords, have an extra layer and need your PIN again each time.
- The app never connects to the internet.

**Wrong PIN:** after 5 wrong tries, the app makes you wait before the next try. The wait starts at 5 seconds and doubles each time, up to 5 minutes. Wrong tries anywhere in the app count, including the PIN asked before sensitive actions.

**Protect your Windows account:** because the PIN has only 4 digits, your Windows password and disk encryption are an important part of the protection. Use a strong Windows password and turn on **BitLocker** (or **Device encryption**) in Windows Settings if your PC supports it.

On **Home → Security**:

![Home: security](images/07_home_security.png)

- **Change PIN:** type the current PIN, then the new one twice.
- **Check my recovery key:** type your recovery key to confirm it's correct, without changing anything. Do this now and then.
- **Lost the recovery key? Make a new one (PIN):** if you lose the paper but still know your PIN. The app shows a new key once; save it like the first. The old key stops working. Back up straight away: backups made before this still need the old key.
- **Idle lock time...:** lock after 1, 2, 5 (the default), 10 or 15 minutes without use.
- **Verify every record, document and the audit chain:** a full check that nothing has been changed or damaged. Asks for your PIN.

**Forgot your PIN?** On the unlock screen, click **Forgot your PIN, or a new PC? Unlock with recovery key**. Type the recovery key, then choose a new PIN.

![Unlock screen](images/28_unlock.png)

**Start over with a fresh demo vault:** on the unlock screen, click **Start a new demo vault**. The old one is renamed and kept, not deleted.

---

## 10. Remove the app

1. Close the app.
2. If you used the installer, run `Uninstall-PPM.ps1` from the extracted folder the same way. Otherwise delete the folder you unzipped (for example `C:\PPM`).
3. To also remove the demo vault and its data, delete this folder. Paste the path into File Explorer's address bar to find it:
   ```
   %LOCALAPPDATA%\PPM\demo
   ```
   This deletes the demo data for good. Your backups in other folders aren't touched.

---

## 11. Questions and problems

**Windows blocks the app ("Windows protected your PC").**
Click **More info → Run anyway**. The app is not code-signed yet. Check the download with the SHA-256 value first ([section 2](#2-install-and-open-the-app)).

**Nothing happens when I double-click `ppm.exe`.**
Make sure you extracted the whole zip and that `_internal` sits next to `ppm.exe`. Some antivirus programs hold new, unsigned programs for a scan; wait a minute and try again.

**"This vault is locked to another Windows user or PC".**
The vault, or the backup, was made under a different Windows account or on a different PC. Use **Unlock with recovery key**.

**"Wrong PIN" and now I have to wait.**
That's the protection against guessing. Wait for the countdown, then type the PIN carefully. If you've forgotten it, use the recovery key.

**Does the app send my data anywhere?**
No. It has no internet features at all: no updates, no prices, no telemetry.

**Can I use my real data?**
Not in this demo build. Real data is only allowed after the full security review of a later version is signed off.

**Where is my data stored?**
In `%LOCALAPPDATA%\PPM\demo` under your Windows account, encrypted.

**The text is too small.**
Click **Large print** at the top right.
