-- MSME Compliance Hub · 0013 buyer identification: document type, purchasing org / group on invoices,
-- document type on payments (from ZMSME_HUB_EXTRACT v1.2)

alter table public.invoice add column if not exists doc_type text;
alter table public.invoice add column if not exists purch_org text;
alter table public.invoice add column if not exists purch_group text;
create index if not exists invoice_purch_group_idx on public.invoice (purch_group);
alter table public.payment_allocation add column if not exists doc_type text;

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
        net_payable, dispute_flag, retention_flag, hold_reason, source_batch, doc_type, purch_org, purch_group)
    values (app.txt(r, 'company_code'), app.txt(r, 'fiscal_year'), app.txt(r, 'doc_no'), coalesce(app.txt(r, 'line_item'), '1'),
            app.txt(r, 'bp_number'), app.txt(r, 'plant'), app.txt(r, 'po_number'),
            case when upper(coalesce(app.txt(r, 'gl_type'), '')) in ('CAPITAL','C','CAP','CAPEX') then 'CAPITAL' else 'REVENUE' end,
            app.txt(r, 'invoice_ref'), app.to_date_any(app.txt(r, 'invoice_date')), app.to_date_any(app.txt(r, 'posting_date')),
            app.to_date_any(app.txt(r, 'delivery_date')), app.to_num(app.txt(r, 'agreed_credit_days'))::int,
            gross, gst, tds, case when base = 'GROSS' then gross else gross - tds end,
            app.to_bool(app.txt(r, 'dispute_flag')), app.to_bool(app.txt(r, 'retention_flag')), app.txt(r, 'hold_reason'), p_batch,
            upper(app.txt(r, 'doc_type')), upper(app.txt(r, 'purch_org')), upper(app.txt(r, 'purch_group')))
    on conflict (company_code, fiscal_year, doc_no, line_item) do update set
       bp_number = excluded.bp_number, plant = excluded.plant, po_number = excluded.po_number, gl_type = excluded.gl_type,
       invoice_ref = excluded.invoice_ref, invoice_date = excluded.invoice_date, posting_date = excluded.posting_date,
       delivery_date = coalesce(excluded.delivery_date, i.delivery_date),
       agreed_credit_days = coalesce(excluded.agreed_credit_days, i.agreed_credit_days),
       gross_amount = excluded.gross_amount, gst_amount = excluded.gst_amount, tds_amount = excluded.tds_amount,
       net_payable = excluded.net_payable, dispute_flag = excluded.dispute_flag, retention_flag = excluded.retention_flag,
       hold_reason = excluded.hold_reason, source_batch = excluded.source_batch,
       doc_type = coalesce(excluded.doc_type, i.doc_type), purch_org = coalesce(excluded.purch_org, i.purch_org),
       purch_group = coalesce(excluded.purch_group, i.purch_group), updated_at = now()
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

create or replace view public.invoice_v with (security_invoker = true) as
select i.id, i.company_code, i.fiscal_year, i.doc_no, i.line_item, i.bp_number, bp.udyam_no,
       coalesce(v.enterprise_name, bp.vendor_name) as vendor_name, i.msme_status, i.msme_class,
       i.plant, p.name as plant_name, i.po_number, i.gl_type, i.invoice_ref, i.invoice_date, i.posting_date,
       i.delivery_date, i.objection_date, i.defect_cleared_date, i.acceptance_date, i.acceptance_source,
       i.agreed_credit_days, i.credit_days, i.appointed_day, i.gross_amount, i.gst_amount, i.tds_amount,
       i.net_payable, i.paid_amount, i.outstanding, i.last_payment_date, i.status, i.days_overdue, i.days_to_due,
       i.dispute_flag, i.hold_reason, i.in_scope, i.interest_to_date,
       (select t.id from public.action_task t where t.invoice_id = i.id and t.status <> 'CLOSED' limit 1) as open_task_id,
       i.doc_type, i.purch_org, i.purch_group
from public.invoice i
left join public.vendor_bp bp on bp.bp_number = i.bp_number
left join public.vendor v on v.udyam_no = bp.udyam_no
left join public.plant p on p.plant_code = i.plant;

create or replace view public.action_task_v with (security_invoker = true) as
select t.id, t.invoice_id, coalesce(t.udyam_no, bp.udyam_no) as udyam_no,
       coalesce(v.enterprise_name, bp.vendor_name) as vendor_name, t.company_code, t.plant, t.bucket, t.title,
       t.owner_group, t.reason_code, t.status, t.escalation_level, t.due_by, t.amount, t.days_overdue,
       t.created_at, t.updated_at, t.closed_at,
       (select count(*) from public.task_comment c where c.task_id = t.id)::int as comment_count,
       i.purch_org, i.purch_group
from public.action_task t
left join public.invoice i on i.id = t.invoice_id
left join public.vendor_bp bp on bp.bp_number = i.bp_number
left join public.vendor v on v.udyam_no = coalesce(t.udyam_no, bp.udyam_no);

grant select on public.invoice_v, public.action_task_v to authenticated;
