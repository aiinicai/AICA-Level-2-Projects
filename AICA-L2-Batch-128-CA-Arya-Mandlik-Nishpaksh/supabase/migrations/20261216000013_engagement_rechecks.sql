-- Migration 13: engagement_overview() also returns how many team members are "Re-check required"
-- (R8), so the readiness chip on lists can say "1 conflict, 1 re-check" instead of counting a
-- re-check as a conflict. `conflicts` keeps its old meaning (conflict + disqualified + recheck),
-- so screens built before this migration keep working.
-- The return type changes, so the function is dropped and created again. Nothing in the
-- database depends on it; the app calls it through the API only.

drop function if exists public.engagement_overview();

create function public.engagement_overview()
returns table (id uuid, code text, client_id uuid, client_name text, is_pie boolean, type_name text, period text,
               title text, status text, ep_status text, engagement_partner text, eqcr text,
               team_size int, cleared int, safeguards int, conflicts int, clarifications int, declared int, rechecks int)
language sql stable security definer set search_path = '' as $$
  select g.id, g.code, c.id, c.name, c.is_pie, t.name, g.period, g.title, g.status, g.ep_status,
         private.name_of(g.engagement_partner_id),
         (select private.name_of(m.user_id) from public.engagement_members m
           where m.engagement_id = g.id and m.engagement_role = 'eqcr' and m.removed_on is null),
         s.n, s.cleared, s.safeguards, s.conflicts, s.clar, s.declared, s.rechecks
  from public.engagements g
  join public.clients c on c.id = g.client_id
  join public.engagement_types t on t.id = g.type_id
  cross join lateral (
    select count(*)::int as n,
           count(*) filter (where st = 'cleared')::int as cleared,
           count(*) filter (where st = 'safeguards')::int as safeguards,
           count(*) filter (where st in ('conflict', 'disqualified', 'recheck'))::int as conflicts,
           count(*) filter (where st = 'clarification')::int as clar,
           count(*) filter (where st in ('cleared', 'safeguards', 'conflict', 'disqualified', 'recheck', 'clarification'))::int as declared,
           count(*) filter (where st = 'recheck')::int as rechecks
    from (select private.member_status(m.user_id, g.id) as st from public.engagement_members m
          where m.engagement_id = g.id and m.removed_on is null) x) s
  where private.can_see_engagement(g.id)
  order by g.period desc, g.code
$$;

revoke all on function public.engagement_overview() from public, anon;
grant execute on function public.engagement_overview() to authenticated;
