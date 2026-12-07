-- MSME Compliance Hub · 0010 e-mail + password sign-in (replaces magic links on the Free plan's e-mail limits)

alter table public.app_user add column if not exists must_change_password boolean not null default false;

insert into public.app_setting (key, value, description) values
  ('allowed_email_domains', '["starcement.co.in"]', 'Only these e-mail domains can have Hub accounts. Empty list = any domain.')
on conflict (key) do nothing;

create or replace function public.me() returns jsonb
language sql stable security definer set search_path = public as $$
  select coalesce((select jsonb_build_object('id', id, 'email', email, 'full_name', full_name, 'role', role,
                          'company_codes', company_codes, 'plants', plants, 'active', active,
                          'must_change_password', must_change_password)
                     from public.app_user where id = auth.uid()),
                  jsonb_build_object('id', auth.uid(), 'active', false))
$$;

-- called by the app right after the user sets a new password
create or replace function public.password_changed() returns void
language sql security definer set search_path = public as $$
  update public.app_user set must_change_password = false, updated_at = now() where id = auth.uid()
$$;
grant execute on function public.password_changed() to authenticated;
revoke execute on function public.password_changed() from anon, public;

-- block accounts outside the company domains (applies to self sign-up and admin-created users)
create or replace function app.check_email_domain() returns trigger
language plpgsql security definer set search_path = public as $$
declare doms jsonb := coalesce(app.setting('allowed_email_domains'), '[]'::jsonb);
begin
  if jsonb_array_length(doms) > 0
     and not exists (select 1 from jsonb_array_elements_text(doms) d
                      where lower(split_part(new.email, '@', 2)) = lower(d)) then
    raise exception 'Only company e-mail addresses (%) can use the MSME Compliance Hub',
      (select string_agg(d, ', ') from jsonb_array_elements_text(doms) d);
  end if;
  return new;
end $$;

drop trigger if exists check_email_domain on auth.users;
create trigger check_email_domain before insert on auth.users
  for each row execute function app.check_email_domain();
