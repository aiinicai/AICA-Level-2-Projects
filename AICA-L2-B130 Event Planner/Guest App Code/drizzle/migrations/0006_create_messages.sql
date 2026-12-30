CREATE TABLE public.messages (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id uuid NOT NULL
    REFERENCES public.guest_sessions(id) ON DELETE CASCADE,
  guest_name text NOT NULL DEFAULT '',
  family text NOT NULL DEFAULT '',
  from_staff boolean NOT NULL DEFAULT false,
  sender_name text NOT NULL DEFAULT '',
  body text NOT NULL
    CHECK (char_length(body) BETWEEN 1 AND 1000),
  created_at timestamptz NOT NULL DEFAULT now(),
  read_by_staff boolean NOT NULL DEFAULT false,
  read_by_guest boolean NOT NULL DEFAULT false
);

CREATE INDEX messages_session_id_created_at_idx
  ON public.messages (session_id, created_at);

CREATE INDEX messages_from_staff_read_by_staff_idx
  ON public.messages (from_staff, read_by_staff);

REVOKE ALL ON TABLE public.messages
  FROM PUBLIC, anon, authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE
  ON TABLE public.messages TO authenticated;

GRANT ALL ON TABLE public.messages TO service_role;

ALTER TABLE public.messages ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Staff manage messages"
  ON public.messages
  FOR ALL
  TO authenticated
  USING ((SELECT public.can_post_updates()))
  WITH CHECK ((SELECT public.can_post_updates()));