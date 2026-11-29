# Live demo script for ICAI assessors (about 12 minutes)

Launch: double-click `run_app.bat` (needs Python 3.12; see USER_GUIDE). Company: Gulf Equipment Trading LLC (fictional), Oct 2026.

1. **Executive Dashboard (1 min)** - KPI tiles, revenue/EBITDA vs budget, BU mix. Sidebar view toggle: Charts & numbers / Charts only / Numbers only.
2. **Business Units (1.5 min)** - BU P&L before/after shared-cost allocation, variance vs BU budget, return on assets, DSO by BU. Point out the least profitable unit.
3. **Data & Settings (1 min)** - Upload own TB/budget, switch AI provider (free keyless / own key / offline), Test connection.
4. **AI CFO (3 min)** - Click "Investigate all financial risks": five agents + Supervisor; open Agent team, Risk register and Investigation trace. Ask: *Who can approve a payment of OMR 60,000?* (cited POL-02), *Are we at risk of breaching covenants?*, *What happens to our cash in a stress scenario?*
5. **Policy Knowledge (1 min)** - search "inventory provisioning"; upload a new policy and ask about it.
6. **Document Intelligence (2 min)** - upload `sample_data/documents/`: duplicate INV_03, VAT error INV_04, over-limit INV_05, new vendor INV_06, scanned PNG INV_02; bank statement reconciles to ledger.
7. **Cash & Scenarios (1 min)** - 13-week forecast, scenarios, Monte Carlo probability, late-payment risk by customer.
8. **Board Pack & Reports (1 min)** - Generate; download the 14-slide PPTX, Word report and Excel workbook.

Likely assessor questions: *Where do numbers come from?* (Python engine; AI only explains). *What if there is no internet?* (offline analyst). *How is hallucination limited?* (computed facts + cited policy text are the only inputs).
