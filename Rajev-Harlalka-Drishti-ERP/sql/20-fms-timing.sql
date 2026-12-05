-- ============================================================
-- DRISHTI — 20: THE CLOCK STARTS WHEN THE REQUEST IS RAISED
--
-- Rajev's corrections to the work request:
--   * nobody types a due date — every step's deadline is its turnaround,
--     counted forward from the moment the request was raised
--   * the job's own due date is derived: the last step's deadline
--   * the raise time is tracked to the minute, because turnarounds can be
--     in hours, not just days
--   * period and engagement are gone from the form (the process IS the
--     engagement); the columns stay, unused, so nothing breaks
--
-- Also lets the Process Coordinator add a client, since the PC is the one
-- raising work requests and should not be blocked by a missing client.
--
-- Depends on 18 and 19. Additive and idempotent.
-- Run in Supabase SQL Editor. The SELECT at the end proves it ran.
-- ============================================================

-- ---------- 1. DEADLINES TO THE MINUTE ----------
-- tat_unit allows hours and minutes, so a date-only deadline loses precision.
alter table fms.job_steps add column if not exists due_at timestamptz;

-- ---------- 2. RAISE TIME DRIVES EVERYTHING ----------
create or replace function fms.instantiate_job(p_job bigint)
returns int language plpgsql security definer
set search_path = fms, spk, kvy, adm, public as $$
declare r record; acc interval := interval '0'; n int := 0;
        raised timestamptz; last_due timestamptz;
begin
  if exists (select 1 from fms.job_steps where job_card_id = p_job) then
    return 0;                                   -- already raised; never double up
  end if;

  -- the clock starts now, at the moment of raising, not at midnight
  select coalesce(created_at, now()) into raised from fms.job_cards where id = p_job;
  if raised is null then raised := now(); end if;

  for r in
    select s.id as sid, s.seq, s.tat_value, s.tat_unit
      from fms.steps s
      join fms.job_cards j on j.process_id = s.process_id
     where j.id = p_job
     order by s.seq
  loop
    acc := acc + make_interval(
      days  => case when r.tat_unit = 'days'    then floor(r.tat_value)::int else 0 end,
      hours => case when r.tat_unit = 'hours'   then floor(r.tat_value)::int else 0 end,
      mins  => case when r.tat_unit = 'minutes' then floor(r.tat_value)::int else 0 end)
      -- carry the fractional part of a day or hour, e.g. 1.5 days
      + case when r.tat_unit = 'days'  then make_interval(hours => round((r.tat_value - floor(r.tat_value)) * 24)::int)
             when r.tat_unit = 'hours' then make_interval(mins  => round((r.tat_value - floor(r.tat_value)) * 60)::int)
             else interval '0' end;

    insert into fms.job_steps (job_card_id, step_id, seq, doer_id, status, due_at, due_date)
    values (p_job, r.sid, r.seq, fms.resolve_doer(r.sid, p_job), 'pending',
            raised + acc, (raised + acc)::date);
    n := n + 1;
    last_due := raised + acc;
  end loop;

  update fms.job_steps set status = 'active'
   where id = (select id from fms.job_steps
                where job_card_id = p_job and status = 'pending'
                order by seq limit 1);

  -- the job's deadline is simply when its last step is due
  update fms.job_cards
     set status = 'in_progress',
         due_date = coalesce(last_due::date, due_date),
         current_step_id = (select step_id from fms.job_steps
                             where job_card_id = p_job and status = 'active' limit 1),
         updated_at = now()
   where id = p_job;

  return n;
end $$;

grant execute on function fms.instantiate_job(bigint) to authenticated;

-- ---------- 3. THE PC CAN ADD A CLIENT ----------
-- The Process Coordinator raises the work; being unable to add a missing
-- client would stop the flow at the first hurdle.
do $$
begin
  drop policy if exists clients_insert on spk.clients;
  create policy clients_insert on spk.clients for insert to authenticated
    with check (
      app.my_role() in ('super_admin','admin','crm','process_coordinator')
      or (app.my_role() = 'partner' and branch_code = app.my_branch())
    );
end $$;

-- ---------- PROOF IT RAN ----------
notify pgrst, 'reload schema';
select
  (select count(*) from information_schema.columns
    where table_schema='fms' and table_name='job_steps' and column_name='due_at') as due_at_column,
  (select count(*) from pg_policies
    where schemaname='spk' and tablename='clients' and policyname='clients_insert') as client_insert_policy,
  (select count(*) from fms.job_cards) as job_cards_so_far;

-- ============================================================
-- END. due_at_column should read 1, client_insert_policy 1.
-- Job cards raised BEFORE this script keep the deadlines they were given.
-- ============================================================
