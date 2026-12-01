-- =====================================================================
--  LOCATION DIARY  -  Supabase database setup
--  Run this whole file ONCE in Supabase:  SQL Editor  ->  New query
--  -> paste everything -> Run.   It is safe to run again (it upgrades
--  functions and keeps your data).
-- =====================================================================

create extension if not exists pgcrypto with schema extensions;

-- ---------------------------------------------------------------------
-- 1. TABLES
-- ---------------------------------------------------------------------

-- User configuration (one row per user)
create table if not exists public.settings (
  user_id        uuid primary key default auth.uid() references auth.users(id) on delete cascade,
  mode           text not null default 'business'
                 check (mode in ('business','non_business','all_day','custom')),
  custom_days    int[] not null default '{0,1,2,3,4}',      -- 0 = Sunday ... 6 = Saturday
  custom_start   time not null default '08:00',
  custom_end     time not null default '17:00',
  custom_all_day boolean not null default false,
  distance_m     int not null default 2000 check (distance_m in (500,1000,2000)),
  halt_min       int not null default 5    check (halt_min in (5,10,15,30)),
  timezone       text not null default 'Asia/Muscat',
  updated_at     timestamptz not null default now()
);

-- The single registered Android phone (history of replaced phones is kept)
create table if not exists public.devices (
  id             uuid primary key default gen_random_uuid(),
  user_id        uuid not null references auth.users(id) on delete cascade,
  name           text not null default 'Android phone',
  secret_hash    text not null,
  active         boolean not null default true,
  registered_at  timestamptz not null default now(),
  last_seen_at   timestamptz,
  deactivated_at timestamptz
);
create unique index if not exists devices_one_active on public.devices(user_id) where active;

-- Coordinators
create table if not exists public.coordinators (
  id         bigint generated always as identity primary key,
  user_id    uuid not null default auth.uid() references auth.users(id) on delete cascade,
  name       text not null check (length(trim(name)) > 0),
  created_at timestamptz not null default now()
);

-- Destinations (places).  code = automatic identifier, label = readable name
create table if not exists public.places (
  id             bigint generated always as identity primary key,
  user_id        uuid not null references auth.users(id) on delete cascade,
  code           text not null,
  label          text,
  address        text,
  lat            double precision not null,
  lon            double precision not null,
  coordinator_id bigint references public.coordinators(id) on delete set null,
  created_at     timestamptz not null default now(),
  unique (user_id, code)
);
create index if not exists places_user on public.places(user_id);

-- Raw GPS points sent by the phone (never edited)
create table if not exists public.points (
  id          bigint generated always as identity primary key,
  user_id     uuid not null references auth.users(id) on delete cascade,
  device_id   uuid not null references public.devices(id) on delete cascade,
  captured_at timestamptz not null,
  lat         double precision not null,
  lon         double precision not null,
  acc         real,
  speed       real,
  tz          text not null,
  sess        text,                 -- tracking window "startMs-endMs"
  distance_m  int not null,         -- settings in force when captured
  halt_min    int not null,
  received_at timestamptz not null default now(),
  unique (device_id, captured_at)
);
create index if not exists points_user_time on public.points(user_id, captured_at);

-- Movement timeline (rebuilt automatically from points)
create table if not exists public.segments (
  id          bigint generated always as identity primary key,
  user_id     uuid not null references auth.users(id) on delete cascade,
  day         date not null,
  kind        text not null check (kind in ('halt','transit','stop','pending','unavailable')),
  start_at    timestamptz not null,
  end_at      timestamptz not null,
  place_id    bigint references public.places(id) on delete set null,
  to_place_id bigint references public.places(id) on delete set null,
  lat         double precision,
  lon         double precision,
  to_lat      double precision,
  to_lon      double precision,
  continued   boolean not null default false,
  ongoing     boolean not null default false,
  tz          text not null default 'Asia/Muscat'
);
alter table public.segments add column if not exists bridged boolean not null default false;  -- halt with phone-asleep gaps
create index if not exists segments_user_day on public.segments(user_id, day, start_at);
create index if not exists segments_place    on public.segments(place_id);

-- Oman occasions shown next to the date heading (editable in Table Editor)
create table if not exists public.holidays (
  day  date not null,
  name text not null,
  primary key (day, name)
);
insert into public.holidays(day, name) values
  ('2026-01-15','Accession Day of His Majesty the Sultan'),
  ('2026-01-18','Al Isra''a Wal Mi''raj'),
  ('2026-06-18','Islamic New Year'),
  ('2026-08-27','Prophet Muhammad''s Birthday'),
  ('2026-11-20','Oman National Day'),
  ('2026-11-25','National Day Holiday'),
  ('2026-11-26','National Day Holiday')
on conflict do nothing;

-- ---------------------------------------------------------------------
-- 2. SECURITY  (Row Level Security: you can only ever see your own rows)
-- ---------------------------------------------------------------------
alter table public.settings     enable row level security;
alter table public.devices      enable row level security;
alter table public.coordinators enable row level security;
alter table public.places       enable row level security;
alter table public.points       enable row level security;
alter table public.segments     enable row level security;
alter table public.holidays     enable row level security;

drop policy if exists own_settings on public.settings;
create policy own_settings on public.settings for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());

drop policy if exists own_devices on public.devices;
create policy own_devices on public.devices for select to authenticated
  using (user_id = auth.uid());

drop policy if exists own_coordinators on public.coordinators;
create policy own_coordinators on public.coordinators for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());

drop policy if exists own_places_read on public.places;
create policy own_places_read on public.places for select to authenticated
  using (user_id = auth.uid());
drop policy if exists own_places_update on public.places;
create policy own_places_update on public.places for update to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());

drop policy if exists own_points on public.points;
create policy own_points on public.points for select to authenticated
  using (user_id = auth.uid());

drop policy if exists own_segments on public.segments;
create policy own_segments on public.segments for select to authenticated
  using (user_id = auth.uid());

drop policy if exists read_holidays on public.holidays;
create policy read_holidays on public.holidays for select to authenticated using (true);

-- Nobody who is not logged in can touch any table directly
revoke all on public.settings, public.devices, public.coordinators, public.places,
              public.points, public.segments, public.holidays from anon;
-- Logged-in user: read-only on movement data; the device secret is never readable
revoke all on public.devices, public.points, public.segments from authenticated;
grant select (id, name, active, registered_at, last_seen_at, deactivated_at) on public.devices to authenticated;
grant select on public.points, public.segments to authenticated;
revoke insert, delete on public.places from authenticated;
grant select on public.places to authenticated;
grant update (label, address, coordinator_id) on public.places to authenticated;
grant select, insert, update, delete on public.settings, public.coordinators to authenticated;
grant select on public.holidays to authenticated;

-- ---------------------------------------------------------------------
-- 3. HELPER FUNCTIONS
-- ---------------------------------------------------------------------

-- Distance in metres between two coordinates (haversine)
create or replace function public.geo_dist(lat1 float8, lon1 float8, lat2 float8, lon2 float8)
returns float8 language sql immutable parallel safe as $$
  select 2 * 6371000 * asin(least(1, sqrt(
           power(sin(radians(lat2 - lat1) / 2), 2) +
           cos(radians(lat1)) * cos(radians(lat2)) * power(sin(radians(lon2 - lon1) / 2), 2))))
$$;

-- Settings of the logged-in user (creates the default row the first time)
create or replace function public.my_settings()
returns public.settings language plpgsql security invoker set search_path = public as $$
declare s public.settings;
begin
  if auth.uid() is null then raise exception 'NOT_LOGGED_IN'; end if;
  select * into s from public.settings where user_id = auth.uid();
  if not found then
    insert into public.settings(user_id) values (auth.uid())
    on conflict (user_id) do nothing;
    select * into s from public.settings where user_id = auth.uid();
  end if;
  return s;
end $$;

-- Keep updated_at current
create or replace function public.touch_settings() returns trigger language plpgsql as $$
begin new.updated_at := now(); return new; end $$;
drop trigger if exists settings_touch on public.settings;
create trigger settings_touch before update on public.settings
  for each row execute function public.touch_settings();

-- Settings as JSON for the phone
create or replace function public._config_json(p_user uuid)
returns jsonb language sql stable security definer set search_path = public as $$
  select jsonb_build_object(
    'mode', s.mode, 'custom_days', to_jsonb(s.custom_days),
    'custom_start', to_char(s.custom_start, 'HH24:MI'),
    'custom_end',   to_char(s.custom_end,   'HH24:MI'),
    'custom_all_day', s.custom_all_day,
    'distance_m', s.distance_m, 'halt_min', s.halt_min,
    'updated_at', s.updated_at)
  from public.settings s where s.user_id = p_user
$$;

-- Find the nearest known place within p_radius metres; optionally create one
create or replace function public._match_place(p_user uuid, p_lat float8, p_lon float8,
                                               p_radius float8, p_create boolean)
returns bigint language plpgsql security definer set search_path = public as $$
declare v bigint; n int; dlat float8 := p_radius / 111000.0;
begin
  select id into v from public.places
   where user_id = p_user
     and lat between p_lat - dlat and p_lat + dlat
     and geo_dist(lat, lon, p_lat, p_lon) <= p_radius
   order by geo_dist(lat, lon, p_lat, p_lon) limit 1;
  if v is null and p_create then
    select coalesce(max(substring(code from 5)::int), 0) + 1 into n
      from public.places where user_id = p_user and code ~ '^LOC-[0-9]+$';
    insert into public.places(user_id, code, lat, lon)
    values (p_user, 'LOC-' || lpad(n::text, 4, '0'), p_lat, p_lon)
    returning id into v;
  end if;
  return v;
end $$;

create or replace function public._add_seg(p_user uuid, p_day date, p_kind text,
     p_start timestamptz, p_end timestamptz, p_place bigint, p_to bigint,
     p_lat float8, p_lon float8, p_tlat float8, p_tlon float8, p_tz text,
     p_ongoing boolean default false)
returns bigint language plpgsql security definer set search_path = public as $$
declare v bigint;
begin
  if p_end <= p_start then return null; end if;
  insert into public.segments(user_id, day, kind, start_at, end_at, place_id, to_place_id,
                              lat, lon, to_lat, to_lon, tz, ongoing)
  values (p_user, p_day, p_kind, p_start, p_end, p_place, p_to,
          p_lat, p_lon, p_tlat, p_tlon, p_tz, p_ongoing)
  returning id into v;
  return v;
end $$;

-- ---------------------------------------------------------------------
-- 4. MOVEMENT DETECTION  (see docs/ALGORITHM.md for the full explanation)
-- ---------------------------------------------------------------------
-- Processes one continuous run of points (no data gap inside) and writes
-- transit / halt / stop / pending segments.  Returns the id of the last
-- segment written.
create or replace function public._process_run(
    p_user uuid, p_day date, p_tz text,
    t timestamptz[], la float8[], lo float8[], ac float8[], dd int[], hh int[],
    i0 int, i1 int, p_start timestamptz, p_live boolean)
returns bigint language plpgsql security definer set search_path = public as $$
declare
  i int; j int; k int; m int; a int; d int;
  dist float8; hmin interval; r float8; clat float8; clon float8;
  h_a int[] := '{}'; h_d int[] := '{}'; h_lat float8[] := '{}'; h_lon float8[] := '{}';
  h_r float8[] := '{}'; h_m float8[] := '{}';
  nh int; x int; best int; best_n int; step int; cnt int;
  cur_idx int; cur_time timestamptz; prev_place bigint; place bigint; origin bigint;
  seg_start timestamptz; last_seg bigint; v bigint; dest bigint;
  stop_r constant float8 := 100;  stop_min constant interval := interval '2 minutes';
begin
  -- (a) find halts.  From each point k: the user is "at" k while points stay within the
  --     core radius r of k.  Short trips away (shorter than the halting time, and never
  --     further than the distance threshold) do not end the stay.  The stay qualifies as a
  --     halt when it lasts at least the minimum halting time; arrival = the first point.
  i := i0;
  while i <= i1 loop
    dist := dd[i]; hmin := make_interval(mins => hh[i]);
    r := least(250, greatest(100, dist / 8.0));            -- "core" radius
    d := i; j := i + 1;
    while j <= i1 loop
      exit when geo_dist(la[i], lo[i], la[j], lo[j]) > dist;            -- left the area
      if geo_dist(la[i], lo[i], la[j], lo[j]) <= r + least(coalesce(ac[j], 0), 100) then
        d := j;                                                        -- still (or back) here
      else
        exit when t[j] - t[d] >= hmin;                                 -- away for too long
      end if;
      j := j + 1;
    end loop;
    if t[d] - t[i] >= hmin then
      select percentile_cont(0.5) within group (order by la[q]), percentile_cont(0.5) within group (order by lo[q])
        into clat, clon
        from generate_series(i, d) q
       where geo_dist(la[q], lo[q], la[i], lo[i]) <= r + least(coalesce(ac[q], 0), 100);
      a := i;
      nh := coalesce(array_length(h_a, 1), 0);
      -- same place again after a very short interruption -> merge
      if nh > 0 and geo_dist(h_lat[nh], h_lon[nh], clat, clon) <= r
         and t[a] - t[h_d[nh]] < hmin then
        h_d[nh] := d;
      else
        h_a := h_a || a; h_d := h_d || d; h_lat := h_lat || clat; h_lon := h_lon || clon;
        h_r := h_r || r; h_m := h_m || least(dist / 2.0, 1000);
      end if;
      i := d + 1;
    else
      i := i + 1;
    end if;
  end loop;

  -- (b) write the timeline
  nh := coalesce(array_length(h_a, 1), 0);
  cur_idx := i0; cur_time := coalesce(p_start, t[i0]); prev_place := null;
  for x in 1..nh loop
    place := _match_place(p_user, h_lat[x], h_lon[x], h_m[x], true);
    if h_a[x] > cur_idx then
      origin := coalesce(prev_place,
                 _match_place(p_user, la[cur_idx], lo[cur_idx], least(dd[cur_idx] / 2.0, 1000), true));
      -- transit, split around temporary stops
      seg_start := cur_time; k := cur_idx + 1;
      while k < h_a[x] loop
        m := k;
        while m + 1 < h_a[x] and geo_dist(la[k], lo[k], la[m+1], lo[m+1]) <= stop_r loop m := m + 1; end loop;
        if t[m] - t[k] >= stop_min then
          v := _add_seg(p_user, p_day, 'transit', seg_start, t[k], origin, place,
                        la[cur_idx], lo[cur_idx], h_lat[x], h_lon[x], p_tz);
          last_seg := coalesce(v, last_seg);
          v := _add_seg(p_user, p_day, 'stop', t[k], t[m],
                        _match_place(p_user, la[k], lo[k], least(dd[k] / 2.0, 1000), false), null,
                        la[k], lo[k], null, null, p_tz);
          last_seg := coalesce(v, last_seg);
          seg_start := t[m]; k := m + 1;
        else
          k := k + 1;
        end if;
      end loop;
      v := _add_seg(p_user, p_day, 'transit', seg_start, t[h_a[x]], origin, place,
                    la[cur_idx], lo[cur_idx], h_lat[x], h_lon[x], p_tz);
      last_seg := coalesce(v, last_seg);
      v := _add_seg(p_user, p_day, 'halt', t[h_a[x]], t[h_d[x]], place, null,
                    h_lat[x], h_lon[x], null, null, p_tz, p_live and h_d[x] = i1);
    else
      v := _add_seg(p_user, p_day, 'halt', cur_time, t[h_d[x]], place, null,
                    h_lat[x], h_lon[x], null, null, p_tz, p_live and h_d[x] = i1);
    end if;
    -- the phone slept during this halt (gaps of more than 10 minutes at the same place)
    if v is not null and exists (select 1 from generate_series(h_a[x], h_d[x] - 1) q
                                  where t[q+1] - t[q] > interval '10 minutes') then
      update public.segments set bridged = true where id = v;
    end if;
    last_seg := coalesce(v, last_seg);
    prev_place := place; cur_idx := h_d[x]; cur_time := t[h_d[x]];
  end loop;

  -- (c) tail after the last halt
  if cur_idx < i1 then
    origin := coalesce(prev_place,
               _match_place(p_user, la[cur_idx], lo[cur_idx], least(dd[cur_idx] / 2.0, 1000), true));
    k := i1;
    if p_live then
      -- is the user standing still at the end?  -> pending halt qualification
      r := least(250, greatest(100, dd[i1] / 8.0));
      while k - 1 > cur_idx and geo_dist(la[k-1], lo[k-1], la[i1], lo[i1]) <= r loop k := k - 1; end loop;
      if t[i1] - t[k] < interval '1 minute' then k := i1; end if;
    end if;
    dest := _match_place(p_user, la[k], lo[k], least(dd[k] / 2.0, 1000), false);
    if dest = origin then dest := null; end if;
    v := _add_seg(p_user, p_day, 'transit', cur_time, t[k], origin, dest,
                  la[cur_idx], lo[cur_idx], la[k], lo[k], p_tz, p_live and k = i1);
    last_seg := coalesce(v, last_seg);
    if k < i1 then
      v := _add_seg(p_user, p_day, 'pending', t[k], t[i1], dest, null, la[k], lo[k], null, null, p_tz, true);
      last_seg := coalesce(v, last_seg);
    end if;
  elsif nh = 0 and i0 = i1 then
    -- a single isolated point: nothing to classify yet
    null;
  end if;
  return last_seg;
end $$;

-- Rebuilds the whole timeline of one date from the raw points.
create or replace function public.rebuild_day(p_user uuid, p_day date)
returns int language plpgsql security definer set search_path = public as $$
declare
  rt timestamptz[]; rla float8[]; rlo float8[]; rac float8[]; rss text[]; rdd int[]; rhh int[]; rtz text[];
  t timestamptz[] := '{}'; la float8[] := '{}'; lo float8[] := '{}'; ac float8[] := '{}';
  ss text[] := '{}'; dd int[] := '{}'; hh int[] := '{}';
  n int; k int; s0 int; s1 int; r0 int; g int;
  tz text; day_start timestamptz; day_end timestamptz;
  w_start timestamptz; w_end timestamptz; live boolean; last_seg bigint; v bigint;
  gap constant interval := interval '10 minutes';
  bridge_max constant interval := interval '60 minutes';   -- longest sleep gap filled at the same place
  cnt int;
  first_seg public.segments; prev_seg public.segments; prev_cover timestamptz;
begin
  perform pg_advisory_xact_lock(hashtext('locdiary:' || p_user::text));
  delete from public.segments where user_id = p_user and day = p_day;

  select array_agg(captured_at order by captured_at), array_agg(lat order by captured_at),
         array_agg(lon order by captured_at), array_agg(acc order by captured_at),
         array_agg(coalesce(sess, '') order by captured_at), array_agg(distance_m order by captured_at),
         array_agg(halt_min order by captured_at), array_agg(p.tz order by captured_at)
    into rt, rla, rlo, rac, rss, rdd, rhh, rtz
    from public.points p
   where p.user_id = p_user
     and p.captured_at between p_day::timestamp - interval '2 days' and p_day::timestamp + interval '3 days'
     and (p.captured_at at time zone p.tz)::date = p_day
     and (p.acc is null or p.acc <= p.distance_m);
  n := coalesce(array_length(rt, 1), 0);
  if n = 0 then return 0; end if;
  tz := rtz[1];

  -- remove single-point GPS "spikes"
  for k in 1..n loop
    if k > 1 and k < n
       and geo_dist(rla[k-1], rlo[k-1], rla[k], rlo[k]) > rdd[k]
       and geo_dist(rla[k], rlo[k], rla[k+1], rlo[k+1]) > rdd[k]
       and geo_dist(rla[k-1], rlo[k-1], rla[k+1], rlo[k+1]) < rdd[k] / 2.0
       and rt[k+1] - rt[k-1] < interval '5 minutes' then
      continue;
    end if;
    t := t || rt[k]; la := la || rla[k]; lo := lo || rlo[k]; ac := ac || rac[k]::float8;
    ss := ss || rss[k]; dd := dd || rdd[k]; hh := hh || rhh[k];
  end loop;
  n := array_length(t, 1);

  day_start := p_day::timestamp at time zone tz;
  day_end   := (p_day + 1)::timestamp at time zone tz;

  -- each tracking window ("sess") is handled separately
  s0 := 1;
  while s0 <= n loop
    s1 := s0;
    while s1 + 1 <= n and ss[s1+1] = ss[s0] loop s1 := s1 + 1; end loop;
    begin
      w_start := to_timestamp(split_part(ss[s0], '-', 1)::bigint / 1000.0);
      w_end   := to_timestamp(split_part(ss[s0], '-', 2)::bigint / 1000.0);
    exception when others then
      w_start := t[s0]; w_end := t[s1];
    end;
    w_start := greatest(w_start, day_start, coalesce(prev_cover, day_start)); w_end := least(w_end, day_end);
    -- if the settings changed, the next window starts where this one stops
    if s1 < n then
      begin
        w_end := least(w_end, to_timestamp(split_part(ss[s1+1], '-', 1)::bigint / 1000.0));
      exception when others then
        w_end := least(w_end, t[s1+1]);
      end;
    end if;
    if w_start > t[s0] then w_start := t[s0]; end if;
    if w_end < t[s1] then w_end := t[s1]; end if;
    live := w_end > now();
    last_seg := null;

    if t[s0] - w_start > gap then
      v := _add_seg(p_user, p_day, 'unavailable', w_start, t[s0], null, null, null, null, null, null, tz);
      w_start := t[s0];
    end if;

    -- split the window into runs at data gaps
    r0 := s0;
    for g in s0..s1 loop
      -- a gap is NOT a break when the phone was at the same spot before and after it
      -- (Android lets a still phone sleep) and the gap is at most bridge_max
      if g = s1 or (t[g+1] - t[g] > gap
                    and not (t[g+1] - t[g] <= bridge_max
                             and geo_dist(la[g], lo[g], la[g+1], lo[g+1])
                                 <= least(250, greatest(100, dd[g] / 8.0)) + least(coalesce(ac[g+1], 0), 100))) then
        last_seg := _process_run(p_user, p_day, tz, t, la, lo, ac, dd, hh, r0, g,
                                 case when r0 = s0 then w_start else t[r0] end,
                                 live and g = s1);
        if g < s1 then
          v := _add_seg(p_user, p_day, 'unavailable', t[g], t[g+1], null, null,
                        la[g], lo[g], la[g+1], lo[g+1], tz);
        end if;
        r0 := g + 1;
      end if;
    end loop;

    if not live then
      -- small gap at the end, or a still (sleeping) phone at a halt: the last row runs to the end
      if w_end - t[s1] <= gap
         or (w_end - t[s1] <= interval '20 minutes'
             and (select kind from public.segments where id = last_seg) = 'halt') then
        if last_seg is not null then
          update public.segments set end_at = w_end where id = last_seg;
        end if;
      else
        v := _add_seg(p_user, p_day, 'unavailable', t[s1], w_end, null, null, la[s1], lo[s1], null, null, tz);
      end if;
    elsif now() - t[s1] > gap then
      v := _add_seg(p_user, p_day, 'unavailable', t[s1], now(), null, null, la[s1], lo[s1], null, null, tz, true);
    end if;
    prev_cover := greatest(w_end, t[s1]);
    s0 := s1 + 1;
  end loop;

  -- join two halts at the same place (split by a settings change or a gap), and
  -- join "No Location Data" rows that follow each other
  prev_seg := null;
  for first_seg in select * from public.segments where user_id = p_user and day = p_day order by start_at loop
    if prev_seg.id is not null and (
         (prev_seg.kind = 'halt' and first_seg.kind = 'halt'
          and prev_seg.place_id = first_seg.place_id and first_seg.start_at - prev_seg.end_at <= gap)
      or (prev_seg.kind = 'unavailable' and first_seg.kind = 'unavailable'
          and first_seg.start_at - prev_seg.end_at <= interval '1 minute')) then
      update public.segments set end_at = first_seg.end_at, ongoing = first_seg.ongoing,
             bridged = prev_seg.bridged or first_seg.bridged where id = prev_seg.id;
      delete from public.segments where id = first_seg.id;
      prev_seg.end_at := first_seg.end_at;
    else
      prev_seg := first_seg;
    end if;
  end loop;

  -- a halt that simply continues from the previous evening
  select * into first_seg from public.segments where user_id = p_user and day = p_day
   order by start_at limit 1;
  if first_seg.kind = 'halt' and first_seg.start_at <= day_start + gap then
    select * into prev_seg from public.segments where user_id = p_user and day = p_day - 1
     order by end_at desc limit 1;
    if prev_seg.kind = 'halt' and prev_seg.place_id = first_seg.place_id
       and prev_seg.end_at >= day_start - gap then
      update public.segments set continued = true where id = first_seg.id;
    end if;
  end if;

  select count(*) into cnt from public.segments where user_id = p_user and day = p_day;
  return cnt;
end $$;

-- ---------------------------------------------------------------------
-- 5. DEVICE FUNCTIONS (called by the Android phone with its device key)
-- ---------------------------------------------------------------------
create or replace function public._device_user(p_device uuid, p_secret text)
returns uuid language plpgsql security definer set search_path = public, extensions as $$
declare v uuid;
begin
  select user_id into v from public.devices
   where id = p_device and active
     and secret_hash = encode(extensions.digest(coalesce(p_secret, ''), 'sha256'), 'hex');
  if v is null then raise exception 'DEVICE_NOT_AUTHORISED'; end if;
  update public.devices set last_seen_at = now() where id = p_device;
  return v;
end $$;

-- Register this phone as THE tracking device.  Only one may be active.
create or replace function public.register_device(p_name text, p_replace boolean default false)
returns jsonb language plpgsql security definer set search_path = public, extensions as $$
declare uid uuid := auth.uid(); cur public.devices; secret text; did uuid;
begin
  if uid is null then raise exception 'NOT_LOGGED_IN'; end if;
  select * into cur from public.devices where user_id = uid and active;
  if found and not p_replace then
    return jsonb_build_object('status', 'another_device', 'name', cur.name,
                              'registered_at', cur.registered_at, 'last_seen_at', cur.last_seen_at);
  end if;
  update public.devices set active = false, deactivated_at = now() where user_id = uid and active;
  secret := encode(extensions.gen_random_bytes(32), 'hex');
  insert into public.devices(user_id, name, secret_hash)
  values (uid, coalesce(nullif(trim(p_name), ''), 'Android phone'),
          encode(extensions.digest(secret, 'sha256'), 'hex'))
  returning id into did;
  perform public.my_settings();
  return jsonb_build_object('status', 'ok', 'device_id', did, 'secret', secret);
end $$;

create or replace function public.device_get_config(p_device uuid, p_secret text)
returns jsonb language plpgsql security definer set search_path = public as $$
declare uid uuid;
begin
  uid := _device_user(p_device, p_secret);
  insert into public.settings(user_id) values (uid) on conflict (user_id) do nothing;
  return _config_json(uid);
end $$;

-- Receives a batch of points:  [{"t":epochMs,"la":..,"lo":..,"ac":..,"sp":..,"s":"startMs-endMs"}, ...]
create or replace function public.device_submit_points(p_device uuid, p_secret text,
                                                       p_points jsonb, p_tz text)
returns jsonb language plpgsql security definer set search_path = public as $$
declare uid uuid; st public.settings; n int; dday date; tzname text;
begin
  uid := _device_user(p_device, p_secret);
  if jsonb_typeof(p_points) <> 'array' or jsonb_array_length(p_points) > 3000 then
    raise exception 'BAD_BATCH';
  end if;
  tzname := coalesce(nullif(p_tz, ''), 'Asia/Muscat');
  begin perform now() at time zone tzname; exception when others then tzname := 'Asia/Muscat'; end;
  insert into public.settings(user_id) values (uid) on conflict (user_id) do nothing;
  update public.settings set timezone = tzname where user_id = uid and timezone <> tzname;
  select * into st from public.settings where user_id = uid;

  with ins as (
    insert into public.points(user_id, device_id, captured_at, lat, lon, acc, speed, tz, sess,
                              distance_m, halt_min)
    select uid, p_device, to_timestamp((e->>'t')::bigint / 1000.0),
           (e->>'la')::float8, (e->>'lo')::float8,
           nullif(e->>'ac', '')::real, nullif(e->>'sp', '')::real,
           tzname, e->>'s', st.distance_m, st.halt_min
      from jsonb_array_elements(p_points) e
     where (e->>'la')::float8 between -90 and 90
       and (e->>'lo')::float8 between -180 and 180
       and to_timestamp((e->>'t')::bigint / 1000.0) <= now() + interval '10 minutes'
    on conflict (device_id, captured_at) do nothing
    returning captured_at
  )
  select count(*) into n from ins;

  for dday in
    select distinct (to_timestamp((e->>'t')::bigint / 1000.0) at time zone tzname)::date
      from jsonb_array_elements(p_points) e
  loop
    perform rebuild_day(uid, dday);
  end loop;
  return jsonb_build_object('accepted', n, 'config', _config_json(uid));
end $$;

-- ---------------------------------------------------------------------
-- 6. REPORT VIEW AND SEARCH (for the logged-in user)
-- ---------------------------------------------------------------------
drop view if exists public.report_rows cascade;
create view public.report_rows with (security_invoker = true) as
select s.id, s.day, s.kind, s.start_at, s.end_at, s.tz, s.continued, s.ongoing, s.bridged,
       s.lat, s.lon, s.to_lat, s.to_lon,
       s.place_id, p.code as place_code, p.label as place_label, p.address as place_address,
       p.lat as place_lat, p.lon as place_lon, c.name as coordinator,
       s.to_place_id, tp.code as to_code, tp.label as to_label, tp.lat as to_place_lat, tp.lon as to_place_lon
  from public.segments s
  left join public.places p  on p.id  = s.place_id
  left join public.coordinators c on c.id = p.coordinator_id
  left join public.places tp on tp.id = s.to_place_id;
grant select on public.report_rows to authenticated;
revoke all on public.report_rows from anon;

-- Destinations that have at least one recorded halt (used by the Coordinator tab)
drop view if exists public.visited_places cascade;
create view public.visited_places with (security_invoker = true) as
select p.id, p.code, p.label, p.address, p.lat, p.lon, p.coordinator_id, c.name as coordinator,
       count(s.id) as visits, max(s.start_at) as last_visit
  from public.places p
  join public.segments s on s.place_id = p.id and s.kind = 'halt'
  left join public.coordinators c on c.id = p.coordinator_id
 group by p.id, c.name;
grant select on public.visited_places to authenticated;
revoke all on public.visited_places from anon;

-- Search all visits by name / identifier / coordinator / "lat, lon"
create or replace function public.search_visits(q text)
returns setof public.report_rows language plpgsql stable security invoker set search_path = public as $$
declare qlat float8; qlon float8; qq text := trim(coalesce(q, ''));
begin
  if qq = '' then return; end if;
  if qq ~ '^\s*-?[0-9]+(\.[0-9]+)?\s*[, ]\s*-?[0-9]+(\.[0-9]+)?\s*$' then
    qlat := (regexp_split_to_array(trim(qq), '\s*[, ]\s*'))[1]::float8;
    qlon := (regexp_split_to_array(trim(qq), '\s*[, ]\s*'))[2]::float8;
    return query
      select r.* from public.report_rows r
       where r.kind in ('halt', 'pending') and r.place_id is not null
         and geo_dist(r.place_lat, r.place_lon, qlat, qlon) <= 1000
       order by r.start_at;
  else
    return query
      select r.* from public.report_rows r
       where r.kind in ('halt', 'pending') and r.place_id is not null
         and (r.place_label ilike '%' || qq || '%' or r.place_code ilike '%' || qq || '%'
              or r.place_address ilike '%' || qq || '%' or r.coordinator ilike '%' || qq || '%')
       order by r.start_at;
  end if;
end $$;

-- ---------------------------------------------------------------------
-- 7. WHO MAY CALL WHICH FUNCTION
-- ---------------------------------------------------------------------
revoke execute on all functions in schema public from public, anon, authenticated;
grant execute on function public.geo_dist(float8, float8, float8, float8) to anon, authenticated;
grant execute on function public.device_get_config(uuid, text) to anon, authenticated;
grant execute on function public.device_submit_points(uuid, text, jsonb, text) to anon, authenticated;
grant execute on function public.register_device(text, boolean) to authenticated;
grant execute on function public.my_settings() to authenticated;
grant execute on function public.search_visits(text) to authenticated;
grant execute on function public.touch_settings() to authenticated;

-- ---------------------------------------------------------------------
-- 8. REBUILD every recorded day with the current rules (safe to repeat)
-- ---------------------------------------------------------------------
do $$
declare r record;
begin
  for r in select distinct user_id, (captured_at at time zone tz)::date as d from public.points loop
    perform public.rebuild_day(r.user_id, r.d);
  end loop;
end $$;

-- Done.  You should see "Success. No rows returned".
