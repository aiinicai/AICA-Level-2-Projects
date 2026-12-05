-- MSME Compliance Hub · 0004 RPCs: invoices, alerts & tasks, interest runs, dashboard, help, chat

-- ───────────────────────── invoice view ─────────────────────────
create or replace view public.invoice_v with (security_invoker = true) as
select i.id, i.company_code, i.fiscal_year, i.doc_no, i.line_item, i.bp_number, bp.udyam_no,
       coalesce(v.enterprise_name, bp.vendor_name) as vendor_name, i.msme_status, i.msme_class,
       i.plant, p.name as plant_name, i.po_number, i.gl_type, i.invoice_ref, i.invoice_date, i.posting_date,
       i.delivery_date, i.objection_date, i.defect_cleared_date, i.acceptance_date, i.acceptance_source,
       i.agreed_credit_days, i.credit_days, i.appointed_day, i.gross_amount, i.gst_amount, i.tds_amount,
       i.net_payable, i.paid_amount, i.outstanding, i.last_payment_date, i.status, i.days_overdue, i.days_to_due,
       i.dispute_flag, i.hold_reason, i.in_scope, i.interest_to_date,
       (select t.id from public.action_task t where t.invoice_id = i.id and t.status <> 'CLOSED' limit 1) as open_task_id
from public.invoice i
left join public.vendor_bp bp on bp.bp_number = i.bp_number
left join public.vendor v on v.udyam_no = bp.udyam_no
left join public.plant p on p.plant_code = i.plant;

create or replace function public.overdue_items(p_company_code text default null, p_plant text default null,
  p_udyam_no text default null, p_min_days int default 1, p_limit int default 100)
returns setof public.invoice_v language sql stable security invoker set search_path = public as $$
  select * from public.invoice_v
  where status = 'OVERDUE' and days_overdue >= coalesce(p_min_days, 1)
    and (p_company_code is null or company_code = p_company_code)
    and (p_plant is null or plant = p_plant)
    and (p_udyam_no is null or udyam_no = p_udyam_no)
  order by days_overdue desc, outstanding desc
  limit least(coalesce(p_limit, 100), 1000)
$$;

create or replace function public.upcoming_dues(p_from date default current_date, p_to date default current_date + 7,
  p_company_code text default null, p_plant text default null, p_limit int default 100)
returns setof public.invoice_v language sql stable security invoker set search_path = public as $$
  select * from public.invoice_v
  where in_scope and outstanding > 0.5 and appointed_day between p_from and p_to
    and (p_company_code is null or company_code = p_company_code)
    and (p_plant is null or plant = p_plant)
  order by appointed_day, outstanding desc
  limit least(coalesce(p_limit, 100), 1000)
$$;

create or replace function app.check_invoice_access(p_invoice_id bigint) returns public.invoice
language plpgsql stable security definer set search_path = public as $$
declare i public.invoice;
begin
  select * into i from public.invoice where id = p_invoice_id;
  if not found then raise exception 'Invoice % not found', p_invoice_id; end if;
  if not app.can_see(i.company_code, i.plant) then raise exception 'Not allowed to see this invoice' using errcode = '42501'; end if;
  return i;
end $$;

create or replace function public.calc_interest_whatif(p_principal numeric, p_appointed_day date, p_end_date date,
  p_payments jsonb default '[]'::jsonb)
returns jsonb language plpgsql stable security definer set search_path = public as $$
declare basis text := app.setting_text('part_month_basis', 'CALENDAR'); res jsonb;
begin
  if not app.is_active_user() then raise exception 'Not signed in' using errcode = '42501'; end if;
  select jsonb_build_object(
    'principal', p_principal, 'appointed_day', p_appointed_day, 'end_date', p_end_date,
    'days', greatest(p_end_date - p_appointed_day, 0), 'basis', basis,
    'total', coalesce(round(sum(e.interest), case when app.setting_bool('round_to_rupee', true) then 0 else 2 end), 0),
    'slices', coalesce(jsonb_agg(jsonb_build_object('seg_from', e.seg_from, 'seg_to', e.seg_to, 'block_no', e.block_no,
                'principal', e.principal, 'annual_rate', e.annual_rate, 'days', e.days, 'block_days', e.block_days,
                'interest', round(e.interest, 2)) order by e.seg_from), '[]'::jsonb))
  into res
  from app.interest_engine(p_principal, p_appointed_day, p_end_date, coalesce(p_payments, '[]'::jsonb)) e;
  return res;
end $$;

create or replace function public.invoice_interest(p_invoice_id bigint, p_as_on date default current_date)
returns jsonb language plpgsql stable security definer set search_path = public as $$
declare i public.invoice; v_end date; res jsonb;
begin
  i := app.check_invoice_access(p_invoice_id);
  if not i.in_scope or i.appointed_day is null then
    return jsonb_build_object('invoice_id', i.id, 'total', 0, 'slices', '[]'::jsonb,
      'note', case when not i.in_scope then 'Supplier not a micro/small enterprise for this supply: no Sec 16 interest'
                   else 'Acceptance date unknown: appointed day cannot be computed' end);
  end if;
  v_end := case when i.outstanding > 0.5 then coalesce(p_as_on, current_date) else least(i.last_payment_date, coalesce(p_as_on, current_date)) end;
  res := public.calc_interest_whatif(i.net_payable, i.appointed_day, v_end, app.invoice_payments(i.id));
  return res || jsonb_build_object('invoice_id', i.id, 'doc_no', i.doc_no, 'status', i.status, 'as_on', v_end,
                                   'outstanding', i.outstanding);
end $$;

create or replace function public.invoice_timeline(p_invoice_id bigint) returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare i public.invoice; ev jsonb;
begin
  i := app.check_invoice_access(p_invoice_id);
  select coalesce(jsonb_agg(x order by (x ->> 'date')::date nulls last, x ->> 'seq'), '[]'::jsonb) into ev from (
    select jsonb_build_object('date', i.invoice_date, 'event', 'Invoice dated', 'detail', coalesce(i.invoice_ref, i.doc_no), 'seq', 1) x
    union all select jsonb_build_object('date', i.posting_date, 'event', 'Posted in SAP', 'detail', i.doc_no, 'seq', 2) where i.posting_date is not null
    union all select jsonb_build_object('date', i.delivery_date, 'event', 'Goods/services received (GRN/SES)', 'detail', null, 'seq', 3) where i.delivery_date is not null
    union all select jsonb_build_object('date', i.objection_date, 'event', 'Written objection raised', 'detail', 'within 15 days: acceptance moves to defect-removal date', 'seq', 4) where i.objection_date is not null
    union all select jsonb_build_object('date', i.defect_cleared_date, 'event', 'Defect removed', 'detail', null, 'seq', 5) where i.defect_cleared_date is not null
    union all select jsonb_build_object('date', i.acceptance_date, 'event', 'Accepted', 'detail', i.acceptance_source, 'seq', 6) where i.acceptance_date is not null
    union all select jsonb_build_object('date', i.appointed_day, 'event', 'Appointed day (due)', 'detail', i.credit_days || ' days credit', 'seq', 7) where i.appointed_day is not null
    union all select jsonb_build_object('date', a.clearing_date, 'event', 'Payment ' || a.mode, 'detail', a.clearing_doc || ' · ₹' || a.amount, 'seq', 8)
      from public.payment_allocation a where a.invoice_id = i.id
    union all select jsonb_build_object('date', t.created_at::date, 'event', 'Task opened (' || t.bucket || ')', 'detail', t.title, 'seq', 9)
      from public.action_task t where t.invoice_id = i.id
    union all select jsonb_build_object('date', t.closed_at::date, 'event', 'Task closed', 'detail', t.closed_note, 'seq', 10)
      from public.action_task t where t.invoice_id = i.id and t.closed_at is not null
    union all select jsonb_build_object('date', c.created_at::date, 'event', 'Comment by ' || coalesce(c.user_name, 'user'), 'detail', c.body, 'seq', 11)
      from public.task_comment c join public.action_task t on t.id = c.task_id where t.invoice_id = i.id
  ) s;
  return jsonb_build_object(
    'invoice', (select to_jsonb(v) from public.invoice_v v where v.id = i.id),
    'events', ev, 'interest_to_date', i.interest_to_date,
    'tasks', coalesce((select jsonb_agg(to_jsonb(t) order by t.created_at) from public.action_task t where t.invoice_id = i.id), '[]'::jsonb));
end $$;

-- ───────────────────────── alerts & tasks ─────────────────────────
create or replace view public.action_task_v with (security_invoker = true) as
select t.id, t.invoice_id, coalesce(t.udyam_no, bp.udyam_no) as udyam_no,
       coalesce(v.enterprise_name, bp.vendor_name) as vendor_name, t.company_code, t.plant, t.bucket, t.title,
       t.owner_group, t.reason_code, t.status, t.escalation_level, t.due_by, t.amount, t.days_overdue,
       t.created_at, t.updated_at, t.closed_at,
       (select count(*) from public.task_comment c where c.task_id = t.id)::int as comment_count
from public.action_task t
left join public.invoice i on i.id = t.invoice_id
left join public.vendor_bp bp on bp.bp_number = i.bp_number
left join public.vendor v on v.udyam_no = coalesce(t.udyam_no, bp.udyam_no);

create or replace function app.refresh_tasks(p_as_of date default current_date, out opened int, out closed int, out notified int)
language plpgsql security definer set search_path = public as $$
declare r record; lvl int; rule record; cnt_over int; amt_over numeric; cnt_due int; amt_due numeric;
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
              'AP-' || coalesce(r.plant, r.company_code), 'OPEN',
              (select coalesce(max(level), 0) from public.escalation_rule where r.status = 'OVERDUE' and min_days_overdue <= r.days_overdue),
              r.appointed_day, r.outstanding, r.days_overdue);
      opened := opened + 1;
    end if;
  end loop;

  -- escalation notices for tasks that reached a level today (one per task per level)
  for r in select t.*, e.notify_role, e.description from public.action_task t
             join public.escalation_rule e on e.level = t.escalation_level
            where t.status <> 'CLOSED' and t.escalation_level > 0
              and not exists (select 1 from public.notification n where n.link = '/action-queue?task=' || t.id
                                and n.subject like 'Escalation L' || t.escalation_level || '%') loop
    insert into public.notification (role, channel, subject, body, link)
    values (r.notify_role, 'EMAIL', format('Escalation L%s: %s', r.escalation_level, r.title),
            format('%s days overdue. %s', r.days_overdue, coalesce(r.description, '')), '/action-queue?task=' || r.id);
    notified := notified + 1;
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
end $$;

create or replace function public.refresh_all(p_as_of date default current_date) returns jsonb
language plpgsql security definer set search_path = public as $$
declare nv int; ni int; t record;
begin
  perform app.require_role('ADMIN','AP');
  nv := app.refresh_vendors(p_as_of);
  ni := app.refresh_invoices(p_as_of);
  select * into t from app.refresh_tasks(p_as_of);
  return jsonb_build_object('as_of', p_as_of, 'vendors', nv, 'invoices', ni, 'tasks_opened', t.opened,
                            'tasks_closed', t.closed, 'notifications', t.notified);
end $$;

create or replace function public.task_update(p_task_id bigint, p_status text default null, p_reason_code text default null,
  p_owner_group text default null, p_comment text default null)
returns void language plpgsql security definer set search_path = public as $$
declare t public.action_task; u public.app_user;
begin
  select * into t from public.action_task where id = p_task_id;
  if not found then raise exception 'Task % not found', p_task_id; end if;
  if not app.can_see(t.company_code, t.plant) or app.has_role('VIEWER') and not app.is_system() then
    raise exception 'Not allowed to change this task' using errcode = '42501';
  end if;
  if p_status is not null and p_status not in ('OPEN','IN_PROGRESS','CLOSED') then raise exception 'Unknown status %', p_status; end if;
  update public.action_task set
    status = coalesce(p_status, status), reason_code = coalesce(p_reason_code, reason_code),
    owner_group = coalesce(p_owner_group, owner_group), updated_at = now(),
    closed_at = case when p_status = 'CLOSED' then now() when p_status is not null then null else closed_at end,
    closed_note = case when p_status = 'CLOSED' then coalesce(p_comment, 'Closed manually') else closed_note end
  where id = p_task_id;
  if coalesce(btrim(p_comment), '') <> '' then
    u := app.current_app_user();
    insert into public.task_comment (task_id, user_id, user_name, body)
    values (p_task_id, auth.uid(), coalesce(u.full_name, u.email, 'system'), p_comment);
  end if;
end $$;

create or replace function public.task_create(p_title text, p_invoice_id bigint default null, p_udyam_no text default null,
  p_owner_group text default null, p_note text default null)
returns bigint language plpgsql security definer set search_path = public as $$
declare i public.invoice; v_id bigint;
begin
  perform app.require_role('ADMIN','AP','MDM','PLANT');
  if p_invoice_id is not null then i := app.check_invoice_access(p_invoice_id); end if;
  insert into public.action_task (invoice_id, udyam_no, company_code, plant, bucket, title, owner_group, created_by,
                                  amount, days_overdue, due_by)
  values (p_invoice_id, p_udyam_no, i.company_code, i.plant,
          case when i.status in ('DUE_SOON','OVERDUE') then i.status else 'DATA' end,
          p_title, p_owner_group, auth.uid(), i.outstanding, coalesce(i.days_overdue, 0), i.appointed_day)
  returning id into v_id;
  if coalesce(btrim(p_note), '') <> '' then perform public.task_update(v_id, null, null, null, p_note); end if;
  return v_id;
exception when unique_violation then
  raise exception 'This invoice already has an open task; add a comment to it instead';
end $$;

-- ───────────────────────── interest runs ─────────────────────────
-- per-invoice interest for a period, shared by runs and the interest register
create or replace function app.interest_period_rows(p_company text, p_from date, p_to date)
returns table (invoice_id bigint, principal numeric, appointed_day date, end_date date,
               interest_period numeric, interest_cumulative numeric, rates text, segs jsonb)
language plpgsql stable security definer set search_path = public as $$
declare r record; e record; ip numeric; ic numeric; ov int; rs text[]; sg jsonb; last_d date;
begin
  for r in select i.* from public.invoice i
            where i.in_scope and i.appointed_day is not null and i.appointed_day < p_to
              and (p_company is null or i.company_code = p_company)
              and i.status in ('OVERDUE','PAID_LATE')
              and (i.outstanding > 0.5 or i.last_payment_date >= p_from) loop
    ip := 0; ic := 0; rs := '{}'; sg := '[]'::jsonb; last_d := null;
    for e in select * from app.interest_engine(r.net_payable, r.appointed_day, p_to, app.invoice_payments(r.id)) loop
      ic := ic + e.interest; last_d := e.seg_to;
      ov := least(e.seg_to, p_to) - greatest(e.seg_from, p_from) + 1;
      if ov > 0 then
        ip := ip + e.interest * ov / e.days;
        if not (e.annual_rate::text = any(rs)) then rs := rs || e.annual_rate::text; end if;
        sg := sg || jsonb_build_object('seg_from', greatest(e.seg_from, p_from), 'seg_to', least(e.seg_to, p_to),
                 'block_no', e.block_no, 'principal', e.principal, 'annual_rate', e.annual_rate, 'rate_id', e.rate_id,
                 'days', ov, 'block_days', e.block_days, 'interest', round(e.interest * ov / e.days, 4));
      end if;
    end loop;
    if ip > 0 then
      invoice_id := r.id; principal := r.net_payable; appointed_day := r.appointed_day; end_date := last_d;
      interest_period := round(ip, 2); interest_cumulative := round(ic, 2);
      rates := array_to_string(array(select x || '%' from unnest(rs) x), ' → '); segs := sg;
      return next;
    end if;
  end loop;
end $$;

create or replace view public.interest_run_item_v with (security_invoker = true) as
select it.run_id, it.invoice_id, coalesce(v.enterprise_name, bp.vendor_name) as vendor_name, bp.udyam_no, i.doc_no,
       i.plant, it.appointed_day, it.end_date, it.principal, it.interest_period, it.interest_cumulative, it.rates
from public.interest_run_item it
join public.invoice i on i.id = it.invoice_id
left join public.vendor_bp bp on bp.bp_number = i.bp_number
left join public.vendor v on v.udyam_no = bp.udyam_no;

create or replace function public.create_interest_run(p_run_type text, p_company_code text, p_period_from date, p_period_to date)
returns bigint language plpgsql security definer set search_path = public as $$
declare v_id bigint; r record; s jsonb;
begin
  perform app.require_role('ADMIN','AP');
  if not app.can_see(p_company_code, null) then raise exception 'Not allowed for company %', p_company_code using errcode = '42501'; end if;
  if exists (select 1 from public.interest_run where company_code = p_company_code and status = 'FROZEN'
               and run_type = p_run_type and period_from = p_period_from and period_to = p_period_to) then
    raise exception 'A frozen % run already exists for this period', p_run_type;
  end if;
  perform app.refresh_invoices(least(current_date, p_period_to));
  insert into public.interest_run (run_type, company_code, period_from, period_to, created_by,
                                   params)
  values (p_run_type, p_company_code, p_period_from, p_period_to, auth.uid(),
          jsonb_build_object('part_month_basis', app.setting_text('part_month_basis', 'CALENDAR'),
                             'interest_base', app.setting_text('interest_base', 'GROSS_LESS_TDS')))
  returning id into v_id;
  for r in select * from app.interest_period_rows(p_company_code, p_period_from, p_period_to) loop
    insert into public.interest_run_item values (v_id, r.invoice_id, r.principal, r.appointed_day, r.end_date,
                                                 r.interest_period, r.interest_cumulative, r.rates);
    for s in select * from jsonb_array_elements(r.segs) loop
      insert into public.interest_line (run_id, invoice_id, seg_from, seg_to, block_no, principal, annual_rate, rate_id,
                                        days, block_days, interest)
      values (v_id, r.invoice_id, (s->>'seg_from')::date, (s->>'seg_to')::date, (s->>'block_no')::int,
              (s->>'principal')::numeric, (s->>'annual_rate')::numeric, (s->>'rate_id')::bigint,
              (s->>'days')::int, (s->>'block_days')::int, (s->>'interest')::numeric);
    end loop;
  end loop;
  update public.interest_run set totals = (
    select jsonb_build_object('items', count(*), 'principal_delayed', coalesce(sum(principal), 0),
                              'interest_period', coalesce(sum(interest_period), 0),
                              'interest_cumulative', coalesce(sum(interest_cumulative), 0))
    from public.interest_run_item where run_id = v_id) where id = v_id;
  return v_id;
end $$;

create or replace function public.submit_interest_run(p_run_id bigint) returns void
language plpgsql security definer set search_path = public as $$
begin
  perform app.require_role('ADMIN','AP');
  update public.interest_run set status = 'SUBMITTED', submitted_by = auth.uid(), submitted_at = now()
   where id = p_run_id and status = 'DRAFT';
  if not found then raise exception 'Only a DRAFT run can be submitted'; end if;
  insert into public.notification (role, channel, subject, body, link)
  values ('APPROVER', 'INAPP', 'Interest run awaiting approval', 'Run #' || p_run_id, '/interest/runs/' || p_run_id);
end $$;

create or replace function public.decide_interest_run(p_run_id bigint, p_approve boolean, p_note text default null)
returns void language plpgsql security definer set search_path = public as $$
declare r public.interest_run;
begin
  perform app.require_role('APPROVER');
  select * into r from public.interest_run where id = p_run_id for update;
  if not found or r.status <> 'SUBMITTED' then raise exception 'Only a SUBMITTED run can be approved or rejected'; end if;
  if auth.uid() is not null and auth.uid() in (r.created_by, r.submitted_by) then
    raise exception 'Maker and checker must be different users';
  end if;
  update public.interest_run set status = case when p_approve then 'FROZEN' else 'REJECTED' end,
         decided_by = auth.uid(), decided_at = now(), decision_note = p_note where id = p_run_id;
  if p_approve then
    update public.rate_master set locked = true
     where id in (select distinct rate_id from public.interest_line where run_id = p_run_id);
  end if;
end $$;

-- ───────────────────────── dashboard ─────────────────────────
create or replace function public.dashboard_summary(p_company_code text default null, p_plant text default null,
  p_as_on date default current_date)
returns jsonb language plpgsql stable security definer set search_path = public as $$
declare res jsonb; fy_end date := (app.fy_start_of(p_as_on) + interval '1 year' - interval '1 day')::date;
begin
  if not app.is_active_user() then raise exception 'Not signed in' using errcode = '42501'; end if;
  with _dash as materialized (
    select * from public.invoice i
     where (p_company_code is null or i.company_code = p_company_code) and (p_plant is null or i.plant = p_plant)
       and app.can_see(i.company_code, i.plant))
  select jsonb_build_object(
    'as_on', p_as_on,
    'mse_outstanding', (select jsonb_build_object('amount', coalesce(sum(outstanding), 0), 'count', count(*)) from _dash where in_scope and outstanding > 0.5),
    'due_7', (select jsonb_build_object('amount', coalesce(sum(outstanding), 0), 'count', count(*)) from _dash where status = 'DUE_SOON'),
    'overdue', (select jsonb_build_object('amount', coalesce(sum(d.outstanding), 0), 'count', count(*),
                       'vendors', count(distinct d.bp_number)) from _dash d where d.status = 'OVERDUE'),
    'interest_fy', (select coalesce(sum(interest_to_date - interest_before_fy), 0) from _dash where in_scope),
    'risk_43bh', (select coalesce(sum(outstanding), 0) from _dash where in_scope and msme_status <> 'MED-PROTECTED'
                     and gl_type = 'REVENUE' and outstanding > 0.5 and appointed_day <= fy_end),
    'rate_current', (select bank_rate * multiplier from public.rate_master where status = 'APPROVED'
                       and effective_from <= p_as_on order by effective_from desc limit 1),
    'ageing', (select jsonb_agg(jsonb_build_object('bucket', b.label,
                   'undisputed', coalesce((select sum(outstanding) from _dash d where d.in_scope and d.outstanding > 0.5
                                   and not d.dispute_flag and app.age_bucket(d.appointed_day, p_as_on) = b.label), 0),
                   'disputed', coalesce((select sum(outstanding) from _dash d where d.in_scope and d.outstanding > 0.5
                                   and d.dispute_flag and app.age_bucket(d.appointed_day, p_as_on) = b.label), 0)) order by b.ord)
               from (values (1, 'Not due'), (2, '< 1 yr'), (3, '1-2 yrs'), (4, '2-3 yrs'), (5, '> 3 yrs')) b(ord, label)),
    'by_plant', coalesce((select jsonb_agg(x order by (x->>'amount')::numeric desc) from (
                   select jsonb_build_object('plant', d.plant, 'name', p.name, 'amount', sum(d.outstanding), 'count', count(*)) x
                   from _dash d left join public.plant p on p.plant_code = d.plant
                   where d.status = 'OVERDUE' group by d.plant, p.name) y), '[]'::jsonb),
    'top_vendors', coalesce((select jsonb_agg(x) from (
                   select jsonb_build_object('udyam_no', bp.udyam_no, 'name', coalesce(v.enterprise_name, bp.vendor_name, d.bp_number),
                          'amount', sum(d.outstanding), 'count', count(*), 'max_days', max(d.days_overdue)) x
                   from _dash d left join public.vendor_bp bp on bp.bp_number = d.bp_number
                   left join public.vendor v on v.udyam_no = bp.udyam_no
                   where d.status = 'OVERDUE'
                   group by bp.udyam_no, coalesce(v.enterprise_name, bp.vendor_name, d.bp_number)
                   order by sum(d.outstanding) desc limit 10) y), '[]'::jsonb),
    'trend', (select jsonb_agg(jsonb_build_object('month', to_char(m, 'YYYY-MM'),
                 'overdue_amount', coalesce((select sum(app.outstanding_at(d.id, me)) from _dash d
                                               where d.in_scope and d.appointed_day < me and d.invoice_date <= me
                                                 and (d.last_payment_date is null or d.last_payment_date > me or d.outstanding > 0.5)), 0),
                 'paid_late_amount', coalesce((select sum(a.amount) from public.payment_allocation a join _dash d on d.id = a.invoice_id
                                               where d.in_scope and a.clearing_date > d.appointed_day
                                                 and a.clearing_date between m and me), 0)) order by m)
               from (select m::date m, least((m + interval '1 month' - interval '1 day')::date, p_as_on) me
                       from generate_series(date_trunc('month', p_as_on) - interval '5 months', date_trunc('month', p_as_on), interval '1 month') m) mm),
    'data_quality', jsonb_build_object(
        'sap_mismatch', (select count(*) from public.vendor_v where sap_mismatch),
        'missing_acceptance', (select count(*) from _dash where in_scope and outstanding > 0.5
                                 and (acceptance_source = 'INVOICE_DATE_FALLBACK' or acceptance_date is null)),
        'reverify_due', (select count(*) from public.vendor where reverify_due <= p_as_on),
        'unverified', (select count(*) from public.vendor where derived_status = 'UNVERIFIED')),
    'calendar', coalesce((select jsonb_agg(jsonb_build_object('id', id, 'title', title, 'due_date', due_date, 'status', status,
                     'days_left', due_date - p_as_on) order by due_date)
                   from (select * from public.compliance_event where status <> 'DONE' or due_date >= p_as_on - 30
                         order by due_date limit 6) c), '[]'::jsonb),
    'last_import', (select jsonb_build_object('feed', feed, 'created_at', created_at, 'status', status)
                      from public.import_batch order by created_at desc limit 1))
  into res;
  return res;
end $$;

create or replace function app.age_bucket(p_due date, p_as_on date) returns text
language sql immutable as $$
  select case when p_due is null or p_as_on <= p_due then 'Not due'
              when p_as_on - p_due < 365 then '< 1 yr'
              when p_as_on - p_due < 730 then '1-2 yrs'
              when p_as_on - p_due < 1095 then '2-3 yrs'
              else '> 3 yrs' end
$$;

-- ───────────────────────── data quality ─────────────────────────
create or replace function public.data_quality_issues(p_type text default null) returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare res jsonb := '{}'::jsonb; cnt jsonb := '{}'::jsonb; lst jsonb; n int;
begin
  if not app.is_active_user() then raise exception 'Not signed in' using errcode = '42501'; end if;
  if p_type is null or p_type = 'sap_mismatch' then
    select count(*), coalesce(jsonb_agg(x) filter (where rn <= 200), '[]') into n, lst from (
      select row_number() over (order by overdue_amount desc) rn, jsonb_build_object('udyam_no', udyam_no,
             'name', enterprise_name, 'derived_class', derived_class, 'derived_status', derived_status,
             'sap_tag_class', sap_tag_class, 'bp_numbers', bp_numbers) x from public.vendor_v where sap_mismatch) s;
    res := res || jsonb_build_object('sap_mismatch', lst); cnt := cnt || jsonb_build_object('sap_mismatch', n);
  end if;
  if p_type is null or p_type = 'missing_acceptance' then
    select count(*), coalesce(jsonb_agg(x) filter (where rn <= 200), '[]') into n, lst from (
      select row_number() over (order by i.outstanding desc) rn, jsonb_build_object('invoice_id', i.id, 'doc_no', i.doc_no,
             'vendor_name', i.vendor_name, 'plant', i.plant, 'acceptance_source', i.acceptance_source, 'outstanding', i.outstanding) x
      from public.invoice_v i where i.in_scope and i.outstanding > 0.5
        and (i.acceptance_date is null or i.acceptance_source = 'INVOICE_DATE_FALLBACK')) s;
    res := res || jsonb_build_object('missing_acceptance', lst); cnt := cnt || jsonb_build_object('missing_acceptance', n);
  end if;
  if p_type is null or p_type = 'reverify_due' then
    select count(*), coalesce(jsonb_agg(x) filter (where rn <= 200), '[]') into n, lst from (
      select row_number() over (order by reverify_due) rn, jsonb_build_object('udyam_no', udyam_no, 'name', enterprise_name,
             'reverify_due', reverify_due, 'last_verified_on', last_verified_on) x
      from public.vendor where reverify_due <= current_date) s;
    res := res || jsonb_build_object('reverify_due', lst); cnt := cnt || jsonb_build_object('reverify_due', n);
  end if;
  if p_type is null or p_type = 'unverified' then
    select count(*), coalesce(jsonb_agg(x) filter (where rn <= 200), '[]') into n, lst from (
      select row_number() over (order by udyam_no) rn, jsonb_build_object('udyam_no', udyam_no, 'name', enterprise_name,
             'reason', status_reason) x from public.vendor where derived_status = 'UNVERIFIED') s;
    res := res || jsonb_build_object('unverified', lst); cnt := cnt || jsonb_build_object('unverified', n);
  end if;
  if p_type is null or p_type = 'expired_sap_tag' then
    select count(*), coalesce(jsonb_agg(x) filter (where rn <= 200), '[]') into n, lst from (
      select row_number() over (order by sap_valid_to) rn, jsonb_build_object('bp_number', bp_number, 'udyam_no', udyam_no,
             'vendor_name', vendor_name, 'sap_id_type', sap_id_type, 'sap_valid_to', sap_valid_to) x
      from public.vendor_bp where sap_valid_to < current_date and udyam_no is not null) s;
    res := res || jsonb_build_object('expired_sap_tag', lst); cnt := cnt || jsonb_build_object('expired_sap_tag', n);
  end if;
  return res || jsonb_build_object('counts', cnt);
end $$;

-- ───────────────────────── calendar, notifications ─────────────────────────
create or replace function public.calendar_update(p_id bigint, p_status text, p_notes text default null,
  p_evidence_path text default null) returns void
language plpgsql security definer set search_path = public as $$
begin
  perform app.require_role('ADMIN','AP');
  update public.compliance_event set status = p_status, notes = coalesce(p_notes, notes),
         evidence_path = coalesce(p_evidence_path, evidence_path), updated_at = now() where id = p_id;
  if not found then raise exception 'Calendar event % not found', p_id; end if;
end $$;

create or replace function public.notifications_mark_read(p_ids bigint[]) returns void
language sql security definer set search_path = public as $$
  update public.notification set read_at = now()
  where id = any(p_ids) and read_at is null and (user_id = auth.uid() or role = app.user_role())
$$;

-- ───────────────────────── help ─────────────────────────
create or replace function public.search_help(p_query text, p_limit int default 8)
returns table (id text, section_no int, title text, snippet text, rank real)
language plpgsql stable security definer set search_path = public as $$
declare q tsquery := websearch_to_tsquery('english', coalesce(p_query, ''));
begin
  if not app.is_active_user() then raise exception 'Not signed in' using errcode = '42501'; end if;
  return query
    select h.id, h.section_no, h.title,
           ts_headline('english', h.body_md, q, 'StartSel=<b>,StopSel=</b>,MaxWords=35,MinWords=15,MaxFragments=2'),
           ts_rank(h.search, q)
    from public.help_article h
    where h.status = 'PUBLISHED' and h.search @@ q
    order by ts_rank(h.search, q) desc, h.section_no
    limit least(coalesce(p_limit, 8), 30);
  if not found then   -- fallback: plain substring match (handles section numbers, "43B(h)", Udyam numbers)
    return query
      select h.id, h.section_no, h.title, left(regexp_replace(h.body_md, '\s+', ' ', 'g'), 200), 0.01::real
      from public.help_article h
      where h.status = 'PUBLISHED' and (h.title ilike '%' || p_query || '%' or h.body_md ilike '%' || p_query || '%')
      order by h.section_no limit least(coalesce(p_limit, 8), 30);
  end if;
end $$;

create or replace function public.help_save(p_id text, p_title text, p_body_md text, p_tags text[] default null,
  p_help_keys text[] default null, p_open_point boolean default null) returns void
language plpgsql security definer set search_path = public as $$
begin
  perform app.require_role('ADMIN');
  insert into public.help_article (id, section_no, title, body_md, tags, help_keys, open_point, reviewed_on)
  values (p_id, coalesce((select max(section_no) + 1 from public.help_article), 1), p_title, p_body_md,
          coalesce(p_tags, '{}'), coalesce(p_help_keys, '{}'), coalesce(p_open_point, false), current_date)
  on conflict (id) do update set title = excluded.title, body_md = excluded.body_md,
     tags = coalesce(p_tags, help_article.tags), help_keys = coalesce(p_help_keys, help_article.help_keys),
     open_point = coalesce(p_open_point, help_article.open_point), version = help_article.version + 1,
     reviewed_on = current_date, updated_at = now();
end $$;

-- ───────────────────────── chat log ─────────────────────────
create or replace function public.chat_log(p_session_id uuid, p_role text, p_content text, p_tools jsonb default null,
  p_input_tokens int default null, p_output_tokens int default null)
returns uuid language plpgsql security definer set search_path = public as $$
declare v_sid uuid := p_session_id;
begin
  if auth.uid() is null or not app.is_active_user() then raise exception 'Not signed in' using errcode = '42501'; end if;
  if v_sid is null then
    insert into public.chat_session (user_id, title) values (auth.uid(), left(p_content, 80)) returning id into v_sid;
  elsif not exists (select 1 from public.chat_session where id = v_sid and user_id = auth.uid()) then
    raise exception 'Chat session not found' using errcode = 'P0002';
  end if;
  insert into public.chat_message (session_id, user_id, role, content, tools_used, input_tokens, output_tokens)
  values (v_sid, auth.uid(), p_role, p_content, p_tools, p_input_tokens, p_output_tokens);
  return v_sid;
end $$;
