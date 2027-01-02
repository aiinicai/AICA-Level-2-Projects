# AI Fraud Red-Flag Scanner

**AICA Level 2 Capstone Project** | CA Parthi Sheth | Membership No. 155299 | Batch AICA-L2-B125, Vadodara

**Video:** https://youtu.be/oUrprGl1gYo

Tests every payment in a ledger for 12 fraud red flags, then **connects the dots** to show whether the same people are behind them.

![Dashboard](images/1_dashboard.png)

## Try it in one minute

1. Download `AI_Fraud_Red_Flag_Scanner.html` and open it in Chrome or Edge. Nothing needs to be installed, and it works offline.
2. The demo company is already loaded. Open **Connect the Dots**.

All data here is fictional.

## The problem

Auditors usually test a sample of vouchers, and each control on its own. Fraud often passes both. A payment can have a maker and a checker, and still be unsafe because the same person created the vendor, entered the payment, approved it and owns the bank account.

## What makes it different: Connect the Dots

![Connect the Dots](images/2_connect_the_dots.png)

| Question | What it shows |
|---|---|
| Who holds the whole chain? | People who hold three or four of the steps: create the vendor, enter, approve, receive |
| How many people stood behind each payment? | Payments that needed only one person |
| Do two people approve each other? | Pairs who swap the maker and checker roles |
| Who keeps appearing? | Each person's share of flagged payments against their share of all payments, so busy people are not blamed unfairly |

## The 12 checks

| Check | What it catches |
|---|---|
| Bank account changed just before payment | Payment sent to a newly changed account |
| Vendor and employee bank match | Vendor paid into a staff member's account |
| Creator approves payment | The person who created the vendor approves its payments |
| Same person entered and approved | No second check on the payment |
| GSTIN or PAN mismatch, or inactive GSTIN | Weak vendor onboarding; input tax credit at risk |
| Dormant vendor suddenly active | Old vendor used again after six months |
| Vendor created and paid the same day | Onboarding checks skipped |
| Duplicate payment | Same invoice paid again, even if written differently or for a slightly different amount |
| Split payments | Three or more payments within a few days, each below the approval limit |
| Unusual amount | Three times the vendor's own median or more |
| Round amount | Exact multiples of ₹10,000 |
| Weekend or holiday entry | Posted outside normal supervision |

Each flag gives its reason and a suggested audit procedure. A check without the data it needs is shown as **Not run**, never as clean.

## Use it with your own ledger

Only the date, vendor and amount are needed. Any column can be matched, whatever its heading. Every row is either tested or listed with the reason it was not. See the [User Guide](03_User_Guide.md).

## Reports

[PDF report with charts](output/Sample_PDF_Report.pdf) and [Excel working](output/Sample_Excel_Report.xlsx).

## How AI is used

- **To build it:** the first version was built with Muse, and this version was reviewed, corrected and extended with Claude. See the [Prompt Log](02_Prompt_Log.md).
- **Inside it:** fixed rules find the red flags, so every result can be traced and repeated. AI gives an optional second opinion. The tool prepares a prompt in which people and vendors are replaced with codes. The auditor pastes the reply back, and the codes turn into names again on the auditor's own computer.

## Confidentiality

The page blocks its own network connections, so ledgers are not uploaded.

## Folder guide

| Item | Contents |
|---|---|
| `AI_Fraud_Red_Flag_Scanner.html` | The tool |
| `01_Project_Summary.md` | Objective, approach, results and limitations |
| `02_Prompt_Log.md` | Prompts and decisions |
| `03_User_Guide.md` | How to use it |
| `04_Test_Results.md` | Automated test results |
| `sample/` | Small and large practice ledgers, staff lists and an answer key |
| `output/` | Sample PDF and Excel reports |
| `source/` | Source code and tests |
