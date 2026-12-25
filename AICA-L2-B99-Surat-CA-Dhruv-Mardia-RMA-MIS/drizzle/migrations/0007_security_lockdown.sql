drop policy "read" on public.clients;
create policy "read" on public.clients for select to authenticated using (
  (select public.is_partner()) or (select public.is_head())
  or id in (select t.client_id from public.tasks t where t.assignee_id = (select auth.uid()))
);

drop policy "read" on public.client_services;
create policy "read" on public.client_services for select to authenticated using (
  (select public.is_partner()) or (select public.is_head())
);

do $$
declare f record;
begin
  for f in select p.oid::regprocedure as sig from pg_proc p join pg_namespace n on n.oid = p.pronamespace
           where n.nspname = 'public' and p.prosecdef loop
    execute format('revoke execute on function %s from public, anon', f.sig);
  end loop;
end $$;

revoke execute on function public.notify(uuid, text, text, text) from authenticated;
revoke execute on function public.categorize_activity(text, text) from authenticated;
revoke execute on function public.approval_guard() from authenticated;
revoke execute on function public.compute_cost_rate() from authenticated;
revoke execute on function public.handle_new_user() from authenticated;
revoke execute on function public.settings_recalc() from authenticated;
revoke execute on function public.stamp_updated() from authenticated;
revoke execute on function public.tasks_after() from authenticated;
revoke execute on function public.tasks_before() from authenticated;