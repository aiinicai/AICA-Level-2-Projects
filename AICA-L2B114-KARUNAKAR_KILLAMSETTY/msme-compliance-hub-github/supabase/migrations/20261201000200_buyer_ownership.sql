-- MSME Compliance Hub · 0014 buyers own due/overdue tasks by purchasing group
-- Ownership only: what a user can SEE is still decided by company / plants / units.
--  * app_user.purch_groups  – purchasing groups (EKGRP) a buyer is responsible for
--  * task owner_group       – 'PG-<group>' when the invoice has a purchasing group, else 'AP-<plant>' (as before)
--  * buyers get escalation e-mails for their groups and a daily digest of their own items

alter table public.app_user add column if not exists purch_groups text[];

create or replace function app.task_owner(p_purch_group text, p_plant text, p_company text) returns text
language sql immutable set search_path = public, pg_temp as $$
  select case when nullif(btrim(p_purch_group), '') is not null then 'PG-' || upper(btrim(p_purch_group))
              else 'AP-' || coalesce(p_plant, p_company) end
$$;

-- active users responsible for a purchasing group
create or replace function app.buyers_of(p_purch_group text) returns setof uuid
language sql stable security definer set search_path = public as $$
  select u.id from public.app_user u
  where u.active and p_purch_group is not null and upper(p_purch_group) = any(u.purch_groups)
$$;

create or replace function app.refresh_tasks(p_as_of date default current_date, out opened int, out closed int, out notified int)
language plpgsql security definer set search_path = public as $$
declare r record; lvl int; cnt_over int; amt_over numeric; cnt_due int; amt_due numeric; b record;
begin
  opened := 0; closed := 0; notified := 0;
  -- close tasks whose invoice is no longer due/overdue
  update public.action_task t set status = 'CLOSED', closed_at = now(), updated_at = now(),
         closed_note = 'Auto-closed: ' || coalesce(lower(replace(i.status, '_', ' ')), 'no longer open')
                       || coalesce(' on ' || i.last_payment_date, '')
    from public.invoice i
   where t.invoice_id = i.id and t.status <> 'CLOSED' and t.bucket in ('DUE_SOON','OVERDUE')
     and (i.status not in ('DUE_SOON','OVERDUE') or i.outstanding <= 0.5);
  get diagnostics closed = row_count;

  -- hand open tasks still owned by the default AP team to the buyer once the purchasing group is known
  -- (owners changed by hand are left alone)
  update public.action_task t set owner_group = app.task_owner(i.purch_group, i.plant, i.company_code), updated_at = now()
    from public.invoice i
   where t.invoice_id = i.id and t.status <> 'CLOSED'
     and (t.owner_group is null or t.owner_group like 'AP-%')
     and nullif(btrim(i.purch_group), '') is not null;

  for r in select i.*, coalesce(v.enterprise_name, bp.vendor_name, i.bp_number) vname
             from public.invoice i left join public.vendor_bp bp on bp.bp_number = i.bp_number
             left join public.vendor v on v.udyam_no = bp.udyam_no
            where i.status in ('DUE_SOON','OVERDUE') and i.outstanding > 0.5 loop
    select coalesce(max(level), 0) into lvl from public.escalation_rule
     where r.status = 'OVERDUE' and min_days_overdue <= r.days_overdue;
    update public.action_task set bucket = r.status, amount = r.outstanding, days_overdue = r.days_overdue,
           due_by = r.appointed_day, updated_at = now(),
           escalation_level = greatest(escalation_level, lvl)
     where invoice_id = r.id and status <> 'CLOSED'
     returning escalation_level into lvl;
    if not found then
      insert into public.action_task (invoice_id, company_code, plant, bucket, title, owner_group, status,
                                      escalation_level, due_by, amount, days_overdue)
      values (r.id, r.company_code, r.plant, r.status,
              format('Pay %s · doc %s · ₹%s · due %s', r.vname, r.doc_no, to_char(r.outstanding, 'FM99,99,99,99,990'), to_char(r.appointed_day, 'DD-Mon-YYYY')),
              app.task_owner(r.purch_group, r.plant, r.company_code), 'OPEN',
              (select coalesce(max(level), 0) from public.escalation_rule where r.status = 'OVERDUE' and min_days_overdue <= r.days_overdue),
              r.appointed_day, r.outstanding, r.days_overdue);
      opened := opened + 1;
    end if;
  end loop;

  -- escalation notices (one per task per level): to the escalation role and to the task's buyers
  for r in select t.*, e.notify_role, e.description, i.purch_group from public.action_task t
             join public.escalation_rule e on e.level = t.escalation_level
             left join public.invoice i on i.id = t.invoice_id
            where t.status <> 'CLOSED' and t.escalation_level > 0
              and not exists (select 1 from public.notification n where n.link = '/action-queue?task=' || t.id
                                and n.subject like 'Escalation L' || t.escalation_level || '%') loop
    insert into public.notification (role, channel, subject, body, link)
    values (r.notify_role, 'EMAIL', format('Escalation L%s: %s', r.escalation_level, r.title),
            format('%s days overdue. %s', r.days_overdue, coalesce(r.description, '')), '/action-queue?task=' || r.id);
    notified := notified + 1;
    insert into public.notification (user_id, channel, subject, body, link)
    select bu, ch, format('Escalation L%s: %s', r.escalation_level, r.title),
           format('%s days overdue. You are the buyer (purchasing group %s): please clear GRN/QC/dispute so it can be paid.',
                  r.days_overdue, r.purch_group), '/action-queue?task=' || r.id
      from app.buyers_of(r.purch_group) bu cross join unnest(array['INAPP','EMAIL']) ch;
    get diagnostics lvl = row_count;
    notified := notified + lvl;
  end loop;

  -- daily digest for AP (one per day)
  select count(*), coalesce(sum(outstanding), 0) into cnt_over, amt_over from public.invoice where status = 'OVERDUE';
  select count(*), coalesce(sum(outstanding), 0) into cnt_due, amt_due from public.invoice where status = 'DUE_SOON';
  if (cnt_over + cnt_due) > 0 and not exists (select 1 from public.notification
       where role = 'AP' and subject like 'MSME daily digest ' || to_char(p_as_of, 'DD-Mon-YYYY') || '%') then
    insert into public.notification (role, channel, subject, body, link)
    select 'AP', ch, 'MSME daily digest ' || to_char(p_as_of, 'DD-Mon-YYYY'),
           format('%s overdue items (₹%s) and %s items due within %s days (₹%s).', cnt_over,
                  to_char(amt_over, 'FM99,99,99,99,990'), cnt_due, app.setting_int('alert_window_days', 7),
                  to_char(amt_due, 'FM99,99,99,99,990')), '/action-queue'
    from unnest(array['INAPP','EMAIL']) ch;
    notified := notified + 2;
  end if;

  -- daily digest per buyer: only their own purchasing groups
  for b in select u.id, u.purch_groups,
                  count(*) filter (where i.status = 'OVERDUE') n_over,
                  coalesce(sum(i.outstanding) filter (where i.status = 'OVERDUE'), 0) a_over,
                  count(*) filter (where i.status = 'DUE_SOON') n_due,
                  coalesce(sum(i.outstanding) filter (where i.status = 'DUE_SOON'), 0) a_due
             from public.app_user u
             join public.invoice i on upper(i.purch_group) = any(u.purch_groups)
            where u.active and cardinality(u.purch_groups) > 0
              and i.status in ('OVERDUE','DUE_SOON') and i.outstanding > 0.5
            group by u.id, u.purch_groups loop
    if not exists (select 1 from public.notification where user_id = b.id
                     and subject like 'Your MSME items ' || to_char(p_as_of, 'DD-Mon-YYYY') || '%') then
      insert into public.notification (user_id, channel, subject, body, link)
      select b.id, ch, 'Your MSME items ' || to_char(p_as_of, 'DD-Mon-YYYY'),
             format('Purchasing group(s) %s: %s overdue (₹%s), %s due within %s days (₹%s). Open "My items" in the action queue.',
                    array_to_string(b.purch_groups, ', '), b.n_over, to_char(b.a_over, 'FM99,99,99,99,990'),
                    b.n_due, app.setting_int('alert_window_days', 7), to_char(b.a_due, 'FM99,99,99,99,990')),
             '/action-queue?mine=1'
      from unnest(array['INAPP','EMAIL']) ch;
      notified := notified + 2;
    end if;
  end loop;
end $$;

-- user_upsert gains p_purch_groups (old signature dropped so named-argument calls stay unambiguous)
drop function if exists public.user_upsert(text, text, text, text[], text[], boolean, text[]);
create or replace function public.user_upsert(p_email text, p_full_name text, p_role text,
  p_company_codes text[] default null, p_plants text[] default null, p_active boolean default true,
  p_units text[] default null, p_purch_groups text[] default null)
returns uuid language plpgsql security definer set search_path = public as $$
declare v_id uuid; v_auth uuid; bad text; v_pg text[];
begin
  perform app.require_role('ADMIN');
  if p_role not in ('ADMIN','APPROVER','AP','MDM','PLANT','VIEWER') then raise exception 'Unknown role %', p_role; end if;
  select x into bad from unnest(coalesce(p_units, '{}')) x
   where not exists (select 1 from public.plant where unit = x) limit 1;
  if bad is not null then raise exception 'Unknown unit %', bad; end if;
  select x into bad from unnest(coalesce(p_plants, '{}')) x
   where not exists (select 1 from public.plant where plant_code = x) limit 1;
  if bad is not null then raise exception 'Unknown plant code %', bad; end if;
  select nullif(array_agg(distinct upper(btrim(x))) filter (where btrim(x) <> ''), '{}') into v_pg
    from unnest(coalesce(p_purch_groups, '{}')) x;
  select id into v_auth from auth.users where lower(email) = lower(p_email) limit 1;
  insert into public.app_user (id, email, full_name, role, company_codes, plants, units, purch_groups, active)
  values (coalesce(v_auth, gen_random_uuid()), lower(p_email), p_full_name, p_role, p_company_codes, p_plants, p_units, v_pg, p_active)
  on conflict (email) do update set full_name = excluded.full_name, role = excluded.role,
     company_codes = excluded.company_codes, plants = excluded.plants, units = excluded.units,
     purch_groups = excluded.purch_groups, active = excluded.active, updated_at = now()
  returning id into v_id;
  return v_id;
end $$;
grant execute on function public.user_upsert(text, text, text, text[], text[], boolean, text[], text[]) to authenticated;
revoke execute on function public.user_upsert(text, text, text, text[], text[], boolean, text[], text[]) from anon, public;

create or replace function public.me() returns jsonb
language sql stable security definer set search_path = public as $$
  select coalesce((select jsonb_build_object('id', id, 'email', email, 'full_name', full_name, 'role', role,
                          'company_codes', company_codes, 'plants', plants, 'units', units, 'purch_groups', purch_groups,
                          'active', active, 'must_change_password', must_change_password)
                     from public.app_user where id = auth.uid()),
                  jsonb_build_object('id', auth.uid(), 'active', false))
$$;

-- re-assign the open tasks that exist today
update public.action_task t set owner_group = app.task_owner(i.purch_group, i.plant, i.company_code), updated_at = now()
  from public.invoice i
 where t.invoice_id = i.id and t.status <> 'CLOSED'
   and (t.owner_group is null or t.owner_group like 'AP-%')
   and nullif(btrim(i.purch_group), '') is not null;
