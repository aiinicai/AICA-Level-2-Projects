-- 1. Guest photos table
CREATE TABLE public.guest_photos (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  session_id uuid REFERENCES public.guest_sessions(id) ON DELETE SET NULL,
  guest_name text NOT NULL DEFAULT '',
  path text NOT NULL UNIQUE,
  thumb_path text NOT NULL UNIQUE,
  width integer,
  height integer,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX guest_photos_created_at_idx ON public.guest_photos (created_at DESC);
CREATE INDEX guest_photos_session_id_idx ON public.guest_photos (session_id);

REVOKE ALL ON public.guest_photos FROM PUBLIC, anon, authenticated;
GRANT SELECT, DELETE ON public.guest_photos TO authenticated;
GRANT ALL ON public.guest_photos TO service_role;

ALTER TABLE public.guest_photos ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Staff read guest photos"
  ON public.guest_photos FOR SELECT TO authenticated
  USING ((SELECT public.can_post_updates()));

CREATE POLICY "Staff delete guest photos"
  ON public.guest_photos FOR DELETE TO authenticated
  USING ((SELECT public.can_post_updates()));

-- 2. Storage: staff may view and delete files in guest-photos only
CREATE POLICY "Staff read guest photo files"
  ON storage.objects FOR SELECT TO authenticated
  USING (bucket_id = 'guest-photos' AND (SELECT public.can_post_updates()));

CREATE POLICY "Staff delete guest photo files"
  ON storage.objects FOR DELETE TO authenticated
  USING (bucket_id = 'guest-photos' AND (SELECT public.can_post_updates()));

-- 3. Announcement picture
ALTER TABLE public.announcements ADD COLUMN image_path text;

-- 4. Dropbox file-request link
ALTER TABLE public.settings ADD COLUMN photos_link text NOT NULL DEFAULT '';

-- 5. Storage: staff manage announcement pictures in wedding-files under announcements/
CREATE POLICY "Update posters manage announcement files"
  ON storage.objects FOR ALL TO authenticated
  USING (bucket_id = 'wedding-files' AND name LIKE 'announcements/%' AND (SELECT public.can_post_updates()))
  WITH CHECK (bucket_id = 'wedding-files' AND name LIKE 'announcements/%' AND (SELECT public.can_post_updates()));