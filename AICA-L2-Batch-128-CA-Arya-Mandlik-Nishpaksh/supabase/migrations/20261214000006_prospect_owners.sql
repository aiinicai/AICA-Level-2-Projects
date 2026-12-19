-- Nishpaksh — Phase 2 changes after Arya's review (14 Dec 2026)
--
-- 1. Prospects are "brought by" one or more partners (clients.prospect_partners; the creating
--    partner is always one of them). Only they see the prospect's full status and details,
--    edit it, remind and convert it. The Risk Partner (and the Managing Partner, who decides
--    when the Risk Partner is conflicted) still see it, because they decide on partner
--    conflicts (R25). Every other partner sees the name and who brought it, and declares.
-- 2. Row-Level Security policies call auth.uid() and the role helpers once per query
--    instead of once per row ((select …) form), which Supabase's performance advisor flagged.

alter table public.clients add column prospect_partners uuid[] not null default '{}';
update public.clients set prospect_partners = array[created_by]
where status = 'prospect' and created_by is not null;

create or replace function private.is_managing_partner() returns boolean
language sql stable security definer set search_path = '' as $$
  select coalesce((select p.is_managing_partner from public.profiles p
                   where p.id = auth.uid() and p.status = 'active'), false)
$$;

-- The signed-in person brought this prospect (created it or was named as a co-partner).
create or replace function private.is_prospect_owner(p_client uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.clients c
                 where c.id = p_client and (c.created_by = auth.uid() or auth.uid() = any(c.prospect_partners)))
$$;

-- Full status and details: the partners who brought it, the Risk Partner and the Managing Partner.
create or replace function private.can_see_prospect(p_client uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select private.is_prospect_owner(p_client) or private.is_risk_partner() or private.is_managing_partner()
$$;

-- ---------------------------------------------------------------------------
-- Row-Level Security
-- ---------------------------------------------------------------------------
drop policy clients_read on public.clients;
create policy clients_read on public.clients for select to authenticated using (
  status <> 'prospect' or created_by = (select auth.uid()) or (select auth.uid()) = any(prospect_partners)
  or (select private.is_risk_partner()) or (select private.is_managing_partner())
);

drop policy declaration_requests_read on public.declaration_requests;
create policy declaration_requests_read on public.declaration_requests for select to authenticated using (
  user_id = (select auth.uid()) or (select private.is_admin()) or (select private.is_risk_partner())
  or (engagement_id is not null and private.can_see_engagement(engagement_id))
  or (kind in ('annual', 'new_joiner') and private.leads_team_of(user_id))
);
drop policy declarations_read on public.declarations;
create policy declarations_read on public.declarations for select to authenticated using (
  user_id = (select auth.uid()) or (select private.is_admin()) or (select private.is_risk_partner())
  or exists (select 1 from public.declaration_requests r
             where r.id = request_id and r.engagement_id is not null
               and private.can_see_engagement(r.engagement_id))
);

drop policy holdings_read on public.holdings;
create policy holdings_read on public.holdings for select to authenticated using (
  user_id = (select auth.uid()) or (select private.is_admin()) or (select private.is_risk_partner())
);
drop policy holdings_insert_own on public.holdings;
create policy holdings_insert_own on public.holdings for insert to authenticated
  with check (user_id = (select auth.uid()));
drop policy holdings_update_own on public.holdings;
create policy holdings_update_own on public.holdings for update to authenticated
  using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
drop policy holdings_delete_own on public.holdings;
create policy holdings_delete_own on public.holdings for delete to authenticated
  using (user_id = (select auth.uid()));

drop policy holdings_snapshots_read on public.holdings_snapshots;
create policy holdings_snapshots_read on public.holdings_snapshots for select to authenticated using (
  exists (select 1 from public.declarations d
          where d.id = declaration_id
            and (d.user_id = (select auth.uid()) or (select private.is_admin()) or (select private.is_risk_partner())))
);

drop policy conflicts_read on public.conflicts;
create policy conflicts_read on public.conflicts for select to authenticated using (
  user_id = (select auth.uid()) or (select private.is_admin()) or (select private.is_risk_partner())
  or (engagement_id is not null and private.can_see_engagement(engagement_id))
  or exists (select 1 from public.engagements g
             where g.client_id = conflicts.client_id and private.can_see_engagement(g.id)
               and (g.engagement_partner_id = (select auth.uid())))
);

-- ---------------------------------------------------------------------------
-- Prospect list: every partner sees each prospect's name, who brought it and their own
-- declaration; details, counts and the overall status only where can_see is true.
-- ---------------------------------------------------------------------------
drop function public.prospect_overview();
create function public.prospect_overview()
returns table (id uuid, name text, brought_by text, created_at timestamptz, can_see boolean, is_owner boolean,
               my_status text, is_listed boolean, is_pie boolean, proposed_services text[],
               state text, cleared int, pending int, conflicts int, safeguards int)
language sql stable security definer set search_path = '' as $$
  with base as (
    select c.*, private.can_see_prospect(c.id) as see, private.is_prospect_owner(c.id) as own
    from public.clients c
    where c.status = 'prospect' and private.is_partner()
  )
  select b.id, b.name,
         (select string_agg(pr.full_name, ', ' order by pr.id <> b.created_by, pr.full_name) from public.profiles pr
          where pr.id = b.created_by or pr.id = any(b.prospect_partners)),
         b.created_at, b.see, b.own,
         case when exists (select 1 from public.declaration_requests r where r.client_id = b.id and r.user_id = auth.uid()
                           and r.kind = 'prospect' and r.status <> 'cancelled')
              then private.prospect_partner_status(b.id, auth.uid()) end,
         case when b.see then b.is_listed end, case when b.see then b.is_pie end,
         case when b.see then b.proposed_services end,
         case when b.see then private.prospect_state(b.id) end,
         case when b.see then count(*) filter (where s = 'cleared')::int end,
         case when b.see then count(*) filter (where s = 'pending')::int end,
         case when b.see then count(*) filter (where s in ('conflict', 'clarification'))::int end,
         case when b.see then count(*) filter (where s = 'safeguards')::int end
  from base b
  left join lateral (select private.prospect_partner_status(b.id, r.user_id) as s
                     from public.declaration_requests r
                     where b.see and r.client_id = b.id and r.kind = 'prospect' and r.status <> 'cancelled'
                       and r.id = (select r2.id from public.declaration_requests r2
                                   where r2.client_id = b.id and r2.user_id = r.user_id and r2.kind = 'prospect'
                                     and r2.status <> 'cancelled' order by r2.created_at desc limit 1)) x on true
  group by b.id, b.name, b.created_by, b.prospect_partners, b.created_at, b.see, b.own, b.is_listed, b.is_pie, b.proposed_services
  order by b.created_at desc
$$;

-- ---------------------------------------------------------------------------
-- Functions changed for prospect ownership (otherwise as in migration 05)
-- ---------------------------------------------------------------------------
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
  v_owners  uuid[] := coalesce(array(select jsonb_array_elements_text(coalesce(p -> 'prospect_partners', '[]'::jsonb))::uuid), '{}');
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
  -- Only the partners who brought a prospect may change it (Arya, 14 Dec 2026).
  if v_kind = 'prospect' and v_old.id is not null and not private.is_prospect_owner(v_id) then
    raise exception 'Only the partners who brought this prospect can edit it.' using errcode = '42501';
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
    -- "Brought by": the creating partner always, plus any co-partners chosen on the form.
    v_owners := array(select distinct x from unnest(v_owners || coalesce(v_old.created_by, v_me.id)) x);
    if exists (select 1 from unnest(v_owners) x where not exists (
                 select 1 from public.profiles pr where pr.id = x and pr.firm_role = 'partner' and pr.status = 'active')) then
      raise exception 'A prospect can only be brought by active partners.' using errcode = 'P0001';
    end if;
    if array_length(v_svc, 1) is null then
      raise exception 'Choose at least one proposed service for the prospect.' using errcode = 'P0001';
    end if;
  else
    v_status := coalesce(nullif(p ->> 'status', ''), coalesce(v_old.status, 'active'));
    if v_status not in ('active', 'inactive') then v_status := 'active'; end if;
  end if;

  if v_id is null then
    insert into public.clients (name, cin, pan, is_listed, is_pie, status, group_id, group_relation,
                                client_partner_id, proposed_services, prospect_partners, created_by)
    values (v_name, v_cin, v_pan, coalesce((p ->> 'is_listed')::boolean, false), coalesce((p ->> 'is_pie')::boolean, false),
            v_status, v_group, v_rel, coalesce(v_partner, case when v_me.firm_role = 'partner' then v_me.id end),
            case when v_kind = 'prospect' then v_svc end, case when v_kind = 'prospect' then v_owners else '{}' end, v_me.id)
    returning id into v_id;
  else
    update public.clients set name = v_name, cin = v_cin, pan = v_pan,
      is_listed = coalesce((p ->> 'is_listed')::boolean, false), is_pie = coalesce((p ->> 'is_pie')::boolean, false),
      status = v_status, group_id = v_group, group_relation = v_rel, client_partner_id = v_partner,
      proposed_services = case when v_kind = 'prospect' then v_svc else proposed_services end,
      prospect_partners = case when v_kind = 'prospect' then v_owners else prospect_partners end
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
        'A new prospect, ' || v_name || ', has been brought by '
        || (select string_agg(pr.full_name, ', ' order by pr.full_name) from public.profiles pr where pr.id = any(v_owners))
        || '. Please submit your prospect independence declaration in Nishpaksh.');
    end loop;
  end if;

  return v_id;
end $$;

create or replace function public.prospect_tracker(p_client uuid)
returns table (user_id uuid, full_name text, is_managing_partner boolean, is_risk_partner boolean,
               is_eqcr_eligible boolean, is_creator boolean, status text, submitted_at timestamptz, due_on date)
language plpgsql stable security definer set search_path = '' as $$
begin
  if not private.can_see_prospect(p_client) then
    raise exception 'Only the partners who brought this prospect (and the Risk Partner) can see its status.' using errcode = '42501';
  end if;
  return query
    select p.id, p.full_name, p.is_managing_partner, p.is_risk_partner, p.is_eqcr_eligible,
           (p.id = c.created_by or p.id = any(c.prospect_partners)), private.prospect_partner_status(p_client, p.id),
           (select max(d.submitted_at) from public.declarations d where d.request_id = r.id), r.due_on
    from public.clients c
    join lateral (select distinct on (r1.user_id) r1.* from public.declaration_requests r1
                  where r1.client_id = c.id and r1.kind = 'prospect' and r1.status <> 'cancelled'
                  order by r1.user_id, r1.created_at desc) r on true
    join public.profiles p on p.id = r.user_id
    where c.id = p_client
    order by p.is_managing_partner desc, p.is_risk_partner desc, (p.id = c.created_by or p.id = any(c.prospect_partners)) desc, p.full_name;
end $$;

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
    where status = 'active' and (id = v_client.created_by or id = any(v_client.prospect_partners)
          or (is_risk_partner and id <> v_me.id)
          or (is_managing_partner and v_me.is_risk_partner));
    perform private.queue_email(v_notify, 'Prospect not cleared: ' || v_client.name, 'prospect_not_cleared',
      'client', p_client::text,
      v_me.full_name || ' declared a possible conflict on the prospect ' || v_client.name
      || '. The Risk Partner records a decision in Nishpaksh. Pitching is not blocked.');
  end if;

  return jsonb_build_object('declaration_id', v_decl, 'has_conflict', v_conflict);
end $$;

create or replace function public.convert_prospect(p_client uuid) returns int
language plpgsql security definer set search_path = '' as $$
declare
  v_me     public.profiles := private.me();
  v_client public.clients;
  v_state  text;
  v_n      int := 0;
  r        record;
begin
  select * into v_client from public.clients where id = p_client;
  if v_me.firm_role <> 'partner' or not private.is_prospect_owner(p_client) then
    raise exception 'Only the partners who brought this prospect can convert it.' using errcode = '42501';
  end if;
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
  if not private.can_see_prospect(p_client) then
    raise exception 'Only the partners who brought this prospect can send these reminders.' using errcode = '42501';
  end if;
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

revoke all on function public.prospect_overview() from public, anon;
grant execute on function public.prospect_overview() to authenticated;
revoke all on function private.is_managing_partner(), private.is_prospect_owner(uuid), private.can_see_prospect(uuid) from public;
grant execute on function private.is_managing_partner(), private.is_prospect_owner(uuid), private.can_see_prospect(uuid) to authenticated;
