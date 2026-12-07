# Phase 5 - part 5 (v0.5.4): Limit use, ageing and review schedule  (about 10 minutes)

Run UPDATE.bat first (installs, runs the tests, loads the demonstration data and starts the program). If you already have data,
use **REVIEW_MODE.bat** instead: it has its own sample portfolio and never touches your data.

1. **Dashboard, top.** Second row of tiles: *Unutilised limits*, *Customers over their approved limit* (1, red), *Customers using
   most of their limit* (1, amber), *Overdue more than 90 days* (3,000 OMR, red). Double-click each tile: a list opens.
2. **Customer overview** (bottom). Data is centred. New columns: Outstanding, Unutilised limit, Limit used, % of total limits, Next
   review. Al Noor shows a red "Over limit (106%)"; Barka shows an amber "93%"; Al Noor's next review says "(overdue)".
3. **Ageing section.** Bar chart (not yet due, 1-30, 31-60, 61-90, over 90). Double-click the "Over 90" bar: Al Noor, 3,000. The
   table beside it lists each customer; Sunrise shows "ageing not provided".
4. **Reviews and renewals.** Four tiles show 1 each: Overdue (Al Noor), Due within 30 days (Sunrise), Due in 31 to 90 days (Barka),
   Up to date (Muscat). The caption shows the approved limits at stake. Double-click a tile, or a part of the ring chart: the
   table behind it opens. The table beside the chart is sorted by urgency, most urgent first.
5. **Review period reason.** In the review table, Muscat shows 9 months, basis "Large exposure" (its limit is 100,000); Barka shows
   12 months, "Grade B".
6. **Exceptions** (double-click the Exceptions tile): "Over limit" (High, Al Noor), "Review overdue" (Al Noor), "Review due soon"
   (Sunrise, Low).
7. **New assessment, Exposure tab.** Open a customer, start an assessment, tab 2. Type amounts into the five ageing boxes: the
   outstanding and overdue boxes fill in by themselves and say so under the boxes. Results tab: the red flag says how much is over 90
   days. Clear the five boxes: the two totals can be typed again.
8. **Settings > Credit policy > Review schedule.** Change grade C to 5 months, reason "test", Save. Dashboard: Al Noor's review date
   moves. Try grade A = 2 (less than grade B): refused with a message. Click **Restore standard settings**. Change history lists both.
9. **Reports.** Create a report for Al Noor's latest Final assessment: the Exposure section shows the five ageing lines. The
   management report shows "unutilised" in its limits table.
10. Close the program. Start it again: figures are the same (nothing is lost).

Tell me anything that looks wrong or confusing; screenshots help.
