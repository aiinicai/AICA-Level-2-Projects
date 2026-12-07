-- ============================================================
-- DRISHTI — MODULE 1: SAMPARK (Client Master + Relationship 360)
-- R Harlalka & Co. · Run ONCE in Supabase SQL Editor
-- Expected output: "Success. No rows returned"
-- Prerequisite: Phase 0 already deployed.
-- ============================================================

create schema if not exists spk;

-- ---------- 1. GROUPS (the BHAG is counted here) ----------
create sequence spk.group_seq;

create table spk.groups (
  id         bigint generated always as identity primary key,
  code       text unique,
  name       text not null,
  remarks    text,
  created_by uuid default auth.uid(),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create or replace function spk.set_group_code() returns trigger
language plpgsql security definer set search_path = spk as $$
begin
  if new.code is null or new.code = '' then
    new.code := 'RHC-G-' || lpad(nextval('spk.group_seq')::text, 4, '0');
  end if;
  return new;
end $$;
create trigger group_code before insert on spk.groups
  for each row execute function spk.set_group_code();

-- ---------- 2. CLIENTS (one row = one PAN; permanent code) ----------
create table spk.code_counters (
  branch_code text primary key,
  last_no     int not null default 0
);

create table spk.clients (
  id            bigint generated always as identity primary key,
  code          text unique,
  name          text not null,
  pan           text,
  constitution  text not null default 'Individual'
                check (constitution in ('Individual','HUF','Partnership Firm','LLP',
                       'Private Limited','Public Limited','Trust','AOP/BOI','Society','Other')),
  status        text not null default 'prospect'
                check (status in ('prospect','active','dormant','exited')),
  group_id      bigint references spk.groups(id),
  branch_code   text not null references adm.branches(code),
  partner_id    uuid references adm.users(id),
  staff_id      uuid references adm.users(id),
  dob_or_incorp date,
  tan           text,
  cin           text,
  udyam         text,
  email         text,
  phone         text,
  address       text,
  city          text,
  state         text,
  pincode       text,
  remarks       text,
  created_by    uuid default auth.uid(),
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);

-- PAN unique when present (prospects may not have shared PAN yet)
create unique index clients_pan_unique on spk.clients (upper(pan))
  where pan is not null and pan <> '';

create or replace function spk.set_client_code() returns trigger
language plpgsql security definer set search_path = spk as $$
declare n int;
begin
  if new.code is null or new.code = '' then
    insert into spk.code_counters (branch_code, last_no)
    values (new.branch_code, 1)
    on conflict (branch_code) do update set last_no = spk.code_counters.last_no + 1
    returning last_no into n;
    new.code := 'RHC-' || new.branch_code || '-' || lpad(n::text, 5, '0');
  end if;
  new.pan := nullif(upper(trim(coalesce(new.pan,''))), '');
  return new;
end $$;
create trigger client_code before insert on spk.clients
  for each row execute function spk.set_client_code();

create or replace function spk.touch_updated() returns trigger
language plpgsql as $$
begin new.updated_at := now(); return new; end $$;
create trigger clients_touch before update on spk.clients
  for each row execute function spk.touch_updated();
create trigger groups_touch before update on spk.groups
  for each row execute function spk.touch_updated();

-- ---------- 3. GSTINs (multiple per PAN) ----------
create table spk.gstins (
  id         bigint generated always as identity primary key,
  client_id  bigint not null references spk.clients(id) on delete cascade,
  gstin      text not null unique,
  state      text,
  is_primary boolean not null default false,
  created_at timestamptz not null default now()
);

-- ---------- 4. CONTACTS (multiple per client, one primary) ----------
create table spk.contacts (
  id          bigint generated always as identity primary key,
  client_id   bigint not null references spk.clients(id) on delete cascade,
  name        text not null,
  designation text,
  phone       text,
  email       text,
  is_primary  boolean not null default false,
  created_at  timestamptz not null default now()
);

-- ---------- 5. SERVICE MASTER (editable from screen, never from code) ----------
create table spk.services (
  id          bigint generated always as identity primary key,
  code        text unique not null,
  name        text not null,
  periodicity text not null default 'annual'
              check (periodicity in ('monthly','quarterly','annual','event')),
  is_active   boolean not null default true
);

insert into spk.services (code, name, periodicity) values
  ('STATAUD','Statutory Audit','annual'),
  ('INTAUD','Internal Audit','annual'),
  ('TAXAUD','Tax Audit','annual'),
  ('ITR','Income Tax Return','annual'),
  ('GSTM','GST Returns — Monthly','monthly'),
  ('GSTQ','GST Returns — Quarterly','quarterly'),
  ('TDSQ','TDS Returns','quarterly'),
  ('ROCA','ROC Annual Filing','annual'),
  ('ROCE','ROC Event-based Filing','event'),
  ('CERT','Certification Work','event'),
  ('BKPG','Bookkeeping / Accounting','monthly'),
  ('ADV','Advisory / Consultation','event');

-- ---------- 6. CLIENT ↔ SERVICE MAPPING (Kartavya's seed) ----------
create table spk.client_services (
  id         bigint generated always as identity primary key,
  client_id  bigint not null references spk.clients(id) on delete cascade,
  service_id bigint not null references spk.services(id),
  start_date date not null default current_date,
  end_date   date,
  unique (client_id, service_id)
);

-- ---------- 7. NOTES (the relationship timeline) ----------
create table spk.notes (
  id               bigint generated always as identity primary key,
  client_id        bigint references spk.clients(id) on delete cascade,
  group_id         bigint references spk.groups(id) on delete cascade,
  note_type        text not null default 'general'
                   check (note_type in ('general','conversation','document_pending','follow_up')),
  body             text not null,
  next_action_date date,
  created_by       uuid default auth.uid(),
  created_at       timestamptz not null default now(),
  check (client_id is not null or group_id is not null)
);

-- ---------- 8. CREDENTIALS VAULT (view-logged, tightly gated) ----------
create table spk.credentials (
  id         bigint generated always as identity primary key,
  client_id  bigint not null references spk.clients(id) on delete cascade,
  portal     text not null,          -- e.g. Income Tax, GST, MCA, TRACES, EPFO
  login_id   text not null,
  password   text not null,
  remarks    text,
  updated_by uuid default auth.uid(),
  updated_at timestamptz not null default now()
);

create table spk.credential_views (
  id            bigint generated always as identity primary key,
  credential_id bigint not null references spk.credentials(id) on delete cascade,
  viewed_by     uuid default auth.uid(),
  viewed_at     timestamptz not null default now()
);

-- ---------- 9. STAFF DIRECTORY VIEW (names for dropdowns, safely) ----------
create or replace view spk.directory as
  select id, full_name, role, branch_code
  from adm.users
  where is_active and role not in ('pending');

-- ---------- 10. VISIBILITY FUNCTIONS ----------
create or replace function app.can_see_client(p_client bigint)
returns boolean language plpgsql stable security definer
set search_path = spk, adm, app as $$
declare r text; b text; c record;
begin
  select role, branch_code into r, b
    from adm.users where id = auth.uid() and is_active;
  if r is null or r in ('pending','external') then return false; end if;
  if r in ('super_admin','admin','process_coordinator','crm') then return true; end if;
  select branch_code, partner_id, staff_id into c
    from spk.clients where id = p_client;
  if not found then return false; end if;
  if r in ('partner','manager') then
    return c.branch_code = b or c.partner_id = auth.uid()
           or app.my_flag('client_visibility') = 'all_branches';
  end if;
  if r = 'staff' then
    return c.staff_id = auth.uid();
  end if;
  return false;
end $$;

create or replace function app.can_see_credentials(p_client bigint)
returns boolean language plpgsql stable security definer
set search_path = spk, adm, app as $$
declare r text; c record;
begin
  select role into r from adm.users where id = auth.uid() and is_active;
  if r = 'super_admin' then return true; end if;
  select partner_id, staff_id into c from spk.clients where id = p_client;
  if not found then return false; end if;
  return c.partner_id = auth.uid() or c.staff_id = auth.uid();
end $$;

-- ---------- 11. ROW-LEVEL SECURITY ----------
alter table spk.groups           enable row level security;
alter table spk.clients          enable row level security;
alter table spk.gstins           enable row level security;
alter table spk.contacts         enable row level security;
alter table spk.services         enable row level security;
alter table spk.client_services  enable row level security;
alter table spk.notes            enable row level security;
alter table spk.credentials      enable row level security;
alter table spk.credential_views enable row level security;
alter table spk.code_counters    enable row level security;

-- internal = any active role except pending/external
create policy groups_read on spk.groups for select to authenticated
  using (app.my_role() not in ('pending','external') and app.my_role() is not null);
create policy groups_write on spk.groups for insert to authenticated
  with check (app.my_role() in ('super_admin','admin','partner','crm'));
create policy groups_edit on spk.groups for update to authenticated
  using (app.my_role() in ('super_admin','admin','partner','crm'))
  with check (app.my_role() in ('super_admin','admin','partner','crm'));

create policy clients_read on spk.clients for select to authenticated
  using (app.can_see_client(id));
create policy clients_insert on spk.clients for insert to authenticated
  with check (
    app.my_role() in ('super_admin','admin','crm')
    or (app.my_role() = 'partner' and branch_code = app.my_branch())
  );
create policy clients_update on spk.clients for update to authenticated
  using (
    app.my_role() in ('super_admin','admin','crm')
    or (app.my_role() = 'partner' and branch_code = app.my_branch())
  )
  with check (
    app.my_role() in ('super_admin','admin','crm')
    or (app.my_role() = 'partner' and branch_code = app.my_branch())
  );

-- child tables follow the parent client
create policy gstins_read on spk.gstins for select to authenticated
  using (app.can_see_client(client_id));
create policy gstins_write on spk.gstins for insert to authenticated
  with check (app.can_see_client(client_id)
    and app.my_role() in ('super_admin','admin','crm','partner','manager'));

create policy contacts_read on spk.contacts for select to authenticated
  using (app.can_see_client(client_id));
create policy contacts_write on spk.contacts for insert to authenticated
  with check (app.can_see_client(client_id)
    and app.my_role() in ('super_admin','admin','crm','partner','manager'));

create policy services_read on spk.services for select to authenticated
  using (app.my_role() not in ('pending','external'));
create policy services_write on spk.services for all to authenticated
  using (app.my_role() in ('super_admin','admin'))
  with check (app.my_role() in ('super_admin','admin'));

create policy cs_read on spk.client_services for select to authenticated
  using (app.can_see_client(client_id));
create policy cs_write on spk.client_services for insert to authenticated
  with check (app.can_see_client(client_id)
    and app.my_role() in ('super_admin','admin','crm','partner','manager'));
create policy cs_end on spk.client_services for update to authenticated
  using (app.can_see_client(client_id)
    and app.my_role() in ('super_admin','admin','crm','partner','manager'))
  with check (app.can_see_client(client_id));
create policy cs_del on spk.client_services for delete to authenticated
  using (app.can_see_client(client_id)
    and app.my_role() in ('super_admin','admin','crm','partner','manager'));

-- notes: anyone who can see the client may read & add; group notes = internal
create policy notes_read on spk.notes for select to authenticated
  using (
    (client_id is not null and app.can_see_client(client_id))
    or (client_id is null and app.my_role() not in ('pending','external'))
  );
create policy notes_write on spk.notes for insert to authenticated
  with check (
    app.my_role() not in ('pending','external')
    and (client_id is null or app.can_see_client(client_id))
  );
create policy notes_edit on spk.notes for update to authenticated
  using (created_by = auth.uid() or app.my_role() = 'super_admin')
  with check (created_by = auth.uid() or app.my_role() = 'super_admin');

-- credentials: partner of client + assigned staff + super admin; all views logged
create policy cred_read on spk.credentials for select to authenticated
  using (app.can_see_credentials(client_id));
create policy cred_write on spk.credentials for insert to authenticated
  with check (app.can_see_credentials(client_id));
create policy cred_edit on spk.credentials for update to authenticated
  using (app.can_see_credentials(client_id))
  with check (app.can_see_credentials(client_id));

create policy credview_log on spk.credential_views for insert to authenticated
  with check (exists (
    select 1 from spk.credentials c
    where c.id = credential_id and app.can_see_credentials(c.client_id)));
create policy credview_read on spk.credential_views for select to authenticated
  using (app.my_role() = 'super_admin');

-- ---------- 12. GRANTS ----------
grant usage on schema spk to authenticated;
grant select, insert, update          on spk.groups           to authenticated;
grant select, insert, update          on spk.clients          to authenticated;
grant select, insert                  on spk.gstins           to authenticated;
grant select, insert                  on spk.contacts         to authenticated;
grant select, insert, update          on spk.services         to authenticated;
grant select, insert, update, delete  on spk.client_services  to authenticated;
grant select, insert, update          on spk.notes            to authenticated;
grant select, insert, update          on spk.credentials      to authenticated;
grant select, insert                  on spk.credential_views to authenticated;
grant select on spk.directory to authenticated;
grant usage on all sequences in schema spk to authenticated;
grant execute on function app.can_see_client(bigint)      to authenticated;
grant execute on function app.can_see_credentials(bigint) to authenticated;

-- ============================================================
-- END OF SAMPARK. Now: Settings → API → Exposed schemas → add spk
-- Then upload the new drishti.html (replaces the old one).
-- ============================================================
