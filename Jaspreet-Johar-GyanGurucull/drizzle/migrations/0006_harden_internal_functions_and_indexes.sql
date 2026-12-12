REVOKE EXECUTE ON FUNCTION public.handle_new_user() FROM public, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.handle_new_user() TO service_role;

CREATE INDEX calendar_oauth_states_user_idx ON public.calendar_oauth_states(user_id);
CREATE INDEX quiz_attempts_user_idx ON public.quiz_attempts(user_id);

CREATE POLICY "No browser access to quiz attempts" ON public.quiz_attempts FOR ALL TO anon, authenticated
USING (false) WITH CHECK (false);
CREATE POLICY "No browser access to Google tokens" ON public.google_calendar_tokens FOR ALL TO anon, authenticated
USING (false) WITH CHECK (false);
CREATE POLICY "No browser access to OAuth states" ON public.calendar_oauth_states FOR ALL TO anon, authenticated
USING (false) WITH CHECK (false);

COMMENT ON FUNCTION public.create_booking(text, text, text, date, time, integer, text) IS 'Intentionally public: validates and atomically creates visitor bookings without exposing existing booking details.';
COMMENT ON FUNCTION public.get_booked_slots(date, date) IS 'Intentionally public: returns only dates, times and durations needed to disable booked slots.';
COMMENT ON FUNCTION public.has_role(uuid, public.app_role) IS 'Intentionally available to authenticated roles because RLS policies use it for server-enforced role checks.';