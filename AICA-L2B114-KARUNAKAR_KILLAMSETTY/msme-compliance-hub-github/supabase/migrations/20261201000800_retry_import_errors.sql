-- MSME Compliance Hub · 0020 retry the failed rows of an upload batch
-- Typical case: PAYMENTS posted before OPEN_ITEMS ("Invoice ... not loaded yet"). After loading the
-- missing data, the failed rows can be re-processed from the batch history without re-uploading the file.

create or replace function public.retry_import_errors(p_batch_id bigint) returns jsonb
language plpgsql security definer set search_path = public as $$
declare
  b public.import_batch; e record; res record; ok int := 0; still int := 0; msg text; v_ids bigint[];
begin
  perform app.require_role('ADMIN','AP','MDM');
  select * into b from public.import_batch where id = p_batch_id;
  if not found then raise exception 'Batch % not found', p_batch_id; end if;

  for e in select * from public.import_error where batch_id = p_batch_id order by row_no loop
    begin
      select * into res from app.import_row(b.feed, e.payload, p_batch_id);
      delete from public.import_error where id = e.id;
      ok := ok + 1;
    exception when others then
      get stacked diagnostics msg = message_text;
      update public.import_error set message = msg where id = e.id;
      still := still + 1;
    end;
  end loop;

  update public.import_batch set error_count = still,
         inserted = inserted + ok,
         status = case when still = 0 then 'OK' else 'PARTIAL' end
   where id = p_batch_id;

  if ok > 0 then
    if b.feed in ('OPEN_ITEMS','ACCEPTANCE','PAYMENTS') then
      select array_agg(i.id) into v_ids from public.invoice i where i.updated_at > now() - interval '5 minutes';
      if v_ids is not null then perform app.refresh_invoices(current_date, v_ids, false); end if;
    elsif b.feed in ('VENDOR_IDS','UDYAM_BATCH') then
      perform app.refresh_vendors(current_date);
    end if;
    perform app.request_refresh();
  end if;
  return jsonb_build_object('batch_id', p_batch_id, 'fixed', ok, 'still_failing', still);
end $$;
grant execute on function public.retry_import_errors(bigint) to authenticated;
revoke execute on function public.retry_import_errors(bigint) from anon, public;
