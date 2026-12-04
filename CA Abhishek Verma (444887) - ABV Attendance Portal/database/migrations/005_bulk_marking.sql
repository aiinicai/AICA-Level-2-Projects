-- =====================================================================
-- ABV & Co. Attendance System
-- Migration 005: Admin bulk marking (Leave / Official duty / Holiday)
-- Prepared: 29-Nov-2026      Requires: Migration 004 applied
--
-- WHAT IT ADDS
--   * New attendance status 'official_duty' (staff working at another
--     location by the firm's decision - PAID, counts as present).
--   * admin_bulk_mark(): admin marks a date range for all employees they
--     manage (optionally one project or chosen people) as
--       leave | official_duty | holiday
--     WORKING DAYS ONLY (Monday-Saturday; Sundays are skipped).
--     Never overwrites a day on which the employee already checked in.
--     Days before an employee's date of joining are skipped.
--   * admin_bulk_unmark(): undo bulk marks in a date range (only rows
--     created by bulk marking with no check-in).
--   * Check-in on an 'official_duty' or 'holiday' day is still allowed
--     (the day keeps its marking, no late / early minutes). Check-in on a
--     bulk 'leave' day is blocked, same as approved leave.
--
-- RUN: after all employees have checked out.  ROLLBACK: 005_rollback.sql
-- =====================================================================

BEGIN;

ALTER TABLE public.attendance DROP CONSTRAINT IF EXISTS attendance_status_check;
ALTER TABLE public.attendance ADD CONSTRAINT attendance_status_check CHECK (
  status = ANY (ARRAY['present','leave','absent','regularised','holiday','half_day','official_duty']));

ALTER TABLE public.attendance
  ADD COLUMN IF NOT EXISTS admin_note text,
  ADD COLUMN IF NOT EXISTS marked_by  uuid REFERENCES public.profiles(id);

-- ---------------------------------------------------------------
-- Bulk mark
-- ---------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.admin_bulk_mark(
  p_from date, p_to date, p_status text, p_note text,
  p_project uuid DEFAULT NULL, p_employees uuid[] DEFAULT NULL)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
DECLARE
  v_uid uuid := (SELECT auth.uid());
  v_people integer; v_days integer; v_marked integer; v_skipped integer;
BEGIN
  IF NOT (public.is_admin() OR public.is_project_admin()) THEN RAISE EXCEPTION 'Administrators only.'; END IF;
  IF p_status NOT IN ('leave','official_duty','holiday') THEN RAISE EXCEPTION 'Choose Leave, Official duty or Holiday.'; END IF;
  IF p_from IS NULL OR p_to IS NULL OR p_to < p_from THEN RAISE EXCEPTION 'Choose a valid date range.'; END IF;
  IF p_to - p_from > 62 THEN RAISE EXCEPTION 'Please mark at most 2 months at a time.'; END IF;
  IF coalesce(btrim(p_note),'') = '' THEN RAISE EXCEPTION 'Please enter a reason / note.'; END IF;

  CREATE TEMP TABLE IF NOT EXISTS _bulk_targets (employee_id uuid, work_date date, project_id uuid) ON COMMIT DROP;
  TRUNCATE _bulk_targets;

  INSERT INTO _bulk_targets
  SELECT p.id, d::date, p.project_id
  FROM public.profiles p
  CROSS JOIN generate_series(p_from, p_to, interval '1 day') d
  WHERE p.approval_status = 'approved'
    AND p.role <> 'admin'
    AND public.manages_employee(p.id)
    AND (p_project IS NULL OR p.project_id = p_project)
    AND (p_employees IS NULL OR p.id = ANY (p_employees))
    AND extract(isodow FROM d) <> 7                                 -- working days only
    AND (p.date_of_joining IS NULL OR d::date >= p.date_of_joining);

  SELECT count(DISTINCT employee_id), count(DISTINCT work_date) INTO v_people, v_days FROM _bulk_targets;
  IF v_people = 0 THEN RAISE EXCEPTION 'No employees or working days matched your selection.'; END IF;

  SELECT count(*) INTO v_skipped FROM _bulk_targets t
   JOIN public.attendance a ON a.employee_id = t.employee_id AND a.work_date = t.work_date
  WHERE a.check_in_at IS NOT NULL;

  INSERT INTO public.attendance (employee_id, work_date, project_id, status, gross_minutes,
                                 break_deduction_minutes, net_work_minutes, admin_note, marked_by)
  SELECT t.employee_id, t.work_date, t.project_id, p_status, 0, 0, 0, left(btrim(p_note), 300), v_uid
  FROM _bulk_targets t
  ON CONFLICT (employee_id, work_date) DO UPDATE
    SET status = EXCLUDED.status, admin_note = EXCLUDED.admin_note,
        marked_by = EXCLUDED.marked_by, updated_at = now()
    WHERE public.attendance.check_in_at IS NULL;
  GET DIAGNOSTICS v_marked = ROW_COUNT;

  PERFORM public.log_action('BULK_MARK_' || upper(p_status), 'attendance', p_from::text || '..' || p_to::text,
          jsonb_build_object('note', p_note, 'project', p_project, 'employees', p_employees,
                             'people', v_people, 'days', v_days, 'marked', v_marked, 'skipped_checked_in', v_skipped));
  RETURN jsonb_build_object('people', v_people, 'working_days', v_days, 'marked', v_marked, 'skipped_checked_in', v_skipped);
END;
$f$;

-- ---------------------------------------------------------------
-- Undo bulk marks (only rows created by bulk marking, never check-ins)
-- ---------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.admin_bulk_unmark(
  p_from date, p_to date, p_project uuid DEFAULT NULL, p_employees uuid[] DEFAULT NULL)
RETURNS integer LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
DECLARE v_n integer;
BEGIN
  IF NOT (public.is_admin() OR public.is_project_admin()) THEN RAISE EXCEPTION 'Administrators only.'; END IF;
  IF p_from IS NULL OR p_to IS NULL OR p_to < p_from OR p_to - p_from > 62 THEN RAISE EXCEPTION 'Choose a valid date range (max 2 months).'; END IF;
  DELETE FROM public.attendance a
   USING public.profiles p
   WHERE p.id = a.employee_id
     AND a.work_date BETWEEN p_from AND p_to
     AND a.check_in_at IS NULL
     AND a.marked_by IS NOT NULL
     AND public.manages_employee(a.employee_id)
     AND (p_project IS NULL OR p.project_id = p_project)
     AND (p_employees IS NULL OR a.employee_id = ANY (p_employees));
  GET DIAGNOSTICS v_n = ROW_COUNT;
  PERFORM public.log_action('BULK_UNMARK', 'attendance', p_from::text || '..' || p_to::text,
          jsonb_build_object('project', p_project, 'employees', p_employees, 'removed', v_n));
  RETURN v_n;
END;
$f$;

REVOKE ALL ON FUNCTION public.admin_bulk_mark(date,date,text,text,uuid,uuid[]) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.admin_bulk_unmark(date,date,uuid,uuid[]) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.admin_bulk_mark(date,date,text,text,uuid,uuid[]) TO authenticated;
GRANT EXECUTE ON FUNCTION public.admin_bulk_unmark(date,date,uuid,uuid[]) TO authenticated;

-- ---------------------------------------------------------------
-- Check-in / check-out aware of pre-marked days
-- ---------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.mark_attendance(
  p_action text, p_latitude double precision, p_longitude double precision,
  p_accuracy double precision DEFAULT NULL, p_remarks text DEFAULT NULL)
RETURNS public.attendance LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $function$
DECLARE
  v_uid uuid := auth.uid();
  v_profile public.profiles%rowtype;
  v_office public.office_locations%rowtype;
  v_distance double precision;
  v_outside boolean;
  v_remarks text := nullif(btrim(left(coalesce(p_remarks,''),500)),'');
  v_now timestamptz := now();
  v_date date := (now() AT TIME ZONE 'Asia/Kolkata')::date;
  v_record public.attendance%rowtype;
  v_gross integer;
  v_net integer;
  v_overtime boolean := false;
  v_half boolean;
  v_status text;
  v_late integer;
  v_early integer;
BEGIN
  IF v_uid IS NULL THEN RAISE EXCEPTION 'Please log in first.'; END IF;
  IF p_action NOT IN ('check_in','check_out') THEN RAISE EXCEPTION 'Invalid attendance action.'; END IF;
  IF p_latitude IS NULL OR p_longitude IS NULL OR p_latitude NOT BETWEEN -90 AND 90
     OR p_longitude NOT BETWEEN -180 AND 180 THEN
    RAISE EXCEPTION 'Valid device location is required.';
  END IF;
  SELECT * INTO v_profile FROM public.profiles WHERE id = v_uid;
  IF NOT FOUND OR v_profile.approval_status IS DISTINCT FROM 'approved' THEN
    RAISE EXCEPTION 'Your employee account is not approved.';
  END IF;

  IF v_profile.project_id IS NOT NULL THEN
    SELECT * INTO v_office FROM public.office_locations WHERE id = v_profile.project_id;
    IF NOT FOUND OR NOT v_office.is_active THEN
      RAISE EXCEPTION 'Your project location is not active. Please contact your administrator.';
    END IF;
  ELSE
    SELECT * INTO v_office FROM public.office_locations
     WHERE is_active ORDER BY is_default DESC, created_at LIMIT 1;
    IF NOT FOUND THEN RAISE EXCEPTION 'No active attendance location is configured.'; END IF;
  END IF;

  v_distance := public.distance_metres(v_office.latitude, v_office.longitude, p_latitude, p_longitude);
  v_outside := v_distance > v_office.radius_metres;

  IF p_action = 'check_in' THEN
    IF EXISTS (SELECT 1 FROM public.regularisation_requests r
               WHERE r.employee_id = v_uid AND r.attendance_date = v_date
                 AND r.request_type = 'full_day_leave' AND r.status = 'approved')
       OR EXISTS (SELECT 1 FROM public.attendance a
               WHERE a.employee_id = v_uid AND a.work_date = v_date
                 AND a.status = 'leave' AND a.check_in_at IS NULL) THEN
      RAISE EXCEPTION 'You are on approved full-day leave today, so check-in is not allowed. Contact the administrator if your leave has been cancelled.';
    END IF;
    IF extract(isodow FROM v_date) = 7 THEN
      IF NOT EXISTS (SELECT 1 FROM public.regularisation_requests r
                     WHERE r.employee_id = v_uid AND r.attendance_date = v_date
                       AND r.request_type = 'sunday_overtime' AND r.status = 'approved') THEN
        RAISE EXCEPTION 'Sunday is a weekly off. To work today, submit a "Sunday Work (Overtime)" request and get administrator approval first.';
      END IF;
      v_overtime := true;
    END IF;

    INSERT INTO public.attendance (employee_id, work_date, project_id, check_in_at, check_in_latitude,
      check_in_longitude, check_in_distance_metres, check_in_accuracy_metres,
      check_in_outside_geofence, outside_remarks, is_overtime, late_minutes)
    VALUES (v_uid, v_date, v_office.id, v_now, p_latitude, p_longitude, v_distance, p_accuracy, v_outside,
      CASE WHEN v_outside AND v_remarks IS NOT NULL THEN 'Check-in: ' || v_remarks END,
      v_overtime,
      CASE WHEN v_overtime THEN 0 ELSE
        GREATEST(0, FLOOR(EXTRACT(EPOCH FROM ((v_now AT TIME ZONE 'Asia/Kolkata')::time - TIME '10:00'))/60)::integer) END)
    ON CONFLICT (employee_id, work_date) DO UPDATE SET
      check_in_at = EXCLUDED.check_in_at, check_in_latitude = EXCLUDED.check_in_latitude,
      check_in_longitude = EXCLUDED.check_in_longitude, check_in_distance_metres = EXCLUDED.check_in_distance_metres,
      check_in_accuracy_metres = EXCLUDED.check_in_accuracy_metres,
      check_in_outside_geofence = EXCLUDED.check_in_outside_geofence,
      outside_remarks = EXCLUDED.outside_remarks,
      break_deduction_minutes = 30,
      late_minutes = 0,                 -- pre-marked holiday / official duty: no late minutes
      updated_at = now()
      WHERE public.attendance.check_in_at IS NULL
        AND public.attendance.status IN ('holiday','official_duty')
    RETURNING * INTO v_record;
    IF NOT FOUND THEN RAISE EXCEPTION 'Check-in has already been recorded for today.'; END IF;

  ELSE
    SELECT * INTO v_record FROM public.attendance
      WHERE employee_id = v_uid AND work_date = v_date FOR UPDATE;
    IF NOT FOUND OR v_record.check_in_at IS NULL THEN RAISE EXCEPTION 'Please check in before checking out.'; END IF;
    IF v_record.check_out_at IS NOT NULL THEN RAISE EXCEPTION 'Check-out has already been recorded for today.'; END IF;

    -- Check-out is measured against the same project as the check-in
    IF v_record.project_id IS NOT NULL AND v_record.project_id <> v_office.id THEN
      SELECT * INTO v_office FROM public.office_locations WHERE id = v_record.project_id;
      v_distance := public.distance_metres(v_office.latitude, v_office.longitude, p_latitude, p_longitude);
      v_outside := v_distance > v_office.radius_metres;
    END IF;

    v_gross := GREATEST(0, FLOOR(EXTRACT(EPOCH FROM (v_now - v_record.check_in_at))/60)::integer);
    v_net   := GREATEST(0, v_gross - 30);
    v_half  := EXISTS (SELECT 1 FROM public.regularisation_requests r
                       WHERE r.employee_id = v_uid AND r.attendance_date = v_date
                         AND r.request_type = 'half_day_leave' AND r.status = 'approved');
    v_status := CASE WHEN v_half THEN (CASE WHEN v_net >= 240 THEN 'half_day' ELSE 'leave' END)
                     ELSE v_record.status END;
    v_late  := CASE WHEN v_half OR v_record.is_overtime OR v_record.status IN ('holiday','official_duty') THEN 0 ELSE v_record.late_minutes END;
    v_early := CASE WHEN v_half OR v_record.is_overtime OR v_record.status IN ('holiday','official_duty') THEN 0 ELSE
                 GREATEST(0, FLOOR(EXTRACT(EPOCH FROM (TIME '17:00' - (v_now AT TIME ZONE 'Asia/Kolkata')::time))/60)::integer) END;

    UPDATE public.attendance SET
      check_out_at = v_now, check_out_latitude = p_latitude, check_out_longitude = p_longitude,
      check_out_distance_metres = v_distance, check_out_accuracy_metres = p_accuracy,
      check_out_outside_geofence = v_outside,
      outside_remarks = CASE WHEN v_outside AND v_remarks IS NOT NULL
        THEN concat_ws(' | ', outside_remarks, 'Check-out: ' || v_remarks) ELSE outside_remarks END,
      gross_minutes = v_gross, net_work_minutes = v_net,
      late_minutes = v_late, early_departure_minutes = v_early,
      status = v_status, updated_at = now()
    WHERE id = v_record.id RETURNING * INTO v_record;
  END IF;

  RETURN v_record;
END;
$function$;

REVOKE ALL ON FUNCTION public.mark_attendance(text, double precision, double precision, double precision, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.mark_attendance(text, double precision, double precision, double precision, text) TO authenticated;

COMMIT;

-- Verify
SELECT proname FROM pg_proc
WHERE pronamespace = 'public'::regnamespace AND proname IN ('admin_bulk_mark','admin_bulk_unmark','mark_attendance')
ORDER BY proname;
