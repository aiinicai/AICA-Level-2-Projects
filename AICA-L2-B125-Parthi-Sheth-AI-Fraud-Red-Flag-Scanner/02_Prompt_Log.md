# Prompts

AI tools used: **Muse** for the first version, and **Claude** (Anthropic) for the review and the final version.

## 1. Requirement prompt for the first version (Muse)

*Written after the work, from the features of the first version, so that others can follow or repeat it. It is not a copy of the original messages.*

> Build a web app for Chartered Accountants called "AI Fraud Red-Flag Scanner". It should test every payment in a ledger, not a sample, and show possible signs of fraud.
>
> Run these 11 checks: bank account changed just before payment; vendor bank account matching an employee's; vendor creator approving its payments; GSTIN and PAN mismatch or inactive GSTIN; dormant vendor suddenly active; vendor created and paid on the same day; duplicate payment; split payments below the approval limit; unusual amount for the vendor; round-amount payment; weekend or holiday entry.
>
> For each red flag, give a severity, a score, the reason in plain English and a suggested audit procedure. Let the auditor mark it as reviewed or false positive and add a note.
>
> Show a dashboard with an overall risk score, flagged value, charts by type and month, and the highest-risk vendors. Add screens for exceptions, the ledger and the method, with limits that can be changed.
>
> Use fixed rules for the checks, so that results can be explained. Use AI only to write a short investigation summary. Allow CSV import and PDF and Excel reports. Use only fictional data.

## 2. Prompts for the review and final version (Claude)

*Spelling lightly corrected; the meaning is unchanged.*

| No. | Prompt | What came out of it |
|---|---|---|
| 1 | "No, too basic. Something that is seen as a brain exercise and idea." | The idea of finding the smallest group of people who could move money without being caught |
| 2 | "But most companies have multiple people in teams who do different work, and have maker-checker." | The test was changed to look across steps, including people who approve each other's entries |
| 3 | The first version was uploaded with "Can you check for this?" | Review on difficult files; weaknesses listed |
| 4 | "Yes." (to fixing the problems and adding Connect the Dots) | The corrected tool with the new tab |
| 5 | "What data do I need from a client to run this?" | A data request list |
| 6 | "I am not able to understand the step-by-step process to run this." | Picture guide, and automatic matching of more column headings |
| 7 | "OK, this works well. But give me the dummy sample with more data. These are only a few entries." | Large practice ledger with an answer key |
| 8 | "But the tool does not ask for any company name." | Company, firm and preparer names on screen and on the reports |

## 3. Prompt used inside the tool

On the Dashboard, **Get an AI second opinion** prepares a prompt from the results. People and vendors appear only as codes, such as Person 1 and Vendor 2. It tells the AI to use only the given facts, not to accuse anyone, and to list innocent explanations as well as the next audit steps.

## What the review found and changed

| Problem in the first version | Change |
|---|---|
| Own ledgers were compared with the demo's fictional staff | Demo staff are removed; a staff list can be loaded |
| Unreadable rows were skipped silently | Every row is tested or listed with a reason |
| Only one date format was accepted | Indian date formats are read |
| Credit notes were treated as payments | Listed separately and not tested |
| Same maker and checker was not flagged | New check |
| Duplicates were missed when written differently | Vendor names and invoice numbers are compared after cleaning |
| Long ledgers scored as high risk | New score that does not depend on length |
| Worked only inside Muse | One file that opens in a browser, offline |

## Who did what

- **My part:** chose the subject, built the first version in Muse, rejected ideas that were too basic or not practical at client offices, pointed out that teams and maker-checker must be considered, tried the tool with the practice files, and asked for larger data, clearer steps and client names on the reports.
- **AI's part:** wrote the code, suggested checks and the Connect the Dots design, created the demo data and tests, and drafted these documents.
