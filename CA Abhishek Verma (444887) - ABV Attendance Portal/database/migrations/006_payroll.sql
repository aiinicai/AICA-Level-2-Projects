-- =====================================================================
-- ABV & Co. Attendance System
-- Migration 006: Payroll (salary master, pay rules, adjustments, holidays)
-- Prepared: 29-Nov-2026      Requires: Migrations 004 and 005 applied
--
-- PRIVACY: salary tables are readable and writable ONLY by the Super
-- Administrator (role 'admin'). Project Admins and employees cannot see
-- them. Holidays are readable by every approved user (not sensitive).
--
-- SEED DATA (as confirmed by the Super Administrator on 29-Nov-2026):
--   Salaries effective 01-Dec-2026, pay rules, Christmas 25-Dec-2026.
--
-- RUN: after all employees have checked out.  ROLLBACK: 006_rollback.sql
-- =====================================================================

BEGIN;

-- ---------------------------------------------------------------
-- 1. Pay rules (single row, id = 1)
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.payroll_settings (
  id                   integer PRIMARY KEY DEFAULT 1 CHECK (id = 1),
  per_day_basis        text    NOT NULL DEFAULT '26' CHECK (per_day_basis IN ('26','30','actual')),
  paid_leave_per_month numeric NOT NULL DEFAULT 0   CHECK (paid_leave_per_month BETWEEN 0 AND 10),
  late_treatment       text    NOT NULL DEFAULT 'report_only' CHECK (late_treatment IN ('report_only','every_n','per_minute')),
  late_every_n         integer NOT NULL DEFAULT 3   CHECK (late_every_n BETWEEN 1 AND 31),
  grace_minutes        integer NOT NULL DEFAULT 0   CHECK (grace_minutes BETWEEN 0 AND 120),
  sunday_ot_multiplier numeric NOT NULL DEFAULT 1.5 CHECK (sunday_ot_multiplier BETWEEN 0 AND 5),
  absent_multiplier    numeric NOT NULL DEFAULT 1   CHECK (absent_multiplier BETWEEN 0 AND 5),
  pf_rate              numeric CHECK (pf_rate  IS NULL OR pf_rate  BETWEEN 0 AND 1),
  esi_rate             numeric CHECK (esi_rate IS NULL OR esi_rate BETWEEN 0 AND 1),
  pay_day_of_next_month integer NOT NULL DEFAULT 7 CHECK (pay_day_of_next_month BETWEEN 1 AND 28),
  updated_at           timestamptz NOT NULL DEFAULT now(),
  updated_by           uuid REFERENCES public.profiles(id)
);

-- ---------------------------------------------------------------
-- 2. Salary master (a new row for each revision; the row with the latest
--    effective_from on or before the month start applies)
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.employee_salaries (
  employee_id    uuid    NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  effective_from date    NOT NULL,
  monthly_gross  numeric NOT NULL CHECK (monthly_gross >= 0),
  basic          numeric CHECK (basic IS NULL OR basic >= 0),
  allowances     numeric NOT NULL DEFAULT 0 CHECK (allowances >= 0),
  pf_applicable  boolean NOT NULL DEFAULT false,
  esi_applicable boolean NOT NULL DEFAULT false,
  tds_monthly    numeric NOT NULL DEFAULT 0 CHECK (tds_monthly >= 0),
  payment_mode   text,
  remarks        text,
  updated_at     timestamptz NOT NULL DEFAULT now(),
  updated_by     uuid REFERENCES public.profiles(id),
  PRIMARY KEY (employee_id, effective_from)
);

-- ---------------------------------------------------------------
-- 3. Monthly adjustments (advance recovery, other deductions / additions)
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.payroll_adjustments (
  employee_id      uuid    NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  pay_month        date    NOT NULL CHECK (extract(day FROM pay_month) = 1),
  advance_recovery numeric NOT NULL DEFAULT 0 CHECK (advance_recovery >= 0),
  other_deductions numeric NOT NULL DEFAULT 0 CHECK (other_deductions >= 0),
  other_additions  numeric NOT NULL DEFAULT 0 CHECK (other_additions  >= 0),
  note             text,
  updated_at       timestamptz NOT NULL DEFAULT now(),
  updated_by       uuid REFERENCES public.profiles(id),
  PRIMARY KEY (employee_id, pay_month)
);

-- ---------------------------------------------------------------
-- 4. Firm holidays (paid, not working days)
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.firm_holidays (
  holiday_date date PRIMARY KEY,
  name         text NOT NULL,
  is_paid      boolean NOT NULL DEFAULT true,
  created_at   timestamptz NOT NULL DEFAULT now(),
  created_by   uuid REFERENCES public.profiles(id)
);

-- ---------------------------------------------------------------
-- 5. Row-level security
-- ---------------------------------------------------------------
ALTER TABLE public.payroll_settings    ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.employee_salaries   ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.payroll_adjustments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.firm_holidays       ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS payroll_settings_super ON public.payroll_settings;
CREATE POLICY payroll_settings_super ON public.payroll_settings FOR ALL TO authenticated
  USING ((SELECT public.is_admin())) WITH CHECK ((SELECT public.is_admin()));

DROP POLICY IF EXISTS employee_salaries_super ON public.employee_salaries;
CREATE POLICY employee_salaries_super ON public.employee_salaries FOR ALL TO authenticated
  USING ((SELECT public.is_admin())) WITH CHECK ((SELECT public.is_admin()));

DROP POLICY IF EXISTS payroll_adjustments_super ON public.payroll_adjustments;
CREATE POLICY payroll_adjustments_super ON public.payroll_adjustments FOR ALL TO authenticated
  USING ((SELECT public.is_admin())) WITH CHECK ((SELECT public.is_admin()));

DROP POLICY IF EXISTS firm_holidays_read ON public.firm_holidays;
CREATE POLICY firm_holidays_read ON public.firm_holidays FOR SELECT TO authenticated
  USING ((SELECT public.is_approved_employee()));
DROP POLICY IF EXISTS firm_holidays_super ON public.firm_holidays;
CREATE POLICY firm_holidays_super ON public.firm_holidays FOR ALL TO authenticated
  USING ((SELECT public.is_admin())) WITH CHECK ((SELECT public.is_admin()));

REVOKE ALL ON public.payroll_settings, public.employee_salaries, public.payroll_adjustments, public.firm_holidays FROM anon;

-- ---------------------------------------------------------------
-- 6. Seed: confirmed pay rules, salaries (effective 01-Dec-2026), holiday
-- ---------------------------------------------------------------
INSERT INTO public.payroll_settings (id, per_day_basis, paid_leave_per_month, late_treatment, late_every_n,
                                     grace_minutes, sunday_ot_multiplier, absent_multiplier, pf_rate, esi_rate,
                                     pay_day_of_next_month)
VALUES (1, '26', 0, 'report_only', 3, 0, 1.5, 1, NULL, NULL, 7)
ON CONFLICT (id) DO NOTHING;

-- Monthly salaries are entered per employee in the portal (Salary tab),
-- or here, for example:
-- INSERT INTO public.employee_salaries (employee_id, effective_from, monthly_gross, basic, allowances,
--   pf_applicable, esi_applicable, tds_monthly, payment_mode)
-- SELECT id, DATE '2026-12-01', 15000, 15000, 0, false, false, 0, 'Bank transfer'
-- FROM public.profiles WHERE full_name = 'Employee Name';

INSERT INTO public.firm_holidays (holiday_date, name, is_paid)
VALUES (DATE '2026-12-25', 'Christmas Day', true)
ON CONFLICT (holiday_date) DO NOTHING;

COMMIT;

-- ---------------------------------------------------------------
-- Verify: every staff member should appear with a salary
-- ---------------------------------------------------------------
SELECT p.full_name, s.monthly_gross, s.effective_from
FROM public.profiles p
LEFT JOIN public.employee_salaries s ON s.employee_id = p.id
WHERE p.approval_status = 'approved' AND p.role <> 'admin'
ORDER BY p.full_name;
