-- =====================================================================
-- ABV & Co. Attendance System
-- Rollback for Migration 006 - removes access to payroll tables.
-- The tables and their data are KEPT (no data loss); only the access
-- policies are removed, so nobody can read them through the portal.
-- To delete the payroll data completely, run the optional block.
-- =====================================================================
BEGIN;
DROP POLICY IF EXISTS payroll_settings_super    ON public.payroll_settings;
DROP POLICY IF EXISTS employee_salaries_super   ON public.employee_salaries;
DROP POLICY IF EXISTS payroll_adjustments_super ON public.payroll_adjustments;
DROP POLICY IF EXISTS firm_holidays_read        ON public.firm_holidays;
DROP POLICY IF EXISTS firm_holidays_super       ON public.firm_holidays;
COMMIT;

-- OPTIONAL - permanently delete all payroll data (cannot be undone):
-- DROP TABLE IF EXISTS public.payroll_adjustments, public.employee_salaries,
--                      public.payroll_settings, public.firm_holidays;
