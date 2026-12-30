CREATE TABLE public.map_places (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  label text NOT NULL
    CHECK (char_length(label) BETWEEN 1 AND 60),
  note text NOT NULL DEFAULT ''
    CHECK (char_length(note) <= 200),
  x double precision NOT NULL
    CHECK (x BETWEEN 0 AND 100),
  y double precision NOT NULL
    CHECK (y BETWEEN 0 AND 100),
  created_at timestamptz NOT NULL DEFAULT now()
);

REVOKE ALL ON TABLE public.map_places
  FROM PUBLIC, anon, authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE
  ON TABLE public.map_places TO authenticated;

GRANT ALL ON TABLE public.map_places TO service_role;

ALTER TABLE public.map_places ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Organisers manage map places"
  ON public.map_places
  FOR ALL
  TO authenticated
  USING ((SELECT public.is_organiser()))
  WITH CHECK ((SELECT public.is_organiser()));

ALTER TABLE public.events
  ADD COLUMN map_place_id uuid
  REFERENCES public.map_places(id)
  ON DELETE SET NULL;

CREATE INDEX events_map_place_id_idx
  ON public.events (map_place_id);