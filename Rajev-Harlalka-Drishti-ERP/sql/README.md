# Database scripts

Run these in the Supabase SQL Editor **in numerical order, lowest first**.
Every script is additive and safe to re-run, and every one ends with a
verification query that returns real numbers — a script that reports
"Success. No rows returned" cannot be distinguished from one that never ran.

If the SQL Editor offers a row-level-security warning, choose **Run without
RLS**: the policies are created by the scripts themselves.

| # | Script | What it builds |
| --- | --- | --- |
| 01 | `phase0-identity` | `adm` schema: users, roles, branches, the `app.*` helper functions every policy depends on |
| 02 | `sampark-client-master` | `spk`: clients, groups, services, identifiers, permanent client codes |
| 03 | `kartavya-engagements-vidhi` | `kvy` engagements and the `vdh` checklist tables |
| 04 | `engagement-code-fix` | financial-year-reset engagement numbering |
| 05 | `kartavya-tasks-mis` | tasks, the delegation guard, and the computed MIS |
| 06 | `docs-engine-library` | document templates, the generated-document register, the link library |
| 08 | `fix-acceptance-numbering` | numbering correction for acceptance documents |
| 12 | `engagement-task-link` | every engagement raises its own kickoff task |
| 15 | `docs-letterhead-register` | firm profile and the numbered document register |
| 18 | `fms-engine` | the workflow engine: processes, steps, fields, rules, job cards |
| 19 | `fms-runner` | `instantiate_job`, `advance_step`, doer resolution |
| 20 | `fms-timing` | the clock starts at the raising instant; per-step deadlines from turnaround |
| 21 | `pc-client-identifiers` | lets the process coordinator add a client mid-flow |
| 22 | `activity-and-permissions` | the activity trail and role-based menu permissions |
| 23 | `fms-file-storage` | private storage bucket and path-level visibility for step files |
| 24 | `reminders-escalation` | the reminder engine (escalation is a rule aimed at someone else) |
| 25 | `task-proof` | a task cannot be closed without a completion note |
| 90 | `sample-data` | **optional** — five invented clients, two checklists, one process |

## Gaps in the numbering

Numbers 07, 09, 10, 11, 13, 14, 16 and 17 are not in this copy. They are the
live client data, the firm's own audit-checklist library, and one-off
migrations tied to records that exist only in the firm's database. Nothing
structural depends on them.
