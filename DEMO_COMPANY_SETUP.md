# Setting up demo companies in TallyPrime for the live demo

## What can and cannot be automated
- **Creating the three companies is manual (about 5 minutes).** Tally's XML interface imports masters and vouchers into a company that already exists and is loaded; TallyPrime's own help describes company creation as a screen action (Alt+K > Create). Neither Claude nor n8n can create a company for you.
- **Everything inside the companies is automated** by `load_demo_companies.py`: it creates the ledgers (suppliers, freelancers, expense, VAT and bank ledgers) and posts the same dummy vouchers used throughout this project, through Tally's XML-over-HTTP import. n8n could post the same XML with an HTTP Request node, but this is a one-off seeding job, so a script is simpler.

## Step 1: create three empty companies (exact names matter)
In TallyPrime press Alt+K > Create and make:

| Company name (exactly) | Financial year begins |
|---|---|
| Unit A SAOC | 1-Jan-2026 |
| Unit B SAOC | 1-Jan-2026 |
| Unit C SAOC | 1-Jan-2026 |

Set the country to Oman and the currency to OMR with 3 decimal places (if Oman is not offered, set the currency symbol OMR and 3 decimals in the company settings). Use dummy addresses. These are the names in `config.json` under `companies`; if you use other names, edit them there and in `mock_data.py`.

## Step 2: let Tally accept connections
1. Enable the HTTP server (default port 9000). In TallyPrime this is under F1 (Help) > Settings > Advanced Configuration; some releases show it under Exchange > Data Synchronization. The menu path varies by release.
2. Load all three companies (Company > Select, one after another). Tally's own documentation says the company must be loaded before an external application can talk to it.

## Step 3: load the data
```
python load_demo_companies.py --dry-run     (writes the XML to demo_import_xml\ so you can inspect it; posts nothing)
python load_demo_companies.py               (posts to http://localhost:9000)
```
Expected output (one line per company and step):
```
Unit A SAOC: masters: sent 16, created 16 ...     Unit A SAOC: vouchers: sent 13, created 13 ...
Unit B SAOC: masters: sent 8,  created 8  ...     Unit B SAOC: vouchers: sent 4,  created 4  ...
Unit C SAOC: masters: sent 7,  created 7  ...     Unit C SAOC: vouchers: sent 3,  created 3  ...
```
Run it **once**: a second run would post every voucher again. If a line shows errors, Tally's import log (`Tally.imp`, in the Tally folder) names the offending line. The cancelled test voucher (PUR/A/0415) is not loaded; the sync result is the same as it is ignored anyway.

## Step 4: confirm inside Tally, then run the project against it
1. Check the Day Book of each company (13, 4 and 3 vouchers) and the Bills Payable report (bill-wise details are on the supplier ledgers).
2. Run `python weekly_workflow.py` (or run it from n8n **without** the `--tally-url` mock override). Expected with the dates as shipped: **17 open items, OMR 84,797.500**, the same as the mock run.
3. For the week-2 part of the demo: `python load_demo_companies.py --second-wave` (adds 3 vouchers and 2 new ledgers), then run again with `--as-of 2026-12-07`. Expected: OMR 92,822.500 open, +8,025.000.

## Educational Mode (unlicensed Tally)
Tally's documentation says Educational Mode accepts entries only on the first, second and last days of the month (documented for Tally.ERP 9; check on your TallyPrime). If your Tally is in that mode, the import will reject most vouchers, so use `--educational-dates` (snaps each date to the 1st, 2nd or last day) or `--educational-first-days-only` (1st and 2nd only, if the last day is also rejected). Due dates then move, so the figures will **not** match the 84,797.500 / 92,822.500 above; re-read them from your own report and quote those in the video.

## What was tested, and what was not
Tested: the generated XML is well formed, every voucher balances to zero, every ledger used has a master, and the posting/response-handling logic ran against the mock Tally (9 unit tests, `test_loader.py`). **Not tested: a real TallyPrime**, which I could not run. The XML follows Tally's published import format, but real Tally can still reject a field or a ledger group on your release. If it does, send me the `Tally.imp` lines and the loader can be adjusted. Treat this first live import as the "validate field names once on live Tally" step listed under limitations.

## Sources
- Tally XML import structure (Import Data, Vouchers, Masters): https://help.tallysolutions.com/xml-message-formats
- HTTP server and loaded-company prerequisite: https://help.tallysolutions.com/pre-requisites-for-integrations/
- Creating a company (Alt+K > Create): https://help.tallysolutions.com/tally-prime/get-started/
- Import log `Tally.imp`: https://help.tallysolutions.com/case-study-1/
- Educational Mode date rule: https://help.tallysolutions.com/docs/te9rel63/Licensing/work_in_educational_mode.htm

## Option B: import the files by hand (no HTTP server needed)
`Tally_Manual_Import/` holds ready-made XML files for Tally's own import screen (Alt+O), one masters file and one vouchers file per company, with the steps in `README_IMPORT_STEPS.txt`. Regenerate them any time with `python load_demo_companies.py --manual-files Tally_Manual_Import`.
