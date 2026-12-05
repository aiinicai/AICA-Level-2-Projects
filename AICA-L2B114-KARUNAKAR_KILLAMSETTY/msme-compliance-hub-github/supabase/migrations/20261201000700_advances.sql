-- MSME Compliance Hub · 0019 advances (down payments) and payment document date
--  * PAYMENTS mode ADVANCE: an open down payment (special G/L, e.g. A) matched to an open invoice; dated
--    with the down payment's document date, so an invoice paid in advance is not overdue and carries no
--    interest even while the clearing in SAP is still pending.
--  * clearing_date in PAYMENTS now carries the payment / debit document date (extract v1.6).

alter table public.payment_allocation drop constraint if exists payment_allocation_mode_check;
alter table public.payment_allocation add constraint payment_allocation_mode_check
  check (mode in ('F110','MANUAL','TREDS','DEBIT_NOTE','RETENTION','ADVANCE'));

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

  -- advances (open down payments matched to open invoices) are re-sent on every extract; once an invoice
  -- is paid or cleared otherwise, its earlier ADVANCE rows are dropped so nothing is counted twice
  if upper(p_feed) = 'PAYMENTS' then
    delete from public.payment_allocation a
     using (select distinct inv.id
              from (select app.norm_row(e) r from jsonb_array_elements(p_rows) e) x
              join public.invoice inv
                on inv.company_code = x.r->>'company_code' and inv.fiscal_year = x.r->>'fiscal_year'
               and inv.doc_no = x.r->>'doc_no' and inv.line_item = coalesce(nullif(x.r->>'line_item', ''), '1')
             where upper(coalesce(x.r->>'mode', '')) <> 'ADVANCE') paid
     where a.invoice_id = paid.id and a.mode = 'ADVANCE'
       and a.clearing_doc not in (select x2.r->>'clearing_doc'
                                    from (select app.norm_row(e) r from jsonb_array_elements(p_rows) e) x2
                                   where upper(coalesce(x2.r->>'mode', '')) = 'ADVANCE');
  end if;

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
