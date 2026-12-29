import type { Attendance, Engagement, Staff, TimeEntry } from '../types';
import { toCSV } from '../utils/csv';

export const DEMO_DATASET_ZIP_URL = '/demo-kit/paridhi-demo-dataset.zip';

export const DEMO_ENGAGEMENT_LETTER_IDS: string[] = [
  'ENG-2026-07',
  'ENG-2026-08',
  'ENG-2026-09',
  'ENG-2026-10',
  'ENG-2026-11',
  'ENG-2026-12',
  'ENG-2026-13',
  'ENG-2026-14',
  'ENG-2026-15',
  'ENG-2026-16',
  'ENG-2026-17',
  'ENG-2026-18',
  'ENG-2026-19',
  'ENG-2026-20',
  'ENG-2026-21',
  'ENG-2026-22',
  'ENG-2026-23',
  'ENG-2026-24',
  'ENG-2026-25',
  'ENG-2026-26',
];

export interface DemoFileSpec {
  id: 'staff' | 'engagements' | 'letters' | 'timesheets' | 'attendance';
  filename: string;
  label: string;
  countBadge: string;
  description: string;
  publicUrl: string;
}

export const DEMO_KIT_FILES: DemoFileSpec[] = [
  {
    id: 'staff',
    filename: 'staff_rates.csv',
    label: 'Staff & rates CSV',
    countBadge: '24 rows',
    description: '5 Partners (incl. CA Ramasubramaniam Srinivasan), Managers & team (₹800–₹7,200/hr)',
    publicUrl: '/demo-kit/staff_rates.csv',
  },
  {
    id: 'engagements',
    filename: 'engagements.csv',
    label: 'Engagement master CSV',
    countBadge: '20 rows',
    description: '20 audits across 5 FYs (FY 2022–23 to FY 2026–27) & 5 Partners',
    publicUrl: '/demo-kit/engagements.csv',
  },
  {
    id: 'letters',
    filename: 'engagement_letters/',
    label: 'Signed letters (20 TXT)',
    countBadge: '20 files',
    description: 'Custom multi-clause letters (1.1–6.1) included in the ZIP bundle',
    publicUrl: DEMO_DATASET_ZIP_URL,
  },
  {
    id: 'timesheets',
    filename: 'timesheets_week12.csv',
    label: 'Raw timesheets CSV',
    countBadge: '63 rows',
    description: 'Unclassified rows across all 5 outcomes + 3 duplicate checks',
    publicUrl: '/demo-kit/timesheets_week12.csv',
  },
  {
    id: 'attendance',
    filename: 'attendance_week12.csv',
    label: 'Attendance log CSV',
    countBadge: '144 rows',
    description: 'Full Mon–Sat logs (24 staff × 6 days) for variance tracking',
    publicUrl: '/demo-kit/attendance_week12.csv',
  },
];

export function downloadPublicFile(url: string, filename: string): void {
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.style.display = 'none';
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}

export function exportPortfolioStaffCSV(staffList: Staff[]): string {
  return toCSV(
    ['employee_id', 'name', 'role', 'rate_inr_per_hour'],
    staffList.map((s) => [s.employee_id, s.name, s.role, s.rate_inr_per_hour])
  );
}

export function exportPortfolioEngagementsCSV(
  engagements: Engagement[]
): string {
  return toCSV(
    [
      'engagement_id',
      'client_name',
      'engagement_type',
      'financial_year',
      'partner_id',
      'manager_id',
      'agreed_fee_inr',
      'budget_hours',
      'hours_before_this_week',
      'letter_date',
      'city',
      'cin',
      'letter_text',
    ],
    engagements.map((e) => [
      e.engagement_id,
      e.client_name,
      e.engagement_type,
      e.financial_year,
      e.partner_id,
      e.manager_id,
      e.agreed_fee_inr,
      e.budget_hours,
      e.hours_before_this_week,
      e.letter_date,
      e.city,
      e.cin,
      e.letter_text.replace(/\r?\n/g, '\\n'),
    ])
  );
}

export function exportPortfolioTimesheetsCSV(entries: TimeEntry[]): string {
  return toCSV(
    [
      'entry_id',
      'date',
      'employee_id',
      'engagement_id',
      'description',
      'hours',
      'outcome',
      'clause',
      'quote',
      'reason',
      'review_status',
      'reviewer_note',
    ],
    entries.map((e) => [
      e.entry_id,
      e.date,
      e.employee_id,
      e.engagement_id,
      e.description,
      e.hours,
      e.outcome,
      e.clause,
      e.quote,
      e.reason,
      e.review_status,
      e.reviewer_note,
    ])
  );
}

export function exportPortfolioAttendanceCSV(attendance: Attendance[]): string {
  return toCSV(
    ['date', 'employee_id', 'status', 'hours_present'],
    attendance.map((a) => [a.date, a.employee_id, a.status, a.hours_present])
  );
}
