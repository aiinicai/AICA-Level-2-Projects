-- Nishpaksh — Phase 2: clients, prospects, engagements and teams (DEVELOPMENT_PLAN.md §9, rules R17–R26)
--
-- Every change in this phase goes through one of the database functions below. Each
-- function checks who is calling (role and flags from `profiles`) and enforces the
-- business rule itself, so the rule holds whatever screen or script calls it. The
-- app's server code calls these functions as the signed-in person; Row-Level Security
-- still filters what that person can read.
--
-- Emails are written to email_log with status 'stubbed' until Microsoft 365 sending
-- arrives in Phase 4.

-- ===========================================================================
-- 1. Schema additions
-- ===========================================================================

-- Engagement types that make the firm the company's auditor for Section 144
-- (Statutory Audit, Limited Review). Prohibited non-audit services are blocked against these.
alter table public.engagement_types
  add column if not exists is_statutory_audit boolean not null default false;
update public.engagement_types set is_statutory_audit = true where name in ('Statutory Audit', 'Limited Review');

-- R22: an engagement created by a Manager waits for its Engagement Partner to accept it.
alter table public.engagements
  add column if not exists ep_status text not null default 'accepted'
    check (ep_status in ('awaiting', 'accepted', 'rejected')),
  add column if not exists ep_responded_at timestamptz,
  add column if not exists ep_rejection_reason text,
  add column if not exists activated_on timestamptz;

-- Risk Partner decisions on prospects with partner conflicts (R25). Append-only.
create table if not exists public.prospect_decisions (
  id        uuid primary key default gen_random_uuid(),
  client_id uuid not null references public.clients (id),
  decision  text not null check (decision in ('accept_with_safeguards', 'decline', 'request_clarification')),
  notes     text not null check (char_length(btrim(notes)) >= 20),
  by_user   uuid not null references public.profiles (id),
  at        timestamptz not null default now()
);
create index if not exists prospect_decisions_client_idx on public.prospect_decisions (client_id, at desc);

alter table public.prospect_decisions enable row level security;
create policy prospect_decisions_read on public.prospect_decisions for select to authenticated
  using (private.is_partner() or private.is_admin());
create trigger prospect_decisions_append_only before update or delete on public.prospect_decisions
  for each row execute function private.reject_change();
create trigger prospect_decisions_audit after insert or update or delete on public.prospect_decisions
  for each row execute function private.write_audit_log();

-- ===========================================================================
-- 2. Helpers (private schema: not callable through the API)
-- ===========================================================================

create or replace function private.me() returns public.profiles
language plpgsql stable security definer set search_path = '' as $$
declare v public.profiles;
begin
  select * into v from public.profiles where id = auth.uid() and status = 'active';
  if v.id is null then
    raise exception 'You need to be signed in as an active member of the firm.' using errcode = '42501';
  end if;
  return v;
end $$;

-- Current financial year label, e.g. 'FY 2026-27' (start month from Settings, default April).
create or replace function private.current_fy() returns text
language sql stable security definer set search_path = '' as $$
  with m as (
    select coalesce((select (value ->> 'start_month')::int from public.settings where key = 'financial_year'), 4) as sm
  ), y as (
    select case when extract(month from current_date)::int >= sm
                then extract(year from current_date)::int
                else extract(year from current_date)::int - 1 end as fy
    from m)
  select 'FY ' || fy || '-' || lpad(((fy + 1) % 100)::text, 2, '0') from y
$$;

-- 'FY 2026-27' -> 'FY 2027-28'
create or replace function private.next_fy(p text) returns text
language sql immutable set search_path = '' as $$
  select 'FY ' || (substr(p, 4, 4)::int + 1) || '-' || lpad(((substr(p, 4, 4)::int + 2) % 100)::text, 2, '0')
$$;

create or replace function private.due_days(kind text, fallback int) returns int
language sql stable security definer set search_path = '' as $$
  select coalesce((select (value ->> kind)::int from public.settings where key = 'due_days'), fallback)
$$;

-- Same normalisation as the clients.name_normalised column (R23).
create or replace function private.normalise_name(p text) returns text
language sql immutable set search_path = '' as $$
  select regexp_replace(
    regexp_replace(lower(coalesce(p, '')), '\m(ltd|limited|pvt|private|llp|the|and|co)\M', '', 'g'),
    '[^a-z0-9]', '', 'g')
$$;

-- The client and every client in the same group.
create or replace function private.group_client_ids(p_client uuid) returns setof uuid
language sql stable security definer set search_path = '' as $$
  select c2.id from public.clients c
  join public.clients c2 on c2.id = c.id or (c.group_id is not null and c2.group_id = c.group_id)
  where c.id = p_client
$$;

-- Queue one email (stubbed until Phase 4).
create or replace function private.queue_email(p_to text[], p_subject text, p_template text,
  p_entity text, p_entity_id text, p_body text) returns void
language sql security definer set search_path = '' as $$
  insert into public.email_log (to_addresses, subject, template, related_entity, related_id, body_html, status)
  select p_to, p_subject, p_template, p_entity, p_entity_id, p_body, 'stubbed'
  where coalesce(array_length(p_to, 1), 0) > 0
$$;

create or replace function private.email_of(p uuid) returns text
language sql stable security definer set search_path = '' as $$
  select email from public.profiles where id = p
$$;

create or replace function private.name_of(p uuid) returns text
language sql stable security definer set search_path = '' as $$
  select full_name from public.profiles where id = p
$$;

-- Conflict statuses that stop a person being cleared (R3) and grey them out of team pickers (R17).
create or replace function private.is_open_conflict(s text) returns boolean
language sql immutable set search_path = '' as $$
  select s in ('pending_review', 'clarification_requested', 'recheck_required', 'disqualified')
$$;

-- Why a person cannot simply be added to a team for this client (R17), or null.
create or replace function private.block_reason(p_user uuid, p_client uuid) returns text
language plpgsql stable security definer set search_path = '' as $$
declare v text;
begin
  select case when k.status = 'disqualified' then 'Disqualified on ' else 'Open conflict on ' end || c.name
    into v
  from public.conflicts k join public.clients c on c.id = k.client_id
  where k.user_id = p_user and private.is_open_conflict(k.status)
    and k.client_id in (select private.group_client_ids(p_client))
  order by (k.status = 'disqualified') desc, k.opened_on
  limit 1;
  if v is not null then return v; end if;

  -- The design also greys out people whose annual declaration is overdue (R1 would block them anyway).
  if exists (select 1 from public.declaration_requests r
             where r.user_id = p_user and r.kind in ('annual', 'new_joiner') and r.status = 'pending'
               and r.fy = private.current_fy() and r.due_on < current_date) then
    return 'Annual declaration overdue';
  end if;
  return null;
end $$;

-- Annual declaration status for the current FY.
create or replace function private.annual_status(p_user uuid) returns text
language sql stable security definer set search_path = '' as $$
  select coalesce((
    select case when r.status = 'submitted' then 'cleared'
                when r.due_on < current_date then 'overdue'
                else 'pending' end
    from public.declaration_requests r
    where r.user_id = p_user and r.kind in ('annual', 'new_joiner') and r.status <> 'cancelled'
      and r.fy = private.current_fy()
    order by r.created_at desc limit 1), 'not_requested')
$$;

-- A person's independence status for one engagement:
-- disqualified | conflict | clarification | recheck | safeguards | cleared | overdue | pending | not_requested
create or replace function private.member_status(p_user uuid, p_engagement uuid) returns text
language plpgsql stable security definer set search_path = '' as $$
declare
  v_client uuid;
  v_conf   text;
  v_req    public.declaration_requests;
begin
  select client_id into v_client from public.engagements where id = p_engagement;

  select k.status into v_conf
  from public.conflicts k
  where k.user_id = p_user and k.client_id in (select private.group_client_ids(v_client))
    and private.is_open_conflict(k.status)
  order by case k.status when 'disqualified' then 1 when 'pending_review' then 2
                         when 'clarification_requested' then 3 else 4 end
  limit 1;
  if v_conf is not null then
    return case v_conf when 'disqualified' then 'disqualified' when 'pending_review' then 'conflict'
                       when 'clarification_requested' then 'clarification' else 'recheck' end;
  end if;

  select * into v_req from public.declaration_requests r
  where r.user_id = p_user and r.engagement_id = p_engagement and r.kind = 'engagement' and r.status <> 'cancelled'
  order by r.created_at desc limit 1;

  if v_req.id is null then return 'not_requested'; end if;
  if v_req.status = 'pending' then
    return case when v_req.due_on < current_date then 'overdue' else 'pending' end;
  end if;
  if exists (select 1 from public.conflicts k
             where k.user_id = p_user and k.client_id in (select private.group_client_ids(v_client))
               and k.status = 'approved_with_safeguards') then
    return 'safeguards';
  end if;
  return 'cleared';
end $$;

-- R3: cleared = submitted, and no conflict left open.
create or replace function private.is_cleared(p_user uuid, p_engagement uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select private.member_status(p_user, p_engagement) in ('cleared', 'safeguards')
$$;

-- Who may change an engagement and its team: Admin, Risk Partner, its Engagement Partner,
-- whoever created it, and its Manager.
create or replace function private.can_manage_engagement(e uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select private.is_admin() or private.is_risk_partner()
      or exists (select 1 from public.engagements g
                 where g.id = e and (g.engagement_partner_id = auth.uid() or g.created_by = auth.uid()))
      or exists (select 1 from public.engagement_members m
                 where m.engagement_id = e and m.user_id = auth.uid() and m.removed_on is null
                   and m.engagement_role = 'manager')
$$;

-- A Risk Partner override (R4 rules: Risk Partner only, reason of 20+ characters).
create or replace function private.record_override(p_kind text, p_user uuid, p_engagement uuid,
  p_target jsonb, p_reason text) returns void
language plpgsql security definer set search_path = '' as $$
begin
  if not private.is_risk_partner() then
    raise exception 'Only the Risk Partner can override this.' using errcode = '42501';
  end if;
  if char_length(btrim(coalesce(p_reason, ''))) < 20 then
    raise exception 'An override needs a reason of at least 20 characters.' using errcode = 'P0001';
  end if;
  insert into public.overrides (kind, user_id, engagement_id, target, reason, by_user)
  values (p_kind, p_user, p_engagement, p_target, btrim(p_reason), auth.uid());
end $$;

-- ===========================================================================
-- 3. Clients (R23)
-- ===========================================================================

-- Existing clients that clash on CIN, PAN or normalised name. A prospect the caller may
-- not see (the Admin never sees prospects) is reported without its name.
create or replace function public.find_client_duplicates(p_name text, p_cin text, p_pan text, p_exclude uuid default null)
returns table (id uuid, name text, status text, is_listed boolean, client_partner text, matched_on text)
language sql stable security definer set search_path = '' as $$
  select c.id,
         case when c.status = 'prospect' and not private.is_partner() then 'a prospect (details restricted)' else c.name end,
         c.status, c.is_listed, private.name_of(c.client_partner_id),
         case when nullif(upper(btrim(p_pan)), '') = upper(c.pan) then 'PAN'
              when nullif(upper(btrim(p_cin)), '') = upper(c.cin) then 'CIN'
              else 'name' end
  from public.clients c
  where auth.uid() is not null
    and (p_exclude is null or c.id <> p_exclude)
    and (   (nullif(btrim(p_pan), '') is not null and upper(c.pan) = upper(btrim(p_pan)))
         or (nullif(btrim(p_cin), '') is not null and upper(c.cin) = upper(btrim(p_cin)))
         or (private.normalise_name(p_name) <> '' and c.name_normalised = private.normalise_name(p_name)))
$$;

-- Create (no id) or edit a client or prospect.
-- p: {id?, kind: 'client'|'prospect', name, cin, pan, is_listed, is_pie, status?, group_id?,
--     new_group_name?, group_relation?, client_partner_id?, isins: [..], proposed_services: [..]}
create or replace function public.save_client(p jsonb) returns uuid
language plpgsql security definer set search_path = '' as $$
declare
  v_me      public.profiles := private.me();
  v_id      uuid := nullif(p ->> 'id', '')::uuid;
  v_old     public.clients;
  v_kind    text := coalesce(p ->> 'kind', 'client');
  v_name    text := btrim(coalesce(p ->> 'name', ''));
  v_cin     text := upper(btrim(coalesce(p ->> 'cin', '')));
  v_pan     text := upper(btrim(coalesce(p ->> 'pan', '')));
  v_status  text;
  v_group   uuid := nullif(p ->> 'group_id', '')::uuid;
  v_rel     text := nullif(p ->> 'group_relation', '');
  v_partner uuid := nullif(p ->> 'client_partner_id', '')::uuid;
  v_isins   text[] := coalesce(array(select jsonb_array_elements_text(coalesce(p -> 'isins', '[]'::jsonb))), '{}');
  v_svc     text[] := coalesce(array(select jsonb_array_elements_text(coalesce(p -> 'proposed_services', '[]'::jsonb))), '{}');
  v_dup     record;
  v_bad     text;
  r         record;
begin
  -- Permissions (§5): clients by Admin and Partners; prospects by Partners only.
  if v_id is not null then
    select * into v_old from public.clients where id = v_id;
    if v_old.id is null then raise exception 'That client no longer exists.' using errcode = 'P0001'; end if;
    v_kind := case when v_old.status = 'prospect' then 'prospect' else 'client' end;
  end if;
  if v_kind = 'prospect' and v_me.firm_role <> 'partner' then
    raise exception 'Only partners can create or edit prospects.' using errcode = '42501';
  end if;
  if v_kind = 'client' and v_me.firm_role not in ('admin', 'partner') then
    raise exception 'Only the Admin and partners can add or edit clients.' using errcode = '42501';
  end if;

  -- Required fields and formats.
  if v_name = '' then raise exception 'Enter the client''s name.' using errcode = 'P0001'; end if;
  if v_cin = '' then raise exception 'Enter the CIN (or LLPIN).' using errcode = 'P0001'; end if;
  if v_pan !~ '^[A-Z]{5}[0-9]{4}[A-Z]$' then
    raise exception 'Enter a valid PAN: 5 letters, 4 digits, 1 letter (for example AAACP1234T).' using errcode = 'P0001';
  end if;

  -- R23: duplicate check on CIN, PAN and normalised name.
  select * into v_dup from public.find_client_duplicates(v_name, v_cin, v_pan, v_id) limit 1;
  if v_dup.id is not null then
    raise exception 'DUPLICATE: A client with this % already exists: %', v_dup.matched_on, v_dup.name
      using errcode = 'P0001';
  end if;

  -- Group: an existing group, or a new one by name; a relation is required with a group.
  if nullif(btrim(p ->> 'new_group_name'), '') is not null then
    insert into public.client_groups (name) values (btrim(p ->> 'new_group_name'))
    on conflict (name) do update set name = excluded.name
    returning id into v_group;
  end if;
  if v_group is not null and v_rel is null then
    raise exception 'Choose the client''s relation in the group (parent, subsidiary or associate).' using errcode = 'P0001';
  end if;
  if v_group is null then v_rel := null; end if;

  -- ISINs are picked from the ISIN master, never typed.
  select string_agg(i, ', ') into v_bad from unnest(v_isins) i
  where not exists (select 1 from public.isin_master m where m.isin = i);
  if v_bad is not null then
    raise exception 'These ISINs are not in the ISIN master: %', v_bad using errcode = 'P0001';
  end if;

  if v_partner is not null and not exists (select 1 from public.profiles where id = v_partner and firm_role = 'partner' and status = 'active') then
    raise exception 'The client partner must be an active partner.' using errcode = 'P0001';
  end if;

  if v_kind = 'prospect' then
    v_status := 'prospect';
    if array_length(v_svc, 1) is null then
      raise exception 'Choose at least one proposed service for the prospect.' using errcode = 'P0001';
    end if;
  else
    v_status := coalesce(nullif(p ->> 'status', ''), coalesce(v_old.status, 'active'));
    if v_status not in ('active', 'inactive') then v_status := 'active'; end if;
  end if;

  if v_id is null then
    insert into public.clients (name, cin, pan, is_listed, is_pie, status, group_id, group_relation,
                                client_partner_id, proposed_services, created_by)
    values (v_name, v_cin, v_pan, coalesce((p ->> 'is_listed')::boolean, false), coalesce((p ->> 'is_pie')::boolean, false),
            v_status, v_group, v_rel, coalesce(v_partner, case when v_me.firm_role = 'partner' then v_me.id end),
            case when v_kind = 'prospect' then v_svc end, v_me.id)
    returning id into v_id;
  else
    update public.clients set name = v_name, cin = v_cin, pan = v_pan,
      is_listed = coalesce((p ->> 'is_listed')::boolean, false), is_pie = coalesce((p ->> 'is_pie')::boolean, false),
      status = v_status, group_id = v_group, group_relation = v_rel, client_partner_id = v_partner,
      proposed_services = case when v_kind = 'prospect' then v_svc else proposed_services end
    where id = v_id;
    delete from public.client_isins where client_id = v_id and isin <> all (v_isins);
  end if;

  insert into public.client_isins (client_id, isin)
  select v_id, i from unnest(v_isins) i on conflict do nothing;

  -- R24: a new prospect sends a prospect declaration request to every active partner.
  if v_kind = 'prospect' and v_old.id is null then
    for r in select id, email, full_name from public.profiles where firm_role = 'partner' and status = 'active' loop
      insert into public.declaration_requests (kind, user_id, client_id, fy, due_on, created_by)
      values ('prospect', r.id, v_id, private.current_fy(), current_date + private.due_days('prospect', 7), v_me.id);
      perform private.queue_email(array[r.email],
        'Independence declaration needed: prospect ' || v_name, 'prospect_created', 'client', v_id::text,
        'A new prospect, ' || v_name || ', has been created by ' || v_me.full_name
        || '. Please submit your prospect independence declaration in Nishpaksh.');
    end loop;
  end if;

  return v_id;
end $$;

-- ===========================================================================
-- 4. Section 144 (R21)
-- ===========================================================================

-- Engagements that would make a new engagement of p_type for p_client in p_period break
-- Section 144: a prohibited non-audit service against an audit of the client's group in
-- the same period, or an audit against a prohibited service already provided.
create or replace function public.section144_conflicts(p_client uuid, p_type smallint, p_period text,
  p_exclude uuid default null)
returns table (engagement_id uuid, code text, client_name text, type_name text, period text)
language sql stable security definer set search_path = '' as $$
  select g.id, g.code, c.name, t.name, g.period
  from public.engagement_types nt, public.engagements g
  join public.clients c on c.id = g.client_id
  join public.engagement_types t on t.id = g.type_id
  where auth.uid() is not null
    and nt.id = p_type
    and g.client_id in (select private.group_client_ids(p_client))
    and g.period = p_period
    and g.status <> 'rejected'
    and (p_exclude is null or g.id <> p_exclude)
    and (   (nt.is_prohibited_nas_for_audit_clients and t.is_statutory_audit)
         or (nt.is_statutory_audit and t.is_prohibited_nas_for_audit_clients))
  order by g.code
$$;

-- ===========================================================================
-- 5. Engagements and teams (R17–R20, R22)
-- ===========================================================================

-- Everyone who could join a team for this client, with the reason they are greyed out (R17).
create or replace function public.team_candidates(p_client uuid)
returns table (user_id uuid, full_name text, designation text, firm_role text, is_eqcr_eligible boolean,
               annual_status text, block_reason text)
language plpgsql stable security definer set search_path = '' as $$
declare v_me public.profiles := private.me();
begin
  if v_me.firm_role not in ('admin', 'partner', 'manager') then
    raise exception 'Only the Admin, partners and managers can build teams.' using errcode = '42501';
  end if;
  return query
    select p.id, p.full_name, p.designation, p.firm_role, p.is_eqcr_eligible,
           private.annual_status(p.id), private.block_reason(p.id, p_client)
    from public.profiles p
    where p.status = 'active' and p.firm_role <> 'admin'
    order by case p.firm_role when 'partner' then 1 when 'manager' then 2 else 3 end, p.full_name;
end $$;

-- Add one member (internal; permissions are checked by the caller function).
create or replace function private.add_member(p_engagement uuid, p_user uuid, p_role text, p_override text)
returns void
language plpgsql security definer set search_path = '' as $$
declare
  v_eng    public.engagements;
  v_person public.profiles;
  v_reason text;
begin
  select * into v_eng from public.engagements where id = p_engagement;
  select * into v_person from public.profiles where id = p_user;
  if v_person.id is null or v_person.status <> 'active' then
    raise exception 'That person is not an active member of the firm.' using errcode = 'P0001';
  end if;
  if p_role not in ('engagement_partner', 'manager', 'senior', 'article', 'eqcr') then
    raise exception 'Unknown engagement role %', p_role using errcode = 'P0001';
  end if;

  if exists (select 1 from public.engagement_members m where m.engagement_id = p_engagement
             and m.user_id = p_user and m.removed_on is null) then
    -- R18: the EQCR cannot also be on the team (and nobody holds two places).
    if exists (select 1 from public.engagement_members m where m.engagement_id = p_engagement
               and m.user_id = p_user and m.removed_on is null and (m.engagement_role = 'eqcr' or p_role = 'eqcr')) then
      raise exception '% is the EQCR of this engagement and cannot also be a member of its team.', v_person.full_name
        using errcode = 'P0001';
    end if;
    return;  -- already on the team
  end if;

  -- R17: people with an open or disqualified conflict on the client or its group are greyed out.
  v_reason := private.block_reason(p_user, v_eng.client_id);
  if v_reason is not null then
    if nullif(btrim(coalesce(p_override, '')), '') is null or not private.is_risk_partner() then
      raise exception '% cannot be added: %. Only the Risk Partner can override.', v_person.full_name, v_reason
        using errcode = 'P0001';
    end if;
    perform private.record_override('team_picker', p_user, p_engagement,
      jsonb_build_object('reason_blocked', v_reason, 'role', p_role), p_override);
  end if;

  insert into public.engagement_members (engagement_id, user_id, engagement_role, added_by)
  values (p_engagement, p_user, p_role, auth.uid());

  -- R20: a pending engagement declaration request, due in 3 days by default.
  perform private.issue_engagement_request(p_engagement, p_user);
end $$;

create or replace function private.issue_engagement_request(p_engagement uuid, p_user uuid) returns boolean
language plpgsql security definer set search_path = '' as $$
declare
  v_eng public.engagements;
  v_client text;
begin
  if exists (select 1 from public.declaration_requests r where r.engagement_id = p_engagement
             and r.user_id = p_user and r.kind = 'engagement' and r.status = 'pending') then
    return false;
  end if;
  select * into v_eng from public.engagements where id = p_engagement;
  select name into v_client from public.clients where id = v_eng.client_id;
  insert into public.declaration_requests (kind, user_id, engagement_id, client_id, fy, due_on, created_by)
  values ('engagement', p_user, p_engagement, v_eng.client_id, v_eng.period,
          current_date + private.due_days('engagement', 3), auth.uid());
  perform private.queue_email(array[private.email_of(p_user)],
    'Engagement declaration needed: ' || v_eng.code || ' ' || v_client, 'engagement_request', 'engagement', v_eng.id::text,
    'You have been added to ' || v_eng.code || ' ' || v_client || ' – ' || v_eng.title || ' ' || v_eng.period
    || '. Please submit your engagement independence declaration within '
    || private.due_days('engagement', 3) || ' days.');
  return true;
end $$;

-- Set or change the EQCR (R18; eligible partner; R17 conflicts; R20 request).
create or replace function private.put_eqcr(p_engagement uuid, p_user uuid, p_override text) returns void
language plpgsql security definer set search_path = '' as $$
declare
  v_eng    public.engagements;
  v_person public.profiles;
  v_old    uuid;
begin
  select * into v_eng from public.engagements where id = p_engagement;
  select * into v_person from public.profiles where id = p_user;
  if v_person.id is null or v_person.status <> 'active' or v_person.firm_role <> 'partner' or not v_person.is_eqcr_eligible then
    raise exception 'The EQCR must be an active partner marked EQCR-eligible.' using errcode = 'P0001';
  end if;
  if p_user = v_eng.engagement_partner_id then
    raise exception 'The Engagement Partner cannot also be the EQCR.' using errcode = 'P0001';
  end if;
  if exists (select 1 from public.engagement_members m where m.engagement_id = p_engagement and m.user_id = p_user
             and m.removed_on is null and m.engagement_role <> 'eqcr') then
    raise exception '% is on the engagement team and cannot also be its EQCR.', v_person.full_name using errcode = 'P0001';
  end if;

  select user_id into v_old from public.engagement_members
  where engagement_id = p_engagement and engagement_role = 'eqcr' and removed_on is null;
  if v_old = p_user then return; end if;
  if v_old is not null then
    perform private.drop_member(p_engagement, v_old);
  end if;
  perform private.add_member(p_engagement, p_user, 'eqcr', p_override);
end $$;

-- Remove a member, keeping history; their pending requests are cancelled (R20).
create or replace function private.drop_member(p_engagement uuid, p_user uuid) returns void
language sql security definer set search_path = '' as $$
  update public.engagement_members set removed_on = now()
  where engagement_id = p_engagement and user_id = p_user and removed_on is null;
  update public.declaration_requests set status = 'cancelled'
  where engagement_id = p_engagement and user_id = p_user and status = 'pending';
$$;

-- Create an engagement with its team and EQCR.
-- p: {client_id, type_id, period, title, engagement_partner_id, partner_start_year?,
--     team: [{user_id, role}], eqcr_id?, override_reason?}
create or replace function public.create_engagement(p jsonb) returns text
language plpgsql security definer set search_path = '' as $$
declare
  v_me      public.profiles := private.me();
  v_client  public.clients;
  v_type    public.engagement_types;
  v_ep      public.profiles;
  v_period  text := coalesce(nullif(p ->> 'period', ''), private.current_fy());
  v_title   text;
  v_s144    record;
  v_id      uuid;
  v_code    text;
  m         jsonb;
begin
  if v_me.firm_role not in ('admin', 'partner', 'manager') then
    raise exception 'Only the Admin, partners and managers can create engagements.' using errcode = '42501';
  end if;
  select * into v_client from public.clients where id = nullif(p ->> 'client_id', '')::uuid;
  if v_client.id is null then raise exception 'Choose a client.' using errcode = 'P0001'; end if;
  if v_client.status <> 'active' then
    raise exception '% is not an active client. Convert the prospect or reactivate the client first.', v_client.name
      using errcode = 'P0001';
  end if;
  select * into v_type from public.engagement_types where id = nullif(p ->> 'type_id', '')::smallint;
  if v_type.id is null then raise exception 'Choose an engagement type.' using errcode = 'P0001'; end if;
  if v_period !~ '^FY \d{4}-\d{2}$' then raise exception 'Choose a financial year.' using errcode = 'P0001'; end if;

  -- R22: every engagement names an Engagement Partner (a Manager must name one).
  select * into v_ep from public.profiles where id = nullif(p ->> 'engagement_partner_id', '')::uuid;
  if v_ep.id is null or v_ep.firm_role <> 'partner' or v_ep.status <> 'active' then
    raise exception 'Name the Engagement Partner (an active partner).' using errcode = 'P0001';
  end if;

  -- R21: Section 144.
  select * into v_s144 from public.section144_conflicts(v_client.id, v_type.id, v_period) limit 1;
  if v_s144.engagement_id is not null then
    if nullif(btrim(coalesce(p ->> 'override_reason', '')), '') is null or not private.is_risk_partner() then
      raise exception 'Blocked under Section 144: % – % (%) for %. Only the Risk Partner can override.',
        v_s144.code, v_s144.client_name, v_s144.type_name, v_s144.period using errcode = 'P0001';
    end if;
  end if;

  v_title := coalesce(nullif(btrim(p ->> 'title'), ''), v_type.name);
  insert into public.engagements (client_id, type_id, period, title, engagement_partner_id, partner_start_year,
                                  status, created_by, ep_status)
  values (v_client.id, v_type.id, v_period, v_title, v_ep.id,
          coalesce(nullif(p ->> 'partner_start_year', '')::smallint, substr(v_period, 4, 4)::smallint),
          'draft', v_me.id, case when v_me.firm_role = 'manager' then 'awaiting' else 'accepted' end)
  returning id, code into v_id, v_code;

  if v_s144.engagement_id is not null then
    perform private.record_override('prohibited_nas', null, v_id,
      jsonb_build_object('blocked_by', v_s144.code, 'type', v_type.name), p ->> 'override_reason');
  end if;

  perform private.add_member(v_id, v_ep.id, 'engagement_partner', null);
  if v_me.firm_role = 'manager' then
    perform private.add_member(v_id, v_me.id, 'manager', null);
    -- R22: the named partner is emailed immediately and can reject the engagement.
    perform private.queue_email(array[v_ep.email],
      'New engagement for you to accept: ' || v_code || ' ' || v_client.name, 'engagement_partner_named',
      'engagement', v_id::text,
      v_me.full_name || ' has created ' || v_code || ' ' || v_client.name || ' – ' || v_title || ' ' || v_period
      || ' and named you as Engagement Partner. Open it in Nishpaksh to accept or reject it.');
  end if;

  for m in select * from jsonb_array_elements(coalesce(p -> 'team', '[]'::jsonb)) loop
    perform private.add_member(v_id, (m ->> 'user_id')::uuid, coalesce(m ->> 'role', 'senior'), p ->> 'override_reason');
  end loop;

  if nullif(p ->> 'eqcr_id', '') is not null then
    perform private.put_eqcr(v_id, (p ->> 'eqcr_id')::uuid, p ->> 'override_reason');
  end if;

  return v_code;
end $$;

-- Add members to an existing engagement. members: [{user_id, role}]
create or replace function public.add_engagement_members(p_engagement uuid, p_members jsonb, p_override text default null)
returns int
language plpgsql security definer set search_path = '' as $$
declare m jsonb; n int := 0;
begin
  perform private.me();
  if not private.can_manage_engagement(p_engagement) then
    raise exception 'You cannot change this engagement''s team.' using errcode = '42501';
  end if;
  if exists (select 1 from public.engagements where id = p_engagement and status in ('completed', 'rejected')) then
    raise exception 'This engagement is closed; its team can no longer change.' using errcode = 'P0001';
  end if;
  for m in select * from jsonb_array_elements(coalesce(p_members, '[]'::jsonb)) loop
    if coalesce(m ->> 'role', 'senior') in ('engagement_partner', 'eqcr') then
      raise exception 'Use Change EQCR for the reviewer; the Engagement Partner is set when the engagement is created.'
        using errcode = 'P0001';
    end if;
    perform private.add_member(p_engagement, (m ->> 'user_id')::uuid, coalesce(m ->> 'role', 'senior'), p_override);
    n := n + 1;
  end loop;
  return n;
end $$;

create or replace function public.remove_engagement_member(p_engagement uuid, p_user uuid) returns void
language plpgsql security definer set search_path = '' as $$
begin
  perform private.me();
  if not private.can_manage_engagement(p_engagement) then
    raise exception 'You cannot change this engagement''s team.' using errcode = '42501';
  end if;
  if exists (select 1 from public.engagements where id = p_engagement and engagement_partner_id = p_user) then
    raise exception 'The Engagement Partner cannot be removed from the team.' using errcode = 'P0001';
  end if;
  perform private.drop_member(p_engagement, p_user);
end $$;

create or replace function public.set_engagement_eqcr(p_engagement uuid, p_user uuid, p_override text default null)
returns void
language plpgsql security definer set search_path = '' as $$
begin
  perform private.me();
  if not private.can_manage_engagement(p_engagement) then
    raise exception 'You cannot change this engagement''s EQCR.' using errcode = '42501';
  end if;
  perform private.put_eqcr(p_engagement, p_user, p_override);
end $$;

-- R20: send requests to members who have none pending or submitted yet.
create or replace function public.send_engagement_requests(p_engagement uuid) returns int
language plpgsql security definer set search_path = '' as $$
declare r record; n int := 0;
begin
  perform private.me();
  if not private.can_manage_engagement(p_engagement) then
    raise exception 'You cannot send requests for this engagement.' using errcode = '42501';
  end if;
  for r in select m.user_id from public.engagement_members m
           where m.engagement_id = p_engagement and m.removed_on is null
             and not exists (select 1 from public.declaration_requests q where q.engagement_id = p_engagement
                             and q.user_id = m.user_id and q.kind = 'engagement' and q.status in ('pending', 'submitted'))
  loop
    if private.issue_engagement_request(p_engagement, r.user_id) then n := n + 1; end if;
  end loop;
  return n;
end $$;

-- Remind pending members (one person, or everyone pending). Never twice on one day (R30).
create or replace function public.remind_engagement(p_engagement uuid, p_user uuid default null) returns int
language plpgsql security definer set search_path = '' as $$
declare r record; n int := 0; v_eng public.engagements;
begin
  perform private.me();
  if not private.can_manage_engagement(p_engagement) then
    raise exception 'You cannot send reminders for this engagement.' using errcode = '42501';
  end if;
  select * into v_eng from public.engagements where id = p_engagement;
  for r in select q.id, q.user_id, q.due_on from public.declaration_requests q
           where q.engagement_id = p_engagement and q.kind = 'engagement' and q.status = 'pending'
             and (p_user is null or q.user_id = p_user)
             and q.last_reminded_on is distinct from current_date
  loop
    update public.declaration_requests set last_reminded_on = current_date where id = r.id;
    perform private.queue_email(array[private.email_of(r.user_id)],
      'Reminder: engagement declaration for ' || v_eng.code || ' due ' || to_char(r.due_on, 'DD Mon YYYY'),
      'engagement_reminder', 'engagement', v_eng.id::text,
      'Your engagement independence declaration for ' || v_eng.code || ' is still pending.');
    n := n + 1;
  end loop;
  return n;
end $$;

-- R22: the named Engagement Partner accepts or rejects an engagement a Manager created.
create or replace function public.respond_to_engagement(p_engagement uuid, p_accept boolean, p_reason text default null)
returns void
language plpgsql security definer set search_path = '' as $$
declare v_eng public.engagements; v_me public.profiles := private.me();
begin
  select * into v_eng from public.engagements where id = p_engagement;
  if v_eng.engagement_partner_id is distinct from v_me.id then
    raise exception 'Only the named Engagement Partner can accept or reject this engagement.' using errcode = '42501';
  end if;
  if v_eng.ep_status <> 'awaiting' then
    raise exception 'This engagement has already been % by its partner.', v_eng.ep_status using errcode = 'P0001';
  end if;
  if not p_accept and char_length(btrim(coalesce(p_reason, ''))) < 10 then
    raise exception 'Give a reason (at least 10 characters) for rejecting the engagement.' using errcode = 'P0001';
  end if;
  update public.engagements set
    ep_status = case when p_accept then 'accepted' else 'rejected' end,
    status = case when p_accept then status else 'rejected' end,
    ep_responded_at = now(),
    ep_rejection_reason = case when p_accept then null else btrim(p_reason) end
  where id = p_engagement;
  if not p_accept then
    update public.declaration_requests set status = 'cancelled' where engagement_id = p_engagement and status = 'pending';
  end if;
  perform private.queue_email(array[private.email_of(v_eng.created_by)],
    v_eng.code || (case when p_accept then ' accepted' else ' rejected' end) || ' by ' || v_me.full_name,
    'engagement_partner_response', 'engagement', v_eng.id::text,
    coalesce('Reason: ' || btrim(p_reason), 'The Engagement Partner accepted the engagement.'));
end $$;

-- Activate a draft engagement. R22: the partner has accepted it. R19: a PIE needs a cleared EQCR.
create or replace function public.activate_engagement(p_engagement uuid) returns void
language plpgsql security definer set search_path = '' as $$
declare v_eng public.engagements; v_pie boolean; v_eqcr uuid;
begin
  perform private.me();
  if not private.can_manage_engagement(p_engagement) then
    raise exception 'You cannot activate this engagement.' using errcode = '42501';
  end if;
  select * into v_eng from public.engagements where id = p_engagement;
  if v_eng.status <> 'draft' then
    raise exception 'Only a draft engagement can be activated (this one is %).', v_eng.status using errcode = 'P0001';
  end if;
  if v_eng.ep_status <> 'accepted' then
    raise exception 'The Engagement Partner has not accepted this engagement yet.' using errcode = 'P0001';
  end if;
  select is_pie into v_pie from public.clients where id = v_eng.client_id;
  if v_pie then
    select user_id into v_eqcr from public.engagement_members
    where engagement_id = p_engagement and engagement_role = 'eqcr' and removed_on is null;
    if v_eqcr is null then
      raise exception 'This client is a public interest entity: assign an EQCR before activating the engagement.'
        using errcode = 'P0001';
    end if;
    if not private.is_cleared(v_eqcr, p_engagement) then
      raise exception 'The EQCR (%) is not cleared yet: their engagement declaration must be submitted with no open conflict.',
        private.name_of(v_eqcr) using errcode = 'P0001';
    end if;
  end if;
  update public.engagements set status = 'active', activated_on = now() where id = p_engagement;
end $$;

-- Roll forward to the next financial year: same client, type, partner, team and EQCR.
-- People now greyed out (R17) are left off and reported back.
create or replace function public.roll_forward_engagement(p_engagement uuid) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_me      public.profiles := private.me();
  v_src     public.engagements;
  v_period  text;
  v_s144    record;
  v_id      uuid;
  v_code    text;
  v_skipped jsonb := '[]'::jsonb;
  v_reason  text;
  r         record;
begin
  if not private.can_manage_engagement(p_engagement) then
    raise exception 'You cannot roll this engagement forward.' using errcode = '42501';
  end if;
  select * into v_src from public.engagements where id = p_engagement;
  if v_src.status = 'rejected' then raise exception 'A rejected engagement cannot be rolled forward.' using errcode = 'P0001'; end if;
  if exists (select 1 from public.engagements where rolled_forward_from = p_engagement and status <> 'rejected') then
    raise exception '% has already been rolled forward.', v_src.code using errcode = 'P0001';
  end if;
  v_period := private.next_fy(v_src.period);

  select * into v_s144 from public.section144_conflicts(v_src.client_id, v_src.type_id, v_period) limit 1;
  if v_s144.engagement_id is not null then
    raise exception 'Blocked under Section 144: % – % (%) for %.', v_s144.code, v_s144.client_name, v_s144.type_name, v_period
      using errcode = 'P0001';
  end if;

  insert into public.engagements (client_id, type_id, period, title, engagement_partner_id, partner_start_year,
                                  status, created_by, rolled_forward_from, ep_status)
  values (v_src.client_id, v_src.type_id, v_period, v_src.title, v_src.engagement_partner_id, v_src.partner_start_year,
          'draft', v_me.id, v_src.id,
          case when v_me.firm_role = 'manager' and v_me.id <> v_src.engagement_partner_id then 'awaiting' else 'accepted' end)
  returning id, code into v_id, v_code;

  perform private.add_member(v_id, v_src.engagement_partner_id, 'engagement_partner', null);
  for r in select m.user_id, m.engagement_role from public.engagement_members m
           where m.engagement_id = p_engagement and m.removed_on is null and m.engagement_role <> 'engagement_partner'
             and exists (select 1 from public.profiles p where p.id = m.user_id and p.status = 'active')
           order by m.engagement_role = 'eqcr', m.added_on
  loop
    v_reason := private.block_reason(r.user_id, v_src.client_id);
    if v_reason is not null then
      v_skipped := v_skipped || jsonb_build_object('name', private.name_of(r.user_id), 'reason', v_reason);
    elsif r.engagement_role = 'eqcr' then
      perform private.put_eqcr(v_id, r.user_id, null);
    else
      perform private.add_member(v_id, r.user_id, r.engagement_role, null);
    end if;
  end loop;

  return jsonb_build_object('code', v_code, 'skipped', v_skipped);
end $$;

-- Team of one engagement with each person's status, for the engagement screen.
create or replace function public.engagement_team(p_engagement uuid)
returns table (user_id uuid, full_name text, designation text, firm_role text, engagement_role text,
               annual_status text, engagement_status text, due_on date, last_reminded_on date)
language plpgsql stable security definer set search_path = '' as $$
begin
  if not private.can_see_engagement(p_engagement) then
    raise exception 'You cannot see this engagement.' using errcode = '42501';
  end if;
  return query
    select p.id, p.full_name, p.designation, p.firm_role, m.engagement_role,
           private.annual_status(p.id), private.member_status(p.id, p_engagement),
           q.due_on, q.last_reminded_on
    from public.engagement_members m
    join public.profiles p on p.id = m.user_id
    left join lateral (select r.due_on, r.last_reminded_on from public.declaration_requests r
                       where r.engagement_id = p_engagement and r.user_id = m.user_id and r.kind = 'engagement'
                         and r.status <> 'cancelled' order by r.created_at desc limit 1) q on true
    where m.engagement_id = p_engagement and m.removed_on is null
    order by case m.engagement_role when 'engagement_partner' then 1 when 'manager' then 2 when 'senior' then 3
                                    when 'article' then 4 else 5 end, m.added_on, p.full_name;
end $$;

-- Every engagement the caller can see, with team counts for the readiness chip.
create or replace function public.engagement_overview()
returns table (id uuid, code text, client_id uuid, client_name text, is_pie boolean, type_name text, period text,
               title text, status text, ep_status text, engagement_partner text, eqcr text,
               team_size int, cleared int, safeguards int, conflicts int, clarifications int, declared int)
language sql stable security definer set search_path = '' as $$
  select g.id, g.code, c.id, c.name, c.is_pie, t.name, g.period, g.title, g.status, g.ep_status,
         private.name_of(g.engagement_partner_id),
         (select private.name_of(m.user_id) from public.engagement_members m
           where m.engagement_id = g.id and m.engagement_role = 'eqcr' and m.removed_on is null),
         s.n, s.cleared, s.safeguards, s.conflicts, s.clar, s.declared
  from public.engagements g
  join public.clients c on c.id = g.client_id
  join public.engagement_types t on t.id = g.type_id
  cross join lateral (
    select count(*)::int as n,
           count(*) filter (where st = 'cleared')::int as cleared,
           count(*) filter (where st = 'safeguards')::int as safeguards,
           count(*) filter (where st in ('conflict', 'disqualified', 'recheck'))::int as conflicts,
           count(*) filter (where st = 'clarification')::int as clar,
           count(*) filter (where st in ('cleared', 'safeguards', 'conflict', 'disqualified', 'recheck', 'clarification'))::int as declared
    from (select private.member_status(m.user_id, g.id) as st from public.engagement_members m
          where m.engagement_id = g.id and m.removed_on is null) x) s
  where private.can_see_engagement(g.id)
  order by g.period desc, g.code
$$;

-- ===========================================================================
-- 6. Prospects (R24–R26)
-- ===========================================================================

-- State of a prospect: pending | not_cleared | cleared | cleared_with_safeguards | declined
create or replace function private.prospect_state(p_client uuid) returns text
language plpgsql stable security definer set search_path = '' as $$
declare v_dec text;
begin
  select decision into v_dec from public.prospect_decisions where client_id = p_client order by at desc limit 1;
  if v_dec = 'decline' then return 'declined'; end if;
  if exists (select 1 from public.conflicts k where k.client_id = p_client and private.is_open_conflict(k.status)) then
    return 'not_cleared';
  end if;
  if exists (select 1 from public.declaration_requests r where r.client_id = p_client and r.kind = 'prospect'
             and r.status = 'pending') then
    return 'pending';
  end if;
  if exists (select 1 from public.conflicts k where k.client_id = p_client and k.status = 'approved_with_safeguards') then
    return 'cleared_with_safeguards';
  end if;
  return 'cleared';
end $$;

-- Partner declaration status on a prospect: pending | conflict | clarification | safeguards | cleared
create or replace function private.prospect_partner_status(p_client uuid, p_user uuid) returns text
language sql stable security definer set search_path = '' as $$
  select case
    when exists (select 1 from public.conflicts k where k.client_id = p_client and k.user_id = p_user
                 and k.status = 'clarification_requested') then 'clarification'
    when exists (select 1 from public.conflicts k where k.client_id = p_client and k.user_id = p_user
                 and private.is_open_conflict(k.status)) then 'conflict'
    when exists (select 1 from public.declaration_requests r where r.client_id = p_client and r.user_id = p_user
                 and r.kind = 'prospect' and r.status = 'pending') then 'pending'
    when exists (select 1 from public.conflicts k where k.client_id = p_client and k.user_id = p_user
                 and k.status = 'approved_with_safeguards') then 'safeguards'
    else 'cleared' end
$$;

create or replace function public.prospect_overview()
returns table (id uuid, name text, is_listed boolean, is_pie boolean, proposed_services text[], created_by text,
               created_at timestamptz, state text, cleared int, pending int, conflicts int, safeguards int)
language sql stable security definer set search_path = '' as $$
  select c.id, c.name, c.is_listed, c.is_pie, c.proposed_services, private.name_of(c.created_by), c.created_at,
         private.prospect_state(c.id),
         count(*) filter (where s = 'cleared')::int, count(*) filter (where s = 'pending')::int,
         count(*) filter (where s in ('conflict', 'clarification'))::int, count(*) filter (where s = 'safeguards')::int
  from public.clients c
  left join lateral (select private.prospect_partner_status(c.id, r.user_id) as s
                     from public.declaration_requests r
                     where r.client_id = c.id and r.kind = 'prospect' and r.status <> 'cancelled'
                       and r.id = (select r2.id from public.declaration_requests r2
                                   where r2.client_id = c.id and r2.user_id = r.user_id and r2.kind = 'prospect'
                                     and r2.status <> 'cancelled' order by r2.created_at desc limit 1)) x on true
  where c.status = 'prospect' and private.is_partner()
  group by c.id
  order by c.created_at desc
$$;

create or replace function public.prospect_tracker(p_client uuid)
returns table (user_id uuid, full_name text, is_managing_partner boolean, is_risk_partner boolean,
               is_eqcr_eligible boolean, is_creator boolean, status text, submitted_at timestamptz, due_on date)
language plpgsql stable security definer set search_path = '' as $$
begin
  if not private.is_partner() then
    raise exception 'Only partners can see prospect declarations.' using errcode = '42501';
  end if;
  return query
    select p.id, p.full_name, p.is_managing_partner, p.is_risk_partner, p.is_eqcr_eligible,
           p.id = c.created_by, private.prospect_partner_status(p_client, p.id),
           (select max(d.submitted_at) from public.declarations d where d.request_id = r.id), r.due_on
    from public.clients c
    join lateral (select distinct on (r1.user_id) r1.* from public.declaration_requests r1
                  where r1.client_id = c.id and r1.kind = 'prospect' and r1.status <> 'cancelled'
                  order by r1.user_id, r1.created_at desc) r on true
    join public.profiles p on p.id = r.user_id
    where c.id = p_client
    order by p.is_managing_partner desc, p.is_risk_partner desc, (p.id = c.created_by) desc, p.full_name;
end $$;

-- A partner submits their prospect declaration (the prospect questionnaire).
-- p_answers: {"1.1": "no", "1.2": "yes", "1.2.a": "details", "2.1": true, "2.2": true}
create or replace function public.submit_prospect_declaration(p_client uuid, p_answers jsonb) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_me       public.profiles := private.me();
  v_req      public.declaration_requests;
  v_client   public.clients;
  v_version  uuid;
  v_decl     uuid;
  v_conflict boolean := false;
  v_canon    jsonb;
  v_ans      jsonb;
  v_notify   text[];
  q          record;
begin
  select * into v_req from public.declaration_requests
  where client_id = p_client and user_id = v_me.id and kind = 'prospect' and status = 'pending'
  order by created_at desc limit 1;
  if v_req.id is null then
    raise exception 'You have no pending declaration for this prospect.' using errcode = 'P0001';
  end if;
  select * into v_client from public.clients where id = p_client;

  select v.id into v_version from public.questionnaire_versions v join public.questionnaires qn on qn.id = v.questionnaire_id
  where qn.kind = 'prospect' and v.status = 'published';

  -- Validate: required questions answered, details when Yes, undertaking and affirmation ticked (R32).
  for q in select * from public.questions where version_id = v_version order by order_no loop
    v_ans := p_answers -> q.code;
    if q.type = 'yes_no_na' and coalesce(v_ans #>> '{}', '') not in ('yes', 'no', 'na') then
      raise exception 'Answer question %.', q.code using errcode = 'P0001';
    elsif q.type in ('undertaking', 'affirmation') and coalesce((v_ans #>> '{}')::boolean, false) is not true then
      raise exception 'Tick the undertaking and the affirmation to submit.' using errcode = 'P0001';
    elsif q.type = 'long_text' and q.is_required and q.parent_question_id is not null
          and (select p_answers ->> pq.code from public.questions pq where pq.id = q.parent_question_id) = q.show_if_answer
          and char_length(btrim(coalesce(v_ans #>> '{}', ''))) = 0 then
      raise exception 'Give details for question %.', q.code using errcode = 'P0001';
    end if;
  end loop;

  v_canon := jsonb_build_object('request_id', v_req.id, 'user_id', v_me.id, 'client_id', p_client,
                                'version_id', v_version, 'answers', p_answers, 'submitted_at', now());
  insert into public.declarations (request_id, user_id, version_id, has_conflict, sha256)
  values (v_req.id, v_me.id, v_version, false,
          encode(extensions.digest(convert_to(v_canon::text, 'UTF8'), 'sha256'), 'hex'))
  returning id into v_decl;

  for q in select * from public.questions where version_id = v_version order by order_no loop
    if p_answers ? q.code then
      insert into public.declaration_answers (declaration_id, question_id, question_text_snapshot, answer)
      values (v_decl, q.id, q.text, p_answers -> q.code);
    end if;
    -- R7: an answer equal to the trigger answer opens a conflict on the prospect.
    if q.trigger_answer is not null and (p_answers ->> q.code) = q.trigger_answer then
      v_conflict := true;
      with k as (
        insert into public.conflicts (user_id, client_id, declaration_id, source, question_id, status)
        values (v_me.id, p_client, v_decl, 'answer', q.id, 'pending_review') returning id)
      insert into public.conflict_events (conflict_id, action, by_user, notes)
      select k.id, 'opened', v_me.id, 'Answered ' || q.trigger_answer || ' to ' || q.code || ' on the prospect declaration' from k;
    end if;
  end loop;

  update public.declaration_requests set status = 'submitted' where id = v_req.id;

  -- R25: a partner conflict makes the prospect Not cleared; the Risk Partner and the creating
  -- partner are told. If the Risk Partner is the one conflicted, the Managing Partner decides (R11).
  if v_conflict then
    select array_agg(email) into v_notify from public.profiles
    where status = 'active' and (id = v_client.created_by
          or (is_risk_partner and id <> v_me.id)
          or (is_managing_partner and v_me.is_risk_partner));
    perform private.queue_email(v_notify, 'Prospect not cleared: ' || v_client.name, 'prospect_not_cleared',
      'client', p_client::text,
      v_me.full_name || ' declared a possible conflict on the prospect ' || v_client.name
      || '. The Risk Partner records a decision in Nishpaksh. Pitching is not blocked.');
  end if;

  return jsonb_build_object('declaration_id', v_decl, 'has_conflict', v_conflict);
end $$;

-- The Risk Partner (or the Managing Partner, if the Risk Partner is conflicted) decides (R25).
create or replace function public.record_prospect_decision(p_client uuid, p_decision text, p_notes text) returns void
language plpgsql security definer set search_path = '' as $$
declare
  v_me       public.profiles := private.me();
  v_rp_conf  boolean;
  k          record;
  v_action   text;
  v_status   text;
begin
  if not exists (select 1 from public.clients where id = p_client and status = 'prospect') then
    raise exception 'Decisions are recorded on prospects only.' using errcode = 'P0001';
  end if;
  v_rp_conf := exists (select 1 from public.conflicts c join public.profiles p on p.id = c.user_id
                       where c.client_id = p_client and p.is_risk_partner and private.is_open_conflict(c.status));
  if not (v_me.is_risk_partner and not v_rp_conf) and not (v_me.is_managing_partner and v_rp_conf) then
    raise exception 'Only the Risk Partner decides on prospects with partner conflicts.' using errcode = '42501';
  end if;
  -- R10: nobody decides on their own conflict.
  if exists (select 1 from public.conflicts where client_id = p_client and user_id = v_me.id
             and private.is_open_conflict(status)) then
    raise exception 'You cannot decide on a prospect where you have a conflict yourself.' using errcode = '42501';
  end if;
  if p_decision not in ('accept_with_safeguards', 'decline', 'request_clarification') then
    raise exception 'Choose a decision.' using errcode = 'P0001';
  end if;
  if char_length(btrim(coalesce(p_notes, ''))) < 20 then
    raise exception 'Write the safeguards and justification (at least 20 characters).' using errcode = 'P0001';
  end if;

  insert into public.prospect_decisions (client_id, decision, notes, by_user) values (p_client, p_decision, btrim(p_notes), v_me.id);

  v_action := case p_decision when 'accept_with_safeguards' then 'safeguard_approved'
                              when 'decline' then 'disqualified' else 'clarification_requested' end;
  v_status := case p_decision when 'accept_with_safeguards' then 'approved_with_safeguards'
                              when 'decline' then 'disqualified' else 'clarification_requested' end;
  for k in select * from public.conflicts where client_id = p_client and status in ('pending_review', 'clarification_requested', 'recheck_required') loop
    update public.conflicts set status = v_status,
      closed_on = case when v_status = 'approved_with_safeguards' then now() else null end
    where id = k.id;
    insert into public.conflict_events (conflict_id, action, by_user, notes, safeguards)
    values (k.id, v_action, v_me.id, btrim(p_notes),
            case when p_decision = 'accept_with_safeguards' then jsonb_build_array(btrim(p_notes)) end);
    if p_decision = 'request_clarification' then
      -- R14: the partner's request reopens for a fresh declaration.
      update public.declaration_requests set status = 'pending'
      where client_id = p_client and user_id = k.user_id and kind = 'prospect' and status = 'submitted';
    end if;
    perform private.queue_email(array[private.email_of(k.user_id)],
      'Prospect decision: ' || replace(p_decision, '_', ' '), 'prospect_decision', 'client', p_client::text, btrim(p_notes));
  end loop;
end $$;

-- R26: convert a cleared prospect into an active client and email every active user.
create or replace function public.convert_prospect(p_client uuid) returns int
language plpgsql security definer set search_path = '' as $$
declare
  v_me     public.profiles := private.me();
  v_client public.clients;
  v_state  text;
  v_n      int := 0;
  r        record;
begin
  if v_me.firm_role <> 'partner' then
    raise exception 'Only partners can convert a prospect.' using errcode = '42501';
  end if;
  select * into v_client from public.clients where id = p_client;
  if v_client.id is null or v_client.status <> 'prospect' then
    raise exception 'This record is not a prospect.' using errcode = 'P0001';
  end if;
  v_state := private.prospect_state(p_client);
  if v_state not in ('cleared', 'cleared_with_safeguards') then
    raise exception '% cannot be converted yet: %.', v_client.name,
      case v_state when 'pending' then 'some partners have not declared'
                   when 'declined' then 'the Risk Partner declined it'
                   else 'a partner conflict is waiting for the Risk Partner''s decision' end
      using errcode = 'P0001';
  end if;

  update public.clients set status = 'active', converted_on = current_date where id = p_client;
  update public.declaration_requests set status = 'cancelled'
  where client_id = p_client and kind = 'prospect' and status = 'pending';

  for r in select email from public.profiles where status = 'active' loop
    perform private.queue_email(array[r.email], 'New client: ' || v_client.name || ' – please review your declarations',
      'prospect_converted', 'client', p_client::text,
      v_client.name || ' is now a client of the firm (' || coalesce(array_to_string(v_client.proposed_services, ', '), 'services to be confirmed')
      || '). Please review your holdings and declarations and update them if anything relates to this client.');
    v_n := v_n + 1;
  end loop;
  return v_n;
end $$;

create or replace function public.remind_prospect_pending(p_client uuid) returns int
language plpgsql security definer set search_path = '' as $$
declare r record; n int := 0; v_name text;
begin
  perform private.me();
  if not private.is_partner() then raise exception 'Only partners can send these reminders.' using errcode = '42501'; end if;
  select name into v_name from public.clients where id = p_client;
  for r in select id, user_id from public.declaration_requests
           where client_id = p_client and kind = 'prospect' and status = 'pending'
             and last_reminded_on is distinct from current_date loop
    update public.declaration_requests set last_reminded_on = current_date where id = r.id;
    perform private.queue_email(array[private.email_of(r.user_id)], 'Reminder: prospect declaration for ' || v_name,
      'prospect_reminder', 'client', p_client::text, 'Your prospect independence declaration is still pending.');
    n := n + 1;
  end loop;
  return n;
end $$;

-- ===========================================================================
-- 7. Grants: the API may call the public functions; the private ones stay private.
-- ===========================================================================
do $$
declare f text;
begin
  foreach f in array array[
    'public.find_client_duplicates(text, text, text, uuid)', 'public.save_client(jsonb)',
    'public.section144_conflicts(uuid, smallint, text, uuid)', 'public.team_candidates(uuid)',
    'public.create_engagement(jsonb)', 'public.add_engagement_members(uuid, jsonb, text)',
    'public.remove_engagement_member(uuid, uuid)', 'public.set_engagement_eqcr(uuid, uuid, text)',
    'public.send_engagement_requests(uuid)', 'public.remind_engagement(uuid, uuid)',
    'public.respond_to_engagement(uuid, boolean, text)', 'public.activate_engagement(uuid)',
    'public.roll_forward_engagement(uuid)', 'public.engagement_team(uuid)', 'public.engagement_overview()',
    'public.prospect_overview()', 'public.prospect_tracker(uuid)', 'public.submit_prospect_declaration(uuid, jsonb)',
    'public.record_prospect_decision(uuid, text, text)', 'public.convert_prospect(uuid)',
    'public.remind_prospect_pending(uuid)']
  loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $$;

revoke all on all functions in schema private from public;
grant execute on all functions in schema private to authenticated;
