create type public.app_role as enum ('admin', 'organiser');

create table public.user_roles (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  role public.app_role not null,
  email text not null default '',
  created_at timestamptz not null default now(),
  unique (user_id, role)
);
grant select, delete on public.user_roles to authenticated;
grant all on public.user_roles to service_role;
alter table public.user_roles enable row level security;

create or replace function public.has_role(_user_id uuid, _role public.app_role)
returns boolean language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.user_roles where user_id = _user_id and role = _role)
$$;
revoke execute on function public.has_role(uuid, public.app_role) from public, anon;
grant execute on function public.has_role(uuid, public.app_role) to authenticated, service_role;

create or replace function public.is_organiser()
returns boolean language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.user_roles where user_id = auth.uid())
$$;
revoke execute on function public.is_organiser() from public, anon;
grant execute on function public.is_organiser() to authenticated, service_role;

create policy "Organisers read roles" on public.user_roles for select to authenticated
  using (user_id = (select auth.uid()) or (select public.is_organiser()));
create policy "Admin removes helpers" on public.user_roles for delete to authenticated
  using ((select public.has_role((select auth.uid()), 'admin')) and role <> 'admin');

create table public.organiser_allowlist (
  email text primary key,
  created_at timestamptz not null default now()
);
grant select, insert, delete on public.organiser_allowlist to authenticated;
grant all on public.organiser_allowlist to service_role;
alter table public.organiser_allowlist enable row level security;
create policy "Organisers read allowlist" on public.organiser_allowlist for select to authenticated
  using ((select public.is_organiser()));
create policy "Admin adds to allowlist" on public.organiser_allowlist for insert to authenticated
  with check ((select public.has_role((select auth.uid()), 'admin')));
create policy "Admin removes from allowlist" on public.organiser_allowlist for delete to authenticated
  using ((select public.has_role((select auth.uid()), 'admin')));

create or replace function public.claim_organiser_role()
returns text language plpgsql security definer set search_path = public as $$
declare
  uid uuid := auth.uid();
  em text;
  r public.app_role;
begin
  if uid is null then return null; end if;
  select role into r from public.user_roles where user_id = uid order by role limit 1;
  if found then return r::text; end if;
  perform pg_advisory_xact_lock(hashtext('claim_organiser_role'));
  select lower(email) into em from auth.users where id = uid and email_confirmed_at is not null;
  if em is null then return null; end if;
  if not exists (select 1 from public.user_roles) then
    insert into public.user_roles (user_id, role, email) values (uid, 'admin', em);
    return 'admin';
  end if;
  if exists (select 1 from public.organiser_allowlist where email = em) then
    insert into public.user_roles (user_id, role, email) values (uid, 'organiser', em);
    return 'organiser';
  end if;
  return null;
end $$;
revoke execute on function public.claim_organiser_role() from public, anon;
grant execute on function public.claim_organiser_role() to authenticated, service_role;

create table public.settings (
  id boolean primary key default true check (id),
  wedding_code text not null default 'CHANGE-ME-2026',
  whatsapp_group_link text not null default '',
  parking_notes text not null default '',
  allergy_note text not null default 'Allergies or special needs? Tell the help desk.',
  updated_at timestamptz not null default now()
);

create table public.guests (
  id uuid primary key default gen_random_uuid(),
  known_name text not null,
  official_name text not null default '',
  family text not null default '',
  room text not null default '',
  room_type text not null default '',
  stays text[] not null default array['','','',''] check (array_length(stays, 1) = 4),
  is_sample boolean not null default false,
  created_at timestamptz not null default now()
);

create table public.events (
  id uuid primary key default gen_random_uuid(),
  day date not null,
  start_time text not null default '',
  end_time text not null default '',
  title text not null,
  place text not null default '',
  notes text not null default '',
  map_url text not null default '',
  is_sample boolean not null default false,
  created_at timestamptz not null default now()
);
create index events_day_idx on public.events (day, start_time);

create table public.announcements (
  id uuid primary key default gen_random_uuid(),
  title text not null default '',
  body text not null,
  audience text not null default 'everyone' check (audience in ('everyone', 'transport')),
  is_sample boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index announcements_audience_idx on public.announcements (audience, created_at desc);

create table public.guest_sessions (
  id uuid primary key default gen_random_uuid(),
  token_hash text not null unique,
  created_at timestamptz not null default now()
);
grant all on public.guest_sessions to service_role;
alter table public.guest_sessions enable row level security;

create table public.transport_signups (
  id uuid primary key default gen_random_uuid(),
  session_id uuid not null unique references public.guest_sessions(id) on delete cascade,
  guest_id uuid references public.guests(id) on delete set null,
  traveller_name text not null default '',
  party_size integer not null default 1 check (party_size between 1 and 30),
  whatsapp text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index transport_signups_guest_id_idx on public.transport_signups (guest_id);

create table public.meals (
  id uuid primary key default gen_random_uuid(),
  tab text not null,
  title text not null,
  time_text text not null default '',
  place text not null default '',
  note text not null default '',
  courses jsonb not null default '[]'::jsonb,
  file_path text,
  file_name text,
  sort integer not null default 0,
  is_sample boolean not null default false,
  created_at timestamptz not null default now()
);

create table public.info_sections (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  kind text not null default 'text' check (kind in ('text', 'contacts', 'list', 'faq')),
  body text not null default '',
  items jsonb not null default '[]'::jsonb,
  sort integer not null default 0,
  is_sample boolean not null default false,
  created_at timestamptz not null default now()
);

create table public.getting_there (
  key text primary key check (key in ('resort', 'venue')),
  name text not null default '',
  address text not null default '',
  maps_url text not null default '',
  is_sample boolean not null default false
);

create table public.room_positions (
  room text primary key,
  x numeric not null check (x between 0 and 100),
  y numeric not null check (y between 0 and 100),
  is_sample boolean not null default false
);

create table public.feedback (
  id uuid primary key default gen_random_uuid(),
  name text not null default '',
  message text not null,
  is_read boolean not null default false,
  created_at timestamptz not null default now()
);
create index feedback_created_idx on public.feedback (created_at desc);

grant select, insert, update, delete on public.settings, public.guests, public.events, public.announcements,
  public.transport_signups, public.meals, public.info_sections, public.getting_there, public.room_positions,
  public.feedback to authenticated;
grant all on public.settings, public.guests, public.events, public.announcements,
  public.transport_signups, public.meals, public.info_sections, public.getting_there, public.room_positions,
  public.feedback to service_role;

alter table public.settings enable row level security;
alter table public.guests enable row level security;
alter table public.events enable row level security;
alter table public.announcements enable row level security;
alter table public.transport_signups enable row level security;
alter table public.meals enable row level security;
alter table public.info_sections enable row level security;
alter table public.getting_there enable row level security;
alter table public.room_positions enable row level security;
alter table public.feedback enable row level security;

create policy "Organisers manage settings" on public.settings for all to authenticated
  using ((select public.is_organiser())) with check ((select public.is_organiser()));
create policy "Organisers manage guests" on public.guests for all to authenticated
  using ((select public.is_organiser())) with check ((select public.is_organiser()));
create policy "Organisers manage events" on public.events for all to authenticated
  using ((select public.is_organiser())) with check ((select public.is_organiser()));
create policy "Organisers manage announcements" on public.announcements for all to authenticated
  using ((select public.is_organiser())) with check ((select public.is_organiser()));
create policy "Organisers manage transport signups" on public.transport_signups for all to authenticated
  using ((select public.is_organiser())) with check ((select public.is_organiser()));
create policy "Organisers manage meals" on public.meals for all to authenticated
  using ((select public.is_organiser())) with check ((select public.is_organiser()));
create policy "Organisers manage info sections" on public.info_sections for all to authenticated
  using ((select public.is_organiser())) with check ((select public.is_organiser()));
create policy "Organisers manage getting there" on public.getting_there for all to authenticated
  using ((select public.is_organiser())) with check ((select public.is_organiser()));
create policy "Organisers manage room positions" on public.room_positions for all to authenticated
  using ((select public.is_organiser())) with check ((select public.is_organiser()));
create policy "Organisers manage feedback" on public.feedback for all to authenticated
  using ((select public.is_organiser())) with check ((select public.is_organiser()));

create policy "Organisers manage wedding files" on storage.objects for all to authenticated
  using (bucket_id = 'wedding-files' and (select public.is_organiser()))
  with check (bucket_id = 'wedding-files' and (select public.is_organiser()));

create or replace function public.clear_sample_data()
returns void language plpgsql security definer set search_path = public as $$
begin
  if not public.is_organiser() then raise exception 'Not allowed'; end if;
  delete from public.guests where is_sample = true;
  delete from public.events where is_sample = true;
  delete from public.announcements where is_sample = true;
  delete from public.meals where is_sample = true;
  delete from public.info_sections where is_sample = true;
  delete from public.room_positions where is_sample = true;
  update public.getting_there set name = '', address = '', maps_url = '', is_sample = false where is_sample = true;
  update public.settings set parking_notes = '' where parking_notes like 'Sample note:%';
end $$;
revoke execute on function public.clear_sample_data() from public, anon;
grant execute on function public.clear_sample_data() to authenticated, service_role;

create or replace function public.replace_guests(_guests jsonb, _positions jsonb default null)
returns integer language plpgsql security definer set search_path = public as $$
declare n integer;
begin
  if not public.is_organiser() then raise exception 'Not allowed'; end if;
  delete from public.guests where id is not null;
  insert into public.guests (known_name, official_name, family, room, room_type, stays)
  select g->>'known', coalesce(g->>'official', ''), coalesce(g->>'family', ''), coalesce(g->>'room', ''),
         coalesce(g->>'roomType', ''),
         array(select jsonb_array_elements_text(g->'stays'))
  from jsonb_array_elements(_guests) as g;
  get diagnostics n = row_count;
  if _positions is not null then
    delete from public.room_positions where room is not null;
    insert into public.room_positions (room, x, y)
    select p->>'room', (p->>'x')::numeric, (p->>'y')::numeric
    from jsonb_array_elements(_positions) as p
    on conflict (room) do update set x = excluded.x, y = excluded.y;
  end if;
  return n;
end $$;
revoke execute on function public.replace_guests(jsonb, jsonb) from public, anon;
grant execute on function public.replace_guests(jsonb, jsonb) to authenticated, service_role;

insert into public.settings (id, parking_notes) values
  (true, 'Sample note: guest parking is in the car parking area beside reception. Please tell the help desk your vehicle number on arrival.');

insert into public.guests (known_name, official_name, family, room, room_type, stays, is_sample) values
  ('Anu (sample)', 'Anu Sample Menon', 'Menon (sample)', '214', 'Pool Cottage', array['214','214','214','214'], true),
  ('Ravi (sample)', 'Ravi Sample Menon', 'Menon (sample)', '214', 'Pool Cottage', array['214','214','214','214'], true),
  ('Meera (sample)', 'Meera Sample Menon', 'Menon (sample)', '214', 'Pool Cottage', array['214','214','214','214'], true),
  ('George (sample)', 'George Sample Thomas', 'Thomas (sample)', '205', 'Superior Room', array['205','205','205','205'], true),
  ('Susan (sample)', 'Susan Sample Thomas', 'Thomas (sample)', '205', 'Superior Room', array['205','205','205','205'], true),
  ('Tina (sample)', 'Tina Sample Thomas', 'Thomas (sample)', '205', 'Superior Room', array['205','205','205','211'], true),
  ('Jacob (sample)', 'Jacob Sample Varghese', 'Varghese (sample)', '211', 'Garden Cottage', array['211','211','211','211'], true),
  ('Leela (sample)', 'Leela Sample Varghese', 'Varghese (sample)', '211', 'Garden Cottage', array['','211','211','211'], true),
  ('Mathew (sample)', 'Mathew Sample Kurian', 'Kurian (sample)', '101', 'Lake Side Cottage', array['101','101','',''], true),
  ('Rose (sample)', 'Rose Sample Kurian', 'Kurian (sample)', '101', 'Lake Side Cottage', array['101','101','',''], true);

insert into public.events (day, start_time, end_time, title, place, notes, is_sample) values
  ('2026-12-19', '14:00', '', 'Check-in and welcome drink (sample)', 'Reception', 'Rooms are ready from 2 pm.', true),
  ('2026-12-19', '19:30', '22:00', 'Family welcome dinner (sample)', 'Lawn', 'Dress code: smart casual.', true),
  ('2026-12-20', '07:30', '', 'Transport leaves for the wedding (sample)', 'Reception', 'Only for guests who asked for transport.', true),
  ('2026-12-20', '10:00', '11:30', 'Wedding ceremony (sample)', 'Wedding venue', 'Dress code: traditional or formal.', true),
  ('2026-12-20', '12:30', '15:00', 'Wedding lunch (sample)', 'Banquet Hall', '', true),
  ('2026-12-21', '10:30', '', 'Backwater boat ride (sample)', 'Boat jetty', 'Dress code: casual. Bring a hat.', true),
  ('2026-12-21', '19:00', '22:30', 'Music evening (sample)', 'Garden Hall', 'Dress code: festive.', true),
  ('2026-12-22', '09:00', '', 'Farewell breakfast (sample)', 'Amaara Restaurant', '', true),
  ('2026-12-22', '17:00', '', 'Sunset tea (sample)', 'Sunset view point', 'Dress code: casual.', true);

insert into public.announcements (title, body, audience, is_sample) values
  ('Welcome (sample)', 'This is a sample announcement. Organisers can post updates here for everyone.', 'everyone', true);

insert into public.meals (tab, title, time_text, place, note, courses, sort, is_sample) values
  ('Breakfast', 'Breakfast buffet (sample)', '7:30 am to 10:00 am, every day', 'Amaara Restaurant', 'Included in your stay',
   '[{"name":"Kerala favourites","dishes":[{"name":"Appam with vegetable stew","veg":true},{"name":"Puttu and kadala curry","veg":true},{"name":"Egg roast","veg":false}]},{"name":"Continental","dishes":[{"name":"Toast, butter and jam","veg":true},{"name":"Fresh fruit","veg":true}]}]', 0, true),
  ('20 Dec', 'Wedding lunch (sample)', '12:30 pm', 'Banquet Hall', '',
   '[{"name":"Starters","dishes":[{"name":"Banana fritters","veg":true},{"name":"Chicken cutlet","veg":false}]},{"name":"Main course","dishes":[{"name":"Vegetable biryani","veg":true},{"name":"Fish molee","veg":false},{"name":"Beef fry","veg":false}]},{"name":"Dessert","dishes":[{"name":"Palada payasam","veg":true}]}]', 1, true),
  ('21 Dec', 'Music evening dinner (sample)', '8:00 pm', 'Garden Hall', '',
   '[{"name":"Starters","dishes":[{"name":"Paneer tikka","veg":true},{"name":"Prawn fry","veg":false}]},{"name":"Main course","dishes":[{"name":"Dal and chapati","veg":true},{"name":"Chicken curry","veg":false}]},{"name":"Dessert","dishes":[{"name":"Ice cream","veg":true}]}]', 2, true);

insert into public.info_sections (title, kind, body, items, sort, is_sample) values
  ('Help desk', 'contacts', 'Sample numbers. Tap to call.', '[{"label":"Organiser one (sample)","value":"+91 00000 00001"},{"label":"Organiser two (sample)","value":"+91 00000 00002"}]', 0, true),
  ('Check-in and check-out', 'list', '', '[{"label":"Check-in","value":"19 Dec, from 2:00 pm (sample)"},{"label":"Check-out","value":"23 Dec, by 11:00 am (sample)"}]', 1, true),
  ('Dress code by event', 'list', '', '[{"label":"Welcome dinner","value":"Smart casual (sample)"},{"label":"Wedding ceremony","value":"Traditional or formal (sample)"},{"label":"Music evening","value":"Festive (sample)"}]', 2, true),
  ('Wi-Fi', 'list', '', '[{"label":"Network","value":"Resort-Guest (sample)"},{"label":"Password","value":"ask at reception (sample)"}]', 3, true),
  ('Facilities', 'text', 'Sample text: swimming pool 7 am to 7 pm, spa by appointment, kayaking from the lakeside.', '[]', 4, true),
  ('FAQs', 'faq', '', '[{"label":"Is breakfast included? (sample)","value":"Yes, every morning at the restaurant."},{"label":"Who do I call if I am lost? (sample)","value":"Call the help desk numbers above."}]', 5, true);

insert into public.getting_there (key, name, address, maps_url, is_sample) values
  ('resort', 'Nihara Resort and Spa', 'Kadamakudy, Kochi, Kerala, India (placeholder address)', '', true),
  ('venue', 'Wedding venue (placeholder)', 'Address to be confirmed', '', true);

insert into public.room_positions (room, x, y, is_sample) values
  ('205', 76.5, 22.5, true), ('211', 44.5, 14.5, true), ('214', 24.0, 21.0, true);
