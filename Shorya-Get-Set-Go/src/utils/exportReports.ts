import { jsPDF } from 'jspdf';
import * as XLSX from 'xlsx';
import { SUBJECT_ID_BY_CODE } from '../data/sampleData';
import {
  getSyllabusEntryByCode,
  normalizeSyllabusClassification,
  normalizeSyllabusItemRole,
  resolveChapterClassification,
  resolveChapterItemRole,
  SYLLABUS_CLASSIFICATIONS,
  VERIFIED_SYLLABUS_2026_27,
} from '../data/verifiedSyllabus2026_27';
import {
  ActivityStatus,
  AppWorkspaceState,
  Chapter,
  StudentSubject,
  SubjectStream,
  SyllabusStatus,
} from '../types/study';
import {
  ACTIVITY_DEFINITIONS,
  calculateChapterScore,
  createEmptyProgressMap,
  formatMinutes,
  generateUUID,
  getChapterClassification,
  getIncludedChapters,
  getTodayISO,
} from './scoreEngine';

export function exportProgressToExcel(state: AppWorkspaceState): void {
  const wb = XLSX.utils.book_new();
  const activeCodes = new Set(state.subjects.filter((s) => s.isActive).map((s) => s.code));
  const includedChapters = getIncludedChapters(state.chapters, activeCodes);

  // 1. Overall & Subject-wise Summary
  const subjectRows = state.subjects
    .filter((s) => s.isActive)
    .map((sub) => {
      const subChs = includedChapters.filter((c) => c.subjectCode === sub.code);
      const scores = subChs.map((c) =>
        calculateChapterScore(c.progress, state.profile.activityWeights)
      );
      const avg =
        scores.length > 0 ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length) : 0;
      const examReady = subChs.filter((c) => {
        const sc = calculateChapterScore(c.progress, state.profile.activityWeights);
        return getChapterClassification(sc, c.progress).label === 'Exam Ready';
      }).length;
      return {
        'Subject ID': sub.id,
        'Subject Code': sub.code,
        'Subject Name': sub.name,
        Textbook: sub.textbookName,
        'Active Chapters': subChs.length,
        'Exam Ready Chapters': examReady,
        'Preparation %': avg,
      };
    });

  const wsSubjects = XLSX.utils.json_to_sheet(subjectRows);
  XLSX.utils.book_append_sheet(wb, wsSubjects, 'Subject Summary');

  // 2. Chapter-wise & Activity-wise Matrix
  const chapterRows = includedChapters.map((ch) => {
    const score = calculateChapterScore(ch.progress, state.profile.activityWeights);
    const cls = getChapterClassification(score, ch.progress);
    const syllabusClass = resolveChapterClassification(ch);
    const trackingRole = resolveChapterItemRole(ch);
    const row: Record<string, string | number> = {
      'Chapter ID': ch.id,
      'Chapter Code': ch.chapterCode,
      Subject: ch.subjectCode,
      'Chapter No.': ch.chapterNumber,
      Classification: syllabusClass,
      'Tracking Role': trackingRole,
      'Chapter Name': ch.chapterName,
      Verification: ch.isSampleRecord ? 'Sample Demo Record' : 'Verified / Student Added',
      'Score (/100)': score,
      'Readiness Stage': cls.label,
    };
    ACTIVITY_DEFINITIONS.forEach((def) => {
      const rec = ch.progress[def.key];
      row[def.label] =
        rec.status === ActivityStatus.COMPLETED
          ? 'Completed'
          : rec.status === ActivityStatus.IN_PROGRESS
          ? 'In Progress'
          : 'Not Started';
    });
    return row;
  });
  const wsChapters = XLSX.utils.json_to_sheet(chapterRows);
  XLSX.utils.book_append_sheet(wb, wsChapters, 'Chapter Progress');

  // 3. Revision Pending List
  const revisionRows = state.revisions.map((rev) => {
    const ch = state.chapters.find((c) => c.id === rev.chapterId);
    return {
      'Chapter Code': ch?.chapterCode ?? rev.chapterId,
      'Chapter Name': ch?.chapterName ?? 'Unknown',
      Subject: rev.subjectCode,
      'Revision #': `Revision ${rev.revisionNumber}`,
      'Scheduled Date': rev.scheduledDate,
      Status: rev.status === 'completed' ? 'Completed' : 'Pending',
      'Completed Date': rev.completedDate ?? '—',
      Notes: rev.notes,
    };
  });
  const wsRevisions = XLSX.utils.json_to_sheet(revisionRows);
  XLSX.utils.book_append_sheet(wb, wsRevisions, 'Revision Schedule');

  // 4. Mock Test Performance
  const mockRows = state.mockTests.map((mt) => {
    const ch = state.chapters.find((c) => c.id === mt.chapterId);
    const pct = Math.round((mt.marksObtained / mt.maxMarks) * 100);
    return {
      Date: mt.testDate,
      Subject: mt.subjectCode,
      Chapter: ch ? `${ch.chapterCode} ${ch.chapterName}` : 'Full / Multi-Chapter',
      'Test Title': mt.testTitle,
      'Marks Obtained': mt.marksObtained,
      'Max Marks': mt.maxMarks,
      'Percentage (%)': pct,
      'Time Taken (min)': mt.timeTakenMinutes,
      'Weak Topics': mt.weakTopics.join('; '),
      'Follow-up Revision': mt.followUpRevisionRequired ? 'Yes' : 'No',
    };
  });
  const wsMocks = XLSX.utils.json_to_sheet(mockRows);
  XLSX.utils.book_append_sheet(wb, wsMocks, 'Mock Tests');

  // 5. Daily & Weekly Study Logs
  const logRows = state.studyTargets.map((t) => {
    const ch = state.chapters.find((c) => c.id === t.chapterId);
    const act = ACTIVITY_DEFINITIONS.find((a) => a.key === t.activityKey);
    return {
      Date: t.date,
      Subject: t.subjectCode,
      Chapter: ch ? ch.chapterName : 'General',
      Activity: act?.label ?? t.activityKey,
      'Target (min)': t.targetMinutes,
      'Actual (min)': t.actualMinutes,
      Status: t.status,
      Notes: t.notes,
    };
  });
  const wsLogs = XLSX.utils.json_to_sheet(logRows);
  XLSX.utils.book_append_sheet(wb, wsLogs, 'Study Logs');

  XLSX.writeFile(
    wb,
    `Shorya_GetSetGo_Progress_${state.profile.academicSession}_${getTodayISO()}.xlsx`
  );
}

export function exportProgressToPDF(state: AppWorkspaceState): void {
  const doc = new jsPDF({ unit: 'pt', format: 'a4' });
  const activeSubjects = state.subjects.filter((s) => s.isActive);
  const activeCodes = new Set(activeSubjects.map((s) => s.code));
  const chapters = getIncludedChapters(state.chapters, activeCodes);

  const overallAvg =
    chapters.length > 0
      ? Math.round(
          chapters.reduce(
            (sum, c) => sum + calculateChapterScore(c.progress, state.profile.activityWeights),
            0
          ) / chapters.length
        )
      : 0;

  let y = 46;
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(18);
  doc.text('SHORYA – GET SET GO!', 40, y);

  y += 18;
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(10);
  doc.setTextColor(90, 98, 110);
  doc.text(
    `Plan Smart. Study Consistently. Score Better.  |  Generated: ${getTodayISO()}`,
    40,
    y
  );

  y += 22;
  doc.setTextColor(20, 23, 28);
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(11);
  doc.text(
    `Student: ${state.profile.name} (${state.profile.className} ${state.profile.board})  |  Session: ${state.profile.academicSession}  |  Exam Target: ${state.profile.primaryExamDate}`,
    40,
    y
  );

  y += 20;
  doc.setFont('helvetica', 'normal');
  doc.text(
    `Overall Preparation Score: ${overallAvg}%   |   Active Subjects: ${activeSubjects.length}   |   Active Chapters: ${chapters.length}`,
    40,
    y
  );

  // Subject Summary
  y += 26;
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(12);
  doc.text('1. Subject-Wise Preparation Summary', 40, y);
  y += 16;
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(10);

  if (activeSubjects.length === 0) {
    doc.text('• No active subjects selected yet.', 48, y);
    y += 15;
  } else {
    activeSubjects.forEach((sub) => {
      const subChs = chapters.filter((c) => c.subjectCode === sub.code);
      const avg =
        subChs.length > 0
          ? Math.round(
              subChs.reduce(
                (acc, c) => acc + calculateChapterScore(c.progress, state.profile.activityWeights),
                0
              ) / subChs.length
            )
          : 0;
      const ready = subChs.filter((c) => {
        const s = calculateChapterScore(c.progress, state.profile.activityWeights);
        return getChapterClassification(s, c.progress).label === 'Exam Ready';
      }).length;
      doc.text(
        `• ${sub.name} (${sub.code}): ${avg}% prepared  —  ${ready}/${subChs.length} chapters Exam Ready`,
        48,
        y
      );
      y += 15;
    });
  }

  // Activity-wise Summary
  y += 14;
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(12);
  doc.text('2. Activity-Wise Completion (Across Active Chapters)', 40, y);
  y += 16;
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(10);

  ACTIVITY_DEFINITIONS.forEach((def) => {
    const completed = chapters.filter(
      (c) => c.progress[def.key]?.status === ActivityStatus.COMPLETED
    ).length;
    const pct = chapters.length > 0 ? Math.round((completed / chapters.length) * 100) : 0;
    doc.text(`• ${def.label}: ${completed}/${chapters.length} chapters (${pct}%)`, 48, y);
    y += 14;
  });

  // Pending Revisions
  y += 14;
  if (y > 700) {
    doc.addPage();
    y = 46;
  }
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(12);
  doc.text('3. Pending & Overdue Revisions', 40, y);
  y += 16;
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(10);

  const pendingRevs = state.revisions.filter((r) => r.status === 'pending');
  if (pendingRevs.length === 0) {
    doc.text('• No pending revisions scheduled.', 48, y);
    y += 14;
  } else {
    pendingRevs.slice(0, 12).forEach((rev) => {
      const ch = state.chapters.find((c) => c.id === rev.chapterId);
      const overdue = rev.scheduledDate < getTodayISO() ? ' [OVERDUE]' : '';
      doc.text(
        `• ${rev.subjectCode} ${ch?.chapterCode ?? ''}: Revision ${rev.revisionNumber} — Due ${rev.scheduledDate}${overdue}`,
        48,
        y
      );
      y += 14;
    });
  }

  // Mock Tests & Study Hours
  y += 14;
  if (y > 680) {
    doc.addPage();
    y = 46;
  }
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(12);
  doc.text('4. Recent Mock Tests & Study Hours Summary', 40, y);
  y += 16;
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(10);

  const totalStudyMins = state.studyTargets.reduce((sum, t) => sum + t.actualMinutes, 0);
  doc.text(`• Total Logged Study Time: ${formatMinutes(totalStudyMins)}`, 48, y);
  y += 16;

  state.mockTests.slice(0, 8).forEach((mt) => {
    const pct = Math.round((mt.marksObtained / mt.maxMarks) * 100);
    doc.text(
      `• ${mt.testDate} | ${mt.subjectCode} | ${mt.testTitle}: ${mt.marksObtained}/${mt.maxMarks} (${pct}%)`,
      48,
      y
    );
    y += 14;
  });

  // Chapter-wise Page
  doc.addPage();
  y = 46;
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(12);
  doc.text('5. Chapter-Wise Preparation Scores', 40, y);
  y += 18;
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(9.5);

  if (chapters.length === 0) {
    doc.text('No chapters imported or created yet.', 40, y);
  } else {
    chapters.forEach((ch) => {
      if (y > 770) {
        doc.addPage();
        y = 46;
      }
      const sc = calculateChapterScore(ch.progress, state.profile.activityWeights);
      const cls = getChapterClassification(sc, ch.progress).label;
      doc.text(
        `${ch.chapterCode.padEnd(8, ' ')}  ${ch.chapterName.slice(0, 42).padEnd(44, ' ')}  Score: ${String(sc).padStart(3, ' ')}%  (${cls})`,
        40,
        y
      );
      y += 14;
    });
  }

  doc.save(`Shorya_GetSetGo_Report_${state.profile.academicSession}_${getTodayISO()}.pdf`);
}

// ============================================================================
// SUBJECTS IMPORT TEMPLATES & EXCEL/CSV PARSER
// ============================================================================

export function downloadCSVSubjectTemplate(): void {
  const csv = [
    'code,name,stream,textbookName,colorHex,isActive',
    'PHY,Physics,Science,NCERT Physics Part I & II (Class XI),#1D4ED8,true',
    'CHE,Chemistry,Science,NCERT Chemistry Part I & II (Class XI),#0F766E,true',
    'MAT,Mathematics,Science,NCERT Mathematics (Class XI),#B45309,true',
  ].join('\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'shorya_subjects_template_2026_27.csv';
  a.click();
  URL.revokeObjectURL(url);
}

export function downloadExcelSubjectTemplate(): void {
  const wb = XLSX.utils.book_new();
  const rows = [
    {
      code: 'PHY',
      name: 'Physics',
      stream: 'Science',
      textbookName: 'NCERT Physics Part I & II (Class XI)',
      colorHex: '#1D4ED8',
      isActive: 'true',
    },
    {
      code: 'CHE',
      name: 'Chemistry',
      stream: 'Science',
      textbookName: 'NCERT Chemistry Part I & II (Class XI)',
      colorHex: '#0F766E',
      isActive: 'true',
    },
  ];
  const ws = XLSX.utils.json_to_sheet(rows);
  XLSX.utils.book_append_sheet(wb, ws, 'Subjects');
  XLSX.writeFile(wb, 'shorya_subjects_template_2026_27.xlsx');
}

function normalizeStream(raw: string): SubjectStream {
  const val = raw.trim().toLowerCase();
  if (val === 'science') return SubjectStream.SCIENCE;
  if (val === 'commerce') return SubjectStream.COMMERCE;
  if (val === 'languages' || val === 'language') return SubjectStream.LANGUAGES;
  return SubjectStream.OTHER;
}

export function parseSubjectsFromSpreadsheet(
  data: ArrayBuffer | string,
  academicSession = '2026-27'
): StudentSubject[] {
  const wb =
    typeof data === 'string'
      ? XLSX.read(data, { type: 'string' })
      : XLSX.read(data, { type: 'array' });
  const firstSheet = wb.SheetNames[0];
  if (!firstSheet) return [];

  const rows = XLSX.utils.sheet_to_json<Record<string, unknown>>(wb.Sheets[firstSheet], {
    defval: '',
  });

  const parsed: StudentSubject[] = [];
  for (const row of rows) {
    const norm: Record<string, string> = {};
    Object.entries(row).forEach(([k, v]) => {
      norm[k.trim().toLowerCase()] = String(v ?? '').trim();
    });

    const code = (norm['code'] || norm['subjectcode'] || norm['subject_code'] || '')
      .toUpperCase()
      .replace(/[^A-Z0-9]/g, '');
    const name = norm['name'] || norm['subjectname'] || norm['subject_name'] || '';
    if (!code || !name) continue;

    const stream = normalizeStream(norm['stream'] || 'Other');
    const textbookName =
      norm['textbookname'] || norm['textbook'] || norm['defaulttextbook'] || `NCERT ${name} (Class XI)`;
    const colorHex = /^#[0-9A-Fa-f]{6}$/.test(norm['colorhex'] || norm['color'] || '')
      ? norm['colorhex'] || norm['color']
      : '#1D4ED8';
    const activeRaw = (norm['isactive'] || norm['active'] || 'true').toLowerCase();
    const isActive = activeRaw !== 'false' && activeRaw !== '0' && activeRaw !== 'no';

    parsed.push({
      id: SUBJECT_ID_BY_CODE[code] ?? generateUUID(),
      code,
      name,
      stream,
      textbookName,
      colorHex,
      isActive,
      isSystem: Boolean(SUBJECT_ID_BY_CODE[code]),
      academicSession,
    });
  }
  return parsed;
}

// ============================================================================
// CHAPTERS IMPORT TEMPLATES & EXCEL/CSV PARSER (AUTO-CREATES 9 ACTIVITIES)
// ============================================================================

export function downloadCSVChapterTemplate(): void {
  const csv = [
    'subjectCode,chapterNumber,chapterCode,classification,chapterName,textbookName,topics,syllabusStatus,academicSession',
    'PHY,1,PHY-01,Theory,Chapter Title Here,NCERT Physics Part I (Class XI),Topic 1;Topic 2,included,2026-27',
    'PHY,15,PHY-EXP-A01,Practical,Experiment Title Here,NCERT Laboratory Manual of Physics (Class XI),Aim;Apparatus;Observations,included,2026-27',
    'MAT,15,MAT-IA-PT,Internal Assessment,Periodic Tests Tracker,CBSE Code 041 IA Guidelines,Test 1;Test 2;Test 3,included,2026-27',
  ].join('\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'shorya_chapters_template_2026_27.csv';
  a.click();
  URL.revokeObjectURL(url);
}

export function downloadExcelChapterTemplate(): void {
  const wb = XLSX.utils.book_new();
  const rows = [
    {
      subjectCode: 'PHY',
      chapterNumber: 1,
      chapterCode: 'PHY-01',
      classification: 'Theory',
      chapterName: 'Enter Verified Chapter Name',
      textbookName: 'NCERT Physics Part I (Class XI)',
      topics: 'Topic 1; Topic 2',
      syllabusStatus: 'included',
      academicSession: '2026-27',
    },
    {
      subjectCode: 'PHY',
      chapterNumber: 15,
      chapterCode: 'PHY-EXP-A01',
      classification: 'Practical',
      chapterName: 'Enter Verified Experiment / Activity Name',
      textbookName: 'NCERT Laboratory Manual of Physics (Class XI)',
      topics: 'Aim; Observations; Result',
      syllabusStatus: 'included',
      academicSession: '2026-27',
    },
  ];
  const ws = XLSX.utils.json_to_sheet(rows);
  XLSX.utils.book_append_sheet(wb, ws, 'Chapters');
  XLSX.writeFile(wb, 'shorya_chapters_template_2026_27.xlsx');
}

export function parseChaptersFromSpreadsheet(
  data: ArrayBuffer | string,
  existingSubjects: StudentSubject[] = [],
  defaultSession = '2026-27'
): Chapter[] {
  const wb =
    typeof data === 'string'
      ? XLSX.read(data, { type: 'string' })
      : XLSX.read(data, { type: 'array' });
  const preferredSheet =
    wb.SheetNames.find((n) => n === 'Chapters_Import_Ready') ??
    wb.SheetNames.find((n) => n === 'Chapters') ??
    wb.SheetNames[0];
  if (!preferredSheet) return [];

  const rows = XLSX.utils.sheet_to_json<Record<string, unknown>>(wb.Sheets[preferredSheet], {
    defval: '',
  });
  const today = getTodayISO();
  const subjectByCode = new Map(existingSubjects.map((s) => [s.code.toUpperCase(), s]));

  const imported: Chapter[] = [];
  rows.forEach((row, index) => {
    const norm: Record<string, string> = {};
    Object.entries(row).forEach(([k, v]) => {
      norm[k.trim().toLowerCase()] = String(v ?? '').trim();
    });

    const subjectCode = (norm['subjectcode'] || norm['subject_code'] || norm['subject'] || '').toUpperCase();
    const chapterName = norm['chaptername'] || norm['chapter_name'] || norm['name'] || '';
    if (!subjectCode || !chapterName) return;

    const chapterNumber =
      parseInt(norm['chapternumber'] || norm['chapter_number'] || String(index + 1), 10) ||
      index + 1;
    const chapterCode = (
      norm['chaptercode'] ||
      norm['chapter_code'] ||
      `${subjectCode}-${String(chapterNumber).padStart(2, '0')}`
    ).toUpperCase();

    const matchedSub = subjectByCode.get(subjectCode);
    const subjectId = matchedSub?.id ?? SUBJECT_ID_BY_CODE[subjectCode] ?? generateUUID();
    const textbookName =
      norm['textbookname'] ||
      norm['textbook_name'] ||
      matchedSub?.textbookName ||
      `NCERT ${subjectCode} (Class XI)`;

    const verifiedEntry = getSyllabusEntryByCode(chapterCode);
    const explicitClassification = normalizeSyllabusClassification(
      norm['classification'] || norm['category'] || norm['componentclassification'] || ''
    );
    const classification =
      explicitClassification ??
      resolveChapterClassification({
        chapterCode,
        chapterName,
      });

    const explicitItemRole = normalizeSyllabusItemRole(
      norm['itemrole'] || norm['item_role'] || norm['trackingrole'] || norm['tracking_role'] || ''
    );
    const itemRole =
      explicitItemRole ??
      resolveChapterItemRole({
        chapterCode,
        classification,
        chapterName,
      });

    const unitOrSection =
      norm['unitorsection'] || norm['unit_or_section'] || verifiedEntry?.unitOrSection || undefined;
    const marksNote =
      norm['marksnote'] || norm['marks_note'] || norm['weightage'] || verifiedEntry?.marksNote || undefined;

    const topicsRaw = norm['topics'] || '';
    const statusRaw = (norm['syllabusstatus'] || norm['syllabus_status'] || 'included').toLowerCase();
    const syllabusStatus =
      statusRaw === 'excluded'
        ? SyllabusStatus.EXCLUDED
        : statusRaw === 'optional'
        ? SyllabusStatus.OPTIONAL
        : SyllabusStatus.INCLUDED;
    const academicSession = norm['academicsession'] || norm['academic_session'] || defaultSession;

    const topicNames = topicsRaw
      .split(';')
      .map((t) => t.trim())
      .filter(Boolean);

    const chapterId = generateUUID();

    imported.push({
      id: chapterId,
      subjectId,
      subjectCode,
      chapterCode,
      chapterNumber,
      chapterName,
      textbookName,
      classification,
      itemRole,
      unitOrSection,
      marksNote,
      topics: topicNames.map((tn) => ({
        id: generateUUID(),
        topicName: tn,
        subtopics: [],
      })),
      syllabusStatus,
      academicSession,
      isSampleRecord: false,
      isVerified: true,
      // Automatically creates 9 separate ActivityRecords linked to chapterId
      progress: createEmptyProgressMap(chapterId, today),
    });
  });

  return imported;
}

export function parseChaptersFromCSV(
  csvText: string,
  existingSubjects: StudentSubject[] = [],
  defaultSession = '2026-27'
): Chapter[] {
  return parseChaptersFromSpreadsheet(csvText, existingSubjects, defaultSession);
}

// ============================================================================
// VERIFIED 2026-27 CBSE CLASS XI PROPOSED SYLLABUS EXCEL WORKBOOK
// ============================================================================

export function buildProposedSyllabusWorkbook(): XLSX.WorkBook {
  const wb = XLSX.utils.book_new();

  // 1. Overview & Official Sources (with Marks Reconciliation — Zero Double-Counting)
  const overviewRows = VERIFIED_SYLLABUS_2026_27.map((bundle) => {
    const countByClass = (cls: string) =>
      bundle.entries.filter((e) => e.classification === cls).length;
    const countByRole = (role: string) =>
      bundle.entries.filter((e) => e.itemRole === role).length;
    const formalNonTheoryMarksSum = bundle.entries
      .filter(
        (e) =>
          e.classification !== 'Theory' &&
          e.itemRole === 'Formal CBSE Assessment Component' &&
          typeof e.allocatedMarks === 'number'
      )
      .reduce((sum, e) => sum + (e.allocatedMarks ?? 0), 0);
    const prepMarksSum = bundle.entries
      .filter((e) => e.itemRole === 'Preparation Item (Lab / Practice)')
      .reduce((sum, e) => sum + (e.allocatedMarks ?? 0), 0);

    return {
      'Subject Code': bundle.subjectCode,
      'CBSE Code': bundle.cbseSubjectCode,
      'Subject Name': bundle.subjectName,
      Class: 'XI',
      Board: 'CBSE',
      Session: bundle.academicSession,
      'Theory Marks (Official)': bundle.theoryMarks,
      'Practical / Project / IA Marks (Official)': bundle.nonTheoryMarks,
      'Formal Non-Theory Sum Check': formalNonTheoryMarksSum,
      'Prep Item Standalone Marks (Must Be 0)': prepMarksSum,
      'Total Subject Marks': bundle.totalMarks,
      'Marks Structure': bundle.marksBreakdown,
      'Theory Items': countByClass('Theory'),
      'Practical Prep Items (0 Marks)': countByRole('Preparation Item (Lab / Practice)'),
      'Formal Practical Assessments': bundle.entries.filter(
        (e) =>
          e.classification === 'Practical' &&
          e.itemRole === 'Formal CBSE Assessment Component'
      ).length,
      'Formal Project Assessments': countByClass('Project'),
      'Formal Internal Assessments': countByClass('Internal Assessment'),
      'Total Trackable Items': bundle.entries.length,
      '9-Activity Records on Import': bundle.entries.length * 9,
      'Excluded Items Listed': bundle.excludedEntries.length,
      'Prescribed Textbooks': bundle.prescribedTextbooks.join(' | '),
      'Official CBSE Reference': bundle.officialCbseReference,
      'Official NCERT Reference': bundle.officialNcertReference,
    };
  });

  // Append grand total reconciliation row on Overview_And_Sources
  const grandTotalOverview = {
    'Subject Code': 'TOTAL',
    'CBSE Code': 'ALL 5',
    'Subject Name': 'All 5 Confirmed Subjects',
    Class: 'XI',
    Board: 'CBSE',
    Session: '2026-27',
    'Theory Marks (Official)': VERIFIED_SYLLABUS_2026_27.reduce((s, b) => s + b.theoryMarks, 0),
    'Practical / Project / IA Marks (Official)': VERIFIED_SYLLABUS_2026_27.reduce(
      (s, b) => s + b.nonTheoryMarks,
      0
    ),
    'Formal Non-Theory Sum Check': VERIFIED_SYLLABUS_2026_27.flatMap((b) => b.entries)
      .filter(
        (e) =>
          e.classification !== 'Theory' &&
          e.itemRole === 'Formal CBSE Assessment Component' &&
          typeof e.allocatedMarks === 'number'
      )
      .reduce((s, e) => s + (e.allocatedMarks ?? 0), 0),
    'Prep Item Standalone Marks (Must Be 0)': 0,
    'Total Subject Marks': VERIFIED_SYLLABUS_2026_27.reduce((s, b) => s + b.totalMarks, 0),
    'Marks Structure': '5 Subjects × 100 Marks = 500 Marks (Zero Double-Counting)',
    'Theory Items': VERIFIED_SYLLABUS_2026_27.flatMap((b) => b.entries).filter(
      (e) => e.classification === 'Theory'
    ).length,
    'Practical Prep Items (0 Marks)': VERIFIED_SYLLABUS_2026_27.flatMap((b) => b.entries).filter(
      (e) => e.itemRole === 'Preparation Item (Lab / Practice)'
    ).length,
    'Formal Practical Assessments': VERIFIED_SYLLABUS_2026_27.flatMap((b) => b.entries).filter(
      (e) =>
        e.classification === 'Practical' && e.itemRole === 'Formal CBSE Assessment Component'
    ).length,
    'Formal Project Assessments': VERIFIED_SYLLABUS_2026_27.flatMap((b) => b.entries).filter(
      (e) => e.classification === 'Project'
    ).length,
    'Formal Internal Assessments': VERIFIED_SYLLABUS_2026_27.flatMap((b) => b.entries).filter(
      (e) => e.classification === 'Internal Assessment'
    ).length,
    'Total Trackable Items': VERIFIED_SYLLABUS_2026_27.reduce(
      (s, b) => s + b.entries.length,
      0
    ),
    '9-Activity Records on Import':
      VERIFIED_SYLLABUS_2026_27.reduce((s, b) => s + b.entries.length, 0) * 9,
    'Excluded Items Listed': VERIFIED_SYLLABUS_2026_27.reduce(
      (s, b) => s + b.excludedEntries.length,
      0
    ),
    'Prescribed Textbooks': 'NCERT Rationalised Textbooks + Lab Manuals + CBSE Official Guidelines',
    'Official CBSE Reference': 'https://cbseacademic.nic.in/curriculum.html',
    'Official NCERT Reference': 'https://ncert.nic.in/rationalised-content.php',
  };
  XLSX.utils.book_append_sheet(
    wb,
    XLSX.utils.json_to_sheet([...overviewRows, grandTotalOverview]),
    'Overview_And_Sources'
  );

  // 2. Classification & Tracking Role Summary Sheet
  const classificationSummaryRows = SYLLABUS_CLASSIFICATIONS.map((cls) => {
    const row: Record<string, string | number> = {
      'Breakdown Group': `Classification: ${cls}`,
    };
    let total = 0;
    VERIFIED_SYLLABUS_2026_27.forEach((b) => {
      const cnt = b.entries.filter((e) => e.classification === cls).length;
      row[`${b.subjectName} (${b.cbseSubjectCode})`] = cnt;
      total += cnt;
    });
    row['Total Trackable Items'] = total;
    row['9-Activity Records'] = total * 9;
    return row;
  });

  const roleBreakdownRows = [
    {
      label: 'Tracking Role: Theory Syllabus',
      pred: (e: { itemRole: string }) => e.itemRole === 'Theory Syllabus',
    },
    {
      label: 'Tracking Role: Preparation Item (Lab / Practice — 0 Direct Marks)',
      pred: (e: { itemRole: string }) => e.itemRole === 'Preparation Item (Lab / Practice)',
    },
    {
      label: 'Tracking Role: Formal CBSE Assessment Component (Non-Theory Marks)',
      pred: (e: { itemRole: string }) => e.itemRole === 'Formal CBSE Assessment Component',
    },
  ].map((item) => {
    const row: Record<string, string | number> = {
      'Breakdown Group': item.label,
    };
    let total = 0;
    VERIFIED_SYLLABUS_2026_27.forEach((b) => {
      const cnt = b.entries.filter(item.pred).length;
      row[`${b.subjectName} (${b.cbseSubjectCode})`] = cnt;
      total += cnt;
    });
    row['Total Trackable Items'] = total;
    row['9-Activity Records'] = total * 9;
    return row;
  });

  const grandClassificationRow: Record<string, string | number> = {
    'Breakdown Group': 'GRAND TOTAL (All Included Trackable Items)',
  };
  let grandTotalItems = 0;
  VERIFIED_SYLLABUS_2026_27.forEach((b) => {
    grandClassificationRow[`${b.subjectName} (${b.cbseSubjectCode})`] = b.entries.length;
    grandTotalItems += b.entries.length;
  });
  grandClassificationRow['Total Trackable Items'] = grandTotalItems;
  grandClassificationRow['9-Activity Records'] = grandTotalItems * 9;

  XLSX.utils.book_append_sheet(
    wb,
    XLSX.utils.json_to_sheet([
      ...classificationSummaryRows,
      ...roleBreakdownRows,
      grandClassificationRow,
    ]),
    'Classification_Summary'
  );

  // 3–7. Subject-wise sheets
  const sheetNameByCode: Record<string, string> = {
    PHY: 'Physics_042',
    CHE: 'Chemistry_043',
    MAT: 'Mathematics_041',
    CS: 'Computer_Science_083',
    ENG: 'English_Core_301',
  };

  VERIFIED_SYLLABUS_2026_27.forEach((bundle) => {
    const activeRows = bundle.entries.map((entry) => ({
      Status: 'INCLUDED',
      Classification: entry.classification,
      'Tracking Role': entry.itemRole,
      'Component Type': entry.componentType,
      'Item No.': entry.chapterNumber,
      'Official Label': entry.officialLabel,
      'Chapter / Item Code': entry.chapterCode,
      'Unit / Section': entry.unitOrSection,
      'Chapter / Component Title': entry.chapterName,
      'NCERT / Prescribed Reference': entry.textbookName,
      'Direct Marks (No Double-Count)':
        entry.allocatedMarks === null ? 'Unit / Section Grouped' : entry.allocatedMarks,
      'CBSE Marks Weightage': entry.marksNote,
      'Included Topics': entry.topics.join('; '),
      'Syllabus Notes': entry.syllabusNote ?? '',
    }));

    const excludedRows = bundle.excludedEntries.map((ex, idx) => ({
      Status: 'EXCLUDED',
      Classification: 'Excluded',
      'Tracking Role': 'Excluded from CBSE Exam Syllabus',
      'Component Type': ex.exclusionCategory,
      'Item No.': `EX-${idx + 1}`,
      'Official Label': ex.exclusionCategory,
      'Chapter / Item Code': `${ex.subjectCode}-EX-${idx + 1}`,
      'Unit / Section': ex.ncertReference,
      'Chapter / Component Title': ex.excludedTitle,
      'NCERT / Prescribed Reference': ex.ncertReference,
      'Direct Marks (No Double-Count)': 0,
      'CBSE Marks Weightage': '0 Marks (Excluded from Exam)',
      'Included Topics': ex.details,
      'Syllabus Notes': bundle.officialCbseReference,
    }));

    const ws = XLSX.utils.json_to_sheet([...activeRows, ...excludedRows]);
    XLSX.utils.book_append_sheet(wb, ws, sheetNameByCode[bundle.subjectCode] ?? bundle.subjectCode);
  });

  // 8. Consolidated Excluded Syllabus Sheet
  const allExcluded = VERIFIED_SYLLABUS_2026_27.flatMap((b) =>
    b.excludedEntries.map((ex) => ({
      'Subject Code': ex.subjectCode,
      'CBSE Code': ex.cbseSubjectCode,
      Subject: ex.subjectName,
      'NCERT Reference': ex.ncertReference,
      'Excluded Chapter / Topic': ex.excludedTitle,
      Category: ex.exclusionCategory,
      Details: ex.details,
    }))
  );
  XLSX.utils.book_append_sheet(wb, XLSX.utils.json_to_sheet(allExcluded), 'Excluded_Syllabus');

  // 9. Import-Ready Sheet (compatible with parseChaptersFromSpreadsheet)
  const importReadyRows = VERIFIED_SYLLABUS_2026_27.flatMap((bundle) =>
    bundle.entries.map((entry) => ({
      subjectCode: entry.subjectCode,
      chapterNumber: entry.chapterNumber,
      chapterCode: entry.chapterCode,
      classification: entry.classification,
      itemRole: entry.itemRole,
      chapterName: entry.chapterName,
      textbookName: entry.textbookName,
      topics: entry.topics.join('; '),
      syllabusStatus: 'included',
      academicSession: bundle.academicSession,
      componentType: entry.componentType,
      unitOrSection: entry.unitOrSection,
      allocatedMarks: entry.allocatedMarks === null ? 'Unit-Grouped' : entry.allocatedMarks,
      marksNote: entry.marksNote,
    }))
  );
  XLSX.utils.book_append_sheet(
    wb,
    XLSX.utils.json_to_sheet(importReadyRows),
    'Chapters_Import_Ready'
  );

  return wb;
}

export function downloadProposedSyllabusExcel(): void {
  const wb = buildProposedSyllabusWorkbook();
  XLSX.writeFile(wb, 'Shorya_CBSE_Class11_2026_27_Proposed_Syllabus.xlsx');
}

export function buildVerifiedChaptersForImport(
  existingSubjects: StudentSubject[],
  academicSession = '2026-27'
): Chapter[] {
  const today = getTodayISO();
  const subjectByCode = new Map(existingSubjects.map((s) => [s.code.toUpperCase(), s]));

  return VERIFIED_SYLLABUS_2026_27.flatMap((bundle) =>
    bundle.entries.map((entry) => {
      const matchedSub = subjectByCode.get(entry.subjectCode);
      const subjectId = matchedSub?.id ?? SUBJECT_ID_BY_CODE[entry.subjectCode] ?? generateUUID();
      const chapterId = generateUUID();

      return {
        id: chapterId,
        subjectId,
        subjectCode: entry.subjectCode,
        chapterCode: entry.chapterCode,
        chapterNumber: entry.chapterNumber,
        chapterName: entry.chapterName,
        textbookName: entry.textbookName,
        classification: entry.classification,
        itemRole: entry.itemRole,
        unitOrSection: entry.unitOrSection,
        marksNote: entry.marksNote,
        topics: entry.topics.map((topicName) => ({
          id: generateUUID(),
          topicName,
          subtopics: [],
        })),
        syllabusStatus: SyllabusStatus.INCLUDED,
        academicSession,
        isSampleRecord: false,
        isVerified: true,
        sourceType: 'official_cbse',
        progress: createEmptyProgressMap(chapterId, today),
      };
    })
  );
}


