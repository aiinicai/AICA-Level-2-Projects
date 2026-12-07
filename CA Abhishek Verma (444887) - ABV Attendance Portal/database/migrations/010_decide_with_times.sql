-- =====================================================================
-- Migration 010 — Approving correction requests now updates attendance
--  * admin_decide_request_ext(request, status, remarks, mode, check_in, check_out)
--    mode 'as_requested' : approve as filed; correction times (requested or
--                          entered by admin) are written to attendance
--    mode 'as_leave'     : approve as a full-day leave (request type is
--                          converted; the Migration 003 trigger marks leave)
--  * Corrected days: status 'regularised' (official duty / holiday keep their
--    status), late after 10:00, 30-min break, early departure before 17:00 —
--    the same rules as mark_attendance.
--  * The old admin_decide_request() is left unchanged.
-- Additive and reversible (010_rollback.sql).
-- =====================================================================
BEGIN;

CREATE OR REPLACE FUNCTION public.admin_decide_request_ext(
  p_request uuid, p_status text, p_remarks text,
  p_mode text DEFAULT 'as_requested', p_check_in timestamptz DEFAULT NULL, p_check_out timestamptz DEFAULT NULL)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
DECLARE
  r public.regularisation_requests%rowtype;
  a public.attendance%rowtype;
  v_in timestamptz; v_out timestamptz;
  v_gross integer; v_net integer; v_late integer; v_early integer; v_status text;
  v_result text := 'decided';
BEGIN
  IF p_status NOT IN ('approved','rejected') THEN RAISE EXCEPTION 'Invalid decision.'; END IF;
  IF p_mode NOT IN ('as_requested','as_leave') THEN RAISE EXCEPTION 'Invalid approval mode.'; END IF;
  IF coalesce(btrim(p_remarks),'') = '' THEN RAISE EXCEPTION 'Remarks are required.'; END IF;
  SELECT * INTO r FROM public.regularisation_requests WHERE id = p_request AND status = 'pending' FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'Request not found or already decided.'; END IF;
  IF NOT public.manages_employee(r.employee_id) THEN RAISE EXCEPTION 'You are not allowed to decide this request.'; END IF;
  IF r.employee_id = (SELECT auth.uid()) THEN RAISE EXCEPTION 'You cannot decide your own request.'; END IF;

  IF p_status = 'approved' AND p_mode = 'as_leave' THEN
    UPDATE public.regularisation_requests
       SET request_type = 'full_day_leave',
           admin_remarks = left('Approved as full-day leave (filed as ' || r.request_type || '). ' || btrim(p_remarks), 500)
     WHERE id = p_request;
    v_result := 'leave';
  ELSIF p_status = 'approved' AND r.request_type IN ('missed_check_in','missed_check_out','gps_issue','internet_issue','official_field_visit','other') THEN
    v_in := coalesce(p_check_in, r.requested_check_in);
    v_out := coalesce(p_check_out, r.requested_check_out);
    IF v_in IS NOT NULL OR v_out IS NOT NULL THEN
      IF v_in IS NOT NULL AND (v_in AT TIME ZONE 'Asia/Kolkata')::date <> r.attendance_date THEN RAISE EXCEPTION 'Check-in time must be on %.', to_char(r.attendance_date, 'DD-Mon-YYYY'); END IF;
      IF v_out IS NOT NULL AND (v_out AT TIME ZONE 'Asia/Kolkata')::date <> r.attendance_date THEN RAISE EXCEPTION 'Check-out time must be on %.', to_char(r.attendance_date, 'DD-Mon-YYYY'); END IF;
      SELECT * INTO a FROM public.attendance WHERE employee_id = r.employee_id AND work_date = r.attendance_date FOR UPDATE;
      IF FOUND AND a.status IN ('leave','half_day') AND a.check_in_at IS NULL THEN
        RAISE EXCEPTION 'This day is already marked as leave. Undo the leave first, or reject this request.';
      END IF;
      v_in := coalesce(v_in, a.check_in_at);
      v_out := coalesce(v_out, a.check_out_at);
      IF v_in IS NULL THEN RAISE EXCEPTION 'A check-in time is needed to correct this day.'; END IF;
      IF v_out IS NOT NULL AND v_out <= v_in THEN RAISE EXCEPTION 'Check-out must be after check-in.'; END IF;
      v_status := CASE WHEN a.status IN ('official_duty','holiday') THEN a.status ELSE 'regularised' END;
      v_late := CASE WHEN v_status IN ('official_duty','holiday') OR coalesce(a.is_overtime, false) THEN 0
                     ELSE GREATEST(0, FLOOR(EXTRACT(EPOCH FROM ((v_in AT TIME ZONE 'Asia/Kolkata')::time - TIME '10:00'))/60)::integer) END;
      IF v_out IS NOT NULL THEN
        v_gross := GREATEST(0, FLOOR(EXTRACT(EPOCH FROM (v_out - v_in))/60)::integer);
        v_net := GREATEST(0, v_gross - 30);
        v_early := CASE WHEN v_status IN ('official_duty','holiday') OR coalesce(a.is_overtime, false) THEN 0
                        ELSE GREATEST(0, FLOOR(EXTRACT(EPOCH FROM (TIME '17:00' - (v_out AT TIME ZONE 'Asia/Kolkata')::time))/60)::integer) END;
      END IF;
      INSERT INTO public.attendance (employee_id, work_date, project_id, check_in_at, check_out_at, gross_minutes, break_deduction_minutes,
                                     net_work_minutes, late_minutes, early_departure_minutes, status, admin_note, marked_by)
      VALUES (r.employee_id, r.attendance_date, (SELECT project_id FROM public.profiles WHERE id = r.employee_id), v_in, v_out, v_gross, 30,
              v_net, v_late, v_early, v_status, 'Regularised (' || r.request_type || ') on approval', (SELECT auth.uid()))
      ON CONFLICT (employee_id, work_date) DO UPDATE
        SET check_in_at = EXCLUDED.check_in_at, check_out_at = EXCLUDED.check_out_at, gross_minutes = EXCLUDED.gross_minutes,
            break_deduction_minutes = 30, net_work_minutes = EXCLUDED.net_work_minutes, late_minutes = EXCLUDED.late_minutes,
            early_departure_minutes = EXCLUDED.early_departure_minutes, status = EXCLUDED.status,
            admin_note = concat_ws(' | ', nullif(public.attendance.admin_note, ''), EXCLUDED.admin_note),
            marked_by = EXCLUDED.marked_by, updated_at = now();
      PERFORM public.log_action('ATTENDANCE_REGULARISED', 'attendance', r.employee_id::text || ':' || r.attendance_date::text,
              jsonb_build_object('request_id', r.id, 'check_in', v_in, 'check_out', v_out));
      v_result := 'times';
    ELSE
      v_result := 'no_times';
    END IF;
  END IF;

  UPDATE public.regularisation_requests
     SET status = p_status,
         admin_remarks = CASE WHEN v_result = 'leave' THEN admin_remarks ELSE left(btrim(p_remarks), 500) END,
         reviewed_by = (SELECT auth.uid()), reviewed_at = now()
   WHERE id = p_request;
  PERFORM public.log_action('REGULARISATION_' || upper(p_status), 'regularisation_requests', p_request::text,
          jsonb_build_object('remarks', p_remarks, 'mode', p_mode, 'result', v_result));
  RETURN v_result;
END;
$f$;

REVOKE ALL ON FUNCTION public.admin_decide_request_ext(uuid,text,text,text,timestamptz,timestamptz) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.admin_decide_request_ext(uuid,text,text,text,timestamptz,timestamptz) TO authenticated;

COMMIT;

SELECT 'admin_decide_request_ext=' || (to_regprocedure('public.admin_decide_request_ext(uuid,text,text,text,timestamptz,timestamptz)') IS NOT NULL)
    || ' | executable=' || has_function_privilege('authenticated', 'public.admin_decide_request_ext(uuid,text,text,text,timestamptz,timestamptz)', 'EXECUTE') AS status;
