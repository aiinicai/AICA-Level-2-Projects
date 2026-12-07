-- MSME Compliance Hub · 0012 SAP BP identification types MSME01–07 and the SAP tag correction report
-- MSME01 Micro · MSME02 Small · MSME03 Medium · MSME04 Medium in 3-year protection (MSE benefits continue)
-- MSME05 Trader (PSL only) – micro/small · MSME06 Trader (PSL only) – medium · MSME07 Not MSME (cancelled / above limits)

insert into public.app_setting (key, value, description) values
  ('sap_id_types', '{"MSME01":"Micro","MSME02":"Small","MSME03":"Medium","MSME04":"Medium – 3-year MSE protection","MSME05":"Trader (PSL only) – Micro/Small","MSME06":"Trader (PSL only) – Medium","MSME07":"Not MSME (cancelled / above limits)"}',
   'SAP BP identification types used for MSME status (BUT0ID). Change only together with SAP customizing.')
on conflict (key) do nothing;

-- traders now keep their Udyam class, so micro/small traders can be told apart from medium traders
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
    class := case tag when 'MSME01' then 'Micro' when 'MSME02' then 'Small' when 'MSME03' then 'Medium' when 'MSME04' then 'Medium' end;
    reason := 'Udyam number known only from the SAP tag' || coalesce(' (' || tag || ')', '') || '; not yet verified on the portal';
    return;
  end if;
  if v.udyam_cancelled then
    status := 'NON-MSME'; reason := 'Udyam registration cancelled on the portal'; return;
  end if;

  select c.fy, c.class_type into cur from public.udyam_classification c
   where c.udyam_no = p_udyam and c.fy <= v_fy order by c.fy desc limit 1;

  if v.psl_only then
    if cur.class_type = 'Not MSME' then
      status := 'NON-MSME'; reason := format('Trader above the MSME limits for FY %s', cur.fy); return;
    end if;
    status := 'TRADER-PSL'; class := cur.class_type;
    status_from := case when cur.fy is not null then app.fy_start(cur.fy) end;
    reason := 'Trader (major activity trading, registered for priority-sector lending only)'
              || coalesce(format(' – %s for FY %s', cur.class_type, cur.fy), '')
              || '; outside Sec 15–16';
    return;
  end if;
  if app.setting_bool('exclude_pre_registration', true) and v.registration_date is not null and p_as_of < v.registration_date then
    status := 'NON-MSME'; reason := format('Supply dated %s is before Udyam registration on %s', p_as_of, v.registration_date); return;
  end if;

  if cur.fy is null then
    select sap_id_type into tag from public.vendor_bp where udyam_no = p_udyam
      order by sap_valid_to desc nulls last limit 1;
    status := 'UNVERIFIED';
    class := case tag when 'MSME01' then 'Micro' when 'MSME02' then 'Small' when 'MSME03' then 'Medium' when 'MSME04' then 'Medium' end;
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

-- the SAP identification type a vendor should carry
create or replace function app.expected_sap_type(p_status text, p_class text) returns text
language sql immutable set search_path = public, pg_temp as $$
  select case
    when p_status = 'MSE' and p_class = 'Micro' then 'MSME01'
    when p_status = 'MSE' and p_class = 'Small' then 'MSME02'
    when p_status = 'MEDIUM' then 'MSME03'
    when p_status = 'MED-PROTECTED' then 'MSME04'
    when p_status = 'TRADER-PSL' and p_class in ('Micro','Small') then 'MSME05'
    when p_status = 'TRADER-PSL' and p_class = 'Medium' then 'MSME06'
    when p_status = 'NON-MSME' then 'MSME07'
    else null end                                   -- UNVERIFIED / trader without class: verify first
$$;

-- vendor_v: mismatch now compares the SAP type itself (catches traders tagged MSME01/02/03)
create or replace view public.vendor_v with (security_invoker = true) as
select v.udyam_no, v.enterprise_name, v.org_type, v.major_activity, v.psl_only, v.nic_codes,
       v.incorporation_date, v.commencement_date, v.registration_date, v.derived_status, v.derived_class,
       v.status_reason, v.status_from, v.protected_till, v.reverify_due, v.last_verified_on,
       v.verification_source, v.notes, v.updated_at,
       bp.bp_numbers, bp.sap_tag_class, bp.sap_tag_valid_to,
       coalesce(app.expected_sap_type(v.derived_status, v.derived_class) is not null and bp.any_differs, false) as sap_mismatch,
       coalesce(ex.open_amount, 0) as open_amount, coalesce(ex.overdue_amount, 0) as overdue_amount,
       coalesce(ex.overdue_count, 0) as overdue_count,
       app.expected_sap_type(v.derived_status, v.derived_class) as expected_sap_type,
       bp.sap_types
from public.vendor v
left join lateral (
  select array_agg(b.bp_number order by b.bp_number) as bp_numbers,
         (array_agg(case b.sap_id_type when 'MSME01' then 'Micro' when 'MSME02' then 'Small'
                                       when 'MSME03' then 'Medium' when 'MSME04' then 'Medium' end
                    order by b.sap_valid_to desc nulls last))[1] as sap_tag_class,
         max(b.sap_valid_to) as sap_tag_valid_to,
         bool_or(b.sap_id_type is distinct from app.expected_sap_type(v.derived_status, v.derived_class)) as any_differs,
         array_agg(distinct b.sap_id_type) filter (where b.sap_id_type is not null) as sap_types
  from public.vendor_bp b where b.udyam_no = v.udyam_no) bp on true
left join lateral (
  select sum(i.outstanding) filter (where i.outstanding > 0) as open_amount,
         sum(i.outstanding) filter (where i.status = 'OVERDUE') as overdue_amount,
         count(*) filter (where i.status = 'OVERDUE') as overdue_count
  from public.invoice i join public.vendor_bp b on b.bp_number = i.bp_number
  where b.udyam_no = v.udyam_no) ex on true;

-- ───── SAP tag correction file (one row per BP) ─────
create or replace function app.rpt_sap_tag(p jsonb) returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare
  d date := coalesce((p->>'as_on')::date, current_date);
  fy_from date := app.fy_start_of(d);
  fy_to date := (app.fy_start_of(d) + interval '1 year' - interval '1 day')::date;
  only_changes boolean := coalesce((p->>'only_changes')::boolean, true);
  rows jsonb; s jsonb;
begin
  with x as (
    select b.bp_number, coalesce(v.enterprise_name, b.vendor_name) vname, b.udyam_no,
           b.sap_id_type cur_type, b.sap_valid_from cur_from, b.sap_valid_to cur_to, b.sap_institution cur_inst,
           st.status, st.class, st.reason, st.protected_till,
           app.expected_sap_type(st.status, st.class) new_type,
           case when upper(coalesce(v.major_activity, '')) like '%MANUF%' then 'MANUFACTURING'
                when upper(coalesce(v.major_activity, '')) like '%SERVIC%' then 'SERVICES'
                when upper(coalesce(v.major_activity, '')) like '%TRAD%' then 'TRADING'
                else b.sap_institution end new_inst
    from public.vendor_bp b
    left join public.vendor v on v.udyam_no = b.udyam_no
    cross join lateral app.derive_status(b.udyam_no, d) st
    where b.udyam_no is not null),
  y as (
    select x.*,
           fy_from as new_from,
           case when new_type = 'MSME04' then greatest(least(protected_till, fy_to + interval '2 years')::date, fy_to) else fy_to end as new_to,
           case when new_type is null then 'REVIEW'
                when cur_type is distinct from new_type then 'CHANGE TYPE'
                when cur_to is null or cur_to < fy_to then 'EXTEND VALIDITY'
                else 'NO CHANGE' end as action
    from x)
  select jsonb_agg(jsonb_build_object(
           'bp_number', bp_number, 'vendor_name', vname, 'udyam_no', udyam_no,
           'current_type', cur_type, 'current_valid_from', cur_from, 'current_valid_to', cur_to,
           'hub_status', status, 'hub_class', class,
           'new_type', new_type, 'new_valid_from', case when new_type is not null then new_from end,
           'new_valid_to', case when new_type is not null then new_to end, 'institution', new_inst,
           'action', action, 'reason', reason) order by action, new_type, bp_number)
    into rows from y where not only_changes or action <> 'NO CHANGE';

  select jsonb_build_object('as_on', d, 'rows', count(*),
           'change_type', count(*) filter (where r->>'action' = 'CHANGE TYPE'),
           'extend_validity', count(*) filter (where r->>'action' = 'EXTEND VALIDITY'),
           'review', count(*) filter (where r->>'action' = 'REVIEW'),
           'by_new_type', (select jsonb_object_agg(k, n) from (
               select coalesce(r2->>'new_type', 'review') k, count(*) n from jsonb_array_elements(coalesce(rows, '[]')) r2 group by 1) z))
    into s from jsonb_array_elements(coalesce(rows, '[]')) r;

  return app.rpt('SAP_TAG', 'SAP BP MSME identification – correction file', p,
    jsonb_build_array(app.col('bp_number','Business Partner'), app.col('vendor_name','Vendor'), app.col('udyam_no','Udyam number'),
      app.col('current_type','Current ID type'), app.col('current_valid_from','Current valid from','date'),
      app.col('current_valid_to','Current valid to','date'), app.col('hub_status','Hub status'), app.col('hub_class','Udyam class'),
      app.col('new_type','New ID type'), app.col('new_valid_from','New valid from','date'), app.col('new_valid_to','New valid to','date'),
      app.col('institution','Responsible institution'), app.col('action','Action'), app.col('reason','Reason')),
    rows, s,
    jsonb_build_array(
      'MSME01 Micro · MSME02 Small · MSME03 Medium · MSME04 Medium in 3-year protection · MSME05 Trader (PSL) micro/small · MSME06 Trader (PSL) medium · MSME07 Not MSME.',
      'CHANGE TYPE = remove the old identification and add the new one (the ID type is part of the key in BUT0ID).',
      'EXTEND VALIDITY = same type, set the new validity (financial year; MSME04 up to the end of the protection window).',
      'REVIEW = no Udyam classification in the Hub; verify on the Udyam portal first.',
      'After updating SAP, re-export BUT0ID and upload it as VENDOR_IDS; SAP mismatches should drop to zero.'));
end $$;

create or replace function public.report_run(p_report_code text, p_params jsonb) returns jsonb
language plpgsql stable security definer set search_path = public as $$
declare p jsonb := coalesce(p_params, '{}'::jsonb);
begin
  if not app.is_active_user() then raise exception 'Not signed in' using errcode = '42501'; end if;
  if p ? 'company_code' and p->>'company_code' is not null and not app.can_see(p->>'company_code', null) then
    raise exception 'Not allowed for company %', p->>'company_code' using errcode = '42501';
  end if;
  return case upper(p_report_code)
    when 'AGEING' then app.rpt_ageing(p) when 'SEC22' then app.rpt_sec22(p) when 'MSME1' then app.rpt_msme1(p)
    when '43BH' then app.rpt_43bh(p) when 'BRSR' then app.rpt_brsr(p)
    when 'INTEREST_REGISTER' then app.rpt_interest_register(p) when 'AC_PACK' then app.rpt_ac_pack(p)
    when 'SAP_TAG' then app.rpt_sap_tag(p)
    else null end;
end $$;

select app.refresh_vendors(current_date);
