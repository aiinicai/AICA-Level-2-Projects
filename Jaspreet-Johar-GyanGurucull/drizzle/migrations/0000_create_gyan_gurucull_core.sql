CREATE TYPE public.app_role AS ENUM ('admin', 'user');
CREATE TYPE public.booking_status AS ENUM ('pending', 'approved', 'rejected');
CREATE TYPE public.purchase_status AS ENUM ('active', 'revoked');

CREATE TABLE public.profiles (
  id uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  email text NOT NULL,
  full_name text,
  created_at timestamptz NOT NULL DEFAULT now()
);
GRANT SELECT, UPDATE ON public.profiles TO authenticated;
GRANT ALL ON public.profiles TO service_role;
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;

CREATE TABLE public.user_roles (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  role public.app_role NOT NULL,
  UNIQUE (user_id, role)
);
GRANT SELECT ON public.user_roles TO authenticated;
GRANT ALL ON public.user_roles TO service_role;
ALTER TABLE public.user_roles ENABLE ROW LEVEL SECURITY;

CREATE OR REPLACE FUNCTION public.has_role(_user_id uuid, _role public.app_role)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT EXISTS (SELECT 1 FROM public.user_roles WHERE user_id = _user_id AND role = _role)
$$;
REVOKE EXECUTE ON FUNCTION public.has_role(uuid, public.app_role) FROM public, anon;
GRANT EXECUTE ON FUNCTION public.has_role(uuid, public.app_role) TO authenticated, service_role;

CREATE POLICY "Users read own profile and admins read all" ON public.profiles FOR SELECT TO authenticated
USING (id = auth.uid() OR public.has_role(auth.uid(), 'admin'));
CREATE POLICY "Users update own profile" ON public.profiles FOR UPDATE TO authenticated
USING (id = auth.uid()) WITH CHECK (id = auth.uid());
CREATE POLICY "Users read own roles and admins read all" ON public.user_roles FOR SELECT TO authenticated
USING (user_id = auth.uid() OR public.has_role(auth.uid(), 'admin'));

CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
  INSERT INTO public.profiles (id, email, full_name)
  VALUES (new.id, coalesce(new.email, ''), nullif(trim(new.raw_user_meta_data ->> 'full_name'), ''))
  ON CONFLICT (id) DO NOTHING;
  INSERT INTO public.user_roles (user_id, role)
  SELECT new.id, CASE WHEN NOT EXISTS (SELECT 1 FROM public.user_roles) THEN 'admin'::public.app_role ELSE 'user'::public.app_role END
  ON CONFLICT DO NOTHING;
  RETURN new;
END;
$$;
CREATE TRIGGER on_auth_user_created AFTER INSERT ON auth.users
FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();

CREATE TABLE public.bookings (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid REFERENCES public.profiles(id) ON DELETE SET NULL,
  name text NOT NULL,
  email text NOT NULL,
  phone text NOT NULL,
  date date NOT NULL,
  start_time time NOT NULL,
  duration_minutes integer NOT NULL CHECK (duration_minutes IN (30, 60)),
  amount integer NOT NULL CHECK (amount IN (500, 1000)),
  payment_ref text,
  status public.booking_status NOT NULL DEFAULT 'pending',
  reject_reason text,
  meet_link text,
  calendar_event_id text,
  admin_notified_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
GRANT SELECT ON public.bookings TO authenticated;
GRANT UPDATE ON public.bookings TO authenticated;
GRANT ALL ON public.bookings TO service_role;
ALTER TABLE public.bookings ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Users read own bookings and admins read all" ON public.bookings FOR SELECT TO authenticated
USING (user_id = auth.uid() OR public.has_role(auth.uid(), 'admin'));
CREATE POLICY "Admins update bookings" ON public.bookings FOR UPDATE TO authenticated
USING (public.has_role(auth.uid(), 'admin')) WITH CHECK (public.has_role(auth.uid(), 'admin'));
CREATE UNIQUE INDEX one_active_booking_per_slot ON public.bookings (date, start_time)
WHERE status IN ('pending', 'approved');
CREATE INDEX bookings_user_idx ON public.bookings(user_id, created_at DESC);

CREATE OR REPLACE FUNCTION public.create_booking(
  p_name text, p_email text, p_phone text, p_date date, p_start_time time,
  p_duration_minutes integer, p_payment_ref text DEFAULT NULL
) RETURNS public.bookings LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE v_booking public.bookings;
BEGIN
  IF nullif(trim(p_name), '') IS NULL OR nullif(trim(p_email), '') IS NULL OR p_phone !~ '^[0-9]{10}$' THEN
    RAISE EXCEPTION 'INVALID_BOOKING_DETAILS';
  END IF;
  IF extract(isodow FROM p_date) NOT IN (2, 3, 4) OR p_date < current_date OR p_date > current_date + 28 THEN
    RAISE EXCEPTION 'INVALID_BOOKING_DATE';
  END IF;
  IF p_duration_minutes NOT IN (30, 60) OR p_start_time < '10:00'::time OR p_start_time > '19:30'::time
     OR extract(minute FROM p_start_time) NOT IN (0, 30) OR (p_duration_minutes = 60 AND p_start_time > '19:00'::time) THEN
    RAISE EXCEPTION 'INVALID_BOOKING_SLOT';
  END IF;
  PERFORM pg_advisory_xact_lock(hashtext(p_date::text));
  IF EXISTS (
    SELECT 1 FROM public.bookings b
    WHERE b.date = p_date AND b.status IN ('pending', 'approved')
      AND b.start_time < (p_start_time + make_interval(mins => p_duration_minutes))
      AND (b.start_time + make_interval(mins => b.duration_minutes)) > p_start_time
  ) THEN RAISE EXCEPTION 'SLOT_UNAVAILABLE'; END IF;
  INSERT INTO public.bookings
    (user_id, name, email, phone, date, start_time, duration_minutes, amount, payment_ref)
  VALUES
    (auth.uid(), trim(p_name), lower(trim(p_email)), trim(p_phone), p_date, p_start_time,
     p_duration_minutes, CASE WHEN p_duration_minutes = 30 THEN 500 ELSE 1000 END, nullif(trim(p_payment_ref), ''))
  RETURNING * INTO v_booking;
  RETURN v_booking;
END;
$$;
REVOKE EXECUTE ON FUNCTION public.create_booking(text, text, text, date, time, integer, text) FROM public;
GRANT EXECUTE ON FUNCTION public.create_booking(text, text, text, date, time, integer, text) TO anon, authenticated, service_role;

CREATE OR REPLACE FUNCTION public.get_booked_slots(p_from date, p_to date)
RETURNS TABLE(booking_date date, start_time time, duration_minutes integer)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT b.date, b.start_time, b.duration_minutes FROM public.bookings b
  WHERE b.date BETWEEN p_from AND p_to AND b.status IN ('pending', 'approved') ORDER BY b.date, b.start_time;
$$;
REVOKE EXECUTE ON FUNCTION public.get_booked_slots(date, date) FROM public;
GRANT EXECUTE ON FUNCTION public.get_booked_slots(date, date) TO anon, authenticated, service_role;

CREATE TABLE public.subscribers (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  email text NOT NULL,
  phone text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
GRANT INSERT ON public.subscribers TO anon, authenticated;
GRANT SELECT ON public.subscribers TO authenticated;
GRANT ALL ON public.subscribers TO service_role;
ALTER TABLE public.subscribers ENABLE ROW LEVEL SECURITY;
CREATE UNIQUE INDEX subscribers_email_unique ON public.subscribers (lower(email));
CREATE UNIQUE INDEX subscribers_phone_unique ON public.subscribers (phone);
CREATE POLICY "Anyone can subscribe" ON public.subscribers FOR INSERT TO anon, authenticated
WITH CHECK (length(trim(name)) > 0 AND email = lower(trim(email)) AND phone ~ '^[0-9]{10}$');
CREATE POLICY "Admins read subscribers" ON public.subscribers FOR SELECT TO authenticated
USING (public.has_role(auth.uid(), 'admin'));

CREATE TABLE public.mcqs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  course text NOT NULL,
  subject text NOT NULL,
  chapter text NOT NULL,
  question text NOT NULL,
  option_a text NOT NULL,
  option_b text NOT NULL,
  option_c text NOT NULL,
  option_d text NOT NULL,
  correct_option text NOT NULL CHECK (correct_option IN ('A', 'B', 'C', 'D')),
  explanation text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (course, subject, chapter, question)
);
GRANT SELECT ON public.mcqs TO authenticated;
GRANT ALL ON public.mcqs TO service_role;
ALTER TABLE public.mcqs ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Admins read MCQ library" ON public.mcqs FOR SELECT TO authenticated
USING (public.has_role(auth.uid(), 'admin'));
CREATE INDEX mcqs_chapter_idx ON public.mcqs(course, subject, chapter);

CREATE TABLE public.mcq_purchases (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  course text NOT NULL,
  amount integer NOT NULL DEFAULT 499 CHECK (amount = 499),
  payment_ref text NOT NULL,
  status public.purchase_status NOT NULL DEFAULT 'active',
  created_at timestamptz NOT NULL DEFAULT now()
);
GRANT SELECT, INSERT ON public.mcq_purchases TO authenticated;
GRANT UPDATE ON public.mcq_purchases TO authenticated;
GRANT ALL ON public.mcq_purchases TO service_role;
ALTER TABLE public.mcq_purchases ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Users read own purchases and admins read all" ON public.mcq_purchases FOR SELECT TO authenticated
USING (user_id = auth.uid() OR public.has_role(auth.uid(), 'admin'));
CREATE POLICY "Users create own course unlock" ON public.mcq_purchases FOR INSERT TO authenticated
WITH CHECK (user_id = auth.uid() AND amount = 499 AND status = 'active' AND length(trim(payment_ref)) >= 4);
CREATE POLICY "Admins update purchases" ON public.mcq_purchases FOR UPDATE TO authenticated
USING (public.has_role(auth.uid(), 'admin')) WITH CHECK (public.has_role(auth.uid(), 'admin'));
CREATE INDEX purchases_user_course_idx ON public.mcq_purchases(user_id, course, status);

CREATE TABLE public.quiz_attempts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid REFERENCES public.profiles(id) ON DELETE SET NULL,
  course text NOT NULL,
  subject text NOT NULL,
  chapter text NOT NULL,
  question_ids uuid[] NOT NULL,
  is_paid boolean NOT NULL DEFAULT false,
  submitted_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now()
);
GRANT ALL ON public.quiz_attempts TO service_role;
ALTER TABLE public.quiz_attempts ENABLE ROW LEVEL SECURITY;

CREATE TABLE public.google_calendar_tokens (
  id integer PRIMARY KEY DEFAULT 1 CHECK (id = 1),
  refresh_token text NOT NULL,
  account_email text,
  updated_at timestamptz NOT NULL DEFAULT now()
);
GRANT ALL ON public.google_calendar_tokens TO service_role;
ALTER TABLE public.google_calendar_tokens ENABLE ROW LEVEL SECURITY;

CREATE TABLE public.calendar_oauth_states (
  state uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  expires_at timestamptz NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
GRANT ALL ON public.calendar_oauth_states TO service_role;
ALTER TABLE public.calendar_oauth_states ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Admins manage update attachments" ON storage.objects FOR ALL TO authenticated
USING (bucket_id = 'subscriber-updates' AND public.has_role(auth.uid(), 'admin'))
WITH CHECK (bucket_id = 'subscriber-updates' AND public.has_role(auth.uid(), 'admin'));
