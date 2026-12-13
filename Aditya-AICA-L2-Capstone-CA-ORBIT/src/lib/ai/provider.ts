/**
 * Provider-agnostic AI interface. Route handlers and Server Actions call
 * these functions, never the Anthropic SDK directly — swapping providers
 * later means changing only the implementation in claude.ts (or adding a
 * sibling file), not every call site.
 */

export type DocumentClassification = {
  documentType: string;
  confidence: number; // 0..1
  extractedFields: Record<string, string | number | null>;
  summary: string;
};

export type PriorityExplanation = {
  headline: string;
  explanation: string;
  recommendedAction: string;
};

export type PriorityInput = {
  clientName: string;
  complianceType: string;
  status: string;
  dueDate: string;
  daysUntilDue: number;
  missingDocuments: string[];
};

export type GstFilingReview = {
  headline: string;
  explanation: string;
  recommendedAction: string;
};

export type GstFilingReviewInput = {
  clientName: string;
  complianceType: string; // "GST" (GSTR-3B) or "GSTR1"
  period: string;
  dueDate: string;
  filingDate: string;
  arn: string;
  /** Positive = filed late by this many days, 0/negative = on time/early.
   * Computed by the caller (the rules layer), never by the AI itself. */
  daysLateOrEarly: number;
};

export type ItrFilingReview = {
  headline: string;
  explanation: string;
  recommendedAction: string;
};

export type ItrFilingReviewInput = {
  clientName: string;
  period: string; // assessment year, e.g. "AY 2026-27"
  dueDate: string;
  filed: boolean;
  overdue: boolean; // dueDate has already passed, computed by the caller
};

export interface AIProvider {
  classifyDocument(args: {
    fileName: string;
    mimeType: string;
    textContent: string;
  }): Promise<DocumentClassification>;

  explainPriority(input: PriorityInput): Promise<PriorityExplanation>;

  /** Narrates an already-recorded GST filing (date + ARN) — never judges
   * whether the return itself was filed correctly (no return data is
   * available to check that), only comments on timeliness/data quality. */
  reviewGstFiling(input: GstFilingReviewInput): Promise<GstFilingReview>;

  /** Narrates a plain Yes/No ITR filing status — no filing date is tracked
   * here (by design, the user wanted this simpler than GST), so this never
   * claims on-time/late, only flags overdue-and-unfiled risk. */
  reviewItrFiling(input: ItrFilingReviewInput): Promise<ItrFilingReview>;
}
