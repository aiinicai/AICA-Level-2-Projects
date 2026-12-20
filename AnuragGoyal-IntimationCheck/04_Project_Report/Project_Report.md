# Project Report: IntimationCheck, an Income Tax Refund and Demand Tracker

**AICA Level 2 Capstone Project**
**Author:** CA Anurag Goyal
**Date:** December 2026

---

## 1. Executive summary

IntimationCheck is a small desktop-browser tool for Chartered Accountants. It compares each client's income-tax return as filed with the intimation under section 143(1), flags every difference above ₹10 with a likely reason and a suggested next step, drafts a rectification request, and tracks each refund until it is credited to the bank. One dashboard shows every client by status. Figures are read automatically from the ITR JSON / ITR-V and the password-protected intimation PDF, which the app opens with the client's PAN and date of birth held in memory only. It was built in Python with Streamlit, has 25 passing unit tests, and was tested on seven fictional cases plus fictional portal documents.

## 2. Problem statement

After processing, the Centralised Processing Centre sends an intimation for every return. The processed figures can differ from the filed ones: a deduction disallowed, TDS credit not matched with Form 26AS, interest under sections 234A/B/C added, or a refund set off against an old demand under section 245. Even when nothing changes, the refund may arrive late or short.

CAs check these intimations by hand, one PDF at a time, during the busiest months. Differences are missed, rectification deadlines pass, and short refunds go unnoticed.

## 3. Gap analysis

A search of about 42,000 file names across about 1,057 project folders in the AICA-Level-2-Projects repository found no project on intimations, refunds or rectification. The closest projects (a TDS demand tool, a litigation tracker, an ITR regime selector and several practice managers) do not compare a processed return with the filed one.

## 4. Objectives

1. Compare the filed return with the intimation on income, deductions, tax, TDS/TCS, taxes paid, interest, fee and refund.
2. Flag every difference with a likely reason.
3. Suggest the next step for each flag: accept, rectification under section 154, respond on the portal, or a revised return.
4. Track each refund from expected, to intimation, to bank credit, and flag a short credit.
5. Show all clients on one dashboard by status.
6. Export an Excel working paper and a client note.

## 5. Design

### 5.1 Architecture

```
 Streamlit UI (app.py)
   │  screens: Dashboard · Client list · Entry · Comparison · Refund tracker · Export · Rules
   ▼
 intimationcheck/core.py      ← pure logic: heads, rules, compare(), status(), notes
 intimationcheck/importers.py ← open PDFs with PAN + DOB, read ITR JSON, ITR-V and intimation
 intimationcheck/storage.py   ← JSON save/load, CSV import/export, Excel working paper
 intimationcheck/sample_cases.py ← seven fictional cases
```

The core module has no interface code, so every rule is unit-tested without the browser.

### 5.2 Data model

Each case holds a client reference (no PAN), assessment year, ITR form, date filed, and the same 18 heads twice (as filed and as processed):

| Group | Heads |
|---|---|
| Income | Gross total income, Chapter VI-A deductions, total income |
| Tax | Tax on total income, rebate u/s 87A, cess, total tax |
| Credits | TDS, TCS, advance tax, self-assessment tax |
| Interest and fee | 234A, 234B, 234C, 234F |
| Result | Refund (+) / payable (−), interest on refund u/s 244A, refund set off against old demand |

Plus refund tracking fields: amount credited, credit date, interest received, closed flag and note.

### 5.3 Comparison logic

For each head, difference = processed − filed. A difference is **flagged** if it exceeds ₹10 (the nearest-ten rounding of sections 288A/288B). Each head has a direction that hurts the taxpayer (for example a lower TDS credit or a higher interest figure), so a flag is marked **adverse** or **favourable**. Adverse flags take their reason, action and source from the rule table; favourable flags are marked for verification.

### 5.4 Status rules

Closed > Adjusted, action needed (any flag) > Short credit > Refund pending > Refund received > Matched.

### 5.5 Rule table (extract)

| Head | Likely reason | Suggested action | Source |
|---|---|---|---|
| Chapter VI-A deductions (lower) | Deduction disallowed or reduced | Rectification u/s 154 with proof if valid, else accept | Form 16 Part B, proofs |
| TDS (lower) | Credit not matched with Form 26AS | Deductor to file correction statement, then rectification u/s 154 | Form 26AS / AIS, Form 16/16A |
| Advance / SA tax (lower) | Challan not matched | Check BSR / date / serial, then rectification | Challan CIN, 26AS Part C |
| Interest 234A/B/C (higher) | Interest added or recomputed | Recompute; rectify if wrong, else accept | Sections 234A/B/C |
| Set-off (higher) | Refund adjusted against old demand | Respond to outstanding demand on the portal | Section 245 notice |

The full table (18 heads) is in the app's Rules screen and the Excel export.

## 6. Implementation

### 6.1 Reading the portal documents

| Document | How it is read | Heads obtained |
|---|---|---|
| ITR JSON | Searches the JSON tree for the summary keys used by the ITR utilities (GrossTotIncome, TotalChapVIADeductions, TotalIncome, TDS, IntrstPayUs234A, RefundDue, BalTaxPayable ...) | All filed heads |
| ITR-V PDF | Opens with PAN + DOB; reads one amount per row | Total income, net tax, taxes paid, payable / refundable |
| Intimation PDF | Opens with PAN + DOB; for each row label takes the last two amounts: "as provided by taxpayer" and "as computed u/s 143(1)" | Filed and processed heads |

The password is the PAN in lower case followed by the date of birth as DDMMYYYY. When the ITR JSON is uploaded, the PAN and date of birth are taken from its PersonalInfo section, so the intimation opens without typing anything. The PAN and date of birth are held only for the moment the files are opened and then cleared; only a masked PAN is saved. When the ITR JSON and the intimation's "as provided" column disagree, the app shows a note so the CA can check.

**Portal helper (portal_helper.py).** The portal offers download APIs only to registered e-Return Intermediaries, and it refuses automated browsers (a first version that drove the browser was shown "Permission Denied"). So the helper simply opens the login page in the CA's normal browser and watches the Downloads folder. The CA logs in as usual, so the app never handles the portal password or OTP. Each new .json, .pdf or .zip that finishes downloading after the helper starts is read into memory (unzipped if needed) and sorted into the filed return (JSON preferred, else ITR-V) and the intimation. Files already in the folder and partial downloads are ignored, and nothing in the Downloads folder is changed.

### 6.2 Other details

- **Language and libraries:** Python 3, Streamlit (UI), pandas (CSV, tables), openpyxl (Excel), pytest (tests).
- **Storage:** a local JSON file; nothing is sent over the internet.
- **Privacy:** no PAN, name, login or bank details are collected.
- **Exports:** Excel working paper with summary, one sheet per case with flagged rows shaded, and rule table; client note; draft rectification request.

## 7. Testing

25 unit tests, all passing (`05_Test_Evidence/test_run_output.txt`).

| Case | Scenario | Expected | Actual |
|---|---|---|---|
| A | Identical figures, nil refund | Matched | Matched ✅ |
| B | Deduction ₹1,50,000 → ₹1,00,000; refund ₹7,400 becomes demand ₹8,200 | Adjusted | Adjusted ✅ (6 flags) |
| C | TDS ₹80,000 → ₹70,000; refund ₹15,000 → ₹5,000 | Adjusted | Adjusted ✅ |
| D | ₹18,000 of ₹24,600 refund set off against old demand | Adjusted | Adjusted ✅ |
| E | ₹9,200 credited against ₹11,200 | Short credit | Short credit ✅ (short ₹2,000) |
| F | Refund ₹6,200, nothing credited | Refund pending | Refund pending ✅ |
| G | ₹11,955 credited against ₹11,960 | Refund received | Refund received ✅ (within ₹10) |

Nine further tests cover the document readers: the password format, a wrong password being rejected, reading the fictional intimation PDF, ITR-V PDF and ITR-1 JSON, and an end-to-end upload that gives the status Adjusted. Other tests cover the ₹10 boundary (₹10 not flagged, ₹11 flagged), favourable differences, closing a case, CSV round-trip, notes and the Excel export. Screenshots of every screen are in `05_Test_Evidence/screenshots/`.

## 8. Benefits

- Every intimation checked head by head in under a minute instead of reading the PDF line by line.
- No adverse adjustment or short refund goes unnoticed: the dashboard lists what needs action.
- A ready working paper for the file and a plain-language note for the client.
- Consistent, documented reasoning through the rule table.

## 9. Limitations

- The PDF readers were tested on fictional documents laid out like the portal's; real intimations with different wording may need small changes to the label patterns. Every figure is shown for checking before saving.
- The portal helper relies on the browser saving to the Downloads folder shown in the app; if the browser asks where to save each file, save to that folder.
- The rule table is the author's own design and must be reviewed against the current Act and portal instructions.
- Section references follow the Income-tax Act, 1961 (AY 2026-27 and earlier); the Income-tax Act, 2025 renumbers sections for later tax years.

## 10. Future scope

1. Bulk upload of a season's intimations in one go.
2. Read the section 245 set-off notice.
3. AI-drafted rectification text after a preview of anonymised figures and user consent.
4. Reminders for response due dates.
5. Multi-user practice version with a database.

## 11. Conclusion

IntimationCheck turns a manual, error-prone post-filing check into a quick, rule-based review with a clear status for every client. It fills a gap in the existing AICA Level 2 projects and can be used in practice from the next filing season, after the rule table is reviewed against the law in force.
