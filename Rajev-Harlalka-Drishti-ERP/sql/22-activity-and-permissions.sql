-- ============================================================
-- DRISHTI — 22: ACTIVITY TRAIL, LOGIN TRACKING, PERMISSION STORE
--
-- Three things Rajev asked for:
--   1. who logged in and out, and when
--   2. a history of the work — in particular when an FMS step was actually
--      cleared, by whom, to the minute
--   3. access controlled per profile from the admin screen, not from code
--
-- An honest note on (3), recorded here so nobody is misled later:
-- adm.permissions drives what each role SEES. It is not what keeps data
-- safe — RLS does that, and RLS still decides who may read or write every
-- row. Hiding a menu is tidiness; the policies are the security. Making RLS
-- itself read this table is a later, deliberate job.
--
-- Additive and idempotent. Run in Supabase SQL Editor.
-- ============================================================

-- ---------- 1. WHO IS AROUND ----------
alter table adm.users add column if not exists last_login_at timestamptz;
alter table adm.users add column if not exists last_seen_at  timestamptz;

-- ---------- 2. THE TRAIL ----------
-- actor_name is denormalised on purpose: the history must still read
-- correctly years later even if the person's row is changed or deactivated.
create table if not exists adm.activity (
  id         bigint generated always as identity primary key,
  actor      uuid,
  actor_name text,
  action     text not null,
  entity     text,
  entity_id  text,
  summary    text,
  detail     jsonb,
  at         timestamptz not null default now()
);
create index if not exists activity_at_idx    on adm.activity (at desc);
create index if not exists activity_actor_idx on adm.activity (actor, at desc);
create index if not exists activity_action_idx on adm.activity (action, at desc);

create or replace function adm.log_activity(
  p_action text, p_entity text, p_entity_id text, p_summary text, p_detail jsonb default null)
returns void language plpgsql security definer set search_path = adm, public as $$
declare nm text;
begin
  select full_name into nm from adm.users where id = auth.uid();
  insert into adm.activity (actor, actor_name, action, entity, entity_id, summary, detail)
  values (auth.uid(), coalesce(nm,'(unknown)'), p_action, p_entity, p_entity_id, p_summary, p_detail);
end $$;

-- ---------- 3. LOGIN / LOGOUT ----------
-- Called by the app. A browser that is simply closed records no logout, so
-- "last seen" is the honest measure of presence; the sign-out row only
-- appears when somebody actually clicks Sign Out.
create or replace function adm.record_login()
returns void language plpgsql security definer set search_path = adm, public as $$
declare nm text;
begin
  select full_name into nm from adm.users where id = auth.uid();
  update adm.users set last_login_at = now(), last_seen_at = now() where id = auth.uid();
  insert into adm.activity (actor, actor_name, action, entity, summary)
  values (auth.uid(), coalesce(nm,'(unknown)'), 'login', 'session', coalesce(nm,'Someone') || ' signed in');
end $$;

create or replace function adm.record_logout()
returns void language plpgsql security definer set search_path = adm, public as $$
declare nm text;
begin
  select full_name into nm from adm.users where id = auth.uid();
  update adm.users set last_seen_at = now() where id = auth.uid();
  insert into adm.activity (actor, actor_name, action, entity, summary)
  values (auth.uid(), coalesce(nm,'(unknown)'), 'logout', 'session', coalesce(nm,'Someone') || ' signed out');
end $$;

create or replace function adm.touch_seen()
returns void language sql security definer set search_path = adm, public as $$
  update adm.users set last_seen_at = now() where id = auth.uid()
$$;

-- ---------- 4. THE WORK ITSELF ----------
-- Triggers, not application code: a step cannot be cleared without the trail
-- recording it, whatever screen or script did the clearing.
create or replace function fms.log_step_change() returns trigger
language plpgsql security definer set search_path = fms, adm, spk, public as $$
declare jc text; sn text; cl text; who text;
begin
  if new.status = old.status then return new; end if;
  if new.status not in ('done','skipped','active') then return new; end if;

  select j.code, c.name into jc, cl
    from fms.job_cards j left join spk.clients c on c.id = j.client_id
   where j.id = new.job_card_id;
  select name into sn from fms.steps where id = new.step_id;
  select full_name into who from adm.users where id = coalesce(new.doer_id, auth.uid());

  perform adm.log_activity(
    case new.status when 'done' then 'step_done'
                    when 'skipped' then 'step_skipped'
                    else 'step_opened' end,
    'fms.job_steps', new.id::text,
    coalesce(sn,'A step') || ' — ' ||
      case new.status when 'done' then 'cleared' when 'skipped' then 'skipped' else 'opened' end ||
      ' on ' || coalesce(jc,'a job card') || ' (' || coalesce(cl,'client') || ')' ||
      case when new.status = 'done' and who is not null then ' by ' || who else '' end,
    jsonb_build_object('job_card', jc, 'client', cl, 'step', sn,
                       'step_seq', new.seq, 'doer', who, 'due_at', new.due_at));
  return new;
end $$;

drop trigger if exists log_step_change on fms.job_steps;
create trigger log_step_change after update on fms.job_steps
  for each row execute function fms.log_step_change();

create or replace function fms.log_job_raised() returns trigger
language plpgsql security definer set search_path = fms, adm, spk, public as $$
declare pn text; cl text;
begin
  select name into pn from fms.processes where id = new.process_id;
  select name into cl from spk.clients  where id = new.client_id;
  perform adm.log_activity('job_raised','fms.job_cards', new.id::text,
    coalesce(pn,'A process') || ' raised for ' || coalesce(cl,'a client') || ' — ' || coalesce(new.code,''),
    jsonb_build_object('process', pn, 'client', cl, 'code', new.code));
  return new;
end $$;

drop trigger if exists log_job_raised on fms.job_cards;
create trigger log_job_raised after insert on fms.job_cards
  for each row execute function fms.log_job_raised();

create or replace function spk.log_client_added() returns trigger
language plpgsql security definer set search_path = spk, adm, public as $$
begin
  perform adm.log_activity('client_added','spk.clients', new.id::text,
    'Client added — ' || new.name || ' (' || coalesce(new.code,'') || ')', null);
  return new;
end $$;

drop trigger if exists log_client_added on spk.clients;
create trigger log_client_added after insert on spk.clients
  for each row execute function spk.log_client_added();

create or replace function vdh.log_doc_generated() returns trigger
language plpgsql security definer set search_path = vdh, adm, public as $$
begin
  perform adm.log_activity('doc_generated','vdh.eng_documents', new.id::text,
    'Document generated — ' || coalesce(new.code,'') || ' ' || coalesce(new.title,''), null);
  return new;
end $$;

drop trigger if exists log_doc_generated on vdh.eng_documents;
create trigger log_doc_generated after insert on vdh.eng_documents
  for each row execute function vdh.log_doc_generated();

-- ---------- 5. WHAT EACH PROFILE SEES ----------
create table if not exists adm.permissions (
  role     text not null,
  module   text not null,
  can_view boolean not null default true,
  primary key (role, module)
);

-- defaults mirror what the screens do today, so running this changes nothing
-- until somebody edits it
insert into adm.permissions (role, module, can_view)
select r, m,
  case
    when m in ('users','firm','import','activity','permissions')
      then r in ('super_admin','admin')
    when m = 'vidhi' then r in ('super_admin','admin','partner')
    when m = 'fms'   then r in ('super_admin','admin','process_coordinator','partner')
    when r = 'external' then m in ('tasks')
    when r = 'pending'  then false
    else true
  end
from unnest(array['super_admin','admin','process_coordinator','crm','partner',
                  'manager','staff','external','pending']) r
cross join unnest(array['dash','clients','groups','eng','tasks','work','fms',
                        'vidhi','lib','docs','users','firm','import',
                        'activity','permissions']) m
on conflict (role, module) do nothing;

-- ---------- 6. RLS ----------
alter table adm.activity    enable row level security;
alter table adm.permissions enable row level security;

do $$
begin
  create policy activity_read on adm.activity for select to authenticated
    using (app.my_role() in ('super_admin','admin') or actor = auth.uid());
exception when duplicate_object then null; end $$;

do $$
begin
  create policy perms_read on adm.permissions for select to authenticated
    using (app.my_role() is not null);
  create policy perms_write on adm.permissions for all to authenticated
    using (app.my_role() in ('super_admin','admin'))
    with check (app.my_role() in ('super_admin','admin'));
exception when duplicate_object then null; end $$;

grant select on adm.activity to authenticated;
grant select, insert, update on adm.permissions to authenticated;
grant execute on function adm.log_activity(text,text,text,text,jsonb) to authenticated;
grant execute on function adm.record_login()  to authenticated;
grant execute on function adm.record_logout() to authenticated;
grant execute on function adm.touch_seen()    to authenticated;

-- ---------- PROOF IT RAN ----------
notify pgrst, 'reload schema';
select
  to_regclass('adm.activity')::text    as activity_table,
  to_regclass('adm.permissions')::text as permissions_table,
  (select count(*) from adm.permissions) as permission_rows,
  (select count(*) from pg_trigger where tgname in
     ('log_step_change','log_job_raised','log_client_added','log_doc_generated')) as triggers;
-- permission_rows should be 135, triggers 4
