# Prompt 02 - Fictitious company and sample trial balance

```text
Create a deterministic (seeded) generator for a FICTITIOUS company's sample trial balance.

COMPANY: "Orion Peak Industrial Group SAOC", Oman, reporting currency OMR, FY2026, reporting month November
(year-to-date Jan-Nov).  Management accounts, unaudited, illustrative.

PROFIT CENTRES (6): FAB Fabrication & Engineering Works | LOG Logistics & Haulage |
FMS Facility Management Services | EQR Equipment Rental | TRD Trading & Supplies | CORP Corporate & Shared Services.

CHART OF ACCOUNTS (4-digit):
  1xxx assets (cash, trade receivables, prepayments, inventories, PPE cost, accumulated depreciation)
  2xxx liabilities (trade payables, accruals, income tax payable, term loan current / non-current, EOSB provision)
  3xxx equity (share capital, legal reserve, retained earnings b/f, dividends paid)
  4xxx income (revenue per profit centre, other operating income, interest income)
  5xxx direct costs (materials, direct labour, subcontractors, fuel, equipment hire, cost of goods sold)
  6xxx overheads (salaries, EOSB charge, rent, utilities, repairs, insurance, travel, professional fees,
       marketing, IT, credit loss, other) and 6200 depreciation
  7xxx finance costs ; 8010 income tax

DATA SHEETS: TB (Period, Balance Type = Movement/Opening/Closing, GL, name, profit centre, Debit, Credit),
Budget, Prior_Year, Mapping (GL -> FS caption, FS group, MIS line), Profit_Centers, Config.

BUSINESS RULES
- Monthly revenue = base x seasonality x trend x small noise; cost lines are % of revenue per profit centre.
- Budget = actual x a bias per profit centre (so some centres beat and some miss budget); prior year = actual x growth.
- Build in a visible story: FAB subcontractor overrun, EQR revenue shortfall, LOG fuel saving,
  corporate professional-fee and IT overspend.
- Tax = statutory rate (input) x monthly profit before tax.
- Balance sheet: opening balances balance; closing balances from days-based working-capital assumptions,
  capex, loan repayment, EOSB movement, dividends; CASH is the balancing figure and must stay positive.
- All amounts whole OMR integers so that Debits = Credits exactly.

OUTPUT: write an .xlsx with a README sheet describing the layout.
```
