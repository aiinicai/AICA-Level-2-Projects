# Try the tool with sample data (about 5 minutes)

Everything in this folder is **made up**: the company, suppliers, GSTINs and figures. The portal files are simplified stand-ins marked DUMMY, not real GST portal documents.

## Steps
1. Double-click `run.bat` in the main folder.
2. On **Choose files**, keep "Day Book XML" and pick:

| Box | File in `sample_data` |
|---|---|
| Tally Day Book XML | `DayBook.xml` |
| Tally Masters XML | `Master.xml` |
| Annual GSTR-3B | `GSTR3B_annual_DUMMY.pdf` |
| Month-wise GSTR-3B | `GSTR3B_monthwise_DUMMY.xlsx` |
| Annual GSTR-1 | `GSTR1_annual_DUMMY.pdf` |
| Month-wise GSTR-1 | `GSTR1_monthwise_DUMMY.xlsx` |

3. **Start sales reconciliation**, then **Confirm and generate**.
4. **Next: input tax credit reconciliation**, then **Confirm and generate**.
5. Open **GSTR-9 / 9C draft**, and **Ask AI (masked)** if wanted.

## What the tool should find
| # | Difference planted in the data | Where it shows | Amount (Rs) |
|---|---|---|---|
| 1 | June sale S010 reported in July's GSTR-3B | Sales, month-wise June and July | Taxable 66,000; CGST and SGST 5,940 each |
| 2 | Sale S027 (October) left out of GSTR-1 | Sales, GSTR-1 against GSTR-3B | Taxable 1,04,000; IGST 18,720 |
| 3 | Credit not claimed in September's GSTR-3B | Input credit, net ITC | CGST and SGST 1,800 each |

Sales as per books and GSTR-3B agree for the year: taxable 40,10,000.
