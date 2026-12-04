-- Rollback of Migration 008. WARNING: deletes all stored appointment letters.
-- Take a Full data backup from the portal first if any letters were issued.
BEGIN;
DROP FUNCTION IF EXISTS public.my_payslips();
DROP FUNCTION IF EXISTS public.withdraw_appointment_letter(uuid,text);
DROP FUNCTION IF EXISTS public.issue_appointment_letter(uuid,text,date,jsonb,text);
DROP TABLE IF EXISTS public.appointment_letters;
COMMIT;
