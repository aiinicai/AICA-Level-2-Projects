
create type public.app_role as enum ('partner','team_head','staff');
create type public.task_status as enum ('created','in_queue','allocated','in_progress','review','rework','done');

create table public.teams (id uuid primary key default gen_random_uuid(), code text unique not null, name text not null, created_at timestamptz default now());

create table public.settings (key text primary key, value jsonb not null, updated_at timestamptz default now());

create table public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  email text, full_name text not null default '', designation text, level text default 'Executive',
  team_id uuid references public.teams(id) on delete set null,
  monthly_cost numeric not null default 0, cost_rate_per_hour numeric not null default 0,
  skills jsonb not null default '{}'::jsonb, is_team_head boolean not null default false,
  phone text, is_demo boolean not null default false, created_at timestamptz default now()
);
create index on public.profiles(team_id);

create table public.user_roles (id uuid primary key default gen_random_uuid(), user_id uuid not null references auth.users(id) on delete cascade, role public.app_role not null, unique(user_id, role));

create or replace function public.has_role(_user_id uuid, _role public.app_role) returns boolean language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.user_roles where user_id = _user_id and role = _role) $$;
create or replace function public.is_partner() returns boolean language sql stable security definer set search_path = public as $$ select public.has_role(auth.uid(),'partner') $$;
create or replace function public.is_head() returns boolean language sql stable security definer set search_path = public as $$ select public.has_role(auth.uid(),'team_head') $$;
create or replace function public.current_team() returns uuid language sql stable security definer set search_path = public as $$ select team_id from public.profiles where id = auth.uid() $$;
create or replace function public.can_see_team(_team uuid) returns boolean language sql stable security definer set search_path = public as $$
  select public.is_partner() or (public.is_head() and _team is not null and _team = public.current_team()) $$;
create or replace function public.can_see_staff(_staff uuid) returns boolean language sql stable security definer set search_path = public as $$
  select _staff = auth.uid() or public.is_partner() or (public.is_head() and exists (select 1 from public.profiles p where p.id = _staff and p.team_id = public.current_team())) $$;
create or replace function public.can_manage_staff(_staff uuid) returns boolean language sql stable security definer set search_path = public as $$
  select public.is_partner() or (public.is_head() and exists (select 1 from public.profiles p where p.id = _staff and p.team_id = public.current_team())) $$;

-- cost rate
create or replace function public.compute_cost_rate() returns trigger language plpgsql security definer set search_path = public as $$
declare oh numeric; hrs numeric;
begin
  select coalesce((value)::text::numeric,30) into oh from public.settings where key='overhead_pct';
  select coalesce((value)::text::numeric,1800) into hrs from public.settings where key='productive_hours';
  new.cost_rate_per_hour := round(new.monthly_cost * 12 * (1 + coalesce(oh,30)/100.0) / greatest(coalesce(hrs,1800),1), 2);
  return new;
end $$;
create trigger profiles_cost_rate before insert or update of monthly_cost on public.profiles for each row execute function public.compute_cost_rate();

create or replace function public.settings_recalc() returns trigger language plpgsql security definer set search_path = public as $$
begin
  if new.key in ('overhead_pct','productive_hours') then update public.profiles set monthly_cost = monthly_cost; end if;
  return new;
end $$;
create trigger settings_after after insert or update on public.settings for each row execute function public.settings_recalc();

create or replace function public.handle_new_user() returns trigger language plpgsql security definer set search_path = public as $$
begin
  insert into public.profiles (id, email, full_name) values (new.id, new.email, coalesce(new.raw_user_meta_data->>'full_name', split_part(new.email,'@',1))) on conflict (id) do nothing;
  insert into public.user_roles (user_id, role) values (new.id, 'staff') on conflict do nothing;
  return new;
end $$;
create trigger on_auth_user_created after insert on auth.users for each row execute function public.handle_new_user();

create or replace function public.staff_directory() returns table(id uuid, full_name text, team_id uuid, designation text, level text, is_team_head boolean) language sql stable security definer set search_path = public as $$
  select id, full_name, team_id, designation, level, is_team_head from public.profiles where auth.uid() is not null order by full_name $$;

create or replace function public.my_roles() returns setof public.app_role language sql stable security definer set search_path = public as $$ select role from public.user_roles where user_id = auth.uid() $$;

-- masters
create table public.clients (
  id uuid primary key default gen_random_uuid(), name text not null, constitution text not null default 'Proprietorship',
  pan text, gstin text, tan text, cin text, contact_person text, phone text, email text, city text default 'Surat',
  industry text, is_demo boolean not null default false, active boolean not null default true, created_at timestamptz default now()
);
create table public.holidays (id uuid primary key default gen_random_uuid(), date date unique not null, name text not null);
create table public.compliance_items (
  id uuid primary key default gen_random_uuid(), code text unique not null, name text not null, form text,
  team_id uuid references public.teams(id), frequency text not null check (frequency in ('monthly','quarterly','fixed_dates')),
  due_day int, due_month_offset int not null default 1, due_dates text[], lead_days int not null default 0,
  standard_hours numeric not null default 2, task_type text not null default 'general', checklist jsonb not null default '[]'::jsonb,
  active boolean not null default true
);
create index on public.compliance_items(team_id);
create table public.client_services (
  id uuid primary key default gen_random_uuid(), client_id uuid not null references public.clients(id) on delete cascade,
  compliance_item_id uuid not null references public.compliance_items(id) on delete cascade,
  fixed_fee numeric not null default 0, active boolean not null default true, unique(client_id, compliance_item_id)
);
create index on public.client_services(compliance_item_id);

-- tasks
create table public.tasks (
  id uuid primary key default gen_random_uuid(), client_id uuid references public.clients(id) on delete cascade,
  compliance_item_id uuid references public.compliance_items(id) on delete set null, period_label text,
  title text not null, team_id uuid references public.teams(id), assignee_id uuid references public.profiles(id) on delete set null,
  status public.task_status not null default 'in_queue', task_type text not null default 'general',
  statutory_due_date date, internal_deadline date, standard_hours numeric not null default 2, fee numeric not null default 0,
  rework_count int not null default 0, first_submitted_at timestamptz, completed_at timestamptz,
  source text not null default 'adhoc', is_demo boolean not null default false, created_by uuid, created_at timestamptz not null default now()
);
create unique index tasks_engine_unique on public.tasks(client_id, compliance_item_id, period_label) where compliance_item_id is not null;
create index on public.tasks(team_id); create index on public.tasks(assignee_id); create index on public.tasks(status); create index on public.tasks(internal_deadline); create index on public.tasks(client_id);

create table public.task_checklist (id uuid primary key default gen_random_uuid(), task_id uuid not null references public.tasks(id) on delete cascade, label text not null, done boolean not null default false, position int not null default 0);
create index on public.task_checklist(task_id);
create table public.task_comments (id uuid primary key default gen_random_uuid(), task_id uuid not null references public.tasks(id) on delete cascade, author_id uuid not null default auth.uid(), body text not null, created_at timestamptz not null default now());
create index on public.task_comments(task_id);
create table public.task_status_history (id uuid primary key default gen_random_uuid(), task_id uuid not null references public.tasks(id) on delete cascade, from_status public.task_status, to_status public.task_status, from_assignee uuid, to_assignee uuid, changed_by uuid, note text, changed_at timestamptz not null default now());
create index on public.task_status_history(task_id);
create table public.allocation_overrides (id uuid primary key default gen_random_uuid(), task_id uuid not null references public.tasks(id) on delete cascade, suggested_id uuid, chosen_id uuid, reason text, by_user uuid default auth.uid(), created_at timestamptz default now());
create index on public.allocation_overrides(task_id);

-- time
create table public.time_entries (
  id uuid primary key default gen_random_uuid(), staff_id uuid not null default auth.uid() references public.profiles(id) on delete cascade,
  task_id uuid references public.tasks(id) on delete set null, started_at timestamptz not null default now(), ended_at timestamptz,
  minutes numeric generated always as (case when ended_at is null then null else round(extract(epoch from (ended_at - started_at))/60.0, 1) end) stored,
  is_manual boolean not null default false, reason text, is_field boolean not null default false,
  status text not null default 'pending' check (status in ('pending','approved','rejected')), activity_match numeric,
  approved_by uuid, created_at timestamptz default now()
);
create unique index one_running_timer on public.time_entries(staff_id) where ended_at is null;
create index on public.time_entries(task_id); create index on public.time_entries(staff_id, started_at);

create table public.attendance (id uuid primary key default gen_random_uuid(), staff_id uuid not null default auth.uid() references public.profiles(id) on delete cascade, date date not null default (now() at time zone 'Asia/Kolkata')::date, check_in timestamptz, check_out timestamptz, lat numeric, lng numeric, is_field boolean not null default false, note text, unique(staff_id, date));
create table public.leave_requests (id uuid primary key default gen_random_uuid(), staff_id uuid not null default auth.uid() references public.profiles(id) on delete cascade, leave_type text not null check (leave_type in ('CL','SL','EL')), from_date date not null, to_date date not null, days numeric not null default 1, reason text, status text not null default 'pending' check (status in ('pending','approved','rejected')), decided_by uuid, created_at timestamptz default now());
create index on public.leave_requests(staff_id);

-- monitoring
create table public.devices (id uuid primary key default gen_random_uuid(), staff_id uuid references public.profiles(id) on delete cascade, name text not null, api_key_hash text unique not null, last_seen_at timestamptz, created_at timestamptz default now());
create index on public.devices(staff_id);
create table public.activity_daily (id uuid primary key default gen_random_uuid(), staff_id uuid not null references public.profiles(id) on delete cascade, date date not null, active_minutes int not null default 0, idle_minutes int not null default 0, work_minutes int not null default 0, neutral_minutes int not null default 0, nonwork_minutes int not null default 0, personal_mail_flags int not null default 0, top_apps jsonb not null default '[]', top_domains jsonb not null default '[]', unique(staff_id, date));
create table public.activity_events (id bigint generated always as identity primary key, staff_id uuid not null references public.profiles(id) on delete cascade, device_id uuid, ts timestamptz not null, app text, domain text, category text not null default 'neutral', active boolean not null default true);
create index on public.activity_events(staff_id, ts);
create table public.category_rules (id uuid primary key default gen_random_uuid(), pattern text not null, match_type text not null check (match_type in ('app','domain')), category text not null check (category in ('work','neutral','nonwork','personal_mail')), unique(pattern, match_type));

create table public.head_ratings (id uuid primary key default gen_random_uuid(), staff_id uuid not null references public.profiles(id) on delete cascade, month date not null, rating int not null check (rating between 1 and 5), rated_by uuid default auth.uid(), unique(staff_id, month));

create table public.notifications (id uuid primary key default gen_random_uuid(), user_id uuid not null references public.profiles(id) on delete cascade, title text not null, body text, link text, read boolean not null default false, created_at timestamptz not null default now());
create index on public.notifications(user_id, read);
create table public.message_outbox (id uuid primary key default gen_random_uuid(), channel text not null, recipient text, recipient_user uuid, template text not null, payload jsonb not null default '{}', status text not null default 'pending', created_at timestamptz not null default now());
create table public.engine_runs (id uuid primary key default gen_random_uuid(), month date not null, run_at timestamptz not null default now(), run_by uuid, created_count int not null default 0, note text);

-- grants
grant select, insert, update, delete on public.teams, public.settings, public.profiles, public.clients, public.holidays, public.compliance_items, public.client_services, public.tasks, public.task_checklist, public.task_comments, public.task_status_history, public.allocation_overrides, public.time_entries, public.attendance, public.leave_requests, public.devices, public.activity_daily, public.activity_events, public.category_rules, public.head_ratings, public.notifications, public.message_outbox, public.engine_runs to authenticated;
grant select on public.user_roles to authenticated;
grant all on public.teams, public.settings, public.profiles, public.user_roles, public.clients, public.holidays, public.compliance_items, public.client_services, public.tasks, public.task_checklist, public.task_comments, public.task_status_history, public.allocation_overrides, public.time_entries, public.attendance, public.leave_requests, public.devices, public.activity_daily, public.activity_events, public.category_rules, public.head_ratings, public.notifications, public.message_outbox, public.engine_runs to service_role;

alter table public.teams enable row level security; alter table public.settings enable row level security; alter table public.profiles enable row level security; alter table public.user_roles enable row level security;
alter table public.clients enable row level security; alter table public.holidays enable row level security; alter table public.compliance_items enable row level security; alter table public.client_services enable row level security;
alter table public.tasks enable row level security; alter table public.task_checklist enable row level security; alter table public.task_comments enable row level security; alter table public.task_status_history enable row level security; alter table public.allocation_overrides enable row level security;
alter table public.time_entries enable row level security; alter table public.attendance enable row level security; alter table public.leave_requests enable row level security;
alter table public.devices enable row level security; alter table public.activity_daily enable row level security; alter table public.activity_events enable row level security; alter table public.category_rules enable row level security;
alter table public.head_ratings enable row level security; alter table public.notifications enable row level security; alter table public.message_outbox enable row level security; alter table public.engine_runs enable row level security;

-- reference tables: read all signed in, partners write
create policy "read" on public.teams for select to authenticated using (true);
create policy "partner write" on public.teams for all to authenticated using (public.is_partner()) with check (public.is_partner());
create policy "read" on public.settings for select to authenticated using (true);
create policy "partner write" on public.settings for all to authenticated using (public.is_partner()) with check (public.is_partner());
create policy "read" on public.clients for select to authenticated using (true);
create policy "partner write" on public.clients for all to authenticated using (public.is_partner()) with check (public.is_partner());
create policy "read" on public.holidays for select to authenticated using (true);
create policy "partner write" on public.holidays for all to authenticated using (public.is_partner()) with check (public.is_partner());
create policy "read" on public.compliance_items for select to authenticated using (true);
create policy "partner write" on public.compliance_items for all to authenticated using (public.is_partner()) with check (public.is_partner());
create policy "read" on public.client_services for select to authenticated using (true);
create policy "partner write" on public.client_services for all to authenticated using (public.is_partner()) with check (public.is_partner());
create policy "read" on public.category_rules for select to authenticated using (true);
create policy "partner write" on public.category_rules for all to authenticated using (public.is_partner()) with check (public.is_partner());
create policy "partner read" on public.engine_runs for select to authenticated using (public.is_partner());
create policy "partner read" on public.message_outbox for select to authenticated using (public.is_partner());
create policy "insert own" on public.message_outbox for insert to authenticated with check (public.is_partner() or public.is_head() or recipient_user = auth.uid());

create policy "visible" on public.profiles for select to authenticated using (public.can_see_staff(id));
create policy "partner update" on public.profiles for update to authenticated using (public.is_partner()) with check (public.is_partner());
create policy "own roles or partner" on public.user_roles for select to authenticated using (user_id = auth.uid() or public.is_partner());

create policy "visible" on public.tasks for select to authenticated using (public.is_partner() or (public.is_head() and team_id = public.current_team()) or assignee_id = auth.uid());
create policy "create" on public.tasks for insert to authenticated with check (public.is_partner() or (public.is_head() and team_id = public.current_team()));
create policy "update" on public.tasks for update to authenticated using (public.is_partner() or (public.is_head() and team_id = public.current_team()) or assignee_id = auth.uid());
create policy "delete" on public.tasks for delete to authenticated using (public.is_partner());

create policy "via task" on public.task_checklist for all to authenticated using (exists (select 1 from public.tasks t where t.id = task_id)) with check (exists (select 1 from public.tasks t where t.id = task_id));
create policy "via task read" on public.task_comments for select to authenticated using (exists (select 1 from public.tasks t where t.id = task_id));
create policy "via task write" on public.task_comments for insert to authenticated with check (author_id = auth.uid() and exists (select 1 from public.tasks t where t.id = task_id));
create policy "via task" on public.task_status_history for select to authenticated using (exists (select 1 from public.tasks t where t.id = task_id));
create policy "via task read" on public.allocation_overrides for select to authenticated using (exists (select 1 from public.tasks t where t.id = task_id));
create policy "heads write" on public.allocation_overrides for insert to authenticated with check (public.is_partner() or public.is_head());

create policy "visible" on public.time_entries for select to authenticated using (public.can_see_staff(staff_id));
create policy "own insert" on public.time_entries for insert to authenticated with check (staff_id = auth.uid() or public.can_manage_staff(staff_id));
create policy "update" on public.time_entries for update to authenticated using (staff_id = auth.uid() or public.can_manage_staff(staff_id));
create policy "delete" on public.time_entries for delete to authenticated using ((staff_id = auth.uid() and status <> 'approved') or public.is_partner());

create policy "visible" on public.attendance for select to authenticated using (public.can_see_staff(staff_id));
create policy "own insert" on public.attendance for insert to authenticated with check (staff_id = auth.uid());
create policy "own update" on public.attendance for update to authenticated using (staff_id = auth.uid() or public.can_manage_staff(staff_id));

create policy "visible" on public.leave_requests for select to authenticated using (public.can_see_staff(staff_id));
create policy "own insert" on public.leave_requests for insert to authenticated with check (staff_id = auth.uid());
create policy "update" on public.leave_requests for update to authenticated using (staff_id = auth.uid() or public.can_manage_staff(staff_id));
create policy "delete" on public.leave_requests for delete to authenticated using (staff_id = auth.uid() and status = 'pending');

create policy "visible" on public.devices for select to authenticated using (public.is_partner() or staff_id = auth.uid());
create policy "partner write" on public.devices for all to authenticated using (public.is_partner()) with check (public.is_partner());
create policy "visible" on public.activity_daily for select to authenticated using (public.can_see_staff(staff_id));
create policy "visible" on public.activity_events for select to authenticated using (public.can_see_staff(staff_id));

create policy "visible" on public.head_ratings for select to authenticated using (public.can_see_staff(staff_id));
create policy "rate" on public.head_ratings for insert to authenticated with check (public.can_manage_staff(staff_id) and staff_id <> auth.uid());
create policy "rate update" on public.head_ratings for update to authenticated using (public.can_manage_staff(staff_id) and staff_id <> auth.uid());

create policy "own" on public.notifications for select to authenticated using (user_id = auth.uid());
create policy "own update" on public.notifications for update to authenticated using (user_id = auth.uid());
create policy "own delete" on public.notifications for delete to authenticated using (user_id = auth.uid());
create policy "send" on public.notifications for insert to authenticated with check (user_id = auth.uid() or public.is_partner() or public.is_head());

revoke execute on function public.has_role(uuid, public.app_role) from public, anon;
grant execute on function public.has_role(uuid, public.app_role) to authenticated, service_role;

-- helpers
create or replace function public.notify(_user uuid, _title text, _body text, _link text) returns void language sql security definer set search_path = public as $$
  insert into public.notifications(user_id, title, body, link) select _user, _title, _body, _link where _user is not null $$;

create or replace function public.prev_working_day(d date) returns date language plpgsql stable set search_path = public as $$
begin
  while extract(dow from d) = 0 or exists (select 1 from public.holidays h where h.date = d) loop d := d - 1; end loop;
  return d;
end $$;

-- task triggers
create or replace function public.tasks_before() returns trigger language plpgsql security definer set search_path = public as $$
declare elevated boolean := auth.uid() is null or public.is_partner() or public.is_head();
begin
  if tg_op = 'UPDATE' and not elevated then
    if new.assignee_id is distinct from old.assignee_id or new.fee <> old.fee or new.team_id is distinct from old.team_id then
      raise exception 'Only team heads or partners can reassign or change fees';
    end if;
    if new.status = 'done' and old.status <> 'done' then raise exception 'Only a reviewer can mark a task done'; end if;
  end if;
  if tg_op = 'INSERT' and new.assignee_id is not null and new.status in ('created','in_queue') then new.status := 'allocated'; end if;
  if tg_op = 'UPDATE' then
    if new.assignee_id is not null and old.assignee_id is null and new.status in ('created','in_queue') then new.status := 'allocated'; end if;
    if new.status = 'rework' and old.status = 'review' then new.rework_count := old.rework_count + 1; end if;
    if new.status = 'review' and new.first_submitted_at is null then new.first_submitted_at := now(); end if;
    if new.status = 'done' and new.completed_at is null then new.completed_at := now(); end if;
  end if;
  if new.internal_deadline is null and new.statutory_due_date is not null then new.internal_deadline := public.prev_working_day(new.statutory_due_date - 1); end if;
  return new;
end $$;
create trigger tasks_before before insert or update on public.tasks for each row execute function public.tasks_before();

create or replace function public.tasks_after() returns trigger language plpgsql security definer set search_path = public as $$
begin
  if tg_op = 'INSERT' then
    insert into public.task_status_history(task_id, to_status, to_assignee, changed_by, note) values (new.id, new.status, new.assignee_id, auth.uid(), 'created');
    if new.compliance_item_id is not null then
      insert into public.task_checklist(task_id, label, position)
      select new.id, x.value #>> '{}', x.ordinality from public.compliance_items ci, jsonb_array_elements(ci.checklist) with ordinality x where ci.id = new.compliance_item_id;
    end if;
    if new.assignee_id is not null and auth.uid() is not null then perform public.notify(new.assignee_id, 'New task assigned', new.title, '/tasks/' || new.id); end if;
  elsif new.status is distinct from old.status or new.assignee_id is distinct from old.assignee_id then
    insert into public.task_status_history(task_id, from_status, to_status, from_assignee, to_assignee, changed_by) values (new.id, old.status, new.status, old.assignee_id, new.assignee_id, auth.uid());
    if auth.uid() is not null then
      if new.assignee_id is distinct from old.assignee_id then perform public.notify(new.assignee_id, 'Task allocated to you', new.title, '/tasks/' || new.id); end if;
      if new.status = 'rework' then perform public.notify(new.assignee_id, 'Rework requested', new.title, '/tasks/' || new.id); end if;
      if new.status = 'review' then
        perform public.notify(p.id, 'Submitted for review', new.title, '/tasks/' || new.id) from public.profiles p where p.team_id = new.team_id and p.is_team_head;
      end if;
    end if;
  end if;
  return new;
end $$;
create trigger tasks_after after insert or update on public.tasks for each row execute function public.tasks_after();

create or replace function public.approval_guard() returns trigger language plpgsql security definer set search_path = public as $$
declare col text := case when tg_table_name = 'time_entries' then 'approved_by' else 'decided_by' end;
begin
  if auth.uid() is not null and new.status is distinct from old.status and new.status in ('approved','rejected') then
    if not public.can_manage_staff(new.staff_id) or new.staff_id = auth.uid() then raise exception 'Only the team head or a partner can approve'; end if;
    if tg_table_name = 'time_entries' then new.approved_by := auth.uid(); else new.decided_by := auth.uid();
      perform public.notify(new.staff_id, 'Leave ' || new.status, new.leave_type || ' ' || to_char(new.from_date,'DD-Mon-YYYY'), '/leave'); end if;
  end if;
  return new;
end $$;
create trigger te_guard before update on public.time_entries for each row execute function public.approval_guard();
create trigger lr_guard before update on public.leave_requests for each row execute function public.approval_guard();

-- reference rows
insert into public.teams(code, name) values ('GST','GST'),('IT','Income Tax'),('AUD','Audit'),('ROC','Accounts / ROC');
insert into public.settings(key, value) values
 ('scorecard_weights', '{"on_time":30,"efficiency":25,"quality":20,"productive":10,"rating":15}'),
 ('idle_threshold_min', '5'), ('overhead_pct', '30'), ('productive_hours', '1800');

insert into public.compliance_items(code, name, form, team_id, frequency, due_day, due_month_offset, due_dates, lead_days, standard_hours, task_type, checklist)
select v.code, v.name, v.form, t.id, v.freq, v.dd, v.off, v.dates, v.lead, v.hrs, v.tt, v.cl::jsonb from (values
 ('GSTR1M','GSTR-1 (Monthly)','GSTR-1','GST','monthly',11,1,null::text[],0,3,'gst_return','["Collect sales register","Reconcile with books","Upload invoices / e-invoice check","File with EVC/DSC"]'),
 ('GSTR1Q','GSTR-1 (QRMP)','GSTR-1','GST','quarterly',13,1,null,0,4,'gst_return','["Collect sales register","IFF review","Reconcile","File"]'),
 ('GSTR3BM','GSTR-3B (Monthly)','GSTR-3B','GST','monthly',20,1,null,0,3,'gst_return','["2B vs books ITC reconciliation","Compute liability","Client approval for payment","File"]'),
 ('GSTR3BQ','GSTR-3B (QRMP, Gujarat)','GSTR-3B','GST','quarterly',22,1,null,0,3,'gst_return','["PMT-06 check","ITC reconciliation","File"]'),
 ('CMP08','CMP-08','CMP-08','GST','quarterly',18,1,null,0,1.5,'gst_return','["Turnover statement","Compute tax","File"]'),
 ('GSTR9','GSTR-9 / 9C','GSTR-9','GST','fixed_dates',null,0,array['12-31'],45,12,'gst_annual','["Annual turnover reconciliation","ITC reconciliation","Prepare 9C","Client sign-off","File"]'),
 ('TDSDEP','TDS deposit','Challan 281','IT','monthly',7,1,null,0,1.5,'tds','["Collect payment data","Compute TDS","Generate challan","Share with client"]'),
 ('TDSQ','TDS quarterly statement','Form 138/140','IT','fixed_dates',null,0,array['07-31','10-31','01-31','05-31'],15,4,'tds','["Challan matching","Prepare statement","Validate FVU","File & download receipt"]'),
 ('ADVTAX','Advance tax','Challan','IT','fixed_dates',null,0,array['06-15','09-15','12-15','03-15'],10,2,'advance_tax','["Estimate income","Compute instalment","Client approval","Share challan"]'),
 ('ITRNA','ITR (non-audit)','ITR','IT','fixed_dates',null,0,array['07-31'],45,3,'itr','["Collect Form 16 / AIS / TIS","Compute income","Client approval","File & e-verify"]'),
 ('TAR','Tax audit report','Form 3CA/3CB-3CD','AUD','fixed_dates',null,0,array['09-30'],45,30,'audit','["Books finalisation","Vouching","3CD clauses","Partner review","Upload"]'),
 ('ITRAUD','ITR (audit cases)','ITR','IT','fixed_dates',null,0,array['10-31'],45,5,'itr','["Import audited financials","Compute tax","Client approval","File"]'),
 ('AOC4','AOC-4','AOC-4','ROC','fixed_dates',null,0,array['10-29'],45,4,'roc','["Financials XBRL","Board report","Director DSC","File"]'),
 ('MGT7','MGT-7','MGT-7','ROC','fixed_dates',null,0,array['11-28'],45,4,'roc','["Shareholding data","Meetings data","File"]'),
 ('DPT3','DPT-3','DPT-3','ROC','fixed_dates',null,0,array['06-30'],45,2,'roc','["Loan confirmation","Auditor certificate","File"]'),
 ('MSME1','MSME-1','MSME-1','ROC','fixed_dates',null,0,array['04-30','10-31'],15,1,'roc','["Outstanding MSME dues","File"]')
) v(code,name,form,team,freq,dd,off,dates,lead,hrs,tt,cl) join public.teams t on t.code = v.team;

insert into public.category_rules(pattern, match_type, category) values
 ('tally','app','work'),('excel','app','work'),('winman','app','work'),('incometax.gov.in','domain','work'),('gst.gov.in','domain','work'),('mca.gov.in','domain','work'),
 ('news','domain','neutral'),('bank','domain','neutral'),('hdfcbank.com','domain','neutral'),('timesofindia.com','domain','neutral'),
 ('youtube.com','domain','nonwork'),('instagram.com','domain','nonwork'),('facebook.com','domain','nonwork'),('amazon.in','domain','nonwork'),('netflix.com','domain','nonwork'),
 ('gmail.com','domain','personal_mail'),('yahoo.com','domain','personal_mail'),('outlook.com','domain','personal_mail');

insert into public.holidays(date, name) values
 ('2026-01-14','Uttarayan'),('2026-01-26','Republic Day'),('2026-03-04','Holi'),('2026-08-15','Independence Day'),('2026-08-28','Raksha Bandhan'),
 ('2026-10-02','Gandhi Jayanti'),('2026-10-20','Dussehra'),('2026-11-08','Diwali'),('2026-11-09','Govardhan Puja'),('2026-11-11','Bhai Dooj'),('2026-12-25','Christmas'),
 ('2027-01-14','Uttarayan'),('2027-01-26','Republic Day');
