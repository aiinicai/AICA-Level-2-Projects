-- ============================================================
-- DRISHTI — PHASE 0: IDENTITY BEFORE ANYTHING
-- R Harlalka & Co. · One Firm. One View.
-- Run this ONCE in: Supabase Dashboard → SQL Editor → New query
-- Expected final output: "Success. No rows returned"
-- ============================================================

-- ---------- 1. SCHEMAS ----------
-- adm  = administration (users, roles, branches, audit)
-- app  = internal helper functions used by security policies
create schema if not exists adm;
create schema if not exists app;

-- ---------- 2. BRANCH MASTER ----------
create table adm.branches (
  code        text primary key,          -- KOL, DEL, PAT, GUW, JBL
  name        text not null,
  city        text not null,
  is_active   boolean not null default true,
  created_at  timestamptz not null default now()
);

insert into adm.branches (code, name, city) values
  ('KOL', 'Kolkata (Head Office)', 'Kolkata'),
  ('DEL', 'New Delhi Branch',      'New Delhi'),
  ('PAT', 'Patna Branch',          'Patna'),
  ('GUW', 'Guwahati Branch',       'Guwahati'),
  ('JBL', 'Jabalpur Branch',       'Jabalpur');

-- ---------- 3. USERS TABLE (the heart of Phase 0) ----------
-- Eight roles as agreed. 'pending' = invited but not yet granted a role.
-- flags = the permission-flag system (fee_visibility, pc_scope, etc.)
--         so rights can be opened later WITHOUT any rebuild.
create table adm.users (
  id          uuid primary key references auth.users(id) on delete cascade,
  email       text unique not null,
  full_name   text not null default '',
  role        text not null default 'pending'
              check (role in ('pending','super_admin','admin',
                              'process_coordinator','crm','partner',
                              'manager','staff','external')),
  branch_code text references adm.branches(code),
  flags       jsonb not null default '{}'::jsonb,
  is_active   boolean not null default true,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

comment on column adm.users.flags is
  'Permission flags. Examples: {"fee_visibility":"all_branches"} for a partner you later open fees to; {"pc_scope":"own_branch"} for a branch-level Process Coordinator.';

-- ---------- 4. AUTO-CREATE PROFILE WHEN A USER IS INVITED ----------
-- When you add a user in Authentication → Users, this creates their
-- adm.users row automatically with role 'pending' (no access until
-- you assign a role). Invitation-only by design: no self-signup.
create or replace function adm.handle_new_auth_user()
returns trigger
language plpgsql security definer set search_path = adm, public
as $$
begin
  insert into adm.users (id, email, full_name)
  values (new.id, lower(new.email),
          coalesce(new.raw_user_meta_data->>'full_name',''))
  on conflict (id) do nothing;
  return new;
end $$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function adm.handle_new_auth_user();

-- ---------- 5. HELPER FUNCTIONS (used by every security policy) ----------
create or replace function app.my_role()
returns text language sql stable security definer set search_path = adm
as $$ select role from adm.users where id = auth.uid() and is_active $$;

create or replace function app.my_branch()
returns text language sql stable security definer set search_path = adm
as $$ select branch_code from adm.users where id = auth.uid() and is_active $$;

create or replace function app.my_flag(p_flag text)
returns text language sql stable security definer set search_path = adm
as $$ select flags->>p_flag from adm.users where id = auth.uid() and is_active $$;

-- ---------- 6. AUDIT LOG (every admin action is recorded) ----------
create table adm.audit_log (
  id      bigint generated always as identity primary key,
  actor   uuid,
  action  text not null,
  target  text,
  detail  jsonb,
  at      timestamptz not null default now()
);

-- ---------- 7. GUARD TRIGGER ----------
-- Rules enforced in the database, not just the screen:
--   * An Admin can never touch Admin or Super Admin accounts
--   * An Admin can never promote anyone to Admin or Super Admin
--   * Every change to a user is written to the audit log
create or replace function adm.guard_user_changes()
returns trigger
language plpgsql security definer set search_path = adm, app, public
as $$
declare v_actor_role text;
begin
  v_actor_role := app.my_role();

  if v_actor_role = 'admin' then
    if old.role in ('admin','super_admin') then
      raise exception 'Admins cannot modify Admin or Super Admin accounts';
    end if;
    if new.role in ('admin','super_admin') then
      raise exception 'Only the Super Admin can grant Admin rights';
    end if;
  end if;

  new.updated_at := now();

  insert into adm.audit_log (actor, action, target, detail)
  values (auth.uid(), 'user_update', old.email,
          jsonb_build_object(
            'role',   jsonb_build_object('from', old.role,        'to', new.role),
            'branch', jsonb_build_object('from', old.branch_code, 'to', new.branch_code),
            'active', jsonb_build_object('from', old.is_active,   'to', new.is_active),
            'flags',  jsonb_build_object('from', old.flags,       'to', new.flags)));
  return new;
end $$;

drop trigger if exists guard_user_changes on adm.users;
create trigger guard_user_changes
  before update on adm.users
  for each row execute function adm.guard_user_changes();

-- ---------- 8. ROW-LEVEL SECURITY ----------
alter table adm.branches  enable row level security;
alter table adm.users     enable row level security;
alter table adm.audit_log enable row level security;

-- BRANCHES: every logged-in user may read; only Super Admin/Admin manage
create policy branches_read_all on adm.branches
  for select to authenticated using (true);
create policy branches_manage on adm.branches
  for all to authenticated
  using (app.my_role() in ('super_admin','admin'))
  with check (app.my_role() in ('super_admin','admin'));

-- USERS: everyone reads their own row
create policy users_read_own on adm.users
  for select to authenticated using (id = auth.uid());
-- Super Admin and Admin read all rows
create policy users_read_admin on adm.users
  for select to authenticated
  using (app.my_role() in ('super_admin','admin'));
-- Super Admin may update anyone; Admin may update too
-- (the guard trigger blocks Admin from touching Admin/Super rows)
create policy users_update_admins on adm.users
  for update to authenticated
  using (app.my_role() in ('super_admin','admin'))
  with check (app.my_role() in ('super_admin','admin'));

-- AUDIT LOG: Super Admin reads; nobody writes directly (trigger only)
create policy audit_read_super on adm.audit_log
  for select to authenticated using (app.my_role() = 'super_admin');

-- ---------- 9. GRANTS (what the browser role may even attempt) ----------
grant usage on schema adm to authenticated;
grant usage on schema app to authenticated;
grant select                 on adm.branches  to authenticated;
grant select, update         on adm.users     to authenticated;
grant select                 on adm.audit_log to authenticated;
grant execute on function app.my_role()        to authenticated;
grant execute on function app.my_branch()      to authenticated;
grant execute on function app.my_flag(text)    to authenticated;

-- ============================================================
-- END OF PHASE 0 STRUCTURE.
-- After running this, follow deploy steps 2–5 (exposed schema,
-- disable signups, add yourself as a user, bootstrap Super Admin).
-- ============================================================
