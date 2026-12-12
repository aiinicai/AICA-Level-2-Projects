CREATE OR REPLACE FUNCTION public.create_booking(p_name text, p_email text, p_phone text, p_date date, p_start_time time without time zone, p_duration_minutes integer, p_payment_ref text DEFAULT NULL::text)
RETURNS bookings
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO 'public'
AS $function$
DECLARE v_booking public.bookings;
BEGIN
  IF nullif(trim(p_name), '') IS NULL OR nullif(trim(p_email), '') IS NULL OR p_phone !~ '^[0-9]{10}$' OR coalesce(trim(p_payment_ref), '') !~ '^[0-9]{12}$' THEN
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
     p_duration_minutes, CASE WHEN p_duration_minutes = 30 THEN 500 ELSE 1000 END, trim(p_payment_ref))
  RETURNING * INTO v_booking;
  RETURN v_booking;
END;
$function$;