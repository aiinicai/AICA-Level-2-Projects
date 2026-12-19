-- Local development and end-to-end tests only (loaded by `supabase start` / `supabase db reset`
-- through supabase/config.jsonc; never run this on the live project).
-- The schedule in migration 08 calls the production app. A local database must not do that,
-- so its scheduled jobs are removed; use the "Run now" buttons instead.
do $$ begin
  if exists (select 1 from pg_namespace where nspname = 'cron') then
    perform cron.unschedule(jobid) from cron.job where jobname like 'nishpaksh-%';
  end if;
end $$;
update public.settings set value = jsonb_set(value, '{app_url}', '"http://localhost:3000"') where key = 'jobs';
