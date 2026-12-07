-- ============================================================
-- DRISHTI — 18: THE FMS ENGINE  (platform, not processes)
--
-- Replicates MIDAP's Flow Management System as a PLATFORM the firm authors
-- its own processes in. No process is hard-coded: no Stat Audit, no ITR, no
-- Tax Audit. The PC builds those on screen, with no cap and no vendor.
--
-- Model, reverse-engineered from the live system on 2 Dec 2026:
--   process -> steps (ordered, conditional) -> typed fields
--      instantiated as  job card (one client) -> job steps -> captured values
--
-- Design decisions worth knowing before you read on:
--   * A step's activation RAISES A KARTAVYA TASK. There is no second task
--     system: delegation, the assignee inbox and the MIS demerit score already
--     exist in kvy.tasks and are reused, so the firm has ONE task list.
--   * The checklist is the step's field set, exactly as MIDAP does it. Vidhi
--     templates can additionally be pinned to a step as the SOP to follow.
--   * Doers are addressed by ROLE or RELATIONSHIP wherever possible, not by
--     name, so a leaver does not break every process.
--
-- Additive and idempotent. Run in Supabase SQL Editor.
-- If the RLS dialog appears: Run without RLS.
-- The SELECT at the end proves it ran.
-- ============================================================

create schema if not exists fms;

-- ---------- 1. REUSABLE LOOKUP LISTS (MIDAP's "Master Table") ----------
-- So "Pass / Fail", "Branch", "Status" etc. are defined once and reused by any
-- field in any process.
create table if not exists fms.master_tables (
  id         bigint generated always as identity primary key,
  code       text unique not null,
  name       text not null,
  is_active  boolean not null default true,
  created_at timestamptz not null default now()
);

create table if not exists fms.master_values (
  id        bigint generated always as identity primary key,
  table_id  bigint not null references fms.master_tables(id) on delete cascade,
  seq       int not null default 0,
  value     text not null,
  is_active boolean not null default true
);

-- ---------- 2. PROCESS (MIDAP "Master FMS") ----------
create table if not exists fms.processes (
  id          bigint generated always as identity primary key,
  code        text unique not null,
  name        text not null,
  description text,
  service_id  bigint references spk.services(id),   -- optional link to Sampark
  pc_id       uuid references adm.users(id),        -- the PC who owns it
  version     int not null default 1,
  is_active   boolean not null default true,
  created_by  uuid default auth.uid(),
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

-- ---------- 3. STEPS ----------
-- doer_mode keeps routing maintainable: address a person by their RELATIONSHIP
-- to the client or by ROLE, so staff changes do not rewrite every process.
create table if not exists fms.steps (
  id                bigint generated always as identity primary key,
  process_id        bigint not null references fms.processes(id) on delete cascade,
  seq               int not null,
  name              text not null,
  instructions      text,
  doer_mode         text not null default 'role'
                    check (doer_mode in ('fixed','role','client_partner','client_manager',
                                         'client_staff','entry_by','conditional')),
  doer_id           uuid references adm.users(id),      -- when doer_mode='fixed'
  doer_role         text,                               -- when doer_mode='role'
  tat_value         numeric not null default 1,
  tat_unit          text not null default 'days' check (tat_unit in ('days','hours','minutes')),
  is_optional       boolean not null default false,
  vidhi_template_id bigint references vdh.templates(id), -- pin an SOP to the step
  created_at        timestamptz not null default now(),
  unique (process_id, seq)
);

-- ---------- 4. FIELDS ON A STEP (this IS the checklist) ----------
create table if not exists fms.step_fields (
  id              bigint generated always as identity primary key,
  step_id         bigint not null references fms.steps(id) on delete cascade,
  seq             int not null default 0,
  label           text not null,
  ftype           text not null default 'text'
                  check (ftype in ('text','longtext','number','date','select',
                                   'multiselect','passfail','checkbox','file','user','client')),
  master_table_id bigint references fms.master_tables(id),  -- options from a lookup list
  options         jsonb,                                    -- or inline options
  is_required     boolean not null default false,
  help_text       text,
  unique (step_id, seq)
);

-- ---------- 5. RULES ----------
-- Conditional doer: on these steps, assign this doer when a field matches.
create table if not exists fms.doer_rules (
  id         bigint generated always as identity primary key,
  process_id bigint not null references fms.processes(id) on delete cascade,
  step_id    bigint references fms.steps(id) on delete cascade,
  field_id   bigint references fms.step_fields(id) on delete cascade,
  operator   text check (operator in ('eq','ne','gt','lt')),
  value      text,
  doer_id    uuid references adm.users(id),
  doer_role  text,
  seq        int not null default 0
);

-- Override TAT: on a step completing, optionally conditioned, skip a later step
-- and/or compute its TAT arithmetically from a captured field value.
create table if not exists fms.tat_rules (
  id             bigint generated always as identity primary key,
  process_id     bigint not null references fms.processes(id) on delete cascade,
  on_step_id     bigint references fms.steps(id) on delete cascade,
  cond_field_id  bigint references fms.step_fields(id) on delete cascade,
  cond_operator  text check (cond_operator in ('eq','ne','gt','lt')),
  cond_value     text,
  action         text not null check (action in ('skip','tat','skip_and_tat')),
  apply_step_id  bigint references fms.steps(id) on delete cascade,
  calc_field_id  bigint references fms.step_fields(id),
  arithmetic     text check (arithmetic in ('add','subtract','multiply','divide')),
  operand_type   text check (operand_type in ('manual','field')),
  operand_value  numeric,
  operand_field_id bigint references fms.step_fields(id),
  output_unit    text check (output_unit in ('days','hours','minutes')),
  output_relation text check (output_relation in ('add','subtract')),
  seq            int not null default 0
);

-- Split: one process hands off to another. Direct is phase 1; the staggered
-- (parent/child balance) and loop variants have their columns reserved here so
-- the schema does not need rewriting later.
create table if not exists fms.splits (
  id             bigint generated always as identity primary key,
  split_type     text not null check (split_type in ('direct','staggered','loop')),
  from_process_id bigint not null references fms.processes(id) on delete cascade,
  to_process_id   bigint references fms.processes(id) on delete cascade,
  trigger_kind   text check (trigger_kind in ('step','field')),
  trigger_step_id bigint references fms.steps(id) on delete cascade,
  trigger_field_id bigint references fms.step_fields(id) on delete cascade,
  operator       text check (operator in ('eq','ne','gt','lt')),
  value          text,
  tat_value      numeric,
  field_map      jsonb,     -- [{from_field_id, to_field_id}, ...]
  balance_config jsonb,     -- staggered: parent/child balance + quantity fields
  prevent_negative boolean not null default false,
  is_active      boolean not null default true
);

-- ---------- 6. JOB CARDS (an instance — MIDAP's work request) ----------
create table if not exists fms.job_counters (
  branch_code text not null,
  fy          text not null,
  last_no     int not null default 0,
  primary key (branch_code, fy)
);

create table if not exists fms.job_cards (
  id              bigint generated always as identity primary key,
  code            text unique,                    -- JOB/KOL/2627/0001, FY-reset (law 6)
  process_id      bigint not null references fms.processes(id),
  client_id       bigint references spk.clients(id),
  engagement_id   bigint references kvy.engagements(id),  -- optional tie to Kartavya
  period          text,                           -- FY, month, quarter — free text
  fy              text,
  due_date        date,
  status          text not null default 'open'
                  check (status in ('open','in_progress','completed','cancelled')),
  current_step_id bigint references fms.steps(id),
  entry_by        uuid default auth.uid(),
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);

create table if not exists fms.job_steps (
  id           bigint generated always as identity primary key,
  job_card_id  bigint not null references fms.job_cards(id) on delete cascade,
  step_id      bigint not null references fms.steps(id),
  seq          int not null,
  doer_id      uuid references adm.users(id),
  status       text not null default 'pending'
               check (status in ('pending','active','done','skipped')),
  due_date     date,
  started_at   timestamptz,
  completed_at timestamptz,
  task_id      bigint references kvy.tasks(id),   -- the Kartavya task this raised
  unique (job_card_id, step_id)
);

create table if not exists fms.job_values (
  id           bigint generated always as identity primary key,
  job_step_id  bigint not null references fms.job_steps(id) on delete cascade,
  field_id     bigint not null references fms.step_fields(id),
  value        text,
  file_path    text,                              -- Supabase Storage, phase 2
  recorded_by  uuid default auth.uid(),
  recorded_at  timestamptz not null default now(),
  unique (job_step_id, field_id)
);

-- ---------- 7. JOB CARD NUMBERING (law 6: FY-reset, never reused) ----------
create or replace function fms.set_job_code() returns trigger
language plpgsql security definer set search_path = fms, spk, public as $$
declare b text; f text; n int; fyc text;
begin
  if new.code is not null and new.code <> '' then return new; end if;
  select branch_code into b from spk.clients where id = new.client_id;
  b := coalesce(b, 'KOL');
  f := coalesce(new.fy, to_char(current_date,'YYYY') || '-' ||
                        to_char(current_date + interval '1 year','YY'));
  insert into fms.job_counters (branch_code, fy, last_no) values (b, f, 1)
  on conflict (branch_code, fy) do update set last_no = fms.job_counters.last_no + 1
  returning last_no into n;
  fyc := substr(f,3,2) || substr(f,6,2);
  new.code := 'JOB/' || b || '/' || fyc || '/' || lpad(n::text,4,'0');
  new.fy := f;
  return new;
end $$;

drop trigger if exists job_code on fms.job_cards;
create trigger job_code before insert on fms.job_cards
  for each row execute function fms.set_job_code();

-- ---------- 8. A STEP GOING ACTIVE RAISES A KARTAVYA TASK ----------
-- The single most important decision in this script. One task list, one MIS.
create or replace function fms.raise_task_for_step() returns trigger
language plpgsql security definer set search_path = fms, kvy, spk, public as $$
declare v_t bigint; v_client bigint; v_proc text; v_step text; v_code text;
begin
  if new.status <> 'active' or coalesce(old.status,'') = 'active' then return new; end if;
  if new.task_id is not null then return new; end if;
  if new.doer_id is null then return new; end if;

  select j.client_id, p.name, j.code into v_client, v_proc, v_code
    from fms.job_cards j join fms.processes p on p.id = j.process_id
   where j.id = new.job_card_id;
  select name into v_step from fms.steps where id = new.step_id;

  insert into kvy.tasks (title, details, client_id, assigned_to, assigned_by,
                         due_date, weight, status)
  values (coalesce(v_proc,'Process') || ' — ' || coalesce(v_step,'Step') ||
          ' (' || coalesce(v_code,'') || ')',
          'Raised automatically by the FMS engine. Complete the step in Drishti to close this task.',
          v_client, new.doer_id, auth.uid(),
          coalesce(new.due_date, current_date + 1), 'M', 'open')
  returning id into v_t;

  new.task_id := v_t;
  new.started_at := coalesce(new.started_at, now());
  return new;
end $$;

drop trigger if exists job_step_raises_task on fms.job_steps;
create trigger job_step_raises_task before update on fms.job_steps
  for each row execute function fms.raise_task_for_step();

-- closing the step closes its task, so the two can never disagree
create or replace function fms.close_task_for_step() returns trigger
language plpgsql security definer set search_path = fms, kvy, public as $$
begin
  if new.status in ('done','skipped') and coalesce(old.status,'') not in ('done','skipped')
     and new.task_id is not null then
    update kvy.tasks set status = 'done' where id = new.task_id and status = 'open';
    new.completed_at := coalesce(new.completed_at, now());
  end if;
  return new;
end $$;

drop trigger if exists job_step_closes_task on fms.job_steps;
create trigger job_step_closes_task before update on fms.job_steps
  for each row execute function fms.close_task_for_step();

-- ---------- 9. VISIBILITY ----------
create or replace function app.can_see_job(p_job bigint)
returns boolean language plpgsql stable security definer
set search_path = fms, spk, adm, app as $$
declare j record; r text;
begin
  r := app.my_role();
  if r is null or r = 'pending' then return false; end if;
  if r in ('super_admin','admin','process_coordinator') then return true; end if;
  select client_id, entry_by into j from fms.job_cards where id = p_job;
  if not found then return false; end if;
  if j.entry_by = auth.uid() then return true; end if;
  if exists (select 1 from fms.job_steps s
              where s.job_card_id = p_job and s.doer_id = auth.uid()) then return true; end if;
  if j.client_id is not null then return app.can_see_client(j.client_id); end if;
  return false;
end $$;

-- ---------- 10. RLS ----------
alter table fms.master_tables enable row level security;
alter table fms.master_values enable row level security;
alter table fms.processes     enable row level security;
alter table fms.steps         enable row level security;
alter table fms.step_fields   enable row level security;
alter table fms.doer_rules    enable row level security;
alter table fms.tat_rules     enable row level security;
alter table fms.splits        enable row level security;
alter table fms.job_counters  enable row level security;
alter table fms.job_cards     enable row level security;
alter table fms.job_steps     enable row level security;
alter table fms.job_values    enable row level security;

-- Process DESIGN is readable by everyone internal, editable by SA/Admin/PC/Partner.
do $$
declare t text;
begin
  foreach t in array array['master_tables','master_values','processes','steps',
                           'step_fields','doer_rules','tat_rules','splits']
  loop
    execute format(
      'create policy %1$s_read on fms.%1$s for select to authenticated
         using (app.my_role() is not null and app.my_role() not in (''pending'',''external''))', t);
    execute format(
      'create policy %1$s_write on fms.%1$s for all to authenticated
         using (app.my_role() in (''super_admin'',''admin'',''process_coordinator'',''partner''))
         with check (app.my_role() in (''super_admin'',''admin'',''process_coordinator'',''partner''))', t);
  end loop;
exception when duplicate_object then null;
end $$;

create policy jobs_read on fms.job_cards for select to authenticated
  using (app.can_see_job(id));
create policy jobs_write on fms.job_cards for insert to authenticated
  with check (app.my_role() not in ('pending','external'));
create policy jobs_edit on fms.job_cards for update to authenticated
  using (app.can_see_job(id)) with check (true);

create policy jobsteps_read on fms.job_steps for select to authenticated
  using (app.can_see_job(job_card_id));
create policy jobsteps_write on fms.job_steps for insert to authenticated
  with check (app.can_see_job(job_card_id));
create policy jobsteps_edit on fms.job_steps for update to authenticated
  using (app.can_see_job(job_card_id)) with check (true);

create policy jobvals_read on fms.job_values for select to authenticated
  using (exists (select 1 from fms.job_steps s
                  where s.id = job_step_id and app.can_see_job(s.job_card_id)));
create policy jobvals_write on fms.job_values for all to authenticated
  using (exists (select 1 from fms.job_steps s
                  where s.id = job_step_id and app.can_see_job(s.job_card_id)))
  with check (exists (select 1 from fms.job_steps s
                  where s.id = job_step_id and app.can_see_job(s.job_card_id)));

create policy jobcounters_read on fms.job_counters for select to authenticated
  using (app.my_role() is not null);

-- ---------- 11. GRANTS ----------
grant usage on schema fms to authenticated;
grant select, insert, update, delete on fms.master_tables to authenticated;
grant select, insert, update, delete on fms.master_values to authenticated;
grant select, insert, update, delete on fms.processes     to authenticated;
grant select, insert, update, delete on fms.steps         to authenticated;
grant select, insert, update, delete on fms.step_fields   to authenticated;
grant select, insert, update, delete on fms.doer_rules    to authenticated;
grant select, insert, update, delete on fms.tat_rules     to authenticated;
grant select, insert, update, delete on fms.splits        to authenticated;
grant select, insert, update          on fms.job_cards    to authenticated;
grant select, insert, update          on fms.job_steps    to authenticated;
grant select, insert, update, delete  on fms.job_values   to authenticated;
grant select                          on fms.job_counters to authenticated;
grant usage on all sequences in schema fms to authenticated;
grant execute on function app.can_see_job(bigint) to authenticated;

-- ---------- 12. ONE STARTER LOOKUP LIST (not a process) ----------
insert into fms.master_tables (code, name)
values ('PASSFAIL','Pass / Fail')
on conflict (code) do nothing;
insert into fms.master_values (table_id, seq, value)
select id, 1, 'Pass' from fms.master_tables where code='PASSFAIL'
  and not exists (select 1 from fms.master_values v join fms.master_tables t on t.id=v.table_id
                   where t.code='PASSFAIL' and v.value='Pass');
insert into fms.master_values (table_id, seq, value)
select id, 2, 'Fail' from fms.master_tables where code='PASSFAIL'
  and not exists (select 1 from fms.master_values v join fms.master_tables t on t.id=v.table_id
                   where t.code='PASSFAIL' and v.value='Fail');

-- ---------- PROOF IT RAN ----------
notify pgrst, 'reload schema';
select
  (select count(*) from information_schema.tables where table_schema='fms') as fms_tables,
  to_regclass('fms.job_cards')::text  as job_cards,
  to_regclass('fms.steps')::text      as steps,
  (select count(*) from fms.master_values) as starter_lookup_values;

-- ============================================================
-- END. Next: the FMS Builder screen, then Raise Work Request,
-- then the Job Card runner. No process is defined here by design —
-- the PC authors them on screen.
-- ============================================================
