ALTER TABLE public.mcq_purchases ADD COLUMN user_email text, ADD COLUMN user_name text, ADD COLUMN upi_reference text, ADD COLUMN access_until timestamptz;
UPDATE public.mcq_purchases p SET user_email = pr.email, user_name = coalesce(pr.full_name, 'Student'), upi_reference = trim(p.payment_ref), access_until = CASE WHEN p.status = 'active' THEN now() + interval '15 days' ELSE NULL END FROM public.profiles pr WHERE pr.id = p.user_id;
ALTER TABLE public.mcq_purchases ALTER COLUMN status SET DEFAULT 'pending';
CREATE UNIQUE INDEX mcq_purchases_upi_reference_unique ON public.mcq_purchases(upi_reference);
CREATE INDEX mcq_purchases_user_created_idx ON public.mcq_purchases(user_id, created_at DESC);
CREATE INDEX mcq_purchases_access_idx ON public.mcq_purchases(user_id, course, status, access_until);
REVOKE INSERT, UPDATE, DELETE ON public.mcq_purchases FROM anon, authenticated;
GRANT SELECT ON public.mcq_purchases TO authenticated;
GRANT ALL ON public.mcq_purchases TO service_role;
DROP POLICY "Users create own course unlock" ON public.mcq_purchases;
DROP POLICY "Admins update purchases" ON public.mcq_purchases;
ALTER POLICY "Users read own purchases and admins read all" ON public.mcq_purchases USING (user_id = (select auth.uid()) OR (select public.has_role((select auth.uid()), 'admin')));
COMMENT ON COLUMN public.mcq_purchases.payment_ref IS 'DEPRECATED for reads: use upi_reference; server writes mirror this field for older deployments.';
CREATE OR REPLACE FUNCTION public.validate_mcq_purchase() RETURNS trigger LANGUAGE plpgsql SET search_path = public AS $$
BEGIN
 IF NEW.amount <> 499 OR NEW.course NOT IN ('CA Inter','CS Executive','CMA Inter') THEN RAISE EXCEPTION 'Invalid MCQ purchase'; END IF;
 IF TG_OP = 'INSERT' AND coalesce(NEW.upi_reference,'') !~ '^[0-9]{12}$' THEN RAISE EXCEPTION 'A 12-digit UPI reference is required'; END IF;
 IF NEW.status = 'active' AND NEW.access_until IS NULL THEN RAISE EXCEPTION 'Active MCQ purchases require access expiry'; END IF;
 RETURN NEW;
END; $$;
CREATE TRIGGER validate_mcq_purchase_before_write BEFORE INSERT OR UPDATE ON public.mcq_purchases FOR EACH ROW EXECUTE FUNCTION public.validate_mcq_purchase();
ALTER TABLE public.quiz_attempts ADD COLUMN question_snapshot jsonb, ADD COLUMN student_name text, ADD COLUMN student_email text, ADD COLUMN guest_token uuid, ADD COLUMN result_data jsonb, ADD COLUMN result_payload jsonb, ADD COLUMN result_notified_at timestamptz;
CREATE TABLE public.mcq_attempts (
 id uuid PRIMARY KEY REFERENCES public.quiz_attempts(id),
 user_id uuid,
 course text NOT NULL,
 subject text NOT NULL,
 chapter text NOT NULL,
 attempt_no integer NOT NULL,
 score integer NOT NULL,
 total integer NOT NULL,
 time_taken_seconds integer NOT NULL DEFAULT 0,
 submitted_at timestamptz NOT NULL DEFAULT now()
);
GRANT SELECT ON public.mcq_attempts TO authenticated;
GRANT ALL ON public.mcq_attempts TO service_role;
ALTER TABLE public.mcq_attempts ENABLE ROW LEVEL SECURITY;
CREATE POLICY "Students read own MCQ attempts" ON public.mcq_attempts FOR SELECT TO authenticated USING (user_id = (select auth.uid()));
CREATE INDEX mcq_attempts_user_submitted_idx ON public.mcq_attempts(user_id, submitted_at DESC);
CREATE INDEX mcq_attempts_chapter_number_idx ON public.mcq_attempts(user_id, course, subject, chapter, attempt_no);
CREATE OR REPLACE FUNCTION public.record_mcq_submission(p_attempt_id uuid, p_score integer, p_total integer, p_time integer, p_result jsonb, p_payload jsonb) RETURNS public.mcq_attempts LANGUAGE plpgsql SET search_path = public AS $$
DECLARE a public.quiz_attempts; r public.mcq_attempts; n integer;
BEGIN
 SELECT * INTO a FROM public.quiz_attempts WHERE id = p_attempt_id FOR UPDATE;
 IF NOT FOUND OR a.submitted_at IS NOT NULL THEN RAISE EXCEPTION 'This quiz has already been submitted or is missing'; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(coalesce(a.user_id::text, a.student_email, a.id::text) || ':' || a.course || ':' || a.subject || ':' || a.chapter,0));
 IF a.user_id IS NOT NULL THEN
 SELECT coalesce(max(attempt_no),0)+1 INTO n FROM public.mcq_attempts WHERE user_id=a.user_id AND course=a.course AND subject=a.subject AND chapter=a.chapter;
 ELSE
 SELECT coalesce(max(m.attempt_no),0)+1 INTO n FROM public.mcq_attempts m JOIN public.quiz_attempts q ON q.id=m.id WHERE m.user_id IS NULL AND q.student_email=a.student_email AND m.course=a.course AND m.subject=a.subject AND m.chapter=a.chapter;
 END IF;
 INSERT INTO public.mcq_attempts(id,user_id,course,subject,chapter,attempt_no,score,total,time_taken_seconds) VALUES(a.id,a.user_id,a.course,a.subject,a.chapter,n,p_score,p_total,greatest(0,p_time)) RETURNING * INTO r;
 UPDATE public.quiz_attempts SET submitted_at=r.submitted_at, result_data=p_result || jsonb_build_object('attemptNo',n,'timeTakenSeconds',r.time_taken_seconds,'submittedAt',r.submitted_at), result_payload=p_payload || jsonb_build_object('attempt_no',n,'time_taken_seconds',r.time_taken_seconds,'submitted_at',r.submitted_at) WHERE id=a.id;
 RETURN r;
END; $$;
REVOKE EXECUTE ON FUNCTION public.record_mcq_submission(uuid,integer,integer,integer,jsonb,jsonb) FROM public, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.record_mcq_submission(uuid,integer,integer,integer,jsonb,jsonb) TO service_role;