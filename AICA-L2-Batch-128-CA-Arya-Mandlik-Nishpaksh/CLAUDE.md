# Claude Code instructions — Nishpaksh (Independence Confirmation Platform)

This repository is self-contained: everything a new Claude session needs is here. Read these
before doing anything, in this order:

1. `docs/HANDOVER.md` — where the project stands, hosting and IDs, how to run and test, how live
   changes are made, gotchas, and the owner's working rules. **Start here.**
2. `docs/DEVELOPMENT_PLAN.md` — the single source of truth for scope, business rules (R1–R36),
   data model, phases and tests.
3. `docs/design/README.md` — how to use the final designs, the design tokens and the screen index.
4. `docs/design/DESIGN_BRIEF.md` — intent behind each screen, roles, demo data.
5. `README.md` — the public-facing description: features, setup, environment variables, migrations,
   demo accounts, tests.

(`docs/ORIGINAL_CLAUDE.md` is the CLAUDE.md the project started with; its paths `DEVELOPMENT_PLAN.md`
and `design/` now live under `docs/`.)

## Rules

- The owner (Arya) is a Chartered Accountant, not a developer. Explain every step in plain language.
  Give click-by-click instructions for anything Arya must do in Microsoft Entra ID, Supabase, Vercel
  or GitHub.
- Work strictly phase by phase as in `docs/DEVELOPMENT_PLAN.md` §9. Do not start new work until Arya
  gives an explicit go-ahead. At the end of a phase: run all tests, update README.md, commit, and give
  Arya the phase checklist.
- Screens must match `docs/design/screens/*.dc.html` (layout, colours, type, copy). The shared
  stylesheet is already ported verbatim into `app/globals.css`; reuse it.
- Never commit secrets. Never print secret values. No Supabase service-role key is used anywhere.
- Do not skip or simplify an agreed feature without Arya's approval.
- Every database change is a new numbered file in `supabase/migrations/`; never edit an applied
  migration. Every write goes through a `SECURITY DEFINER` function that checks the caller
  (see `docs/HANDOVER.md` → Security pattern).
- Never merge a PR, change the live database, or delete data until Arya asks for it in words.
- Do not re-add a route-level `loading.tsx` (it broke clicks; see `docs/HANDOVER.md` → Gotchas).
- Test checklists use only the 12 sign-in-screen demo accounts and the 5 Microsoft 365 users.

Commands: `npm run dev` · `npm test` · `npm run lint` · `npm run typecheck` · `npm run test:e2e`.
