# RMA MIS – Practice Management for a CA Firm

**Live app:** https://demo.mardiaglobal.com  
**Demo video:** https://youtu.be/NZC6JRIYP3g  
**Built by:** CA Dhruv Mardia, Rajeev Mardia & Associates, Chartered Accountants, Surat  
**Submitted as:** ICAI AICA Level 2 capstone project (December 2026)

> **Note for reviewers:** in this public copy, staff names in the code, seed data and deck are replaced with fictional names, the demo password is removed, and no real client data is included.

RMA MIS is the firm's own management information system. It creates statutory compliance work automatically, routes it to the right team, tracks time against standard hours, scores staff performance fairly and shows partners the profitability of every fixed-fee assignment.

---

## 1. The problem

A CA firm with about 25 people runs hundreds of recurring deadlines a month (GST, TDS, Income Tax, ROC, audit). Before RMA MIS:

- Monthly work was assigned by memory, WhatsApp and Excel, so items slipped close to due dates.
- Nobody knew who had spare capacity, so a few people were overloaded.
- Time spent per client was unknown, so fixed fees could not be tested for profitability.
- Performance reviews relied on impression rather than data.

## 2. What it does (modules)

| Module | What it gives the firm |
|---|---|
| **Compliance engine** | On the 1st of each month, creates every statutory task from due-date rules and sets the internal deadline one day before the statutory date (e.g. October GSTR-1 due 11 Nov → task created 1 Nov, internal deadline 10 Nov). |
| **Team allocation** | Tasks land with a team (GST, TDS, Income Tax, Audit…). The team head allocates, with the system suggesting the least-loaded suitable member. |
| **My Day (staff home)** | Today's and overdue tasks, a day plan built from standard times, one-tap Start, hours logged today and check-in. |
| **Timer & timesheet** | Floating timer per task, daily timesheet and approval by the team head. |
| **Standard times & client size** | Pre-agreed hours per task type; client size from previous-year turnover (< ₹5 Cr Small, ₹5–15 Cr Medium, > ₹15 Cr Big) scales the estimate (0.75 / 1.0 / 1.5). |
| **Masters** | Task Master, Employee Master and Client Master, with Excel import. Partner-only edit. |
| **Attendance & leave** | Check-in, leave requests and approvals. |
| **Balanced scorecard** | On-time %, hours vs benchmark, idle time, rework and head rating combined into one score. |
| **Profitability** | Fixed fee per assignment vs cost of hours logged, by client and service. |
| **Activity monitoring** | A Windows agent reports active/idle time and the app or website in front (metadata only). |
| **Partner cockpit** | KPIs, charts and a due-date radar for the whole firm. |
| **Notifications** | In-app alerts with a pluggable outbox, ready for a WhatsApp provider in phase 2. |

**Who sees what:** partners see everything, team heads see their own team, staff see their own work.

## 3. Architecture

```
 Browser / phone (mobile-friendly web app)
        │
        ▼
 RMA MIS web app ── TanStack Start + React + TypeScript + Tailwind (shadcn/ui)
        │                built and hosted on Lovable, custom domain demo.mardiaglobal.com
        ▼
 Lovable Cloud (Supabase) ── PostgreSQL with row-level security, Auth,
        ▲                     scheduled compliance engine, notification outbox
        │
 Windows activity agent (Python) ── POST /api/agent/ingest with a per-device key
```

- **Security:** row-level security on every table; clients visible only to partners, heads or staff with a task for that client; fees visible to partners and heads only; self sign-up disabled (accounts are created from the Employee Master).
- **Privacy:** the agent records only active/idle status and app or website names. No screenshots, keystrokes, webcam, microphone or email content. Staff sign a monitoring policy before it is switched on (DPDP Act 2023).

## 4. How AI was used

The product blueprint was worked out with Claude through structured multiple-choice questions. Claude then wrote the build specifications, drove the Lovable AI agent to generate the app, seeded and checked data through SQL, wrote the Windows agent and prepared the capstone deck. Every screen and rule was reviewed and approved by the author before it shipped.

## 5. Repository layout

| Folder | Contents |
|---|---|
| `src/`, `drizzle/`, `supabase/` | Web app source and database migrations (built with Lovable) |
| `agent/` | Windows activity agent prototype (`rma_agent.py`) and setup guide |
| `data/` | Excel master for task standard times (team-agreed version included) |
| `deck/` | Capstone presentation source (16 slides) |
| `ui/` | Colour palette and font studies used to lock the UI |

## 6. Roadmap

- WhatsApp morning task list (9–10 AM) and evening done / not-done replies.
- Packaged Windows agent installed as a service, with heartbeat alerts.
- Document management module.
- Migration from Lovable Cloud to the firm's own office server.

---
© Rajeev Mardia & Associates. Internal practice software; not licensed for reuse.

## Working on the code

This project was built with [Lovable](https://lovable.dev). The working copy lives in the author's private repository, which syncs two-way with Lovable.

Run locally: `bun install` then `bun run dev` (needs your own Supabase project; set `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` in a `.env` file). Tests: `bun run test`.
