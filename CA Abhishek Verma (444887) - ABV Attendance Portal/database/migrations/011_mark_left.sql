-- =====================================================================
-- Migration 011 — Former employees ("Mark as left")
--  * profiles.date_of_leaving, profiles.leaving_reason
--  * admin_mark_left(user, leaving date, reason): Super Administrator only.
--    Sets approval_status = 'inactive' (blocks sign-in, hides from lists) and
--    records the leaving date. All attendance, payslips and letters are kept.
--  * admin_undo_left(user): restores the employee (approved, no leaving date).
--  * Only the Super Administrator (or these functions) can change the two
--    new columns.
-- Additive and reversible (011_rollback.sql).
-- =====================================================================
BEGIN;

ALTER TABLE public.profiles ADD COLUMN IF NOT EXISTS date_of_leaving date;
ALTER TABLE public.profiles ADD COLUMN IF NOT EXISTS leaving_reason text;

CREATE OR REPLACE FUNCTION public.guard_leaving_fields()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
BEGIN
  IF (NEW.date_of_leaving IS DISTINCT FROM OLD.date_of_leaving OR NEW.leaving_reason IS DISTINCT FROM OLD.leaving_reason)
     AND (SELECT auth.uid()) IS NOT NULL AND NOT public.is_admin() THEN
    RAISE EXCEPTION 'Only the Super Administrator can change the leaving date.';
  END IF;
  RETURN NEW;
END;
$f$;
DROP TRIGGER IF EXISTS trg_guard_leaving_fields ON public.profiles;
CREATE TRIGGER trg_guard_leaving_fields BEFORE UPDATE ON public.profiles
  FOR EACH ROW EXECUTE FUNCTION public.guard_leaving_fields();
REVOKE ALL ON FUNCTION public.guard_leaving_fields() FROM PUBLIC, anon, authenticated;

CREATE OR REPLACE FUNCTION public.admin_mark_left(p_user uuid, p_leaving date, p_reason text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
DECLARE v public.profiles%rowtype;
BEGIN
  IF NOT public.is_admin() THEN RAISE EXCEPTION 'Only the Super Administrator can mark an employee as left.'; END IF;
  IF p_user = (SELECT auth.uid()) THEN RAISE EXCEPTION 'You cannot mark yourself as left.'; END IF;
  SELECT * INTO v FROM public.profiles WHERE id = p_user;
  IF NOT FOUND THEN RAISE EXCEPTION 'Employee not found.'; END IF;
  IF v.role = 'admin' THEN RAISE EXCEPTION 'The Super Administrator cannot be marked as left.'; END IF;
  IF p_leaving IS NULL THEN RAISE EXCEPTION 'Please enter the last working day.'; END IF;
  IF p_leaving > (now() AT TIME ZONE 'Asia/Kolkata')::date THEN
    RAISE EXCEPTION 'The last working day cannot be in the future. Mark the employee as left on or after that day.';
  END IF;
  IF v.date_of_joining IS NOT NULL AND p_leaving < v.date_of_joining THEN
    RAISE EXCEPTION 'The last working day cannot be before the date of joining (%).', to_char(v.date_of_joining, 'DD-Mon-YYYY');
  END IF;
  IF coalesce(btrim(p_reason), '') = '' THEN RAISE EXCEPTION 'Please give the reason (e.g. Resigned).'; END IF;
  UPDATE public.profiles
     SET approval_status = 'inactive', date_of_leaving = p_leaving, leaving_reason = left(btrim(p_reason), 300), updated_at = now()
   WHERE id = p_user;
  PERFORM public.log_action('EMPLOYEE_MARKED_LEFT', 'profiles', p_user::text,
          jsonb_build_object('last_working_day', p_leaving, 'reason', p_reason, 'previous_status', v.approval_status));
END;
$f$;

CREATE OR REPLACE FUNCTION public.admin_undo_left(p_user uuid)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
DECLARE v public.profiles%rowtype;
BEGIN
  IF NOT public.is_admin() THEN RAISE EXCEPTION 'Only the Super Administrator can restore a former employee.'; END IF;
  SELECT * INTO v FROM public.profiles WHERE id = p_user;
  IF NOT FOUND OR v.date_of_leaving IS NULL THEN RAISE EXCEPTION 'This person is not marked as left.'; END IF;
  UPDATE public.profiles SET approval_status = 'approved', date_of_leaving = NULL, leaving_reason = NULL, updated_at = now() WHERE id = p_user;
  PERFORM public.log_action('EMPLOYEE_RESTORED', 'profiles', p_user::text,
          jsonb_build_object('was_last_working_day', v.date_of_leaving, 'was_reason', v.leaving_reason));
END;
$f$;

REVOKE ALL ON FUNCTION public.admin_mark_left(uuid,date,text) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.admin_undo_left(uuid) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.admin_mark_left(uuid,date,text) TO authenticated;
GRANT EXECUTE ON FUNCTION public.admin_undo_left(uuid) TO authenticated;

COMMIT;

SELECT concat_ws(' | ',
  'columns=' || (SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name='profiles' AND column_name IN ('date_of_leaving','leaving_reason')),
  'functions=' || (SELECT count(*) FROM pg_proc WHERE pronamespace='public'::regnamespace AND proname IN ('admin_mark_left','admin_undo_left','guard_leaving_fields')),
  'can_run=' || has_function_privilege('authenticated', 'public.admin_mark_left(uuid,date,text)', 'EXECUTE')
) AS status;
