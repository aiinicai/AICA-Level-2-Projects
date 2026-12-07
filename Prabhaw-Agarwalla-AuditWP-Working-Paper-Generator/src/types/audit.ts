export type AuditGroupId =
  | 'balance_sheet'
  | 'profit_and_loss'
  | 'compliance'
  | 'other';

export type ProcedureStatus = 'Done' | 'NA' | '';

export interface AuditProcedureItem {
  id: string;
  sNo: number;
  group: AuditGroupId;
  partTitle: string;
  subsection: string;
  text: string;
  status: ProcedureStatus;
  performedBy: string;
  customNote: string;
  isCustom?: boolean;
}

export interface EntityInfo {
  entityName: string;
  entityType: string;
  registeredAddress: string;
  panTan: string;
  cinLlpin: string;
  financialYear: string;
  auditFirmName: string;
  firmLocations: string;
  engagementPartner: string;
  auditType: string;
  reportingFramework: string;
  appointmentLetterDate: string;
  commencementDate: string;
  targetReportDate: string;
  actualReportDate: string;
  boardMeetingDate: string;
  agmSigningDate: string;
  totalRevenue: string;
  netProfitLoss: string;
  totalAssets: string;
  netWorth: string;
  overallMateriality: string;
  performanceMateriality: string;
  clearlyTrivialThreshold: string;
  priorYearComparatives: string;
  preparedBy: string;
  dateOfPreparation: string;
  reviewedBy: string;
  dateOfReview: string;
  approvedBy: string;
  dateOfApproval: string;
  specialNotes: string;
}

export type OverallConclusionType =
  | 'unmodified'
  | 'modified'
  | 'qualified_adverse_disclaimer';

export interface ConclusionInfo {
  overallConclusion: OverallConclusionType;
  auditReportParaNo: string;
  aqmNo: string;
  keyObservations: string;
  outstandingItems: string;
  mrlObtained: 'Yes' | 'No' | '';
  mrlDate: string;
  preparedBy: string;
  reviewedBy: string;
  approvedByPartner: string;
  dateOfFinalSignOff: string;
}

export interface AuditGroupMeta {
  id: AuditGroupId;
  label: string;
  shortLabel: string;
  description: string;
}
