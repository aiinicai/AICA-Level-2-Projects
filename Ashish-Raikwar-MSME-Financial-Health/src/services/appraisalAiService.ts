export interface AiCreditAppraisalNarrativeResponse {
  source: 'gemini';
  modelLabel: string;
  generatedAt: string;
  executiveView: string;
  financialPerformance: string;
  bankingConduct: string;
  reconciliationSummary: string;
  repaymentCapacity: string;
  workingCapitalAssessment: string;
  keyStrengths: string[];
  informationRequired: string[];
  suggestedCreditConditions: string[];
  assumptionsAndLimitations: string[];
}

export async function requestAiCreditAppraisalNarrative(params: {
  companyName: string;
  financialYear: string;
  bankingPeriodLabel: string;
  unitLabel: string;
  facts: Record<string, unknown>;
  userConsentConfirmed: boolean;
}): Promise<AiCreditAppraisalNarrativeResponse> {
  if (!params.userConsentConfirmed) {
    throw new Error('Explicit user consent is required before sending analysis data to Gemini AI.');
  }
  const res = await fetch('/api/credit-appraisal', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      companyName: params.companyName,
      financialYear: params.financialYear,
      bankingPeriodLabel: params.bankingPeriodLabel,
      unitLabel: params.unitLabel,
      factsJson: JSON.stringify(params.facts),
      userConsentConfirmed: true,
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || 'Gemini credit appraisal narrative generation failed.');
  }
  return data as AiCreditAppraisalNarrativeResponse;
}
