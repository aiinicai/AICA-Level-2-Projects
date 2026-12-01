# Prompt 04 - New formats for the MIS Excel and the Financial Statements

```text
Design NEW workbook formats (do not copy any existing company template). One visual identity:
navy 12263A, teal 0F7B8A, amber E8A33D, light tint EAF3F5, Arial font, no gridlines on report sheets.

MIS WORKBOOK (formula-driven; blue = input, black = formula, green = cross-sheet link, yellow = user input)
  Cover          company, period (formula), reporting month INPUT cell (named RepMonth), check status, hyperlinked index
  Dashboard      6 KPI tiles + 4 native charts (revenue by profit centre, monthly revenue trend,
                 EBITDA margin by profit centre, monthly EBITDA) fed by formula-linked helper tables
  PnL_Summary    Month and YTD: Actual | Budget | Var Fav/(Adv) | Var % | Prior year | vs PY %
  PC_Matrix      profit-centre columns: Actual block, Budget block, Variance block
  Monthly_Trend  Actual, Budget and Prior-year blocks across months, YTD respects RepMonth
  BS_KPIs        balance-sheet snapshot, components table, DSO/DIO/DPO/CCC, current & quick ratio, net debt,
                 net debt/EBITDA, gearing, interest cover
  Commentary     headlines, top variance drivers, actions
  Checks         13 reconciliation checks + loader validation results; overall status cell
  Data, Data_BS  tidy source tables; every report cell is SUMIFS over named ranges (DAmt, DScen, DLine, DPC, DMonth)
  RULES: variances are Fav/(Adv) for BOTH income and cost lines (direction flag per row); margins show pp
         differences; accounting number format with dashes for zero; conditional colours on variances.

FINANCIAL STATEMENTS WORKBOOK (IAS 1 / IAS 7)
  SOFP (current vs opening), SOPL + OCI (nature of expense, current YTD vs prior YTD), SOCE, SOCF (indirect),
  Notes (basis, revenue by profit centre, employee benefits, other opex, PPE roll-forward, receivables,
  borrowings, tax reconciliation, EOSB roll-forward), TB_Mapped (feed), Checks (16 checks incl. SOFP balances,
  SOCF cash = SOFP cash, SOCE = SOFP equity, notes tie to statements, control totals from Python).
  Mention that IFRS 18 replaces IAS 1 for periods beginning on/after 1 Jan 2027.
```
