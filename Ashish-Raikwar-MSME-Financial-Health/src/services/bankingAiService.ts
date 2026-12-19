import {
  BankingAppraisalSummary,
  BankTransactionCategory,
  ClassificationConfidence,
} from '../types/banking';

export interface ExtractedBankStatementResult {
  detectedBankName: string;
  detectedAccountLast4?: string;
  detectedOpeningBalance?: number | null;
  detectedClosingBalance?: number | null;
  extractionNotes: string;
  transactions: Array<{
    transactionDate: string;
    valueDate?: string | null;
    narration: string;
    debit: number | null;
    credit: number | null;
    closingBalance: number | null;
    referenceNumber?: string;
    confidence: ClassificationConfidence;
  }>;
}

export interface AiClassificationSuggestion {
  id: string;
  category: BankTransactionCategory;
  confidence: ClassificationConfidence;
  reason: string;
}

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const res = String(reader.result || '');
      const commaIdx = res.indexOf(',');
      resolve(commaIdx >= 0 ? res.slice(commaIdx + 1) : res);
    };
    reader.onerror = () => reject(new Error('Failed to read selected file.'));
    reader.readAsDataURL(file);
  });
}

export async function requestBankStatementExtraction(params: {
  file: File;
  userConsentConfirmed: boolean;
}): Promise<ExtractedBankStatementResult> {
  if (!params.userConsentConfirmed) {
    throw new Error('Explicit user consent is required before sending a bank statement externally.');
  }
  if (params.file.size > 10 * 1024 * 1024) {
    throw new Error('File exceeds the 10 MB upload limit.');
  }
  const inferMimeType = (file: File): string => {
    if (file.type && ['application/pdf', 'image/jpeg', 'image/png'].includes(file.type)) {
      return file.type;
    }
    const lower = file.name.toLowerCase();
    if (lower.endsWith('.pdf')) return 'application/pdf';
    if (lower.endsWith('.jpg') || lower.endsWith('.jpeg')) return 'image/jpeg';
    if (lower.endsWith('.png')) return 'image/png';
    return file.type;
  };
  const base64Data = await fileToBase64(params.file);
  const res = await fetch('/api/extract-bank-statement', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      fileName: params.file.name,
      mimeType: inferMimeType(params.file),
      base64Data,
      userConsentConfirmed: true,
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || 'Bank statement extraction failed.');
  }
  return data as ExtractedBankStatementResult;
}

export async function requestAiBankClassification(params: {
  transactions: Array<{ id: string; narration: string; debit: number | null; credit: number | null }>;
  userConsentConfirmed: boolean;
}): Promise<AiClassificationSuggestion[]> {
  if (!params.userConsentConfirmed) {
    throw new Error('Explicit user consent is required before sending narrations for AI classification.');
  }
  const res = await fetch('/api/classify-bank-transactions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      userConsentConfirmed: true,
      transactions: params.transactions.slice(0, 60),
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || 'AI classification failed.');
  }
  return (data.suggestions ?? []) as AiClassificationSuggestion[];
}

export async function requestBankingAppraisalNarrative(params: {
  companyName: string;
  periodLabel: string;
  unitLabel: string;
  facts: Record<string, unknown>;
  userConsentConfirmed: boolean;
}): Promise<BankingAppraisalSummary> {
  if (!params.userConsentConfirmed) {
    throw new Error('Explicit user consent is required before sending banking metrics externally.');
  }
  const res = await fetch('/api/banking-advisor', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      companyName: params.companyName,
      periodLabel: params.periodLabel,
      unitLabel: params.unitLabel,
      factsJson: JSON.stringify(params.facts),
      userConsentConfirmed: true,
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || 'AI banking appraisal failed.');
  }
  return data as BankingAppraisalSummary;
}
