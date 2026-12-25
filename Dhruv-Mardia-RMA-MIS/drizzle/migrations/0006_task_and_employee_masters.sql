alter table public.task_type_standards add column if not exists code text unique, add column if not exists form text, add column if not exists frequency text, add column if not exists notes text,
  add column if not exists updated_at timestamptz default now(), add column if not exists updated_by uuid;
alter table public.compliance_items add column if not exists notes text, add column if not exists updated_at timestamptz default now(), add column if not exists updated_by uuid;
alter table public.profiles add column if not exists emp_code text unique, add column if not exists date_of_joining date,
  add column if not exists status text not null default 'active', add column if not exists date_of_leaving date,
  add column if not exists updated_at timestamptz default now(), add column if not exists updated_by uuid;
alter table public.profiles add constraint profiles_status_chk check (status in ('active','left'));

update public.profiles p set emp_code = 'RMA' || lpad(x.n::text, 3, '0')
from (select id, row_number() over (order by full_name, id) n from public.profiles) x where x.id = p.id and p.emp_code is null;

create or replace function public.stamp_updated() returns trigger language plpgsql security definer set search_path = public as $$
begin new.updated_at := now(); new.updated_by := auth.uid(); return new; end $$;
create trigger stamp_updated before insert or update on public.compliance_items for each row execute function public.stamp_updated();
create trigger stamp_updated before insert or update on public.task_type_standards for each row execute function public.stamp_updated();
create trigger stamp_updated before insert or update on public.profiles for each row execute function public.stamp_updated();

drop policy if exists "head write own team" on public.compliance_items;
drop policy if exists "partner or own head write" on public.task_type_standards;
create policy "partner write" on public.task_type_standards for all to authenticated using ((select public.is_partner())) with check ((select public.is_partner()));
create policy "partner insert" on public.profiles for insert to authenticated with check ((select public.is_partner()));
create policy "partner insert" on public.user_roles for insert to authenticated with check ((select public.is_partner()));
create policy "partner update" on public.user_roles for update to authenticated using ((select public.is_partner())) with check ((select public.is_partner()));
create policy "partner delete" on public.user_roles for delete to authenticated using ((select public.is_partner()));
grant insert, update, delete on public.user_roles to authenticated;
grant insert on public.profiles to authenticated;

do $$
declare d text;
begin
  d := pg_get_functiondef('public.scorecard(date)'::regprocedure);
  execute replace(d, 'where public.can_see_staff(p.id) and not', 'where p.status = ''active'' and public.can_see_staff(p.id) and not');
  d := pg_get_functiondef('public.suggest_assignees(uuid)'::regprocedure);
  execute replace(d, 'where p.team_id = t.team_id and', 'where p.status = ''active'' and p.team_id = t.team_id and');
  d := pg_get_functiondef('public.team_free_this_week(uuid)'::regprocedure);
  execute replace(d, 'where p.team_id = _team and', 'where p.status = ''active'' and p.team_id = _team and');
end $$;