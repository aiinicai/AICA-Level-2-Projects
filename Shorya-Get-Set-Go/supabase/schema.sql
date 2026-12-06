-- ============================================================================
-- SHORYA – GET SET GO!
-- Complete Relational PostgreSQL / Supabase Database Schema
-- 12 Core Tables + Automatic 9-Activity Trigger + Indexes + RLS Policies
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ============================================================================
-- 1. STUDENTS
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.students (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  auth_user_id UUID UNIQUE REFERENCES auth.users(id) ON DELETE CASCADE,
  full_name TEXT NOT NULL,
  email TEXT NOT NULL DEFAULT '',
  class_name TEXT NOT NULL DEFAULT 'Class 11',
  board TEXT NOT NULL DEFAULT 'CBSE',
  school_name TEXT DEFAULT '',
  active_session_code TEXT NOT NULL DEFAULT '2026-27',
  primary_exam_name TEXT NOT NULL DEFAULT 'CBSE Class 11 Annual Examination',
  primary_exam_date DATE NOT NULL DEFAULT '2027-01-31',
  daily_target_hours NUMERIC(4,2) NOT NULL DEFAULT 5.00,
  avatar_url TEXT DEFAULT '/assets/aistudio/Shorya_-_Photo_5a7da421.jpg',
  has_completed_setup BOOLEAN NOT NULL DEFAULT false,
  activity_weights JSONB NOT NULL DEFAULT '{
    "reading": 15,
    "understanding": 15,
    "notes": 10,
    "revision_1": 10,
    "revision_2": 10,
    "revision_3": 10,
    "question_practice": 10,
    "ncert_exercises": 10,
    "mock_test": 10
  }'::jsonb,
  revision_intervals JSONB NOT NULL DEFAULT '{"revision1Days": 1, "revision2Days": 7, "revision3Days": 21}'::jsonb,
  notifications_enabled BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================================================================
-- 2. ACADEMIC SESSIONS
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.academic_sessions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  session_code TEXT NOT NULL,
  start_date DATE NOT NULL,
  end_date DATE NOT NULL,
  is_active BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE(student_id, session_code)
);

-- ============================================================================
-- 3. SUBJECTS (Standard CBSE Class 11 Catalog + Student Custom Subjects)
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.subjects (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  stream TEXT NOT NULL CHECK (stream IN ('Science', 'Commerce', 'Languages', 'Other')),
  default_textbook TEXT NOT NULL DEFAULT '',
  color_hex TEXT NOT NULL DEFAULT '#1D4ED8',
  is_system BOOLEAN NOT NULL DEFAULT true,
  created_by_student_id UUID REFERENCES public.students(id) ON DELETE CASCADE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Seed standard CBSE Class 11 Subject Catalogue (NO chapters seeded automatically)
INSERT INTO public.subjects (id, code, name, stream, default_textbook, color_hex, is_system) VALUES
  ('11111111-1111-4111-8111-000000000001', 'PHY', 'Physics', 'Science', 'NCERT Physics Part I & II (Class XI)', '#1D4ED8', true),
  ('11111111-1111-4111-8111-000000000002', 'CHE', 'Chemistry', 'Science', 'NCERT Chemistry Part I & II (Class XI)', '#0F766E', true),
  ('11111111-1111-4111-8111-000000000003', 'MAT', 'Mathematics', 'Science', 'NCERT Mathematics (Class XI)', '#B45309', true),
  ('11111111-1111-4111-8111-000000000004', 'BIO', 'Biology', 'Science', 'NCERT Biology (Class XI)', '#15803D', true),
  ('11111111-1111-4111-8111-000000000005', 'CS',  'Computer Science', 'Science', 'NCERT Computer Science (Class XI)', '#4338CA', true),
  ('11111111-1111-4111-8111-000000000006', 'ENG', 'English Core', 'Languages', 'Hornbill & Snapshots (Class XI)', '#334155', true),
  ('11111111-1111-4111-8111-000000000007', 'HIN', 'Hindi Core', 'Languages', 'Aroh & Vitan (Class XI)', '#7C2D12', true),
  ('11111111-1111-4111-8111-000000000008', 'ACC', 'Accountancy', 'Commerce', 'NCERT Financial Accounting Part I & II', '#0369A1', true),
  ('11111111-1111-4111-8111-000000000009', 'BST', 'Business Studies', 'Commerce', 'NCERT Business Studies (Class XI)', '#6D28D9', true),
  ('11111111-1111-4111-8111-000000000010', 'ECO', 'Economics', 'Commerce', 'Statistics for Economics & Indian Economic Development', '#0D9488', true),
  ('11111111-1111-4111-8111-000000000011', 'IP',  'Informatics Practices', 'Commerce', 'NCERT Informatics Practices (Class XI)', '#4F46E5', true),
  ('11111111-1111-4111-8111-000000000012', 'PED', 'Physical Education', 'Other', 'CBSE Health & Physical Education (Class XI)', '#B91C1C', true)
ON CONFLICT (code) DO UPDATE SET
  name = EXCLUDED.name,
  stream = EXCLUDED.stream,
  default_textbook = EXCLUDED.default_textbook,
  color_hex = EXCLUDED.color_hex;

-- ============================================================================
-- 4. STUDENT SUBJECTS (Per-student active combination per academic session)
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.student_subjects (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  subject_id UUID NOT NULL REFERENCES public.subjects(id) ON DELETE CASCADE,
  academic_session TEXT NOT NULL DEFAULT '2026-27',
  custom_name TEXT,
  custom_textbook TEXT,
  color_hex TEXT NOT NULL DEFAULT '#1D4ED8',
  is_active BOOLEAN NOT NULL DEFAULT true,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE(student_id, subject_id, academic_session)
);

-- ============================================================================
-- 5. CHAPTERS (Verified / Imported / Manually Added Chapters)
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.chapters (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  subject_id UUID NOT NULL REFERENCES public.subjects(id) ON DELETE CASCADE,
  chapter_code TEXT NOT NULL,
  chapter_number INTEGER NOT NULL CHECK (chapter_number > 0),
  chapter_name TEXT NOT NULL,
  textbook_name TEXT NOT NULL,
  academic_session TEXT NOT NULL DEFAULT '2026-27',
  syllabus_status TEXT NOT NULL DEFAULT 'included' CHECK (syllabus_status IN ('included', 'excluded', 'optional')),
  is_sample_record BOOLEAN NOT NULL DEFAULT false,
  is_verified BOOLEAN NOT NULL DEFAULT true,
  source_type TEXT NOT NULL DEFAULT 'official_cbse' CHECK (source_type IN ('official_cbse', 'custom', 'demo')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE(student_id, chapter_code, academic_session)
);

-- ============================================================================
-- 6. TOPICS & SUBTOPICS
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.topics (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  chapter_id UUID NOT NULL REFERENCES public.chapters(id) ON DELETE CASCADE,
  topic_name TEXT NOT NULL,
  subtopics TEXT[] NOT NULL DEFAULT '{}',
  order_index INTEGER NOT NULL DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================================================================
-- 7. STUDY ACTIVITIES (Canonical 9 Preparation Activities)
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.study_activities (
  key TEXT PRIMARY KEY,
  label TEXT NOT NULL,
  sort_order INTEGER NOT NULL,
  default_weightage NUMERIC(5,2) NOT NULL
);

INSERT INTO public.study_activities (key, label, sort_order, default_weightage) VALUES
  ('reading', 'Reading', 1, 15),
  ('understanding', 'Understanding', 2, 15),
  ('notes', 'Notes Preparation', 3, 10),
  ('revision_1', 'First Revision', 4, 10),
  ('revision_2', 'Second Revision', 5, 10),
  ('revision_3', 'Third Revision', 6, 10),
  ('question_practice', 'Question Practice', 7, 10),
  ('ncert_exercises', 'NCERT Exercises', 8, 10),
  ('mock_test', 'Mock Test', 9, 10)
ON CONFLICT (key) DO NOTHING;

-- ============================================================================
-- 8. CHAPTER PROGRESS (9 Separate Relational Rows Per Chapter)
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.chapter_progress (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  chapter_id UUID NOT NULL REFERENCES public.chapters(id) ON DELETE CASCADE,
  activity_key TEXT NOT NULL REFERENCES public.study_activities(key) ON DELETE RESTRICT,
  status TEXT NOT NULL DEFAULT 'not_started' CHECK (status IN ('not_started', 'in_progress', 'completed')),
  start_date DATE,
  completion_date DATE,
  time_spent_minutes INTEGER NOT NULL DEFAULT 0 CHECK (time_spent_minutes >= 0),
  remarks TEXT NOT NULL DEFAULT '',
  last_updated TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE(student_id, chapter_id, activity_key)
);

-- ============================================================================
-- 9. DAILY STUDY LOGS / TARGETS
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.daily_study_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  study_date DATE NOT NULL,
  subject_id UUID NOT NULL REFERENCES public.subjects(id) ON DELETE CASCADE,
  chapter_id UUID REFERENCES public.chapters(id) ON DELETE SET NULL,
  activity_key TEXT NOT NULL REFERENCES public.study_activities(key) ON DELETE RESTRICT,
  target_minutes INTEGER NOT NULL DEFAULT 45 CHECK (target_minutes > 0),
  actual_minutes INTEGER NOT NULL DEFAULT 0 CHECK (actual_minutes >= 0),
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'completed', 'missed', 'rescheduled')),
  notes TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================================================================
-- 10. REVISION SCHEDULE
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.revision_schedule (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  chapter_id UUID NOT NULL REFERENCES public.chapters(id) ON DELETE CASCADE,
  subject_id UUID NOT NULL REFERENCES public.subjects(id) ON DELETE CASCADE,
  revision_number INTEGER NOT NULL CHECK (revision_number IN (1, 2, 3)),
  scheduled_date DATE NOT NULL,
  completed_date DATE,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'completed')),
  notes TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE(student_id, chapter_id, revision_number)
);

-- ============================================================================
-- 11. MOCK TEST RECORDS
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.mock_test_records (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  subject_id UUID NOT NULL REFERENCES public.subjects(id) ON DELETE CASCADE,
  chapter_id UUID REFERENCES public.chapters(id) ON DELETE SET NULL,
  test_title TEXT NOT NULL,
  test_date DATE NOT NULL,
  max_marks NUMERIC(6,2) NOT NULL CHECK (max_marks > 0),
  marks_obtained NUMERIC(6,2) NOT NULL CHECK (marks_obtained >= 0),
  time_taken_minutes INTEGER NOT NULL DEFAULT 0 CHECK (time_taken_minutes >= 0),
  mistakes TEXT NOT NULL DEFAULT '',
  weak_topics TEXT[] NOT NULL DEFAULT '{}',
  follow_up_revision_required BOOLEAN NOT NULL DEFAULT false,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================================================================
-- 12. EXAMINATION SCHEDULE
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.examination_schedule (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  student_id UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
  academic_session TEXT NOT NULL DEFAULT '2026-27',
  exam_name TEXT NOT NULL,
  exam_date DATE NOT NULL,
  subject_id UUID REFERENCES public.subjects(id) ON DELETE SET NULL,
  is_primary_target BOOLEAN NOT NULL DEFAULT false,
  notes TEXT NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================================================================
-- TRIGGERS: UPDATED_AT & AUTOMATIC 9-ACTIVITY CREATION PER CHAPTER
-- ============================================================================
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
  NEW.updated_at = now();
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_students_updated_at ON public.students;
CREATE TRIGGER trg_students_updated_at BEFORE UPDATE ON public.students
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_student_subjects_updated_at ON public.student_subjects;
CREATE TRIGGER trg_student_subjects_updated_at BEFORE UPDATE ON public.student_subjects
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_chapters_updated_at ON public.chapters;
CREATE TRIGGER trg_chapters_updated_at BEFORE UPDATE ON public.chapters
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_topics_updated_at ON public.topics;
CREATE TRIGGER trg_topics_updated_at BEFORE UPDATE ON public.topics
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_daily_study_logs_updated_at ON public.daily_study_logs;
CREATE TRIGGER trg_daily_study_logs_updated_at BEFORE UPDATE ON public.daily_study_logs
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_revision_schedule_updated_at ON public.revision_schedule;
CREATE TRIGGER trg_revision_schedule_updated_at BEFORE UPDATE ON public.revision_schedule
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Automatically seed 9 separate chapter_progress rows whenever a chapter is inserted
CREATE OR REPLACE FUNCTION public.create_default_chapter_progress()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
  INSERT INTO public.chapter_progress (student_id, chapter_id, activity_key, status, time_spent_minutes, remarks)
  SELECT NEW.student_id, NEW.id, sa.key, 'not_started', 0, ''
  FROM public.study_activities sa
  ON CONFLICT (student_id, chapter_id, activity_key) DO NOTHING;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_chapters_seed_activities ON public.chapters;
CREATE TRIGGER trg_chapters_seed_activities
  AFTER INSERT ON public.chapters
  FOR EACH ROW EXECUTE FUNCTION public.create_default_chapter_progress();

-- ============================================================================
-- INDEXES FOR FAST QUERIES
-- ============================================================================
CREATE INDEX IF NOT EXISTS idx_student_subjects_student ON public.student_subjects(student_id, academic_session);
CREATE INDEX IF NOT EXISTS idx_chapters_student_subject ON public.chapters(student_id, subject_id);
CREATE INDEX IF NOT EXISTS idx_topics_chapter ON public.topics(chapter_id);
CREATE INDEX IF NOT EXISTS idx_chapter_progress_chapter ON public.chapter_progress(chapter_id);
CREATE INDEX IF NOT EXISTS idx_daily_logs_student_date ON public.daily_study_logs(student_id, study_date);
CREATE INDEX IF NOT EXISTS idx_revision_student_date ON public.revision_schedule(student_id, scheduled_date);
CREATE INDEX IF NOT EXISTS idx_mock_tests_student_date ON public.mock_test_records(student_id, test_date);
CREATE INDEX IF NOT EXISTS idx_exam_schedule_student ON public.examination_schedule(student_id, exam_date);

-- ============================================================================
-- ROW LEVEL SECURITY (RLS) POLICIES
-- ============================================================================
ALTER TABLE public.students ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.academic_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.subjects ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.student_subjects ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.chapters ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.topics ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.study_activities ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.chapter_progress ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.daily_study_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.revision_schedule ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.mock_test_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.examination_schedule ENABLE ROW LEVEL SECURITY;

-- Reference tables
DROP POLICY IF EXISTS "Subjects readable by authenticated users" ON public.subjects;
CREATE POLICY "Subjects readable by authenticated users" ON public.subjects
  FOR SELECT TO authenticated
  USING (
    is_system = true
    OR created_by_student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid())
  );

DROP POLICY IF EXISTS "Students insert custom subjects" ON public.subjects;
CREATE POLICY "Students insert custom subjects" ON public.subjects
  FOR INSERT TO authenticated
  WITH CHECK (
    is_system = false
    AND created_by_student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid())
  );

DROP POLICY IF EXISTS "Students update own custom subjects" ON public.subjects;
CREATE POLICY "Students update own custom subjects" ON public.subjects
  FOR UPDATE TO authenticated
  USING (
    is_system = false
    AND created_by_student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid())
  )
  WITH CHECK (
    is_system = false
    AND created_by_student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid())
  );

DROP POLICY IF EXISTS "Students delete own custom subjects" ON public.subjects;
CREATE POLICY "Students delete own custom subjects" ON public.subjects
  FOR DELETE TO authenticated
  USING (
    is_system = false
    AND created_by_student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid())
  );

DROP POLICY IF EXISTS "Study activities readable by authenticated users" ON public.study_activities;
CREATE POLICY "Study activities readable by authenticated users" ON public.study_activities
  FOR SELECT TO authenticated USING (true);

-- Student profile policies
DROP POLICY IF EXISTS "Students view own profile" ON public.students;
CREATE POLICY "Students view own profile" ON public.students
  FOR SELECT TO authenticated USING (auth.uid() = auth_user_id);

DROP POLICY IF EXISTS "Students insert own profile" ON public.students;
CREATE POLICY "Students insert own profile" ON public.students
  FOR INSERT TO authenticated WITH CHECK (auth.uid() = auth_user_id);

DROP POLICY IF EXISTS "Students update own profile" ON public.students;
CREATE POLICY "Students update own profile" ON public.students
  FOR UPDATE TO authenticated
  USING (auth.uid() = auth_user_id)
  WITH CHECK (auth.uid() = auth_user_id);

DROP POLICY IF EXISTS "Students delete own profile" ON public.students;
CREATE POLICY "Students delete own profile" ON public.students
  FOR DELETE TO authenticated USING (auth.uid() = auth_user_id);

-- Student-scoped child table policies
DROP POLICY IF EXISTS "Own academic_sessions" ON public.academic_sessions;
CREATE POLICY "Own academic_sessions" ON public.academic_sessions
  FOR ALL TO authenticated
  USING (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()))
  WITH CHECK (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()));

DROP POLICY IF EXISTS "Own student_subjects" ON public.student_subjects;
CREATE POLICY "Own student_subjects" ON public.student_subjects
  FOR ALL TO authenticated
  USING (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()))
  WITH CHECK (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()));

DROP POLICY IF EXISTS "Own chapters" ON public.chapters;
CREATE POLICY "Own chapters" ON public.chapters
  FOR ALL TO authenticated
  USING (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()))
  WITH CHECK (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()));

DROP POLICY IF EXISTS "Own topics" ON public.topics;
CREATE POLICY "Own topics" ON public.topics
  FOR ALL TO authenticated
  USING (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()))
  WITH CHECK (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()));

DROP POLICY IF EXISTS "Own chapter_progress" ON public.chapter_progress;
CREATE POLICY "Own chapter_progress" ON public.chapter_progress
  FOR ALL TO authenticated
  USING (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()))
  WITH CHECK (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()));

DROP POLICY IF EXISTS "Own daily_study_logs" ON public.daily_study_logs;
CREATE POLICY "Own daily_study_logs" ON public.daily_study_logs
  FOR ALL TO authenticated
  USING (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()))
  WITH CHECK (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()));

DROP POLICY IF EXISTS "Own revision_schedule" ON public.revision_schedule;
CREATE POLICY "Own revision_schedule" ON public.revision_schedule
  FOR ALL TO authenticated
  USING (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()))
  WITH CHECK (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()));

DROP POLICY IF EXISTS "Own mock_test_records" ON public.mock_test_records;
CREATE POLICY "Own mock_test_records" ON public.mock_test_records
  FOR ALL TO authenticated
  USING (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()))
  WITH CHECK (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()));

DROP POLICY IF EXISTS "Own examination_schedule" ON public.examination_schedule;
CREATE POLICY "Own examination_schedule" ON public.examination_schedule
  FOR ALL TO authenticated
  USING (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()))
  WITH CHECK (student_id IN (SELECT id FROM public.students WHERE auth_user_id = auth.uid()));

-- ============================================================================
-- TABLE PERMISSIONS & GRANTS FOR AUTHENTICATED & ANON ROLES
-- ============================================================================
GRANT USAGE ON SCHEMA public TO anon, authenticated;

GRANT SELECT ON public.subjects TO anon, authenticated;
GRANT SELECT ON public.study_activities TO anon, authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO authenticated;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO authenticated;

-- ============================================================================
-- IDEMPOTENT BACKFILL: SEED MISSING CHAPTER PROGRESS RECORDS
-- ============================================================================
DO $$
DECLARE
  r RECORD;
  sa RECORD;
BEGIN
  FOR r IN SELECT id, student_id FROM public.chapters LOOP
    FOR sa IN SELECT key FROM public.study_activities LOOP
      INSERT INTO public.chapter_progress (student_id, chapter_id, activity_key, status, time_spent_minutes, remarks)
      VALUES (r.student_id, r.id, sa.key, 'not_started', 0, '')
      ON CONFLICT (student_id, chapter_id, activity_key) DO NOTHING;
    END LOOP;
  END LOOP;
END $$;

