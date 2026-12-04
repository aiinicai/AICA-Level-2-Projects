-- Migration 009 — table permissions fix
-- This Supabase project does not grant table access to signed-in users automatically.
-- Row-level security (RLS) policies were already in place; these grants only let them work.
GRANT SELECT ON public.appointment_letters TO authenticated;
GRANT SELECT, INSERT, UPDATE ON public.payroll_settings TO authenticated;
GRANT SELECT, INSERT, UPDATE ON public.employee_salaries TO authenticated;
GRANT SELECT, INSERT, UPDATE ON public.payroll_adjustments TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.firm_holidays TO authenticated;
GRANT SELECT ON public.payroll_locks TO authenticated;
GRANT SELECT ON public.project_admins, public.project_contacts TO authenticated;
REVOKE TRUNCATE, REFERENCES, TRIGGER ON public.appointment_letters, public.payroll_settings, public.employee_salaries,
  public.payroll_adjustments, public.firm_holidays, public.payroll_locks FROM authenticated;
