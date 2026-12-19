-- Nishpaksh — demo stories for Phase 3 (DESIGN_BRIEF.md §6)
--
-- Run once, after migration 07 and demo_stories.sql, in the Supabase SQL editor (build-seed.ts
-- also appends it to a fresh seed). It fills in the declarations the designs show:
--   * Annual campaign for the current FY, due 30 April: 10 of 12 people submitted. Still pending:
--     Rahul Mehendale (overdue; it holds up ENG-0160) and Sneha Pawar, who joined this week
--     (new-joiner declaration, due in 5 days).
--   * Aditya Sathe also holds Infosys, HDFC Bank (spouse) and Asian Paints, none of them clients.
--   * Engagement declarations for every member of the six engagements:
--       ENG-0142  all submitted; Aditya's clearance needs a re-check after he bought Ather shares,
--                 and his open conflict blocks him (Audit Workspace "blocked").
--       ENG-0143  all submitted and cleared.
--       ENG-0150  only the Engagement Partner, the Manager and the EQCR have declared; Aditya is overdue.
--       ENG-0151  all submitted; Kavya's declaration carries the clarification the reviewer asked for.
--       ENG-0160  all submitted except Rahul (his annual declaration is overdue).
--       ENG-0161  the Engagement Partner has declared (the team is only CA Meera Kulkarni).
-- No emails are written. It refuses to run twice.

create or replace function pg_temp.demo_answers(p_kind text, p_extra jsonb default '{}'::jsonb) returns jsonb
language sql stable as $$
  select coalesce(jsonb_object_agg(q.code,
           case when q.type in ('undertaking', 'affirmation') then 'true'::jsonb
                when q.type = 'date' then to_jsonb(to_char(make_date(substr(private.current_fy(), 4, 4)::int, 3, 31), 'YYYY-MM-DD'))
                else '"no"'::jsonb end), '{}'::jsonb) || p_extra
  from public.questions q
  where q.version_id = private.published_version(p_kind) and q.parent_question_id is null
    and q.type in ('yes_no_na', 'date', 'undertaking', 'affirmation')
$$;

-- Submits one request as if its owner had done it at p_when (answers, holdings snapshot, hash).
create or replace function pg_temp.demo_submit(p_req uuid, p_when timestamptz, p_extra jsonb default '{}'::jsonb,
  p_conflict boolean default false) returns uuid
language plpgsql as $$
declare
  v_req  public.declaration_requests;
  v_ver  uuid;
  v_ans  jsonb;
  v_snap jsonb;
  v_decl uuid;
begin
  select * into v_req from public.declaration_requests where id = p_req;
  v_ver := private.published_version(v_req.kind);
  v_ans := pg_temp.demo_answers(v_req.kind, p_extra);
  select coalesce(jsonb_agg(jsonb_build_object('holder', h.holder, 'isin', h.isin, 'company_name', h.company_name,
                                               'quantity', h.quantity, 'as_of', h.as_of) order by h.company_name), '[]'::jsonb)
    into v_snap
  from public.holdings h where h.user_id = v_req.user_id and h.status = 'held' and h.as_of <= p_when::date;

  insert into public.declarations (request_id, user_id, version_id, submitted_at, has_conflict, sha256)
  values (v_req.id, v_req.user_id, v_ver, p_when, p_conflict,
          encode(extensions.digest(convert_to(jsonb_build_object('request_id', v_req.id, 'kind', v_req.kind, 'fy', v_req.fy,
            'user_id', v_req.user_id, 'version_id', v_ver, 'answers', v_ans, 'holdings', v_snap, 'submitted_at', p_when)::text,
            'UTF8'), 'sha256'), 'hex'))
  returning id into v_decl;
  insert into public.declaration_answers (declaration_id, question_id, question_text_snapshot, answer)
  select v_decl, q.id, q.text, v_ans -> q.code from public.questions q where q.version_id = v_ver and v_ans ? q.code;
  insert into public.holdings_snapshots (declaration_id, holdings) values (v_decl, v_snap);
  update public.declaration_requests set status = 'submitted' where id = v_req.id;
  return v_decl;
end $$;

do $$
declare
  v_fy      text := private.current_fy();
  v_due     date := make_date(substr(private.current_fy(), 4, 4)::int, 4, 30);
  v_launch  timestamptz := make_date(substr(private.current_fy(), 4, 4)::int, 4, 1)::timestamptz + interval '10 hours';
  v_admin   uuid := (select id from public.profiles where email = 'neha.joshi@sahyadriledger.example');
  v_aditya  uuid := (select id from public.profiles where email = 'aditya.sathe@sahyadriledger.example');
  v_kavya   uuid := (select id from public.profiles where email = 'kavya.iyer@sahyadriledger.example');
  v_pending text[] := array['rahul.mehendale'];
  v_req     uuid;
  v_decl    uuid;
  v_eng     record;
  r         record;
  i         int := 0;
begin
  if exists (select 1 from public.declaration_requests where kind in ('annual', 'new_joiner', 'engagement')) then
    raise exception 'Phase 3 demo stories are already loaded (annual or engagement requests exist).';
  end if;
  if not exists (select 1 from public.conflicts) then
    raise exception 'Load demo_stories.sql (Phase 2) first.';
  end if;

  -- Aditya's other holdings, held since before the annual declaration (none of them is a client).
  insert into public.holdings (user_id, holder, isin, company_name, quantity, as_of, source)
  select v_aditya, x.holder, x.isin, m.company_name, x.qty, v_launch::date - 1, 'manual'
  from (values ('INE009A01021', 'self', 25), ('INE040A01034', 'spouse', 60), ('INE021A01026', 'self', 15))
       as x(isin, holder, qty)
  join public.isin_master m on m.isin = x.isin;

  -- Annual campaign (R27) and the new joiner.
  for r in select p.id, p.email, p.joined_on from public.profiles p where p.status = 'active' order by p.full_name loop
    if r.joined_on > current_date - 30 then
      insert into public.declaration_requests (kind, user_id, fy, due_on, created_by, created_at)
      values ('new_joiner', r.id, v_fy, r.joined_on + 8, v_admin, r.joined_on::timestamptz + interval '11 hours');
      continue;
    end if;
    insert into public.declaration_requests (kind, user_id, fy, due_on, created_by, created_at)
    values ('annual', r.id, v_fy, v_due, v_admin, v_launch)
    returning id into v_req;
    if split_part(r.email, '@', 1) = any(v_pending) then
      update public.declaration_requests set last_reminded_on = current_date - 3, escalation_level = 1 where id = v_req;
    else
      i := i + 1;
      perform pg_temp.demo_submit(v_req, v_launch + (i % 27) * interval '1 day' + (i % 7) * interval '1 hour');
    end if;
  end loop;

  -- Engagement declarations (R2): one request per member, issued when the engagement was set up.
  for v_eng in select g.id, g.code, g.client_id from public.engagements g
               where g.code in ('ENG-0142', 'ENG-0143', 'ENG-0150', 'ENG-0151', 'ENG-0160', 'ENG-0161') loop
    for r in select m.user_id, p.email, m.engagement_role from public.engagement_members m
             join public.profiles p on p.id = m.user_id
             where m.engagement_id = v_eng.id and m.removed_on is null loop
      insert into public.declaration_requests (kind, user_id, engagement_id, fy, due_on, created_by, created_at)
      values ('engagement', r.user_id, v_eng.id, v_fy,
              case when v_eng.code = 'ENG-0150' and r.user_id = v_aditya then current_date - 2
                   when v_eng.code in ('ENG-0150', 'ENG-0160') then current_date + 3
                   else current_date - 13 end,
              (select engagement_partner_id from public.engagements where id = v_eng.id),
              case when v_eng.code in ('ENG-0150', 'ENG-0160') then now() - interval '4 days' else now() - interval '20 days' end)
      returning id into v_req;

      continue when v_eng.code = 'ENG-0150' and r.engagement_role not in ('engagement_partner', 'manager', 'eqcr');
      continue when v_eng.code = 'ENG-0160' and r.email = 'rahul.mehendale@sahyadriledger.example';

      if v_eng.code = 'ENG-0151' and r.user_id = v_kavya then
        v_decl := pg_temp.demo_submit(v_req, now() - interval '10 days',
          '{"3.1": "yes", "3.1.a": "My cousin works in the Indrayani group."}'::jsonb, true);
        update public.conflicts set declaration_id = v_decl, opened_on = now() - interval '10 days'
        where user_id = v_kavya and client_id = v_eng.client_id and status = 'clarification_requested';
      else
        perform pg_temp.demo_submit(v_req, case when v_eng.code in ('ENG-0150', 'ENG-0160')
                                                then now() - interval '2 days' else now() - interval '15 days' end);
      end if;
    end loop;
  end loop;

  -- R8: Aditya bought Ather shares after clearing ENG-0142, so that clearance must be re-confirmed.
  update public.declaration_requests d set recheck_since = h.as_of + time '18:30', recheck_reason = 'Holdings changed'
  from public.holdings h, public.engagements g
  where h.user_id = v_aditya and h.isin = 'INE0LEZ01016' and g.code = 'ENG-0142'
    and d.user_id = v_aditya and d.engagement_id = g.id and d.kind = 'engagement';
  update public.conflicts k set engagement_id = g.id from public.engagements g
  where g.code = 'ENG-0142' and k.user_id = v_aditya and k.isin = 'INE0LEZ01016' and k.engagement_id is null;
end $$;
