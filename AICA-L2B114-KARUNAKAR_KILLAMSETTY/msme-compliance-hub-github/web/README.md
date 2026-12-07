# MSME Compliance Hub – web app

React front end for the MSME Compliance Hub (Star Cement finance): MSE payables, Sec 16 MSMED interest,
statutory reports. Talks to the backend **only** through `src/api/*.ts`, which follows
`../docs/API_CONTRACT.md` (v1).

Stack: Vite 5, React 18, TypeScript (strict), Tailwind 3, TanStack Query v5 and Table v8, React Router 6,
ECharts, SheetJS (`xlsx`), zod, lucide-react, marked + DOMPurify.

## Setup

```bash
cd web
npm install
cp .env.example .env.local     # fill in the values
npm run dev                    # http://localhost:5173
```

### Environment

| Variable | Meaning |
|---|---|
| `VITE_SUPABASE_URL` | Supabase project URL. The chat panel POSTs to `${VITE_SUPABASE_URL}/functions/v1/chat`. |
| `VITE_SUPABASE_ANON_KEY` | Public anon key (RLS does the protection). |
| `VITE_USE_MOCK` | `true` = no database; built-in **sample data**. |

If URL/key are missing the app also falls back to mock mode and shows a yellow banner saying so.

Supabase Auth settings: enable the **Azure** provider (scope `email`) and email magic links, and add the
deployed origin (and `http://localhost:5173`) to *Redirect URLs*.

### Scripts

| Script | |
|---|---|
| `npm run dev` | dev server |
| `npm run dev:mock` | dev server in mock mode (`.env.mock`) |
| `npm run build` | `tsc -b && vite build` → `dist/` |
| `npm run build:mock` | static demo build on sample data |
| `npm run preview` | serve `dist/` locally |
| `npm run typecheck` | type check only |

## Mock mode

`VITE_USE_MOCK=true` (or `npm run dev:mock`) swaps in `src/mock/mockBackend.ts`, an in-memory backend
implementing the same `Backend` interface: sample vendors (e.g. PREMIER CRYOGENICS LIMITED
UDYAM-AS-03-0001587 Small; AIR VOICE COMMUNICATION UDYAM-WB-09-0034537 Trader-PSL), ~50 invoices with dates
relative to today, tasks, rate master 16.50% then 17.25% from 2026-10-01 (placeholder date), help articles,
calendar, imports. All of it is **SAMPLE DATA**, marked in the banner, titles and help text. The banner has an
"Act as role" selector to try the role-aware UI (ADMIN, APPROVER, AP, MDM, PLANT, VIEWER). Changes are kept
in memory until the page is reloaded.

## Structure

```
src/
  api/          backend port (backend.ts), Supabase adapter (supabaseBackend.ts), typed functions per area
  mock/         sample data + in-memory backend + sample report generator
  components/   Layout, ChatPanel, NotificationsBell, Chart, ui/ (Button, Card, Pill, DataTable, Modal/Drawer, Tabs, Form, Toast)
  context/      AuthContext (session + me()), HelpContext (help drawer + <HelpLink helpKey="..."/>)
  lib/          format (formatINR/formatLakh/formatCrore), dates, excel (SheetJS), feeds, reports, roles, markdown
  pages/        one file per screen
```

**Portability:** only `src/api/supabaseBackend.ts` imports `@supabase/supabase-js`. A move to AWS means
writing another implementation of the `Backend` interface (list / rpc / insert / upload / signedUrl /
callFunction / auth) and choosing it in `src/api/client.ts`.

Role checks in the UI (`src/lib/roles.ts`) only hide buttons; the database enforces permissions.

## Deploy (static SPA)

`npm run build` produces `dist/`. Set the `VITE_*` variables in the host **at build time**.

* **Vercel**: framework Vite, root `web`, build `npm run build`, output `dist`. `vercel.json` rewrites all paths to `index.html`.
* **Netlify**: base `web`, build `npm run build`, publish `web/dist`. `public/_redirects` handles SPA routing.
* **S3 + CloudFront**: `aws s3 sync dist/ s3://<bucket> --delete`; in CloudFront map 403/404 errors to
  `/index.html` (200). Cache `assets/*` long, `index.html` with no-cache.

Add the deployed URL to the Supabase Auth redirect URLs.

## Notes

* Uploads: first sheet, header row normalised exactly as the server does; Excel date cells are sent as ISO
  strings (`cellDates:true`); rows go to `import_feed` in chunks of 2,000. Error row numbers are shown relative to the file.
* `xlsx` 0.18.5 is the last version on npm. For the latest SheetJS fixes, install from the SheetJS CDN
  (`npm i https://cdn.sheetjs.com/xlsx-0.20.3/xlsx-0.20.3.tgz`).
