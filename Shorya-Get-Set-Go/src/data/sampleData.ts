import {
  ActivityKey,
  ActivityStatus,
  AppWorkspaceState,
  Chapter,
  ChapterProgressMap,
  SubjectCatalogItem,
  SubjectStream,
  SyllabusStatus,
} from '../types/study';
import {
  addDaysISO,
  createEmptyProgressMap,
  DEFAULT_ACTIVITY_WEIGHTS,
  generateUUID,
  getTodayISO,
} from '../utils/scoreEngine';

export const CBSE_CLASS_11_SUBJECT_CATALOG: SubjectCatalogItem[] = [
  // Science
  {
    id: '11111111-1111-4111-8111-000000000001',
    code: 'PHY',
    name: 'Physics',
    stream: SubjectStream.SCIENCE,
    defaultTextbook: 'NCERT Physics Part I & II (Class XI)',
    colorHex: '#1D4ED8',
  },
  {
    id: '11111111-1111-4111-8111-000000000002',
    code: 'CHE',
    name: 'Chemistry',
    stream: SubjectStream.SCIENCE,
    defaultTextbook: 'NCERT Chemistry Part I & II (Class XI)',
    colorHex: '#0F766E',
  },
  {
    id: '11111111-1111-4111-8111-000000000003',
    code: 'MAT',
    name: 'Mathematics',
    stream: SubjectStream.SCIENCE,
    defaultTextbook: 'NCERT Mathematics (Class XI)',
    colorHex: '#B45309',
  },
  {
    id: '11111111-1111-4111-8111-000000000004',
    code: 'BIO',
    name: 'Biology',
    stream: SubjectStream.SCIENCE,
    defaultTextbook: 'NCERT Biology (Class XI)',
    colorHex: '#15803D',
  },
  {
    id: '11111111-1111-4111-8111-000000000005',
    code: 'CS',
    name: 'Computer Science',
    stream: SubjectStream.SCIENCE,
    defaultTextbook: 'NCERT Computer Science (Class XI)',
    colorHex: '#4338CA',
  },
  // Languages
  {
    id: '11111111-1111-4111-8111-000000000006',
    code: 'ENG',
    name: 'English Core',
    stream: SubjectStream.LANGUAGES,
    defaultTextbook: 'Hornbill & Snapshots (Class XI)',
    colorHex: '#334155',
  },
  {
    id: '11111111-1111-4111-8111-000000000007',
    code: 'HIN',
    name: 'Hindi Core',
    stream: SubjectStream.LANGUAGES,
    defaultTextbook: 'Aroh & Vitan (Class XI)',
    colorHex: '#7C2D12',
  },
  // Commerce
  {
    id: '11111111-1111-4111-8111-000000000008',
    code: 'ACC',
    name: 'Accountancy',
    stream: SubjectStream.COMMERCE,
    defaultTextbook: 'NCERT Financial Accounting Part I & II',
    colorHex: '#0369A1',
  },
  {
    id: '11111111-1111-4111-8111-000000000009',
    code: 'BST',
    name: 'Business Studies',
    stream: SubjectStream.COMMERCE,
    defaultTextbook: 'NCERT Business Studies (Class XI)',
    colorHex: '#6D28D9',
  },
  {
    id: '11111111-1111-4111-8111-000000000010',
    code: 'ECO',
    name: 'Economics',
    stream: SubjectStream.COMMERCE,
    defaultTextbook: 'Statistics for Economics & Indian Economic Development',
    colorHex: '#0D9488',
  },
  {
    id: '11111111-1111-4111-8111-000000000011',
    code: 'IP',
    name: 'Informatics Practices',
    stream: SubjectStream.COMMERCE,
    defaultTextbook: 'NCERT Informatics Practices (Class XI)',
    colorHex: '#4F46E5',
  },
  // Other
  {
    id: '11111111-1111-4111-8111-000000000012',
    code: 'PED',
    name: 'Physical Education',
    stream: SubjectStream.OTHER,
    defaultTextbook: 'CBSE Health & Physical Education (Class XI)',
    colorHex: '#B91C1C',
  },
];

export const SUBJECT_ID_BY_CODE: Record<string, string> = Object.fromEntries(
  CBSE_CLASS_11_SUBJECT_CATALOG.map((s) => [s.code, s.id])
);

export const CONFIRMED_ACTIVE_SUBJECT_CODES = ['PHY', 'CHE', 'MAT', 'CS', 'ENG'] as const;
export const CONFIRMED_COMBINATION_KEY = 'CBSE-XI-2026-27-PHY-CHE-MAT-CS-ENG';
export const CONFIRMED_SYLLABUS_IMPORT_KEY = 'CBSE-XI-2026-27-VERIFIED-138-V1';

const CONFIRMED_ACTIVE_SET = new Set<string>(CONFIRMED_ACTIVE_SUBJECT_CODES);

/**
 * Clean initial workspace:
 * - Retains the full standard CBSE Class 11 subject catalog (all 12 subjects preserved)
 * - Activates only Shorya's confirmed 2026-27 combination (PHY, CHE, MAT, CS, ENG)
 * - Deactivates all other subjects without deleting them
 * - Keeps chapters empty until the verified syllabus is approved and imported
 * - Preserves Shorya's branding, portrait, session 2026-27, and 31 Jan 2027 annual exam target
 */
export function createCleanWorkspaceState(): AppWorkspaceState {
  return {
    schemaVersion: 2,
    confirmedCombinationKey: CONFIRMED_COMBINATION_KEY,
    isSignedIn: true,
    profile: {
      id: generateUUID(),
      name: 'Shorya',
      email: 'shorya.class11@student.local',
      className: 'Class 11',
      board: 'CBSE',
      academicSession: '2026-27',
      schoolName: '',
      avatarUrl: '/assets/aistudio/Shorya_-_Photo_5a7da421.jpg',
      primaryExamDate: '2027-01-31',
      primaryExamName: 'CBSE Class 11 Annual Examination',
      dailyTargetHours: 5,
      notificationsEnabled: true,
      hasCompletedSetup: true,
      themePreference: 'light',
      activityWeights: { ...DEFAULT_ACTIVITY_WEIGHTS },
      revisionIntervals: {
        revision1Days: 1,
        revision2Days: 7,
        revision3Days: 21,
      },
    },
    subjects: CBSE_CLASS_11_SUBJECT_CATALOG.map((item) => ({
      id: item.id,
      code: item.code,
      name: item.name,
      stream: item.stream,
      textbookName: item.defaultTextbook,
      colorHex: item.colorHex,
      isActive: CONFIRMED_ACTIVE_SET.has(item.code),
      isSystem: true,
      academicSession: '2026-27',
    })),
    chapters: [],
    studyTargets: [],
    revisions: [],
    mockTests: [],
    exams: [
      {
        id: generateUUID(),
        examName: 'CBSE Class 11 Annual Examination',
        examDate: '2027-01-31',
        subjectId: null,
        subjectCode: null,
        isPrimaryTarget: true,
        notes: 'Final Class 11 annual examination target.',
      },
    ],
  };
}

function buildOptionalDemoProgress(
  chapterId: string,
  today: string,
  overrides: Partial<
    Record<
      ActivityKey,
      { status: ActivityStatus; mins?: number; start?: number; end?: number; remarks?: string }
    >
  >
): ChapterProgressMap {
  const base = createEmptyProgressMap(chapterId, today);
  for (const [key, cfg] of Object.entries(overrides)) {
    const actKey = key as ActivityKey;
    if (!cfg) continue;
    base[actKey] = {
      id: base[actKey].id,
      chapterId,
      activityKey: actKey,
      status: cfg.status,
      startDate:
        cfg.start !== undefined
          ? addDaysISO(today, cfg.start)
          : cfg.status !== ActivityStatus.NOT_STARTED
          ? addDaysISO(today, -10)
          : null,
      completionDate:
        cfg.end !== undefined
          ? addDaysISO(today, cfg.end)
          : cfg.status === ActivityStatus.COMPLETED
          ? addDaysISO(today, -4)
          : null,
      timeSpentMinutes:
        cfg.mins ??
        (cfg.status === ActivityStatus.COMPLETED
          ? 60
          : cfg.status === ActivityStatus.IN_PROGRESS
          ? 30
          : 0),
      remarks: cfg.remarks ?? '',
      lastUpdated: cfg.end !== undefined ? addDaysISO(today, cfg.end) : today,
    };
  }
  return base;
}

/**
 * Optional Demo Workspace:
 * Only loaded when explicitly requested by the user in Settings / Onboarding.
 * Never auto-populated on clean initialization.
 */
export function createOptionalDemoWorkspaceState(): AppWorkspaceState {
  const today = getTodayISO();
  const base = createCleanWorkspaceState();
  const activeSet = new Set(['PHY', 'CHE', 'MAT', 'CS', 'ENG']);

  const makeDemoChapter = (
    subjectCode: string,
    num: number,
    name: string,
    textbookName: string,
    topics: { name: string; subtopics: string[] }[],
    overrides: Parameters<typeof buildOptionalDemoProgress>[2]
  ): Chapter => {
    const id = generateUUID();
    const code = `${subjectCode}-${String(num).padStart(2, '0')}`;
    return {
      id,
      subjectId: SUBJECT_ID_BY_CODE[subjectCode] ?? generateUUID(),
      subjectCode,
      chapterCode: code,
      chapterNumber: num,
      chapterName: name,
      textbookName,
      topics: topics.map((t) => ({
        id: generateUUID(),
        topicName: t.name,
        subtopics: t.subtopics,
      })),
      syllabusStatus: SyllabusStatus.INCLUDED,
      academicSession: '2026-27',
      isSampleRecord: true,
      isVerified: false,
      sourceType: 'demo',
      progress: buildOptionalDemoProgress(id, today, overrides),
    };
  };

  const chapters: Chapter[] = [
    makeDemoChapter(
      'PHY',
      1,
      'Units and Measurements',
      'NCERT Physics Part I (Class XI)',
      [
        { name: 'SI Units & Dimensional Analysis', subtopics: ['Base units', 'Dimensional consistency'] },
      ],
      {
        [ActivityKey.READING]: { status: ActivityStatus.COMPLETED, mins: 75, start: -30, end: -28 },
        [ActivityKey.UNDERSTANDING]: { status: ActivityStatus.COMPLETED, mins: 90, start: -28, end: -26 },
        [ActivityKey.NOTES]: { status: ActivityStatus.COMPLETED, mins: 60, start: -26, end: -24 },
        [ActivityKey.REVISION_1]: { status: ActivityStatus.COMPLETED, mins: 40, start: -23, end: -23 },
        [ActivityKey.REVISION_2]: { status: ActivityStatus.COMPLETED, mins: 40, start: -16, end: -16 },
        [ActivityKey.REVISION_3]: { status: ActivityStatus.COMPLETED, mins: 35, start: -5, end: -5 },
        [ActivityKey.QUESTION_PRACTICE]: { status: ActivityStatus.COMPLETED, mins: 80, start: -18, end: -15 },
        [ActivityKey.NCERT_EXERCISES]: { status: ActivityStatus.COMPLETED, mins: 90, start: -14, end: -12 },
        [ActivityKey.MOCK_TEST]: { status: ActivityStatus.COMPLETED, mins: 45, start: -8, end: -8 },
      }
    ),
    makeDemoChapter(
      'PHY',
      2,
      'Motion in a Straight Line',
      'NCERT Physics Part I (Class XI)',
      [{ name: 'Kinematics & Graphs', subtopics: ['Velocity-time graphs', 'Equations of motion'] }],
      {
        [ActivityKey.READING]: { status: ActivityStatus.COMPLETED, mins: 80, start: -15, end: -14 },
        [ActivityKey.UNDERSTANDING]: { status: ActivityStatus.COMPLETED, mins: 95, start: -13, end: -11 },
        [ActivityKey.NOTES]: { status: ActivityStatus.IN_PROGRESS, mins: 30, start: -10 },
      }
    ),
    makeDemoChapter(
      'CHE',
      1,
      'Some Basic Concepts of Chemistry',
      'NCERT Chemistry Part I (Class XI)',
      [{ name: 'Mole Concept & Stoichiometry', subtopics: ['Molarity', 'Limiting reagent'] }],
      {
        [ActivityKey.READING]: { status: ActivityStatus.COMPLETED, mins: 70, start: -20, end: -18 },
        [ActivityKey.UNDERSTANDING]: { status: ActivityStatus.COMPLETED, mins: 85, start: -18, end: -16 },
        [ActivityKey.NOTES]: { status: ActivityStatus.COMPLETED, mins: 50, start: -15, end: -14 },
        [ActivityKey.REVISION_1]: { status: ActivityStatus.COMPLETED, mins: 35, start: -12, end: -12 },
      }
    ),
    makeDemoChapter(
      'MAT',
      1,
      'Sets',
      'NCERT Mathematics (Class XI)',
      [{ name: 'Set Operations & Venn Diagrams', subtopics: ['Subsets', 'De Morgan laws'] }],
      {
        [ActivityKey.READING]: { status: ActivityStatus.COMPLETED, mins: 50, start: -22, end: -21 },
        [ActivityKey.UNDERSTANDING]: { status: ActivityStatus.COMPLETED, mins: 65, start: -21, end: -19 },
        [ActivityKey.NCERT_EXERCISES]: { status: ActivityStatus.COMPLETED, mins: 85, start: -18, end: -16 },
      }
    ),
    makeDemoChapter(
      'CS',
      1,
      'Computer System',
      'NCERT Computer Science (Class XI)',
      [{ name: 'System Architecture', subtopics: ['CPU & Memory', 'Operating Systems'] }],
      {
        [ActivityKey.READING]: { status: ActivityStatus.COMPLETED, mins: 45, start: -12, end: -11 },
      }
    ),
    makeDemoChapter(
      'ENG',
      1,
      'The Portrait of a Lady',
      'Hornbill (Class XI)',
      [{ name: 'Prose Themes', subtopics: ['Character sketch'] }],
      {}
    ),
  ];

  const phy1 = chapters[0];
  const phy2 = chapters[1];
  const che1 = chapters[2];

  return {
    ...base,
    profile: {
      ...base.profile,
      hasCompletedSetup: true,
    },
    subjects: base.subjects.map((s) => ({
      ...s,
      isActive: activeSet.has(s.code),
    })),
    chapters,
    studyTargets: [
      {
        id: generateUUID(),
        date: addDaysISO(today, -2),
        subjectId: SUBJECT_ID_BY_CODE['PHY'],
        subjectCode: 'PHY',
        chapterId: phy2.id,
        activityKey: ActivityKey.UNDERSTANDING,
        targetMinutes: 90,
        actualMinutes: 95,
        status: 'completed',
        notes: 'Demo logged session',
      },
      {
        id: generateUUID(),
        date: addDaysISO(today, -1),
        subjectId: SUBJECT_ID_BY_CODE['CHE'],
        subjectCode: 'CHE',
        chapterId: che1.id,
        activityKey: ActivityKey.REVISION_1,
        targetMinutes: 60,
        actualMinutes: 55,
        status: 'completed',
        notes: 'Demo stoichiometry review',
      },
      {
        id: generateUUID(),
        date: today,
        subjectId: SUBJECT_ID_BY_CODE['PHY'],
        subjectCode: 'PHY',
        chapterId: phy2.id,
        activityKey: ActivityKey.NOTES,
        targetMinutes: 60,
        actualMinutes: 30,
        status: 'pending',
        notes: 'Complete graph summary notes',
      },
    ],
    revisions: [
      {
        id: generateUUID(),
        chapterId: phy2.id,
        subjectId: SUBJECT_ID_BY_CODE['PHY'],
        subjectCode: 'PHY',
        revisionNumber: 1,
        scheduledDate: today,
        completedDate: null,
        status: 'pending',
        notes: 'Demo scheduled revision',
      },
    ],
    mockTests: [
      {
        id: generateUUID(),
        subjectId: SUBJECT_ID_BY_CODE['PHY'],
        subjectCode: 'PHY',
        chapterId: phy1.id,
        testTitle: 'Demo Chapter Quiz: Units & Measurements',
        testDate: addDaysISO(today, -8),
        maxMarks: 25,
        marksObtained: 22,
        timeTakenMinutes: 40,
        mistakes: 'Rounding precision on 1 question',
        weakTopics: ['Significant Figures'],
        followUpRevisionRequired: false,
      },
    ],
  };
}
