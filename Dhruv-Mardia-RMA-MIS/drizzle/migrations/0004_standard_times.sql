CREATE TABLE public.task_type_standards (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  team_id uuid REFERENCES public.teams(id),
  task_type text NOT NULL DEFAULT 'general',
  standard_hours numeric NOT NULL DEFAULT 1,
  active boolean NOT NULL DEFAULT true
);
GRANT SELECT, INSERT, UPDATE, DELETE ON public.task_type_standards TO authenticated;
GRANT ALL ON public.task_type_standards TO service_role;
ALTER TABLE public.task_type_standards ENABLE ROW LEVEL SECURITY;
CREATE POLICY "read" ON public.task_type_standards FOR SELECT TO authenticated USING (true);
CREATE POLICY "partner or own head write" ON public.task_type_standards FOR ALL TO authenticated
  USING (public.is_partner() OR (public.is_head() AND team_id = public.current_team()))
  WITH CHECK (public.is_partner() OR (public.is_head() AND team_id = public.current_team()));

INSERT INTO public.task_type_standards(name, team_id, task_type, standard_hours)
SELECT v.n, t.id, v.tt, v.h FROM (VALUES
 ('Scrutiny notice reply','IT','itr',6),('Appeal / submission to CIT(A)','IT','itr',10),
 ('GST notice reply','GST','gst_return',4),('GST registration','GST','gst_return',2),
 ('Monthly bookkeeping','ROC','roc',6),('Company incorporation','ROC','roc',8),
 ('Statutory audit – small','AUD','audit',24),('Project report / CMA data','PF','general',10),
 ('Valuation report','PF','general',12),('Client meeting','OPS','general',1)
) v(n, code, tt, h) LEFT JOIN public.teams t ON t.code = v.code
  OR (v.code = 'ROC' AND t.name ILIKE 'Accounts%') OR (v.code = 'AUD' AND t.name = 'Audit')
WHERE t.id IS NOT NULL;

CREATE POLICY "head write own team" ON public.compliance_items FOR UPDATE TO authenticated
  USING (public.is_head() AND team_id = public.current_team()) WITH CHECK (public.is_head() AND team_id = public.current_team());

ALTER TABLE public.clients ADD COLUMN complexity text NOT NULL DEFAULT 'medium' CHECK (complexity IN ('small','medium','large'));
ALTER TABLE public.client_services ADD COLUMN standard_hours_override numeric;

INSERT INTO public.settings(key, value) VALUES ('working_hours_per_day', '8'), ('complexity_factors', '{"small":0.75,"medium":1,"large":1.5}')
ON CONFLICT (key) DO NOTHING;

CREATE OR REPLACE FUNCTION public.engine_insert(_ci uuid, _label text, _due date)
 RETURNS integer LANGUAGE plpgsql SECURITY DEFINER SET search_path TO 'public'
AS $function$
declare c int; f jsonb := coalesce((select value from public.settings where key = 'complexity_factors'), '{}'::jsonb);
begin
  insert into public.tasks(client_id, compliance_item_id, period_label, title, team_id, status, task_type, statutory_due_date, standard_hours, fee, source, is_demo)
  select cs.client_id, ci.id, _label, _label, ci.team_id, 'in_queue', ci.task_type, _due,
    coalesce(cs.standard_hours_override, round(ci.standard_hours * coalesce((f ->> cl.complexity)::numeric, 1) * 4) / 4),
    cs.fixed_fee, 'engine', cl.is_demo
  from public.client_services cs join public.clients cl on cl.id = cs.client_id join public.compliance_items ci on ci.id = cs.compliance_item_id
  where cs.compliance_item_id = _ci and cs.active and cl.active
  on conflict (client_id, compliance_item_id, period_label) where compliance_item_id is not null do nothing;
  get diagnostics c = row_count;
  return c;
end $function$;

CREATE OR REPLACE FUNCTION public.working_hours() RETURNS numeric LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO 'public'
AS $$ select coalesce((select (value #>> '{}')::numeric from public.settings where key = 'working_hours_per_day'), 8) $$;

CREATE OR REPLACE FUNCTION public.suggest_assignees(_task uuid)
 RETURNS TABLE(staff_id uuid, full_name text, designation text, score numeric, spare_hours numeric, skill integer, familiarity integer, availability numeric, reason text)
 LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path TO 'public'
AS $function$
#variable_conflict use_column
declare t record; today date := (now() at time zone 'Asia/Kolkata')::date; dl date; wd int; wh numeric := public.working_hours();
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
    select c.id, c.full_name, c.designation, (wd * wh - lv.leave_days * wh)::numeric as cap, ld.open_hours,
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
end $function$;

CREATE OR REPLACE FUNCTION public.team_free_this_week(_team uuid)
 RETURNS TABLE(staff_id uuid, full_name text, free_hours numeric)
 LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path TO 'public'
AS $function$
#variable_conflict use_column
declare today date := (now() at time zone 'Asia/Kolkata')::date; we date; wh numeric := public.working_hours();
begin
  if not (public.is_partner() or (public.is_head() and _team = public.current_team())) then raise exception 'Not allowed'; end if;
  we := today + ((6 - extract(dow from today)::int + 7) % 7);
  return query
  select p.id, p.full_name, round(
    wh * (select count(*) from generate_series(today, we, interval '1 day') g(d)
      where extract(dow from g.d) <> 0 and not exists (select 1 from public.holidays h where h.date = g.d::date)
        and not exists (select 1 from public.leave_requests l where l.staff_id = p.id and l.status = 'approved' and g.d::date between l.from_date and l.to_date))
    - coalesce((select sum(greatest(tk.standard_hours - coalesce((select sum(te.minutes) / 60.0 from public.time_entries te where te.task_id = tk.id), 0), 0))
        from public.tasks tk where tk.assignee_id = p.id and tk.status <> 'done' and tk.internal_deadline <= we), 0), 1)
  from public.profiles p
  where p.team_id = _team and not exists (select 1 from public.user_roles r where r.user_id = p.id and r.role = 'partner')
  order by p.full_name;
end $function$;
REVOKE EXECUTE ON FUNCTION public.team_free_this_week(uuid) FROM public, anon;
GRANT EXECUTE ON FUNCTION public.team_free_this_week(uuid) TO authenticated;