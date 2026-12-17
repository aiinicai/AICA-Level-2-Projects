import { GoogleGenAI, ThinkingLevel, Type } from '@google/genai';
import {
  TRANSACTION_CATEGORIES,
  type CategorizationRule,
  type ExtractedTransaction,
} from '../types/finance.ts';
import { normalizeIndianDate, parseAmount, parseSignedBalance } from './parser.ts';

function getGeminiClient() {
  const apiKey = process.env.GEMINI_API_KEY;
  if (!apiKey) {
    throw new Error('GEMINI_API_KEY is not configured on the server.');
  }
  return new GoogleGenAI({
    apiKey,
    httpOptions: {
      headers: {
        'User-Agent': 'aistudio-build',
      },
    },
  });
}

function sleep(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function isTransientError(err: any): boolean {
  const status = err?.status || err?.code;
  const msg = String(err?.message || '').toUpperCase();
  return (
    status === 503 ||
    status === 429 ||
    status === 500 ||
    msg.includes('503') ||
    msg.includes('UNAVAILABLE') ||
    msg.includes('HIGH DEMAND') ||
    msg.includes('RESOURCE_EXHAUSTED')
  );
}

async function generateContentWithRetry(
  params: Parameters<ReturnType<typeof getGeminiClient>['models']['generateContent']>[0]
) {
  const ai = getGeminiClient();
  const primaryModel = params.model || 'gemini-4-hydrogen';
  const attempts: Array<{ model: string; delayMs: number }> = [
    { model: primaryModel, delayMs: 0 },
    { model: primaryModel, delayMs: 700 },
    { model: 'gemini-3.5-flash-lite', delayMs: 300 },
    { model: 'gemini-3.5-flash-lite', delayMs: 900 },
  ];

  let lastError: any;
  for (const attempt of attempts) {
    if (attempt.delayMs > 0) {
      await sleep(attempt.delayMs);
    }
    try {
      const config = { ...(params.config || {}) } as any;
      if (attempt.model === 'gemini-3.5-flash-lite') {
        config.thinkingConfig = { thinkingLevel: ThinkingLevel.MINIMAL };
      }
      return await ai.models.generateContent({
        ...params,
        model: attempt.model,
        config,
      });
    } catch (err: any) {
      lastError = err;
      if (!isTransientError(err)) {
        throw err;
      }
      console.warn(
        `Transient Gemini error on ${attempt.model} (${err?.status || err?.message}), trying next fallback...`
      );
    }
  }
  throw lastError;
}

function safeParseJson<T>(rawText: string | undefined, fallback: T): T {
  if (!rawText) return fallback;
  let cleaned = rawText.trim();
  if (cleaned.startsWith('```')) {
    cleaned = cleaned.replace(/^```(?:json)?\s*/i, '').replace(/\s*```$/, '').trim();
  }
  try {
    return JSON.parse(cleaned) as T;
  } catch {
    const firstBrace = cleaned.indexOf('{');
    const firstBracket = cleaned.indexOf('[');
    const startIdx =
      firstBrace === -1
        ? firstBracket
        : firstBracket === -1
          ? firstBrace
          : Math.min(firstBrace, firstBracket);
    if (startIdx >= 0) {
      const slice = cleaned.slice(startIdx);
      try {
        return JSON.parse(slice) as T;
      } catch {
        return fallback;
      }
    }
    return fallback;
  }
}

export interface ParsedStatementResult {
  bankName: string;
  accountNumberMasked: string;
  periodStart: string;
  periodEnd: string;
  openingBalance: number;
  closingBalance: number;
  transactions: ExtractedTransaction[];
}

export interface DocumentPartInput {
  buffer: Buffer;
  mimeType: string;
  fileName: string;
}

export async function extractTransactionsFromDocuments(
  documents: DocumentPartInput[],
  bankHint?: string
): Promise<ParsedStatementResult> {
  const prompt = `You are a precision Indian Bank Statement OCR and parser for Chartered Accountants.
Carefully read ALL pages/images of this bank statement (${bankHint ? `Bank hint: ${bankHint}` : 'Auto-detect Indian bank format such as HDFC, ICICI, SBI, Axis, Kotak, Yes Bank, IndusInd, PNB, Bank of Baroda, Canara Bank, etc.'}).
Rules:
1. Extract EVERY transaction row printed across all pages in chronological order. Never fabricate transactions or amounts.
2. Convert every date to YYYY-MM-DD (note Indian bank dates are DD/MM/YYYY or DD-MM-YY or DD MMM YYYY).
3. For each transaction, set either debit > 0 (Withdrawal / Dr) or credit > 0 (Deposit / Cr), and the other to 0. Parse Indian comma formats (e.g. 1,25,000.50 -> 125000.5).
4. Preserve the exact running balance printed on that row.
5. Extract cheque/UTR/IMPS/NEFT/UPI reference number if present, else empty string.
6. Mask any full account number to show only the last 4 digits (e.g., XXXX4821). Never output passwords or PINs.`;

  const docParts = documents.map((d) => ({
    inlineData: {
      mimeType: d.mimeType,
      data: d.buffer.toString('base64'),
    },
  }));

  try {
    const response = await generateContentWithRetry({
      model: 'gemini-4-hydrogen',
      contents: {
        parts: [...docParts, { text: prompt }],
      },
      config: {
        thinkingConfig: { thinkingLevel: ThinkingLevel.LOW },
        responseMimeType: 'application/json',
        responseSchema: {
          type: Type.OBJECT,
          properties: {
            bankName: { type: Type.STRING },
            accountNumberMasked: { type: Type.STRING },
            periodStart: { type: Type.STRING },
            periodEnd: { type: Type.STRING },
            openingBalance: { type: Type.NUMBER },
            closingBalance: { type: Type.NUMBER },
            transactions: {
              type: Type.ARRAY,
              items: {
                type: Type.OBJECT,
                properties: {
                  txDate: { type: Type.STRING },
                  description: { type: Type.STRING },
                  referenceNo: { type: Type.STRING },
                  debit: { type: Type.NUMBER },
                  credit: { type: Type.NUMBER },
                  balance: { type: Type.NUMBER },
                },
                required: ['txDate', 'description', 'debit', 'credit', 'balance'],
              },
            },
          },
          required: ['bankName', 'transactions'],
        },
      },
    });

    const parsed = safeParseJson<any>(response.text, {});
    const rawList = Array.isArray(parsed.transactions) ? parsed.transactions : [];
    const txList: ExtractedTransaction[] = rawList
      .map((t: any) => {
        const normalizedDate =
          normalizeIndianDate(t.txDate) || String(t.txDate || '').slice(0, 10);
        return {
          txDate: normalizedDate,
          description: String(t.description || '').trim(),
          referenceNo: String(t.referenceNo || '').trim(),
          debit: parseAmount(t.debit),
          credit: parseAmount(t.credit),
          balance: parseSignedBalance(t.balance),
          category: 'Other Income & Expenses',
          counterparty: 'Unassigned',
          isGstRelated: false,
          gstType: '',
          confidence: 0.9,
        };
      })
      .filter((t: ExtractedTransaction) => t.description && (t.debit > 0 || t.credit > 0));

    const inferredOpen =
      txList.length > 0 && txList[0].balance !== 0
        ? Number((txList[0].balance - txList[0].credit + txList[0].debit).toFixed(2))
        : 0;

    return {
      bankName: String(parsed.bankName || bankHint || 'Indian Bank'),
      accountNumberMasked: String(parsed.accountNumberMasked || 'XXXX0000'),
      periodStart:
        normalizeIndianDate(parsed.periodStart) || txList[0]?.txDate || '',
      periodEnd:
        normalizeIndianDate(parsed.periodEnd) ||
        txList[txList.length - 1]?.txDate ||
        '',
      openingBalance:
        parsed.openingBalance != null
          ? parseSignedBalance(parsed.openingBalance)
          : inferredOpen,
      closingBalance:
        parsed.closingBalance != null
          ? parseSignedBalance(parsed.closingBalance)
          : txList.length > 0
            ? txList[txList.length - 1].balance
            : 0,
      transactions: txList,
    };
  } catch (pdfErr: any) {
    console.error('Document Extraction Error:', pdfErr);
    const msg = String(pdfErr?.message || '');
    if (msg.toLowerCase().includes('password') || msg.toLowerCase().includes('encrypted')) {
      throw new Error(
        'This PDF appears to be password-protected. Please unlock/print-to-PDF without a password and upload again.'
      );
    }
    throw new Error(
      `Document extraction failed: ${msg || 'Unable to read scanned document'}. Ensure the scan is legible or try uploading as clear page images (JPG/PNG), Excel (.xlsx), or CSV.`
    );
  }
}

export async function extractTransactionsFromPdfBuffer(
  buffer: Buffer,
  mimeType: string,
  bankHint?: string
): Promise<ParsedStatementResult> {
  return extractTransactionsFromDocuments(
    [{ buffer, mimeType: mimeType || 'application/pdf', fileName: 'statement.pdf' }],
    bankHint
  );
}

export async function extractTransactionsFromRawRows(
  rawRows: Array<Record<string, unknown>>,
  bankHint?: string
): Promise<ExtractedTransaction[]> {
  const sampleSlice = rawRows.slice(0, 250);

  const response = await generateContentWithRetry({
    model: 'gemini-4-hydrogen',
    contents: `Extract normalized bank transactions from these raw spreadsheet/CSV rows (${bankHint || 'Indian bank format'}). Skip header/footer summary rows and normalize dates to YYYY-MM-DD.\n\nRows:\n${JSON.stringify(sampleSlice)}`,
    config: {
      thinkingConfig: { thinkingLevel: ThinkingLevel.LOW },
      responseMimeType: 'application/json',
      responseSchema: {
        type: Type.ARRAY,
        items: {
          type: Type.OBJECT,
          properties: {
            txDate: { type: Type.STRING },
            description: { type: Type.STRING },
            referenceNo: { type: Type.STRING },
            debit: { type: Type.NUMBER },
            credit: { type: Type.NUMBER },
            balance: { type: Type.NUMBER },
          },
          required: ['txDate', 'description', 'debit', 'credit', 'balance'],
        },
      },
    },
  });

  const parsed = safeParseJson<any[]>(response.text, []);
  return (Array.isArray(parsed) ? parsed : []).map((t: any) => ({
    txDate: normalizeIndianDate(t.txDate) || String(t.txDate || '').slice(0, 10),
    description: String(t.description || '').trim(),
    referenceNo: String(t.referenceNo || '').trim(),
    debit: parseAmount(t.debit),
    credit: parseAmount(t.credit),
    balance: parseSignedBalance(t.balance),
    category: 'Other Income & Expenses',
    counterparty: 'Unassigned',
    isGstRelated: false,
    gstType: '',
    confidence: 0.85,
  }));
}

export function deterministicClassifyTransaction(
  tx: ExtractedTransaction,
  userRules: CategorizationRule[]
): ExtractedTransaction | null {
  const descUpper = tx.description.toUpperCase();

  for (const rule of userRules) {
    if (rule.keyword && descUpper.includes(rule.keyword.toUpperCase())) {
      return {
        ...tx,
        category: rule.category,
        counterparty: rule.counterparty || tx.counterparty || 'Matched Rule',
        isGstRelated: rule.isGstRelated,
        confidence: 0.99,
        isReviewed: true,
      };
    }
  }

  if (
    descUpper.includes('GSTN') ||
    descUpper.includes('CGST') ||
    descUpper.includes('SGST') ||
    descUpper.includes('IGST') ||
    descUpper.includes('GST PMT') ||
    descUpper.includes('CBIC') ||
    descUpper.includes('INCOME TAX') ||
    descUpper.includes('TDS') ||
    descUpper.includes('ADVANCE TAX') ||
    descUpper.includes('CHALLAN')
  ) {
    return {
      ...tx,
      category: 'GST & Tax Payments',
      counterparty: descUpper.includes('TDS') || descUpper.includes('INCOME TAX')
        ? 'Income Tax Dept / NSDL'
        : 'GSTN Portal (CBIC)',
      isGstRelated: !descUpper.includes('INCOME TAX'),
      gstType: descUpper.includes('IGST')
        ? 'IGST Output/Payment'
        : descUpper.includes('TDS')
          ? 'TDS Challan'
          : 'GST Challan',
      confidence: 0.96,
    };
  }

  if (
    descUpper.includes('ATM') ||
    descUpper.includes('CASH WDL') ||
    descUpper.includes('SELF CHQ') ||
    descUpper.includes('CASH WITHDRAWAL') ||
    descUpper.includes('NWD-')
  ) {
    return {
      ...tx,
      category: 'Cash Withdrawals',
      counterparty: 'Self / ATM Cash',
      isGstRelated: false,
      confidence: 0.96,
    };
  }

  if (
    descUpper.includes('SMS ALERT') ||
    descUpper.includes('CHG') ||
    descUpper.includes('BANK CHARGE') ||
    descUpper.includes('IMPS CHG') ||
    descUpper.includes('NEFT CHG') ||
    descUpper.includes('FOLIO') ||
    descUpper.includes('PENAL') ||
    descUpper.includes('MIN BAL') ||
    descUpper.includes('ANNUAL FEE') ||
    descUpper.includes('GST ON CHG')
  ) {
    return {
      ...tx,
      category: 'Bank Charges',
      counterparty: 'Bank Service Charges',
      isGstRelated: descUpper.includes('GST'),
      gstType: descUpper.includes('GST') ? 'Bank Charge GST' : '',
      confidence: 0.95,
    };
  }

  if (
    descUpper.includes('EMI') ||
    descUpper.includes('LOAN') ||
    descUpper.includes('LN REPAY') ||
    descUpper.includes('BAJAJ FIN') ||
    descUpper.includes('SIDBI') ||
    descUpper.includes('TERM LN')
  ) {
    return {
      ...tx,
      category: 'EMI & Loan Repayments',
      counterparty: extractSimpleCounterparty(tx.description) || 'Loan / NBFC Lender',
      isGstRelated: false,
      confidence: 0.94,
    };
  }

  if (
    descUpper.includes('INT.PD') ||
    descUpper.includes('INTEREST') ||
    descUpper.includes('INT ON OD') ||
    descUpper.includes('OD INT') ||
    descUpper.includes('CC INT')
  ) {
    return {
      ...tx,
      category: 'Interest Payments',
      counterparty: 'Bank Interest / OD Facility',
      isGstRelated: false,
      confidence: 0.93,
    };
  }

  if (
    descUpper.includes('SALARY') ||
    descUpper.includes('PAYROLL') ||
    descUpper.includes('SAL-') ||
    descUpper.includes('STAFF WAGES') ||
    descUpper.includes('EPFO') ||
    descUpper.includes('ESIC')
  ) {
    return {
      ...tx,
      category: 'Salary Payments',
      counterparty: extractSimpleCounterparty(tx.description) || 'Employee Payroll',
      isGstRelated: false,
      confidence: 0.93,
    };
  }

  if (
    descUpper.includes('SELF TRANSFER') ||
    descUpper.includes('OWN A/C') ||
    descUpper.includes('INTERNAL TRF') ||
    descUpper.includes('SWEEP') ||
    descUpper.includes('TRF TO SELF')
  ) {
    return {
      ...tx,
      category: 'Fund Transfers',
      counterparty: 'Own / Inter-Account Transfer',
      isGstRelated: false,
      confidence: 0.92,
    };
  }

  return null;
}

function extractSimpleCounterparty(description: string): string {
  const parts = description
    .split(/[-/|:]/)
    .map((s) => s.trim())
    .filter((s) => s.length >= 3 && !/^\d+$/.test(s));
  const noise = new Set(['NEFT', 'RTGS', 'IMPS', 'UPI', 'ACH', 'CHQ', 'CR', 'DR', 'IN', 'UTR']);
  for (const part of parts) {
    const clean = part.replace(/\b(NEFT|RTGS|IMPS|UPI|ACH|PVT|LTD)\b/gi, '').trim();
    if (clean.length >= 3 && !noise.has(part.toUpperCase())) {
      return part.slice(0, 40);
    }
  }
  return description.slice(0, 32);
}

export async function classifyTransactionsWithAI(
  txList: ExtractedTransaction[],
  userRules: CategorizationRule[]
): Promise<ExtractedTransaction[]> {
  const results: ExtractedTransaction[] = new Array(txList.length);
  const pendingIndices: number[] = [];

  for (let i = 0; i < txList.length; i++) {
    const matched = deterministicClassifyTransaction(txList[i], userRules);
    if (matched) {
      results[i] = matched;
    } else {
      pendingIndices.push(i);
    }
  }

  if (pendingIndices.length === 0) {
    return results;
  }

  const chunkSize = 60;

  for (let start = 0; start < pendingIndices.length; start += chunkSize) {
    const batchIdx = pendingIndices.slice(start, start + chunkSize);
    const payload = batchIdx.map((idx) => ({
      idx,
      date: txList[idx].txDate,
      description: txList[idx].description,
      debit: txList[idx].debit,
      credit: txList[idx].credit,
    }));

    try {
      const response = await generateContentWithRetry({
        model: 'gemini-4-hydrogen',
        contents: `Classify these Indian business bank transactions into exact categories from this allowed list ONLY:
${TRANSACTION_CATEGORIES.join(', ')}

Guidelines:
- Credits from B2B/B2C clients, Razorpay/Paytm/POS settlements, invoice receipts => "Sales Receipts".
- Debits to suppliers, raw material vendors, logistics, SaaS, utilities, rent => "Purchase Payments" (flag isGstRelated: true if likely B2B GST vendor/service).
- Transfers to directors/own accounts/sister concerns => "Fund Transfers".
- Personal lifestyle/food/entertainment/misc => "Other Income & Expenses".
- Extract clean counterparty name (2-4 words).

Transactions:
${JSON.stringify(payload)}`,
        config: {
          thinkingConfig: { thinkingLevel: ThinkingLevel.LOW },
          responseMimeType: 'application/json',
          responseSchema: {
            type: Type.ARRAY,
            items: {
              type: Type.OBJECT,
              properties: {
                idx: { type: Type.INTEGER },
                category: { type: Type.STRING },
                counterparty: { type: Type.STRING },
                isGstRelated: { type: Type.BOOLEAN },
                gstType: { type: Type.STRING },
              },
              required: ['idx', 'category', 'counterparty', 'isGstRelated'],
            },
          },
        },
      });

      const classified = safeParseJson<any[]>(response.text, []);
      const map = new Map<number, any>();
      for (const item of Array.isArray(classified) ? classified : []) {
        map.set(Number(item.idx), item);
      }

      for (const idx of batchIdx) {
        const aiItem = map.get(idx);
        const orig = txList[idx];
        const validCat = TRANSACTION_CATEGORIES.includes(aiItem?.category)
          ? aiItem.category
          : orig.credit > 0
            ? 'Sales Receipts'
            : 'Purchase Payments';

        results[idx] = {
          ...orig,
          category: validCat,
          counterparty: String(
            aiItem?.counterparty || extractSimpleCounterparty(orig.description)
          ),
          isGstRelated: Boolean(aiItem?.isGstRelated),
          gstType: String(aiItem?.gstType || ''),
          confidence: 0.88,
        };
      }
    } catch (error) {
      console.error('Gemini batch classification fallback:', error);
      for (const idx of batchIdx) {
        const orig = txList[idx];
        results[idx] = {
          ...orig,
          category: orig.credit > 0 ? 'Sales Receipts' : 'Purchase Payments',
          counterparty: extractSimpleCounterparty(orig.description),
          isGstRelated: false,
          gstType: '',
          confidence: 0.65,
        };
      }
    }
  }

  return results;
}

export async function answerFinancialQuestion(params: {
  question: string;
  history: Array<{ role: 'user' | 'assistant'; content: string }>;
  financialSummary: Record<string, unknown>;
  transactions: ExtractedTransaction[];
  alerts: Array<{
    title: string;
    severity: string;
    reason: string;
    evidenceDetails: string;
    totalAmount: number;
  }>;
}): Promise<string> {
  const compactTx = params.transactions.slice(0, 300).map((t) => ({
    date: t.txDate,
    desc: t.description,
    ref: t.referenceNo,
    debit: t.debit,
    credit: t.credit,
    bal: t.balance,
    cat: t.category,
    party: t.counterparty,
    gst: t.isGstRelated,
  }));

  const systemInstruction = `You are Bank Detective AI's bilingual (Hindi, Hinglish & English) Financial Intelligence Assistant for Indian MSMEs and Chartered Accountants.
CRITICAL ACCURACY RULES:
1. Answer ONLY using the real transaction data, summary metrics, and detective alerts provided below. Never invent numbers, dates, or counterparties.
2. Reply in the same language/script style as the user's question (e.g., if user asks in Hinglish like "Mera total business collection kitna hai?", reply in clear, professional Hinglish/Hindi with exact INR ₹ figures; if in English, reply in English; if in Devanagari Hindi, reply in Devanagari Hindi).
3. Always cite specific transaction dates (YYYY-MM-DD), counterparty/narration, and exact ₹ amounts formatted in Indian numbering (e.g., ₹4,85,000.00).
4. For suspicious or flagged transactions, explain the supporting evidence clearly without declaring criminal fraud—use cautious audit phrasing ("flagged for review", "unusual pattern observed").
5. Keep answers concise, structured with bullet points when citing multiple transactions, and directly actionable.`;

  const compactAlerts = (params.alerts || []).slice(0, 40).map((a) => ({
    title: a.title,
    severity: a.severity,
    reason: a.reason,
    evidence: a.evidenceDetails,
    amount: a.totalAmount,
  }));

  const contextBlock = `FINANCIAL SUMMARY:\n${JSON.stringify(params.financialSummary)}\n\nDETECTIVE ALERTS:\n${JSON.stringify(compactAlerts)}\n\nTRANSACTIONS (${compactTx.length} rows):\n${JSON.stringify(compactTx)}`;

  const recentHistory = params.history
    .slice(-6)
    .map((m) => `${m.role === 'user' ? 'User' : 'Assistant'}: ${m.content}`)
    .join('\n');

  const response = await generateContentWithRetry({
    model: 'gemini-4-hydrogen',
    contents: `${contextBlock}\n\n${recentHistory ? `CONVERSATION HISTORY:\n${recentHistory}\n\n` : ''}USER QUESTION: ${params.question}`,
    config: {
      systemInstruction,
      thinkingConfig: { thinkingLevel: ThinkingLevel.LOW },
    },
  });

  const text =
    response.text?.trim() ||
    response.candidates?.[0]?.content?.parts
      ?.map((p: any) => p?.text || '')
      .join('')
      .trim();

  return (
    text ||
    'I could not generate a response from the uploaded statement data. Please try rephrasing your question.'
  );
}
