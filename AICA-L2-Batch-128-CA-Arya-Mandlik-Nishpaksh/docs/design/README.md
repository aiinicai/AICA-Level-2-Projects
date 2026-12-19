# Design handover — Nishpaksh (final, frozen)

These are the **final approved designs** from Claude Design (canvas "Nishpaksh – Independence Platform Prototype", 55 artboards, frozen 13 Dec 2026). Build every screen to match them exactly.

## How to use these files (for Claude Code)

- Each `screens/*.dc.html` file is the full HTML/CSS source of one screen state. Treat it as the **visual specification**: copy layout, spacing, colours, type sizes, copy text and component structure from it.
- They are not app code. Do not import them or ship them. Rebuild each screen as Next.js + Tailwind/shadcn components that reproduce them.
- The only template logic inside them is the sidebar collapse toggle (`{{ toggleSidebar }}`, `<sc-if value="{{ expanded }}">`). Ignore that syntax; implement the toggle in React.
- Every screen shares the same stylesheet in its `<helmet><style>` block (top bar, sidebar, cards, buttons, status chips, tables, stepper). Extract it once into the design tokens and shared components below. Do not restyle per screen.
- Demo data in the screens (people, clients, engagements, numbers) is the seed data; see `DESIGN_BRIEF.md` section 6.
- `DESIGN_BRIEF.md` explains intent, roles and states. Where a screen file and the brief differ on a visual detail, **the screen file wins**. On business rules, `../DEVELOPMENT_PLAN.md` wins.

## Design tokens (extracted from the screens)

**Fonts** (Google Fonts): Inter 400/500/600/700 for body and UI; Space Grotesk 500/600/700 for h1–h3, brand name and big numbers (letter-spacing -0.01em); monospace `ui-monospace, SFMono-Regular, Menlo` for ISINs, IDs and hashes.

**Type scale:** body 14/20; small 12/16; h1 28/36 600 navy; h2 18/26 600; h3 15/22 600; KPI number 32/38 600; table text 13; labels 11–12.

| Token | Hex | Use |
|---|---|---|
| primary / navy | `#1F3A5F` | sidebar, h1, primary buttons, logo, progress bars |
| primary-hover | `#172C48` | primary button hover |
| ink | `#0F1B2D` | body text, tooltips |
| ink-2 | `#334155` | secondary text, icon buttons |
| muted | `#5B6B7F` | descriptions, labels, breadcrumbs |
| subtle | `#94A3B8` | flag borders, placeholders |
| link / accent | `#1D63D8` (hover `#174EA6`) | links, focus ring, KPI hover border |
| page background | `#F5F7FA` | app background |
| surface | `#FFFFFF` | cards, top bar |
| surface-alt | `#F8FAFC` / `#F1F5F9` | inputs, table headers, secondary hover |
| border | `#E2E8F0` | cards, dividers |
| border-strong | `#CBD5E1` | inputs, secondary buttons |
| sidebar text | `#E6EDF5`; group labels `#A9BBD1`; divider `#3A5578` | sidebar |
| fy pill | bg `#EAF0F7`, text `#1F3A5F` | FY 2026-27 pill |
| danger | `#B42318` | counts, danger buttons, conflict text |
| success | `#1E7B4A` | green buttons, green progress |
| disabled | bg `#EEF1F5`, text `#7A8797` | disabled buttons |

**Status chips** (24 px high, pill, 12 px 600, icon + label, 1 px border):

| Status | Background | Text | Border |
|---|---|---|---|
| Cleared | `#E6F4EC` | `#116A3A` | `#BFE3CD` |
| Cleared with safeguards | `#E7EEFB` | `#1E4FA8` | `#C4D5F5` |
| Pending | `#FFF4D6` | `#7A4F00` | `#F3DC9C` |
| Overdue | `#FDEBDD` | `#A13A00` | `#F6C7A6` |
| Clarification requested | `#F0EBFB` | `#5B3BA8` | `#D9CCF4` |
| Conflict — review needed | `#FDECEA` | `#B42318` | `#F5C2BC` |
| Disqualified | `#7A1414` | `#FFFFFF` | `#7A1414` |
| Resolved – divested | `#E2F4F3` | `#0F6464` | `#B5E0DD` |
| Re-check required | `#EEF0F3` | `#475467` | `#D5DAE1` |
| Blocked | `#2F3B4C` | `#FFFFFF` | `#2F3B4C` |
| Not cleared (prospect) | `#FFFFFF` | `#B42318` | `#B42318` |
| Neutral | `#F1F5F9` | `#334155` | `#E2E8F0` |

**Shape and spacing:** cards radius 8, padding 24, border 1 px `#E2E8F0`; buttons and inputs radius 6, height 36 (small 32, inputs 40); chips radius 999; tags radius 4; page padding 24/32; grid gaps 16–24.

**Layout:** top bar 64 px high; sidebar 248 px expanded / 72 px collapsed (icon rail with tooltips), navy; content max width fluid at 1440 px design width; footer carries the disclaimer.

**Buttons:** primary (navy solid), secondary (white, navy text, `#CBD5E1` border), link, danger (white, red text, `#F1B5AE` border), danger-solid (red), green (success), disabled.

## Screen index (55 artboards)

| File | Screen — state | Canvas page |
|---|---|---|
| `screens/Main.dc.html` | 01 Sign-in — default | Batch 1 – Core screens |
| `screens/S03-admin-dashboard.dc.html` | 03 Admin dashboard — default (sidebar expanded) | Batch 1 – Core screens |
| `screens/S04-partner-dashboard.dc.html` | 04 Partner dashboard — Engagement Partner | Batch 1 – Core screens |
| `screens/S04-risk-partner-dashboard.dc.html` | 04 Partner dashboard — Risk Partner variant | Batch 1 – Core screens |
| `screens/S05-staff-home.dc.html` | 05 Staff home — blocked (sidebar collapsed) | Batch 1 – Core screens |
| `screens/S06-questionnaire-annual.dc.html` | 06 Declaration questionnaire — annual | Batch 1 – Core screens |
| `screens/S06-questionnaire-engagement.dc.html` | 06 Declaration questionnaire — engagement (ENG-0150) | Batch 1 – Core screens |
| `screens/S06-questionnaire-clarification.dc.html` | 06 Declaration questionnaire — clarification requested | Batch 1 – Core screens |
| `screens/S07-holdings.dc.html` | 07 My holdings — default | Batch 1 – Core screens |
| `screens/S07-holdings-add.dc.html` | 07 My holdings — add holding | Batch 1 – Core screens |
| `screens/S07-holdings-upload-result.dc.html` | 07 My holdings — upload result | Batch 1 – Core screens |
| `screens/S07-holdings-divestment.dc.html` | 07 My holdings — divestment | Batch 1 – Core screens |
| `screens/S15-engagement-blocked.dc.html` | 15 Engagement detail — blocked | Batch 1 – Core screens |
| `screens/S15-engagement-cleared.dc.html` | 15 Engagement detail — cleared | Batch 1 – Core screens |
| `screens/S20-audit-workspace-placeholder.dc.html` | 20 Audit Workspace — placeholder (Batch 2) | Batch 1 – Core screens |
| `screens/S17-conflict-partner.dc.html` | 17 Conflict review — partner decision | Batch 1 – Core screens |
| `screens/S17-conflict-manager.dc.html` | 17 Conflict review — manager view | Batch 1 – Core screens |
| `screens/S17-conflict-self-review.dc.html` | 17 Conflict review — self-review guard | Batch 1 – Core screens |
| `screens/S08-my-declarations.dc.html` | 08 My declarations — current | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S08-my-declarations-history.dc.html` | 08 My declarations — history | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S09-my-certificates.dc.html` | 09 My certificates — list | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S10-verify-certificate.dc.html` | 10 Verify certificate — authentic | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S11-clients-list.dc.html` | 11 Clients list — default | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S12-client-detail.dc.html` | 12 Client detail — Indrayani Motors Ltd | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S13-add-client-duplicate.dc.html` | 13 Add client — duplicate warning | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S14-prospects-list.dc.html` | 14 Prospects — list | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S14-prospect-detail.dc.html` | 14 Prospect detail — not cleared | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S14-prospect-convert.dc.html` | 14 Prospect detail — convert confirmation | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S16-create-engagement-section144.dc.html` | 16 Create engagement — Section 144 block | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S16-create-engagement-team.dc.html` | 16 Create engagement — team picker | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S17-conflict-disqualify.dc.html` | 17 Conflict review — disqualify confirmation | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S18-conflict-register.dc.html` | 18 Conflict register — open | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S19-overrides.dc.html` | 19 Overrides — list (empty) | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S19-overrides-new.dc.html` | 19 Overrides — new override | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S20-workspace-blocked.dc.html` | 20 Audit Workspace — blocked (conflict) | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S20-workspace-annual-missing.dc.html` | 20 Audit Workspace — blocked (annual missing) | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S20-workspace-granted.dc.html` | 20 Audit Workspace — access granted | Batch 2 – Declarations, clients, engagements, conflicts |
| `screens/S21-users.dc.html` | 21 Users & Roles — default | Batch 3 – Administration |
| `screens/S21-users-edit.dc.html` | 21 Users & Roles — edit role and flags | Batch 3 – Administration |
| `screens/S22-annual-campaign.dc.html` | 22 Annual campaign — default | Batch 3 – Administration |
| `screens/S22-annual-campaign-launch.dc.html` | 22 Annual campaign — launch confirmation | Batch 3 – Administration |
| `screens/S23-questionnaires.dc.html` | 23 Questionnaires — list | Batch 3 – Administration |
| `screens/S23-questionnaire-builder.dc.html` | 23 Questionnaires — builder (engagement v3 draft) | Batch 3 – Administration |
| `screens/S24-questionnaire-approval.dc.html` | 24 Questionnaire approval — v2 vs v3 | Batch 3 – Administration |
| `screens/S25-reports.dc.html` | 25 Reports & exports | Batch 3 – Administration |
| `screens/S26-email-log.dc.html` | 26 Email log — email preview | Batch 3 – Administration |
| `screens/S27-audit-log.dc.html` | 27 Audit log | Batch 3 – Administration |
| `screens/S28-settings.dc.html` | 28 Settings | Batch 3 – Administration |
| `screens/S29-integrations.dc.html` | 29 Integrations | Batch 3 – Administration |
| `screens/S30-notifications-dropdown.dc.html` | 30 Notification centre — bell dropdown | Batch 4 – Extensions and certificate PDF |
| `screens/S30-notifications.dc.html` | 30 Notification centre — full page | Batch 4 – Extensions and certificate PDF |
| `screens/S31-cas-import.dc.html` | 31 Holdings import from CAS — upload | Batch 4 – Extensions and certificate PDF |
| `screens/S31-cas-import-preview.dc.html` | 31 Holdings import from CAS — preview | Batch 4 – Extensions and certificate PDF |
| `screens/S32-rotation-report.dc.html` | 32 Partner rotation & long association report | Batch 4 – Extensions and certificate PDF |
| `screens/S09-certificate-pdf.dc.html` | 09 Certificate PDF — A4 page | Batch 4 – Extensions and certificate PDF |

## Known gaps (not drawn — build from DESIGN_BRIEF.md using the same components)

- **13 Add client / prospect — default (empty) form** — only the duplicate-warning state is drawn; the default form is the same layout without the warning.
- **16 Create engagement — steps 1–3 and Review** — only the Section 144 block and team-picker states are drawn; reuse the same stepper and form styles.
- **Toasts and generic confirmation dialogs** — follow the dialog in `S17-conflict-disqualify` and `S22-annual-campaign-launch`.
