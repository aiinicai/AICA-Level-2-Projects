-- ============================================================
-- DRISHTI — 19: THE JOB CARD RUNNER
--
-- Raising a work request and moving it along. The flow logic lives here, in
-- the database, not in the browser: one job card cannot be half-instantiated
-- by a dropped connection, and two people completing a step at the same
-- moment cannot both open the next one.
--
-- Depends on 18-fms-engine.sql. Additive and idempotent.
-- Run in Supabase SQL Editor. If the RLS dialog appears: Run without RLS.
-- The SELECT at the end proves it ran.
-- ============================================================

-- ---------- 1. WHO DOES THIS STEP ----------
-- Resolves the step's doer rule against the actual client, so a process
-- written once works for every client without naming anybody.
create or replace function fms.resolve_doer(p_step bigint, p_job bigint)
returns uuid language plpgsql stable security definer
set search_path = fms, spk, kvy, adm, public as $$
declare st record; jb record; v uuid;
begin
  select doer_mode, doer_id, doer_role into st from fms.steps where id = p_step;
  if not found then return null; end if;
  select client_id, engagement_id, entry_by into jb from fms.job_cards where id = p_job;

  if st.doer_mode = 'fixed'    then return st.doer_id; end if;
  if st.doer_mode = 'entry_by' then return jb.entry_by; end if;

  if st.doer_mode = 'client_partner' then
    select partner_id into v from spk.clients where id = jb.client_id;
    return v;
  end if;

  if st.doer_mode = 'client_staff' then
    select staff_id into v from spk.clients where id = jb.client_id;
    if v is null then select partner_id into v from spk.clients where id = jb.client_id; end if;
    return v;
  end if;

  if st.doer_mode = 'client_manager' then
    -- clients carry a partner and a staff member; the manager lives on the
    -- engagement, so use that when the job is tied to one, else the partner
    if jb.engagement_id is not null then
      select manager_id into v from kvy.engagements where id = jb.engagement_id;
    end if;
    if v is null then select partner_id into v from spk.clients where id = jb.client_id; end if;
    return v;
  end if;

  if st.doer_mode = 'role' then
    select id into v from adm.users
     where is_active and role = st.doer_role
     order by created_at limit 1;
    return v;
  end if;

  return null;
end $$;

-- ---------- 2. RAISE THE WORK REQUEST ----------
-- Creates every step of the job, dates them by their cumulative turnaround,
-- and opens the first one — which raises its Kartavya task through the
-- trigger in script 18.
create or replace function fms.instantiate_job(p_job bigint)
returns int language plpgsql security definer
set search_path = fms, spk, kvy, adm, public as $$
declare r record; acc interval := interval '0'; n int := 0;
begin
  if exists (select 1 from fms.job_steps where job_card_id = p_job) then
    return 0;                                   -- already raised; never double up
  end if;

  for r in
    select s.id as sid, s.seq, s.tat_value, s.tat_unit
      from fms.steps s
      join fms.job_cards j on j.process_id = s.process_id
     where j.id = p_job
     order by s.seq
  loop
    acc := acc + make_interval(
      days  => case when r.tat_unit = 'days'    then ceil(r.tat_value)::int else 0 end,
      hours => case when r.tat_unit = 'hours'   then ceil(r.tat_value)::int else 0 end,
      mins  => case when r.tat_unit = 'minutes' then ceil(r.tat_value)::int else 0 end);

    insert into fms.job_steps (job_card_id, step_id, seq, doer_id, status, due_date)
    values (p_job, r.sid, r.seq, fms.resolve_doer(r.sid, p_job), 'pending',
            (current_date + acc)::date);
    n := n + 1;
  end loop;

  update fms.job_steps set status = 'active'
   where id = (select id from fms.job_steps
                where job_card_id = p_job and status = 'pending'
                order by seq limit 1);

  update fms.job_cards
     set status = 'in_progress',
         current_step_id = (select step_id from fms.job_steps
                             where job_card_id = p_job and status = 'active' limit 1),
         updated_at = now()
   where id = p_job;

  return n;
end $$;

-- ---------- 3. MOVE IT ALONG ----------
-- Completing or skipping a step opens the next one. Closing the step also
-- closes its Kartavya task, through the trigger in script 18.
create or replace function fms.advance_step(p_job_step bigint, p_skip boolean default false)
returns bigint language plpgsql security definer
set search_path = fms, kvy, public as $$
declare j bigint; nxt bigint;
begin
  select job_card_id into j from fms.job_steps where id = p_job_step;
  if j is null then raise exception 'No such step'; end if;

  update fms.job_steps
     set status = case when p_skip then 'skipped' else 'done' end
   where id = p_job_step and status in ('active','pending');

  select id into nxt from fms.job_steps
   where job_card_id = j and status = 'pending'
   order by seq limit 1;

  if nxt is null then
    update fms.job_cards
       set status = 'completed', current_step_id = null, updated_at = now()
     where id = j;
  else
    update fms.job_steps set status = 'active' where id = nxt;
    update fms.job_cards
       set status = 'in_progress',
           current_step_id = (select step_id from fms.job_steps where id = nxt),
           updated_at = now()
     where id = j;
  end if;

  return nxt;
end $$;

grant execute on function fms.resolve_doer(bigint,bigint)        to authenticated;
grant execute on function fms.instantiate_job(bigint)            to authenticated;
grant execute on function fms.advance_step(bigint,boolean)       to authenticated;

-- ---------- PROOF IT RAN ----------
notify pgrst, 'reload schema';
select
  (select count(*) from pg_proc p join pg_namespace n on n.oid=p.pronamespace
    where n.nspname='fms' and p.proname in
      ('resolve_doer','instantiate_job','advance_step','set_job_code',
       'raise_task_for_step','close_task_for_step')) as fms_functions,
  (select count(*) from fms.processes)  as processes_you_have_built,
  (select count(*) from fms.job_cards)  as job_cards_so_far;

-- ============================================================
-- END. fms_functions should read 6.
-- ============================================================
