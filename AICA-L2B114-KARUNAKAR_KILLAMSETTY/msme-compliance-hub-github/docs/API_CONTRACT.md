# MSME Compliance Hub – API contract (v1.1)

v1.1 (build): class 'Not MSME', vendor.udyam_cancelled, notification.attempts/last_error, report_snapshot.data carries report_run output + data_hash, chat answers cite help inline as [help:<id>].
v1.2: e-mail + password sign-in (Edge Function `admin-users`: create / reset_password with temporary password; `app_user.must_change_password`, rpc `password_changed()`); plant units (`plant.unit`, `app_user.units`, view `plant_unit_v`, rpc `plant_set_unit(p_plant_codes, p_unit)`, `user_upsert(..., p_units)`); a user sees a plant if it is in `plants` or its unit is in `units` (both empty = all).
v1.3: OPEN_ITEMS optional `doc_type`, `purch_org`, `purch_group` (stored on invoice, shown in `invoice_v` and `action_task_v`); PAYMENTS optional `doc_type` (stored on `payment_allocation`).
v1.4: buyer ownership – `app_user.purch_groups`, `user_upsert(..., p_purch_groups)`; task `owner_group` = `PG-<purch_group>` when known, else `AP-<plant>`; buyers get escalation notices and a daily digest for their groups. Visibility is unchanged (company / plants / units).

Single source of truth shared by the database (`supabase/migrations`), the React app (`web/`),
the MCP server and chat orchestrator (`supabase/functions`). Everything is in the `public`
schema and reached through supabase-js: tables/views with `.from(name).select()`, functions
with `.rpc(name, args)`. **All writes go through RPC functions** (security definer, role-checked).
Tables are read-only to clients (RLS select policies only), except where noted.

Dates are ISO `YYYY-MM-DD`. Amounts are numeric (₹, 2 decimals). Rates are percentages
(`17.25` means 17.25 % p.a.).

## Roles (`app_user.role`)
`ADMIN` (config, rate maker, users) · `APPROVER` (checker: rates, interest freeze, report freeze)
· `AP` (action queue, uploads, interest runs, reports) · `MDM` (vendor master, uploads of vendor feeds)
· `PLANT` (own plants only, tasks) · `VIEWER` (read only).
Scope: `app_user.company_codes text[]` and `app_user.plants text[]` (NULL / empty = all).
A user signs in with Supabase Auth (Microsoft/Azure OAuth or email magic link). A trigger links
`auth.users` to `app_user` by email; unknown emails get role `VIEWER`, `active=false` until an ADMIN activates them.

## Vendor status values (`vendor.derived_status`, `invoice.msme_status`)
`MSE` (micro/small, Sec 15/16 apply) · `MED-PROTECTED` (medium within 3-year upward-move window)
· `MEDIUM` · `TRADER-PSL` · `NON-MSME` · `UNVERIFIED` (Udyam number only from SAP tag, no portal data).
In scope for due-date/interest/disclosure (`in_scope = true`): `MSE`, `MED-PROTECTED`, `UNVERIFIED` (if SAP tag MSME01/MSME02).

## Invoice status values (`invoice.status`)
`NOT_DUE` · `DUE_SOON` (appointed day within `alert_window_days`, default 7) · `OVERDUE`
· `PAID_ON_TIME` · `PAID_LATE` · `OUT_OF_SCOPE` · `NO_ACCEPTANCE` (acceptance date unknown and no fallback).

## Tables / views readable by clients

| Name | Key columns |
|---|---|
| `company` | company_code PK, name, pan, cin |
| `plant` | plant_code PK, company_code, name |
| `app_user` | id uuid, email, full_name, role, company_codes, plants, active (own row; ADMIN sees all) |
| `vendor` | udyam_no PK, enterprise_name, org_type, major_activity, psl_only, udyam_cancelled, nic_codes, incorporation_date, commencement_date, registration_date, derived_status, derived_class, status_reason, status_from, protected_till, reverify_due, last_verified_on, verification_source, notes, updated_at |
| `udyam_classification` | udyam_no, fy ('2026-27'), class_type ('Micro'/'Small'/'Medium'/'Not MSME'), class_date, source |
| `vendor_bp` | bp_number PK, udyam_no, vendor_name, sap_id_type ('MSME01' Micro/'MSME02' Small/'MSME03' Medium), sap_institution, sap_entry_date, sap_valid_from, sap_valid_to, treds_enabled, treds_platform_ids jsonb |
| `vendor_v` | vendor + bp_numbers text[], sap_tag_class, sap_tag_valid_to, sap_mismatch bool, open_amount, overdue_amount, overdue_count |
| `vendor_document` | id, udyam_no, doc_type, file_path (Storage bucket `vendor-docs`), file_name, uploaded_by, uploaded_at (insert allowed for ADMIN/MDM) |
| `rate_master_v` | id, effective_from, effective_to, repo_rate, msf_spread, bank_rate, multiplier, msme_rate, reference, status ('PENDING','APPROVED','REJECTED'), created_by, approved_by, approved_at, locked |
| `app_setting` | key PK, value jsonb, description |
| `invoice_v` | id, company_code, fiscal_year, doc_no, line_item, bp_number, udyam_no, vendor_name, msme_status, msme_class, plant, plant_name, po_number, gl_type ('REVENUE'/'CAPITAL'), invoice_ref, invoice_date, posting_date, delivery_date, objection_date, defect_cleared_date, acceptance_date, acceptance_source ('DELIVERY','DEFECT_CLEARED','INVOICE_DATE_FALLBACK'), agreed_credit_days, credit_days, appointed_day, gross_amount, gst_amount, tds_amount, net_payable, paid_amount, outstanding, last_payment_date, status, days_overdue, days_to_due, dispute_flag, hold_reason, in_scope, interest_to_date, open_task_id |
| `payment_allocation` | id, invoice_id, clearing_doc, clearing_date, amount, mode ('F110','MANUAL','TREDS','DEBIT_NOTE') |
| `interest_payment` | id, bp_number, udyam_no, invoice_id null, paid_on, amount, reference |
| `interest_run` | id, run_type ('ADHOC','MONTH_END','YEAR_END'), company_code, period_from, period_to, status ('DRAFT','SUBMITTED','FROZEN','REJECTED'), totals jsonb {items, principal_delayed, interest_period, interest_cumulative}, created_by, created_at, submitted_by, submitted_at, decided_by, decided_at, decision_note |
| `interest_line` | id, run_id, invoice_id, seg_from, seg_to, block_no, principal, annual_rate, days, block_days, interest |
| `interest_run_item_v` | run_id, invoice_id, vendor_name, udyam_no, doc_no, appointed_day, end_date, principal, interest_period, interest_cumulative, rates text |
| `action_task_v` | id, invoice_id, udyam_no, vendor_name, company_code, plant, bucket ('DUE_SOON','OVERDUE','DATA'), title, owner_group, reason_code, status ('OPEN','IN_PROGRESS','CLOSED'), escalation_level (0-3), due_by, amount, days_overdue, created_at, updated_at, closed_at, comment_count |
| `task_comment` | id, task_id, user_id, user_name, body, created_at |
| `reason_code` | code PK, description |
| `escalation_rule` | level, min_days_overdue, notify_role, description |
| `compliance_event` | id, code, title, law, due_date, owner_role, status ('PLANNED','IN_PROGRESS','DONE'), evidence_path, notes |
| `report_snapshot` | id, report_code, company_code, params jsonb, data jsonb, status ('DRAFT','FROZEN'), created_by, created_at, frozen_by, frozen_at |
| `import_batch` | id, feed, file_name, source ('UPLOAD','ODATA'), row_count, inserted, updated, error_count, control_total, status, created_by, created_at |
| `import_error` | batch_id, row_no, message, payload jsonb |
| `help_article` | id text PK ('s3', 'faq-a', 'glossary'), section_no int, title, body_md, tags text[], help_keys text[], version int, reviewed_on, status ('PUBLISHED','DRAFT'), open_point bool |
| `notification` | id, user_id, role, channel ('EMAIL','INAPP','TEAMS'), subject, body, link, created_at, read_at, sent_at (user sees own + own role) |
| `chat_session` / `chat_message` | own rows only. message: id, session_id, role ('user','assistant','tool'), content, tools_used jsonb, input_tokens, output_tokens, created_at |
| `audit_log` | ADMIN/APPROVER/VIEWER: id, table_name, record_pk, action, old_data, new_data, changed_by, changed_at |

## RPC functions

| Function(args) | Returns | Who |
|---|---|---|
| `me()` | jsonb {id,email,full_name,role,company_codes,plants,active} | any |
| `import_feed(p_feed text, p_rows jsonb, p_file_name text)` | jsonb {batch_id,row_count,inserted,updated,error_count,errors:[{row_no,message}] (≤50)} | ADMIN, AP, MDM |
| `refresh_all(p_as_of date default current_date)` | jsonb {vendors,invoices,tasks_opened,tasks_closed,notifications} | ADMIN, AP (also cron) |
| `save_rate(p_effective_from date, p_repo_rate numeric, p_msf_spread numeric default 0.25, p_bank_rate numeric default null, p_multiplier numeric default 3, p_reference text default null)` | bigint id (status PENDING) | ADMIN |
| `approve_rate(p_id bigint, p_approve boolean, p_note text default null)` | void (approver ≠ creator) | APPROVER |
| `update_setting(p_key text, p_value jsonb)` | void | ADMIN |
| `calc_interest_whatif(p_principal numeric, p_appointed_day date, p_end_date date, p_payments jsonb default '[]')` p_payments = [{"date":"2026-11-10","amount":50000}] | jsonb {total, days, basis, slices:[{seg_from,seg_to,block_no,principal,annual_rate,days,block_days,interest}]} | any |
| `invoice_interest(p_invoice_id bigint, p_as_on date default current_date)` | same shape + invoice fields | any (RLS) |
| `create_interest_run(p_run_type text, p_company_code text, p_period_from date, p_period_to date)` | bigint run id | ADMIN, AP |
| `submit_interest_run(p_run_id bigint)` | void | ADMIN, AP |
| `decide_interest_run(p_run_id bigint, p_approve boolean, p_note text default null)` | void (FROZEN/REJECTED) | APPROVER |
| `task_update(p_task_id bigint, p_status text default null, p_reason_code text default null, p_owner_group text default null, p_comment text default null)` | void | any with scope |
| `task_create(p_title text, p_invoice_id bigint default null, p_udyam_no text default null, p_owner_group text default null, p_note text default null)` | bigint | ADMIN, AP, MDM, PLANT |
| `vendor_update(p_udyam_no text, p_patch jsonb)` patch keys: notes, reverify_due, psl_only, last_verified_on | void | ADMIN, MDM |
| `vendor_status_explain(p_udyam_no text, p_as_of date default current_date)` | jsonb {udyam_no,name,status,class,reason,status_from,protected_till,history:[{fy,class_type,class_date}],sap_tags:[{bp_number,sap_id_type,sap_valid_to}],sap_mismatch} | any |
| `search_vendors(p_text text, p_status text default null, p_limit int default 20)` | setof vendor_v | any |
| `overdue_items(p_company_code text default null, p_plant text default null, p_udyam_no text default null, p_min_days int default 1, p_limit int default 100)` | setof invoice_v | any (RLS) |
| `upcoming_dues(p_from date default current_date, p_to date default current_date+7, p_company_code text default null, p_plant text default null, p_limit int default 100)` | setof invoice_v | any (RLS) |
| `invoice_timeline(p_invoice_id bigint)` | jsonb {invoice, events:[{date,event,detail}], interest_to_date, tasks:[...]} | any (RLS) |
| `dashboard_summary(p_company_code text default null, p_plant text default null, p_as_on date default current_date)` | jsonb (below) | any |
| `report_run(p_report_code text, p_params jsonb)` | jsonb {report_code,title,params,generated_at,columns:[{key,label,type}],rows:[...],summary:{...},notes:[...]} | any |
| `report_freeze(p_report_code text, p_params jsonb)` | bigint snapshot id | APPROVER (ADMIN may create DRAFT) |
| `search_help(p_query text, p_limit int default 8)` | table(id,section_no,title,snippet,rank) | any |
| `help_save(p_id text, p_title text, p_body_md text, p_tags text[] default null, p_help_keys text[] default null, p_open_point boolean default null)` | void (version+1, reviewed_on=today) | ADMIN |
| `calendar_update(p_id bigint, p_status text, p_notes text default null, p_evidence_path text default null)` | void | ADMIN, AP |
| `user_upsert(p_email text, p_full_name text, p_role text, p_company_codes text[] default null, p_plants text[] default null, p_active boolean default true)` | uuid | ADMIN |
| `data_quality_issues(p_type text default null)` | jsonb {sap_mismatch:[...], missing_acceptance:[...], reverify_due:[...], unverified:[...], expired_sap_tag:[...]} each list ≤200 + counts | any |
| `notifications_mark_read(p_ids bigint[])` | void | any |
| `chat_log(p_session_id uuid, p_role text, p_content text, p_tools jsonb default null, p_input_tokens int default null, p_output_tokens int default null)` | uuid session id (creates session if null) | any |

Report codes for `report_run`: `MSME1` {company_code, half:'2026-H1'|'2026-H2'} (H1=Apr–Sep, H2=Oct–Mar of FY starting in that year) · `SEC22` {company_code, fy_end:'2027-03-31'} · `AGEING` {company_code, as_on} · `43BH` {company_code, fy_end} · `BRSR` {company_code, fy:'2026-27', accounts_payable?, procurement_cost?} · `INTEREST_REGISTER` {company_code, from, to} · `AC_PACK` {company_code, quarter_end}.

`dashboard_summary` shape:
```json
{ "as_on":"2026-11-29",
  "mse_outstanding":{"amount":0,"count":0},
  "due_7":{"amount":0,"count":0},
  "overdue":{"amount":0,"count":0,"vendors":0},
  "interest_fy":0, "risk_43bh":0, "rate_current":17.25,
  "ageing":[{"bucket":"Not due","undisputed":0,"disputed":0}, "...<1 yr, 1-2 yrs, 2-3 yrs, >3 yrs"],
  "by_plant":[{"plant":"P100","name":"...","amount":0,"count":0}],
  "top_vendors":[{"udyam_no":"","name":"","amount":0,"count":0,"max_days":0}],
  "trend":[{"month":"2026-06","overdue_amount":0,"paid_late_amount":0}],
  "data_quality":{"sap_mismatch":0,"missing_acceptance":0,"reverify_due":0,"unverified":0},
  "calendar":[{"id":1,"title":"","due_date":"","status":"","days_left":0}],
  "last_import":{"feed":"","created_at":""} }
```

## Import feeds (`import_feed`)
Row keys are normalised server-side: lower-case, every run of non-alphanumerics → `_`, trimmed
(`"Business Partner"` → `business_partner`, `"2026-27 Classification Type"` → `2026_27_classification_type`).
Dates accept `YYYY-MM-DD`, `DD/MM/YYYY`, `DD.MM.YYYY`, Excel serial numbers and ISO timestamps.

| Feed | Required columns (normalised) | Optional |
|---|---|---|
| `VENDOR_IDS` (SAP BUT0ID export) | udyam_number, business_partner, identification_type | responsible_institution, entry_date, valid_from, valid_to, vendor_name |
| `UDYAM_BATCH` (verifier tool output) | udyam_number, enterprise_name, status ('Success'; 'CANCELLED' marks the registration cancelled → NON-MSME; other statuses are row errors) | organisation_type, major_activity, gender, social_category, date_of_incorporation, date_of_commencement, date_of_udyam_registration, `<yyyy>_<yy>_classification_type` / `_date` pairs, nic_codes |
| `OPEN_ITEMS` | company_code, fiscal_year, doc_no, line_item, bp_number, invoice_date, gross_amount | plant, po_number, gl_type, invoice_ref, posting_date, gst_amount, tds_amount, agreed_credit_days, delivery_date, dispute_flag, hold_reason, retention_flag |
| `ACCEPTANCE` | company_code, fiscal_year, doc_no, line_item | delivery_date, objection_date, defect_cleared_date, agreed_credit_days |
| `PAYMENTS` | company_code, fiscal_year, doc_no, line_item, clearing_doc, clearing_date, amount | mode |
| `PURCHASES` | company_code, fy, bp_number, amount | |
| `INTEREST_PAID` | bp_number, paid_on, amount | invoice company_code/fiscal_year/doc_no/line_item, reference |

## Storage buckets
`vendor-docs` (Udyam certificates, declarations), `reports` (frozen report files), `evidence` (calendar evidence). Private; signed URLs.

## Edge Functions
`mcp` – MCP server (Streamable HTTP, JSON-RPC, stateless), auth = caller's Supabase JWT.
`chat` – chat orchestrator: POST {session_id?, message, context:{screen, filters}} → {session_id, answer, citations:[{type:'help'|'invoice'|'vendor', id, label}], tools_used:[...]}.
`send-notifications` – sends pending `notification` rows (EMAIL via SMTP, TEAMS via webhook), marks sent_at.
