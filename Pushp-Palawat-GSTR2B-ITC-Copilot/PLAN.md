# Build Plan: GSTR-2B Reconciliation & ITC Eligibility Copilot

Stack: Python, Streamlit, pandas, openpyxl, Gemini API (`google-genai`), GitHub, Streamlit Community Cloud.

## Design rules

1. **Code decides the numbers, the LLM writes the words.** Matching, tax figures and totals are deterministic. Gemini only tags descriptions and drafts text.
2. **The app works without an API key.** Keyword rules and fixed templates take over if Gemini is missing, rate-limited or down.
3. **Every input row ends up in exactly one bucket**, and bucket totals tie back to the input totals.
4. **AI tags are suggestions.** A reviewer can override each one before export.
5. **Dummy data only on the public app.** Free-tier API inputs may be used by Google to improve its products; check the current terms before using client data.

## Repository layout

```
gstr2b-itc-copilot/
├── app.py                    # Streamlit UI only
├── core/
│   ├── loader.py             # read files, map columns
│   ├── clean.py              # normalise GSTIN, invoice no., date, amounts
│   ├── reconcile.py          # matching engine
│   ├── screener.py           # Section 17(5): Gemini + rule fallback
│   ├── emails.py             # vendor emails and audit notes
│   └── export.py             # openpyxl working paper
├── rules/blocked_credits.yaml
├── sample_data/
│   ├── purchase_register.xlsx
│   └── gstr2b.xlsx
├── scripts/make_sample_data.py
├── tests/
├── .streamlit/config.toml
├── .streamlit/secrets.toml.example
├── .gitignore                # must list .streamlit/secrets.toml
├── requirements.txt
└── README.md
```

## Steps

### Step 1: Set up the project and GitHub
- Install Python 3.12 and create a virtual environment. This machine has Python 3.15, which some packages or Community Cloud may not support yet.
- `git init`, add `.gitignore` before the first commit.
- Create an empty repository on github.com (the GitHub CLI is not installed here), add it as `origin`, push.

**Done when:** the skeleton is on GitHub and contains no secrets.

### Step 2: Define the data contract and sample data
| Field | Books | GSTR-2B |
|---|---|---|
| Vendor GSTIN, vendor name | yes | yes |
| Document type (invoice, credit note, debit note) | yes | yes |
| Invoice number and date | yes | yes |
| Taxable value, IGST, CGST, SGST, cess | yes | yes |
| Line description | yes | not available |
| Vendor email | optional | no |

- Write `make_sample_data.py` with a fixed random seed and about 100 to 150 invoices.
- Plant known cases: exact matches, rounding differences, value mismatches, wrong tax head, date differences, invoice formatting differences (`INV/001` vs `inv-1`), duplicates, credit notes, missing on each side, and blocked-credit descriptions.
- Save the expected bucket for each case for the tests.
- Include one GSTR-2B file shaped like the portal download (B2B sheet, two-row header).

**Done when:** both files open in Excel and every case is present.

### Step 3: Load and clean
- Accept `.xlsx` and `.csv`. Auto-detect headers, with a manual column-mapping screen as fallback.
- GSTIN: uppercase, strip spaces, check the 15-character pattern and check digit; flag bad ones, don't drop them.
- Invoice number: keep the original; build a match key (uppercase, no separators, no leading zeros in number groups).
- Dates: day-first parsing, including Excel serial dates.
- Amounts: remove commas and currency symbols, round to 2 decimals, give credit notes a negative sign.

**Done when:** unit tests pass for each cleaning rule.

### Step 4: Reconciliation engine
Match one-to-one, in passes:

1. Same GSTIN, document type and invoice key.
2. For leftovers, same GSTIN with close amount and date but a different invoice number: mark as *probable match* for review.
3. Whatever remains is one-sided.

| Bucket | Rule |
|---|---|
| Exact Match | Same date, and each tax head within tolerance (slider ₹1 to ₹5) |
| Value / Tax Mismatch | Paired, but date, taxable value or a tax head differs; show reason codes |
| Missing in GSTR-2B | Books only; ITC at risk |
| Missing in Books | GSTR-2B only |

- Probable matches sit in Mismatch with a "needs review" flag.
- Flag duplicates instead of matching them twice.
- Apply the tolerance to taxable value too.

**Done when:** results equal the expected buckets from Step 2 and totals tie out.

### Step 5: Section 17(5) screener
- Keep clauses and keywords in `blocked_credits.yaml`.
- Send Gemini only a line ID and description, never GSTINs, vendor names or amounts.
- Deduplicate and batch descriptions, and cache results.
- Require JSON matching a schema: `line_id`, `status` (blocked / eligible / needs_review), `clause` (from a fixed list), `reason`, `confidence`.
- Use `needs_review` where facts decide the answer. Examples: motor vehicle repair (depends on the vehicle and its use) and employee health insurance (allowed where the law obliges the employer to provide it).
- Keep the model name in secrets so it can change without a code edit. Confirm the current free model on Google's pricing page.
- Have a CA check the rules file against the current Act.

**Done when:** the sample blocked items are flagged, and the screen still works with the key removed.

### Step 6: Emails and audit notes
- One email per vendor, listing all their missing and mismatched invoices.
- Code builds the invoice table and totals; Gemini writes the covering text.
- Invoices missing in books get an internal follow-up note, not a vendor chaser.
- One short audit note per exception.
- Offer preview, edit, copy and a `.zip` download. The app does not send mail.

**Done when:** every figure in an email matches the working paper.

### Step 7: Excel working paper
- Tabs: Summary, Exact Match, Mismatch, Missing in 2B, Missing in Books, 17(5) Screening, Audit Notes, Data Issues.
- Summary shows counts, taxable value, tax, ITC at risk, tolerance used and run date.
- Frozen headers, filters, number formats, column widths, live total formulas.
- Treat uploaded text starting with `=` as text, to block formula injection.

**Done when:** the file opens in Excel without warnings and totals match the app.

### Step 8: Streamlit UI
- Sidebar: uploads, "Load sample data" button, tolerance slider.
- Tabs: Overview, Reconciliation, Blocked Credits, Vendor Emails, Export.
- Keep results in `st.session_state`; write no uploaded data to disk.
- Put AI calls behind a button, and cap rows per run to protect the free quota.

**Done when:** an evaluator can go from sample data to downloaded workbook without instructions.

### Step 9: Deploy
- Pin package versions in `requirements.txt`.
- On share.streamlit.io: connect GitHub, pick the repo and `app.py`, choose Python 3.12, paste secrets in Advanced settings.
- Test the live URL in a private window.
- Idle apps go to sleep, so wake it before a demo.

**Done when:** the public link runs the full flow.

### Step 10: Demo preparation
- README: problem, live link, screenshots, how to test, matching rules, limitations.
- State that output supports review and is not tax advice.
- Rehearse a short walkthrough: load sample, show ITC at risk, show a blocked credit, export, show an email.

## Priority if time is short
Steps 1 to 4, then 7, 8 and 9 give a working, deployed reconciliation tool. Add 5 and 6 next.

## Out of scope for the MVP
- IMS accept / reject / pending actions
- Many-to-one matching (one book entry against several invoices)
- Section 16(4) time limit, Rule 37 (180-day payment) and Rule 42/43 reversals
- Amendment tables, imports, ISD credit
- Login, database, sending email
