-- MSME Compliance Hub · 0009 hardening from Supabase advisors (30-Nov-2026)

-- 1. fixed search_path on every Hub function that lacks one
do $$
declare f record;
begin
  for f in select p.oid::regprocedure as sig
             from pg_proc p join pg_namespace n on n.oid = p.pronamespace
            where n.nspname in ('app','public') and p.prokind = 'f'
              and not exists (select 1 from unnest(coalesce(p.proconfig, '{}')) c where c like 'search_path=%')
              and not exists (select 1 from pg_depend d where d.objid = p.oid and d.deptype = 'e') loop
    execute format('alter function %s set search_path = public, pg_temp', f.sig);
  end loop;
end $$;

-- 2. evaluate auth.uid() once per query in RLS policies
drop policy if exists read_own_or_admin on public.app_user;
create policy read_own_or_admin on public.app_user for select to authenticated
  using (id = (select auth.uid()) or app.has_role('ADMIN'));
drop policy if exists read_own on public.notification;
create policy read_own on public.notification for select to authenticated
  using (user_id = (select auth.uid()) or role = (select app.user_role()));
drop policy if exists read_own on public.chat_session;
create policy read_own on public.chat_session for select to authenticated using (user_id = (select auth.uid()));
drop policy if exists read_own on public.chat_message;
create policy read_own on public.chat_message for select to authenticated using (user_id = (select auth.uid()));
drop policy if exists insert_mdm on public.vendor_document;
create policy insert_mdm on public.vendor_document for insert to authenticated
  with check (app.has_role('ADMIN','MDM') and uploaded_by = (select auth.uid()));

-- 3. indexes for foreign keys
create index if not exists plant_company_code_idx on public.plant (company_code);
create index if not exists vendor_document_udyam_idx on public.vendor_document (udyam_no);
create index if not exists interest_payment_invoice_idx on public.interest_payment (invoice_id);
create index if not exists interest_run_item_invoice_idx on public.interest_run_item (invoice_id);
create index if not exists interest_line_invoice_idx on public.interest_line (invoice_id);
create index if not exists interest_line_rate_idx on public.interest_line (rate_id);
create index if not exists action_task_reason_idx on public.action_task (reason_code);
create index if not exists task_comment_task_idx on public.task_comment (task_id);
create index if not exists chat_message_session_idx on public.chat_message (session_id);
create index if not exists import_error_batch_idx on public.import_error (batch_id);
