REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON public.mcq_attempts FROM authenticated;
REVOKE ALL ON public.mcq_attempts FROM anon;
GRANT SELECT ON public.mcq_attempts TO authenticated;
GRANT ALL ON public.mcq_attempts TO service_role;