## What this screen is for

![pycheck](/help-media/pycheck.jpg)

Makes sure the **comparatives agree with last year's reported statements** - and records what you decided for every difference.

### Where last year's figures come from
| Source | When |
|---|---|
| Last year prepared **in this app** | Automatic: compared with last year's *final* TB (after audit adjustments), GL by GL and note row by note row |
| Last year prepared **elsewhere** | Enter last year's printed figures by note row (here, or sheet *PY Reported* of the import template) |

### What you see
- **GL differences** with a likely reason:
  - *Last year's audit / management adjustment not posted in the ERP* (most common)
  - *Not in this upload - renumbered as …?* (matched by name similarity)
  - *New GL*, *Rounding*, *Unexplained*
- **Note-row differences** (they follow from the GL differences).
- **Mapping changes** - a GL now mapped to a different row: the comparatives are regrouped.

### Decide for each difference
| Decision | Effect |
|---|---|
| **Align to last year's reported figures** (default, recommended) | Post a PYA entry (previous-year column only) so the comparatives equal the audited figures |
| Use uploaded TB | Keep the uploaded figure - add a comment |
| Use uploaded TB - regrouping | Keep it; the footnote *"Previous year's figures have been regrouped…"* is added automatically |
| Correction of an error (Ind AS 8) | Keep it; you are reminded to add the restatement disclosure and consider a third balance sheet |

**Align all undecided**, then **Post alignment entry (PYA)**. Every decision is logged with its date and comment.

### Opening balances
If this year's opening balances differ from last year's final closing (audit entries never posted in the ERP), **Carry forward as a management entry (MJE)** brings balance-sheet GLs to last year's closing and puts the profit effect into retained earnings.

The check *Comparatives agree to last year's statements* stays red in Review & cast until every difference has a decision.
