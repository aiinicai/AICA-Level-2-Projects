# Drishti — a practice-management ERP for a chartered accountancy firm

**Drishti** (दृष्टि, "vision") is a working ERP built for a mid-size Indian CA
firm: client master, engagement register, delegation and scoring, an audit
methodology library, a document generator, and a configurable workflow engine
that runs the firm's own processes end to end.

It is in live use at R Harlalka & Co., Chartered Accountants, Kolkata. This
repository is a **sanitised copy** submitted as an AICA Level 2 project —
the application and the database schema, with all client data removed. See
[What is deliberately not here](#what-is-deliberately-not-here).

---

## The problem it solves

A CA firm's work is not projects. It is a few hundred clients multiplied by a
handful of recurring statutory obligations, each with a deadline set by law,
each passing through several pairs of hands. The firm had the usual answer:
a spreadsheet for the client list, a third-party tool for delegation, email
for everything else, and no single place that could answer "where is this
return sitting, and who is holding it up?"

Drishti answers that question. One client master, one task list, one score.

## What it does

| Module | What it is for |
| --- | --- |
| **Sampark** — clients | Client master with permanent codes, groups, identifiers (PAN / GSTIN / TAN / CIN), branch and partner mapping |
| **Kartavya** — engagements | Engagement register with financial-year-reset numbering; each engagement raises its own kickoff task |
| **Kartavya** — tasks | Delegation, due dates, and a computed MIS score. Zero is perfection; every miss digs below it. Nobody types a score |
| **Kartavya** — FMS | The process builder. Author a process, its ordered steps, who does each one, how long each should take, and the fields each step must capture |
| **Kartavya** — work | Raise a work request against a process for one client or a hundred; the job card walks itself through the steps |
| **Kartavya** — flow board | Where the work is stuck: bottleneck by step, workload by person, and the process grid |
| **Vidhi** — methodology | Audit checklist templates attached to engagements, with working-paper references and review sign-off |
| **Documents** | Merge-token document generation on the firm's letterhead, exported to Word, with a numbered register |
| **Admin** | Users, role-based access, the activity trail, and an in-app reminder and escalation engine |

## How it is built

The whole thing is deliberately small:

```
public/index.html     the entire frontend — one self-contained file
sql/*.sql             the entire backend — schema, rules, triggers, policies
```

- **Frontend**: plain HTML, CSS and JavaScript in a single file, talking to
  the database through `supabase-js` loaded from a CDN. No build step, no
  framework, no bundler, no `node_modules`. It deploys by copying one file.
- **Backend**: PostgreSQL on Supabase. The database is not a bucket the app
  writes to — it is where the rules live. Visibility is enforced by row-level
  security, numbering by triggers, workflow by stored functions.
- **Hosting**: Netlify, publishing `public/` only, deploying from `main`.
- **Files**: Supabase Storage, private buckets, short-lived signed links.

### The one design rule

**A rule that lives only in the browser is a suggestion, not a control.**

Every rule that matters is enforced in the database, where no screen, script
or API client can get around it. A task cannot be closed without a completion
note because a trigger refuses it. A user sees a client because a policy
grants it, not because the UI hid the others. Engagement codes are unique
because the sequence says so.

### Five schemas

| Schema | Holds |
| --- | --- |
| `adm` | identity, branches, roles, permissions, the activity trail, notifications |
| `app` | helper functions used by the security policies (`app.my_role()`, `app.can_see_client()`, …) |
| `spk` | Sampark: clients, groups, services, identifiers |
| `kvy` | Kartavya: engagements, tasks, proof of work |
| `vdh` | Vidhi: checklist templates, document templates, the generated-document register |
| `fms` | the workflow engine: processes, steps, fields, rules, job cards, job steps |

---

## Running it yourself

1. **Create a Supabase project.** Note the project URL and the publishable
   (anon) key from Settings → API.
2. **Expose the schemas.** Settings → API → Exposed schemas: add `adm`, `app`,
   `spk`, `kvy`, `vdh`, `fms`. The app cannot see anything until you do.
3. **Run the SQL in order.** Open the SQL Editor and run every file in `sql/`
   by number, lowest first. Each one is idempotent and ends with a verification
   query rather than a silent success. Run `90-sample-data.sql` last if you
   want something on screen.
4. **Point the app at your project.** In `public/index.html`, replace
   `YOUR-PROJECT-REF` and `YOUR-PUBLISHABLE-ANON-KEY` near the top of the
   script block.
5. **Create the first user** in Supabase Auth, then promote them in the
   `adm.users` table to `super_admin` — new sign-ups land as `pending` and can
   see nothing until an admin grants a role.
6. **Serve it.** Any static host, or just open the file. `netlify.toml` pins
   the publish directory to `public/`.

The `supabase/functions/create-user/` edge function is optional; it lets an
admin create logins from inside the app without the service key ever reaching
the browser.

---

## What is deliberately not here

This is a sanitised copy of a system that holds real client data. Removed:

- **The client master.** The live system holds over 1,200 clients with PANs,
  email addresses and phone numbers. A chartered accountant's client list is
  confidential under the ICAI Code of Ethics and is personal data under the
  DPDP Act, 2023. None of it is in this repository. `90-sample-data.sql`
  creates five invented clients instead.
- **The firm's audit methodology.** The Vidhi library — the firm's own
  checklists and document formats — is its work product. Two short sample
  checklists are provided so the engine can be seen working.
- **Live credentials.** The Supabase URL and key are placeholders.
- **One-off migration scripts** tied to the live data, and the internal
  project log.

The code, the schema, the security model and the engine are complete and
unmodified.

---

## Built with Claude

Drishti was written by a chartered accountant, not a software engineer. It was
built in conversation with Claude (Anthropic) acting as the engineer — design
argued out in plain English, code written and reviewed in the open, every
database script explained before it was run.

[HOW-IT-WAS-BUILT.md](HOW-IT-WAS-BUILT.md) describes that working method and
what it taught us about where AI-assisted development actually earns its keep.

---

*CA Rajev Harlalka · R Harlalka & Co., Chartered Accountants · Kolkata*
