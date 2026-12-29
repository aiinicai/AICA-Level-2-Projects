import type {
  Attendance,
  AttendanceStatus,
  Engagement,
  Outcome,
  ReviewStatus,
  Staff,
  StaffRole,
  TimeEntry,
} from '../types';
import {
  ALL_OUTCOMES,
  ALL_REVIEW_STATUSES,
  parseLetterClauses,
} from './format';

/**
 * RFC-4180 compliant CSV parser supporting quoted commas, escaped quotes,
 * CRLF/LF newlines, and UTF-8 BOM stripping.
 */
export function parseCSV(text: string): {
  headers: string[];
  rows: Record<string, string>[];
} {
  const cleaned = text.replace(/^\uFEFF/, '');
  const records: string[][] = [];
  let currentRow: string[] = [];
  let currentField = '';
  let inQuotes = false;

  for (let i = 0; i < cleaned.length; i++) {
    const ch = cleaned[i];
    const next = cleaned[i + 1];

    if (inQuotes) {
      if (ch === '"' && next === '"') {
        currentField += '"';
        i++;
      } else if (ch === '"') {
        inQuotes = false;
      } else {
        currentField += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ',') {
      currentRow.push(currentField.trim());
      currentField = '';
    } else if (ch === '\r' && next === '\n') {
      currentRow.push(currentField.trim());
      if (currentRow.some((cell) => cell !== '')) records.push(currentRow);
      currentRow = [];
      currentField = '';
      i++;
    } else if (ch === '\n' || ch === '\r') {
      currentRow.push(currentField.trim());
      if (currentRow.some((cell) => cell !== '')) records.push(currentRow);
      currentRow = [];
      currentField = '';
    } else {
      currentField += ch;
    }
  }

  if (currentField !== '' || currentRow.length > 0) {
    currentRow.push(currentField.trim());
    if (currentRow.some((cell) => cell !== '')) records.push(currentRow);
  }

  if (records.length === 0) return { headers: [], rows: [] };

  const headers = records[0].map((h) => h.trim().toLowerCase());
  const rows: Record<string, string>[] = [];

  for (let r = 1; r < records.length; r++) {
    const rowArr = records[r];
    const obj: Record<string, string> = {};
    headers.forEach((header, idx) => {
      obj[header] = (rowArr[idx] ?? '').trim();
    });
    rows.push(obj);
  }

  return { headers, rows };
}

function escapeCSVCell(value: string | number | undefined): string {
  const str = String(value ?? '');
  if (/[",\r\n]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

export function toCSV(
  headers: string[],
  rows: Array<Array<string | number | undefined>>
): string {
  const lines = [headers.map(escapeCSVCell).join(',')];
  for (const row of rows) {
    lines.push(row.map(escapeCSVCell).join(','));
  }
  return lines.join('\r\n');
}

export function downloadTextFile(
  filename: string,
  content: string,
  mimeType = 'text/csv;charset=utf-8'
): void {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.style.display = 'none';
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const VALID_ROLES: StaffRole[] = [
  'Partner',
  'Manager',
  'Senior Associate',
  'Article Assistant',
];

const VALID_ATTENDANCE_STATUSES: AttendanceStatus[] = [
  'Present',
  'Client Site',
  'Remote',
  'Half Day',
  'Leave',
  'Weekly Off',
];

export function parseStaffCSV(text: string): {
  staff: Staff[];
  errors: string[];
} {
  const { headers, rows } = parseCSV(text);
  const errors: string[] = [];
  const required = ['employee_id', 'name', 'role', 'rate_inr_per_hour'];
  const missing = required.filter((col) => !headers.includes(col));
  if (missing.length > 0) {
    return {
      staff: [],
      errors: [`Missing required columns: ${missing.join(', ')}`],
    };
  }

  const staff: Staff[] = [];
  rows.forEach((row, idx) => {
    const rate = Number(row.rate_inr_per_hour.replace(/[,₹\s]/g, ''));
    if (!row.employee_id || !row.name || Number.isNaN(rate) || rate <= 0) {
      errors.push(`Row ${idx + 2}: Invalid employee_id, name, or hourly rate.`);
      return;
    }
    const matchedRole =
      VALID_ROLES.find((r) => r.toLowerCase() === row.role.toLowerCase()) ??
      'Senior Associate';
    staff.push({
      employee_id: row.employee_id,
      name: row.name,
      role: matchedRole,
      rate_inr_per_hour: rate,
    });
  });

  return { staff, errors };
}

export function parseEngagementsCSV(text: string): {
  engagements: Engagement[];
  errors: string[];
} {
  const { headers, rows } = parseCSV(text);
  const errors: string[] = [];
  const required = [
    'engagement_id',
    'client_name',
    'agreed_fee_inr',
    'budget_hours',
  ];
  const missing = required.filter((col) => !headers.includes(col));
  if (missing.length > 0) {
    return {
      engagements: [],
      errors: [`Missing required columns: ${missing.join(', ')}`],
    };
  }

  const engagements: Engagement[] = [];
  rows.forEach((row, idx) => {
    const fee = Number(row.agreed_fee_inr.replace(/[,₹\s]/g, ''));
    const budget = Number(row.budget_hours);
    const prior = Number(row.hours_before_this_week || '0');
    if (
      !row.engagement_id ||
      !row.client_name ||
      Number.isNaN(fee) ||
      Number.isNaN(budget)
    ) {
      errors.push(`Row ${idx + 2}: Invalid engagement ID, client, fee, or budget.`);
      return;
    }
    engagements.push({
      engagement_id: row.engagement_id,
      client_name: row.client_name,
      engagement_type: row.engagement_type || 'Statutory Audit',
      financial_year: row.financial_year || 'FY 2025-26',
      partner_id: row.partner_id || 'EMP-01',
      manager_id: row.manager_id || 'EMP-03',
      agreed_fee_inr: fee,
      budget_hours: budget,
      hours_before_this_week: Number.isNaN(prior) ? 0 : prior,
      letter_date: row.letter_date || '01 Apr 2025',
      city: row.city || 'Mumbai',
      cin: row.cin || 'U00000MH2020PTC000000',
      letter_text: (row.letter_text || '').replace(/\\n/g, '\n'),
    });
  });

  return { engagements, errors };
}

export function parseAttendanceCSV(text: string): {
  attendance: Attendance[];
  errors: string[];
} {
  const { headers, rows } = parseCSV(text);
  const errors: string[] = [];
  const required = ['date', 'employee_id', 'status', 'hours_present'];
  const missing = required.filter((col) => !headers.includes(col));
  if (missing.length > 0) {
    return {
      attendance: [],
      errors: [`Missing required columns: ${missing.join(', ')}`],
    };
  }

  const attendance: Attendance[] = [];
  rows.forEach((row, idx) => {
    const hrs = Number(row.hours_present);
    if (!row.date || !row.employee_id || Number.isNaN(hrs)) {
      errors.push(`Row ${idx + 2}: Invalid date, employee_id, or hours_present.`);
      return;
    }
    const status =
      VALID_ATTENDANCE_STATUSES.find(
        (s) => s.toLowerCase() === row.status.toLowerCase()
      ) ?? 'Present';
    attendance.push({
      date: row.date,
      employee_id: row.employee_id,
      status,
      hours_present: hrs,
    });
  });

  return { attendance, errors };
}

export interface RawTimesheetRow {
  entry_id: string;
  date: string;
  employee_id: string;
  engagement_id: string;
  description: string;
  hours: number;
  outcome?: string;
  clause?: string;
  quote?: string;
  reason?: string;
  review_status?: string;
  reviewer_note?: string;
}

export function parseTimesheetsCSV(text: string): {
  rows: RawTimesheetRow[];
  errors: string[];
} {
  const { headers, rows } = parseCSV(text);
  const errors: string[] = [];
  const required = ['date', 'employee_id', 'engagement_id', 'description', 'hours'];
  const missing = required.filter((col) => !headers.includes(col));
  if (missing.length > 0) {
    return {
      rows: [],
      errors: [`Missing required columns: ${missing.join(', ')}`],
    };
  }

  const parsed: RawTimesheetRow[] = [];
  rows.forEach((row, idx) => {
    const hrs = Number(row.hours);
    if (
      !row.date ||
      !row.employee_id ||
      !row.engagement_id ||
      !row.description ||
      Number.isNaN(hrs) ||
      hrs <= 0
    ) {
      errors.push(`Row ${idx + 2}: Missing required timesheet fields or invalid hours.`);
      return;
    }
    parsed.push({
      entry_id: row.entry_id || `UP-${Date.now().toString().slice(-4)}-${idx + 1}`,
      date: row.date,
      employee_id: row.employee_id,
      engagement_id: row.engagement_id,
      description: row.description,
      hours: hrs,
      outcome: row.outcome || undefined,
      clause: row.clause || undefined,
      quote: row.quote || undefined,
      reason: row.reason || undefined,
      review_status: row.review_status || undefined,
      reviewer_note: row.reviewer_note || undefined,
    });
  });

  return { rows: parsed, errors };
}

function firstClauseQuote(body: string, fallback: string): string {
  const clean = body.trim();
  if (!clean) return fallback;
  const firstSentence = clean.split(/(?<=\.)\s+/)[0] ?? clean;
  if (firstSentence.length <= 240) return firstSentence;
  return firstSentence.slice(0, 235).replace(/\s+\S*$/, '');
}

function pickVerbatimSnippet(
  clauses: Array<{ clauseNo: string; heading: string; body: string }>,
  preferredPrefix: string,
  keywordHints: string[],
  fallbackText: string
): { clause: string; quote: string } {
  const preferred =
    clauses.find((c) => c.clauseNo.startsWith(preferredPrefix)) ??
    clauses.find((c) =>
      keywordHints.some(
        (k) =>
          c.heading.toLowerCase().includes(k) ||
          c.body.toLowerCase().includes(k)
      )
    ) ??
    clauses[0];

  if (!preferred) {
    return {
      clause: preferredPrefix === '5' ? '5.1' : `${preferredPrefix}.1`,
      quote: fallbackText,
    };
  }

  // Try picking the sentence containing the highest keyword hit
  const sentences = preferred.body
    .split(/(?<=\.)\s+/)
    .map((s) => s.trim())
    .filter(Boolean);

  let best = sentences[0] ?? preferred.body;
  let bestScore = -1;
  for (const s of sentences) {
    const low = s.toLowerCase();
    const score = keywordHints.reduce(
      (acc, k) => acc + (low.includes(k) ? 1 : 0),
      0
    );
    if (score > bestScore) {
      bestScore = score;
      best = s;
    }
  }

  return {
    clause: preferred.clauseNo || `${preferredPrefix}.1`,
    quote: firstClauseQuote(best, fallbackText),
  };
}

/**
 * Deterministic rule-based scope classifier for Paridhi.
 * Scans a raw timesheet description against the signed engagement letter clauses
 * and returns a classified Outcome, Clause reference, verbatim Quote, and Reason.
 */
export function classifyTimesheetRow(
  raw: RawTimesheetRow,
  engagement: Engagement | undefined,
  batchId: string
): TimeEntry {
  const validOutcome = ALL_OUTCOMES.find(
    (o) => raw.outcome && o.toLowerCase() === raw.outcome.toLowerCase()
  );
  const validStatus =
    ALL_REVIEW_STATUSES.find(
      (s) =>
        raw.review_status && s.toLowerCase() === raw.review_status.toLowerCase()
    ) ?? 'Pending';

  // If the uploaded CSV already supplies complete classification fields, keep them
  if (validOutcome && raw.clause && raw.quote) {
    return {
      entry_id: raw.entry_id,
      date: raw.date,
      employee_id: raw.employee_id,
      engagement_id: raw.engagement_id,
      description: raw.description,
      hours: raw.hours,
      outcome: validOutcome,
      clause: raw.clause,
      quote: raw.quote,
      reason: raw.reason || 'Imported from pre-classified CSV sheet.',
      review_status: validStatus,
      reviewer_note: raw.reviewer_note || '',
      batch_id: batchId,
    };
  }

  const desc = raw.description.toLowerCase();
  const clauses = engagement?.letter_text
    ? parseLetterClauses(engagement.letter_text)
    : [];

  let outcome: Outcome = 'In scope';
  let clause = '1.1';
  let quote = engagement?.letter_text
    ? firstClauseQuote(clauses[0]?.body ?? engagement.letter_text, raw.description)
    : 'No engagement letter uploaded yet — attach the signed letter to verify verbatim clause text.';
  let reason =
    'Standard statutory audit procedure aligned with base engagement scope.';

  const notPermittedRules = [
    'journal entr',
    'bookkeeping',
    'payroll accrual',
    'draft financial',
    'raw site voucher',
    'raw voucher',
    'actuarial',
    'control matrix',
    'approval workflow',
    'derivative strategy',
    'internal audit',
    'recruitment',
    'treasury accounting',
    'design and implementation',
    'prepare client',
    'maintaining fixed asset',
    'updating fixed asset',
  ];

  const permittedAddonRules = [
    'certificate',
    'certif',
    'stock audit',
    'rodtep',
    'epcg',
    '3ceb',
    'transfer pricing',
    'gstr-9',
    '9c',
    'esop',
    'covenant',
    'draw-down',
    'net-worth',
    'net worth',
    'drawback',
    'fema',
    'fla',
    '15cb',
    'tender',
    'lender',
    'agreed-upon',
    'agreed upon',
    'addendum',
    'export incentive',
  ];

  const unclearRules = [
    'preliminary',
    'scoping',
    'unclear',
    'term sheet',
    'component auditor',
    'old fy',
    'prior-year',
    'board altered',
    'minor formatting',
    'initial review',
    'exploratory',
    'check applicability',
  ];

  const assumptionBrokenRules = [
    'third',
    'fourth',
    'v3',
    'v4',
    'revision',
    'mismatch',
    'unreconciled',
    'missing',
    'non-respond',
    'alternative procedure',
    'additional depot',
    'satellite depot',
    'newly leased',
    'new unit',
    'franchise',
    'modified lease',
    'escalation',
    'migration',
    'patch',
    'edit log',
    'audit trail',
    'discount rate',
    'forward contract',
    'hedge',
    'rebuilding',
    're-mapping',
    're-testing',
    'delay',
    'late pbc',
    'customs hold',
    'batch recall',
  ];

  const hit = (list: string[]) => list.find((kw) => desc.includes(kw));

  const npHit = hit(notPermittedRules);
  const paHit = hit(permittedAddonRules);
  const unHit = hit(unclearRules);
  const abHit = hit(assumptionBrokenRules);

  if (npHit) {
    outcome = 'Not permitted';
    const picked = pickVerbatimSnippet(
      clauses,
      '5',
      ['prohibited', 'sec 144', 'section 144', 'cannot', 'barred', npHit],
      'Prohibited non-audit service under Section 144 of the Companies Act, 2013.'
    );
    clause = picked.clause;
    quote = picked.quote;
    reason = `Flagged "${npHit}" — conflicts with Section 144 independence prohibitions in clause ${clause}. Stop work and escalate to engagement partner.`;
  } else if (paHit) {
    outcome = 'Out of scope, permitted';
    const picked = pickVerbatimSnippet(
      clauses,
      '4',
      ['permitted', 'separate', 'billed', paHit],
      'Permitted additional service billed under a separate engagement addendum.'
    );
    clause = picked.clause;
    quote = picked.quote;
    reason = `Flagged "${paHit}" — permitted outside the base statutory fee under clause ${clause}. Issue a separate billing addendum.`;
  } else if (unHit) {
    outcome = 'Unclear';
    const picked = pickVerbatimSnippet(
      clauses,
      '2',
      ['exclude', 'outside', 'revised', 'prior', 'amended', unHit],
      'Requires partner interpretation against engagement letter boundaries.'
    );
    clause = picked.clause;
    quote = picked.quote;
    reason = `Flagged "${unHit}" — boundary is ambiguous against clause ${clause}. Partner review recommended before billing or absorbing.`;
  } else if (abHit) {
    outcome = 'Assumption broken';
    const hasLocationHint =
      desc.includes('depot') ||
      desc.includes('warehouse') ||
      desc.includes('plant') ||
      desc.includes('unit') ||
      desc.includes('franchise');
    const picked = pickVerbatimSnippet(
      clauses,
      hasLocationHint ? '2.2' : '2.1',
      ['assume', 'reconcil', 'revision', 'delay', 'additional', 'depot', 'edit log', 'unit', abHit],
      'Client readiness or fieldwork assumption failed — eligible for fee recovery.'
    );
    clause = picked.clause;
    quote = picked.quote;
    reason = `Flagged "${abHit}" — breaches client readiness / scope assumption in clause ${clause}. Document evidence for additional fee recovery.`;
  } else {
    outcome = 'In scope';
    const isCaroOrAc =
      desc.includes('caro') ||
      desc.includes('audit committee') ||
      desc.includes('xbrl') ||
      desc.includes('filing');
    const picked = pickVerbatimSnippet(
      clauses,
      isCaroOrAc ? '3.1' : '1.1',
      ['caro', 'audit committee', 'statutory audit', 'tax audit', 'limited review', 'scope'],
      'Included under base statutory audit engagement scope.'
    );
    clause = picked.clause;
    quote = picked.quote;
    reason = isCaroOrAc
      ? `Standard statutory / CARO deliverable covered under clause ${clause}.`
      : `Core audit fieldwork covered within base fee under clause ${clause}.`;
  }

  return {
    entry_id: raw.entry_id,
    date: raw.date,
    employee_id: raw.employee_id,
    engagement_id: raw.engagement_id,
    description: raw.description,
    hours: raw.hours,
    outcome: validOutcome ?? outcome,
    clause,
    quote,
    reason,
    review_status: outcome === 'In scope' ? 'Approved' : validStatus,
    reviewer_note: '',
    batch_id: batchId,
  };
}

/**
 * Matches uploaded letter filenames (e.g. ENG-2026-07_letter.txt) to an engagement_id.
 */
export function extractEngagementIdFromFilename(
  filename: string,
  knownIds: string[]
): string | null {
  const upper = filename.toUpperCase();
  for (const id of knownIds) {
    if (upper.includes(id.toUpperCase())) return id;
  }
  const match = upper.match(/ENG-\d{4}-\d{2}/);
  return match ? match[0] : null;
}
