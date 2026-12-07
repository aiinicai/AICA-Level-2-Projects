# Credit scoring method (standard settings, v0.3.0)

For your review as the credit professional. Every number below lives in one file (`app/logic/policy.py`).
Phase 5 will let you change them in Settings; until then, tell me any change and I will apply it.

## 1. Overall score (0-100)
**60% financial score + 40% non-financial score.** If one part cannot be scored (e.g. no verified statements),
the assessment shows "insufficient data" and cannot be finalised.

## 2. Financial score
Twelve ratios from the **Verified** statements (latest period) are each given 1-5 points using the thresholds
below. Points average within each category and convert to 0-100 (1 point = 0, 5 points = 100). Categories are
weighted: **Liquidity 20, Solvency 25, Profitability 25, Efficiency 10, Cash flow 20.** A ratio that is N/A is
skipped (never treated as zero); if categories covering less than 50% of the weight are scorable, the financial
score is "insufficient".

| Ratio (category) | 5 pts | 4 pts | 3 pts | 2 pts | else 1 |
|---|---|---|---|---|---|
| Current ratio (Liquidity) | >= 2.0 | >= 1.5 | >= 1.2 | >= 1.0 | below |
| Quick ratio (Liquidity) | >= 1.5 | >= 1.0 | >= 0.8 | >= 0.6 | below |
| Debt / equity (Solvency) | <= 0.5 | <= 1.0 | <= 2.0 | <= 3.0 | above |
| Debt / EBITDA (Solvency) | <= 1.5 | <= 2.5 | <= 3.5 | <= 5.0 | above |
| Interest cover (Solvency) | >= 6.0 | >= 4.0 | >= 2.5 | >= 1.5 | below |
| EBITDA margin % (Profitability) | >= 20 | >= 12 | >= 8 | >= 3 | below |
| Net margin % (Profitability) | >= 12 | >= 6 | >= 3 | >= 0 | below |
| Return on equity % (Profitability) | >= 20 | >= 12 | >= 8 | >= 3 | below |
| Receivable days (Efficiency) | <= 30 | <= 60 | <= 90 | <= 120 | above |
| Inventory days (Efficiency) | <= 30 | <= 60 | <= 90 | <= 150 | above |
| DSCR (Cash flow) | >= 2.5 | >= 1.75 | >= 1.25 | >= 1.0 | below |
| Operating cash flow / debt (Cash flow) | >= 0.5 | >= 0.3 | >= 0.2 | >= 0.1 | below |

**Adjustments (points on the 0-100 scale):** statements Unaudited -5; Management accounts -8; each improving trend
finding +1 (max +5); each deteriorating trend finding -2 (max -10).

## 3. Non-financial scorecard (15 factors, weights total 100)
Each factor is rated 1 (weak) to 5 (strong) against written descriptions shown beside the rating. Score = weighted
average converted to 0-100. "Years in business" is suggested automatically from the incorporation date.
Unrated factors are excluded from the average and reported as missing; the assessment cannot be finalised until
all 15 are rated.

| Group | Factors (weight) |
|---|---|
| Management and governance (23) | Management experience (10), Governance and ownership transparency (8), Key-person dependence (5) |
| Industry and market (20) | Industry outlook (8), Market position (7), Customer/supplier concentration (5) |
| Business profile (15) | Years in business (5), Diversification (5), Quality of information provided (5) |
| Conduct and support (32) | Payment record (12), Banking relationships (8), Shareholder/group support (7), Reputation (5) |
| Operating environment (10) | Legal, licence and regulatory standing (5), Country and currency environment (5) |

## 4. Grade
A >= 80 (Excellent) | B >= 65 (Good) | C >= 50 (Satisfactory) | D >= 35 (Weak) | E < 35 (High risk).
Red-flag overrides: any **Critical** flag caps the grade at D; **two or more High** flags downgrade one notch.
Both the base grade and the final grade are shown, with the reason.

## 5. Recommended credit limit
Three bases are calculated from the latest Verified statements; the **lowest** is the recommended limit,
rounded down to the nearest 1,000. Percentages depend on the final grade:

| Base | A | B | C | D | E |
|---|---|---|---|---|---|
| Tangible net worth | 15% | 10% | 6% | 3% | 0 |
| Working capital | 25% | 18% | 12% | 6% | 0 |
| Annual turnover | 4% | 3% | 2% | 1% | 0 |

A base that is zero or negative gives a zero limit. Supportable limit = recommended limit + eligible security value.

## 6. Exposure
Compares requested limit with the supportable limit; shows existing limit, current outstanding, overdue with us,
utilisation, headroom and net exposure. Requested above supportable raises a flag; approving above the supportable
limit requires written justification in the notes.

### Ageing, unutilised limit and review date (v0.5.4)
- **Ageing of the balance:** five boxes (not yet due, 1-30, 31-60, 61-90, over 90 days overdue). When any box is filled, outstanding
  = the five boxes added up and overdue = everything except "not yet due"; a balance over 90 days is stated in the red flag.
- **Unutilised limit** = approved limit - outstanding (never below zero). Outstanding above the approved limit = **over limit**
  (red, High exception). Limit use at or above the alert level (standard 90%) is amber.
- **Review date** = assessment date + review period; the approved limit is valid until then. Standard periods: grade A/B 12 months,
  C 6, D/E 3. Exposure = the higher of the approved limit and the outstanding balance; at 100,000 or more (customer's own
  currency, no conversion) the period is at most 9 months. The shorter period applies. A review more than six months late is a
  High exception, otherwise Medium. Windows on the Dashboard: overdue, due within 30 days, due in 31-90 days, up to date.
- **% of total limits** = the customer's approved limit as a share of all approved limits in the same currency (concentration).

### Approved against recommended, ageing required, status wording (v0.5.5)
- **Reason for difference:** when the approved limit is different from the recommended limit (higher or lower) the analyst records the
  reason on the Decision tab; it is required to finalise and is stored with the assessment. The Dashboard table shows recommended,
  approved, difference, decision and reason for each customer.
- **Ageing is required to finalise** (zeros are allowed; drafts may be partial). Outstanding and overdue are always the sum of the
  five boxes, so the Overdue with us total always equals the overdue part of the ageing chart. Assessments finalised before ageing
  existed show "reassess to add ageing" and the reconciliation line names them.
- **Status (traffic light)** - Action needed (red): grade D or E, a Critical or High red flag, an overdue amount, no verified
  financials, or outstanding above the approved limit. Watch (amber): grade C, a Medium red flag, an expired document, limit use at or
  above the alert level, or a review that is overdue. No concerns (green): none of these. Not yet rated (grey): financials are
  verified but there is no Final assessment.

## 7. Red flags (automatic)
Financial (negative net worth, losses, negative operating cash flow, DSCR/interest cover below 1x, weak current
ratio, deteriorating trends, stale or unaudited statements, validation warnings), banking (overdue or over-limit
facilities) and ageing (overdue receivables/payables, items over 90 days, deterioration). Expired customer documents (as at the assessment date) give a Medium flag; Medium flags never change the grade. You can add manual flags.

## 8. Controls
Only Verified statements are used. Draft assessments can be edited or discarded; **Final assessments are locked**
(enforced in the database) and recorded in the audit trail. A Final needs a decision, a complete scorecard and no
blocking issues.

## Not yet included
Currency conversion (all figures must be in one currency), history comparison and reports (Phase 4), policy editing (Phase 5).

## Changing the policy
The numbers in this document are the *standard* credit policy. An administrator can change them in Settings > Credit policy
(a reason is required and every change is kept in the Audit Trail). Each assessment records the policy version it was scored
under; Final assessments and their reports never change when the policy is changed later.
