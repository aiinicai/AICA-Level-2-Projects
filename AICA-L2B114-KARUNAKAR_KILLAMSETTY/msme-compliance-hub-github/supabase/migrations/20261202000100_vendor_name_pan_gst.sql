-- MSME Compliance Hub · 0021 vendor name, PAN and GSTIN on the vendor ID feed + data-quality checks
--  * VENDOR_IDS accepts vendor_name, pan and gstin (also pan_number / gst_number spellings)
--  * name check: SAP BP name vs Udyam enterprise name, compared after removing M/S, punctuation and legal
--    suffixes (Pvt, Ltd, LLP ...), trigram similarity below 0.5 and neither name contained in the other
--  * PAN / GSTIN check: invalid PAN or GSTIN format, or the PAN inside the GSTIN (characters 3-12) differs

create schema if not exists extensions;
create extension if not exists pg_trgm with schema extensions;
grant usage on schema extensions to authenticated;

alter table public.vendor_bp add column if not exists gstin text;

create or replace function app.norm_name(p text) returns text
language sql immutable set search_path = public, extensions, pg_temp as $$
  -- 1 everything except letters/digits -> one space; 2 drop M/S, Pvt, Ltd ... (twice: neighbours share a space)
  select nullif(btrim(
           regexp_replace(regexp_replace(
             ' ' || btrim(regexp_replace(upper(coalesce(p, '')), '[^A-Z0-9]+', ' ', 'g')) || ' ',
             ' (M S|MESSRS|MS|THE|PVT|PRIVATE|LTD|LIMITED|LLP|INC|CO|COMPANY|CORPN|CORP|AND|N) ', ' ', 'g'),
             ' (M S|MESSRS|MS|THE|PVT|PRIVATE|LTD|LIMITED|LLP|INC|CO|COMPANY|CORPN|CORP|AND|N) ', ' ', 'g')), '')
$$;

create or replace function app.name_similarity(a text, b text) returns numeric
language sql immutable set search_path = public, extensions, pg_temp as $$
  select case when app.norm_name(a) is null or app.norm_name(b) is null then null
              else round(extensions.similarity(app.norm_name(a), app.norm_name(b))::numeric, 2) end
$$;

create or replace function app.name_mismatch(sap_name text, udyam_name text) returns boolean
language sql immutable set search_path = public, extensions, pg_temp as $$
  select case
    when app.norm_name(sap_name) is null or app.norm_name(udyam_name) is null then false
    when app.norm_name(sap_name) = app.norm_name(udyam_name) then false
    when position(app.norm_name(sap_name) in app.norm_name(udyam_name)) > 0
      or position(app.norm_name(udyam_name) in app.norm_name(sap_name)) > 0 then false
    else app.name_similarity(sap_name, udyam_name) < 0.5 end
$$;

-- null = no issue; otherwise a short description
create or replace function app.pan_gstin_issue(p_pan text, p_gstin text) returns text
language sql immutable set search_path = public, pg_temp as $$
  select case
    when p_pan is not null and p_pan !~ '^[A-Z]{5}[0-9]{4}[A-Z]$' then 'PAN format invalid'
    when p_gstin is not null and p_gstin !~ '^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]$' then 'GSTIN format invalid'
    when p_pan is not null and p_gstin is not null and substr(p_gstin, 3, 10) <> p_pan then 'PAN differs from PAN in GSTIN'
    else null end
$$;

create or replace view public.vendor_name_check_v with (security_invoker = true) as
select b.bp_number, b.udyam_no, b.vendor_name as sap_name, v.enterprise_name as udyam_name,
       app.name_similarity(b.vendor_name, v.enterprise_name) as score,
       app.name_mismatch(b.vendor_name, v.enterprise_name) as name_mismatch,
       b.pan, b.gstin, app.pan_gstin_issue(b.pan, b.gstin) as pan_issue
from public.vendor_bp b
left join public.vendor v on v.udyam_no = b.udyam_no;
grant select on public.vendor_name_check_v to authenticated;

create or replace function app.import_row(p_feed text, r jsonb, p_batch bigint, out inserted boolean, out amount numeric)
language plpgsql security definer set search_path = public as $$
declare
  u text; k text; v_fy text; ct text; inv_id bigint; gross numeric; tds numeric; gst numeric;
  base text := app.setting_text('interest_base', 'GROSS_LESS_TDS');
begin
  amount := 0;
  case p_feed
  when 'VENDOR_IDS' then
    if app.txt(r, 'business_partner') is null then raise exception 'business_partner is required'; end if;
    u := upper(app.txt(r, 'udyam_number'));
    if u is not null and u !~ '^UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}$' then raise exception 'Invalid Udyam number "%"', u; end if;
    if u is not null then
      insert into public.vendor (udyam_no, enterprise_name, verification_source)
      values (u, app.txt(r, 'vendor_name'), 'SAP') on conflict (udyam_no) do nothing;
    end if;
    insert into public.vendor_bp (bp_number, udyam_no, vendor_name, sap_id_type, sap_institution, sap_entry_date,
                                  sap_valid_from, sap_valid_to, pan, gstin)
    values (app.txt(r, 'business_partner'), u,
            coalesce(app.txt(r, 'vendor_name'), app.txt(r, 'name'), app.txt(r, 'bp_name')),
            upper(app.txt(r, 'identification_type')),
            app.txt(r, 'responsible_institution'), app.to_date_any(app.txt(r, 'entry_date')),
            app.to_date_any(app.txt(r, 'valid_from')), app.to_date_any(app.txt(r, 'valid_to')),
            upper(replace(coalesce(app.txt(r, 'pan'), app.txt(r, 'pan_number'), app.txt(r, 'pan_no')), ' ', '')),
            upper(replace(coalesce(app.txt(r, 'gstin'), app.txt(r, 'gst_number'), app.txt(r, 'gst_no'), app.txt(r, 'gst')), ' ', '')))
    on conflict (bp_number) do update set udyam_no = excluded.udyam_no,
       vendor_name = coalesce(excluded.vendor_name, vendor_bp.vendor_name), sap_id_type = excluded.sap_id_type,
       sap_institution = excluded.sap_institution, sap_entry_date = excluded.sap_entry_date,
       sap_valid_from = excluded.sap_valid_from, sap_valid_to = excluded.sap_valid_to,
       pan = coalesce(excluded.pan, vendor_bp.pan), gstin = coalesce(excluded.gstin, vendor_bp.gstin), updated_at = now()
    returning (xmax = 0) into inserted;

  when 'UDYAM_BATCH' then
    u := upper(app.txt(r, 'udyam_number'));
    if u is null or u !~ '^UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}$' then raise exception 'Invalid Udyam number "%"', u; end if;
    if lower(coalesce(app.txt(r, 'status'), '')) = 'cancelled' then
      insert into public.vendor as v (udyam_no, enterprise_name, udyam_cancelled, last_verified_on, verification_source, notes)
      values (u, app.txt(r, 'enterprise_name'), true, current_date, 'BATCH', app.txt(r, 'error_message'))
      on conflict (udyam_no) do update set udyam_cancelled = true, last_verified_on = current_date,
         notes = coalesce(excluded.notes, v.notes), updated_at = now()
      returning (xmax = 0) into inserted;
      return;
    end if;
    if coalesce(lower(app.txt(r, 'status')), 'success') <> 'success' then
      raise exception 'Portal verification failed for %: %', u, coalesce(app.txt(r, 'error_message'), app.txt(r, 'status'));
    end if;
    insert into public.vendor as v (udyam_no, enterprise_name, org_type, major_activity, psl_only, nic_codes,
        incorporation_date, commencement_date, registration_date, last_verified_on, reverify_due, verification_source)
    values (u, app.txt(r, 'enterprise_name'), app.txt(r, 'organisation_type'), app.txt(r, 'major_activity'),
            coalesce(app.txt(r, 'major_activity'), '') ilike '%trad%' or coalesce(app.txt(r, 'psl_only'), '') ilike 'y%',
            app.txt(r, 'nic_codes'),
            app.to_date_any(app.txt(r, 'date_of_incorporation')), app.to_date_any(app.txt(r, 'date_of_commencement')),
            app.to_date_any(app.txt(r, 'date_of_udyam_registration')), current_date, app.next_april(current_date), 'BATCH')
    on conflict (udyam_no) do update set enterprise_name = excluded.enterprise_name, org_type = excluded.org_type,
       udyam_cancelled = false,
       major_activity = excluded.major_activity, psl_only = excluded.psl_only,
       nic_codes = coalesce(excluded.nic_codes, v.nic_codes), incorporation_date = excluded.incorporation_date,
       commencement_date = excluded.commencement_date, registration_date = excluded.registration_date,
       last_verified_on = excluded.last_verified_on, reverify_due = excluded.reverify_due,
       verification_source = 'BATCH', updated_at = now()
    returning (xmax = 0) into inserted;
    if app.txt(r, 'gender') is not null or app.txt(r, 'social_category') is not null then
      insert into public.vendor_private (udyam_no, gender, social_category)
      values (u, app.txt(r, 'gender'), app.txt(r, 'social_category'))
      on conflict (udyam_no) do update set gender = excluded.gender, social_category = excluded.social_category;
    end if;
    for k in select key from jsonb_object_keys(r) key where key ~ '^\d{4}_\d{2}_classification_type$' loop
      ct := initcap(lower(app.txt(r, k)));
      if ct is null then continue; end if;
      if replace(lower(ct), ' ', '') in ('notanmsme','notmsme','nonmsme') then ct := 'Not MSME'; end if;
      if ct not in ('Micro','Small','Medium','Not MSME') then raise exception 'Unknown classification "%" in %', ct, k; end if;
      v_fy := replace(left(k, 7), '_', '-');
      insert into public.udyam_classification (udyam_no, fy, class_type, class_date, source)
      values (u, v_fy, ct, app.to_date_any(app.txt(r, replace(k, '_type', '_date'))), 'BATCH')
      on conflict (udyam_no, fy) do update set class_type = excluded.class_type, class_date = excluded.class_date,
         source = excluded.source;
    end loop;

  when 'OPEN_ITEMS' then
    foreach k in array array['company_code','fiscal_year','doc_no','bp_number','invoice_date','gross_amount'] loop
      if app.txt(r, k) is null then raise exception '% is required', k; end if;
    end loop;
    gross := abs(app.to_num(app.txt(r, 'gross_amount')));
    tds := abs(coalesce(app.to_num(app.txt(r, 'tds_amount')), 0));
    gst := abs(coalesce(app.to_num(app.txt(r, 'gst_amount')), 0));
    amount := gross;
    insert into public.invoice as i (company_code, fiscal_year, doc_no, line_item, bp_number, plant, po_number, gl_type,
        invoice_ref, invoice_date, posting_date, delivery_date, agreed_credit_days, gross_amount, gst_amount, tds_amount,
        net_payable, dispute_flag, retention_flag, hold_reason, source_batch, doc_type, purch_org, purch_group, cancelled)
    values (app.txt(r, 'company_code'), app.txt(r, 'fiscal_year'), app.txt(r, 'doc_no'), coalesce(app.txt(r, 'line_item'), '1'),
            app.txt(r, 'bp_number'), app.txt(r, 'plant'), app.txt(r, 'po_number'),
            case when upper(coalesce(app.txt(r, 'gl_type'), '')) in ('CAPITAL','C','CAP','CAPEX') then 'CAPITAL' else 'REVENUE' end,
            app.txt(r, 'invoice_ref'), app.to_date_any(app.txt(r, 'invoice_date')), app.to_date_any(app.txt(r, 'posting_date')),
            app.to_date_any(app.txt(r, 'delivery_date')), app.to_num(app.txt(r, 'agreed_credit_days'))::int,
            gross, gst, tds, case when base = 'GROSS' then gross else gross - tds end,
            app.to_bool(app.txt(r, 'dispute_flag')), app.to_bool(app.txt(r, 'retention_flag')), app.txt(r, 'hold_reason'), p_batch,
            upper(app.txt(r, 'doc_type')), upper(app.txt(r, 'purch_org')), upper(app.txt(r, 'purch_group')),
            app.to_bool(app.txt(r, 'reversed')))
    on conflict (company_code, fiscal_year, doc_no, line_item) do update set
       bp_number = excluded.bp_number, plant = excluded.plant, po_number = excluded.po_number, gl_type = excluded.gl_type,
       invoice_ref = excluded.invoice_ref, invoice_date = excluded.invoice_date, posting_date = excluded.posting_date,
       delivery_date = coalesce(excluded.delivery_date, i.delivery_date),
       agreed_credit_days = coalesce(excluded.agreed_credit_days, i.agreed_credit_days),
       gross_amount = excluded.gross_amount, gst_amount = excluded.gst_amount, tds_amount = excluded.tds_amount,
       net_payable = excluded.net_payable, dispute_flag = excluded.dispute_flag, retention_flag = excluded.retention_flag,
       hold_reason = excluded.hold_reason, source_batch = excluded.source_batch,
       doc_type = coalesce(excluded.doc_type, i.doc_type), purch_org = coalesce(excluded.purch_org, i.purch_org),
       purch_group = coalesce(excluded.purch_group, i.purch_group), cancelled = excluded.cancelled, updated_at = now()
    returning (xmax = 0) into inserted;

  when 'ACCEPTANCE' then
    update public.invoice set
      delivery_date = coalesce(app.to_date_any(app.txt(r, 'delivery_date')), delivery_date),
      objection_date = coalesce(app.to_date_any(app.txt(r, 'objection_date')), objection_date),
      defect_cleared_date = coalesce(app.to_date_any(app.txt(r, 'defect_cleared_date')), defect_cleared_date),
      agreed_credit_days = coalesce(app.to_num(app.txt(r, 'agreed_credit_days'))::int, agreed_credit_days),
      updated_at = now()
    where company_code = app.txt(r, 'company_code') and fiscal_year = app.txt(r, 'fiscal_year')
      and doc_no = app.txt(r, 'doc_no') and line_item = coalesce(app.txt(r, 'line_item'), '1');
    if not found then raise exception 'Invoice %/%/% not loaded yet', app.txt(r, 'company_code'), app.txt(r, 'fiscal_year'), app.txt(r, 'doc_no'); end if;
    inserted := false;

  when 'PAYMENTS' then
    select id into inv_id from public.invoice
     where company_code = app.txt(r, 'company_code') and fiscal_year = app.txt(r, 'fiscal_year')
       and doc_no = app.txt(r, 'doc_no') and line_item = coalesce(app.txt(r, 'line_item'), '1');
    if inv_id is null then raise exception 'Invoice %/%/% not loaded yet', app.txt(r, 'company_code'), app.txt(r, 'fiscal_year'), app.txt(r, 'doc_no'); end if;
    if app.txt(r, 'clearing_doc') is null or app.txt(r, 'clearing_date') is null then raise exception 'clearing_doc and clearing_date are required'; end if;
    amount := abs(app.to_num(app.txt(r, 'amount')));
    insert into public.payment_allocation (invoice_id, clearing_doc, clearing_date, amount, mode, doc_type)
    values (inv_id, app.txt(r, 'clearing_doc'), app.to_date_any(app.txt(r, 'clearing_date')), amount,
            coalesce(upper(app.txt(r, 'mode')), 'F110'), upper(app.txt(r, 'doc_type')))
    on conflict (invoice_id, clearing_doc) do update set clearing_date = excluded.clearing_date,
       amount = excluded.amount, mode = excluded.mode, doc_type = coalesce(excluded.doc_type, payment_allocation.doc_type)
    returning (xmax = 0) into inserted;

  when 'PURCHASES' then
    amount := app.to_num(app.txt(r, 'amount'));
    insert into public.vendor_purchase (company_code, fy, bp_number, amount)
    values (app.txt(r, 'company_code'), app.txt(r, 'fy'), app.txt(r, 'bp_number'), amount)
    on conflict (company_code, fy, bp_number) do update set amount = excluded.amount
    returning (xmax = 0) into inserted;

  when 'INTEREST_PAID' then
    amount := abs(app.to_num(app.txt(r, 'amount')));
    select id into inv_id from public.invoice
     where company_code = app.txt(r, 'company_code') and fiscal_year = app.txt(r, 'fiscal_year')
       and doc_no = app.txt(r, 'doc_no') and line_item = coalesce(app.txt(r, 'line_item'), '1');
    insert into public.interest_payment (bp_number, udyam_no, invoice_id, paid_on, amount, reference)
    values (app.txt(r, 'bp_number'), (select udyam_no from public.vendor_bp where bp_number = app.txt(r, 'bp_number')),
            inv_id, app.to_date_any(app.txt(r, 'paid_on')), amount, app.txt(r, 'reference'));
    inserted := true;
  else
    raise exception 'Unknown feed %', p_feed;
  end case;
end $$;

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
       bp.sap_types,
       coalesce(bp.name_mismatch, false) as name_mismatch,
       coalesce(bp.pan_issue, false) as pan_issue,
       bp.sap_name, bp.pan, bp.gstin
from public.vendor v
left join lateral (
  select array_agg(b.bp_number order by b.bp_number) as bp_numbers,
         (array_agg(case b.sap_id_type when 'MSME01' then 'Micro' when 'MSME02' then 'Small'
                                       when 'MSME03' then 'Medium' when 'MSME04' then 'Medium' end
                    order by b.sap_valid_to desc nulls last))[1] as sap_tag_class,
         max(b.sap_valid_to) as sap_tag_valid_to,
         bool_or(b.sap_id_type is distinct from app.expected_sap_type(v.derived_status, v.derived_class)) as any_differs,
         array_agg(distinct b.sap_id_type) filter (where b.sap_id_type is not null) as sap_types,
         bool_or(app.name_mismatch(b.vendor_name, v.enterprise_name)) as name_mismatch,
         bool_or(app.pan_gstin_issue(b.pan, b.gstin) is not null) as pan_issue,
         (array_agg(b.vendor_name order by b.bp_number) filter (where b.vendor_name is not null))[1] as sap_name,
         (array_agg(b.pan order by b.bp_number) filter (where b.pan is not null))[1] as pan,
         (array_agg(b.gstin order by b.bp_number) filter (where b.gstin is not null))[1] as gstin
  from public.vendor_bp b where b.udyam_no = v.udyam_no) bp on true
left join lateral (
  select sum(i.outstanding) filter (where i.outstanding > 0) as open_amount,
         sum(i.outstanding) filter (where i.status = 'OVERDUE') as overdue_amount,
         count(*) filter (where i.status = 'OVERDUE') as overdue_count
  from public.invoice i join public.vendor_bp b on b.bp_number = i.bp_number
  where b.udyam_no = v.udyam_no) ex on true;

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
  if p_type is null or p_type = 'name_mismatch' then
    select count(*), coalesce(jsonb_agg(x) filter (where rn <= 200), '[]') into n, lst from (
      select row_number() over (order by c.score, c.bp_number) rn,
             jsonb_build_object('bp_number', c.bp_number, 'udyam_no', c.udyam_no, 'sap_name', c.sap_name,
                                'udyam_name', c.udyam_name, 'similarity', c.score) x
      from public.vendor_name_check_v c where c.name_mismatch) s;
    res := res || jsonb_build_object('name_mismatch', lst); cnt := cnt || jsonb_build_object('name_mismatch', n);
  end if;
  if p_type is null or p_type = 'pan_gstin' then
    select count(*), coalesce(jsonb_agg(x) filter (where rn <= 200), '[]') into n, lst from (
      select row_number() over (order by c.bp_number) rn,
             jsonb_build_object('bp_number', c.bp_number, 'udyam_no', c.udyam_no, 'sap_name', c.sap_name,
                                'pan', c.pan, 'gstin', c.gstin, 'issue', c.pan_issue) x
      from public.vendor_name_check_v c where c.pan_issue is not null) s;
    res := res || jsonb_build_object('pan_gstin', lst); cnt := cnt || jsonb_build_object('pan_gstin', n);
  end if;
  return res || jsonb_build_object('counts', cnt);
end $$;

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
        'unverified', (select count(*) from public.vendor where derived_status = 'UNVERIFIED'),
        'name_mismatch', (select count(*) from public.vendor_v where name_mismatch),
        'pan_gstin', (select count(*) from public.vendor_v where pan_issue)),
    'calendar', coalesce((select jsonb_agg(jsonb_build_object('id', id, 'title', title, 'due_date', due_date, 'status', status,
                     'days_left', due_date - p_as_on) order by due_date)
                   from (select * from public.compliance_event where status <> 'DONE' or due_date >= p_as_on - 30
                         order by due_date limit 6) c), '[]'::jsonb),
    'last_import', (select jsonb_build_object('feed', feed, 'created_at', created_at, 'status', status)
                      from public.import_batch order by created_at desc limit 1))
  into res;
  return res;
end $$;
