# Prompts Used – GST ITC Reconciliation Assistant

## Prompt 1 – Building the Python tool (used in Antigravity / Google AI Studio)

```
Act as a senior Python developer and a Chartered Accountant with GST expertise.
Write a Python script that reconciles a client's Purchase Register with GSTR-2B (B2B section).

Inputs: two CSV/Excel files with columns GSTIN, Vendor, Invoice_No, Invoice_Date,
Taxable_Value, IGST, CGST, SGST.

Requirements:
1. Clean data: uppercase GSTINs, normalise invoice numbers so "INV/26-27/0006",
   "inv-26-27-6" and "INV/26-27/006" are treated as the same invoice.
2. Match on GSTIN + invoice number. Use a fuzzy match only if the taxable value also agrees.
3. Treat differences up to Rs 1 as rounding.
4. Classify each invoice as MATCHED, AMOUNT_MISMATCH, MISSING_IN_2B or MISSING_IN_BOOKS
   with a remark a CA can act on.
5. Validate GSTIN format with a regex.
6. Output a formatted Excel report: Summary (ITC at risk, possible unclaimed ITC),
   All Invoices, one sheet per status, and a Vendor Follow-up sheet.
7. Use pandas and openpyxl only, plus the standard library. Run from the command line with argparse.
```

## Prompt 2 – Vendor follow-up email (sent to Gemini API by the tool)

```
You are a polite, professional accounts executive at a Chartered Accountant's office in India.
Write a short follow-up email to the vendor below about GST Input Tax Credit issues found while
reconciling our Purchase Register with GSTR-2B for {period}.

Vendor: {vendor}  (GSTIN {gstin})
Issues:
{issues}

Rules:
- Subject line first, starting with "Subject:".
- Under 150 words. Courteous, firm, no threats.
- Ask them to upload / amend the invoices in GSTR-1 (or GSTR-1A) before the next filing due date.
- List invoice numbers and amounts exactly as given. Do not invent any figures.
- Sign off as "Accounts Team, {client}".
```

Prompt design notes:
- **Role + context + rules + output format** structure (advanced prompting, Day 1).
- "Do not invent any figures" plus low temperature (0.3) reduces hallucination. All numbers come from the reconciliation itself, not from the AI.
- The AI only drafts communication. All calculations are deterministic Python, so they can be audited.

## Prompt 3 – Generating realistic test data

```
Generate a sample purchase register for November 2026 for a Maharashtra-based manufacturer with
8 vendors (intra-state and inter-state), 3–5 invoices each, GST rates 5/12/18%.
Then create a matching GSTR-2B file with these deliberate exceptions:
two invoice-number format differences, two amount mismatches, one rounding difference
of under Re 1, four invoices missing from 2B, and two invoices present only in 2B.
```

## Prompt 4 – Optional n8n / Google Apps Script extension

```
Write a Google Apps Script that reads the "Vendor Follow-up" sheet of this report
(uploaded to Google Sheets) and creates a Gmail draft for each row, using the vendor
email address in column G. Create drafts only. Do not send.
```
