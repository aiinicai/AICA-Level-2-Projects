-- Nishpaksh — Row-Level Security (defence in depth, DEVELOPMENT_PLAN.md §3 and §5)
--
-- The Next.js server checks every permission first (lib/rules). These policies are
-- the second wall: even a bug in the app cannot show a person data their role does
-- not allow. Write policies for later features are added in the phase that builds
-- them; until then those tables are read-only through the API and written only by
-- server code using the service role.

-- ---------------------------------------------------------------------------
-- Helper functions (security definer so they can read profiles without recursion)
-- ---------------------------------------------------------------------------
create or replace function private.my_profile() returns public.profiles
language sql stable security definer set search_path = '' as $$
  select p.* from public.profiles p where p.id = auth.uid() and p.status = 'active'
$$;

create or replace function private.is_admin() returns boolean
language sql stable security definer set search_path = '' as $$
  select coalesce((select p.firm_role = 'admin' from public.profiles p
                   where p.id = auth.uid() and p.status = 'active'), false)
$$;

create or replace function private.is_partner() returns boolean
language sql stable security definer set search_path = '' as $$
  select coalesce((select p.firm_role = 'partner' from public.profiles p
                   where p.id = auth.uid() and p.status = 'active'), false)
$$;

create or replace function private.is_risk_partner() returns boolean
language sql stable security definer set search_path = '' as $$
  select coalesce((select p.is_risk_partner from public.profiles p
                   where p.id = auth.uid() and p.status = 'active'), false)
$$;

-- True when the signed-in person may see engagement e: Admin and Risk Partner see
-- all; everyone else sees engagements they lead (EP), review (EQCR) or work on.
create or replace function private.can_see_engagement(e uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select private.is_admin() or private.is_risk_partner()
      or exists (select 1 from public.engagements g
                 where g.id = e and (g.engagement_partner_id = auth.uid() or g.created_by = auth.uid()))
      or exists (select 1 from public.engagement_members m
                 where m.engagement_id = e and m.user_id = auth.uid() and m.removed_on is null)
$$;

-- True when the signed-in person leads (EP or EQCR) any live engagement that `person` works on.
-- This is the "partner's team" of DEVELOPMENT_PLAN.md §1.
create or replace function private.leads_team_of(person uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (
    select 1
    from public.engagement_members mine
    join public.engagement_members theirs
      on theirs.engagement_id = mine.engagement_id and theirs.removed_on is null
    where mine.user_id = auth.uid() and mine.removed_on is null
      and mine.engagement_role in ('engagement_partner', 'eqcr', 'manager')
      and theirs.user_id = person)
$$;

revoke all on function private.my_profile(), private.is_admin(), private.is_partner(),
  private.is_risk_partner(), private.can_see_engagement(uuid), private.leads_team_of(uuid) from public;
grant usage on schema private to authenticated;
grant execute on function private.my_profile(), private.is_admin(), private.is_partner(),
  private.is_risk_partner(), private.can_see_engagement(uuid), private.leads_team_of(uuid) to authenticated;

-- ---------------------------------------------------------------------------
-- Switch RLS on everywhere. Nothing is readable until a policy allows it.
-- ---------------------------------------------------------------------------
alter table public.profiles               enable row level security;
alter table public.settings               enable row level security;
alter table public.isin_master            enable row level security;
alter table public.client_groups          enable row level security;
alter table public.clients                enable row level security;
alter table public.client_isins           enable row level security;
alter table public.engagement_types       enable row level security;
alter table public.engagements            enable row level security;
alter table public.engagement_members     enable row level security;
alter table public.questionnaires         enable row level security;
alter table public.questionnaire_versions enable row level security;
alter table public.questions              enable row level security;
alter table public.declaration_requests   enable row level security;
alter table public.declarations           enable row level security;
alter table public.declaration_answers    enable row level security;
alter table public.holdings               enable row level security;
alter table public.holdings_snapshots     enable row level security;
alter table public.conflicts              enable row level security;
alter table public.conflict_events        enable row level security;
alter table public.overrides              enable row level security;
alter table public.email_log              enable row level security;
alter table public.audit_log              enable row level security;
alter table public.jobs_runs              enable row level security;

-- The anonymous (signed-out) role gets nothing at all.
revoke all on all tables in schema public from anon;

-- ---------------------------------------------------------------------------
-- Directory and reference data: readable by every signed-in person
-- ---------------------------------------------------------------------------
create policy profiles_read on public.profiles for select to authenticated using (true);

create policy settings_read  on public.settings for select to authenticated using (true);
create policy settings_admin on public.settings for all to authenticated
  using (private.is_admin()) with check (private.is_admin());

create policy isin_master_read on public.isin_master for select to authenticated using (true);
create policy engagement_types_read on public.engagement_types for select to authenticated using (true);
create policy client_groups_read on public.client_groups for select to authenticated using (true);
create policy questionnaires_read on public.questionnaires for select to authenticated using (true);
create policy questionnaire_versions_read on public.questionnaire_versions for select to authenticated using (true);
create policy questions_read on public.questions for select to authenticated using (true);

-- ---------------------------------------------------------------------------
-- Clients: active/inactive clients are visible to all signed-in people.
-- Prospects are visible to the creating partner, every partner (all partners are
-- asked to declare — R24) and the Risk Partner. Admin sees counts only (through a
-- server-side report), never prospect rows.
-- ---------------------------------------------------------------------------
create policy clients_read on public.clients for select to authenticated using (
  status <> 'prospect' or created_by = auth.uid() or private.is_partner() or private.is_risk_partner()
);
create policy client_isins_read on public.client_isins for select to authenticated using (
  exists (select 1 from public.clients c where c.id = client_id)  -- inherits clients_read
);

-- ---------------------------------------------------------------------------
-- Engagements
-- ---------------------------------------------------------------------------
create policy engagements_read on public.engagements for select to authenticated
  using (private.can_see_engagement(id));
create policy engagement_members_read on public.engagement_members for select to authenticated
  using (private.can_see_engagement(engagement_id));

-- ---------------------------------------------------------------------------
-- Declarations: own, Admin, Risk Partner; engagement declarations also by people
-- who can see that engagement (EP / EQCR / manager), per §5.
-- ---------------------------------------------------------------------------
create policy declaration_requests_read on public.declaration_requests for select to authenticated using (
  user_id = auth.uid() or private.is_admin() or private.is_risk_partner()
  or (engagement_id is not null and private.can_see_engagement(engagement_id))
  or (kind in ('annual', 'new_joiner') and private.leads_team_of(user_id))
);
create policy declarations_read on public.declarations for select to authenticated using (
  user_id = auth.uid() or private.is_admin() or private.is_risk_partner()
  or exists (select 1 from public.declaration_requests r
             where r.id = request_id and r.engagement_id is not null
               and private.can_see_engagement(r.engagement_id))
);
create policy declaration_answers_read on public.declaration_answers for select to authenticated using (
  exists (select 1 from public.declarations d where d.id = declaration_id)  -- inherits declarations_read
);

-- ---------------------------------------------------------------------------
-- Holdings (R35): readable only by the owner, the Admin and the Risk Partner.
-- Partners and managers see conflict details, never the holdings register.
-- ---------------------------------------------------------------------------
create policy holdings_read on public.holdings for select to authenticated using (
  user_id = auth.uid() or private.is_admin() or private.is_risk_partner()
);
create policy holdings_insert_own on public.holdings for insert to authenticated
  with check (user_id = auth.uid());
create policy holdings_update_own on public.holdings for update to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy holdings_delete_own on public.holdings for delete to authenticated
  using (user_id = auth.uid());

create policy holdings_snapshots_read on public.holdings_snapshots for select to authenticated using (
  exists (select 1 from public.declarations d
          where d.id = declaration_id
            and (d.user_id = auth.uid() or private.is_admin() or private.is_risk_partner()))
);

-- ---------------------------------------------------------------------------
-- Conflicts: the person, Admin, Risk Partner, and those who can see the engagement.
-- ---------------------------------------------------------------------------
create policy conflicts_read on public.conflicts for select to authenticated using (
  user_id = auth.uid() or private.is_admin() or private.is_risk_partner()
  or (engagement_id is not null and private.can_see_engagement(engagement_id))
  or exists (select 1 from public.engagements g
             where g.client_id = conflicts.client_id and private.can_see_engagement(g.id)
               and (g.engagement_partner_id = auth.uid()))
);
create policy conflict_events_read on public.conflict_events for select to authenticated using (
  exists (select 1 from public.conflicts c where c.id = conflict_id)  -- inherits conflicts_read
);

-- ---------------------------------------------------------------------------
-- Overrides, logs: Admin and Risk Partner only.
-- ---------------------------------------------------------------------------
create policy overrides_read on public.overrides for select to authenticated
  using (private.is_admin() or private.is_risk_partner());
create policy email_log_read on public.email_log for select to authenticated
  using (private.is_admin());
create policy audit_log_read on public.audit_log for select to authenticated
  using (private.is_admin() or private.is_risk_partner());
create policy jobs_runs_read on public.jobs_runs for select to authenticated
  using (private.is_admin());

-- ---------------------------------------------------------------------------
-- Business-rule guards that must hold whoever writes
-- ---------------------------------------------------------------------------

-- R4: only a Risk Partner can record an override.
create or replace function private.check_override_by_risk_partner() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if not exists (select 1 from public.profiles p
                 where p.id = new.by_user and p.is_risk_partner and p.status = 'active') then
    raise exception 'Only the Risk Partner can record an override' using errcode = '42501';
  end if;
  return new;
end $$;
create trigger overrides_risk_partner_only before insert on public.overrides
  for each row execute function private.check_override_by_risk_partner();

-- R16 / evidence: conflict events, overrides and submitted declarations are never edited or deleted.
create or replace function private.reject_change() returns trigger
language plpgsql set search_path = '' as $$
begin
  raise exception '% rows cannot be changed or deleted (append-only record)', tg_table_name
    using errcode = '42501';
end $$;

create trigger conflict_events_append_only before update or delete on public.conflict_events
  for each row execute function private.reject_change();
create trigger overrides_append_only before update or delete on public.overrides
  for each row execute function private.reject_change();
create trigger declaration_answers_append_only before update or delete on public.declaration_answers
  for each row execute function private.reject_change();
create trigger holdings_snapshots_append_only before update or delete on public.holdings_snapshots
  for each row execute function private.reject_change();

-- A submitted declaration is immutable; the only allowed change is attaching its PDF once.
create or replace function private.declaration_immutable() returns trigger
language plpgsql set search_path = '' as $$
begin
  if tg_op = 'DELETE' then
    raise exception 'Declarations cannot be deleted' using errcode = '42501';
  end if;
  if old.pdf_path is null and new.pdf_path is not null
     and (to_jsonb(new) - 'pdf_path') = (to_jsonb(old) - 'pdf_path') then
    return new;
  end if;
  raise exception 'A submitted declaration cannot be changed; submit an updated declaration instead'
    using errcode = '42501';
end $$;
create trigger declarations_immutable before update or delete on public.declarations
  for each row execute function private.declaration_immutable();
