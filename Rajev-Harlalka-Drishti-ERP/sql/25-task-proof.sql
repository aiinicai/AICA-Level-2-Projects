-- ============================================================
-- DRISHTI -- 25: PROOF OF WORK WHEN A TASK IS CLOSED
--
-- Until now "Mark Done" was one click and nothing else. The MIS counted it,
-- the task went green, and there was no record of WHAT was done. This script
-- makes a closing note compulsory and lets the doer attach files as evidence.
--
-- Three separate things, in order of importance:
--
--  1. A delegated task cannot go to 'done' without a note. Enforced in the
--     database, not the screen -- a rule that only lives in the browser is
--     not a control, it is a suggestion.
--
--  2. A task raised by the FMS engine can no longer be closed from the task
--     list at all. Those tasks belong to a job card step; closing the task
--     directly used to mark it done while the job card sat frozen on that
--     step forever. The two are now impossible to disagree: you clear the
--     step, and the step closes its own task.
--
--  3. Attachments. A private bucket, one folder per task, same visibility
--     rule as the task itself.
--
-- Everything in this script is ASCII on purpose. Script 18 went in with a
-- mangled dash (you can see it in the task list as "ITR-1 (Sahaj) .Aei Client
-- Onboarding"), which is what happens when a long dash survives the trip
-- through the clipboard badly. Section 2 repairs the titles already stored.
--
-- Additive and safe to re-run. Run in the Supabase SQL Editor.
-- ============================================================

-- ---------- 1. THE COLUMNS ----------
alter table kvy.tasks
  add column if not exists done_note   text,
  add column if not exists done_by     uuid references adm.users(id),
  add column if not exists job_step_id bigint references fms.job_steps(id);

comment on column kvy.tasks.done_note is
  'What the doer says was done. Compulsory for delegated tasks; FMS tasks carry their evidence on the step instead.';
comment on column kvy.tasks.job_step_id is
  'Set when the FMS engine raised this task. Non-null means: close the step, not the task.';

create index if not exists tasks_job_step_idx on kvy.tasks (job_step_id);

-- ---------- 2. BACKFILL AND REPAIR ----------
-- which step raised which task
update kvy.tasks t
   set job_step_id = js.id
  from fms.job_steps js
 where js.task_id = t.id and t.job_step_id is null;

-- rebuild any title that carries a character the clipboard mangled
update kvy.tasks t
   set title = coalesce(p.name,'Process') || ' - ' || coalesce(s.name,'Step') ||
               ' (' || coalesce(j.code,'') || ')'
  from fms.job_steps js
  join fms.job_cards j on j.id = js.job_card_id
  join fms.processes p on p.id = j.process_id
  join fms.steps     s on s.id = js.step_id
 where js.task_id = t.id
   and t.title ~ '[^\x20-\x7E]';

-- ---------- 3. THE FMS ENGINE RECORDS THE STEP IT RAISED FROM ----------
-- Same function as script 18, with two changes: job_step_id is stamped on the
-- task, and the title is built with an ordinary hyphen.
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
                         due_date, weight, status, job_step_id)
  values (coalesce(v_proc,'Process') || ' - ' || coalesce(v_step,'Step') ||
          ' (' || coalesce(v_code,'') || ')',
          'Raised by the FMS engine. Open the job card and clear the step - that is what closes this task.',
          v_client, new.doer_id, auth.uid(),
          coalesce(new.due_date, current_date + 1), 'M', 'open', new.id)
  returning id into v_t;

  new.task_id := v_t;
  new.started_at := coalesce(new.started_at, now());
  return new;
end $$;

-- ---------- 4. THE STEP ANNOUNCES ITSELF WHEN IT CLOSES ITS TASK ----------
-- The guard below refuses to close an FMS task. This flag is how the engine
-- says "it is me, the step is genuinely cleared". It is transaction-local, so
-- it cannot leak into anybody else's session.
create or replace function fms.close_task_for_step() returns trigger
language plpgsql security definer set search_path = fms, kvy, public as $$
begin
  if new.status in ('done','skipped') and coalesce(old.status,'') not in ('done','skipped')
     and new.task_id is not null then
    perform set_config('drishti.step_closing', '1', true);
    update kvy.tasks set status = 'done' where id = new.task_id and status = 'open';
    new.completed_at := coalesce(new.completed_at, now());
  end if;
  return new;
end $$;

-- ---------- 5. THE GUARD ----------
-- Replaces the one from script 05. Everything it did before still happens;
-- the proof rules are added on top.
create or replace function kvy.guard_task() returns trigger
language plpgsql security definer set search_path = kvy, app, public as $$
declare r text;
begin
  r := app.my_role();

  if new.status = 'done' and old.status <> 'done' then

    -- an FMS task is closed BY ITS STEP, never from the task list
    if new.job_step_id is not null
       and coalesce(current_setting('drishti.step_closing', true), '') <> '1' then
      raise exception
        'This task belongs to a job card step. Open it in Kartavya - Work and clear the step there; the flow closes the task itself.';
    end if;

    -- a delegated task needs the doer to say what was done
    if new.job_step_id is null and length(coalesce(btrim(new.done_note), '')) < 5 then
      raise exception
        'Say what was done before closing the task. A completion note is required.';
    end if;

    new.done_at := now();
    new.done_by := coalesce(new.done_by, auth.uid());

  elsif new.status = 'open' then
    -- reopened: the old proof no longer describes the task's state
    new.done_at   := null;
    new.done_by   := null;
    new.done_note := null;
  end if;

  if new.status = 'cancelled' and old.status <> 'cancelled' then
    if r not in ('super_admin','admin','process_coordinator')
       and old.assigned_by is distinct from auth.uid() then
      raise exception 'Only the assigner or the Process Coordinator can cancel a task';
    end if;
  end if;

  return new;
end $$;

-- ---------- 6. THE ATTACHMENTS TABLE ----------
create table if not exists kvy.task_files (
  id          bigint generated always as identity primary key,
  task_id     bigint not null references kvy.tasks(id) on delete cascade,
  path        text   not null,
  filename    text   not null,
  size_bytes  bigint,
  uploaded_by uuid   default auth.uid() references adm.users(id),
  uploaded_at timestamptz not null default now()
);
create index if not exists task_files_task_idx on kvy.task_files (task_id);

alter table kvy.task_files enable row level security;

do $$
begin
  drop policy if exists task_files_read   on kvy.task_files;
  drop policy if exists task_files_insert on kvy.task_files;
  drop policy if exists task_files_delete on kvy.task_files;

  create policy task_files_read on kvy.task_files for select to authenticated
    using (app.can_see_task(task_id));

  create policy task_files_insert on kvy.task_files for insert to authenticated
    with check (app.can_see_task(task_id)
      and app.my_role() is not null
      and app.my_role() not in ('pending'));

  -- evidence is not something the doer can quietly withdraw
  create policy task_files_delete on kvy.task_files for delete to authenticated
    using (app.can_see_task(task_id)
      and app.my_role() in ('super_admin','admin','process_coordinator'));
end $$;

grant select, insert, delete on kvy.task_files to authenticated;
grant usage on all sequences in schema kvy to authenticated;

-- ---------- 7. THE BUCKET ----------
-- Private, like fms-files. Path convention the policies depend on:
--     <task_id>/<timestamp>-<filename>
insert into storage.buckets (id, name, public, file_size_limit)
values ('task-files', 'task-files', false, 26214400)
on conflict (id) do update set public = false, file_size_limit = 26214400;

create or replace function app.can_see_task_path(p text)
returns boolean language plpgsql stable security definer
set search_path = app, kvy, public as $$
declare tid bigint;
begin
  if p is null or p !~ '^[0-9]+/' then return false; end if;
  tid := split_part(p, '/', 1)::bigint;
  return app.can_see_task(tid);
exception when others then
  return false;
end $$;

grant execute on function app.can_see_task_path(text) to authenticated;

do $$
begin
  drop policy if exists task_files_obj_read   on storage.objects;
  drop policy if exists task_files_obj_write  on storage.objects;
  drop policy if exists task_files_obj_delete on storage.objects;

  create policy task_files_obj_read on storage.objects for select to authenticated
    using (bucket_id = 'task-files' and app.can_see_task_path(name));

  create policy task_files_obj_write on storage.objects for insert to authenticated
    with check (bucket_id = 'task-files'
      and app.can_see_task_path(name)
      and app.my_role() is not null
      and app.my_role() not in ('pending'));

  create policy task_files_obj_delete on storage.objects for delete to authenticated
    using (bucket_id = 'task-files'
      and app.can_see_task_path(name)
      and app.my_role() in ('super_admin','admin','process_coordinator'));
end $$;

-- ---------- 8. THE TRAIL ----------
-- A closed task is now a statement by a named person. Record it.
create or replace function kvy.log_task_closed() returns trigger
language plpgsql security definer set search_path = kvy, adm, spk, public as $$
declare cl text;
begin
  if new.status = old.status then return new; end if;
  if new.status not in ('done','cancelled') then return new; end if;
  select name into cl from spk.clients where id = new.client_id;
  perform adm.log_activity(
    case new.status when 'done' then 'task_done' else 'task_cancelled' end,
    'kvy.tasks', new.id::text,
    new.title || case new.status when 'done' then ' - closed' else ' - cancelled' end ||
      case when cl is not null then ' (' || cl || ')' else '' end,
    jsonb_build_object('note', new.done_note, 'due_date', new.due_date,
                       'closed_late', (new.due_date < current_date),
                       'from_fms', (new.job_step_id is not null)));
  return new;
end $$;

drop trigger if exists log_task_closed on kvy.tasks;
create trigger log_task_closed after update on kvy.tasks
  for each row execute function kvy.log_task_closed();

-- ---------- PROOF IT RAN ----------
notify pgrst, 'reload schema';
select
  (select count(*) from information_schema.columns
     where table_schema='kvy' and table_name='tasks'
       and column_name in ('done_note','done_by','job_step_id'))            as new_columns,
  (select count(*) from kvy.tasks where job_step_id is not null)            as fms_tasks_linked,
  (select count(*) from kvy.tasks where title ~ '[^\x20-\x7E]')             as non_ascii_titles,
  (select count(*) from storage.buckets where id='task-files')              as bucket,
  (select count(*) from pg_policies where tablename='objects'
     and policyname like 'task_files_obj%')                                 as storage_policies,
  (select count(*) from pg_policies where schemaname='kvy'
     and tablename='task_files')                                            as table_policies;
-- expect: new_columns 3, bucket 1, storage_policies 3, table_policies 3.
-- non_ascii_titles counts any title with a character outside plain ASCII, so
-- it is NOT a fault count: the engagement kickoff tasks from script 12 carry a
-- perfectly good long dash and are counted here. Only worry if a title shows
-- as nonsense on screen.
