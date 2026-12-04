-- =====================================================================
-- ABV & Co. Attendance System
-- Migration 004: Multiple admins, project locations, employee photos
-- Prepared: 28-Nov-2026     Requires: Migrations 001, 002, 003 applied
--
-- DESIGN
--   * role 'admin'          = Super Administrator (Abhishek) - sees all.
--   * role 'project_admin'  = NEW. Sees / approves / downloads only the
--                             employees of the project(s) they manage, or
--                             who chose them as reporting admin.
--   * Projects are stored in the existing office_locations table (the
--     current office row becomes the first project).
--   * project_admins links admins to projects (many-to-many).
--   * profiles gain project_id, reporting_admin_id, photo_path.
--   * Check-in geofence = the employee's own project location.
--   * Profile photos in a PRIVATE storage bucket 'employee-photos'.
--   * project_contacts: owner / client contact per project (admins only).
--
-- SAFETY
--   * Additive only: no column or row is deleted.
--   * Every existing employee is assigned to the current office location,
--     so their check-in behaves exactly as before.
--   * Abhishek's existing super-admin rights are unchanged.
--
-- RUN: after all employees have checked out.  ROLLBACK: 004_rollback.sql
-- =====================================================================

BEGIN;

-- ---------------------------------------------------------------
-- 1. Columns and tables
-- ---------------------------------------------------------------
ALTER TABLE public.profiles DROP CONSTRAINT IF EXISTS profiles_role_check;
ALTER TABLE public.profiles ADD CONSTRAINT profiles_role_check
  CHECK (role = ANY (ARRAY['admin','project_admin','employee']));

ALTER TABLE public.office_locations
  ADD COLUMN IF NOT EXISTS map_link   text,
  ADD COLUMN IF NOT EXISTS notes      text,
  ADD COLUMN IF NOT EXISTS is_default boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS created_by uuid REFERENCES public.profiles(id);

ALTER TABLE public.profiles
  ADD COLUMN IF NOT EXISTS project_id         uuid REFERENCES public.office_locations(id),
  ADD COLUMN IF NOT EXISTS reporting_admin_id uuid REFERENCES public.profiles(id),
  ADD COLUMN IF NOT EXISTS photo_path         text;

ALTER TABLE public.attendance
  ADD COLUMN IF NOT EXISTS project_id uuid REFERENCES public.office_locations(id);

CREATE TABLE IF NOT EXISTS public.project_admins (
  project_id uuid NOT NULL REFERENCES public.office_locations(id) ON DELETE CASCADE,
  admin_id   uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (project_id, admin_id)
);
ALTER TABLE public.project_admins ENABLE ROW LEVEL SECURITY;

-- Owner / client contact of each project. Kept in its own table so that
-- employees (who can read project locations) can NOT see these details.
CREATE TABLE IF NOT EXISTS public.project_contacts (
  project_id  uuid PRIMARY KEY REFERENCES public.office_locations(id) ON DELETE CASCADE,
  owner_name  text,
  owner_email text,          -- one or more addresses, comma separated
  owner_phone text,
  updated_at  timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE public.project_contacts ENABLE ROW LEVEL SECURITY;

-- ---------------------------------------------------------------
-- 2. Back-fill: current office becomes the default project; everyone
--    is assigned to it; existing attendance is tagged with it.
-- ---------------------------------------------------------------
UPDATE public.office_locations SET is_default = true
WHERE id = (SELECT id FROM public.office_locations WHERE is_active
            ORDER BY created_at DESC LIMIT 1)
  AND NOT EXISTS (SELECT 1 FROM public.office_locations WHERE is_default);

UPDATE public.profiles
   SET project_id = (SELECT id FROM public.office_locations WHERE is_default LIMIT 1)
 WHERE project_id IS NULL;

UPDATE public.attendance a
   SET project_id = p.project_id
  FROM public.profiles p
 WHERE p.id = a.employee_id AND a.project_id IS NULL;

-- ---------------------------------------------------------------
-- 3. Helper functions (SECURITY DEFINER, read-only)
-- ---------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.try_uuid(p text)
RETURNS uuid LANGUAGE plpgsql IMMUTABLE SET search_path TO ''
AS $f$ BEGIN RETURN p::uuid; EXCEPTION WHEN others THEN RETURN NULL; END; $f$;

CREATE OR REPLACE FUNCTION public.is_project_admin()
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO ''
AS $f$
  SELECT EXISTS (SELECT 1 FROM public.profiles p
                 WHERE p.id = (SELECT auth.uid())
                   AND p.role = 'project_admin' AND p.approval_status = 'approved');
$f$;

CREATE OR REPLACE FUNCTION public.manages_project(p_project uuid)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO ''
AS $f$
  SELECT public.is_admin()
      OR (public.is_project_admin() AND EXISTS (
            SELECT 1 FROM public.project_admins pa
            WHERE pa.project_id = p_project AND pa.admin_id = (SELECT auth.uid())));
$f$;

CREATE OR REPLACE FUNCTION public.manages_employee(p_employee uuid)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO ''
AS $f$
  SELECT public.is_admin()
      OR (public.is_project_admin() AND EXISTS (
            SELECT 1 FROM public.profiles e
            WHERE e.id = p_employee
              AND e.role = 'employee'
              AND ( e.reporting_admin_id = (SELECT auth.uid())
                 OR e.project_id IN (SELECT pa.project_id FROM public.project_admins pa
                                     WHERE pa.admin_id = (SELECT auth.uid())) )));
$f$;

-- ---------------------------------------------------------------
-- 4. Row-level security: ADD project-admin read access
--    (existing policies for employees and the super admin are kept)
-- ---------------------------------------------------------------
DROP POLICY IF EXISTS profiles_select_managed ON public.profiles;
CREATE POLICY profiles_select_managed ON public.profiles FOR SELECT TO authenticated
  USING ((SELECT public.manages_employee(id)));

DROP POLICY IF EXISTS attendance_select_managed ON public.attendance;
CREATE POLICY attendance_select_managed ON public.attendance FOR SELECT TO authenticated
  USING ((SELECT public.manages_employee(employee_id)));

DROP POLICY IF EXISTS regularisation_select_managed ON public.regularisation_requests;
CREATE POLICY regularisation_select_managed ON public.regularisation_requests FOR SELECT TO authenticated
  USING ((SELECT public.manages_employee(employee_id)));

DROP POLICY IF EXISTS office_select_managed ON public.office_locations;
CREATE POLICY office_select_managed ON public.office_locations FOR SELECT TO authenticated
  USING ((SELECT public.manages_project(id)));

DROP POLICY IF EXISTS project_admins_read ON public.project_admins;
CREATE POLICY project_admins_read ON public.project_admins FOR SELECT TO authenticated
  USING ((SELECT public.is_admin()) OR (SELECT public.is_project_admin()));

DROP POLICY IF EXISTS project_contacts_read ON public.project_contacts;
CREATE POLICY project_contacts_read ON public.project_contacts FOR SELECT TO authenticated
  USING ((SELECT public.manages_project(project_id)));

DROP POLICY IF EXISTS project_admins_super_all ON public.project_admins;
CREATE POLICY project_admins_super_all ON public.project_admins FOR ALL TO authenticated
  USING ((SELECT public.is_admin())) WITH CHECK ((SELECT public.is_admin()));

-- ---------------------------------------------------------------
-- 5. Registration form options (public: project names + admin names only)
-- ---------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.registration_options()
RETURNS TABLE (project_id uuid, project_name text, admin_id uuid, admin_name text, admin_role text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO ''
AS $f$
  SELECT o.id, o.location_name, a.id, a.full_name, a.role
  FROM public.office_locations o
  JOIN public.project_admins pa ON pa.project_id = o.id
  JOIN public.profiles a ON a.id = pa.admin_id
       AND a.role = 'project_admin' AND a.approval_status = 'approved'
  WHERE o.is_active
  UNION
  SELECT o.id, o.location_name, s.id, s.full_name, s.role
  FROM public.office_locations o
  CROSS JOIN public.profiles s
  WHERE o.is_active AND s.role = 'admin' AND s.approval_status = 'approved'
  ORDER BY 2, 5 DESC, 4;
$f$;
REVOKE ALL ON FUNCTION public.registration_options() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.registration_options() TO anon, authenticated;

-- ---------------------------------------------------------------
-- 6. New-user trigger: also save chosen project and admin (validated)
-- ---------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $function$
DECLARE
  v_project uuid := public.try_uuid(nullif(new.raw_user_meta_data->>'project_id',''));
  v_admin   uuid := public.try_uuid(nullif(new.raw_user_meta_data->>'reporting_admin_id',''));
  v_doj     date;
BEGIN
  BEGIN v_doj := nullif(new.raw_user_meta_data->>'date_of_joining','')::date;
  EXCEPTION WHEN others THEN v_doj := NULL; END;

  IF v_project IS NOT NULL AND NOT EXISTS
     (SELECT 1 FROM public.office_locations WHERE id = v_project AND is_active) THEN
    v_project := NULL;
  END IF;
  IF v_admin IS NOT NULL AND NOT EXISTS
     (SELECT 1 FROM public.profiles WHERE id = v_admin
        AND role IN ('admin','project_admin') AND approval_status = 'approved') THEN
    v_admin := NULL;
  END IF;
  IF v_project IS NULL THEN
    SELECT id INTO v_project FROM public.office_locations WHERE is_default LIMIT 1;
  END IF;

  INSERT INTO public.profiles
    (id, full_name, email, mobile, designation, employee_code, date_of_joining,
     role, approval_status, project_id, reporting_admin_id)
  VALUES (
    new.id,
    coalesce(nullif(new.raw_user_meta_data->>'full_name',''), 'Name not provided'),
    new.email,
    coalesce(new.phone, nullif(new.raw_user_meta_data->>'mobile','')),
    nullif(new.raw_user_meta_data->>'designation',''),
    nullif(new.raw_user_meta_data->>'employee_code',''),
    v_doj, 'employee', 'pending', v_project, v_admin)
  ON CONFLICT (id) DO NOTHING;
  RETURN new;
END;
$function$;

-- ---------------------------------------------------------------
-- 7. Admin actions as checked functions (project admins cannot touch
--    roles or other projects' people)
-- ---------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.log_action(p_action text, p_table text, p_record text, p_details jsonb)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
BEGIN
  BEGIN
    INSERT INTO public.audit_logs (actor_id, action, table_name, record_id, details)
    VALUES ((SELECT auth.uid()), p_action, p_table, p_record, coalesce(p_details,'{}'::jsonb));
  EXCEPTION WHEN others THEN NULL;   -- logging must never block the action
  END;
END;
$f$;
REVOKE ALL ON FUNCTION public.log_action(text,text,text,jsonb) FROM PUBLIC, anon, authenticated;

-- 7a. Approve / reject / deactivate an employee registration
CREATE OR REPLACE FUNCTION public.admin_set_approval(p_user uuid, p_status text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
BEGIN
  IF p_status NOT IN ('approved','rejected','inactive') THEN RAISE EXCEPTION 'Invalid status.'; END IF;
  IF p_user = (SELECT auth.uid()) THEN RAISE EXCEPTION 'You cannot change your own approval.'; END IF;
  IF NOT public.manages_employee(p_user)
     OR NOT EXISTS (SELECT 1 FROM public.profiles WHERE id = p_user AND (role = 'employee' OR public.is_admin())) THEN
    RAISE EXCEPTION 'You are not allowed to manage this person.';
  END IF;
  IF EXISTS (SELECT 1 FROM public.profiles WHERE id = p_user AND role = 'admin') THEN
    RAISE EXCEPTION 'The Super Administrator cannot be changed here.';
  END IF;
  UPDATE public.profiles SET approval_status = p_status, updated_at = now() WHERE id = p_user;
  PERFORM public.log_action('EMPLOYEE_' || upper(p_status), 'profiles', p_user::text, '{}'::jsonb);
END;
$f$;

-- 7b. Decide a leave / correction request
CREATE OR REPLACE FUNCTION public.admin_decide_request(p_request uuid, p_status text, p_remarks text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
DECLARE v_emp uuid;
BEGIN
  IF p_status NOT IN ('approved','rejected') THEN RAISE EXCEPTION 'Invalid decision.'; END IF;
  IF coalesce(btrim(p_remarks),'') = '' THEN RAISE EXCEPTION 'Remarks are required.'; END IF;
  SELECT employee_id INTO v_emp FROM public.regularisation_requests
   WHERE id = p_request AND status = 'pending';
  IF NOT FOUND THEN RAISE EXCEPTION 'Request not found or already decided.'; END IF;
  IF NOT public.manages_employee(v_emp) THEN RAISE EXCEPTION 'You are not allowed to decide this request.'; END IF;
  IF v_emp = (SELECT auth.uid()) THEN RAISE EXCEPTION 'You cannot decide your own request.'; END IF;
  UPDATE public.regularisation_requests
     SET status = p_status, admin_remarks = left(btrim(p_remarks), 500),
         reviewed_by = (SELECT auth.uid()), reviewed_at = now()
   WHERE id = p_request;     -- the Migration 003 trigger updates attendance
  PERFORM public.log_action('REGULARISATION_' || upper(p_status), 'regularisation_requests',
                            p_request::text, jsonb_build_object('remarks', p_remarks));
END;
$f$;

-- 7c. Super admin: make someone a project admin or an employee again
CREATE OR REPLACE FUNCTION public.set_user_role(p_user uuid, p_role text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
BEGIN
  IF NOT public.is_admin() THEN RAISE EXCEPTION 'Only the Super Administrator can change roles.'; END IF;
  IF p_role NOT IN ('employee','project_admin') THEN RAISE EXCEPTION 'Invalid role.'; END IF;
  IF EXISTS (SELECT 1 FROM public.profiles WHERE id = p_user AND role = 'admin') THEN
    RAISE EXCEPTION 'The Super Administrator role cannot be changed here.';
  END IF;
  UPDATE public.profiles SET role = p_role, updated_at = now()
   WHERE id = p_user AND approval_status = 'approved';
  IF NOT FOUND THEN RAISE EXCEPTION 'Only approved users can be given a role.'; END IF;
  IF p_role = 'employee' THEN DELETE FROM public.project_admins WHERE admin_id = p_user; END IF;
  PERFORM public.log_action('ROLE_SET_' || upper(p_role), 'profiles', p_user::text, '{}'::jsonb);
END;
$f$;

-- 7d. Super admin: move an employee to a project / admin
CREATE OR REPLACE FUNCTION public.assign_employee(p_user uuid, p_project uuid, p_admin uuid)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
BEGIN
  IF NOT public.is_admin() THEN RAISE EXCEPTION 'Only the Super Administrator can reassign employees.'; END IF;
  IF p_project IS NOT NULL AND NOT EXISTS (SELECT 1 FROM public.office_locations WHERE id = p_project) THEN
    RAISE EXCEPTION 'Project not found.';
  END IF;
  IF p_admin IS NOT NULL AND NOT EXISTS (SELECT 1 FROM public.profiles WHERE id = p_admin
       AND role IN ('admin','project_admin') AND approval_status = 'approved') THEN
    RAISE EXCEPTION 'Selected admin is not an approved administrator.';
  END IF;
  UPDATE public.profiles SET project_id = p_project, reporting_admin_id = p_admin, updated_at = now()
   WHERE id = p_user;
  PERFORM public.log_action('EMPLOYEE_ASSIGNED', 'profiles', p_user::text,
          jsonb_build_object('project_id', p_project, 'admin_id', p_admin));
END;
$f$;

-- 7e. Create / edit a project location (super admin: any; project admin:
--     new projects - automatically linked to them - or their own)
CREATE OR REPLACE FUNCTION public.save_project(
  p_id uuid, p_name text, p_latitude double precision, p_longitude double precision,
  p_radius integer, p_map_link text, p_notes text, p_active boolean,
  p_owner_name text DEFAULT NULL, p_owner_email text DEFAULT NULL, p_owner_phone text DEFAULT NULL)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
DECLARE v_id uuid; v_mail text;
BEGIN
  IF NOT (public.is_admin() OR public.is_project_admin()) THEN RAISE EXCEPTION 'Administrators only.'; END IF;
  IF coalesce(btrim(p_name),'') = '' THEN RAISE EXCEPTION 'Project name is required.'; END IF;
  IF p_latitude IS NULL OR p_longitude IS NULL OR p_latitude NOT BETWEEN -90 AND 90
     OR p_longitude NOT BETWEEN -180 AND 180 THEN
    RAISE EXCEPTION 'Valid map coordinates are required.';
  END IF;
  IF p_radius IS NULL OR p_radius NOT BETWEEN 25 AND 1000 THEN
    RAISE EXCEPTION 'Radius must be between 25 and 1000 metres.';
  END IF;
  -- owner email(s): comma / semicolon separated, each must look like an address
  v_mail := nullif(regexp_replace(btrim(coalesce(p_owner_email,'')), '\s*[,;]\s*', ', ', 'g'), '');
  IF v_mail IS NOT NULL AND EXISTS (
       SELECT 1 FROM unnest(string_to_array(v_mail, ', ')) e
       WHERE e !~ '^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$') THEN
    RAISE EXCEPTION 'Owner email address is not valid: %', v_mail;
  END IF;

  IF p_id IS NULL THEN
    INSERT INTO public.office_locations (location_name, latitude, longitude, radius_metres,
                                         map_link, notes, is_active, created_by)
    VALUES (btrim(p_name), p_latitude, p_longitude, p_radius, p_map_link, p_notes,
            coalesce(p_active, true), (SELECT auth.uid()))
    RETURNING id INTO v_id;
    IF public.is_project_admin() THEN
      INSERT INTO public.project_admins (project_id, admin_id) VALUES (v_id, (SELECT auth.uid()));
    END IF;
    PERFORM public.log_action('PROJECT_CREATED', 'office_locations', v_id::text,
            jsonb_build_object('name', p_name, 'lat', p_latitude, 'lng', p_longitude, 'radius', p_radius));
  ELSE
    IF NOT public.manages_project(p_id) THEN RAISE EXCEPTION 'You are not allowed to edit this project.'; END IF;
    UPDATE public.office_locations
       SET location_name = btrim(p_name), latitude = p_latitude, longitude = p_longitude,
           radius_metres = p_radius, map_link = p_map_link, notes = p_notes,
           is_active = coalesce(p_active, is_active)
     WHERE id = p_id
    RETURNING id INTO v_id;
    PERFORM public.log_action('PROJECT_UPDATED', 'office_locations', v_id::text,
            jsonb_build_object('name', p_name, 'lat', p_latitude, 'lng', p_longitude, 'radius', p_radius, 'active', p_active));
  END IF;
  INSERT INTO public.project_contacts (project_id, owner_name, owner_email, owner_phone, updated_at)
  VALUES (v_id, nullif(btrim(p_owner_name),''), v_mail, nullif(btrim(p_owner_phone),''), now())
  ON CONFLICT (project_id) DO UPDATE
    SET owner_name = EXCLUDED.owner_name, owner_email = EXCLUDED.owner_email,
        owner_phone = EXCLUDED.owner_phone, updated_at = now();
  RETURN v_id;
END;
$f$;

-- 7f. Super admin: choose which project admins manage a project
CREATE OR REPLACE FUNCTION public.set_project_admins(p_project uuid, p_admins uuid[])
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
BEGIN
  IF NOT public.is_admin() THEN RAISE EXCEPTION 'Only the Super Administrator can assign project admins.'; END IF;
  DELETE FROM public.project_admins WHERE project_id = p_project;
  INSERT INTO public.project_admins (project_id, admin_id)
  SELECT p_project, p.id FROM public.profiles p
  WHERE p.id = ANY (coalesce(p_admins, '{}')) AND p.role = 'project_admin' AND p.approval_status = 'approved'
  ON CONFLICT DO NOTHING;
  PERFORM public.log_action('PROJECT_ADMINS_SET', 'project_admins', p_project::text,
          jsonb_build_object('admins', p_admins));
END;
$f$;

-- 7g. Employee: save own photo path (file itself goes to storage)
CREATE OR REPLACE FUNCTION public.set_my_photo(p_path text)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path TO ''
AS $f$
BEGIN
  IF (SELECT auth.uid()) IS NULL THEN RAISE EXCEPTION 'Please log in first.'; END IF;
  IF p_path IS NOT NULL AND p_path NOT LIKE (SELECT auth.uid())::text || '/%' THEN
    RAISE EXCEPTION 'Invalid photo location.';
  END IF;
  UPDATE public.profiles SET photo_path = p_path, updated_at = now() WHERE id = (SELECT auth.uid());
END;
$f$;

REVOKE ALL ON FUNCTION public.admin_set_approval(uuid,text) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.admin_decide_request(uuid,text,text) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.set_user_role(uuid,text) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.assign_employee(uuid,uuid,uuid) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.save_project(uuid,text,double precision,double precision,integer,text,text,boolean,text,text,text) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.set_project_admins(uuid,uuid[]) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.set_my_photo(text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.admin_set_approval(uuid,text) TO authenticated;
GRANT EXECUTE ON FUNCTION public.admin_decide_request(uuid,text,text) TO authenticated;
GRANT EXECUTE ON FUNCTION public.set_user_role(uuid,text) TO authenticated;
GRANT EXECUTE ON FUNCTION public.assign_employee(uuid,uuid,uuid) TO authenticated;
GRANT EXECUTE ON FUNCTION public.save_project(uuid,text,double precision,double precision,integer,text,text,boolean,text,text,text) TO authenticated;
GRANT EXECUTE ON FUNCTION public.set_project_admins(uuid,uuid[]) TO authenticated;
GRANT EXECUTE ON FUNCTION public.set_my_photo(text) TO authenticated;

-- ---------------------------------------------------------------
-- 8. mark_attendance: geofence = employee's own project location
--    (everything else identical to Migration 003)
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

-- Leave rows created on approval also get the employee's project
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
    INSERT INTO public.attendance (employee_id, work_date, project_id, status, gross_minutes,
                                   break_deduction_minutes, net_work_minutes)
    VALUES (NEW.employee_id, NEW.attendance_date,
            (SELECT project_id FROM public.profiles WHERE id = NEW.employee_id),
            'leave', 0, 0, 0)
    ON CONFLICT (employee_id, work_date) DO UPDATE
      SET status = 'leave', updated_at = now()
      WHERE public.attendance.check_in_at IS NULL;
    GET DIAGNOSTICS v_rows = ROW_COUNT;
    v_action := CASE WHEN v_rows > 0 THEN 'ATTENDANCE_MARKED_LEAVE'
                     ELSE 'LEAVE_NOT_APPLIED_ALREADY_CHECKED_IN' END;
  ELSIF NEW.request_type = 'half_day_leave' THEN
    UPDATE public.attendance
       SET status = CASE WHEN net_work_minutes >= 240 THEN 'half_day' ELSE 'leave' END,
           late_minutes = 0, early_departure_minutes = 0, updated_at = now()
     WHERE employee_id = NEW.employee_id AND work_date = NEW.attendance_date
       AND check_out_at IS NOT NULL;
    GET DIAGNOSTICS v_rows = ROW_COUNT;
    v_action := CASE WHEN v_rows > 0 THEN 'ATTENDANCE_MARKED_HALF_DAY_RULE' ELSE NULL END;
  END IF;
  IF v_action IS NOT NULL THEN
    BEGIN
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

-- ---------------------------------------------------------------
-- 9. Private photo storage
-- ---------------------------------------------------------------
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES ('employee-photos', 'employee-photos', false, 2097152,
        ARRAY['image/jpeg','image/png','image/webp'])
ON CONFLICT (id) DO NOTHING;

DROP POLICY IF EXISTS abv_photos_insert_own ON storage.objects;
CREATE POLICY abv_photos_insert_own ON storage.objects FOR INSERT TO authenticated
  WITH CHECK (bucket_id = 'employee-photos'
              AND (storage.foldername(name))[1] = (SELECT auth.uid())::text);

DROP POLICY IF EXISTS abv_photos_update_own ON storage.objects;
CREATE POLICY abv_photos_update_own ON storage.objects FOR UPDATE TO authenticated
  USING (bucket_id = 'employee-photos' AND (storage.foldername(name))[1] = (SELECT auth.uid())::text)
  WITH CHECK (bucket_id = 'employee-photos' AND (storage.foldername(name))[1] = (SELECT auth.uid())::text);

DROP POLICY IF EXISTS abv_photos_delete_own ON storage.objects;
CREATE POLICY abv_photos_delete_own ON storage.objects FOR DELETE TO authenticated
  USING (bucket_id = 'employee-photos' AND (storage.foldername(name))[1] = (SELECT auth.uid())::text);

DROP POLICY IF EXISTS abv_photos_read ON storage.objects;
CREATE POLICY abv_photos_read ON storage.objects FOR SELECT TO authenticated
  USING (bucket_id = 'employee-photos'
         AND ( (storage.foldername(name))[1] = (SELECT auth.uid())::text
            OR public.manages_employee(public.try_uuid((storage.foldername(name))[1])) ));

COMMIT;

-- ---------------------------------------------------------------
-- Verify
-- ---------------------------------------------------------------
SELECT o.location_name AS project, o.is_default, o.radius_metres,
       count(p.id) AS employees_assigned
FROM public.office_locations o
LEFT JOIN public.profiles p ON p.project_id = o.id
GROUP BY o.id, o.location_name, o.is_default, o.radius_metres
ORDER BY o.is_default DESC;
