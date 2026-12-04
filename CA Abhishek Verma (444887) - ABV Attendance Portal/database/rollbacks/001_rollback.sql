-- =====================================================================
-- ABV & Co. Attendance System
-- Rollback for Migration 001 — restores the original policies exactly
-- as they existed on 28-Nov-2026.
-- =====================================================================

BEGIN;

-- Attendance
DROP POLICY IF EXISTS attendance_admin_insert ON public.attendance;

CREATE POLICY attendance_employee_insert_own_or_admin
  ON public.attendance
  FOR INSERT
  TO authenticated
  WITH CHECK (
    is_admin() OR (
      employee_id = (SELECT auth.uid())
      AND EXISTS (
        SELECT 1 FROM public.profiles p
        WHERE p.id = (SELECT auth.uid())
          AND p.role = 'employee'
          AND p.approval_status = 'approved'
      )
    )
  );

CREATE POLICY attendance_employee_update_own_or_admin
  ON public.attendance
  FOR UPDATE
  TO authenticated
  USING (
    is_admin() OR (
      employee_id = (SELECT auth.uid())
      AND EXISTS (
        SELECT 1 FROM public.profiles p
        WHERE p.id = (SELECT auth.uid())
          AND p.role = 'employee'
          AND p.approval_status = 'approved'
      )
    )
  )
  WITH CHECK (
    is_admin() OR (
      employee_id = (SELECT auth.uid())
      AND EXISTS (
        SELECT 1 FROM public.profiles p
        WHERE p.id = (SELECT auth.uid())
          AND p.role = 'employee'
          AND p.approval_status = 'approved'
      )
    )
  );

-- Leave requests
DROP POLICY IF EXISTS leave_insert_own ON public.leave_requests;
CREATE POLICY leave_insert_own
  ON public.leave_requests
  FOR INSERT
  TO authenticated
  WITH CHECK (
    employee_id = (SELECT auth.uid())
    AND (SELECT public.is_approved_employee())
  );

-- Regularisation requests
DROP POLICY IF EXISTS regularisation_insert_own ON public.regularisation_requests;
CREATE POLICY regularisation_insert_own
  ON public.regularisation_requests
  FOR INSERT
  TO authenticated
  WITH CHECK (
    employee_id = (SELECT auth.uid())
    AND (SELECT public.is_approved_employee())
  );

COMMIT;
