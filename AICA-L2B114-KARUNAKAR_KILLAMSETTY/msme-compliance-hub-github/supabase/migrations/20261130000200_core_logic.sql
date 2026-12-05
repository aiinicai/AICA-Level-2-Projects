-- MSME Compliance Hub · 0002 core logic
-- Identity helpers, parsing, vendor status, due dates, Sec 16 interest engine.

-- ───────────────────────── identity & roles ─────────────────────────
create or replace function app.jwt_role() returns text
language sql stable as $$
  select coalesce(
    nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'role',
    nullif(current_setting('request.jwt.claim.role', true), ''))
$$;

-- true for cron, SQL editor, migrations and service-role calls (no end-user JWT)
create or replace function app.is_system() returns boolean
language sql stable as $$
  select auth.uid() is null and coalesce(app.jwt_role(), 'service_role') = 'service_role'
$$;

create or replace function app.current_app_user() returns public.app_user
language sql stable security definer set search_path = public as $$
  select u from public.app_user u where u.id = auth.uid() and u.active
$$;

create or replace function app.user_role() returns text
language sql stable security definer set search_path = public as $$
  select role from public.app_user where id = auth.uid() and active
$$;

create or replace function app.is_active_user() returns boolean
language sql stable security definer set search_path = public as $$
  select app.is_system() or exists (select 1 from public.app_user where id = auth.uid() and active)
$$;

create or replace function app.has_role(variadic p_roles text[]) returns boolean
language sql stable security definer set search_path = public as $$
  select app.is_system() or coalesce(app.user_role() = any(p_roles), false)
$$;

create or replace function app.require_role(variadic p_roles text[]) returns void
language plpgsql stable security definer set search_path = public as $$
begin
  if not app.has_role(variadic p_roles) then
    raise exception 'Not allowed: this action needs role %', array_to_string(p_roles, ' or ')
      using errcode = '42501';
  end if;
end $$;

-- company/plant scope used by RLS (portable: no Supabase claims beyond auth.uid())
create or replace function app.can_see(p_company text, p_plant text) returns boolean
language sql stable security definer set search_path = public as $$
  select app.is_system() or exists (
    select 1 from public.app_user u
    where u.id = auth.uid() and u.active
      and (u.company_codes is null or cardinality(u.company_codes) = 0 or p_company = any(u.company_codes))
      and (u.plants is null or cardinality(u.plants) = 0 or p_plant is null or p_plant = any(u.plants)))
$$;

-- ───────────────────────── settings ─────────────────────────
create or replace function app.setting(p_key text) returns jsonb
language sql stable security definer set search_path = public as $$
  select value from public.app_setting where key = p_key
$$;

create or replace function app.setting_int(p_key text, p_default int) returns int
language sql stable as $$ select coalesce((app.setting(p_key) #>> '{}')::int, p_default) $$;

create or replace function app.setting_text(p_key text, p_default text) returns text
language sql stable as $$ select coalesce(app.setting(p_key) #>> '{}', p_default) $$;

create or replace function app.setting_bool(p_key text, p_default boolean) returns boolean
language sql stable as $$ select coalesce((app.setting(p_key) #>> '{}')::boolean, p_default) $$;

-- ───────────────────────── parsing ─────────────────────────
create or replace function app.norm_key(p text) returns text
language sql immutable as $$
  select trim(both '_' from regexp_replace(lower(coalesce(p,'')), '[^a-z0-9]+', '_', 'g'))
$$;

create or replace function app.norm_row(p jsonb) returns jsonb
language sql immutable as $$
  select coalesce(jsonb_object_agg(app.norm_key(k),
           case when jsonb_typeof(v) = 'string' and btrim(v #>> '{}') = '' then 'null'::jsonb else v end), '{}'::jsonb)
  from jsonb_each(p) as e(k, v)
$$;

create or replace function app.to_date_any(p text) returns date
language plpgsql immutable as $$
declare s text := btrim(coalesce(p, ''));
begin
  if s = '' or lower(s) in ('null','00000000','0000-00-00') then return null; end if;
  if s ~ '^\d{4}-\d{2}-\d{2}' then return substr(s, 1, 10)::date; end if;
  if s ~ '^\d{8}$' then return to_date(s, 'YYYYMMDD'); end if;                     -- SAP DATS
  if s ~ '^\d{1,2}[/.-]\d{1,2}[/.-]\d{4}$' then
    return to_date(regexp_replace(s, '[/.-]', '/', 'g'), 'DD/MM/YYYY');          -- Indian order
  end if;
  if s ~ '^\d{1,5}(\.\d+)?$' then return date '1899-12-30' + floor(s::numeric)::int; end if; -- Excel serial
  raise exception 'Unrecognised date "%"', s;
end $$;

create or replace function app.to_num(p text) returns numeric
language plpgsql immutable as $$
declare s text := btrim(coalesce(p, '')); neg boolean := false;
begin
  if s = '' then return null; end if;
  s := replace(replace(replace(s, ',', ''), '₹', ''), ' ', '');
  if right(s, 1) = '-' then neg := true; s := left(s, -1); end if;          -- SAP trailing minus
  if left(s, 1) = '(' and right(s, 1) = ')' then neg := true; s := substr(s, 2, length(s) - 2); end if;
  return case when neg then -s::numeric else s::numeric end;
exception when others then
  raise exception 'Unrecognised amount "%"', p;
end $$;

create or replace function app.to_bool(p text) returns boolean
language sql immutable as $$
  select case when p is null or btrim(p) = '' then false
              else lower(btrim(p)) in ('x','y','yes','true','1','t') end
$$;

-- ───────────────────────── fiscal year helpers ─────────────────────────
create or replace function public.fy_of(p date) returns text
language sql immutable as $$
  select case when extract(month from p) >= 4
    then extract(year from p)::int || '-' || lpad(((extract(year from p)::int + 1) % 100)::text, 2, '0')
    else (extract(year from p)::int - 1) || '-' || lpad((extract(year from p)::int % 100)::text, 2, '0') end
$$;

create or replace function app.fy_start(p_fy text) returns date
language sql immutable as $$ select make_date(left(p_fy, 4)::int, 4, 1) $$;

create or replace function app.fy_start_of(p date) returns date
language sql immutable as $$ select app.fy_start(public.fy_of(p)) $$;

create or replace function app.next_april(p date) returns date
language sql immutable as $$ select app.fy_start_of(p) + interval '1 year' $$;

-- ───────────────────────── vendor status ─────────────────────────
-- Rules (design §5.1), evaluated for the supply date p_as_of:
-- 1 no Udyam → NON-MSME · 2 trading/PSL only → TRADER-PSL · supply before registration → NON-MSME (switch)
-- 3 Micro/Small for the FY (missing year carries the last one forward) → MSE
-- 4 Medium within 3 years of an upward move from Micro/Small → MED-PROTECTED · 5 else MEDIUM
-- no portal data: SAP tag MSME01/02/03 → UNVERIFIED with that class
create or replace function app.derive_status(p_udyam text, p_as_of date,
  out status text, out class text, out reason text, out status_from date, out protected_till date)
language plpgsql stable security definer set search_path = public as $$
declare
  v public.vendor; cur record; prev_small text; up_fy text; tag text; v_fy text := public.fy_of(p_as_of);
  years int := app.setting_int('medium_protection_years', 3);
begin
  if p_udyam is null then
    status := 'NON-MSME'; reason := 'No Udyam number on the vendor master'; return;
  end if;
  select * into v from public.vendor where udyam_no = p_udyam;
  if not found then
    select sap_id_type into tag from public.vendor_bp where udyam_no = p_udyam
      order by sap_valid_to desc nulls last limit 1;
    status := 'UNVERIFIED';
    class := case tag when 'MSME01' then 'Micro' when 'MSME02' then 'Small' when 'MSME03' then 'Medium' end;
    reason := 'Udyam number known only from the SAP tag' || coalesce(' (' || tag || ')', '') || '; not yet verified on the portal';
    return;
  end if;
  if v.udyam_cancelled then
    status := 'NON-MSME'; reason := 'Udyam registration cancelled on the portal'; return;
  end if;
  if v.psl_only then
    status := 'TRADER-PSL'; reason := 'Major activity is trading (registered for priority-sector lending only); outside Sec 15–16'; return;
  end if;
  if app.setting_bool('exclude_pre_registration', true) and v.registration_date is not null and p_as_of < v.registration_date then
    status := 'NON-MSME'; reason := format('Supply dated %s is before Udyam registration on %s', p_as_of, v.registration_date); return;
  end if;

  select c.fy, c.class_type into cur from public.udyam_classification c
   where c.udyam_no = p_udyam and c.fy <= v_fy order by c.fy desc limit 1;
  if cur.fy is null then
    select sap_id_type into tag from public.vendor_bp where udyam_no = p_udyam
      order by sap_valid_to desc nulls last limit 1;
    status := 'UNVERIFIED';
    class := case tag when 'MSME01' then 'Micro' when 'MSME02' then 'Small' when 'MSME03' then 'Medium' end;
    reason := 'No classification on record for FY ' || v_fy || coalesce('; SAP tag ' || tag, '');
    return;
  end if;

  class := cur.class_type;
  status_from := app.fy_start(cur.fy);
  reason := format('%s for FY %s', cur.class_type, cur.fy)
            || case when cur.fy < v_fy then format(' (carried forward to FY %s: latest year missing)', v_fy) else '' end;

  if cur.class_type in ('Micro','Small') then
    status := 'MSE'; return;
  end if;

  -- Medium or above the MSME limits: look for an upward move from Micro/Small (S.O. 4926(E): any upward change)
  select max(c.fy) into prev_small from public.udyam_classification c
   where c.udyam_no = p_udyam and c.fy < cur.fy and c.class_type in ('Micro','Small');
  if prev_small is not null then
    select min(c.fy) into up_fy from public.udyam_classification c
     where c.udyam_no = p_udyam and c.fy > prev_small and c.class_type in ('Medium','Not MSME');
    protected_till := (app.fy_start(up_fy) + make_interval(years => years) - interval '1 day')::date;
    if p_as_of <= protected_till then
      status := 'MED-PROTECTED';
      reason := reason || format('; moved up from Micro/Small in FY %s, keeps MSE benefits until %s (S.O. 4926(E))', up_fy, protected_till);
      return;
    end if;
  end if;
  if cur.class_type = 'Not MSME' then
    status := 'NON-MSME'; class := null;
    reason := reason || '; above the MSME limits for this year';
    return;
  end if;
  status := 'MEDIUM';
  reason := reason || '; medium enterprises are outside Sec 15–16';
end $$;

create or replace function app.in_scope(p_status text, p_class text) returns boolean
language sql immutable as $$
  select p_status in ('MSE','MED-PROTECTED') or (p_status = 'UNVERIFIED' and p_class in ('Micro','Small'))
$$;

create or replace function app.refresh_vendors(p_as_of date default current_date, p_udyam text default null)
returns int language plpgsql security definer set search_path = public as $$
declare n int;
begin
  update public.vendor v set
    derived_status = d.status, derived_class = d.class, status_reason = d.reason,
    status_from = d.status_from, protected_till = d.protected_till, updated_at = now()
  from public.vendor v2 cross join lateral app.derive_status(v2.udyam_no, p_as_of) d
  where v.udyam_no = v2.udyam_no and (p_udyam is null or v.udyam_no = p_udyam)
    and (v.derived_status, v.derived_class, v.status_reason, v.protected_till)
        is distinct from (d.status, d.class, d.reason, d.protected_till);
  get diagnostics n = row_count;
  return n;
end $$;

-- ───────────────────────── Sec 16 interest engine ─────────────────────────
-- Compound interest with monthly rests at multiplier × bank rate in force for each day.
-- Delay day k = appointed_day + k (k = 1..end − appointed_day); the payment day counts as a day of delay.
-- Basis 'CALENDAR': rest at each calendar-month anniversary of the appointed day; part month = days ÷ days in that month.
-- Basis 'DAYS_30' : rest every 30 days of delay; part month = days ÷ 30 (matches the reference FAQ examples).
-- Within a month the interest accrues simply on (principal + interest compounded at earlier rests);
-- it is added to the base at each rest. Payments (date, amount) reduce principal from the next day.
create or replace function app.interest_engine(
  p_principal numeric, p_appointed date, p_end date, p_payments jsonb default '[]'::jsonb, p_basis text default null)
returns table (seg_from date, seg_to date, block_no int, principal numeric, annual_rate numeric,
               rate_id bigint, days int, block_days int, interest numeric)
language plpgsql stable security definer set search_path = public as $$
declare
  basis text := coalesce(p_basis, app.setting_text('part_month_basis', 'CALENDAR'));
  n int := p_end - p_appointed;
  r_from date[]; r_rate numeric[]; r_id bigint[]; ri int := 0;
  pay_d date[]; pay_a numeric[]; pi int := 1;
  p numeric := p_principal; acc numeric := 0; blk_int numeric := 0;
  blk int := 1; blk_start date := p_appointed; blk_end date; blk_len int;
  d date; k int; cur_rate numeric; cur_id bigint; day_int numeric;
  s_from date; s_days int := 0; s_int numeric := 0; s_rate numeric; s_id bigint; s_p numeric; s_blk int; s_len int;
begin
  if p_principal is null or p_principal <= 0 or p_appointed is null or p_end is null or n <= 0 then return; end if;

  select array_agg(effective_from order by effective_from), array_agg(bank_rate * multiplier order by effective_from),
         array_agg(id order by effective_from)
    into r_from, r_rate, r_id
    from public.rate_master where status = 'APPROVED';
  if r_from is null or r_from[1] > p_appointed + 1 then
    raise exception 'No approved MSME interest rate in force on %', p_appointed + 1;
  end if;

  select array_agg(dt order by dt), array_agg(amt order by dt) into pay_d, pay_a
    from (select (e->>'date')::date dt, sum((e->>'amount')::numeric) amt
            from jsonb_array_elements(coalesce(p_payments, '[]'::jsonb)) e
           where (e->>'date')::date <= p_end group by 1) x;
  -- payments on or before the appointed day only reduce the principal
  while pay_d is not null and pi <= cardinality(pay_d) and pay_d[pi] <= p_appointed loop
    p := p - pay_a[pi]; pi := pi + 1;
  end loop;
  if p <= 0 then return; end if;

  blk_end := case when basis = 'DAYS_30' then p_appointed + 30 else (p_appointed + interval '1 month')::date end;
  blk_len := blk_end - blk_start;

  for k in 1..n loop
    d := p_appointed + k;
    if d > blk_end then                                 -- monthly rest
      acc := acc + blk_int; blk_int := 0; blk := blk + 1; blk_start := blk_end;
      blk_end := case when basis = 'DAYS_30' then p_appointed + 30 * blk
                      else (p_appointed + make_interval(months => blk))::date end;
      blk_len := blk_end - blk_start;
    end if;
    while ri < cardinality(r_from) and r_from[ri + 1] <= d loop ri := ri + 1; end loop;
    cur_rate := r_rate[ri]; cur_id := r_id[ri];

    if s_days > 0 and (s_blk <> blk or s_rate <> cur_rate or s_p <> p) then
      seg_from := s_from; seg_to := d - 1; block_no := s_blk; principal := round(s_p, 2); annual_rate := s_rate;
      rate_id := s_id; days := s_days; block_days := s_len; interest := round(s_int, 4);
      return next;
      s_days := 0; s_int := 0;
    end if;
    if s_days = 0 then s_from := d; s_blk := blk; s_rate := cur_rate; s_id := cur_id; s_p := p; s_len := blk_len; end if;

    day_int := (p + acc) * cur_rate / 100 / 12 / blk_len;
    blk_int := blk_int + day_int;
    s_int := s_int + day_int; s_days := s_days + 1;

    while pay_d is not null and pi <= cardinality(pay_d) and pay_d[pi] = d loop
      p := p - pay_a[pi]; pi := pi + 1;
    end loop;
    exit when p <= 0;
  end loop;

  if s_days > 0 then
    seg_from := s_from; seg_to := s_from + s_days - 1; block_no := s_blk; principal := round(s_p, 2);
    annual_rate := s_rate; rate_id := s_id; days := s_days; block_days := s_len; interest := round(s_int, 4);
    return next;
  end if;
end $$;

-- payments of an invoice as engine input
create or replace function app.invoice_payments(p_invoice_id bigint) returns jsonb
language sql stable security definer set search_path = public as $$
  select coalesce(jsonb_agg(jsonb_build_object('date', clearing_date, 'amount', amount) order by clearing_date), '[]'::jsonb)
  from public.payment_allocation where invoice_id = p_invoice_id
$$;

create or replace function app.invoice_interest_total(p_invoice_id bigint, p_as_on date) returns numeric
language sql stable security definer set search_path = public as $$
  select coalesce(sum(e.interest), 0)
  from public.invoice i
  cross join lateral app.interest_engine(i.net_payable, i.appointed_day, p_as_on, app.invoice_payments(i.id)) e
  where i.id = p_invoice_id and i.in_scope and i.appointed_day is not null
$$;

-- outstanding of an invoice at a date (payments up to and including that date)
create or replace function app.outstanding_at(p_invoice_id bigint, p_date date) returns numeric
language sql stable security definer set search_path = public as $$
  select i.net_payable - coalesce((select sum(a.amount) from public.payment_allocation a
                                    where a.invoice_id = i.id and a.clearing_date <= p_date), 0)
  from public.invoice i where i.id = p_invoice_id
$$;

-- ───────────────────────── invoice derivation ─────────────────────────
create or replace function app.refresh_invoices(p_as_of date default current_date, p_ids bigint[] default null)
returns int language plpgsql security definer set search_path = public as $$
declare
  def_days int := app.setting_int('default_credit_days', 15);
  max_days int := app.setting_int('max_credit_days', 45);
  win int := app.setting_int('alert_window_days', 7);
  fy0 date := app.fy_start_of(p_as_of);
  n int; r record;
begin
  -- 1 acceptance, appointed day, MSME status at supply date, payments
  update public.invoice i set
    acceptance_date = x.acc_date,
    acceptance_source = x.acc_src,
    credit_days = least(coalesce(i.agreed_credit_days, def_days), max_days),
    appointed_day = x.acc_date + least(coalesce(i.agreed_credit_days, def_days), max_days),
    msme_status = s.status, msme_class = s.class,
    in_scope = app.in_scope(s.status, s.class),
    paid_amount = coalesce(pay.total, 0),
    outstanding = i.net_payable - coalesce(pay.total, 0),
    last_payment_date = pay.last_date,
    updated_at = now()
  from public.invoice i2
  left join public.vendor_bp bp on bp.bp_number = i2.bp_number
  cross join lateral (
    select case
             when i2.objection_date is not null
                  and i2.objection_date <= coalesce(i2.delivery_date, i2.invoice_date) + 15
               then i2.defect_cleared_date
             else coalesce(i2.delivery_date, i2.invoice_date) end as acc_date,
           case
             when i2.objection_date is not null
                  and i2.objection_date <= coalesce(i2.delivery_date, i2.invoice_date) + 15
               then case when i2.defect_cleared_date is null then null else 'DEFECT_CLEARED' end
             when i2.delivery_date is not null then 'DELIVERY'
             else 'INVOICE_DATE_FALLBACK' end as acc_src) x
  cross join lateral app.derive_status(bp.udyam_no, coalesce(i2.delivery_date, i2.invoice_date)) s
  left join lateral (select sum(a.amount) total, max(a.clearing_date) last_date
                       from public.payment_allocation a where a.invoice_id = i2.id) pay on true
  where i.id = i2.id and (p_ids is null or i.id = any(p_ids));

  -- 2 status and day counts
  update public.invoice i set
    status = case
      when not i.in_scope then 'OUT_OF_SCOPE'
      when i.appointed_day is null then 'NO_ACCEPTANCE'
      when i.outstanding <= 0.5 then case when i.last_payment_date is null or i.last_payment_date <= i.appointed_day
                                          then 'PAID_ON_TIME' else 'PAID_LATE' end
      when p_as_of > i.appointed_day then 'OVERDUE'
      when i.appointed_day - p_as_of <= win then 'DUE_SOON'
      else 'NOT_DUE' end,
    days_overdue = case
      when i.appointed_day is null then 0
      when i.outstanding > 0.5 then greatest(p_as_of - i.appointed_day, 0)
      when i.last_payment_date > i.appointed_day then i.last_payment_date - i.appointed_day
      else 0 end,
    days_to_due = case when i.appointed_day is null then null else i.appointed_day - p_as_of end
  where (p_ids is null or i.id = any(p_ids));
  get diagnostics n = row_count;

  -- 3 cached interest (to date and up to the start of the FY) for delayed items
  update public.invoice set interest_to_date = 0, interest_before_fy = 0
   where (p_ids is null or id = any(p_ids)) and status not in ('OVERDUE','PAID_LATE')
     and (interest_to_date <> 0 or interest_before_fy <> 0);
  for r in select id, outstanding, last_payment_date from public.invoice
            where (p_ids is null or id = any(p_ids)) and status in ('OVERDUE','PAID_LATE') loop
    update public.invoice set
      interest_to_date = round(app.invoice_interest_total(r.id,
                           case when r.outstanding > 0.5 then p_as_of else r.last_payment_date end), 2),
      interest_before_fy = round(app.invoice_interest_total(r.id,
                           least(fy0 - 1, case when r.outstanding > 0.5 then p_as_of else r.last_payment_date end)), 2)
    where id = r.id;
  end loop;
  return n;
end $$;
