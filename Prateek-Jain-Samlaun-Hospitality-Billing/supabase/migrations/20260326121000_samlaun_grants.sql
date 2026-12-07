-- Grant API roles access to Samlaun tables (required after manual CREATE TABLE).
-- Run this in Supabase → SQL Editor if REST returns permission denied.

grant usage on schema public to anon, authenticated, service_role;

grant all on all tables in schema public to service_role;
grant all on all sequences in schema public to service_role;

grant select, insert, update, delete on all tables in schema public to authenticated;
grant usage, select on all sequences in schema public to authenticated;

-- Backend uses the secret/service_role key and bypasses RLS; keep RLS enabled for anon.
-- No anon policies = guests cannot read bills via anon key (public bills go through FastAPI).

alter default privileges in schema public grant all on tables to service_role;
alter default privileges in schema public grant all on sequences to service_role;
