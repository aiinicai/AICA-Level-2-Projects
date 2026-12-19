-- Nishpaksh — Phase 5: dashboards, reports, certificates, questionnaire admin, audit log viewer
--
--   1. Certificates (R33): a certificate number on every declaration, its current status,
--      the data the PDF prints, and the public "Verify certificate" lookup.
--   2. Questionnaire builder and Risk Partner approval (R31): drafts copied from the published
--      version, saved, submitted, approved (publish + optional re-declaration) or sent back.
--   3. Audit log: every entry is chained to the one before it (SHA-256), with a check.
--   4. Reports: what each register contains, who may see it, and a log of every export.
--   5. Dashboards: reminders from the dashboard for partners and managers on their own teams.
--
-- Nothing here drops or rewrites existing data. Existing declarations get a certificate
-- number (the only column a submitted declaration may receive, like its PDF path).

-- ===========================================================================
-- 1. Certificates (R33)
-- ===========================================================================

alter table public.declarations add column if not exists certificate_id text;
create unique index if not exists declarations_certificate_id_key on public.declarations (certificate_id);

create sequence if not exists public.certificate_seq start 401;

-- 'FY 2026-27' -> '2627'
create or replace function private.fy_short(p_fy text) returns text
language sql immutable set search_path = '' as $$
  select substr(p_fy, 6, 2) || substr(p_fy, 9, 2)
$$;

-- The next certificate number for a declaration on this request:
--   annual CERT-2627-A-0412 · new joiner -N- · update -C- · prospect -P- (firm-wide serial)
--   engagement CERT-2627-E-0142-05 (engagement number, then the n-th declaration filed on it)
create or replace function private.next_certificate_id(p_request uuid) returns text
language plpgsql security definer set search_path = '' as $$
declare r public.declaration_requests; v_code text; n int;
begin
  select * into r from public.declaration_requests where id = p_request;
  if r.kind = 'engagement' then
    perform pg_advisory_xact_lock(hashtext('certificate:' || r.engagement_id::text));
    select substr(code, 5) into v_code from public.engagements where id = r.engagement_id;
    select count(*) + 1 into n from public.declarations d join public.declaration_requests q on q.id = d.request_id
    where q.engagement_id = r.engagement_id and d.certificate_id is not null;
    return 'CERT-' || private.fy_short(r.fy) || '-E-' || v_code || '-' || lpad(n::text, 2, '0');
  end if;
  return 'CERT-' || private.fy_short(r.fy) || '-'
    || case r.kind when 'annual' then 'A' when 'new_joiner' then 'N' when 'change' then 'C' else 'P' end
    || '-' || lpad(nextval('public.certificate_seq')::text, 4, '0');
end $$;

create or replace function private.set_certificate_id() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if new.certificate_id is null then new.certificate_id := private.next_certificate_id(new.request_id); end if;
  return new;
end $$;
drop trigger if exists declarations_certificate_id on public.declarations;
create trigger declarations_certificate_id before insert on public.declarations
  for each row execute function private.set_certificate_id();

-- A submitted declaration stays immutable. It may receive, once each, its PDF path and its
-- certificate number; nothing else ever changes.
create or replace function private.declaration_immutable() returns trigger
language plpgsql set search_path = '' as $$
begin
  if tg_op = 'DELETE' then
    raise exception 'Declarations cannot be deleted' using errcode = '42501';
  end if;
  if (to_jsonb(new) - 'pdf_path' - 'certificate_id') = (to_jsonb(old) - 'pdf_path' - 'certificate_id')
     and (old.pdf_path is null or new.pdf_path is not distinct from old.pdf_path)
     and (old.certificate_id is null or new.certificate_id is not distinct from old.certificate_id)
     and (new.pdf_path is distinct from old.pdf_path or new.certificate_id is distinct from old.certificate_id) then
    return new;
  end if;
  raise exception 'A submitted declaration cannot be changed; submit an updated declaration instead'
    using errcode = '42501';
end $$;

-- Number the declarations filed before Phase 5, oldest first.
do $$
declare d record;
begin
  for d in select id, request_id from public.declarations where certificate_id is null order by submitted_at, id loop
    update public.declarations set certificate_id = private.next_certificate_id(d.request_id) where id = d.id;
  end loop;
end $$;

-- A person's independence status for a set of conflicts (worst first), or null if none is open.
create or replace function private.worst_conflict(p_statuses text[]) returns text
language sql immutable set search_path = '' as $$
  select case
    when 'disqualified' = any(p_statuses) then 'disqualified'
    when 'pending_review' = any(p_statuses) then 'conflict'
    when 'clarification_requested' = any(p_statuses) then 'clarification'
    when 'recheck_required' = any(p_statuses) then 'recheck'
    when 'approved_with_safeguards' = any(p_statuses) then 'safeguards' end
$$;

-- What a certificate stands for today:
--   superseded (a later declaration replaced it) · previous_year · cancelled · left_team
--   or the independence status: cleared · safeguards · conflict · clarification · recheck · disqualified
create or replace function private.certificate_status(p_declaration uuid) returns text
language plpgsql stable security definer set search_path = '' as $$
declare d public.declarations; r public.declaration_requests; v text; v_client uuid;
begin
  select * into d from public.declarations where id = p_declaration;
  select * into r from public.declaration_requests where id = d.request_id;
  if exists (select 1 from public.declarations d2 where d2.request_id = d.request_id
             and (d2.submitted_at, d2.id) > (d.submitted_at, d.id)) then
    return 'superseded';
  end if;
  if r.status = 'cancelled' then return 'cancelled'; end if;

  if r.kind = 'engagement' then
    if exists (select 1 from public.declaration_requests r2 where r2.user_id = r.user_id and r2.kind = 'engagement'
               and r2.engagement_id = r.engagement_id and r2.status <> 'cancelled' and r2.created_at > r.created_at) then
      return 'superseded';
    end if;
    if not exists (select 1 from public.engagement_members m where m.engagement_id = r.engagement_id
                   and m.user_id = r.user_id and m.removed_on is null) then
      return 'left_team';
    end if;
    v := private.member_status(r.user_id, r.engagement_id);
    return case when v in ('pending', 'overdue', 'not_requested') then 'cleared' else v end;
  end if;

  if r.kind = 'prospect' then
    select private.worst_conflict(array_agg(k.status)) into v from public.conflicts k
    where k.user_id = r.user_id and k.client_id = r.client_id and k.status not in ('resolved_divested');
    return coalesce(v, 'cleared');
  end if;

  -- Annual, new joiner, update.
  if r.fy <> private.current_fy() then return 'previous_year'; end if;
  select private.worst_conflict(array_agg(k.status)) into v from public.conflicts k
  where k.user_id = r.user_id and k.status <> 'resolved_divested';
  if v is null and r.recheck_since is not null then v := 'recheck'; end if;
  return coalesce(v, 'cleared');
end $$;

-- Everything the certificate PDF prints (S09). Who may open it follows declaration_view.
create or replace function public.certificate_view(p_declaration uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare
  v   jsonb := public.declaration_view(p_declaration);  -- raises if the caller may not see it
  d   public.declarations;
  r   public.declaration_requests;
  g   public.engagements;
  p   public.profiles;
  k   jsonb;
begin
  select * into d from public.declarations where id = p_declaration;
  select * into r from public.declaration_requests where id = d.request_id;
  select * into g from public.engagements where id = r.engagement_id;
  select * into p from public.profiles where id = d.user_id;

  select coalesce(jsonb_agg(jsonb_build_object(
      'client', c.name, 'source', k2.source, 'status', k2.status, 'opened_on', k2.opened_on, 'closed_on', k2.closed_on,
      'isin', k2.isin,
      'decision', e.action, 'decided_by', private.name_of(e.by_user), 'decided_at', e.at,
      'safeguards', e.safeguards, 'notes', e.notes) order by k2.opened_on), '[]'::jsonb)
    into k
  from public.conflicts k2
  join public.clients c on c.id = k2.client_id
  left join lateral (select * from public.conflict_events ev where ev.conflict_id = k2.id
                     and ev.action in ('safeguard_approved', 'disqualified', 'divested') order by ev.at desc limit 1) e on true
  where k2.user_id = d.user_id
    and (k2.declaration_id in (select x.id from public.declarations x where x.request_id = d.request_id)
         or (r.kind = 'engagement' and k2.client_id in (select private.group_client_ids(g.client_id)) and k2.opened_on <= now())
         or (r.kind = 'prospect' and k2.client_id = r.client_id));

  return v || jsonb_build_object(
    'certificate_id', d.certificate_id,
    'person_detail', jsonb_build_object('name', p.full_name, 'designation', p.designation, 'office', p.office, 'email', p.email),
    'engagement_role', (select m.engagement_role from public.engagement_members m where m.engagement_id = g.id and m.user_id = d.user_id
                        order by m.removed_on nulls first, m.added_on desc limit 1),
    'engagement_detail', case when g.id is null then null else jsonb_build_object(
        'code', g.code, 'title', g.title, 'period', g.period,
        'type', (select t.name from public.engagement_types t where t.id = g.type_id),
        'client', (select c.name from public.clients c where c.id = g.client_id),
        'engagement_partner', private.name_of(g.engagement_partner_id)) end,
    'status_then', case when d.has_conflict then 'conflict' else 'cleared' end,
    'status_now', private.certificate_status(d.id),
    'conflicts', k);
end $$;

-- The signed-in person's declarations, latest first, each with its certificate and status (S09).
create or replace function public.my_certificates()
returns table (declaration_id uuid, certificate_id text, sha256 text, submitted_at timestamptz, kind text, fy text,
               engagement_code text, engagement_title text, client_name text, version_no smallint, status text)
language sql stable security definer set search_path = '' as $$
  select d.id, d.certificate_id, d.sha256, d.submitted_at, r.kind, r.fy, g.code, g.title,
         coalesce(cg.name, cp.name), v.version_no, private.certificate_status(d.id)
  from public.declarations d
  join public.declaration_requests r on r.id = d.request_id
  join public.questionnaire_versions v on v.id = d.version_id
  left join public.engagements g on g.id = r.engagement_id
  left join public.clients cg on cg.id = g.client_id
  left join public.clients cp on cp.id = r.client_id and r.kind = 'prospect'
  where d.user_id = auth.uid()
  order by d.submitted_at desc
$$;

-- Public certificate check (S10, no sign-in): by certificate number or SHA-256 fingerprint.
-- Shows only what is printed on the certificate's first lines, never the answers.
create or replace function public.verify_certificate(p_query text) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare q text := btrim(coalesce(p_query, '')); d public.declarations; r public.declaration_requests; v_label text;
begin
  if q = '' then return jsonb_build_object('found', false); end if;
  select * into d from public.declarations
  where certificate_id = upper(q) or sha256 = lower(q) limit 1;
  if d.id is null then return jsonb_build_object('found', false); end if;
  select * into r from public.declaration_requests where id = d.request_id;
  v_label := case r.kind
    when 'annual' then 'Annual declaration ' || r.fy
    when 'new_joiner' then 'New joiner declaration ' || r.fy
    when 'change' then 'Declaration update ' || r.fy
    when 'prospect' then 'Prospect declaration · ' || coalesce((select name from public.clients where id = r.client_id), '')
    else 'Engagement declaration · ' || coalesce((select g.code || ' ' || c.name from public.engagements g
                                                  join public.clients c on c.id = g.client_id where g.id = r.engagement_id), '') end;
  return jsonb_build_object(
    'found', true,
    'certificate_id', d.certificate_id,
    'declaration', v_label,
    'issued_to', private.name_of(d.user_id),
    'firm', coalesce((select value ->> 'name' from public.settings where key = 'firm'), 'Sahyadri Ledger & Co.'),
    'filed_at', d.submitted_at,
    'sha256', d.sha256,
    'status_then', case when d.has_conflict then 'conflict' else 'cleared' end,
    'status_now', private.certificate_status(d.id));
end $$;

-- ===========================================================================
-- 2. Questionnaire builder and approval (R31)
-- ===========================================================================

alter table public.questionnaire_versions
  add column if not exists submitted_at timestamptz,
  add column if not exists submitted_by uuid references public.profiles (id),
  add column if not exists reviewed_at  timestamptz,
  add column if not exists reviewed_by  uuid references public.profiles (id),
  add column if not exists review_note  text;

-- Which question of the previous version a draft question was copied from (for the v2 → v3 comparison).
alter table public.questions add column if not exists copied_from uuid references public.questions (id);

-- A version's questions are fixed once it leaves draft: declarations stay linked to exactly
-- what was asked (R31). (The seed's one-time parent link is still allowed.)
create or replace function private.questions_fixed_after_draft() returns trigger
language plpgsql security definer set search_path = '' as $$
declare v_status text;
begin
  select status into v_status from public.questionnaire_versions where id = old.version_id;
  if v_status is null or v_status = 'draft' then
    return case when tg_op = 'DELETE' then old else new end;
  end if;
  if tg_op = 'UPDATE' and old.parent_question_id is null and new.parent_question_id is not null
     and (to_jsonb(new) - 'parent_question_id') = (to_jsonb(old) - 'parent_question_id') then
    return new;
  end if;
  raise exception 'Questions of a submitted or published version cannot be changed. Start a new draft instead.'
    using errcode = '42501';
end $$;
drop trigger if exists questions_fixed_after_draft on public.questions;
create trigger questions_fixed_after_draft before update or delete on public.questions
  for each row execute function private.questions_fixed_after_draft();

create or replace function private.can_draft_questionnaire() returns boolean
language sql stable security definer set search_path = '' as $$
  select private.is_admin() or private.is_risk_partner()
$$;

-- Questionnaires with their versions (S23 list).
create or replace function public.questionnaire_overview() returns jsonb
language sql stable security definer set search_path = '' as $$
  select coalesce(jsonb_agg(jsonb_build_object(
    'id', q.id, 'kind', q.kind, 'title', q.title,
    'versions', (select coalesce(jsonb_agg(jsonb_build_object(
        'id', v.id, 'version_no', v.version_no, 'status', v.status, 'published_on', v.published_on,
        'created_at', v.created_at, 'submitted_at', v.submitted_at,
        'questions', (select count(*) from public.questions x where x.version_id = v.id and x.parent_question_id is null
                      and x.type not in ('undertaking', 'affirmation')),
        'sections', (select count(distinct x.section_no) from public.questions x where x.version_id = v.id))
      order by v.version_no desc), '[]'::jsonb) from public.questionnaire_versions v where v.questionnaire_id = q.id),
    'last_change', (select max(greatest(v.created_at, coalesce(v.published_on, v.created_at), coalesce(v.submitted_at, v.created_at),
                                        coalesce(v.reviewed_at, v.created_at)))
                    from public.questionnaire_versions v where v.questionnaire_id = q.id))
    order by case q.kind when 'annual' then 1 when 'engagement' then 2 else 3 end), '[]'::jsonb)
  from public.questionnaires q
  where private.can_draft_questionnaire()
$$;

-- Start (or reopen) the draft of the next version: a copy of the published version.
create or replace function public.start_questionnaire_draft(p_kind text) returns uuid
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v_q uuid; v_src uuid; v_id uuid; v_no smallint;
begin
  if not private.can_draft_questionnaire() then
    raise exception 'Only the Admin or the Risk Partner can draft questionnaire changes.' using errcode = '42501';
  end if;
  select id into v_q from public.questionnaires where kind = p_kind;
  if v_q is null then raise exception 'Unknown questionnaire.' using errcode = 'P0001'; end if;
  select id into v_id from public.questionnaire_versions where questionnaire_id = v_q and status in ('draft', 'pending_approval')
  order by version_no desc limit 1;
  if v_id is not null then return v_id; end if;

  select id into v_src from public.questionnaire_versions where questionnaire_id = v_q and status = 'published';
  select coalesce(max(version_no), 0) + 1 into v_no from public.questionnaire_versions where questionnaire_id = v_q;
  insert into public.questionnaire_versions (questionnaire_id, version_no, status, drafted_by)
  values (v_q, v_no, 'draft', v_me.id) returning id into v_id;

  insert into public.questions (version_id, section_no, section_title, order_no, code, text, help_text, type, options,
    is_required, trigger_answer, show_if_answer, code_of_ethics_ref, ref_verified, is_locked, copied_from)
  select v_id, s.section_no, s.section_title, s.order_no, s.code, s.text, s.help_text, s.type, s.options,
         s.is_required, s.trigger_answer, s.show_if_answer, s.code_of_ethics_ref, s.ref_verified, s.is_locked, s.id
  from public.questions s where s.version_id = v_src;
  update public.questions c set parent_question_id = np.id
  from public.questions sc join public.questions np on np.version_id = v_id and np.copied_from = sc.parent_question_id
  where c.version_id = v_id and c.copied_from = sc.id and sc.parent_question_id is not null;
  return v_id;
end $$;

-- Save a draft. p_sections: [{title, questions: [{copied_from?, text, help_text?, type, options?,
--   is_required?, trigger_answer?, ref?, children: [{… same, show_if_answer}]}]}]
-- Codes and order are numbered here ("3.1", follow-up "3.1.a"); the locked undertaking and
-- affirmation are kept unchanged as the last section.
create or replace function public.save_questionnaire_draft(p_version uuid, p_sections jsonb, p_requires boolean, p_note text)
returns void
language plpgsql security definer set search_path = '' as $$
declare
  v       public.questionnaire_versions;
  v_kind  text;
  v_start int;
  sec     jsonb;
  q       jsonb;
  ch      jsonb;
  s_no    int;
  q_no    int;
  c_no    int;
  ord     int := 0;
  v_pid   uuid;
  v_types text[] := array['yes_no_na', 'short_text', 'long_text', 'date', 'dropdown', 'holdings_table', 'file_upload'];
begin
  if not private.can_draft_questionnaire() then
    raise exception 'Only the Admin or the Risk Partner can draft questionnaire changes.' using errcode = '42501';
  end if;
  select * into v from public.questionnaire_versions where id = p_version for update;
  if v.id is null or v.status <> 'draft' then
    raise exception 'Only a draft can be edited. This version is %.', replace(coalesce(v.status, 'missing'), '_', ' ') using errcode = 'P0001';
  end if;
  select kind into v_kind from public.questionnaires where id = v.questionnaire_id;
  if jsonb_typeof(p_sections) <> 'array' or jsonb_array_length(p_sections) = 0 then
    raise exception 'A questionnaire needs at least one section with a question.' using errcode = 'P0001';
  end if;

  -- The annual questionnaire keeps section 1 for personal details, which the screen fills in.
  v_start := case when v_kind = 'annual' then 2 else 1 end;

  delete from public.questions where version_id = p_version and not is_locked;

  s_no := v_start - 1;
  for sec in select * from jsonb_array_elements(p_sections) loop
    if char_length(btrim(coalesce(sec ->> 'title', ''))) = 0 then
      raise exception 'Every section needs a title.' using errcode = 'P0001';
    end if;
    if jsonb_array_length(coalesce(sec -> 'questions', '[]')) = 0 then continue; end if;
    s_no := s_no + 1; q_no := 0;
    for q in select * from jsonb_array_elements(sec -> 'questions') loop
      q_no := q_no + 1; ord := ord + 1;
      perform private.check_draft_question(q, v_types, s_no || '.' || q_no, null);
      insert into public.questions (version_id, section_no, section_title, order_no, code, text, help_text, type, options,
        is_required, trigger_answer, code_of_ethics_ref, ref_verified, copied_from)
      values (p_version, s_no, btrim(sec ->> 'title'), ord, s_no || '.' || q_no, btrim(q ->> 'text'),
        nullif(btrim(coalesce(q ->> 'help_text', '')), ''), q ->> 'type',
        case when q ->> 'type' = 'dropdown' then q -> 'options' end,
        coalesce((q ->> 'is_required')::boolean, true), nullif(q ->> 'trigger_answer', ''),
        nullif(btrim(coalesce(q ->> 'ref', '')), ''),
        coalesce((select x.ref_verified from public.questions x where x.id = nullif(q ->> 'copied_from', '')::uuid
                  and x.code_of_ethics_ref is not distinct from nullif(btrim(coalesce(q ->> 'ref', '')), '')), false),
        (select x.id from public.questions x where x.id = nullif(q ->> 'copied_from', '')::uuid))
      returning id into v_pid;
      c_no := 0;
      for ch in select * from jsonb_array_elements(coalesce(q -> 'children', '[]')) loop
        c_no := c_no + 1; ord := ord + 1;
        perform private.check_draft_question(ch, v_types, s_no || '.' || q_no || '.' || chr(96 + c_no), q);
        insert into public.questions (version_id, section_no, section_title, order_no, code, text, help_text, type, options,
          is_required, trigger_answer, parent_question_id, show_if_answer, code_of_ethics_ref, ref_verified, copied_from)
        values (p_version, s_no, btrim(sec ->> 'title'), ord, s_no || '.' || q_no || '.' || chr(96 + c_no), btrim(ch ->> 'text'),
          nullif(btrim(coalesce(ch ->> 'help_text', '')), ''), ch ->> 'type',
          case when ch ->> 'type' = 'dropdown' then ch -> 'options' end,
          coalesce((ch ->> 'is_required')::boolean, true), nullif(ch ->> 'trigger_answer', ''), v_pid, ch ->> 'show_if_answer',
          nullif(btrim(coalesce(ch ->> 'ref', '')), ''), false,
          (select x.id from public.questions x where x.id = nullif(ch ->> 'copied_from', '')::uuid));
      end loop;
    end loop;
  end loop;
  if ord = 0 then raise exception 'A questionnaire needs at least one question.' using errcode = 'P0001'; end if;

  -- The locked undertaking and affirmation (R32) close the questionnaire.
  update public.questions set section_no = s_no + 1, order_no = ord + order_no
  where version_id = p_version and is_locked;

  update public.questionnaire_versions
  set requires_redeclaration = coalesce(p_requires, false), change_note = nullif(btrim(coalesce(p_note, '')), '')
  where id = p_version;
end $$;

-- One question of a draft is well formed (type, text, trigger answer, condition).
create or replace function private.check_draft_question(q jsonb, p_types text[], p_code text, p_parent jsonb) returns void
language plpgsql immutable set search_path = '' as $$
declare v_type text := q ->> 'type'; v_trig text := nullif(q ->> 'trigger_answer', ''); v_opts jsonb := q -> 'options';
begin
  if not (v_type = any(p_types)) then
    raise exception 'Question %: choose a question type.', p_code using errcode = 'P0001';
  end if;
  if char_length(btrim(coalesce(q ->> 'text', ''))) < 3 then
    raise exception 'Question %: write the question.', p_code using errcode = 'P0001';
  end if;
  if v_type = 'dropdown' and (jsonb_typeof(v_opts) <> 'array' or jsonb_array_length(v_opts) < 2) then
    raise exception 'Question %: a dropdown needs at least two options.', p_code using errcode = 'P0001';
  end if;
  if v_trig is not null and not (
       (v_type = 'yes_no_na' and v_trig in ('yes', 'no', 'na'))
       or (v_type = 'dropdown' and v_opts ? v_trig)) then
    raise exception 'Question %: a conflict can only be triggered by one of its own answers.', p_code using errcode = 'P0001';
  end if;
  if p_parent is not null then
    if p_parent ->> 'type' <> 'yes_no_na' and p_parent ->> 'type' <> 'dropdown' then
      raise exception 'Question %: a follow-up needs a Yes / No / NA or dropdown question above it.', p_code using errcode = 'P0001';
    end if;
    if not ((p_parent ->> 'type' = 'yes_no_na' and q ->> 'show_if_answer' in ('yes', 'no', 'na'))
            or (p_parent ->> 'type' = 'dropdown' and (p_parent -> 'options') ? (q ->> 'show_if_answer'))) then
      raise exception 'Question %: choose the answer that shows this follow-up.', p_code using errcode = 'P0001';
    end if;
    if jsonb_array_length(coalesce(q -> 'children', '[]')) > 0 then
      raise exception 'Question %: a follow-up cannot have follow-ups of its own.', p_code using errcode = 'P0001';
    end if;
  end if;
end $$;

create or replace function public.discard_questionnaire_draft(p_version uuid) returns void
language plpgsql security definer set search_path = '' as $$
declare v public.questionnaire_versions;
begin
  if not private.can_draft_questionnaire() then
    raise exception 'Only the Admin or the Risk Partner can draft questionnaire changes.' using errcode = '42501';
  end if;
  select * into v from public.questionnaire_versions where id = p_version for update;
  if v.id is null or v.status <> 'draft' then raise exception 'Only a draft can be discarded.' using errcode = 'P0001'; end if;
  delete from public.questions where version_id = p_version and parent_question_id is not null;
  delete from public.questions where version_id = p_version;
  delete from public.questionnaire_versions where id = p_version;
end $$;

-- Draft → pending approval; the Risk Partner is emailed (§7).
create or replace function public.submit_questionnaire_version(p_version uuid) returns void
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v public.questionnaire_versions; v_title text;
begin
  if not private.can_draft_questionnaire() then
    raise exception 'Only the Admin or the Risk Partner can draft questionnaire changes.' using errcode = '42501';
  end if;
  select * into v from public.questionnaire_versions where id = p_version for update;
  if v.id is null or v.status <> 'draft' then raise exception 'Only a draft can be submitted.' using errcode = 'P0001'; end if;
  if not exists (select 1 from public.questions where version_id = p_version and not is_locked) then
    raise exception 'Add at least one question before submitting.' using errcode = 'P0001';
  end if;
  select title into v_title from public.questionnaires where id = v.questionnaire_id;
  update public.questionnaire_versions set status = 'pending_approval', submitted_at = now(), submitted_by = v_me.id,
    review_note = null where id = p_version;
  perform private.queue_email(private.risk_partner_emails(),
    'Questionnaire awaiting your approval: ' || v_title || ' v' || v.version_no, 'questionnaire_approval',
    'questionnaire_version', p_version::text,
    v_me.full_name || ' has submitted ' || v_title || ' version ' || v.version_no
    || ' for your approval. Compare it with the published version, then approve it or send it back.');
end $$;

-- R31: only a Risk Partner approves, and never a version they submitted themselves.
-- Publishing retires the previous version. With "requires re-declaration", everyone affected
-- is asked again on the new version. Returns how many people were asked.
create or replace function public.approve_questionnaire_version(p_version uuid, p_note text) returns int
language plpgsql security definer set search_path = '' as $$
declare
  v_me   public.profiles := private.me();
  v      public.questionnaire_versions;
  v_kind text;
  v_title text;
  n      int := 0;
  x      record;
  v_req  uuid;
begin
  if not v_me.is_risk_partner then
    raise exception 'Only the Risk Partner can approve a questionnaire version.' using errcode = '42501';
  end if;
  select * into v from public.questionnaire_versions where id = p_version for update;
  if v.id is null or v.status <> 'pending_approval' then
    raise exception 'This version is not awaiting approval.' using errcode = 'P0001';
  end if;
  if v.submitted_by = v_me.id then
    raise exception 'You submitted this version, so another Risk Partner must approve it.' using errcode = '42501';
  end if;
  select kind, title into v_kind, v_title from public.questionnaires where id = v.questionnaire_id;

  update public.questionnaire_versions set status = 'retired'
  where questionnaire_id = v.questionnaire_id and status = 'published';
  update public.questionnaire_versions
  set status = 'published', published_on = now(), approved_by = v_me.id, reviewed_by = v_me.id, reviewed_at = now(),
      review_note = nullif(btrim(coalesce(p_note, '')), '')
  where id = p_version;

  if v.requires_redeclaration then
    if v_kind = 'engagement' then
      -- Everyone on an active engagement declares again on the new version.
      for x in select m.engagement_id, m.user_id from public.engagement_members m
               join public.engagements g on g.id = m.engagement_id and g.status = 'active'
               join public.profiles p on p.id = m.user_id and p.status = 'active'
               where m.removed_on is null
      loop
        if private.issue_engagement_request(x.engagement_id, x.user_id) then n := n + 1; end if;
      end loop;
    elsif v_kind = 'annual' then
      -- Everyone who has declared this year answers the new questions as a declaration update.
      for x in select p.id, p.email from public.profiles p
               where p.status = 'active' and private.annual_submitted(p.id)
                 and not exists (select 1 from public.declaration_requests r where r.user_id = p.id and r.kind = 'change'
                                 and r.status = 'pending' and r.fy = private.current_fy())
      loop
        insert into public.declaration_requests (kind, user_id, fy, due_on, created_by)
        values ('change', x.id, private.current_fy(), current_date + private.due_days('annual_update', 7), v_me.id)
        returning id into v_req;
        perform private.queue_email(array[x.email], 'Please re-confirm your annual declaration on the new questionnaire',
          'redeclaration_request', 'declaration_request', v_req::text,
          'The annual independence questionnaire has changed (version ' || v.version_no || '). Please answer it again within '
          || private.due_days('annual_update', 7) || ' days so your declaration covers the new questions.');
        n := n + 1;
      end loop;
    end if;
  end if;

  perform private.queue_email(private.emails_of(array[v.submitted_by, v.drafted_by]),
    v_title || ' v' || v.version_no || ' approved and published', 'questionnaire_decision', 'questionnaire_version', p_version::text,
    v_me.full_name || ' approved ' || v_title || ' version ' || v.version_no || '. It is now the published version'
    || case when n > 0 then ', and ' || n || ' re-declaration ' || case when n = 1 then 'request was' else 'requests were' end || ' sent.' else '.' end
    || coalesce(E'\n\nComment: ' || nullif(btrim(coalesce(p_note, '')), ''), ''));
  return n;
end $$;

create or replace function public.send_back_questionnaire_version(p_version uuid, p_note text) returns void
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v public.questionnaire_versions; v_title text;
begin
  if not v_me.is_risk_partner then
    raise exception 'Only the Risk Partner can send a questionnaire version back.' using errcode = '42501';
  end if;
  if char_length(btrim(coalesce(p_note, ''))) < 5 then
    raise exception 'Explain what needs to change before sending it back.' using errcode = 'P0001';
  end if;
  select * into v from public.questionnaire_versions where id = p_version for update;
  if v.id is null or v.status <> 'pending_approval' then
    raise exception 'This version is not awaiting approval.' using errcode = 'P0001';
  end if;
  select title into v_title from public.questionnaires where id = v.questionnaire_id;
  update public.questionnaire_versions
  set status = 'draft', reviewed_by = v_me.id, reviewed_at = now(), review_note = btrim(p_note)
  where id = p_version;
  perform private.queue_email(private.emails_of(array[v.submitted_by, v.drafted_by]),
    v_title || ' v' || v.version_no || ' sent back', 'questionnaire_decision', 'questionnaire_version', p_version::text,
    v_me.full_name || ' sent ' || v_title || ' version ' || v.version_no || ' back for changes.' || E'\n\nComment: ' || btrim(p_note));
end $$;

-- ===========================================================================
-- 3. Audit log: a hash chain over every entry
-- ===========================================================================

alter table public.audit_log
  add column if not exists chain_no  bigint,
  add column if not exists prev_hash text,
  add column if not exists row_hash  text;
create unique index if not exists audit_log_chain_no_key on public.audit_log (chain_no);

-- The text an entry's fingerprint is computed over (stable whatever the session time zone).
create or replace function private.audit_hash(a public.audit_log) returns text
language sql immutable set search_path = '' as $$
  select encode(extensions.digest(convert_to(concat_ws('|',
    a.chain_no::text, coalesce(a.prev_hash, ''), a.id::text,
    to_char(a.at at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'),
    coalesce(a.actor_id::text, ''), a.action, a.entity, coalesce(a.entity_id, ''),
    coalesce(a.before::text, ''), coalesce(a.after::text, '')), 'UTF8'), 'sha256'), 'hex')
$$;

-- Before each insert: take the next place in the chain and link to the entry before it.
create or replace function private.audit_chain() returns trigger
language plpgsql security definer set search_path = '' as $$
declare v_prev public.audit_log;
begin
  perform pg_advisory_xact_lock(hashtext('nishpaksh_audit_chain'));
  select * into v_prev from public.audit_log where chain_no is not null order by chain_no desc limit 1;
  new.chain_no := coalesce(v_prev.chain_no, 0) + 1;
  new.prev_hash := v_prev.row_hash;
  new.row_hash := private.audit_hash(new);
  return new;
end $$;
-- Chain the entries made before this change too (oldest first), so the whole log is covered.
-- Only the three new chain columns are filled; the no-edit guard is switched off for this step alone.
alter table public.audit_log disable trigger audit_log_no_update_delete;
do $$
declare a public.audit_log; v_prev text; n bigint := coalesce((select max(chain_no) from public.audit_log), 0);
begin
  for a in select * from public.audit_log where chain_no is null order by id loop
    n := n + 1;
    a.chain_no := n;
    a.prev_hash := v_prev;
    a.row_hash := private.audit_hash(a);
    update public.audit_log set chain_no = a.chain_no, prev_hash = a.prev_hash, row_hash = a.row_hash where id = a.id;
    v_prev := a.row_hash;
  end loop;
end $$;
alter table public.audit_log enable trigger audit_log_no_update_delete;

drop trigger if exists audit_log_chain on public.audit_log;
create trigger audit_log_chain before insert on public.audit_log
  for each row execute function private.audit_chain();

-- Walk the chain and recompute every fingerprint. Any edit, deletion or insertion shows up.
create or replace function private.audit_chain_verify() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare a public.audit_log; v_prev text; v_no bigint := 0; n bigint := 0; v_first bigint;
begin
  for a in select * from public.audit_log where chain_no is not null order by chain_no loop
    if v_first is null then v_first := a.id; end if;
    if a.chain_no <> v_no + 1 or a.prev_hash is distinct from v_prev or a.row_hash <> private.audit_hash(a) then
      return jsonb_build_object('ok', false, 'checked', n, 'broken_at', a.id, 'chained_from', v_first);
    end if;
    v_prev := a.row_hash; v_no := a.chain_no; n := n + 1;
  end loop;
  return jsonb_build_object('ok', true, 'checked', n, 'chained_from', v_first);
end $$;

create or replace function public.audit_chain_check() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
  if not (private.is_admin() or private.is_risk_partner()) then
    raise exception 'Only the Admin or the Risk Partner can check the audit log.' using errcode = '42501';
  end if;
  return private.audit_chain_verify();
end $$;

-- Nightly check (Phase 4) now also verifies the chain.
create or replace function public.job_audit_check(p_key text) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare v_triggers int; v_writers int; v_rows bigint; v_ok boolean; v_chain jsonb;
begin
  perform private.require_job(p_key);
  select count(*) into v_triggers from pg_trigger t join pg_class c on c.oid = t.tgrelid
  join pg_namespace n on n.oid = c.relnamespace
  where n.nspname = 'public' and c.relname = 'audit_log' and t.tgname in ('audit_log_no_update_delete', 'audit_log_no_truncate')
    and t.tgenabled <> 'D';
  select count(*) into v_writers from unnest(array['anon', 'authenticated', 'service_role']) r(role)
  where exists (select 1 from pg_roles where rolname = r.role)
    and (has_table_privilege(r.role, 'public.audit_log', 'UPDATE') or has_table_privilege(r.role, 'public.audit_log', 'DELETE'));
  select count(*) into v_rows from public.audit_log;
  v_chain := private.audit_chain_verify();
  v_ok := v_triggers = 2 and v_writers = 0 and (v_chain ->> 'ok')::boolean;
  if not v_ok then
    perform private.queue_email(private.admin_emails() || private.risk_partner_emails(), 'Audit log check failed',
      'audit_check_failed', 'audit_log', null,
      'The nightly check found that the audit log may no longer be locked against edits, or that its chain of fingerprints is broken. Please contact the person who maintains Nishpaksh.');
  end if;
  return jsonb_build_object('ok', v_ok, 'locks_in_place', v_triggers, 'roles_able_to_edit', v_writers, 'entries', v_rows,
    'chain_ok', (v_chain ->> 'ok')::boolean, 'chained_entries', v_chain -> 'checked');
end $$;

-- ===========================================================================
-- 4. Reports
-- ===========================================================================

create table if not exists public.report_exports (
  id      uuid primary key default gen_random_uuid(),
  report  text not null check (report in ('compliance_register', 'conflict_register', 'engagement_pack', 'peer_review',
                                          'audit_log', 'email_log')),
  filters jsonb not null default '{}'::jsonb,
  summary text,
  by_user uuid not null references public.profiles (id),
  at      timestamptz not null default now()
);
create index if not exists report_exports_at_idx on public.report_exports (at desc);
alter table public.report_exports enable row level security;
create policy report_exports_read on public.report_exports for select to authenticated
  using (by_user = (select auth.uid()) or (select private.is_admin()) or (select private.is_risk_partner()));
create trigger report_exports_audit after insert or update or delete on public.report_exports
  for each row execute function private.write_audit_log();
create trigger report_exports_append_only before update or delete on public.report_exports
  for each row execute function private.reject_change();

-- "Every export is logged."
create or replace function public.log_report_export(p_report text, p_filters jsonb, p_summary text) returns uuid
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v_id uuid;
begin
  if v_me.firm_role not in ('admin', 'partner') then
    raise exception 'Only the Admin and partners can export reports.' using errcode = '42501';
  end if;
  insert into public.report_exports (report, filters, summary, by_user)
  values (p_report, coalesce(p_filters, '{}'::jsonb), p_summary, v_me.id) returning id into v_id;
  return v_id;
end $$;

-- Who may run reports, and over what: the Admin and Risk Partner see the whole firm; any other
-- partner sees the engagements they lead or review (EP or EQCR) and those teams.
create or replace function private.report_engagements(p_fy text, p_partner uuid, p_client uuid) returns setof uuid
language plpgsql stable security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v_all boolean := private.is_admin() or private.is_risk_partner();
begin
  if not (v_all or v_me.firm_role = 'partner') then
    raise exception 'Only the Admin and partners can run reports.' using errcode = '42501';
  end if;
  return query
  select g.id from public.engagements g
  where (p_fy is null or g.period = p_fy)
    and g.status in ('draft', 'active', 'completed')
    and (p_partner is null or g.engagement_partner_id = p_partner)
    and (p_client is null or g.client_id = p_client)
    and (v_all or g.engagement_partner_id = v_me.id
         or exists (select 1 from public.engagement_members m where m.engagement_id = g.id and m.user_id = v_me.id
                    and m.removed_on is null and m.engagement_role = 'eqcr'));
end $$;

-- Firm compliance register (S25): annual status for every person in scope, and each person's
-- status on each engagement in scope.
create or replace function public.report_compliance(p_fy text, p_partner uuid, p_client uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare
  v_all  boolean := private.is_admin() or private.is_risk_partner();
  v_engs uuid[];
  v_fy   text := coalesce(p_fy, private.current_fy());
begin
  select array(select private.report_engagements(v_fy, p_partner, p_client)) into v_engs;
  return jsonb_build_object(
    'fy', v_fy,
    'annual', coalesce((select jsonb_agg(x order by x ->> 'name') from (
      select jsonb_build_object(
        'name', p.full_name, 'email', p.email, 'designation', p.designation, 'office', p.office, 'firm_role', p.firm_role,
        'status', p.status, 'kind', r.kind, 'due_on', r.due_on,
        'state', case when r.id is null then 'not_requested' when r.status = 'submitted' then 'submitted'
                      when r.due_on < current_date then 'overdue' else 'pending' end,
        'submitted_at', d.submitted_at, 'certificate_id', d.certificate_id, 'has_conflict', d.has_conflict,
        'open_conflicts', (select count(*) from public.conflicts k where k.user_id = p.id and private.is_open_conflict(k.status))) as x
      from public.profiles p
      left join lateral (select * from public.declaration_requests r2 where r2.user_id = p.id and r2.fy = v_fy
                         and r2.kind in ('annual', 'new_joiner') and r2.status <> 'cancelled'
                         order by r2.created_at desc limit 1) r on true
      left join lateral (select * from public.declarations d2 where d2.request_id = r.id order by d2.submitted_at desc limit 1) d on true
      where (p.status = 'active' or r.id is not null)
        and ((v_all and p_partner is null and p_client is null)
             or p.id in (select m.user_id from public.engagement_members m where m.engagement_id = any(v_engs) and m.removed_on is null))
    ) s), '[]'::jsonb),
    'engagements', coalesce((select jsonb_agg(x order by x ->> 'code', x ->> 'role_order', x ->> 'name') from (
      select jsonb_build_object(
        'code', g.code, 'client', c.name, 'type', t.name, 'period', g.period, 'title', g.title, 'engagement_status', g.status,
        'engagement_partner', private.name_of(g.engagement_partner_id),
        'name', p.full_name, 'designation', p.designation, 'role', m.engagement_role,
        'role_order', case m.engagement_role when 'engagement_partner' then 1 when 'manager' then 2 when 'senior' then 3
                                             when 'article' then 4 else 5 end,
        'member_status', private.member_status(m.user_id, g.id),
        'submitted_at', d.submitted_at, 'certificate_id', d.certificate_id) as x
      from public.engagement_members m
      join public.engagements g on g.id = m.engagement_id
      join public.clients c on c.id = g.client_id
      join public.engagement_types t on t.id = g.type_id
      join public.profiles p on p.id = m.user_id
      left join lateral (select d2.* from public.declarations d2 join public.declaration_requests r on r.id = d2.request_id
                         where r.engagement_id = g.id and r.user_id = m.user_id and r.kind = 'engagement'
                         order by d2.submitted_at desc limit 1) d on true
      where m.engagement_id = any(v_engs) and m.removed_on is null
    ) s), '[]'::jsonb));
end $$;

-- Engagement independence pack (S25): team, EQCR, declarations, conflicts and overrides of one engagement.
create or replace function public.engagement_pack(p_engagement uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare g public.engagements; c public.clients;
begin
  if not exists (select 1 from private.report_engagements(null, null, null) x where x = p_engagement) then
    raise exception 'You cannot report on this engagement.' using errcode = '42501';
  end if;
  select * into g from public.engagements where id = p_engagement;
  select * into c from public.clients where id = g.client_id;
  return jsonb_build_object(
    'engagement', jsonb_build_object('code', g.code, 'title', g.title, 'period', g.period, 'status', g.status,
      'type', (select name from public.engagement_types where id = g.type_id),
      'engagement_partner', private.name_of(g.engagement_partner_id), 'partner_start_year', g.partner_start_year,
      'created_at', g.created_at),
    'client', jsonb_build_object('name', c.name, 'cin', c.cin, 'pan', c.pan, 'is_listed', c.is_listed, 'is_pie', c.is_pie,
      'group', (select name from public.client_groups where id = c.group_id), 'relation', c.group_relation,
      'group_entities', (select coalesce(jsonb_agg(c2.name order by c2.name), '[]'::jsonb) from public.clients c2
                         where c2.id in (select private.group_client_ids(c.id)) and c2.id <> c.id)),
    'team', coalesce((select jsonb_agg(jsonb_build_object(
        'name', p.full_name, 'designation', p.designation, 'role', m.engagement_role, 'added_on', m.added_on,
        'annual', private.annual_status(m.user_id), 'status', private.member_status(m.user_id, g.id),
        'submitted_at', d.submitted_at, 'certificate_id', d.certificate_id, 'sha256', d.sha256, 'version_no', v.version_no)
        order by case m.engagement_role when 'engagement_partner' then 1 when 'manager' then 2 when 'senior' then 3
                                        when 'article' then 4 else 5 end, p.full_name)
      from public.engagement_members m join public.profiles p on p.id = m.user_id
      left join lateral (select d2.* from public.declarations d2 join public.declaration_requests r on r.id = d2.request_id
                         where r.engagement_id = g.id and r.user_id = m.user_id and r.kind = 'engagement'
                         order by d2.submitted_at desc limit 1) d on true
      left join public.questionnaire_versions v on v.id = d.version_id
      where m.engagement_id = g.id and m.removed_on is null), '[]'::jsonb),
    'conflicts', coalesce((select jsonb_agg(jsonb_build_object(
        'person', private.name_of(k.user_id), 'client', c3.name, 'source', k.source, 'status', k.status,
        'opened_on', k.opened_on, 'closed_on', k.closed_on,
        'events', (select jsonb_agg(jsonb_build_object('action', e.action, 'by', private.name_of(e.by_user), 'at', e.at,
                     'notes', e.notes, 'safeguards', e.safeguards) order by e.at)
                   from public.conflict_events e where e.conflict_id = k.id)) order by k.opened_on)
      from public.conflicts k join public.clients c3 on c3.id = k.client_id
      where k.client_id in (select private.group_client_ids(g.client_id))
        and (k.engagement_id = g.id or k.user_id in (select m.user_id from public.engagement_members m
                                                     where m.engagement_id = g.id))), '[]'::jsonb),
    'overrides', coalesce((select jsonb_agg(jsonb_build_object('kind', o.kind, 'person', private.name_of(o.user_id),
        'by', private.name_of(o.by_user), 'at', o.at, 'reason', o.reason) order by o.at)
      from public.overrides o where o.engagement_id = g.id), '[]'::jsonb));
end $$;

-- Declarations whose certificates go into the peer review export, in the same scope as the registers.
create or replace function public.report_certificates(p_fy text, p_partner uuid, p_client uuid) returns setof uuid
language plpgsql stable security definer set search_path = '' as $$
declare v_all boolean := private.is_admin() or private.is_risk_partner(); v_engs uuid[];
begin
  select array(select private.report_engagements(p_fy, p_partner, p_client)) into v_engs;
  return query
  select d.id from public.declarations d join public.declaration_requests r on r.id = d.request_id
  where r.fy = p_fy
    and not exists (select 1 from public.declarations d2 where d2.request_id = d.request_id and d2.submitted_at > d.submitted_at)
    and ((r.kind = 'engagement' and r.engagement_id = any(v_engs))
         or (r.kind in ('annual', 'new_joiner', 'change')
             and ((v_all and p_partner is null and p_client is null)
                  or r.user_id in (select m.user_id from public.engagement_members m
                                   where m.engagement_id = any(v_engs) and m.removed_on is null))))
  order by d.submitted_at;
end $$;

-- ===========================================================================
-- 5. Dashboards: reminders for one's own teams
-- ===========================================================================

-- "Send reminder" / "Remind" (Admin dashboard, Annual Campaign, Partner and Manager dashboards).
-- The Admin and Risk Partner may remind anyone; a partner or manager may remind people on the
-- teams they lead (annual) and on engagements they manage. Never twice a day (R30).
create or replace function public.remind_request(p_request uuid) returns boolean
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); r public.declaration_requests; v_days int; v_today date := (now() at time zone 'Asia/Kolkata')::date;
begin
  select * into r from public.declaration_requests where id = p_request;
  if r.id is null or r.status <> 'pending' then raise exception 'This request is no longer pending.' using errcode = 'P0001'; end if;
  if not (v_me.firm_role = 'admin' or v_me.is_risk_partner
          or (v_me.firm_role in ('partner', 'manager') and r.kind in ('annual', 'new_joiner') and private.leads_team_of(r.user_id))
          or (v_me.firm_role in ('partner', 'manager') and r.engagement_id is not null and private.can_manage_engagement(r.engagement_id))) then
    raise exception 'You can only remind people on the teams you lead.' using errcode = '42501';
  end if;
  if r.last_reminded_on = v_today then return false; end if;
  v_days := v_today - r.due_on;
  perform private.queue_email(array[private.email_of(r.user_id)],
    case when v_days > 0 then 'Reminder: your ' || private.request_label(r) || ' is ' || v_days || ' days overdue'
         else 'Reminder: your ' || private.request_label(r) || ' is due on ' || to_char(r.due_on, 'FMDD Mon YYYY') end,
    case when v_days > 0 then 'overdue_reminder' else 'reminder' end, 'declaration_request', r.id::text,
    'This is a reminder from ' || v_me.full_name || ': your ' || private.request_label(r) || ' was due on '
    || to_char(r.due_on, 'FMDD Mon YYYY') || '. Please complete it in Nishpaksh.');
  update public.declaration_requests set last_reminded_on = v_today where id = r.id;
  return true;
end $$;

-- ===========================================================================
-- Grants
-- ===========================================================================
do $$
declare f text;
begin
  foreach f in array array[
    'public.certificate_view(uuid)', 'public.my_certificates()', 'public.questionnaire_overview()',
    'public.start_questionnaire_draft(text)', 'public.save_questionnaire_draft(uuid, jsonb, boolean, text)',
    'public.discard_questionnaire_draft(uuid)', 'public.submit_questionnaire_version(uuid)',
    'public.approve_questionnaire_version(uuid, text)', 'public.send_back_questionnaire_version(uuid, text)',
    'public.audit_chain_check()', 'public.log_report_export(text, jsonb, text)',
    'public.report_compliance(text, uuid, uuid)', 'public.engagement_pack(uuid)', 'public.report_certificates(text, uuid, uuid)',
    'public.remind_request(uuid)']
  loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
  -- The public verification page works without signing in.
  execute 'revoke all on function public.verify_certificate(text) from public';
  execute 'grant execute on function public.verify_certificate(text) to anon, authenticated';
  execute 'revoke all on function public.job_audit_check(text) from public';
  execute 'grant execute on function public.job_audit_check(text) to anon, authenticated';
end $$;

revoke all on all functions in schema private from public;
grant execute on all functions in schema private to authenticated;
revoke all on function private.job_call(text[]) from authenticated;
