import {
  PdfExtractBatchResponse,
  PreferredBasis,
} from '../types/pdfExtractor';

export interface ExtractFinancialBatchParams {
  fileName: string;
  base64Data: string;
  preferredBasis: PreferredBasis;
  originalPages: number[];
  userConsentConfirmed: true;
}

/**
 * Send one compact sliced PDF batch to the secure server-side Gemini endpoint.
 * API keys stay strictly on the server; store: false is enforced server-side.
 */
export async function extractFinancialPdfBatch(
  params: ExtractFinancialBatchParams
): Promise<PdfExtractBatchResponse> {
  const response = await fetch('/api/extract-financial-pdf', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });

  const payload = await response.json().catch(() => null);

  if (!response.ok) {
    const message =
      payload && typeof payload === 'object' && 'error' in payload && typeof payload.error === 'string'
        ? payload.error
        : `Extraction request failed (HTTP ${response.status}). Please retry.`;
    throw new Error(message);
  }

  return payload as PdfExtractBatchResponse;
}
