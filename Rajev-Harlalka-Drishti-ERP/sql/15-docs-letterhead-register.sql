-- ============================================================
-- DRISHTI — 15: FIRM PROFILE, DOCUMENT NUMBERING, LETTERHEAD DATA
-- Backs three fixes to the document engine:
--   1. documents printed as plain text with no letterhead
--   2. documents impossible to tell apart inside an engagement
--   3. no single place to find every document generated
--
-- Additive and idempotent. Run in Supabase SQL Editor.
-- If the RLS dialog appears: Run without RLS.
-- Expected output: "Success. No rows returned"
-- ============================================================

-- ---------- 1. FIRM PROFILE (law 9 — a master, edited from the screen) ----------
-- One row, id always 1. Everything the letterhead prints comes from here, so
-- the FRN and addresses are never frozen in code.
create table if not exists adm.firm_profile (
  id              int primary key default 1 check (id = 1),
  firm_name       text not null default 'R Harlalka & Co.',
  tagline         text not null default 'Chartered Accountants',
  frn             text not null default '',
  ho_address      text not null default '',
  ho_city         text not null default 'Kolkata',
  phone           text not null default '',
  email           text not null default '',
  website         text not null default '',
  footer_note     text not null default '',
  show_letterhead boolean not null default true,
  updated_by      uuid default auth.uid(),
  updated_at      timestamptz not null default now()
);

comment on column adm.firm_profile.show_letterhead is
  'true = documents print the generated letterhead. Set false if the firm prints on pre-printed stationery: the header is replaced by blank space of the same height so the text still starts below the printed letterhead.';

insert into adm.firm_profile (id) values (1) on conflict (id) do nothing;

create or replace function adm.touch_firm_profile() returns trigger
language plpgsql as $$
begin new.updated_at := now(); new.updated_by := auth.uid(); return new; end $$;
drop trigger if exists firm_profile_touch on adm.firm_profile;
create trigger firm_profile_touch before update on adm.firm_profile
  for each row execute function adm.touch_firm_profile();

alter table adm.firm_profile enable row level security;
create policy firm_read on adm.firm_profile for select to authenticated
  using (app.my_role() is not null and app.my_role() <> 'pending');
create policy firm_write on adm.firm_profile for update to authenticated
  using (app.my_role() in ('super_admin','admin'))
  with check (app.my_role() in ('super_admin','admin'));

grant select, update on adm.firm_profile to authenticated;

-- ---------- 2. BRANCH ADDRESSES (the letterhead footer lists offices) ----------
alter table adm.branches add column if not exists address text;
alter table adm.branches add column if not exists phone   text;
alter table adm.branches add column if not exists email   text;

-- ---------- 3. DOCUMENT IDENTITY ----------
-- Documents get an FY-reset reference under law 6: DOC/KOL/2526/0001.
-- Also records WHICH template produced it and the date on the document,
-- so the register can show type and date without parsing the title.
create table if not exists vdh.doc_counters (
  branch_code text not null,
  fy          text not null,
  last_no     int not null default 0,
  primary key (branch_code, fy)
);

alter table vdh.eng_documents add column if not exists code        text;
alter table vdh.eng_documents add column if not exists template_id bigint references vdh.doc_templates(id);
alter table vdh.eng_documents add column if not exists doc_date    date;

create unique index if not exists eng_documents_code_uq
  on vdh.eng_documents (code) where code is not null;

create or replace function vdh.set_doc_code() returns trigger
language plpgsql security definer set search_path = vdh, kvy, spk as $$
declare b text; f text; n int; fyc text;
begin
  if new.doc_date is null then new.doc_date := current_date; end if;
  if new.code is not null and new.code <> '' then return new; end if;

  select c.branch_code, e.fy into b, f
    from kvy.engagements e
    join spk.clients c on c.id = e.client_id
   where e.id = new.engagement_id;

  b := coalesce(b, 'KOL');
  f := coalesce(f, to_char(current_date, 'YYYY') || '-' ||
                   to_char(current_date + interval '1 year', 'YY'));

  insert into vdh.doc_counters (branch_code, fy, last_no)
  values (b, f, 1)
  on conflict (branch_code, fy) do update set last_no = vdh.doc_counters.last_no + 1
  returning last_no into n;

  fyc := substr(f,3,2) || substr(f,6,2);          -- '2025-26' -> '2526', as in fix 04
  new.code := 'DOC/' || b || '/' || fyc || '/' || lpad(n::text, 4, '0');
  return new;
end $$;

drop trigger if exists doc_code on vdh.eng_documents;
create trigger doc_code before insert on vdh.eng_documents
  for each row execute function vdh.set_doc_code();

-- ---------- 4. BACKFILL EXISTING DOCUMENTS ----------
-- Same numbering logic, applied in creation order so references run true.
do $$
declare r record; b text; f text; n int; fyc text;
begin
  for r in select d.id, c.branch_code, e.fy
             from vdh.eng_documents d
             join kvy.engagements e on e.id = d.engagement_id
             join spk.clients   c on c.id = e.client_id
            where d.code is null
            order by d.id
  loop
    b := coalesce(r.branch_code, 'KOL');
    f := coalesce(r.fy, '2025-26');
    insert into vdh.doc_counters (branch_code, fy, last_no)
    values (b, f, 1)
    on conflict (branch_code, fy) do update set last_no = vdh.doc_counters.last_no + 1
    returning last_no into n;
    fyc := substr(f,3,2) || substr(f,6,2);
    update vdh.eng_documents
       set code = 'DOC/' || b || '/' || fyc || '/' || lpad(n::text, 4, '0')
     where id = r.id;
  end loop;
end $$;

update vdh.eng_documents set doc_date = created_at::date where doc_date is null;

-- recover the template behind each existing document from its title
update vdh.eng_documents d
   set template_id = t.id
  from vdh.doc_templates t
 where d.template_id is null
   and d.title like t.name || '%';

grant execute on function vdh.set_doc_code() to authenticated;

-- ============================================================
-- END. Next: open Administration → Firm Profile and fill in the FRN,
-- address and contact details — the letterhead prints exactly what is there.
-- ============================================================
