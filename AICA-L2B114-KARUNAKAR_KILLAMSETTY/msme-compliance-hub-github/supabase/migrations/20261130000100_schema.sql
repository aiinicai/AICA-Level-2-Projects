-- MSME Compliance Hub · 0001 schema
-- Tables live in public (exposed through PostgREST, read-only to clients via RLS).
-- Internal helpers live in schema app (not exposed).

create schema if not exists app;

-- ───────────────────────── reference / org ─────────────────────────
create table public.company (
  company_code text primary key,
  name         text not null,
  pan          text,
  cin          text
);

create table public.plant (
  plant_code   text primary key,
  company_code text references public.company(company_code),
  name         text not null
);

create table public.app_user (
  id            uuid primary key default gen_random_uuid(),
  email         text not null unique,
  full_name     text,
  role          text not null default 'VIEWER'
                check (role in ('ADMIN','APPROVER','AP','MDM','PLANT','VIEWER')),
  company_codes text[],
  plants        text[],
  active        boolean not null default false,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);

create table public.app_setting (
  key         text primary key,
  value       jsonb not null,
  description text
);

create table public.reason_code (
  code        text primary key,
  description text not null
);

create table public.escalation_rule (
  level             int primary key,
  min_days_overdue  int not null,
  notify_role       text not null,
  description       text
);

-- ───────────────────────── vendor master ─────────────────────────
create table public.vendor (
  udyam_no            text primary key check (udyam_no ~ '^UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}$'),
  enterprise_name     text,
  org_type            text,
  major_activity      text,
  psl_only            boolean not null default false,
  udyam_cancelled     boolean not null default false,
  nic_codes           text,
  incorporation_date  date,
  commencement_date   date,
  registration_date   date,
  derived_status      text not null default 'UNVERIFIED',
  derived_class       text,
  status_reason       text,
  status_from         date,
  protected_till      date,
  reverify_due        date,
  last_verified_on    date,
  verification_source text,
  notes               text,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now()
);

-- personal fields kept apart (ADMIN only; never sent to the assistant)
create table public.vendor_private (
  udyam_no        text primary key references public.vendor(udyam_no) on delete cascade,
  gender          text,
  social_category text
);

create table public.udyam_classification (
  udyam_no   text not null references public.vendor(udyam_no) on delete cascade,
  fy         text not null check (fy ~ '^[0-9]{4}-[0-9]{2}$'),
  class_type text not null check (class_type in ('Micro','Small','Medium','Not MSME')),
  class_date date,
  source     text not null default 'BATCH',
  created_at timestamptz not null default now(),
  primary key (udyam_no, fy)
);

create table public.vendor_bp (
  bp_number          text primary key,
  udyam_no           text,           -- not FK: SAP may hold numbers not yet verified
  vendor_name        text,
  pan                text,
  sap_id_type        text,           -- MSME01 Micro / MSME02 Small / MSME03 Medium
  sap_institution    text,
  sap_entry_date     date,
  sap_valid_from     date,
  sap_valid_to       date,
  treds_enabled      boolean not null default false,   -- TReDS (future)
  treds_platform_ids jsonb,                            -- TReDS (future)
  updated_at         timestamptz not null default now()
);
create index on public.vendor_bp (udyam_no);

create table public.vendor_document (
  id          bigint generated always as identity primary key,
  udyam_no    text not null references public.vendor(udyam_no) on delete cascade,
  doc_type    text not null default 'UDYAM_CERTIFICATE',
  file_path   text not null,
  file_name   text,
  uploaded_by uuid default auth.uid(),
  uploaded_at timestamptz not null default now()
);

create table public.vendor_purchase (
  company_code text not null,
  fy           text not null,
  bp_number    text not null,
  amount       numeric(18,2) not null,
  primary key (company_code, fy, bp_number)
);

-- ───────────────────────── rates ─────────────────────────
create table public.rate_master (
  id             bigint generated always as identity primary key,
  effective_from date not null unique,
  repo_rate      numeric(7,4) not null,
  msf_spread     numeric(7,4) not null default 0.25,
  bank_rate      numeric(7,4) not null,
  multiplier     numeric(5,2) not null default 3,
  msme_rate      numeric(7,4) generated always as (bank_rate * multiplier) stored,
  reference      text,
  status         text not null default 'PENDING' check (status in ('PENDING','APPROVED','REJECTED')),
  created_by     uuid,
  created_at     timestamptz not null default now(),
  approved_by    uuid,
  approved_at    timestamptz,
  decision_note  text,
  locked         boolean not null default false
);

-- ───────────────────────── invoices & payments ─────────────────────────
create table public.invoice (
  id                  bigint generated always as identity primary key,
  company_code        text not null,
  fiscal_year         text not null,
  doc_no              text not null,
  line_item           text not null default '1',
  bp_number           text not null,
  plant               text,
  po_number           text,
  gl_type             text not null default 'REVENUE' check (gl_type in ('REVENUE','CAPITAL')),
  invoice_ref         text,
  invoice_date        date not null,
  posting_date        date,
  delivery_date       date,
  objection_date      date,
  defect_cleared_date date,
  agreed_credit_days  int,
  gross_amount        numeric(18,2) not null,
  gst_amount          numeric(18,2) not null default 0,
  tds_amount          numeric(18,2) not null default 0,
  net_payable         numeric(18,2) not null,
  dispute_flag        boolean not null default false,
  retention_flag      boolean not null default false,
  hold_reason         text,
  -- derived by app.refresh_invoices()
  acceptance_date     date,
  acceptance_source   text,
  credit_days         int,
  appointed_day       date,
  msme_status         text,
  msme_class          text,
  in_scope            boolean not null default false,
  paid_amount         numeric(18,2) not null default 0,
  outstanding         numeric(18,2) not null default 0,
  last_payment_date   date,
  status              text,
  days_overdue        int not null default 0,
  days_to_due         int,
  interest_to_date    numeric(18,2) not null default 0,
  interest_before_fy  numeric(18,2) not null default 0,
  treds_status        text,             -- TReDS (future)
  treds_fu_id         text,             -- TReDS (future)
  source_batch        bigint,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now(),
  unique (company_code, fiscal_year, doc_no, line_item)
);
create index on public.invoice (bp_number);
create index on public.invoice (status) where in_scope;
create index on public.invoice (appointed_day);

create table public.payment_allocation (
  id            bigint generated always as identity primary key,
  invoice_id    bigint not null references public.invoice(id) on delete cascade,
  clearing_doc  text not null,
  clearing_date date not null,
  amount        numeric(18,2) not null,
  mode          text not null default 'F110' check (mode in ('F110','MANUAL','TREDS','DEBIT_NOTE')),
  unique (invoice_id, clearing_doc)
);
create index on public.payment_allocation (invoice_id);

create table public.interest_payment (
  id         bigint generated always as identity primary key,
  bp_number  text not null,
  udyam_no   text,
  invoice_id bigint references public.invoice(id) on delete set null,
  paid_on    date not null,
  amount     numeric(18,2) not null,
  reference  text
);

-- ───────────────────────── interest runs ─────────────────────────
create table public.interest_run (
  id            bigint generated always as identity primary key,
  run_type      text not null check (run_type in ('ADHOC','MONTH_END','YEAR_END')),
  company_code  text not null,
  period_from   date not null,
  period_to     date not null,
  status        text not null default 'DRAFT' check (status in ('DRAFT','SUBMITTED','FROZEN','REJECTED')),
  totals        jsonb,
  params        jsonb,
  created_by    uuid,
  created_at    timestamptz not null default now(),
  submitted_by  uuid,
  submitted_at  timestamptz,
  decided_by    uuid,
  decided_at    timestamptz,
  decision_note text,
  sap_doc_no    text,
  check (period_to >= period_from)
);

create table public.interest_run_item (
  run_id              bigint not null references public.interest_run(id) on delete cascade,
  invoice_id          bigint not null references public.invoice(id) on delete cascade,
  principal           numeric(18,2) not null,
  appointed_day       date not null,
  end_date            date not null,
  interest_period     numeric(18,2) not null,
  interest_cumulative numeric(18,2) not null,
  rates               text,
  primary key (run_id, invoice_id)
);

create table public.interest_line (
  id          bigint generated always as identity primary key,
  run_id      bigint not null references public.interest_run(id) on delete cascade,
  invoice_id  bigint not null references public.invoice(id) on delete cascade,
  seg_from    date not null,
  seg_to      date not null,
  block_no    int not null,
  principal   numeric(18,2) not null,
  annual_rate numeric(7,4) not null,
  rate_id     bigint references public.rate_master(id),
  days        int not null,
  block_days  int not null,
  interest    numeric(18,4) not null
);
create index on public.interest_line (run_id, invoice_id);

-- ───────────────────────── actions & notifications ─────────────────────────
create table public.action_task (
  id               bigint generated always as identity primary key,
  invoice_id       bigint references public.invoice(id) on delete cascade,
  udyam_no         text,
  company_code     text,
  plant            text,
  bucket           text not null check (bucket in ('DUE_SOON','OVERDUE','DATA')),
  title            text not null,
  owner_group      text,
  reason_code      text references public.reason_code(code),
  status           text not null default 'OPEN' check (status in ('OPEN','IN_PROGRESS','CLOSED')),
  escalation_level int not null default 0,
  due_by           date,
  amount           numeric(18,2),
  days_overdue     int not null default 0,
  created_by       uuid,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  closed_at        timestamptz,
  closed_note      text
);
create unique index action_task_one_open_per_invoice on public.action_task (invoice_id) where status <> 'CLOSED' and invoice_id is not null;

create table public.task_comment (
  id         bigint generated always as identity primary key,
  task_id    bigint not null references public.action_task(id) on delete cascade,
  user_id    uuid,
  user_name  text,
  body       text not null,
  created_at timestamptz not null default now()
);

create table public.notification (
  id         bigint generated always as identity primary key,
  user_id    uuid,
  role       text,
  channel    text not null default 'INAPP' check (channel in ('EMAIL','INAPP','TEAMS')),
  subject    text not null,
  body       text,
  link       text,
  created_at timestamptz not null default now(),
  read_at    timestamptz,
  sent_at    timestamptz,
  attempts   int not null default 0,
  last_error text
);
create index on public.notification (sent_at) where sent_at is null;

-- ───────────────────────── calendar, reports, imports ─────────────────────────
create table public.compliance_event (
  id            bigint generated always as identity primary key,
  code          text not null,
  title         text not null,
  law           text,
  due_date      date not null,
  owner_role    text,
  status        text not null default 'PLANNED' check (status in ('PLANNED','IN_PROGRESS','DONE')),
  evidence_path text,
  notes         text,
  updated_at    timestamptz not null default now(),
  unique (code, due_date)
);

create table public.report_snapshot (
  id           bigint generated always as identity primary key,
  report_code  text not null,
  company_code text,
  params       jsonb not null,
  data         jsonb not null,
  status       text not null default 'DRAFT' check (status in ('DRAFT','FROZEN')),
  created_by   uuid,
  created_at   timestamptz not null default now(),
  frozen_by    uuid,
  frozen_at    timestamptz
);

create table public.import_batch (
  id            bigint generated always as identity primary key,
  feed          text not null,
  file_name     text,
  source        text not null default 'UPLOAD' check (source in ('UPLOAD','ODATA')),
  row_count     int not null default 0,
  inserted      int not null default 0,
  updated       int not null default 0,
  error_count   int not null default 0,
  control_total numeric(18,2),
  status        text not null default 'RUNNING',
  created_by    uuid,
  created_at    timestamptz not null default now()
);

create table public.import_error (
  id       bigint generated always as identity primary key,
  batch_id bigint not null references public.import_batch(id) on delete cascade,
  row_no   int not null,
  message  text not null,
  payload  jsonb
);

-- ───────────────────────── help & chat ─────────────────────────
create table public.help_article (
  id          text primary key,
  section_no  int not null,
  title       text not null,
  body_md     text not null,
  tags        text[] not null default '{}',
  help_keys   text[] not null default '{}',
  version     int not null default 1,
  reviewed_on date,
  status      text not null default 'PUBLISHED' check (status in ('PUBLISHED','DRAFT')),
  open_point  boolean not null default false,
  search      tsvector generated always as (
                setweight(to_tsvector('english', coalesce(title,'')), 'A') ||
                setweight(to_tsvector('english', coalesce(body_md,'')), 'B')) stored,
  updated_at  timestamptz not null default now()
);
create index on public.help_article using gin (search);
create index on public.help_article using gin (help_keys);

create table public.chat_session (
  id         uuid primary key default gen_random_uuid(),
  user_id    uuid not null,
  title      text,
  created_at timestamptz not null default now()
);

create table public.chat_message (
  id            bigint generated always as identity primary key,
  session_id    uuid not null references public.chat_session(id) on delete cascade,
  user_id       uuid not null,
  role          text not null check (role in ('user','assistant','tool')),
  content       text not null,
  tools_used    jsonb,
  input_tokens  int,
  output_tokens int,
  created_at    timestamptz not null default now()
);
create index on public.chat_message (user_id, created_at);

-- ───────────────────────── audit ─────────────────────────
create table public.audit_log (
  id         bigint generated always as identity primary key,
  table_name text not null,
  record_pk  text,
  action     text not null,
  old_data   jsonb,
  new_data   jsonb,
  changed_by uuid,
  changed_at timestamptz not null default now()
);
create index on public.audit_log (table_name, changed_at desc);
