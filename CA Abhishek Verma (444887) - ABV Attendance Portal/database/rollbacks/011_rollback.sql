-- Rollback of Migration 011. Former employees stay 'inactive'; their leaving dates are removed.
BEGIN;
DROP FUNCTION IF EXISTS public.admin_mark_left(uuid,date,text);
DROP FUNCTION IF EXISTS public.admin_undo_left(uuid);
DROP TRIGGER IF EXISTS trg_guard_leaving_fields ON public.profiles;
DROP FUNCTION IF EXISTS public.guard_leaving_fields();
ALTER TABLE public.profiles DROP COLUMN IF EXISTS leaving_reason;
ALTER TABLE public.profiles DROP COLUMN IF EXISTS date_of_leaving;
COMMIT;
