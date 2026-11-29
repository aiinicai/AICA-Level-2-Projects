# POL-03 Treasury, Liquidity & Covenant Policy
Owner: CFO | Version 2.4 | Effective 1 January 2026

## 1. Minimum liquidity
The company must hold enough cash and undrawn committed facilities to cover at least eight weeks of operating cash outflows. Cash below the minimum balance is a Board-reportable event.
THRESHOLD min_cash_balance = 300000 OMR | Minimum month-end cash and bank balance.
THRESHOLD min_liquidity_weeks = 8 | Weeks of operating cash outflows to be covered by cash plus undrawn facilities.

## 2. Bank covenants
The term-loan and working-capital facility agreements contain financial covenants tested quarterly on the audited or management accounts.
THRESHOLD covenant_current_ratio_min = 1.20 x | Current ratio must not fall below this level.
THRESHOLD covenant_net_debt_ebitda_max = 3.00 x | Net debt to EBITDA (last twelve months) must not exceed this level.
THRESHOLD covenant_interest_cover_min = 3.00 x | EBITDA to finance costs must not fall below this level.
THRESHOLD covenant_gearing_max = 1.00 x | Total borrowings to equity must not exceed this level.
Management's internal early-warning trigger is 90% of each covenant headroom; a projected breach in the 13-week forecast must be escalated to the Audit & Risk Committee.

## 3. Dividends
Dividends are recommended by the CFO only if, after payment, all covenants remain compliant on the forward 13-week and annual forecasts.
