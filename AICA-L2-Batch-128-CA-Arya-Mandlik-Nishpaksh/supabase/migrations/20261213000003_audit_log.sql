-- Nishpaksh — append-only audit trail (R34)
--
-- Every insert, update and delete on a table that affects independence writes one
-- audit_log row in the same transaction. Nobody — not the Admin, not the app's
-- service role, not even the database owner — can edit or delete an audit_log row:
--   1. UPDATE, DELETE and TRUNCATE privileges are revoked from every API role, and
--   2. triggers reject UPDATE, DELETE and TRUNCATE for every role, superusers included.

-- 1. Privileges -------------------------------------------------------------
revoke update, delete, truncate on public.audit_log from public, anon, authenticated, service_role;
revoke insert on public.audit_log from public, anon, authenticated, service_role;
-- Rows are written only by the trigger function below (security definer).

-- 2. Triggers that refuse changes --------------------------------------------
create or replace function private.audit_log_is_append_only() returns trigger
language plpgsql set search_path = '' as $$
begin
  raise exception 'audit_log is append-only: % is not allowed', tg_op using errcode = '42501';
end $$;

create trigger audit_log_no_update_delete before update or delete on public.audit_log
  for each row execute function private.audit_log_is_append_only();
create trigger audit_log_no_truncate before truncate on public.audit_log
  for each statement execute function private.audit_log_is_append_only();

-- 3. Writer --------------------------------------------------------------------
-- actor_id: the signed-in user (auth.uid()), or — for server jobs using the service
-- role — the id the server put in the `app.actor_id` setting for this transaction.
create or replace function private.write_audit_log() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  v_actor uuid;
  v_row   jsonb;
begin
  v_actor := coalesce(auth.uid(), nullif(current_setting('app.actor_id', true), '')::uuid);
  v_row   := case when tg_op = 'DELETE' then to_jsonb(old) else to_jsonb(new) end;
  insert into public.audit_log (actor_id, action, entity, entity_id, before, after)
  values (
    v_actor,
    lower(tg_op),
    tg_table_name,
    coalesce(v_row ->> 'id', v_row ->> 'key', v_row ->> 'isin', v_row ->> 'declaration_id'),
    case when tg_op in ('UPDATE', 'DELETE') then to_jsonb(old) end,
    case when tg_op in ('INSERT', 'UPDATE') then to_jsonb(new) end
  );
  return null;  -- AFTER trigger
end $$;

-- Attach to every table whose changes matter for independence evidence.
-- (isin_master is bulk reference data and is logged once per load by the loader, not per row.)
do $$
declare t text;
begin
  foreach t in array array[
    'profiles', 'settings', 'client_groups', 'clients', 'client_isins', 'engagement_types',
    'engagements', 'engagement_members', 'questionnaires', 'questionnaire_versions', 'questions',
    'declaration_requests', 'declarations', 'declaration_answers', 'holdings', 'holdings_snapshots',
    'conflicts', 'conflict_events', 'overrides']
  loop
    execute format(
      'create trigger %I after insert or update or delete on public.%I
         for each row execute function private.write_audit_log()',
      t || '_audit', t);
  end loop;
end $$;
