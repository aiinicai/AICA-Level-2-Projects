-- ============================================================
-- DRISHTI — 23: FILE UPLOADS ON FMS STEPS
--
-- Creates the private bucket that step attachments live in and the rules
-- that decide who may put a file there and who may read it back.
--
-- The rule is the same one that governs the job card itself: if you can see
-- the job, you can see its files. Files are NOT public — the bucket is
-- private and the app hands out short-lived signed links, so a file cannot
-- be reached by guessing a URL. That matters: these are client working
-- papers, bank statements and invoices.
--
-- Path convention, which the policies depend on:
--     <job_card_id>/<job_step_id>/<timestamp>-<filename>
--
-- Additive and idempotent. Run in Supabase SQL Editor.
-- ============================================================

-- ---------- 1. THE BUCKET ----------
insert into storage.buckets (id, name, public, file_size_limit)
values ('fms-files', 'fms-files', false, 26214400)     -- 25 MB a file
on conflict (id) do update set public = false, file_size_limit = 26214400;

-- ---------- 2. CAN THIS PERSON SEE THE JOB THIS FILE BELONGS TO? ----------
-- Takes the storage path, pulls the job card id off the front, and defers to
-- the same visibility function the job card screens use. Anything that is
-- not a well-formed path is refused rather than erroring.
create or replace function app.can_see_job_path(p text)
returns boolean language plpgsql stable security definer
set search_path = app, fms, public as $$
declare jid bigint;
begin
  if p is null or p !~ '^[0-9]+/' then return false; end if;
  jid := split_part(p, '/', 1)::bigint;
  return app.can_see_job(jid);
exception when others then
  return false;
end $$;

grant execute on function app.can_see_job_path(text) to authenticated;

-- ---------- 3. WHO MAY DO WHAT ----------
do $$
begin
  drop policy if exists fms_files_read   on storage.objects;
  drop policy if exists fms_files_write  on storage.objects;
  drop policy if exists fms_files_update on storage.objects;
  drop policy if exists fms_files_delete on storage.objects;

  -- read: anyone who can see the job card
  create policy fms_files_read on storage.objects for select to authenticated
    using (bucket_id = 'fms-files' and app.can_see_job_path(name));

  -- upload: the same people, as long as they are not pending or external
  create policy fms_files_write on storage.objects for insert to authenticated
    with check (bucket_id = 'fms-files'
      and app.can_see_job_path(name)
      and app.my_role() is not null
      and app.my_role() not in ('pending','external'));

  -- replace a file on a step you can see (re-upload after a mistake)
  create policy fms_files_update on storage.objects for update to authenticated
    using (bucket_id = 'fms-files' and app.can_see_job_path(name))
    with check (bucket_id = 'fms-files' and app.can_see_job_path(name));

  -- removing an attachment is deliberate: Super Admin, Admin and the PC only
  create policy fms_files_delete on storage.objects for delete to authenticated
    using (bucket_id = 'fms-files'
      and app.can_see_job_path(name)
      and app.my_role() in ('super_admin','admin','process_coordinator'));
end $$;

-- ---------- 4. RECORD THE UPLOAD IN THE TRAIL ----------
-- Files are evidence. When one is attached to a step, say so in the log.
create or replace function fms.log_file_attached() returns trigger
language plpgsql security definer set search_path = fms, adm, public as $$
declare sn text; jc text;
begin
  if new.file_path is null or new.file_path = '' then return new; end if;
  if tg_op = 'UPDATE' and coalesce(old.file_path,'') = coalesce(new.file_path,'') then
    return new;
  end if;
  select s.name, j.code into sn, jc
    from fms.job_steps js
    join fms.steps s     on s.id = js.step_id
    join fms.job_cards j on j.id = js.job_card_id
   where js.id = new.job_step_id;
  perform adm.log_activity('file_attached','fms.job_values', new.id::text,
    'File attached to ' || coalesce(sn,'a step') || ' on ' || coalesce(jc,'a job card') ||
    ' — ' || coalesce(new.value,'file'),
    jsonb_build_object('path', new.file_path, 'step', sn, 'job_card', jc));
  return new;
end $$;

drop trigger if exists log_file_attached on fms.job_values;
create trigger log_file_attached after insert or update on fms.job_values
  for each row execute function fms.log_file_attached();

-- ---------- PROOF IT RAN ----------
notify pgrst, 'reload schema';
select
  (select count(*) from storage.buckets where id='fms-files')                    as bucket,
  (select file_size_limit from storage.buckets where id='fms-files')             as size_limit_bytes,
  (select public from storage.buckets where id='fms-files')                      as is_public,
  (select count(*) from pg_policies where tablename='objects'
     and policyname like 'fms_files%')                                           as storage_policies;
-- bucket 1, size_limit_bytes 26214400, is_public false, storage_policies 4
