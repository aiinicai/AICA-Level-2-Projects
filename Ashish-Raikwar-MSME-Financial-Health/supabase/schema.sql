-- Optional Supabase PostgreSQL Schema for MSME Financial Health & Early Warning Platform
-- Authenticated access with strict Row-Level Security (RLS): each user accesses only their own records.
-- Never expose Supabase service-role keys in frontend code.

create extension if not exists "pgcrypto";

-- 1. Companies
create table if not exists public.companies (
  id text primary key,
  owner_id uuid not null references auth.users(id) on delete cascade,
  name text not null,
  industry text not null,
  constitution text not null,
  financial_year text not null,
  state text not null,
  description text default '',
  analysis_date date not null,
  is_demo boolean default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- 2. Financial Periods
create table if not exists public.financial_periods (
  id text primary key,
  company_id text not null references public.companies(id) on delete cascade,
  owner_id uuid not null references auth.users(id) on delete cascade,
  financial_year text not null,
  notes text,
  created_at timestamptz not null default now(),
  unique(company_id, financial_year)
);

-- 3. Financial Statements
create table if not exists public.financial_statements (
  period_id text primary key references public.financial_periods(id) on delete cascade,
  company_id text not null references public.companies(id) on delete cascade,
  owner_id uuid not null references auth.users(id) on delete cascade,
  pnl_json jsonb not null,
  balance_sheet_json jsonb not null,
  additional_json jsonb not null,
  updated_at timestamptz not null default now()
);

-- 4. Receivable Records (Debtors)
create table if not exists public.receivable_records (
  id text primary key,
  company_id text not null references public.companies(id) on delete cascade,
  owner_id uuid not null references auth.users(id) on delete cascade,
  customer_name text not null,
  invoice_number text not null,
  invoice_date date not null,
  due_date date not null,
  outstanding_amount numeric(18, 2) not null check (outstanding_amount >= 0),
  created_at timestamptz not null default now()
);

-- 5. Payable Records (Creditors)
create table if not exists public.payable_records (
  id text primary key,
  company_id text not null references public.companies(id) on delete cascade,
  owner_id uuid not null references auth.users(id) on delete cascade,
  supplier_name text not null,
  invoice_number text not null,
  invoice_date date not null,
  due_date date not null,
  outstanding_amount numeric(18, 2) not null check (outstanding_amount >= 0),
  created_at timestamptz not null default now()
);

-- 6. Cash Flow Forecasts (13-Week Baseline & Scenarios)
create table if not exists public.cash_flow_forecasts (
  id uuid primary key default gen_random_uuid(),
  company_id text not null references public.companies(id) on delete cascade,
  owner_id uuid not null references auth.users(id) on delete cascade,
  week_number integer not null check (week_number between 1 and 13),
  week_start_date date not null,
  payload_json jsonb not null,
  updated_at timestamptz not null default now(),
  unique(company_id, week_number)
);

-- 7. Analysis Results (Ratios, Early Warnings, Advisor Narratives)
create table if not exists public.analysis_results (
  id uuid primary key default gen_random_uuid(),
  company_id text not null references public.companies(id) on delete cascade,
  owner_id uuid not null references auth.users(id) on delete cascade,
  financial_year text not null,
  source text not null check (source in ('gemini', 'rule-based')),
  ratios_json jsonb not null,
  warnings_json jsonb not null,
  narrative_json jsonb,
  created_at timestamptz not null default now()
);

-- Enable Row-Level Security on every table
alter table public.companies enable row level security;
alter table public.financial_periods enable row level security;
alter table public.financial_statements enable row level security;
alter table public.receivable_records enable row level security;
alter table public.payable_records enable row level security;
alter table public.cash_flow_forecasts enable row level security;
alter table public.analysis_results enable row level security;

-- Ownership Policies (auth.uid() = owner_id)
create policy "companies_owner_all" on public.companies
  for all using (auth.uid() = owner_id) with check (auth.uid() = owner_id);

create policy "financial_periods_owner_all" on public.financial_periods
  for all using (auth.uid() = owner_id) with check (auth.uid() = owner_id);

create policy "financial_statements_owner_all" on public.financial_statements
  for all using (auth.uid() = owner_id) with check (auth.uid() = owner_id);

create policy "receivable_records_owner_all" on public.receivable_records
  for all using (auth.uid() = owner_id) with check (auth.uid() = owner_id);

create policy "payable_records_owner_all" on public.payable_records
  for all using (auth.uid() = owner_id) with check (auth.uid() = owner_id);

create policy "cash_flow_forecasts_owner_all" on public.cash_flow_forecasts
  for all using (auth.uid() = owner_id) with check (auth.uid() = owner_id);

create policy "analysis_results_owner_all" on public.analysis_results
  for all using (auth.uid() = owner_id) with check (auth.uid() = owner_id);
