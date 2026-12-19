-- Nishpaksh migration 15: the Admin can delete a client (or a prospect).
--
-- Arya's request (18 Dec 2026): "Let admin have the functionality to also delete clients as well".
-- Built the same way as the person and engagement deletes in migration 14.
--
-- Deleting a client permanently removes everything that belongs only to it:
--   * every engagement of the client, each exactly as delete_engagement removes it (team,
--     declaration requests, the declarations made for it, conflicts raised from them, overrides);
--   * prospect declaration requests and declarations for the client, and prospect decisions;
--   * every conflict on the client (for example a holding of its shares) with its history;
--   * its ISINs, and its group if no other client is left in it.
-- People's holdings stay: they are the person's own records. Annual declarations stay.
-- Later years of other clients' engagements are not touched.
--
-- Safeguards: only the Admin; the client's name must be typed to confirm. The append-only guards
-- are switched off only inside the delete (one transaction); the audit triggers stay on, so every
-- deleted row is written to the audit log.

-- The guards now include prospect decisions too.
create or replace function private.append_only_guards(p_on boolean) returns void
language plpgsql security definer set search_path = '' as $$
declare v text := case when p_on then 'enable' else 'disable' end;
begin
  execute format('alter table public.conflict_events %s trigger conflict_events_append_only', v);
  execute format('alter table public.declaration_answers %s trigger declaration_answers_append_only', v);
  execute format('alter table public.holdings_snapshots %s trigger holdings_snapshots_append_only', v);
  execute format('alter table public.declarations %s trigger declarations_immutable', v);
  execute format('alter table public.overrides %s trigger overrides_append_only', v);
  execute format('alter table public.prospect_decisions %s trigger prospect_decisions_append_only', v);
end $$;
revoke all on function private.append_only_guards(boolean) from public, anon, authenticated;

-- Remove declaration requests and everything hanging off them (declarations, answers, snapshots,
-- drafts, conflicts raised from those declarations). Guards must already be off.
create or replace function private.purge_requests(p_reqs uuid[]) returns void
language plpgsql security definer set search_path = '' as $$
declare v_decls uuid[]; v_confs uuid[];
begin
  select coalesce(array_agg(id), '{}') into v_decls from public.declarations where request_id = any(p_reqs);
  select coalesce(array_agg(id), '{}') into v_confs from public.conflicts where declaration_id = any(v_decls);
  delete from public.conflict_events where conflict_id = any(v_confs);
  delete from public.conflicts where id = any(v_confs);
  delete from public.declaration_answers where declaration_id = any(v_decls);
  delete from public.holdings_snapshots where declaration_id = any(v_decls);
  delete from public.declarations where id = any(v_decls);
  delete from public.declaration_drafts where request_id = any(p_reqs);
  delete from public.declaration_requests where id = any(p_reqs);
end $$;
revoke all on function private.purge_requests(uuid[]) from public, anon, authenticated;

-- Remove one engagement and everything that belongs only to it. Guards must already be off.
create or replace function private.purge_engagement(p_engagement uuid) returns void
language plpgsql security definer set search_path = '' as $$
declare v_reqs uuid[]; v_confs uuid[];
begin
  select coalesce(array_agg(id), '{}') into v_reqs from public.declaration_requests where engagement_id = p_engagement;
  select coalesce(array_agg(id), '{}') into v_confs from public.conflicts where engagement_id = p_engagement;
  delete from public.conflict_events where conflict_id = any(v_confs);
  delete from public.conflicts where id = any(v_confs);
  perform private.purge_requests(v_reqs);
  delete from public.overrides where engagement_id = p_engagement;
  delete from public.engagement_members where engagement_id = p_engagement;
  -- A later year rolled forward from this one stays, without the link back.
  update public.engagements set rolled_forward_from = null where rolled_forward_from = p_engagement;
  delete from public.engagements where id = p_engagement;
end $$;
revoke all on function private.purge_engagement(uuid) from public, anon, authenticated;

-- delete_engagement now uses the shared purge (same behaviour as migration 14).
create or replace function public.delete_engagement(p_engagement uuid, p_confirm text) returns text
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v_e public.engagements;
begin
  if v_me.firm_role <> 'admin' then raise exception 'Only the Admin deletes engagements.' using errcode = '42501'; end if;
  select * into v_e from public.engagements where id = p_engagement for update;
  if v_e.id is null then raise exception 'Engagement not found.' using errcode = 'P0001'; end if;
  if upper(btrim(coalesce(p_confirm, ''))) <> upper(v_e.code) then
    raise exception 'Type % to confirm the delete.', v_e.code using errcode = 'P0001';
  end if;
  perform private.append_only_guards(false);
  perform private.purge_engagement(p_engagement);
  perform private.append_only_guards(true);
  return v_e.code;
end $$;

-- For the Delete dialog: what would be deleted with the client.
create or replace function public.client_delete_check(p_client uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v_c public.clients;
begin
  if v_me.firm_role <> 'admin' then raise exception 'Only the Admin deletes clients.' using errcode = '42501'; end if;
  select * into v_c from public.clients where id = p_client;
  if v_c.id is null then raise exception 'Client not found.' using errcode = 'P0001'; end if;
  return jsonb_build_object(
    'name', v_c.name,
    'prospect', v_c.status = 'prospect',
    'engagements', (select string_agg(code, ', ' order by code) from public.engagements where client_id = p_client),
    'engagement_count', (select count(*) from public.engagements where client_id = p_client),
    'declarations', (select count(*) from public.declarations d join public.declaration_requests r on r.id = d.request_id
                     where r.client_id = p_client
                        or r.engagement_id in (select id from public.engagements where client_id = p_client)),
    'conflicts', (select count(*) from public.conflicts where client_id = p_client
                     or engagement_id in (select id from public.engagements where client_id = p_client)),
    'group_left', (select count(*) from public.clients where group_id = v_c.group_id and id <> p_client));
end $$;

-- Delete a client and everything that belongs only to it. p_confirm must be its name. Returns the name.
create or replace function public.delete_client(p_client uuid, p_confirm text) returns text
language plpgsql security definer set search_path = '' as $$
declare
  v_me   public.profiles := private.me();
  v_c    public.clients;
  v_e    uuid;
  v_reqs uuid[];
  v_confs uuid[];
begin
  if v_me.firm_role <> 'admin' then raise exception 'Only the Admin deletes clients.' using errcode = '42501'; end if;
  select * into v_c from public.clients where id = p_client for update;
  if v_c.id is null then raise exception 'Client not found.' using errcode = 'P0001'; end if;
  if lower(regexp_replace(btrim(coalesce(p_confirm, '')), '\s+', ' ', 'g')) <> lower(regexp_replace(btrim(v_c.name), '\s+', ' ', 'g')) then
    raise exception 'Type the client''s name (%) to confirm the delete.', v_c.name using errcode = 'P0001';
  end if;

  perform private.append_only_guards(false);

  for v_e in select id from public.engagements where client_id = p_client order by created_at desc loop
    perform private.purge_engagement(v_e);
  end loop;
  -- Prospect (and any other) declaration requests made for this client.
  select coalesce(array_agg(id), '{}') into v_reqs from public.declaration_requests where client_id = p_client;
  perform private.purge_requests(v_reqs);
  -- Any conflict still on the client, e.g. from a holding of its shares.
  select coalesce(array_agg(id), '{}') into v_confs from public.conflicts where client_id = p_client;
  delete from public.conflict_events where conflict_id = any(v_confs);
  delete from public.conflicts where id = any(v_confs);
  delete from public.prospect_decisions where client_id = p_client;

  perform private.append_only_guards(true);

  delete from public.client_isins where client_id = p_client;
  delete from public.clients where id = p_client;
  if v_c.group_id is not null and not exists (select 1 from public.clients where group_id = v_c.group_id) then
    delete from public.client_groups where id = v_c.group_id;
  end if;
  return v_c.name;
end $$;

revoke all on function public.client_delete_check(uuid), public.delete_client(uuid, text) from public, anon;
grant execute on function public.client_delete_check(uuid), public.delete_client(uuid, text) to authenticated;
