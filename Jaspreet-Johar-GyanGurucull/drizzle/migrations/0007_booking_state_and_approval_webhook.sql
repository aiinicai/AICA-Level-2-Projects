ALTER TABLE public.bookings ADD COLUMN state text;
ALTER TABLE public.bookings ADD COLUMN approval_webhook_sent_at timestamptz;
ALTER TABLE public.bookings ADD CONSTRAINT bookings_state_valid CHECK (state IS NULL OR state = ANY (ARRAY['Andhra Pradesh','Arunachal Pradesh','Assam','Bihar','Chhattisgarh','Goa','Gujarat','Haryana','Himachal Pradesh','Jharkhand','Karnataka','Kerala','Madhya Pradesh','Maharashtra','Manipur','Meghalaya','Mizoram','Nagaland','Odisha','Punjab','Rajasthan','Sikkim','Tamil Nadu','Telangana','Tripura','Uttar Pradesh','Uttarakhand','West Bengal','Andaman and Nicobar Islands','Chandigarh','Dadra and Nagar Haveli and Daman and Diu','Delhi','Jammu and Kashmir','Ladakh','Lakshadweep','Puducherry']::text[]));
CREATE OR REPLACE FUNCTION public.create_booking_with_state(p_name text, p_email text, p_phone text, p_date date, p_start_time time, p_duration_minutes integer, p_state text, p_payment_ref text DEFAULT NULL)
RETURNS public.bookings LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE v_booking public.bookings;
BEGIN
  IF p_state IS NULL OR NOT (p_state = ANY (ARRAY['Andhra Pradesh','Arunachal Pradesh','Assam','Bihar','Chhattisgarh','Goa','Gujarat','Haryana','Himachal Pradesh','Jharkhand','Karnataka','Kerala','Madhya Pradesh','Maharashtra','Manipur','Meghalaya','Mizoram','Nagaland','Odisha','Punjab','Rajasthan','Sikkim','Tamil Nadu','Telangana','Tripura','Uttar Pradesh','Uttarakhand','West Bengal','Andaman and Nicobar Islands','Chandigarh','Dadra and Nagar Haveli and Daman and Diu','Delhi','Jammu and Kashmir','Ladakh','Lakshadweep','Puducherry']::text[])) THEN
    RAISE EXCEPTION 'INVALID_BOOKING_STATE';
  END IF;
  v_booking := public.create_booking(p_name, p_email, p_phone, p_date, p_start_time, p_duration_minutes, p_payment_ref);
  UPDATE public.bookings SET state = p_state WHERE id = v_booking.id RETURNING * INTO v_booking;
  RETURN v_booking;
END;
$$;
REVOKE EXECUTE ON FUNCTION public.create_booking_with_state(text,text,text,date,time,integer,text,text) FROM public;
GRANT EXECUTE ON FUNCTION public.create_booking_with_state(text,text,text,date,time,integer,text,text) TO anon,authenticated,service_role;
REVOKE EXECUTE ON FUNCTION public.create_booking(text,text,text,date,time,integer,text) FROM anon,authenticated;
COMMENT ON FUNCTION public.create_booking_with_state(text,text,text,date,time,integer,text,text) IS 'Public booking creation with required validated Indian state; delegates slot locking and pricing atomically to the internal booking creator.';
COMMENT ON FUNCTION public.create_booking(text,text,text,date,time,integer,text) IS 'Internal slot-locking helper; visitors must use create_booking_with_state to supply a valid state.';