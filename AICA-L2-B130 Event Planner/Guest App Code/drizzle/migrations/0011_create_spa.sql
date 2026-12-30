CREATE TABLE public.spa (
  id boolean PRIMARY KEY DEFAULT true CHECK (id),
  intro text NOT NULL DEFAULT ''
    CHECK (char_length(intro) <= 600),
  location text NOT NULL DEFAULT ''
    CHECK (char_length(location) <= 200),
  hours text NOT NULL DEFAULT ''
    CHECK (char_length(hours) <= 300),
  contact_name text NOT NULL DEFAULT ''
    CHECK (char_length(contact_name) <= 80),
  contact_phone text NOT NULL DEFAULT ''
    CHECK (char_length(contact_phone) <= 40),
  contact_whatsapp text NOT NULL DEFAULT ''
    CHECK (char_length(contact_whatsapp) <= 40),
  facilities jsonb NOT NULL DEFAULT '[]'::jsonb,
  file_path text NOT NULL DEFAULT '',
  file_name text NOT NULL DEFAULT '',
  updated_at timestamptz NOT NULL DEFAULT now()
);

REVOKE ALL ON TABLE public.spa
  FROM PUBLIC, anon, authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.spa
  TO authenticated;

GRANT ALL ON TABLE public.spa
  TO service_role;

ALTER TABLE public.spa ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Organisers manage spa"
  ON public.spa
  FOR ALL
  TO authenticated
  USING ((SELECT public.is_organiser()))
  WITH CHECK ((SELECT public.is_organiser()));

INSERT INTO public.spa (id) VALUES (true);