---
title: "Tally Business Dashboard 5.5 - Open Edition (5.9)"
subtitle: "User guide: install, link companies, backup to local folder and Google Drive"
date: "December 2026"
---

# 1. What has changed

- **No licence key, no password, no internet.** The program opens for any Tally company on any computer. Nothing is checked online.
- **Backup and restore** has been added: to a folder on the computer and to Google Drive.
- Everything else is as in version 5.3: the Management summary (Part 1), the Detailed report (Part 2), and downloads in PDF, Word and Excel.

# 2. Install on any computer

Needs Windows 10 or 11 (64-bit), Chrome or Edge, and TallyPrime.

1. Copy **TallyDashboard_Setup.exe** to the computer and double-click it.
2. If Windows shows "Windows protected your PC", click **More info > Run anyway**. (This appears because the program is not code-signed.)
3. Click **Yes** to install. It adds a Desktop shortcut and a Start-menu entry. No administrator rights are needed.

# 3. Allow the program to read Tally (once per computer)

In TallyPrime press **F1 (Help) > Settings > Connectivity > Client/Server configuration**. Set **TallyPrime acts as: Both**, Port **9000**. Restart TallyPrime once.

# 4. Open a company

1. Open the company in TallyPrime (**Alt+F3** to open more than one).
2. Start **Tally Business Dashboard**.
3. The program finds Tally by itself and lists the open companies. Click **Open dashboard** for the one you want. Its data is read once and kept on the computer.
4. For another company, choose **+ Link another company** in the list at the top.
5. After posting new entries in Tally, click **Refresh from Tally**. Figures change only then.

# 5. Backup

Open **Backup & restore** in the left menu (under Setup).

| Setting | Meaning |
|---|---|
| Local folder | Where backup files are saved. Default: Documents\\TallyDashboard Backup |
| Google Drive folder | A folder inside your Google Drive. Leave blank to skip Drive. |
| Back up automatically once a day | One backup each day the program is open |
| Keep the latest N backups | Older backups in each folder are deleted |

A backup is one zip file holding every linked company, its saved Tally data and your settings.

## 5.1 Backup to a local folder

1. Open **Backup & restore**, check the Local folder, and click **Save settings**.
2. Click **Back up now**. The file name is `TallyDashboard_Backup_date_time.zip`.
3. To keep a copy elsewhere, click **Download a backup file** and save it on a pen drive or another disk.

## 5.2 Backup to Google Drive

The program does not ask for your Google password. It saves the file into the folder of **Google Drive for desktop**, and Drive uploads it by itself.

1. Install **Google Drive for desktop** from drive.google.com/drive/download and sign in.
2. In **Backup & restore**, click the button **Use G:\\My Drive** if it is shown, or type a folder inside My Drive, for example `G:\My Drive\TallyDashboard Backup`.
3. Click **Save settings**, then **Back up now**. The file appears in your Google Drive on the web after Drive syncs.

If Google Drive for desktop cannot be installed, use **Download a backup file** and upload it to drive.google.com by hand.

# 6. Restore, or move to another computer

1. Install the program on the new computer (section 2).
2. Copy the backup zip there (from the pen drive, or from Google Drive).
3. Open **Backup & restore**, type the file path in **Restore from this file** (or click **Restore** next to a file in the list), and confirm.
4. The dashboard reloads with all companies. The current data is saved first, in a file named `..._before_restore_...zip`.
5. If Tally is on this computer, click **Refresh from Tally** to read the newest data.

# 7. Uninstall

Windows **Settings > Apps > Tally Business Dashboard > Uninstall**. Keep the data if you may install again, or make a backup first.

# 8. Troubleshooting

| What you see | What to do |
|---|---|
| Cannot reach Tally | Open TallyPrime and the company. Set Connectivity to Both. Restart TallyPrime once. |
| Company not in the list | Open it in TallyPrime (Alt+F3) and click **Search again**. |
| Cannot use the folder (backup) | Check the folder path and that the drive exists, then save again. |
| Drive folder shows no new file | Wait for Google Drive for desktop to finish syncing; check its icon in the taskbar. |
| Restore failed: not a valid backup | Choose a file made by this program: `TallyDashboard_Backup_....zip`. |
| Could not save ... (is it open in Excel?) | Close Excel and click Refresh again. |


# What is new in version 5.5: plain-language management report

**Part 1 - Management summary** now opens with a cover page of key figures and a few "in simple words" lines, followed by nine sheets, each on its own page:

| Sheet | What it shows |
|---|---|
| 1 Sales | Total sales, contract and material; state-wise, site-wise, month-wise; ledger-wise with cost centres |
| 2 Purchases | State-wise purchases; material used as % of sales |
| 3 Expenses | Every expense head, as % of sales; head-wise and site-wise; ledger-wise |
| 4 Profit | State-wise and site-wise profit |
| 5 Cash and bank | Opening, received, paid and balance for cash and each bank; head-wise; cash flow in simple words |
| 6 Bank interest | Interest paid and average rate for each bank; bank charges |
| 7 Debtors | Opening, bills issued, received, outstanding (oldest bill first), by site and by age; party-wise and site-wise |
| 8 Creditors | The same for suppliers |
| 9 GST | State-wise liability, input credit, paid by credit and in cash |

**If sales show as zero.** Some companies book sales in a group such as *Contract Receipts* that Tally does not treat as Sales Accounts. The program now finds such ledgers itself and tells you which ones it counted. If it still misses one, open **Settings**, go to the box **"Is any sales missing?"**, choose **Count as sales** for the ledger and press **Save settings and recalculate**.

**Age of debtors and creditors** is now counted up to the date your Tally data was taken (shown in the report), not up to the end of the financial year.

**Ledger-wise and cost-centre-wise** tables are at the end of the Sales, Purchases and Expenses sheets and in the Part 2 tab *Ledger & cost-centre wise*.

Bank interest is matched to a bank when the interest entry is posted against that bank; otherwise it is matched by the bank name in the ledger name, and anything else is shown as "Not linked to a bank account". The average rate is shown only for overdraft / cash-credit accounts.


# What is new in version 5.6

**Tally path, port and computer.** On the screen *+ Link another company* there is now a visible box **Tally connection**. Type the Tally computer (localhost for this PC), the Tally port (leave empty to find it automatically) and the **Tally folder** (for example `C:\Program Files\TallyPrime`). **Save and search** looks for Tally with these details, and **Start TallyPrime** opens Tally from the folder you typed. The settings are remembered.

**Compare periods.** The new menu **Compare periods** (under Part 1) puts any periods side by side: this month, last month, a quarter, a financial year, the same period last year, or any dates you type (up to 6). It shows sales, purchases, expenses, profit, cash and bank, debtors, creditors, interest and GST for every period, the change between the last two periods, and a **Consolidated** column that adds all the chosen periods together. State-wise, site-wise, expense-head-wise, bank-wise, GST and ledger-wise comparisons follow. Every table can be exported to Excel or CSV.

**Old dashboard on port 8765.** If an old version-3 dashboard (from `C:\TallyToPowerBI`) is still running, it can hide the new program. Run `Stop_Tally_Dashboard.bat` from that folder, or restart the computer, before opening the new program.


# What is new in version 5.7: the MD report

The first screen is now a **two-page MD report** written for the managing director:

1. **Scorecard**: sales, profit, cash and bank, what customers owe, what we owe suppliers, bank interest, each with a red / amber / green colour and the change from the earlier period.
2. **Is the business healthy?** Five lines in plain words: profit, cash, collections, supplier dues, overall position.
3. **What needs your attention**: the six biggest problems, each with the amounts, the party or site involved, and the action to ask the team for (overdue customers, overdraft and interest, loss-making states and sites, costs that are rising, late supplier payments, GST paid in cash).
4. **Page 2**: where profit is made and lost (states, best and weakest sites), where we stand on money (each bank, customers, suppliers, net position), and the biggest costs as a percentage of sales.

The nine detailed sheets are still there under **Management schedules**, and **Compare periods** puts months or years side by side.


# What is new in version 5.8: management report in your own format, with annexures

The menu **Management report + annexures** follows the company's own MIS and the requirement note:

| Part | Content |
|---|---|
| A | Turnover, material, contractors, labour, other expenses, net profit and profit % of sales |
| B | Debtors party-wise: opening, bills, received, outstanding, days outstanding (oldest bill and average age), age buckets (oldest bill adjusted first) |
| C | Creditors (suppliers): same layout |
| D | Contractors, shown separately: same layout |
| E | Cash and each bank: opening, received, paid, balance; payments head-wise split cash and bank with % paid in cash; money received head-wise |
| F | Interest paid bank-wise with average rate, and bank charges with % of sales |
| G | State-wise profit and loss, every cost also as % of that state's sales |
| Annexures 1-9 | Month-wise MIS with quarters, gross profit, EBITDA and net profit %; state by expense head (amount and %); bill-wise debtors, suppliers and contractors with days outstanding; cash and bank head-wise; ledger and cost-centre wise; GST state-wise |

A **contractor** is a creditor whose bills are booked to contract / sub-contract expenses (or whose Tally group name contains "contract"). Costs that cannot be tied to a state are shared in the ratio of sales. It is also part of the Part 1 print / PDF after the MD report.


# What is new in version 5.9: dashboard and charts in the management report

The **Management report + annexures** now opens with a **Management dashboard**:

- **Profit and loss summary**: every income and expense head, % of sales, and change against the previous comparable period.
- **Cash summary**: opening, received, paid and closing for cash and all banks together, plus a month-by-month received and paid chart, the balance of each account and the % paid in cash.
- **Growth charts**: sales, expenses and profit by month; month-on-month sales growth %; cumulative sales through the year; expense heads as % of sales.

Every part now carries charts next to its table:

| Part | Charts |
|---|---|
| A Turnover and profit | cost structure % of sales by month, share of each expense head |
| B, C, D Debtors, suppliers, contractors | age of dues, largest parties |
| E Cash and bank | cash vs bank for the top payments |
| F Interest | interest and average rate by account |
| G State-wise | sales and profit by state, where each state's sales go (100% bar) |
| Annexure 1 | gross and net profit % by month, sales and net profit by month |

Hover over any bar or point to see the exact figure.


# What is new in version 5.10: start without Tally, and a data-folder option

- **Open data from a folder (no Tally needed).** On the first screen (and under + Link another company) type the folder that holds the Tally CSV files (Company.csv, Ledgers.csv, Vouchers.csv, LedgerEntries.csv ...), for example `C:\TallyToPowerBI\TallyData`, and click **Open data from this folder**. The dashboard opens at once without any Tally link, and **Refresh** reads that folder again.
- The Tally path box accepts the TallyPrime program (`C:\Program Files\TallyPrime\tally.exe`) or your Tally data folder.
- Fix: version 5.9.1 had a script error that stopped the screen from loading. Version 5.10 replaces it. Please install 5.10 over it.


# What is new in version 5.11: MSOD / Drawing power

The menu **MSOD / Drawing power** prepares the monthly Stock and Outstanding Debtors statement for the bank.

- **Stock:** raw material at cost; finished goods at the average sales rate of the last 30 days; trading goods at cost (purchase), or the 30-day average sales rate when cost is not available. When item-wise stock is not kept, the Stock-in-Hand ledger balance is used.
- **Debtors:** only bills up to 90 days old are counted; older bills are shown separately.
- **Margins:** 25% on stock, 40% on debtors. **Drawing power = stock x 75% + debtors x 60%.**
- **Bank:** accounts that look like cash credit or overdraft are ticked automatically (you can change this). Enter each limit. The statement shows drawing power, the lower of drawing power and limit, the amount used and the balance available or the excess drawn.
- **Everything can be changed:** statement date, both margins, the 90-day limit, the stock source, quantity, rate, rate basis and type of every item, and any other adjustment. Your changes are remembered on this computer.
- **Export:** Excel / CSV on each table, and Print / PDF of the page.

To get item-wise stock, click **Refresh from Tally** once with Tally open. The first refresh after this update takes a little longer.
