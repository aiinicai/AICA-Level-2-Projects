# Answer key: what is built into the sample data

The sample file `2_Excel_To_Load/ERP_Sales_Data_FY2026-27.xlsx` has about 8,500 lines for Novalume Home Products Ltd. The financial year runs April to March. The file holds all of FY 2025-26 (April 2025 to March 2026) and the first nine months of FY 2026-27 (April to December 2026). January to March 2027 is still to come, so the app shows what is needed in those three months.
The app should find each item below without being told where to look. `tests/test_answer_key.py` checks this.

All figures are INR Mn. "So far" means April to December 2026, compared with April to December 2025.

| # | What is built in | What the app shows |
|---|---|---|
| 1 | Growth with a small miss | Orders so far are 1,000.6, up 2.7%. The year is on course to finish near 1,273 against a 1,292 target, about 19 short (98.5%). Hitting target needs 97.1 a month for January to March, 9.8% more than the same months last year |
| 2 | A key client hiding a decline | Metro Mart is 20.7% of orders, up from 14.3%. Without it, orders are down 5.1% |
| 3 | A customer who stopped | Greenfield Hypermarkets ordered 78.3 in the same months last year and nothing this year |
| 4 | A customer who collapsed | Silverline Trading is down 63% (52.0 to 19.1) |
| 5 | One region going backwards | East is down 84.5 (49%). North, West, South and Export are all up 9% to 15% |
| 6 | One weak and one strong product | Small Appliances is down 9.8% and set to land 34.2 short. Air Purifiers is up 25.4% and set to land 13.5 ahead |
| 7 | Channels moving apart | E-commerce is up 24.2%. Distributors are down 11.6% |
| 8 | Sales people ahead and behind | P. Nair, A. Verma and K. Desai are ahead of pace and set to land at 104% to 112% of their yearly target. M. D'Souza is near pace (96%). N. Sharma (86%) and B. Roy (76%) are behind |
| 9 | A mix of statuses | Four categories on track, three needing attention, two off track. Wellness is on track, Kitchen is off track, Lighting and Cleaning need attention |

## The second file: deliberate data errors

`tests/data/erp_extract_with_problems.xlsx` is the same data with mistakes added. The app reports each one and
removes none of them.

| Mistake added | Check that catches it |
|---|---|
| 6 lines with the segment spelt "Lightning" | Every segment/category has a target (the app suggests "Lighting") |
| 15 lines with no sales person | Every row has a sales person |
| 20 exact duplicate lines | No exact duplicate lines |
| One customer code with two names | One customer code, one customer name |
| 10 amounts typed as text with commas | File reading (converted and reported) |
| 12 negative lines (credit notes) | Credit notes and returns (a note) |
| One customer code served by two sales people | One customer code, one sales person |

## An honest limit

I wrote both the data and the rules, so finding every item shows the logic works. It does not show the app will
find the right problems in a real company's data. Try it on your own extract before you rely on it.
