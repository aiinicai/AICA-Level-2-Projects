# MSME Compliance Hub

Web application for payables to micro and small (MSME) suppliers: Udyam-based vendor status, acceptance-based
due dates, alerts and action queue, Sec 16 interest from a dated rate master, disclosure reports
(MSME-1, Sec 22, Schedule III ageing, 43B(h), BRSR, Audit Committee pack), a help centre built from the
compliance reference and a chat assistant limited to the Hub through its own MCP server.
Design: `../MSME_Compliance_App_Design.html` (v1.0, signed off 29-Nov-2026).

## Structure
| Folder | What |
|---|---|
| `supabase/migrations/` | PostgreSQL schema, business rules, interest engine, reports, RLS, cron, help content |
| `supabase/seed.sql` | settings, reason codes, escalation matrix, RBI rate history (verify), compliance calendar |
| `supabase/functions/` | Edge Functions: `mcp` (MCP server, 13 read-only tools + 3 optional write tools), `chat` (assistant), `send-notifications` |
| `supabase/tests/` | end-to-end database tests on a throwaway PostgreSQL |
| `web/` | React + TypeScript app (16 screens, chat panel, mock mode) |
| `scripts/import_help.py` | reference .docx → help articles |
| `docs/` | `SETUP.md` (deploy on Supabase Free), `API_CONTRACT.md`, `FUNCTIONS.md` |

## Status (30-Nov-2026)
Built: phases 1–3 of the design (foundation, interest & reports, Hub Assistant).
Not built yet: phase 4 SAP OData sync agent and write-back (data is loaded by Excel upload until the ABAP services exist),
phase 5 TReDS (fields reserved).

Verified locally:
- 53 database checks pass, including the reference FAQ interest examples to the rupee (₹23,043 / ₹30,044 / ₹20,720),
  rate change on 7-Oct-2026, part payments, 45-day cap, 15-day default, objection rule, maker-checker, plant-level RLS,
  all 7 reports, and loading your real BUT0ID (5,281 rows) and Udyam batch (5,058 rows) files without errors.
- 22 Edge Function tests pass (MCP protocol, tool validation, chat loop with a scripted model, notifications).
- Web app builds with zero type errors; all 85 table/RPC calls in the app and functions match the database.

Not yet exercised: a live Supabase project, Microsoft sign-in, the Anthropic API, e-mail/Teams delivery, and clicking
through the UI in a browser against real data.

Start with `docs/SETUP.md`.
