# Hospitality GST Advisor

**AICA Level 2 Project** by CA Dattaram Vengurlekar Chartered Accountants, 410 Shiv Towers, Patto, Panaji, Goa 403001.

A decision-support tool for hotels, restaurants and caterers. It tells the user the GST rate that applies to a supply and works out the eligible input tax credit (ITC) from the client's own sales and purchase data. Law position: as on 23-Nov-2026, including Notification 06/2026-CT(R) effective 1-Nov-2026.

## Links

- **Live app:** https://gsthospitalitydnv.lovable.app
- **Demo video:** https://youtu.be/JsfU58I1mc0
- **Version:** 0.17 (26-Nov-2026)

## What it does

- **GST rate finder:** room tariff slabs (up to Rs 1,000 exempt; Rs 1,001 to 7,500 at 5%; above Rs 7,500 at 18% with ITC), restaurant, outdoor catering and specified premises.
- **Sales and purchase entry or Excel import:** every row carries a month (Period), so sales and purchases of different months cannot be mixed. A template with dropdowns is provided.
- **Eligible ITC dashboard:** applies Section 17(5) blocks, treats alcohol as exempt, and shows the Rule 42 apportionment (T, C1, C2, D1, D2) for common credit.
- **Notification 06/2026 (from 1-Nov-2026):** same-line purchases (hotel room from another hotel, restaurant service, outdoor catering) with the 2.5% central plus 2.5% State tax cap applied automatically.
- **Old law versus new law:** a "Law applied" selector compares the same data under both.
- **GSTR-2B import and reconciliation:** matches GSTR-2B invoices with the purchase register and flags amount differences, invoices missing from either side, and invoices where ITC is not available.

## How to use

1. Open the live app, or open `Hospitality_GST_Advisor.html` in Chrome (it works offline).
2. Click **Import / Template**. Use the demo data file below, or click **Load sample data**.
3. Open the **Dashboard** and select the tax period (for example Nov-2026).
4. To reconcile, open **GSTR-2B import**, select the same month and upload the demo GSTR-2B file.

## Files in this folder

| File | Purpose |
| --- | --- |
| `Hospitality_GST_Advisor.html` | The complete app in a single file (works offline) |
| `Hospitality_GST_Demo_Data.xlsx` | Demo sales (5 rows) and purchases (11 rows) for Nov-2026 |
| `Hospitality_GST_Demo_GSTR2B.xlsx` | Demo GSTR-2B in the GST portal layout, for the reconciliation |

## Not covered

Rule 42(2) annual true-up and Rule 43 (capital goods) are not computed. The tool does not log in to the GST portal or file returns. Data stays in the user's browser; nothing is uploaded.

## Disclaimer

This tool is a decision-support aid prepared for an ICAI AICA capstone project. It is not legal or tax advice. The law position is as on the date shown and is not updated automatically. The text of Notification 06/2026-CT(R) was read from copies published on professional websites; other points were taken from notification copies, practitioner commentary and CBIC FAQ coverage. Please verify the position against the official Gazette and CBIC notifications before relying on the output, and exercise professional judgment before advising any client.
