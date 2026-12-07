-- MSME Compliance Hub · 0007 scheduled jobs (pg_cron)
-- 06:30 IST (01:00 UTC) daily: re-derive vendor status, due dates, interest, tasks, notifications.
-- The e-mail/Teams sender (Edge Function send-notifications) is scheduled separately — see docs/SETUP.md,
-- because it needs the project URL and a secret that must not live in a migration.

do $$
begin
  begin
    create extension if not exists pg_cron;
  exception when others then
    raise notice 'pg_cron not available (%); schedule refresh_all() another way', sqlerrm;
    return;
  end;
  perform cron.unschedule(jobid) from cron.job where jobname = 'msme_daily_refresh';
  perform cron.schedule('msme_daily_refresh', '0 1 * * *', $job$select public.refresh_all(current_date)$job$);
end $$;
