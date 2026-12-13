-- SKV Practice360 V4: COMPLETE setup for an EMPTY hosted PostgreSQL database.
-- Requires the platform auth schema and anon/authenticated/service_role roles.
-- NOT SQLite. DO NOT run on the existing Lovable Cloud database: already updated.
BEGIN;
-- ============================================================================
--  SKV Practice360  |  Timesheet Entry + GST Work Tracking
--  Complete database creation script  (PostgreSQL / Supabase)
--  Capstone Project - AICA Level 2  |  Due 12 Dec 2026
-- ----------------------------------------------------------------------------
--  Run this ONCE on an empty database (SQL editor, or psql).
--  It creates: 4 tables + indexes, the business-rule triggers,
--  the sign-in link, the access rules (RLS) and the sample data.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. TABLES
-- ----------------------------------------------------------------------------

-- Staff / article clerks. user_id links a row to a signed-in account.
create table public.staff (
  id         uuid primary key default gen_random_uuid(),
  name       text not null,
  email      text,
  role       text not null default 'Article Clerk',
  active     boolean not null default true,
  created_at timestamptz not null default now(),
  user_id    uuid unique
);
revoke all on public.staff from anon, authenticated;
grant select on public.staff to authenticated;
grant all on public.staff to service_role;

-- Clients and their GSTINs.
create table public.clients (
  id         uuid primary key default gen_random_uuid(),
  name       text not null,
  gstin      text,
  frequency  text not null default 'Monthly',
  active     boolean not null default true,
  created_at timestamptz not null default now()
);
revoke all on public.clients from anon, authenticated;
grant select on public.clients to authenticated;
grant all on public.clients to service_role;

-- Timesheet entries (append-only). Times are minutes from midnight.
create table public.timesheets (
  id          uuid primary key default gen_random_uuid(),
  receipt_no  bigint generated always as identity,
  request_id  uuid not null unique,          -- prevents double-submit
  staff_id    uuid not null references public.staff(id),
  client_id   uuid references public.clients(id),
  work_date   date not null,
  service     text not null,
  description text not null,
  start_min   int not null check (start_min between 0 and 1440),
  end_min     int not null check (end_min between 0 and 1440),
  break_min   int not null default 0 check (break_min >= 0),
  net_min     int generated always as (end_min - start_min - break_min) stored,
  location    text not null default 'Office',
  billable    boolean not null default true,
  remarks     text,
  created_at  timestamptz not null default now(),
  check (end_min - start_min - break_min > 0)
);
revoke all on public.timesheets from anon, authenticated;
grant select, insert on public.timesheets to authenticated;
grant all on public.timesheets to service_role;
create index on public.timesheets (staff_id, work_date);
create index on public.timesheets (client_id);

-- GST work tracking, one row per client per return period.
create table public.gst_returns (
  id            uuid primary key default gen_random_uuid(),
  client_id     uuid not null references public.clients(id),
  period        text not null,
  gstr1_status  text not null default 'Awaiting data',
  gstr2b_status text not null default 'Not started',
  gstr3b_status text not null default 'Not started',
  ims_pending   int not null default 0,
  cash_payable  numeric not null default 0,
  payment_done  boolean not null default false,
  gstr1_arn     text,
  gstr3b_arn    text,
  due_date      date,
  assigned_to   uuid references public.staff(id),
  updated_at    timestamptz not null default now(),
  unique (client_id, period)
);
revoke all on public.gst_returns from anon, authenticated;
grant select, insert, update on public.gst_returns to authenticated;
grant all on public.gst_returns to service_role;
create index on public.gst_returns (assigned_to);

-- ----------------------------------------------------------------------------
-- 2. BUSINESS RULES  (kept in the database so the web app and the
--    Python app obey exactly the same rules)
-- ----------------------------------------------------------------------------

-- Timesheet: no future dates, no entries older than 7 days, no overlapping
-- time slots for the same staff member on the same day.
create or replace function public.validate_timesheet()
returns trigger language plpgsql set search_path = public as $$
begin
  if new.work_date > (now() at time zone 'Asia/Kolkata')::date then
    raise exception 'Future dates are not allowed';
  end if;
  if new.work_date < (now() at time zone 'Asia/Kolkata')::date - 7 then
    raise exception 'Entries older than 7 days are not allowed';
  end if;

  perform pg_advisory_xact_lock(hashtext(new.staff_id::text || new.work_date::text));

  if exists (
    select 1 from timesheets t
    where t.staff_id = new.staff_id
      and t.work_date = new.work_date
      and t.start_min < new.end_min
      and new.start_min < t.end_min
  ) then
    raise exception 'This time overlaps another entry for the same day';
  end if;

  return new;
end $$;

create trigger timesheets_validate
  before insert on public.timesheets
  for each row execute function public.validate_timesheet();

-- GST: GSTR-3B cannot be marked ready/filed until IMS is clear, GSTR-2B is
-- reconciled, payment is done, and an ARN is recorded when filed.
create or replace function public.validate_gst()
returns trigger language plpgsql set search_path = public as $$
begin
  if new.gstr1_status = 'Filed' and coalesce(new.gstr1_arn,'') = '' then
    raise exception 'GSTR-1 needs an ARN to be marked Filed';
  end if;
  if new.gstr3b_status in ('Ready to file','Filed') and new.ims_pending > 0 then
    raise exception 'Clear pending IMS actions before GSTR-3B is ready';
  end if;
  if new.gstr3b_status in ('Ready to file','Filed') and new.gstr2b_status <> 'Reconciled' then
    raise exception 'Reconcile GSTR-2B before GSTR-3B is ready';
  end if;
  if new.gstr3b_status in ('Ready to file','Filed') and new.cash_payable > 0 and not new.payment_done then
    raise exception 'Awaiting payment: cash payable not yet paid';
  end if;
  if new.gstr3b_status = 'Filed' and coalesce(new.gstr3b_arn,'') = '' then
    raise exception 'GSTR-3B needs an ARN to be marked Filed';
  end if;

  new.updated_at = now();
  return new;
end $$;

create trigger gst_validate
  before insert or update on public.gst_returns
  for each row execute function public.validate_gst();

-- ----------------------------------------------------------------------------
-- 3. SIGN-IN LINK  (staff row <-> authenticated account)
-- ----------------------------------------------------------------------------

-- Which staff row is the signed-in user?
create or replace function public.current_staff_id()
returns uuid language sql stable security definer set search_path = public as $$
  select id from public.staff where user_id = auth.uid() and active limit 1
$$;
revoke execute on function public.current_staff_id() from public, anon;
grant execute on function public.current_staff_id() to authenticated, service_role;

-- On sign-up: link to an existing staff row with the same email,
-- otherwise create a new Article Clerk row.
create or replace function public.link_staff_on_signup()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  update public.staff set user_id = new.id
   where user_id is null and lower(email) = lower(new.email);

  if not found then
    insert into public.staff (name, email, role, user_id)
    values (
      coalesce(new.raw_user_meta_data->>'full_name',
               new.raw_user_meta_data->>'name',
               split_part(new.email,'@',1)),
      new.email, 'Article Clerk', new.id
    );
  end if;
  return new;
end $$;
revoke execute on function public.link_staff_on_signup() from public, anon, authenticated;

create trigger on_auth_user_created_link_staff
  after insert on auth.users
  for each row execute function public.link_staff_on_signup();

-- ----------------------------------------------------------------------------
-- 4. ACCESS RULES  (grants + row level security)
--    Only signed-in staff can see anything at all.
-- ----------------------------------------------------------------------------

revoke all on public.staff, public.clients, public.timesheets, public.gst_returns from anon;
grant select on public.staff, public.clients to authenticated;
grant select, insert on public.timesheets to authenticated;
grant select, insert, update on public.gst_returns to authenticated;
grant all on public.staff, public.clients, public.timesheets, public.gst_returns to service_role;

alter table public.staff       enable row level security;
alter table public.clients     enable row level security;
alter table public.timesheets  enable row level security;
alter table public.gst_returns enable row level security;

create policy "staff read staff" on public.staff for select to authenticated
  using ((select public.current_staff_id()) is not null);

create policy "staff read clients" on public.clients for select to authenticated
  using ((select public.current_staff_id()) is not null);

create policy "staff read ts" on public.timesheets for select to authenticated
  using ((select public.current_staff_id()) is not null);

create policy "own insert ts" on public.timesheets for insert to authenticated
  with check (staff_id = (select public.current_staff_id()));

create policy "staff read gst" on public.gst_returns for select to authenticated
  using ((select public.current_staff_id()) is not null);

create policy "staff insert gst" on public.gst_returns for insert to authenticated
  with check ((select public.current_staff_id()) is not null);

create policy "staff update gst" on public.gst_returns for update to authenticated
  using ((select public.current_staff_id()) is not null)
  with check ((select public.current_staff_id()) is not null);

-- ----------------------------------------------------------------------------
-- 5. SAMPLE DATA
-- ----------------------------------------------------------------------------

insert into public.staff (name, email, role) values
  ('Ananya Rao',  'ananya@skv.in', 'Article Clerk'),
  ('Rahul Hegde', 'rahul@skv.in',  'Article Clerk'),
  ('Priya Nair',  'priya@skv.in',  'Manager');

insert into public.clients (name, gstin, frequency) values
  ('Sri Lakshmi Traders',             '29AABCS1234F1Z5', 'Monthly'),
  ('Bangalore Tech Solutions Pvt Ltd','29AAGCB5678K1Z2', 'Monthly'),
  ('Mysore Silk Emporium',            '29AAFFM9012L1Z8', 'Quarterly'),
  ('Internal - Training / Admin',      null,             'NA');

insert into public.gst_returns
  (client_id, period, gstr1_status, gstr2b_status, gstr3b_status,
   ims_pending, cash_payable, due_date, assigned_to)
select c.id, 'Nov-2026', v.g1, v.g2, 'Not started', v.ims, v.cash,
       date '2026-12-20',
       (select id from public.staff where name = 'Ananya Rao')
from public.clients c
join (values
  ('Sri Lakshmi Traders',              'Data received',  'In progress', 3, 45000),
  ('Bangalore Tech Solutions Pvt Ltd', 'Awaiting data',  'Not started', 0, 120000),
  ('Mysore Silk Emporium',             'Ready for review','Reconciled', 0, 0)
) v(n, g1, g2, ims, cash) on v.n = c.name;

-- ----------------------------------------------------------------------------
-- 6. CHECK IT WORKED
-- ----------------------------------------------------------------------------
-- select (select count(*) from public.staff)       as staff,
--        (select count(*) from public.clients)     as clients,
--        (select count(*) from public.timesheets)  as timesheets,
--        (select count(*) from public.gst_returns) as gst_returns;

-- V2: authority roles, practice setup and audited corrections
CREATE TYPE public.app_role AS ENUM ('admin', 'user');
CREATE TABLE public.user_roles (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE, role public.app_role NOT NULL, UNIQUE(user_id,role));
GRANT SELECT ON public.user_roles TO authenticated;
GRANT ALL ON public.user_roles TO service_role;
ALTER TABLE public.user_roles ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Users read own role" ON public.user_roles FOR SELECT TO authenticated USING (user_id = (select auth.uid()));
INSERT INTO public.user_roles(user_id,role) SELECT id,'admin'::public.app_role FROM auth.users WHERE lower(email)='bsvenkatesh85@gmail.com';

REVOKE ALL ON public.user_roles FROM anon, authenticated;
GRANT SELECT ON public.user_roles TO authenticated;
GRANT ALL ON public.user_roles TO service_role;

CREATE OR REPLACE FUNCTION public.has_role(_user_id uuid,_role public.app_role) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=public AS $$ SELECT EXISTS(SELECT 1 FROM public.user_roles WHERE user_id=_user_id AND role=_role) $$;
REVOKE ALL ON FUNCTION public.has_role(uuid,public.app_role) FROM public,anon;
GRANT EXECUTE ON FUNCTION public.has_role(uuid,public.app_role) TO authenticated,service_role;
CREATE TABLE public.staff_role_assignments(staff_id uuid PRIMARY KEY REFERENCES public.staff(id), role public.app_role NOT NULL);
REVOKE ALL ON public.staff_role_assignments FROM anon,authenticated;
GRANT SELECT ON public.staff_role_assignments TO authenticated;
GRANT ALL ON public.staff_role_assignments TO service_role;
ALTER TABLE public.staff_role_assignments ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Partners read assigned staff roles" ON public.staff_role_assignments FOR SELECT TO authenticated USING ((select public.has_role((select auth.uid()),'admin')));
INSERT INTO public.staff_role_assignments SELECT s.id,r.role FROM public.staff s JOIN public.user_roles r ON r.user_id=s.user_id WHERE r.role='admin';
CREATE TABLE public.service_types(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),name text NOT NULL UNIQUE CHECK(length(trim(name))>0),active boolean NOT NULL DEFAULT true);
REVOKE ALL ON public.service_types FROM anon,authenticated;
GRANT SELECT,INSERT,UPDATE ON public.service_types TO authenticated;
GRANT ALL ON public.service_types TO service_role;
ALTER TABLE public.service_types ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Staff read services" ON public.service_types FOR SELECT TO authenticated USING ((select public.current_staff_id()) IS NOT NULL);
CREATE POLICY "Partners add services" ON public.service_types FOR INSERT TO authenticated WITH CHECK ((select public.has_role((select auth.uid()),'admin')));
CREATE POLICY "Partners edit services" ON public.service_types FOR UPDATE TO authenticated USING ((select public.has_role((select auth.uid()),'admin'))) WITH CHECK ((select public.has_role((select auth.uid()),'admin')));
INSERT INTO public.service_types(name) VALUES ('GST'),('Income Tax'),('TDS'),('Audit'),('Bookkeeping'),('ROC'),('Administration'),('Training');
GRANT INSERT,UPDATE ON public.clients TO authenticated;
CREATE POLICY "Partners add clients" ON public.clients FOR INSERT TO authenticated WITH CHECK ((select public.has_role((select auth.uid()),'admin')));
CREATE POLICY "Partners edit clients" ON public.clients FOR UPDATE TO authenticated USING ((select public.has_role((select auth.uid()),'admin'))) WITH CHECK ((select public.has_role((select auth.uid()),'admin')));
CREATE OR REPLACE FUNCTION public.register_staff(_name text,_email text,_role public.app_role) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $$ DECLARE sid uuid; uid uuid; BEGIN
 IF NOT public.has_role(auth.uid(),'admin') THEN RAISE EXCEPTION 'Partner access required'; END IF;
 IF length(trim(_name))=0 OR trim(_email) !~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$' THEN RAISE EXCEPTION 'Name and valid email required'; END IF;
 SELECT id INTO uid FROM auth.users WHERE lower(email)=lower(trim(_email));
 SELECT id INTO sid FROM public.staff WHERE lower(email)=lower(trim(_email)) LIMIT 1;
 IF sid IS NULL THEN INSERT INTO public.staff(name,email,user_id) VALUES(trim(_name),lower(trim(_email)),uid) RETURNING id INTO sid; ELSE UPDATE public.staff SET name=trim(_name),user_id=coalesce(user_id,uid) WHERE id=sid; END IF;
 IF uid=auth.uid() AND _role<>'admin' THEN RAISE EXCEPTION 'You cannot remove your own partner access'; END IF;
 INSERT INTO public.staff_role_assignments VALUES(sid,_role) ON CONFLICT(staff_id) DO UPDATE SET role=excluded.role;
 IF uid IS NOT NULL THEN DELETE FROM public.user_roles WHERE user_id=uid AND role='admin'; IF _role='admin' THEN INSERT INTO public.user_roles(user_id,role) VALUES(uid,'admin') ON CONFLICT DO NOTHING; END IF; END IF;
 RETURN sid;
END $$;
REVOKE ALL ON FUNCTION public.register_staff(text,text,public.app_role) FROM public,anon;
GRANT EXECUTE ON FUNCTION public.register_staff(text,text,public.app_role) TO authenticated;
CREATE OR REPLACE FUNCTION public.link_staff_on_signup() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $$ DECLARE sid uuid; BEGIN
 UPDATE public.staff SET user_id=NEW.id WHERE user_id IS NULL AND lower(email)=lower(NEW.email) RETURNING id INTO sid;
 IF sid IS NULL THEN INSERT INTO public.staff(name,email,role,user_id) VALUES(coalesce(NEW.raw_user_meta_data->>'full_name',NEW.raw_user_meta_data->>'name',split_part(NEW.email,'@',1)),NEW.email,'Article Clerk',NEW.id) RETURNING id INTO sid; END IF;
 IF EXISTS(SELECT 1 FROM public.staff_role_assignments WHERE staff_id=sid AND role='admin') THEN INSERT INTO public.user_roles(user_id,role) VALUES(NEW.id,'admin') ON CONFLICT DO NOTHING; END IF;
 RETURN NEW; END $$;
CREATE TABLE public.timesheet_corrections(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),timesheet_id uuid NOT NULL REFERENCES public.timesheets(id),requested_by uuid NOT NULL,reason text NOT NULL CHECK(length(trim(reason))>0),original jsonb NOT NULL,proposed jsonb NOT NULL,status text NOT NULL DEFAULT 'Pending' CHECK(status IN ('Pending','Approved','Rejected')),requested_at timestamptz NOT NULL DEFAULT now(),reviewed_by uuid,reviewed_at timestamptz,review_note text);
REVOKE ALL ON public.timesheet_corrections FROM anon,authenticated;
GRANT SELECT ON public.timesheet_corrections TO authenticated;
GRANT ALL ON public.timesheet_corrections TO service_role;
ALTER TABLE public.timesheet_corrections ENABLE ROW LEVEL SECURITY;
CREATE INDEX corrections_requester_idx ON public.timesheet_corrections(requested_by,requested_at DESC);
CREATE UNIQUE INDEX corrections_one_pending ON public.timesheet_corrections(timesheet_id) WHERE status='Pending';
CREATE POLICY "Requesters and partners read corrections" ON public.timesheet_corrections FOR SELECT TO authenticated USING (requested_by=(select auth.uid()) OR (select public.has_role((select auth.uid()),'admin')));
CREATE OR REPLACE FUNCTION public.request_timesheet_correction(_id uuid,_reason text,_changes jsonb) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $$ DECLARE t public.timesheets; rid uuid; BEGIN
 SELECT * INTO t FROM public.timesheets WHERE id=_id AND staff_id=public.current_staff_id() FOR UPDATE;
 IF t.id IS NULL OR auth.uid() IS NULL THEN RAISE EXCEPTION 'Only your own timesheet can be corrected'; END IF;
 IF _changes IS NULL OR jsonb_typeof(_changes)<>'object' OR EXISTS(SELECT 1 FROM jsonb_object_keys(_changes) k WHERE k NOT IN ('work_date','client_id','service','description','start_min','end_min','break_min','location','billable','remarks')) THEN RAISE EXCEPTION 'Invalid correction fields'; END IF;
 IF to_jsonb(t)||_changes=to_jsonb(t) THEN RAISE EXCEPTION 'Change at least one field'; END IF;
 INSERT INTO public.timesheet_corrections(timesheet_id,requested_by,reason,original,proposed) VALUES(_id,auth.uid(),trim(_reason),to_jsonb(t),to_jsonb(t)||_changes) RETURNING id INTO rid; RETURN rid; END $$;
REVOKE ALL ON FUNCTION public.request_timesheet_correction(uuid,text,jsonb) FROM public,anon;
GRANT EXECUTE ON FUNCTION public.request_timesheet_correction(uuid,text,jsonb) TO authenticated;
CREATE OR REPLACE FUNCTION public.validate_timesheet() RETURNS trigger LANGUAGE plpgsql SET search_path=public AS $$ BEGIN
 IF NEW.work_date>(now() AT TIME ZONE 'Asia/Kolkata')::date THEN RAISE EXCEPTION 'Future dates are not allowed'; END IF;
 IF NEW.work_date<(now() AT TIME ZONE 'Asia/Kolkata')::date-7 THEN RAISE EXCEPTION 'Entries older than 7 days are not allowed'; END IF;
 PERFORM pg_advisory_xact_lock(hashtext(NEW.staff_id::text||NEW.work_date::text));
 IF EXISTS(SELECT 1 FROM public.timesheets t WHERE t.id<>NEW.id AND t.staff_id=NEW.staff_id AND t.work_date=NEW.work_date AND t.start_min<NEW.end_min AND NEW.start_min<t.end_min) THEN RAISE EXCEPTION 'This time overlaps another entry for the same day'; END IF;
 RETURN NEW; END $$;
CREATE TRIGGER validate_timesheet_updates BEFORE UPDATE ON public.timesheets FOR EACH ROW EXECUTE FUNCTION public.validate_timesheet();
CREATE OR REPLACE FUNCTION public.review_timesheet_correction(_id uuid,_approve boolean,_note text) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $$ DECLARE r public.timesheet_corrections; t public.timesheets; p public.timesheets; BEGIN
 IF NOT public.has_role(auth.uid(),'admin') THEN RAISE EXCEPTION 'Partner access required'; END IF;
 SELECT * INTO r FROM public.timesheet_corrections WHERE id=_id FOR UPDATE;
 IF r.id IS NULL OR r.status<>'Pending' THEN RAISE EXCEPTION 'This request is no longer pending'; END IF;
 IF _approve THEN
 SELECT * INTO t FROM public.timesheets WHERE id=r.timesheet_id FOR UPDATE;
 IF to_jsonb(t) IS DISTINCT FROM r.original THEN RAISE EXCEPTION 'Entry changed since request; submit a new request'; END IF;
 p:=jsonb_populate_record(NULL::public.timesheets,r.proposed);
 IF trim(p.description)='' OR p.start_min<0 OR p.end_min>1440 OR p.break_min<0 OR p.end_min-p.start_min-p.break_min<=0 THEN RAISE EXCEPTION 'Invalid time or description'; END IF;
 IF NOT EXISTS(SELECT 1 FROM public.service_types WHERE name=p.service AND active) THEN RAISE EXCEPTION 'Choose an active service'; END IF;
 UPDATE public.timesheets SET work_date=p.work_date,client_id=p.client_id,service=p.service,description=p.description,start_min=p.start_min,end_min=p.end_min,break_min=p.break_min,location=p.location,billable=p.billable,remarks=p.remarks WHERE id=t.id;
 END IF;
 UPDATE public.timesheet_corrections SET status=CASE WHEN _approve THEN 'Approved' ELSE 'Rejected' END,reviewed_by=auth.uid(),reviewed_at=now(),review_note=nullif(trim(_note),'') WHERE id=r.id;
END $$;
REVOKE ALL ON FUNCTION public.review_timesheet_correction(uuid,boolean,text) FROM public,anon;
GRANT EXECUTE ON FUNCTION public.review_timesheet_correction(uuid,boolean,text) TO authenticated;

REVOKE UPDATE,DELETE ON public.timesheets FROM authenticated,anon;

-- Trusted first-partner provisioning. No password is stored or created.
-- On a new project, this approved email is preassigned Partner access.
-- Edit the email/name ONLY if you intend to designate a different first partner.
DO $$ DECLARE sid uuid; uid uuid; BEGIN
 SELECT id INTO uid FROM auth.users WHERE lower(email)='bsvenkatesh85@gmail.com';
 SELECT id INTO sid FROM public.staff WHERE lower(email)='bsvenkatesh85@gmail.com' LIMIT 1;
 IF sid IS NULL THEN INSERT INTO public.staff(name,email,user_id) VALUES('BS Venkatesh','bsvenkatesh85@gmail.com',uid) RETURNING id INTO sid;
 ELSE UPDATE public.staff SET user_id=coalesce(user_id,uid) WHERE id=sid; END IF;
 INSERT INTO public.staff_role_assignments(staff_id,role) VALUES(sid,'admin') ON CONFLICT(staff_id) DO UPDATE SET role='admin';
 IF uid IS NOT NULL THEN INSERT INTO public.user_roles(user_id,role) VALUES(uid,'admin') ON CONFLICT DO NOTHING; END IF;
END $$;

ALTER TABLE public.gst_returns ADD COLUMN gstin text;
UPDATE public.gst_returns r SET gstin=c.gstin FROM public.clients c WHERE c.id=r.client_id;
COMMENT ON COLUMN public.gst_returns.gstin IS 'GSTIN snapshot for this return requirement; changing it does not edit the shared client.';
REVOKE INSERT ON public.gst_returns FROM authenticated,anon;
CREATE OR REPLACE FUNCTION public.create_gst_work(_client_id uuid,_gstin text,_period text,_due_date date,_assigned_to uuid) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $$
DECLARE rid uuid; normalized_period text; registration text:=upper(trim(_gstin));
BEGIN
 IF auth.uid() IS NULL OR NOT public.has_role(auth.uid(),'admin') THEN RAISE EXCEPTION 'Partner access required'; END IF;
 IF NOT EXISTS(SELECT 1 FROM public.clients WHERE id=_client_id AND active) THEN RAISE EXCEPTION 'Choose an active client'; END IF;
 IF registration IS NULL OR registration !~ '^[0-9]{2}[A-Z0-9]{13}$' THEN RAISE EXCEPTION 'Enter a valid 15-character GSTIN'; END IF;
 IF _period IS NULL OR _period !~ '^[0-9]{4}-(0[1-9]|1[0-2])$' OR left(_period,4)='0000' THEN RAISE EXCEPTION 'Choose a return period (YYYY-MM)'; END IF;
 IF _due_date IS NULL THEN RAISE EXCEPTION 'Due date required'; END IF;
 IF NOT EXISTS(SELECT 1 FROM public.staff s WHERE s.id=_assigned_to AND s.active AND NOT EXISTS(SELECT 1 FROM public.staff_role_assignments a WHERE a.staff_id=s.id AND a.role='admin') AND NOT EXISTS(SELECT 1 FROM public.user_roles u WHERE u.user_id=s.user_id AND u.role='admin')) THEN RAISE EXCEPTION 'Choose an active clerk'; END IF;
 normalized_period:=to_char(to_date(_period||'-01','YYYY-MM-DD'),'Mon-YYYY');
 PERFORM pg_advisory_xact_lock(hashtext(_client_id::text||normalized_period));
 IF EXISTS(SELECT 1 FROM public.gst_returns WHERE client_id=_client_id AND period IN (normalized_period,_period)) THEN RAISE EXCEPTION 'GST work already exists for this client and period'; END IF;
 INSERT INTO public.gst_returns(client_id,gstin,period,due_date,assigned_to) VALUES(_client_id,registration,normalized_period,_due_date,_assigned_to) RETURNING id INTO rid;
 RETURN rid;
END $$;
REVOKE ALL ON FUNCTION public.create_gst_work(uuid,text,text,date,uuid) FROM public,anon;
GRANT EXECUTE ON FUNCTION public.create_gst_work(uuid,text,text,date,uuid) TO authenticated;
CREATE INDEX IF NOT EXISTS gst_returns_assigned_to_idx ON public.gst_returns(assigned_to);

CREATE OR REPLACE FUNCTION public.edit_gst_work(_id uuid,_client_id uuid,_gstin text,_period text,_due_date date,_assigned_to uuid) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $$
DECLARE normalized_period text; registration text:=upper(trim(_gstin));
BEGIN
 IF auth.uid() IS NULL OR NOT public.has_role(auth.uid(),'admin') THEN RAISE EXCEPTION 'Partner access required'; END IF;
 PERFORM 1 FROM public.gst_returns WHERE id=_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'GST work no longer exists'; END IF;
 IF NOT EXISTS(SELECT 1 FROM public.clients WHERE id=_client_id AND active) THEN RAISE EXCEPTION 'Choose an active client'; END IF;
 IF registration IS NULL OR registration !~ '^[0-9]{2}[A-Z0-9]{13}$' THEN RAISE EXCEPTION 'Enter a valid 15-character GSTIN'; END IF;
 IF _period IS NULL OR _period !~ '^[0-9]{4}-(0[1-9]|1[0-2])$' OR left(_period,4)='0000' THEN RAISE EXCEPTION 'Choose a return period (YYYY-MM)'; END IF;
 IF _due_date IS NULL THEN RAISE EXCEPTION 'Due date required'; END IF;
 IF NOT EXISTS(SELECT 1 FROM public.staff s WHERE s.id=_assigned_to AND s.active AND NOT EXISTS(SELECT 1 FROM public.staff_role_assignments a WHERE a.staff_id=s.id AND a.role='admin') AND NOT EXISTS(SELECT 1 FROM public.user_roles u WHERE u.user_id=s.user_id AND u.role='admin')) THEN RAISE EXCEPTION 'Choose an active clerk'; END IF;
 normalized_period:=to_char(to_date(_period||'-01','YYYY-MM-DD'),'Mon-YYYY');
 PERFORM pg_advisory_xact_lock(hashtext(_client_id::text||normalized_period));
 IF EXISTS(SELECT 1 FROM public.gst_returns WHERE id<>_id AND client_id=_client_id AND period IN (normalized_period,_period)) THEN RAISE EXCEPTION 'GST work already exists for this client and period'; END IF;
 UPDATE public.gst_returns SET client_id=_client_id,gstin=registration,period=normalized_period,due_date=_due_date,assigned_to=_assigned_to WHERE id=_id;
END $$;
REVOKE ALL ON FUNCTION public.edit_gst_work(uuid,uuid,text,text,date,uuid) FROM public,anon;
GRANT EXECUTE ON FUNCTION public.edit_gst_work(uuid,uuid,text,text,date,uuid) TO authenticated;
CREATE OR REPLACE FUNCTION public.delete_gst_work(_id uuid) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $$ BEGIN
 IF auth.uid() IS NULL OR NOT public.has_role(auth.uid(),'admin') THEN RAISE EXCEPTION 'Partner access required'; END IF;
 DELETE FROM public.gst_returns WHERE id=_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'GST work no longer exists'; END IF;
END $$;
REVOKE ALL ON FUNCTION public.delete_gst_work(uuid) FROM public,anon;
GRANT EXECUTE ON FUNCTION public.delete_gst_work(uuid) TO authenticated;
CREATE OR REPLACE FUNCTION public.protect_gst_requirement_details() RETURNS trigger LANGUAGE plpgsql SET search_path=public AS $$ BEGIN
 IF current_user IN ('anon','authenticated') AND NOT public.has_role(auth.uid(),'admin') AND (NEW.client_id IS DISTINCT FROM OLD.client_id OR NEW.gstin IS DISTINCT FROM OLD.gstin OR NEW.period IS DISTINCT FROM OLD.period OR NEW.due_date IS DISTINCT FROM OLD.due_date OR NEW.assigned_to IS DISTINCT FROM OLD.assigned_to) THEN RAISE EXCEPTION 'Partner access required to edit GST work details'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER protect_gst_requirement_details BEFORE UPDATE ON public.gst_returns FOR EACH ROW EXECUTE FUNCTION public.protect_gst_requirement_details();
REVOKE DELETE ON public.gst_returns FROM authenticated,anon;
COMMIT;

-- V4: partner amendment of staff master data
CREATE OR REPLACE FUNCTION public.update_staff(_id uuid,_name text,_email text,_role public.app_role,_active boolean) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $$ DECLARE s public.staff; uid uuid; BEGIN
 IF NOT public.has_role(auth.uid(),'admin') THEN RAISE EXCEPTION 'Partner access required'; END IF;
 IF length(trim(coalesce(_name,'')))=0 OR trim(coalesce(_email,'')) !~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$' THEN RAISE EXCEPTION 'Name and valid email required'; END IF;
 SELECT * INTO s FROM public.staff WHERE id=_id FOR UPDATE;
 IF s.id IS NULL THEN RAISE EXCEPTION 'Staff member not found'; END IF;
 IF EXISTS(SELECT 1 FROM public.staff WHERE id<>_id AND lower(email)=lower(trim(_email))) THEN RAISE EXCEPTION 'Another staff member already uses this email'; END IF;
 IF s.user_id=auth.uid() AND (_role<>'admin' OR NOT _active) THEN RAISE EXCEPTION 'You cannot remove your own partner access'; END IF;
 uid:=s.user_id;
 IF uid IS NULL THEN SELECT id INTO uid FROM auth.users WHERE lower(email)=lower(trim(_email)); END IF;
 UPDATE public.staff SET name=trim(_name),email=lower(trim(_email)),active=_active,user_id=uid,role=CASE WHEN _role='admin' THEN 'Partner' ELSE 'Article Clerk' END WHERE id=_id;
 INSERT INTO public.staff_role_assignments VALUES(_id,_role) ON CONFLICT(staff_id) DO UPDATE SET role=excluded.role;
 IF uid IS NOT NULL THEN DELETE FROM public.user_roles WHERE user_id=uid AND role='admin'; IF _role='admin' AND _active THEN INSERT INTO public.user_roles(user_id,role) VALUES(uid,'admin') ON CONFLICT DO NOTHING; END IF; END IF;
END $$;
REVOKE ALL ON FUNCTION public.update_staff(uuid,text,text,public.app_role,boolean) FROM public,anon;
GRANT EXECUTE ON FUNCTION public.update_staff(uuid,text,text,public.app_role,boolean) TO authenticated;
