-- =====================================================================
--  SHYV Pro Books v3.0 — Supabase setup (billing + books of accounts)
--  Run the whole file in Supabase > SQL Editor. Safe to run more than
--  once and on top of the Day-4 schema. It never drops a table, row or user.
--
--  BOOKS AND USERS: every data table has a column user_id that holds the id of
--  a set of BOOKS (one business). A person's own books use their login id; client
--  books created later get a new id. Who may see or change what is decided by
--  book_members (role + per-module rights) and, optionally, two-factor login.
-- =====================================================================

-- ---------------------------------------------------------------------
-- 0. SMALL HELPERS (pure functions)
-- ---------------------------------------------------------------------
create or replace function public.fy_of(d date) returns text
language sql immutable as $$
  select case when extract(month from d) >= 4
    then to_char(d,'YY') || '-' || to_char(d + interval '1 year','YY')
    else to_char(d - interval '1 year','YY') || '-' || to_char(d,'YY') end
$$;

create or replace function public.fy_start(d date) returns date
language sql immutable as $$
  select make_date(case when extract(month from d) >= 4 then extract(year from d)::int
                        else extract(year from d)::int - 1 end, 4, 1)
$$;

create or replace function public.grp_nature(g text) returns text
language sql immutable as $$
  select case
    when g in ('Capital Account','Reserves & Surplus','Secured Loans','Unsecured Loans','Short-term Borrowings',
               'Sundry Creditors','Duties & Taxes','Current Liabilities','Provisions') then 'L'
    when g in ('Fixed Assets','Investments','Deposits','Loans & Advances','Stock-in-Hand','Sundry Debtors',
               'Cash-in-Hand','Bank Accounts','Current Assets') then 'A'
    when g in ('Sales Accounts','Direct Income','Indirect Income') then 'I'
    when g in ('Purchase Accounts','Direct Expenses','Employee Costs','Finance Costs','Depreciation',
               'Indirect Expenses','Tax Expense') then 'E'
    else null end
$$;

create or replace function public.gst_rate_ok(r numeric) returns boolean
language sql immutable as $$ select r in (0, 0.25, 3, 5, 18, 40, 12, 28) $$;

create or replace function public.income_ledger_name(p text) returns text
language sql immutable as $$
  select case p when 'doctor' then 'Medical Fees' when 'it' then 'Service Income'
                when 'trader' then 'Sales' else 'Professional Fees' end
$$;

-- ---------------------------------------------------------------------
-- 1. TABLES (create if missing, then add any missing column)
-- ---------------------------------------------------------------------
create table if not exists public.profiles (
  user_id uuid primary key references auth.users(id) on delete cascade
);
alter table public.profiles add column if not exists email text;
alter table public.profiles add column if not exists business_name text;
alter table public.profiles add column if not exists legal_name text;
alter table public.profiles add column if not exists tagline text;
alter table public.profiles add column if not exists gstin text;
alter table public.profiles add column if not exists pan text;
alter table public.profiles add column if not exists address text;
alter table public.profiles add column if not exists state_code text;
alter table public.profiles add column if not exists phone text;
alter table public.profiles add column if not exists biz_email text;
alter table public.profiles add column if not exists bank_details text;
alter table public.profiles add column if not exists upi_id text;
alter table public.profiles add column if not exists terms text;
alter table public.profiles add column if not exists invoice_prefix text default 'INV';
alter table public.profiles add column if not exists profession text default 'trader';
alter table public.profiles add column if not exists registration text default 'regular';
alter table public.profiles add column if not exists prof_id1 text;
alter table public.profiles add column if not exists prof_id2 text;
alter table public.profiles add column if not exists tds_rate numeric(5,2) default 0;
alter table public.profiles add column if not exists tds_section text;
alter table public.profiles add column if not exists services_seeded boolean default false;
alter table public.profiles add column if not exists books_locked_upto date;
alter table public.profiles add column if not exists lock_sales date;
alter table public.profiles add column if not exists lock_purchases date;
alter table public.profiles add column if not exists lock_vouchers date;
alter table public.profiles add column if not exists books_built boolean default false;
alter table public.profiles add column if not exists books_seeded boolean default false;
alter table public.profiles add column if not exists fs_format text default 'noncorp';
alter table public.profiles add column if not exists created_at timestamptz default now();
alter table public.profiles add column if not exists updated_at timestamptz default now();

alter table public.profiles add column if not exists require_mfa boolean default false;
alter table public.profiles add column if not exists created_by uuid;

-- who may use which books, with which role and module rights
create table if not exists public.book_members (
  book_id uuid not null,
  user_id uuid not null references auth.users(id) on delete cascade,
  role text not null default 'viewer',
  perms jsonb not null default '{}',
  added_by uuid,
  created_at timestamptz default now(),
  primary key (book_id, user_id)
);
create index if not exists book_members_user_idx on public.book_members (user_id);

create table if not exists public.parties (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  name text not null
);
alter table public.parties add column if not exists kind text default 'customer';
alter table public.parties add column if not exists gstin text;
alter table public.parties add column if not exists pan text;
alter table public.parties add column if not exists state_code text;
alter table public.parties add column if not exists address text;
alter table public.parties add column if not exists phone text;
alter table public.parties add column if not exists email text;
alter table public.parties add column if not exists created_at timestamptz default now();

create table if not exists public.services (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  name text not null
);
alter table public.services add column if not exists hsn_sac text;
alter table public.services add column if not exists unit text default 'Nos';
alter table public.services add column if not exists rate numeric(14,2) default 0;
alter table public.services add column if not exists gst_rate numeric(5,2) default 18;
alter table public.services add column if not exists created_at timestamptz default now();

create table if not exists public.accounts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  name text not null,
  grp text not null
);
alter table public.accounts add column if not exists opening numeric(14,2) default 0;
alter table public.accounts add column if not exists system_key text;
alter table public.accounts add column if not exists party_kind text;
alter table public.accounts add column if not exists party_name text;
alter table public.accounts add column if not exists notes text;
alter table public.accounts add column if not exists created_at timestamptz default now();

create table if not exists public.invoices (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  doc_no text not null,
  doc_date date not null,
  party_name text not null,
  items jsonb not null default '[]'
);
alter table public.invoices add column if not exists doc_kind text default 'INV';
alter table public.invoices add column if not exists doc_type text default 'TAX';
alter table public.invoices add column if not exists ref_invoice_id uuid references public.invoices(id);
alter table public.invoices add column if not exists ref_doc_no text;
alter table public.invoices add column if not exists ref_doc_date date;
alter table public.invoices add column if not exists cn_reason text;
alter table public.invoices add column if not exists party_gstin text;
alter table public.invoices add column if not exists party_address text;
alter table public.invoices add column if not exists pos_code text;
alter table public.invoices add column if not exists supply_type text;
alter table public.invoices add column if not exists reverse_charge boolean default false;
alter table public.invoices add column if not exists seller jsonb;
alter table public.invoices add column if not exists reimbursements jsonb default '[]';
alter table public.invoices add column if not exists extra jsonb default '{}';
alter table public.invoices add column if not exists taxable numeric(14,2) default 0;
alter table public.invoices add column if not exists cgst numeric(14,2) default 0;
alter table public.invoices add column if not exists sgst numeric(14,2) default 0;
alter table public.invoices add column if not exists igst numeric(14,2) default 0;
alter table public.invoices add column if not exists reimb_total numeric(14,2) default 0;
alter table public.invoices add column if not exists round_off numeric(6,2) default 0;
alter table public.invoices add column if not exists total numeric(14,2) default 0;
alter table public.invoices add column if not exists tds_rate numeric(5,2) default 0;
alter table public.invoices add column if not exists tds_amount numeric(14,2) default 0;
alter table public.invoices add column if not exists amount_received numeric(14,2) default 0;
alter table public.invoices add column if not exists amount_credited numeric(14,2) default 0;
alter table public.invoices add column if not exists status text default 'Unpaid';
alter table public.invoices add column if not exists cancelled_at timestamptz;
alter table public.invoices add column if not exists cancel_reason text;
alter table public.invoices add column if not exists notes text;
alter table public.invoices add column if not exists created_at timestamptz default now();
comment on column public.invoices.amount_received is 'Settled by receipts = cash received + TDS deducted by the customer';

create table if not exists public.receipts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  invoice_id uuid not null references public.invoices(id),
  receipt_date date not null
);
alter table public.receipts add column if not exists amount numeric(14,2) default 0;
alter table public.receipts add column if not exists tds_amount numeric(14,2) default 0;
alter table public.receipts add column if not exists mode text default 'Bank';
alter table public.receipts add column if not exists reference text;
alter table public.receipts add column if not exists notes text;
alter table public.receipts add column if not exists account_id uuid references public.accounts(id);
alter table public.receipts add column if not exists created_at timestamptz default now();

create table if not exists public.purchases (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  supplier_name text not null,
  bill_no text not null,
  bill_date date not null,
  items jsonb not null default '[]'
);
alter table public.purchases add column if not exists supplier_gstin text;
alter table public.purchases add column if not exists supplier_state_code text;
alter table public.purchases add column if not exists supply_type text;
alter table public.purchases add column if not exists itc_eligible boolean default true;
alter table public.purchases add column if not exists itc_type text default 'Inputs';
alter table public.purchases add column if not exists reverse_charge boolean default false;
alter table public.purchases add column if not exists taxable numeric(14,2) default 0;
alter table public.purchases add column if not exists cgst numeric(14,2) default 0;
alter table public.purchases add column if not exists sgst numeric(14,2) default 0;
alter table public.purchases add column if not exists igst numeric(14,2) default 0;
alter table public.purchases add column if not exists round_off numeric(6,2) default 0;
alter table public.purchases add column if not exists total numeric(14,2) default 0;
alter table public.purchases add column if not exists tds_deducted numeric(14,2) default 0;
alter table public.purchases add column if not exists status text default 'Unpaid';
alter table public.purchases add column if not exists notes text;
alter table public.purchases add column if not exists expense_account_id uuid references public.accounts(id);
alter table public.purchases add column if not exists created_at timestamptz default now();

create table if not exists public.counters (
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  kind text not null,
  fy text not null,
  last_no int not null default 0,
  primary key (user_id, kind, fy)
);

create table if not exists public.audit_log (
  id bigserial primary key,
  user_id uuid,
  table_name text,
  row_id uuid,
  action text,
  changed_at timestamptz default now(),
  old_data jsonb,
  new_data jsonb
);
alter table public.audit_log add column if not exists actor uuid;

create table if not exists public.vouchers (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  vtype text not null,
  vno text not null,
  vdate date not null
);
alter table public.vouchers add column if not exists narration text;
alter table public.vouchers add column if not exists source_table text;
alter table public.vouchers add column if not exists source_id uuid;
alter table public.vouchers add column if not exists created_at timestamptz default now();

create table if not exists public.voucher_lines (
  id uuid primary key default gen_random_uuid(),
  voucher_id uuid not null references public.vouchers(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  account_id uuid not null references public.accounts(id) on delete restrict
);
alter table public.voucher_lines add column if not exists dr numeric(14,2) default 0;
alter table public.voucher_lines add column if not exists cr numeric(14,2) default 0;

-- ---------------------------------------------------------------------
-- 2. CHECK CONSTRAINTS (NOT VALID so old Day-4 rows never block)
-- ---------------------------------------------------------------------
do $$
declare c record;
begin
  for c in select * from (values
    ('profiles','profiles_profession_chk', $c$check (profession in ('ca','cs','cma','advocate','doctor','architect','consultant','it','trader'))$c$),
    ('profiles','profiles_registration_chk', $c$check (registration in ('regular','composition','unregistered'))$c$),
    ('profiles','profiles_fs_format_chk', $c$check (fs_format in ('noncorp','schedule3'))$c$),
    ('profiles','profiles_gstin_chk', $c$check (gstin is null or gstin = '' or gstin ~ '^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]{3}$')$c$),
    ('profiles','profiles_tds_chk', $c$check (tds_rate between 0 and 100)$c$),
    ('parties','parties_kind_chk', $c$check (kind in ('customer','vendor'))$c$),
    ('parties','parties_gstin_chk', $c$check (gstin is null or gstin = '' or gstin ~ '^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]{3}$')$c$),
    ('services','services_gst_chk', $c$check (gst_rate in (0,0.25,3,5,18,40,12,28))$c$),
    ('accounts','accounts_grp_chk', $c$check (public.grp_nature(grp) is not null)$c$),
    ('accounts','accounts_party_kind_chk', $c$check (party_kind is null or party_kind in ('customer','vendor'))$c$),
    ('invoices','invoices_kind_chk', $c$check (doc_kind in ('INV','CN'))$c$),
    ('invoices','invoices_doc_type_chk', $c$check (doc_type in ('TAX','RCM','BOS','NOGST'))$c$),
    ('invoices','invoices_supply_chk', $c$check (supply_type in ('intra','inter'))$c$),
    ('invoices','invoices_status_chk', $c$check (status in ('Unpaid','Part-paid','Paid','Cancelled','Issued'))$c$),
    ('invoices','invoices_gstin_chk', $c$check (party_gstin is null or party_gstin = '' or party_gstin ~ '^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]{3}$')$c$),
    ('receipts','receipts_mode_chk', $c$check (mode in ('Bank','UPI','Cash','Cheque'))$c$),
    ('receipts','receipts_amt_chk', $c$check (amount >= 0 and tds_amount >= 0)$c$),
    ('purchases','purchases_supply_chk', $c$check (supply_type in ('intra','inter'))$c$),
    ('purchases','purchases_status_chk', $c$check (status in ('Unpaid','Paid'))$c$),
    ('purchases','purchases_itc_type_chk', $c$check (itc_type in ('Inputs','Input services','Capital goods'))$c$),
    ('purchases','purchases_gstin_chk', $c$check (supplier_gstin is null or supplier_gstin = '' or supplier_gstin ~ '^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]{3}$')$c$),
    ('vouchers','vouchers_vtype_chk2', $c$check (vtype in ('Sales','Credit Note','Receipt','Payment','Contra','Journal','Purchase','Closing'))$c$),
    ('voucher_lines','voucher_lines_amt_chk', $c$check (dr >= 0 and cr >= 0 and ((dr > 0) <> (cr > 0)))$c$)
  ) as t(tbl, cname, def)
  loop
    if not exists (select 1 from pg_constraint where conname = c.cname) then
      execute format('alter table public.%I add constraint %I %s not valid', c.tbl, c.cname, c.def);
    end if;
  end loop;
end $$;

alter table public.vouchers drop constraint if exists vouchers_vtype_chk;  -- replaced by vouchers_vtype_chk2 (adds 'Closing')

-- ---------------------------------------------------------------------
-- 3. INDEXES
-- ---------------------------------------------------------------------
create index if not exists invoices_user_date_idx on public.invoices (user_id, doc_date);
create unique index if not exists invoices_user_docno_uq on public.invoices (user_id, doc_no);
create index if not exists invoices_ref_idx on public.invoices (ref_invoice_id);
create index if not exists purchases_user_date_idx on public.purchases (user_id, bill_date);
create index if not exists receipts_user_date_idx on public.receipts (user_id, receipt_date);
create index if not exists receipts_invoice_idx on public.receipts (invoice_id);
create index if not exists parties_user_idx on public.parties (user_id);
create index if not exists services_user_idx on public.services (user_id);
create unique index if not exists accounts_user_name_uq on public.accounts (user_id, lower(name));
create unique index if not exists accounts_user_key_uq on public.accounts (user_id, system_key);
create unique index if not exists accounts_user_party_uq on public.accounts (user_id, party_kind, lower(party_name));
create unique index if not exists vouchers_user_vno_uq on public.vouchers (user_id, vno);
create unique index if not exists vouchers_source_uq on public.vouchers (source_table, source_id);
create index if not exists vouchers_user_date_idx on public.vouchers (user_id, vdate);
create index if not exists voucher_lines_voucher_idx on public.voucher_lines (voucher_id);
create index if not exists voucher_lines_account_idx on public.voucher_lines (account_id);
create index if not exists audit_log_user_idx on public.audit_log (user_id, changed_at);

-- ---------------------------------------------------------------------
-- 3A. ACCESS: books, roles, module rights, two-factor login
-- Modules: sales (invoices, credit notes, receipts), purchases, vouchers (manual
-- vouchers, fixed assets, bank reconciliation), masters (parties, services, ledgers),
-- reports (reports, books, analysis, budgets), settings (business details, locks,
-- year-end, rebuild, audit log), users (members and their rights).
-- Levels: 0 no access, 1 view, 2 edit.
-- ---------------------------------------------------------------------
create or replace function public.role_level(p_role text, p_perms jsonb, p_module text) returns int
language plpgsql immutable as $$
declare base jsonb; eff jsonb; k text; v int;
begin
  base := case p_role
    when 'owner'      then '{"sales":2,"purchases":2,"vouchers":2,"masters":2,"reports":2,"settings":2,"users":2}'
    when 'accountant' then '{"sales":2,"purchases":2,"vouchers":2,"masters":2,"reports":2,"settings":1,"users":0}'
    when 'billing'    then '{"sales":2,"purchases":0,"vouchers":0,"masters":1,"reports":0,"settings":0,"users":0}'
    when 'auditor'    then '{"sales":1,"purchases":1,"vouchers":1,"masters":1,"reports":1,"settings":1,"users":0}'
    else                   '{"sales":1,"purchases":1,"vouchers":0,"masters":1,"reports":1,"settings":0,"users":0}'
  end::jsonb;
  eff := base;
  if p_role <> 'owner' and jsonb_typeof(p_perms) = 'object' then
    for k in select jsonb_object_keys(base) loop
      if p_perms ? k then
        v := least(greatest(coalesce((p_perms->>k)::int, 0), 0), 2);
        eff := eff || jsonb_build_object(k, v);
      end if;
    end loop;
  end if;
  return case p_module
    when 'parties' then greatest((eff->>'masters')::int, (eff->>'sales')::int, (eff->>'purchases')::int)
    when 'books'   then greatest((eff->>'reports')::int, (eff->>'vouchers')::int)
    when 'any'     then greatest((eff->>'sales')::int, (eff->>'purchases')::int, (eff->>'vouchers')::int, (eff->>'masters')::int,
                                 (eff->>'reports')::int, (eff->>'settings')::int, (eff->>'users')::int)
    else coalesce((eff->>p_module)::int, 0) end;
end $$;

create or replace function public.mfa_ok(p_book uuid) returns boolean
language plpgsql stable security definer set search_path = public as $$
declare aal text; has_factor boolean := false; req boolean;
begin
  begin aal := coalesce(auth.jwt()->>'aal', 'aal1'); exception when others then aal := 'aal1'; end;
  if aal = 'aal2' then return true; end if;
  begin
    execute 'select exists (select 1 from auth.mfa_factors f where f.user_id = $1 and f.status::text = ''verified'')' into has_factor using auth.uid();
  exception when others then has_factor := false;
  end;
  if has_factor then return false; end if;          -- has 2FA but has not completed the second step
  select coalesce(require_mfa, false) into req from profiles where user_id = p_book;
  return not coalesce(req, false);                  -- these books insist on 2FA
end $$;

create or replace function public.book_perm(p_book uuid, p_module text) returns int
language plpgsql stable security definer set search_path = public as $$
declare m book_members;
begin
  if auth.uid() is null or p_book is null then return 0; end if;
  select * into m from book_members where book_id = p_book and user_id = auth.uid();
  if not found then return 0; end if;
  if not public.mfa_ok(p_book) then return 0; end if;
  return public.role_level(m.role, m.perms, p_module);
end $$;

-- the books chosen in the app (sent as the x-book-id request header); default: the person's own books
create or replace function public.current_book() returns uuid
language plpgsql stable security definer set search_path = public as $$
declare h text; b uuid;
begin
  if auth.uid() is null then return null; end if;
  begin h := nullif(current_setting('request.headers', true)::json->>'x-book-id', ''); exception when others then h := null; end;
  if h is null then return auth.uid(); end if;
  begin b := h::uuid; exception when others then raise exception 'The selected books are not valid. Choose them again.'; end;
  return b;
end $$;

create or replace function public.require_book(p_module text, p_level int) returns uuid
language plpgsql stable security definer set search_path = public as $$
declare b uuid := public.current_book(); lvl int;
begin
  if auth.uid() is null then raise exception 'Please log in again.'; end if;
  if not exists (select 1 from book_members where book_id = b and user_id = auth.uid()) then
    raise exception 'You do not have access to these books.';
  end if;
  if not public.mfa_ok(b) then raise exception 'Two-factor login is needed for these books. Complete it in Settings > Security.'; end if;
  lvl := public.book_perm(b, p_module);
  if lvl < p_level then
    raise exception 'Your access does not allow this (% — %).',
      case p_module when 'sales' then 'sales and receipts' when 'purchases' then 'purchases' when 'vouchers' then 'vouchers and assets'
                    when 'masters' then 'parties, services and ledgers' when 'reports' then 'reports and books' when 'settings' then 'settings'
                    when 'users' then 'users' when 'parties' then 'parties and services' when 'books' then 'books of account' else p_module end,
      case p_level when 1 then 'view' else 'change' end;
  end if;
  return b;
end $$;

-- ---------------------------------------------------------------------
-- 4. ROW LEVEL SECURITY (5 more tables are added in section 14)
-- ---------------------------------------------------------------------
alter table public.profiles      enable row level security;
alter table public.parties       enable row level security;
alter table public.services      enable row level security;
alter table public.invoices      enable row level security;
alter table public.receipts      enable row level security;
alter table public.purchases     enable row level security;
alter table public.counters      enable row level security;
alter table public.audit_log     enable row level security;
alter table public.accounts      enable row level security;
alter table public.vouchers      enable row level security;
alter table public.voucher_lines enable row level security;

alter table public.book_members  enable row level security;

do $$
declare p record;
begin
  -- remove every old policy on our tables, then create the new set
  for p in select schemaname, tablename, policyname from pg_policies
           where schemaname = 'public' and tablename in
           ('profiles','parties','services','invoices','receipts','purchases','counters','audit_log','accounts','vouchers','voucher_lines','book_members')
  loop
    execute format('drop policy if exists %I on %I.%I', p.policyname, p.schemaname, p.tablename);
  end loop;

  -- business details: everyone in the books can read; settings rights to change
  create policy profiles_sel on public.profiles for select to authenticated using (public.book_perm(user_id,'any') >= 1);
  -- no insert policy: books are created only by create_book() or for the first login
  create policy profiles_upd on public.profiles for update to authenticated using (public.book_perm(user_id,'settings') >= 2) with check (public.book_perm(user_id,'settings') >= 2);

  -- parties and services: billing and purchase staff may add them; masters rights to delete
  create policy parties_sel on public.parties for select to authenticated using (public.book_perm(user_id,'any') >= 1);
  create policy parties_ins on public.parties for insert to authenticated with check (public.book_perm(user_id,'parties') >= 2);
  create policy parties_upd on public.parties for update to authenticated using (public.book_perm(user_id,'parties') >= 2) with check (public.book_perm(user_id,'parties') >= 2);
  create policy parties_del on public.parties for delete to authenticated using (public.book_perm(user_id,'masters') >= 2);
  create policy services_sel on public.services for select to authenticated using (public.book_perm(user_id,'any') >= 1);
  create policy services_ins on public.services for insert to authenticated with check (public.book_perm(user_id,'parties') >= 2);
  create policy services_upd on public.services for update to authenticated using (public.book_perm(user_id,'parties') >= 2) with check (public.book_perm(user_id,'parties') >= 2);
  create policy services_del on public.services for delete to authenticated using (public.book_perm(user_id,'masters') >= 2);

  -- ledgers
  create policy accounts_sel on public.accounts for select to authenticated using (public.book_perm(user_id,'any') >= 1);
  create policy accounts_ins on public.accounts for insert to authenticated with check (public.book_perm(user_id,'masters') >= 2);
  create policy accounts_upd on public.accounts for update to authenticated using (public.book_perm(user_id,'masters') >= 2) with check (public.book_perm(user_id,'masters') >= 2);
  create policy accounts_del on public.accounts for delete to authenticated using (public.book_perm(user_id,'masters') >= 2);

  -- invoices: statutory record — read and create only (no UPDATE / DELETE policy)
  create policy invoices_sel on public.invoices for select to authenticated using (public.book_perm(user_id,'sales') >= 1);
  create policy invoices_ins on public.invoices for insert to authenticated with check (public.book_perm(user_id,'sales') >= 2);

  create policy receipts_sel on public.receipts for select to authenticated using (public.book_perm(user_id,'sales') >= 1);
  create policy receipts_ins on public.receipts for insert to authenticated with check (public.book_perm(user_id,'sales') >= 2);
  create policy receipts_upd on public.receipts for update to authenticated using (public.book_perm(user_id,'sales') >= 2) with check (public.book_perm(user_id,'sales') >= 2);
  create policy receipts_del on public.receipts for delete to authenticated using (public.book_perm(user_id,'sales') >= 2);

  create policy purchases_sel on public.purchases for select to authenticated using (public.book_perm(user_id,'purchases') >= 1);
  create policy purchases_ins on public.purchases for insert to authenticated with check (public.book_perm(user_id,'purchases') >= 2);
  create policy purchases_upd on public.purchases for update to authenticated using (public.book_perm(user_id,'purchases') >= 2) with check (public.book_perm(user_id,'purchases') >= 2);
  create policy purchases_del on public.purchases for delete to authenticated using (public.book_perm(user_id,'purchases') >= 2);

  -- read-only tables
  create policy audit_log_sel on public.audit_log for select to authenticated using (public.book_perm(user_id,'settings') >= 1);
  create policy vouchers_sel on public.vouchers for select to authenticated using (public.book_perm(user_id,'books') >= 1);
  create policy voucher_lines_sel on public.voucher_lines for select to authenticated using (public.book_perm(user_id,'books') >= 1);
  create policy book_members_sel on public.book_members for select to authenticated using (user_id = auth.uid() or public.book_perm(book_id,'users') >= 1);
  -- counters: no policy at all (only next_doc_no touches it)
end $$;

-- ---------------------------------------------------------------------
-- 5. INTERNAL HELPERS (security definer, never granted to users)
-- ---------------------------------------------------------------------
create or replace function public.require_user() returns uuid
language plpgsql stable security definer set search_path = public as $$
declare u uuid := auth.uid();
begin
  if u is null then raise exception 'Please log in again.'; end if;
  return u;
end $$;

create or replace function public.set_internal() returns void
language sql security definer set search_path = public as $$
  select set_config('app.internal','on', true)
$$;

create or replace function public.is_internal() returns boolean
language sql stable as $$ select coalesce(current_setting('app.internal', true),'') = 'on' $$;

create or replace function public.assert_open(p_user uuid, p_date date, p_module text) returns void
language plpgsql stable security definer set search_path = public as $$
declare lk date; ml date; lbl text;
begin
  if auth.uid() is null or p_date is null then return; end if;  -- dashboard / admin operations
  select books_locked_upto,
         case p_module when 'sales' then lock_sales when 'purchases' then lock_purchases when 'vouchers' then lock_vouchers end
    into lk, ml from profiles where user_id = p_user;
  if lk is not null and p_date <= lk then
    raise exception 'Books are locked up to %. Change the lock date in Accounts > Settings first.', to_char(lk,'DD-MM-YYYY');
  end if;
  if ml is not null and p_date <= ml then
    lbl := case p_module when 'sales' then 'Sales, credit notes and receipts are' when 'purchases' then 'Purchases are' else 'Manual vouchers are' end;
    raise exception '% locked up to %. Change the lock in Accounts > Settings first.', lbl, to_char(ml,'DD-MM-YYYY');
  end if;
end $$;

create or replace function public.assert_books_open(p_user uuid, p_date date) returns void
language plpgsql stable security definer set search_path = public as $$
begin perform public.assert_open(p_user, p_date, null); end $$;

create or replace function public.next_no(p_user uuid, p_kind text, p_fy text) returns int
language plpgsql security definer set search_path = public as $$
declare n int;
begin
  insert into counters (user_id, kind, fy, last_no) values (p_user, p_kind, p_fy, 1)
  on conflict (user_id, kind, fy) do update set last_no = counters.last_no + 1
  returning last_no into n;
  return n;
end $$;

create or replace function public.next_doc_no(p_kind text, p_fy text) returns int
language plpgsql security definer set search_path = public as $$
declare u uuid := public.require_book('sales', 2);
begin
  if p_kind is null or p_fy !~ '^[0-9]{2}-[0-9]{2}$' then raise exception 'Bad number series.'; end if;
  return public.next_no(u, upper(p_kind), p_fy);
end $$;

-- ---------------------------------------------------------------------
-- 6. CHART OF ACCOUNTS
-- ---------------------------------------------------------------------
create or replace function public.ensure_books_for(p_user uuid) returns void
language plpgsql security definer set search_path = public as $$
declare pr profiles; r record; seeded boolean;
begin
  perform public.set_internal();
  select * into pr from profiles where user_id = p_user;
  if not found then
    insert into profiles (user_id, email) select id, email from auth.users where id = p_user on conflict do nothing;
    select * into pr from profiles where user_id = p_user;
  end if;

  for r in select * from (values
      ('cash',        'Cash',                               'Cash-in-Hand'),
      ('bank',        'Bank Account',                       'Bank Accounts'),
      ('income',      public.income_ledger_name(coalesce(pr.profession,'trader')), 'Sales Accounts'),
      ('purchases',   'Purchases & Expenses',               'Purchase Accounts'),
      ('out_cgst',    'Output CGST',                        'Duties & Taxes'),
      ('out_sgst',    'Output SGST',                        'Duties & Taxes'),
      ('out_igst',    'Output IGST',                        'Duties & Taxes'),
      ('in_cgst',     'Input CGST',                         'Duties & Taxes'),
      ('in_sgst',     'Input SGST',                         'Duties & Taxes'),
      ('in_igst',     'Input IGST',                         'Duties & Taxes'),
      ('rcm_payable', 'GST Payable under Reverse Charge',   'Duties & Taxes'),
      ('tds_recv',    'TDS Receivable',                     'Loans & Advances'),
      ('tds_pay',     'TDS Payable',                        'Duties & Taxes'),
      ('reimb',       'Reimbursable Expenses (Pure Agent)', 'Current Assets'),
      ('round_off',   'Round Off',                          'Indirect Expenses'),
      ('capital',     'Capital Account',                    'Capital Account')
    ) as t(k, nm, g)
  loop
    if not exists (select 1 from accounts where user_id = p_user and system_key = r.k) then
      -- adopt an existing ledger of the same name, if any
      update accounts set system_key = r.k, grp = r.g
       where user_id = p_user and lower(name) = lower(r.nm) and system_key is null and party_kind is null;
      if not found then
        insert into accounts (user_id, name, grp, system_key)
        values (p_user, case when exists (select 1 from accounts where user_id = p_user and lower(name) = lower(r.nm))
                             then r.nm || ' (System)' else r.nm end, r.g, r.k);
      end if;
    end if;
  end loop;

  seeded := coalesce(pr.books_seeded, false);
  if not seeded then
    for r in select * from (values
        ('Rent','Indirect Expenses'), ('Salaries & Wages','Employee Costs'), ('Staff Welfare','Employee Costs'),
        ('Electricity Charges','Indirect Expenses'), ('Telephone & Internet','Indirect Expenses'),
        ('Printing & Stationery','Indirect Expenses'), ('Travelling & Conveyance','Indirect Expenses'),
        ('Legal & Professional Charges','Indirect Expenses'), ('Repairs & Maintenance','Indirect Expenses'),
        ('Office Expenses','Indirect Expenses'), ('Subscriptions & Memberships','Indirect Expenses'),
        ('Bank Charges','Finance Costs'), ('Interest on Loans','Finance Costs'), ('Depreciation','Depreciation'),
        ('Interest Income','Indirect Income'), ('Drawings','Capital Account'),
        ('Furniture & Fixtures','Fixed Assets'), ('Computers','Fixed Assets'), ('Office Equipment','Fixed Assets'),
        ('Security Deposits','Deposits'), ('Advance Tax','Loans & Advances'), ('Closing Stock','Stock-in-Hand'),
        ('Income-tax Expense','Tax Expense'), ('Provision for Expenses','Provisions')
      ) as t(nm, g)
    loop
      insert into accounts (user_id, name, grp)
      select p_user, r.nm, r.g where not exists (select 1 from accounts where user_id = p_user and lower(name) = lower(r.nm));
    end loop;
    update profiles set books_seeded = true where user_id = p_user;
  end if;
end $$;

create or replace function public.acct(p_user uuid, p_key text) returns uuid
language plpgsql security definer set search_path = public as $$
declare a uuid;
begin
  select id into a from accounts where user_id = p_user and system_key = p_key;
  if a is null then
    perform public.ensure_books_for(p_user);
    select id into a from accounts where user_id = p_user and system_key = p_key;
  end if;
  if a is null then raise exception 'System ledger % is missing.', p_key; end if;
  return a;
end $$;

create or replace function public.party_acct(p_user uuid, p_kind text, p_name text) returns uuid
language plpgsql security definer set search_path = public as $$
declare a uuid; nm text; i int := 1; g text;
begin
  if p_name is null or btrim(p_name) = '' then raise exception 'Party name is required.'; end if;
  select id into a from accounts where user_id = p_user and party_kind = p_kind and lower(party_name) = lower(btrim(p_name));
  if a is not null then return a; end if;
  perform public.set_internal();
  g := case p_kind when 'customer' then 'Sundry Debtors' else 'Sundry Creditors' end;
  nm := btrim(p_name);
  while exists (select 1 from accounts where user_id = p_user and lower(name) = lower(nm)) loop
    nm := btrim(p_name) || case when i = 1 then case p_kind when 'customer' then ' (Customer)' else ' (Vendor)' end
                                else ' (' || initcap(p_kind) || ' ' || i || ')' end;
    i := i + 1;
  end loop;
  insert into accounts (user_id, name, grp, party_kind, party_name)
  values (p_user, nm, g, p_kind, btrim(p_name)) returning id into a;
  return a;
end $$;

-- p_lines: [{"a": account_id, "amt": signed amount (+ debit / - credit)}]
create or replace function public.voucher_write(p_user uuid, p_vtype text, p_vno_kind text, p_vno text, p_vdate date,
                                                p_narr text, p_src_table text, p_src_id uuid, p_lines jsonb) returns uuid
language plpgsql security definer set search_path = public as $$
declare v vouchers; l jsonb; amt numeric; vid uuid; no text := p_vno;
begin
  perform public.set_internal();
  select * into v from vouchers where source_table = p_src_table and source_id = p_src_id;
  if found then
    if no is null then
      no := case when public.fy_of(v.vdate) = public.fy_of(p_vdate) then v.vno else null end;
    end if;
  end if;
  if no is null then
    loop
      no := p_vno_kind || '/' || public.fy_of(p_vdate) || '/' || lpad(public.next_no(p_user, p_vno_kind, public.fy_of(p_vdate))::text, 4, '0');
      exit when not exists (select 1 from vouchers where user_id = p_user and vno = no and id is distinct from v.id);
    end loop;
  end if;
  if v.id is not null then
    update vouchers set vtype = p_vtype, vno = no, vdate = p_vdate, narration = p_narr where id = v.id;
    delete from voucher_lines where voucher_id = v.id;
    vid := v.id;
  else
    insert into vouchers (user_id, vtype, vno, vdate, narration, source_table, source_id)
    values (p_user, p_vtype, no, p_vdate, p_narr, p_src_table, p_src_id) returning id into vid;
  end if;
  for l in select * from jsonb_array_elements(p_lines) loop
    amt := round(coalesce((l->>'amt')::numeric, 0), 2);
    if amt > 0 then
      insert into voucher_lines (voucher_id, user_id, account_id, dr, cr) values (vid, p_user, (l->>'a')::uuid, amt, 0);
    elsif amt < 0 then
      insert into voucher_lines (voucher_id, user_id, account_id, dr, cr) values (vid, p_user, (l->>'a')::uuid, 0, -amt);
    end if;
  end loop;
  return vid;
end $$;

create or replace function public.voucher_remove(p_src_table text, p_src_id uuid) returns void
language plpgsql security definer set search_path = public as $$
begin
  perform public.set_internal();
  delete from vouchers where source_table = p_src_table and source_id = p_src_id;
end $$;

-- ---------------------------------------------------------------------
-- 7. POSTING (documents -> vouchers)
-- ---------------------------------------------------------------------
create or replace function public.post_invoice(p_id uuid) returns void
language plpgsql security definer set search_path = public as $$
declare i invoices; s numeric; cust uuid; lines jsonb := '[]'; narr text;
begin
  select * into i from invoices where id = p_id;
  if not found then return; end if;
  if i.status = 'Cancelled' then perform public.voucher_remove('invoices', i.id); return; end if;
  s := case when i.doc_kind = 'CN' then -1 else 1 end;
  cust := public.party_acct(i.user_id, 'customer', i.party_name);
  lines := lines || jsonb_build_object('a', cust, 'amt', s * i.total)
                 || jsonb_build_object('a', public.acct(i.user_id,'income'), 'amt', -s * i.taxable)
                 || jsonb_build_object('a', public.acct(i.user_id,'reimb'),  'amt', -s * i.reimb_total)
                 || jsonb_build_object('a', public.acct(i.user_id,'round_off'), 'amt', -s * i.round_off);
  if i.doc_type = 'TAX' then
    lines := lines || jsonb_build_object('a', public.acct(i.user_id,'out_cgst'), 'amt', -s * i.cgst)
                   || jsonb_build_object('a', public.acct(i.user_id,'out_sgst'), 'amt', -s * i.sgst)
                   || jsonb_build_object('a', public.acct(i.user_id,'out_igst'), 'amt', -s * i.igst);
  end if;
  narr := case when i.doc_kind = 'CN'
    then 'Credit note to ' || i.party_name || ' against ' || coalesce(i.ref_doc_no,'') || coalesce(' — ' || i.cn_reason, '')
    else 'Invoice to ' || i.party_name end;
  perform public.voucher_write(i.user_id, case when i.doc_kind = 'CN' then 'Credit Note' else 'Sales' end,
                               null, i.doc_no, i.doc_date, narr, 'invoices', i.id, lines);
end $$;

create or replace function public.post_receipt(p_id uuid) returns void
language plpgsql security definer set search_path = public as $$
declare r receipts; i invoices; cust uuid; bank uuid;
begin
  select * into r from receipts where id = p_id;
  if not found then return; end if;
  select * into i from invoices where id = r.invoice_id;
  cust := public.party_acct(r.user_id, 'customer', i.party_name);
  bank := coalesce(r.account_id, public.acct(r.user_id, case when r.mode = 'Cash' then 'cash' else 'bank' end));
  perform public.voucher_write(r.user_id, 'Receipt', 'RCT', null, r.receipt_date,
    'Received from ' || i.party_name || ' against ' || i.doc_no || coalesce(' — ' || r.mode || ' ' || nullif(r.reference,''), ' — ' || r.mode),
    'receipts', r.id,
    jsonb_build_array(
      jsonb_build_object('a', bank, 'amt', r.amount),
      jsonb_build_object('a', public.acct(r.user_id,'tds_recv'), 'amt', r.tds_amount),
      jsonb_build_object('a', cust, 'amt', -(r.amount + r.tds_amount))));
end $$;

create or replace function public.post_purchase(p_id uuid) returns void
language plpgsql security definer set search_path = public as $$
declare p purchases; tax numeric; vend uuid; exp uuid; lines jsonb := '[]';
begin
  select * into p from purchases where id = p_id;
  if not found then return; end if;
  tax := p.cgst + p.sgst + p.igst;
  vend := public.party_acct(p.user_id, 'vendor', p.supplier_name);
  exp := coalesce(p.expense_account_id, public.acct(p.user_id, 'purchases'));
  lines := lines || jsonb_build_object('a', exp, 'amt', p.taxable + case when p.itc_eligible then 0 else tax end);
  if p.itc_eligible then
    lines := lines || jsonb_build_object('a', public.acct(p.user_id,'in_cgst'), 'amt', p.cgst)
                   || jsonb_build_object('a', public.acct(p.user_id,'in_sgst'), 'amt', p.sgst)
                   || jsonb_build_object('a', public.acct(p.user_id,'in_igst'), 'amt', p.igst);
  end if;
  if p.reverse_charge then
    lines := lines || jsonb_build_object('a', public.acct(p.user_id,'rcm_payable'), 'amt', -tax);
  end if;
  lines := lines || jsonb_build_object('a', public.acct(p.user_id,'round_off'), 'amt', p.round_off)
                 || jsonb_build_object('a', vend, 'amt', -p.total);
  if p.tds_deducted > 0 then
    lines := lines || jsonb_build_object('a', vend, 'amt', p.tds_deducted)
                   || jsonb_build_object('a', public.acct(p.user_id,'tds_pay'), 'amt', -p.tds_deducted);
  end if;
  perform public.voucher_write(p.user_id, 'Purchase', 'PUR', null, p.bill_date,
    'Bill ' || p.bill_no || ' of ' || p.supplier_name || case when p.reverse_charge then ' (reverse charge)' else '' end,
    'purchases', p.id, lines);
end $$;

-- deferred check: every voucher must balance
create or replace function public.tg_voucher_balance() returns trigger
language plpgsql security definer set search_path = public as $$
declare vid uuid := coalesce(new.voucher_id, old.voucher_id); d numeric; c numeric; n int;
begin
  if not exists (select 1 from vouchers where id = vid) then return null; end if;
  select coalesce(sum(dr),0), coalesce(sum(cr),0), count(*) into d, c, n from voucher_lines where voucher_id = vid;
  if d <> c then raise exception 'Voucher does not balance (Dr % / Cr %).', d, c; end if;
  if n < 2 then raise exception 'A voucher needs at least two lines.'; end if;
  if exists (select 1 from voucher_lines l join accounts a on a.id = l.account_id
             where l.voucher_id = vid and a.user_id <> l.user_id) then
    raise exception 'Ledger does not belong to you.';
  end if;
  return null;
end $$;
drop trigger if exists voucher_lines_balance on public.voucher_lines;
create constraint trigger voucher_lines_balance after insert or update or delete on public.voucher_lines
  deferrable initially deferred for each row execute function public.tg_voucher_balance();

-- ---------------------------------------------------------------------
-- 8. PROFILE TRIGGERS
-- ---------------------------------------------------------------------
-- Only the first login of the project gets its own books automatically (the practice owner).
-- Everyone else starts with no books until an owner adds them (Settings > Users & Access).
create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if not exists (select 1 from public.profiles) then
    insert into public.profiles (user_id, email) values (new.id, new.email) on conflict (user_id) do nothing;
  end if;
  return new;
end $$;
drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users for each row execute function public.handle_new_user();
insert into public.profiles (user_id, email)
  select id, email from auth.users where not exists (select 1 from public.profiles) order by created_at limit 1
  on conflict (user_id) do nothing;

create or replace function public.tg_profiles_before() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if tg_op = 'UPDATE' then
    new.user_id := old.user_id;
    if not public.is_internal() then
      new.books_built := old.books_built;
      new.books_seeded := old.books_seeded;
      -- lock dates change only through set_books_lock(), which records a reason
      new.books_locked_upto := old.books_locked_upto;
      new.lock_sales := old.lock_sales; new.lock_purchases := old.lock_purchases; new.lock_vouchers := old.lock_vouchers;
      new.require_mfa := old.require_mfa; new.created_by := old.created_by;
    end if;
  end if;
  new.gstin := nullif(upper(btrim(coalesce(new.gstin,''))),'');
  new.pan := nullif(upper(btrim(coalesce(new.pan,''))),'');
  new.invoice_prefix := upper(btrim(coalesce(nullif(new.invoice_prefix,''),'INV')));
  if new.invoice_prefix !~ '^[A-Z]{1,5}$' then raise exception 'Invoice prefix must be 1 to 5 letters.'; end if;
  if new.invoice_prefix in ('CN','RCT','PMT','CNT','JV','PUR','CLS') then
    raise exception 'Invoice prefix % is reserved. Choose another.', new.invoice_prefix;
  end if;
  if new.state_code is not null and new.state_code <> '' and new.state_code !~ '^[0-9]{2}$' then
    raise exception 'Choose a valid state.';
  end if;
  new.updated_at := now();
  return new;
end $$;
drop trigger if exists profiles_before on public.profiles;
create trigger profiles_before before insert or update on public.profiles for each row execute function public.tg_profiles_before();

create or replace function public.tg_profiles_after() returns trigger
language plpgsql security definer set search_path = public as $$
declare nm text;
begin
  if new.profession is distinct from old.profession then
    perform public.set_internal();
    nm := public.income_ledger_name(new.profession);
    if not exists (select 1 from accounts where user_id = new.user_id and lower(name) = lower(nm) and system_key is distinct from 'income') then
      update accounts set name = nm where user_id = new.user_id and system_key = 'income';
    end if;
  end if;
  return null;
end $$;
drop trigger if exists profiles_after on public.profiles;
create trigger profiles_after after update on public.profiles for each row execute function public.tg_profiles_after();

-- ---------------------------------------------------------------------
-- 9. ACCOUNTS AND PARTIES TRIGGERS
-- ---------------------------------------------------------------------
create or replace function public.tg_accounts_guard() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if tg_op = 'DELETE' then
    if public.is_internal() or auth.uid() is null then return old; end if;
    if old.system_key is not null then raise exception 'System ledger "%" cannot be deleted.', old.name; end if;
    if exists (select 1 from voucher_lines where account_id = old.id)
       or exists (select 1 from receipts where account_id = old.id)
       or exists (select 1 from purchases where expense_account_id = old.id) then
      raise exception 'Ledger "%" has entries and cannot be deleted.', old.name;
    end if;
    return old;
  end if;

  new.name := btrim(coalesce(new.name,''));
  if new.name = '' then raise exception 'Ledger name is required.'; end if;
  new.opening := round(coalesce(new.opening,0), 2);
  if public.grp_nature(new.grp) is null then raise exception 'Choose a valid group.'; end if;

  if tg_op = 'INSERT' then
    if not public.is_internal() then
      new.user_id := public.require_book('masters', 2);
      new.system_key := null; new.party_kind := null; new.party_name := null;
    end if;
  else
    new.user_id := old.user_id;
    if not public.is_internal() then
      new.system_key := old.system_key; new.party_kind := old.party_kind; new.party_name := old.party_name;
      if (old.system_key is not null or old.party_kind is not null) and new.grp <> old.grp then
        raise exception 'System and party ledgers keep their group.';
      end if;
    end if;
  end if;
  if public.grp_nature(new.grp) in ('I','E') and new.opening <> 0 then
    raise exception 'Opening balance is allowed only for asset and liability ledgers.';
  end if;
  if exists (select 1 from accounts where user_id = new.user_id and lower(name) = lower(new.name) and id <> new.id) then
    raise exception 'A ledger named "%" already exists.', new.name;
  end if;
  return new;
end $$;
drop trigger if exists accounts_guard on public.accounts;
create trigger accounts_guard before insert or update or delete on public.accounts for each row execute function public.tg_accounts_guard();

create or replace function public.tg_parties_before() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if tg_op = 'INSERT' then new.user_id := public.require_book('parties', 2); else new.user_id := old.user_id; end if;
  new.kind := coalesce(nullif(new.kind,''),'customer');
  new.name := btrim(coalesce(new.name,''));
  if new.name = '' then raise exception 'Name is required.'; end if;
  new.gstin := nullif(upper(btrim(coalesce(new.gstin,''))),'');
  new.pan := nullif(upper(btrim(coalesce(new.pan,''))),'');
  return new;
end $$;
drop trigger if exists parties_before on public.parties;
create trigger parties_before before insert or update on public.parties for each row execute function public.tg_parties_before();

create or replace function public.tg_parties_after() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  perform public.party_acct(new.user_id, new.kind, new.name);
  return null;
end $$;
drop trigger if exists parties_after on public.parties;
create trigger parties_after after insert on public.parties for each row execute function public.tg_parties_after();

create or replace function public.tg_services_before() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if tg_op = 'INSERT' then new.user_id := public.require_book('parties', 2); else new.user_id := old.user_id; end if;
  new.name := btrim(coalesce(new.name,''));
  if new.name = '' then raise exception 'Service name is required.'; end if;
  if not public.gst_rate_ok(coalesce(new.gst_rate,18)) then raise exception 'Choose a valid GST rate.'; end if;
  if coalesce(new.rate,0) < 0 then raise exception 'Rate cannot be negative.'; end if;
  return new;
end $$;
drop trigger if exists services_before on public.services;
create trigger services_before before insert or update on public.services for each row execute function public.tg_services_before();

-- ---------------------------------------------------------------------
-- 10. INVOICES AND CREDIT NOTES
-- ---------------------------------------------------------------------
create or replace function public.tg_invoices_before_insert() returns trigger
language plpgsql security definer set search_path = public as $$
declare
  u uuid := public.require_book('sales', 2);
  pr profiles; o invoices;
  it jsonb; out_items jsonb := '[]'; rb jsonb; out_reimb jsonb := '[]';
  q numeric; rt numeric; dsc numeric; g numeric; tx numeric; c numeric; s numeric; ig numeric;
  t_tax numeric := 0; t_c numeric := 0; t_s numeric := 0; t_i numeric := 0; t_r numeric := 0;
  payable numeric; bal numeric; n int; prefix text; nline int := 0; descr text;
begin
  new.user_id := u;
  select * into pr from profiles where user_id = u;
  if not found or coalesce(btrim(pr.business_name),'') = '' or coalesce(pr.state_code,'') = '' then
    raise exception 'Fill business name and state in My Business first.';
  end if;
  new.doc_kind := coalesce(new.doc_kind, 'INV');
  if new.doc_kind not in ('INV','CN') then raise exception 'Unknown document kind.'; end if;
  if new.doc_date is null then raise exception 'Date is required.'; end if;
  perform public.assert_open(u, new.doc_date, 'sales');

  if new.doc_kind = 'CN' then
    select * into o from invoices where id = new.ref_invoice_id and user_id = u;
    if not found or o.doc_kind <> 'INV' then raise exception 'Original invoice not found.'; end if;
    if o.status = 'Cancelled' then raise exception 'The original invoice is cancelled.'; end if;
    if new.doc_date < o.doc_date then raise exception 'Credit note date cannot be before the invoice date.'; end if;
    if coalesce(btrim(new.cn_reason),'') = '' then raise exception 'Reason for the credit note is required.'; end if;
    new.party_name := o.party_name; new.party_gstin := o.party_gstin; new.party_address := o.party_address;
    new.pos_code := o.pos_code; new.doc_type := o.doc_type; new.ref_doc_no := o.doc_no; new.ref_doc_date := o.doc_date;
    new.tds_rate := o.tds_rate; new.extra := coalesce(o.extra,'{}');
  else
    new.ref_invoice_id := null; new.ref_doc_no := null; new.ref_doc_date := null; new.cn_reason := null;
    new.doc_type := coalesce(new.doc_type,'TAX');
    if pr.registration = 'composition' then new.doc_type := 'BOS';
    elsif pr.registration = 'unregistered' then new.doc_type := 'NOGST';
    elsif new.doc_type = 'NOGST' then raise exception 'A GST-registered business cannot issue a No-GST invoice. Use Bill of Supply for exempt supplies.';
    end if;
    if new.doc_type not in ('TAX','RCM','BOS','NOGST') then raise exception 'Unknown document type.'; end if;
  end if;

  new.party_name := btrim(coalesce(new.party_name,''));
  if new.party_name = '' then raise exception 'Customer name is required.'; end if;
  new.party_gstin := nullif(upper(btrim(coalesce(new.party_gstin,''))),'');
  if new.party_gstin is not null and new.party_gstin !~ '^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]{3}$' then
    raise exception 'GSTIN must be 15 characters in the GSTIN pattern.';
  end if;
  if coalesce(new.pos_code,'') !~ '^[0-9]{2}$' then raise exception 'Place of supply is required.'; end if;
  new.supply_type := case when new.pos_code = pr.state_code then 'intra' else 'inter' end;
  new.reverse_charge := (new.doc_type = 'RCM');

  -- lines
  if new.items is null or jsonb_typeof(new.items) <> 'array' or jsonb_array_length(new.items) = 0 then
    raise exception 'Add at least one item.';
  end if;
  for it in select * from jsonb_array_elements(new.items) loop
    nline := nline + 1;
    descr := btrim(coalesce(it->>'description',''));
    if descr = '' then raise exception 'Line %: description is required.', nline; end if;
    begin
      q := coalesce(nullif(it->>'qty','')::numeric, 0);
      rt := nullif(it->>'rate','')::numeric;
      dsc := coalesce(nullif(it->>'disc','')::numeric, 0);
      g := coalesce(nullif(it->>'gst_rate','')::numeric, 18);
    exception when others then raise exception 'Line %: numbers are not valid.', nline;
    end;
    if q <= 0 then raise exception 'Line %: quantity must be more than 0.', nline; end if;
    if rt is null or rt < 0 then raise exception 'Line %: rate is required.', nline; end if;
    if dsc < 0 or dsc > 100 then raise exception 'Line %: discount must be between 0 and 100.', nline; end if;
    if new.doc_type in ('BOS','NOGST') then g := 0; end if;
    if not public.gst_rate_ok(g) then raise exception 'Line %: GST rate % is not allowed.', nline, g; end if;
    tx := round(q * rt * (1 - dsc/100), 2);
    if new.supply_type = 'intra' then c := round(tx * g / 200, 2); s := c; ig := 0;
    else c := 0; s := 0; ig := round(tx * g / 100, 2); end if;
    t_tax := t_tax + tx; t_c := t_c + c; t_s := t_s + s; t_i := t_i + ig;
    out_items := out_items || jsonb_build_object(
      'description', descr, 'hsn_sac', btrim(coalesce(it->>'hsn_sac','')), 'qty', q,
      'unit', coalesce(nullif(btrim(it->>'unit'),''),'Nos'), 'rate', rt, 'disc', dsc, 'gst_rate', g,
      'taxable', tx, 'cgst', c, 'sgst', s, 'igst', ig, 'gst_amount', c + s + ig);
  end loop;

  if new.reimbursements is not null and jsonb_typeof(new.reimbursements) = 'array' then
    for rb in select * from jsonb_array_elements(new.reimbursements) loop
      if btrim(coalesce(rb->>'description','')) = '' and coalesce(nullif(rb->>'amount','')::numeric,0) = 0 then continue; end if;
      if btrim(coalesce(rb->>'description','')) = '' then raise exception 'Reimbursement description is required.'; end if;
      if coalesce(nullif(rb->>'amount','')::numeric,0) <= 0 then raise exception 'Reimbursement amount must be more than 0.'; end if;
      out_reimb := out_reimb || jsonb_build_object('description', btrim(rb->>'description'), 'amount', round((rb->>'amount')::numeric,2));
      t_r := t_r + round((rb->>'amount')::numeric, 2);
    end loop;
  end if;

  new.items := out_items; new.reimbursements := out_reimb;
  new.taxable := t_tax; new.cgst := t_c; new.sgst := t_s; new.igst := t_i; new.reimb_total := t_r;
  payable := case when new.doc_type = 'TAX' then t_tax + t_c + t_s + t_i + t_r else t_tax + t_r end;
  new.total := round(payable, 0);
  new.round_off := new.total - payable;
  if new.total <= 0 then raise exception 'Total must be more than 0.'; end if;
  new.tds_rate := coalesce(new.tds_rate, 0);
  if new.tds_rate < 0 or new.tds_rate > 100 then raise exception 'TDS rate must be between 0 and 100.'; end if;
  new.tds_amount := round(t_tax * new.tds_rate / 100, 2);
  new.extra := coalesce(new.extra, '{}');
  new.amount_received := 0; new.amount_credited := 0;
  new.cancelled_at := null; new.cancel_reason := null;
  new.status := case when new.doc_kind = 'CN' then 'Issued' else 'Unpaid' end;

  if new.doc_kind = 'CN' then
    bal := o.total - o.amount_received - o.amount_credited;
    if new.total > bal + 0.50 then
      raise exception 'Credit note (%) is more than the balance still creditable on % (%).', new.total, o.doc_no, bal;
    end if;
  end if;

  new.seller := jsonb_build_object(
    'business_name', pr.business_name, 'legal_name', pr.legal_name, 'tagline', pr.tagline, 'gstin', pr.gstin,
    'pan', pr.pan, 'address', pr.address, 'state_code', pr.state_code, 'phone', pr.phone, 'biz_email', pr.biz_email,
    'bank_details', pr.bank_details, 'upi_id', pr.upi_id, 'terms', pr.terms, 'profession', pr.profession,
    'registration', pr.registration, 'prof_id1', pr.prof_id1, 'prof_id2', pr.prof_id2, 'tds_section', pr.tds_section);

  prefix := case when new.doc_kind = 'CN' then 'CN' else pr.invoice_prefix end;
  loop
    n := public.next_no(u, new.doc_kind, public.fy_of(new.doc_date));
    new.doc_no := prefix || '/' || public.fy_of(new.doc_date) || '/' || lpad(n::text, 4, '0');
    exit when not exists (select 1 from invoices where user_id = u and doc_no = new.doc_no);
  end loop;
  new.created_at := now();
  return new;
end $$;
drop trigger if exists invoices_before_insert on public.invoices;
create trigger invoices_before_insert before insert on public.invoices for each row execute function public.tg_invoices_before_insert();

create or replace function public.tg_invoices_before_update() returns trigger
language plpgsql security definer set search_path = public as $$
declare k text[] := array['status','amount_received','amount_credited','cancelled_at','cancel_reason'];
begin
  if old.status = 'Cancelled' then raise exception 'A cancelled document cannot be changed.'; end if;
  if (to_jsonb(new) - k) is distinct from (to_jsonb(old) - k) then
    raise exception 'A saved invoice cannot be edited. Issue a credit note or cancel it.';
  end if;
  return new;
end $$;
drop trigger if exists invoices_before_update on public.invoices;
create trigger invoices_before_update before update on public.invoices for each row execute function public.tg_invoices_before_update();

-- invoices cannot be deleted by users: there is no DELETE grant and no DELETE policy.
drop trigger if exists invoices_no_delete on public.invoices;

create or replace function public.refresh_invoice_status(p_id uuid) returns void
language plpgsql security definer set search_path = public as $$
declare i invoices; rcv numeric; crd numeric; st text;
begin
  select * into i from invoices where id = p_id;
  if not found or i.doc_kind <> 'INV' or i.status = 'Cancelled' then return; end if;
  select coalesce(sum(amount + tds_amount),0) into rcv from receipts where invoice_id = p_id;
  select coalesce(sum(total),0) into crd from invoices where ref_invoice_id = p_id and doc_kind = 'CN' and status <> 'Cancelled';
  st := case when rcv + crd >= i.total - 0.50 then 'Paid' when rcv + crd > 0 then 'Part-paid' else 'Unpaid' end;
  if rcv is distinct from i.amount_received or crd is distinct from i.amount_credited or st is distinct from i.status then
    update invoices set amount_received = rcv, amount_credited = crd, status = st where id = p_id;
  end if;
end $$;

create or replace function public.tg_invoices_after() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if tg_op = 'INSERT' then
    perform public.post_invoice(new.id);
  elsif new.status is distinct from old.status and new.status = 'Cancelled' then
    perform public.post_invoice(new.id);
  end if;
  if new.doc_kind = 'CN' and new.ref_invoice_id is not null then
    perform public.refresh_invoice_status(new.ref_invoice_id);
  end if;
  return null;
end $$;
drop trigger if exists invoices_after on public.invoices;
create trigger invoices_after after insert or update on public.invoices for each row execute function public.tg_invoices_after();

create or replace function public.cancel_invoice(p_id uuid, p_reason text) returns public.invoices
language plpgsql security definer set search_path = public as $$
declare u uuid := public.require_book('sales', 2); i invoices;
begin
  select * into i from invoices where id = p_id and user_id = u for update;
  if not found then raise exception 'Document not found.'; end if;
  if i.status = 'Cancelled' then raise exception 'Already cancelled.'; end if;
  if coalesce(btrim(p_reason),'') = '' then raise exception 'Give a reason for cancelling.'; end if;
  perform public.assert_open(u, i.doc_date, 'sales');
  if i.doc_kind = 'INV' then
    if exists (select 1 from receipts where invoice_id = p_id) then
      raise exception 'This invoice has receipts. Delete the receipts first.';
    end if;
    if exists (select 1 from invoices where ref_invoice_id = p_id and doc_kind = 'CN' and status <> 'Cancelled') then
      raise exception 'This invoice has credit notes. Cancel them first.';
    end if;
  end if;
  update invoices set status = 'Cancelled', cancelled_at = now(), cancel_reason = btrim(p_reason)
   where id = p_id returning * into i;
  return i;
end $$;

-- ---------------------------------------------------------------------
-- 11. RECEIPTS
-- ---------------------------------------------------------------------
create or replace function public.tg_receipts_before() returns trigger
language plpgsql security definer set search_path = public as $$
declare u uuid; i invoices; bal numeric; g text;
begin
  if tg_op = 'DELETE' then
    perform public.assert_open(old.user_id, old.receipt_date, 'sales');
    return old;
  end if;
  u := public.require_book('sales', 2);
  if tg_op = 'INSERT' then new.user_id := u; else new.user_id := old.user_id; if old.user_id <> u then raise exception 'Choose the right books first.'; end if;
    perform public.assert_open(u, old.receipt_date, 'sales');
  end if;
  if new.receipt_date is null then raise exception 'Receipt date is required.'; end if;
  perform public.assert_open(u, new.receipt_date, 'sales');
  select * into i from invoices where id = new.invoice_id and user_id = u;
  if not found then raise exception 'Invoice not found.'; end if;
  if i.doc_kind <> 'INV' then raise exception 'Receipts can be recorded only against invoices.'; end if;
  if i.status = 'Cancelled' then raise exception 'The invoice is cancelled.'; end if;
  if tg_op = 'UPDATE' and new.invoice_id <> old.invoice_id then raise exception 'A receipt cannot be moved to another invoice.'; end if;
  if new.receipt_date < i.doc_date then raise exception 'Receipt date cannot be before the invoice date.'; end if;
  new.amount := round(coalesce(new.amount,0),2); new.tds_amount := round(coalesce(new.tds_amount,0),2);
  if new.amount < 0 or new.tds_amount < 0 then raise exception 'Amounts cannot be negative.'; end if;
  if new.amount + new.tds_amount <= 0 then raise exception 'Enter the amount received.'; end if;
  new.mode := coalesce(nullif(new.mode,''),'Bank');
  if new.mode not in ('Bank','UPI','Cash','Cheque') then raise exception 'Choose a valid mode.'; end if;
  select i.total - coalesce(sum(r.amount + r.tds_amount),0) - i.amount_credited into bal
    from receipts r where r.invoice_id = i.id and r.id <> new.id;
  if new.amount + new.tds_amount > bal + 1 then
    raise exception 'Receipt (%) is more than the balance due (%).', new.amount + new.tds_amount, bal;
  end if;
  if new.account_id is null then
    new.account_id := public.acct(u, case when new.mode = 'Cash' then 'cash' else 'bank' end);
  else
    select grp into g from accounts where id = new.account_id and user_id = u;
    if g is null or g not in ('Cash-in-Hand','Bank Accounts') then raise exception 'Choose a bank or cash ledger.'; end if;
  end if;
  return new;
end $$;
drop trigger if exists receipts_before on public.receipts;
create trigger receipts_before before insert or update or delete on public.receipts for each row execute function public.tg_receipts_before();

create or replace function public.tg_receipts_after() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if tg_op = 'DELETE' then
    perform public.voucher_remove('receipts', old.id);
    perform public.refresh_invoice_status(old.invoice_id);
  else
    perform public.post_receipt(new.id);
    perform public.refresh_invoice_status(new.invoice_id);
  end if;
  return null;
end $$;
drop trigger if exists receipts_after on public.receipts;
create trigger receipts_after after insert or update or delete on public.receipts for each row execute function public.tg_receipts_after();

-- ---------------------------------------------------------------------
-- 12. PURCHASES
-- ---------------------------------------------------------------------
create or replace function public.tg_purchases_before() returns trigger
language plpgsql security definer set search_path = public as $$
declare
  u uuid; pr profiles; it jsonb; out_items jsonb := '[]'; nline int := 0; descr text;
  q numeric; rt numeric; dsc numeric; g numeric; tx numeric; c numeric; s numeric; ig numeric;
  t_tax numeric := 0; t_c numeric := 0; t_s numeric := 0; t_i numeric := 0; payable numeric; eg text;
  k text[] := array['status','notes'];
begin
  if tg_op = 'DELETE' then
    perform public.assert_open(old.user_id, old.bill_date, 'purchases');
    return old;
  end if;
  u := public.require_book('purchases', 2);
  if tg_op = 'UPDATE' then
    new.user_id := old.user_id;
    if old.user_id <> u then raise exception 'Choose the right books first.'; end if;
    -- a status / notes change does not touch the books
    if (to_jsonb(new) - k) = (to_jsonb(old) - k) then
      if new.status not in ('Unpaid','Paid') then raise exception 'Choose Paid or Unpaid.'; end if;
      return new;
    end if;
    perform public.assert_open(u, old.bill_date, 'purchases');
  else
    new.user_id := u;
  end if;
  select * into pr from profiles where user_id = u;
  if not found or coalesce(btrim(pr.business_name),'') = '' or coalesce(pr.state_code,'') = '' then
    raise exception 'Fill business name and state in My Business first.';
  end if;
  new.supplier_name := btrim(coalesce(new.supplier_name,''));
  new.bill_no := btrim(coalesce(new.bill_no,''));
  if new.supplier_name = '' then raise exception 'Supplier name is required.'; end if;
  if new.bill_no = '' then raise exception 'Bill number is required.'; end if;
  if new.bill_date is null then raise exception 'Bill date is required.'; end if;
  perform public.assert_open(u, new.bill_date, 'purchases');
  new.supplier_gstin := nullif(upper(btrim(coalesce(new.supplier_gstin,''))),'');
  if new.supplier_gstin is not null and new.supplier_gstin !~ '^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]{3}$' then
    raise exception 'GSTIN must be 15 characters in the GSTIN pattern.';
  end if;
  if coalesce(new.supplier_state_code,'') !~ '^[0-9]{2}$' then raise exception 'Supplier state is required.'; end if;
  new.supply_type := case when new.supplier_state_code = pr.state_code then 'intra' else 'inter' end;
  new.itc_eligible := coalesce(new.itc_eligible, true);
  new.itc_type := coalesce(nullif(new.itc_type,''),'Inputs');
  new.reverse_charge := coalesce(new.reverse_charge, false);
  new.status := coalesce(nullif(new.status,''),'Unpaid');
  if new.items is null or jsonb_typeof(new.items) <> 'array' or jsonb_array_length(new.items) = 0 then
    raise exception 'Add at least one item.';
  end if;
  for it in select * from jsonb_array_elements(new.items) loop
    nline := nline + 1;
    descr := btrim(coalesce(it->>'description',''));
    if descr = '' then raise exception 'Line %: description is required.', nline; end if;
    begin
      q := coalesce(nullif(it->>'qty','')::numeric, 0);
      rt := nullif(it->>'rate','')::numeric;
      dsc := coalesce(nullif(it->>'disc','')::numeric, 0);
      g := coalesce(nullif(it->>'gst_rate','')::numeric, 18);
    exception when others then raise exception 'Line %: numbers are not valid.', nline;
    end;
    if q <= 0 then raise exception 'Line %: quantity must be more than 0.', nline; end if;
    if rt is null or rt < 0 then raise exception 'Line %: rate is required.', nline; end if;
    if dsc < 0 or dsc > 100 then raise exception 'Line %: discount must be between 0 and 100.', nline; end if;
    if not public.gst_rate_ok(g) then raise exception 'Line %: GST rate % is not allowed.', nline, g; end if;
    tx := round(q * rt * (1 - dsc/100), 2);
    if new.supply_type = 'intra' then c := round(tx * g / 200, 2); s := c; ig := 0;
    else c := 0; s := 0; ig := round(tx * g / 100, 2); end if;
    t_tax := t_tax + tx; t_c := t_c + c; t_s := t_s + s; t_i := t_i + ig;
    out_items := out_items || jsonb_build_object(
      'description', descr, 'hsn_sac', btrim(coalesce(it->>'hsn_sac','')), 'qty', q,
      'unit', coalesce(nullif(btrim(it->>'unit'),''),'Nos'), 'rate', rt, 'disc', dsc, 'gst_rate', g,
      'taxable', tx, 'cgst', c, 'sgst', s, 'igst', ig, 'gst_amount', c + s + ig);
  end loop;
  new.items := out_items;
  new.taxable := t_tax; new.cgst := t_c; new.sgst := t_s; new.igst := t_i;
  -- under reverse charge the supplier does not charge GST; I pay it to the Government
  payable := t_tax + case when new.reverse_charge then 0 else t_c + t_s + t_i end;
  new.total := round(payable, 0);
  new.round_off := new.total - payable;
  if new.total <= 0 then raise exception 'Total must be more than 0.'; end if;
  new.tds_deducted := round(coalesce(new.tds_deducted,0),2);
  if new.tds_deducted < 0 or new.tds_deducted > new.total then raise exception 'TDS deducted must be between 0 and the bill total.'; end if;
  if new.expense_account_id is null then
    new.expense_account_id := public.acct(u, 'purchases');
  else
    select grp into eg from accounts where id = new.expense_account_id and user_id = u;
    if eg is null then raise exception 'Expense ledger not found.'; end if;
    if eg in ('Sundry Debtors','Sundry Creditors','Cash-in-Hand','Bank Accounts','Duties & Taxes','Capital Account') then
      raise exception 'Choose an expense or asset ledger.';
    end if;
  end if;
  return new;
end $$;
drop trigger if exists purchases_before on public.purchases;
create trigger purchases_before before insert or update or delete on public.purchases for each row execute function public.tg_purchases_before();

create or replace function public.tg_purchases_after() returns trigger
language plpgsql security definer set search_path = public as $$
declare k text[] := array['status','notes'];
begin
  if tg_op = 'DELETE' then
    perform public.voucher_remove('purchases', old.id);
  elsif tg_op = 'INSERT' then
    perform public.post_purchase(new.id);
  elsif (to_jsonb(new) - k) is distinct from (to_jsonb(old) - k) then
    perform public.post_purchase(new.id);
  end if;
  return null;
end $$;
drop trigger if exists purchases_after on public.purchases;
create trigger purchases_after after insert or update or delete on public.purchases for each row execute function public.tg_purchases_after();

-- ---------------------------------------------------------------------
-- 13. AUDIT LOG
-- ---------------------------------------------------------------------
create or replace function public.tg_audit() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into audit_log (user_id, actor, table_name, row_id, action, old_data, new_data)
  values (coalesce(new.user_id, old.user_id), auth.uid(), tg_table_name, coalesce(new.id, old.id), tg_op,
          case when tg_op <> 'INSERT' then to_jsonb(old) end,
          case when tg_op <> 'DELETE' then to_jsonb(new) end);
  return null;
end $$;
drop trigger if exists audit_invoices on public.invoices;
create trigger audit_invoices after insert or update or delete on public.invoices for each row execute function public.tg_audit();
drop trigger if exists audit_receipts on public.receipts;
create trigger audit_receipts after insert or update or delete on public.receipts for each row execute function public.tg_audit();
drop trigger if exists audit_purchases on public.purchases;
create trigger audit_purchases after insert or update or delete on public.purchases for each row execute function public.tg_audit();

-- ---------------------------------------------------------------------
-- 14. FUNCTIONS FOR THE BROWSER
-- ---------------------------------------------------------------------
create or replace function public.rebuild_books_for(p_user uuid) returns int
language plpgsql security definer set search_path = public as $$
declare rec record; n int := 0;
begin
  perform public.set_internal();
  perform public.ensure_books_for(p_user);
  -- remove automatic vouchers whose document no longer exists or is cancelled
  delete from vouchers v where v.user_id = p_user and v.source_table = 'invoices'
     and not exists (select 1 from invoices iv where iv.id = v.source_id and iv.status <> 'Cancelled');
  delete from vouchers v where v.user_id = p_user and v.source_table = 'receipts'
     and not exists (select 1 from receipts rc where rc.id = v.source_id);
  delete from vouchers v where v.user_id = p_user and v.source_table = 'purchases'
     and not exists (select 1 from purchases pc where pc.id = v.source_id);
  for rec in select id from invoices where user_id = p_user order by doc_date, created_at loop
    perform public.post_invoice(rec.id); n := n + 1;
  end loop;
  for rec in select id from receipts where user_id = p_user order by receipt_date, created_at loop
    perform public.post_receipt(rec.id); n := n + 1;
  end loop;
  for rec in select id from purchases where user_id = p_user order by bill_date, created_at loop
    perform public.post_purchase(rec.id); n := n + 1;
  end loop;
  for rec in select id from invoices where user_id = p_user and doc_kind = 'INV' loop
    perform public.refresh_invoice_status(rec.id);
  end loop;
  update profiles set books_built = true where user_id = p_user;
  return n;
end $$;

create or replace function public.ensure_books() returns boolean
language plpgsql security definer set search_path = public as $$
declare u uuid := public.require_book('any', 1); b boolean;
begin
  perform public.ensure_books_for(u);
  select coalesce(books_built,false) into b from profiles where user_id = u;
  if not b then perform public.rebuild_books_for(u); end if;
  return true;
end $$;

create or replace function public.rebuild_books() returns int
language plpgsql security definer set search_path = public as $$
declare u uuid := public.require_book('settings', 2); lk date;
begin
  select books_locked_upto into lk from profiles where user_id = u;
  if lk is not null then raise exception 'Remove the lock date before rebuilding the books.'; end if;
  return public.rebuild_books_for(u);
end $$;

-- manual vouchers: {id?, vtype, vdate, narration, lines:[{account_id, dr, cr}]}
create or replace function public.save_voucher(p jsonb) returns public.vouchers
language plpgsql security definer set search_path = public as $$
declare
  u uuid := public.require_book(case when p->>'vtype' = 'Payment' and public.book_perm(public.current_book(),'purchases') >= 2 then 'purchases' else 'vouchers' end, 2);
  v vouchers; old_v vouchers; vt text := p->>'vtype'; vd date; l jsonb;
  d numeric; c numeric; td numeric := 0; tc numeric := 0; g text; nlines int := 0;
  bank_dr int := 0; bank_cr int := 0; nonbank int := 0; lines jsonb := '[]'; kind text; no text;
begin
  perform public.set_internal();
  if vt not in ('Receipt','Payment','Contra','Journal') then raise exception 'Choose a voucher type.'; end if;
  begin vd := (p->>'vdate')::date; exception when others then raise exception 'Enter a valid date.'; end;
  if vd is null then raise exception 'Date is required.'; end if;
  perform public.assert_open(u, vd, 'vouchers');
  if p ? 'id' and nullif(p->>'id','') is not null then
    select * into old_v from vouchers where id = (p->>'id')::uuid and user_id = u;
    if not found then raise exception 'Voucher not found.'; end if;
    if old_v.source_table = 'closing' then raise exception 'This is a year-end closing entry. Reopen the year in Accounts > Settings instead.'; end if;
    if old_v.source_table is not null then raise exception 'This entry comes from a document. Change the document instead.'; end if;
    perform public.assert_open(u, old_v.vdate, 'vouchers');
  end if;
  if jsonb_typeof(p->'lines') <> 'array' then raise exception 'Add the voucher lines.'; end if;
  for l in select * from jsonb_array_elements(p->'lines') loop
    d := round(coalesce(nullif(l->>'dr','')::numeric,0),2); c := round(coalesce(nullif(l->>'cr','')::numeric,0),2);
    if d = 0 and c = 0 then continue; end if;
    if d < 0 or c < 0 or (d > 0 and c > 0) then raise exception 'Each line is either a debit or a credit.'; end if;
    select grp into g from accounts where id = nullif(l->>'account_id','')::uuid and user_id = u;
    if g is null then raise exception 'Choose a ledger on every line.'; end if;
    if g in ('Cash-in-Hand','Bank Accounts') then
      if d > 0 then bank_dr := bank_dr + 1; else bank_cr := bank_cr + 1; end if;
    else nonbank := nonbank + 1; end if;
    td := td + d; tc := tc + c; nlines := nlines + 1;
    lines := lines || jsonb_build_object('a', l->>'account_id', 'amt', d - c);
  end loop;
  if nlines < 2 then raise exception 'A voucher needs at least one debit and one credit line.'; end if;
  if td <> tc then raise exception 'Debit (%) and credit (%) are not equal.', td, tc; end if;
  if td <= 0 then raise exception 'Amount must be more than 0.'; end if;
  if vt = 'Contra' and nonbank > 0 then raise exception 'A Contra voucher uses only bank and cash ledgers.'; end if;
  if vt = 'Receipt' and bank_dr = 0 then raise exception 'A Receipt must debit a bank or cash ledger.'; end if;
  if vt = 'Payment' and bank_cr = 0 then raise exception 'A Payment must credit a bank or cash ledger.'; end if;
  kind := case vt when 'Receipt' then 'RCT' when 'Payment' then 'PMT' when 'Contra' then 'CNT' else 'JV' end;

  if old_v.id is not null then
    no := case when old_v.vtype = vt and public.fy_of(old_v.vdate) = public.fy_of(vd) then old_v.vno else null end;
    if no is null then
      loop
        no := kind || '/' || public.fy_of(vd) || '/' || lpad(public.next_no(u, kind, public.fy_of(vd))::text,4,'0');
        exit when not exists (select 1 from vouchers where user_id = u and vno = no);
      end loop;
    end if;
    update vouchers set vtype = vt, vno = no, vdate = vd, narration = nullif(btrim(p->>'narration'),'') where id = old_v.id;
    delete from voucher_lines where voucher_id = old_v.id;
    insert into voucher_lines (voucher_id, user_id, account_id, dr, cr)
      select old_v.id, u, (x->>'a')::uuid, greatest((x->>'amt')::numeric,0), greatest(-(x->>'amt')::numeric,0)
      from jsonb_array_elements(lines) x;
    select * into v from vouchers where id = old_v.id;
  else
    loop
      no := kind || '/' || public.fy_of(vd) || '/' || lpad(public.next_no(u, kind, public.fy_of(vd))::text,4,'0');
      exit when not exists (select 1 from vouchers where user_id = u and vno = no);
    end loop;
    insert into vouchers (user_id, vtype, vno, vdate, narration) values (u, vt, no, vd, nullif(btrim(p->>'narration'),''))
      returning * into v;
    insert into voucher_lines (voucher_id, user_id, account_id, dr, cr)
      select v.id, u, (x->>'a')::uuid, greatest((x->>'amt')::numeric,0), greatest(-(x->>'amt')::numeric,0)
      from jsonb_array_elements(lines) x;
  end if;
  return v;
end $$;

create or replace function public.delete_voucher(p_id uuid) returns void
language plpgsql security definer set search_path = public as $$
declare u uuid := public.require_book('vouchers', 2); v vouchers;
begin
  select * into v from vouchers where id = p_id and user_id = u;
  if not found then raise exception 'Voucher not found.'; end if;
  if v.source_table = 'closing' then raise exception 'This is a year-end closing entry. Reopen the year in Accounts > Settings instead.'; end if;
  if v.source_table is not null then raise exception 'This entry comes from a document. Change the document instead.'; end if;
  perform public.assert_open(u, v.vdate, 'vouchers');
  delete from vouchers where id = p_id;
end $$;

create or replace function public.ledger_balances(p_from date, p_to date)
returns table (account_id uuid, name text, grp text, nature text, opening numeric, debit numeric, credit numeric, closing numeric)
language plpgsql stable security definer set search_path = public as $$
declare u uuid := public.require_book('books', 1); fys date := public.fy_start(p_from);
begin
  return query
  with acc as (
    select a.id, a.name, a.grp, public.grp_nature(a.grp) nat, coalesce(a.opening,0) op
    from accounts a where a.user_id = u
  ), mv as (
    select l.account_id aid, v.vdate, l.dr, l.cr, (v.vtype = 'Closing') cls
    from voucher_lines l join vouchers v on v.id = l.voucher_id
    where v.user_id = u and v.vdate <= p_to
  ), x as (
    -- income and expense ledgers never show year-end closing lines: their P&L stays intact
    select a.id, a.name, a.grp, a.nat,
      case when a.nat in ('A','L')
        then a.op + coalesce(sum(m.dr - m.cr) filter (where m.vdate < p_from),0)
        else coalesce(sum(m.dr - m.cr) filter (where m.vdate >= fys and m.vdate < p_from and not m.cls),0) end as o,
      coalesce(sum(m.dr) filter (where m.vdate >= p_from and (a.nat in ('A','L') or not m.cls)),0) as d,
      coalesce(sum(m.cr) filter (where m.vdate >= p_from and (a.nat in ('A','L') or not m.cls)),0) as c
    from acc a left join mv m on m.aid = a.id
    group by a.id, a.name, a.grp, a.nat, a.op
  ), e as (
    -- results of earlier years not yet transferred by a year-end closing entry
    select coalesce(sum(m.dr - m.cr) filter (where (not m.cls and m.vdate < fys) or (m.cls and m.vdate < p_from)),0) o,
           coalesce(sum(m.dr) filter (where m.cls and m.vdate >= p_from),0) d,
           coalesce(sum(m.cr) filter (where m.cls and m.vdate >= p_from),0) c
    from mv m join acc a on a.id = m.aid where a.nat in ('I','E')
  )
  select x.id, x.name, x.grp, x.nat, x.o, x.d, x.c, x.o + x.d - x.c from x
  union all
  select null::uuid, 'Profit & Loss A/c (earlier years)', 'Reserves & Surplus', 'L', e.o, e.d, e.c, e.o + e.d - e.c
  from e where e.o <> 0 or e.d <> 0 or e.c <> 0
  order by 3, 2;
end $$;

create or replace function public.ledger_statement(p_account uuid, p_from date, p_to date)
returns table (vdate date, vtype text, vno text, voucher_id uuid, particulars text, narration text, debit numeric, credit numeric, balance numeric)
language plpgsql stable security definer set search_path = public as $$
declare u uuid := public.require_book('books', 1); a accounts; op numeric; nat text;
begin
  select * into a from accounts where id = p_account and user_id = u;
  if not found then raise exception 'Ledger not found.'; end if;
  nat := public.grp_nature(a.grp);
  if nat in ('A','L') then
    select coalesce(a.opening,0) + coalesce(sum(l.dr - l.cr),0) into op
      from voucher_lines l join vouchers v on v.id = l.voucher_id where l.account_id = p_account and v.vdate < p_from;
  else
    select coalesce(sum(l.dr - l.cr),0) into op
      from voucher_lines l join vouchers v on v.id = l.voucher_id
     where l.account_id = p_account and v.vdate >= public.fy_start(p_from) and v.vdate < p_from and v.vtype <> 'Closing';
  end if;
  return query
  select p_from, null::text, null::text, null::uuid, 'Opening'::text, null::text,
         case when op > 0 then op else 0 end, case when op < 0 then -op else 0 end, op
  union all
  select t.vdate, t.vtype, t.vno, t.vid, t.part, t.narration, t.dr, t.cr,
         op + sum(t.dr - t.cr) over (order by t.vdate, t.vno, t.lid rows unbounded preceding)
  from (
    select v.vdate, v.vtype, v.vno, v.id vid, l.id lid, v.narration, l.dr, l.cr,
      coalesce((select string_agg(distinct a2.name, ', ')
                  from voucher_lines l2 join accounts a2 on a2.id = l2.account_id
                 where l2.voucher_id = v.id and l2.account_id <> p_account
                   and ((l.dr > 0 and l2.cr > 0) or (l.cr > 0 and l2.dr > 0))),
               (select string_agg(distinct a2.name, ', ')
                  from voucher_lines l2 join accounts a2 on a2.id = l2.account_id
                 where l2.voucher_id = v.id and l2.account_id <> p_account)) part
    from voucher_lines l join vouchers v on v.id = l.voucher_id
    where l.account_id = p_account and v.vdate between p_from and p_to
      and (nat in ('A','L') or v.vtype <> 'Closing')
  ) t;
end $$;

create or replace function public.day_book(p_from date, p_to date)
returns table (voucher_id uuid, vdate date, vtype text, vno text, narration text, source_table text, source_id uuid,
               amount numeric, debits text, credits text)
language plpgsql stable security definer set search_path = public as $$
declare u uuid := public.require_book('books', 1);
begin
  return query
  select v.id, v.vdate, v.vtype, v.vno, v.narration, v.source_table, v.source_id,
         sum(l.dr),
         string_agg(distinct a.name, ', ') filter (where l.dr > 0),
         string_agg(distinct a.name, ', ') filter (where l.cr > 0)
  from vouchers v join voucher_lines l on l.voucher_id = v.id join accounts a on a.id = l.account_id
  where v.user_id = u and v.vdate between p_from and p_to
  group by v.id
  order by v.vdate, v.vno;
end $$;

-- ---------------------------------------------------------------------
-- 14B. PERIOD LOCKS WITH HISTORY
-- ---------------------------------------------------------------------
create table if not exists public.lock_log (
  id bigserial primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  module text not null,
  old_date date,
  new_date date,
  reason text not null,
  changed_by text,
  changed_at timestamptz default now()
);
create index if not exists lock_log_user_idx on public.lock_log (user_id, changed_at);

-- p_module: 'all' (whole books), 'sales', 'purchases', 'vouchers'; p_date null = remove the lock
create or replace function public.set_books_lock(p_module text, p_date date, p_reason text) returns public.profiles
language plpgsql security definer set search_path = public as $$
declare u uuid := public.require_book('settings', 2); pr profiles; old_d date; who text;
begin
  if p_module not in ('all','sales','purchases','vouchers') then raise exception 'Choose what to lock.'; end if;
  if coalesce(length(btrim(p_reason)),0) < 3 then raise exception 'Give a reason for changing the lock.'; end if;
  select * into pr from profiles where user_id = u for update;
  old_d := case p_module when 'all' then pr.books_locked_upto when 'sales' then pr.lock_sales when 'purchases' then pr.lock_purchases else pr.lock_vouchers end;
  if old_d is not distinct from p_date then return pr; end if;
  if p_module = 'all' and exists (select 1 from vouchers v where v.user_id = u and v.vtype = 'Closing'
         and (p_date is null or v.vdate - 1 > p_date) and (old_d is not null and v.vdate - 1 <= old_d)) then
    raise exception 'A closed year would be opened up by this change. Reopen that year in Accounts > Settings first.';
  end if;
  perform public.set_internal();
  if p_module = 'all' then update profiles set books_locked_upto = p_date where user_id = u;
  elsif p_module = 'sales' then update profiles set lock_sales = p_date where user_id = u;
  elsif p_module = 'purchases' then update profiles set lock_purchases = p_date where user_id = u;
  else update profiles set lock_vouchers = p_date where user_id = u; end if;
  select coalesce(email, phone, '') into who from auth.users where id = auth.uid();
  insert into lock_log (user_id, module, old_date, new_date, reason, changed_by) values (u, p_module, old_d, p_date, btrim(p_reason), nullif(who,''));
  select * into pr from profiles where user_id = u;
  return pr;
end $$;

-- ---------------------------------------------------------------------
-- 14C. YEAR-END CLOSING
-- The closing entry is dated 1 April of the next year. It moves the year's profit (or loss)
-- to the capital account(s) — or to Surplus in the Statement of P&L for a company — and,
-- if asked, transfers drawings to capital. P&L reports of the closed year stay unchanged.
-- ---------------------------------------------------------------------
create or replace function public.close_year(p_fy_start date, p_alloc jsonb, p_drawings boolean) returns public.vouchers
language plpgsql security definer set search_path = public as $$
declare
  u uuid := public.require_book('settings', 2); fy_end date; cdate date; lines jsonb := '[]'; r record; profit numeric := 0;
  a jsonb; share numeric; tot_share numeric := 0; amt numeric; done numeric := 0; n int; k int := 0; tgt uuid; g text;
  dr_total numeric := 0; vid uuid; v vouchers; lk date;
begin
  perform public.set_internal();
  if p_fy_start is null or extract(month from p_fy_start) <> 4 or extract(day from p_fy_start) <> 1 then raise exception 'Choose a financial year.'; end if;
  fy_end := (p_fy_start + interval '1 year' - interval '1 day')::date; cdate := fy_end + 1;
  if exists (select 1 from vouchers where user_id = u and vtype = 'Closing' and vdate = cdate) then
    raise exception 'FY % is already closed.', public.fy_of(p_fy_start);
  end if;
  perform public.assert_open(u, cdate, 'vouchers');
  -- 1. reverse every income and expense ledger for the year
  for r in select l.account_id, sum(l.dr - l.cr) net
             from voucher_lines l join vouchers vv on vv.id = l.voucher_id join accounts ac on ac.id = l.account_id
            where vv.user_id = u and vv.vdate between p_fy_start and fy_end and vv.vtype <> 'Closing'
              and public.grp_nature(ac.grp) in ('I','E')
            group by l.account_id having sum(l.dr - l.cr) <> 0 loop
    lines := lines || jsonb_build_object('a', r.account_id, 'amt', -r.net);
    profit := profit - r.net;
  end loop;
  -- 2. profit to the chosen ledgers by share
  if jsonb_typeof(p_alloc) <> 'array' or jsonb_array_length(p_alloc) = 0 then raise exception 'Choose where the profit goes.'; end if;
  n := jsonb_array_length(p_alloc);
  for a in select * from jsonb_array_elements(p_alloc) loop
    select grp into g from accounts where id = (a->>'account_id')::uuid and user_id = u;
    if g is null or g not in ('Capital Account','Reserves & Surplus') then raise exception 'Profit can go only to capital or reserves ledgers.'; end if;
    share := coalesce((a->>'share')::numeric, 0);
    if share <= 0 then raise exception 'Each share must be more than 0.'; end if;
    tot_share := tot_share + share;
  end loop;
  if round(tot_share, 4) <> 100 then raise exception 'Shares must add up to 100%% (now %).', tot_share; end if;
  for a in select * from jsonb_array_elements(p_alloc) loop
    k := k + 1;
    amt := case when k = n then round(profit - done, 2) else round(profit * (a->>'share')::numeric / 100, 2) end;
    done := done + amt;
    lines := lines || jsonb_build_object('a', (a->>'account_id')::uuid, 'amt', -amt);
  end loop;
  -- 3. drawings to capital (only with a single capital ledger)
  if p_drawings then
    if n <> 1 then raise exception 'Drawings can be transferred automatically only when the profit goes to one capital ledger.'; end if;
    tgt := ((p_alloc->0)->>'account_id')::uuid;
    for r in select ac.id, coalesce(ac.opening,0) + coalesce((select sum(l.dr - l.cr) from voucher_lines l join vouchers vv on vv.id = l.voucher_id
                                                where l.account_id = ac.id and vv.vdate <= fy_end),0) bal
               from accounts ac where ac.user_id = u and ac.grp = 'Capital Account' and ac.id <> tgt and ac.name ilike '%drawing%' loop
      if r.bal <> 0 then
        lines := lines || jsonb_build_object('a', r.id, 'amt', -r.bal) || jsonb_build_object('a', tgt, 'amt', r.bal);
      end if;
    end loop;
  end if;
  select count(*) into k from jsonb_array_elements(lines) x where (x->>'amt')::numeric <> 0;
  if k < 2 then raise exception 'There is nothing to close for FY %.', public.fy_of(p_fy_start); end if;
  vid := public.voucher_write(u, 'Closing', 'CLS', null, cdate,
           'Year-end closing FY ' || public.fy_of(p_fy_start) || ': ' || case when profit >= 0 then 'profit' else 'loss' end || ' transferred',
           'closing', null, lines);
  -- keep the closed year safe: lock the books up to the year end
  select books_locked_upto into lk from profiles where user_id = u;
  if lk is null or lk < fy_end then
    update profiles set books_locked_upto = fy_end where user_id = u;
    insert into lock_log (user_id, module, old_date, new_date, reason, changed_by)
      values (u, 'all', lk, fy_end, 'Year-end closing FY ' || public.fy_of(p_fy_start), (select coalesce(email, phone) from auth.users where id = auth.uid()));
  end if;
  select * into v from vouchers where id = vid;
  return v;
end $$;

create or replace function public.reopen_year(p_fy_start date, p_reason text) returns void
language plpgsql security definer set search_path = public as $$
declare u uuid := public.require_book('settings', 2); cdate date; v vouchers;
begin
  perform public.set_internal();
  if coalesce(length(btrim(p_reason)),0) < 3 then raise exception 'Give a reason for reopening the year.'; end if;
  cdate := (p_fy_start + interval '1 year')::date;
  select * into v from vouchers where user_id = u and vtype = 'Closing' and vdate = cdate;
  if not found then raise exception 'FY % is not closed.', public.fy_of(p_fy_start); end if;
  if exists (select 1 from vouchers where user_id = u and vtype = 'Closing' and vdate > cdate) then
    raise exception 'Reopen the later years first.';
  end if;
  perform public.assert_open(u, cdate, 'vouchers');
  delete from vouchers where id = v.id;
  insert into lock_log (user_id, module, old_date, new_date, reason, changed_by)
    values (u, 'reopen', cdate - 1, null, btrim(p_reason), (select coalesce(email, phone) from auth.users where id = auth.uid()));
end $$;

-- ---------------------------------------------------------------------
-- 14D. FIXED ASSETS (depreciation schedules are worked out in the browser)
-- ---------------------------------------------------------------------
create table if not exists public.assets (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  name text not null,
  account_id uuid references public.accounts(id),
  it_block text,
  purchase_date date not null,
  put_to_use_date date,
  cost numeric(14,2) not null default 0,
  residual_pct numeric(5,2) default 5,
  life_years numeric(6,2) default 10,
  book_method text default 'SLM',
  opening_acc_dep numeric(14,2) default 0,
  sale_date date,
  sale_amount numeric(14,2) default 0,
  notes text,
  created_at timestamptz default now()
);
create table if not exists public.it_blocks (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  block text not null,
  rate numeric(5,2) not null,
  opening_fy int not null,
  opening_wdv numeric(14,2) default 0,
  created_at timestamptz default now()
);
create unique index if not exists it_blocks_user_block_uq on public.it_blocks (user_id, lower(block));
create index if not exists assets_user_idx on public.assets (user_id);

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'assets_method_chk') then
    alter table public.assets add constraint assets_method_chk check (book_method in ('SLM','WDV')) not valid;
  end if;
  if not exists (select 1 from pg_constraint where conname = 'assets_amounts_chk') then
    alter table public.assets add constraint assets_amounts_chk check (cost >= 0 and coalesce(sale_amount,0) >= 0 and residual_pct between 0 and 100 and life_years > 0 and coalesce(opening_acc_dep,0) >= 0) not valid;
  end if;
  if not exists (select 1 from pg_constraint where conname = 'it_blocks_rate_chk') then
    alter table public.it_blocks add constraint it_blocks_rate_chk check (rate between 0 and 100 and opening_wdv >= 0) not valid;
  end if;
end $$;

create or replace function public.tg_owned_row() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if tg_op = 'INSERT' then new.user_id := public.require_book(tg_argv[0], 2); else new.user_id := old.user_id; end if;
  return new;
end $$;
drop trigger if exists assets_owner on public.assets;
create trigger assets_owner before insert or update on public.assets for each row execute function public.tg_owned_row('vouchers');
drop trigger if exists it_blocks_owner on public.it_blocks;
create trigger it_blocks_owner before insert or update on public.it_blocks for each row execute function public.tg_owned_row('vouchers');

-- ---------------------------------------------------------------------
-- 14E. BANK RECONCILIATION AND BUDGETS
-- ---------------------------------------------------------------------
create table if not exists public.bank_clearings (
  voucher_id uuid not null references public.vouchers(id) on delete cascade,
  account_id uuid not null references public.accounts(id) on delete cascade,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  cleared_on date not null,
  primary key (voucher_id, account_id)
);
create table if not exists public.budgets (
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  account_id uuid not null references public.accounts(id) on delete cascade,
  fy int not null,
  amount numeric(14,2) not null default 0,
  primary key (user_id, account_id, fy)
);
drop trigger if exists bank_clearings_owner on public.bank_clearings;
create trigger bank_clearings_owner before insert or update on public.bank_clearings for each row execute function public.tg_owned_row('vouchers');
drop trigger if exists budgets_owner on public.budgets;
create trigger budgets_owner before insert or update on public.budgets for each row execute function public.tg_owned_row('reports');

create or replace function public.tg_bank_clearing_check() returns trigger
language plpgsql security definer set search_path = public as $$
declare g text; vd date;
begin
  select grp into g from accounts where id = new.account_id and user_id = new.user_id;
  if g is null or g not in ('Bank Accounts','Cash-in-Hand') then raise exception 'Choose a bank ledger.'; end if;
  select vdate into vd from vouchers where id = new.voucher_id and user_id = new.user_id;
  if vd is null then raise exception 'Entry not found.'; end if;
  if new.cleared_on < vd then raise exception 'Cleared date cannot be before the entry date.'; end if;
  return new;
end $$;
drop trigger if exists bank_clearings_check on public.bank_clearings;
create trigger bank_clearings_check before insert or update on public.bank_clearings for each row execute function public.tg_bank_clearing_check();

create or replace function public.tg_budget_check() returns trigger
language plpgsql security definer set search_path = public as $$
declare g text;
begin
  select grp into g from accounts where id = new.account_id and user_id = new.user_id;
  if g is null or public.grp_nature(g) not in ('I','E') then raise exception 'Budgets are for income and expense ledgers.'; end if;
  if new.fy < 2000 or new.fy > 2100 then raise exception 'Choose a financial year.'; end if;
  return new;
end $$;
drop trigger if exists budgets_check on public.budgets;
create trigger budgets_check before insert or update on public.budgets for each row execute function public.tg_budget_check();

alter table public.lock_log       enable row level security;
alter table public.assets         enable row level security;
alter table public.it_blocks      enable row level security;
alter table public.bank_clearings enable row level security;
alter table public.budgets        enable row level security;
do $$
declare t text; p record;
begin
  for p in select schemaname, tablename, policyname from pg_policies
           where schemaname = 'public' and tablename in ('lock_log','assets','it_blocks','bank_clearings','budgets') loop
    execute format('drop policy if exists %I on %I.%I', p.policyname, p.schemaname, p.tablename);
  end loop;
  foreach t in array array['assets','it_blocks','bank_clearings','budgets'] loop
    execute format('create policy %I on public.%I for select to authenticated using (public.book_perm(user_id, %L) >= 1)', t||'_sel', t, case when t = 'budgets' then 'reports' else 'books' end);
    execute format('create policy %I on public.%I for insert to authenticated with check (public.book_perm(user_id, %L) >= 2)', t||'_ins', t, case when t = 'budgets' then 'reports' else 'vouchers' end);
    execute format('create policy %I on public.%I for update to authenticated using (public.book_perm(user_id, %L) >= 2) with check (public.book_perm(user_id, %L) >= 2)', t||'_upd', t, case when t = 'budgets' then 'reports' else 'vouchers' end, case when t = 'budgets' then 'reports' else 'vouchers' end);
    execute format('create policy %I on public.%I for delete to authenticated using (public.book_perm(user_id, %L) >= 2)', t||'_del', t, case when t = 'budgets' then 'reports' else 'vouchers' end);
  end loop;
  create policy lock_log_sel on public.lock_log for select to authenticated using (public.book_perm(user_id,'settings') >= 1);
end $$;

-- ---------------------------------------------------------------------
-- 14F. BOOKS AND MEMBERS
-- ---------------------------------------------------------------------
-- data belongs to a set of books (profiles.user_id), not to a login: re-point the keys
do $$
declare t text; c record;
begin
  foreach t in array array['profiles','parties','services','accounts','invoices','receipts','purchases','counters',
                           'vouchers','voucher_lines','lock_log','assets','it_blocks','bank_clearings','budgets'] loop
    for c in select con.conname from pg_constraint con
             join pg_attribute att on att.attrelid = con.conrelid and att.attnum = any(con.conkey)
             where con.conrelid = format('public.%I', t)::regclass and con.contype = 'f'
               and con.confrelid = 'auth.users'::regclass and att.attname = 'user_id' loop
      execute format('alter table public.%I drop constraint %I', t, c.conname);
    end loop;
    if t <> 'profiles' then
      if not exists (select 1 from pg_constraint where conname = t || '_book_fk') then
        execute format('alter table public.%I add constraint %I foreign key (user_id) references public.profiles(user_id) on delete cascade not valid', t, t || '_book_fk');
      end if;
      execute format('alter table public.%I alter column user_id set default public.current_book()', t);
    end if;
  end loop;
end $$;

-- a person's own books: the owner is that person
create or replace function public.tg_profiles_owner() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  if exists (select 1 from auth.users where id = new.user_id) then
    insert into book_members (book_id, user_id, role, added_by) values (new.user_id, new.user_id, 'owner', new.user_id)
    on conflict (book_id, user_id) do nothing;
  end if;
  return null;
end $$;
drop trigger if exists profiles_owner on public.profiles;
create trigger profiles_owner after insert on public.profiles for each row execute function public.tg_profiles_owner();
insert into public.book_members (book_id, user_id, role, added_by)
  select p.user_id, p.user_id, 'owner', p.user_id from public.profiles p where exists (select 1 from auth.users u where u.id = p.user_id)
  on conflict (book_id, user_id) do nothing;

-- the books a person can open, for the dropdown
create or replace function public.my_books()
returns table (book_id uuid, business_name text, role text, rights jsonb, require_mfa boolean, blocked boolean, own boolean)
language plpgsql stable security definer set search_path = public as $$
begin
  if auth.uid() is null then raise exception 'Please log in again.'; end if;
  return query
  select m.book_id, coalesce(nullif(btrim(p.business_name),''), 'My books'), m.role,
         jsonb_build_object('sales', public.role_level(m.role, m.perms, 'sales'), 'purchases', public.role_level(m.role, m.perms, 'purchases'),
                            'vouchers', public.role_level(m.role, m.perms, 'vouchers'), 'masters', public.role_level(m.role, m.perms, 'masters'),
                            'reports', public.role_level(m.role, m.perms, 'reports'), 'settings', public.role_level(m.role, m.perms, 'settings'),
                            'users', public.role_level(m.role, m.perms, 'users')),
         coalesce(p.require_mfa, false), not public.mfa_ok(m.book_id), m.book_id = auth.uid()
  from book_members m join profiles p on p.user_id = m.book_id
  where m.user_id = auth.uid()
  order by (m.book_id = auth.uid()) desc, 2;
end $$;

-- only owners of existing books may create books for a new client
create or replace function public.create_book(p_name text) returns uuid
language plpgsql security definer set search_path = public as $$
declare b uuid := gen_random_uuid();
begin
  if auth.uid() is null then raise exception 'Please log in again.'; end if;
  if coalesce(btrim(p_name),'') = '' then raise exception 'Give the client''s business name.'; end if;
  if not exists (select 1 from book_members m where m.user_id = auth.uid() and m.role = 'owner' and public.mfa_ok(m.book_id)) then
    raise exception 'Only an owner of existing books can create books for a client.';
  end if;
  perform public.set_internal();
  insert into profiles (user_id, business_name, created_by) values (b, btrim(p_name), auth.uid());
  insert into book_members (book_id, user_id, role, added_by) values (b, auth.uid(), 'owner', auth.uid());
  perform public.ensure_books_for(b);
  update profiles set books_built = true where user_id = b;
  return b;
end $$;

create or replace function public.list_members(p_book uuid)
returns table (user_id uuid, login text, role text, perms jsonb, rights jsonb, has_mfa boolean, added_on timestamptz)
language plpgsql stable security definer set search_path = public as $$
begin
  if public.book_perm(p_book, 'users') < 1 then raise exception 'Your access does not allow viewing the users of these books.'; end if;
  return query
  select m.user_id, coalesce(u.email, '+' || u.phone, m.user_id::text), m.role, m.perms,
         jsonb_build_object('sales', public.role_level(m.role, m.perms, 'sales'), 'purchases', public.role_level(m.role, m.perms, 'purchases'),
                            'vouchers', public.role_level(m.role, m.perms, 'vouchers'), 'masters', public.role_level(m.role, m.perms, 'masters'),
                            'reports', public.role_level(m.role, m.perms, 'reports'), 'settings', public.role_level(m.role, m.perms, 'settings'),
                            'users', public.role_level(m.role, m.perms, 'users')),
         false, m.created_at
  from book_members m left join auth.users u on u.id = m.user_id
  where m.book_id = p_book
  order by (m.role = 'owner') desc, 2;
end $$;

create or replace function public.clean_perms(p jsonb) returns jsonb
language sql immutable as $$
  select coalesce(jsonb_object_agg(k, least(greatest(coalesce((p->>k)::int,0),0),2)), '{}'::jsonb)
  from jsonb_object_keys(coalesce(p, '{}'::jsonb)) k
  where k in ('sales','purchases','vouchers','masters','reports','settings','users') and jsonb_typeof(p->k) = 'number'
$$;

-- p_login: email, or mobile number with country code
create or replace function public.add_member(p_book uuid, p_login text, p_role text, p_perms jsonb) returns uuid
language plpgsql security definer set search_path = public as $$
declare uid uuid; digits text;
begin
  if public.book_perm(p_book, 'users') < 2 then raise exception 'Only an owner can add users to these books.'; end if;
  if p_role not in ('owner','accountant','billing','auditor','viewer') then raise exception 'Choose a role.'; end if;
  if position('@' in coalesce(p_login,'')) > 0 then
    select id into uid from auth.users where lower(email) = lower(btrim(p_login));
  else
    digits := regexp_replace(coalesce(p_login,''), '\D', '', 'g');
    if length(digits) = 10 then digits := '91' || digits; end if;
    select id into uid from auth.users where phone = digits;
  end if;
  if uid is null then
    raise exception 'No login found for %. Create it first in Supabase > Authentication > Users.', btrim(p_login);
  end if;
  insert into book_members (book_id, user_id, role, perms, added_by)
  values (p_book, uid, p_role, public.clean_perms(p_perms), auth.uid())
  on conflict (book_id, user_id) do update set role = excluded.role, perms = excluded.perms;
  return uid;
end $$;

create or replace function public.update_member(p_book uuid, p_user uuid, p_role text, p_perms jsonb) returns void
language plpgsql security definer set search_path = public as $$
begin
  if public.book_perm(p_book, 'users') < 2 then raise exception 'Only an owner can change users of these books.'; end if;
  if p_role not in ('owner','accountant','billing','auditor','viewer') then raise exception 'Choose a role.'; end if;
  if p_role <> 'owner' and exists (select 1 from book_members where book_id = p_book and user_id = p_user and role = 'owner')
     and (select count(*) from book_members where book_id = p_book and role = 'owner') = 1 then
    raise exception 'These books need at least one owner.';
  end if;
  update book_members set role = p_role, perms = public.clean_perms(p_perms) where book_id = p_book and user_id = p_user;
  if not found then raise exception 'User not found in these books.'; end if;
end $$;

create or replace function public.remove_member(p_book uuid, p_user uuid) returns void
language plpgsql security definer set search_path = public as $$
begin
  if public.book_perm(p_book, 'users') < 2 then raise exception 'Only an owner can remove users from these books.'; end if;
  if exists (select 1 from book_members where book_id = p_book and user_id = p_user and role = 'owner')
     and (select count(*) from book_members where book_id = p_book and role = 'owner') = 1 then
    raise exception 'These books need at least one owner.';
  end if;
  delete from book_members where book_id = p_book and user_id = p_user;
end $$;

create or replace function public.set_book_mfa(p_book uuid, p_required boolean) returns void
language plpgsql security definer set search_path = public as $$
begin
  if public.book_perm(p_book, 'users') < 2 then raise exception 'Only an owner can change this.'; end if;
  if p_required and (coalesce(auth.jwt()->>'aal','aal1') <> 'aal2') then
    raise exception 'Turn on two-factor login for yourself first (Settings > Security), then log in again.';
  end if;
  perform public.set_internal();
  update profiles set require_mfa = coalesce(p_required, false) where user_id = p_book;
end $$;

-- ---------------------------------------------------------------------
-- 14A. LIVE SYNC — publish changes to Supabase Realtime
-- (Realtime still applies Row Level Security: each user hears only their own rows)
-- ---------------------------------------------------------------------
do $$
declare t text;
begin
  if exists (select 1 from pg_publication where pubname = 'supabase_realtime') then
    foreach t in array array['invoices','receipts','purchases','vouchers','parties','services','accounts','profiles','assets','budgets','bank_clearings','book_members'] loop
      if not exists (select 1 from pg_publication_tables where pubname = 'supabase_realtime' and schemaname = 'public' and tablename = t) then
        execute format('alter publication supabase_realtime add table public.%I', t);
      end if;
    end loop;
  end if;
end $$;

-- ---------------------------------------------------------------------
-- 15. PRIVILEGES
-- ---------------------------------------------------------------------
revoke all on public.profiles, public.parties, public.services, public.invoices, public.receipts, public.purchases,
              public.counters, public.audit_log, public.accounts, public.vouchers, public.voucher_lines from anon, public;
revoke all on public.profiles, public.parties, public.services, public.invoices, public.receipts, public.purchases,
              public.counters, public.audit_log, public.accounts, public.vouchers, public.voucher_lines from authenticated;
revoke all on all functions in schema public from anon, public;
revoke all on all functions in schema public from authenticated;
revoke all on all sequences in schema public from anon;
revoke all on public.lock_log, public.assets, public.it_blocks, public.bank_clearings, public.budgets from anon, public, authenticated;

grant select, insert, update on public.profiles to authenticated;
grant select, insert, update, delete on public.parties, public.services, public.receipts, public.purchases, public.accounts to authenticated;
grant select, insert on public.invoices to authenticated;
grant select on public.audit_log, public.vouchers, public.voucher_lines to authenticated;
grant select on public.lock_log to authenticated;
revoke all on public.book_members from anon, public, authenticated;
grant select on public.book_members to authenticated;
grant select, insert, update, delete on public.assets, public.it_blocks, public.bank_clearings, public.budgets to authenticated;

grant execute on function public.next_doc_no(text, text) to authenticated;
grant execute on function public.cancel_invoice(uuid, text) to authenticated;
grant execute on function public.ensure_books() to authenticated;
grant execute on function public.rebuild_books() to authenticated;
grant execute on function public.save_voucher(jsonb) to authenticated;
grant execute on function public.delete_voucher(uuid) to authenticated;
grant execute on function public.ledger_balances(date, date) to authenticated;
grant execute on function public.ledger_statement(uuid, date, date) to authenticated;
grant execute on function public.day_book(date, date) to authenticated;
grant execute on function public.set_books_lock(text, date, text) to authenticated;
grant execute on function public.close_year(date, jsonb, boolean) to authenticated;
grant execute on function public.reopen_year(date, text) to authenticated;
grant execute on function public.my_books() to authenticated;
grant execute on function public.create_book(text) to authenticated;
grant execute on function public.list_members(uuid) to authenticated;
grant execute on function public.add_member(uuid, text, text, jsonb) to authenticated;
grant execute on function public.update_member(uuid, uuid, text, jsonb) to authenticated;
grant execute on function public.remove_member(uuid, uuid) to authenticated;
grant execute on function public.set_book_mfa(uuid, boolean) to authenticated;
grant execute on function public.book_perm(uuid, text), public.current_book(), public.role_level(text, jsonb, text), public.mfa_ok(uuid) to authenticated;
grant execute on function public.grp_nature(text), public.gst_rate_ok(numeric) to authenticated;

-- existing users: create their books on this run too (no-op for new projects)
do $$
declare r record;
begin
  for r in select user_id from public.profiles loop
    perform public.ensure_books_for(r.user_id);
  end loop;
end $$;

-- Done. Users log in with the HTML file; old documents are posted to the books on first login.
