-- ============================================================
-- DRISHTI — 24: REMINDERS AND ESCALATION
--
-- Rules live per process (and optionally per step): nudge before a step is
-- due, on the day, or chase after it slips — and send the chase to someone
-- else when it slips far enough. That last case is the escalation.
--
-- Delivery is IN-APP, deliberately. Email would mean an SMTP provider, keys
-- and a deliverability problem; Supabase's own mailer is rate-limited to a
-- handful an hour and would silently drop most of them. In-app always
-- arrives and costs nothing. An email or WhatsApp sender can be added later
-- as another delivery channel without changing any of the rules below.
--
-- Additive and idempotent. Run in Supabase SQL Editor.
-- ============================================================

-- ---------- 1. WHERE A NUDGE LANDS ----------
create table if not exists adm.notifications (
  id        bigint generated always as identity primary key,
  user_id   uuid not null references adm.users(id) on delete cascade,
  title     text not null,
  body      text,
  entity    text,
  entity_id text,
  severity  text not null default 'info' check (severity in ('info','warn','late')),
  created_at timestamptz not null default now(),
  read_at   timestamptz
);
create index if not exists notif_user_idx on adm.notifications (user_id, read_at, created_at desc);

alter table adm.notifications enable row level security;
do $$
begin
  create policy notif_read on adm.notifications for select to authenticated
    using (user_id = auth.uid() or app.my_role() in ('super_admin','admin'));
  create policy notif_update on adm.notifications for update to authenticated
    using (user_id = auth.uid()) with check (user_id = auth.uid());
exception when duplicate_object then null; end $$;

grant select, update on adm.notifications to authenticated;

-- ---------- 2. THE RULES ----------
create table if not exists fms.reminder_rules (
  id          bigint generated always as identity primary key,
  process_id  bigint not null references fms.processes(id) on delete cascade,
  step_id     bigint references fms.steps(id) on delete cascade,  -- null = every step
  label       text,
  timing      text not null check (timing in ('before_due','on_due','after_due')),
  offset_hours numeric not null default 0,
  notify      text not null default 'doer'
              check (notify in ('doer','pc','client_partner','named')),
  notify_user_id uuid references adm.users(id),
  repeat_hours numeric,                 -- null = once; else chase again every N hours
  is_active   boolean not null default true,
  created_at  timestamptz not null default now()
);

-- what has already been sent, so nobody is nagged twice for the same thing
create table if not exists fms.reminder_sent (
  id          bigint generated always as identity primary key,
  rule_id     bigint not null references fms.reminder_rules(id) on delete cascade,
  job_step_id bigint not null references fms.job_steps(id) on delete cascade,
  sent_at     timestamptz not null default now()
);
create index if not exists reminder_sent_idx on fms.reminder_sent (rule_id, job_step_id, sent_at desc);

alter table fms.reminder_rules enable row level security;
alter table fms.reminder_sent  enable row level security;
do $$
begin
  create policy rr_read on fms.reminder_rules for select to authenticated
    using (app.my_role() is not null and app.my_role() not in ('pending','external'));
  create policy rr_write on fms.reminder_rules for all to authenticated
    using (app.my_role() in ('super_admin','admin','process_coordinator','partner'))
    with check (app.my_role() in ('super_admin','admin','process_coordinator','partner'));
  create policy rs_read on fms.reminder_sent for select to authenticated
    using (app.my_role() in ('super_admin','admin','process_coordinator'));
exception when duplicate_object then null; end $$;

grant select, insert, update, delete on fms.reminder_rules to authenticated;
grant select on fms.reminder_sent to authenticated;
grant usage on all sequences in schema fms to authenticated;

-- ---------- 3. THE GENERATOR ----------
-- Walks every open step, applies the rules, and leaves a notification for
-- whoever the rule names. Safe to run as often as you like: reminder_sent
-- stops anything being raised twice.
create or replace function fms.run_reminders()
returns int language plpgsql security definer
set search_path = fms, adm, spk, public as $$
declare r record; fire timestamptz; due timestamptz; who uuid;
        jc text; cl text; sn text; n int := 0; last_sent timestamptz;
begin
  for r in
    select js.id as js_id, js.step_id, js.doer_id, js.due_at, js.due_date,
           j.id as job_id, j.code as job_code, j.client_id,
           rr.id as rule_id, rr.timing, rr.offset_hours, rr.notify,
           rr.notify_user_id, rr.repeat_hours, rr.label,
           p.pc_id
      from fms.job_steps js
      join fms.job_cards j  on j.id = js.job_card_id
      join fms.processes p  on p.id = j.process_id
      join fms.reminder_rules rr on rr.process_id = p.id
                                and (rr.step_id is null or rr.step_id = js.step_id)
     where js.status = 'active' and rr.is_active
  loop
    due := coalesce(r.due_at, (r.due_date + time '23:59')::timestamptz);
    if due is null then continue; end if;

    fire := case r.timing
              when 'before_due' then due - make_interval(mins => (r.offset_hours*60)::int)
              when 'on_due'     then due
              else                   due + make_interval(mins => (r.offset_hours*60)::int)
            end;
    if now() < fire then continue; end if;

    -- already sent? and if it repeats, is it time again?
    select max(sent_at) into last_sent
      from fms.reminder_sent where rule_id = r.rule_id and job_step_id = r.js_id;
    if last_sent is not null then
      if r.repeat_hours is null then continue; end if;
      if now() < last_sent + make_interval(mins => (r.repeat_hours*60)::int) then continue; end if;
    end if;

    who := case r.notify
             when 'doer'  then r.doer_id
             when 'pc'    then r.pc_id
             when 'named' then r.notify_user_id
             when 'client_partner' then (select partner_id from spk.clients where id = r.client_id)
           end;
    if who is null then continue; end if;

    select name into sn from fms.steps   where id = r.step_id;
    select name into cl from spk.clients where id = r.client_id;
    jc := r.job_code;

    insert into adm.notifications (user_id, title, body, entity, entity_id, severity)
    values (who,
      coalesce(r.label, case r.timing when 'after_due' then 'Overdue step'
                                      when 'on_due'    then 'Step due today'
                                      else 'Step due soon' end),
      coalesce(sn,'A step') || ' on ' || coalesce(jc,'a job card') ||
        ' (' || coalesce(cl,'client') || ') — due ' ||
        to_char(due, 'DD Mon YYYY HH24:MI'),
      'fms.job_steps', r.js_id::text,
      case r.timing when 'after_due' then 'late' when 'on_due' then 'warn' else 'info' end);

    insert into fms.reminder_sent (rule_id, job_step_id) values (r.rule_id, r.js_id);
    n := n + 1;
  end loop;
  return n;
end $$;

grant execute on function fms.run_reminders() to authenticated;

-- ---------- 4. RUN IT ON A SCHEDULE ----------
-- pg_cron if the project has it; otherwise the app calls run_reminders()
-- when an admin opens Drishti, which is enough to start with.
do $$
begin
  create extension if not exists pg_cron;
  perform cron.unschedule('drishti_reminders');
exception when others then null;
end $$;

do $$
begin
  perform cron.schedule('drishti_reminders', '0 * * * *', 'select fms.run_reminders()');
exception when others then
  raise notice 'pg_cron not available — Drishti will generate reminders when an admin opens it';
end $$;

-- ---------- PROOF IT RAN ----------
notify pgrst, 'reload schema';
select
  to_regclass('adm.notifications')::text   as notifications_table,
  to_regclass('fms.reminder_rules')::text  as rules_table,
  (select count(*) from pg_proc p join pg_namespace n on n.oid=p.pronamespace
    where n.nspname='fms' and p.proname='run_reminders') as generator,
  (select count(*) from pg_extension where extname='pg_cron') as pg_cron_installed;
-- generator should be 1. pg_cron_installed 1 means reminders run hourly on
-- their own; 0 means they are generated when an admin opens Drishti.
