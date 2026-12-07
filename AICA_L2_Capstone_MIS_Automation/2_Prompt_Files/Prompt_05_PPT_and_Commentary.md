# Prompt 05 - Management presentation and commentary

```text
Create an 11-slide 16:9 management deck with python-pptx, NATIVE editable charts and speaker notes.
Each slide has ONE message; the title states the takeaway (computed from the numbers, not hard-coded).

 1 Title (dark)            2 Executive summary: 4 KPI cards + what the numbers say + needs attention
 3 Profit vs budget & PY   (clustered column + 4 variance cards)
 4 Profit-centre scorecard (chart + table with Rev vs Bud, GP %, EBITDA %, EBITDA variance)
 5 Monthly trend           (revenue line + EBITDA columns)
 6 EBITDA bridge           Budget -> Actual by profit centre (waterfall via stacked columns)
 7 Cost structure          cost lines as % of revenue, actual vs budget
 8 Cash bridge             opening cash -> operations -> tax -> capex -> loan -> dividends -> closing
 9 Working capital         DSO/DIO/DPO/cash-cycle cards + liquidity & leverage table
10 Four actions            generated from the largest adverse variances
11 Method & controls       pipeline + number of checks passed

DESIGN RULES: palette navy/teal/amber, Calibri, title 26pt, body >= 13pt, no accent lines under titles, no centred
body text, consistent chart fonts, red/green only for adverse/favourable.

COMMENTARY LOGIC (deterministic): headlines from YTD actual vs budget vs PY; best/worst profit centre by EBITDA variance;
top adverse drivers (profit centre x MIS line) mapped to a recommended action; DSO movement > 3 days triggers a
collections action. No free-text numbers: every figure is formatted from the engine.
```
