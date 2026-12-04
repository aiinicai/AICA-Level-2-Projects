-- =====================================================================
-- ABV & Co. Attendance System
-- Rollback for Migration 007.
-- Removes the month-lock guards and the new functions. Kept on purpose:
-- payroll_locks table (with any snapshots), 2027 holidays, tidied names.
-- =====================================================================
BEGIN;
DROP TRIGGER IF EXISTS trg_lock_attendance  ON public.attendance;
DROP TRIGGER IF EXISTS trg_lock_adjustments ON public.payroll_adjustments;
DROP TRIGGER IF EXISTS trg_lock_holidays    ON public.firm_holidays;
DROP TRIGGER IF EXISTS trg_lock_salaries    ON public.employee_salaries;
DROP FUNCTION IF EXISTS public.block_locked_month();
DROP FUNCTION IF EXISTS public.block_locked_salary();
DROP FUNCTION IF EXISTS public.lock_payroll_month(date,jsonb,numeric,integer);
DROP FUNCTION IF EXISTS public.unlock_payroll_month(date,text);
DROP FUNCTION IF EXISTS public.month_is_locked(date);
DROP FUNCTION IF EXISTS public.admin_update_employee(uuid,text,text,text,text,date);
DROP POLICY IF EXISTS payroll_locks_super_read ON public.payroll_locks;
COMMIT;

-- OPTIONAL: remove the 2027 holidays
-- DELETE FROM public.firm_holidays WHERE holiday_date BETWEEN DATE '2027-01-01' AND DATE '2027-12-31';
