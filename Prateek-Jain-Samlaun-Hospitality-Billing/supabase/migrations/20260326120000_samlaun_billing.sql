-- Samlaun F&B billing schema (replaces Google Sheets tabs for web)
-- Hybrid: indexed keys + jsonb `data` holding the full Sheet-shaped row.

create extension if not exists "pgcrypto";

create table if not exists settings (
  key text primary key,
  value text not null default '',
  note text not null default '',
  updated_at timestamptz not null default now()
);

create table if not exists menu_items (
  item_code text primary key,
  category text not null default '',
  item_name text not null default '',
  rate text not null default '',
  tax_type text not null default 'GST',
  active text not null default 'Yes',
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create table if not exists guests (
  guest_id text primary key,
  guest_name text not null default '',
  room_no text not null default '',
  mobile text not null default '',
  status text not null default 'Walk-in',
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);
create index if not exists guests_mobile_idx on guests (mobile);
create index if not exists guests_name_idx on guests (guest_name);

create table if not exists party_references (
  reference_name text primary key,
  commission_pct text not null default '0',
  mobile text not null default '',
  active text not null default 'Yes',
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create table if not exists invoices (
  invoice_no text primary key,
  inv_date text not null default '',
  guest_id text not null default '',
  guest_name text not null default '',
  mobile text not null default '',
  table_no text not null default '',
  status text not null default 'Open',
  payment_status text not null default 'Pending',
  grand_total text not null default '0',
  balance text not null default '0',
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);
create index if not exists invoices_date_idx on invoices (inv_date);
create index if not exists invoices_guest_idx on invoices (guest_id);
create index if not exists invoices_payment_idx on invoices (payment_status);

create table if not exists invoice_items (
  id bigserial primary key,
  invoice_no text not null references invoices (invoice_no) on delete cascade,
  item_code text not null default '',
  item_name text not null default '',
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);
create index if not exists invoice_items_inv_idx on invoice_items (invoice_no);

create table if not exists receipts (
  receipt_no text primary key,
  rc_date text not null default '',
  guest_id text not null default '',
  guest_name text not null default '',
  table_no text not null default '',
  type text not null default 'Advance',
  total text not null default '0',
  unadjusted text not null default '0',
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);
create index if not exists receipts_guest_idx on receipts (guest_id);

create table if not exists adjustments (
  adj_id text primary key,
  receipt_no text not null default '',
  invoice_no text not null default '',
  guest_name text not null default '',
  amount text not null default '0',
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);
create index if not exists adjustments_inv_idx on adjustments (invoice_no);
create index if not exists adjustments_rc_idx on adjustments (receipt_no);

create table if not exists kots (
  kot_no text primary key,
  kot_date text not null default '',
  guest_id text not null default '',
  guest_name text not null default '',
  mobile text not null default '',
  table_no text not null default '',
  status text not null default 'Open',
  invoice_no text not null default '',
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);
create index if not exists kots_status_idx on kots (status);

create table if not exists kot_items (
  id bigserial primary key,
  kot_no text not null references kots (kot_no) on delete cascade,
  item_code text not null default '',
  item_name text not null default '',
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);
create index if not exists kot_items_kot_idx on kot_items (kot_no);

create table if not exists app_users (
  username text primary key,
  role text not null default 'staff',
  active text not null default 'Yes',
  password_hash text not null default '',
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create table if not exists audit_log (
  id bigserial primary key,
  log_time text not null default '',
  username text not null default '',
  action text not null default '',
  record text not null default '',
  old_data text not null default '',
  new_data text not null default '',
  created_at timestamptz not null default now()
);

-- Service role from FastAPI bypasses RLS; keep RLS on for anon/authenticated.
alter table settings enable row level security;
alter table menu_items enable row level security;
alter table guests enable row level security;
alter table party_references enable row level security;
alter table invoices enable row level security;
alter table invoice_items enable row level security;
alter table receipts enable row level security;
alter table adjustments enable row level security;
alter table kots enable row level security;
alter table kot_items enable row level security;
alter table app_users enable row level security;
alter table audit_log enable row level security;

-- Required for PostgREST (sb_secret_ / service_role). Without these → 42501 permission denied.
grant usage on schema public to anon, authenticated, service_role;
grant all on table
  settings, menu_items, guests, party_references, invoices, invoice_items,
  receipts, adjustments, kots, kot_items, app_users, audit_log
  to service_role;
grant all on all sequences in schema public to service_role;
