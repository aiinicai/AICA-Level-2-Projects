-- Nishpaksh — demo stories for Phase 2 (DESIGN_BRIEF.md §6)
--
-- Run once, after the main seed, in the Supabase SQL editor (build-seed.ts also appends
-- it to a fresh seed). It adds the independence situations the designs tell:
--   * Aditya Sathe holds Ather Energy shares → open conflict on Ather Energy Ltd (ENG-0142),
--     so the team picker greys him out for Ather (R17).
--   * Kavya Iyer answered Yes on Indrayani Components → clarification requested (ENG-0151).
--   * Prospect Mula Mutha Renewables Ltd: every partner was asked to declare (R24); three are
--     cleared and CA Rohit Bapat declared a family relationship (conflict → "Not cleared", R25).
-- It refuses to run twice.

do $$
declare
  v_aditya uuid := (select id from public.profiles where email = 'aditya.sathe@sahyadriledger.example');
  v_kavya  uuid := (select id from public.profiles where email = 'kavya.iyer@sahyadriledger.example');
  v_meera  uuid := (select id from public.profiles where email = 'meera.kulkarni@sahyadriledger.example');
  v_anjali uuid := (select id from public.profiles where email = 'anjali.gokhale@sahyadriledger.example');
  v_ather  uuid := (select id from public.clients where name = 'Ather Energy Ltd');
  v_comp   uuid := (select id from public.clients where name = 'Indrayani Components Pvt Ltd');
  v_mula   uuid := (select id from public.clients where name = 'Mula Mutha Renewables Ltd');
  v_fy     text := private.current_fy();
  v_conf   uuid;
  v_pver   uuid;
  v_eq31   uuid;
  v_req    uuid;
  v_decl   uuid;
  r        record;
begin
  if exists (select 1 from public.conflicts) or exists (select 1 from public.declaration_requests where kind = 'prospect') then
    raise exception 'Demo stories are already loaded (conflicts or prospect requests exist).';
  end if;

  -- Aditya: holding in Ather Energy → open conflict on ENG-0142. The story backdates the
  -- conflict nine days, so the matching engine (migration 07) is paused for this one insert;
  -- otherwise a fresh database would get a second, same-day conflict for the same holding.
  if exists (select 1 from pg_trigger where tgname = 'holdings_rules' and tgrelid = 'public.holdings'::regclass) then
    alter table public.holdings disable trigger holdings_rules;
  end if;
  insert into public.holdings (user_id, holder, isin, company_name, quantity, as_of, source)
  values (v_aditya, 'self', 'INE0LEZ01016', 'Ather Energy Limited', 40, current_date - 9, 'manual');
  if exists (select 1 from pg_trigger where tgname = 'holdings_rules' and tgrelid = 'public.holdings'::regclass) then
    alter table public.holdings enable trigger holdings_rules;
  end if;
  insert into public.conflicts (user_id, client_id, engagement_id, source, isin, status, opened_on)
  values (v_aditya, v_ather, (select id from public.engagements where code = 'ENG-0142'), 'holding', 'INE0LEZ01016',
          'pending_review', now() - interval '9 days')
  returning id into v_conf;
  insert into public.conflict_events (conflict_id, action, notes, at)
  values (v_conf, 'opened', 'Holding of 40 shares of Ather Energy Limited (INE0LEZ01016) matches the client''s ISIN.',
          now() - interval '9 days');

  -- Kavya: answer on Indrayani Components → clarification requested on ENG-0151
  select q.id into v_eq31 from public.questions q
  join public.questionnaire_versions v on v.id = q.version_id join public.questionnaires qn on qn.id = v.questionnaire_id
  where qn.kind = 'engagement' and v.status = 'published' and q.code = '3.1';
  insert into public.conflicts (user_id, client_id, engagement_id, source, question_id, status, opened_on)
  values (v_kavya, v_comp, (select id from public.engagements where code = 'ENG-0151'), 'answer', v_eq31,
          'clarification_requested', now() - interval '9 days')
  returning id into v_conf;
  insert into public.conflict_events (conflict_id, action, by_user, notes, at) values
    (v_conf, 'opened', v_kavya, 'Answered Yes to 3.1 (family member employed in the group).', now() - interval '9 days'),
    (v_conf, 'clarification_requested', (select id from public.profiles where email = 'vikram.deshpande@sahyadriledger.example'),
     'Which entity and what position does your relative hold?', now() - interval '7 days');

  -- Mula Mutha Renewables: prospect requests to every active partner (R24)
  select v.id into v_pver from public.questionnaire_versions v join public.questionnaires qn on qn.id = v.questionnaire_id
  where qn.kind = 'prospect' and v.status = 'published';
  for r in select id, full_name, email from public.profiles where firm_role = 'partner' and status = 'active' order by full_name loop
    insert into public.declaration_requests (kind, user_id, client_id, fy, due_on, created_by, created_at)
    values ('prospect', r.id, v_mula, v_fy, current_date + 1, v_anjali, now() - interval '6 days')
    returning id into v_req;
    insert into public.declarations (request_id, user_id, version_id, submitted_at, has_conflict, sha256)
    values (v_req, r.id, v_pver, now() - interval '5 days', r.email = 'rohit.bapat@sahyadriledger.example',
            encode(extensions.digest(convert_to(v_req::text || r.id::text || 'demo-prospect', 'UTF8'), 'sha256'), 'hex'))
    returning id into v_decl;
    insert into public.declaration_answers (declaration_id, question_id, question_text_snapshot, answer)
    select v_decl, q.id, q.text,
      case when q.type in ('undertaking', 'affirmation') then 'true'::jsonb
           when q.code = '1.2' and r.email = 'rohit.bapat@sahyadriledger.example' then '"yes"'::jsonb
           when q.code = '1.2.a' then '"My brother-in-law is Chief Financial Officer of Mula Mutha Renewables Ltd."'::jsonb
           else '"no"'::jsonb end
    from public.questions q
    where q.version_id = v_pver
      and (q.type in ('yes_no_na', 'undertaking', 'affirmation')
           or (q.code = '1.2.a' and r.email = 'rohit.bapat@sahyadriledger.example'));
    update public.declaration_requests set status = 'submitted' where id = v_req;

    if r.email = 'rohit.bapat@sahyadriledger.example' then
      insert into public.conflicts (user_id, client_id, declaration_id, source, question_id, status, opened_on)
      values (r.id, v_mula, v_decl, 'answer',
              (select id from public.questions where version_id = v_pver and code = '1.2'), 'pending_review', now() - interval '5 days')
      returning id into v_conf;
      insert into public.conflict_events (conflict_id, action, by_user, notes, at)
      values (v_conf, 'opened', r.id, 'Answered Yes to 1.2 (family relationship) on the prospect declaration.', now() - interval '5 days');
    end if;
  end loop;
end $$;
