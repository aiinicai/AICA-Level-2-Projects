-- Nishpaksh — Admin loader for the NSE ISIN master (Phase 1)
--
-- The Admin loads the NSE equity list (data/EQUITY_L.csv, bundled with the app) from
-- Settings. Only an active Admin may run it. It adds new ISINs and refreshes names of
-- existing NSE rows; illustrative demo ISINs (source = 'demo') are never overwritten.
-- One audit_log row records each load (counts only, not 2,000+ rows).

create or replace function public.load_isin_master(p_rows jsonb)
returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_before   bigint;
  v_after    bigint;
  v_received int := jsonb_array_length(p_rows);
begin
  if not private.is_admin() then
    raise exception 'Only an Admin can load the ISIN master' using errcode = '42501';
  end if;

  select count(*) into v_before from public.isin_master where source = 'nse';

  insert into public.isin_master (isin, company_name, symbol, series, listed_on, face_value, source, loaded_on)
  select r ->> 'isin', r ->> 'company_name', r ->> 'symbol', r ->> 'series',
         nullif(r ->> 'listed_on', '')::date, nullif(r ->> 'face_value', '')::numeric, 'nse', now()
  from jsonb_array_elements(p_rows) r
  where (r ->> 'isin') ~ '^IN[A-Z0-9]{10}$'
  on conflict (isin) do update
    set company_name = excluded.company_name, symbol = excluded.symbol, series = excluded.series,
        listed_on = excluded.listed_on, face_value = excluded.face_value, loaded_on = now()
    where public.isin_master.source = 'nse';

  select count(*) into v_after from public.isin_master where source = 'nse';

  insert into public.audit_log (actor_id, action, entity, entity_id, after)
  values (auth.uid(), 'load', 'isin_master', 'EQUITY_L.csv',
          jsonb_build_object('rows_received', v_received, 'nse_rows_before', v_before, 'nse_rows_after', v_after));

  return jsonb_build_object('received', v_received, 'added', v_after - v_before, 'total', v_after);
end $$;

revoke all on function public.load_isin_master(jsonb) from public, anon;
grant execute on function public.load_isin_master(jsonb) to authenticated;
