-- 001: tables and the constraints that protect them.
-- Run the files in this folder once, in number order, in the Supabase SQL editor.

-- People who can sign in. The id matches the Supabase Auth user.
create table profiles (
  id          uuid primary key references auth.users (id) on delete cascade,
  email       text not null,
  full_name   text not null,
  role        text not null default 'viewer' check (role in ('admin', 'it_staff', 'viewer')),
  active      boolean not null default true,
  created_at  timestamptz not null default now()
);

-- "fields" holds the extra fields of a type, for example
-- [{"key":"ram","label":"RAM","type":"select","options":["8 GB","16 GB"],"required":true}]
create table asset_types (
  id           integer generated always as identity primary key,
  name         text not null check (name <> ''),
  code         text not null unique check (code ~ '^[A-Z]{2,5}$'),
  fields       jsonb not null default '[]' check (jsonb_typeof(fields) = 'array'),
  active       boolean not null default true,
  last_number  integer not null default 0
);
create unique index asset_types_name_key on asset_types (lower(name));

create table locations (
  id        integer generated always as identity primary key,
  site      text not null check (site <> ''),
  building  text not null default '',
  floor     text not null default '',
  room      text not null default '',
  active    boolean not null default true
);
create unique index locations_place_key
  on locations (lower(site), lower(building), lower(floor), lower(room));

create table vendors (
  id            integer generated always as identity primary key,
  name          text not null check (name <> ''),
  service_type  text not null default 'both' check (service_type in ('supplier', 'service', 'both')),
  contact_name  text not null default '',
  phone         text not null default '',
  email         text not null default '',
  notes         text not null default '',
  active        boolean not null default true
);
create unique index vendors_name_key on vendors (lower(name));

-- Custodians. They do not need a login.
create table people (
  id             integer generated always as identity primary key,
  employee_code  text not null check (employee_code <> ''),
  full_name      text not null check (full_name <> ''),
  email          text not null default '',
  department     text not null default '',
  active         boolean not null default true
);
create unique index people_employee_code_key on people (lower(employee_code));

create table assets (
  id              integer generated always as identity primary key,
  asset_number    text not null unique,
  type_id         integer not null references asset_types (id),
  make            text not null check (make <> ''),
  model           text not null check (model <> ''),
  serial_number   text not null default '',
  condition       text not null default 'good' check (condition in ('new', 'good', 'fair', 'poor')),
  location_id     integer references locations (id),
  custom_values   jsonb not null default '{}' check (jsonb_typeof(custom_values) = 'object'),
  notes           text not null default '',
  lifecycle       text not null default 'active' check (lifecycle in ('active', 'retired', 'lost')),
  lifecycle_date  date,
  lifecycle_note  text not null default '',
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);
create unique index assets_make_serial_key
  on assets (lower(make), lower(serial_number)) where serial_number <> '';
create index assets_type_idx on assets (type_id);
create index assets_location_idx on assets (location_id);

create table purchases (
  id              integer generated always as identity primary key,
  asset_id        integer not null unique references assets (id),
  vendor_id       integer references vendors (id),
  po_number       text not null default '',
  invoice_number  text not null default '',
  purchase_date   date,
  cost            numeric(14, 2) not null default 0 check (cost >= 0),
  tax             numeric(14, 2) not null default 0 check (tax >= 0),
  total           numeric(15, 2) generated always as (cost + tax) stored,
  warranty_start  date,
  warranty_end    date,
  constraint purchases_warranty_dates check (warranty_end >= warranty_start)
);
create index purchases_vendor_idx on purchases (vendor_id);

create table assignments (
  id                integer generated always as identity primary key,
  asset_id          integer not null references assets (id),
  person_id         integer not null references people (id),
  issued_on         date not null,
  returned_on       date,
  issue_condition   text not null default 'good' check (issue_condition in ('new', 'good', 'fair', 'poor')),
  return_condition  text check (return_condition in ('new', 'good', 'fair', 'poor')),
  notes             text not null default '',
  constraint assignments_dates check (returned_on >= issued_on)
);
-- The database itself guarantees a single current custodian.
create unique index assignments_one_open_key on assignments (asset_id) where returned_on is null;
create index assignments_asset_idx on assignments (asset_id);
create index assignments_person_idx on assignments (person_id);

create table location_moves (
  id                integer generated always as identity primary key,
  asset_id          integer not null references assets (id),
  from_location_id  integer references locations (id),
  to_location_id    integer not null references locations (id),
  moved_on          date not null,
  reason            text not null default ''
);
create index location_moves_asset_idx on location_moves (asset_id);

create table maintenance (
  id          integer generated always as identity primary key,
  asset_id    integer not null references assets (id),
  type        text not null default 'repair' check (type in ('repair', 'preventive', 'upgrade')),
  issue       text not null check (issue <> ''),
  vendor_id   integer references vendors (id),
  parts       text not null default '',
  cost        numeric(14, 2) not null default 0 check (cost >= 0),
  opened_on   date not null,
  closed_on   date,
  resolution  text not null default '',
  constraint maintenance_dates check (closed_on >= opened_on)
);
create index maintenance_asset_idx on maintenance (asset_id);
create index maintenance_vendor_idx on maintenance (vendor_id);

create table attachments (
  id            integer generated always as identity primary key,
  asset_id      integer not null references assets (id),
  category      text not null default 'other' check (category in ('invoice', 'warranty', 'photo', 'other')),
  file_name     text not null,
  mime_type     text not null,
  size_bytes    integer not null,
  storage_path  text not null unique,
  uploaded_by   text not null default '',
  created_at    timestamptz not null default now()
);
create index attachments_asset_idx on attachments (asset_id);

create table audit_log (
  id          bigint generated always as identity primary key,
  at          timestamptz not null default now(),
  actor_id    uuid,
  actor_name  text not null default 'System',
  table_name  text not null,
  record_id   text not null,
  asset_id    integer,
  action      text not null check (action in ('INSERT', 'UPDATE', 'DELETE')),
  old_data    jsonb,
  new_data    jsonb
);
create index audit_log_asset_idx on audit_log (asset_id, id desc);
