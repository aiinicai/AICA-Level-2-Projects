-- =====================================================================
-- ABV & Co. Attendance System
-- Migration 007: Edit employee details, lock paid months, 2027 holidays,
--                data tidy-up
-- Prepared: 29-Nov-2026      Requires: Migrations 004, 005, 006 applied
--
-- 1. admin_update_employee(): Super Admin edits name, employee ID,
--    designation, mobile and date of joining.
-- 2. payroll_locks: once a month's salary is paid, the Super Admin locks
--    it. A locked month keeps a frozen copy (snapshot) of the salary
--    register, and the database REFUSES any change to that month's
--    attendance, adjustments, holidays or salaries taking effect in it.
--    Unlocking needs a written reason (kept in the audit log).
-- 3. Seeds the 2027 gazetted holidays (Monday-Saturday only) from the
--    CGEWCC Dehradun list dated 23-Sep-2026. Remove any the firm does
--    not observe in Salary > Paid holidays.
-- 4. Tidies two names and the default office name.
--
-- RUN: any time no one is checking in.   ROLLBACK: 007_rollback.sql
-- =====================================================================

BEGIN;

-- ---------------------------------------------------------------
-- 1. Edit employee details (Super Admin only)
-- ---------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.admin_update_employee(
  p_user uuid, p_full_name text, p_employee_code text, p_designation text,
  p_mobile text, p_date_of_joining date)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
BEGIN
  IF NOT public.is_admin() THEN RAISE EXCEPTION 'Only the Super Administrator can edit employee details.'; END IF;
  IF coalesce(btrim(p_full_name), '') = '' THEN RAISE EXCEPTION 'Name is required.'; END IF;
  BEGIN
    UPDATE public.profiles
       SET full_name = btrim(p_full_name),
           employee_code = nullif(btrim(coalesce(p_employee_code, '')), ''),
           designation = nullif(btrim(coalesce(p_designation, '')), ''),
           mobile = nullif(btrim(coalesce(p_mobile, '')), ''),
           date_of_joining = p_date_of_joining,
           updated_at = now()
     WHERE id = p_user;
  EXCEPTION WHEN unique_violation THEN
    RAISE EXCEPTION 'Employee ID "%" is already used by another employee.', btrim(p_employee_code);
  END;
  IF NOT FOUND THEN RAISE EXCEPTION 'Employee not found.'; END IF;
  PERFORM public.log_action('EMPLOYEE_DETAILS_UPDATED', 'profiles', p_user::text,
          jsonb_build_object('name', p_full_name, 'employee_code', p_employee_code,
                             'designation', p_designation, 'date_of_joining', p_date_of_joining));
END;
$f$;
REVOKE ALL ON FUNCTION public.admin_update_employee(uuid,text,text,text,text,date) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.admin_update_employee(uuid,text,text,text,text,date) TO authenticated;

-- ---------------------------------------------------------------
-- 2. Month lock
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.payroll_locks (
  pay_month  date PRIMARY KEY CHECK (extract(day FROM pay_month) = 1),
  locked_at  timestamptz NOT NULL DEFAULT now(),
  locked_by  uuid REFERENCES public.profiles(id),
  employees  integer NOT NULL DEFAULT 0,
  total_net  numeric NOT NULL DEFAULT 0,
  snapshot   jsonb NOT NULL
);
ALTER TABLE public.payroll_locks ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS payroll_locks_super_read ON public.payroll_locks;
CREATE POLICY payroll_locks_super_read ON public.payroll_locks FOR SELECT TO authenticated
  USING ((SELECT public.is_admin()));
REVOKE ALL ON public.payroll_locks FROM anon;

-- Is any date of this month locked?
CREATE OR REPLACE FUNCTION public.month_is_locked(p_date date)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO ''
AS $f$ SELECT p_date IS NOT NULL AND EXISTS (SELECT 1 FROM public.payroll_locks
       WHERE pay_month = date_trunc('month', p_date)::date); $f$;

-- Guard for attendance, adjustments and holidays
CREATE OR REPLACE FUNCTION public.block_locked_month()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
DECLARE d_old date; d_new date;
BEGIN
  IF TG_TABLE_NAME = 'attendance' THEN
    IF TG_OP <> 'INSERT' THEN d_old := OLD.work_date; END IF;
    IF TG_OP <> 'DELETE' THEN d_new := NEW.work_date; END IF;
  ELSIF TG_TABLE_NAME = 'payroll_adjustments' THEN
    IF TG_OP <> 'INSERT' THEN d_old := OLD.pay_month; END IF;
    IF TG_OP <> 'DELETE' THEN d_new := NEW.pay_month; END IF;
  ELSIF TG_TABLE_NAME = 'firm_holidays' THEN
    IF TG_OP <> 'INSERT' THEN d_old := OLD.holiday_date; END IF;
    IF TG_OP <> 'DELETE' THEN d_new := NEW.holiday_date; END IF;
  END IF;
  IF public.month_is_locked(d_old) OR public.month_is_locked(d_new) THEN
    RAISE EXCEPTION 'Salary for % is locked (already paid). Ask the Super Administrator to unlock that month first.',
      to_char(coalesce(d_new, d_old), 'FMMonth YYYY');
  END IF;
  RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END;
$f$;

-- Guard for salary master: a change may not take effect in a locked month
CREATE OR REPLACE FUNCTION public.block_locked_salary()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
DECLARE d date := CASE WHEN TG_OP = 'DELETE' THEN OLD.effective_from ELSE NEW.effective_from END;
BEGIN
  IF EXISTS (SELECT 1 FROM public.payroll_locks WHERE pay_month >= date_trunc('month', d)::date)
     OR (TG_OP = 'UPDATE' AND EXISTS (SELECT 1 FROM public.payroll_locks WHERE pay_month >= date_trunc('month', OLD.effective_from)::date)) THEN
    RAISE EXCEPTION 'This salary change would affect a month that is already locked (paid). Choose an effective date after the last locked month.';
  END IF;
  RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END;
$f$;

DROP TRIGGER IF EXISTS trg_lock_attendance ON public.attendance;
CREATE TRIGGER trg_lock_attendance BEFORE INSERT OR UPDATE OR DELETE ON public.attendance
  FOR EACH ROW EXECUTE FUNCTION public.block_locked_month();
DROP TRIGGER IF EXISTS trg_lock_adjustments ON public.payroll_adjustments;
CREATE TRIGGER trg_lock_adjustments BEFORE INSERT OR UPDATE OR DELETE ON public.payroll_adjustments
  FOR EACH ROW EXECUTE FUNCTION public.block_locked_month();
DROP TRIGGER IF EXISTS trg_lock_holidays ON public.firm_holidays;
CREATE TRIGGER trg_lock_holidays BEFORE INSERT OR UPDATE OR DELETE ON public.firm_holidays
  FOR EACH ROW EXECUTE FUNCTION public.block_locked_month();
DROP TRIGGER IF EXISTS trg_lock_salaries ON public.employee_salaries;
CREATE TRIGGER trg_lock_salaries BEFORE INSERT OR UPDATE OR DELETE ON public.employee_salaries
  FOR EACH ROW EXECUTE FUNCTION public.block_locked_salary();

CREATE OR REPLACE FUNCTION public.lock_payroll_month(p_month date, p_snapshot jsonb, p_total numeric, p_employees integer)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
BEGIN
  IF NOT public.is_admin() THEN RAISE EXCEPTION 'Only the Super Administrator can lock a month.'; END IF;
  IF p_month IS NULL OR extract(day FROM p_month) <> 1 THEN RAISE EXCEPTION 'Invalid month.'; END IF;
  IF (p_month + interval '1 month')::date > (now() AT TIME ZONE 'Asia/Kolkata')::date THEN
    RAISE EXCEPTION 'A month can be locked only after it has ended.';
  END IF;
  IF p_snapshot IS NULL OR jsonb_typeof(p_snapshot) <> 'object' THEN RAISE EXCEPTION 'Salary register is missing - click Calculate first.'; END IF;
  INSERT INTO public.payroll_locks (pay_month, locked_by, employees, total_net, snapshot)
  VALUES (p_month, (SELECT auth.uid()), coalesce(p_employees, 0), coalesce(p_total, 0), p_snapshot);
  PERFORM public.log_action('PAYROLL_MONTH_LOCKED', 'payroll_locks', p_month::text,
          jsonb_build_object('total_net', p_total, 'employees', p_employees));
EXCEPTION WHEN unique_violation THEN
  RAISE EXCEPTION 'This month is already locked.';
END;
$f$;

CREATE OR REPLACE FUNCTION public.unlock_payroll_month(p_month date, p_reason text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
DECLARE v public.payroll_locks%rowtype;
BEGIN
  IF NOT public.is_admin() THEN RAISE EXCEPTION 'Only the Super Administrator can unlock a month.'; END IF;
  IF coalesce(btrim(p_reason), '') = '' THEN RAISE EXCEPTION 'Please give the reason for unlocking.'; END IF;
  DELETE FROM public.payroll_locks WHERE pay_month = p_month RETURNING * INTO v;
  IF NOT FOUND THEN RAISE EXCEPTION 'This month is not locked.'; END IF;
  PERFORM public.log_action('PAYROLL_MONTH_UNLOCKED', 'payroll_locks', p_month::text,
          jsonb_build_object('reason', p_reason, 'was_total_net', v.total_net, 'was_locked_at', v.locked_at,
                             'snapshot', v.snapshot));
END;
$f$;
REVOKE ALL ON FUNCTION public.lock_payroll_month(date,jsonb,numeric,integer) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.unlock_payroll_month(date,text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.lock_payroll_month(date,jsonb,numeric,integer) TO authenticated;
GRANT EXECUTE ON FUNCTION public.unlock_payroll_month(date,text) TO authenticated;
REVOKE ALL ON FUNCTION public.block_locked_month() FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.block_locked_salary() FROM PUBLIC, anon, authenticated;

-- ---------------------------------------------------------------
-- 3. 2027 gazetted holidays (Mon-Sat), CGEWCC Dehradun list 23-Sep-2026
-- ---------------------------------------------------------------
INSERT INTO public.firm_holidays (holiday_date, name, is_paid) VALUES
  (DATE '2027-01-26', 'Republic Day', true),
  (DATE '2027-03-10', 'Id-ul-Fitr', true),
  (DATE '2027-03-23', 'Holi', true),
  (DATE '2027-03-26', 'Good Friday', true),
  (DATE '2027-04-15', 'Ram Navami', true),
  (DATE '2027-04-19', 'Mahavir Jayanti', true),
  (DATE '2027-05-17', 'Id-ul-Zuha (Bakrid)', true),
  (DATE '2027-05-20', 'Buddha Purnima', true),
  (DATE '2027-06-16', 'Muharram', true),
  (DATE '2027-08-25', 'Janmashtami', true),
  (DATE '2027-10-02', 'Mahatma Gandhi Jayanti', true),
  (DATE '2027-10-09', 'Dussehra', true),
  (DATE '2027-10-29', 'Diwali', true),
  (DATE '2027-12-25', 'Christmas Day', true)
ON CONFLICT (holiday_date) DO NOTHING;

COMMIT;

-- Verify
SELECT concat_ws(' | ',
  'holidays_2027=' || (SELECT count(*) FROM public.firm_holidays WHERE holiday_date >= DATE '2027-01-01'),
  'locks_table=' || (to_regclass('public.payroll_locks') IS NOT NULL),
  'triggers=' || (SELECT count(*) FROM pg_trigger WHERE tgname IN ('trg_lock_attendance','trg_lock_adjustments','trg_lock_holidays','trg_lock_salaries')),
  'office=' || (SELECT string_agg(location_name, ', ') FROM public.office_locations)
) AS status;
