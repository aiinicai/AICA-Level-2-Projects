import {
  ActivityDefinition,
  ActivityKey,
  ActivityRecord,
  ActivityStatus,
  ActivityWeights,
  Chapter,
  ChapterProgressMap,
  ReadinessClassification,
  SyllabusStatus,
} from '../types/study';

export const ACTIVITY_DEFINITIONS: ActivityDefinition[] = [
  {
    key: ActivityKey.READING,
    label: 'Reading',
    shortLabel: 'Reading',
    order: 1,
    defaultWeight: 15,
    description: 'First complete NCERT reading of the chapter text and examples.',
  },
  {
    key: ActivityKey.UNDERSTANDING,
    label: 'Understanding',
    shortLabel: 'Understanding',
    order: 2,
    defaultWeight: 15,
    description: 'Conceptual clarity of derivations, definitions, and core principles.',
  },
  {
    key: ActivityKey.NOTES,
    label: 'Notes Preparation',
    shortLabel: 'Notes',
    order: 3,
    defaultWeight: 10,
    description: 'Structured short notes, formula sheets, and key diagrams.',
  },
  {
    key: ActivityKey.REVISION_1,
    label: 'First Revision',
    shortLabel: 'Revision 1',
    order: 4,
    defaultWeight: 10,
    description: 'Initial spaced recall shortly after first reading.',
  },
  {
    key: ActivityKey.REVISION_2,
    label: 'Second Revision',
    shortLabel: 'Revision 2',
    order: 5,
    defaultWeight: 10,
    description: 'Reinforcement recall and weak-spot check.',
  },
  {
    key: ActivityKey.REVISION_3,
    label: 'Third Revision',
    shortLabel: 'Revision 3',
    order: 6,
    defaultWeight: 10,
    description: 'Pre-exam rapid consolidation review.',
  },
  {
    key: ActivityKey.QUESTION_PRACTICE,
    label: 'Question Practice',
    shortLabel: 'Questions',
    order: 7,
    defaultWeight: 10,
    description: 'Extra exemplar, competency-based, and case-study questions.',
  },
  {
    key: ActivityKey.NCERT_EXERCISES,
    label: 'NCERT Exercises',
    shortLabel: 'NCERT Ex.',
    order: 8,
    defaultWeight: 10,
    description: 'In-text and end-of-chapter NCERT exercise problems solved.',
  },
  {
    key: ActivityKey.MOCK_TEST,
    label: 'Mock Test',
    shortLabel: 'Mock Test',
    order: 9,
    defaultWeight: 10,
    description: 'Timed self-assessment or chapter test completed.',
  },
];

export const DEFAULT_ACTIVITY_WEIGHTS: ActivityWeights = {
  [ActivityKey.READING]: 15,
  [ActivityKey.UNDERSTANDING]: 15,
  [ActivityKey.NOTES]: 10,
  [ActivityKey.REVISION_1]: 10,
  [ActivityKey.REVISION_2]: 10,
  [ActivityKey.REVISION_3]: 10,
  [ActivityKey.QUESTION_PRACTICE]: 10,
  [ActivityKey.NCERT_EXERCISES]: 10,
  [ActivityKey.MOCK_TEST]: 10,
};

export function generateUUID(): string {
  if (typeof globalThis !== 'undefined' && globalThis.crypto?.randomUUID) {
    return globalThis.crypto.randomUUID();
  }
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === 'x' ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

export function isValidUUID(value: string | undefined | null): boolean {
  if (!value) return false;
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(value);
}

export function createEmptyActivityRecord(
  chapterId = '',
  activityKey: ActivityKey = ActivityKey.READING,
  today = getTodayISO()
): ActivityRecord {
  return {
    id: generateUUID(),
    chapterId,
    activityKey,
    status: ActivityStatus.NOT_STARTED,
    startDate: null,
    completionDate: null,
    timeSpentMinutes: 0,
    remarks: '',
    lastUpdated: today,
  };
}

export function createEmptyProgressMap(chapterId = '', today = getTodayISO()): ChapterProgressMap {
  return {
    [ActivityKey.READING]: createEmptyActivityRecord(chapterId, ActivityKey.READING, today),
    [ActivityKey.UNDERSTANDING]: createEmptyActivityRecord(chapterId, ActivityKey.UNDERSTANDING, today),
    [ActivityKey.NOTES]: createEmptyActivityRecord(chapterId, ActivityKey.NOTES, today),
    [ActivityKey.REVISION_1]: createEmptyActivityRecord(chapterId, ActivityKey.REVISION_1, today),
    [ActivityKey.REVISION_2]: createEmptyActivityRecord(chapterId, ActivityKey.REVISION_2, today),
    [ActivityKey.REVISION_3]: createEmptyActivityRecord(chapterId, ActivityKey.REVISION_3, today),
    [ActivityKey.QUESTION_PRACTICE]: createEmptyActivityRecord(chapterId, ActivityKey.QUESTION_PRACTICE, today),
    [ActivityKey.NCERT_EXERCISES]: createEmptyActivityRecord(chapterId, ActivityKey.NCERT_EXERCISES, today),
    [ActivityKey.MOCK_TEST]: createEmptyActivityRecord(chapterId, ActivityKey.MOCK_TEST, today),
  };
}

export function getActivityMultiplier(status: ActivityStatus): number {
  switch (status) {
    case ActivityStatus.COMPLETED:
      return 1;
    case ActivityStatus.IN_PROGRESS:
      return 0.5;
    case ActivityStatus.NOT_STARTED:
    default:
      return 0;
  }
}

export function calculateChapterScore(
  progress: ChapterProgressMap,
  weights: ActivityWeights = DEFAULT_ACTIVITY_WEIGHTS
): number {
  const totalWeight = ACTIVITY_DEFINITIONS.reduce(
    (sum, def) => sum + (weights[def.key] ?? def.defaultWeight),
    0
  );
  if (totalWeight <= 0) return 0;

  const earned = ACTIVITY_DEFINITIONS.reduce((sum, def) => {
    const weight = weights[def.key] ?? def.defaultWeight;
    const record = progress[def.key];
    const mult = getActivityMultiplier(record?.status ?? ActivityStatus.NOT_STARTED);
    return sum + weight * mult;
  }, 0);

  return Math.round((earned / totalWeight) * 100);
}

export function areAllActivitiesCompleted(progress: ChapterProgressMap): boolean {
  return ACTIVITY_DEFINITIONS.every(
    (def) => progress[def.key]?.status === ActivityStatus.COMPLETED
  );
}

export function areAllActivitiesNotStarted(progress: ChapterProgressMap): boolean {
  return ACTIVITY_DEFINITIONS.every(
    (def) => (progress[def.key]?.status ?? ActivityStatus.NOT_STARTED) === ActivityStatus.NOT_STARTED
  );
}

export function getPendingActivities(progress: ChapterProgressMap): ActivityDefinition[] {
  return ACTIVITY_DEFINITIONS.filter(
    (def) => progress[def.key]?.status !== ActivityStatus.COMPLETED
  );
}

export function getChapterClassification(
  score: number,
  progress: ChapterProgressMap
): {
  label: ReadinessClassification;
  guardedByIncompleteActivities: boolean;
} {
  const allCompleted = areAllActivitiesCompleted(progress);
  if (score >= 91) {
    if (allCompleted) {
      return { label: 'Exam Ready', guardedByIncompleteActivities: false };
    }
    return { label: 'Almost Exam Ready', guardedByIncompleteActivities: true };
  }
  if (score >= 81) return { label: 'Almost Exam Ready', guardedByIncompleteActivities: false };
  if (score >= 61) return { label: 'Revision Stage', guardedByIncompleteActivities: false };
  if (score >= 41) return { label: 'Learning Stage', guardedByIncompleteActivities: false };
  if (score >= 21) return { label: 'Initial Preparation', guardedByIncompleteActivities: false };
  return { label: 'Not Prepared', guardedByIncompleteActivities: false };
}

export function getChapterStageBadgeStyle(label: ReadinessClassification): {
  text: string;
  bg: string;
  border: string;
} {
  switch (label) {
    case 'Exam Ready':
      return {
        text: 'text-[#166534] dark:text-[#A9E5C8]',
        bg: 'bg-[#DDF4E9] dark:bg-[#A9E5C8]/15',
        border: 'border-[#A7DFC3] dark:border-[#A9E5C8]/40',
      };
    case 'Almost Exam Ready':
      return {
        text: 'text-[#394BA0] dark:text-[#9BB2FF]',
        bg: 'bg-[#E8EDFF] dark:bg-[#9BB2FF]/15',
        border: 'border-[#C5D1FA] dark:border-[#9BB2FF]/40',
      };
    case 'Revision Stage':
      return {
        text: 'text-[#28538A] dark:text-[#B7C7FF]',
        bg: 'bg-[#DCEBFF] dark:bg-[#B7C7FF]/15',
        border: 'border-[#B6D4FC] dark:border-[#B7C7FF]/40',
      };
    case 'Learning Stage':
      return {
        text: 'text-[#8A5A12] dark:text-[#F5D58B]',
        bg: 'bg-[#FFF2C9] dark:bg-[#F5D58B]/15',
        border: 'border-[#F3DC96] dark:border-[#F5D58B]/40',
      };
    case 'Initial Preparation':
      return {
        text: 'text-[#9A4223] dark:text-[#F6B99E]',
        bg: 'bg-[#FFE7D9] dark:bg-[#F6B99E]/15',
        border: 'border-[#F7C6AB] dark:border-[#F6B99E]/40',
      };
    case 'Not Prepared':
    default:
      return {
        text: 'text-[#62667A] dark:text-[#B7C0D3]',
        bg: 'bg-[#F3F1EC] dark:bg-[#303B52]',
        border: 'border-[#E5E2D9] dark:border-[#3C4966]',
      };
  }
}

export type ChapterSummaryBucket =
  | 'not_started'
  | 'in_progress'
  | 'reading_completed'
  | 'fully_prepared';

export function getChapterSummaryBucket(progress: ChapterProgressMap): ChapterSummaryBucket {
  if (areAllActivitiesCompleted(progress)) return 'fully_prepared';
  if (areAllActivitiesNotStarted(progress)) return 'not_started';
  if (progress[ActivityKey.READING]?.status === ActivityStatus.COMPLETED) {
    return 'reading_completed';
  }
  return 'in_progress';
}

export function getIncludedChapters(chapters: Chapter[], activeSubjectCodes?: Set<string>): Chapter[] {
  return chapters.filter((ch) => {
    if (ch.syllabusStatus === SyllabusStatus.EXCLUDED) return false;
    if (activeSubjectCodes && !activeSubjectCodes.has(ch.subjectCode)) return false;
    return true;
  });
}

export function getTodayISO(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function addDaysISO(dateISO: string, days: number): string {
  const [y, m, d] = dateISO.split('-').map(Number);
  const dt = new Date(y, m - 1, d);
  dt.setDate(dt.getDate() + days);
  const ny = dt.getFullYear();
  const nm = String(dt.getMonth() + 1).padStart(2, '0');
  const nd = String(dt.getDate()).padStart(2, '0');
  return `${ny}-${nm}-${nd}`;
}

export function getDaysUntil(targetDateISO: string, fromDateISO = getTodayISO()): number {
  const [ty, tm, td] = targetDateISO.split('-').map(Number);
  const [fy, fm, fd] = fromDateISO.split('-').map(Number);
  const target = new Date(ty, tm - 1, td).getTime();
  const from = new Date(fy, fm - 1, fd).getTime();
  return Math.ceil((target - from) / (1000 * 60 * 60 * 24));
}

export function formatDisplayDate(dateISO: string | null): string {
  if (!dateISO) return '—';
  const parts = dateISO.split('-').map(Number);
  if (parts.length !== 3 || parts.some(isNaN)) return dateISO;
  const dt = new Date(parts[0], parts[1] - 1, parts[2]);
  return dt.toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  });
}

export function formatMinutes(minutes: number): string {
  if (!minutes || minutes <= 0) return '0m';
  const hrs = Math.floor(minutes / 60);
  const mins = minutes % 60;
  if (hrs === 0) return `${mins}m`;
  if (mins === 0) return `${hrs}h`;
  return `${hrs}h ${mins}m`;
}
