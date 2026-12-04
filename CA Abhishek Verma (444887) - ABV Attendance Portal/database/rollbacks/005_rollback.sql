-- =====================================================================
-- ABV & Co. Attendance System
-- Rollback for Migration 005 - restores Migration 004 behaviour.
-- Kept on purpose (no data loss): the 'official_duty' status value,
-- admin_note / marked_by columns and any rows already bulk-marked.
-- =====================================================================
BEGIN;
DROP FUNCTION IF EXISTS public.admin_bulk_mark(date,date,text,text,uuid,uuid[]);
DROP FUNCTION IF EXISTS public.admin_bulk_unmark(date,date,uuid,uuid[]);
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
    ON CONFLICT (employee_id, work_date) DO NOTHING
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
    v_late  := CASE WHEN v_half OR v_record.is_overtime THEN 0 ELSE v_record.late_minutes END;
    v_early := CASE WHEN v_half OR v_record.is_overtime THEN 0 ELSE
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

-- OPTIONAL: remove bulk-marked days that have no check-in
-- DELETE FROM public.attendance WHERE marked_by IS NOT NULL AND check_in_at IS NULL;
