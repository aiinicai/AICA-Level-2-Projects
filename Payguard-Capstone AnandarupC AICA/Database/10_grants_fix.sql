-- =====================================================================
-- PayGuard: give Supabase's API roles the table permissions they need.
-- Symptom this fixes: "permission denied for table vendors" in n8n.
-- Why: some Supabase projects no longer hand out table permissions
-- automatically. service_role skips Row Level Security but still needs
-- table privileges. Run once; safe to re-run.
-- =====================================================================

-- n8n (secret / service_role key)
grant usage on schema public to service_role;
grant all on all tables    in schema public to service_role;
grant all on all sequences in schema public to service_role;
grant all on all routines  in schema public to service_role;
alter default privileges in schema public grant all on tables    to service_role;
alter default privileges in schema public grant all on sequences to service_role;
alter default privileges in schema public grant all on routines  to service_role;

-- The dashboard app (signed-in users). Row Level Security still decides
-- who may read or write which rows; these grants only let it get that far.
grant usage on schema public to authenticated;
grant select on all tables in schema public to authenticated;
grant insert, update, delete on invoices, invoice_checks, vendors to authenticated;
grant insert on approvals to authenticated;
grant usage on all sequences in schema public to authenticated;

-- Re-lock the internal functions (the grant above covers routines for service_role only)
revoke all on function ingest_invoice(jsonb)                   from public, anon, authenticated;
revoke all on function run_checks(bigint, date)                from public, anon, authenticated;
revoke all on function run_all_checks(date)                    from public, anon, authenticated;
revoke all on function gstin_is_valid(text)                    from public, anon, authenticated;
revoke all on function _put_check(bigint,text,text,text,text)  from public, anon, authenticated;
revoke all on function weekly_mis(date)                        from public, anon, authenticated;

notify pgrst, 'reload schema';
