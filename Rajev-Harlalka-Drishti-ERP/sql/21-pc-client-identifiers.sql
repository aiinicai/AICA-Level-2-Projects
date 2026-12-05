-- ============================================================
-- DRISHTI — 21: the PC can record a client's GSTIN
--
-- Script 20 let the Process Coordinator add a client. Adding the client but
-- not its GSTIN leaves the job half done, so the same role now gets insert
-- on spk.gstins. Partner and manager keep what they had.
--
-- Additive and idempotent. Run in Supabase SQL Editor.
-- ============================================================

do $$
begin
  drop policy if exists gstins_write on spk.gstins;
  create policy gstins_write on spk.gstins for insert to authenticated
    with check (app.can_see_client(client_id)
      and app.my_role() in ('super_admin','admin','crm','partner','manager','process_coordinator'));
end $$;

-- contacts too, for the same reason
do $$
begin
  drop policy if exists contacts_write on spk.contacts;
  create policy contacts_write on spk.contacts for insert to authenticated
    with check (app.can_see_client(client_id)
      and app.my_role() in ('super_admin','admin','crm','partner','manager','process_coordinator'));
end $$;

notify pgrst, 'reload schema';
select
  (select count(*) from pg_policies where schemaname='spk' and tablename='gstins'   and policyname='gstins_write')   as gstin_policy,
  (select count(*) from pg_policies where schemaname='spk' and tablename='contacts' and policyname='contacts_write') as contact_policy;
-- both should read 1
