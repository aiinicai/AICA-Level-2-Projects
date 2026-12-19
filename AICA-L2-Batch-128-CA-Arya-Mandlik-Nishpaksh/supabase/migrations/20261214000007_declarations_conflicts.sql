-- Nishpaksh — Phase 3: declarations, holdings, conflicts and gating (DEVELOPMENT_PLAN.md §9, rules R1–R16, R27, R32, R36)
--
-- As in Phase 2, every change goes through a database function that checks who is calling
-- and enforces the rule itself. The screens only call these functions.
--
--   1. Schema additions: drafts, re-check flags, divestment details, API keys and the API call log
--   2. Helpers: annual status, who may see / review / decide a conflict, notifications
--   3. Matching engine (R6, R7) and re-check (R8)
--   4. Requests: annual campaign (R27), self-started annual, "Update my declaration"
--   5. Questionnaire: drafts and submission (R5, R14, R32, R33 hash)
--   6. Holdings: add / edit, Excel import, mark as sold (R15)
--   7. Conflict review (R9–R16)
--   8. Gating: workspace access (R1–R3), access-block override (R4), clearance API (R36)
--   9. Read functions for the screens
--  10. Evidence files (Supabase Storage)
--
-- Emails are still written to email_log as 'stubbed' until Microsoft 365 sending (Phase 4).

-- ===========================================================================
-- 1. Schema additions
-- ===========================================================================

-- R8: a submitted engagement clearance that must be re-confirmed because the person's
-- holdings or annual answers changed.
alter table public.declaration_requests
  add column if not exists recheck_since timestamptz,
  add column if not exists recheck_reason text;

-- R15: proof of sale waiting for verification.
alter table public.holdings
  add column if not exists sold_on date,
  add column if not exists sold_quantity numeric check (sold_quantity is null or sold_quantity > 0),
  add column if not exists proof_path text,
  add column if not exists divestment_status text check (divestment_status in ('submitted', 'verified'));

-- History entries written in one transaction (detected, notified, …) keep their real order.
alter table public.conflict_events alter column at set default clock_timestamp();

-- Saved, unsubmitted answers ("Save draft"). One per request; only its owner sees it.
create table if not exists public.declaration_drafts (
  request_id uuid primary key references public.declaration_requests (id),
  user_id    uuid not null references public.profiles (id),
  answers    jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);
alter table public.declaration_drafts enable row level security;
create policy declaration_drafts_own on public.declaration_drafts for select to authenticated
  using (user_id = (select auth.uid()));

-- R36: clearance API keys (only a SHA-256 of the key is stored) and every call made with them.
create table if not exists public.api_keys (
  id         uuid primary key default gen_random_uuid(),
  prefix     text not null,
  last4      text not null,
  key_hash   text not null unique,
  created_by uuid references public.profiles (id),
  created_at timestamptz not null default now(),
  revoked_at timestamptz
);
create table if not exists public.api_calls (
  id             bigint generated always as identity primary key,
  at             timestamptz not null default now(),
  key_id         uuid references public.api_keys (id),
  user_ref       text,
  engagement_ref text,
  result         jsonb not null
);
create index if not exists api_calls_at_idx on public.api_calls (at desc);
alter table public.api_keys enable row level security;
alter table public.api_calls enable row level security;
create policy api_keys_admin on public.api_keys for select to authenticated using ((select private.is_admin()));
create policy api_calls_admin on public.api_calls for select to authenticated using ((select private.is_admin()));
create trigger api_calls_append_only before update or delete on public.api_calls
  for each row execute function private.reject_change();
create trigger api_keys_audit after insert or update or delete on public.api_keys
  for each row execute function private.write_audit_log();

-- ===========================================================================
-- 2. Helpers
-- ===========================================================================

-- Has this person submitted their annual (or new-joiner) declaration for the current FY? (R1, R5)
create or replace function private.annual_submitted(p_user uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.declaration_requests r
                 where r.user_id = p_user and r.kind in ('annual', 'new_joiner') and r.status = 'submitted'
                   and r.fy = private.current_fy())
$$;

-- The current annual / new-joiner request of a person (any status but cancelled).
create or replace function private.annual_request(p_user uuid) returns public.declaration_requests
language sql stable security definer set search_path = '' as $$
  select r.* from public.declaration_requests r
  where r.user_id = p_user and r.kind in ('annual', 'new_joiner') and r.status <> 'cancelled' and r.fy = private.current_fy()
  order by r.created_at desc limit 1
$$;

-- R17 + R5: why a person cannot simply be added to a team for this client, or null.
-- Phase 3 adds: a person whose annual declaration is still pending cannot be given
-- engagement work (R5; "no engagement assignment until done" for new joiners).
create or replace function private.block_reason(p_user uuid, p_client uuid) returns text
language plpgsql stable security definer set search_path = '' as $$
declare v text; v_req public.declaration_requests;
begin
  select case when k.status = 'disqualified' then 'Disqualified on ' else 'Open conflict on ' end || c.name
    into v
  from public.conflicts k join public.clients c on c.id = k.client_id
  where k.user_id = p_user and private.is_open_conflict(k.status)
    and k.client_id in (select private.group_client_ids(p_client))
  order by (k.status = 'disqualified') desc, k.opened_on
  limit 1;
  if v is not null then return v; end if;

  v_req := private.annual_request(p_user);
  if v_req.id is not null and v_req.status = 'pending' then
    if v_req.due_on < current_date then return 'Annual declaration overdue'; end if;
    return case when v_req.kind = 'new_joiner' then 'New joiner: annual declaration not submitted yet'
                else 'Annual declaration not submitted yet' end;
  end if;
  return null;
end $$;

-- Add one member. As Phase 2, plus: the Engagement Partner is never held back by R5 when
-- the engagement is created (they still cannot submit the engagement declaration first).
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
    if exists (select 1 from public.engagement_members m where m.engagement_id = p_engagement
               and m.user_id = p_user and m.removed_on is null and (m.engagement_role = 'eqcr' or p_role = 'eqcr')) then
      raise exception '% is the EQCR of this engagement and cannot also be a member of its team.', v_person.full_name
        using errcode = 'P0001';
    end if;
    return;
  end if;

  v_reason := private.block_reason(p_user, v_eng.client_id);
  if v_reason is not null and p_role = 'engagement_partner' and v_reason like '%annual declaration%' then
    v_reason := null;
  end if;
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

  perform private.issue_engagement_request(p_engagement, p_user);
end $$;

-- A person's independence status for one engagement (R3). As Phase 2, plus 'recheck' when
-- a submitted clearance must be re-confirmed (R8).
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
  if v_req.recheck_since is not null then return 'recheck'; end if;
  if exists (select 1 from public.conflicts k
             where k.user_id = p_user and k.client_id in (select private.group_client_ids(v_client))
               and k.status = 'approved_with_safeguards') then
    return 'safeguards';
  end if;
  return 'cleared';
end $$;

-- Live engagements a conflict affects: the person's open engagements on the client's group,
-- plus the engagement it was raised on.
create or replace function private.affected_engagements(p_conflict uuid) returns setof uuid
language sql stable security definer set search_path = '' as $$
  select distinct g.id
  from public.conflicts k
  join public.engagements g on g.id = k.engagement_id
     or (g.client_id in (select private.group_client_ids(k.client_id))
         and exists (select 1 from public.engagement_members m where m.engagement_id = g.id
                     and m.user_id = k.user_id and m.removed_on is null))
  where k.id = p_conflict and g.status in ('draft', 'active')
$$;

-- R10, R11: may the signed-in person decide (safeguards, disqualify, verify divestment)?
-- Nobody decides their own conflict. A partner's conflict goes to the Risk Partner, or to the
-- Managing Partner when the Risk Partner is the one conflicted. Anyone else's conflict is
-- decided by an Engagement Partner of an affected engagement or the Risk Partner.
-- Prospect conflicts are decided on the prospect (R25), not here.
create or replace function private.can_decide_conflict(p_conflict uuid) returns boolean
language plpgsql stable security definer set search_path = '' as $$
declare
  k       public.conflicts;
  v_subj  public.profiles;
  v_me    public.profiles;
begin
  select * into k from public.conflicts where id = p_conflict;
  select * into v_me from public.profiles where id = auth.uid() and status = 'active';
  if k.id is null or v_me.id is null or v_me.firm_role <> 'partner' then return false; end if;
  if k.user_id = v_me.id then return false; end if;                                       -- R10
  if exists (select 1 from public.clients where id = k.client_id and status = 'prospect') then return false; end if;
  select * into v_subj from public.profiles where id = k.user_id;
  if v_subj.firm_role = 'partner' then                                                     -- R11
    if v_subj.is_risk_partner then return v_me.is_managing_partner; end if;
    return v_me.is_risk_partner;
  end if;
  if v_me.is_risk_partner then return true; end if;
  return exists (select 1 from public.engagements g
                 where g.id in (select private.affected_engagements(p_conflict))
                   and g.engagement_partner_id = v_me.id);
end $$;

-- R12: who may ask a question or add a recommendation: the deciders, plus the partners and
-- managers on an affected engagement (never the person themselves).
create or replace function private.can_clarify_conflict(p_conflict uuid) returns boolean
language plpgsql stable security definer set search_path = '' as $$
declare k public.conflicts;
begin
  select * into k from public.conflicts where id = p_conflict;
  if k.id is null or k.user_id = auth.uid() then return false; end if;
  if exists (select 1 from public.clients where id = k.client_id and status = 'prospect') then return false; end if;
  if private.can_decide_conflict(p_conflict) then return true; end if;
  if exists (select 1 from public.profiles p where p.id = k.user_id and p.firm_role = 'partner') then return false; end if;
  return exists (select 1 from public.engagement_members m
                 where m.engagement_id in (select private.affected_engagements(p_conflict))
                   and m.user_id = auth.uid() and m.removed_on is null
                   and m.engagement_role in ('engagement_partner', 'eqcr', 'manager'));
end $$;

-- Who may open a conflict at all: the person, the Admin, the Risk and Managing Partners,
-- and the partners and managers of affected engagements.
create or replace function private.can_view_conflict(p_conflict uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.conflicts k where k.id = p_conflict and k.user_id = auth.uid())
      or private.is_admin() or private.is_risk_partner() or private.is_managing_partner()
      or exists (select 1 from public.engagements g
                 where g.id in (select private.affected_engagements(p_conflict))
                   and (g.engagement_partner_id = auth.uid()
                        or exists (select 1 from public.engagement_members m
                                   where m.engagement_id = g.id and m.user_id = auth.uid() and m.removed_on is null
                                     and m.engagement_role in ('engagement_partner', 'eqcr', 'manager'))))
$$;

-- R9: conflict emails go to the person, the Engagement Partners of affected engagements,
-- the Admin and the Risk Partner (the Managing Partner when the Risk Partner is the person).
create or replace function private.notify_conflict(p_conflict uuid, p_subject text, p_template text, p_body text)
returns void
language plpgsql security definer set search_path = '' as $$
declare v_to text[]; k public.conflicts;
begin
  select * into k from public.conflicts where id = p_conflict;
  select array_agg(distinct p.email) into v_to from public.profiles p
  where p.status = 'active' and (
        p.id = k.user_id
     or p.firm_role = 'admin'
     or (p.is_risk_partner and p.id <> k.user_id)
     or (p.is_managing_partner and exists (select 1 from public.profiles s where s.id = k.user_id and s.is_risk_partner))
     or p.id in (select g.engagement_partner_id from public.engagements g
                 where g.id in (select private.affected_engagements(p_conflict)) and g.engagement_partner_id <> k.user_id));
  perform private.queue_email(v_to, p_subject, p_template, 'conflict', p_conflict::text, p_body);
end $$;

-- Name of the client and, for a holding conflict, the company.
create or replace function private.conflict_label(p_conflict uuid) returns text
language sql stable security definer set search_path = '' as $$
  select private.name_of(k.user_id) || ' · ' || c.name
  from public.conflicts k join public.clients c on c.id = k.client_id where k.id = p_conflict
$$;

-- ===========================================================================
-- 3. Matching engine (R6, R7) and re-check (R8)
-- ===========================================================================

-- Open a conflict unless the same one is already on record (and not resolved by divestment).
-- Returns the new conflict's id, or null when it already existed.
create or replace function private.open_conflict(p_user uuid, p_client uuid, p_engagement uuid, p_declaration uuid,
  p_source text, p_isin text, p_question uuid, p_note text) returns uuid
language plpgsql security definer set search_path = '' as $$
declare v_id uuid; v_client text;
begin
  if exists (select 1 from public.conflicts k
             where k.user_id = p_user and k.client_id = p_client and k.source = p_source
               and k.status <> 'resolved_divested'
               and ((p_source = 'holding' and k.isin = p_isin) or (p_source = 'answer' and k.question_id = p_question))) then
    return null;
  end if;
  insert into public.conflicts (user_id, client_id, engagement_id, declaration_id, source, isin, question_id, status)
  values (p_user, p_client, p_engagement, p_declaration, p_source, p_isin, p_question, 'pending_review')
  returning id into v_id;
  insert into public.conflict_events (conflict_id, action, by_user, notes)
  values (v_id, 'opened', case when p_source = 'answer' then p_user end, p_note);
  select name into v_client from public.clients where id = p_client;
  perform private.notify_conflict(v_id, 'Independence conflict detected: ' || private.name_of(p_user) || ' · ' || v_client,
    'conflict_detected', p_note || ' The conflict is waiting for review in Nishpaksh.');
  insert into public.conflict_events (conflict_id, action, notes)
  values (v_id, 'notified', 'Email to ' || private.name_of(p_user) || ', the Engagement Partner(s), the Admin and the Risk Partner.');
  return v_id;
end $$;

-- R6: match a person's held shares against the ISINs of every active client. A match on any
-- company of a group affects the whole group (member_status and block_reason look at groups).
-- p_engagement: the engagement whose declaration is being submitted, if any.
create or replace function private.match_holdings(p_user uuid, p_declaration uuid, p_engagement uuid, p_isin text default null)
returns int
language plpgsql security definer set search_path = '' as $$
declare r record; n int := 0; v_id uuid; v_group uuid[];
begin
  if p_engagement is not null then
    select array_agg(x) into v_group from private.group_client_ids((select client_id from public.engagements where id = p_engagement)) x;
  end if;
  for r in select h.isin, h.company_name, h.quantity, h.holder, ci.client_id, c.name as client_name
           from public.holdings h
           join public.client_isins ci on ci.isin = h.isin
           join public.clients c on c.id = ci.client_id and c.status = 'active'
           where h.user_id = p_user and h.status = 'held' and (p_isin is null or h.isin = p_isin)
  loop
    v_id := private.open_conflict(p_user, r.client_id,
      case when r.client_id = any(coalesce(v_group, '{}')) then p_engagement end, p_declaration, 'holding', r.isin, null,
      'Holding of ' || trim(to_char(r.quantity, 'FM999999999990.##')) || ' shares of ' || r.company_name || ' (' || r.isin || ', '
      || initcap(r.holder) || ') matches the audit client ' || r.client_name || '.');
    if v_id is not null then n := n + 1; end if;
  end loop;
  return n;
end $$;

-- R8: the person's submitted engagement clearances must be re-confirmed; each Engagement
-- Partner is told once. Returns how many clearances were flagged.
create or replace function private.flag_recheck(p_user uuid, p_reason text) returns int
language plpgsql security definer set search_path = '' as $$
declare r record; n int := 0;
begin
  for r in select q.id, g.id as eng_id, g.code, g.engagement_partner_id
           from public.declaration_requests q
           join public.engagements g on g.id = q.engagement_id and g.status in ('draft', 'active')
           where q.user_id = p_user and q.kind = 'engagement' and q.status = 'submitted' and q.recheck_since is null
             and exists (select 1 from public.engagement_members m where m.engagement_id = g.id
                         and m.user_id = p_user and m.removed_on is null)
             and q.id = (select q2.id from public.declaration_requests q2 where q2.engagement_id = g.id
                         and q2.user_id = p_user and q2.kind = 'engagement' and q2.status <> 'cancelled'
                         order by q2.created_at desc limit 1)
  loop
    update public.declaration_requests set recheck_since = now(), recheck_reason = p_reason where id = r.id;
    if r.engagement_partner_id <> p_user then
      perform private.queue_email(array[private.email_of(r.engagement_partner_id)],
        'Re-check required: ' || private.name_of(p_user) || ' on ' || r.code, 'recheck_required', 'engagement', r.eng_id::text,
        p_reason || ' for ' || private.name_of(p_user) || '. Their clearance for ' || r.code
        || ' must be re-confirmed before they can open the audit workspace again.');
    end if;
    n := n + 1;
  end loop;
  return n;
end $$;

-- Every change to a holding runs the matching engine for it (R6) and flags re-checks (R8).
-- A divestment being verified is the resolution of a conflict, not a new change.
create or replace function private.on_holding_change() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if tg_op = 'UPDATE'
     and (old.isin, old.quantity, old.holder, old.status, old.as_of) is not distinct from
         (new.isin, new.quantity, new.holder, new.status, new.as_of) then
    return null;
  end if;
  if tg_op <> 'DELETE' and new.status = 'held' then
    perform private.match_holdings(new.user_id, null, null, new.isin);
  end if;
  if tg_op = 'UPDATE' and new.divestment_status = 'verified' and old.divestment_status is distinct from 'verified' then
    return null;
  end if;
  perform private.flag_recheck(case when tg_op = 'DELETE' then old.user_id else new.user_id end, 'Holdings changed');
  return null;
end $$;
drop trigger if exists holdings_rules on public.holdings;
create trigger holdings_rules after insert or update or delete on public.holdings
  for each row execute function private.on_holding_change();

-- ===========================================================================
-- 4. Requests
-- ===========================================================================

-- R27: one annual request per active person for the FY; nobody gets two. Admin only.
create or replace function public.launch_annual_campaign(p_due date default null) returns int
language plpgsql security definer set search_path = '' as $$
declare
  v_me  public.profiles := private.me();
  v_fy  text := private.current_fy();
  v_due date;
  n     int := 0;
  r     record;
begin
  if v_me.firm_role <> 'admin' then
    raise exception 'Only the Admin launches the annual campaign.' using errcode = '42501';
  end if;
  v_due := coalesce(p_due, make_date(substr(v_fy, 4, 4)::int,
    coalesce(split_part((select value ->> 'annual_due' from public.settings where key = 'financial_year'), '-', 1), '4')::int,
    coalesce(split_part((select value ->> 'annual_due' from public.settings where key = 'financial_year'), '-', 2), '30')::int));
  for r in select p.id, p.email from public.profiles p
           where p.status = 'active'
             and not exists (select 1 from public.declaration_requests q where q.user_id = p.id
                             and q.kind in ('annual', 'new_joiner') and q.fy = v_fy and q.status <> 'cancelled')
  loop
    insert into public.declaration_requests (kind, user_id, fy, due_on, created_by)
    values ('annual', r.id, v_fy, v_due, v_me.id);
    perform private.queue_email(array[r.email], 'Annual independence declaration ' || v_fy || ' – due ' || to_char(v_due, 'DD Mon YYYY'),
      'annual_request', 'declaration_request', null,
      'Please submit your annual independence declaration for ' || v_fy || ' in Nishpaksh by ' || to_char(v_due, 'DD Mon YYYY') || '.');
    n := n + 1;
  end loop;
  return n;
end $$;

-- A person with no annual request for the FY (e.g. before the campaign) can start one.
create or replace function public.start_annual_declaration() returns uuid
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v_req public.declaration_requests;
begin
  v_req := private.annual_request(v_me.id);
  if v_req.id is not null then return v_req.id; end if;
  insert into public.declaration_requests (kind, user_id, fy, due_on, created_by)
  values ('annual', v_me.id, private.current_fy(), current_date + 7, v_me.id)
  returning id into v_req.id;
  return v_req.id;
end $$;

-- "Update my declaration": a change declaration, answered on the annual questionnaire.
create or replace function public.start_change_declaration() returns uuid
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v_id uuid;
begin
  if not private.annual_submitted(v_me.id) then
    raise exception 'Submit your annual declaration for % first; then you can update it.', private.current_fy() using errcode = 'P0001';
  end if;
  select id into v_id from public.declaration_requests
  where user_id = v_me.id and kind = 'change' and status = 'pending' and fy = private.current_fy();
  if v_id is not null then return v_id; end if;
  insert into public.declaration_requests (kind, user_id, fy, due_on, created_by)
  values ('change', v_me.id, private.current_fy(), current_date + 7, v_me.id)
  returning id into v_id;
  return v_id;
end $$;

-- ===========================================================================
-- 5. Questionnaire: drafts and submission
-- ===========================================================================

create or replace function private.questionnaire_kind(p_kind text) returns text
language sql immutable set search_path = '' as $$
  select case when p_kind in ('annual', 'new_joiner', 'change') then 'annual' else p_kind end
$$;

create or replace function private.published_version(p_kind text) returns uuid
language sql stable security definer set search_path = '' as $$
  select v.id from public.questionnaire_versions v join public.questionnaires q on q.id = v.questionnaire_id
  where q.kind = private.questionnaire_kind(p_kind) and v.status = 'published'
$$;

-- Clarification conflicts waiting on this request's latest declaration (R14).
create or replace function private.request_clarifications(p_request uuid) returns setof public.conflicts
language sql stable security definer set search_path = '' as $$
  select k.* from public.conflicts k
  where k.status = 'clarification_requested'
    and k.declaration_id in (select d.id from public.declarations d where d.request_id = p_request)
$$;

create or replace function public.save_declaration_draft(p_request uuid, p_answers jsonb) returns void
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v_req public.declaration_requests;
begin
  select * into v_req from public.declaration_requests where id = p_request;
  if v_req.id is null or v_req.user_id <> v_me.id then
    raise exception 'This declaration is not yours.' using errcode = '42501';
  end if;
  if v_req.status = 'cancelled' then raise exception 'This request was cancelled.' using errcode = 'P0001'; end if;
  insert into public.declaration_drafts (request_id, user_id, answers, updated_at)
  values (p_request, v_me.id, coalesce(p_answers, '{}'::jsonb), now())
  on conflict (request_id) do update set answers = excluded.answers, updated_at = now();
end $$;

-- Submit (or resubmit) a declaration.
-- p_answers: {"2.1": "no", "2.2": "yes", "2.2.a": "details", "2.2.client": "<client uuid>", "2.3": "2026-03-31",
--             "10.1": true, "10.2": true, ...}
-- p_reply: answer to the reviewer's question when resubmitting after a clarification request (R14).
-- Returns {declaration_id, sha256, has_conflict, conflicts_opened}.
create or replace function public.submit_declaration(p_request uuid, p_answers jsonb, p_reply text default null, p_ip text default null)
returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_me       public.profiles := private.me();
  v_req      public.declaration_requests;
  v_eng      public.engagements;
  v_version  uuid;
  v_clar     uuid[];
  v_hits     jsonb := '[]'::jsonb;
  v_snapshot jsonb;
  v_canon    jsonb;
  v_hash     text;
  v_decl     uuid;
  v_conflict boolean;
  v_opened   int := 0;
  v_now      timestamptz := clock_timestamp();
  v_t        text;
  v_vis      boolean;
  v_cl       uuid;
  v_id       uuid;
  q          record;
  h          jsonb;
begin
  select * into v_req from public.declaration_requests where id = p_request for update;
  if v_req.id is null or v_req.user_id <> v_me.id then
    raise exception 'This declaration is not yours.' using errcode = '42501';
  end if;
  if v_req.kind = 'prospect' then
    return public.submit_prospect_declaration(v_req.client_id, p_answers);
  end if;
  if v_req.status = 'cancelled' then raise exception 'This request was cancelled.' using errcode = 'P0001'; end if;

  select array_agg(k.id) into v_clar from private.request_clarifications(p_request) k;
  if v_req.status = 'submitted' and v_req.kind <> 'engagement' and v_clar is null then
    raise exception 'This declaration is already submitted. Use "Update my declaration" if something changed.' using errcode = 'P0001';
  end if;
  if v_clar is not null and char_length(btrim(coalesce(p_reply, ''))) < 5 then
    raise exception 'Reply to the reviewer''s question before you resubmit.' using errcode = 'P0001';
  end if;

  if v_req.kind = 'engagement' then
    -- R5: the annual declaration comes first.
    if not private.annual_submitted(v_me.id) then
      raise exception 'Submit your annual declaration for % first. Engagement declarations open once it is submitted.',
        private.current_fy() using errcode = 'P0001';
    end if;
    select * into v_eng from public.engagements where id = v_req.engagement_id;
    if not exists (select 1 from public.engagement_members m where m.engagement_id = v_eng.id
                   and m.user_id = v_me.id and m.removed_on is null) then
      raise exception 'You are no longer on the % team.', v_eng.code using errcode = 'P0001';
    end if;
  end if;

  v_version := private.published_version(v_req.kind);
  if v_version is null then raise exception 'No questionnaire is published for this declaration.' using errcode = 'P0001'; end if;

  -- R32 and the questionnaire's own rules: every visible required question answered.
  for q in select qq.*, pq.code as parent_code from public.questions qq
           left join public.questions pq on pq.id = qq.parent_question_id
           where qq.version_id = v_version order by qq.section_no, qq.order_no
  loop
    v_vis := q.parent_code is null or (p_answers ->> q.parent_code) is not distinct from q.show_if_answer;
    if not v_vis then continue; end if;
    v_t := p_answers ->> q.code;
    if q.type = 'yes_no_na' then
      if q.is_required and coalesce(v_t, '') not in ('yes', 'no', 'na') then
        raise exception 'Answer question %.', q.code using errcode = 'P0001';
      end if;
    elsif q.type in ('short_text', 'long_text') then
      if q.is_required and char_length(btrim(coalesce(v_t, ''))) = 0 then
        raise exception 'Give details for question %.', coalesce(q.parent_code, q.code) using errcode = 'P0001';
      end if;
    elsif q.type = 'date' then
      if q.is_required and coalesce(v_t, '') !~ '^\d{4}-\d{2}-\d{2}$' then
        raise exception 'Enter a date for question %.', q.code using errcode = 'P0001';
      end if;
    elsif q.type = 'dropdown' then
      if q.is_required and (v_t is null or not coalesce(q.options ? v_t, false)) then
        raise exception 'Choose an option for question %.', q.code using errcode = 'P0001';
      end if;
    elsif q.type in ('undertaking', 'affirmation') then
      if coalesce((p_answers ->> q.code)::boolean, false) is not true then
        raise exception 'Tick the undertaking and the affirmation to submit.' using errcode = 'P0001';
      end if;
    end if;

    -- R7: trigger answers. On the annual questionnaire the person names the client concerned.
    if q.trigger_answer is not null and v_t = q.trigger_answer then
      if v_req.kind = 'engagement' then
        v_cl := v_eng.client_id;
      else
        v_cl := nullif(p_answers ->> (q.code || '.client'), '')::uuid;
        if v_cl is null or not exists (select 1 from public.clients c where c.id = v_cl and c.status = 'active') then
          raise exception 'Choose the client that question % concerns.', q.code using errcode = 'P0001';
        end if;
      end if;
      v_hits := v_hits || jsonb_build_object('question_id', q.id, 'code', q.code, 'client_id', v_cl);
    end if;
  end loop;

  -- Holdings as declared (snapshot) and the evidence hash (R33).
  select coalesce(jsonb_agg(jsonb_build_object('holder', h2.holder, 'isin', h2.isin, 'company_name', h2.company_name,
                                               'quantity', h2.quantity, 'as_of', h2.as_of) order by h2.company_name), '[]'::jsonb)
    into v_snapshot
  from public.holdings h2 where h2.user_id = v_me.id and h2.status = 'held';

  v_conflict := jsonb_array_length(v_hits) > 0
    or exists (select 1 from public.holdings h2 join public.client_isins ci on ci.isin = h2.isin
               join public.clients c on c.id = ci.client_id and c.status = 'active'
               where h2.user_id = v_me.id and h2.status = 'held'
                 and (v_req.kind <> 'engagement' or c.id in (select private.group_client_ids(v_eng.client_id))))
    or (v_req.kind = 'engagement' and exists (select 1 from public.conflicts k where k.user_id = v_me.id
          and private.is_open_conflict(k.status) and k.client_id in (select private.group_client_ids(v_eng.client_id))));

  v_canon := jsonb_build_object('request_id', v_req.id, 'kind', v_req.kind, 'fy', v_req.fy, 'user_id', v_me.id,
    'engagement', v_eng.code, 'version_id', v_version, 'answers', p_answers, 'holdings', v_snapshot,
    'submitted_at', v_now);
  v_hash := encode(extensions.digest(convert_to(v_canon::text, 'UTF8'), 'sha256'), 'hex');

  insert into public.declarations (request_id, user_id, version_id, submitted_at, ip_address, has_conflict, sha256)
  values (v_req.id, v_me.id, v_version, v_now, nullif(btrim(coalesce(p_ip, '')), '')::inet, v_conflict, v_hash)
  returning id into v_decl;

  insert into public.declaration_answers (declaration_id, question_id, question_text_snapshot, answer, comment)
  select v_decl, qq.id, qq.text, p_answers -> qq.code,
         case when p_answers ? (qq.code || '.client')
              then 'Client concerned: ' || (select c.name from public.clients c where c.id::text = p_answers ->> (qq.code || '.client')) end
  from public.questions qq where qq.version_id = v_version and p_answers ? qq.code;

  insert into public.holdings_snapshots (declaration_id, holdings) values (v_decl, v_snapshot);

  update public.declaration_requests set status = 'submitted', recheck_since = null, recheck_reason = null where id = v_req.id;
  delete from public.declaration_drafts where request_id = v_req.id;

  -- R14: clarifications go back to the reviewer with the reply and the new answers.
  if v_clar is not null then
    update public.conflicts set status = 'pending_review', declaration_id = v_decl where id = any(v_clar);
    insert into public.conflict_events (conflict_id, action, by_user, notes)
    select x, 'resubmitted', v_me.id, btrim(p_reply) from unnest(v_clar) x;
    perform private.notify_conflict(x, 'Clarification answered: ' || private.conflict_label(x), 'clarification_answered',
      v_me.full_name || ' replied: ' || btrim(p_reply)) from unnest(v_clar) x;
  end if;

  -- R7: one conflict per trigger answer.
  for h in select * from jsonb_array_elements(v_hits) loop
    v_id := private.open_conflict(v_me.id, (h ->> 'client_id')::uuid, v_req.engagement_id, v_decl, 'answer', null,
      (h ->> 'question_id')::uuid,
      'Answered ' || (select trigger_answer from public.questions where id = (h ->> 'question_id')::uuid)
      || ' to question ' || (h ->> 'code') || ' on the ' || replace(v_req.kind, '_', ' ') || ' declaration'
      || coalesce(' for ' || v_eng.code, '') || '.');
    if v_id is not null then v_opened := v_opened + 1; end if;
  end loop;

  -- R6: holdings against every active client.
  v_opened := v_opened + private.match_holdings(v_me.id, v_decl, v_req.engagement_id);

  -- R8: changed annual answers mean every engagement clearance is re-confirmed.
  if v_req.kind = 'change' then
    perform private.flag_recheck(v_me.id, 'Annual declaration updated');
  end if;

  return jsonb_build_object('declaration_id', v_decl, 'sha256', v_hash, 'has_conflict', v_conflict, 'conflicts_opened', v_opened);
end $$;

-- ===========================================================================
-- 6. Holdings
-- ===========================================================================

-- Add or edit a holding. The company and ISIN always come from the ISIN master (never typed).
-- p: {id?, holder, isin, quantity, as_of}
create or replace function public.save_holding(p jsonb) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_me     public.profiles := private.me();
  v_id     uuid := nullif(p ->> 'id', '')::uuid;
  v_old    public.holdings;
  v_master public.isin_master;
  v_qty    numeric;
  v_asof   date;
begin
  if v_id is not null then
    select * into v_old from public.holdings where id = v_id;
    if v_old.id is null or v_old.user_id <> v_me.id then
      raise exception 'That holding is not yours.' using errcode = '42501';
    end if;
    if v_old.status <> 'held' then raise exception 'A divested holding cannot be edited.' using errcode = 'P0001'; end if;
  end if;
  if coalesce(p ->> 'holder', '') not in ('self', 'spouse', 'dependant') then
    raise exception 'Choose who holds the shares: self, spouse or dependant.' using errcode = 'P0001';
  end if;
  select * into v_master from public.isin_master where isin = upper(btrim(coalesce(p ->> 'isin', '')));
  if v_master.isin is null then
    raise exception 'Pick the company from the list. Its ISIN fills in automatically.' using errcode = 'P0001';
  end if;
  begin
    v_qty := (p ->> 'quantity')::numeric;
  exception when others then v_qty := null;
  end;
  if v_qty is null or v_qty <= 0 then raise exception 'Enter the number of shares (more than 0).' using errcode = 'P0001'; end if;
  v_asof := coalesce(nullif(p ->> 'as_of', '')::date, current_date);
  if v_asof > current_date then raise exception 'The "as of" date cannot be in the future.' using errcode = 'P0001'; end if;

  if v_id is null then
    insert into public.holdings (user_id, holder, isin, company_name, quantity, as_of, source)
    values (v_me.id, p ->> 'holder', v_master.isin, v_master.company_name, v_qty, v_asof,
            case when p ->> 'source' = 'excel' then 'excel' else 'manual' end)
    returning id into v_id;
  else
    update public.holdings set holder = p ->> 'holder', isin = v_master.isin, company_name = v_master.company_name,
      quantity = v_qty, as_of = v_asof
    where id = v_id;
  end if;

  return jsonb_build_object('id', v_id, 'matches', coalesce((
    select jsonb_agg(c.name order by c.name) from public.client_isins ci join public.clients c on c.id = ci.client_id
    where ci.isin = v_master.isin and c.status = 'active'), '[]'::jsonb));
end $$;

-- Excel upload: rows already checked on screen are checked again here. rows: [{holder, isin, quantity, as_of}]
create or replace function public.import_holdings(p_rows jsonb) returns int
language plpgsql security definer set search_path = '' as $$
declare r jsonb; n int := 0;
begin
  perform private.me();
  if jsonb_typeof(p_rows) <> 'array' or jsonb_array_length(p_rows) = 0 then
    raise exception 'There are no rows to import.' using errcode = 'P0001';
  end if;
  if jsonb_array_length(p_rows) > 500 then
    raise exception 'Import at most 500 holdings at a time.' using errcode = 'P0001';
  end if;
  for r in select * from jsonb_array_elements(p_rows) loop
    perform public.save_holding(r || jsonb_build_object('source', 'excel'));
    n := n + 1;
  end loop;
  return n;
end $$;

-- "Mark as sold" (R15). A holding with an open conflict waits for the Engagement Partner or
-- Risk Partner to verify the proof; any other holding is updated straight away.
-- Returns 'verification' or 'sold'.
create or replace function public.submit_divestment(p_holding uuid, p_sold_on date, p_quantity numeric, p_proof text)
returns text
language plpgsql security definer set search_path = '' as $$
declare
  v_me public.profiles := private.me();
  v_h  public.holdings;
  v_n  int;
begin
  select * into v_h from public.holdings where id = p_holding for update;
  if v_h.id is null or v_h.user_id <> v_me.id then raise exception 'That holding is not yours.' using errcode = '42501'; end if;
  if v_h.status <> 'held' then raise exception 'This holding is already marked as sold.' using errcode = 'P0001'; end if;
  if v_h.divestment_status = 'submitted' then
    raise exception 'A sale of this holding is already waiting for verification.' using errcode = 'P0001';
  end if;
  if p_sold_on is null or p_sold_on > current_date then raise exception 'Enter the date of sale (not in the future).' using errcode = 'P0001'; end if;
  if p_quantity is null or p_quantity <= 0 or p_quantity > v_h.quantity then
    raise exception 'The quantity sold must be between 1 and %.', trim(to_char(v_h.quantity, 'FM999999999990.##')) using errcode = 'P0001';
  end if;
  if nullif(btrim(coalesce(p_proof, '')), '') is null or p_proof not like (v_me.id::text || '/%') then
    raise exception 'Upload the contract note or demat statement.' using errcode = 'P0001';
  end if;

  update public.holdings set sold_on = p_sold_on, sold_quantity = p_quantity, proof_path = p_proof,
    divestment_status = 'submitted' where id = p_holding;

  insert into public.conflict_events (conflict_id, action, by_user, notes, proof_path)
  select k.id, 'divestment_submitted', v_me.id,
         'Sold ' || trim(to_char(p_quantity, 'FM999999999990.##')) || ' of ' || trim(to_char(v_h.quantity, 'FM999999999990.##'))
         || ' shares on ' || to_char(p_sold_on, 'DD Mon YYYY') || '. Proof uploaded for verification.', p_proof
  from public.conflicts k
  where k.user_id = v_me.id and k.source = 'holding' and k.isin = v_h.isin and k.status not in ('resolved_divested');
  get diagnostics v_n = row_count;

  if v_n > 0 then
    perform private.notify_conflict(k.id, 'Divestment proof to verify: ' || private.conflict_label(k.id), 'divestment_submitted',
      v_me.full_name || ' uploaded proof of sale for ' || v_h.company_name || '. Verify it in Nishpaksh.')
    from public.conflicts k
    where k.user_id = v_me.id and k.source = 'holding' and k.isin = v_h.isin and k.status not in ('resolved_divested');
    return 'verification';
  end if;

  -- No conflict on this holding: record the sale now.
  update public.holdings set
    status = case when p_quantity >= v_h.quantity then 'divested' else 'held' end,
    quantity = case when p_quantity >= v_h.quantity then quantity else quantity - p_quantity end,
    divestment_status = null
  where id = p_holding;
  return 'sold';
end $$;

-- ===========================================================================
-- 7. Conflict review (R9–R16)
-- ===========================================================================

create or replace function private.require_decider(p_conflict uuid) returns public.conflicts
language plpgsql security definer set search_path = '' as $$
declare k public.conflicts; v_me public.profiles := private.me();
begin
  select * into k from public.conflicts where id = p_conflict for update;
  if k.id is null then raise exception 'That conflict does not exist.' using errcode = 'P0001'; end if;
  if k.user_id = v_me.id then
    raise exception 'You cannot review your own conflict.' using errcode = '42501';                              -- R10
  end if;
  if v_me.firm_role = 'manager' then
    raise exception 'Managers can request clarification and add a recommendation, but cannot decide.' using errcode = '42501'; -- R12
  end if;
  if not private.can_decide_conflict(p_conflict) then
    if exists (select 1 from public.profiles where id = k.user_id and firm_role = 'partner') then
      raise exception 'This conflict concerns a partner. Only the Risk Partner (or the Managing Partner, if the Risk Partner is conflicted) can decide it.'
        using errcode = '42501';                                                                                    -- R11
    end if;
    raise exception 'Only the Engagement Partner or the Risk Partner can decide this conflict.' using errcode = '42501';
  end if;
  return k;
end $$;

-- R14: send the conflict back to the person with a question.
create or replace function public.conflict_request_clarification(p_conflict uuid, p_question text) returns void
language plpgsql security definer set search_path = '' as $$
declare k public.conflicts; v_me public.profiles := private.me();
begin
  select * into k from public.conflicts where id = p_conflict for update;
  if k.id is null or not private.can_clarify_conflict(p_conflict) then
    raise exception 'You cannot request clarification on this conflict.' using errcode = '42501';
  end if;
  if k.status not in ('pending_review', 'recheck_required') then
    raise exception 'Clarification can only be requested while the conflict is waiting for review.' using errcode = 'P0001';
  end if;
  if char_length(btrim(coalesce(p_question, ''))) < 10 then
    raise exception 'Write your question (at least 10 characters).' using errcode = 'P0001';
  end if;
  update public.conflicts set status = 'clarification_requested' where id = p_conflict;
  insert into public.conflict_events (conflict_id, action, by_user, notes) values (p_conflict, 'clarification_requested', v_me.id, btrim(p_question));
  perform private.queue_email(array[private.email_of(k.user_id)], 'Clarification requested: ' || private.conflict_label(p_conflict),
    'clarification_requested', 'conflict', p_conflict::text,
    v_me.full_name || ' asks: ' || btrim(p_question) || ' Open Nishpaksh to reply and resubmit.');
end $$;

-- R12: a recommendation note (managers and partners on the engagement, and the deciders).
create or replace function public.conflict_recommend(p_conflict uuid, p_note text) returns void
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me();
begin
  if not private.can_clarify_conflict(p_conflict) then
    raise exception 'You cannot add a recommendation on this conflict.' using errcode = '42501';
  end if;
  if char_length(btrim(coalesce(p_note, ''))) < 10 then
    raise exception 'Write your recommendation (at least 10 characters).' using errcode = 'P0001';
  end if;
  insert into public.conflict_events (conflict_id, action, by_user, notes) values (p_conflict, 'recommendation', v_me.id, btrim(p_note));
end $$;

-- R13: approve with at least one safeguard and a written justification.
create or replace function public.conflict_approve(p_conflict uuid, p_safeguards jsonb, p_justification text) returns void
language plpgsql security definer set search_path = '' as $$
declare k public.conflicts; v_me public.profiles := private.me(); v_sg jsonb;
begin
  k := private.require_decider(p_conflict);
  if k.status not in ('pending_review', 'recheck_required', 'clarification_requested') then
    raise exception 'This conflict has already been decided (%).', replace(k.status, '_', ' ') using errcode = 'P0001';
  end if;
  select coalesce(jsonb_agg(btrim(x)), '[]'::jsonb) into v_sg
  from jsonb_array_elements_text(case when jsonb_typeof(p_safeguards) = 'array' then p_safeguards else '[]'::jsonb end) x
  where btrim(x) <> '';
  if jsonb_array_length(v_sg) = 0 then
    raise exception 'Choose at least one safeguard.' using errcode = 'P0001';
  end if;
  if char_length(btrim(coalesce(p_justification, ''))) < 20 then
    raise exception 'Write the justification (at least 20 characters).' using errcode = 'P0001';
  end if;
  update public.conflicts set status = 'approved_with_safeguards', closed_on = now() where id = p_conflict;
  insert into public.conflict_events (conflict_id, action, by_user, notes, safeguards)
  values (p_conflict, 'safeguard_approved', v_me.id, btrim(p_justification), v_sg);
  perform private.notify_conflict(p_conflict, 'Approved with safeguards: ' || private.conflict_label(p_conflict), 'conflict_safeguards',
    v_me.full_name || ' approved with safeguards: ' || (select string_agg(x, '; ') from jsonb_array_elements_text(v_sg) x)
    || '. Justification: ' || btrim(p_justification));
end $$;

-- Disqualify: the person leaves every open engagement of the client's group (keeping history)
-- and cannot be added again while the disqualification stands (R17).
create or replace function public.conflict_disqualify(p_conflict uuid, p_reason text) returns int
language plpgsql security definer set search_path = '' as $$
declare k public.conflicts; v_me public.profiles := private.me(); r record; n int := 0;
begin
  k := private.require_decider(p_conflict);
  if k.status not in ('pending_review', 'recheck_required', 'clarification_requested', 'approved_with_safeguards') then
    raise exception 'This conflict has already been decided (%).', replace(k.status, '_', ' ') using errcode = 'P0001';
  end if;
  if char_length(btrim(coalesce(p_reason, ''))) < 20 then
    raise exception 'Write the reason (at least 20 characters).' using errcode = 'P0001';
  end if;
  for r in select g.id from public.engagements g
           where g.id in (select private.affected_engagements(p_conflict)) and g.engagement_partner_id <> k.user_id
  loop
    perform private.drop_member(r.id, k.user_id);
    n := n + 1;
  end loop;
  update public.conflicts set status = 'disqualified', closed_on = now() where id = p_conflict;
  insert into public.conflict_events (conflict_id, action, by_user, notes)
  values (p_conflict, 'disqualified', v_me.id, btrim(p_reason) || case when n > 0 then ' (removed from ' || n || ' engagement team' || case when n = 1 then '' else 's' end || ')' else '' end);
  perform private.notify_conflict(p_conflict, 'Disqualified: ' || private.conflict_label(p_conflict), 'conflict_disqualified',
    v_me.full_name || ' disqualified ' || private.name_of(k.user_id) || '. Reason: ' || btrim(p_reason));
  return n;
end $$;

-- R15: verify the uploaded proof. The holding becomes divested (or smaller, for a part sale)
-- and, once nothing is held, the conflict is Resolved – divested.
create or replace function public.conflict_verify_divestment(p_conflict uuid) returns text
language plpgsql security definer set search_path = '' as $$
declare k public.conflicts; v_me public.profiles := private.me(); v_h public.holdings; v_left numeric;
begin
  k := private.require_decider(p_conflict);
  if k.source <> 'holding' then raise exception 'Only a holding conflict can be resolved by divestment.' using errcode = 'P0001'; end if;
  if k.status = 'resolved_divested' then raise exception 'This conflict is already resolved.' using errcode = 'P0001'; end if;
  select * into v_h from public.holdings
  where user_id = k.user_id and isin = k.isin and status = 'held' and divestment_status = 'submitted'
  order by updated_at desc limit 1 for update;
  if v_h.id is null then raise exception 'No proof of sale is waiting for verification.' using errcode = 'P0001'; end if;

  update public.holdings set
    status = case when sold_quantity >= quantity then 'divested' else 'held' end,
    quantity = case when sold_quantity >= quantity then quantity else quantity - sold_quantity end,
    divestment_status = 'verified'
  where id = v_h.id;

  select coalesce(sum(quantity), 0) into v_left from public.holdings
  where user_id = k.user_id and isin = k.isin and status = 'held';

  if v_left = 0 then
    update public.conflicts set status = 'resolved_divested', closed_on = now()
    where user_id = k.user_id and isin = k.isin and source = 'holding' and status <> 'resolved_divested';
    insert into public.conflict_events (conflict_id, action, by_user, notes, proof_path)
    select c.id, 'divested', v_me.id, 'Proof of sale verified. Holding marked as divested.', v_h.proof_path
    from public.conflicts c where c.user_id = k.user_id and c.isin = k.isin and c.source = 'holding'
      and c.status = 'resolved_divested' and c.closed_on = now();
    perform private.notify_conflict(p_conflict, 'Resolved – divested: ' || private.conflict_label(p_conflict), 'conflict_divested',
      v_me.full_name || ' verified the sale of ' || v_h.company_name || '. The conflict is resolved.');
    return 'resolved';
  end if;
  insert into public.conflict_events (conflict_id, action, by_user, notes, proof_path)
  values (p_conflict, 'divested', v_me.id, 'Part sale verified; ' || trim(to_char(v_left, 'FM999999999990.##')) || ' shares are still held, so the conflict stays open.', v_h.proof_path);
  return 'partial';
end $$;

-- The person replies to a clarification on a conflict that has no questionnaire to resubmit
-- (for example a holding flagged from My holdings). R14.
create or replace function public.conflict_reply(p_conflict uuid, p_reply text) returns void
language plpgsql security definer set search_path = '' as $$
declare k public.conflicts; v_me public.profiles := private.me();
begin
  select * into k from public.conflicts where id = p_conflict for update;
  if k.id is null or k.user_id <> v_me.id then raise exception 'This is not your conflict.' using errcode = '42501'; end if;
  if k.status <> 'clarification_requested' then raise exception 'No question is waiting for your reply.' using errcode = 'P0001'; end if;
  if char_length(btrim(coalesce(p_reply, ''))) < 5 then raise exception 'Write your reply.' using errcode = 'P0001'; end if;
  update public.conflicts set status = 'pending_review' where id = p_conflict;
  insert into public.conflict_events (conflict_id, action, by_user, notes) values (p_conflict, 'resubmitted', v_me.id, btrim(p_reply));
  perform private.notify_conflict(p_conflict, 'Clarification answered: ' || private.conflict_label(p_conflict), 'clarification_answered',
    v_me.full_name || ' replied: ' || btrim(p_reply));
end $$;

-- ===========================================================================
-- 8. Gating (R1–R4) and the clearance API (R36)
-- ===========================================================================

-- Can p_user open p_engagement's audit workspace?
-- {status: granted | override | blocked | not_member, reasons: [{code, ...}]}
create or replace function private.clearance(p_user uuid, p_engagement uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare
  v_eng     public.engagements;
  v_client  text;
  v_req     public.declaration_requests;
  v_ereq    public.declaration_requests;
  v_st      text;
  v_k       record;
  v_reasons jsonb := '[]'::jsonb;
  v_ov      public.overrides;
begin
  select * into v_eng from public.engagements where id = p_engagement;
  if v_eng.id is null then return jsonb_build_object('status', 'unknown_engagement', 'reasons', '[]'::jsonb); end if;
  select name into v_client from public.clients where id = v_eng.client_id;
  if not exists (select 1 from public.engagement_members m where m.engagement_id = p_engagement
                 and m.user_id = p_user and m.removed_on is null) then
    return jsonb_build_object('status', 'not_member', 'reasons',
      jsonb_build_array(jsonb_build_object('code', 'not_member')));
  end if;

  -- R1: annual declaration for the FY.
  if not private.annual_submitted(p_user) then
    v_req := private.annual_request(p_user);
    v_reasons := v_reasons || jsonb_build_object('code', case when v_req.id is null then 'annual_missing'
                                                              when v_req.due_on < current_date then 'annual_overdue'
                                                              else 'annual_pending' end,
      'fy', private.current_fy(), 'due_on', v_req.due_on, 'request_id', v_req.id, 'new_joiner', v_req.kind = 'new_joiner');
  end if;

  -- R2, R3: engagement declaration cleared.
  v_st := private.member_status(p_user, p_engagement);
  if v_st not in ('cleared', 'safeguards') then
    select k.id, k.source, k.isin, k.status, c.name as client_name,
           (select h.company_name from public.holdings h where h.user_id = k.user_id and h.isin = k.isin limit 1) as company,
           (select q.code from public.questions q where q.id = k.question_id) as question_code
      into v_k
    from public.conflicts k join public.clients c on c.id = k.client_id
    where k.user_id = p_user and private.is_open_conflict(k.status)
      and k.client_id in (select private.group_client_ids(v_eng.client_id))
    order by case k.status when 'disqualified' then 1 when 'pending_review' then 2 else 3 end, k.opened_on limit 1;
    select * into v_ereq from public.declaration_requests r where r.user_id = p_user and r.engagement_id = p_engagement
      and r.kind = 'engagement' and r.status <> 'cancelled' order by r.created_at desc limit 1;
    v_reasons := v_reasons || jsonb_build_object('code', v_st, 'conflict_id', v_k.id, 'source', v_k.source,
      'company', v_k.company, 'question', v_k.question_code, 'client', coalesce(v_k.client_name, v_client),
      'due_on', v_ereq.due_on, 'request_id', v_ereq.id, 'recheck_reason', v_ereq.recheck_reason);
  end if;

  if jsonb_array_length(v_reasons) = 0 then
    return jsonb_build_object('status', 'granted', 'reasons', v_reasons);
  end if;
  -- R4: a Risk Partner override lifts the block, with its reason on record.
  select * into v_ov from public.overrides where kind = 'access_block' and user_id = p_user and engagement_id = p_engagement
  order by at desc limit 1;
  if v_ov.id is not null then
    return jsonb_build_object('status', 'override', 'reasons', v_reasons, 'override_reason', v_ov.reason,
      'override_by', private.name_of(v_ov.by_user), 'override_at', v_ov.at);
  end if;
  return jsonb_build_object('status', 'blocked', 'reasons', v_reasons);
end $$;

-- The Audit Workspace entry check for the signed-in person (checked every time it is opened).
create or replace function public.workspace_access(p_code text) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v_eng public.engagements; v_client public.clients; v_type text;
begin
  select * into v_eng from public.engagements where code = upper(btrim(p_code));
  if v_eng.id is null then raise exception 'There is no engagement %.', p_code using errcode = 'P0001'; end if;
  select * into v_client from public.clients where id = v_eng.client_id;
  select name into v_type from public.engagement_types where id = v_eng.type_id;
  return jsonb_build_object(
    'engagement', jsonb_build_object('id', v_eng.id, 'code', v_eng.code, 'title', v_eng.title, 'period', v_eng.period,
      'status', v_eng.status, 'type', v_type, 'client', v_client.name,
      'ep_name', private.name_of(v_eng.engagement_partner_id), 'ep_email', private.email_of(v_eng.engagement_partner_id)),
    'clearance', private.clearance(v_me.id, v_eng.id),
    'admin_email', (select email from public.profiles where firm_role = 'admin' and status = 'active' order by full_name limit 1),
    'can_see_engagement', private.can_see_engagement(v_eng.id));
end $$;

-- R4: the Risk Partner lifts an access block for one person on one engagement.
create or replace function public.override_access_block(p_user uuid, p_engagement uuid, p_reason text) returns void
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v_eng public.engagements; v_cl jsonb;
begin
  if not v_me.is_risk_partner then
    raise exception 'Only the Risk Partner can override an access block.' using errcode = '42501';
  end if;
  if p_user = v_me.id then raise exception 'You cannot override your own access block.' using errcode = '42501'; end if;
  select * into v_eng from public.engagements where id = p_engagement;
  if v_eng.id is null then raise exception 'Choose an engagement.' using errcode = 'P0001'; end if;
  v_cl := private.clearance(p_user, p_engagement);
  if v_cl ->> 'status' = 'not_member' then
    raise exception '% is not on the % team.', private.name_of(p_user), v_eng.code using errcode = 'P0001';
  end if;
  if v_cl ->> 'status' = 'granted' then
    raise exception '% is already cleared for %; no override is needed.', private.name_of(p_user), v_eng.code using errcode = 'P0001';
  end if;
  perform private.record_override('access_block', p_user, p_engagement, jsonb_build_object('blocked_by', v_cl -> 'reasons'), p_reason);
  insert into public.conflict_events (conflict_id, action, by_user, notes)
  select (r ->> 'conflict_id')::uuid, 'override', v_me.id, 'Access to ' || v_eng.code || ' allowed by override: ' || btrim(p_reason)
  from jsonb_array_elements(v_cl -> 'reasons') r where r ->> 'conflict_id' is not null;
  perform private.queue_email(array(select email from public.profiles where status = 'active'
      and (id = v_eng.engagement_partner_id or firm_role = 'admin' or is_risk_partner)),
    'Override used: ' || private.name_of(p_user) || ' on ' || v_eng.code, 'override_used', 'engagement', v_eng.id::text,
    v_me.full_name || ' lifted the access block. Reason: ' || btrim(p_reason));
end $$;

-- R36: the clearance API. Called by the server route /api/clearance with the caller's API key.
-- Every call is logged, including refused ones. p_user: email or id; p_engagement: code (ENG-0142) or id.
create or replace function public.clearance_check(p_key text, p_user text, p_engagement text) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_key  public.api_keys;
  v_user public.profiles;
  v_eng  public.engagements;
  v_cl   jsonb;
  v_res  jsonb;
begin
  select * into v_key from public.api_keys
  where key_hash = encode(extensions.digest(convert_to(coalesce(p_key, ''), 'UTF8'), 'sha256'), 'hex') and revoked_at is null;
  if v_key.id is null then
    v_res := jsonb_build_object('ok', false, 'error', 'invalid_api_key');
    insert into public.api_calls (key_id, user_ref, engagement_ref, result) values (null, left(p_user, 200), left(p_engagement, 50), v_res);
    return v_res;
  end if;
  select * into v_user from public.profiles
  where lower(email) = lower(btrim(coalesce(p_user, ''))) or id::text = btrim(coalesce(p_user, '')) limit 1;
  select * into v_eng from public.engagements
  where code = upper(btrim(coalesce(p_engagement, ''))) or id::text = btrim(coalesce(p_engagement, '')) limit 1;
  if v_user.id is null or v_eng.id is null then
    v_res := jsonb_build_object('ok', false, 'error', case when v_user.id is null then 'unknown_user' else 'unknown_engagement' end);
  elsif v_user.status <> 'active' then
    v_res := jsonb_build_object('ok', true, 'user', v_user.email, 'engagement', v_eng.code, 'cleared', false, 'status', 'blocked',
      'reasons', jsonb_build_array(jsonb_build_object('code', 'inactive_user', 'message', 'The person is no longer active in the firm.')));
  else
    v_cl := private.clearance(v_user.id, v_eng.id);
    v_res := jsonb_build_object('ok', true, 'user', v_user.email, 'engagement', v_eng.code,
      'cleared', (v_cl ->> 'status') in ('granted', 'override'),
      'status', case v_cl ->> 'status' when 'granted' then 'cleared' when 'override' then 'cleared_by_override' else 'blocked' end,
      'reasons', coalesce((select jsonb_agg(jsonb_build_object('code', r ->> 'code', 'message',
          case r ->> 'code'
            when 'not_member' then 'Not on the engagement team.'
            when 'annual_missing' then 'No annual declaration for ' || (r ->> 'fy') || '.'
            when 'annual_pending' then 'Annual declaration for ' || (r ->> 'fy') || ' not submitted.'
            when 'annual_overdue' then 'Annual declaration for ' || (r ->> 'fy') || ' is overdue.'
            when 'conflict' then 'Conflict under review on ' || (r ->> 'client') || '.'
            when 'clarification' then 'Clarification requested on a conflict.'
            when 'disqualified' then 'Disqualified on ' || (r ->> 'client') || '.'
            when 'recheck' then 'Clearance must be re-confirmed after a change.'
            else 'Engagement declaration not submitted.' end))
        from jsonb_array_elements(v_cl -> 'reasons') r), '[]'::jsonb),
      'checked_at', now());
  end if;
  insert into public.api_calls (key_id, user_ref, engagement_ref, result) values (v_key.id, left(p_user, 200), left(p_engagement, 50), v_res);
  return v_res;
end $$;

-- Create (or regenerate) the clearance API key. The key is shown once; only its hash is kept.
create or replace function public.create_api_key() returns text
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v_key text;
begin
  if v_me.firm_role <> 'admin' then raise exception 'Only the Admin manages the clearance API key.' using errcode = '42501'; end if;
  v_key := 'nsk_live_' || encode(extensions.gen_random_bytes(20), 'hex');
  update public.api_keys set revoked_at = now() where revoked_at is null;
  insert into public.api_keys (prefix, last4, key_hash, created_by)
  values ('nsk_live_', right(v_key, 4), encode(extensions.digest(convert_to(v_key, 'UTF8'), 'sha256'), 'hex'), v_me.id);
  return v_key;
end $$;

create or replace function public.revoke_api_key() returns void
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me();
begin
  if v_me.firm_role <> 'admin' then raise exception 'Only the Admin manages the clearance API key.' using errcode = '42501'; end if;
  update public.api_keys set revoked_at = now() where revoked_at is null;
end $$;

-- ===========================================================================
-- 9. Read functions for the screens
-- ===========================================================================

-- My requests with what to show on Home and My declarations.
-- state: pending | overdue | cleared | safeguards | conflict | clarification | disqualified | recheck | submitted | closed
create or replace function public.my_requests()
returns table (id uuid, kind text, fy text, due_on date, req_status text, state text, engagement_id uuid, engagement_code text,
               engagement_title text, engagement_status text, client_name text, version_no int, submitted_at timestamptz,
               declaration_id uuid, declarations int, created_at timestamptz, has_draft boolean, draft_answers jsonb)
language sql stable security definer set search_path = '' as $$
  select r.id, r.kind, r.fy, r.due_on, r.status,
    case
      when r.status = 'cancelled' then 'closed'
      when r.kind = 'engagement' and (g.status in ('completed', 'rejected')
           or not exists (select 1 from public.engagement_members m where m.engagement_id = g.id and m.user_id = r.user_id and m.removed_on is null))
        then 'closed'
      when r.kind = 'engagement' then private.member_status(r.user_id, r.engagement_id)
      when r.status = 'pending' then case when r.due_on < current_date then 'overdue' else 'pending' end
      when exists (select 1 from private.request_clarifications(r.id)) then 'clarification'
      when exists (select 1 from public.conflicts k where k.declaration_id in (select d2.id from public.declarations d2 where d2.request_id = r.id)
                   and k.status = 'disqualified') then 'disqualified'
      when exists (select 1 from public.conflicts k where k.declaration_id in (select d2.id from public.declarations d2 where d2.request_id = r.id)
                   and private.is_open_conflict(k.status)) then 'conflict'
      when exists (select 1 from public.conflicts k where k.declaration_id in (select d2.id from public.declarations d2 where d2.request_id = r.id)
                   and k.status = 'approved_with_safeguards') then 'safeguards'
      else 'cleared' end,
    r.engagement_id, g.code, g.title, g.status,
    coalesce((select c.name from public.clients c where c.id = coalesce(g.client_id, r.client_id)), null),
    d.version_no, d.submitted_at, d.id,
    (select count(*)::int from public.declarations d3 where d3.request_id = r.id),
    r.created_at,
    exists (select 1 from public.declaration_drafts dr where dr.request_id = r.id),
    (select dr.answers from public.declaration_drafts dr where dr.request_id = r.id)
  from public.declaration_requests r
  left join public.engagements g on g.id = r.engagement_id
  left join lateral (select d1.id, d1.submitted_at, v.version_no from public.declarations d1
                     join public.questionnaire_versions v on v.id = d1.version_id
                     where d1.request_id = r.id order by d1.submitted_at desc limit 1) d on true
  where r.user_id = auth.uid() and r.kind <> 'prospect'
  order by r.created_at desc
$$;

-- Everything the questionnaire page needs for one request.
create or replace function public.request_context(p_request uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare
  v_me      public.profiles := private.me();
  v_req     public.declaration_requests;
  v_eng     public.engagements;
  v_version uuid;
  v_last    public.declarations;
  v_res     jsonb;
begin
  select * into v_req from public.declaration_requests where id = p_request;
  if v_req.id is null or v_req.user_id <> v_me.id then
    raise exception 'This declaration is not yours.' using errcode = '42501';
  end if;
  v_version := private.published_version(v_req.kind);
  select * into v_eng from public.engagements where id = v_req.engagement_id;
  select * into v_last from public.declarations where request_id = v_req.id order by submitted_at desc limit 1;
  v_res := jsonb_build_object(
    'request', to_jsonb(v_req),
    'version', (select jsonb_build_object('id', v.id, 'version_no', v.version_no, 'title', q.title)
                from public.questionnaire_versions v join public.questionnaires q on q.id = v.questionnaire_id where v.id = v_version),
    'annual_submitted', private.annual_submitted(v_me.id),
    'annual_request', (select to_jsonb(r) from private.annual_request(v_me.id) r where r.id is not null),
    'draft', (select answers from public.declaration_drafts where request_id = v_req.id),
    'last_answers', (select jsonb_object_agg(q.code, a.answer) from public.declaration_answers a
                     join public.questions q on q.id = a.question_id where a.declaration_id = v_last.id),
    'last_submitted_at', v_last.submitted_at,
    'clarifications', coalesce((select jsonb_agg(jsonb_build_object(
        'conflict_id', k.id, 'question_code', (select q.code from public.questions q where q.id = k.question_id),
        'question_text', (select q.text from public.questions q where q.id = k.question_id),
        'source', k.source, 'by', private.name_of(e.by_user), 'at', e.at, 'text', e.notes))
      from private.request_clarifications(v_req.id) k
      left join lateral (select * from public.conflict_events ce where ce.conflict_id = k.id and ce.action = 'clarification_requested'
                         order by ce.at desc limit 1) e on true), '[]'::jsonb),
    'held_count', (select count(*) from public.holdings where user_id = v_me.id and status = 'held'));
  if v_eng.id is not null then
    v_res := v_res || jsonb_build_object(
      'engagement', jsonb_build_object('id', v_eng.id, 'code', v_eng.code, 'title', v_eng.title, 'period', v_eng.period,
        'type', (select name from public.engagement_types where id = v_eng.type_id),
        'ep_name', private.name_of(v_eng.engagement_partner_id), 'status', private.member_status(v_me.id, v_eng.id)),
      'group', (select jsonb_agg(jsonb_build_object('id', c.id, 'name', c.name, 'is_listed', c.is_listed, 'is_pie', c.is_pie,
                  'relation', c.group_relation, 'is_client', c.id = v_eng.client_id)
                  order by c.id <> v_eng.client_id, c.group_relation = 'parent' desc, c.name)
                from public.clients c where c.id in (select private.group_client_ids(v_eng.client_id)) and c.status <> 'prospect'),
      'group_matches', (select count(*) from public.holdings h join public.client_isins ci on ci.isin = h.isin
                        where h.user_id = v_me.id and h.status = 'held'
                          and ci.client_id in (select private.group_client_ids(v_eng.client_id))));
  end if;
  return v_res;
end $$;

-- Conflicts the signed-in person may see. p_view: 'all' or 'awaiting' (waiting on my decision).
create or replace function public.conflict_list(p_view text default 'all')
returns table (id uuid, user_id uuid, person text, designation text, firm_role text, client_id uuid, client_name text,
               client_status text, engagements text, source text, opened_on timestamptz, status text, closed_on timestamptz,
               decided_by text, pending_with text, safeguards jsonb, can_decide boolean, ep_ids uuid[])
language sql stable security definer set search_path = '' as $$
  with v as (
    select k.*, private.can_decide_conflict(k.id) as decide,
           array(select private.affected_engagements(k.id)) as engs
    from public.conflicts k
    where auth.uid() is not null and private.can_view_conflict(k.id)
  )
  select v.id, v.user_id, p.full_name, p.designation, p.firm_role, c.id, c.name, c.status,
         (select string_agg(g.code, ', ' order by g.code) from public.engagements g where g.id = any(v.engs)),
         v.source, v.opened_on, v.status, v.closed_on,
         (select private.name_of(e.by_user) from public.conflict_events e where e.conflict_id = v.id
            and e.action in ('safeguard_approved', 'disqualified', 'divested', 'clarification_requested') order by e.at desc limit 1),
         case when v.status in ('approved_with_safeguards', 'disqualified', 'resolved_divested') then null
              when v.status = 'clarification_requested' then 'Waiting for ' || p.full_name
              when c.status = 'prospect' then 'Pending · ' || case when p.is_risk_partner then 'Managing Partner' else 'Risk Partner' end
              when p.firm_role = 'partner' then 'Pending · ' || case when p.is_risk_partner then 'Managing Partner' else 'Risk Partner' end
              else 'Pending · ' || coalesce((select string_agg(distinct private.name_of(g.engagement_partner_id), ', ')
                                             from public.engagements g where g.id = any(v.engs) and g.engagement_partner_id <> v.user_id),
                                            'Risk Partner') end,
         (select e.safeguards from public.conflict_events e where e.conflict_id = v.id and e.action = 'safeguard_approved'
            order by e.at desc limit 1),
         v.decide,
         array(select g.engagement_partner_id from public.engagements g where g.id = any(v.engs))
  from v
  join public.profiles p on p.id = v.user_id
  join public.clients c on c.id = v.client_id
  where p_view <> 'awaiting' or (v.decide and v.status in ('pending_review', 'recheck_required'))
  order by v.opened_on
$$;

-- One conflict, with its history and what the signed-in person may do (screen S17).
create or replace function public.conflict_detail(p_conflict uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare
  v_me   public.profiles := private.me();
  k      public.conflicts;
  v_subj public.profiles;
  v_cl   public.clients;
  v_q    public.questions;
  v_rp   public.profiles;
  v_mp   public.profiles;
begin
  select * into k from public.conflicts where id = p_conflict;
  if k.id is null or not private.can_view_conflict(p_conflict) then
    raise exception 'You cannot open this conflict.' using errcode = '42501';
  end if;
  select * into v_subj from public.profiles where id = k.user_id;
  select * into v_cl from public.clients where id = k.client_id;
  select * into v_q from public.questions where id = k.question_id;
  select * into v_rp from public.profiles where is_risk_partner and status = 'active' order by full_name limit 1;
  select * into v_mp from public.profiles where is_managing_partner and status = 'active' order by full_name limit 1;
  return jsonb_build_object(
    'conflict', to_jsonb(k),
    'person', jsonb_build_object('id', v_subj.id, 'name', v_subj.full_name, 'designation', v_subj.designation,
      'office', v_subj.office, 'firm_role', v_subj.firm_role, 'is_risk_partner', v_subj.is_risk_partner,
      'is_eqcr_eligible', v_subj.is_eqcr_eligible, 'email', v_subj.email),
    'client', jsonb_build_object('id', v_cl.id, 'name', v_cl.name, 'status', v_cl.status, 'is_pie', v_cl.is_pie),
    'engagements', coalesce((select jsonb_agg(jsonb_build_object('id', g.id, 'code', g.code, 'title', g.title,
        'client', (select name from public.clients where id = g.client_id), 'ep', private.name_of(g.engagement_partner_id)) order by g.code)
      from public.engagements g where g.id in (select private.affected_engagements(p_conflict))), '[]'::jsonb),
    'holding', case when k.source = 'holding' then (select jsonb_build_object('company', h.company_name, 'isin', h.isin,
        'quantity', h.quantity, 'holder', h.holder, 'status', h.status, 'divestment_status', h.divestment_status,
        'sold_on', h.sold_on, 'sold_quantity', h.sold_quantity, 'proof_path', h.proof_path)
      from public.holdings h where h.user_id = k.user_id and h.isin = k.isin order by (h.status = 'held') desc, h.updated_at desc limit 1) end,
    'question', case when v_q.id is not null then jsonb_build_object('code', v_q.code, 'text', v_q.text,
        'section', v_q.section_title, 'answer', (select a.answer from public.declaration_answers a
          where a.declaration_id = k.declaration_id and a.question_id = k.question_id),
        'details', (select a.answer from public.declaration_answers a join public.questions dq on dq.id = a.question_id
          where a.declaration_id = k.declaration_id and dq.parent_question_id = v_q.id and dq.type in ('long_text', 'short_text') limit 1)) end,
    'declaration', (select jsonb_build_object('id', d.id, 'submitted_at', d.submitted_at, 'version_no', v.version_no,
        'kind', r.kind, 'engagement', (select code from public.engagements where id = r.engagement_id))
      from public.declarations d join public.questionnaire_versions v on v.id = d.version_id
      join public.declaration_requests r on r.id = d.request_id where d.id = k.declaration_id),
    'events', coalesce((select jsonb_agg(jsonb_build_object('action', e.action, 'at', e.at, 'notes', e.notes,
        'safeguards', e.safeguards, 'proof_path', e.proof_path, 'by', private.name_of(e.by_user),
        'by_role', (select case when p.is_risk_partner then 'Risk Partner' when p.is_managing_partner then 'Managing Partner'
                                else initcap(p.firm_role) end from public.profiles p where p.id = e.by_user)) order by e.at, e.id)
      from public.conflict_events e where e.conflict_id = p_conflict), '[]'::jsonb),
    'proof_pending', exists (select 1 from public.holdings h where h.user_id = k.user_id and h.isin = k.isin
                              and h.status = 'held' and h.divestment_status = 'submitted'),
    'can', jsonb_build_object('decide', private.can_decide_conflict(p_conflict),
                              'clarify', private.can_clarify_conflict(p_conflict),
                              'is_subject', k.user_id = v_me.id,
                              'decide_prospect', v_cl.status = 'prospect'
                                and ((v_me.is_risk_partner and not v_subj.is_risk_partner) or (v_me.is_managing_partner and v_subj.is_risk_partner))
                                and k.user_id <> v_me.id),
    'routed_to', case when v_subj.firm_role = 'partner' or v_cl.status = 'prospect' then
        case when v_subj.is_risk_partner then 'managing_partner' else 'risk_partner' end else 'engagement_partner' end,
    'risk_partner', v_rp.full_name, 'managing_partner', v_mp.full_name);
end $$;

-- Live engagement memberships of the signed-in person with their workspace access (staff Audit Workspace list).
create or replace function public.my_engagements()
returns table (id uuid, code text, title text, period text, status text, client_name text, engagement_role text,
               ep_name text, member_status text, access text)
language sql stable security definer set search_path = '' as $$
  select g.id, g.code, g.title, g.period, g.status, c.name, m.engagement_role, private.name_of(g.engagement_partner_id),
         private.member_status(m.user_id, g.id), private.clearance(m.user_id, g.id) ->> 'status'
  from public.engagement_members m
  join public.engagements g on g.id = m.engagement_id and g.status in ('draft', 'active')
  join public.clients c on c.id = g.client_id
  where m.user_id = auth.uid() and m.removed_on is null
  order by g.code
$$;

-- For the engagement team table: each member's latest engagement declaration and blocking conflict.
create or replace function public.engagement_team_links(p_engagement uuid)
returns table (user_id uuid, declaration_id uuid, conflict_id uuid, access text)
language plpgsql stable security definer set search_path = '' as $$
begin
  if not private.can_see_engagement(p_engagement) then
    raise exception 'You cannot see this engagement.' using errcode = '42501';
  end if;
  return query
    select m.user_id,
      (select d.id from public.declarations d join public.declaration_requests r on r.id = d.request_id
        where r.engagement_id = p_engagement and r.user_id = m.user_id and r.kind = 'engagement' order by d.submitted_at desc limit 1),
      (select k.id from public.conflicts k where k.user_id = m.user_id
        and k.client_id in (select private.group_client_ids((select client_id from public.engagements where id = p_engagement)))
        and (private.is_open_conflict(k.status) or k.status = 'approved_with_safeguards')
        order by private.is_open_conflict(k.status) desc, k.opened_on limit 1),
      private.clearance(m.user_id, p_engagement) ->> 'status'
    from public.engagement_members m where m.engagement_id = p_engagement and m.removed_on is null;
end $$;

-- A submitted declaration with its answers (who may read it follows the declarations policy).
create or replace function public.declaration_view(p_declaration uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare d public.declarations; r public.declaration_requests; v_me public.profiles := private.me();
begin
  select * into d from public.declarations where id = p_declaration;
  if d.id is null then raise exception 'That declaration does not exist.' using errcode = 'P0001'; end if;
  select * into r from public.declaration_requests where id = d.request_id;
  if not (d.user_id = v_me.id or private.is_admin() or private.is_risk_partner()
          or (r.engagement_id is not null and private.can_see_engagement(r.engagement_id) and v_me.firm_role <> 'staff')
          or (r.kind = 'prospect' and private.can_see_prospect(r.client_id))
          or exists (select 1 from public.conflicts k where k.declaration_id = d.id and private.can_view_conflict(k.id))) then
    raise exception 'You cannot open this declaration.' using errcode = '42501';
  end if;
  return jsonb_build_object(
    'declaration', jsonb_build_object('id', d.id, 'submitted_at', d.submitted_at, 'sha256', d.sha256, 'has_conflict', d.has_conflict,
      'ip_address', host(d.ip_address)),
    'request', jsonb_build_object('id', r.id, 'kind', r.kind, 'fy', r.fy),
    'person', (select jsonb_build_object('id', p.id, 'name', p.full_name, 'designation', p.designation, 'email', p.email)
               from public.profiles p where p.id = d.user_id),
    'engagement', (select jsonb_build_object('code', g.code, 'title', g.title, 'client', c.name)
                   from public.engagements g join public.clients c on c.id = g.client_id where g.id = r.engagement_id),
    'client', (select c.name from public.clients c where c.id = r.client_id),
    'version', (select jsonb_build_object('version_no', v.version_no, 'title', q.title) from public.questionnaire_versions v
                join public.questionnaires q on q.id = v.questionnaire_id where v.id = d.version_id),
    'answers', coalesce((select jsonb_agg(jsonb_build_object('code', q.code, 'section_no', q.section_no, 'section', q.section_title,
        'type', q.type, 'text', a.question_text_snapshot, 'answer', a.answer, 'comment', a.comment,
        'ref', q.code_of_ethics_ref, 'trigger', q.trigger_answer) order by q.section_no, q.order_no)
      from public.declaration_answers a join public.questions q on q.id = a.question_id where a.declaration_id = d.id), '[]'::jsonb),
    'holdings', case when d.user_id = v_me.id or private.is_admin() or private.is_risk_partner()
                     then (select holdings from public.holdings_snapshots where declaration_id = d.id) end,
    'holdings_count', (select jsonb_array_length(holdings) from public.holdings_snapshots where declaration_id = d.id));
end $$;

-- People the Risk Partner can lift a block for: blocked members of live engagements.
create or replace function public.blocked_members()
returns table (user_id uuid, full_name text, designation text, engagement_id uuid, code text, label text, status text, reason text)
language plpgsql stable security definer set search_path = '' as $$
begin
  if not private.is_risk_partner() then raise exception 'Only the Risk Partner can see this list.' using errcode = '42501'; end if;
  return query
    select p.id, p.full_name, p.designation, g.id, g.code, c.name || ' – ' || g.title, x.cl ->> 'status',
           (x.cl -> 'reasons' -> 0 ->> 'code')
    from public.engagement_members m
    join public.engagements g on g.id = m.engagement_id and g.status in ('draft', 'active')
    join public.clients c on c.id = g.client_id
    join public.profiles p on p.id = m.user_id
    cross join lateral (select private.clearance(m.user_id, g.id) as cl) x
    where m.removed_on is null and x.cl ->> 'status' in ('blocked', 'override')
    order by p.full_name, g.code;
end $$;

-- ===========================================================================
-- 10. Evidence files (divestment proofs, declaration attachments) in Supabase Storage
-- ===========================================================================

-- May the signed-in person read an evidence file? The owner (files live under their id),
-- the Admin, the Risk Partner, and whoever may review a conflict that cites the file.
create or replace function private.can_read_evidence(p_path text) returns boolean
language sql stable security definer set search_path = '' as $$
  select split_part(p_path, '/', 1) = auth.uid()::text
      or private.is_admin() or private.is_risk_partner()
      or exists (select 1 from public.conflict_events e where e.proof_path = p_path and private.can_view_conflict(e.conflict_id))
      or exists (select 1 from public.holdings h join public.conflicts k on k.user_id = h.user_id and k.isin = h.isin
                 where h.proof_path = p_path and private.can_view_conflict(k.id))
$$;

do $$
begin
  if exists (select 1 from pg_namespace where nspname = 'storage')
     and exists (select 1 from pg_tables where schemaname = 'storage' and tablename = 'buckets') then
    insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
    values ('evidence', 'evidence', false, 10485760,
            array['application/pdf', 'image/png', 'image/jpeg'])
    on conflict (id) do nothing;
    -- Storage tables belong to Supabase's storage role. If this role may not add policies to them,
    -- the rest of the migration still applies and the two policies are added in the dashboard
    -- (Storage → Policies), with the same conditions.
    begin
      execute $p$create policy evidence_upload_own on storage.objects for insert to authenticated
        with check (bucket_id = 'evidence' and (storage.foldername(name))[1] = (select auth.uid())::text)$p$;
      execute $p$create policy evidence_read on storage.objects for select to authenticated
        using (bucket_id = 'evidence' and private.can_read_evidence(name))$p$;
    exception when insufficient_privilege or duplicate_object then
      raise notice 'Evidence storage policies not created here (%): add them in the dashboard.', sqlerrm;
    end;
  end if;
end $$;

-- ===========================================================================
-- Grants
-- ===========================================================================
do $$
declare f text;
begin
  foreach f in array array[
    'public.launch_annual_campaign(date)', 'public.start_annual_declaration()', 'public.start_change_declaration()',
    'public.save_declaration_draft(uuid, jsonb)', 'public.submit_declaration(uuid, jsonb, text, text)',
    'public.save_holding(jsonb)', 'public.import_holdings(jsonb)', 'public.submit_divestment(uuid, date, numeric, text)',
    'public.conflict_request_clarification(uuid, text)', 'public.conflict_recommend(uuid, text)',
    'public.conflict_approve(uuid, jsonb, text)', 'public.conflict_disqualify(uuid, text)',
    'public.conflict_verify_divestment(uuid)', 'public.conflict_reply(uuid, text)',
    'public.workspace_access(text)', 'public.override_access_block(uuid, uuid, text)',
    'public.create_api_key()', 'public.revoke_api_key()',
    'public.my_requests()', 'public.request_context(uuid)', 'public.conflict_list(text)', 'public.conflict_detail(uuid)',
    'public.my_engagements()', 'public.engagement_team_links(uuid)', 'public.declaration_view(uuid)', 'public.blocked_members()']
  loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
end $$;

-- The clearance API is called without a signed-in person; the API key is its credential.
revoke all on function public.clearance_check(text, text, text) from public;
grant execute on function public.clearance_check(text, text, text) to anon, authenticated;

revoke all on all functions in schema private from public;
grant execute on all functions in schema private to authenticated;
-- clearance_check runs as its owner, so anon needs no access to the private helpers.
