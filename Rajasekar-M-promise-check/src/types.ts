export type Verdict = 'TRUE' | 'FALSE' | 'CONDITIONAL' | 'NOT FOUND';

export type StepNumber = 1 | 2 | 3 | 4 | 5;

export const MAX_POLICY_CHARS = 120_000;
export const MIN_POLICY_CHARS = 100;
export const MAX_PROMISES = 15;
export const MAX_PROMISE_CHARS = 250;
export const MAX_QUESTION_CHARS = 500;

export const PRESET_PROMISES: string[] = [
  'No waiting period; covered from day one',
  'My existing illness is covered immediately',
  'I can take any hospital room',
  'The full bill will be paid',
  'Cataract, knee or hernia surgery is covered from the first year',
  'Maternity is covered',
  'Cashless at any hospital',
];

export interface PromiseResult {
  promise: string;
  verdict: Verdict;
  explanation: string;
  quote: string;
  clauseNumber: string;
  pageNumber: number | null;
  quoteVerified: boolean;
}

export interface HiddenTerm {
  category: string;
  title: string;
  explanation: string;
  quote: string;
  clauseNumber: string;
  pageNumber: number | null;
}

export interface AnalysisResponse {
  results: PromiseResult[];
  hiddenTerms: HiddenTerm[];
}

export interface QaEntry {
  id: string;
  question: string;
  found: boolean;
  answer: string;
  quote: string;
  clauseNumber: string;
  pageNumber: number | null;
  quoteVerified: boolean;
}

export interface MaskingSummary {
  names: number;
  policyNumbers: number;
  phones: number;
  emails: number;
  pan: number;
  aadhaar: number;
  datesOfBirth: number;
  addresses: number;
}
