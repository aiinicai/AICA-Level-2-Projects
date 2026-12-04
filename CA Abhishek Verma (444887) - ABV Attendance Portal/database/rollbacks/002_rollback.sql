-- =====================================================================
-- ABV & Co. Attendance System
-- Rollback for Migration 002 — restores the original mark_attendance
-- (outside check-ins rejected again) and removes the admin view.
--
-- The new columns are KEPT so no recorded location data is lost.
-- To remove them as well, run the optional block at the bottom.
-- =====================================================================

BEGIN;

DROP VIEW IF EXISTS public.attendance_admin_view;

DROP FUNCTION IF EXISTS public.mark_attendance(text, double precision, double precision, double precision, text);

CREATE OR REPLACE FUNCTION public.mark_attendance(p_action text, p_latitude double precision, p_longitude double precision)
 RETURNS public.attendance
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
DECLARE
    v_uid uuid := auth.uid();
    v_profile public.profiles%rowtype;
    v_office public.office_locations%rowtype;
    v_distance double precision;
    v_now timestamptz := now();
    v_date date := (now() AT TIME ZONE 'Asia/Kolkata')::date;
    v_record public.attendance%rowtype;
    v_gross integer;
BEGIN
    IF v_uid IS NULL THEN
        RAISE EXCEPTION 'Please log in first.';
    END IF;

    IF p_action NOT IN ('check_in', 'check_out') THEN
        RAISE EXCEPTION 'Invalid attendance action.';
    END IF;

    IF p_latitude IS NULL
       OR p_longitude IS NULL
       OR p_latitude NOT BETWEEN -90 AND 90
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

    v_distance := public.distance_metres(v_office.latitude, v_office.longitude, p_latitude, p_longitude);

    IF v_distance > v_office.radius_metres THEN
        RAISE EXCEPTION
        'You are outside the permitted office radius (% metres). Distance: % metres.',
        v_office.radius_metres,
        round(v_distance::numeric, 1);
    END IF;

    IF p_action = 'check_in' THEN
        INSERT INTO public.attendance (
            employee_id, work_date, check_in_at, check_in_latitude, check_in_longitude,
            check_in_distance_metres, late_minutes
        )
        VALUES (
            v_uid, v_date, v_now, p_latitude, p_longitude, v_distance,
            GREATEST(0, FLOOR(EXTRACT(EPOCH FROM (
                (v_now AT TIME ZONE 'Asia/Kolkata')::time - TIME '10:00'
            )) / 60)::integer)
        )
        ON CONFLICT (employee_id, work_date) DO NOTHING
        RETURNING * INTO v_record;

        IF NOT FOUND THEN
            RAISE EXCEPTION 'Check-in has already been recorded for today.';
        END IF;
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

        v_gross := GREATEST(0, FLOOR(EXTRACT(EPOCH FROM (v_now - v_record.check_in_at)) / 60)::integer);

        UPDATE public.attendance
        SET check_out_at = v_now,
            check_out_latitude = p_latitude,
            check_out_longitude = p_longitude,
            check_out_distance_metres = v_distance,
            gross_minutes = v_gross,
            net_work_minutes = GREATEST(0, v_gross - 30),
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

COMMIT;

-- ---------------------------------------------------------------
-- OPTIONAL: remove the new columns too (deletes stored accuracy,
-- outside flags and remarks). Only run if you are sure.
-- ---------------------------------------------------------------
-- ALTER TABLE public.attendance
--   DROP COLUMN IF EXISTS check_in_accuracy_metres,
--   DROP COLUMN IF EXISTS check_in_outside_geofence,
--   DROP COLUMN IF EXISTS check_out_accuracy_metres,
--   DROP COLUMN IF EXISTS check_out_outside_geofence,
--   DROP COLUMN IF EXISTS outside_remarks;
