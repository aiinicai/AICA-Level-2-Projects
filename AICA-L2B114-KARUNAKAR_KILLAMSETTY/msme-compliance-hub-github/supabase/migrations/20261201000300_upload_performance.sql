-- MSME Compliance Hub · 0015 large uploads: no full refresh inside the upload call
-- Cause of "canceling statement due to statement timeout": every upload chunk re-derived ALL invoices
-- including Sec 16 interest. Now: only the uploaded invoices are re-derived (without interest), and a
-- background job (pg_cron, every 5 minutes) runs the full refresh when an upload asked for it.

-- refresh request flag
insert into public.app_setting (key, value, description) values
  ('refresh_requested_at', 'null', 'Set by uploads; the background job runs refresh_all() and clears it.')
on conflict (key) do nothing;

create or replace function app.request_refresh() returns void
language sql security definer set search_path = public as $$
  update public.app_setting set value = to_jsonb(now()) where key = 'refresh_requested_at'
$$;

create or replace function app.run_requested_refresh() returns void
language plpgsql security definer set search_path = public as $$
declare v jsonb;
begin
  select value into v from public.app_setting where key = 'refresh_requested_at' for update skip locked;
  if v is null or v = 'null'::jsonb then return; end if;
  update public.app_setting set value = 'null' where key = 'refresh_requested_at';
  perform public.refresh_all(current_date);
end $$;

drop function if exists app.refresh_invoices(date, bigint[]);
create or replace function app.refresh_invoices(p_as_of date default current_date, p_ids bigint[] default null,
  p_with_interest boolean default true)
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
  if not p_with_interest then return n; end if;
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

create or replace function public.import_feed(p_feed text, p_rows jsonb, p_file_name text)
returns jsonb language plpgsql security definer set search_path = public as $$
declare
  v_batch bigint; r jsonb; i int := 0; ins int := 0; upd int := 0; errs int := 0; tot numeric := 0;
  res record; msg text; v_ids bigint[];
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

  -- re-derive what the feed affects. Only the invoices in this file are re-derived here (status, due
  -- date, task inputs); interest and the full refresh run in the background job within a few minutes,
  -- so large uploads stay inside the API time limit.
  if upper(p_feed) in ('VENDOR_IDS','UDYAM_BATCH') then
    perform app.refresh_vendors(current_date);
    perform app.request_refresh();
  elsif upper(p_feed) in ('OPEN_ITEMS','ACCEPTANCE','PAYMENTS') then
    select array_agg(inv.id) into v_ids
      from (select distinct app.norm_row(e) r from jsonb_array_elements(p_rows) e) x
      join public.invoice inv
        on inv.company_code = x.r->>'company_code' and inv.fiscal_year = x.r->>'fiscal_year'
       and inv.doc_no = x.r->>'doc_no' and inv.line_item = coalesce(nullif(x.r->>'line_item', ''), '1');
    if v_ids is not null then
      perform app.refresh_invoices(current_date, v_ids, false);
    end if;
    perform app.request_refresh();
  end if;

  return jsonb_build_object('batch_id', v_batch, 'row_count', i, 'inserted', ins, 'updated', upd, 'error_count', errs,
    'control_total', tot,
    'errors', coalesce((select jsonb_agg(jsonb_build_object('row_no', row_no, 'message', message) order by row_no)
                          from (select row_no, message from public.import_error where batch_id = v_batch
                                order by row_no limit 50) x), '[]'::jsonb));
end $$;

-- background job: every 5 minutes, only works when an upload requested it
do $$
begin
  if exists (select 1 from pg_extension where extname = 'pg_cron') then
    perform cron.unschedule(jobid) from cron.job where jobname = 'msme_requested_refresh';
    perform cron.schedule('msme_requested_refresh', '*/5 * * * *', $job$select app.run_requested_refresh()$job$);
  end if;
end $$;

-- more head-room for signed-in API calls (Supabase default is 8 s); "Run refresh now" on a big data set
alter role authenticated set statement_timeout = '60s';
notify pgrst, 'reload config';
