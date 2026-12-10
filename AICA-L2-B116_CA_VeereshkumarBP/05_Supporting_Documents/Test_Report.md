# Test report — SHYV Pro Books v3.0 (originally InvoiceBook Pro v2.1)

**Date:** 10 December 2026
**Environment (v3.0 — includes PWA, login options, live sync, advanced books, users and roles, client books and two-factor login):** PostgreSQL 16 with a Supabase-like `auth` schema, `anon` / `authenticated` roles and `auth.uid()`; the real `shyvprobooks.html` driven in headless Chromium.
**Data:** dummy only (Demo & Associates, Chartered Accountants; fictitious clients and GSTINs).

## Database tests

| # | Scenario | Expected | Result |
|---|---|---|---|
| D1 | Run `supabase_setup.sql` on an empty project, then again | No errors, nothing dropped | Pass |
| D2 | Run again on a project with documents | No errors, data intact | Pass |
| D3 | Upgrade a Day-4 style schema with an existing invoice INV/26-27/0001 | Old invoice posted on first login; next invoice INV/26-27/0002 | Pass |
| D4 | Invoice before My Business is filled | Refused | Pass |
| D5 | Browser sends `doc_no = 'HACK/1'` and `total = 1` | Replaced by DCA/26-27/0001 and ₹66,326 | Pass |
| D6 | Two lines, 5% discount, ₹600 reimbursement, intra-state | Taxable 55,699.97; CGST = SGST 5,013.00; round-off 0.03; total 66,326; TDS 5,570.00 | Pass |
| D7 | Inter-state invoice | IGST only | Pass |
| D8 | RCM invoice | Tax shown, not added to total | Pass |
| D9 | Receipt more than balance | Refused | Pass |
| D10 | Part receipt, then full receipt | Part-paid → Paid | Pass |
| D11 | Credit note | CN/26-27/0001; party and place of supply copied; invoice Part-paid | Pass |
| D12 | Cancel invoice with receipts | Refused | Pass |
| D13 | Direct update / delete of an invoice, insert into vouchers, read counters | Permission denied | Pass |
| D14 | Purchases: ITC, RCM inter-state, capital goods with TDS | Correct totals and postings | Pass |
| D15 | Unbalanced journal; Contra with a non-bank ledger | Refused | Pass |
| D16 | Sum of all closing balances (FY 2025-26 and 2026-27) | Zero | Pass |
| D17 | Period lock: receipt dated inside locked period; rebuild under lock | Refused with the lock message | Pass |
| D18 | Rebuild books | Same voucher numbers; trial balance still agrees | Pass |
| D19 | Profession changed to doctor | Income ledger renamed to Medical Fees | Pass |
| D20 | Delete system ledger; change group of a party ledger | Refused | Pass |
| D21 | Second user | Sees 0 invoices, 0 vouchers | Pass |
| D22 | Anonymous role reads invoices | Permission denied | Pass |

## Browser tests

| # | Scenario | Result |
|---|---|---|
| B1 | Setup-needed card when URL / key are placeholders | Pass |
| B2 | Wrong password shows "Wrong email or password" | Pass |
| B3 | New user taken to My Business first | Pass |
| B4 | Starter services loaded once (8 for CA) | Pass |
| B5 | Invoice preview equals database figures | Pass |
| B6 | Receipt dialog defaults to balance less TDS; Cash picks the Cash ledger | Pass |
| B7 | Cancel needs a reason | Pass |
| B8 | Duplicate bill question | Pass |
| B9 | Journal: new line pre-filled with the difference; "Balanced ✓" | Pass |
| B10 | Trial balance agrees; Balance Sheet tallies (non-corporate and Schedule III, ₹ and ₹ '000) | Pass |
| B11 | All six reports load; CSV downloads; JSON backup | Pass |
| B12 | Dark mode, phone width (390 px) | Pass |
| B13 | No `alert`, `confirm` or `prompt`; no script errors | Pass |

## Installable app (PWA) tests — served over http://localhost

| # | Scenario | Result |
|---|---|---|
| P1 | Manifest parsed by Chromium | Pass — no manifest errors |
| P2 | Installability check (Page.getInstallabilityErrors) | Pass — none |
| P3 | Service worker registers and controls the page | Pass — activated, controlling |
| P4 | Cache holds only app files (HTML, manifest, icons, library) | Pass — no API or data responses cached |
| P5 | Shortcut link `#records` opens Records | Pass |
| P6 | Start while offline | Pass — page opens, shows "Could not load your books" with Try again |
| P7 | Opened by double-click (file://) | Pass — no PWA steps run; app works as before |
| P8 | Full regression of billing, books and reports after the change | Pass — trial balance agrees, Balance Sheet tallies |

## Login and live sync tests

| # | Scenario | Result |
|---|---|---|
| L1 | Login page shows Password and Email code tabs (Mobile code hidden while switched off) | Pass |
| L2 | Email code to an unregistered email | Pass — "This email is not registered. Ask the administrator to add you." |
| L3 | Email code: wrong code, then correct code | Pass — "Wrong or expired code"; then logged in |
| L4 | Resend timer | Pass — enabled after 60 seconds |
| L5 | Mobile code switched on: invalid number, +91 10-digit number, code | Pass — validation message; request sent as +91 number over SMS; logged in |
| L6 | Live sync subscription | Pass — 12 tables, each filtered by the chosen books' id; Live badge on |
| L7 | Invoice saved on a phone while the laptop is on Records | Pass — laptop refreshed with "Updated from another device" and showed the new invoice |
| L8 | Remote change while a form is being filled | Pass — form not disturbed |
| L9 | SQL adds tables to `supabase_realtime` once; re-run safe | Pass |
| L10 | Full regression of billing, books and reports | Pass — trial balance agrees, Balance Sheet tallies |

Note: the Android APK is generated with PWABuilder from the hosted address, so it is tested on a phone after hosting (steps 4 and 5 of the Android guide).

## Advanced books tests (v3.0)

| # | Scenario | Result |
|---|---|---|
| A1 | Close FY 2025-26 (profit to capital, drawings transferred) | Pass — closing voucher CLS/26-27/0001 dated 01-04-2026; FY 2025-26 P&L still shows its profit; FY 2026-27 opening trial balance agrees; Balance Sheet tallies |
| A2 | Close the same year again; unlock a closed year; delete the closing voucher | Pass — all three refused with clear messages |
| A3 | Partner split 60:40 | Pass — profit ₹38,000 credited ₹22,800 and ₹15,200 |
| A4 | Reopen with reason; lock history | Pass — reason compulsory; history shows auto-lock and reopen rows |
| A5 | Module locks: sales locked, purchases open | Pass — sales refused with "… locked up to DD-MM-YYYY", purchase allowed; direct update of lock columns ignored |
| A6 | Comparison: 2 FYs, 4 months, quarters, 2 custom ranges (P&L, BS, TB) | Pass — change and % columns; "✓ Balance Sheet tallies for every period"; CSV downloaded |
| A7 | Cash flow statement | Pass — "✓ Closing cash agrees with the Balance Sheet" |
| A8 | Ratios and budget vs actual | Pass — 11 ratios for two years; budget saved; Rent variance shown as Favourable |
| A9 | Bank reconciliation | Pass — cleared entry drops out; uncleared cheques and deposits listed; worked-out bank balance and difference shown |
| A10 | Fixed assets | Pass — asset added; IT block 40% with half rate for an asset used less than 180 days; book depreciation journal posted once on 31 March, duplicate warned |

## Users, client books and two-factor tests (v3.0)

| # | Scenario | Result |
|---|---|---|
| U1 | New project: first login gets the main books; a second login gets nothing | Pass |
| U2 | Owner creates client books "Sunrise Traders Pvt Ltd" and switches with the dropdown | Pass — own invoice series ST/26-27/0001; live sync follows the chosen books |
| U3 | Add clerk@example.com as Billing clerk; change purchases right to View | Pass — matrix shows E / V / –; "customised" tag |
| U4 | Clerk logs in | Pass — menu only Dashboard, New Invoice, Records, Reports, Parties & Services, Settings; no edit buttons on purchases |
| U5 | Clerk calls the database directly for purchases, vouchers and new books | Pass — refused by Row Level Security and the functions |
| U6 | Auditor role | Pass — can read; any insert or update refused; cannot change My Business |
| U7 | Add an unknown email; remove the last owner | Pass — both refused with clear messages |
| U8 | Turn on 2FA: wrong code, then correct code | Pass — "Wrong or expired code"; then "Two-factor login is on" |
| U9 | Owner requires 2FA for the books (needs own 2FA) | Pass — clerk without 2FA sees only Security with a note; after setting up 2FA, the clerk sees the dashboard |
| U10 | Login with 2FA: wrong code, then correct code | Pass — data shown only after the correct code |
| U11 | Owner with 2FA but session not yet verified | Pass — database returns no rows until the code is entered |
| U12 | Full regression (billing, books, reports, email and mobile code, live sync) on the renamed build | Pass |

## Defects found and fixed

1. `%` in a RAISE message stopped the SQL file — reworded.
2. Variable `r` clashed with a table alias in the rebuild function — renamed.
3. Items table redrawn during blur when a service was picked — now fills the row in place.
4. Reports used a helper before definition — first report now loads.
5. Phone menu squeezed to zero width — menu moves to its own row.
6. CSV numbers carried Indian digit grouping — CSVs now carry plain numbers.
7. After closing a year the lock shown on screen was the old one until reload — the profile is now reloaded.
8. New screens were added after the page's closing tag, so the app could start before they loaded — start-up code now runs last.
9. With the books dropdown added, the top menu was cut off on laptop screens and the page was wider than a phone screen — the menu now moves to its own row and the two-column cards shrink correctly.
