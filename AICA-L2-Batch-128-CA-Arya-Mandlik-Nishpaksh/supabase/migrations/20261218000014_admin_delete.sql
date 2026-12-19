-- Nishpaksh migration 14: the Admin can delete a person or an engagement.
--
-- Arya's request (18 Dec 2026): "Give admin the access to delete the users. Also give admin the
-- access to delete the engagements."
--
-- Both deletes are permanent and remove everything that belongs only to that person or that
-- engagement, the same way migration 11 removed the 35 extra staff:
--   * a person: their team places, declaration requests, declarations (answers, holdings
--     snapshots), drafts, holdings, their own conflicts with the conflict history, overrides
--     about them, and their sign-in account;
--   * an engagement: its team, its declaration requests and the declarations made for it, the
--     conflicts raised from those declarations with their history, and overrides on it.
--
-- Safeguards:
--   * only the Admin, never on themselves, and the firm always keeps one active Admin;
--   * a person who leads something (Client Partner, Engagement Partner, a prospect's "Brought by"
--     partner, Risk or Managing Partner) must be replaced there first;
--   * a person whose decisions are evidence on someone else's record (conflict decisions,
--     overrides, prospect decisions, questionnaire reviews and approvals, report exports) cannot
--     be deleted: that history must stay. Where they only created or added something (a client,
--     an engagement, a team place, a request), the record stays and just no longer names them;
--   * the engagement delete asks for its code (ENG-0142) to be typed, so it cannot happen by a
--     stray click.
--
-- The append-only guards on declarations, answers, snapshots, conflict history and overrides are
-- switched off only inside the delete and switched back on before it returns (all in one
-- transaction, so a failure leaves nothing half-done). The audit triggers stay on, so every
-- deleted row is itself written to the audit log and the hash chain stays intact. Past audit-log
-- and email-log entries are not touched: they cannot be edited, by design.

-- ---------------------------------------------------------------------------
-- Shared: switch the append-only guards off / on (inside the calling transaction only)
-- ---------------------------------------------------------------------------
create or replace function private.append_only_guards(p_on boolean) returns void
language plpgsql security definer set search_path = '' as $$
declare v text := case when p_on then 'enable' else 'disable' end;
begin
  execute format('alter table public.conflict_events %s trigger conflict_events_append_only', v);
  execute format('alter table public.declaration_answers %s trigger declaration_answers_append_only', v);
  execute format('alter table public.holdings_snapshots %s trigger holdings_snapshots_append_only', v);
  execute format('alter table public.declarations %s trigger declarations_immutable', v);
  execute format('alter table public.overrides %s trigger overrides_append_only', v);
end $$;
revoke all on function private.append_only_guards(boolean) from public, anon, authenticated;

-- ---------------------------------------------------------------------------
-- People
-- ---------------------------------------------------------------------------

-- What stops p_user from being deleted, as sentences for the screen. Empty: they can be deleted.
create or replace function private.person_delete_blockers(p_user uuid) returns text[]
language plpgsql stable security definer set search_path = '' as $$
declare
  v_p    public.profiles;
  v_me   uuid := auth.uid();
  v_out  text[] := '{}';
  v_list text;
  v_rp   text := coalesce(private.setting('risk_partner_label') #>> '{}', 'Risk Partner');
begin
  select * into v_p from public.profiles where id = p_user;
  if v_p.id is null then return array['This person is no longer in Nishpaksh.']; end if;

  if p_user = v_me then
    v_out := v_out || 'You cannot delete your own account.'::text;
  end if;
  if v_p.firm_role = 'admin' and v_p.status = 'active'
     and not exists (select 1 from public.profiles where firm_role = 'admin' and status = 'active' and id <> p_user) then
    v_out := v_out || 'The firm needs at least one active Admin.'::text;
  end if;
  if v_p.is_risk_partner then
    v_out := v_out || format('They are the %s. Give the flag to another partner first.', v_rp);
  end if;
  if v_p.is_managing_partner then
    v_out := v_out || 'They are the Managing Partner. Give the flag to another partner first.'::text;
  end if;

  select string_agg(name, ', ' order by name) into v_list from public.clients where client_partner_id = p_user;
  if v_list is not null then
    v_out := v_out || format('They are Client Partner for %s. Choose another Client Partner first.', v_list);
  end if;
  select string_agg(code, ', ' order by code) into v_list from public.engagements where engagement_partner_id = p_user;
  if v_list is not null then
    v_out := v_out || format('They are Engagement Partner on %s. Change the Engagement Partner or delete the engagement first.', v_list);
  end if;
  select string_agg(name, ', ' order by name) into v_list from public.clients where p_user = any(coalesce(prospect_partners, '{}'));
  if v_list is not null then
    v_out := v_out || format('They brought the prospect %s. Remove them from "Brought by" first.', v_list);
  end if;

  if exists (select 1 from public.conflict_events e join public.conflicts c on c.id = e.conflict_id
             where e.by_user = p_user and c.user_id <> p_user)
     or exists (select 1 from public.overrides where by_user = p_user)
     or exists (select 1 from public.prospect_decisions where by_user = p_user)
     or exists (select 1 from public.questionnaire_versions where p_user in (approved_by, reviewed_by))
     or exists (select 1 from public.report_exports where by_user = p_user) then
    v_out := v_out || ('They decided conflicts, overrides, prospects or questionnaire approvals for others, or exported reports. '
                       || 'That history is independence evidence and must stay, so they cannot be deleted.')::text;
  end if;
  return v_out;
end $$;
revoke all on function private.person_delete_blockers(uuid) from public, anon, authenticated;

-- For the Delete dialog: who they are, what would be deleted, and anything that stops it.
create or replace function public.person_delete_check(p_user uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v_p public.profiles;
begin
  if v_me.firm_role <> 'admin' then raise exception 'Only the Admin deletes people.' using errcode = '42501'; end if;
  select * into v_p from public.profiles where id = p_user;
  if v_p.id is null then raise exception 'Person not found.' using errcode = 'P0001'; end if;
  return jsonb_build_object(
    'name', v_p.full_name,
    'email', v_p.email,
    'microsoft', v_p.auth_source = 'entra',
    'blockers', to_jsonb(private.person_delete_blockers(p_user)),
    'declarations', (select count(*) from public.declarations where user_id = p_user),
    'holdings', (select count(*) from public.holdings where user_id = p_user),
    'conflicts', (select count(*) from public.conflicts where user_id = p_user),
    'engagements', (select count(distinct engagement_id) from public.engagement_members where user_id = p_user and removed_on is null));
end $$;

-- Delete a person and everything that belongs only to them. Returns their name.
create or replace function public.delete_person(p_user uuid) returns text
language plpgsql security definer set search_path = '' as $$
declare
  v_me       public.profiles := private.me();
  v_p        public.profiles;
  v_blockers text[];
  v_reqs     uuid[];
  v_decls    uuid[];
  v_confs    uuid[];
begin
  if v_me.firm_role <> 'admin' then raise exception 'Only the Admin deletes people.' using errcode = '42501'; end if;
  select * into v_p from public.profiles where id = p_user for update;
  if v_p.id is null then raise exception 'Person not found.' using errcode = 'P0001'; end if;
  v_blockers := private.person_delete_blockers(p_user);
  if cardinality(v_blockers) > 0 then
    raise exception '%', v_blockers[1] using errcode = 'P0001';
  end if;

  select coalesce(array_agg(id), '{}') into v_reqs from public.declaration_requests where user_id = p_user;
  select coalesce(array_agg(id), '{}') into v_decls from public.declarations where user_id = p_user;
  select coalesce(array_agg(id), '{}') into v_confs from public.conflicts
  where user_id = p_user or declaration_id = any(v_decls);

  perform private.append_only_guards(false);

  delete from public.conflict_events where conflict_id = any(v_confs);
  delete from public.conflicts where id = any(v_confs);
  delete from public.declaration_answers where declaration_id = any(v_decls);
  delete from public.holdings_snapshots where declaration_id = any(v_decls);
  delete from public.declarations where id = any(v_decls);
  delete from public.declaration_drafts where request_id = any(v_reqs) or user_id = p_user;
  delete from public.declaration_requests where id = any(v_reqs);
  delete from public.overrides where user_id = p_user;
  delete from public.engagement_members where user_id = p_user;
  delete from public.holdings where user_id = p_user;

  perform private.append_only_guards(true);

  -- Records that stay but named them as the one who created or added them.
  update public.clients set created_by = null where created_by = p_user;
  update public.engagements set created_by = null where created_by = p_user;
  update public.engagement_members set added_by = null where added_by = p_user;
  update public.declaration_requests set created_by = null where created_by = p_user;
  update public.questionnaire_versions set drafted_by = null where drafted_by = p_user;
  update public.questionnaire_versions set submitted_by = null where submitted_by = p_user;
  update public.api_keys set created_by = null where created_by = p_user;
  update public.quarterly_prompts set by_user = null where by_user = p_user;
  update public.jobs_runs set by_user = null where by_user = p_user;
  update public.settings set updated_by = null where updated_by = p_user;
  -- Their own decisions on their own conflicts went with those conflicts above.

  delete from public.profiles where id = p_user;
  delete from auth.users where id = p_user;
  return v_p.full_name;
end $$;

-- ---------------------------------------------------------------------------
-- Engagements
-- ---------------------------------------------------------------------------

-- For the Delete dialog: what would be deleted with the engagement.
create or replace function public.engagement_delete_check(p_engagement uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v_e public.engagements;
begin
  if v_me.firm_role <> 'admin' then raise exception 'Only the Admin deletes engagements.' using errcode = '42501'; end if;
  select * into v_e from public.engagements where id = p_engagement;
  if v_e.id is null then raise exception 'Engagement not found.' using errcode = 'P0001'; end if;
  return jsonb_build_object(
    'code', v_e.code,
    'members', (select count(*) from public.engagement_members where engagement_id = p_engagement and removed_on is null),
    'requests', (select count(*) from public.declaration_requests where engagement_id = p_engagement),
    'declarations', (select count(*) from public.declarations d join public.declaration_requests r on r.id = d.request_id
                     where r.engagement_id = p_engagement),
    'conflicts', (select count(*) from public.conflicts k
                  where k.engagement_id = p_engagement
                     or k.declaration_id in (select d.id from public.declarations d join public.declaration_requests r on r.id = d.request_id
                                             where r.engagement_id = p_engagement)),
    'overrides', (select count(*) from public.overrides where engagement_id = p_engagement),
    'rolled_into', (select string_agg(code, ', ' order by code) from public.engagements where rolled_forward_from = p_engagement));
end $$;

-- Delete an engagement and everything that belongs only to it. p_confirm must be its code.
-- Returns the code.
create or replace function public.delete_engagement(p_engagement uuid, p_confirm text) returns text
language plpgsql security definer set search_path = '' as $$
declare
  v_me    public.profiles := private.me();
  v_e     public.engagements;
  v_reqs  uuid[];
  v_decls uuid[];
  v_confs uuid[];
begin
  if v_me.firm_role <> 'admin' then raise exception 'Only the Admin deletes engagements.' using errcode = '42501'; end if;
  select * into v_e from public.engagements where id = p_engagement for update;
  if v_e.id is null then raise exception 'Engagement not found.' using errcode = 'P0001'; end if;
  if upper(btrim(coalesce(p_confirm, ''))) <> upper(v_e.code) then
    raise exception 'Type % to confirm the delete.', v_e.code using errcode = 'P0001';
  end if;

  select coalesce(array_agg(id), '{}') into v_reqs from public.declaration_requests where engagement_id = p_engagement;
  select coalesce(array_agg(id), '{}') into v_decls from public.declarations where request_id = any(v_reqs);
  select coalesce(array_agg(id), '{}') into v_confs from public.conflicts
  where engagement_id = p_engagement or declaration_id = any(v_decls);

  perform private.append_only_guards(false);

  delete from public.conflict_events where conflict_id = any(v_confs);
  delete from public.conflicts where id = any(v_confs);
  delete from public.declaration_answers where declaration_id = any(v_decls);
  delete from public.holdings_snapshots where declaration_id = any(v_decls);
  delete from public.declarations where id = any(v_decls);
  delete from public.declaration_drafts where request_id = any(v_reqs);
  delete from public.declaration_requests where id = any(v_reqs);
  delete from public.overrides where engagement_id = p_engagement;
  delete from public.engagement_members where engagement_id = p_engagement;

  perform private.append_only_guards(true);

  -- A later year rolled forward from this one stays, without the link back.
  update public.engagements set rolled_forward_from = null where rolled_forward_from = p_engagement;
  delete from public.engagements where id = p_engagement;
  return v_e.code;
end $$;

revoke all on function public.person_delete_check(uuid), public.delete_person(uuid),
  public.engagement_delete_check(uuid), public.delete_engagement(uuid, text) from public, anon;
grant execute on function public.person_delete_check(uuid), public.delete_person(uuid),
  public.engagement_delete_check(uuid), public.delete_engagement(uuid, text) to authenticated;
