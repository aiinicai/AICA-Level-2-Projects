-- =====================================================================
-- Migration 008 — Appointment letters + employee payslip access
-- ABV & Co. Employee Attendance Portal (portal v5)
-- Additive and reversible (see 008_rollback.sql). Safe to run twice.
--  * appointment_letters: each letter is stored exactly as issued.
--    Super Administrator issues / withdraws; the employee reads own.
--  * my_payslips(): an employee sees ONLY their own row from months
--    that are locked (salary paid). Nothing provisional is exposed.
-- =====================================================================
BEGIN;

CREATE TABLE IF NOT EXISTS public.appointment_letters (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  employee_id  uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  ref_no       text NOT NULL UNIQUE,
  letter_date  date NOT NULL,
  details      jsonb NOT NULL,
  letter_html  text NOT NULL,
  issued_by    uuid REFERENCES public.profiles(id),
  issued_at    timestamptz NOT NULL DEFAULT now(),
  withdrawn    boolean NOT NULL DEFAULT false,
  withdrawn_at timestamptz,
  withdraw_reason text
);
CREATE INDEX IF NOT EXISTS appointment_letters_emp_idx ON public.appointment_letters(employee_id);
ALTER TABLE public.appointment_letters ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS appointment_letters_read ON public.appointment_letters;
CREATE POLICY appointment_letters_read ON public.appointment_letters FOR SELECT TO authenticated
  USING ((SELECT public.is_admin()) OR (employee_id = (SELECT auth.uid()) AND NOT withdrawn));
REVOKE ALL ON public.appointment_letters FROM anon;
REVOKE INSERT, UPDATE, DELETE ON public.appointment_letters FROM authenticated;

CREATE OR REPLACE FUNCTION public.issue_appointment_letter(
  p_employee uuid, p_ref text, p_letter_date date, p_details jsonb, p_html text)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
DECLARE v_id uuid;
BEGIN
  IF NOT public.is_admin() THEN RAISE EXCEPTION 'Only the Super Administrator can issue appointment letters.'; END IF;
  IF coalesce(btrim(p_ref), '') = '' OR p_letter_date IS NULL OR coalesce(p_html, '') = '' THEN
    RAISE EXCEPTION 'Reference number, letter date and letter text are required.';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM public.profiles WHERE id = p_employee) THEN RAISE EXCEPTION 'Employee not found.'; END IF;
  BEGIN
    INSERT INTO public.appointment_letters (employee_id, ref_no, letter_date, details, letter_html, issued_by)
    VALUES (p_employee, btrim(p_ref), p_letter_date, coalesce(p_details, '{}'::jsonb), p_html, (SELECT auth.uid()))
    RETURNING id INTO v_id;
  EXCEPTION WHEN unique_violation THEN
    RAISE EXCEPTION 'Reference number "%" is already used. Change it and issue again.', btrim(p_ref);
  END;
  PERFORM public.log_action('APPOINTMENT_LETTER_ISSUED', 'appointment_letters', v_id::text,
          jsonb_build_object('employee', p_employee, 'ref_no', p_ref, 'letter_date', p_letter_date));
  RETURN v_id;
END;
$f$;

CREATE OR REPLACE FUNCTION public.withdraw_appointment_letter(p_id uuid, p_reason text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
BEGIN
  IF NOT public.is_admin() THEN RAISE EXCEPTION 'Only the Super Administrator can withdraw a letter.'; END IF;
  IF coalesce(btrim(p_reason), '') = '' THEN RAISE EXCEPTION 'Please give the reason for withdrawing.'; END IF;
  UPDATE public.appointment_letters SET withdrawn = true, withdrawn_at = now(), withdraw_reason = btrim(p_reason)
   WHERE id = p_id AND NOT withdrawn;
  IF NOT FOUND THEN RAISE EXCEPTION 'Letter not found or already withdrawn.'; END IF;
  PERFORM public.log_action('APPOINTMENT_LETTER_WITHDRAWN', 'appointment_letters', p_id::text, jsonb_build_object('reason', p_reason));
END;
$f$;

CREATE OR REPLACE FUNCTION public.my_payslips()
RETURNS TABLE (pay_month date, locked_at timestamptz, slip jsonb, settings jsonb, month_working_days integer)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO ''
AS $f$
  SELECT l.pay_month, l.locked_at, r.value, l.snapshot->'result'->'settings',
         (l.snapshot->'result'->>'monthWorkingDays')::integer
    FROM public.payroll_locks l
    CROSS JOIN LATERAL jsonb_array_elements(coalesce(l.snapshot->'result'->'rows', '[]'::jsonb)) AS r(value)
   WHERE r.value->'employee'->>'id' = (SELECT auth.uid())::text
     AND EXISTS (SELECT 1 FROM public.profiles p WHERE p.id = (SELECT auth.uid()) AND p.approval_status = 'approved')
   ORDER BY l.pay_month DESC;
$f$;

REVOKE ALL ON FUNCTION public.issue_appointment_letter(uuid,text,date,jsonb,text) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.withdraw_appointment_letter(uuid,text) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.my_payslips() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.issue_appointment_letter(uuid,text,date,jsonb,text) TO authenticated;
GRANT EXECUTE ON FUNCTION public.withdraw_appointment_letter(uuid,text) TO authenticated;
GRANT EXECUTE ON FUNCTION public.my_payslips() TO authenticated;

COMMIT;

SELECT concat_ws(' | ',
  'letters_table=' || (to_regclass('public.appointment_letters') IS NOT NULL),
  'functions=' || (SELECT count(*) FROM pg_proc WHERE pronamespace = 'public'::regnamespace
                    AND proname IN ('issue_appointment_letter','withdraw_appointment_letter','my_payslips')),
  'rls=' || (SELECT relrowsecurity FROM pg_class WHERE oid = 'public.appointment_letters'::regclass)
) AS status;
