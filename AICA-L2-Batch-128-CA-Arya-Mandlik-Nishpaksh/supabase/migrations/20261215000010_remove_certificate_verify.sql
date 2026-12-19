-- Phase 5 review (15 Dec 2026): Arya removed the public certificate check (S10/R33 verify page)
-- from this version. Certificates keep their ID and SHA-256 fingerprint; only the lookup goes.
drop function if exists public.verify_certificate(text);
