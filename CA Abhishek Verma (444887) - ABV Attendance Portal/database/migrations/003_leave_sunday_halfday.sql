-- =====================================================================
-- ABV & Co. Attendance System
-- Migration 003: Leave integration, Sunday overtime, half-day rule
-- Prepared: 28-Nov-2026      Requires: Migration 002 already applied
--
-- RULES IMPLEMENTED (confirmed by the administrator)
--   * 30-minute break is ALWAYS deducted (unchanged).
--   * Approved FULL-DAY LEAVE  -> attendance row is created with status
--     'leave' and check-in on that date is blocked.
--   * SUNDAY -> check-in blocked unless the employee has an APPROVED
--     "Sunday Work (Overtime)" request for that date. Such days are
--     marked is_overtime = true (no late / early-departure minutes).
--   * Approved HALF-DAY LEAVE -> at check-out: net work >= 4 hours
--     (240 min) = 'half_day'; less than 4 hours = 'leave'.
--     Late / early-departure minutes are not counted on half days.
--
-- WHAT IS NOT CHANGED
--   Office coordinates, 100 m radius, outside check-in flow, 10:00 / 17:00
--   timings, existing attendance rows (except: already-approved full-day
--   leaves that have no check-in get a 'leave' row - see section 5).
--
-- RUN: after all employees have checked out.   ROLLBACK: 003_rollback.sql
-- =====================================================================

BEGIN;

-- ---------------------------------------------------------------
-- 1. Allowed values (additive: existing values are all kept)
-- ---------------------------------------------------------------
ALTER TABLE public.attendance DROP CONSTRAINT IF EXISTS attendance_status_check;
ALTER TABLE public.attendance ADD CONSTRAINT attendance_status_check CHECK (
  status = ANY (ARRAY['present','leave','absent','regularised','holiday','half_day']));

ALTER TABLE public.regularisation_requests DROP CONSTRAINT IF EXISTS regularisation_requests_request_type_check;
ALTER TABLE public.regularisation_requests ADD CONSTRAINT regularisation_requests_request_type_check CHECK (
  request_type = ANY (ARRAY['missed_check_in','missed_check_out','official_field_visit','gps_issue',
                            'internet_issue','half_day_leave','full_day_leave','sunday_overtime','other']));

ALTER TABLE public.attendance
  ADD COLUMN IF NOT EXISTS is_overtime boolean NOT NULL DEFAULT false;

-- ---------------------------------------------------------------
-- 2. mark_attendance with leave / Sunday / half-day rules
--    (same signature as Migration 002, so the portal call is unchanged)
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
  SELECT * INTO v_office FROM public.office_locations WHERE is_active ORDER BY created_at DESC LIMIT 1;
  IF NOT FOUND THEN RAISE EXCEPTION 'No active attendance location is configured.'; END IF;
  v_distance := public.distance_metres(v_office.latitude, v_office.longitude, p_latitude, p_longitude);
  v_outside := v_distance > v_office.radius_metres;

  IF p_action = 'check_in' THEN
    -- Approved full-day leave blocks check-in
    IF EXISTS (SELECT 1 FROM public.regularisation_requests r
               WHERE r.employee_id = v_uid AND r.attendance_date = v_date
                 AND r.request_type = 'full_day_leave' AND r.status = 'approved')
       OR EXISTS (SELECT 1 FROM public.attendance a
               WHERE a.employee_id = v_uid AND a.work_date = v_date
                 AND a.status = 'leave' AND a.check_in_at IS NULL) THEN
      RAISE EXCEPTION 'You are on approved full-day leave today, so check-in is not allowed. Contact the administrator if your leave has been cancelled.';
    END IF;

    -- Sunday: only with approved overtime request
    IF extract(isodow FROM v_date) = 7 THEN
      IF NOT EXISTS (SELECT 1 FROM public.regularisation_requests r
                     WHERE r.employee_id = v_uid AND r.attendance_date = v_date
                       AND r.request_type = 'sunday_overtime' AND r.status = 'approved') THEN
        RAISE EXCEPTION 'Sunday is a weekly off. To work today, submit a "Sunday Work (Overtime)" request and get administrator approval first.';
      END IF;
      v_overtime := true;
    END IF;

    INSERT INTO public.attendance (employee_id, work_date, check_in_at, check_in_latitude,
      check_in_longitude, check_in_distance_metres, check_in_accuracy_metres,
      check_in_outside_geofence, outside_remarks, is_overtime, late_minutes)
    VALUES (v_uid, v_date, v_now, p_latitude, p_longitude, v_distance, p_accuracy, v_outside,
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

    v_gross := GREATEST(0, FLOOR(EXTRACT(EPOCH FROM (v_now - v_record.check_in_at))/60)::integer);
    v_net   := GREATEST(0, v_gross - 30);   -- break always deducted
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

-- ---------------------------------------------------------------
-- 3. When the admin APPROVES a request, update attendance automatically
-- ---------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.apply_approved_request()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $function$
DECLARE
  v_rows integer := 0;
  v_action text;
BEGIN
  IF NEW.status <> 'approved' OR OLD.status IS NOT DISTINCT FROM 'approved' THEN
    RETURN NEW;
  END IF;

  IF NEW.request_type = 'full_day_leave' THEN
    INSERT INTO public.attendance (employee_id, work_date, status, gross_minutes,
                                   break_deduction_minutes, net_work_minutes)
    VALUES (NEW.employee_id, NEW.attendance_date, 'leave', 0, 0, 0)
    ON CONFLICT (employee_id, work_date) DO UPDATE
      SET status = 'leave', updated_at = now()
      WHERE public.attendance.check_in_at IS NULL;      -- never overwrite a real check-in
    GET DIAGNOSTICS v_rows = ROW_COUNT;
    v_action := CASE WHEN v_rows > 0 THEN 'ATTENDANCE_MARKED_LEAVE'
                     ELSE 'LEAVE_NOT_APPLIED_ALREADY_CHECKED_IN' END;

  ELSIF NEW.request_type = 'half_day_leave' THEN
    -- Approved after the employee already checked out: apply the 4-hour rule now
    UPDATE public.attendance
       SET status = CASE WHEN net_work_minutes >= 240 THEN 'half_day' ELSE 'leave' END,
           late_minutes = 0, early_departure_minutes = 0, updated_at = now()
     WHERE employee_id = NEW.employee_id AND work_date = NEW.attendance_date
       AND check_out_at IS NOT NULL;
    GET DIAGNOSTICS v_rows = ROW_COUNT;
    v_action := CASE WHEN v_rows > 0 THEN 'ATTENDANCE_MARKED_HALF_DAY_RULE' ELSE NULL END;
  END IF;

  IF v_action IS NOT NULL THEN
    BEGIN   -- audit is best-effort: never block an approval because of logging
      INSERT INTO public.audit_logs (actor_id, action, table_name, record_id, details)
      VALUES (NEW.reviewed_by, v_action, 'attendance',
              NEW.employee_id::text || ':' || NEW.attendance_date::text,
              jsonb_build_object('request_id', NEW.id, 'request_type', NEW.request_type));
    EXCEPTION WHEN others THEN NULL;
    END;
  END IF;

  RETURN NEW;
END;
$function$;

REVOKE ALL ON FUNCTION public.apply_approved_request() FROM PUBLIC, anon, authenticated;

DROP TRIGGER IF EXISTS trg_apply_approved_request ON public.regularisation_requests;
CREATE TRIGGER trg_apply_approved_request
  AFTER UPDATE OF status ON public.regularisation_requests
  FOR EACH ROW EXECUTE FUNCTION public.apply_approved_request();

-- ---------------------------------------------------------------
-- 4. Admin view: include overtime flag (column added at the end)
-- ---------------------------------------------------------------
CREATE OR REPLACE VIEW public.attendance_admin_view WITH (security_invoker = true) AS
SELECT a.id, a.work_date, a.employee_id, p.full_name, p.employee_code,
  to_char(a.check_in_at  AT TIME ZONE 'Asia/Kolkata','HH12:MI am') AS check_in_ist,
  to_char(a.check_out_at AT TIME ZONE 'Asia/Kolkata','HH12:MI am') AS check_out_ist,
  round(a.check_in_distance_metres::numeric)  AS check_in_distance_m,
  round(a.check_out_distance_metres::numeric) AS check_out_distance_m,
  round(a.check_in_accuracy_metres::numeric)  AS check_in_accuracy_m,
  round(a.check_out_accuracy_metres::numeric) AS check_out_accuracy_m,
  a.check_in_outside_geofence, a.check_out_outside_geofence, a.outside_remarks,
  CASE WHEN a.check_in_latitude IS NOT NULL THEN 'https://www.google.com/maps?q=' || a.check_in_latitude || ',' || a.check_in_longitude END AS check_in_map_url,
  CASE WHEN a.check_out_latitude IS NOT NULL THEN 'https://www.google.com/maps?q=' || a.check_out_latitude || ',' || a.check_out_longitude END AS check_out_map_url,
  a.gross_minutes, a.net_work_minutes, a.late_minutes, a.early_departure_minutes, a.status,
  a.is_overtime
FROM public.attendance a JOIN public.profiles p ON p.id = a.employee_id;

-- ---------------------------------------------------------------
-- 5. Back-fill: full-day leaves ALREADY approved get a 'leave' row
--    if no check-in exists that day.
-- ---------------------------------------------------------------
INSERT INTO public.attendance (employee_id, work_date, status, gross_minutes,
                               break_deduction_minutes, net_work_minutes)
SELECT r.employee_id, r.attendance_date, 'leave', 0, 0, 0
FROM public.regularisation_requests r
WHERE r.request_type = 'full_day_leave' AND r.status = 'approved'
ON CONFLICT (employee_id, work_date) DO NOTHING;

COMMIT;

-- ---------------------------------------------------------------
-- Verify: leave rows and the new rules
-- ---------------------------------------------------------------
SELECT p.full_name, a.work_date, a.status, a.is_overtime, a.check_in_at
FROM public.attendance a JOIN public.profiles p ON p.id = a.employee_id
WHERE a.status IN ('leave','half_day') OR a.is_overtime
ORDER BY a.work_date DESC;
