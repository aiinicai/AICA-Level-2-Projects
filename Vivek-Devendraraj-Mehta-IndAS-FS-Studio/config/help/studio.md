## What this screen is for

![studio](/help-media/studio.jpg)

**One place for everything that prints** - statements, notes, disclosures, policies, Board's Report, responsibility statements and ratios.

### Three panes
1. **Outline** (left) - the items of the section. **Drag** an item to reorder it; **right-click** for move up / down, hide / show, delete.
2. **Live preview** (middle) - exactly what prints. **Click anything to edit it**:
   - a face line → rename it
   - a note row → rename its caption
   - a note title or text → opens the note
   - a disclosure, policy or Board's Report paragraph → opens it on the right
3. **Properties** (right) - the full editor for the selected item.

### Sections
| Section | What you can do |
|---|---|
| Statements | Rename face line items (blank = Schedule III wording) |
| Notes | Title, face labels, text below the table, review status and comment; **Rows** tab: rename and reorder captions; **GLs** tab: the GLs behind each figure |
| Disclosures | Text, table (typed or linked to the books), placement, ties; move, hide, delete |
| Policies & corporate | Add, edit, move, hide, delete |
| Board's Report | Sections; `[[FINANCIAL_SUMMARY]]` and `[[DRS]]` insert automatic content |
| Responsibility statements | Management (MRS) and Directors' (DRS) responsibility statements |
| Ratios | Explain variances above the threshold |

### Create your own
- **Note / disclosure** - account-based (a new face line with its own note), input table, movement schedule (opening, additions, deductions, closing) or text only; with placement, an optional tie to the books and an optional checklist question.
- **Face line item** - a new line on the Balance Sheet or P&L, added to the right totals and (optionally) to working capital in the cash flow.

Both are saved in the **Library** and are available to every company, in the mapping list, the checklist, the import template and all outputs.

Notes are numbered automatically in the order their lines appear on the face. Placeholders such as {company_name} and {fy_end_long} fill in automatically.

### Full document - click anything to change it
**Full document** shows the whole set in report order, each report on its own sheet. Click:
| What you click | What opens |
|---|---|
| A title, sentence or the unit line | The wording editor (**bold**, *italic*, underline, bullets, placeholders) with *Standard wording* to go back |
| A table heading or label | Change that wording everywhere it appears |
| A face-line or note-row caption | Rename it (the GLs mapped to it follow) |
| A number | **Where this number comes from** - the GLs, their adjustments and final balances, with buttons to post an adjustment, change the mapping or open the trial balance |
| A schedule table (PPE, ageing, shareholders, equity, cash flow inputs, ratios) | The data behind it, editable |
| Signatures | Who signs, the wording, auditor, place and date |
| The cover | Title lines, layout and logo |
| A reserved / attached report or the contents | Report set & pages |

Numbers that come from the books are not typed over: correct the mapping, post an adjustment or fix the trial balance - Excel, Word, PDF and the casting then stay in agreement.

The right panel has the **theme, font and colours**; **All look settings** and **All wording** open Report set & pages. Every change is saved at once, recorded in the audit trail, and **Undo** (top bar) reverses it.

### Fields - codes in curly brackets
Texts can show live values: {company_name}, {fy_end_long}, {pl_rev} ... In the text editor they appear as **coloured chips with plain names** - you never need to type a code:
- **Insert field** (or type **{**) opens a searchable list in plain words, grouped (Company, Dates, Statement lines ...), with today's value.
- **Show values** switches the chips to the figures they will print.
- A misspelt code is flagged with the closest real one. *Help → Fields* lists them all; so does the **Fields** sheet in the import template.

### Ratios - reason for variance
Schedule III asks for a reason when a ratio changes by more than 25%. In **Ratios**, click the edit button on a ratio (or click the reason cell in the full document) and type it. Ratios below the threshold print *Not applicable* unless you type a reason.
