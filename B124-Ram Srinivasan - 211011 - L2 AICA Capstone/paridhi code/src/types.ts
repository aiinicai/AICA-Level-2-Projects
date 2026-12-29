export type Outcome =
  | 'In scope'
  | 'Assumption broken'
  | 'Out of scope, permitted'
  | 'Not permitted'
  | 'Unclear';

export type ReviewStatus =
  | 'Pending'
  | 'Approved'
  | 'Needs info'
  | 'Escalated';

export type StaffRole =
  | 'Partner'
  | 'Manager'
  | 'Senior Associate'
  | 'Article Assistant';

export type AttendanceStatus =
  | 'Present'
  | 'Client Site'
  | 'Remote'
  | 'Half Day'
  | 'Leave'
  | 'Weekly Off';

export type NavScreen =
  | 'overview'
  | 'import'
  | 'review'
  | 'engagements'
  | 'report'
  | 'coming-soon';

export interface Staff {
  employee_id: string;
  name: string;
  role: StaffRole;
  rate_inr_per_hour: number;
}

export interface Engagement {
  engagement_id: string;
  client_name: string;
  engagement_type: string;
  financial_year: string;
  partner_id: string;
  manager_id: string;
  agreed_fee_inr: number;
  budget_hours: number;
  hours_before_this_week: number;
  letter_text: string;
  letter_date: string;
  city: string;
  cin: string;
}

export interface TimeEntry {
  entry_id: string;
  date: string;
  employee_id: string;
  engagement_id: string;
  description: string;
  hours: number;
  outcome: Outcome;
  clause: string;
  quote: string;
  reason: string;
  review_status: ReviewStatus;
  reviewer_note: string;
  batch_id?: string;
}

export interface Attendance {
  date: string;
  employee_id: string;
  status: AttendanceStatus;
  hours_present: number;
}

export interface SampleBatch {
  batch_id: string;
  title: string;
  subtitle: string;
  period_label: string;
  source_label: string;
  description: string;
  time_entries: TimeEntry[];
  attendance_updates: Attendance[];
}

export interface EngagementMetrics {
  engagement: Engagement;
  entries: TimeEntry[];
  weekHours: number;
  totalHours: number;
  burnPercent: number;
  hoursBeforeCostInr: number;
  weekCostInr: number;
  projectedTotalCostInr: number;
  feeRealizationPercent: number;
  recoverableFeeInr: number;
  nonPermittedExposureInr: number;
  unclearCostInr: number;
  inScopeCostInr: number;
  pendingCount: number;
  outcomeHours: Record<Outcome, number>;
  outcomeCosts: Record<Outcome, number>;
}
