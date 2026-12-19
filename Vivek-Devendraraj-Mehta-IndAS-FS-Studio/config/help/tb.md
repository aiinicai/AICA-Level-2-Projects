## What this screen is for

![tb](/help-media/tb.jpg)

The **standard trial balance** for both years - opening, period debits and credits, closing - with every check, adjustments, and where each GL flows.

### The checks at the top
| Check | Rule |
|---|---|
| CY / PY difference | Debits − credits must be 0.00 (after adjustments) |
| Opening + Dr − Cr = closing | Row arithmetic for every GL, both years (needs opening / period columns) |
| Opening = last year's closing | Balance-sheet GLs open at last year's closing; P&L GLs open at zero |
| Reserves roll-forward | Retained earnings and OCI reserve open at last year's closing **plus last year's profit / OCI** |

### The table
- **All GLs / With issues / Not mapped / Presentation GLs** filter the rows. Rows with an issue are highlighted.
- **Balances / + adjustments / + where it flows** choose the columns. *Where it flows* shows the mapping row, statement, face line, note, note row, linked schedule and cash flow classification.
- **Double-click** a cell to edit (names, ERP group, amounts). Changes save immediately. Ctrl+Z undoes.
- The filter box searches every column.

### Good to know
- Balances are signed: **debit +, credit −**. Period debits and credits are positive.
- **Presentation GLs** exist only in the app (created by *Split a GL* or *New presentation GL*). They have no ERP balance - amounts reach them through adjustments, so the trial balance still agrees to the ERP.
- To reload the TB, use **Import data**.
