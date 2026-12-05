-- ============================================================
-- DRISHTI — MODULE 2a: KARTAVYA-LITE (Engagement Register)
--           MODULE 3:  VIDHI (Checklist / SOP Engine)
-- Run ONCE in Supabase SQL Editor. Prerequisites: Phase 0 + Sampark.
-- Expected output: "Success. No rows returned"
-- ============================================================

create schema if not exists kvy;
create schema if not exists vdh;

-- ================= KARTAVYA-LITE =================

-- Engagement codes reset each FY per firm rule: ENG/KOL/2627/0001
create table kvy.eng_counters (
  branch_code text not null,
  fy          text not null,
  last_no     int not null default 0,
  primary key (branch_code, fy)
);

create table kvy.engagements (
  id          bigint generated always as identity primary key,
  code        text unique,
  client_id   bigint not null references spk.clients(id),
  service_id  bigint not null references spk.services(id),
  fy          text not null,                    -- '2026-27'
  status      text not null default 'planned'
              check (status in ('planned','in_progress','completed','signed_off')),
  partner_id  uuid references adm.users(id),
  manager_id  uuid references adm.users(id),
  staff_id    uuid references adm.users(id),
  start_date  date,
  target_date date,
  remarks     text,
  created_by  uuid default auth.uid(),
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create or replace function kvy.set_eng_code() returns trigger
language plpgsql security definer set search_path = kvy, spk as $$
declare n int; b text; fyc text;
begin
  select branch_code into b from spk.clients where id = new.client_id;
  if new.code is null or new.code = '' then
    insert into kvy.eng_counters (branch_code, fy, last_no)
    values (b, new.fy, 1)
    on conflict (branch_code, fy) do update set last_no = kvy.eng_counters.last_no + 1
    returning last_no into n;
    fyc := substr(new.fy,3,2) || substr(new.fy,8,2);   -- 2026-27 -> 2627
    new.code := 'ENG/' || b || '/' || fyc || '/' || lpad(n::text,4,'0');
  end if;
  return new;
end $$;
create trigger eng_code before insert on kvy.engagements
  for each row execute function kvy.set_eng_code();

create trigger eng_touch before update on kvy.engagements
  for each row execute function spk.touch_updated();

-- ================= VIDHI: TEMPLATE MASTER =================

create table vdh.templates (
  id          bigint generated always as identity primary key,
  code        text unique not null,             -- e.g. STATAUD-REV
  name        text not null,                    -- Revenue from Operations — Execution
  service_id  bigint references spk.services(id),
  fy_version  text not null default 'v1',
  is_active   boolean not null default true,
  created_at  timestamptz not null default now()
);

create table vdh.template_items (
  id          bigint generated always as identity primary key,
  template_id bigint not null references vdh.templates(id) on delete cascade,
  seq         int not null default 0,
  phase       text not null,                    -- 'A — Risk Assessment & Planning'
  sr          text not null,                    -- 'A.1'
  procedure   text not null,
  standard    text,                             -- 'SA 315, SA 330'
  key_actions text,
  watch_outs  text
);

-- ================= VIDHI: ENGAGEMENT INSTANCES =================

create table vdh.checklists (
  id            bigint generated always as identity primary key,
  engagement_id bigint not null references kvy.engagements(id) on delete cascade,
  template_id   bigint not null references vdh.templates(id),
  created_by    uuid default auth.uid(),
  created_at    timestamptz not null default now(),
  unique (engagement_id, template_id)
);

create table vdh.checklist_items (
  id               bigint generated always as identity primary key,
  checklist_id     bigint not null references vdh.checklists(id) on delete cascade,
  template_item_id bigint not null references vdh.template_items(id),
  done             boolean not null default false,
  wp_ref           text,
  remarks          text,
  done_by          uuid,
  done_at          timestamptz,
  reviewed_by      uuid,
  reviewed_at      timestamptz
);

-- Instantiate a template onto an engagement (server-side, atomic)
create or replace function vdh.instantiate_checklist(p_engagement bigint, p_template bigint)
returns bigint language plpgsql security definer set search_path = vdh as $$
declare cid bigint;
begin
  insert into vdh.checklists (engagement_id, template_id, created_by)
  values (p_engagement, p_template, auth.uid())
  returning id into cid;
  insert into vdh.checklist_items (checklist_id, template_item_id)
  select cid, id from vdh.template_items
  where template_id = p_template order by seq, sr;
  return cid;
end $$;

-- THE NFRA RULE, ENFORCED BY THE DATABASE:
-- a procedure cannot be marked Done without a WP reference and a
-- specific remark; review marking is restricted to reviewer roles.
create or replace function vdh.guard_checklist_item() returns trigger
language plpgsql security definer set search_path = vdh, app as $$
declare r text;
begin
  r := app.my_role();
  if new.done = true then
    if coalesce(trim(new.wp_ref),'') = '' then
      raise exception 'Cannot mark Done without a Working Paper reference';
    end if;
    if coalesce(trim(new.remarks),'') = '' or length(trim(new.remarks)) < 10 then
      raise exception 'Cannot mark Done without a specific remark (min 10 characters — generic conclusions are not acceptable)';
    end if;
    if old.done = false then
      new.done_by := auth.uid(); new.done_at := now();
    end if;
  else
    new.done_by := null; new.done_at := null;
    new.reviewed_by := null; new.reviewed_at := null;  -- undone resets review
  end if;
  if new.reviewed_at is distinct from old.reviewed_at and new.reviewed_at is not null then
    if r not in ('super_admin','partner','manager') then
      raise exception 'Only Partner / Manager can mark a procedure as reviewed';
    end if;
    if new.done = false then
      raise exception 'Cannot review a procedure that is not Done';
    end if;
    new.reviewed_by := auth.uid();
  end if;
  return new;
end $$;
create trigger guard_checklist_item before update on vdh.checklist_items
  for each row execute function vdh.guard_checklist_item();

-- ================= VISIBILITY =================

create or replace function app.can_see_engagement(p_eng bigint)
returns boolean language plpgsql stable security definer
set search_path = kvy, spk, adm, app as $$
declare e record;
begin
  select client_id, partner_id, manager_id, staff_id into e
    from kvy.engagements where id = p_eng;
  if not found then return false; end if;
  if e.partner_id = auth.uid() or e.manager_id = auth.uid()
     or e.staff_id = auth.uid() then return true; end if;
  return app.can_see_client(e.client_id);
end $$;

-- ================= RLS =================

alter table kvy.engagements     enable row level security;
alter table kvy.eng_counters    enable row level security;
alter table vdh.templates       enable row level security;
alter table vdh.template_items  enable row level security;
alter table vdh.checklists      enable row level security;
alter table vdh.checklist_items enable row level security;

create policy eng_read on kvy.engagements for select to authenticated
  using (app.can_see_engagement(id));
create policy eng_insert on kvy.engagements for insert to authenticated
  with check (app.my_role() in ('super_admin','admin','process_coordinator','partner')
              and app.can_see_client(client_id));
create policy eng_update on kvy.engagements for update to authenticated
  using (app.my_role() in ('super_admin','admin','process_coordinator','partner')
         and app.can_see_engagement(id))
  with check (app.my_role() in ('super_admin','admin','process_coordinator','partner'));

create policy tpl_read on vdh.templates for select to authenticated
  using (app.my_role() not in ('pending','external'));
create policy tpl_write on vdh.templates for all to authenticated
  using (app.my_role() in ('super_admin','admin','partner'))
  with check (app.my_role() in ('super_admin','admin','partner'));

create policy tpli_read on vdh.template_items for select to authenticated
  using (app.my_role() not in ('pending','external'));
create policy tpli_write on vdh.template_items for all to authenticated
  using (app.my_role() in ('super_admin','admin','partner'))
  with check (app.my_role() in ('super_admin','admin','partner'));

create policy chk_read on vdh.checklists for select to authenticated
  using (app.can_see_engagement(engagement_id));
create policy chk_insert on vdh.checklists for insert to authenticated
  with check (app.can_see_engagement(engagement_id)
              and app.my_role() not in ('pending','external','crm'));

create policy chki_read on vdh.checklist_items for select to authenticated
  using (exists (select 1 from vdh.checklists c
                 where c.id = checklist_id
                 and app.can_see_engagement(c.engagement_id)));
create policy chki_update on vdh.checklist_items for update to authenticated
  using (app.my_role() not in ('pending','external','crm')
         and exists (select 1 from vdh.checklists c
                     where c.id = checklist_id
                     and app.can_see_engagement(c.engagement_id)))
  with check (true);

-- ================= GRANTS =================

grant usage on schema kvy to authenticated;
grant usage on schema vdh to authenticated;
grant select, insert, update on kvy.engagements     to authenticated;
grant select, insert, update, delete on vdh.templates      to authenticated;
grant select, insert, update, delete on vdh.template_items to authenticated;
grant select, insert         on vdh.checklists      to authenticated;
grant select, update         on vdh.checklist_items to authenticated;
grant usage on all sequences in schema kvy to authenticated;
grant usage on all sequences in schema vdh to authenticated;
grant execute on function vdh.instantiate_checklist(bigint,bigint) to authenticated;
grant execute on function app.can_see_engagement(bigint) to authenticated;

-- ============================================================
-- END. Now: Settings → API → Exposed schemas → add kvy AND vdh.
-- Then upload drishti v4 and load the two starter templates.
-- ============================================================
