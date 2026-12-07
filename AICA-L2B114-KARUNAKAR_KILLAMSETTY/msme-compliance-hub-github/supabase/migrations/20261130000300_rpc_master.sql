-- MSME Compliance Hub · 0003 RPCs: users, settings, rates, vendors, imports

-- ───────────────────────── users ─────────────────────────
create or replace function public.me() returns jsonb
language sql stable security definer set search_path = public as $$
  select coalesce((select jsonb_build_object('id', id, 'email', email, 'full_name', full_name, 'role', role,
                          'company_codes', company_codes, 'plants', plants, 'active', active)
                     from public.app_user where id = auth.uid()),
                  jsonb_build_object('id', auth.uid(), 'active', false))
$$;

create or replace function public.user_upsert(p_email text, p_full_name text, p_role text,
  p_company_codes text[] default null, p_plants text[] default null, p_active boolean default true)
returns uuid language plpgsql security definer set search_path = public as $$
declare v_id uuid; v_auth uuid;
begin
  perform app.require_role('ADMIN');
  if p_role not in ('ADMIN','APPROVER','AP','MDM','PLANT','VIEWER') then raise exception 'Unknown role %', p_role; end if;
  select id into v_auth from auth.users where lower(email) = lower(p_email) limit 1;
  insert into public.app_user (id, email, full_name, role, company_codes, plants, active)
  values (coalesce(v_auth, gen_random_uuid()), lower(p_email), p_full_name, p_role, p_company_codes, p_plants, p_active)
  on conflict (email) do update set full_name = excluded.full_name, role = excluded.role,
     company_codes = excluded.company_codes, plants = excluded.plants, active = excluded.active, updated_at = now()
  returning id into v_id;
  return v_id;
end $$;

-- link Supabase Auth sign-ups to app_user by e-mail; the very first user becomes an active ADMIN
create or replace function app.on_auth_user_created() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  update public.app_user set id = new.id, updated_at = now() where lower(email) = lower(new.email);
  if not found then
    insert into public.app_user (id, email, full_name, role, active)
    values (new.id, lower(new.email), coalesce(new.raw_user_meta_data ->> 'full_name', new.raw_user_meta_data ->> 'name'),
            case when exists (select 1 from public.app_user where role = 'ADMIN') then 'VIEWER' else 'ADMIN' end,
            not exists (select 1 from public.app_user where role = 'ADMIN'));
  end if;
  return new;
end $$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function app.on_auth_user_created();

-- ───────────────────────── settings ─────────────────────────
create or replace function public.update_setting(p_key text, p_value jsonb) returns void
language plpgsql security definer set search_path = public as $$
begin
  perform app.require_role('ADMIN');
  if p_key = 'part_month_basis' and p_value #>> '{}' not in ('CALENDAR','DAYS_30') then
    raise exception 'part_month_basis must be CALENDAR or DAYS_30';
  end if;
  if p_key = 'max_credit_days' and (p_value #>> '{}')::int > 45 then
    raise exception 'max_credit_days cannot exceed 45 (MSMED Act Sec 15)';
  end if;
  update public.app_setting set value = p_value where key = p_key;
  if not found then raise exception 'Unknown setting %', p_key; end if;
end $$;

-- ───────────────────────── rate master (maker-checker) ─────────────────────────
create or replace view public.rate_master_v with (security_invoker = true) as
select r.id, r.effective_from,
       (lead(r.effective_from) over (partition by (r.status = 'APPROVED') order by r.effective_from) - 1) as effective_to,
       r.repo_rate, r.msf_spread, r.bank_rate, r.multiplier, r.msme_rate, r.reference, r.status,
       r.created_by, r.created_at, r.approved_by, r.approved_at, r.decision_note, r.locked
from public.rate_master r;

create or replace function public.save_rate(p_effective_from date, p_repo_rate numeric,
  p_msf_spread numeric default 0.25, p_bank_rate numeric default null, p_multiplier numeric default 3,
  p_reference text default null)
returns bigint language plpgsql security definer set search_path = public as $$
declare v_id bigint;
begin
  perform app.require_role('ADMIN');
  if p_repo_rate <= 0 or p_repo_rate > 20 then raise exception 'Repo rate % looks wrong', p_repo_rate; end if;
  if exists (select 1 from public.rate_master where effective_from = p_effective_from and (locked or status = 'APPROVED')) then
    raise exception 'An approved rate already exists from %; add a new effective date instead', p_effective_from;
  end if;
  delete from public.rate_master where effective_from = p_effective_from and status in ('PENDING','REJECTED');
  insert into public.rate_master (effective_from, repo_rate, msf_spread, bank_rate, multiplier, reference, status, created_by)
  values (p_effective_from, p_repo_rate, coalesce(p_msf_spread, 0.25),
          coalesce(p_bank_rate, p_repo_rate + coalesce(p_msf_spread, 0.25)), coalesce(p_multiplier, 3),
          p_reference, 'PENDING', auth.uid())
  returning id into v_id;
  insert into public.notification (role, channel, subject, body, link)
  values ('APPROVER', 'INAPP', 'MSME rate awaiting approval',
          format('Rate from %s: repo %s%%, bank rate %s%%', p_effective_from, p_repo_rate,
                 coalesce(p_bank_rate, p_repo_rate + coalesce(p_msf_spread, 0.25))), '/rates');
  return v_id;
end $$;

create or replace function public.approve_rate(p_id bigint, p_approve boolean, p_note text default null)
returns void language plpgsql security definer set search_path = public as $$
declare r public.rate_master;
begin
  perform app.require_role('APPROVER');
  select * into r from public.rate_master where id = p_id for update;
  if not found then raise exception 'Rate % not found', p_id; end if;
  if r.status <> 'PENDING' then raise exception 'Rate is already %', r.status; end if;
  if r.created_by is not null and r.created_by = auth.uid() then
    raise exception 'Maker and checker must be different users';
  end if;
  update public.rate_master set status = case when p_approve then 'APPROVED' else 'REJECTED' end,
         approved_by = auth.uid(), approved_at = now(), decision_note = p_note where id = p_id;
  if p_approve then perform public.refresh_all(current_date); end if;
end $$;

-- ───────────────────────── vendors ─────────────────────────
create or replace view public.vendor_v with (security_invoker = true) as
select v.udyam_no, v.enterprise_name, v.org_type, v.major_activity, v.psl_only, v.nic_codes,
       v.incorporation_date, v.commencement_date, v.registration_date, v.derived_status, v.derived_class,
       v.status_reason, v.status_from, v.protected_till, v.reverify_due, v.last_verified_on,
       v.verification_source, v.notes, v.updated_at,
       bp.bp_numbers, bp.sap_tag_class, bp.sap_tag_valid_to,
       (bp.sap_tag_class is distinct from v.derived_class
          and v.derived_status not in ('UNVERIFIED')
          and not (v.derived_status in ('TRADER-PSL','NON-MSME') and bp.sap_tag_class is null)) as sap_mismatch,
       coalesce(ex.open_amount, 0) as open_amount, coalesce(ex.overdue_amount, 0) as overdue_amount,
       coalesce(ex.overdue_count, 0) as overdue_count
from public.vendor v
left join lateral (
  select array_agg(b.bp_number order by b.bp_number) as bp_numbers,
         (array_agg(case b.sap_id_type when 'MSME01' then 'Micro' when 'MSME02' then 'Small' when 'MSME03' then 'Medium' end
                    order by b.sap_valid_to desc nulls last))[1] as sap_tag_class,
         max(b.sap_valid_to) as sap_tag_valid_to
  from public.vendor_bp b where b.udyam_no = v.udyam_no) bp on true
left join lateral (
  select sum(i.outstanding) filter (where i.outstanding > 0) as open_amount,
         sum(i.outstanding) filter (where i.status = 'OVERDUE') as overdue_amount,
         count(*) filter (where i.status = 'OVERDUE') as overdue_count
  from public.invoice i join public.vendor_bp b on b.bp_number = i.bp_number
  where b.udyam_no = v.udyam_no) ex on true;

create or replace function public.search_vendors(p_text text, p_status text default null, p_limit int default 20)
returns setof public.vendor_v language sql stable security definer set search_path = public as $$
  select * from public.vendor_v v
  where app.is_active_user()
    and (p_status is null or v.derived_status = p_status)
    and (coalesce(p_text, '') = '' or v.enterprise_name ilike '%' || p_text || '%' or v.udyam_no ilike '%' || p_text || '%'
         or exists (select 1 from public.vendor_bp b where b.udyam_no = v.udyam_no
                     and (b.bp_number = p_text or b.vendor_name ilike '%' || p_text || '%')))
  order by v.overdue_amount desc, v.enterprise_name
  limit least(coalesce(p_limit, 20), 200)
$$;

create or replace function public.vendor_status_explain(p_udyam_no text, p_as_of date default current_date)
returns jsonb language plpgsql stable security definer set search_path = public as $$
declare d record; v public.vendor; res jsonb;
begin
  if not app.is_active_user() then raise exception 'Not signed in' using errcode = '42501'; end if;
  select * into v from public.vendor where udyam_no = upper(btrim(p_udyam_no));
  select * into d from app.derive_status(upper(btrim(p_udyam_no)), coalesce(p_as_of, current_date));
  select jsonb_build_object(
    'udyam_no', upper(btrim(p_udyam_no)), 'name', v.enterprise_name, 'as_of', coalesce(p_as_of, current_date),
    'status', d.status, 'class', d.class, 'reason', d.reason, 'status_from', d.status_from,
    'protected_till', d.protected_till, 'in_scope', app.in_scope(d.status, d.class),
    'major_activity', v.major_activity, 'registration_date', v.registration_date,
    'last_verified_on', v.last_verified_on, 'reverify_due', v.reverify_due,
    'history', coalesce((select jsonb_agg(jsonb_build_object('fy', fy, 'class_type', class_type, 'class_date', class_date) order by fy desc)
                           from public.udyam_classification where udyam_no = v.udyam_no), '[]'::jsonb),
    'sap_tags', coalesce((select jsonb_agg(jsonb_build_object('bp_number', bp_number, 'sap_id_type', sap_id_type,
                                   'sap_valid_from', sap_valid_from, 'sap_valid_to', sap_valid_to) order by bp_number)
                           from public.vendor_bp where udyam_no = upper(btrim(p_udyam_no))), '[]'::jsonb),
    'sap_mismatch', coalesce((select sap_mismatch from public.vendor_v where udyam_no = v.udyam_no), false))
  into res;
  return res;
end $$;

create or replace function public.vendor_update(p_udyam_no text, p_patch jsonb) returns void
language plpgsql security definer set search_path = public as $$
begin
  perform app.require_role('ADMIN','MDM');
  if exists (select 1 from jsonb_object_keys(p_patch) k where k not in ('notes','reverify_due','psl_only','last_verified_on')) then
    raise exception 'Only notes, reverify_due, psl_only and last_verified_on can be changed here';
  end if;
  update public.vendor set
    notes = case when p_patch ? 'notes' then p_patch ->> 'notes' else notes end,
    reverify_due = case when p_patch ? 'reverify_due' then (p_patch ->> 'reverify_due')::date else reverify_due end,
    psl_only = case when p_patch ? 'psl_only' then (p_patch ->> 'psl_only')::boolean else psl_only end,
    last_verified_on = case when p_patch ? 'last_verified_on' then (p_patch ->> 'last_verified_on')::date else last_verified_on end,
    updated_at = now()
  where udyam_no = p_udyam_no;
  if not found then raise exception 'Vendor % not found', p_udyam_no; end if;
  if p_patch ? 'psl_only' then
    perform app.refresh_vendors(current_date, p_udyam_no);
    perform app.refresh_invoices(current_date, (select array_agg(i.id) from public.invoice i
                                   join public.vendor_bp b on b.bp_number = i.bp_number where b.udyam_no = p_udyam_no));
  end if;
end $$;

-- ───────────────────────── imports ─────────────────────────
create or replace function app.txt(r jsonb, k text) returns text
language sql immutable as $$ select nullif(btrim(r ->> k), '') $$;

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
                                  sap_valid_from, sap_valid_to, pan)
    values (app.txt(r, 'business_partner'), u, app.txt(r, 'vendor_name'), upper(app.txt(r, 'identification_type')),
            app.txt(r, 'responsible_institution'), app.to_date_any(app.txt(r, 'entry_date')),
            app.to_date_any(app.txt(r, 'valid_from')), app.to_date_any(app.txt(r, 'valid_to')), app.txt(r, 'pan'))
    on conflict (bp_number) do update set udyam_no = excluded.udyam_no,
       vendor_name = coalesce(excluded.vendor_name, vendor_bp.vendor_name), sap_id_type = excluded.sap_id_type,
       sap_institution = excluded.sap_institution, sap_entry_date = excluded.sap_entry_date,
       sap_valid_from = excluded.sap_valid_from, sap_valid_to = excluded.sap_valid_to,
       pan = coalesce(excluded.pan, vendor_bp.pan), updated_at = now()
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
        net_payable, dispute_flag, retention_flag, hold_reason, source_batch)
    values (app.txt(r, 'company_code'), app.txt(r, 'fiscal_year'), app.txt(r, 'doc_no'), coalesce(app.txt(r, 'line_item'), '1'),
            app.txt(r, 'bp_number'), app.txt(r, 'plant'), app.txt(r, 'po_number'),
            case when upper(coalesce(app.txt(r, 'gl_type'), '')) in ('CAPITAL','C','CAP','CAPEX') then 'CAPITAL' else 'REVENUE' end,
            app.txt(r, 'invoice_ref'), app.to_date_any(app.txt(r, 'invoice_date')), app.to_date_any(app.txt(r, 'posting_date')),
            app.to_date_any(app.txt(r, 'delivery_date')), app.to_num(app.txt(r, 'agreed_credit_days'))::int,
            gross, gst, tds, case when base = 'GROSS' then gross else gross - tds end,
            app.to_bool(app.txt(r, 'dispute_flag')), app.to_bool(app.txt(r, 'retention_flag')), app.txt(r, 'hold_reason'), p_batch)
    on conflict (company_code, fiscal_year, doc_no, line_item) do update set
       bp_number = excluded.bp_number, plant = excluded.plant, po_number = excluded.po_number, gl_type = excluded.gl_type,
       invoice_ref = excluded.invoice_ref, invoice_date = excluded.invoice_date, posting_date = excluded.posting_date,
       delivery_date = coalesce(excluded.delivery_date, i.delivery_date),
       agreed_credit_days = coalesce(excluded.agreed_credit_days, i.agreed_credit_days),
       gross_amount = excluded.gross_amount, gst_amount = excluded.gst_amount, tds_amount = excluded.tds_amount,
       net_payable = excluded.net_payable, dispute_flag = excluded.dispute_flag, retention_flag = excluded.retention_flag,
       hold_reason = excluded.hold_reason, source_batch = excluded.source_batch, updated_at = now()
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
    insert into public.payment_allocation (invoice_id, clearing_doc, clearing_date, amount, mode)
    values (inv_id, app.txt(r, 'clearing_doc'), app.to_date_any(app.txt(r, 'clearing_date')), amount,
            coalesce(upper(app.txt(r, 'mode')), 'F110'))
    on conflict (invoice_id, clearing_doc) do update set clearing_date = excluded.clearing_date,
       amount = excluded.amount, mode = excluded.mode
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

create or replace function public.import_feed(p_feed text, p_rows jsonb, p_file_name text)
returns jsonb language plpgsql security definer set search_path = public as $$
declare
  v_batch bigint; r jsonb; i int := 0; ins int := 0; upd int := 0; errs int := 0; tot numeric := 0;
  res record; msg text;
begin
  perform app.require_role('ADMIN','AP','MDM');
  if p_feed in ('VENDOR_IDS','UDYAM_BATCH') then perform app.require_role('ADMIN','MDM','AP'); end if;
  if jsonb_typeof(p_rows) <> 'array' then raise exception 'p_rows must be a JSON array of row objects'; end if;
  if jsonb_array_length(p_rows) > 5000 then raise exception 'Send at most 5000 rows per call'; end if;

  insert into public.import_batch (feed, file_name, source, row_count, created_by)
  values (upper(p_feed), p_file_name, case when app.is_system() then 'ODATA' else 'UPLOAD' end,
          jsonb_array_length(p_rows), auth.uid())
  returning id into v_batch;

  for r in select app.norm_row(e) from jsonb_array_elements(p_rows) e loop
    i := i + 1;
    begin
      select * into res from app.import_row(upper(p_feed), r, v_batch);
      if res.inserted then ins := ins + 1; else upd := upd + 1; end if;
      tot := tot + coalesce(res.amount, 0);
    exception when others then
      errs := errs + 1;
      get stacked diagnostics msg = message_text;
      insert into public.import_error (batch_id, row_no, message, payload) values (v_batch, i, msg, r);
    end;
  end loop;

  update public.import_batch set inserted = ins, updated = upd, error_count = errs, control_total = tot,
         status = case when errs = 0 then 'OK' when errs = i then 'FAILED' else 'PARTIAL' end
   where id = v_batch;

  -- re-derive what the feed affects
  if upper(p_feed) in ('VENDOR_IDS','UDYAM_BATCH') then perform app.refresh_vendors(current_date); end if;
  if upper(p_feed) in ('VENDOR_IDS','UDYAM_BATCH','OPEN_ITEMS','ACCEPTANCE','PAYMENTS') then
    perform app.refresh_invoices(current_date);
  end if;

  return jsonb_build_object('batch_id', v_batch, 'row_count', i, 'inserted', ins, 'updated', upd, 'error_count', errs,
    'control_total', tot,
    'errors', coalesce((select jsonb_agg(jsonb_build_object('row_no', row_no, 'message', message) order by row_no)
                          from (select row_no, message from public.import_error where batch_id = v_batch
                                order by row_no limit 50) x), '[]'::jsonb));
end $$;
