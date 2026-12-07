# Prompts and requirements given to the AI coding agent (Claude)

How the tool was built: I described the problem and the accounting rules in plain language; Claude (an AI coding agent) wrote the Python code, ran it on test data and revised it; I reviewed every output against the trial balance. The client's name is replaced with [client] below.

## 1. Main build prompt (my words, verbatim except the client name)

> Yesterday i was working with [client] data automation for monthly working along with that i also want to work on debtors and creditors exception report and a debtors and creditors ageing report which client will provide us and debtors and creditors exception report we will work from trial balance and other analysis also we will do from that also and also i want to include a ledger scrutiny of ledgers for that company whenever i want, prepare a phyton tool as an exe with pyinstaller for automating all those task, i just need to attach excel and all these workings needs to be done automatically some data i need to fill manually that i will enter in that tool and after that the report should be extracted in excel and pdf format, can you help me in that

## 2. Business rules I specified in the earlier design session (summarised, not verbatim)

Monthly P&L
- P&L from the month's trial balance in two views: without GST (expenses = debit minus credit) and with GST (expenses = period debit, i.e. invoice value). Rows that net to the credit side (discounts) stay net.
- Sales with GST = net sales x 1.05 by default, because the sales credit column also carries claims and rate differences. Both rules must be switchable.
- GST rates: 5% on coal and job-work sales, 18% on other taxable items, 0% on non-GST items.
- Entered manually each month: electricity, gas, diesel, coal and colour consumption, labour salary, master salary. Stores and oil & lubricant consumption = the month's purchase.
- Purchase-side discounts, QD and rate differences go to "Discount A/C (Purchase)"; claims, discounts and rate differences on sales reduce revenue; solar generation income and FD interest go to other income.
- New ledgers must be mappable without touching the code (a ledger mapping master), and month-wise / YTD history must be kept.
- Checks I asked for: unmapped ledgers, TB balanced, profit bridge from TB profit to P&L profit, and a colour / chemical swap test (a transposition seen in an earlier manual sheet).

Master-wise (process-line) P&L
- One column per process master plus an "OLD" column for masters who have left but whose goods are still in process.
- Direct per master: job-work sales, taka, colour & chemical, change in WIP, master salary; coal, electricity and labour from the costing workbook.
- Common costs allocated on production metres by default; packing on taka; coal freight on coal share; sales share available.
- OLD takes the balance of direct lines; RR income and other income stay unallocated so the total ties to the company P&L.

Exceptions, ageing, analysis, scrutiny
- Debtors / creditors exception report from the TB; ageing from the client's bill-wise ageing; other TB analysis (ratios, abnormal balances); ledger scrutiny on demand for any ledger.
- Output of every report in Excel and PDF.

## 3. Follow-up prompts during the build (examples)

- "Check my yesterday chat with claude i had done extensive working there" (to carry the design session's rules into the build)
- Running the tool on a new month's TB that had no period line led to the rule: take the month from the file name or let the user type it.

## 4. What the AI did and what I did

| Step | Me | AI (Claude) |
| --- | --- | --- |
| Problem and scope | Defined | - |
| Accounting and GST rules, allocation bases | Defined and decided | Asked clarifying points |
| Code (parsers, engines, window, Excel/PDF writers) | Reviewed | Wrote and debugged |
| Test data | Approved | Generated synthetic data |
| Validation | Checked outputs against the TB and my manual workings | Built automatic tie-out checks |
| User guide | Reviewed | Drafted |
