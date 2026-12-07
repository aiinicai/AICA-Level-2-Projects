-- MSME Compliance Hub · 0011 plant units (LUMS, GGU, SGU, CGU …) for user scope and reporting

alter table public.plant add column if not exists unit text;
create index if not exists plant_unit_idx on public.plant (unit);
alter table public.app_user add column if not exists units text[];

-- first-cut unit from the SAP plant name; the ADMIN reviews/changes it under Administration → Plants & units
create or replace function app.guess_unit(p_company text, p_code text, p_name text) returns text
language sql immutable set search_path = public, pg_temp as $$
  select case
    when p_company = '1014' then 'RPCPL'
    when p_company = '1015' then 'KC(I)PL'
    when p_company = '1016' then 'SSBSL'
    else (select case
            when p_code ~ '^[BC]' then pfx || '-OFFICES'
            when p_code in ('P001','P005','P101','P102','P104','P106','P107','P108') then pfx || '-LUMS'
            when p_code in ('P002','P004','P103') then pfx || '-GGU'
            when p_code in ('P003','P105') then pfx || '-SGU'
            when p_code = 'P701' then pfx || '-GHY'
            when p_code = 'P703' then pfx || '-CGU'
            when upper(p_name) ~ '(^|[^A-Z])(LUMS|LMS)([^A-Z]|$)' then pfx || '-LUMS'
            when upper(p_name) ~ '(^|[^A-Z])GGU([^A-Z]|$)' then pfx || '-GGU'
            when upper(p_name) ~ '(^|[^A-Z])SGU([^A-Z]|$)' then pfx || '-SGU'
            when upper(p_name) ~ '(^|[^A-Z])CGU([^A-Z]|$)' then pfx || '-CGU'
            else null end
          from (select case p_company when '1010' then 'SCL' when '1011' then 'SCML' when '1017' then 'SCNEL'
                                      else p_company end as pfx) x)
  end
$$;

update public.plant set unit = app.guess_unit(company_code, plant_code, name) where unit is null;

-- scope: a user sees a plant if it is in their plant list OR its unit is in their unit list
create or replace function app.can_see(p_company text, p_plant text) returns boolean
language sql stable security definer set search_path = public as $$
  select app.is_system() or exists (
    select 1 from public.app_user u
    where u.id = auth.uid() and u.active
      and (u.company_codes is null or cardinality(u.company_codes) = 0 or p_company = any(u.company_codes))
      and (   (coalesce(cardinality(u.plants), 0) = 0 and coalesce(cardinality(u.units), 0) = 0)
           or p_plant is null
           or p_plant = any(u.plants)
           or (coalesce(cardinality(u.units), 0) > 0
               and exists (select 1 from public.plant pl where pl.plant_code = p_plant and pl.unit = any(u.units)))))
$$;

-- user_upsert gains p_units (old signature dropped so named-argument calls stay unambiguous)
drop function if exists public.user_upsert(text, text, text, text[], text[], boolean);
create or replace function public.user_upsert(p_email text, p_full_name text, p_role text,
  p_company_codes text[] default null, p_plants text[] default null, p_active boolean default true,
  p_units text[] default null)
returns uuid language plpgsql security definer set search_path = public as $$
declare v_id uuid; v_auth uuid; bad text;
begin
  perform app.require_role('ADMIN');
  if p_role not in ('ADMIN','APPROVER','AP','MDM','PLANT','VIEWER') then raise exception 'Unknown role %', p_role; end if;
  select x into bad from unnest(coalesce(p_units, '{}')) x
   where not exists (select 1 from public.plant where unit = x) limit 1;
  if bad is not null then raise exception 'Unknown unit %', bad; end if;
  select x into bad from unnest(coalesce(p_plants, '{}')) x
   where not exists (select 1 from public.plant where plant_code = x) limit 1;
  if bad is not null then raise exception 'Unknown plant code %', bad; end if;
  select id into v_auth from auth.users where lower(email) = lower(p_email) limit 1;
  insert into public.app_user (id, email, full_name, role, company_codes, plants, units, active)
  values (coalesce(v_auth, gen_random_uuid()), lower(p_email), p_full_name, p_role, p_company_codes, p_plants, p_units, p_active)
  on conflict (email) do update set full_name = excluded.full_name, role = excluded.role,
     company_codes = excluded.company_codes, plants = excluded.plants, units = excluded.units,
     active = excluded.active, updated_at = now()
  returning id into v_id;
  return v_id;
end $$;
grant execute on function public.user_upsert(text, text, text, text[], text[], boolean, text[]) to authenticated;
revoke execute on function public.user_upsert(text, text, text, text[], text[], boolean, text[]) from anon, public;

-- ADMIN: assign plants to a unit (new unit names allowed)
create or replace function public.plant_set_unit(p_plant_codes text[], p_unit text) returns int
language plpgsql security definer set search_path = public as $$
declare n int;
begin
  perform app.require_role('ADMIN');
  update public.plant set unit = nullif(upper(btrim(p_unit)), '') where plant_code = any(p_plant_codes);
  get diagnostics n = row_count;
  return n;
end $$;
grant execute on function public.plant_set_unit(text[], text) to authenticated;
revoke execute on function public.plant_set_unit(text[], text) from anon, public;

create or replace view public.plant_unit_v with (security_invoker = true) as
select p.unit, p.company_code, count(*)::int as plants
from public.plant p group by p.unit, p.company_code;
grant select on public.plant_unit_v to authenticated;

-- me() returns units too
create or replace function public.me() returns jsonb
language sql stable security definer set search_path = public as $$
  select coalesce((select jsonb_build_object('id', id, 'email', email, 'full_name', full_name, 'role', role,
                          'company_codes', company_codes, 'plants', plants, 'units', units, 'active', active,
                          'must_change_password', must_change_password)
                     from public.app_user where id = auth.uid()),
                  jsonb_build_object('id', auth.uid(), 'active', false))
$$;
