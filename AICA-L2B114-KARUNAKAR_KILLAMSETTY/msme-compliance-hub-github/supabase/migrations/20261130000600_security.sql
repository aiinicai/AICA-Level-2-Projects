-- MSME Compliance Hub · 0006 row-level security, grants, audit trail, storage

-- ───────────────────────── audit trigger ─────────────────────────
create or replace function app.audit() returns trigger
language plpgsql security definer set search_path = public as $$
declare pk text;
begin
  pk := coalesce(to_jsonb(coalesce(new, old)) ->> 'id', to_jsonb(coalesce(new, old)) ->> 'udyam_no',
                 to_jsonb(coalesce(new, old)) ->> 'bp_number', to_jsonb(coalesce(new, old)) ->> 'key');
  if tg_table_name = 'udyam_classification' then
    pk := (to_jsonb(coalesce(new, old)) ->> 'udyam_no') || '/' || (to_jsonb(coalesce(new, old)) ->> 'fy');
  end if;
  if tg_op = 'UPDATE' and to_jsonb(new) - 'updated_at' = to_jsonb(old) - 'updated_at' then return new; end if;
  insert into public.audit_log (table_name, record_pk, action, old_data, new_data, changed_by)
  values (tg_table_name, pk, tg_op,
          case when tg_op <> 'INSERT' then to_jsonb(old) end,
          case when tg_op <> 'DELETE' then to_jsonb(new) end, auth.uid());
  return coalesce(new, old);
end $$;

do $$
declare t text;
begin
  foreach t in array array['vendor','udyam_classification','vendor_bp','rate_master','app_setting','app_user',
                           'interest_run','report_snapshot','help_article','compliance_event','reason_code',
                           'escalation_rule','company','plant'] loop
    execute format('drop trigger if exists audit_%1$s on public.%1$s', t);
    execute format('create trigger audit_%1$s after insert or update or delete on public.%1$s
                    for each row execute function app.audit()', t);
  end loop;
end $$;

-- ───────────────────────── RLS ─────────────────────────
do $$
declare t text;
begin
  foreach t in array array['company','plant','app_user','app_setting','reason_code','escalation_rule','vendor','vendor_private',
    'udyam_classification','vendor_bp','vendor_document','vendor_purchase','rate_master','invoice','payment_allocation',
    'interest_payment','interest_run','interest_run_item','interest_line','action_task','task_comment','notification',
    'compliance_event','report_snapshot','import_batch','import_error','help_article','chat_session','chat_message','audit_log'] loop
    execute format('alter table public.%I enable row level security', t);
  end loop;
end $$;

-- reference data readable by every active user
do $$
declare t text;
begin
  foreach t in array array['company','plant','app_setting','reason_code','escalation_rule','vendor','udyam_classification',
    'vendor_bp','vendor_document','vendor_purchase','rate_master','compliance_event','report_snapshot','import_batch',
    'import_error','interest_run'] loop
    execute format('drop policy if exists read_active on public.%I', t);
    execute format('create policy read_active on public.%I for select to authenticated using (app.is_active_user())', t);
  end loop;
end $$;

create policy read_own_or_admin on public.app_user for select to authenticated
  using (id = auth.uid() or app.has_role('ADMIN'));
create policy read_admin on public.vendor_private for select to authenticated using (app.has_role('ADMIN'));

create policy read_scoped on public.invoice for select to authenticated using (app.can_see(company_code, plant));
create policy read_scoped on public.payment_allocation for select to authenticated
  using (exists (select 1 from public.invoice i where i.id = invoice_id and app.can_see(i.company_code, i.plant)));
create policy read_scoped on public.interest_payment for select to authenticated using (app.is_active_user());
create policy read_scoped on public.interest_run_item for select to authenticated
  using (exists (select 1 from public.invoice i where i.id = invoice_id and app.can_see(i.company_code, i.plant)));
create policy read_scoped on public.interest_line for select to authenticated
  using (exists (select 1 from public.invoice i where i.id = invoice_id and app.can_see(i.company_code, i.plant)));
create policy read_scoped on public.action_task for select to authenticated
  using (app.is_active_user() and (company_code is null or app.can_see(company_code, plant)));
create policy read_scoped on public.task_comment for select to authenticated
  using (exists (select 1 from public.action_task t where t.id = task_id and (t.company_code is null or app.can_see(t.company_code, t.plant))));
create policy read_own on public.notification for select to authenticated
  using (user_id = auth.uid() or role = app.user_role());
create policy read_published on public.help_article for select to authenticated
  using (app.is_active_user() and (status = 'PUBLISHED' or app.has_role('ADMIN')));
create policy read_own on public.chat_session for select to authenticated using (user_id = auth.uid());
create policy read_own on public.chat_message for select to authenticated using (user_id = auth.uid());
create policy read_auditors on public.audit_log for select to authenticated using (app.has_role('ADMIN','APPROVER','VIEWER'));

-- the only direct client write: vendor document metadata after a Storage upload
create policy insert_mdm on public.vendor_document for insert to authenticated
  with check (app.has_role('ADMIN','MDM') and uploaded_by = auth.uid());

-- ───────────────────────── grants ─────────────────────────
revoke all on all tables in schema public from anon, authenticated;
grant usage on schema public to anon, authenticated;
grant select on all tables in schema public to authenticated;
grant insert on public.vendor_document to authenticated;

revoke execute on all functions in schema public from public, anon;
grant execute on all functions in schema public to authenticated;
revoke all on schema app from public;
grant usage on schema app to authenticated;
revoke execute on all functions in schema app from public, anon;
grant execute on all functions in schema app to authenticated;   -- needed by RLS policies; all are read-only or role-checked

-- ───────────────────────── storage buckets & policies (Supabase only) ─────────────────────────
do $$
begin
  if to_regclass('storage.buckets') is null then return; end if;
  insert into storage.buckets (id, name, public) values
    ('vendor-docs', 'vendor-docs', false), ('reports', 'reports', false), ('evidence', 'evidence', false)
  on conflict (id) do nothing;

  drop policy if exists msme_read on storage.objects;
  create policy msme_read on storage.objects for select to authenticated
    using (bucket_id in ('vendor-docs','reports','evidence') and app.is_active_user());
  drop policy if exists msme_vendor_docs_write on storage.objects;
  create policy msme_vendor_docs_write on storage.objects for insert to authenticated
    with check (bucket_id = 'vendor-docs' and app.has_role('ADMIN','MDM'));
  drop policy if exists msme_evidence_write on storage.objects;
  create policy msme_evidence_write on storage.objects for insert to authenticated
    with check (bucket_id = 'evidence' and app.has_role('ADMIN','AP'));
  drop policy if exists msme_reports_write on storage.objects;
  create policy msme_reports_write on storage.objects for insert to authenticated
    with check (bucket_id = 'reports' and app.has_role('ADMIN','APPROVER'));
end $$;
