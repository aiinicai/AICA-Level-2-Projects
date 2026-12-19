# Claude Code instructions — Nishpaksh (Independence Confirmation Platform)

Read these before doing anything, in this order:
1. `DEVELOPMENT_PLAN.md` — the single source of truth for scope, business rules (R1–R36), data model, phases and tests.
2. `design/README.md` — how to use the final designs, the design tokens and the screen index.
3. `design/DESIGN_BRIEF.md` — intent behind each screen, roles, demo data.

Rules:
- The owner (Arya) is a Chartered Accountant, not a developer. Explain every step in plain language. Give click-by-click instructions for anything Arya must do in Microsoft Entra ID, Supabase, Vercel or GitHub.
- Work strictly phase by phase as in DEVELOPMENT_PLAN.md §9. At the end of each phase: run all tests, update README.md, commit, and give Arya the phase checklist. Do not start the next phase until Arya confirms.
- Screens must match `design/screens/*.dc.html` exactly (layout, colours, type, copy). Extract shared tokens and components once.
- Never commit secrets. Never print secret values.
- Do not skip or simplify an agreed feature without Arya's approval.
