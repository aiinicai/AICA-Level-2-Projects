-- ============================================================
-- DRISHTI — MODULE 2b: KARTAVYA TASKS (Delegation + MIS base)
-- Run ONCE after kartavya-vidhi.sql. Expect: Success. No rows returned
-- If the RLS dialog appears: choose "Run without RLS" (RLS is built in)
-- ============================================================

create table kvy.tasks (
  id            bigint generated always as identity primary key,
  title         text not null,
  details       text,
  client_id     bigint references spk.clients(id),
  engagement_id bigint references kvy.engagements(id),
  assigned_to   uuid not null references adm.users(id),
  assigned_by   uuid default auth.uid(),
  due_date      date not null,
  weight        text not null default 'M' check (weight in ('S','M','L')),
  status        text not null default 'open'
                check (status in ('open','done','cancelled')),
  done_at       timestamptz,
  created_at    timestamptz not null default now()
);

-- status transitions: mark done stamps time; reopening clears it;
-- only PC / Admin / Super Admin / assigner may cancel
create or replace function kvy.guard_task() returns trigger
language plpgsql security definer set search_path = kvy, app as $$
declare r text;
begin
  r := app.my_role();
  if new.status = 'done' and old.status <> 'done' then
    new.done_at := now();
  elsif new.status = 'open' then
    new.done_at := null;
  end if;
  if new.status = 'cancelled' and old.status <> 'cancelled' then
    if r not in ('super_admin','admin','process_coordinator')
       and old.assigned_by is distinct from auth.uid() then
      raise exception 'Only the assigner or the Process Coordinator can cancel a task';
    end if;
  end if;
  return new;
end $$;
create trigger guard_task before update on kvy.tasks
  for each row execute function kvy.guard_task();

create or replace function app.can_see_task(p_task bigint)
returns boolean language plpgsql stable security definer
set search_path = kvy, adm, app as $$
declare t record; r text;
begin
  select role into r from adm.users where id = auth.uid() and is_active;
  if r is null or r = 'pending' then return false; end if;
  if r in ('super_admin','admin','process_coordinator') then return true; end if;
  select assigned_to, assigned_by, client_id into t from kvy.tasks where id = p_task;
  if not found then return false; end if;
  if t.assigned_to = auth.uid() or t.assigned_by = auth.uid() then return true; end if;
  if r = 'external' then return false; end if;   -- externals: own tasks only
  if r = 'crm' then return true; end if;          -- CRM coordinates all work status
  if t.client_id is not null then return app.can_see_client(t.client_id); end if;
  return false;
end $$;

alter table kvy.tasks enable row level security;

create policy tasks_read on kvy.tasks for select to authenticated
  using (app.can_see_task(id));
-- who may delegate: SA, Admin, PC, Partner, Manager, CRM (client follow-ups)
create policy tasks_insert on kvy.tasks for insert to authenticated
  with check (app.my_role() in
    ('super_admin','admin','process_coordinator','partner','manager','crm'));
create policy tasks_update on kvy.tasks for update to authenticated
  using (app.can_see_task(id))
  with check (true);

grant select, insert, update on kvy.tasks to authenticated;
grant usage on all sequences in schema kvy to authenticated;
grant execute on function app.can_see_task(bigint) to authenticated;

-- ============================================================
-- MIS SCORING (computed, never typed — demerit model):
--   0 = all tasks done on time. Per allocated task in the month:
--   not done  -> minus (100 / allocated)
--   done late -> minus (50  / allocated)   [half penalty, editable later]
-- The score is computed live in the Drishti screen from this table.
-- ============================================================
