CREATE TABLE public.staff_push_subscriptions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL,
  endpoint text NOT NULL UNIQUE,
  p256dh text NOT NULL,
  auth text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX staff_push_subscriptions_user_id_idx
  ON public.staff_push_subscriptions (user_id);

REVOKE ALL ON TABLE public.staff_push_subscriptions
  FROM PUBLIC, anon, authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE
  ON TABLE public.staff_push_subscriptions
  TO authenticated;

GRANT ALL ON TABLE public.staff_push_subscriptions
  TO service_role;

ALTER TABLE public.staff_push_subscriptions
  ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Staff read their own push subscriptions"
  ON public.staff_push_subscriptions
  FOR SELECT
  TO authenticated
  USING (
    user_id = (SELECT auth.uid())
    AND (SELECT public.can_post_updates())
  );

CREATE POLICY "Staff add their own push subscriptions"
  ON public.staff_push_subscriptions
  FOR INSERT
  TO authenticated
  WITH CHECK (
    user_id = (SELECT auth.uid())
    AND (SELECT public.can_post_updates())
  );

CREATE POLICY "Staff edit their own push subscriptions"
  ON public.staff_push_subscriptions
  FOR UPDATE
  TO authenticated
  USING (
    user_id = (SELECT auth.uid())
    AND (SELECT public.can_post_updates())
  )
  WITH CHECK (
    user_id = (SELECT auth.uid())
    AND (SELECT public.can_post_updates())
  );

CREATE POLICY "Staff delete their own push subscriptions"
  ON public.staff_push_subscriptions
  FOR DELETE
  TO authenticated
  USING (
    user_id = (SELECT auth.uid())
    AND (SELECT public.can_post_updates())
  );