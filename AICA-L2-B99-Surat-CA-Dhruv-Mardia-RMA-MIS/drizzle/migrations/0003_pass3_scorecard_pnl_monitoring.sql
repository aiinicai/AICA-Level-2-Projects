alter table public.activity_events add column if not exists seconds integer not null default 60;
create index if not exists activity_events_staff_ts on public.activity_events(staff_id, ts);

create or replace function public.categorize_activity(_app text, _domain text) returns text
language sql stable security definer set search_path = public as $$
  select coalesce((select r.category from public.category_rules r
    where (r.match_type = 'app' and _app is not null and lower(_app) like '%' || lower(r.pattern) || '%')
       or (r.match_type = 'domain' and _domain is not null and lower(_domain) like '%' || lower(r.pattern) || '%')
    order by case r.category when 'personal_mail' then 1 when 'nonwork' then 2 when 'work' then 3 else 4 end
    limit 1), 'neutral')
$$;

create or replace function public.recompute_activity_daily(_staff uuid, _date date) returns void
language plpgsql security definer set search_path = public as $$
declare lo timestamptz := (_date::timestamp at time zone 'Asia/Kolkata'); hi timestamptz := lo + interval '1 day';
begin
  if not exists (select 1 from public.activity_events where staff_id = _staff and ts >= lo and ts < hi) then return; end if;
  insert into public.activity_daily(staff_id, date, active_minutes, idle_minutes, work_minutes, neutral_minutes, nonwork_minutes, personal_mail_flags, top_apps, top_domains)
  select _staff, _date,
    round(coalesce(sum(seconds) filter (where active), 0) / 60.0)::int,
    round(coalesce(sum(seconds) filter (where not active), 0) / 60.0)::int,
    round(coalesce(sum(seconds) filter (where active and category = 'work'), 0) / 60.0)::int,
    round(coalesce(sum(seconds) filter (where active and category = 'neutral'), 0) / 60.0)::int,
    round(coalesce(sum(seconds) filter (where active and category in ('nonwork','personal_mail')), 0) / 60.0)::int,
    count(distinct floor(extract(epoch from ts) / 600)) filter (where category = 'personal_mail')::int,
    (select coalesce(jsonb_agg(jsonb_build_object('name', app, 'minutes', m) order by m desc), '[]'::jsonb) from (
      select app, round(sum(seconds) / 60.0)::int m from public.activity_events
      where staff_id = _staff and ts >= lo and ts < hi and active and app is not null group by app order by 2 desc limit 5) x),
    (select coalesce(jsonb_agg(jsonb_build_object('name', domain, 'minutes', m) order by m desc), '[]'::jsonb) from (
      select domain, round(sum(seconds) / 60.0)::int m from public.activity_events
      where staff_id = _staff and ts >= lo and ts < hi and active and domain is not null group by domain order by 2 desc limit 5) y)
  from public.activity_events where staff_id = _staff and ts >= lo and ts < hi
  on conflict (staff_id, date) do update set active_minutes = excluded.active_minutes, idle_minutes = excluded.idle_minutes,
    work_minutes = excluded.work_minutes, neutral_minutes = excluded.neutral_minutes, nonwork_minutes = excluded.nonwork_minutes,
    personal_mail_flags = excluded.personal_mail_flags, top_apps = excluded.top_apps, top_domains = excluded.top_domains;
end $$;

create or replace function public.recompute_activity_match(_staff uuid, _lo timestamptz, _hi timestamptz) returns void
language sql security definer set search_path = public as $$
  update public.time_entries te set activity_match = x.pct from (
    select t.id, round(100.0 * coalesce(sum(e.seconds) filter (where e.active and e.category = 'work'), 0) / nullif(sum(e.seconds), 0)) pct
    from public.time_entries t
    join public.activity_events e on e.staff_id = t.staff_id and e.ts >= t.started_at and e.ts < coalesce(t.ended_at, now())
    where t.staff_id = _staff and not t.is_field and t.started_at < _hi and coalesce(t.ended_at, now()) > _lo
    group by t.id) x
  where te.id = x.id and x.pct is not null
$$;

create or replace function public.ingest_activity(_device uuid, _events jsonb) returns integer
language plpgsql security definer set search_path = public as $$
declare s uuid; n int; ds date[]; lo timestamptz; hi timestamptz; d date;
begin
  select staff_id into s from public.devices where id = _device;
  if s is null then raise exception 'Device is not linked to a staff member'; end if;
  with ins as (
    insert into public.activity_events(staff_id, device_id, ts, app, domain, category, active, seconds)
    select s, _device, (e->>'ts')::timestamptz, nullif(e->>'app', ''), nullif(lower(e->>'domain'), ''),
      public.categorize_activity(e->>'app', e->>'domain'), coalesce((e->>'active')::boolean, true),
      greatest(0, least(3600, coalesce((e->>'seconds')::int, 60)))
    from jsonb_array_elements(_events) e
    returning ts)
  select count(*), array_agg(distinct (ts at time zone 'Asia/Kolkata')::date), min(ts), max(ts) into n, ds, lo, hi from ins;
  if n > 0 then
    foreach d in array ds loop perform public.recompute_activity_daily(s, d); end loop;
    perform public.recompute_activity_match(s, lo, hi + interval '1 hour');
  end if;
  update public.devices set last_seen_at = now() where id = _device;
  return n;
end $$;
revoke execute on function public.ingest_activity(uuid, jsonb) from public, anon, authenticated;
grant execute on function public.ingest_activity(uuid, jsonb) to service_role;
revoke execute on function public.recompute_activity_daily(uuid, date) from public, anon, authenticated;
revoke execute on function public.recompute_activity_match(uuid, timestamptz, timestamptz) from public, anon, authenticated;

create or replace function public.scorecard(_month date)
returns table(staff_id uuid, full_name text, team_id uuid, designation text, on_time numeric, efficiency numeric, quality numeric,
  productive numeric, rating numeric, rated integer, total numeric, band text)
language plpgsql stable security definer set search_path = public as $$
#variable_conflict use_column
declare m0 date := date_trunc('month', _month)::date; m1 date := (date_trunc('month', _month) + interval '1 month')::date;
  today date := (now() at time zone 'Asia/Kolkata')::date; w jsonb;
begin
  select value into w from public.settings where key = 'scorecard_weights';
  w := coalesce(w, '{"on_time":30,"efficiency":25,"quality":20,"productive":10,"rating":15}'::jsonb);
  return query
  with ppl as (select p.id, p.full_name, p.team_id, p.designation from public.profiles p
      where public.can_see_staff(p.id) and not public.has_role(p.id, 'partner')),
  ot as (select t.assignee_id sid, 100.0 * count(*) filter (where t.first_submitted_at is not null
        and (t.first_submitted_at at time zone 'Asia/Kolkata')::date <= t.internal_deadline) / count(*) v
      from public.tasks t where t.internal_deadline >= m0 and t.internal_deadline < m1
        and (t.first_submitted_at is not null or t.internal_deadline < today) group by t.assignee_id),
  hrs as (select task_id, sum(minutes) / 60.0 h from public.time_entries where task_id is not null group by task_id),
  done as (select t.* from public.tasks t where (t.completed_at at time zone 'Asia/Kolkata')::date >= m0 and (t.completed_at at time zone 'Asia/Kolkata')::date < m1),
  ef as (select d.assignee_id sid, least(100, 100.0 * sum(d.standard_hours) / nullif(sum(coalesce(h.h, 0)), 0)) v
      from done d left join hrs h on h.task_id = d.id group by d.assignee_id),
  q as (select d.assignee_id sid, avg(greatest(0, 100 - 20 * d.rework_count)) v from done d group by d.assignee_id),
  pr as (select a.staff_id sid, least(100, 100.0 * sum(a.work_minutes) / nullif(sum(a.active_minutes + a.idle_minutes), 0)) v
      from public.activity_daily a where a.date >= m0 and a.date < m1 group by a.staff_id),
  hr as (select h.staff_id sid, h.rating from public.head_ratings h where h.month = m0),
  sc as (select p.*, round(coalesce(ot.v, 100), 1) a, round(coalesce(ef.v, 100), 1) b, round(coalesce(q.v, 100), 1) c,
      round(coalesce(pr.v, 0), 1) dd, coalesce(hr.rating * 20.0, 60) e, hr.rating r
    from ppl p left join ot on ot.sid = p.id left join ef on ef.sid = p.id left join q on q.sid = p.id
    left join pr on pr.sid = p.id left join hr on hr.sid = p.id)
  select sc.id, sc.full_name, sc.team_id, sc.designation, sc.a, sc.b, sc.c, sc.dd, sc.e, sc.r,
    round((sc.a * (w->>'on_time')::numeric + sc.b * (w->>'efficiency')::numeric + sc.c * (w->>'quality')::numeric
      + sc.dd * (w->>'productive')::numeric + sc.e * (w->>'rating')::numeric) / 100, 1) tot,
    case when (sc.a * (w->>'on_time')::numeric + sc.b * (w->>'efficiency')::numeric + sc.c * (w->>'quality')::numeric
      + sc.dd * (w->>'productive')::numeric + sc.e * (w->>'rating')::numeric) / 100 >= 85 then 'Outstanding'
      when (sc.a * (w->>'on_time')::numeric + sc.b * (w->>'efficiency')::numeric + sc.c * (w->>'quality')::numeric
      + sc.dd * (w->>'productive')::numeric + sc.e * (w->>'rating')::numeric) / 100 >= 70 then 'Good'
      when (sc.a * (w->>'on_time')::numeric + sc.b * (w->>'efficiency')::numeric + sc.c * (w->>'quality')::numeric
      + sc.dd * (w->>'productive')::numeric + sc.e * (w->>'rating')::numeric) / 100 >= 55 then 'Needs support'
      else 'Review meeting' end
  from sc order by tot desc;
end $$;
revoke execute on function public.scorecard(date) from public, anon;
grant execute on function public.scorecard(date) to authenticated, service_role;

create or replace function public.assignment_pnl(_month date)
returns table(task_id uuid, title text, client_id uuid, client_name text, team_id uuid, status public.task_status,
  compliance_item_id uuid, statutory_due_date date, fee numeric, approved_hours numeric, cost numeric, total_hours numeric, total_cost numeric)
language sql stable security definer set search_path = public as $$
  select t.id, t.title, t.client_id, c.name, t.team_id, t.status, t.compliance_item_id, t.statutory_due_date, t.fee,
    round(coalesce(sum(te.minutes) filter (where te.status = 'approved'), 0) / 60.0, 2),
    round(coalesce(sum(te.minutes * p.cost_rate_per_hour) filter (where te.status = 'approved'), 0) / 60.0),
    round(coalesce(sum(te.minutes) filter (where te.status <> 'rejected'), 0) / 60.0, 2),
    round(coalesce(sum(te.minutes * p.cost_rate_per_hour) filter (where te.status <> 'rejected'), 0) / 60.0)
  from public.tasks t
  left join public.clients c on c.id = t.client_id
  left join public.time_entries te on te.task_id = t.id and te.ended_at is not null
  left join public.profiles p on p.id = te.staff_id
  where (public.is_partner() or (public.is_head() and public.can_see_team(t.team_id)))
    and (_month is null or (t.statutory_due_date >= date_trunc('month', _month)::date
      and t.statutory_due_date < (date_trunc('month', _month) + interval '1 month')::date))
  group by t.id, c.name
$$;
revoke execute on function public.assignment_pnl(date) from public, anon;
grant execute on function public.assignment_pnl(date) to authenticated, service_role;

create or replace function public.set_staff_skills(_staff uuid, _skills jsonb) returns void
language plpgsql security definer set search_path = public as $$
begin
  if not public.can_manage_staff(_staff) then raise exception 'Only a partner or this person''s team head can edit skills'; end if;
  update public.profiles set skills = _skills where id = _staff;
end $$;
revoke execute on function public.set_staff_skills(uuid, jsonb) from public, anon;
grant execute on function public.set_staff_skills(uuid, jsonb) to authenticated;

create or replace function public._demo_live_activity() returns void
language plpgsql security definer set search_path = public as $$
declare p record; i int; t timestamptz; r float; app text; dom text; act boolean; idle_tail boolean; field boolean;
  today date := (now() at time zone 'Asia/Kolkata')::date;
begin
  delete from public.activity_events where staff_id in (select id from public.profiles where is_demo) and ts > now() - interval '6 hours';
  for p in select id from public.profiles where is_demo and not public.has_role(id, 'partner') loop
    if exists (select 1 from public.leave_requests l where l.staff_id = p.id and l.status = 'approved' and today between l.from_date and l.to_date) then continue; end if;
    if random() < 0.1 then continue; end if;
    field := random() < 0.08;
    insert into public.attendance(staff_id, date, check_in, is_field, note)
      values (p.id, today, now() - interval '190 minutes', field, case when field then 'Client visit' end)
      on conflict (staff_id, date) do update set check_in = coalesce(public.attendance.check_in, excluded.check_in), check_out = null, is_field = excluded.is_field;
    if field then continue; end if;
    idle_tail := random() < 0.25;
    for i in 0..35 loop
      t := now() - interval '180 minutes' + i * interval '5 minutes';
      r := random(); act := true; dom := null;
      if idle_tail and i >= 32 then app := 'EXCEL.EXE'; act := false;
      elsif r < 0.45 then app := (array['TallyPrime.exe','EXCEL.EXE','Winman.exe'])[1 + floor(random() * 3)::int];
      elsif r < 0.75 then app := 'chrome.exe'; dom := (array['gst.gov.in','incometax.gov.in','mca.gov.in','tdscpc.gov.in'])[1 + floor(random() * 4)::int];
      elsif r < 0.88 then app := 'chrome.exe'; dom := 'economictimes.indiatimes.com';
      elsif r < 0.96 then app := 'chrome.exe'; dom := 'youtube.com';
      else app := 'chrome.exe'; dom := 'gmail.com'; end if;
      insert into public.activity_events(staff_id, ts, app, domain, category, active, seconds)
        values (p.id, t, app, dom, public.categorize_activity(app, dom), act, 300);
    end loop;
    perform public.recompute_activity_daily(p.id, today);
  end loop;
end $$;
revoke execute on function public._demo_live_activity() from public, anon, authenticated;

create or replace function public.demo_refresh_live() returns void
language plpgsql security definer set search_path = public as $$
begin
  if not public.is_partner() then raise exception 'Only partners can refresh demo activity'; end if;
  perform public._demo_live_activity();
end $$;
revoke execute on function public.demo_refresh_live() from public, anon;
grant execute on function public.demo_refresh_live() to authenticated;

create or replace function public.reset_demo_data() returns text
language plpgsql security definer set search_path = public as $$
declare res text;
begin
  if not public.is_partner() then raise exception 'Only partners can reset demo data'; end if;
  delete from public.time_entries where staff_id in (select id from public.profiles where is_demo);
  delete from public.attendance where staff_id in (select id from public.profiles where is_demo);
  delete from public.leave_requests where staff_id in (select id from public.profiles where is_demo);
  delete from public.activity_daily where staff_id in (select id from public.profiles where is_demo);
  delete from public.activity_events where staff_id in (select id from public.profiles where is_demo);
  delete from public.head_ratings where staff_id in (select id from public.profiles where is_demo);
  delete from public.notifications where user_id in (select id from public.profiles where is_demo);
  delete from public.message_outbox where recipient_user in (select id from public.profiles where is_demo);
  delete from public.tasks where is_demo;
  delete from public.clients where is_demo;
  res := public.seed_demo_data();
  perform public._demo_live_activity();
  return res;
end $$;
revoke execute on function public.reset_demo_data() from public, anon;
grant execute on function public.reset_demo_data() to authenticated;

select public._demo_live_activity();