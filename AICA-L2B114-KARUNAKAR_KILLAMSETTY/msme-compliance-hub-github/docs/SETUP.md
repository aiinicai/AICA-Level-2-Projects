# MSME Compliance Hub – setup on Supabase (Free plan)

Time needed: about 2 hours the first time. You need: a Supabase account, Node.js 20+, the Supabase CLI
(`npm i -g supabase` or `scoop install supabase`), and admin access to Microsoft Entra ID if you want Microsoft sign-in.

## 1. Create the project
1. supabase.com → New project → region **South Asia (Mumbai)**, strong database password (keep it in the company password vault).
2. Note: Project URL, `anon` key, `service_role` key (Settings → API). The service-role key is secret: only for Edge Function secrets and the backup/sync scripts.

## 2. Database
```powershell
cd msme-compliance-hub
supabase login
supabase link --project-ref <project-ref>
supabase db push --include-seed      # applies supabase/migrations/* then seed.sql
```
This creates the tables, rules, reports, security policies, storage buckets, the 06:30 IST daily job (pg_cron) and the help articles.

Then in the SQL editor add your companies and plants (example):
```sql
insert into company (company_code, name) values ('1000', 'Star Cement Ltd');
insert into plant (plant_code, company_code, name) values ('P100','1000','Lumshnong'), ('P200','1000','Guwahati');
```

**Check the rate master.** `seed.sql` loads RBI repo/bank rates from Feb 2023 to the 7 Oct 2026 hike (bank rate 5.75%, MSME rate 17.25%) marked "seed – verify". Confirm each date and rate against RBI MPC statements before relying on interest figures. New rates are added in the app (maker) and approved by an APPROVER (checker).

## 3. Sign-in
- Authentication → URL configuration: Site URL = the web app URL (e.g. `https://msme-hub.vercel.app`), add `http://localhost:5173/**` for development.
- Email (magic link) works out of the box.
- Microsoft: register an app in Entra ID (redirect URI `https://<project-ref>.supabase.co/auth/v1/callback`), then Authentication → Providers → Azure: client ID, secret, tenant URL. (SAML SSO needs the Pro plan.)
- **The first person to sign in becomes the active ADMIN.** Others start as inactive VIEWER until an ADMIN sets their role in Admin → Users (or pre-creates them by e-mail).

## 4. Edge Functions (MCP server, chat, notifications)
```powershell
supabase secrets set ANTHROPIC_API_KEY=... CRON_SECRET=<random-long-string> APP_BASE_URL=https://msme-hub.vercel.app `
  MAIL_PROVIDER=graph MAIL_FROM=msme-hub@yourdomain GRAPH_TENANT_ID=... GRAPH_CLIENT_ID=... GRAPH_CLIENT_SECRET=...
supabase functions deploy mcp --no-verify-jwt
supabase functions deploy chat --no-verify-jwt
supabase functions deploy send-notifications --no-verify-jwt
```
All variables are listed in `docs/FUNCTIONS.md`. Office 365 SMTP ports are blocked on Supabase, so use `graph` (Microsoft Graph) or `resend`.

Schedule the notification sender every 15 minutes (SQL editor; uses pg_net and Vault so the secret is not stored in plain text):
```sql
create extension if not exists pg_net;
select vault.create_secret('<same CRON_SECRET>', 'msme_cron_secret');
select cron.schedule('msme_send_notifications', '*/15 * * * *', $$
  select net.http_post(
    url := 'https://<project-ref>.supabase.co/functions/v1/send-notifications',
    headers := jsonb_build_object('Content-Type','application/json',
               'Authorization', 'Bearer ' || (select decrypted_secret from vault.decrypted_secrets where name = 'msme_cron_secret')),
    body := '{}'::jsonb) $$);
```

## 5. Web app
```powershell
cd web
copy .env.example .env      # set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY
npm install
npm run dev                 # http://localhost:5173
npm run build               # static files in web/dist → Vercel / Netlify / S3 (see web/README.md)
```
`VITE_USE_MOCK=true` runs the UI on sample data without a database (for demos and training).

## 6. First data load (Data uploads screen, in this order)
| # | Feed | Source today | Notes |
|---|---|---|---|
| 1 | VENDOR_IDS | SAP BUT0ID export (e.g. `msme_but0ID_*.XLSX`) | BP ↔ Udyam number and SAP tag MSME01/02/03 |
| 2 | UDYAM_BATCH | Udyam verifier tool output (`msme_batch_*.xlsx`) | Year-wise classification, activity; "Not an MSME" and cancelled registrations are handled |
| 3 | OPEN_ITEMS | FBL1N / ACDOCA export, template in app | `gross_amount` = invoice value incl. GST **before** TDS, `tds_amount` separately. If your SAP line amount is already net of TDS, put it in gross_amount and leave TDS blank |
| 4 | ACCEPTANCE | GRN / service entry / QC dates | Without it the invoice date is used and the item shows under data quality |
| 5 | PAYMENTS | Cleared items (clearing doc/date/amount) | Part payments allowed |
| 6 | PURCHASES | Annual purchase value by BP (for BRSR) | |
| 7 | INTEREST_PAID | Sec 16 interest actually paid | For Sec 22 line (ii) |

Then press **Run refresh now** (Action queue) or wait for the 06:30 job.

Test result with your files (local test run): 5,281 BP identifications and 5,058 Udyam records loaded with no errors.
Vendor status: 3,146 MSE, 1,628 trader (PSL only), 224 medium, 47 medium within the 3-year window, 13 non-MSME
(7 cancelled registrations, 6 above MSME limits). **1,837 vendors have an SAP tag that does not match the Udyam result**
(mostly traders tagged MSME01/02 in SAP) – see Dashboard → Data quality.

## 7. Free plan housekeeping
- **Pause after 7 days without activity**: daily use or the daily data upload keeps it active. If it pauses, resume from the dashboard.
- **Backups**: the Free plan has no managed backups. Take a nightly dump from a company server:
  `pg_dump "postgresql://postgres:<pwd>@db.<project-ref>.supabase.co:5432/postgres" -Fc -f msme_hub_%DATE%.dump`
  (Windows Task Scheduler; keep 30 days).
- **Size**: Settings → Usage. Upgrade to Pro (or move to AWS, design §12.2) before 350 MB or before the first statutory filing from the Hub.

## 8. Settings to confirm (Rate master → Settings)
| Key | Default | Note |
|---|---|---|
| part_month_basis | CALENDAR | Agreed decision. The reference FAQ examples use DAYS_30 (30-day rests); on ₹10 lakh for 50 days the two differ by about ₹465 |
| interest_base | GROSS_LESS_TDS | invoice incl. GST less TDS |
| default_credit_days / max_credit_days | 15 / 45 | Sec 15 |
| exclude_pre_registration | true | supplies before Udyam registration not covered |
| tax_rate | 25.168 | for the deferred tax asset on 43B(h) |

## 9. Tests (developers)
```bash
pip install psycopg2-binary openpyxl
npm i @embedded-postgres/linux-x64        # or use any local PostgreSQL 15+ bin directory
python3 supabase/tests/run_tests.py <pg-bin-dir> [<but0id.xlsx> <udyam_batch.xlsx>]   # 53 checks
cd supabase/functions && deno test --allow-all                                         # 22 tests
cd web && npm run build
```
