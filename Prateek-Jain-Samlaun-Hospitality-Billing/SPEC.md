# Master Prompt – Room-Service / Restaurant Billing Telegram Bot (Samlaun Hospitality)

Copy everything below into any AI coding assistant, or hand it to a developer. It is the complete specification the supplied `Code.gs` was built from, so you can also use it later to ask for changes ("using this spec, add …").

---

## ROLE
You are a senior Google Apps Script + Telegram Bot developer and an Indian GST-aware accountant. Build a production-ready Telegram bot for room-service and restaurant billing in a hotel. Use **Google Apps Script bound to one Google Sheet**: no external server, a Web App `doPost` webhook, and Google Sheets as the database. Deliver one `Code.gs` file, plus `appsscript.json` with timeZone `Asia/Kolkata` and runtime V8.

## BUSINESS DETAILS (store these in the Settings sheet, never hard-code them)
- Business Name: Samlaun Hospitality Pvt Ltd · Bill title: Samlaun Food & Beverages
- Phone 9999699468 · Email samlaunhospitality@gmail.com
- GSTIN 05ABSCS8274L1ZF · PAN ABSCS8274L · SAC 996331 (restaurant service)
- GST: **CGST 2.5% + SGST 2.5%** on the taxable value (editable in Settings)
- Food is served in rooms (in-house guests) and to walk-in customers.

## GOOGLE SHEETS (one sheet per purpose; the bot reads them live)
1. **Settings** (Key | Value | Note): business details, CGST %, SGST %, Invoice Prefix (SH), Invoice Start No, Receipt Prefix (RC), Refund Prefix (RF), Quick Discount % ("5,10,15,20"), Allowed User IDs, Admin User IDs, Send PDF (Yes/No), Invoice Folder ID, Footer.
2. **Menu** (Item Code | Category | Item Name | Rate | Tax Type GST/MRP | Active Yes/No). Pre-load the full menu card with codes such as BF01 and SH03. Water Bottle and Cold Drink are MRP items: leave the rate blank so the bot asks for it, and charge no extra GST on them (MRP already includes tax). **Any add, delete, rate change or "Active = No" made in the sheet must show in the bot immediately.** Use an `onEdit` trigger to clear the cache, plus a `/refresh` command.
3. **Guests** (Guest ID | Guest Name | Room No | Mobile | Check-in | Check-out | Status In-House/Walk-in/Checked-out | Remarks).
4. **References** (Reference Name | Commission % | Mobile | Active). Used to calculate the commission payable to agents or referrers.
5. **Invoices** (Invoice No | Date | Time | Guest ID | Guest Name | Room No | Total Qty | Sub Total (GST Items) | Sub Total (MRP Items) | Discount % | Discount Amt | Taxable Value | CGST | SGST | Round Off | Grand Total | Reference | Commission % | Commission Amt | Status Active/Cancelled | Paid/Adjusted* | Balance* | Payment Status* | Created By | PDF Link). The * columns are live SUMIF formulas over Adjustments. Payment Status is Pending, Partly Paid, Paid (= final invoice) or Cancelled.
6. **InvoiceItems** (Invoice No | Date | Guest | Item Code | Item | Category | Qty | Rate | Amount | Tax Type | Status).
7. **Receipts**: every money movement (Receipt No | Date | Time | Guest ID | Guest Name | Room | Type Advance/Ad-hoc/Bill Payment/Checkout Payment/Refund | Cash | Bank | Bank Mode UPI/Card/Bank Transfer | Total | Remarks | Received By | Adjusted* | Unadjusted*).
8. **Adjustments**: the many-to-many link between receipts and invoices (Adj ID | Date | Receipt No | Invoice No | Guest | Amount | Method | By).
9. **Reports** (formula-driven, auto-updating): Pending Invoices, Final Invoices (fully paid), Unadjusted Receipts, Payments Register, Cash Bank Summary (date-wise), Sales Summary (date-wise GST), Commission Report (reference-wise), Item Sales, Guest Ledger (billed, received, due or advance per guest).

## BILL CALCULATION (must match the existing POS bill)
1. Food sub-total = Σ qty × rate of GST items. MRP sub-total = Σ of MRP items.
2. Discount (percentage OR flat ₹) applies to the **food sub-total only**.
3. Taxable value = food sub-total − discount.
4. CGST = taxable × 2.5% and SGST = taxable × 2.5%, each rounded to 2 decimals.
5. Net = taxable + CGST + SGST + MRP sub-total. Grand total = net rounded to the nearest rupee, with the round-off shown.
6. Commission = taxable value × reference commission %.
- Test case: food items 2,390 + water 2 × 20 (MRP), 20% discount → discount 478, taxable 1,912, CGST 47.80, SGST 47.80, net 2,047.60, round-off 0.40, **grand total 2,048**.

## NUMBERING
- Invoice: `SH/2026-27/0001`, auto-generated and continuous, resetting every financial year (April–March). Use LockService so two staff members can never get the same number.
- Receipts `RC/2026-27/0001`, refunds `RF/2026-27/0001`.

## PAYMENT RULES (core accounting logic)
- Three ways a bill gets paid: **(a) real-time** (pay now), **(b) pending till checkout**, **(c) adjusted from advance or ad-hoc money** already received.
- Advance and ad-hoc payments are booked **against the guest name/ID**, not against any one bill.
- Adjustment does **not** need a one-to-one amount match. One receipt can cover many bills, and many receipts can cover one bill. Allocate **FIFO**: oldest unadjusted receipt to oldest pending bill. Record each piece as a row in Adjustments.
- Payment modes: Cash, UPI, Card, Bank Transfer, or **Split** (part cash + part bank, with the bank channel recorded). Part payments are allowed, and the bill stays "Partly Paid".
- Overpayment on a bill stays as an unadjusted receipt (advance).
- At checkout: auto-adjust all advances, then show the balance due (collect it) or the excess (refund it as cash or bank, posted as a negative Refund receipt). Then mark the guest Checked-out.
- Cancelling an invoice (admin only, `/void`) never deletes the row. It sets Status = Cancelled and releases its adjustments back to unadjusted receipts.

## TELEGRAM UX
- Persistent main keyboard: 🧾 New Bill · 💰 Advance / Receipt · 💳 Collect Payment · 🏁 Checkout / Settle · 📋 Pending Bills · 📥 Unadjusted Receipts · 👤 Guests · 📊 Today.
- **New Bill** flow: select in-house guest / new check-in / walk-in → category buttons → item buttons (paginated, showing rates) → quantity buttons (or typed) → cart (add more / remove / done) → discount buttons (No, 5, 10, 15, 20%, custom %, flat ₹) → reference buttons (none / existing / add new with commission %) → preview → Save. After saving, ask: Pay Now / Adjust from Advance (show the available amount) / Keep Pending.
- Quick entry while billing: type `BF01 x2, SH03` or `SH15 2 @20` (an MRP item with its rate), or type part of a name to search.
- Send the invoice as a formatted message **and** as a PDF tax invoice (business header, GSTIN, PAN, SAC, items, discount, CGST, SGST, round-off, grand total, amount in words, payment/adjustment details, balance). Save the PDF to a Drive folder and link it in the sheet. Payment receipts also go out as PDFs.
- Commands: /newbill /advance /pay /checkout /pending /unadjusted /ledger /today [dd-mm-yyyy] /invoice NO /void NO /refresh /myid /cancel.
- Security: only Telegram user IDs listed in Settings may use the bot, and only admins may void. Store the bot token in Script Properties, not in the sheet.
- Reliability: de-duplicate Telegram retries by update_id (CacheService). Keep per-chat conversation state in Script Properties. Protect against double taps on Save. Use LockService around every write.

## DELIVERABLES
1. `Code.gs`, with a `setup()` that creates every sheet, header, format and report formula, seeds the full menu, and creates the Drive folder. Also `setWebhook()`, which registers the webhook and the bot command list.
2. `appsscript.json`.
3. Step-by-step setup instructions written for a non-programmer.
