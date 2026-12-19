## What this screen is for

![adjustments](/help-media/adjustments.jpg)

All entries that change the trial balance **for the statements**, without touching the ERP - plus tools for summarised trial balances.

### Entry types
| Type | Year | Use for |
|---|---|---|
| AJE | Current | Auditor's adjustments |
| RJE | Current | Reclassification for presentation |
| MJE | Current | Management closing entries not yet in the ERP |
| PYR | Previous | Previous-year regrouping / reclassification (adds the regrouping footnote) |
| PYA | Previous | Alignment to last year's reported figures (posted from the Previous-year check) |

**New entry** opens a form with a live debit / credit balance; it cannot be posted until it balances. Entries are numbered automatically (AJE-01, RJE-02…). Lines can also be edited in the grid.

### Split & presentation (summarised trial balances)
- **Split a GL** - one GL across several rows, e.g. a term-loan GL holding non-current and current maturities, or creditors holding MSME and others. Enter the amounts for both years; the app creates presentation GLs and a balanced RJE / PYR.
- **New presentation GL** - a GL that exists only in the app, to use in your own entries.

### Opposite balances
Finds balances Schedule III presents elsewhere: debtors in credit (advances from customers), creditors in debit (advances to suppliers), bank overdrafts (borrowings), net tax positions. **Reclassify** posts the RJE / PYR in one click. The rules are in `config/reclass_rules.json`.

### Carried from last year
Presentation GLs from last year are listed for review - they are **not** re-posted silently.

### TB trail
For every adjusted GL: TB → each adjustment type → final, for both years.
