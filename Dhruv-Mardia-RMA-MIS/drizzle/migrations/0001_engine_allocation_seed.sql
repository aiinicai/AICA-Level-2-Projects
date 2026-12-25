update public.teams set name = 'Income Tax & TDS' where code = 'IT';
insert into public.teams(code, name) values ('PF','Project Finance'),('OPS','Operations') on conflict (code) do nothing;

alter table public.time_entries add column if not exists is_paused boolean not null default false;

create or replace function public.tasks_before() returns trigger language plpgsql security definer set search_path = public as $$
declare elevated boolean := auth.uid() is null or public.is_partner() or public.is_head();
begin
  if tg_op = 'UPDATE' and not elevated then
    if new.assignee_id is distinct from old.assignee_id or new.fee <> old.fee or new.team_id is distinct from old.team_id then
      raise exception 'Only team heads or partners can reassign or change fees';
    end if;
    if new.status = 'done' and old.status <> 'done' then raise exception 'Only a reviewer can mark a task done'; end if;
    if new.status is distinct from old.status and new.status not in ('in_progress','review') then
      raise exception 'You can only start a task or submit it for review';
    end if;
  end if;
  if tg_op = 'INSERT' and new.assignee_id is not null and new.status in ('created','in_queue') then new.status := 'allocated'; end if;
  if tg_op = 'UPDATE' then
    if new.assignee_id is not null and old.assignee_id is null and new.status in ('created','in_queue') then new.status := 'allocated'; end if;
    if new.status = 'rework' and old.status = 'review' then new.rework_count := old.rework_count + 1; end if;
    if new.status = 'review' and new.first_submitted_at is null then new.first_submitted_at := now(); end if;
    if new.status = 'done' and new.completed_at is null then new.completed_at := now(); end if;
  end if;
  if new.internal_deadline is null and new.statutory_due_date is not null then new.internal_deadline := public.prev_working_day(new.statutory_due_date - 1); end if;
  return new;
end $$;

create or replace function public.engine_insert(_ci uuid, _label text, _due date) returns int language plpgsql security definer set search_path = public as $$
declare c int;
begin
  insert into public.tasks(client_id, compliance_item_id, period_label, title, team_id, status, task_type, statutory_due_date, standard_hours, fee, source, is_demo)
  select cs.client_id, ci.id, _label, _label, ci.team_id, 'in_queue', ci.task_type, _due, ci.standard_hours, cs.fixed_fee, 'engine', cl.is_demo
  from public.client_services cs join public.clients cl on cl.id = cs.client_id join public.compliance_items ci on ci.id = cs.compliance_item_id
  where cs.compliance_item_id = _ci and cs.active and cl.active
  on conflict (client_id, compliance_item_id, period_label) where compliance_item_id is not null do nothing;
  get diagnostics c = row_count;
  return c;
end $$;
revoke execute on function public.engine_insert(uuid, text, date) from public, anon, authenticated;

create or replace function public.generate_monthly_tasks(_month date) returns int language plpgsql security definer set search_path = public as $$
declare m date := date_trunc('month', _month)::date;
  m_end date := (date_trunc('month', _month) + interval '1 month - 1 day')::date;
  ci record; due date; period date; short text; d text; y int; total int := 0;
begin
  if auth.uid() is not null and not public.is_partner() then raise exception 'Only partners can run the engine'; end if;
  for ci in select * from public.compliance_items where active loop
    short := case when ci.form ~ '^(GSTR|CMP|AOC|MGT|DPT|MSME)' then ci.form else ci.name end;
    if ci.frequency = 'monthly' then
      period := (m - make_interval(months => ci.due_month_offset))::date;
      due := make_date(extract(year from m)::int, extract(month from m)::int, least(coalesce(ci.due_day, 1), extract(day from m_end)::int));
      total := total + public.engine_insert(ci.id, short || ' – ' || to_char(period, 'Mon YYYY'), due);
    elsif ci.frequency = 'quarterly' then
      if extract(month from m) in (1,4,7,10) then
        period := (m - interval '3 months')::date;
        due := make_date(extract(year from m)::int, extract(month from m)::int, least(coalesce(ci.due_day, 1), extract(day from m_end)::int));
        total := total + public.engine_insert(ci.id, short || ' – ' || to_char(period, 'Mon') || '–' || to_char(m - interval '1 month', 'Mon YYYY'), due);
      end if;
    elsif ci.due_dates is not null then
      foreach d in array ci.due_dates loop
        for y in extract(year from m)::int .. extract(year from m)::int + 1 loop
          due := to_date(y || '-' || d, 'YYYY-MM-DD');
          if due >= m and due - ci.lead_days <= m_end then
            total := total + public.engine_insert(ci.id, short || ' – ' || to_char(due, 'Mon YYYY'), due);
          end if;
        end loop;
      end loop;
    end if;
  end loop;
  insert into public.engine_runs(month, run_by, created_count, note) values (m, auth.uid(), total, case when auth.uid() is null then 'scheduled/system' else 'manual run' end);
  return total;
end $$;
revoke execute on function public.generate_monthly_tasks(date) from public, anon;
grant execute on function public.generate_monthly_tasks(date) to authenticated, service_role;

create or replace function public.suggest_assignees(_task uuid)
returns table(staff_id uuid, full_name text, designation text, score numeric, spare_hours numeric, skill int, familiarity int, availability numeric, reason text)
language plpgsql stable security definer set search_path = public as $$
#variable_conflict use_column
declare t record; today date := (now() at time zone 'Asia/Kolkata')::date; dl date; wd int;
begin
  select * into t from public.tasks where id = _task;
  if t.id is null then raise exception 'Task not found'; end if;
  if not (public.is_partner() or (public.is_head() and t.team_id = public.current_team())) then raise exception 'Not allowed'; end if;
  dl := greatest(coalesce(t.internal_deadline, today + 7), today);
  select count(*) into wd from generate_series(today, dl, interval '1 day') g(d)
    where extract(dow from g.d) <> 0 and not exists (select 1 from public.holidays h where h.date = g.d::date);
  wd := greatest(wd, 1);
  return query
  with cand as (
    select p.id, p.full_name, p.designation, p.skills from public.profiles p
    where p.team_id = t.team_id and not exists (select 1 from public.user_roles r where r.user_id = p.id and r.role = 'partner')
  ), lv as (
    select c.id, coalesce(sum(least(l.to_date, dl) - greatest(l.from_date, today) + 1), 0)::numeric as leave_days,
      coalesce(bool_or(today between l.from_date and l.to_date), false) as on_leave_today
    from cand c left join public.leave_requests l on l.staff_id = c.id and l.status = 'approved' and l.to_date >= today and l.from_date <= dl
    group by c.id
  ), ld as (
    select c.id, coalesce(sum(greatest(tk.standard_hours - coalesce((select sum(te.minutes) / 60.0 from public.time_entries te where te.task_id = tk.id), 0), 0)), 0) as open_hours
    from cand c left join public.tasks tk on tk.assignee_id = c.id and tk.status <> 'done' and tk.id <> _task and coalesce(tk.internal_deadline, dl) <= dl
    group by c.id
  ), fam as (
    select c.id, count(tk.id)::int as n from cand c
    left join public.tasks tk on tk.assignee_id = c.id and t.client_id is not null and tk.client_id = t.client_id and tk.id <> _task
    group by c.id
  ), sc as (
    select c.id, c.full_name, c.designation, (wd * 8 - lv.leave_days * 8)::numeric as cap, ld.open_hours,
      least(5, greatest(0, coalesce((c.skills ->> t.task_type)::int, 2))) as sk, fam.n as fam_n,
      greatest(0, 1 - lv.leave_days / wd)::numeric as avail, lv.on_leave_today as olt
    from cand c join lv on lv.id = c.id join ld on ld.id = c.id join fam on fam.id = c.id
  )
  select sc.id, sc.full_name, sc.designation,
    round(100 * (0.40 * least(1, greatest(0, (sc.cap - sc.open_hours) / nullif(sc.cap, 0))) + 0.30 * sc.sk / 5.0 + 0.15 * least(sc.fam_n, 5) / 5.0 + 0.15 * sc.avail), 1),
    round(sc.cap - sc.open_hours, 1), sc.sk, sc.fam_n, round(sc.avail, 2),
    concat_ws(' · ', round(sc.cap - sc.open_hours, 1) || 'h spare till ' || to_char(dl, 'DD-Mon'), 'skill ' || sc.sk || '/5',
      case when sc.fam_n > 0 then sc.fam_n || ' past tasks for client' else 'new to client' end,
      case when sc.avail < 1 then 'some leave before deadline' end)
  from sc where not sc.olt
  order by 4 desc;
end $$;
revoke execute on function public.suggest_assignees(uuid) from public, anon;
grant execute on function public.suggest_assignees(uuid) to authenticated, service_role;

create or replace function public.seed_demo_data() returns text language plpgsql security definer set search_path = public as $$
declare today date := (now() at time zone 'Asia/Kolkata')::date; wk_start date; tk record; p record; m date; d date;
  a uuid; st public.task_status; comp timestamptz; rw int; rr numeric; hrs numeric; n int; i int; day date; s timestamptz; mins int; head uuid;
begin
  if exists (select 1 from public.clients where is_demo) then return 'already seeded'; end if;
  perform setseed(0.42);
  wk_start := today - (extract(isodow from today)::int - 1);

  with v(name, cons, pan, gstin, tan, cin, contact, phone, industry, kind) as (values
    ('Shree Ambika Textiles','Proprietorship','ABCPA1234K','24ABCPA1234K1Z5',null,null,'Rameshbhai Patel','98250 10001','Textile trading – Ring Road','T'),
    ('Laxmi Saree Emporium','Partnership','AAFFL2345M','24AAFFL2345M1Z2','SRTL01234A',null,'Mahesh Agarwal','98250 10002','Textile trading – Ring Road','T'),
    ('Krishna Fabrics','Proprietorship','BCKPK3456N','24BCKPK3456N1Z8',null,null,'Kishan Jain','98250 10003','Textile trading – Ring Road','T'),
    ('Om Synthetics','Partnership','AAFFO4567P','24AAFFO4567P1Z1','SRTO02345B',null,'Sunil Bansal','98250 10004','Textile trading – Ring Road','T'),
    ('Navkar Diamonds','Partnership','AAFFN5678Q','24AAFFN5678Q1Z4','SRTN03456C',null,'Jayesh Shah','98250 10005','Diamond unit – Varachha','D'),
    ('Ratnadeep Gems','Proprietorship','CDRPR6789R','24CDRPR6789R1Z7',null,null,'Bharat Savani','98250 10006','Diamond unit – Varachha','D'),
    ('Shubh Labh Diamonds','Proprietorship','DESPS7890S','24DESPS7890S1Z3',null,null,'Vipul Dholakia','98250 10007','Diamond unit – Varachha','D'),
    ('Tapi Infra Projects Pvt Ltd','Private Limited','AABCT8901T','24AABCT8901T1Z6','SRTT04567D','U45200GJ2015PTC012345','Hardik Desai','98250 10008','Infrastructure','P'),
    ('Suryoday Weaving Pvt Ltd','Private Limited','AABCS9012U','24AABCS9012U1Z9','SRTS05678E','U17110GJ2012PTC067890','Chirag Kapadia','98250 10009','Weaving – Sachin GIDC','P'),
    ('Sunrise Exports LLP','LLP','AAKFS0123V','24AAKFS0123V1Z2','SRTS06789F','AAB-1234','Ankit Modi','98250 10010','Textile exports','L'),
    ('Vraj Logistics LLP','LLP','AAKFV1234W','24AAKFV1234W1Z5','SRTV07890G','AAC-5678','Parth Vora','98250 10011','Logistics','L'),
    ('Amit Shah','Individual','EFGPS2345X',null,null,null,'Amit Shah','98250 10012','Salaried – IT professional','S'),
    ('Pooja Desai','Individual','FGHPD3456Y',null,null,null,'Pooja Desai','98250 10013','Salaried – Bank officer','S'),
    ('Nirav Mehta','Individual','GHIPM4567Z',null,null,null,'Nirav Mehta','98250 10014','Salaried – Doctor (hospital)','S'),
    ('Hiral Jariwala','Individual','HIJPJ5678A',null,null,null,'Hiral Jariwala','98250 10015','Salaried – Teacher','S')
  ), ins as (
    insert into public.clients(name, constitution, pan, gstin, tan, cin, contact_person, phone, email, city, industry, is_demo)
    select v.name, v.cons, v.pan, v.gstin, v.tan, v.cin, v.contact, v.phone, lower(regexp_replace(split_part(v.name,' ',1),'[^a-zA-Z]','','g')) || '@example.in', 'Surat', v.industry, true from v
    returning id, name
  )
  insert into public.client_services(client_id, compliance_item_id, fixed_fee)
  select ins.id, ci.id, f.fee from ins join v on v.name = ins.name
  join (values
    ('T','GSTR1M',1500),('T','GSTR3BM',2000),('T','TDSDEP',1000),('T','ADVTAX',2500),('T','TAR',35000),('T','ITRAUD',5000),('T','GSTR9',15000),
    ('D','GSTR1Q',2500),('D','GSTR3BQ',2500),('D','TDSDEP',1000),('D','ADVTAX',3000),('D','TAR',45000),('D','ITRAUD',6000),
    ('P','GSTR1M',2500),('P','GSTR3BM',3000),('P','TDSDEP',1500),('P','TDSQ',4000),('P','ADVTAX',5000),('P','TAR',75000),('P','ITRAUD',10000),('P','AOC4',8000),('P','MGT7',6000),('P','MSME1',1500),('P','GSTR9',25000),
    ('L','GSTR1M',2000),('L','GSTR3BM',2500),('L','TDSDEP',1200),('L','ADVTAX',4000),('L','TAR',50000),('L','ITRAUD',8000),('L','GSTR9',20000),
    ('S','ADVTAX',1500),('S','ITRNA',2500)
  ) f(kind, code, fee) on f.kind = v.kind
  join public.compliance_items ci on ci.code = f.code;

  for m in select generate_series(date '2026-09-01', date_trunc('month', today)::date, interval '1 month')::date loop
    perform public.generate_monthly_tasks(m);
  end loop;

  insert into public.tasks(client_id, title, team_id, status, task_type, statutory_due_date, internal_deadline, standard_hours, fee, source, is_demo)
  select (select id from public.clients where name = x.client), x.title, (select id from public.teams where code = x.team), 'in_queue', x.tt, null, today + x.off, x.hrs, x.fee, 'adhoc', true
  from (values
    ('Tapi Infra Projects Pvt Ltd','CMA data & projections for bank renewal','PF','general',-20,16,25000),
    ('Navkar Diamonds','Project report for term loan','PF','general',5,20,40000),
    ('Suryoday Weaving Pvt Ltd','Stock statement review – Nov 2026','PF','general',2,4,5000),
    ('Sunrise Exports LLP','Export packing credit renewal papers','PF','general',12,8,15000),
    (null,'Renew partner DSC tokens','OPS','general',3,2,0),
    (null,'Client KYC file update – Q3','OPS','general',-2,6,0),
    (null,'Raise fee invoices – Nov 2026','OPS','general',1,5,0),
    ('Vraj Logistics LLP','Notice reply – GST ASMT-10','GST','gst_return',4,6,12000),
    ('Amit Shah','Reply to income tax intimation u/s 143(1)','IT','itr',6,3,3000)
  ) x(client, title, team, tt, off, hrs, fee);

  for tk in select * from public.tasks where is_demo order by internal_deadline nulls last, id loop
    select pr.id into a from public.profiles pr
      where pr.team_id = tk.team_id and pr.is_demo and not exists (select 1 from public.user_roles r where r.user_id = pr.id and r.role = 'partner')
      order by random() * (1 + coalesce((pr.skills ->> tk.task_type)::int, 2)) * (case when pr.is_team_head then 0.4 else 1 end) desc limit 1;
    rr := random(); comp := null; rw := 0;
    if tk.internal_deadline < today - 2 then
      if rr < 0.06 then st := 'in_progress';
      else
        st := 'done';
        comp := ((tk.internal_deadline - (floor(random() * 3))::int + case when random() < 0.14 then 2 + floor(random() * 3)::int else 0 end) + time '16:30')::timestamp at time zone 'Asia/Kolkata';
        if comp > now() then comp := now() - interval '1 day'; end if;
        if random() < 0.12 then rw := 1; end if;
      end if;
    elsif tk.internal_deadline <= today + 3 then
      st := case when rr < 0.4 then 'in_progress' when rr < 0.6 then 'review' when rr < 0.85 then 'allocated' when rr < 0.9 then 'rework' else 'done' end;
      if st = 'done' then comp := now() - interval '1 day'; end if;
      if st = 'rework' then rw := 1; end if;
    else
      st := case when rr < 0.2 then 'in_progress' when rr < 0.85 then 'allocated' else 'in_queue' end;
    end if;
    if st = 'in_queue' or a is null then a := null; st := 'in_queue'; end if;
    update public.tasks set assignee_id = a, status = st, completed_at = comp, rework_count = rw,
      first_submitted_at = case when st in ('review','rework','done') then coalesce(comp - interval '1 day', now() - interval '1 day') end,
      created_at = least(now() - interval '1 day', ((coalesce(tk.internal_deadline, today) - 18)::timestamp at time zone 'Asia/Kolkata'))
    where id = tk.id;

    if a is not null and st in ('in_progress','review','rework','done') then
      hrs := tk.standard_hours * case when st = 'done' then 0.65 + random() * 0.8 else 0.2 + random() * 0.5 end;
      n := least(4, greatest(1, ceil(hrs / 3)::int));
      select pr.id into head from public.profiles pr where pr.team_id = tk.team_id and pr.is_team_head limit 1;
      for i in 1..n loop
        day := least(coalesce((comp at time zone 'Asia/Kolkata')::date, today - 1), today - 1) - (i - 1) * (1 + floor(random() * 2))::int;
        if st <> 'done' and day < wk_start and random() < 0.6 then day := greatest(wk_start, today - 1 - floor(random() * 4)::int); end if;
        if extract(dow from day) = 0 then day := day - 1; end if;
        if day >= today then day := today - 1; end if;
        if extract(dow from day) = 0 then day := day - 1; end if;
        mins := greatest(15, round(hrs * 60 / n))::int;
        s := (day + time '10:15' + make_interval(mins => floor(random() * 300)::int))::timestamp at time zone 'Asia/Kolkata';
        insert into public.time_entries(staff_id, task_id, started_at, ended_at, is_manual, reason, status, activity_match, approved_by)
        values (a, tk.id, s, s + make_interval(mins => mins), random() < 0.06, null,
          case when day < wk_start then 'approved' else 'pending' end, round((0.72 + random() * 0.27)::numeric, 2),
          case when day < wk_start then head end);
      end loop;
    end if;
  end loop;
  update public.time_entries set reason = 'Client visit – logged after returning to office', is_field = true where is_manual and reason is null;

  insert into public.leave_requests(staff_id, leave_type, from_date, to_date, days, reason, status, decided_by)
  select pr.id, x.lt, x.f, x.t, x.t - x.f + 1, x.reason, x.status, case when x.status <> 'pending' then (select h.id from public.profiles h where h.team_id = pr.team_id and h.is_team_head limit 1) end
  from (values
    ('pooja@rma-demo.in','EL', date '2026-11-23', date '2026-11-24', 'Family function in Rajkot', 'approved'),
    ('aman@rma-demo.in','SL', date '2026-11-17', date '2026-11-17', 'Fever', 'approved'),
    ('kavya@rma-demo.in','CL', date '2026-12-02', date '2026-12-02', 'Personal work', 'approved'),
    ('isha@rma-demo.in','EL', date '2026-12-08', date '2026-12-10', 'Travel', 'approved'),
    ('riya@rma-demo.in','CL', date '2026-12-14', date '2026-12-15', 'CA Inter exam preparation', 'pending')
  ) x(email, lt, f, t, reason, status) join public.profiles pr on pr.email = x.email;

  for p in select pr.* from public.profiles pr where pr.is_demo and not exists (select 1 from public.user_roles r where r.user_id = pr.id and r.role = 'partner') loop
    for day in select g.d::date from generate_series(today - 45, today - 1, interval '1 day') g(d)
      where extract(dow from g.d) <> 0 and not exists (select 1 from public.holidays h where h.date = g.d::date)
      order by g.d desc limit 30 loop
      continue when exists (select 1 from public.leave_requests l where l.staff_id = p.id and l.status = 'approved' and day between l.from_date and l.to_date);
      rr := random();
      insert into public.attendance(staff_id, date, check_in, check_out, is_field, lat, lng)
      values (p.id, day,
        (day + time '09:35' + make_interval(mins => floor(random() * 55)::int))::timestamp at time zone 'Asia/Kolkata',
        (day + time '18:25' + make_interval(mins => floor(random() * 70)::int))::timestamp at time zone 'Asia/Kolkata',
        rr < 0.08, case when rr < 0.08 then 21.17 + random() * 0.05 end, case when rr < 0.08 then 72.80 + random() * 0.06 end);
      mins := 380 + floor(random() * 90)::int;
      insert into public.activity_daily(staff_id, date, active_minutes, idle_minutes, work_minutes, neutral_minutes, nonwork_minutes, personal_mail_flags, top_apps, top_domains)
      values (p.id, day, mins, 20 + floor(random() * 50)::int, round(mins * (0.72 + random() * 0.18))::int, round(mins * 0.08)::int,
        greatest(0, mins - round(mins * (0.72 + random() * 0.18))::int - round(mins * 0.08)::int), floor(random() * 3)::int,
        jsonb_build_array(jsonb_build_object('name','Tally Prime','minutes', 120 + floor(random() * 90)::int), jsonb_build_object('name','Excel','minutes', 80 + floor(random() * 60)::int), jsonb_build_object('name','Chrome','minutes', 60 + floor(random() * 60)::int)),
        jsonb_build_array(jsonb_build_object('name','gst.gov.in','minutes', 30 + floor(random() * 60)::int), jsonb_build_object('name','incometax.gov.in','minutes', 20 + floor(random() * 50)::int), jsonb_build_object('name','youtube.com','minutes', floor(random() * 15)::int)));
    end loop;
    for m in select generate_series(date '2026-09-01', date '2026-11-01', interval '1 month')::date loop
      insert into public.head_ratings(staff_id, month, rating, rated_by)
      values (p.id, m, 3 + floor(random() * 2.6)::int,
        case when p.is_team_head then (select id from public.profiles where email = 'rajeev@rma-demo.in')
          else (select h.id from public.profiles h where h.team_id = p.team_id and h.is_team_head limit 1) end)
      on conflict do nothing;
    end loop;
  end loop;

  insert into public.notifications(user_id, title, body, link)
  select pr.id, x.title, x.body, '/tasks' from (values
    ('riya@rma-demo.in','New task assigned','Advance tax – Dec 2026 for Amit Shah'),
    ('riya@rma-demo.in','Rework requested','Please recheck the 26AS mismatch before filing'),
    ('nisha@rma-demo.in','Submitted for review','GSTR-3B – Nov 2026 is ready for review'),
    ('nisha@rma-demo.in','Leave request','Manish Agarwal timesheet pending approval'),
    ('dhruv@rma-demo.in','Monthly engine ran','Tasks for Dec 2026 were created'),
    ('dhruv@rma-demo.in','Leave request pending','Riya Parikh applied for CL on 14-Dec-2026')
  ) x(email, title, body) join public.profiles pr on pr.email = x.email;

  return 'seeded';
end $$;
revoke execute on function public.seed_demo_data() from public, anon, authenticated;
grant execute on function public.seed_demo_data() to service_role;

do $$
begin
  if exists (select 1 from pg_extension where extname = 'pg_cron') or exists (select 1 from pg_available_extensions where name = 'pg_cron') then
    create extension if not exists pg_cron;
    perform cron.schedule('rma-monthly-engine', '30 0 1 * *', $c$select public.generate_monthly_tasks(((now() at time zone 'Asia/Kolkata')::date))$c$);
  end if;
exception when others then
  raise notice 'pg_cron not available: %', sqlerrm;
end $$;