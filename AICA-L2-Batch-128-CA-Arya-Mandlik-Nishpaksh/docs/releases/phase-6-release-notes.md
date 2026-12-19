# Phase 6 release notes: hardening

PR #5 · branch claude/project-thread-rgumzw · no database migration.

## Fixed after running the demo script end to end
- Clicks that sometimes did nothing, or a decision button stuck on "pending": the page-wide loading screen caused it and is removed. Links now show a thin blue bar while the next page loads.
- A fresh demo seed created a second, duplicate conflict for Aditya (live data was not affected).
- A conflict that was already decided still showed an active approve form.
- The hint under the affirmation box did not change after ticking it.
- Partners had no prompt when a prospect needed their declaration: the dashboard now shows a banner with **Declare now**.
- "1 Microsoft 365 accounts" now reads "1 account".

## New
- Working search box at the top: clients, engagements, prospects, and people (Admin only). Staff see only their own engagements and go to the Audit Workspace.
- "Page not found" screens with a button back to your start page.
- Seven automatic end-to-end journeys (Playwright): engagement controls, staff conflict → partner approval → workspace access, holdings Excel upload, prospect flow, new joiner from Microsoft 365, search, and evidence downloads. They run against a local copy of the database and a stand-in for Microsoft, so they never touch the live app or send real email.

## Removed (Phase 8 dropped)
Rotation Report menu item, "Coming later" cards, Import CAS button, the bell icon, and the placeholder pages behind them.

## Tidied
Remaining text links are buttons.

## README
Rewritten: purpose, regulatory mapping with sources (two references for Arya to check), features by role, architecture, setup, environment variables, free-tier cautions, possible extensions, disclaimer.

## Checks
312 unit and database tests pass; 7 of 7 end-to-end journeys pass; TypeScript and ESLint clean; gitleaks finds no secrets in any of the 36 commits; disclaimer present on the sign-in page, footer, PDFs and README.
