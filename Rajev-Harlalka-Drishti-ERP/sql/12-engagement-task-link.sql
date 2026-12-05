-- ============================================================
-- DRISHTI — 12: EVERY ENGAGEMENT GETS A TASK
-- Connects Kartavya (tasks) to the Engagement Register.
-- The link (kvy.tasks.engagement_id) already existed but was optional
-- and manual; this makes it automatic and enforced by the database, so
-- it also covers the future 1-April auto-generation from client_services.
--
-- Additive, non-destructive, safe to re-run.
-- Run ONCE in Supabase SQL Editor. If the RLS dialog appears: Run without RLS.
-- Expected output: "Success. No rows returned"
-- ============================================================

-- ---------- 1. THE RULE ----------
-- On every engagement created, raise one kickoff task.
-- kvy.tasks.assigned_to and due_date are NOT NULL, so both need a fallback:
--   assignee : staff -> manager -> partner -> whoever created the engagement
--   due date : engagement target date -> 30 days from creation
create or replace function kvy.auto_engagement_task() returns trigger
language plpgsql security definer set search_path = kvy, spk, public as $$
declare v_assignee uuid; v_due date; v_client text; v_service text;
begin
  v_assignee := coalesce(new.staff_id, new.manager_id, new.partner_id,
                         new.created_by, auth.uid());
  -- no one to hold it: skip rather than block the engagement being created
  if v_assignee is null then return new; end if;

  v_due := coalesce(new.target_date, current_date + 30);

  select name into v_client  from spk.clients  where id = new.client_id;
  select name into v_service from spk.services where id = new.service_id;

  insert into kvy.tasks (title, details, client_id, engagement_id,
                         assigned_to, assigned_by, due_date, weight, status)
  values ('Start: ' || coalesce(v_service, 'Engagement') ||
          ' — ' || coalesce(v_client, 'client') ||
          ' (' || coalesce(new.code, '') || ')',
          'Auto-created when the engagement was registered. Attach the applicable Vidhi checklists, agree the plan, and delegate the detailed work from here.',
          new.client_id, new.id, v_assignee,
          coalesce(new.created_by, auth.uid()), v_due, 'M', 'open');
  return new;
end $$;

-- AFTER insert: the engagement code is set by a BEFORE trigger (kvy.set_eng_code),
-- so the code is only available once the row exists.
drop trigger if exists eng_auto_task on kvy.engagements;
create trigger eng_auto_task
  after insert on kvy.engagements
  for each row execute function kvy.auto_engagement_task();

-- ---------- 2. BACKFILL ----------
-- Engagements registered before this rule existed get their kickoff task too.
-- Guarded by NOT EXISTS, so re-running this script creates nothing twice.
--
-- Due date is forced at least 7 days out. Both existing engagements have target
-- dates already in the past, and a backfilled task born overdue would dock the
-- assignee -100/allocated in the MIS for work never actually delegated to them.
-- The MIS only works if every demerit is one the person could have avoided.
insert into kvy.tasks (title, details, client_id, engagement_id,
                       assigned_to, assigned_by, due_date, weight, status)
select 'Start: ' || coalesce(s.name, 'Engagement') ||
       ' — ' || coalesce(c.name, 'client') ||
       ' (' || coalesce(e.code, '') || ')',
       'Auto-created for an engagement registered before engagement-task linking existed.',
       e.client_id, e.id,
       coalesce(e.staff_id, e.manager_id, e.partner_id, e.created_by),
       coalesce(e.created_by, e.partner_id),
       greatest(coalesce(e.target_date, current_date + 30), current_date + 7), 'M', 'open'
from kvy.engagements e
left join spk.clients  c on c.id = e.client_id
left join spk.services s on s.id = e.service_id
where coalesce(e.staff_id, e.manager_id, e.partner_id, e.created_by) is not null
  and not exists (select 1 from kvy.tasks t where t.engagement_id = e.id);

grant execute on function kvy.auto_engagement_task() to authenticated;

-- ============================================================
-- END. To undo: drop trigger eng_auto_task on kvy.engagements;
-- (auto-created tasks are ordinary tasks and can be cancelled as usual)
-- ============================================================
