# Design notes: how the design document was applied

The design document (`docs/Capstone Design Document.docx`) was written in stages. Section 7, the addendum and the Section 10 build prompt override earlier sections. The build prompt calls itself the master list. Where sections disagree, the app follows the table below, so that every behaviour has only one meaning.

## Conflicts in the design document and how they were resolved

| # | Topic | Earlier text | Later text | What the app does |
|---|---|---|---|---|
| 1 | Email mode | §2: Preview **and** SMTP modes | §7, §10: preview only | **Preview only.** `email_service.deliver()` is ready for an SMTP branch in stage 2 |
| 2 | Login | §2: no login | §7, §10: Login button, no password | **Login button.** Pages send you to Home until you click Login |
| 3 | Duplicate DO | §5: warn, tick a box to rebook | §7, §10: block, no override | **Blocked.** The error names the existing booking reference |
| 4 | DO storage | §4: `bookings.do_number`, `email_status`, `email_error` | Addendum, §10: `booking_dos` table | **§10 schema.** `booking_dos` (unique `do_number`) holds `email_status` and `email_file`. There is no `email_error` column |
| 5 | Route stop order | Addendum: delivery cities "in the order entered" | §10: in increasing distance from the warehouse | **Increasing distance**, ties sorted by city name |
| 6 | Same-route warning | Addendum: warn if delivery **cities** differ | §10: warn if DOs are in more than one **corridor** | **Corridor rule.** Different cities in one corridor (for example Sohar and Dubai) give no warning |
| 7 | Adding suggested DOs | Addendum: user "ticks" DOs | §10: an Add button on each DO | **Add buttons** |
| 8 | Email copy to logistics head | §3: copy logistics head if configured | §10: each email goes only to that DO's salesperson | **No copy.** Each email goes to one salesperson only |
| 9 | Resend failed email | §3: history allows resending a failed email | §10: not mentioned | **Kept.** A *Retry failed emails* button appears in History only when a DO's email status is *Failed* |
| 10 | Test case 1 reference | §8 TC1: first booking shows `TB-0001` | §10: TB-0001 and TB-0002 come from the existing-bookings file | **First new booking is `TB-0003`** |
| 11 | Test case 8 | §8 TC8: "three rows" after three bookings | Mock history adds two bookings | **History shows the new bookings plus TB-0002 and TB-0001**, newest first |
| 12 | Test count on slide 8 | §11: "the eight test cases" | §10: the full test list | **The slide should report the automated pytest results** (all tests passing) |

## Changes requested after the first build

- **Design document prepared for public release.** The header line of the copy in `docs/` reads "Prepared by: Piyush Agarwal", so it no longer names any employer. The fictitious customer on DO-2026-0002 is now *Blue Wadi Water Works*, in the document and in the mock data. Nothing else in the document has changed.
- **50 sample DOs instead of 20.** The extra DOs are `DO-2026-0021` to `DO-2026-0050`, with invoices up to `INV-26-1150`. The first 20 rows are unchanged, and every rule in §10 still holds.
- **Fresh start on every launch.** Each start (`python app.py` or `Start App.bat`) deletes the database and the preview emails, then reloads the mock data. Closing the app therefore clears all booking history. To turn this off, set `TBN_RESET_ON_START=0`.
- **Booking date is shown.** The date and time each booking was made (`created_at`) appear as *Booked on* in Bookings History, as *Booking date* on the confirmation page, and as a *Booking date* row in each email.

## Other decisions made where the document was silent

- **Lookup functions take a database connection.** The document names `get_delivery_order(do_number)` and `get_open_dos_for_corridor(warehouse)`. Both also take a `conn` as their first argument, so tests can run on a temporary database. The names and the return shape match the document.
- **DO numbers are trimmed and upper-cased.** For example, ` do-2026-0001 ` finds `DO-2026-0001`.
- **A warehouse is needed before adding DOs.** The warehouse decides the suggestion list and the route, so the app asks for it first.
- **Driver phone takes no spaces.** It must be 8 to 15 digits with an optional leading `+`, exactly as the rule says. A number such as `+968 9123 4567` is rejected, and the message says so.
- **Truck number format.** 3 to 15 characters. Letters, digits, spaces and hyphens are allowed, but it must start and end with a letter or digit.
- **Date display.** Dates are stored as `YYYY-MM-DD` and shown as `02 Dec 2026` in pages, subjects and emails. This avoids any confusion between day and month.
- **Route link when the warehouse city is also a delivery city.** The build prompt says: home city first, then *each* distinct delivery city. So a Sohar Warehouse booking with a Sohar DO gives `Sohar, Oman / Sohar, Oman / ...`. Google Maps treats the repeat as a zero-distance stop.
- **Country suffix.** Dubai and Abu Dhabi get `, UAE`. Every other city gets `, Oman` (see `config.CITY_COUNTRY`).
- **Existing mock bookings.** These are loaded with the arrival dates in the CSV file. The "not earlier than today" rule is skipped for this history. The DO-exists and one-booking-per-DO rules still apply.
- **Restarting the app.** The mock data loads only into empty tables, so a restart never duplicates rows or wipes demo bookings.
- **Atomic save.** The booking and all its DO rows are saved in one transaction. The emails are created after the save is committed. If one email fails, it is marked *Failed* and can be retried. The booking stays saved.

## Capstone presentation outline (from §11, updated)

| Slide | Title | Content |
|---|---|---|
| 1 | Title | Truck Booking Notifier, ICAI Level 2 AI training capstone, name and date |
| 2 | The problem | Salespeople learn of truck bookings late, so customers are not ready for the arrival |
| 3 | The objective | Logistics enters a booking once, and the right salesperson for each DO is told at once |
| 4 | How it works | Choose warehouse → suggested DOs → add DOs → transport details → save → one email per DO |
| 5 | Design decisions | DO lookup in one module (the SAP swap point); one booking per DO; preview email; Login button; corridor suggestions; link-only route |
| 6 | Live demo | Screenshots: booking page with suggestions, confirmation, an email preview, history, the mixed-corridor warning |
| 7 | How AI was used | Design and prompt written with Claude; code built with Claude Code; tests generated and run; rules and wording reviewed by a person |
| 8 | Testing | Automated pytest suite: number of tests and all passing, listing the scenarios covered |
| 9 | Stage 2 roadmap | SAP, real login, real email, Maps API route, load capacity, amendments, arrival confirmation, delay alerts. Benefit figures only once measured in a pilot |
| 10 | Learnings and closing | What worked, the limits of stage 1, the path to a production tool |

Take the screenshots from the running app by following the README demo walkthrough.
