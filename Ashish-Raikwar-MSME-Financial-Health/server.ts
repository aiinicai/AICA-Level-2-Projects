import 'dotenv/config';
import express from 'express';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { GoogleGenAI } from '@google/genai';
import { z } from 'zod';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PORT = Number(process.env.PORT || 3000);
const isProduction = process.env.NODE_ENV === 'production';

function getGeminiClient(): GoogleGenAI | null {
  const apiKey = process.env.GEMINI_API_KEY?.trim();
  if (!apiKey) return null;
  return new GoogleGenAI({
    apiKey,
    httpOptions: { headers: { 'User-Agent': 'aistudio-build' } },
  });
}

const advisorRequestSchema = z.object({
  companyName: z.string().min(1).max(200),
  industry: z.string().max(200),
  constitution: z.string().max(120),
  financialYear: z.string().min(1).max(40),
  unitLabel: z.string().max(40),
  factsJson: z.string().min(2).max(24000),
});

const extractDocSchema = z.object({
  fileName: z.string().min(1).max(200),
  mimeType: z.enum(['application/pdf', 'image/jpeg', 'image/png']),
  base64Data: z.string().min(20).max(14_000_000), // ~10 MB binary
  userConsentConfirmed: z.literal(true),
});

const advisorOutputSchema = {
  type: 'object',
  properties: {
    executiveSummary: { type: 'string' },
    keyStrengths: { type: 'array', items: { type: 'string' } },
    financialWeaknesses: { type: 'array', items: { type: 'string' } },
    liquidityConcerns: { type: 'array', items: { type: 'string' } },
    workingCapitalIssues: { type: 'array', items: { type: 'string' } },
    repaymentCapacity: { type: 'array', items: { type: 'string' } },
    immediateActions: { type: 'array', items: { type: 'string' } },
    mediumTermActions: { type: 'array', items: { type: 'string' } },
    additionalInfoRequired: { type: 'array', items: { type: 'string' } },
  },
  required: [
    'executiveSummary',
    'keyStrengths',
    'financialWeaknesses',
    'liquidityConcerns',
    'workingCapitalIssues',
    'repaymentCapacity',
    'immediateActions',
    'mediumTermActions',
    'additionalInfoRequired',
  ],
} as const;

const extractedDocSchema = {
  type: 'object',
  properties: {
    detectedFinancialYear: { type: 'string' },
    currencyUnitNote: { type: 'string' },
    rows: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          fieldKey: { type: 'string' },
          label: { type: 'string' },
          extractedValue: { type: ['number', 'null'] },
          confidence: { type: 'string', enum: ['high', 'medium', 'low'] },
          note: { type: 'string' },
        },
        required: ['fieldKey', 'label', 'extractedValue', 'confidence', 'note'],
      },
    },
  },
  required: ['detectedFinancialYear', 'currencyUnitNote', 'rows'],
} as const;

async function startServer() {
  const app = express();
  app.use(express.json({ limit: '16mb' }));

  // Basic security headers appropriate for iframe preview
  app.use((_req, res, next) => {
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('Referrer-Policy', 'strict-origin-when-cross-origin');
    next();
  });

  app.get('/api/health', (_req, res) => {
    const geminiConfigured = Boolean(process.env.GEMINI_API_KEY?.trim());
    res.json({
      status: 'ok',
      geminiConfigured,
      model: 'gemini-helium',
    });
  });

  app.post('/api/advisor', async (req, res) => {
    const parsed = advisorRequestSchema.safeParse(req.body);
    if (!parsed.success) {
      return res.status(400).json({
        error: 'Invalid advisor request payload.',
        details: parsed.error.flatten(),
      });
    }

    const ai = getGeminiClient();
    if (!ai) {
      return res.status(503).json({
        error: 'GEMINI_API_KEY is not configured on the server. Use deterministic rule-based summary instead.',
        code: 'GEMINI_NOT_CONFIGURED',
      });
    }

    try {
      const { companyName, industry, constitution, financialYear, unitLabel, factsJson } =
        parsed.data;

      const interaction = await ai.interactions.create({
        model: 'gemini-helium',
        store: false,
        system_instruction:
          'You are a senior Indian MSME credit analyst and financial advisor. Analyze ONLY the verified calculated financial facts supplied in the prompt. NEVER invent numbers, ratios, default probabilities, ratings, or facts not present in the JSON. Reference exact figures in the stated currency display unit. Return strictly structured JSON matching the requested schema, with concise, actionable banking-grade points.',
        input: `Analyze this Indian MSME strictly using the calculated figures below.\nCompany: ${companyName} (${constitution}, ${industry})\nFinancial Year: ${financialYear}\nDisplay Unit: ${unitLabel}\nCalculated Financial Facts JSON:\n${factsJson}`,
        generation_config: {
          thinking_level: 'low',
        },
        response_format: {
          type: 'text',
          mime_type: 'application/json',
          schema: advisorOutputSchema,
        },
      });

      const rawText = interaction.output_text?.trim();
      if (!rawText) {
        return res.status(502).json({
          error: 'Empty response received from Gemini API.',
        });
      }

      const content = JSON.parse(rawText);
      return res.json({
        source: 'gemini',
        modelLabel: 'Gemini AI (gemini-helium)',
        generatedAt: new Date().toISOString(),
        financialYear,
        ...content,
      });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Upstream Gemini request failed.';
      console.error('[/api/advisor] error:', message);
      return res.status(502).json({
        error: `Gemini API call failed: ${message}`,
      });
    }
  });

  app.post('/api/extract-document', async (req, res) => {
    const parsed = extractDocSchema.safeParse(req.body);
    if (!parsed.success) {
      return res.status(400).json({
        error:
          'Invalid extraction request. Valid PDF/JPEG/PNG file under 10 MB and explicit user consent are required.',
        details: parsed.error.flatten(),
      });
    }

    const ai = getGeminiClient();
    if (!ai) {
      return res.status(503).json({
        error: 'GEMINI_API_KEY is not configured on the server for document extraction.',
        code: 'GEMINI_NOT_CONFIGURED',
      });
    }

    try {
      const { fileName, mimeType, base64Data } = parsed.data;
      const contentType = mimeType === 'application/pdf' ? 'document' : 'image';

      const prompt = [
        'Extract Indian MSME financial statement figures from the attached document.',
        'Do NOT guess or invent missing numbers; return null for any line item that is absent or illegible.',
        'Convert extracted monetary values to full INR Rupees if the unit (Lakhs/Crores/Thousands/Rupees) is clearly printed; explain the detected unit in currencyUnitNote.',
        'Mark confidence as "high", "medium", or "low". Flag any ambiguous, handwritten, or blurry figures as "low".',
        'Use these exact fieldKey values where present:',
        'revenueFromOperations, otherIncome, costOfGoodsSold, employeeExpenses, otherOperatingExpenses, depreciation, interest, tax,',
        'capitalEquity, reserves, longTermBorrowings, shortTermBorrowings, tradePayables, otherCurrentLiabilities, otherNonCurrentLiabilities,',
        'netFixedAssets, inventory, tradeReceivables, cashAndBank, otherCurrentAssets, otherNonCurrentAssets, intangibleAssets,',
        'scheduledPrincipalRepayment, operatingCashFlow, capitalExpenditure, openingReceivables, openingInventory, openingPayables.',
        `Original filename: ${fileName}`,
      ].join('\n');

      const interaction = await ai.interactions.create({
        model: 'gemini-helium',
        store: false,
        input: [
          {
            type: contentType,
            mime_type: mimeType,
            data: base64Data,
          },
          {
            type: 'text',
            text: prompt,
          },
        ],
        generation_config: {
          thinking_level: 'medium',
        },
        response_format: {
          type: 'text',
          mime_type: 'application/json',
          schema: extractedDocSchema,
        },
      });

      const rawText = interaction.output_text?.trim();
      if (!rawText) {
        return res.status(502).json({
          error: 'No structured extraction returned from Gemini.',
        });
      }

      const data = JSON.parse(rawText);
      return res.json(data);
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Document extraction failed.';
      console.error('[/api/extract-document] error:', message);
      return res.status(502).json({
        error: `Document extraction failed: ${message}`,
      });
    }
  });

  // Banking Analysis & Account Conduct — optional consented Gemini routes
  const extractBankStmtSchema = z.object({
    fileName: z.string().min(1).max(200),
    mimeType: z.enum(['application/pdf', 'image/jpeg', 'image/png']),
    base64Data: z.string().min(20).max(14_000_000),
    userConsentConfirmed: z.literal(true),
  });

  const bankExtractOutputSchema = {
    type: 'object',
    properties: {
      detectedBankName: { type: 'string' },
      detectedAccountLast4: { type: 'string' },
      detectedOpeningBalance: { type: ['number', 'null'] },
      detectedClosingBalance: { type: ['number', 'null'] },
      extractionNotes: { type: 'string' },
      transactions: {
        type: 'array',
        items: {
          type: 'object',
          properties: {
            transactionDate: { type: 'string' },
            valueDate: { type: ['string', 'null'] },
            narration: { type: 'string' },
            debit: { type: ['number', 'null'] },
            credit: { type: ['number', 'null'] },
            closingBalance: { type: ['number', 'null'] },
            referenceNumber: { type: 'string' },
            confidence: { type: 'string', enum: ['high', 'medium', 'low'] },
          },
          required: ['transactionDate', 'narration', 'debit', 'credit', 'closingBalance', 'confidence'],
        },
      },
    },
    required: ['detectedBankName', 'extractionNotes', 'transactions'],
  } as const;

  const classifyBankTxnsSchema = z.object({
    userConsentConfirmed: z.literal(true),
    transactions: z
      .array(
        z.object({
          id: z.string().min(1).max(100),
          narration: z.string().min(1).max(400),
          debit: z.number().nullable(),
          credit: z.number().nullable(),
        })
      )
      .min(1)
      .max(60),
  });

  const classifyBankOutputSchema = {
    type: 'object',
    properties: {
      suggestions: {
        type: 'array',
        items: {
          type: 'object',
          properties: {
            id: { type: 'string' },
            category: {
              type: 'string',
              enum: [
                'Customer Receipts',
                'Supplier Payments',
                'Salary',
                'Rent',
                'Electricity',
                'GST',
                'Income Tax',
                'Loan Disbursement',
                'EMI',
                'Interest',
                'Bank Charges',
                'Cash Deposit',
                'Cash Withdrawal',
                'Own Account Transfer',
                'Related Party Transfer',
                'Investment',
                'Other',
                'Unclassified',
              ],
            },
            confidence: { type: 'string', enum: ['high', 'medium', 'low'] },
            reason: { type: 'string' },
          },
          required: ['id', 'category', 'confidence', 'reason'],
        },
      },
    },
    required: ['suggestions'],
  } as const;

  const bankingAdvisorRequestSchema = z.object({
    companyName: z.string().min(1).max(200),
    periodLabel: z.string().min(1).max(80),
    unitLabel: z.string().max(40),
    factsJson: z.string().min(2).max(24000),
    userConsentConfirmed: z.literal(true),
  });

  const bankingAdvisorOutputSchema = {
    type: 'object',
    properties: {
      bankingRelationship: { type: 'string' },
      statementCoverage: { type: 'string' },
      receiptTrends: { type: 'string' },
      repaymentConduct: { type: 'string' },
      liquidityPosition: { type: 'string' },
      ccOdConduct: { type: 'string' },
      keyStrengths: { type: 'array', items: { type: 'string' } },
      keyConcerns: { type: 'array', items: { type: 'string' } },
      informationRequired: { type: 'array', items: { type: 'string' } },
      recommendedVerification: { type: 'array', items: { type: 'string' } },
    },
    required: [
      'bankingRelationship',
      'statementCoverage',
      'receiptTrends',
      'repaymentConduct',
      'liquidityPosition',
      'ccOdConduct',
      'keyStrengths',
      'keyConcerns',
      'informationRequired',
      'recommendedVerification',
    ],
  } as const;

  app.post('/api/extract-bank-statement', async (req, res) => {
    const parsed = extractBankStmtSchema.safeParse(req.body);
    if (!parsed.success) {
      return res.status(400).json({
        error: 'Valid PDF/JPEG/PNG bank statement under 10 MB and explicit consent are required.',
        details: parsed.error.flatten(),
      });
    }
    const ai = getGeminiClient();
    if (!ai) {
      return res.status(503).json({
        error: 'GEMINI_API_KEY is not configured on the server for bank statement OCR.',
        code: 'GEMINI_NOT_CONFIGURED',
      });
    }
    try {
      const { fileName, mimeType, base64Data } = parsed.data;
      const contentType = mimeType === 'application/pdf' ? 'document' : 'image';
      const prompt = [
        'Extract bank statement transactions from the attached Indian bank statement document.',
        'Return dates in YYYY-MM-DD format. Never invent or guess illegible numbers — return null when uncertain.',
        'Do NOT assume blank debits/credits are zero; keep the unused side as null. Preserve negative signs for CC/OD debit balances.',
        'Only report the last 4 digits in detectedAccountLast4. Mark confidence as "low" for blurry/ambiguous lines.',
        `Original filename: ${fileName}`,
      ].join('\n');

      const interaction = await ai.interactions.create({
        model: 'gemini-helium',
        store: false,
        input: [
          { type: contentType, mime_type: mimeType, data: base64Data },
          { type: 'text', text: prompt },
        ],
        generation_config: { thinking_level: 'medium' },
        response_format: {
          type: 'text',
          mime_type: 'application/json',
          schema: bankExtractOutputSchema,
        },
      });
      const rawText = interaction.output_text?.trim();
      if (!rawText) {
        return res.status(502).json({ error: 'Empty extraction response from Gemini.' });
      }
      return res.json(JSON.parse(rawText));
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Bank statement extraction failed.';
      console.error('[/api/extract-bank-statement] error:', message);
      return res.status(502).json({ error: `Bank statement extraction failed: ${message}` });
    }
  });

  app.post('/api/classify-bank-transactions', async (req, res) => {
    const parsed = classifyBankTxnsSchema.safeParse(req.body);
    if (!parsed.success) {
      return res.status(400).json({
        error: 'Explicit consent and 1 to 60 valid transactions are required.',
      });
    }
    const ai = getGeminiClient();
    if (!ai) {
      return res.status(503).json({
        error: 'GEMINI_API_KEY is not configured on the server.',
        code: 'GEMINI_NOT_CONFIGURED',
      });
    }
    try {
      const interaction = await ai.interactions.create({
        model: 'gemini-helium',
        store: false,
        system_instruction:
          'You classify Indian MSME bank transaction narrations into one of the allowed categories. Never allege fraud. If ambiguous, choose "Unclassified" with "low" confidence and explain what document should verify it.',
        input: `Classify these bank transactions:\n${JSON.stringify(parsed.data.transactions)}`,
        generation_config: { thinking_level: 'low' },
        response_format: {
          type: 'text',
          mime_type: 'application/json',
          schema: classifyBankOutputSchema,
        },
      });
      const rawText = interaction.output_text?.trim();
      if (!rawText) return res.status(502).json({ error: 'Empty classification response from Gemini.' });
      return res.json(JSON.parse(rawText));
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Classification request failed.';
      console.error('[/api/classify-bank-transactions] error:', message);
      return res.status(502).json({ error: `AI classification failed: ${message}` });
    }
  });

  app.post('/api/banking-advisor', async (req, res) => {
    const parsed = bankingAdvisorRequestSchema.safeParse(req.body);
    if (!parsed.success) {
      return res.status(400).json({
        error: 'Valid banking summary facts and explicit user consent are required.',
      });
    }
    const ai = getGeminiClient();
    if (!ai) {
      return res.status(503).json({
        error: 'GEMINI_API_KEY is not configured on the server. Use deterministic summary instead.',
        code: 'GEMINI_NOT_CONFIGURED',
      });
    }
    try {
      const { companyName, periodLabel, unitLabel, factsJson } = parsed.data;
      const interaction = await ai.interactions.create({
        model: 'gemini-helium',
        store: false,
        system_instruction:
          'You are an experienced Indian MSME credit analyst writing a Banking Conduct & Credit Appraisal Summary. Use ONLY the verified deterministic numbers supplied in the JSON. NEVER invent figures, claim fraud, equate all bank credits with sales, or claim missed EMIs purely from absent transactions.',
        input: `Company: ${companyName}\nStatement Period: ${periodLabel}\nDisplay Unit: ${unitLabel}\nVerified Banking Facts JSON:\n${factsJson}`,
        generation_config: { thinking_level: 'low' },
        response_format: {
          type: 'text',
          mime_type: 'application/json',
          schema: bankingAdvisorOutputSchema,
        },
      });
      const rawText = interaction.output_text?.trim();
      if (!rawText) return res.status(502).json({ error: 'Empty narrative response from Gemini.' });
      return res.json({
        source: 'gemini',
        modelLabel: 'Gemini AI (gemini-helium)',
        generatedAt: new Date().toISOString(),
        periodLabel,
        ...JSON.parse(rawText),
      });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Banking appraisal request failed.';
      console.error('[/api/banking-advisor] error:', message);
      return res.status(502).json({ error: `Gemini banking advisor failed: ${message}` });
    }
  });

  // Credit Appraisal Report — optional consented Gemini narrative route (zero ratio math in AI)
  const creditAppraisalRequestSchema = z.object({
    companyName: z.string().min(1).max(200),
    financialYear: z.string().min(1).max(40),
    bankingPeriodLabel: z.string().min(1).max(100),
    unitLabel: z.string().max(40),
    factsJson: z.string().min(2).max(24000),
    userConsentConfirmed: z.literal(true),
  });

  const creditAppraisalOutputSchema = {
    type: 'object',
    properties: {
      executiveView: { type: 'string' },
      financialPerformance: { type: 'string' },
      bankingConduct: { type: 'string' },
      reconciliationSummary: { type: 'string' },
      repaymentCapacity: { type: 'string' },
      workingCapitalAssessment: { type: 'string' },
      keyStrengths: { type: 'array', items: { type: 'string' } },
      informationRequired: { type: 'array', items: { type: 'string' } },
      suggestedCreditConditions: { type: 'array', items: { type: 'string' } },
      assumptionsAndLimitations: { type: 'array', items: { type: 'string' } },
    },
    required: [
      'executiveView',
      'financialPerformance',
      'bankingConduct',
      'reconciliationSummary',
      'repaymentCapacity',
      'workingCapitalAssessment',
      'keyStrengths',
      'informationRequired',
      'suggestedCreditConditions',
      'assumptionsAndLimitations',
    ],
  } as const;

  app.post('/api/credit-appraisal', async (req, res) => {
    const parsed = creditAppraisalRequestSchema.safeParse(req.body);
    if (!parsed.success) {
      return res.status(400).json({
        error: 'Valid structured appraisal facts and explicit user consent are required.',
      });
    }
    const ai = getGeminiClient();
    if (!ai) {
      return res.status(503).json({
        error: 'GEMINI_API_KEY is not configured on the server. Use deterministic rule-based appraisal instead.',
        code: 'GEMINI_NOT_CONFIGURED',
      });
    }
    try {
      const { companyName, financialYear, bankingPeriodLabel, unitLabel, factsJson } = parsed.data;
      const interaction = await ai.interactions.create({
        model: 'gemini-helium',
        store: false,
        system_instruction:
          'You are an experienced Indian Chartered Accountant and MSME credit underwriting analyst drafting narrative sections for a Credit Appraisal Report. Ground EVERY numerical statement strictly in the verified JSON facts supplied. NEVER independently calculate or invent financial ratios, business facts, credit ratings, default probabilities, fraud allegations, or regulatory requirements. NEVER automatically sanction or reject a facility. Return strictly structured JSON matching the requested schema.',
        input: `Company: ${companyName}\nFinancial Year: ${financialYear}\nBanking Period: ${bankingPeriodLabel}\nDisplay Unit: ${unitLabel}\nVerified Structured Analysis Facts JSON:\n${factsJson}`,
        generation_config: { thinking_level: 'low' },
        response_format: {
          type: 'text',
          mime_type: 'application/json',
          schema: creditAppraisalOutputSchema,
        },
      });
      const rawText = interaction.output_text?.trim();
      if (!rawText) return res.status(502).json({ error: 'Empty credit appraisal response from Gemini.' });
      return res.json({
        source: 'gemini',
        modelLabel: 'Gemini AI (gemini-helium)',
        generatedAt: new Date().toISOString(),
        ...JSON.parse(rawText),
      });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Credit appraisal AI request failed.';
      console.error('[/api/credit-appraisal] error:', message);
      return res.status(502).json({ error: `Gemini credit appraisal failed: ${message}` });
    }
  });

  // Basic Financial PDF Extractor — strict 13-field consented Gemini route (gemini-helium, store: false)
  const extractFinancialPdfSchema = z.object({
    fileName: z.string().min(1).max(200),
    base64Data: z.string().min(20).max(14_000_000), // ~10 MB binary sub-PDF batch
    preferredBasis: z.enum(['standalone', 'consolidated']).default('standalone'),
    originalPages: z.array(z.number().int().min(1).max(5000)).min(1).max(20),
    userConsentConfirmed: z.literal(true),
  });

  const financialPdfOutputSchema = {
    type: 'object',
    properties: {
      detectedBasis: { type: 'string', enum: ['standalone', 'consolidated', 'unknown'] },
      detectedCurrency: { type: 'string' },
      detectedUnit: {
        type: 'string',
        enum: ['rupees', 'thousands', 'lakhs', 'crores', 'millions'],
      },
      detectedYears: { type: 'array', items: { type: 'string' } },
      notes: { type: 'string' },
      rows: {
        type: 'array',
        items: {
          type: 'object',
          properties: {
            fieldKey: {
              type: 'string',
              enum: [
                'revenueFromOperations',
                'ebitda',
                'profitBeforeTax',
                'profitAfterTax',
                'depreciation',
                'interest',
                'equityNetWorth',
                'totalBorrowings',
                'inventory',
                'tradeReceivables',
                'tradePayables',
                'cashAndBank',
                'operatingCashFlow',
              ],
            },
            financialYear: { type: 'string' },
            basis: { type: 'string', enum: ['standalone', 'consolidated', 'unknown'] },
            amount: { type: ['number', 'null'] },
            originalCurrency: { type: 'string' },
            originalUnit: {
              type: 'string',
              enum: ['rupees', 'thousands', 'lakhs', 'crores', 'millions'],
            },
            pageNumber: { type: ['integer', 'null'] },
            sourceLabel: { type: 'string' },
            confidence: { type: 'string', enum: ['high', 'medium', 'low'] },
          },
          required: [
            'fieldKey',
            'financialYear',
            'basis',
            'amount',
            'originalCurrency',
            'originalUnit',
            'pageNumber',
            'sourceLabel',
            'confidence',
          ],
        },
      },
    },
    required: ['detectedBasis', 'detectedCurrency', 'detectedUnit', 'detectedYears', 'notes', 'rows'],
  } as const;

  app.post('/api/extract-financial-pdf', async (req, res) => {
    const parsed = extractFinancialPdfSchema.safeParse(req.body);
    if (!parsed.success) {
      return res.status(400).json({
        error:
          'Explicit user consent, a valid PDF batch under 10 MB, and selected page numbers are required before extraction.',
        code: 'INVALID_REQUEST_OR_MISSING_CONSENT',
        details: parsed.error.flatten(),
      });
    }

    const ai = getGeminiClient();
    if (!ai) {
      return res.status(503).json({
        error: 'GEMINI_API_KEY is not configured on the server for financial PDF extraction.',
        code: 'GEMINI_NOT_CONFIGURED',
      });
    }

    try {
      const { fileName, base64Data, preferredBasis, originalPages } = parsed.data;
      const prompt = [
        'Extract ONLY the exact 13 allowed financial figures from the attached PDF financial statement pages.',
        'Allowed fieldKey values:',
        '- revenueFromOperations (Revenue from Operations / Net Sales)',
        '- ebitda (ONLY if EBITDA is explicitly printed as a line item; NEVER calculate or invent it)',
        '- profitBeforeTax (Profit Before Tax / PBT)',
        '- profitAfterTax (Profit After Tax / Profit for the year / Net Profit)',
        '- depreciation (Depreciation and amortisation expense)',
        '- interest (Finance costs / Interest expense)',
        '- equityNetWorth (Total Equity / Net Worth = Share Capital + Other Equity/Reserves if total equity printed)',
        '- totalBorrowings (Total Borrowings = Non-current + Current Borrowings if printed, or clearly labelled total)',
        '- inventory (Inventories)',
        '- tradeReceivables (Trade Receivables)',
        '- tradePayables (Trade Payables)',
        '- cashAndBank (Cash and cash equivalents + Bank balances)',
        '- operatingCashFlow (Net cash flows from operating activities)',
        '',
        'Strict accuracy rules:',
        '1. NEVER invent, estimate, derive, or guess missing figures. Return amount: null if a figure is not explicitly present on these pages.',
        '2. Keep amounts in their ORIGINAL reported unit (do NOT convert units yourself). Set originalUnit to exactly one of: rupees, thousands, lakhs, crores, millions.',
        '3. Set originalCurrency (e.g., INR, USD) accurately from the statement header.',
        '4. Distinguish basis strictly as "standalone", "consolidated", or "unknown". If both Standalone and Consolidated appear on these pages, return rows for each basis clearly tagged; preferred default is ' + preferredBasis + '.',
        '5. Use Indian FY labels like "FY 2024-25" or "FY 2023-24" matching each column period.',
        '6. Set pageNumber to the 1-indexed page number WITHIN THIS ATTACHED PDF BATCH (1 to ' + originalPages.length + ').',
        '7. Preserve negative signs for losses or negative cash flows (numbers in parentheses are negative).',
        '8. Copy the verbatim printed row caption into sourceLabel.',
        '9. Return empty rows for any financial figure that is completely absent from these pages.',
        `Original filename: ${fileName}`,
      ].join('\n');

      const interaction = await ai.interactions.create({
        model: 'gemini-helium',
        store: false,
        input: [
          {
            type: 'document',
            mime_type: 'application/pdf',
            data: base64Data,
          },
          {
            type: 'text',
            text: prompt,
          },
        ],
        generation_config: {
          thinking_level: 'medium',
        },
        response_format: {
          type: 'text',
          mime_type: 'application/json',
          schema: financialPdfOutputSchema,
        },
      });

      const rawText = interaction.output_text?.trim();
      if (!rawText) {
        return res.status(502).json({
          error: 'Gemini returned an empty extraction response. Please retry this batch.',
          code: 'EMPTY_RESPONSE',
        });
      }

      return res.json(JSON.parse(rawText));
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Financial PDF extraction failed.';
      console.error('[/api/extract-financial-pdf] error:', message);
      const lower = message.toLowerCase();
      if (lower.includes('429') || lower.includes('rate limit') || lower.includes('quota')) {
        return res.status(429).json({
          error: 'Gemini rate limit reached. Wait a moment and retry this batch.',
          code: 'RATE_LIMITED',
        });
      }
      return res.status(502).json({
        error: `Financial PDF extraction failed: ${message}`,
        code: 'UPSTREAM_ERROR',
      });
    }
  });

  // Mount Vite middleware in dev or serve built SPA in production
  if (!isProduction) {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distPath = path.resolve(__dirname, 'dist');
    if (fs.existsSync(distPath)) {
      app.use(express.static(distPath));
      app.get('*', (_req, res) => {
        res.sendFile(path.join(distPath, 'index.html'));
      });
    }
  }

  app.listen(PORT, '0.0.0.0', () => {
    console.log(`MSME Financial Health & Early Warning Platform listening on http://localhost:${PORT}`);
  });
}

startServer().catch((err) => {
  console.error('Fatal server startup error:', err);
  process.exit(1);
});
