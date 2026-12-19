-- Nishpaksh — Phase 4: Microsoft 365 sign-in, email, joiners and leavers, reminders
-- (DEVELOPMENT_PLAN.md §9 Phase 4, rules R27–R30, notification matrix §7)
--
-- How the pieces fit:
--   * Every rule still runs here, in the database. Emails are written to email_log as
--     'queued' (until now they were 'stubbed'); the app's server sends them through
--     Microsoft Graph from the compliance mailbox and marks each one sent or failed.
--   * Scheduled work (reminders and escalations, Microsoft 365 joiner/leaver sync, the
--     quarterly "anything changed?" prompt, the nightly holdings match and audit-log check)
--     is started by pg_cron, which calls the app's /api/jobs/run with a job key. The key is
--     generated here, kept in the private schema (never exposed through the API) and checked
--     by every job function. The Admin can also run each job from Settings ("Run now").
--   * Microsoft 365 people: the sync creates a Supabase Auth user (no password) and a profile
--     for each new Entra ID user. When that person first signs in with Microsoft, Supabase
--     links the Microsoft identity to that user by its (verified) email address.

-- ===========================================================================
-- 1. Schema additions
-- ===========================================================================

-- Emails: being sent right now, or not sent because every address is a demo address.
alter table public.email_log drop constraint if exists email_log_status_check;
alter table public.email_log add constraint email_log_status_check
  check (status in ('queued', 'sending', 'sent', 'failed', 'stubbed', 'skipped'));
alter table public.email_log
  add column if not exists attempts      smallint not null default 0,
  add column if not exists delivered_to  text[],
  add column if not exists delivery_note text,
  add column if not exists claimed_at    timestamptz;
create index if not exists email_log_queued_idx on public.email_log (created_at) where status = 'queued';
create index if not exists email_log_created_idx on public.email_log (created_at desc);

-- Job runs: how each run was started and by whom.
alter table public.jobs_runs
  add column if not exists started_by text not null default 'schedule' check (started_by in ('schedule', 'manual')),
  add column if not exists by_user    uuid references public.profiles (id);
create index if not exists jobs_runs_job_idx on public.jobs_runs (job, started_at desc);

-- The quarterly "anything changed?" prompt goes out once per quarter.
create table if not exists public.quarterly_prompts (
  quarter    text primary key,
  sent_at    timestamptz not null default now(),
  recipients int not null,
  by_user    uuid references public.profiles (id)
);
alter table public.quarterly_prompts enable row level security;
create policy quarterly_prompts_admin on public.quarterly_prompts for select to authenticated
  using ((select private.is_admin()));

-- The job key pg_cron sends to the app. One row; only the database owner can read it.
create table if not exists private.job_secret (
  id  boolean primary key default true check (id),
  key text not null
);
revoke all on private.job_secret from public, anon, authenticated;
insert into private.job_secret (key)
values ('nsk_job_' || encode(extensions.gen_random_bytes(24), 'hex'))
on conflict (id) do nothing;

-- New settings (existing values are kept).
insert into public.settings (key, value) values
  ('integrations', '{"microsoft_sign_in": true, "email": true, "entra_sync": true}'),
  ('email', '{"demo_addresses": "log_only", "redirect_to": null}'),
  ('jobs', '{"app_url": "https://nishpaksh-eight.vercel.app"}')
on conflict (key) do nothing;
update public.settings set value = jsonb_build_object('mailbox', '', 'frn', '') || value
where key = 'firm';

-- Profiles changed by the sync are stamped.
alter table public.profiles add column if not exists entra_synced_at timestamptz;

-- ===========================================================================
-- 2. Helpers
-- ===========================================================================

create or replace function private.setting(p_key text) returns jsonb
language sql stable security definer set search_path = '' as $$
  select value from public.settings where key = p_key
$$;

create or replace function private.setting_on(p_key text, p_field text, p_default boolean) returns boolean
language sql stable security definer set search_path = '' as $$
  select coalesce((select (value ->> p_field)::boolean from public.settings where key = p_key), p_default)
$$;

-- Queue one email. Phase 4: 'queued' for the Graph sender, unless email is switched off in
-- Integrations ('stubbed'), or it is a request email and "At issue" is off in the reminder schedule
-- (the new-joiner welcome always goes, R28).
create or replace function private.queue_email(p_to text[], p_subject text, p_template text,
  p_entity text, p_entity_id text, p_body text) returns void
language plpgsql security definer set search_path = '' as $$
begin
  if coalesce(array_length(p_to, 1), 0) = 0 then return; end if;
  if p_template in ('annual_request', 'engagement_request', 'prospect_created')
     and not private.setting_on('reminders', 'at_issue', true) then
    return;
  end if;
  insert into public.email_log (to_addresses, subject, template, related_entity, related_id, body_html, status)
  select array(select distinct lower(x) from unnest(p_to) x where x is not null and x <> ''),
         p_subject, p_template, p_entity, p_entity_id, p_body,
         case when private.setting_on('integrations', 'email', true) then 'queued' else 'stubbed' end;
end $$;

-- Who may run a job: pg_cron (with the job key) or a signed-in Admin ("Run now").
create or replace function private.job_ok(p_key text) returns boolean
language sql stable security definer set search_path = '' as $$
  select (p_key is not null and p_key = (select key from private.job_secret))
      or private.is_admin()
$$;

create or replace function private.require_job(p_key text) returns void
language plpgsql stable security definer set search_path = '' as $$
begin
  if not private.job_ok(p_key) then
    raise exception 'Only the scheduler or the Admin can run this job.' using errcode = '42501';
  end if;
end $$;

create or replace function private.first_name(p uuid) returns text
language sql stable security definer set search_path = '' as $$
  select split_part(regexp_replace(full_name, '^CA\s+', ''), ' ', 1) from public.profiles where id = p
$$;

-- What a request is, in words: 'annual independence declaration for FY 2026-27', …
create or replace function private.request_label(r public.declaration_requests) returns text
language sql stable security definer set search_path = '' as $$
  select case r.kind
    when 'annual' then 'annual independence declaration for ' || r.fy
    when 'new_joiner' then 'new joiner independence declaration'
    when 'engagement' then 'engagement declaration for ' || coalesce(
      (select g.code || ' ' || c.name from public.engagements g join public.clients c on c.id = g.client_id
       where g.id = r.engagement_id), 'an engagement')
    when 'prospect' then 'prospect declaration for ' || coalesce((select name from public.clients where id = r.client_id), 'a prospect')
    else 'declaration update' end
$$;

-- R30: the partners a late request escalates to first. Engagement request: its Engagement
-- Partner. Annual / new joiner: the Engagement Partners of the person's open engagements.
-- Prospect: the partners who brought the prospect.
create or replace function private.escalation_partners(r public.declaration_requests) returns uuid[]
language sql stable security definer set search_path = '' as $$
  select coalesce(array_agg(distinct x) filter (where x is not null and x <> r.user_id), '{}')
  from (
    select g.engagement_partner_id as x from public.engagements g
    where r.kind = 'engagement' and g.id = r.engagement_id
    union all
    select g.engagement_partner_id from public.engagement_members m
    join public.engagements g on g.id = m.engagement_id and g.status in ('draft', 'active')
    where r.kind in ('annual', 'new_joiner') and m.user_id = r.user_id and m.removed_on is null
    union all
    select unnest(c.prospect_partners) from public.clients c where r.kind = 'prospect' and c.id = r.client_id
  ) s
$$;

create or replace function private.emails_of(p uuid[]) returns text[]
language sql stable security definer set search_path = '' as $$
  select coalesce(array_agg(email order by full_name), '{}') from public.profiles where id = any(p) and status = 'active'
$$;

create or replace function private.admin_emails() returns text[]
language sql stable security definer set search_path = '' as $$
  select coalesce(array_agg(email order by full_name), '{}') from public.profiles where firm_role = 'admin' and status = 'active'
$$;

create or replace function private.risk_partner_emails() returns text[]
language sql stable security definer set search_path = '' as $$
  select coalesce(array_agg(email order by full_name), '{}') from public.profiles where is_risk_partner and status = 'active'
$$;

-- ===========================================================================
-- 3. Job runs
-- ===========================================================================

create or replace function public.job_begin(p_key text, p_job text) returns uuid
language plpgsql security definer set search_path = '' as $$
declare v_id uuid;
begin
  perform private.require_job(p_key);
  if p_job not in ('reminders', 'entra_sync', 'quarterly_prompt', 'holdings_match', 'audit_check', 'email_outbox') then
    raise exception 'Unknown job %', p_job using errcode = 'P0001';
  end if;
  insert into public.jobs_runs (job, started_by, by_user)
  values (p_job, case when auth.uid() is null then 'schedule' else 'manual' end, auth.uid())
  returning id into v_id;
  return v_id;
end $$;

create or replace function public.job_end(p_key text, p_run uuid, p_ok boolean, p_result jsonb) returns void
language plpgsql security definer set search_path = '' as $$
begin
  perform private.require_job(p_key);
  update public.jobs_runs set finished_at = now(), status = case when p_ok then 'ok' else 'failed' end, result = p_result
  where id = p_run and finished_at is null;
end $$;

-- ===========================================================================
-- 4. R30 Reminders and escalations
-- ===========================================================================
-- Schedule (Settings → Reminder schedule; defaults in DEVELOPMENT_PLAN §1):
--   days_before_due [7, 2] · on_due_date · every_days_after_due 3 ·
--   escalate_engagement_partner_after_days 3 · escalate_risk_partner_after_days 10.
-- A request is reminded at most once a day (last_reminded_on), and each escalation level
-- is sent once (escalation_level 1 = Engagement Partner, 2 = Risk Partner and Admin).
create or replace function private.run_reminders(p_today date) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  s           jsonb := coalesce(private.setting('reminders'), '{}'::jsonb);
  v_before    int[] := case when s ? 'days_before_due'
                             then array(select jsonb_array_elements_text(s -> 'days_before_due')::int) else '{7,2}' end;
  v_on_due    boolean := coalesce((s ->> 'on_due_date')::boolean, true);
  v_every     int := coalesce((s ->> 'every_days_after_due')::int, 3);
  v_esc_ep    int := nullif(s ->> 'escalate_engagement_partner_after_days', '')::int;
  v_esc_rp    int := nullif(s ->> 'escalate_risk_partner_after_days', '')::int;
  r           public.declaration_requests;
  v_days      int;
  v_label     text;
  v_due       text;
  v_link      text;
  v_block     text;
  v_eps       uuid[];
  v_to        text[];
  n_rem       int := 0;
  n_ep        int := 0;
  n_rp        int := 0;
  v_name      text;
begin
  if not (s ? 'escalate_engagement_partner_after_days') then v_esc_ep := 3; end if;
  if not (s ? 'escalate_risk_partner_after_days') then v_esc_rp := 10; end if;

  for r in select q.* from public.declaration_requests q
           join public.profiles p on p.id = q.user_id and p.status = 'active'
           where q.status = 'pending' and q.kind <> 'change'
             and q.last_reminded_on is distinct from p_today
           order by q.due_on, q.created_at
  loop
    v_days  := p_today - r.due_on;          -- > 0 overdue, 0 due today, < 0 days left
    v_label := private.request_label(r);
    v_due   := to_char(r.due_on, 'FMDD Mon YYYY');
    v_name  := private.name_of(r.user_id);
    v_block := case when r.kind in ('annual', 'new_joiner')
                    then ' Until you submit it, you are blocked from every engagement''s audit workspace.'
                    when r.kind = 'engagement' then ' Until you submit it, you cannot open this engagement''s audit workspace.'
                    else '' end;

    -- Escalation to the Risk Partner (and Admin), once.
    if v_esc_rp is not null and v_days >= v_esc_rp and r.escalation_level < 2 then
      v_eps := private.escalation_partners(r);
      v_to  := array[private.email_of(r.user_id)] || private.emails_of(v_eps) || private.admin_emails() || private.risk_partner_emails();
      perform private.queue_email(v_to,
        'Escalation: ' || v_name || '''s ' || v_label || ' is ' || v_days || ' days overdue',
        'escalation_risk_partner', 'declaration_request', r.id::text,
        v_name || '''s ' || v_label || ' was due on ' || v_due || ' and is now ' || v_days || ' days overdue.' || v_block
        || ' This has been escalated to the ' || coalesce(private.setting('risk_partner_label') #>> '{}', 'Risk Partner')
        || ' and the Admin.');
      update public.declaration_requests set escalation_level = 2, last_reminded_on = p_today where id = r.id;
      n_rp := n_rp + 1;
      continue;
    end if;

    -- Escalation to the Engagement Partner(s), once.
    if v_esc_ep is not null and v_days >= v_esc_ep and r.escalation_level < 1 then
      v_eps := private.escalation_partners(r);
      v_to  := array[private.email_of(r.user_id)] || private.emails_of(v_eps);
      perform private.queue_email(v_to,
        'Escalation: ' || v_name || '''s ' || v_label || ' is ' || v_days || ' days overdue',
        'escalation_engagement_partner', 'declaration_request', r.id::text,
        v_name || '''s ' || v_label || ' was due on ' || v_due || ' and is now ' || v_days || ' days overdue.' || v_block
        || case when cardinality(v_eps) > 0 then ' This has been escalated to the Engagement Partner, '
                || (select string_agg(full_name, ', ' order by full_name) from public.profiles where id = any(v_eps)) || '.'
                else '' end);
      update public.declaration_requests set escalation_level = 1, last_reminded_on = p_today where id = r.id;
      n_ep := n_ep + 1;
      continue;
    end if;

    -- Plain reminders on the scheduled days.
    if (v_days < 0 and -v_days = any(v_before)) or (v_days = 0 and v_on_due)
       or (v_days > 0 and v_every > 0 and v_days % v_every = 0) then
      perform private.queue_email(array[private.email_of(r.user_id)],
        case when v_days < 0 then 'Reminder: your ' || v_label || ' is due on ' || v_due
             when v_days = 0 then 'Due today: your ' || v_label
             else 'Reminder: your ' || v_label || ' is ' || v_days || ' days overdue' end,
        case when v_days > 0 then 'overdue_reminder' else 'reminder' end,
        'declaration_request', r.id::text,
        case when v_days < 0 then 'Your ' || v_label || ' is due on ' || v_due || ' (' || -v_days || ' days left). Please complete it in Nishpaksh.'
             when v_days = 0 then 'Your ' || v_label || ' is due today, ' || v_due || '. Please complete it in Nishpaksh.' || v_block
             else 'Your ' || v_label || ' was due on ' || v_due || ' and is now ' || v_days || ' days overdue.' || v_block end);
      update public.declaration_requests set last_reminded_on = p_today where id = r.id;
      n_rem := n_rem + 1;
    end if;
  end loop;
  return jsonb_build_object('reminders', n_rem, 'escalated_to_engagement_partner', n_ep, 'escalated_to_risk_partner', n_rp);
end $$;

create or replace function public.job_reminders(p_key text) returns jsonb
language plpgsql security definer set search_path = '' as $$
begin
  perform private.require_job(p_key);
  return private.run_reminders((now() at time zone 'Asia/Kolkata')::date);
end $$;

-- "Send reminder" on one request (Annual Campaign, Users & Roles). Admin only; never twice a day (R30).
create or replace function public.remind_request(p_request uuid) returns boolean
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); r public.declaration_requests; v_days int; v_today date := (now() at time zone 'Asia/Kolkata')::date;
begin
  if v_me.firm_role <> 'admin' then raise exception 'Only the Admin sends these reminders.' using errcode = '42501'; end if;
  select * into r from public.declaration_requests where id = p_request;
  if r.id is null or r.status <> 'pending' then raise exception 'This request is no longer pending.' using errcode = 'P0001'; end if;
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
-- 5. R28 / R29 Microsoft 365 joiners and leavers
-- ===========================================================================

-- A Supabase Auth user for a Microsoft 365 person (no password: they sign in with Microsoft).
create or replace function private.create_entra_auth_user(p_email text, p_name text) returns uuid
language plpgsql security definer set search_path = '' as $$
declare v_id uuid;
begin
  select id into v_id from auth.users where lower(email) = lower(p_email) limit 1;
  if v_id is not null then return v_id; end if;
  v_id := gen_random_uuid();
  insert into auth.users (instance_id, id, aud, role, email, email_confirmed_at, raw_app_meta_data, raw_user_meta_data,
                          created_at, updated_at, confirmation_token, recovery_token, email_change_token_new, email_change)
  values ('00000000-0000-0000-0000-000000000000', v_id, 'authenticated', 'authenticated', lower(p_email), now(),
          '{"provider": "azure", "providers": ["azure"]}'::jsonb, jsonb_build_object('full_name', p_name),
          now(), now(), '', '', '', '');
  return v_id;
end $$;

-- R28: a new person gets a new-joiner request (due in 7 days by default) and a welcome email
-- from the compliance mailbox; the Admin gets an alert (unless the Admin added them by hand).
create or replace function private.welcome_new_joiner(p_user uuid, p_alert_admin boolean) returns void
language plpgsql security definer set search_path = '' as $$
declare v_p public.profiles; v_req uuid; v_due date; v_firm text;
begin
  select * into v_p from public.profiles where id = p_user;
  v_firm := coalesce(private.setting('firm') ->> 'name', 'the firm');
  if (private.annual_request(p_user)).id is not null then
    return;   -- already has this year's annual or new-joiner request
  end if;
  v_due := (now() at time zone 'Asia/Kolkata')::date + private.due_days('new_joiner', 7);
  insert into public.declaration_requests (kind, user_id, fy, due_on, created_by)
  values ('new_joiner', p_user, private.current_fy(), v_due, auth.uid())
  returning id into v_req;
  perform private.queue_email(array[v_p.email],
    'Welcome to ' || v_firm || ' – your independence declaration is due ' || to_char(v_due, 'FMDD Mon YYYY'),
    'new_joiner_request', 'declaration_request', v_req::text,
    'Welcome to ' || v_firm || '. Before you are assigned to any engagement, please complete your new joiner independence '
    || 'declaration in Nishpaksh by ' || to_char(v_due, 'FMDD Mon YYYY') || '. It counts as your annual declaration for '
    || private.current_fy() || '. Sign in with your Microsoft 365 account.');
  if p_alert_admin then
    perform private.queue_email(private.admin_emails(),
      'New joiner from Microsoft 365: ' || v_p.full_name,
      'new_joiner_alert', 'profile', p_user::text,
      v_p.full_name || ' (' || v_p.email || ') was found in Microsoft 365 and added to Nishpaksh as Staff. '
      || 'A new joiner declaration was sent, due ' || to_char(v_due, 'FMDD Mon YYYY') || '. '
      || 'Set their firm role and flags in Users & Roles.');
  end if;
end $$;

-- R29: a leaver becomes inactive (records kept), is removed from open engagements, pending
-- requests are cancelled, and each affected Engagement Partner and the Admin are emailed.
create or replace function private.offboard_person(p_user uuid, p_reason text) returns int
language plpgsql security definer set search_path = '' as $$
declare v_p public.profiles; r record; n int := 0;
begin
  select * into v_p from public.profiles where id = p_user;
  if v_p.id is null or v_p.status = 'inactive' then return 0; end if;
  update public.profiles set status = 'inactive', left_on = (now() at time zone 'Asia/Kolkata')::date where id = p_user;
  for r in select g.id, g.code, g.engagement_partner_id, c.name as client
           from public.engagement_members m
           join public.engagements g on g.id = m.engagement_id and g.status in ('draft', 'active')
           join public.clients c on c.id = g.client_id
           where m.user_id = p_user and m.removed_on is null
  loop
    perform private.drop_member(r.id, p_user);
    perform private.queue_email(
      array(select x from unnest(array[private.email_of(r.engagement_partner_id)] || private.admin_emails()) x
            where x is distinct from v_p.email),
      v_p.full_name || ' has left the firm – removed from ' || r.code,
      'leaver_removed', 'engagement', r.id::text,
      v_p.full_name || ' (' || v_p.email || ') has left the firm (' || p_reason || ') and was removed from the team of '
      || r.code || ' ' || r.client || '. Their declarations and history are kept. Please check the team still has the people it needs.');
    n := n + 1;
  end loop;
  update public.declaration_requests set status = 'cancelled' where user_id = p_user and status = 'pending';
  if n = 0 then
    perform private.queue_email(private.admin_emails(), v_p.full_name || ' has left the firm', 'leaver_alert', 'profile', p_user::text,
      v_p.full_name || ' (' || v_p.email || ') has left the firm (' || p_reason || '). They were on no open engagements. '
      || 'Their declarations and history are kept.');
  end if;
  return n;
end $$;

-- The sync. p_users: the firm's Microsoft 365 members as Microsoft Graph returns them:
-- [{id, displayName, mail, userPrincipalName, accountEnabled, jobTitle, officeLocation}, …]
create or replace function public.job_sync_entra(p_key text, p_users jsonb) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  u        jsonb;
  v_oid    text;
  v_email  text;
  v_name   text;
  v_on     boolean;
  v_p      public.profiles;
  v_id     uuid;
  v_new    text[] := '{}';
  v_back   text[] := '{}';
  v_left   text[] := '{}';
  v_seen   text[] := '{}';
  n_upd    int := 0;
begin
  perform private.require_job(p_key);
  if not private.setting_on('integrations', 'entra_sync', true) and auth.uid() is null then
    return jsonb_build_object('skipped', 'New-joiner sync is switched off in Integrations.');
  end if;
  if jsonb_typeof(p_users) <> 'array' or jsonb_array_length(p_users) = 0 then
    raise exception 'Microsoft 365 returned no users; nothing was changed.' using errcode = 'P0001';
  end if;

  for u in select * from jsonb_array_elements(p_users) loop
    v_oid   := u ->> 'id';
    v_email := lower(coalesce(nullif(u ->> 'mail', ''), u ->> 'userPrincipalName'));
    v_name  := coalesce(nullif(btrim(u ->> 'displayName'), ''), split_part(v_email, '@', 1));
    v_on    := coalesce((u ->> 'accountEnabled')::boolean, true);
    if v_oid is null or v_email is null or v_email !~ '^[^@\s]+@[^@\s]+$' then continue; end if;
    v_seen := v_seen || v_oid;

    select * into v_p from public.profiles where entra_object_id = v_oid;
    if v_p.id is null then
      select * into v_p from public.profiles where lower(email) = v_email;
    end if;

    if v_p.id is null then
      if not v_on then continue; end if;       -- a disabled account we never knew: nothing to do
      v_id := private.create_entra_auth_user(v_email, v_name);
      insert into public.profiles (id, full_name, email, designation, office, firm_role, auth_source, entra_object_id,
                                   status, joined_on, entra_synced_at)
      values (v_id, v_name, v_email, nullif(u ->> 'jobTitle', ''), nullif(u ->> 'officeLocation', ''), 'staff', 'entra', v_oid,
              'active', (now() at time zone 'Asia/Kolkata')::date, now());
      perform private.welcome_new_joiner(v_id, true);
      v_new := v_new || v_name;
    elsif v_on and v_p.status = 'inactive' and v_p.auth_source = 'entra' then
      -- Re-joined (or the account was deleted and created again with the same email).
      update public.profiles set status = 'active', left_on = null, entra_object_id = v_oid, entra_synced_at = now(),
             joined_on = (now() at time zone 'Asia/Kolkata')::date
      where id = v_p.id;
      perform private.welcome_new_joiner(v_p.id, true);
      v_back := v_back || v_p.full_name;
    elsif not v_on and v_p.status = 'active' and v_p.auth_source = 'entra' then
      update public.profiles set entra_object_id = v_oid, entra_synced_at = now() where id = v_p.id;
      perform private.offboard_person(v_p.id, 'account disabled in Microsoft 365');
      v_left := v_left || v_p.full_name;
    elsif v_p.entra_object_id is distinct from v_oid then
      update public.profiles set entra_object_id = v_oid, auth_source = 'entra', entra_synced_at = now() where id = v_p.id;
      n_upd := n_upd + 1;
    end if;
  end loop;

  -- Deleted from Microsoft 365 altogether: no longer in the list.
  for v_p in select * from public.profiles
             where auth_source = 'entra' and status = 'active' and entra_object_id is not null
               and not (entra_object_id = any(v_seen))
  loop
    perform private.offboard_person(v_p.id, 'account removed from Microsoft 365');
    v_left := v_left || v_p.full_name;
  end loop;

  return jsonb_build_object('found', jsonb_array_length(p_users), 'new_joiners', to_jsonb(v_new),
    'rejoined', to_jsonb(v_back), 'leavers', to_jsonb(v_left), 'linked', n_upd);
end $$;

-- First Microsoft sign-in. Called by the app right after Supabase completes the sign-in.
-- 'ok' (profile found), 'new' (profile created now: a new joiner), 'inactive', 'not_microsoft',
-- 'email_taken' (another profile already uses this email), 'disabled' (switched off in Integrations).
create or replace function public.entra_sign_in() returns text
language plpgsql security definer set search_path = '' as $$
declare v_uid uuid := auth.uid(); v_u record; v_p public.profiles; v_name text;
begin
  if v_uid is null then raise exception 'Not signed in.' using errcode = '42501'; end if;
  select id, lower(email) as email, raw_app_meta_data, raw_user_meta_data into v_u from auth.users where id = v_uid;
  if v_u.id is null or not coalesce(v_u.raw_app_meta_data -> 'providers' ? 'azure', false) then return 'not_microsoft'; end if;
  if not private.setting_on('integrations', 'microsoft_sign_in', true) then return 'disabled'; end if;
  select * into v_p from public.profiles where id = v_uid;
  if v_p.id is not null then
    if v_p.status <> 'active' then return 'inactive'; end if;
    if v_p.auth_source <> 'entra' then update public.profiles set auth_source = 'entra' where id = v_uid; end if;
    return 'ok';
  end if;
  if exists (select 1 from public.profiles where lower(email) = v_u.email) then return 'email_taken'; end if;
  v_name := coalesce(nullif(v_u.raw_user_meta_data ->> 'full_name', ''), nullif(v_u.raw_user_meta_data ->> 'name', ''),
                     split_part(v_u.email, '@', 1));
  insert into public.profiles (id, full_name, email, firm_role, auth_source, status, joined_on)
  values (v_uid, v_name, v_u.email, 'staff', 'entra', 'active', (now() at time zone 'Asia/Kolkata')::date);
  perform private.welcome_new_joiner(v_uid, true);
  return 'new';
end $$;

-- ===========================================================================
-- 6. Users & Roles (S21)
-- ===========================================================================

create or replace function public.people_overview()
returns table (id uuid, full_name text, email text, designation text, office text, firm_role text,
               is_risk_partner boolean, is_managing_partner boolean, is_eqcr_eligible boolean,
               auth_source text, status text, joined_on date, left_on date, is_new_joiner boolean,
               annual_state text, annual_due date, annual_request uuid, last_reminded_on date)
language plpgsql stable security definer set search_path = '' as $$
begin
  if not private.is_admin() then raise exception 'Only the Admin sees Users & Roles.' using errcode = '42501'; end if;
  return query
  select p.id, p.full_name, p.email, p.designation, p.office, p.firm_role, p.is_risk_partner, p.is_managing_partner,
         p.is_eqcr_eligible, p.auth_source, p.status, p.joined_on, p.left_on,
         (p.status = 'active' and r.kind = 'new_joiner' and r.status = 'pending'),
         case when p.status <> 'active' then 'inactive' else private.annual_status(p.id) end,
         r.due_on, r.id, r.last_reminded_on
  from public.profiles p
  left join lateral (select * from public.declaration_requests q
                     where q.user_id = p.id and q.kind in ('annual', 'new_joiner') and q.status <> 'cancelled'
                       and q.fy = private.current_fy() order by q.created_at desc limit 1) r on true
  order by case p.firm_role when 'admin' then 1 when 'partner' then 2 when 'manager' then 3 else 4 end,
           p.status, regexp_replace(p.full_name, '^CA\s+', '');
end $$;

-- Edit firm role and flags. One Risk Partner and one Managing Partner; flags need the Partner
-- role; the firm always keeps at least one active Admin.
create or replace function public.set_person_role(p_user uuid, p_role text, p_risk boolean, p_managing boolean, p_eqcr boolean)
returns void
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v_p public.profiles; v_holder text;
begin
  if v_me.firm_role <> 'admin' then raise exception 'Only the Admin changes roles and flags.' using errcode = '42501'; end if;
  select * into v_p from public.profiles where id = p_user;
  if v_p.id is null then raise exception 'Person not found.' using errcode = 'P0001'; end if;
  if p_role not in ('admin', 'partner', 'manager', 'staff') then raise exception 'Choose a firm role.' using errcode = 'P0001'; end if;
  if p_role <> 'partner' and (p_risk or p_managing or p_eqcr) then
    raise exception 'Risk Partner, Managing Partner and EQCR-eligible need the Partner role.' using errcode = 'P0001';
  end if;
  if p_risk and not v_p.is_risk_partner then
    select full_name into v_holder from public.profiles where is_risk_partner and status = 'active' and id <> p_user limit 1;
    if v_holder is not null then
      raise exception 'Only one person can be the %. % holds it now; change it there first.',
        coalesce(private.setting('risk_partner_label') #>> '{}', 'Risk Partner'), v_holder using errcode = 'P0001';
    end if;
  end if;
  if p_managing and not v_p.is_managing_partner then
    select full_name into v_holder from public.profiles where is_managing_partner and status = 'active' and id <> p_user limit 1;
    if v_holder is not null then
      raise exception 'Only one person can be the Managing Partner. % holds it now; change it there first.', v_holder using errcode = 'P0001';
    end if;
  end if;
  if v_p.firm_role = 'admin' and p_role <> 'admin'
     and not exists (select 1 from public.profiles where firm_role = 'admin' and status = 'active' and id <> p_user) then
    raise exception 'The firm needs at least one active Admin.' using errcode = 'P0001';
  end if;
  update public.profiles set firm_role = p_role, is_risk_partner = p_risk, is_managing_partner = p_managing, is_eqcr_eligible = p_eqcr
  where id = p_user;
end $$;

-- "Add user": someone with a Microsoft 365 account who is not in Nishpaksh yet (before the
-- next sync finds them). They sign in with Microsoft; their new-joiner declaration goes out now.
create or replace function public.add_person(p_email text, p_name text, p_designation text, p_office text, p_role text)
returns uuid
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v_email text := lower(btrim(p_email)); v_id uuid;
begin
  if v_me.firm_role <> 'admin' then raise exception 'Only the Admin adds people.' using errcode = '42501'; end if;
  if v_email !~ '^[^@\s]+@[^@\s]+\.[^@\s]+$' then raise exception 'Enter a valid email address.' using errcode = 'P0001'; end if;
  if coalesce(btrim(p_name), '') = '' then raise exception 'Enter the person''s name.' using errcode = 'P0001'; end if;
  if p_role not in ('admin', 'partner', 'manager', 'staff') then raise exception 'Choose a firm role.' using errcode = 'P0001'; end if;
  if exists (select 1 from public.profiles where lower(email) = v_email) then
    raise exception 'Someone with this email is already in Nishpaksh.' using errcode = 'P0001';
  end if;
  v_id := private.create_entra_auth_user(v_email, btrim(p_name));
  insert into public.profiles (id, full_name, email, designation, office, firm_role, auth_source, status, joined_on)
  values (v_id, btrim(p_name), v_email, nullif(btrim(p_designation), ''), nullif(btrim(p_office), ''), p_role, 'entra', 'active',
          (now() at time zone 'Asia/Kolkata')::date);
  perform private.welcome_new_joiner(v_id, false);
  return v_id;
end $$;

-- ===========================================================================
-- 7. Quarterly "anything changed?" prompt, nightly holdings match, audit-log check
-- ===========================================================================

create or replace function private.quarter_label(p_day date) returns text
language sql stable security definer set search_path = '' as $$
  with m as (select coalesce((private.setting('financial_year') ->> 'start_month')::int, 4) as sm)
  select private.current_fy() || ' Q' || ((((extract(month from p_day)::int - sm + 12) % 12) / 3) + 1) from m
$$;

create or replace function private.quarter_start(p_day date) returns date
language sql stable security definer set search_path = '' as $$
  with m as (select coalesce((private.setting('financial_year') ->> 'start_month')::int, 4) as sm)
  select (date_trunc('month', p_day) - make_interval(months => ((extract(month from p_day)::int - sm + 12) % 12) % 3))::date from m
$$;

-- Sent once per quarter, in the first week of Q2, Q3 and Q4 (Q1 has the annual campaign).
-- The Admin's "Run now" sends it at any time, still once per quarter.
create or replace function public.job_quarterly_prompt(p_key text, p_force boolean default false) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare v_today date := (now() at time zone 'Asia/Kolkata')::date; v_q text; v_to text[];
begin
  perform private.require_job(p_key);
  v_q := private.quarter_label(v_today);
  if exists (select 1 from public.quarterly_prompts where quarter = v_q) then
    return jsonb_build_object('sent', false, 'quarter', v_q, 'reason', 'Already sent this quarter.');
  end if;
  if not p_force and (v_q like '% Q1' or v_today - private.quarter_start(v_today) > 6) then
    return jsonb_build_object('sent', false, 'quarter', v_q, 'reason', 'Not the first week of a quarter.');
  end if;
  select array_agg(email order by full_name) into v_to from public.profiles where status = 'active';
  perform private.queue_email(v_to, 'Quarterly check: has anything changed since your last declaration?',
    'quarterly_prompt', 'quarter', v_q,
    'A new quarter has started (' || v_q || '). If anything has changed since your last declaration – shares bought or '
    || 'sold, a new relationship with a client, a loan, a family member joining a client – please use "Update my declaration" '
    || 'in Nishpaksh now. If nothing has changed, you need not do anything.');
  insert into public.quarterly_prompts (quarter, recipients, by_user) values (v_q, coalesce(cardinality(v_to), 0), auth.uid());
  return jsonb_build_object('sent', true, 'quarter', v_q, 'recipients', coalesce(cardinality(v_to), 0));
end $$;

-- Nightly: match every held holding against the current client list (R6), e.g. after a
-- client's ISINs change. Opens only conflicts that are not already open.
create or replace function public.job_match_holdings(p_key text) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare r record; n int := 0; people int := 0;
begin
  perform private.require_job(p_key);
  for r in select distinct h.user_id from public.holdings h join public.profiles p on p.id = h.user_id and p.status = 'active'
           where h.status = 'held'
  loop
    n := n + private.match_holdings(r.user_id, null, null, null);
    people := people + 1;
  end loop;
  return jsonb_build_object('people_checked', people, 'new_conflicts', n);
end $$;

-- Nightly: the audit log is still locked (R34): its no-edit triggers are in place and no role
-- can update or delete rows.
create or replace function public.job_audit_check(p_key text) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare v_triggers int; v_writers int; v_rows bigint; v_ok boolean;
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
  v_ok := v_triggers = 2 and v_writers = 0;
  if not v_ok then
    perform private.queue_email(private.admin_emails() || private.risk_partner_emails(), 'Audit log check failed',
      'audit_check_failed', 'audit_log', null,
      'The nightly check found that the audit log may no longer be locked against edits. Please contact the person who maintains Nishpaksh.');
  end if;
  return jsonb_build_object('ok', v_ok, 'locks_in_place', v_triggers, 'roles_able_to_edit', v_writers, 'entries', v_rows);
end $$;

-- ===========================================================================
-- 8. Email outbox (sent by the app through Microsoft Graph)
-- ===========================================================================

-- Take up to p_limit queued emails to send, with what the sender needs to know.
create or replace function public.email_claim(p_key text, p_limit int default 25) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare v_firm jsonb := coalesce(private.setting('firm'), '{}'); v_mail jsonb := coalesce(private.setting('email'), '{}');
        v_emails jsonb;
begin
  perform private.require_job(p_key);
  -- An email stuck in 'sending' for 10 minutes (the sender stopped) goes back to the queue.
  update public.email_log set status = 'queued' where status = 'sending' and claimed_at < now() - interval '10 minutes';
  if not private.setting_on('integrations', 'email', true) then
    return jsonb_build_object('enabled', false, 'emails', '[]'::jsonb);
  end if;
  with picked as (
    select id from public.email_log where status = 'queued' order by created_at limit greatest(1, least(p_limit, 50))
    for update skip locked
  ), upd as (
    update public.email_log e set status = 'sending', claimed_at = now(), attempts = e.attempts + 1
    from picked where e.id = picked.id
    returning e.*
  )
  select coalesce(jsonb_agg(jsonb_build_object(
    'id', u.id, 'to', to_jsonb(u.to_addresses), 'cc', to_jsonb(coalesce(u.cc_addresses, '{}')), 'subject', u.subject,
    'template', u.template, 'related_entity', u.related_entity, 'related_id', u.related_id, 'body', u.body_html,
    'names', (select coalesce(jsonb_object_agg(lower(p.email), p.full_name), '{}') from public.profiles p
              where lower(p.email) = any(u.to_addresses || coalesce(u.cc_addresses, '{}'))))
    order by u.created_at), '[]') into v_emails from upd u;
  return jsonb_build_object(
    'enabled', true,
    'mailbox', nullif(btrim(v_firm ->> 'mailbox'), ''),
    'firm', jsonb_build_object('name', v_firm ->> 'name', 'description', v_firm ->> 'description', 'city', v_firm ->> 'city'),
    'app_url', private.setting('jobs') ->> 'app_url',
    'demo_addresses', coalesce(v_mail ->> 'demo_addresses', 'log_only'),
    'redirect_to', nullif(btrim(v_mail ->> 'redirect_to'), ''),
    'emails', v_emails);
end $$;

create or replace function public.email_mark(p_key text, p_id uuid, p_status text, p_error text, p_delivered_to text[], p_note text)
returns void
language plpgsql security definer set search_path = '' as $$
begin
  perform private.require_job(p_key);
  if p_status not in ('sent', 'failed', 'skipped', 'queued') then raise exception 'Bad status %', p_status; end if;
  update public.email_log set status = p_status, error = left(p_error, 1000), delivered_to = p_delivered_to,
         delivery_note = left(p_note, 500), sent_at = case when p_status = 'sent' then now() else sent_at end
  where id = p_id and status = 'sending';
end $$;

-- "Send again" for a failed email (Admin, from the Email Log).
create or replace function public.email_retry(p_id uuid) returns void
language plpgsql security definer set search_path = '' as $$
begin
  if not private.is_admin() then raise exception 'Only the Admin can resend emails.' using errcode = '42501'; end if;
  update public.email_log set status = 'queued', error = null where id = p_id and status in ('failed', 'skipped');
end $$;

-- "Send test email" (Integrations): one email to an address the Admin types, through the
-- normal queue, so it shows in the Email Log like any other.
create or replace function public.queue_test_email(p_to text) returns void
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me();
begin
  if v_me.firm_role <> 'admin' then raise exception 'Only the Admin sends test emails.' using errcode = '42501'; end if;
  if coalesce(btrim(p_to), '') !~ '^[^@\s]+@[^@\s]+\.[^@\s]+$' then raise exception 'Enter a valid email address.' using errcode = 'P0001'; end if;
  insert into public.email_log (to_addresses, subject, template, related_entity, related_id, body_html, status)
  values (array[lower(btrim(p_to))], 'Nishpaksh test email', 'test', null, null,
          'This is a test email from Nishpaksh, sent by ' || v_me.full_name || ' through Microsoft 365. '
          || 'If you can read this, email from the compliance mailbox works.',
          'queued');
end $$;

-- ===========================================================================
-- 9. Annual campaign (S22) and Settings (S28)
-- ===========================================================================

create or replace function public.campaign_overview() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare v_fy text := private.current_fy(); v jsonb;
begin
  if not private.is_admin() then raise exception 'Only the Admin sees the annual campaign.' using errcode = '42501'; end if;
  select jsonb_build_object(
    'fy', v_fy,
    'people', (select count(*) from public.profiles where status = 'active'),
    'requested', (select count(*) from public.declaration_requests r join public.profiles p on p.id = r.user_id and p.status = 'active'
                  where r.fy = v_fy and r.kind in ('annual', 'new_joiner') and r.status <> 'cancelled'),
    'submitted', (select count(*) from public.declaration_requests r join public.profiles p on p.id = r.user_id and p.status = 'active'
                  where r.fy = v_fy and r.kind in ('annual', 'new_joiner') and r.status = 'submitted'),
    'launched_on', (select min(created_at) from public.declaration_requests where fy = v_fy and kind = 'annual'),
    'due_on', (select max(due_on) from public.declaration_requests where fy = v_fy and kind = 'annual' and status <> 'cancelled'),
    'version', (select v.version_no from public.questionnaire_versions v join public.questionnaires q on q.id = v.questionnaire_id
                where q.kind = 'annual' and v.status = 'published' limit 1),
    'last_reminder_run', (select max(started_at) from public.jobs_runs where job = 'reminders' and status = 'ok'),
    'not_cleared', coalesce((select jsonb_agg(x order by x ->> 'order_key') from (
        select jsonb_build_object('request_id', r.id, 'user_id', p.id, 'name', p.full_name, 'designation', p.designation,
          'kind', r.kind, 'due_on', r.due_on, 'last_reminded_on', r.last_reminded_on, 'escalation_level', r.escalation_level,
          'order_key', lpad((100000 - ((now() at time zone 'Asia/Kolkata')::date - r.due_on))::text, 6, '0') || p.full_name) as x
        from public.declaration_requests r join public.profiles p on p.id = r.user_id and p.status = 'active'
        where r.fy = v_fy and r.kind in ('annual', 'new_joiner') and r.status = 'pending') s), '[]'),
    'not_requested', coalesce((select jsonb_agg(jsonb_build_object('user_id', p.id, 'name', p.full_name, 'designation', p.designation)
        order by p.full_name) from public.profiles p where p.status = 'active'
        and not exists (select 1 from public.declaration_requests r where r.user_id = p.id and r.fy = v_fy
                        and r.kind in ('annual', 'new_joiner') and r.status <> 'cancelled')), '[]')
  ) into v;
  return v;
end $$;

-- Save Settings. Only the listed keys and fields; each is checked.
create or replace function public.save_settings(p jsonb) returns void
language plpgsql security definer set search_path = '' as $$
declare v_me public.profiles := private.me(); v jsonb; d text; n int;
begin
  if v_me.firm_role <> 'admin' then raise exception 'Only the Admin changes Settings.' using errcode = '42501'; end if;

  if p ? 'firm' then
    v := p -> 'firm';
    if coalesce(btrim(v ->> 'name'), '') = '' then raise exception 'Enter the firm name.' using errcode = 'P0001'; end if;
    if coalesce(btrim(v ->> 'mailbox'), '') <> '' and btrim(v ->> 'mailbox') !~ '^[^@\s]+@[^@\s]+\.[^@\s]+$' then
      raise exception 'The compliance mailbox must be an email address.' using errcode = 'P0001';
    end if;
    update public.settings set value = value || jsonb_build_object(
      'name', btrim(v ->> 'name'), 'city', btrim(coalesce(v ->> 'city', '')), 'mailbox', lower(btrim(coalesce(v ->> 'mailbox', ''))),
      'frn', btrim(coalesce(v ->> 'frn', ''))), updated_at = now(), updated_by = v_me.id
    where key = 'firm';
  end if;

  if p ? 'annual_due' then
    d := p ->> 'annual_due';
    if d !~ '^(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$' then raise exception 'Choose the annual due date.' using errcode = 'P0001'; end if;
    update public.settings set value = value || jsonb_build_object('annual_due', d), updated_at = now(), updated_by = v_me.id
    where key = 'financial_year';
  end if;

  if p ? 'due_days' then
    foreach d in array array['new_joiner', 'engagement'] loop
      n := (p -> 'due_days' ->> d)::int;
      if n is null or n < 1 or n > 60 then raise exception 'Days to submit must be between 1 and 60.' using errcode = 'P0001'; end if;
    end loop;
    update public.settings set value = value || jsonb_build_object(
      'new_joiner', (p -> 'due_days' ->> 'new_joiner')::int, 'engagement', (p -> 'due_days' ->> 'engagement')::int),
      updated_at = now(), updated_by = v_me.id
    where key = 'due_days';
  end if;

  if p ? 'reminders' then
    v := p -> 'reminders';
    update public.settings set value = jsonb_build_object(
      'at_issue', coalesce((v ->> 'at_issue')::boolean, true),
      'days_before_due', coalesce((select jsonb_agg(x::int order by x::int desc) from jsonb_array_elements_text(v -> 'days_before_due') x
                                   where x::int between 1 and 60), '[]'::jsonb),
      'on_due_date', coalesce((v ->> 'on_due_date')::boolean, true),
      'every_days_after_due', greatest(0, least(30, coalesce((v ->> 'every_days_after_due')::int, 0))),
      'escalate_engagement_partner_after_days', nullif(v ->> 'escalate_engagement_partner_after_days', '')::int,
      'escalate_risk_partner_after_days', nullif(v ->> 'escalate_risk_partner_after_days', '')::int),
      updated_at = now(), updated_by = v_me.id
    where key = 'reminders';
  end if;

  if p ? 'risk_partner_label' then
    if coalesce(btrim(p ->> 'risk_partner_label'), '') = '' or length(btrim(p ->> 'risk_partner_label')) > 40 then
      raise exception 'Enter a label of up to 40 characters.' using errcode = 'P0001';
    end if;
    update public.settings set value = to_jsonb(btrim(p ->> 'risk_partner_label')), updated_at = now(), updated_by = v_me.id
    where key = 'risk_partner_label';
  end if;

  if p ? 'retention_years' then
    n := (p ->> 'retention_years')::int;
    if n is null or n < 7 or n > 20 then raise exception 'Retention must be between 7 and 20 years.' using errcode = 'P0001'; end if;
    update public.settings set value = to_jsonb(n), updated_at = now(), updated_by = v_me.id where key = 'retention_years';
  end if;

  if p ? 'disclaimer' then
    if coalesce(btrim(p ->> 'disclaimer'), '') = '' then raise exception 'The disclaimer cannot be empty.' using errcode = 'P0001'; end if;
    update public.settings set value = to_jsonb(btrim(p ->> 'disclaimer')), updated_at = now(), updated_by = v_me.id where key = 'disclaimer';
  end if;

  if p ? 'integrations' then
    update public.settings set value = value || jsonb_strip_nulls(jsonb_build_object(
      'microsoft_sign_in', (p -> 'integrations' ->> 'microsoft_sign_in')::boolean,
      'email', (p -> 'integrations' ->> 'email')::boolean,
      'entra_sync', (p -> 'integrations' ->> 'entra_sync')::boolean)), updated_at = now(), updated_by = v_me.id
    where key = 'integrations';
  end if;

  if p ? 'email' then
    v := p -> 'email';
    if (v ->> 'demo_addresses') not in ('log_only', 'redirect') then raise exception 'Choose how demo addresses are handled.' using errcode = 'P0001'; end if;
    if v ->> 'demo_addresses' = 'redirect' and coalesce(btrim(v ->> 'redirect_to'), '') !~ '^[^@\s]+@[^@\s]+\.[^@\s]+$' then
      raise exception 'Enter the inbox that receives demo emails.' using errcode = 'P0001';
    end if;
    update public.settings set value = jsonb_build_object('demo_addresses', v ->> 'demo_addresses',
      'redirect_to', nullif(lower(btrim(coalesce(v ->> 'redirect_to', ''))), '')), updated_at = now(), updated_by = v_me.id
    where key = 'email';
  end if;
end $$;

-- What the Settings and Integrations screens show about scheduled jobs.
create or replace function public.jobs_overview() returns jsonb
language plpgsql stable security definer set search_path = '' as $$
declare v_sched jsonb := '[]';
begin
  if not private.is_admin() then raise exception 'Only the Admin sees scheduled jobs.' using errcode = '42501'; end if;
  if exists (select 1 from pg_namespace where nspname = 'cron') then
    execute $q$select coalesce(jsonb_agg(jsonb_build_object('name', jobname, 'schedule', schedule, 'active', active)), '[]')
               from cron.job where jobname like 'nishpaksh-%'$q$ into v_sched;
  end if;
  return jsonb_build_object(
    'scheduler', v_sched,
    'last', coalesce((select jsonb_object_agg(job, jsonb_build_object('started_at', started_at, 'status', status,
                        'result', result, 'started_by', started_by))
                      from (select distinct on (job) * from public.jobs_runs order by job, started_at desc) j), '{}'),
    'queued_emails', (select count(*) from public.email_log where status in ('queued', 'sending')));
end $$;

-- ===========================================================================
-- 10. pg_cron + pg_net schedule (Supabase). Skipped where the extensions are missing.
-- ===========================================================================
do $$
begin
  begin
    create extension if not exists pg_net;
  exception when others then raise notice 'pg_net not available here (%)', sqlerrm;
  end;
  begin
    create extension if not exists pg_cron;
  exception when others then raise notice 'pg_cron not available here (%)', sqlerrm;
  end;
end $$;

create or replace function private.job_call(p_jobs text[]) returns bigint
language plpgsql security definer set search_path = '' as $$
declare v_url text := private.setting('jobs') ->> 'app_url'; v_id bigint;
begin
  if v_url is null or not exists (select 1 from pg_namespace where nspname = 'net') then return null; end if;
  execute 'select net.http_post(url := $1, body := $2, headers := $3, timeout_milliseconds := 55000)'
    into v_id
    using rtrim(v_url, '/') || '/api/jobs/run', jsonb_build_object('jobs', to_jsonb(p_jobs)),
          jsonb_build_object('content-type', 'application/json', 'x-job-key', (select key from private.job_secret));
  return v_id;
end $$;
revoke all on function private.job_call(text[]) from public, anon, authenticated;

do $$
begin
  if exists (select 1 from pg_namespace where nspname = 'cron') then
    -- Emails go out within a minute (the app is only called when something is waiting).
    perform cron.schedule('nishpaksh-email-outbox', '* * * * *',
      $c$select private.job_call(array['email_outbox']) where exists (select 1 from public.email_log where status = 'queued')$c$);
    -- Microsoft 365 joiners and leavers: every 15 minutes.
    perform cron.schedule('nishpaksh-entra-sync', '*/15 * * * *', $c$select private.job_call(array['entra_sync'])$c$);
    -- Reminders, escalations and the quarterly prompt: daily 09:00 IST (03:30 UTC).
    perform cron.schedule('nishpaksh-reminders', '30 3 * * *', $c$select private.job_call(array['reminders', 'quarterly_prompt'])$c$);
    -- Nightly holdings match (02:00 IST) and audit-log check (03:00 IST).
    perform cron.schedule('nishpaksh-holdings-match', '30 20 * * *', $c$select private.job_call(array['holdings_match'])$c$);
    perform cron.schedule('nishpaksh-audit-check', '30 21 * * *', $c$select private.job_call(array['audit_check'])$c$);
  end if;
end $$;

-- ===========================================================================
-- Audit trail and grants
-- ===========================================================================
create trigger quarterly_prompts_audit after insert or update or delete on public.quarterly_prompts
  for each row execute function private.write_audit_log();

do $$
declare f text;
begin
  -- Signed-in people (each function checks the caller itself).
  foreach f in array array[
    'public.remind_request(uuid)', 'public.entra_sign_in()', 'public.people_overview()',
    'public.set_person_role(uuid, text, boolean, boolean, boolean)', 'public.add_person(text, text, text, text, text)',
    'public.email_retry(uuid)', 'public.queue_test_email(text)', 'public.campaign_overview()', 'public.save_settings(jsonb)', 'public.jobs_overview()']
  loop
    execute format('revoke all on function %s from public, anon', f);
    execute format('grant execute on function %s to authenticated', f);
  end loop;
  -- Jobs: called by the scheduler through the app without a session (the job key is the
  -- credential), or by the Admin's "Run now".
  foreach f in array array[
    'public.job_begin(text, text)', 'public.job_end(text, uuid, boolean, jsonb)', 'public.job_reminders(text)',
    'public.job_sync_entra(text, jsonb)', 'public.job_quarterly_prompt(text, boolean)', 'public.job_match_holdings(text)',
    'public.job_audit_check(text)', 'public.email_claim(text, int)',
    'public.email_mark(text, uuid, text, text, text[], text)']
  loop
    execute format('revoke all on function %s from public', f);
    execute format('grant execute on function %s to anon, authenticated', f);
  end loop;
end $$;

revoke all on all functions in schema private from public;
grant execute on all functions in schema private to authenticated;
revoke all on function private.job_call(text[]) from authenticated;
