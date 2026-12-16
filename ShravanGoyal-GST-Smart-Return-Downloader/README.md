# GST Smart Return Downloader
AICA Level 2 capstone prototype | CA office automation

## Purpose
Reduce repetitive GST return retrieval using an Excel job queue and a separate browser session. The operator logs in manually (CAPTCHA and OTP are never automated); the app then navigates to View Filed Returns and downloads the filed GSTR-1 and GSTR-3B PDFs for the requested periods. Demo mode creates clearly marked synthetic workbooks and needs no GST login. No CAPTCHA/OTP bypass. No filing, no payment.

## Windows setup
Install Python 3.11+ with PATH enabled. Run Setup.bat, then Run.bat. Select Client_Template.xlsx and start in Demo mode first. Output: Downloads/GST_Returns/DEMO or LIVE, with timestamped run folders and a CSV log (run_log.csv). Files are organised as GSTIN / FY / return type / period.

## Input
Use the Clients sheet. One row per GSTIN and FY. From/To are text YYYY-MM; FY is YYYY-YY. Both requests GSTR-1 and GSTR-3B. Monthly queue only; QRMP is not implemented. Demo GSTIN is fictional. For live use make a private copy named Clients.local.xlsx. The Password column is optional; if it is empty, type the password in the browser. Never commit real credentials, returns or client data. Excel passwords are plaintext, not encrypted.

## How a live run works
1. The operator starts the run and confirms authorisation for the listed accounts.
2. A separate browser window opens the GST login page. User ID and password are pre-filled from Excel when present.
3. The operator completes CAPTCHA/OTP and clicks LOGIN. The app waits until the expected GSTIN is visible and the password field is gone.
4. For each period and return type the app selects Financial Year, Monthly, month and return type in View Filed Returns, clicks SEARCH, opens View, and clicks the portal's own download button (DOWNLOAD (PDF) for GSTR-1, DOWNLOAD FILED GSTR-3B for GSTR-3B).
5. Each result is logged: DOWNLOADED PDF, NOT FOUND (return not filed for that period), or FAILED with the reason. A summary is shown at the end.
6. If the portal shows Access Denied or rejects a request, the run stops. The app does not retry against a rejection.

## Tested vs not tested
Tested (one authorised client account, FY 2024-25, Windows, manual CAPTCHA login):
- Login with manual CAPTCHA, GSTIN verification, navigation to View Filed Returns.
- Filed GSTR-1 and GSTR-3B PDF download for April 2024 and May 2024. Files were saved with correct names in the organised folder structure.
- Demo mode (synthetic files only) and Python syntax compilation.

Not tested / known gaps:
- Only one client and two months (April and May 2024) were tested. Other periods and clients are unverified.
- More than one client in a single queue, quarterly (QRMP) filers, long runs, and session timeout handling.
- Download content must be verified manually against the portal.
- Behaviour depends on the current GST portal layout; button names or page flow may change.

## Limitations
- After the operator logs in, the portal briefly shows a loading overlay over the login form while it opens the dashboard. This is portal behaviour; the app waits for GSTIN verification before any download.
- The app never opens portal pages by direct address (the portal answers Access Denied); it navigates with the portal's own buttons and menus.
- Portal files are PDF; originals are retained without conversion to Excel.
- Browser is visible but independent of normal desktop work; there is no unattended login and no cloud execution. No EXE supplied. Stop is cooperative. One download is captured per requested item (one automatic retry on failure).
- Failed steps save a screenshot and list of visible buttons in the run folder's diagnostics subfolder. These contain client data; never upload them.
- No AI API is needed; AI-assisted development is the project approach.

## Submission
Fork https://github.com/aiinicai/AICA-Level-2-Projects, upload this folder, commit, then create a pull request against the original main branch. Upload only sanitized files (no Clients.local.xlsx, no Downloads/GST_Returns output, no diagnostics). Review the project report and test results before submission.
