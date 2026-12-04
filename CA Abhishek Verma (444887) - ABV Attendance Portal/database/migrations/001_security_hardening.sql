-- =====================================================================
-- ABV & Co. Attendance System
-- Migration 001: Security hardening (policy changes only, no data change)
-- Prepared: 28-Nov-2026
--
-- WHAT IT DOES
--   1. Employees can no longer INSERT/UPDATE attendance rows directly
--      through the REST API. All employee attendance must go through
--      public.mark_attendance(), which validates GPS, the geofence,
--      approval status and server time. (mark_attendance is
--      SECURITY DEFINER, so it does not need these policies.)
--      The administrator keeps INSERT and UPDATE rights.
--   2. Employees can only create leave / regularisation requests in
--      'pending' state with no reviewer, review time or remarks
--      (prevents self-approval).
--
-- WHEN TO RUN
--   After today's check-outs are complete (e.g. Saturday evening).
--   Monday's first check-in / check-out is the live test.
--
-- IF ANYTHING BREAKS
--   Run 001_rollback.sql — it restores the original policies exactly.
-- =====================================================================

BEGIN;

-- ---------------------------------------------------------------
-- 1. Attendance: direct writes by employees removed
-- ---------------------------------------------------------------
DROP POLICY IF EXISTS attendance_employee_insert_own_or_admin ON public.attendance;
DROP POLICY IF EXISTS attendance_employee_update_own_or_admin ON public.attendance;

-- Admin may still insert rows (needed later for leave / regularisation).
CREATE POLICY attendance_admin_insert
  ON public.attendance
  FOR INSERT
  TO authenticated
  WITH CHECK ((SELECT public.is_admin()));

-- attendance_admin_update and attendance_select_own_or_admin
-- already exist and are left unchanged.

-- ---------------------------------------------------------------
-- 2. Leave requests: employee can only submit a pending request
-- ---------------------------------------------------------------
DROP POLICY IF EXISTS leave_insert_own ON public.leave_requests;

CREATE POLICY leave_insert_own
  ON public.leave_requests
  FOR INSERT
  TO authenticated
  WITH CHECK (
        employee_id = (SELECT auth.uid())
    AND (SELECT public.is_approved_employee())
    AND status = 'pending'
    AND reviewed_by   IS NULL
    AND reviewed_at   IS NULL
    AND admin_remarks IS NULL
  );

-- ---------------------------------------------------------------
-- 3. Regularisation requests: same rule
-- ---------------------------------------------------------------
DROP POLICY IF EXISTS regularisation_insert_own ON public.regularisation_requests;

CREATE POLICY regularisation_insert_own
  ON public.regularisation_requests
  FOR INSERT
  TO authenticated
  WITH CHECK (
        employee_id = (SELECT auth.uid())
    AND (SELECT public.is_approved_employee())
    AND status = 'pending'
    AND reviewed_by   IS NULL
    AND reviewed_at   IS NULL
    AND admin_remarks IS NULL
  );

COMMIT;

-- ---------------------------------------------------------------
-- Verify (should list the new policy set)
-- ---------------------------------------------------------------
SELECT tablename, policyname, cmd
FROM pg_policies
WHERE schemaname = 'public'
  AND tablename IN ('attendance', 'leave_requests', 'regularisation_requests')
ORDER BY tablename, policyname;
