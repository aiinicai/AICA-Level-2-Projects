-- Rollback of Migration 010 (attendance already corrected stays as it is).
DROP FUNCTION IF EXISTS public.admin_decide_request_ext(uuid,text,text,text,timestamptz,timestamptz);
