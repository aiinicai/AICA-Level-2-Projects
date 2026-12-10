# InvoiceBook Pro — Advanced Prompt (Day 4, v2.1: billing + complete books of accounts)

> Upgrade of the Day-4 "GST invoice app" prompt. The base requirements stay the same: 2 files, Supabase, login only, one user sees only their own data, dark mode, works on desktop and in Google Sites.
> **What is new (the "step ahead"):**
> - **Multi-profession** (CA, CS, CMA, Advocate, Doctor, Architect, Consultant, IT, Trader).
> - **Four document types**: Tax Invoice, Reverse Charge, Bill of Supply, No-GST.
> - **Reimbursements** (pure agent) and **TDS / net receivable**.
> - **Receipts** with part-payments.
> - **Credit notes** (section 34).
> - **Database-calculated totals** and **tamper-proof invoices**.
> - **Audit log**.
> - **GSTR-1 / GSTR-3B summaries** with CSV export.
> - **Ageing**, **backup**, **idle auto-logout**.
> - **Upgrade-safe SQL** that runs on top of the Day-4 tables.
> - **Complete double-entry books (v2.1)**: chart of accounts, automatic posting of every invoice, credit note, receipt and purchase, Receipt / Payment / Contra / Journal vouchers, Day Book, ledger statements, bank & cash book, Trial Balance, **Profit & Loss and Balance Sheet** in the ICAI Non-corporate format or Schedule III (Division I), with previous-year column, a single ₹ / ₹ '000 switch, period lock and rebuild.

---

I am a Chartered Accountant, not a programmer. Please build me a safe, premium-looking GST billing app for professionals and small businesses in India. Explain nothing, just give me the files.

I need exactly 2 files:
- **FILE 1:** one SQL file for Supabase — `supabase_setup.sql`
- **FILE 2:** one single HTML file, `invoicebook.html`, with all code inside it and nothing to install.

Write FILE 1 first. Then write FILE 2 using EXACTLY the same table, column and function names as FILE 1. Do not shorten or skip any code. Never write "rest of the code here".

---------------------------------------------------
## 1. WHAT THIS APP IS
---------------------------------------------------
- A billing app for many users, each with their own login. Each person sees ONLY their own data.
- Login is by email and password only. There is NO signup screen; the owner adds users from the Supabase dashboard.
- It must work when the HTML file is double-clicked, and when pasted into Google Sites (iframe). It must not depend on any website address.
- **The database is the boss.** The browser only shows previews:
  - Invoice numbers, totals, tax splits, the seller snapshot and statuses are all calculated or checked by the database.
  - A user with browser developer tools must not be able to create a wrong total, a duplicate number, or edit a saved invoice.

---------------------------------------------------
## 2. PROFESSIONS (chosen in My Business)
---------------------------------------------------
Professions: `ca`, `cs`, `cma`, `advocate`, `doctor`, `architect`, `consultant`, `it`, `trader`.

For each profession the app sets:
- the labels: party word (Client / Patient / Customer), the item-column title, and the rate word (Fee / Charges / Rate)
- 3 extra invoice fields, stored in `extra`. For example:
  - CA: Period / Tax year, Engagement ref., UDIN
  - Advocate: Matter, Case no., Court
  - Doctor: Age / Gender, OP / UHID no., Consulting doctor
- the default document type: Advocate → Reverse Charge; Doctor → Bill of Supply; everyone else → Tax Invoice
- whether the Reimbursements section is shown
- the default TDS rate: 10% for professional fees, 2% for IT / technical services, 0 for doctor and trader. The default section text is "Sec. 393(1) Table Sl. 6(iii), Income-tax Act 2025".
- the two professional ID labels printed under the business name. For example, a CA gets "ICAI M.No." and "FRN"; an Advocate gets "Enrolment No." and "Bar Council".
- a starter list of 6–10 services with SAC code and GST rate. It is loaded into my Services list with one button, and only once.

My Business also has **GST registration: Regular / Composition / Not registered**.
- Composition forces Bill of Supply.
- Not registered forces No-GST.

---------------------------------------------------
## 3. DOCUMENT TYPES (column doc_type)
---------------------------------------------------
| doc_type | Printed title | Tax |
|---|---|---|
| `TAX` | TAX INVOICE | CGST+SGST or IGST charged |
| `RCM` | TAX INVOICE (Reverse Charge: Yes) | GST calculated and printed, but NOT added to the amount payable. Line: "Tax payable by recipient under reverse charge — Notification 13/2017-CT(R)" |
| `BOS` | BILL OF SUPPLY | No tax. Line: "Exempt supply" or, for composition, "Composition taxable person, not eligible to collect tax on supplies" |
| `NOGST` | INVOICE | No tax. Line: "Supplier not registered under GST" |

A credit note is a row in the same `invoices` table with `doc_kind = 'CN'`. It has its own number series `CN/26-27/0001` and must point to the original invoice.

---------------------------------------------------
## 4. SCREENS (top menu)
---------------------------------------------------
**LOGIN**
- Email and password. A wrong login shows "Wrong email or password".
- If the URL or key are not set, show a "Setup needed" card instead.
- Theme toggle.

**DASHBOARD**
- Financial year dropdown: the current FY and the 2 earlier ones.
- Cards:
  - Sales (taxable), net of credit notes
  - GST collected
  - Purchases (taxable)
  - ITC (only bills marked ITC eligible)
  - RCM payable in cash (from RCM purchases)
  - Net GST payable or Excess ITC
  - Receivable (balance of all open invoices)
  - Payable
  - TDS receivable (TDS deducted in receipts)
  - Cash & bank balance as per books, and Profit so far as per books
- A 12-month bar chart of sales, drawn as inline SVG with no library.
- The 5 latest invoices, and the 5 oldest unpaid invoices.
- Cancelled documents are never counted.

**NEW INVOICE**
- Customer picker (saved parties), or type a new name.
- Fields: GSTIN (optional), address, date (today by default), place of supply (state dropdown), document type, and "save this customer".
- The profession's extra fields.
- Items table with Add and Remove row. Columns: description (auto-completes from my Services and fills SAC, unit, rate, GST), HSN/SAC, qty, unit, rate, discount %, GST rate.
- Reimbursements table (description, amount), shown only for professions that use it.
- TDS % (pre-filled from My Business). Show "Net receivable after TDS".
- Notes.
- Totals update live while typing.
- **Save** shows the saved invoice, using the database's numbers, ready to print.

**NEW PURCHASE**
- Vendor picker, supplier name, GSTIN, supplier state, bill number, bill date.
- ITC eligible Yes/No. ITC type: Inputs / Input services / Capital goods.
- Reverse charge Yes/No, TDS deducted by me (amount), payment status Paid/Unpaid.
- Expense / asset ledger (from my chart of accounts; default "Purchases & Expenses"; a Fixed Assets ledger for capital goods).
- "Paid from" bank / cash ledger. If the bill is saved as Paid, also post a Payment voucher for the net amount (total − TDS).
- Items table and notes.
- If the same supplier and bill number already exist, ask before saving again.

**RECORDS** — 4 tabs:
- Sales invoices
- Credit notes
- Purchases
- Receipts

Search by name or number, from date, to date, and a status filter.

Invoice row buttons:
- View / Print
- Receive payment (amount, TDS deducted, date, mode Bank/UPI/Cash/Cheque, reference, **received into** bank/cash ledger — Cash mode picks the Cash ledger). Part payments are allowed.
- Credit note
- Copy as new
- Cancel (only if it has no receipts and no credit notes; ask for a reason)

Other buttons:
- Purchases: View, Mark paid/unpaid, Delete. "Mark paid" opens a small form (date, amount, paid from) and posts a Payment voucher (vendor ledger Dr, bank Cr); it can be unticked to only change the status.
- Receipts: Delete, which re-opens the invoice.

Show the count and total at the bottom, leaving out cancelled documents.

**REPORTS** — choose a month, quarter or FY:
- GSTR-1 summary: B2B, B2CL (inter-state, unregistered, invoice value above ₹1,00,000), B2CS by place of supply and rate, CDNR, CDNUR, Nil/Exempt (Bill of Supply), HSN summary split B2B / B2C, and Documents issued (first number, last number, total, cancelled)
- GSTR-3B summary: 3.1(a), 3.1(c), 3.1(d) RCM inward, 4A ITC, and net payable
- Sales register
- Purchase register
- Outstanding with ageing: 0–30, 31–60, 61–90, 90+ days
- TDS receivable by customer

Every table has a "Download CSV" button. There is also a "Backup all my data" button (JSON).

**ACCOUNTS** — buttons "+ Receipt", "+ Payment", "+ Contra", "+ Journal", and 8 tabs:
- **Day Book** — from/to dates, voucher type filter, search. Columns: date, type, voucher no., debit ledgers, credit ledgers, narration, amount, View. View shows the Dr/Cr lines. Manual vouchers can be edited or deleted; automatic ones show "Open document" instead (change the document to change the entry).
- **Ledgers** — list with group, opening (Dr/Cr), balance; search and group filter; New / Edit (name, group, opening Dr/Cr, notes); Delete only when the ledger has no entries. A warning shows when opening balances do not tally. System and party ledgers keep their group.
- **Ledger statement** — any ledger, from/to dates: opening row, each entry with particulars (the other side), narration, debit, credit, running balance Dr/Cr; totals; CSV; Print / PDF.
- **Bank & Cash** — balances of every bank and cash ledger with a "Bank / cash book" button (opens the statement).
- **Trial Balance** — FY and "as on" date; grouped by account group with group totals; columns opening, debit, credit, closing Dr, closing Cr; ledger names drill down to the statement; "✓ Trial balance agrees" or a "Difference in opening balances" row; CSV; Print.
- **Profit & Loss** and **Balance Sheet** — FY selector; format **Non-corporate (ICAI Guidance Note on Financial Statements of Non-Corporate Entities)** by default, or **Company (Schedule III, Division I)**; ONE switch "Amounts in ₹ / ₹ in thousands" for the whole statement; previous-year column; "Show ledger details" toggle; business name, address, title ("Statement of Profit and Loss for the year ended 31 March YYYY" / "Balance Sheet as at 31 March YYYY"), negatives in brackets; "✓ Balance Sheet tallies" check; CSV; Print / Save as PDF (white A4).
- **Settings** — "Lock books up to" date, default financial-statement format, and "Rebuild books" (re-post every document; for the upgrade from v2).

Voucher entry:
- Receipt / Payment / Contra: date, amount, party or expense ledger, bank/cash ledger, narration (Contra: bank/cash on both sides).
- Journal: grid of ledger / debit / credit with "+ Line"; a new line is pre-filled with the difference; live "Debit · Credit · Balanced ✓ / Difference" line; save only when balanced.
- Numbers come from the database: `RCT/26-27/0001`, `PMT/…`, `CNT/…`, `JV/…`; automatic purchase vouchers `PUR/…`; invoices and credit notes keep their own numbers.

**PARTIES & SERVICES** — 2 tabs:
- Parties: customer/vendor, name, GSTIN, PAN, state, address, phone, email. Add and delete.
- Services: name, SAC/HSN, unit, rate, GST. Add, delete, and "Load starter list for my profession".

**MY BUSINESS**
- Fields: profession, GST registration, business name, legal name, tagline, GSTIN, PAN, the 2 professional IDs, address, state, phone, email, bank details, UPI ID, invoice prefix (up to 5 letters, default INV), default TDS %, TDS section text, terms.
- A new user is taken here first and cannot create invoices or purchases until business name and state are filled.

---------------------------------------------------
## 5. GST & MONEY RULES (follow exactly — same in SQL and in the browser)
---------------------------------------------------
- GST rates in the dropdown: 0, 0.25, 3, 5, 18, 40, plus 12 and 28 for old bills. Default 18.
- Supply type: if the place of supply (invoices) or supplier state (purchases) is the same as my business state, it is intra (CGST + SGST); otherwise it is inter (IGST).
- Per line: `taxable = round2(qty × rate × (1 − disc/100))`
  - intra: `cgst = sgst = round2(taxable × gst/200)`
  - inter: `igst = round2(taxable × gst/100)`
- Rounding is half-up to 2 decimals, both in SQL (`round`) and in JS (use exponent-string rounding, not `Math.round(x*100)`).
- `BOS` and `NOGST` force every GST rate to 0.
- `reimb_total` = sum of reimbursement amounts. There is no GST on reimbursements (pure agent).
- Amount payable before rounding:
  - `TAX`: taxable + tax + reimb_total
  - `RCM`: taxable + reimb_total (the tax is shown but not payable)
  - `BOS` / `NOGST`: taxable + reimb_total
- `total` = amount payable rounded to the nearest rupee. `round_off` = the difference.
- `tds_amount` = round2(taxable × tds_rate / 100). TDS is on fees only: not on GST and not on reimbursements. It is information for the client, not deducted from the total.
- Show the total in Indian words ("Rupees Eleven Thousand Eight Hundred Only") and in Indian number format with the ₹ sign (₹12,34,567.50). Numbers are right-aligned with tabular digits.
- Invoice number: `PREFIX/YY-YY/0001`. Credit note: `CN/YY-YY/0001`. The FY comes from the document DATE (April–March). Numbering restarts every FY, per user and per kind.
- Statuses:
  - Invoice: Unpaid, Part-paid, Paid, Cancelled. It is Paid when receipts + TDS + credit notes ≥ total − ₹0.50.
  - Credit note: Issued or Cancelled.

---------------------------------------------------
## 5A. BOOKS OF ACCOUNTS (double entry, done by the database)
---------------------------------------------------
**Chart of accounts.** 28 Tally-style groups, each with a nature (A asset, L liability, I income, E expense):
Capital Account, Reserves & Surplus, Secured Loans, Unsecured Loans, Short-term Borrowings, Sundry Creditors, Duties & Taxes, Current Liabilities, Provisions (L); Fixed Assets, Investments, Deposits, Loans & Advances, Stock-in-Hand, Sundry Debtors, Cash-in-Hand, Bank Accounts, Current Assets (A); Sales Accounts, Direct Income, Indirect Income (I); Purchase Accounts, Direct Expenses, Employee Costs, Finance Costs, Depreciation, Indirect Expenses, Tax Expense (E).

System ledgers (created automatically, cannot be deleted): Cash, Bank Account, the income ledger (Professional Fees / Medical Fees / Service Income / Sales, by profession — renamed when the profession changes), Purchases & Expenses, Output CGST/SGST/IGST, Input CGST/SGST/IGST, GST Payable under Reverse Charge, TDS Receivable, TDS Payable, Reimbursable Expenses (Pure Agent), Round Off, Capital Account. Plus about 20 starter ledgers once (Rent, Salaries & Wages, Depreciation, Drawings, Furniture & Fixtures, Income-tax Expense …). Every customer and vendor gets its own ledger automatically (Sundry Debtors / Sundry Creditors).

Amounts are stored signed: opening and balances are **+ for debit, − for credit**.

**Automatic posting** (triggers; the user cannot write vouchers directly):
- Invoice (TAX): customer Dr total; income Cr taxable; Output CGST/SGST or IGST Cr; Reimbursable Expenses Cr reimbursements; Round Off for the difference.
- Invoice (RCM / BOS / NOGST): customer Dr total; income Cr; no output tax.
- Credit note: the exact reverse of the above.
- Receipt: bank/cash ledger chosen (or Cash/Bank by mode) Dr amount; TDS Receivable Dr TDS; customer Cr both.
- Purchase: expense/asset ledger Dr taxable (plus tax when ITC is not eligible); Input tax Dr when eligible; for RCM also GST Payable under Reverse Charge Cr the tax; vendor Cr total; if TDS deducted: vendor Dr, TDS Payable Cr; round off.
- Cancelling a document removes its voucher; changing a purchase re-posts it; deleting a receipt or purchase removes its voucher.
- Every voucher must balance (a deferred constraint trigger checks debit = credit).

**Period lock:** `profiles.books_locked_upto`. Nothing dated on or before it can be added, changed or deleted — invoices, receipts, purchases and vouchers alike. Message: "Books are locked up to DD-MM-YYYY. Change the lock date in Accounts > Settings first."

**Balances:** asset/liability ledgers carry their opening balance plus all earlier entries; income/expense ledgers restart every 1 April, and the result of earlier years appears as one row "Profit & Loss A/c (earlier years)" under Reserves & Surplus.

**Financial statements (built in the browser from `ledger_balances`):**
- P&L heads: Revenue from operations, Other income, Total income; Purchases / cost of services, Direct expenses, Employee benefits expense, Finance costs, Depreciation and amortisation expense, Other expenses, Total expenses; Profit before tax; Tax expense; Profit for the year.
- Balance Sheet (non-corporate): Owners' funds (Owners' capital account incl. profit, less drawings; Reserves and surplus), Non-current liabilities (Long-term borrowings), Current liabilities (Short-term borrowings, Trade payables, Other current liabilities, Short-term provisions); Non-current assets (Property, plant and equipment, Non-current investments, Long-term loans and advances), Current assets (Inventories, Trade receivables, Cash and bank balances, Short-term loans and advances, Other current assets).
- Schedule III: same, with Shareholders' funds (Share capital; Reserves and surplus incl. profit), "Cash and cash equivalents", "EQUITY AND LIABILITIES".
- Contra balances are reclassified: a Dr balance in a liability group → Other current assets; a Cr bank balance → Short-term borrowings; a Cr balance in another asset group → Other current liabilities.
- Closing stock is not tracked; the user records it by a Journal to Stock-in-Hand. Notes to accounts are not generated.

---------------------------------------------------
## 6. CHECKS (keep simple)
---------------------------------------------------
**GSTIN** is optional everywhere. If typed, it must be 15 characters: 2 digits, then 5 capital letters, 4 digits, 1 capital letter, then 3 capital letters or digits. Lower case is converted to capitals. Nothing else is checked.

Other checks:
- required fields (marked *)
- qty > 0
- rate filled
- discount between 0 and 100
- total > 0
- a receipt cannot exceed the invoice balance by more than ₹1
- a credit note cannot exceed the invoice balance still creditable
- a voucher must balance; a Contra uses only bank/cash ledgers; a Receipt must debit and a Payment must credit a bank/cash ledger
- a ledger name is unique per user (case-insensitive); a ledger with entries cannot be deleted

The same checks are enforced again in the database. Database errors are shown as friendly messages.

---------------------------------------------------
## 7. LOOK AND FEEL
---------------------------------------------------
- Premium accounting-software look, with calm green as the main colour.
- Rounded cards, soft shadows, generous spacing, tabular numbers.
- Light and dark mode with a toggle in the top bar and on the login page. The first time, follow the system setting; after that, remember the choice.
- Login page: two halves on a big screen (a green side with 3 short points). On a phone, only the form.
- Top menu: Dashboard, New Invoice, New Purchase, Records, Reports, Accounts, Parties & Services, My Business, theme, user name, Logout. On a phone the menu scrolls sideways.
- Status pills: Paid green, Part-paid blue, Unpaid amber, Cancelled red, Issued grey.
- Toast messages at the bottom; errors in red.
- NEVER use `alert()`, `confirm()` or `prompt()`. Use my own modal dialogs for Cancel, Delete, the duplicate bill question, receipts and the cancel reason.
- **Printed invoice:**
  - white background, black text, A4, even in dark mode
  - business name, tagline and professional IDs
  - title per document type
  - number, date, place of supply, reverse charge
  - buyer details and the profession extra fields
  - item table: HSN/SAC, qty, unit, rate, disc %, taxable, GST %, GST amount
  - CGST/SGST or IGST
  - reimbursements table
  - round off, total, amount in words
  - TDS and net receivable (if TDS > 0)
  - bank details and UPI ID, terms
  - "For (business name) — Authorised Signatory"
  - a CANCELLED watermark when cancelled
  - credit notes show "CREDIT NOTE" and "Against invoice X dated Y" plus the reason
- Works on phone, tablet and laptop. It auto-logs out after 30 minutes of no activity.

---------------------------------------------------
## 8. SUPABASE
---------------------------------------------------
At the top of the HTML:
```js
const SUPABASE_URL = "YOUR_SUPABASE_URL";
const SUPABASE_ANON_KEY = "YOUR_SUPABASE_ANON_KEY";
```

- Library: `https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.45.4/dist/umd/supabase.js`
- Client auth options: `persistSession: true`, `autoRefreshToken: true`, `detectSessionInUrl: false`.
- Storage: a safe wrapper that tries localStorage and falls back to memory (never crashes inside Google Sites). The same wrapper stores the theme.
- Use ONLY the public key: the **publishable key** (`sb_publishable_…`) or the legacy anon key. Never mention a service_role or secret key.

**Tables (public schema). Use these exact names:**

`profiles` — user_id uuid PK → auth.users on delete cascade, email, business_name, legal_name, tagline, gstin, pan, address, state_code, phone, biz_email, bank_details, upi_id, terms, invoice_prefix default 'INV', profession default 'trader', registration default 'regular', prof_id1, prof_id2, tds_rate numeric(5,2) default 0, tds_section, services_seeded boolean default false, books_locked_upto date, books_built boolean default false, books_seeded boolean default false, fs_format default 'noncorp' (noncorp/schedule3), created_at, updated_at

`parties` — id, user_id default auth.uid(), kind default 'customer' (customer/vendor), name not null, gstin, pan, state_code, address, phone, email, created_at

`services` — id, user_id, name not null, hsn_sac, unit default 'Nos', rate numeric(14,2) default 0, gst_rate numeric(5,2) default 18, created_at

`invoices`
- id, user_id
- doc_kind default 'INV' (INV/CN), doc_no not null, doc_date not null, doc_type default 'TAX' (TAX/RCM/BOS/NOGST)
- ref_invoice_id → invoices, ref_doc_no, ref_doc_date, cn_reason
- party_name not null, party_gstin, party_address
- pos_code not null, supply_type not null (intra/inter), reverse_charge boolean default false
- seller jsonb, items jsonb not null, reimbursements jsonb default '[]', extra jsonb default '{}'
- taxable, cgst, sgst, igst, reimb_total numeric(14,2) default 0, round_off numeric(6,2) default 0, total numeric(14,2) default 0
- tds_rate numeric(5,2) default 0, tds_amount numeric(14,2) default 0, amount_received numeric(14,2) default 0, amount_credited numeric(14,2) default 0
- status default 'Unpaid', cancelled_at, cancel_reason, notes, created_at
- unique(user_id, doc_no)

`receipts` — id, user_id, invoice_id not null → invoices, receipt_date not null, amount numeric(14,2) default 0, tds_amount numeric(14,2) default 0, mode default 'Bank', reference, notes, account_id → accounts (bank/cash ledger received into), created_at

`purchases` — id, user_id, supplier_name not null, supplier_gstin, supplier_state_code not null, bill_no not null, bill_date not null, supply_type not null, itc_eligible default true, itc_type default 'Inputs', reverse_charge default false, items jsonb not null, taxable/cgst/sgst/igst numeric(14,2), round_off numeric(6,2), total numeric(14,2), tds_deducted numeric(14,2) default 0, status default 'Unpaid' (Unpaid/Paid), notes, expense_account_id → accounts, created_at

`counters` — user_id default auth.uid(), kind, fy, last_no int default 0; PK (user_id, kind, fy)

`audit_log` — id bigserial, user_id, table_name, row_id, action, changed_at, old_data jsonb, new_data jsonb (read-only for users)

`accounts` — id, user_id, name not null, grp not null (one of the 28 groups), opening numeric(14,2) default 0 (+Dr / −Cr), system_key, party_kind (customer/vendor), party_name, notes, created_at; unique (user_id, lower(name)), (user_id, system_key), (user_id, party_kind, lower(party_name))

`vouchers` — id, user_id, vtype (Sales, Credit Note, Receipt, Payment, Contra, Journal, Purchase), vno, vdate, narration, source_table, source_id, created_at; unique (user_id, vno) and (source_table, source_id)

`voucher_lines` — id, voucher_id → vouchers on delete cascade, user_id, account_id → accounts on delete restrict, dr numeric(14,2) default 0, cr numeric(14,2) default 0 (one of them > 0)

**Functions and triggers:**
- `next_doc_no(p_kind text, p_fy text) returns int` — atomic upsert on counters for auth.uid(). Safe under concurrency. Grant to authenticated only.
- **BEFORE INSERT trigger on invoices** (the browser never sends doc_no or totals). It:
  1. checks the profile has business name and state
  2. forces doc_type from the GST registration
  3. for a CN, copies the party, POS and doc_type from the original, and checks the original belongs to the user, is not cancelled and has room for the credit
  4. computes supply_type, every line, every total, the round off and the TDS
  5. validates the lines
  6. copies the seller snapshot from profiles
  7. takes the number from `next_doc_no`

  Because all of this happens in the same transaction, a failed insert never burns a number.
- **BEFORE UPDATE trigger on invoices:** only status, amount_received, amount_credited, cancelled_at and cancel_reason may change. A cancelled document can never change again.
- `cancel_invoice(p_id uuid, p_reason text)` — refuses if there are receipts or active credit notes.
- `refresh_invoice_status(p_id uuid)` — recomputes the received and credited amounts and the status. It is called by triggers on receipts (insert, update, delete) and on credit-note insert and cancel.
- **BEFORE INSERT/UPDATE trigger on receipts:** checks the invoice belongs to the user, is an INV that is not cancelled, and that there is no over-receipt.
- **BEFORE INSERT/UPDATE trigger on purchases:** recomputes all totals from the items.
- **Audit triggers** (security definer) on invoices, receipts and purchases write to audit_log.
- **Auto profile:** a trigger on auth.users creates the profile row, plus a backfill for existing users. The app also creates the row itself if it is missing.
- **Books:** `ensure_books()` (system + starter ledgers), internal helpers `acct`, `party_acct`, `voucher_write`, `voucher_remove`, `assert_books_open` (revoked from users), posting functions `post_invoice / post_receipt / post_purchase` called by SECURITY DEFINER triggers, the deferred balance check on voucher_lines, a trigger on accounts that protects system and party fields and system ledgers, and a trigger on profiles that renames the income ledger when the profession changes.
- **Functions for the browser:** `save_voucher(p jsonb) returns vouchers` (insert or edit a manual Receipt/Payment/Contra/Journal; `{id?, vtype, vdate, narration, lines:[{account_id, dr, cr}]}`), `delete_voucher(p_id)` (manual only), `rebuild_books() returns int` (refused while a lock date is set), `ledger_balances(p_from, p_to)` → account_id, name, grp, nature, opening, debit, credit, closing, `ledger_statement(p_account, p_from, p_to)` → vdate, vtype, vno, voucher_id, particulars, narration, debit, credit, balance (first row "Opening"), `day_book(p_from, p_to)` → voucher_id, vdate, vtype, vno, narration, source_table, source_id, amount, debits, credits.

---------------------------------------------------
## 9. SECURITY (do not skip)
---------------------------------------------------
- Row Level Security ON for all 11 tables.
- Policies `using (user_id = auth.uid()) with check (user_id = auth.uid())`. Exceptions:
  - invoices: no DELETE policy at all (statutory record)
  - audit_log: SELECT only
  - counters: no direct access; only through the function
  - vouchers and voucher_lines: SELECT only; every write goes through the posting triggers or `save_voucher` / `delete_voucher`
- Revoke everything from `anon` on all tables and functions. Grant only what is needed to `authenticated`.
- Every SECURITY DEFINER function has `set search_path = public` and refuses when auth.uid() is null.
- Check constraints on status, kind, doc_type, supply_type and the GSTIN pattern. They are added `NOT VALID` so old Day-4 rows never block the upgrade.
- The SQL is safe to run twice and on top of the Day-4 schema:
  - `create table if not exists`
  - `alter table add column if not exists`
  - `create or replace`
  - `drop policy if exists` and `drop trigger if exists`

  It never drops a table, row or user.
- Indexes:
  - invoices (user_id, doc_date)
  - purchases (user_id, bill_date)
  - receipts (user_id, receipt_date) and (invoice_id)
  - parties (user_id), services (user_id)
- The HTML escapes every piece of user text before showing it. Never put raw text into innerHTML.

---------------------------------------------------
## 10. HOW TO ANSWER
---------------------------------------------------
1. `supabase_setup.sql` in one code block.
2. `invoicebook.html` in one code block.
3. A 6-line checklist: create the project → run the SQL (twice is fine) → switch off public signup → add users with "Auto Confirm" → paste the URL and publishable (or anon) key into the HTML → open the HTML (an upgraded user's old documents are posted to the books automatically on first login).

Before answering, quietly verify:
- every table, column and function used in the HTML exists in the SQL with the same spelling
- RLS is on for all 11 tables
- the Trial Balance agrees and the Balance Sheet tallies after every kind of document, voucher, cancel and rebuild
- numbers and totals come from the database
- there is no alert, confirm or prompt
- no code is missing or shortened

If the answer is too long, stop at a clean point and write CONTINUE.
