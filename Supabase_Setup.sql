-- Fresh project only. Reconstructed from V3 source; not live-tested.
begin;
create table public.audit_sessions (id uuid primary key, user_id uuid not null default auth.uid() references auth.users(id), created_at timestamptz not null default now(), file_name text not null, total_transactions integer, flagged_transactions integer, high_risk_transactions integer, flagged_value numeric, auditor_name text);
create table public.audit_findings (id bigint generated always as identity primary key, session_id uuid not null references public.audit_sessions(id) on delete cascade, voucher_number text, transaction_date date, party_name text, amount numeric, risk_level text, audit_exception text, review_status text, auditor_remarks text);
create table public.audit_ai_observations (id bigint generated always as identity primary key, session_id uuid not null references public.audit_sessions(id) on delete cascade, gemini_model text, ai_observations text);
alter table public.audit_sessions enable row level security;
alter table public.audit_findings enable row level security;
alter table public.audit_ai_observations enable row level security;
create policy own_sessions on public.audit_sessions for all to authenticated using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy own_findings on public.audit_findings for all to authenticated using (exists(select 1 from public.audit_sessions s where s.id=session_id and s.user_id=auth.uid())) with check (exists(select 1 from public.audit_sessions s where s.id=session_id and s.user_id=auth.uid()));
create policy own_ai on public.audit_ai_observations for all to authenticated using (exists(select 1 from public.audit_sessions s where s.id=session_id and s.user_id=auth.uid())) with check (exists(select 1 from public.audit_sessions s where s.id=session_id and s.user_id=auth.uid()));
revoke all on public.audit_sessions, public.audit_findings, public.audit_ai_observations from anon;
grant select, insert, delete on public.audit_sessions, public.audit_findings, public.audit_ai_observations to authenticated;
commit;
