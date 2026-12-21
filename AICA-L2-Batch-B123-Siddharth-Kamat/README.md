# Sales Performance Studio

AICA Level 2 capstone by Siddharth Kamat. Membership No. 624983. Batch B123.

An offline Python desktop app. You load the sales Excel file exported from your ERP. The app checks the data, shows a
dashboard (Overview, Products, Regions, Sales team, Customers) and makes a ten-slide management deck and an Excel
report. No AI runs inside the app: it uses plain arithmetic and fixed rules, so the same file always gives the same
report. Everything stays on your computer.

!\[Overview](5\_Screenshots/overview.png)

## Where everything is

|Folder|What is inside|
|-|-|
|`1\_Run\_The\_App`|The files you double-click: first-time setup, start the app, and two help files|
|`2\_Excel\_To\_Load`|`ERP\_Sales\_Data\_FY2026-27.xlsx`, the sales file to load into the app. It includes 16 credit-note lines (returns and cancelled orders as negative amounts), so the Data checks page shows a blue note on how they are netted|
|`3\_Your\_Reports`|The deck and Excel report the app creates land here|
|`4\_Sample\_Reports`|A finished sample deck and Excel report, so you can see the result without running anything|
|`5\_Screenshots`|Pictures of each page of the app|
|`6\_Source\_Code`|The Python code, the targets file (`config.json`) and 35 automated tests|

## How to run it (Windows)

You need Python 3.10 or newer (64-bit).

1. Open `1\_Run\_The\_App` and double-click `1\_FIRST\_TIME\_SETUP.bat`. Do this once. It takes a few minutes.
2. Double-click `2\_START\_THE\_APP.bat`. A window opens. The first start can take up to a minute.
3. On the first page choose `2\_Excel\_To\_Load/ERP\_Sales\_Data\_FY2026-27.xlsx` and press **Analyse my sales**.
4. Look through the pages on the left. On **Management deck** press **Generate the deck**. The file is saved in `3\_Your\_Reports`.

If the window does not open, double-click `HELP\_Check\_My\_Setup.bat`. To get the deck and Excel report with no
window at all, drag the Excel file onto `3\_MAKE\_REPORTS\_WITHOUT\_WINDOW.bat`. Do not run the app from IDLE.

## What the Excel file needs

One line per order or invoice, with these columns: Posting Date, Segment, Category, Customer Code, Customer Name,
Region, Sales Person, Order Intake and TNS (billing). Group, Channel and Country are optional. The app
recognises common ERP column names. Amounts can be numbers or text such as `1,25,000.50`. Dates can be day-first.

## What the app shows

* Orders and billing for the year, against the same months last year and against target
* Every segment and product category as on track, needs attention or off track. Click a status to see which ones
* Regions and channels, and which region and product combination caused a change
* Each sales person against their yearly target
* Customer concentration, a key client, and customers who have gone quiet
* Fourteen data checks that report problems and never change your data

A product is on track when both orders and billing reach target. It needs attention when the weaker of the two is
within 5% of target. It is off track when it is further away than that.

Charts are drawn by the app itself, so they stay sharp and show the exact numbers when you hover over a bar. In
the Settings page, choose an earlier last closed month to see how the report looks part-way through the year.

## The sample data

`ERP\_Sales\_Data\_FY2026-27.xlsx` has about 8,500 lines for Novalume Home Products Ltd, a home products business with four
segments and nine product categories. The financial year runs April to March. The file holds all of FY 2025-26 and the first
nine months of FY 2026-27 (April to December 2026), so the app shows what is needed in January to March 2027 to reach target.
To use a calendar year instead, set `fy\_start\_month` to 1 in `config.json`. `6\_Source\_Code/ANSWER\_KEY.md` lists what the
data contains and what the app should find. The tests check each item.

## Tests

From `6\_Source\_Code`:

```
python -m unittest discover -s tests
```

## Limits

* The landing figure in the forecast view assumes this year follows last year's monthly pattern. It is an estimate, not a forecast.
* The tests prove the logic on the sample data. They do not prove it on a real company's books.
* Targets come from `config.json`. Where one is missing the app uses last year plus a growth rate and says so.
* The app reads a file you export. It does not connect to the ERP.
* 

