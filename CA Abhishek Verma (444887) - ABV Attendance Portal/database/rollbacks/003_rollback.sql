-- =====================================================================
-- ABV & Co. Attendance System
-- Rollback for Migration 003 - restores Migration 002 behaviour:
--   * mark_attendance without leave / Sunday / half-day rules
--   * no automatic attendance update when a request is approved
--   * admin view without the is_overtime column
-- Kept on purpose (harmless, avoids data loss): the widened allowed
-- values, the is_overtime column and any 'leave' rows already created.
-- =====================================================================

BEGIN;

DROP TRIGGER IF EXISTS trg_apply_approved_request ON public.regularisation_requests;
DROP FUNCTION IF EXISTS public.apply_approved_request();

CREATE OR REPLACE FUNCTION public.mark_attendance(
    p_action    text,
    p_latitude  double precision,
    p_longitude double precision,
    p_accuracy  double precision DEFAULT NULL,
    p_remarks   text             DEFAULT NULL
)
RETURNS public.attendance
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_uid      uuid := auth.uid();
    v_profile  public.profiles%rowtype;
    v_office   public.office_locations%rowtype;
    v_distance double precision;
    v_outside  boolean;
    v_remarks  text := nullif(btrim(left(coalesce(p_remarks, ''), 500)), '');
    v_now      timestamptz := now();
    v_date     date := (now() AT TIME ZONE 'Asia/Kolkata')::date;
    v_record   public.attendance%rowtype;
    v_gross    integer;
BEGIN
    IF v_uid IS NULL THEN
        RAISE EXCEPTION 'Please log in first.';
    END IF;

    IF p_action NOT IN ('check_in', 'check_out') THEN
        RAISE EXCEPTION 'Invalid attendance action.';
    END IF;

    IF p_latitude IS NULL
       OR p_longitude IS NULL
       OR p_latitude  NOT BETWEEN -90  AND 90
       OR p_longitude NOT BETWEEN -180 AND 180 THEN
        RAISE EXCEPTION 'Valid device location is required.';
    END IF;

    SELECT * INTO v_profile FROM public.profiles WHERE id = v_uid;

    IF NOT FOUND OR v_profile.approval_status IS DISTINCT FROM 'approved' THEN
        RAISE EXCEPTION 'Your employee account is not approved.';
    END IF;

    SELECT * INTO v_office
    FROM public.office_locations
    WHERE is_active = true
    ORDER BY created_at DESC
    LIMIT 1;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'No active attendance location is configured.';
    END IF;

    v_distance := public.distance_metres(
        v_office.latitude, v_office.longitude, p_latitude, p_longitude
    );

    -- Previously: RAISE EXCEPTION when outside. Now: record and flag.
    v_outside := v_distance > v_office.radius_metres;

    -- ---------------- CHECK IN ----------------
    IF p_action = 'check_in' THEN

        INSERT INTO public.attendance (
            employee_id, work_date,
            check_in_at, check_in_latitude, check_in_longitude,
            check_in_distance_metres, check_in_accuracy_metres,
            check_in_outside_geofence, outside_remarks,
            late_minutes
        )
        VALUES (
            v_uid, v_date,
            v_now, p_latitude, p_longitude,
            v_distance, p_accuracy,
            v_outside,
            CASE WHEN v_outside AND v_remarks IS NOT NULL
                 THEN 'Check-in: ' || v_remarks END,
            GREATEST(0, FLOOR(EXTRACT(EPOCH FROM (
                (v_now AT TIME ZONE 'Asia/Kolkata')::time - TIME '10:00'
            )) / 60)::integer)
        )
        ON CONFLICT (employee_id, work_date) DO NOTHING
        RETURNING * INTO v_record;

        IF NOT FOUND THEN
            RAISE EXCEPTION 'Check-in has already been recorded for today.';
        END IF;

    -- ---------------- CHECK OUT ----------------
    ELSE

        SELECT * INTO v_record
        FROM public.attendance
        WHERE employee_id = v_uid AND work_date = v_date
        FOR UPDATE;

        IF NOT FOUND OR v_record.check_in_at IS NULL THEN
            RAISE EXCEPTION 'Please check in before checking out.';
        END IF;

        IF v_record.check_out_at IS NOT NULL THEN
            RAISE EXCEPTION 'Check-out has already been recorded for today.';
        END IF;

        v_gross := GREATEST(0, FLOOR(
            EXTRACT(EPOCH FROM (v_now - v_record.check_in_at)) / 60
        )::integer);

        UPDATE public.attendance
        SET check_out_at               = v_now,
            check_out_latitude         = p_latitude,
            check_out_longitude        = p_longitude,
            check_out_distance_metres  = v_distance,
            check_out_accuracy_metres  = p_accuracy,
            check_out_outside_geofence = v_outside,
            outside_remarks = CASE
                WHEN v_outside AND v_remarks IS NOT NULL
                THEN concat_ws(' | ', outside_remarks, 'Check-out: ' || v_remarks)
                ELSE outside_remarks END,
            gross_minutes     = v_gross,
            net_work_minutes  = GREATEST(0, v_gross - 30),
            early_departure_minutes = GREATEST(0, FLOOR(EXTRACT(EPOCH FROM (
                TIME '17:00' - (v_now AT TIME ZONE 'Asia/Kolkata')::time
            )) / 60)::integer),
            updated_at = now()
        WHERE id = v_record.id
        RETURNING * INTO v_record;

    END IF;

    RETURN v_record;
END;
$function$;


REVOKE ALL ON FUNCTION public.mark_attendance(text, double precision, double precision, double precision, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.mark_attendance(text, double precision, double precision, double precision, text) TO authenticated;

DROP VIEW IF EXISTS public.attendance_admin_view;
CREATE OR REPLACE VIEW public.attendance_admin_view
WITH (security_invoker = true) AS
SELECT
    a.id,
    a.work_date,
    a.employee_id,
    p.full_name,
    p.employee_code,
    to_char(a.check_in_at  AT TIME ZONE 'Asia/Kolkata', 'HH12:MI am') AS check_in_ist,
    to_char(a.check_out_at AT TIME ZONE 'Asia/Kolkata', 'HH12:MI am') AS check_out_ist,
    round(a.check_in_distance_metres::numeric)  AS check_in_distance_m,
    round(a.check_out_distance_metres::numeric) AS check_out_distance_m,
    round(a.check_in_accuracy_metres::numeric)  AS check_in_accuracy_m,
    round(a.check_out_accuracy_metres::numeric) AS check_out_accuracy_m,
    a.check_in_outside_geofence,
    a.check_out_outside_geofence,
    a.outside_remarks,
    CASE WHEN a.check_in_latitude IS NOT NULL THEN
        'https://www.google.com/maps?q=' || a.check_in_latitude || ',' || a.check_in_longitude
    END AS check_in_map_url,
    CASE WHEN a.check_out_latitude IS NOT NULL THEN
        'https://www.google.com/maps?q=' || a.check_out_latitude || ',' || a.check_out_longitude
    END AS check_out_map_url,
    a.gross_minutes,
    a.net_work_minutes,
    a.late_minutes,
    a.early_departure_minutes,
    a.status
FROM public.attendance a
JOIN public.profiles p ON p.id = a.employee_id;


REVOKE ALL ON public.attendance_admin_view FROM anon;
GRANT SELECT ON public.attendance_admin_view TO authenticated;

COMMIT;

-- ---------------------------------------------------------------
-- OPTIONAL: remove the automatic 'leave' rows (rows with no check-in).
-- Only run if you want leave days to disappear from attendance again.
-- ---------------------------------------------------------------
-- DELETE FROM public.attendance WHERE status = 'leave' AND check_in_at IS NULL;
