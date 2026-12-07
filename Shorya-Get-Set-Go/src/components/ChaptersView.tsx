import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  CalendarPlus,
  CheckCircle2,
  Download,
  Edit3,
  EyeOff,
  FileSpreadsheet,
  Plus,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import {
  ActivityKey,
  ActivityRecord,
  ActivityStatus,
  ActivityWeights,
  Chapter,
  RevisionIntervals,
  StudentSubject,
  SyllabusClassification,
  SyllabusStatus,
} from '../types/study';
import {
  resolveChapterClassification,
  resolveChapterItemRole,
  SYLLABUS_CLASSIFICATIONS,
} from '../data/verifiedSyllabus2026_27';
import {
  ACTIVITY_DEFINITIONS,
  calculateChapterScore,
  createEmptyProgressMap,
  formatDisplayDate,
  formatMinutes,
  generateUUID,
  getChapterClassification,
  getChapterStageBadgeStyle,
  getPendingActivities,
  getTodayISO,
} from '../utils/scoreEngine';
import {
  buildVerifiedChaptersForImport,
  downloadCSVChapterTemplate,
  downloadExcelChapterTemplate,
  downloadProposedSyllabusExcel,
  parseChaptersFromSpreadsheet,
} from '../utils/exportReports';

interface ChaptersViewProps {
  subjects: StudentSubject[];
  chapters: Chapter[];
  weights: ActivityWeights;
  academicSession: string;
  revisionIntervals: RevisionIntervals;
  selectedSubjectCode: string;
  selectedChapterId: string | null;
  hasScheduledRevisions: (chapterId: string) => boolean;
  onSelectSubjectCode: (code: string) => void;
  onSelectChapterId: (id: string | null) => void;
  onUpdateActivity: (
    chapterId: string,
    activityKey: ActivityKey,
    patch: Partial<ActivityRecord>
  ) => void;
  onUpdateChapter: (chapterId: string, patch: Partial<Chapter>) => void;
  onAddChapter: (chapter: Chapter) => void;
  onImportChapters: (chapters: Chapter[]) => void;
  onScheduleRevisionsForChapter: (chapterId: string) => void;
}

export const ChaptersView: React.FC<ChaptersViewProps> = ({
  subjects,
  chapters,
  weights,
  academicSession,
  revisionIntervals,
  selectedSubjectCode,
  selectedChapterId,
  hasScheduledRevisions,
  onSelectSubjectCode,
  onSelectChapterId,
  onUpdateActivity,
  onUpdateChapter,
  onAddChapter,
  onImportChapters,
  onScheduleRevisionsForChapter,
}) => {
  const activeSubjects = useMemo(() => subjects.filter((s) => s.isActive), [subjects]);
  const [searchQuery, setSearchQuery] = useState('');
  const [syllabusFilter, setSyllabusFilter] = useState<'active' | 'all' | 'excluded'>('active');
  const [classificationFilter, setClassificationFilter] = useState<'ALL' | SyllabusClassification>('ALL');

  // Modals
  const [showAddModal, setShowAddModal] = useState(false);
  const [showImportModal, setShowImportModal] = useState(false);
  const [importFeedback, setImportFeedback] = useState<string | null>(null);

  // Add Chapter Form
  const [newSub, setNewSub] = useState(activeSubjects[0]?.code ?? '');
  const [newNum, setNewNum] = useState(1);
  const [newCode, setNewCode] = useState('');
  const [newClassification, setNewClassification] = useState<SyllabusClassification>('Theory');
  const [newName, setNewName] = useState('');
  const [newTextbook, setNewTextbook] = useState('');
  const [newTopicsRaw, setNewTopicsRaw] = useState('');

  useEffect(() => {
    if (activeSubjects.length > 0 && !activeSubjects.some((s) => s.code === newSub)) {
      setNewSub(activeSubjects[0].code);
    } else if (activeSubjects.length === 0 && newSub !== '') {
      setNewSub('');
    }
  }, [activeSubjects, newSub]);

  // Chapter Detail local states
  const [editingMeta, setEditingMeta] = useState(false);
  const [metaName, setMetaName] = useState('');
  const [metaTextbook, setMetaTextbook] = useState('');
  const [metaCode, setMetaCode] = useState('');
  const [newTopicName, setNewTopicName] = useState('');
  const [newSubtopicsText, setNewSubtopicsText] = useState('');

  const activeChapter = chapters.find((c) => c.id === selectedChapterId) ?? null;

  const filteredChapters = useMemo(() => {
    const activeSet = new Set(activeSubjects.map((s) => s.code));
    return chapters
      .filter((ch) => {
        if (!activeSet.has(ch.subjectCode)) return false;
        if (selectedSubjectCode !== 'ALL' && ch.subjectCode !== selectedSubjectCode) return false;
        if (syllabusFilter === 'active' && ch.syllabusStatus === SyllabusStatus.EXCLUDED) return false;
        if (syllabusFilter === 'excluded' && ch.syllabusStatus !== SyllabusStatus.EXCLUDED)
          return false;
        if (
          classificationFilter !== 'ALL' &&
          resolveChapterClassification(ch) !== classificationFilter
        ) {
          return false;
        }
        if (searchQuery.trim()) {
          const q = searchQuery.toLowerCase();
          const hit =
            ch.chapterName.toLowerCase().includes(q) ||
            ch.chapterCode.toLowerCase().includes(q) ||
            resolveChapterClassification(ch).toLowerCase().includes(q) ||
            resolveChapterItemRole(ch).toLowerCase().includes(q) ||
            ch.topics.some((t) => t.topicName.toLowerCase().includes(q));
          if (!hit) return false;
        }
        return true;
      })
      .sort((a, b) => {
        if (a.subjectCode !== b.subjectCode) return a.subjectCode.localeCompare(b.subjectCode);
        return a.chapterNumber - b.chapterNumber;
      });
  }, [chapters, activeSubjects, selectedSubjectCode, syllabusFilter, classificationFilter, searchQuery]);

  const handleAddChapterSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim() || !newSub) return;
    const subObj = subjects.find((s) => s.code === newSub);
    const code =
      newCode.trim().toUpperCase() || `${newSub}-${String(newNum).padStart(2, '0')}`;
    const chapterId = generateUUID();
    const topics = newTopicsRaw
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean)
      .map((t) => ({
        id: generateUUID(),
        topicName: t,
        subtopics: [],
      }));

    const created: Chapter = {
      id: chapterId,
      subjectId: subObj?.id ?? generateUUID(),
      subjectCode: newSub,
      chapterCode: code,
      chapterNumber: newNum,
      chapterName: newName.trim(),
      textbookName: newTextbook.trim() || subObj?.textbookName || `NCERT ${newSub}`,
      classification: newClassification,
      topics,
      syllabusStatus: SyllabusStatus.INCLUDED,
      academicSession,
      isSampleRecord: false,
      isVerified: true,
      progress: createEmptyProgressMap(chapterId, getTodayISO()),
    };
    onAddChapter(created);
    setNewName('');
    setNewCode('');
    setNewClassification('Theory');
    setNewTopicsRaw('');
    setShowAddModal(false);
  };

  const handleSpreadsheetUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const buffer = reader.result as ArrayBuffer;
      const parsed = parseChaptersFromSpreadsheet(buffer, subjects, academicSession);
      if (parsed.length === 0) {
        setImportFeedback('No valid chapter rows found. Please check the Excel or CSV template format.');
        return;
      }
      onImportChapters(parsed);
      setImportFeedback(
        `Imported ${parsed.length} chapters and initialized ${parsed.length * 9} independent activity records.`
      );
    };
    reader.readAsArrayBuffer(file);
  };

  const handleControlledVerifiedImport = () => {
    const built = buildVerifiedChaptersForImport(subjects, academicSession);
    const existingCodes = new Set(chapters.map((c) => c.chapterCode.trim().toUpperCase()));
    const newItems = built.filter((b) => !existingCodes.has(b.chapterCode.trim().toUpperCase()));
    onImportChapters(newItems);
    if (newItems.length > 0) {
      setImportFeedback(
        `Imported ${newItems.length} verified CBSE ${academicSession} items and initialized ${newItems.length * 9} independent activity records. Existing chapters and progress were preserved.`
      );
    } else {
      setImportFeedback(
        `All ${built.length} verified CBSE ${academicSession} items are already in your workspace. Existing chapters and saved progress remain untouched.`
      );
    }
  };

  const inputCls =
    'w-full min-h-[40px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-3 py-2 text-xs text-[#343746] dark:text-[#F1F3FA] focus:outline-none focus:ring-2 focus:ring-[#6278D8] dark:focus:ring-[#9BB2FF]';

  const getClassificationStyle = (cls: SyllabusClassification): string => {
    switch (cls) {
      case 'Practical':
        return 'border-[#B6D4FC] dark:border-[#B7C7FF]/40 bg-[#DCEBFF]/80 dark:bg-[#B7C7FF]/15 text-[#28538A] dark:text-[#B7C7FF]';
      case 'Project':
        return 'border-[#F7C6AB] dark:border-[#F6B99E]/40 bg-[#FFE7D9]/80 dark:bg-[#F6B99E]/15 text-[#9A4223] dark:text-[#F6B99E]';
      case 'Internal Assessment':
        return 'border-[#F3DC96] dark:border-[#F5D58B]/40 bg-[#FFF2C9]/80 dark:bg-[#F5D58B]/15 text-[#8A5A12] dark:text-[#F5D58B]';
      case 'Theory':
      default:
        return 'border-[#C5D1FA] dark:border-[#9BB2FF]/40 bg-[#E8EDFF]/80 dark:bg-[#9BB2FF]/15 text-[#394BA0] dark:text-[#9BB2FF]';
    }
  };

  // =========================================================================
  // CHAPTER DETAIL SCREEN (9 Independent Preparation Activities + Score Engine)
  // =========================================================================
  if (activeChapter) {
    const score = calculateChapterScore(activeChapter.progress, weights);
    const classification = getChapterClassification(score, activeChapter.progress);
    const badge = getChapterStageBadgeStyle(classification.label);
    const pendingActivities = getPendingActivities(activeChapter.progress);
    const readingDone =
      activeChapter.progress[ActivityKey.READING]?.status === ActivityStatus.COMPLETED;
    const revisionsAlreadyScheduled = hasScheduledRevisions(activeChapter.id);
    const totalMins = ACTIVITY_DEFINITIONS.reduce(
      (sum, d) => sum + (activeChapter.progress[d.key]?.timeSpentMinutes ?? 0),
      0
    );

    const openEditMeta = () => {
      setMetaName(activeChapter.chapterName);
      setMetaTextbook(activeChapter.textbookName);
      setMetaCode(activeChapter.chapterCode);
      setEditingMeta(true);
    };

    const saveMeta = () => {
      onUpdateChapter(activeChapter.id, {
        chapterName: metaName.trim() || activeChapter.chapterName,
        textbookName: metaTextbook.trim() || activeChapter.textbookName,
        chapterCode: metaCode.trim().toUpperCase() || activeChapter.chapterCode,
      });
      setEditingMeta(false);
    };

    const handleAddTopic = (e: React.FormEvent) => {
      e.preventDefault();
      if (!newTopicName.trim()) return;
      const subs = newSubtopicsText
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      onUpdateChapter(activeChapter.id, {
        topics: [
          ...activeChapter.topics,
          {
            id: generateUUID(),
            topicName: newTopicName.trim(),
            subtopics: subs,
          },
        ],
      });
      setNewTopicName('');
      setNewSubtopicsText('');
    };

    const handleRemoveTopic = (topicId: string) => {
      onUpdateChapter(activeChapter.id, {
        topics: activeChapter.topics.filter((t) => t.id !== topicId),
      });
    };

    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => {
              setEditingMeta(false);
              onSelectChapterId(null);
            }}
            className="min-h-[40px] px-3 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/60 dark:hover:bg-[#303B52] flex items-center gap-1.5 cursor-pointer transition-colors"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Back to Chapters</span>
          </button>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={openEditMeta}
              className="min-h-[38px] px-3 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/60 dark:hover:bg-[#303B52] flex items-center gap-1.5 cursor-pointer transition-colors"
            >
              <Edit3 className="w-3.5 h-3.5" />
              <span>Edit Chapter</span>
            </button>
            <button
              type="button"
              onClick={() =>
                onUpdateChapter(activeChapter.id, {
                  syllabusStatus:
                    activeChapter.syllabusStatus === SyllabusStatus.EXCLUDED
                      ? SyllabusStatus.INCLUDED
                      : SyllabusStatus.EXCLUDED,
                })
              }
              className={`min-h-[38px] px-3 py-1.5 rounded-lg border text-xs font-semibold flex items-center gap-1.5 cursor-pointer transition-colors ${
                activeChapter.syllabusStatus === SyllabusStatus.EXCLUDED
                  ? 'border-[#A7DFC3] dark:border-[#A9E5C8]/40 bg-[#DDF4E9] dark:bg-[#A9E5C8]/15 text-[#166534] dark:text-[#A9E5C8]'
                  : 'border-[var(--border-subtle)] bg-[var(--bg-card)] text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/60 dark:hover:bg-[#303B52]'
              }`}
            >
              <EyeOff className="w-3.5 h-3.5" />
              <span>
                {activeChapter.syllabusStatus === SyllabusStatus.EXCLUDED
                  ? 'Restore to Syllabus'
                  : 'Mark Excluded'}
              </span>
            </button>
          </div>
        </div>

        {/* Chapter Header + Automatic Preparation Score */}
        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
          <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-6">
            <div className="flex-1 min-w-0">
              {editingMeta ? (
                <div className="space-y-3 max-w-xl">
                  <div className="grid grid-cols-2 gap-3">
                    <input
                      type="text"
                      value={metaCode}
                      onChange={(e) => setMetaCode(e.target.value)}
                      className={`${inputCls} font-mono uppercase`}
                      aria-label="Chapter code"
                    />
                    <input
                      type="text"
                      value={metaTextbook}
                      onChange={(e) => setMetaTextbook(e.target.value)}
                      className={inputCls}
                      aria-label="Textbook name"
                    />
                  </div>
                  <input
                    type="text"
                    value={metaName}
                    onChange={(e) => setMetaName(e.target.value)}
                    className={`${inputCls} text-sm font-semibold`}
                    aria-label="Chapter name"
                  />
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={saveMeta}
                      className="px-3.5 py-1.5 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold cursor-pointer"
                    >
                      Save Details
                    </button>
                    <button
                      type="button"
                      onClick={() => setEditingMeta(false)}
                      className="px-3.5 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] cursor-pointer"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <>
                  <div className="flex flex-wrap items-center gap-2 text-xs text-[#62667A] dark:text-[#B7C0D3]">
                    <span className="font-mono font-semibold text-[#343746] dark:text-[#F1F3FA]">
                      {activeChapter.chapterCode}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-md border text-[11px] font-semibold ${getClassificationStyle(
                        resolveChapterClassification(activeChapter)
                      )}`}
                    >
                      {resolveChapterClassification(activeChapter)}
                    </span>
                    {resolveChapterItemRole(activeChapter) !== 'Theory Syllabus' && (
                      <span className="px-2 py-0.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-[11px] font-semibold text-[#62667A] dark:text-[#B7C0D3]">
                        {resolveChapterItemRole(activeChapter) === 'Preparation Item (Lab / Practice)'
                          ? 'Prep Item (0 Marks)'
                          : 'CBSE Assessment'}
                      </span>
                    )}
                    {activeChapter.marksNote && (
                      <span className="text-[11px] font-medium text-[#62667A] dark:text-[#B7C0D3]">
                        {activeChapter.marksNote}
                      </span>
                    )}
                    <span aria-hidden="true">·</span>
                    <span>{activeChapter.textbookName}</span>
                    <span aria-hidden="true">·</span>
                    <span>Session {activeChapter.academicSession}</span>
                    {activeChapter.isSampleRecord && (
                      <>
                        <span aria-hidden="true">·</span>
                        <span className="text-[#8A5A12] dark:text-[#F5D58B] font-medium">
                          Sample Record (Verify Syllabus)
                        </span>
                      </>
                    )}
                  </div>
                  <h1 className="font-display text-2xl font-extrabold text-[#343746] dark:text-[#F1F3FA] mt-1.5">
                    {activeChapter.chapterNumber}. {activeChapter.chapterName}
                  </h1>
                  <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-[#62667A] dark:text-[#B7C0D3]">
                    <span className="tabular-nums">
                      Time Invested:{' '}
                      <strong className="text-[#343746] dark:text-[#F1F3FA]">
                        {formatMinutes(totalMins)}
                      </strong>
                    </span>
                    <span aria-hidden="true">·</span>
                    <span className="tabular-nums">
                      Activities Completed:{' '}
                      <strong className="text-[#343746] dark:text-[#F1F3FA]">
                        {9 - pendingActivities.length} / 9
                      </strong>
                    </span>
                  </div>
                </>
              )}

              {/* Revision Scheduling Callout when Reading is Completed */}
              {readingDone && (
                <div className="mt-4 rounded-xl border border-[var(--border-subtle)] bg-[#DCEBFF]/50 dark:bg-[#303B52] p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 theme-surface">
                  <div className="text-xs text-[#343746] dark:text-[#B7C0D3]">
                    <strong className="text-[#343746] dark:text-[#F1F3FA]">Reading Completed.</strong>{' '}
                    {revisionsAlreadyScheduled
                      ? 'Spaced revisions are scheduled in your Revision Schedule.'
                      : `Schedule Revision 1 (+${revisionIntervals.revision1Days}d), Revision 2 (+${revisionIntervals.revision2Days}d), and Revision 3 (+${revisionIntervals.revision3Days}d).`}
                  </div>
                  {!revisionsAlreadyScheduled && (
                    <button
                      type="button"
                      onClick={() => onScheduleRevisionsForChapter(activeChapter.id)}
                      className="min-h-[36px] px-3 py-1.5 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold hover:opacity-90 flex items-center gap-1.5 whitespace-nowrap shrink-0 cursor-pointer"
                    >
                      <CalendarPlus className="w-3.5 h-3.5" />
                      <span>Schedule Revisions</span>
                    </button>
                  )}
                </div>
              )}
            </div>

            {/* Automatic Preparation Score Box */}
            <div className="lg:w-80 shrink-0 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-4 space-y-3 theme-surface">
              <div className="flex items-baseline justify-between">
                <span className="text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3]">
                  Preparation Score
                </span>
                <span className="font-display text-3xl font-extrabold text-[#343746] dark:text-[#F1F3FA] tabular-nums">
                  {score}
                  <span className="text-sm font-semibold text-[#7B8094] dark:text-[#94A0B8]">/100</span>
                </span>
              </div>

              <div className="h-2.5 w-full rounded-full bg-[var(--bg-card)] dark:bg-[#202638] overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-300 ${
                    classification.label === 'Exam Ready'
                      ? 'bg-[#2E8B63] dark:bg-[#A9E5C8]'
                      : 'bg-[#6278D8] dark:bg-[#9BB2FF]'
                  }`}
                  style={{ width: `${score}%` }}
                />
              </div>

              <div className="flex items-center justify-between gap-2">
                <span className="text-xs text-[#62667A] dark:text-[#B7C0D3]">Stage:</span>
                <span
                  className={`px-2.5 py-0.5 rounded-md border text-xs font-semibold ${badge.bg} ${badge.text} ${badge.border}`}
                >
                  {classification.label}
                </span>
              </div>

              {classification.guardedByIncompleteActivities && (
                <div className="rounded-lg border border-[#F3DC96] dark:border-[#F5D58B]/40 bg-[#FFF2C9] dark:bg-[#F5D58B]/15 p-2.5 text-[11px] text-[#8A5A12] dark:text-[#F5D58B]">
                  Guardrail active: Score is {score}/100, but all 9 activities must be Completed for
                  Exam Ready status.
                </div>
              )}

              {pendingActivities.length > 0 ? (
                <div className="pt-2 border-t border-[var(--border-subtle)]">
                  <div className="text-[11px] font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                    Pending Activities ({pendingActivities.length}):
                  </div>
                  <div className="text-[11px] text-[#7B8094] dark:text-[#94A0B8] leading-relaxed">
                    {pendingActivities.map((a) => a.shortLabel).join(' · ')}
                  </div>
                </div>
              ) : (
                <div className="pt-2 border-t border-[var(--border-subtle)] flex items-center gap-1.5 text-xs font-semibold text-[#166534] dark:text-[#A9E5C8]">
                  <CheckCircle2 className="w-4 h-4" />
                  <span>All 9 activities completed — Exam Ready!</span>
                </div>
              )}
            </div>
          </div>
        </section>

        {/* 9 Independent Preparation Activities */}
        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-4">
            <div>
              <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
                9 Independent Preparation Activities
              </h2>
              <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-0.5">
                Each activity updates independently. Completing Reading or Revision 1 never
                auto-completes later stages.
              </p>
            </div>
          </div>

          <div className="space-y-3">
            {ACTIVITY_DEFINITIONS.map((def) => {
              const rec = activeChapter.progress[def.key];
              const weightPct = weights[def.key] ?? def.defaultWeight;
              return (
                <div
                  key={def.key}
                  className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-4 space-y-3 theme-surface"
                >
                  <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-bold text-[#7B8094] dark:text-[#94A0B8] tabular-nums">
                          0{def.order}
                        </span>
                        <h3 className="font-display text-sm font-bold text-[#343746] dark:text-[#F1F3FA]">
                          {def.label}
                        </h3>
                        <span className="text-xs font-mono text-[#62667A] dark:text-[#B7C0D3] tabular-nums">
                          ({weightPct}% weight)
                        </span>
                      </div>
                      <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-0.5">
                        {def.description}
                      </p>
                    </div>

                    {/* Fast 1-tap Status Switcher */}
                    <div className="flex items-center gap-1 p-1 rounded-lg bg-[var(--bg-card)] border border-[var(--border-subtle)] shrink-0 self-start md:self-auto">
                      {[
                        {
                          status: ActivityStatus.NOT_STARTED,
                          label: 'Not Started',
                          activeCls:
                            'bg-[#6278D8] text-[#FAF9F6] dark:bg-[#9BB2FF] dark:text-[#202638]',
                        },
                        {
                          status: ActivityStatus.IN_PROGRESS,
                          label: 'In Progress',
                          activeCls:
                            'bg-[#FFF2C9] text-[#8A5A12] border border-[#F3DC96] dark:bg-[#F5D58B] dark:text-[#202638] dark:border-transparent',
                        },
                        {
                          status: ActivityStatus.COMPLETED,
                          label: 'Completed',
                          activeCls:
                            'bg-[#DDF4E9] text-[#166534] border border-[#A7DFC3] dark:bg-[#A9E5C8] dark:text-[#202638] dark:border-transparent',
                        },
                      ].map((opt) => (
                        <button
                          key={opt.status}
                          type="button"
                          onClick={() => {
                            const today = getTodayISO();
                            const patch: Partial<ActivityRecord> = {
                              status: opt.status,
                              lastUpdated: today,
                            };
                            if (opt.status !== ActivityStatus.NOT_STARTED && !rec.startDate) {
                              patch.startDate = today;
                            }
                            if (opt.status === ActivityStatus.COMPLETED) {
                              patch.completionDate = rec.completionDate || today;
                            } else {
                              patch.completionDate = null;
                            }
                            onUpdateActivity(activeChapter.id, def.key, patch);
                          }}
                          className={`min-h-[36px] px-3 py-1.5 rounded-md text-xs font-semibold transition-colors whitespace-nowrap cursor-pointer ${
                            rec.status === opt.status
                              ? opt.activeCls
                              : 'text-[#62667A] dark:text-[#B7C0D3] hover:bg-[var(--bg-secondary)]'
                          }`}
                        >
                          {opt.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Metadata Inputs: Start Date, Completion Date, Time Spent, Remarks, Last Updated */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-3 pt-2 border-t border-[var(--border-subtle)]">
                    <div className="lg:col-span-2">
                      <label className="block text-[11px] font-medium text-[#62667A] dark:text-[#B7C0D3] mb-1">
                        Start Date
                      </label>
                      <input
                        type="date"
                        value={rec.startDate ?? ''}
                        onChange={(e) =>
                          onUpdateActivity(activeChapter.id, def.key, {
                            startDate: e.target.value || null,
                            lastUpdated: getTodayISO(),
                          })
                        }
                        className="w-full min-h-[36px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-2.5 py-1 text-xs font-mono text-[#343746] dark:text-[#F1F3FA]"
                      />
                    </div>

                    <div className="lg:col-span-2">
                      <label className="block text-[11px] font-medium text-[#62667A] dark:text-[#B7C0D3] mb-1">
                        Completion Date
                      </label>
                      <input
                        type="date"
                        value={rec.completionDate ?? ''}
                        onChange={(e) =>
                          onUpdateActivity(activeChapter.id, def.key, {
                            completionDate: e.target.value || null,
                            lastUpdated: getTodayISO(),
                          })
                        }
                        className="w-full min-h-[36px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-2.5 py-1 text-xs font-mono text-[#343746] dark:text-[#F1F3FA]"
                      />
                    </div>

                    <div className="lg:col-span-3">
                      <label className="block text-[11px] font-medium text-[#62667A] dark:text-[#B7C0D3] mb-1">
                        Time Spent (minutes)
                      </label>
                      <div className="flex items-center gap-1.5">
                        <input
                          type="number"
                          min={0}
                          value={rec.timeSpentMinutes}
                          onChange={(e) =>
                            onUpdateActivity(activeChapter.id, def.key, {
                              timeSpentMinutes: Math.max(0, Number(e.target.value) || 0),
                              lastUpdated: getTodayISO(),
                            })
                          }
                          className="w-20 min-h-[36px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-2.5 py-1 text-xs font-mono tabular-nums text-[#343746] dark:text-[#F1F3FA]"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            onUpdateActivity(activeChapter.id, def.key, {
                              timeSpentMinutes: rec.timeSpentMinutes + 15,
                              lastUpdated: getTodayISO(),
                            })
                          }
                          className="min-h-[36px] px-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] text-[11px] font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] cursor-pointer"
                        >
                          +15m
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            onUpdateActivity(activeChapter.id, def.key, {
                              timeSpentMinutes: rec.timeSpentMinutes + 30,
                              lastUpdated: getTodayISO(),
                            })
                          }
                          className="min-h-[36px] px-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] text-[11px] font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] cursor-pointer"
                        >
                          +30m
                        </button>
                      </div>
                    </div>

                    <div className="lg:col-span-4">
                      <label className="block text-[11px] font-medium text-[#62667A] dark:text-[#B7C0D3] mb-1">
                        Remarks / Focus Notes
                      </label>
                      <input
                        type="text"
                        placeholder="Key formulas, weak problems, or notes..."
                        value={rec.remarks}
                        onChange={(e) =>
                          onUpdateActivity(activeChapter.id, def.key, {
                            remarks: e.target.value,
                            lastUpdated: getTodayISO(),
                          })
                        }
                        className="w-full min-h-[36px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-2.5 py-1 text-xs text-[#343746] dark:text-[#F1F3FA]"
                      />
                    </div>

                    <div className="lg:col-span-1 flex flex-col justify-end">
                      <span className="text-[10px] text-[#7B8094] dark:text-[#94A0B8]">Updated</span>
                      <span className="text-[11px] font-mono text-[#62667A] dark:text-[#B7C0D3] tabular-nums">
                        {formatDisplayDate(rec.lastUpdated)}
                      </span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* Topics & Subtopics Manager */}
        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-5 sm:p-6 theme-surface">
          <h2 className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA] mb-1">
            Chapter Topics & Subtopics
          </h2>
          <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mb-4">
            Verify and refine topics according to the official 2026–27 CBSE curriculum
          </p>

          {activeChapter.topics.length === 0 ? (
            <div className="text-xs text-[#62667A] dark:text-[#B7C0D3] py-3">
              No topics added yet for this chapter.
            </div>
          ) : (
            <div className="divide-y divide-[var(--border-subtle)] mb-5">
              {activeChapter.topics.map((top, i) => (
                <div key={top.id} className="py-3 flex items-start justify-between gap-3">
                  <div>
                    <div className="text-sm font-semibold text-[#343746] dark:text-[#F1F3FA]">
                      {i + 1}. {top.topicName}
                    </div>
                    {top.subtopics.length > 0 && (
                      <div className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-1">
                        Subtopics: {top.subtopics.join(' · ')}
                      </div>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => handleRemoveTopic(top.id)}
                    className="p-1.5 rounded-lg text-[#7B8094] dark:text-[#94A0B8] hover:text-[#9A4223] dark:hover:text-[#F6B99E] hover:bg-[#FFE7D9] dark:hover:bg-[#F6B99E]/15 cursor-pointer"
                    aria-label={`Remove topic ${top.topicName}`}
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              ))}
            </div>
          )}

          <form
            onSubmit={handleAddTopic}
            className="grid grid-cols-1 sm:grid-cols-12 gap-2.5 pt-3 border-t border-[var(--border-subtle)]"
          >
            <input
              type="text"
              placeholder="New topic name"
              value={newTopicName}
              onChange={(e) => setNewTopicName(e.target.value)}
              className={`sm:col-span-5 ${inputCls}`}
            />
            <input
              type="text"
              placeholder="Subtopics (comma separated)"
              value={newSubtopicsText}
              onChange={(e) => setNewSubtopicsText(e.target.value)}
              className={`sm:col-span-5 ${inputCls}`}
            />
            <button
              type="submit"
              className="sm:col-span-2 min-h-[40px] rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold hover:opacity-90 cursor-pointer"
            >
              Add Topic
            </button>
          </form>
        </section>
      </div>
    );
  }

  // =========================================================================
  // CHAPTERS LIST SCREEN
  // =========================================================================
  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-extrabold text-[#343746] dark:text-[#F1F3FA]">
            Chapter Tracker & Syllabus Database
          </h1>
          <p className="text-sm text-[#62667A] dark:text-[#B7C0D3] mt-0.5">
            Track all 9 preparation activities independently for every NCERT Class 11 chapter
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => {
              setImportFeedback(null);
              setShowImportModal(true);
            }}
            className="min-h-[40px] px-3.5 py-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/60 dark:hover:bg-[#303B52] flex items-center gap-1.5 cursor-pointer transition-colors"
          >
            <FileSpreadsheet className="w-3.5 h-3.5" />
            <span>Import Excel / CSV</span>
          </button>
          <button
            type="button"
            onClick={() => setShowAddModal(true)}
            className="min-h-[40px] px-4 py-2 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-xs font-semibold text-[#FAF9F6] dark:text-[#202638] hover:opacity-90 flex items-center gap-1.5 cursor-pointer transition-opacity"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Add Chapter</span>
          </button>
        </div>
      </div>

      {/* Syllabus Accuracy Notice */}
      <div className="rounded-xl border border-[#F3DC96] dark:border-[#F5D58B]/40 bg-[#FFF2C9]/80 dark:bg-[#F5D58B]/15 px-4 py-3 flex items-start gap-2.5 text-xs text-[#8A5A12] dark:text-[#F5D58B] theme-surface">
        <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
        <div>
          {chapters.some((c) => c.isSampleRecord) ? (
            <>
              <strong>Optional Demo Records Loaded:</strong> Verify chapter inclusions and deletions
              against the official CBSE 2026–27 syllabus circular, or import your verified chapters
              via Excel / CSV.
            </>
          ) : chapters.length > 0 ? (
            <>
              <strong>Verified CBSE Class 11 Syllabus ({academicSession}):</strong>{' '}
              {chapters.length} trackable items loaded with{' '}
              {(chapters.length * 9).toLocaleString()} independent preparation activity records.
              Import additional entries via Excel / CSV or add custom chapters anytime.
            </>
          ) : (
            <>
              <strong>Verified Syllabus Workspace ({academicSession}):</strong> Import your school’s
              verified CBSE 2026–27 chapter list using Excel / CSV or add chapters manually. Each
              chapter automatically creates 9 independent study activity records.
            </>
          )}
        </div>
      </div>

      {/* Subject Filter Tabs + Search */}
      <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-4 space-y-3 theme-surface">
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => onSelectSubjectCode('ALL')}
            className={`min-h-[36px] px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors cursor-pointer ${
              selectedSubjectCode === 'ALL'
                ? 'bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638]'
                : 'bg-[var(--bg-secondary)] text-[#62667A] dark:text-[#B7C0D3] hover:text-[#343746] dark:hover:text-[#F1F3FA]'
            }`}
          >
            All Active Subjects
          </button>
          {activeSubjects.map((sub) => (
            <button
              key={sub.code}
              type="button"
              onClick={() => onSelectSubjectCode(sub.code)}
              className={`min-h-[36px] px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors cursor-pointer ${
                selectedSubjectCode === sub.code
                  ? 'bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638]'
                  : 'bg-[var(--bg-secondary)] text-[#62667A] dark:text-[#B7C0D3] hover:text-[#343746] dark:hover:text-[#F1F3FA]'
              }`}
            >
              {sub.name} ({sub.code})
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-1.5 pt-1 border-t border-[var(--border-subtle)]">
          <button
            type="button"
            onClick={() => setClassificationFilter('ALL')}
            className={`min-h-[32px] px-2.5 py-1 rounded-md text-[11px] font-semibold transition-colors cursor-pointer ${
              classificationFilter === 'ALL'
                ? 'bg-[#343746] dark:bg-[#F1F3FA] text-[#FAF9F6] dark:text-[#202638]'
                : 'bg-[var(--bg-secondary)] text-[#62667A] dark:text-[#B7C0D3] hover:text-[#343746] dark:hover:text-[#F1F3FA]'
            }`}
          >
            All Classifications
          </button>
          {SYLLABUS_CLASSIFICATIONS.map((cls) => (
            <button
              key={cls}
              type="button"
              onClick={() => setClassificationFilter(cls)}
              className={`min-h-[32px] px-2.5 py-1 rounded-md text-[11px] font-semibold transition-colors cursor-pointer ${
                classificationFilter === cls
                  ? 'bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638]'
                  : 'bg-[var(--bg-secondary)] text-[#62667A] dark:text-[#B7C0D3] hover:text-[#343746] dark:hover:text-[#F1F3FA]'
              }`}
            >
              {cls}
            </button>
          ))}
        </div>

        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-[#7B8094] dark:text-[#94A0B8] absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search by code (e.g. PHY-01, PHY-EXP-A01), title, or topic..."
              className="w-full min-h-[40px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] pl-9 pr-3 py-2 text-xs text-[#343746] dark:text-[#F1F3FA] focus:outline-none focus:ring-2 focus:ring-[#6278D8] dark:focus:ring-[#9BB2FF]"
            />
          </div>

          <div className="flex items-center gap-1 p-1 rounded-lg bg-[var(--bg-secondary)] self-start">
            {[
              { id: 'active', label: 'Included' },
              { id: 'excluded', label: 'Excluded' },
              { id: 'all', label: 'All' },
            ].map((f) => (
              <button
                key={f.id}
                type="button"
                onClick={() => setSyllabusFilter(f.id as 'active' | 'all' | 'excluded')}
                className={`px-3 py-1.5 rounded-md text-xs font-semibold cursor-pointer transition-colors ${
                  syllabusFilter === f.id
                    ? 'bg-[var(--bg-card)] text-[#343746] dark:text-[#F1F3FA] shadow-xs'
                    : 'text-[#62667A] dark:text-[#B7C0D3] hover:text-[#343746] dark:hover:text-[#F1F3FA]'
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Chapters Table / Card List */}
      {filteredChapters.length === 0 ? (
        <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-10 text-center space-y-3 theme-surface">
          <div className="text-sm font-semibold text-[#343746] dark:text-[#F1F3FA]">
            {activeSubjects.length === 0
              ? 'Select your subjects first in My Subjects'
              : 'No chapters imported or added yet'}
          </div>
          <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] max-w-md mx-auto">
            {activeSubjects.length === 0
              ? 'Activate your CBSE Class 11 subjects first, then add or import your verified chapters.'
              : 'Import your verified CBSE 2026–27 chapters via Excel/CSV or add a chapter manually to initialize all 9 activity trackers.'}
          </p>
          {activeSubjects.length > 0 && (
            <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
              <button
                type="button"
                onClick={() => {
                  setImportFeedback(null);
                  setShowImportModal(true);
                }}
                className="min-h-[38px] px-3.5 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] cursor-pointer"
              >
                Import Excel / CSV
              </button>
              <button
                type="button"
                onClick={() => setShowAddModal(true)}
                className="min-h-[38px] px-3.5 py-1.5 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold hover:opacity-90 cursor-pointer"
              >
                Add Chapter Manually
              </button>
            </div>
          )}
        </div>
      ) : (
        <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] overflow-hidden theme-surface">
          <div className="divide-y divide-[var(--border-subtle)]">
            {filteredChapters.map((ch) => {
              const score = calculateChapterScore(ch.progress, weights);
              const cls = getChapterClassification(score, ch.progress);
              const badge = getChapterStageBadgeStyle(cls.label);
              const completedCount = 9 - getPendingActivities(ch.progress).length;
              const readingDone =
                ch.progress[ActivityKey.READING]?.status === ActivityStatus.COMPLETED;

              return (
                <button
                  key={ch.id}
                  type="button"
                  onClick={() => onSelectChapterId(ch.id)}
                  className="w-full text-left p-4 sm:px-6 sm:py-4 hover:bg-[#E8EDFF]/40 dark:hover:bg-[#303B52] transition-colors flex flex-col lg:flex-row lg:items-center justify-between gap-4 cursor-pointer"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2 text-xs text-[#62667A] dark:text-[#B7C0D3]">
                      <span className="font-mono font-bold text-[#343746] dark:text-[#F1F3FA]">
                        {ch.chapterCode}
                      </span>
                      <span
                        className={`px-2 py-0.5 rounded-md border text-[10px] font-semibold ${getClassificationStyle(
                          resolveChapterClassification(ch)
                        )}`}
                      >
                        {resolveChapterClassification(ch)}
                      </span>
                      {resolveChapterItemRole(ch) !== 'Theory Syllabus' && (
                        <span className="px-2 py-0.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-[10px] font-semibold text-[#62667A] dark:text-[#B7C0D3]">
                          {resolveChapterItemRole(ch) === 'Preparation Item (Lab / Practice)'
                            ? 'Prep Item'
                            : 'CBSE Assessment'}
                        </span>
                      )}
                      <span aria-hidden="true">·</span>
                      <span>{ch.textbookName}</span>
                      {ch.syllabusStatus === SyllabusStatus.EXCLUDED && (
                        <>
                          <span aria-hidden="true">·</span>
                          <span className="text-[#9A4223] dark:text-[#F6B99E] font-semibold">
                            Excluded
                          </span>
                        </>
                      )}
                    </div>
                    <div className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA] mt-0.5 truncate">
                      {ch.chapterNumber}. {ch.chapterName}
                    </div>
                    <div className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-1">
                      {completedCount}/9 activities completed · Reading:{' '}
                      {readingDone
                        ? 'Done'
                        : ch.progress[ActivityKey.READING].status === ActivityStatus.IN_PROGRESS
                        ? 'In Progress'
                        : 'Not Started'}
                      {ch.topics.length > 0 ? ` · ${ch.topics.length} topics` : ''}
                    </div>
                  </div>

                  {/* 9-dot mini activity strip + score */}
                  <div className="flex flex-wrap sm:flex-nowrap items-center gap-4 shrink-0">
                    <div className="flex items-center gap-1" title="9 Preparation Activities">
                      {ACTIVITY_DEFINITIONS.map((def) => {
                        const st = ch.progress[def.key]?.status;
                        return (
                          <span
                            key={def.key}
                            title={`${def.label}: ${st}`}
                            className={`h-2.5 w-2.5 rounded-xs ${
                              st === ActivityStatus.COMPLETED
                                ? 'bg-[#2E8B63] dark:bg-[#A9E5C8]'
                                : st === ActivityStatus.IN_PROGRESS
                                ? 'bg-[#D99B26] dark:bg-[#F5D58B]'
                                : 'bg-[#E5E2D9] dark:bg-[#3B4763]'
                            }`}
                          />
                        );
                      })}
                    </div>

                    <div className="w-14 text-right font-display text-base font-extrabold text-[#343746] dark:text-[#F1F3FA] tabular-nums">
                      {score}%
                    </div>

                    <span
                      className={`px-2.5 py-1 rounded-md border text-xs font-semibold whitespace-nowrap ${badge.bg} ${badge.text} ${badge.border}`}
                    >
                      {cls.label}
                    </span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Add Chapter Modal */}
      {showAddModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#202638]/60 dark:bg-[#131824]/75 backdrop-blur-xs p-4"
          role="dialog"
          aria-modal="true"
        >
          <form
            onSubmit={handleAddChapterSubmit}
            className="w-full max-w-md rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-6 space-y-4 shadow-xl theme-surface"
          >
            <div className="flex items-center justify-between">
              <h3 className="font-display text-lg font-bold text-[#343746] dark:text-[#F1F3FA]">
                Add NCERT Chapter
              </h3>
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="p-1.5 rounded-lg text-[#62667A] dark:text-[#B7C0D3] hover:bg-[var(--bg-secondary)] cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                  Subject
                </label>
                <select
                  value={newSub}
                  onChange={(e) => setNewSub(e.target.value)}
                  className={`${inputCls} text-sm`}
                >
                  {activeSubjects.map((s) => (
                    <option key={s.code} value={s.code}>
                      {s.name} ({s.code})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                  Chapter No.
                </label>
                <input
                  type="number"
                  min={1}
                  value={newNum}
                  onChange={(e) => setNewNum(Number(e.target.value) || 1)}
                  className={`${inputCls} text-sm font-mono`}
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                  Unique Code (Optional)
                </label>
                <input
                  type="text"
                  placeholder={`${newSub}-${String(newNum).padStart(2, '0')}`}
                  value={newCode}
                  onChange={(e) => setNewCode(e.target.value)}
                  className={`${inputCls} text-sm font-mono uppercase`}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                  Classification
                </label>
                <select
                  value={newClassification}
                  onChange={(e) => setNewClassification(e.target.value as SyllabusClassification)}
                  className={`${inputCls} text-sm`}
                >
                  {SYLLABUS_CLASSIFICATIONS.map((cls) => (
                    <option key={cls} value={cls}>
                      {cls}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                Chapter Name
              </label>
              <input
                type="text"
                required
                placeholder="e.g. Gravitation"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                className={`${inputCls} text-sm`}
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                Textbook Name
              </label>
              <input
                type="text"
                placeholder="e.g. NCERT Physics Part I (Class XI)"
                value={newTextbook}
                onChange={(e) => setNewTextbook(e.target.value)}
                className={`${inputCls} text-sm`}
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1">
                Topics (comma separated)
              </label>
              <input
                type="text"
                placeholder="Kepler laws, Universal law of gravitation, Escape speed"
                value={newTopicsRaw}
                onChange={(e) => setNewTopicsRaw(e.target.value)}
                className={inputCls}
              />
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="min-h-[40px] px-4 py-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="min-h-[40px] px-4 py-2 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold cursor-pointer"
              >
                Save Chapter
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Excel / CSV Import Modal */}
      {showImportModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#202638]/60 dark:bg-[#131824]/75 backdrop-blur-xs p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-6 space-y-4 shadow-xl theme-surface">
            <div className="flex items-center justify-between">
              <h3 className="font-display text-lg font-bold text-[#343746] dark:text-[#F1F3FA]">
                Import Verified Chapters (Excel / CSV)
              </h3>
              <button
                type="button"
                onClick={() => setShowImportModal(false)}
                className="p-1.5 rounded-lg text-[#62667A] dark:text-[#B7C0D3] hover:bg-[var(--bg-secondary)] cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] leading-relaxed">
              Upload an Excel (<code className="font-mono">.xlsx</code> / <code className="font-mono">.xls</code>) or CSV file
              containing verified CBSE Class 11 chapters for session <strong>{academicSession}</strong>.
              All 9 independent preparation activities are created automatically for every chapter.
            </p>

            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={downloadExcelChapterTemplate}
                className="min-h-[40px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3 py-2 text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] flex items-center justify-center gap-1.5 cursor-pointer"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Excel Template</span>
              </button>
              <button
                type="button"
                onClick={downloadCSVChapterTemplate}
                className="min-h-[40px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3 py-2 text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] flex items-center justify-center gap-1.5 cursor-pointer"
              >
                <Download className="w-3.5 h-3.5" />
                <span>CSV Template</span>
              </button>
            </div>

            <div className="space-y-2">
              <button
                type="button"
                onClick={handleControlledVerifiedImport}
                className="w-full min-h-[40px] rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] px-3 py-2 text-xs font-semibold text-[#FAF9F6] dark:text-[#202638] hover:opacity-90 flex items-center justify-center gap-1.5 cursor-pointer"
              >
                <CheckCircle2 className="w-3.5 h-3.5" />
                <span>Import Approved 2026–27 Syllabus (138 Items)</span>
              </button>

              <button
                type="button"
                onClick={downloadProposedSyllabusExcel}
                className="w-full min-h-[40px] rounded-lg border border-[#A7DFC3] dark:border-[#A9E5C8]/40 bg-[#DDF4E9]/80 dark:bg-[#A9E5C8]/15 px-3 py-2 text-xs font-semibold text-[#166534] dark:text-[#A9E5C8] hover:opacity-90 flex items-center justify-center gap-1.5 cursor-pointer"
              >
                <FileSpreadsheet className="w-3.5 h-3.5" />
                <span>Download Proposed 2026–27 Syllabus (.xlsx)</span>
              </button>
            </div>

            <label className="block">
              <span className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1.5">
                Select Excel or CSV File
              </span>
              <input
                type="file"
                accept=".xlsx,.xls,.csv,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                onChange={handleSpreadsheetUpload}
                className="block w-full text-xs text-[#62667A] dark:text-[#B7C0D3] file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-semibold file:bg-[#6278D8] dark:file:bg-[#9BB2FF] file:text-[#FAF9F6] dark:file:text-[#202638] hover:file:opacity-90 cursor-pointer"
              />
            </label>

            {importFeedback && (
              <div className="rounded-lg border border-[#A7DFC3] dark:border-[#A9E5C8]/40 bg-[#DDF4E9] dark:bg-[#A9E5C8]/15 px-3 py-2 text-xs text-[#166534] dark:text-[#A9E5C8]">
                {importFeedback}
              </div>
            )}

            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={() => setShowImportModal(false)}
                className="min-h-[40px] px-4 py-2 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638] text-xs font-semibold cursor-pointer"
              >
                Done
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
