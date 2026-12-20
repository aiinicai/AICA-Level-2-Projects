# Test Evidence

## Automated tests

`test_run_output.txt` is the full output of `python -m pytest -v tests`: **25 passed** (13 for the comparison logic, 12 for the document readers and portal helper).

## Test cases (fictional data)

| Case | Scenario | Expected status | Actual | Screenshot |
|---|---|---|---|---|
| A (CL-A01) | Filed = processed, nil refund | Matched | Matched | 07_comparison_case_A_matched.png |
| B (CL-B02) | Chapter VI-A deduction ₹1,50,000 → ₹1,00,000 | Adjusted, action needed | Adjusted, action needed | 03_entry_case_B.png, 04_comparison_case_B_deduction.png |
| C (CL-C03) | TDS ₹80,000 → ₹70,000 | Adjusted, action needed | Adjusted, action needed | 05_comparison_case_C_tds.png |
| D (CL-D04) | ₹18,000 refund set off against old demand | Adjusted, action needed | Adjusted, action needed | 06_comparison_case_D_setoff.png |
| E (CL-E05) | ₹9,200 credited vs ₹11,200 refund | Short credit | Short credit (₹2,000) | 08_refund_tracker_case_E.png |
| F (CL-F06) | Refund due, nothing credited | Refund pending | Refund pending | 08_refund_tracker_case_E.png |
| G (CL-G07) | ₹11,955 credited vs ₹11,960 | Refund received | Refund received | 08_refund_tracker_case_E.png |

Additional unit tests: ₹10 tolerance boundary, favourable difference, closing a case, CSV round-trip, notes, Excel export and dashboard counts.

## Document upload test

Fictional files in `02_Source_Code/sample_data/`: `sample_ITR-1.json`, `sample_ITR-V.pdf` and `sample_intimation_143_1.pdf` (both PDFs AES-encrypted with the password aaapz9999z01011980, i.e. PAN AAAPZ9999Z + DOB 01/01/1980).

| Test | Expected | Result | Screenshot |
|---|---|---|---|
| Portal helper screen | Opens the portal in the normal browser and watches Downloads | ✅ | 14_portal_helper.png |
| Wrong date of birth | PDF refused with a clear message | ✅ | n/a |
| PAN + DOB, ITR JSON + intimation | All 18 heads read; AY 2025-26, ITR-1, filed 28-07-2025; client ref AAXXXXXX9Z | ✅ | 11_upload_documents.png, 12_upload_figures_read.png |
| ITR JSON + intimation, no PAN or DOB typed | PAN and DOB taken from the JSON open the intimation | ✅ | 15_pan_dob_from_json.png |
| Save and compare | Status Adjusted, action needed; deduction ₹1,50,000 → ₹1,00,000 flagged | ✅ | 13_uploaded_case_comparison.png |

## Portal helper test

Unit test on a temporary folder: a file downloaded before the helper started is ignored ✅ · a partial `.crdownload` file is ignored ✅ · a new intimation PDF is caught once ✅ · the file is left in the folder ✅ · zipped JSON is unpacked and files are sorted into return / intimation ✅.
Screenshot: `14_portal_helper.png`. A first version that drove the browser automatically was refused by the portal ("Permission Denied"), so the helper now uses the normal browser.

## Sample outputs

- `sample_working_paper.xlsx`: Excel working paper for all seven cases
- `sample_action_note_case_B.txt`: draft rectification request for case B
- `sample_client_note_case_E.txt`: client note for the short-credit case

## Screenshots

`screenshots/01_dashboard.png` to `screenshots/15_pan_dob_from_json.png` show every screen of the app with the sample cases loaded.
