# StockSense

Inventory management and valuation dashboard for Indian MSME manufacturers, built with Python and Streamlit. It is designed for a CFO presentation: holding report, movement walkthrough, variance, ABC and FSN analysis, ordering levels, and FIFO and weighted average valuation at the lower of cost and net realisable value (NRV).

## Features

| Area | What it does |
|---|---|
| **A. Inventory holding report** | Stock by raw material, work in progress, finished goods, and stores & spares |
| **B. CFO dashboard** | Opening, additions, deletions and closing; monthly, quarterly and yearly variance (April to March year); ABC analysis; best performing finished goods by gross profit; concerning stock; ordering levels; fast, slow and non-moving stock |
| **C. Check points** | Reorder point, EOQ, just in time view, cycle counting schedule with variance entry |
| **D. Input data** | Add, edit and delete materials; purchase invoices; sales invoices; wastage; other entries; each with Excel or CSV bulk upload; **Tally import** (XML, Excel, CSV) |
| **Reference** | FIFO and weighted average side by side, and a built-in valuation test |

All reports can be exported to one Excel workbook.

## Quick start

Requires Python 3.11 or newer (tested on 3.13).

```bash
python -m pip install -r requirements.txt
python -m streamlit run inventory_app.py
```

The app opens at http://localhost:8501. It starts with built-in demo data. To try it with a file, upload `sample_data/StockSense_test_data.xlsx` using **Excel file** in the left panel.

## Data format

An Excel workbook with two sheets.

**Items:** `item_code, item_name, category, lead_time_days, safety_stock, ordering_cost, holding_cost_per_unit_year, selling_price, cost_to_sell_per_unit`
Category is one of: Raw material, Work in progress, Finished goods, Stores & spares.

**Transactions:** `date, item_code, type, quantity, unit_cost`
Type is `opening`, `purchase` or `issue`. Optional columns: `ref_no, party, kind, sale_price, reason, remarks`. `kind` is one of: opening; purchase, stock gain, production receipt; sale, consumption, wastage, return to supplier, stock loss. If `kind` is blank, purchases are `purchase`, and issues are `sale` for finished goods and `consumption` for everything else.

Unit costs must exclude recoverable GST. Entries made in the app are saved automatically to `inventory_data.xlsx` next to the app (this file is git-ignored).

## Methods and assumptions

- **Reorder point** = average daily demand × lead time + safety stock
- **EOQ** = √(2 × annual demand × ordering cost ÷ holding cost per unit per year)
- **ABC** by annual consumption value: A is the first 70% of cumulative value, B the next 20%, C the rest
- **FSN** by days since last issue: Fast 0-30, Slow 31-180, Non-moving over 180 or never issued
- **Maximum level** = safety stock + EOQ (a project convention, not a standard)
- **Valuation:** FIFO and weighted average (recalculated after each purchase). LIFO is not offered. Closing stock is carried at the lower of cost and NRV, item by item, with NRV = selling price − cost to sell
- **Turnover** = annualised cost of issues ÷ average month-end stock at cost; **days of inventory** = 365 ÷ turnover
- **Gross profit** comes from sales entries (invoice price, or the item's standard price when blank) less cost of goods sold. It is an estimate for management reporting, not a statutory profit figure
- Stock cannot go negative. Entries that would cause it are rejected with the item and date

**Points a reviewer should confirm:** NRV for raw materials and stores is tested against selling price in this version, whereas Ind AS 2 / AS 2 test materials held for production by reference to the finished product; the treatment of freight and non-recoverable GST in cost; and the maximum-level convention.

## Tally import

Import stock items with opening balances, and Purchase, Sales, Debit Note, Stock Journal and Manufacturing Journal vouchers from a Tally XML export, or from a flat Excel or CSV table. Credit notes, orders, receipt and delivery notes, and cancelled or optional vouchers are skipped and listed in the preview. Re-importing the same file does not create duplicates. New items get default lead time, safety stock, ordering cost and holding cost, which should be reviewed.

The importer was built to the standard Tally voucher XML layout and tested on `sample_data/sample_tally_export.xml`, which was written for testing. **Test it against your own Tally exports (ERP 9 and Prime) before relying on it.**

## Tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

The tests check both valuation methods on a worked example (opening 100 at ₹10, purchase 200 at ₹12, issue 150: cost of goods sold ₹1,600 FIFO and ₹1,700 weighted average), stock reconciliation, period roll-forward, reorder point, EOQ, ABC, validation errors and the Tally import. You can also run `python inventory_app.py` for a quick valuation check.

## Project structure

```
inventory_app.py        the application (single file)
requirements.txt        pinned runtime libraries
requirements-dev.txt    test library
tests/                  automated tests
sample_data/            test workbook and sample Tally XML (made-up data)
LICENSE                 licence
```

## Data and privacy

The files in `sample_data/` are made up and do not describe any real business. Do not commit real company data to this repository. Saved data and exports are excluded by `.gitignore`.

## Licence

See `LICENSE`.
