DEMO STEEL & ALLOYS PRIVATE LIMITED - TEST DATA FOR TALLYPRIME AND THE TALLY DASHBOARD
(All names, PANs, GSTINs, banks and amounts are invented. For software testing only.)

THE COMPANY
 Private limited company making TMT bars, MS angles and channels from sponge iron, MS scrap, pig iron and ferro alloys.
 Head office and plant: Raipur, Chhattisgarh.  Sales points with a store: Nagpur (Maharashtra), Jabalpur (Madhya Pradesh), Rourkela (Odisha).
 Books are kept at the head office. Two directors (Rajesh Kumar Agrawal, Sunita Agrawal).
 Period: 01-Apr-2025 to 31-Mar-2026 (full year) and 01-Apr-2026 to 30-Jun-2026 (continuation into 2026-27).
 Sales about Rs 59 crore, 2,700 vouchers. CC limit Rs 5 crore (never exceeded), term loan for plant and machinery, GST state-wise,
 TDS on contractor labour, transport, rent, directors' remuneration, professional fees, commission, interest; PF, ESIC, professional tax;
 cash transactions that break the Income-tax rules (so Form 3CD picks them up); MSME suppliers; a debit note and a credit note.
 Head office GSTIN used (invented): 22ADSDS4521K1ZX

FILES
 Demo_Steel_Masters.xml                        masters: units, stock groups and items with opening stock, cost centres, 158 ledgers with opening bills
 Demo_Steel_Vouchers_FY2025-26.xml             2,154 vouchers for 2025-26
 Demo_Steel_Vouchers_Apr-Jun2026_continuation.xml   566 vouchers for April to June 2026
 Demo_Steel_Vouchers_FY2025-26_INVOICES_ONLY_reimport.xml   only the 614 invoice vouchers (sales, purchase, debit and credit notes) of 2025-26, for re-import if your first import showed 'Mismatch in total amount between Credit and Debit entries'
 Demo_Steel_Data\                              the same data as Tally CSV files, for the dashboard "open data from a folder" mode (no Tally needed)
 GSTR2B_Demo_Steel_FY2025-26.xlsx              GSTR-2B for the purchases, with planted differences
 Demo_Steel_Test_Guide.xlsx                    company set-up, key numbers, every planted test case and where to see it

A. USE IT IN TALLYPRIME (new company only)
 IMPORTANT: Tally imports into whichever company is OPEN. Check the company name at the top of the screen before every import.
 It must say Demo Steel & Alloys Private Limited. Never import while "Statutory Demo Industries" or a real company is open.
 1. Create a company: name "Demo Steel & Alloys Private Limited", financial year beginning 01-04-2025, books beginning 01-04-2025, state Chhattisgarh.
    Maintain accounts with inventory: Yes.
    F11 Features: bill-wise details Yes, cost centres Yes, GST Yes (Regular, enter the GSTIN above). TDS: No.
 2. Gateway of Tally > Import (Alt+O) > Data > Masters > file Demo_Steel_Masters.xml. Check that it reports ledgers created and no errors.
 3. Import > Data > Transactions > Demo_Steel_Vouchers_FY2025-26.xml.
 4. Import > Data > Transactions > Demo_Steel_Vouchers_Apr-Jun2026_continuation.xml.
 5. Open the Tally Dashboard, link the company (Tally acts as: Both, port 9000) and pick FY 2025-26 or FY 2026-27.
 After each import Tally may show "Import completed with a few exceptions": press X, and check the Import Exceptions report (Alt+O > Exceptions).
    The masters import must show ZERO exceptions before you import any vouchers; otherwise the vouchers that use the missing ledgers fail.
 If Tally rejects something, send the error text (Tally writes tallyimport.log / the import error report).

B. USE IT WITHOUT TALLY
 Tally Dashboard > Setup > link company > choose "open data from a folder" > pick the Demo_Steel_Data folder.

C. GSTR-2B
 Statutory > GSTR-2B reconciliation > Import GSTR-2B file > GSTR2B_Demo_Steel_FY2025-26.xlsx (period FY 2025-26).

WHAT WAS CHECKED, AND WHAT WAS NOT
 Checked: the CSV folder opens in the Tally Dashboard and every tab runs; MD report, state and site profit, GST by state, TDS, Form 3CD,
 depreciation, GSTR-2B (371 match, 6 mismatches, 2 missing in 2B, 1 only in 2B), MSME, PF / ESIC, bank ratios, MSOD, CC use within Rs 5 crore.
 XML files are well-formed and every voucher balances; opening trial balance is zero.
 NOT checked: the import into TallyPrime itself. Stock Journal (production) XML is the least certain part.
 Closing stock follows weighted average cost; Tally may calculate a slightly different value.
 Branch stock transfers are IGST journals, not godown transfers. One GST registration (Chhattisgarh) in Tally.
