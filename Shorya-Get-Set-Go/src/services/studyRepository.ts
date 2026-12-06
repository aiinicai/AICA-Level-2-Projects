import {
  CBSE_CLASS_11_SUBJECT_CATALOG,
  CONFIRMED_ACTIVE_SUBJECT_CODES,
  CONFIRMED_COMBINATION_KEY,
  CONFIRMED_SYLLABUS_IMPORT_KEY,
  createCleanWorkspaceState,
  createOptionalDemoWorkspaceState,
  SUBJECT_ID_BY_CODE,
} from '../data/sampleData';
import {
  getSyllabusEntryByCode,
  resolveChapterClassification,
  resolveChapterItemRole,
} from '../data/verifiedSyllabus2026_27';
import {
  ActivityKey,
  ActivityRecord,
  ActivityStatus,
  AppWorkspaceState,
  Chapter,
  ChapterProgressMap,
  StudentSubject,
  SyllabusStatus,
} from '../types/study';
import { buildVerifiedChaptersForImport } from '../utils/exportReports';
import {
  ACTIVITY_DEFINITIONS,
  createEmptyProgressMap,
  DEFAULT_ACTIVITY_WEIGHTS,
  generateUUID,
  getTodayISO,
  isValidUUID,
} from '../utils/scoreEngine';
import { getStoredThemePreference, isValidThemePreference } from '../utils/theme';
import { getSupabaseClient, isSupabaseConfigured } from './supabaseClient';

export const STORAGE_KEY = 'shorya_get_set_go_workspace_v1';

/**
 * Performs a controlled, non-destructive import of the approved CBSE Class XI (2026-27)
 * syllabus into the workspace:
 * - Marks PHY, CHE, MAT, CS, ENG as active and keeps other catalog subjects inactive (unless disabled).
 * - Preserves all existing chapters, IDs, topics, and 9-activity progress records untouched.
 * - Backfills missing classification / itemRole / unitOrSection / marksNote metadata on matching codes.
 * - Appends only missing verified items, each with 9 independent ActivityRecord entries.
 */
export function applyControlledSyllabusImport(
  state: AppWorkspaceState,
  options?: { force?: boolean; activateConfirmedSubjects?: boolean }
): AppWorkspaceState {
  if (!options?.force && state.confirmedSyllabusImportKey === CONFIRMED_SYLLABUS_IMPORT_KEY) {
    return state;
  }

  const confirmedSet = new Set<string>(CONFIRMED_ACTIVE_SUBJECT_CODES);
  const shouldActivateConfirmed = options?.activateConfirmedSubjects ?? true;

  const existingSubjectCodes = new Set(state.subjects.map((s) => s.code));
  const nextSubjects: StudentSubject[] = state.subjects.map((sub) => {
    if (!shouldActivateConfirmed) return sub;
    if (sub.isSystem || Boolean(SUBJECT_ID_BY_CODE[sub.code])) {
      return {
        ...sub,
        isActive: confirmedSet.has(sub.code),
        academicSession: sub.academicSession || '2026-27',
      };
    }
    return sub;
  });

  for (const cat of CBSE_CLASS_11_SUBJECT_CATALOG) {
    if (!existingSubjectCodes.has(cat.code)) {
      nextSubjects.push({
        id: cat.id,
        code: cat.code,
        name: cat.name,
        stream: cat.stream,
        textbookName: cat.defaultTextbook,
        colorHex: cat.colorHex,
        isActive: shouldActivateConfirmed ? confirmedSet.has(cat.code) : false,
        isSystem: true,
        academicSession: state.profile.academicSession || '2026-27',
      });
    }
  }

  const verifiedChapters = buildVerifiedChaptersForImport(
    nextSubjects,
    state.profile.academicSession || '2026-27'
  );
  const verifiedByCode = new Map(
    verifiedChapters.map((vc) => [vc.chapterCode.trim().toUpperCase(), vc])
  );

  const existingByCode = new Set<string>();
  const preservedChapters = state.chapters.map((ch) => {
    const normCode = ch.chapterCode.trim().toUpperCase();
    existingByCode.add(normCode);
    const matched = verifiedByCode.get(normCode);
    if (!matched) {
      return {
        ...ch,
        sourceType: ch.sourceType ?? (ch.isSampleRecord ? 'demo' : 'custom'),
      };
    }
    return {
      ...ch,
      classification: ch.classification ?? matched.classification,
      itemRole: ch.itemRole ?? matched.itemRole,
      unitOrSection: ch.unitOrSection ?? matched.unitOrSection,
      marksNote: ch.marksNote ?? matched.marksNote,
      sourceType: ch.sourceType ?? 'official_cbse',
    };
  });

  const missingVerifiedChapters = verifiedChapters.filter(
    (vc) => !existingByCode.has(vc.chapterCode.trim().toUpperCase())
  );

  return {
    ...state,
    confirmedCombinationKey: CONFIRMED_COMBINATION_KEY,
    confirmedSyllabusImportKey: CONFIRMED_SYLLABUS_IMPORT_KEY,
    subjects: nextSubjects,
    chapters: [...preservedChapters, ...missingVerifiedChapters],
  };
}

/**
 * Safely migrates any existing v1/v2 saved workspace to schemaVersion 2
 * with valid UUIDs on every subject, chapter, topic, target, revision, mock test,
 * and all 9 independent ActivityRecord rows per chapter.
 * Never deletes or overwrites existing student progress.
 */
export function migrateWorkspaceState(rawInput: unknown): AppWorkspaceState {
  const clean = createCleanWorkspaceState();
  if (!rawInput || typeof rawInput !== 'object') {
    return applyControlledSyllabusImport(clean);
  }

  const raw = rawInput as Partial<AppWorkspaceState>;
  const today = getTodayISO();

  const shouldApplyConfirmedCombo = raw.confirmedCombinationKey !== CONFIRMED_COMBINATION_KEY;
  const confirmedSet = new Set<string>(CONFIRMED_ACTIVE_SUBJECT_CODES);

  // 1. Migrate Profile safely
  const profileId = isValidUUID(raw.profile?.id) ? raw.profile!.id : generateUUID();
  const savedTheme = isValidThemePreference(raw.profile?.themePreference)
    ? raw.profile!.themePreference!
    : getStoredThemePreference();
  const profile = {
    ...clean.profile,
    ...(raw.profile ?? {}),
    id: profileId,
    className: shouldApplyConfirmedCombo ? 'Class 11' : raw.profile?.className || clean.profile.className,
    board: shouldApplyConfirmedCombo ? 'CBSE' : raw.profile?.board || clean.profile.board,
    academicSession: shouldApplyConfirmedCombo
      ? '2026-27'
      : raw.profile?.academicSession || clean.profile.academicSession,
    hasCompletedSetup: shouldApplyConfirmedCombo ? true : Boolean(raw.profile?.hasCompletedSetup),
    themePreference: savedTheme,
    activityWeights: {
      ...DEFAULT_ACTIVITY_WEIGHTS,
      ...(raw.profile?.activityWeights ?? {}),
    },
    revisionIntervals: {
      ...clean.profile.revisionIntervals,
      ...(raw.profile?.revisionIntervals ?? {}),
    },
  };

  // 2. Migrate Subjects safely (preserve catalog & custom subjects; activate confirmed 5 on combination upgrade)
  const rawSubjects = Array.isArray(raw.subjects) ? raw.subjects : clean.subjects;
  const subjectCodeToId = new Map<string, string>();
  const migratedSubjects: StudentSubject[] = rawSubjects.map((sub) => {
    const id = isValidUUID(sub.id)
      ? sub.id
      : SUBJECT_ID_BY_CODE[sub.code] ?? generateUUID();
    subjectCodeToId.set(sub.code, id);
    return {
      ...sub,
      id,
      isActive: shouldApplyConfirmedCombo ? confirmedSet.has(sub.code) : Boolean(sub.isActive),
      isSystem: sub.isSystem ?? Boolean(SUBJECT_ID_BY_CODE[sub.code]),
      academicSession: shouldApplyConfirmedCombo
        ? '2026-27'
        : sub.academicSession || profile.academicSession,
    };
  });

  // Ensure standard CBSE Class 11 subjects exist in catalog if missing
  for (const cat of CBSE_CLASS_11_SUBJECT_CATALOG) {
    if (!subjectCodeToId.has(cat.code)) {
      subjectCodeToId.set(cat.code, cat.id);
      migratedSubjects.push({
        id: cat.id,
        code: cat.code,
        name: cat.name,
        stream: cat.stream,
        textbookName: cat.defaultTextbook,
        colorHex: cat.colorHex,
        isActive: shouldApplyConfirmedCombo ? confirmedSet.has(cat.code) : false,
        isSystem: true,
        academicSession: profile.academicSession,
      });
    }
  }

  // 3. Migrate Chapters & guarantee 9 separate ActivityRecords per chapter
  const chapterOldIdToNewId = new Map<string, string>();
  const rawChapters = Array.isArray(raw.chapters) ? raw.chapters : [];

  const migratedChapters: Chapter[] = rawChapters.map((ch) => {
    const newChapterId = isValidUUID(ch.id) ? ch.id : generateUUID();
    chapterOldIdToNewId.set(ch.id, newChapterId);
    const subjectId = isValidUUID(ch.subjectId)
      ? ch.subjectId
      : subjectCodeToId.get(ch.subjectCode) ?? generateUUID();

    const baseProgress = createEmptyProgressMap(newChapterId, today);
    const mergedProgress = { ...baseProgress } as ChapterProgressMap;

    for (const def of ACTIVITY_DEFINITIONS) {
      const oldRec = ch.progress?.[def.key] as Partial<ActivityRecord> | undefined;
      mergedProgress[def.key] = {
        id: isValidUUID(oldRec?.id) ? oldRec!.id! : baseProgress[def.key].id,
        chapterId: newChapterId,
        activityKey: def.key,
        status: oldRec?.status ?? ActivityStatus.NOT_STARTED,
        startDate: oldRec?.startDate ?? null,
        completionDate: oldRec?.completionDate ?? null,
        timeSpentMinutes: Number(oldRec?.timeSpentMinutes) || 0,
        remarks: oldRec?.remarks ?? '',
        lastUpdated: oldRec?.lastUpdated || today,
      };
    }

    const verifiedEntry = getSyllabusEntryByCode(ch.chapterCode);
    const classification = resolveChapterClassification({
      chapterCode: ch.chapterCode,
      classification: ch.classification,
      chapterName: ch.chapterName,
    });
    const itemRole = resolveChapterItemRole({
      chapterCode: ch.chapterCode,
      classification,
      itemRole: ch.itemRole,
      chapterName: ch.chapterName,
    });

    return {
      id: newChapterId,
      subjectId,
      subjectCode: ch.subjectCode,
      chapterCode: ch.chapterCode,
      chapterNumber: ch.chapterNumber,
      chapterName: ch.chapterName,
      textbookName: ch.textbookName,
      classification,
      itemRole,
      unitOrSection: ch.unitOrSection ?? verifiedEntry?.unitOrSection,
      marksNote: ch.marksNote ?? verifiedEntry?.marksNote,
      topics: Array.isArray(ch.topics)
        ? ch.topics.map((t) => ({
            id: isValidUUID(t.id) ? t.id : generateUUID(),
            topicName: t.topicName,
            subtopics: Array.isArray(t.subtopics) ? t.subtopics : [],
          }))
        : [],
      syllabusStatus: ch.syllabusStatus ?? SyllabusStatus.INCLUDED,
      academicSession: ch.academicSession || profile.academicSession,
      isSampleRecord: Boolean(ch.isSampleRecord),
      isVerified: ch.isVerified ?? !ch.isSampleRecord,
      sourceType:
        ch.sourceType ||
        (ch.isSampleRecord ? 'demo' : getSyllabusEntryByCode(ch.chapterCode) ? 'official_cbse' : 'custom'),
      progress: mergedProgress,
    };
  });

  // 4. Migrate Study Targets, Revisions, Mock Tests, Exams with remapped UUIDs
  const migratedTargets = (Array.isArray(raw.studyTargets) ? raw.studyTargets : []).map((t) => ({
    ...t,
    id: isValidUUID(t.id) ? t.id : generateUUID(),
    subjectId: isValidUUID(t.subjectId)
      ? t.subjectId
      : subjectCodeToId.get(t.subjectCode) ?? generateUUID(),
    chapterId: t.chapterId ? chapterOldIdToNewId.get(t.chapterId) ?? t.chapterId : null,
  }));

  const migratedRevisions = (Array.isArray(raw.revisions) ? raw.revisions : []).map((r) => ({
    ...r,
    id: isValidUUID(r.id) ? r.id : generateUUID(),
    subjectId: isValidUUID(r.subjectId)
      ? r.subjectId
      : subjectCodeToId.get(r.subjectCode) ?? generateUUID(),
    chapterId: chapterOldIdToNewId.get(r.chapterId) ?? r.chapterId,
  }));

  const migratedMocks = (Array.isArray(raw.mockTests) ? raw.mockTests : []).map((m) => ({
    ...m,
    id: isValidUUID(m.id) ? m.id : generateUUID(),
    subjectId: isValidUUID(m.subjectId)
      ? m.subjectId
      : subjectCodeToId.get(m.subjectCode) ?? generateUUID(),
    chapterId: m.chapterId ? chapterOldIdToNewId.get(m.chapterId) ?? m.chapterId : null,
  }));

  const migratedExams = (Array.isArray(raw.exams) ? raw.exams : clean.exams).map((ex) => ({
    ...ex,
    id: isValidUUID(ex.id) ? ex.id : generateUUID(),
    subjectId:
      ex.subjectId && isValidUUID(ex.subjectId)
        ? ex.subjectId
        : ex.subjectCode
        ? subjectCodeToId.get(ex.subjectCode) ?? null
        : null,
  }));

  const migratedState: AppWorkspaceState = {
    schemaVersion: 2,
    confirmedCombinationKey: CONFIRMED_COMBINATION_KEY,
    confirmedSyllabusImportKey: raw.confirmedSyllabusImportKey,
    isSignedIn: raw.isSignedIn ?? true,
    profile,
    subjects: migratedSubjects,
    chapters: migratedChapters,
    studyTargets: migratedTargets,
    revisions: migratedRevisions,
    mockTests: migratedMocks,
    exams: migratedExams,
  };

  if (raw.confirmedSyllabusImportKey !== CONFIRMED_SYLLABUS_IMPORT_KEY) {
    return applyControlledSyllabusImport(migratedState);
  }

  return migratedState;
}

export function loadWorkspaceState(): AppWorkspaceState {
  if (typeof window === 'undefined') {
    return applyControlledSyllabusImport(createCleanWorkspaceState());
  }
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      const initialized = applyControlledSyllabusImport(createCleanWorkspaceState());
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(initialized));
      return initialized;
    }
    const parsed = JSON.parse(raw);
    const migrated = migrateWorkspaceState(parsed);
    const meta = parsed as {
      schemaVersion?: number;
      confirmedCombinationKey?: string;
      confirmedSyllabusImportKey?: string;
    };
    if (
      meta?.schemaVersion !== 2 ||
      meta?.confirmedCombinationKey !== CONFIRMED_COMBINATION_KEY ||
      meta?.confirmedSyllabusImportKey !== CONFIRMED_SYLLABUS_IMPORT_KEY
    ) {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(migrated));
    }
    return migrated;
  } catch {
    return applyControlledSyllabusImport(createCleanWorkspaceState());
  }
}

export function saveWorkspaceState(state: AppWorkspaceState): void {
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Ignore storage quota errors gracefully
  }
}

export function clearWorkspaceToClean(): AppWorkspaceState {
  const clean: AppWorkspaceState = {
    ...createCleanWorkspaceState(),
    confirmedSyllabusImportKey: CONFIRMED_SYLLABUS_IMPORT_KEY,
  };
  saveWorkspaceState(clean);
  return clean;
}

export function loadOptionalDemoWorkspace(): AppWorkspaceState {
  const demo: AppWorkspaceState = {
    ...createOptionalDemoWorkspaceState(),
    confirmedSyllabusImportKey: CONFIRMED_SYLLABUS_IMPORT_KEY,
  };
  saveWorkspaceState(demo);
  return demo;
}

export function getPersistenceStatus(): {
  mode: 'supabase' | 'local';
  label: string;
  details: string;
} {
  if (isSupabaseConfigured()) {
    return {
      mode: 'supabase',
      label: 'Supabase Configured (Cloud + Offline Sync)',
      details:
        'Supabase URL and public anon key detected. Sign in via Student Account to synchronize across devices.',
    };
  }
  return {
    mode: 'local',
    label: 'Durable Local Storage (Supabase Ready)',
    details:
      'Your progress is saved permanently in browser storage across refreshes. Add VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY to enable cloud sync across devices.',
  };
}

// ============================================================================
// SUPABASE AUTHENTICATION & RELATIONAL CLOUD SYNC (ALL 12 TABLES)
// ============================================================================

export async function signInWithSupabaseEmail(
  email: string,
  password: string
): Promise<{ ok: boolean; message: string }> {
  const client = getSupabaseClient();
  if (!client) {
    return {
      ok: false,
      message:
        'Supabase environment variables (VITE_SUPABASE_URL, VITE_SUPABASE_ANON_KEY) are not configured yet.',
    };
  }
  const { error } = await client.auth.signInWithPassword({ email, password });
  if (error) {
    if (error.message.toLowerCase().includes('email not confirmed')) {
      return {
        ok: false,
        message:
          'Email confirmation required. Please click the verification link in your email inbox, or confirm sundeepnitu@gmail.com in the Supabase Dashboard / SQL Editor.',
      };
    }
    return { ok: false, message: error.message };
  }
  return { ok: true, message: 'Signed in via Supabase Authentication.' };
}

export function getAppRedirectUrl(): string {
  if (typeof window !== 'undefined' && window.location.origin) {
    return window.location.origin;
  }
  return 'https://ais-dev-fvll2ery5p7m7otwuo2t6t-231098791101.asia-northeast1.run.app';
}

export async function signUpWithSupabaseEmail(
  email: string,
  password: string,
  fullName: string
): Promise<{ ok: boolean; message: string }> {
  const client = getSupabaseClient();
  if (!client) {
    return {
      ok: false,
      message: 'Supabase environment variables are not configured yet.',
    };
  }
  const redirectUrl = getAppRedirectUrl();
  const { data, error } = await client.auth.signUp({
    email,
    password,
    options: {
      data: { full_name: fullName },
      emailRedirectTo: redirectUrl,
    },
  });
  if (error) {
    if (error.message.toLowerCase().includes('already registered')) {
      // User already exists; attempt sign in directly
      return signInWithSupabaseEmail(email, password);
    }
    return { ok: false, message: error.message };
  }
  if (data?.user && !data.session) {
    return {
      ok: true,
      message:
        'Account created! A confirmation email was sent. Please click the confirmation link in your inbox (or confirm in Supabase) to activate sync.',
    };
  }
  return { ok: true, message: 'Account created! Cloud session active.' };
}

export async function resendConfirmationEmail(
  email: string
): Promise<{ ok: boolean; message: string }> {
  const client = getSupabaseClient();
  if (!client) {
    return { ok: false, message: 'Supabase environment variables are not configured yet.' };
  }
  const redirectUrl = getAppRedirectUrl();
  const { error } = await client.auth.resend({
    type: 'signup',
    email: email.trim(),
    options: {
      emailRedirectTo: redirectUrl,
    },
  });
  if (error) {
    if (error.message.toLowerCase().includes('rate limit')) {
      return {
        ok: false,
        message:
          'Supabase email rate limit reached (1 email/min). Please wait a moment before trying again, or auto-confirm sundeepnitu@gmail.com in the Supabase Dashboard / SQL editor.',
      };
    }
    return { ok: false, message: error.message };
  }
  return {
    ok: true,
    message: `A fresh confirmation email was sent to ${email} with redirect set to this application!`,
  };
}

export async function verifyEmailOtp(
  email: string,
  token: string,
  type: 'email' | 'signup' = 'email'
): Promise<{ ok: boolean; message: string }> {
  const client = getSupabaseClient();
  if (!client) {
    return { ok: false, message: 'Supabase environment variables are not configured yet.' };
  }
  // Primary call: verifyOtp with type: 'email'
  let res = await client.auth.verifyOtp({
    email: email.trim(),
    token: token.trim(),
    type: type as any,
  });
  // Fallback if token was registered specifically under the other type
  if (res.error && type === 'email') {
    const signupRes = await client.auth.verifyOtp({
      email: email.trim(),
      token: token.trim(),
      type: 'signup',
    });
    if (!signupRes.error) {
      res = signupRes;
    }
  } else if (res.error && type === 'signup') {
    const emailRes = await client.auth.verifyOtp({
      email: email.trim(),
      token: token.trim(),
      type: 'email',
    });
    if (!emailRes.error) {
      res = emailRes;
    }
  }

  if (res.error) {
    return { ok: false, message: res.error.message };
  }
  return {
    ok: true,
    message: `Email verified successfully for ${res.data.user?.email ?? email}! Authentication session established.`,
  };
}

export async function handleAuthCallbackFromUrl(
  urlOrHash?: string
): Promise<{ ok: boolean; message: string; email?: string }> {
  const client = getSupabaseClient();
  if (!client) {
    return { ok: false, message: 'Supabase client is not configured.' };
  }

  const targetStr = urlOrHash || (typeof window !== 'undefined' ? window.location.href : '');
  if (!targetStr) {
    return { ok: false, message: 'No URL or hash fragment provided.' };
  }

  try {
    // 1. Check for error parameters
    if (targetStr.includes('error=')) {
      const match = targetStr.match(/error_description=([^&]+)/);
      const desc = match
        ? decodeURIComponent(match[1].replace(/\+/g, ' '))
        : 'Authentication link expired or access denied';
      return { ok: false, message: desc };
    }

    // 2. Check for hash parameters (#access_token=...&refresh_token=...)
    const hashIndex = targetStr.indexOf('#');
    if (hashIndex !== -1) {
      const hash = targetStr.substring(hashIndex + 1);
      const params = new URLSearchParams(hash);
      const accessToken = params.get('access_token');
      const refreshToken = params.get('refresh_token');
      if (accessToken && refreshToken) {
        const { data, error } = await client.auth.setSession({
          access_token: accessToken,
          refresh_token: refreshToken,
        });
        if (error) return { ok: false, message: error.message };
        if (typeof window !== 'undefined' && window.history?.replaceState) {
          window.history.replaceState({}, document.title, window.location.pathname);
        }
        return {
          ok: true,
          message: `Session established successfully for ${data.user?.email || 'student'}!`,
          email: data.user?.email,
        };
      }
    }

    // 3. Check for query parameters (?code=... for PKCE or ?token_hash=...)
    const queryIndex = targetStr.indexOf('?');
    if (queryIndex !== -1) {
      const queryString = targetStr.substring(queryIndex + 1).split('#')[0];
      const params = new URLSearchParams(queryString);
      const code = params.get('code');
      if (code) {
        const { data, error } = await client.auth.exchangeCodeForSession(code);
        if (error) return { ok: false, message: error.message };
        if (typeof window !== 'undefined' && window.history?.replaceState) {
          window.history.replaceState({}, document.title, window.location.pathname);
        }
        return {
          ok: true,
          message: `Session established via authorization code for ${data.user?.email || 'student'}!`,
          email: data.user?.email,
        };
      }

      const tokenHash = params.get('token_hash');
      const type = params.get('type') as any;
      if (tokenHash) {
        const { data, error } = await client.auth.verifyOtp({
          token_hash: tokenHash,
          type: type || 'email',
        });
        if (error) return { ok: false, message: error.message };
        if (typeof window !== 'undefined' && window.history?.replaceState) {
          window.history.replaceState({}, document.title, window.location.pathname);
        }
        return {
          ok: true,
          message: `Email verified via token hash for ${data.user?.email || 'student'}!`,
          email: data.user?.email,
        };
      }
    }

    return {
      ok: false,
      message: 'No tokens, authorization codes, or hash parameters found in the provided link.',
    };
  } catch (err: any) {
    return { ok: false, message: err?.message || 'Failed to parse authentication callback.' };
  }
}

export async function signOutSupabase(): Promise<void> {
  const client = getSupabaseClient();
  if (!client) return;
  await client.auth.signOut();
}

export async function fetchWorkspaceFromSupabase(
  fallbackState: AppWorkspaceState
): Promise<{ synced: boolean; state: AppWorkspaceState; message: string }> {
  const client = getSupabaseClient();
  if (!client) {
    return { synced: false, state: fallbackState, message: 'Supabase not configured.' };
  }

  const {
    data: { user },
  } = await client.auth.getUser();
  if (!user) {
    return { synced: false, state: fallbackState, message: 'Not signed in to Supabase Auth.' };
  }

  // Ensure student row exists
  const { data: studentRows, error: studentErr } = await client
    .from('students')
    .select('*')
    .eq('auth_user_id', user.id)
    .limit(1);

  if (studentErr) {
    return { synced: false, state: fallbackState, message: studentErr.message };
  }

  let student = studentRows?.[0];
  if (!student) {
    // First cloud sync: upload current local workspace cleanly without losing data
    const pushRes = await syncWorkspaceToSupabase(fallbackState);
    return {
      synced: pushRes.ok,
      state: fallbackState,
      message: pushRes.message,
    };
  }

  const studentId = student.id as string;

  const [
    subjectsRes,
    studentSubjectsRes,
    chaptersRes,
    topicsRes,
    progressRes,
    logsRes,
    revisionsRes,
    mocksRes,
    examsRes,
  ] = await Promise.all([
    client.from('subjects').select('*'),
    client.from('student_subjects').select('*').eq('student_id', studentId),
    client.from('chapters').select('*').eq('student_id', studentId),
    client.from('topics').select('*').eq('student_id', studentId),
    client.from('chapter_progress').select('*').eq('student_id', studentId),
    client.from('daily_study_logs').select('*').eq('student_id', studentId),
    client.from('revision_schedule').select('*').eq('student_id', studentId),
    client.from('mock_test_records').select('*').eq('student_id', studentId),
    client.from('examination_schedule').select('*').eq('student_id', studentId),
  ]);

  const subjectById = new Map<string, { code: string; name: string; stream: any; default_textbook: string; color_hex: string; is_system: boolean }>();
  (subjectsRes.data ?? []).forEach((s: any) => subjectById.set(s.id, s));

  const studentSubMap = new Map<string, any>();
  (studentSubjectsRes.data ?? []).forEach((ss: any) => studentSubMap.set(ss.subject_id, ss));

  const subjects: StudentSubject[] = (subjectsRes.data ?? []).map((s: any) => {
    const ss = studentSubMap.get(s.id);
    return {
      id: s.id,
      code: s.code,
      name: ss?.custom_name || s.name,
      stream: s.stream,
      textbookName: ss?.custom_textbook || s.default_textbook || '',
      colorHex: ss?.color_hex || s.color_hex || '#1D4ED8',
      isActive: ss ? Boolean(ss.is_active) : false,
      isSystem: Boolean(s.is_system),
      academicSession: ss?.academic_session || student.active_session_code,
    };
  });

  const topicsByChapter = new Map<string, any[]>();
  (topicsRes.data ?? []).forEach((t: any) => {
    const arr = topicsByChapter.get(t.chapter_id) ?? [];
    arr.push(t);
    topicsByChapter.set(t.chapter_id, arr);
  });

  const progressByChapter = new Map<string, Map<string, any>>();
  (progressRes.data ?? []).forEach((p: any) => {
    const m = progressByChapter.get(p.chapter_id) ?? new Map<string, any>();
    m.set(p.activity_key, p);
    progressByChapter.set(p.chapter_id, m);
  });

  const today = getTodayISO();
  const chapters: Chapter[] = (chaptersRes.data ?? []).map((c: any) => {
    const sub = subjectById.get(c.subject_id);
    const baseProg = createEmptyProgressMap(c.id, today);
    const dbProg = progressByChapter.get(c.id);
    if (dbProg) {
      ACTIVITY_DEFINITIONS.forEach((def) => {
        const row = dbProg.get(def.key);
        if (row) {
          baseProg[def.key] = {
            id: row.id,
            chapterId: c.id,
            activityKey: def.key,
            status: row.status as ActivityStatus,
            startDate: row.start_date,
            completionDate: row.completion_date,
            timeSpentMinutes: row.time_spent_minutes ?? 0,
            remarks: row.remarks ?? '',
            lastUpdated: row.last_updated ? String(row.last_updated).slice(0, 10) : today,
          };
        }
      });
    }
    const chTopics = (topicsByChapter.get(c.id) ?? []).sort(
      (a, b) => (a.order_index ?? 0) - (b.order_index ?? 0)
    );
    const verifiedEntry = getSyllabusEntryByCode(c.chapter_code);
    const fallbackCh = fallbackState.chapters.find(
      (fc) => fc.id === c.id || fc.chapterCode === c.chapter_code
    );
    const classification = resolveChapterClassification({
      chapterCode: c.chapter_code,
      classification: fallbackCh?.classification,
      chapterName: c.chapter_name,
    });
    const itemRole = resolveChapterItemRole({
      chapterCode: c.chapter_code,
      classification,
      itemRole: fallbackCh?.itemRole,
      chapterName: c.chapter_name,
    });

    return {
      id: c.id,
      subjectId: c.subject_id,
      subjectCode: sub?.code ?? 'SUB',
      chapterCode: c.chapter_code,
      chapterNumber: c.chapter_number,
      chapterName: c.chapter_name,
      textbookName: c.textbook_name,
      classification,
      itemRole,
      unitOrSection: fallbackCh?.unitOrSection ?? verifiedEntry?.unitOrSection,
      marksNote: fallbackCh?.marksNote ?? verifiedEntry?.marksNote,
      topics: chTopics.map((t: any) => ({
        id: t.id,
        topicName: t.topic_name,
        subtopics: t.subtopics ?? [],
      })),
      syllabusStatus: c.syllabus_status as SyllabusStatus,
      academicSession: c.academic_session,
      isSampleRecord: Boolean(c.is_sample_record),
      isVerified: Boolean(c.is_verified),
      sourceType: c.source_type || (c.is_sample_record ? 'demo' : 'official_cbse'),
      progress: baseProg,
    };
  });

  const hydrated: AppWorkspaceState = {
    schemaVersion: 2,
    confirmedCombinationKey: CONFIRMED_COMBINATION_KEY,
    confirmedSyllabusImportKey:
      chapters.length > 0 ? CONFIRMED_SYLLABUS_IMPORT_KEY : fallbackState.confirmedSyllabusImportKey,
    isSignedIn: true,
    profile: {
      id: student.id,
      name: student.full_name,
      email: student.email || user.email || fallbackState.profile.email,
      className: student.class_name,
      board: student.board,
      academicSession: student.active_session_code,
      schoolName: student.school_name ?? '',
      avatarUrl: student.avatar_url || fallbackState.profile.avatarUrl,
      primaryExamDate: student.primary_exam_date,
      primaryExamName: student.primary_exam_name,
      dailyTargetHours: Number(student.daily_target_hours) || 5,
      notificationsEnabled: Boolean(student.notifications_enabled),
      hasCompletedSetup: Boolean(student.has_completed_setup),
      themePreference: isValidThemePreference(user.user_metadata?.theme_preference)
        ? user.user_metadata.theme_preference
        : fallbackState.profile.themePreference ?? getStoredThemePreference(),
      activityWeights: student.activity_weights ?? DEFAULT_ACTIVITY_WEIGHTS,
      revisionIntervals: student.revision_intervals ?? fallbackState.profile.revisionIntervals,
    },
    subjects,
    chapters,
    studyTargets: (logsRes.data ?? []).map((l: any) => ({
      id: l.id,
      date: l.study_date,
      subjectId: l.subject_id,
      subjectCode: subjectById.get(l.subject_id)?.code ?? 'SUB',
      chapterId: l.chapter_id,
      activityKey: l.activity_key as ActivityKey,
      targetMinutes: l.target_minutes,
      actualMinutes: l.actual_minutes,
      status: l.status,
      notes: l.notes ?? '',
    })),
    revisions: (revisionsRes.data ?? []).map((r: any) => ({
      id: r.id,
      chapterId: r.chapter_id,
      subjectId: r.subject_id,
      subjectCode: subjectById.get(r.subject_id)?.code ?? 'SUB',
      revisionNumber: r.revision_number,
      scheduledDate: r.scheduled_date,
      completedDate: r.completed_date,
      status: r.status,
      notes: r.notes ?? '',
    })),
    mockTests: (mocksRes.data ?? []).map((m: any) => ({
      id: m.id,
      subjectId: m.subject_id,
      subjectCode: subjectById.get(m.subject_id)?.code ?? 'SUB',
      chapterId: m.chapter_id,
      testTitle: m.test_title,
      testDate: m.test_date,
      maxMarks: Number(m.max_marks),
      marksObtained: Number(m.marks_obtained),
      timeTakenMinutes: m.time_taken_minutes,
      mistakes: m.mistakes ?? '',
      weakTopics: m.weak_topics ?? [],
      followUpRevisionRequired: Boolean(m.follow_up_revision_required),
    })),
    exams: (examsRes.data ?? []).map((ex: any) => ({
      id: ex.id,
      examName: ex.exam_name,
      examDate: ex.exam_date,
      subjectId: ex.subject_id,
      subjectCode: ex.subject_id ? subjectById.get(ex.subject_id)?.code ?? null : null,
      isPrimaryTarget: Boolean(ex.is_primary_target),
      notes: ex.notes ?? '',
    })),
  };

  saveWorkspaceState(hydrated);
  return { synced: true, state: hydrated, message: 'Synced from Supabase cloud database.' };
}

export async function syncWorkspaceToSupabase(
  state: AppWorkspaceState
): Promise<{ ok: boolean; message: string }> {
  const client = getSupabaseClient();
  if (!client) {
    return { ok: false, message: 'Supabase not configured.' };
  }

  const {
    data: { user },
  } = await client.auth.getUser();
  if (!user) {
    return { ok: false, message: 'Sign in to Supabase Auth to sync across devices.' };
  }

  const { data: existingStudent, error: lookupErr } = await client
    .from('students')
    .select('id')
    .eq('auth_user_id', user.id)
    .maybeSingle();
  if (lookupErr) return { ok: false, message: lookupErr.message };

  const studentId = (existingStudent?.id as string) || state.profile.id;

  const studentPayload = {
    id: studentId,
    auth_user_id: user.id,
    full_name: state.profile.name,
    email: state.profile.email || user.email || '',
    class_name: state.profile.className,
    board: state.profile.board,
    school_name: state.profile.schoolName,
    active_session_code: state.profile.academicSession,
    primary_exam_name: state.profile.primaryExamName,
    primary_exam_date: state.profile.primaryExamDate,
    daily_target_hours: state.profile.dailyTargetHours,
    avatar_url: state.profile.avatarUrl,
    has_completed_setup: state.profile.hasCompletedSetup,
    activity_weights: state.profile.activityWeights,
    revision_intervals: state.profile.revisionIntervals,
    notifications_enabled: state.profile.notificationsEnabled,
  };

  const { error: studentErr } = existingStudent
    ? await client.from('students').update(studentPayload).eq('id', studentId)
    : await client.from('students').insert(studentPayload);
  if (studentErr) return { ok: false, message: studentErr.message };

  if (user.user_metadata?.theme_preference !== state.profile.themePreference) {
    await client.auth.updateUser({
      data: { theme_preference: state.profile.themePreference },
    });
  }

  // Academic session record
  const sessionStartYear = parseInt(state.profile.academicSession.slice(0, 4), 10) || 2026;
  const { error: sessionErr } = await client.from('academic_sessions').upsert(
    {
      student_id: studentId,
      session_code: state.profile.academicSession,
      start_date: `${sessionStartYear}-04-01`,
      end_date: `${sessionStartYear + 1}-03-31`,
      is_active: true,
    },
    { onConflict: 'student_id,session_code' }
  );
  if (sessionErr) return { ok: false, message: sessionErr.message };

  // Custom non-system subjects
  const customSubjects = state.subjects
    .filter((s) => !s.isSystem)
    .map((s) => ({
      id: s.id,
      code: s.code,
      name: s.name,
      stream: s.stream,
      default_textbook: s.textbookName,
      color_hex: s.colorHex,
      is_system: false,
      created_by_student_id: studentId,
    }));
  if (customSubjects.length > 0) {
    const { error } = await client.from('subjects').upsert(customSubjects, { onConflict: 'code' });
    if (error) return { ok: false, message: error.message };
  }

  // Student subjects
  const studentSubjectsPayload = state.subjects.map((s) => ({
    student_id: studentId,
    subject_id: s.id,
    academic_session: state.profile.academicSession,
    custom_name: s.name,
    custom_textbook: s.textbookName,
    color_hex: s.colorHex,
    is_active: s.isActive,
  }));
  if (studentSubjectsPayload.length > 0) {
    const { error } = await client
      .from('student_subjects')
      .upsert(studentSubjectsPayload, { onConflict: 'student_id,subject_id,academic_session' });
    if (error) return { ok: false, message: error.message };
  }

  const upsertInChunks = async (
    table: string,
    rows: Record<string, unknown>[],
    onConflict: string,
    chunkSize = 300
  ): Promise<{ error: { message: string } | null }> => {
    for (let i = 0; i < rows.length; i += chunkSize) {
      const chunk = rows.slice(i, i + chunkSize);
      const { error } = await client.from(table).upsert(chunk, { onConflict });
      if (error) return { error };
    }
    return { error: null };
  };

  // Chapters (batched for large verified syllabus imports)
  if (state.chapters.length > 0) {
    const chaptersPayload = state.chapters.map((c) => ({
      id: c.id,
      student_id: studentId,
      subject_id: c.subjectId,
      chapter_code: c.chapterCode,
      chapter_number: c.chapterNumber,
      chapter_name: c.chapterName,
      textbook_name: c.textbookName,
      academic_session: c.academicSession,
      syllabus_status: c.syllabusStatus,
      is_sample_record: c.isSampleRecord,
      is_verified: c.isVerified,
      source_type: c.sourceType || (c.isSampleRecord ? 'demo' : 'official_cbse'),
    }));
    let { error: chErr } = await upsertInChunks('chapters', chaptersPayload, 'id', 200);
    if (chErr && (chErr.message?.includes('source_type') || (chErr as any).code === '42703')) {
      const fallbackPayload = chaptersPayload.map(({ source_type: _st, ...rest }) => rest);
      chErr = (await upsertInChunks('chapters', fallbackPayload, 'id', 200)).error;
    }
    if (chErr) return { ok: false, message: chErr.message };

    // Topics (batched)
    const topicsPayload = state.chapters.flatMap((c) =>
      c.topics.map((t, idx) => ({
        id: t.id,
        student_id: studentId,
        chapter_id: c.id,
        topic_name: t.topicName,
        subtopics: t.subtopics,
        order_index: idx,
      }))
    );
    if (topicsPayload.length > 0) {
      const { error: topErr } = await upsertInChunks('topics', topicsPayload, 'id', 300);
      if (topErr) return { ok: false, message: topErr.message };
    }

    // All 9 separate chapter_progress rows per chapter (batched for 1,242+ rows)
    const progressPayload = state.chapters.flatMap((c) =>
      ACTIVITY_DEFINITIONS.map((def) => {
        const rec = c.progress[def.key];
        return {
          id: rec.id,
          student_id: studentId,
          chapter_id: c.id,
          activity_key: def.key,
          status: rec.status,
          start_date: rec.startDate,
          completion_date: rec.completionDate,
          time_spent_minutes: rec.timeSpentMinutes,
          remarks: rec.remarks,
          last_updated: rec.lastUpdated,
        };
      })
    );
    const { error: progErr } = await upsertInChunks(
      'chapter_progress',
      progressPayload,
      'student_id,chapter_id,activity_key',
      300
    );
    if (progErr) return { ok: false, message: progErr.message };
  }

  if (state.studyTargets.length > 0) {
    const { error } = await client.from('daily_study_logs').upsert(
      state.studyTargets.map((t) => ({
        id: t.id,
        student_id: studentId,
        study_date: t.date,
        subject_id: t.subjectId,
        chapter_id: t.chapterId,
        activity_key: t.activityKey,
        target_minutes: t.targetMinutes,
        actual_minutes: t.actualMinutes,
        status: t.status,
        notes: t.notes,
      })),
      { onConflict: 'id' }
    );
    if (error) return { ok: false, message: error.message };
  }

  if (state.revisions.length > 0) {
    const { error } = await client.from('revision_schedule').upsert(
      state.revisions.map((r) => ({
        id: r.id,
        student_id: studentId,
        chapter_id: r.chapterId,
        subject_id: r.subjectId,
        revision_number: r.revisionNumber,
        scheduled_date: r.scheduledDate,
        completed_date: r.completedDate,
        status: r.status,
        notes: r.notes,
      })),
      { onConflict: 'student_id,chapter_id,revision_number' }
    );
    if (error) return { ok: false, message: error.message };
  }

  if (state.mockTests.length > 0) {
    const { error } = await client.from('mock_test_records').upsert(
      state.mockTests.map((m) => ({
        id: m.id,
        student_id: studentId,
        subject_id: m.subjectId,
        chapter_id: m.chapterId,
        test_title: m.testTitle,
        test_date: m.testDate,
        max_marks: m.maxMarks,
        marks_obtained: m.marksObtained,
        time_taken_minutes: m.timeTakenMinutes,
        mistakes: m.mistakes,
        weak_topics: m.weakTopics,
        follow_up_revision_required: m.followUpRevisionRequired,
      })),
      { onConflict: 'id' }
    );
    if (error) return { ok: false, message: error.message };
  }

  if (state.exams.length > 0) {
    const { error } = await client.from('examination_schedule').upsert(
      state.exams.map((ex) => ({
        id: ex.id,
        student_id: studentId,
        academic_session: state.profile.academicSession,
        exam_name: ex.examName,
        exam_date: ex.examDate,
        subject_id: ex.subjectId,
        is_primary_target: ex.isPrimaryTarget,
        notes: ex.notes,
      })),
      { onConflict: 'id' }
    );
    if (error) return { ok: false, message: error.message };
  }

  return { ok: true, message: 'All records synced to Supabase cloud database.' };
}
