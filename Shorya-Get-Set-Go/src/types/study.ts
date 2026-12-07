export enum ActivityKey {
  READING = 'reading',
  UNDERSTANDING = 'understanding',
  NOTES = 'notes',
  REVISION_1 = 'revision_1',
  REVISION_2 = 'revision_2',
  REVISION_3 = 'revision_3',
  QUESTION_PRACTICE = 'question_practice',
  NCERT_EXERCISES = 'ncert_exercises',
  MOCK_TEST = 'mock_test',
}

export enum ActivityStatus {
  NOT_STARTED = 'not_started',
  IN_PROGRESS = 'in_progress',
  COMPLETED = 'completed',
}

export enum SubjectStream {
  SCIENCE = 'Science',
  COMMERCE = 'Commerce',
  LANGUAGES = 'Languages',
  OTHER = 'Other',
}

export enum SyllabusStatus {
  INCLUDED = 'included',
  EXCLUDED = 'excluded',
  OPTIONAL = 'optional',
}

export enum NavSection {
  DASHBOARD = 'dashboard',
  SUBJECTS = 'subjects',
  CHAPTERS = 'chapters',
  PLANNER = 'planner',
  REVISIONS = 'revisions',
  MOCK_TESTS = 'mock-tests',
  ANALYTICS = 'analytics',
  SETTINGS = 'settings',
}

export type SyllabusClassification =
  | 'Theory'
  | 'Practical'
  | 'Project'
  | 'Internal Assessment';

export type SyllabusItemRole =
  | 'Theory Syllabus'
  | 'Preparation Item (Lab / Practice)'
  | 'Formal CBSE Assessment Component';

export type ReadinessClassification =
  | 'Not Prepared'
  | 'Initial Preparation'
  | 'Learning Stage'
  | 'Revision Stage'
  | 'Almost Exam Ready'
  | 'Exam Ready';

export interface ActivityDefinition {
  key: ActivityKey;
  label: string;
  shortLabel: string;
  order: number;
  defaultWeight: number;
  description: string;
}

export type ActivityWeights = Record<ActivityKey, number>;

export interface ActivityRecord {
  id: string;
  chapterId: string;
  activityKey: ActivityKey;
  status: ActivityStatus;
  startDate: string | null;
  completionDate: string | null;
  timeSpentMinutes: number;
  remarks: string;
  lastUpdated: string;
}

export type ChapterProgressMap = Record<ActivityKey, ActivityRecord>;

export interface ChapterTopic {
  id: string;
  topicName: string;
  subtopics: string[];
}

export interface Chapter {
  id: string;
  subjectId: string;
  subjectCode: string;
  chapterCode: string;
  chapterNumber: number;
  chapterName: string;
  textbookName: string;
  classification?: SyllabusClassification;
  itemRole?: SyllabusItemRole;
  unitOrSection?: string;
  marksNote?: string;
  topics: ChapterTopic[];
  syllabusStatus: SyllabusStatus;
  academicSession: string;
  isSampleRecord: boolean;
  isVerified: boolean;
  sourceType?: 'official_cbse' | 'custom' | 'demo';
  progress: ChapterProgressMap;
}

export interface SubjectCatalogItem {
  id: string;
  code: string;
  name: string;
  stream: SubjectStream;
  defaultTextbook: string;
  colorHex: string;
}

export interface StudentSubject {
  id: string;
  code: string;
  name: string;
  stream: SubjectStream;
  textbookName: string;
  colorHex: string;
  isActive: boolean;
  isSystem?: boolean;
  academicSession: string;
}

export interface StudyTarget {
  id: string;
  date: string; // YYYY-MM-DD
  subjectId: string;
  subjectCode: string;
  chapterId: string | null;
  activityKey: ActivityKey;
  targetMinutes: number;
  actualMinutes: number;
  status: 'pending' | 'completed' | 'missed' | 'rescheduled';
  notes: string;
}

export interface RevisionEntry {
  id: string;
  chapterId: string;
  subjectId: string;
  subjectCode: string;
  revisionNumber: 1 | 2 | 3;
  scheduledDate: string; // YYYY-MM-DD
  completedDate: string | null;
  status: 'pending' | 'completed';
  notes: string;
}

export interface MockTestRecord {
  id: string;
  subjectId: string;
  subjectCode: string;
  chapterId: string | null;
  testTitle: string;
  testDate: string; // YYYY-MM-DD
  maxMarks: number;
  marksObtained: number;
  timeTakenMinutes: number;
  mistakes: string;
  weakTopics: string[];
  followUpRevisionRequired: boolean;
}

export interface ExamScheduleItem {
  id: string;
  examName: string;
  examDate: string; // YYYY-MM-DD
  subjectId: string | null;
  subjectCode: string | null;
  isPrimaryTarget: boolean;
  notes: string;
}

export type ThemePreference = 'light' | 'dark' | 'system';

export interface RevisionIntervals {
  revision1Days: number;
  revision2Days: number;
  revision3Days: number;
}

export interface StudentProfile {
  id: string;
  name: string;
  email: string;
  className: string;
  board: string;
  academicSession: string;
  schoolName: string;
  avatarUrl: string;
  primaryExamDate: string; // YYYY-MM-DD
  primaryExamName: string;
  dailyTargetHours: number;
  notificationsEnabled: boolean;
  hasCompletedSetup: boolean;
  themePreference: ThemePreference;
  activityWeights: ActivityWeights;
  revisionIntervals: RevisionIntervals;
}

export interface AppWorkspaceState {
  schemaVersion: number;
  confirmedCombinationKey?: string;
  confirmedSyllabusImportKey?: string;
  profile: StudentProfile;
  subjects: StudentSubject[];
  chapters: Chapter[];
  studyTargets: StudyTarget[];
  revisions: RevisionEntry[];
  mockTests: MockTestRecord[];
  exams: ExamScheduleItem[];
  isSignedIn: boolean;
}
