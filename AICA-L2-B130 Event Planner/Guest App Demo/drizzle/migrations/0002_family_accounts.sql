-- 1. Families
CREATE TABLE public.families (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL UNIQUE,
  access_code text NOT NULL,
  payment_note text NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

-- 2. Family invoices
CREATE TABLE public.family_invoices (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  family_id uuid NOT NULL REFERENCES public.families(id) ON DELETE CASCADE,
  kind text NOT NULL CHECK (kind IN ('hotel','food','tshirt')),
  amount_due numeric(12,2) NOT NULL DEFAULT 0,
  amount_received numeric(12,2) NOT NULL DEFAULT 0,
  note text NOT NULL DEFAULT '',
  file_path text,
  file_name text,
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (family_id, kind)
);
CREATE INDEX family_invoices_family_id_idx ON public.family_invoices (family_id);

-- 3. Guest sessions: link to a family, wrong-code lockout, picked name
ALTER TABLE public.guest_sessions
  ADD COLUMN family_id uuid REFERENCES public.families(id) ON DELETE SET NULL,
  ADD COLUMN code_fails integer NOT NULL DEFAULT 0,
  ADD COLUMN code_locked_until timestamptz,
  ADD COLUMN picked_name text NOT NULL DEFAULT '',
  ADD COLUMN picked_family text NOT NULL DEFAULT '',
  ADD COLUMN picked_at timestamptz;
CREATE INDEX guest_sessions_family_id_idx ON public.guest_sessions (family_id);

-- 4. Grants and row level security
REVOKE ALL ON TABLE public.families, public.family_invoices FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.families, public.family_invoices TO authenticated;
GRANT ALL ON TABLE public.families, public.family_invoices TO service_role;

ALTER TABLE public.families ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.family_invoices ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Organisers manage families" ON public.families
  FOR ALL TO authenticated
  USING ((SELECT public.is_organiser()))
  WITH CHECK ((SELECT public.is_organiser()));

CREATE POLICY "Organisers manage family invoices" ON public.family_invoices
  FOR ALL TO authenticated
  USING ((SELECT public.is_organiser()))
  WITH CHECK ((SELECT public.is_organiser()));

-- 5. Storage rules for the family-files bucket
CREATE POLICY "Organisers manage family files" ON storage.objects
  FOR ALL TO authenticated
  USING (bucket_id = 'family-files' AND (SELECT public.is_organiser()))
  WITH CHECK (bucket_id = 'family-files' AND (SELECT public.is_organiser()));