ALTER TABLE public.resources
  ADD COLUMN event_id uuid
  REFERENCES public.events(id) ON DELETE SET NULL;

CREATE INDEX resources_event_id_idx
  ON public.resources (event_id);