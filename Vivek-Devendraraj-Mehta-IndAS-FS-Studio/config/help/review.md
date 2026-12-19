## What this screen is for

![review](/help-media/review.jpg)

Four tabs: **Casting & tie-outs**, **Variance review**, **Wording check** and **Review notes**.

### What is checked
Trial balance (both years, row arithmetic, opening vs last year), Balance Sheet, notes to face, P&L and OCI, statement of changes in equity, cash flow, PPE, ageing, share capital, note forms, ratios needing an explanation, and comparatives vs last year's statements.

| Status | Meaning |
|---|---|
| OK | Agrees exactly |
| Rounding | Within the rounding tolerance (shown, never hidden) |
| Warning | Review - does not stop export |
| Error | Must be fixed |

- **Not OK** shows only what needs attention; choose an area to narrow down.
- **Drill-down**: pick a statement line to see its GLs with TB, adjustments and final figures for both years.

### Variance review
Every Balance Sheet and P&L line against last year. A line is flagged when it changes by more than the threshold % **and** is material (a share of the statement total) - both set in *settings.json → variance_review*.
- Double-click **Comment** to type the reason. Comments are saved with the year, recorded in the audit trail and printed on the **Variance review** sheet of the Excel output.
- Home lists lines still waiting for a comment. Comments start empty each new year.

### Wording check
Reads every text you can edit (corporate information, policies, notes, Board's Report, wording overrides) and lists:
| Issue | What to do |
|---|---|
| Unknown field | A {code} that does not exist - the closest real one is suggested |
| Year-end date from another year | e.g. *31 March 2024* left in a text after a roll forward - use {fy_end_long} or {py_end_long} |
| Amount not found in the statements | An amount written with ₹ or the unit that agrees to no figure - check it, or insert it as a field |

### Review notes
A reviewer **raises** a note about a statement line, a note or the document in general; the preparer types the action taken and **clears** it. Attach supporting files (invoices, confirmations) to a note. Open notes show on Home and are flagged before **Mark Final**. Everything is in the audit trail.
