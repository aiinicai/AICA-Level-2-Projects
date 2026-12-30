-- A. Host role -------------------------------------------------------------

-- is_organiser(): only admin and organiser (a host is no longer a full organiser)
CREATE OR REPLACE FUNCTION public.is_organiser()
RETURNS boolean
LANGUAGE sql
STABLE SECURITY DEFINER
SET search_path TO 'public'
AS $$
  select exists (
    select 1 from public.user_roles
    where user_id = auth.uid() and role in ('admin', 'organiser')
  )
$$;

-- can_post_updates(): admin, organiser and host
CREATE OR REPLACE FUNCTION public.can_post_updates()
RETURNS boolean
LANGUAGE sql
STABLE SECURITY DEFINER
SET search_path TO 'public'
AS $$
  select exists (
    select 1 from public.user_roles
    where user_id = auth.uid() and role in ('admin', 'organiser', 'host')
  )
$$;
REVOKE EXECUTE ON FUNCTION public.can_post_updates() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.can_post_updates() TO authenticated, service_role;

-- Allowlist rows carry the role the person will get
ALTER TABLE public.organiser_allowlist
  ADD COLUMN role public.app_role NOT NULL DEFAULT 'organiser',
  ADD CONSTRAINT organiser_allowlist_role_check CHECK (role IN ('organiser', 'host'));

-- claim_organiser_role(): give the allowlist row's role; everything else unchanged
CREATE OR REPLACE FUNCTION public.claim_organiser_role()
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'public'
AS $function$
declare
  uid uuid := auth.uid();
  em text;
  r public.app_role;
  allowed public.app_role;
begin
  if uid is null then return null; end if;
  select role into r from public.user_roles where user_id = uid order by role limit 1;
  if found then return r::text; end if;
  perform pg_advisory_xact_lock(hashtext('claim_organiser_role'));
  select lower(email) into em from auth.users where id = uid and email_confirmed_at is not null;
  if em is null then return null; end if;
  if not exists (select 1 from public.user_roles) then
    insert into public.user_roles (user_id, role, email) values (uid, 'admin', em);
    return 'admin';
  end if;
  select a.role into allowed from public.organiser_allowlist a where a.email = em;
  if found then
    insert into public.user_roles (user_id, role, email) values (uid, allowed, em);
    return allowed::text;
  end if;
  return null;
end $function$;

-- B. Announcements -----------------------------------------------------------

DROP POLICY "Organisers manage announcements" ON public.announcements;

CREATE POLICY "Update posters read announcements" ON public.announcements
  FOR SELECT TO authenticated
  USING ((SELECT public.can_post_updates()));

CREATE POLICY "Update posters add announcements" ON public.announcements
  FOR INSERT TO authenticated
  WITH CHECK ((SELECT public.can_post_updates()));

CREATE POLICY "Update posters edit announcements" ON public.announcements
  FOR UPDATE TO authenticated
  USING ((SELECT public.can_post_updates()))
  WITH CHECK ((SELECT public.can_post_updates()));

CREATE POLICY "Update posters delete announcements" ON public.announcements
  FOR DELETE TO authenticated
  USING ((SELECT public.can_post_updates()));

-- C. Family adjustments ------------------------------------------------------

CREATE TABLE public.family_adjustments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  family_id uuid NOT NULL REFERENCES public.families(id) ON DELETE CASCADE,
  kind text NOT NULL CHECK (kind IN ('hotel','food','tshirt')),
  amount numeric(12,2) NOT NULL,
  note text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX family_adjustments_family_id_idx ON public.family_adjustments (family_id);

-- D. Resources (songbook items) ----------------------------------------------

CREATE TABLE public.resources (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  section text NOT NULL CHECK (section IN ('programme','songs','readings','other')),
  title text NOT NULL,
  body text NOT NULL DEFAULT '',
  file_path text,
  file_name text,
  sort integer NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  updated_by text NOT NULL DEFAULT ''
);

-- E. Contributors -------------------------------------------------------------

CREATE TABLE public.contributors (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  guest_name text NOT NULL,
  family text NOT NULL DEFAULT '',
  access_code text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

-- F. Guest sessions: link to a contributor -----------------------------------

ALTER TABLE public.guest_sessions
  ADD COLUMN contributor_id uuid REFERENCES public.contributors(id) ON DELETE SET NULL;
CREATE INDEX guest_sessions_contributor_id_idx ON public.guest_sessions (contributor_id);

-- Grants and row level security (same pattern as the families tables) --------

REVOKE ALL ON TABLE public.family_adjustments, public.resources, public.contributors
  FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE
  ON TABLE public.family_adjustments, public.resources, public.contributors TO authenticated;
GRANT ALL ON TABLE public.family_adjustments, public.resources, public.contributors TO service_role;

ALTER TABLE public.family_adjustments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.resources ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.contributors ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Organisers manage family adjustments" ON public.family_adjustments
  FOR ALL TO authenticated
  USING ((SELECT public.is_organiser()))
  WITH CHECK ((SELECT public.is_organiser()));

CREATE POLICY "Update posters manage resources" ON public.resources
  FOR ALL TO authenticated
  USING ((SELECT public.can_post_updates()))
  WITH CHECK ((SELECT public.can_post_updates()));

CREATE POLICY "Organisers manage contributors" ON public.contributors
  FOR ALL TO authenticated
  USING ((SELECT public.is_organiser()))
  WITH CHECK ((SELECT public.is_organiser()));

-- G. Storage: update posters may manage files under resources/ only -----------

CREATE POLICY "Update posters manage resource files" ON storage.objects
  FOR ALL TO authenticated
  USING (bucket_id = 'wedding-files' AND name LIKE 'resources/%' AND (SELECT public.can_post_updates()))
  WITH CHECK (bucket_id = 'wedding-files' AND name LIKE 'resources/%' AND (SELECT public.can_post_updates()));