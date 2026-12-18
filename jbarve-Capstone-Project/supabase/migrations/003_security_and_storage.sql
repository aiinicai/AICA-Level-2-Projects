---- 003: the browser may never touch these tables. Only the Node server can.
-- Row level security is on with no policies, and the browser roles lose all rights.

do $$
declare t text;
begin
  foreach t in array array['profiles', 'asset_types', 'locations', 'vendors', 'people', 'assets', 'purchases',
                           'assignments', 'location_moves', 'maintenance', 'attachments', 'audit_log']
  loop
    execute format('alter table %I enable row level security', t);
    execute format('revoke all on table %I from anon, authenticated', t);
  end loop;
end $$;
revoke all on table asset_overview, location_names from anon, authenticated;

-- Tables added later start closed to the browser as well.
alter default privileges in schema public revoke all on tables from anon, authenticated;

-- Private storage for invoices, warranty papers and photos (10 MB each).
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('asset-files', 'asset-files', false, 10485760, array['application/pdf', 'image/jpeg', 'image/png'])
on conflict (id) do update
  set public = false, file_size_limit = excluded.file_size_limit, allowed_mime_types = excluded.allowed_mime_types;
