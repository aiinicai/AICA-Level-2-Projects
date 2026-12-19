-- Nishpaksh — core schema (DEVELOPMENT_PLAN.md §4)
-- Every table in the data model. Row-Level Security is switched on in the next
-- migration; the append-only audit trail is in the one after.

create extension if not exists pgcrypto with schema extensions;

-- Helper schema for functions that RLS policies call. Not exposed through the API.
create schema if not exists private;

-- ---------------------------------------------------------------------------
-- People
-- ---------------------------------------------------------------------------
create table public.profiles (
  id                  uuid primary key references auth.users (id),
  full_name           text not null,
  email               text not null unique,
  designation         text,
  office              text,
  firm_role           text not null check (firm_role in ('admin', 'partner', 'manager', 'staff')),
  is_risk_partner     boolean not null default false,
  is_managing_partner boolean not null default false,
  is_eqcr_eligible    boolean not null default false,
  auth_source         text not null default 'demo' check (auth_source in ('entra', 'demo')),
  entra_object_id     text unique,
  status              text not null default 'active' check (status in ('active', 'inactive')),
  joined_on           date not null default current_date,
  left_on             date,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now(),
  -- Flags only make sense on partners.
  constraint flags_need_partner check (
    (not is_risk_partner and not is_managing_partner) or firm_role = 'partner'
  )
);
comment on table public.profiles is 'One row per person in the firm. id = Supabase auth user id.';

create table public.settings (
  key        text primary key,
  value      jsonb not null,
  updated_at timestamptz not null default now(),
  updated_by uuid references public.profiles (id)
);
comment on table public.settings is 'Firm-wide configuration: Risk Partner label, FY dates, reminders, retention, disclaimer.';

-- ---------------------------------------------------------------------------
-- Market data
-- ---------------------------------------------------------------------------
create table public.isin_master (
  isin         text primary key check (isin ~ '^IN[A-Z0-9]{10}$'),
  company_name text not null,
  symbol       text,
  series       text,
  listed_on    date,
  face_value   numeric,
  source       text not null default 'nse' check (source in ('nse', 'demo')),
  loaded_on    timestamptz not null default now()
);
comment on table public.isin_master is 'NSE equity list (EQUITY_L.csv) plus illustrative ISINs of the fictional listed clients (source = demo).';
create index isin_master_name_idx on public.isin_master (lower(company_name));

-- ---------------------------------------------------------------------------
-- Clients and engagements
-- ---------------------------------------------------------------------------
create table public.client_groups (
  id         uuid primary key default gen_random_uuid(),
  name       text not null unique,
  created_at timestamptz not null default now()
);

create table public.clients (
  id                uuid primary key default gen_random_uuid(),
  name              text not null,
  name_normalised   text generated always as (
    regexp_replace(
      regexp_replace(lower(name), '\m(ltd|limited|pvt|private|llp|the|and|co)\M', '', 'g'),
      '[^a-z0-9]', '', 'g')
  ) stored,
  cin               text unique,
  pan               text unique,
  is_listed         boolean not null default false,
  is_pie            boolean not null default false,
  status            text not null default 'active' check (status in ('prospect', 'active', 'inactive')),
  group_id          uuid references public.client_groups (id),
  group_relation    text check (group_relation in ('parent', 'subsidiary', 'associate')),
  client_partner_id uuid references public.profiles (id),
  proposed_services text[],
  created_by        uuid references public.profiles (id),
  converted_on      date,
  created_at        timestamptz not null default now(),
  constraint group_needs_relation check ((group_id is null) = (group_relation is null))
);
create unique index clients_name_normalised_key on public.clients (name_normalised);

create table public.client_isins (
  client_id uuid not null references public.clients (id) on delete cascade,
  isin      text not null references public.isin_master (isin),
  primary key (client_id, isin)
);
create index client_isins_isin_idx on public.client_isins (isin);

create table public.engagement_types (
  id                                  smallint generated always as identity primary key,
  name                                text not null unique,
  is_assurance                        boolean not null default false,
  is_prohibited_nas_for_audit_clients boolean not null default false,
  sort_order                          smallint not null default 0
);

create sequence public.engagement_code_seq start 100;

create table public.engagements (
  id                    uuid primary key default gen_random_uuid(),
  code                  text not null unique
                        default ('ENG-' || lpad(nextval('public.engagement_code_seq')::text, 4, '0')),
  client_id             uuid not null references public.clients (id),
  type_id               smallint not null references public.engagement_types (id),
  period                text not null check (period ~ '^FY \d{4}-\d{2}$'),
  title                 text not null,
  engagement_partner_id uuid not null references public.profiles (id),
  partner_start_year    smallint,
  status                text not null default 'draft' check (status in ('draft', 'active', 'completed', 'rejected')),
  created_by            uuid references public.profiles (id),
  rolled_forward_from   uuid references public.engagements (id),
  created_at            timestamptz not null default now()
);
create index engagements_client_idx on public.engagements (client_id);

create table public.engagement_members (
  id              uuid primary key default gen_random_uuid(),
  engagement_id   uuid not null references public.engagements (id),
  user_id         uuid not null references public.profiles (id),
  engagement_role text not null check (engagement_role in ('engagement_partner', 'manager', 'senior', 'article', 'eqcr')),
  added_by        uuid references public.profiles (id),
  added_on        timestamptz not null default now(),
  removed_on      timestamptz
);
-- One live membership per person per engagement (this also stops an EQCR being on the team — R18).
create unique index engagement_members_live_key
  on public.engagement_members (engagement_id, user_id) where removed_on is null;
create index engagement_members_user_idx on public.engagement_members (user_id) where removed_on is null;

-- ---------------------------------------------------------------------------
-- Questionnaires
-- ---------------------------------------------------------------------------
create table public.questionnaires (
  id    uuid primary key default gen_random_uuid(),
  kind  text not null unique check (kind in ('annual', 'engagement', 'prospect')),
  title text not null
);

create table public.questionnaire_versions (
  id                     uuid primary key default gen_random_uuid(),
  questionnaire_id       uuid not null references public.questionnaires (id),
  version_no             smallint not null,
  status                 text not null default 'draft' check (status in ('draft', 'pending_approval', 'published', 'retired')),
  drafted_by             uuid references public.profiles (id),
  approved_by            uuid references public.profiles (id),
  published_on           timestamptz,
  requires_redeclaration boolean not null default false,
  change_note            text,
  created_at             timestamptz not null default now(),
  unique (questionnaire_id, version_no)
);
-- Only one published version per questionnaire at a time.
create unique index questionnaire_versions_one_published
  on public.questionnaire_versions (questionnaire_id) where status = 'published';

create table public.questions (
  id                 uuid primary key default gen_random_uuid(),
  version_id         uuid not null references public.questionnaire_versions (id) on delete cascade,
  section_no         smallint not null,
  section_title      text not null,
  order_no           smallint not null,
  code               text not null,
  text               text not null,
  help_text          text,
  type               text not null check (type in ('yes_no_na', 'short_text', 'long_text', 'date', 'dropdown',
                                                  'holdings_table', 'file_upload', 'undertaking', 'affirmation')),
  options            jsonb,
  is_required        boolean not null default true,
  trigger_answer     text,
  parent_question_id uuid references public.questions (id),
  show_if_answer     text,
  code_of_ethics_ref text,
  ref_verified       boolean not null default false,
  is_locked          boolean not null default false,
  unique (version_id, code)
);

-- ---------------------------------------------------------------------------
-- Declarations
-- ---------------------------------------------------------------------------
create table public.declaration_requests (
  id               uuid primary key default gen_random_uuid(),
  kind             text not null check (kind in ('annual', 'new_joiner', 'engagement', 'prospect', 'change')),
  user_id          uuid not null references public.profiles (id),
  engagement_id    uuid references public.engagements (id),
  client_id        uuid references public.clients (id),
  fy               text not null check (fy ~ '^FY \d{4}-\d{2}$'),
  due_on           date not null,
  status           text not null default 'pending' check (status in ('pending', 'submitted', 'cancelled')),
  created_by       uuid references public.profiles (id),
  created_at       timestamptz not null default now(),
  last_reminded_on date,
  escalation_level smallint not null default 0,
  constraint engagement_request_needs_engagement check (kind <> 'engagement' or engagement_id is not null),
  constraint prospect_request_needs_client check (kind <> 'prospect' or client_id is not null)
);
-- One open annual request per person per FY (R27).
create unique index declaration_requests_one_annual
  on public.declaration_requests (user_id, fy) where kind in ('annual', 'new_joiner') and status <> 'cancelled';
create index declaration_requests_user_idx on public.declaration_requests (user_id);

create table public.declarations (
  id           uuid primary key default gen_random_uuid(),
  request_id   uuid not null references public.declaration_requests (id),
  user_id      uuid not null references public.profiles (id),
  version_id   uuid not null references public.questionnaire_versions (id),
  submitted_at timestamptz not null default now(),
  ip_address   inet,
  has_conflict boolean not null default false,
  sha256       text not null unique check (sha256 ~ '^[0-9a-f]{64}$'),
  pdf_path     text
);
create index declarations_user_idx on public.declarations (user_id);

create table public.declaration_answers (
  id                     uuid primary key default gen_random_uuid(),
  declaration_id         uuid not null references public.declarations (id),
  question_id            uuid not null references public.questions (id),
  question_text_snapshot text not null,
  answer                 jsonb,
  comment                text,
  unique (declaration_id, question_id)
);

-- ---------------------------------------------------------------------------
-- Holdings
-- ---------------------------------------------------------------------------
create table public.holdings (
  id           uuid primary key default gen_random_uuid(),
  user_id      uuid not null references public.profiles (id),
  holder       text not null check (holder in ('self', 'spouse', 'dependant')),
  isin         text not null references public.isin_master (isin),
  company_name text not null,
  quantity     numeric not null check (quantity > 0),
  as_of        date not null,
  status       text not null default 'held' check (status in ('held', 'divested')),
  source       text not null default 'manual' check (source in ('manual', 'excel', 'cas')),
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now()
);
create index holdings_user_idx on public.holdings (user_id);
create index holdings_isin_idx on public.holdings (isin) where status = 'held';

create table public.holdings_snapshots (
  declaration_id uuid primary key references public.declarations (id),
  holdings       jsonb not null
);

-- ---------------------------------------------------------------------------
-- Conflicts and overrides
-- ---------------------------------------------------------------------------
create table public.conflicts (
  id             uuid primary key default gen_random_uuid(),
  user_id        uuid not null references public.profiles (id),
  client_id      uuid not null references public.clients (id),
  engagement_id  uuid references public.engagements (id),
  declaration_id uuid references public.declarations (id),
  source         text not null check (source in ('holding', 'answer')),
  isin           text references public.isin_master (isin),
  question_id    uuid references public.questions (id),
  status         text not null default 'pending_review' check (status in (
                   'pending_review', 'clarification_requested', 'approved_with_safeguards',
                   'disqualified', 'resolved_divested', 'recheck_required')),
  opened_on      timestamptz not null default now(),
  closed_on      timestamptz,
  constraint holding_conflict_needs_isin check (source <> 'holding' or isin is not null),
  constraint answer_conflict_needs_question check (source <> 'answer' or question_id is not null)
);
create index conflicts_user_idx on public.conflicts (user_id);
create index conflicts_client_idx on public.conflicts (client_id);

create table public.conflict_events (
  id          uuid primary key default gen_random_uuid(),
  conflict_id uuid not null references public.conflicts (id),
  action      text not null check (action in ('opened', 'notified', 'clarification_requested', 'resubmitted',
                                              'recommendation', 'safeguard_approved', 'disqualified',
                                              'divestment_submitted', 'divested', 'recheck', 'override')),
  by_user     uuid references public.profiles (id),
  notes       text,
  safeguards  jsonb,
  proof_path  text,
  at          timestamptz not null default now()
);
create index conflict_events_conflict_idx on public.conflict_events (conflict_id, at);

create table public.overrides (
  id            uuid primary key default gen_random_uuid(),
  kind          text not null check (kind in ('access_block', 'team_picker', 'prohibited_nas')),
  user_id       uuid references public.profiles (id),
  engagement_id uuid references public.engagements (id),
  target        jsonb,
  reason        text not null check (char_length(btrim(reason)) >= 20),
  by_user       uuid not null references public.profiles (id),
  at            timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- Logs
-- ---------------------------------------------------------------------------
create table public.email_log (
  id             uuid primary key default gen_random_uuid(),
  to_addresses   text[] not null,
  cc_addresses   text[],
  subject        text not null,
  template       text not null,
  related_entity text,
  related_id     text,
  body_html      text,
  status         text not null default 'queued' check (status in ('queued', 'sent', 'failed', 'stubbed')),
  error          text,
  created_at     timestamptz not null default now(),
  sent_at        timestamptz
);

create table public.audit_log (
  id        bigint generated always as identity primary key,
  at        timestamptz not null default now(),
  actor_id  uuid,
  action    text not null,
  entity    text not null,
  entity_id text,
  before    jsonb,
  after     jsonb
);
create index audit_log_entity_idx on public.audit_log (entity, entity_id);
create index audit_log_at_idx on public.audit_log (at desc);

create table public.jobs_runs (
  id          uuid primary key default gen_random_uuid(),
  job         text not null,
  started_at  timestamptz not null default now(),
  finished_at timestamptz,
  status      text not null default 'running' check (status in ('running', 'ok', 'failed')),
  result      jsonb
);

-- ---------------------------------------------------------------------------
-- Housekeeping triggers
-- ---------------------------------------------------------------------------
create or replace function private.touch_updated_at() returns trigger
language plpgsql set search_path = '' as $$
begin
  new.updated_at := now();
  return new;
end $$;

create trigger profiles_touch before update on public.profiles
  for each row execute function private.touch_updated_at();
create trigger holdings_touch before update on public.holdings
  for each row execute function private.touch_updated_at();
