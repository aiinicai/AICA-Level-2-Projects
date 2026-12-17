import express from 'express';
import multer from 'multer';
import path from 'path';
import { fileURLToPath } from 'url';
import dotenv from 'dotenv';
import { and, desc, eq } from 'drizzle-orm';
import { createServer as createViteServer } from 'vite';

import { db } from './src/db/index.ts';
import {
  auditLogs,
  bankAccounts,
  categorizationRules,
  detectiveAlerts,
  reconciliations,
  statements,
  transactions,
  users,
} from './src/db/schema.ts';
import { getOrCreateUser, recordAuditLog } from './src/db/users.ts';
import { requireAuth, type AuthRequest } from './src/middleware/auth.ts';
import {
  answerFinancialQuestion,
  classifyTransactionsWithAI,
  deterministicClassifyTransaction,
  extractTransactionsFromDocuments,
} from './src/lib/gemini.ts';
import {
  parseAccountingLedgerFile,
  parseSpreadsheetOrCsv,
} from './src/lib/parser.ts';
import {
  reconcileBankAndLedger,
  runDetectiveEngine,
} from './src/lib/detective.ts';
import {
  getDemoAccountingLedger,
  getDemoStatementWithTransactions,
} from './src/lib/sampleData.ts';
import {
  SUBSCRIPTION_PLANS,
  type ExtractedTransaction,
  type SubscriptionPlanId,
} from './src/types/finance.ts';

dotenv.config();

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: 20 * 1024 * 1024, files: 10 },
});

const IMAGE_MIME_BY_EXT: Record<string, string> = {
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.png': 'image/png',
  '.webp': 'image/webp',
  '.bmp': 'image/bmp',
  '.tiff': 'image/tiff',
  '.tif': 'image/tiff',
};

function getUploadedFileArray(req: express.Request): Express.Multer.File[] {
  if (req.file) return [req.file];
  if (Array.isArray(req.files)) return req.files;
  if (req.files && typeof req.files === 'object') {
    const map = req.files as Record<string, Express.Multer.File[]>;
    return [...(map.files || []), ...(map.file || [])];
  }
  return [];
}

async function parseStatementFiles(
  files: Express.Multer.File[],
  bankHint?: string
) {
  if (files.length === 0) {
    throw new Error('Please select at least one PDF, scanned image (JPG/PNG), Excel, or CSV statement file.');
  }

  const first = files[0];
  const firstLower = first.originalname.toLowerCase();

  // Spreadsheet / CSV path (single file)
  if (firstLower.endsWith('.xlsx') || firstLower.endsWith('.xls') || firstLower.endsWith('.csv')) {
    const fileType = firstLower.endsWith('.csv') ? ('csv' as const) : ('xlsx' as const);
    const parsed = await parseSpreadsheetOrCsv(first.buffer, first.originalname, bankHint);
    return {
      fileName: first.originalname,
      fileType,
      ...parsed,
    };
  }

  // PDF and/or Scanned Image(s) path
  const docInputs: Array<{ buffer: Buffer; mimeType: string; fileName: string }> = [];
  for (const f of files) {
    const lower = f.originalname.toLowerCase();
    const ext = path.extname(lower);
    if (ext === '.pdf' || (!ext && f.mimetype === 'application/pdf')) {
      docInputs.push({
        buffer: f.buffer,
        mimeType: 'application/pdf',
        fileName: f.originalname,
      });
    } else if (IMAGE_MIME_BY_EXT[ext]) {
      docInputs.push({
        buffer: f.buffer,
        mimeType: IMAGE_MIME_BY_EXT[ext],
        fileName: f.originalname,
      });
    } else if (f.mimetype?.startsWith('image/')) {
      docInputs.push({
        buffer: f.buffer,
        mimeType: f.mimetype,
        fileName: f.originalname,
      });
    } else {
      throw new Error(
        `Unsupported file "${f.originalname}". Supported formats: PDF, JPG, PNG, WEBP, Excel (.xlsx/.xls), and CSV.`
      );
    }
  }

  const parsed = await extractTransactionsFromDocuments(docInputs, bankHint);
  const combinedName =
    files.length === 1
      ? first.originalname
      : `${first.originalname} (+${files.length - 1} pages)`;

  return {
    fileName: combinedName,
    fileType: 'pdf' as const,
    ...parsed,
  };
}

function getPlanConfig(planId: string) {
  return (
    SUBSCRIPTION_PLANS.find((p) => p.id === planId) || SUBSCRIPTION_PLANS[0]
  );
}

function buildFinancialSummary(
  stmtList: Array<{
    openingBalance: number;
    closingBalance: number;
    totalCredits: number;
    totalDebits: number;
    periodStart: string;
    periodEnd: string;
  }>,
  txList: ExtractedTransaction[]
) {
  const totalCredits = txList.reduce((s, t) => s + t.credit, 0);
  const totalDebits = txList.reduce((s, t) => s + t.debit, 0);
  const netCashFlow = totalCredits - totalDebits;
  const openingBalance = stmtList[0]?.openingBalance ?? 0;
  const closingBalance =
    txList.length > 0
      ? txList[txList.length - 1].balance
      : stmtList[stmtList.length - 1]?.closingBalance ?? 0;

  const monthlyMap = new Map<
    string,
    { month: string; credits: number; debits: number; net: number; endBal: number; balSum: number; count: number }
  >();
  for (const t of txList) {
    const m = (t.txDate || '').slice(0, 7) || 'Unknown';
    const cur = monthlyMap.get(m) || {
      month: m,
      credits: 0,
      debits: 0,
      net: 0,
      endBal: t.balance,
      balSum: 0,
      count: 0,
    };
    cur.credits += t.credit;
    cur.debits += t.debit;
    cur.net = cur.credits - cur.debits;
    cur.endBal = t.balance;
    cur.balSum += t.balance;
    cur.count += 1;
    monthlyMap.set(m, cur);
  }

  const monthlySeries = Array.from(monthlyMap.values()).sort((a, b) =>
    a.month.localeCompare(b.month)
  );
  const avgMonthlyBalance =
    monthlySeries.length > 0
      ? monthlySeries.reduce((s, m) => s + m.balSum / Math.max(1, m.count), 0) /
        monthlySeries.length
      : closingBalance;

  const catTotals: Record<string, number> = {};
  const customerTotals: Record<string, number> = {};
  const supplierTotals: Record<string, number> = {};
  for (const t of txList) {
    if (t.debit > 0) {
      catTotals[t.category] = (catTotals[t.category] || 0) + t.debit;
      if (t.counterparty) {
        supplierTotals[t.counterparty] =
          (supplierTotals[t.counterparty] || 0) + t.debit;
      }
    }
    if (t.credit > 0 && t.counterparty) {
      customerTotals[t.counterparty] =
        (customerTotals[t.counterparty] || 0) + t.credit;
    }
  }

  return {
    totalCredits: Number(totalCredits.toFixed(2)),
    totalDebits: Number(totalDebits.toFixed(2)),
    netCashFlow: Number(netCashFlow.toFixed(2)),
    openingBalance: Number(openingBalance.toFixed(2)),
    closingBalance: Number(closingBalance.toFixed(2)),
    averageMonthlyBalance: Number(avgMonthlyBalance.toFixed(2)),
    monthlySeries,
    topExpenditureCategories: Object.entries(catTotals)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 6),
    topCustomers: Object.entries(customerTotals)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 5),
    topSuppliers: Object.entries(supplierTotals)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 5),
  };
}

async function startServer() {
  const app = express();
  app.use(express.json({ limit: '15mb' }));

  // Public health endpoint
  app.get('/api/health', (_req, res) => {
    res.json({ ok: true });
  });

  // Public Interactive Demo Workspace (clearly labeled isDemo: true, no DB mutation)
  app.get('/api/demo/workspace', (_req, res) => {
    const demo = getDemoStatementWithTransactions();
    const txWithIds = demo.transactions.map((t, idx) => ({
      ...t,
      id: idx + 1,
      statementId: 1,
      bankAccountId: 1,
    }));
    const alerts = runDetectiveEngine(txWithIds).map((a, idx) => ({
      id: idx + 1,
      statementId: 1,
      alertType: a.alertType,
      severity: a.severity,
      title: a.title,
      reason: a.reason,
      evidenceDetails: a.evidenceDetails,
      transactionIds: JSON.stringify(a.transactionIds),
      totalAmount: a.totalAmount,
      status: 'open' as const,
    }));

    res.json({
      isDemo: true,
      user: {
        id: 0,
        uid: 'demo',
        email: 'demo@bankdetective.ai',
        displayName: 'Apex Precision Components (Demo)',
        plan: 'business',
        retentionDays: 90,
        monthlyUploadsUsed: 1,
        monthlyAiQueriesUsed: 0,
      },
      accounts: [
        {
          id: 1,
          ...demo.account,
        },
      ],
      statements: [
        {
          id: 1,
          bankAccountId: 1,
          ...demo.statement,
        },
      ],
      transactions: txWithIds,
      alerts,
      rules: [
        {
          id: 1,
          keyword: 'BHARAT FORGE',
          category: 'Sales Receipts',
          counterparty: 'Bharat Forge Ltd',
          isGstRelated: true,
        },
        {
          id: 2,
          keyword: 'GSTN PORTAL',
          category: 'GST & Tax Payments',
          counterparty: 'GSTN Portal (CBIC)',
          isGstRelated: true,
        },
      ],
      reconciliations: [],
      auditLogs: [
        {
          id: 1,
          action: 'DEMO_WORKSPACE_LOADED',
          resourceType: 'statement',
          resourceId: '1',
          details:
            'Loaded clearly labeled Indian MSME sample dataset (Apex Precision Components Pvt Ltd).',
          createdAt: new Date().toISOString(),
        },
      ],
    });
  });

  app.post(
    '/api/demo/reconcile',
    upload.single('file'),
    async (req, res) => {
      try {
        const demo = getDemoStatementWithTransactions();
        let activeTxs = demo.transactions;
        let activeClosingBalance = demo.statement.closingBalance;
        let activeStmtId = 1;

        if (req.body?.transactionsJson) {
          try {
            const parsedTxs = JSON.parse(String(req.body.transactionsJson));
            if (Array.isArray(parsedTxs) && parsedTxs.length > 0) {
              activeTxs = parsedTxs;
            }
          } catch {
            // fallback to sample demo
          }
        }
        if (req.body?.statementJson) {
          try {
            const parsedStmt = JSON.parse(String(req.body.statementJson));
            if (parsedStmt && typeof parsedStmt === 'object') {
              if (parsedStmt.id) activeStmtId = Number(parsedStmt.id) || 1;
              if (typeof parsedStmt.closingBalance === 'number') {
                activeClosingBalance = parsedStmt.closingBalance;
              }
            }
          } catch {
            // fallback to sample demo
          }
        }

        let ledgerEntries = getDemoAccountingLedger();
        let ledgerFileName = 'SAMPLE_Tally_Bank_Ledger_Q3_2026.csv';

        if (req.file) {
          ledgerEntries = parseAccountingLedgerFile(
            req.file.buffer,
            req.file.originalname
          );
          ledgerFileName = req.file.originalname;
        }

        const summary = reconcileBankAndLedger(
          activeStmtId,
          ledgerFileName,
          activeTxs,
          ledgerEntries,
          activeClosingBalance
        );
        res.json({ reconciliation: summary });
      } catch (error: any) {
        console.error('Demo reconciliation error:', error);
        res.status(400).json({
          error: error.message || 'Failed to reconcile ledger file.',
        });
      }
    }
  );

  app.post(
    '/api/demo/parse',
    upload.fields([
      { name: 'file', maxCount: 1 },
      { name: 'files', maxCount: 10 },
    ]),
    async (req, res) => {
      try {
        const files = getUploadedFileArray(req);
        const bankHint = String(req.body?.bankHint || '');
        const parsed = await parseStatementFiles(files, bankHint);
        if (!parsed.transactions || parsed.transactions.length === 0) {
          return res.status(422).json({
            error:
              'Could not extract transaction rows from this document. Ensure the scan is clear and shows Date, Particulars/Narration, Debit/Credit, and Balance columns.',
          });
        }
        res.json(parsed);
      } catch (error: any) {
        console.error('Demo statement parse error:', error);
        res.status(500).json({
          error: error.message || 'Failed to extract data from the uploaded document.',
        });
      }
    }
  );

  app.post('/api/demo/confirm', async (req, res) => {
    try {
      const {
        fileName,
        fileType,
        bankFormat,
        openingBalance,
        transactions: reviewedTxs,
      } = req.body || {};

      if (!Array.isArray(reviewedTxs) || reviewedTxs.length === 0) {
        return res.status(400).json({ error: 'At least one valid transaction is required.' });
      }

      const normalizedInput: ExtractedTransaction[] = reviewedTxs.map((t: any) => ({
        txDate: String(t.txDate || '').slice(0, 10),
        description: String(t.description || '').trim(),
        referenceNo: String(t.referenceNo || '').trim(),
        debit: Number(t.debit) || 0,
        credit: Number(t.credit) || 0,
        balance: Number(t.balance) || 0,
        category: t.category || 'Other Income & Expenses',
        counterparty: t.counterparty || 'Unassigned',
        isGstRelated: Boolean(t.isGstRelated),
        gstType: String(t.gstType || ''),
      }));

      const classified = await classifyTransactionsWithAI(normalizedInput, []);
      const sorted = [...classified].sort((a, b) => a.txDate.localeCompare(b.txDate));
      const txWithIds = sorted.map((t, idx) => ({
        ...t,
        id: idx + 1,
        statementId: 99,
        bankAccountId: 99,
      }));
      const alerts = runDetectiveEngine(txWithIds).map((a, idx) => ({
        id: idx + 1,
        statementId: 99,
        alertType: a.alertType,
        severity: a.severity,
        title: a.title,
        reason: a.reason,
        evidenceDetails: a.evidenceDetails,
        transactionIds: JSON.stringify(a.transactionIds),
        totalAmount: a.totalAmount,
        status: 'open' as const,
      }));

      const totalCredits = Number(sorted.reduce((s, t) => s + t.credit, 0).toFixed(2));
      const totalDebits = Number(sorted.reduce((s, t) => s + t.debit, 0).toFixed(2));
      const openBal = Number(openingBalance) || 0;
      const closeBal = sorted[sorted.length - 1]?.balance ?? openBal + totalCredits - totalDebits;

      res.json({
        account: {
          id: 99,
          accountName: `${bankFormat || 'Scanned'} Account (Session)`,
          bankName: bankFormat || 'Indian Bank',
          accountNumberMasked: 'XXXX0000',
          accountType: 'Current',
          ifscCode: '',
          currency: 'INR',
        },
        statement: {
          id: 99,
          bankAccountId: 99,
          fileName: String(fileName || 'scanned_statement.pdf'),
          fileType: String(fileType || 'pdf'),
          bankFormat: String(bankFormat || 'Auto-Detected'),
          periodStart: sorted[0]?.txDate || '',
          periodEnd: sorted[sorted.length - 1]?.txDate || '',
          openingBalance: openBal,
          closingBalance: closeBal,
          totalCredits,
          totalDebits,
          transactionCount: sorted.length,
          isDemo: true,
          status: 'analyzed',
        },
        transactions: txWithIds,
        alerts,
      });
    } catch (error: any) {
      console.error('Demo confirm error:', error);
      res.status(500).json({ error: error.message || 'Failed to analyze statement.' });
    }
  });

  app.post('/api/demo/chat', async (req, res) => {
    try {
      const {
        question,
        history = [],
        statements: sessionStatements,
        transactions: sessionTransactions,
        alerts: sessionAlerts,
      } = req.body || {};
      if (!question || typeof question !== 'string') {
        return res.status(400).json({ error: 'Question is required.' });
      }

      let txWithIds: Array<ExtractedTransaction & { id: number }>;
      let activeStatements: Array<{
        openingBalance: number;
        closingBalance: number;
        totalCredits: number;
        totalDebits: number;
        periodStart: string;
        periodEnd: string;
      }>;
      let activeAlerts;

      if (Array.isArray(sessionTransactions)) {
        if (sessionTransactions.length === 0) {
          return res.json({
            answer:
              'No active bank statements found in your session right now. Please upload a PDF, scanned image, Excel, or CSV bank statement (or load the sample statement from the Dashboard) so I can analyze your transactions.',
          });
        }
        txWithIds = sessionTransactions.map((t: ExtractedTransaction, idx: number) => ({
          ...t,
          id: typeof t.id === 'number' ? t.id : idx + 1,
        }));
        activeStatements =
          Array.isArray(sessionStatements) && sessionStatements.length > 0
            ? sessionStatements
            : [
                {
                  openingBalance: 0,
                  closingBalance:
                    txWithIds[txWithIds.length - 1]?.balance ?? 0,
                  totalCredits: txWithIds.reduce((s, t) => s + (t.credit || 0), 0),
                  totalDebits: txWithIds.reduce((s, t) => s + (t.debit || 0), 0),
                  periodStart: txWithIds[0]?.txDate || '',
                  periodEnd: txWithIds[txWithIds.length - 1]?.txDate || '',
                },
              ];
        activeAlerts = Array.isArray(sessionAlerts)
          ? sessionAlerts
          : runDetectiveEngine(txWithIds);
      } else {
        const demo = getDemoStatementWithTransactions();
        txWithIds = demo.transactions.map((t, idx) => ({
          ...t,
          id: idx + 1,
        }));
        activeStatements = [demo.statement];
        activeAlerts = runDetectiveEngine(txWithIds);
      }

      const summary = buildFinancialSummary(activeStatements, txWithIds);

      const answer = await answerFinancialQuestion({
        question,
        history,
        financialSummary: summary,
        transactions: txWithIds,
        alerts: activeAlerts,
      });

      res.json({ answer });
    } catch (error: any) {
      console.error('Demo chat error:', error);
      res.status(500).json({
        error:
          error.message ||
          'AI Assistant is temporarily unavailable. Please verify your Gemini API key in Settings > Secrets.',
      });
    }
  });

  // =========================================================================
  // AUTHENTICATED CUSTOMER-ISOLATED ROUTES
  // =========================================================================

  app.get('/api/workspace', requireAuth, async (req: AuthRequest, res) => {
    try {
      const user = await getOrCreateUser(
        req.user!.uid,
        req.user!.email || '',
        req.user!.name
      );

      const [userAccounts, userStatements, userTransactions, userAlerts, userRules, userRecons, userLogs] =
        await Promise.all([
          db
            .select()
            .from(bankAccounts)
            .where(eq(bankAccounts.userId, user.id))
            .orderBy(desc(bankAccounts.createdAt)),
          db
            .select()
            .from(statements)
            .where(eq(statements.userId, user.id))
            .orderBy(desc(statements.uploadedAt)),
          db
            .select()
            .from(transactions)
            .where(eq(transactions.userId, user.id))
            .orderBy(transactions.txDate, transactions.id),
          db
            .select()
            .from(detectiveAlerts)
            .where(eq(detectiveAlerts.userId, user.id))
            .orderBy(desc(detectiveAlerts.createdAt)),
          db
            .select()
            .from(categorizationRules)
            .where(eq(categorizationRules.userId, user.id))
            .orderBy(desc(categorizationRules.createdAt)),
          db
            .select()
            .from(reconciliations)
            .where(eq(reconciliations.userId, user.id))
            .orderBy(desc(reconciliations.createdAt)),
          db
            .select()
            .from(auditLogs)
            .where(eq(auditLogs.userId, user.id))
            .orderBy(desc(auditLogs.createdAt))
            .limit(100),
        ]);

      res.json({
        isDemo: false,
        user,
        accounts: userAccounts,
        statements: userStatements,
        transactions: userTransactions,
        alerts: userAlerts,
        rules: userRules,
        reconciliations: userRecons,
        auditLogs: userLogs,
      });
    } catch (error: any) {
      console.error('Error loading workspace:', error);
      res.status(500).json({ error: error.message || 'Failed to load workspace.' });
    }
  });

  // Load sample statement into authenticated user's isolated workspace (explicit user action, clearly marked isDemo: true)
  app.post('/api/demo/seed', requireAuth, async (req: AuthRequest, res) => {
    try {
      const user = await getOrCreateUser(
        req.user!.uid,
        req.user!.email || '',
        req.user!.name
      );
      const demo = getDemoStatementWithTransactions();

      const [acct] = await db
        .insert(bankAccounts)
        .values({
          userId: user.id,
          ...demo.account,
        })
        .returning();

      const [stmt] = await db
        .insert(statements)
        .values({
          userId: user.id,
          bankAccountId: acct.id,
          ...demo.statement,
        })
        .returning();

      const insertedTxs = await db
        .insert(transactions)
        .values(
          demo.transactions.map((t) => ({
            userId: user.id,
            statementId: stmt.id,
            bankAccountId: acct.id,
            txDate: t.txDate,
            description: t.description,
            referenceNo: t.referenceNo,
            debit: t.debit,
            credit: t.credit,
            balance: t.balance,
            category: t.category,
            counterparty: t.counterparty,
            isGstRelated: t.isGstRelated,
            gstType: t.gstType || '',
            confidence: t.confidence ?? 0.95,
            isReviewed: false,
          }))
        )
        .returning();

      const generatedAlerts = runDetectiveEngine(
        insertedTxs.map((t) => ({
          ...t,
          gstType: t.gstType || '',
        }))
      );

      if (generatedAlerts.length > 0) {
        await db.insert(detectiveAlerts).values(
          generatedAlerts.map((a) => ({
            userId: user.id,
            statementId: stmt.id,
            alertType: a.alertType,
            severity: a.severity,
            title: a.title,
            reason: a.reason,
            evidenceDetails: a.evidenceDetails,
            transactionIds: JSON.stringify(a.transactionIds),
            totalAmount: a.totalAmount,
            status: 'open',
          }))
        );
      }

      await recordAuditLog(
        user.id,
        'SEED_SAMPLE_STATEMENT',
        'statement',
        String(stmt.id),
        'User loaded sample Indian MSME statement (clearly marked Sample Demo).'
      );

      res.json({ ok: true, statementId: stmt.id });
    } catch (error: any) {
      console.error('Seed sample error:', error);
      res.status(500).json({ error: error.message || 'Failed to load sample dataset.' });
    }
  });

  // Create bank account
  app.post('/api/accounts', requireAuth, async (req: AuthRequest, res) => {
    try {
      const user = await getOrCreateUser(req.user!.uid, req.user!.email || '');
      const plan = getPlanConfig(user.plan);
      const existing = await db
        .select()
        .from(bankAccounts)
        .where(eq(bankAccounts.userId, user.id));

      if (
        plan.maxBankAccounts !== null &&
        existing.length >= plan.maxBankAccounts
      ) {
        return res.status(403).json({
          error: `Your ${plan.name} plan allows up to ${plan.maxBankAccounts} bank accounts. Upgrade your plan to add more.`,
        });
      }

      const { accountName, bankName, accountNumberMasked, accountType, ifscCode } =
        req.body || {};
      if (!accountName || !bankName) {
        return res
          .status(400)
          .json({ error: 'Account name and bank name are required.' });
      }

      // Enforce masking: keep only last 4 digits
      const rawDigits = String(accountNumberMasked || '0000').replace(/\D/g, '');
      const masked = `XXXX${rawDigits.slice(-4).padStart(4, '0')}`;

      const [created] = await db
        .insert(bankAccounts)
        .values({
          userId: user.id,
          accountName: String(accountName).trim(),
          bankName: String(bankName).trim(),
          accountNumberMasked: masked,
          accountType: String(accountType || 'Current'),
          ifscCode: String(ifscCode || '').toUpperCase().trim(),
        })
        .returning();

      await recordAuditLog(
        user.id,
        'CREATE_BANK_ACCOUNT',
        'bank_account',
        String(created.id),
        `Added bank account ${created.accountName} (${created.bankName} ${masked}).`
      );

      res.json({ account: created });
    } catch (error: any) {
      console.error('Create account error:', error);
      res.status(500).json({ error: error.message || 'Failed to add bank account.' });
    }
  });

  // Step 1 of Upload: Parse PDF / Scanned Images / Excel / CSV & return draft rows for user review before saving
  app.post(
    '/api/statements/parse',
    requireAuth,
    upload.fields([
      { name: 'file', maxCount: 1 },
      { name: 'files', maxCount: 10 },
    ]),
    async (req: AuthRequest, res) => {
      try {
        const user = await getOrCreateUser(req.user!.uid, req.user!.email || '');
        const plan = getPlanConfig(user.plan);
        if (
          plan.maxMonthlyStatements !== null &&
          user.monthlyUploadsUsed >= plan.maxMonthlyStatements
        ) {
          return res.status(403).json({
            error: `Monthly statement limit (${plan.maxMonthlyStatements}) reached on ${plan.name} plan. Please upgrade to continue uploading.`,
          });
        }

        const files = getUploadedFileArray(req);
        const bankHint = String(req.body?.bankHint || '');
        const parsed = await parseStatementFiles(files, bankHint);

        if (!parsed.transactions || parsed.transactions.length === 0) {
          return res.status(422).json({
            error:
              'Could not extract transaction rows from this file. Check that the document clearly shows Date, Narration/Particulars, Debit/Credit, and Balance columns.',
          });
        }

        res.json(parsed);
      } catch (error: any) {
        console.error('Statement parse error:', error);
        res.status(500).json({
          error:
            error.message ||
            'Failed to parse statement. Ensure the document is readable or try Excel/CSV.',
        });
      }
    }
  );

  // Step 2 of Upload: Confirm reviewed transactions -> AI Categorize -> Run Detective Engine -> Save to DB
  app.post('/api/statements/confirm', requireAuth, async (req: AuthRequest, res) => {
    try {
      const user = await getOrCreateUser(req.user!.uid, req.user!.email || '');
      const {
        bankAccountId,
        fileName,
        fileType,
        bankFormat,
        openingBalance,
        transactions: reviewedTxs,
      } = req.body || {};

      if (!Array.isArray(reviewedTxs) || reviewedTxs.length === 0) {
        return res.status(400).json({ error: 'At least one valid transaction is required.' });
      }

      // Resolve or auto-create bank account scoped to user
      let resolvedAccountId = Number(bankAccountId);
      if (resolvedAccountId) {
        const acctCheck = await db
          .select()
          .from(bankAccounts)
          .where(
            and(
              eq(bankAccounts.id, resolvedAccountId),
              eq(bankAccounts.userId, user.id)
            )
          )
          .limit(1);
        if (acctCheck.length === 0) {
          return res.status(404).json({ error: 'Selected bank account not found.' });
        }
      } else {
        const [newAcct] = await db
          .insert(bankAccounts)
          .values({
            userId: user.id,
            accountName: `${bankFormat || 'Business'} Primary Account`,
            bankName: bankFormat || 'Indian Bank',
            accountNumberMasked: 'XXXX0000',
            accountType: 'Current',
          })
          .returning();
        resolvedAccountId = newAcct.id;
      }

      const userRules = await db
        .select()
        .from(categorizationRules)
        .where(eq(categorizationRules.userId, user.id));

      const normalizedInput: ExtractedTransaction[] = reviewedTxs.map((t: any) => ({
        txDate: String(t.txDate || '').slice(0, 10),
        description: String(t.description || '').trim(),
        referenceNo: String(t.referenceNo || '').trim(),
        debit: Number(t.debit) || 0,
        credit: Number(t.credit) || 0,
        balance: Number(t.balance) || 0,
        category: t.category || 'Other Income & Expenses',
        counterparty: t.counterparty || 'Unassigned',
        isGstRelated: Boolean(t.isGstRelated),
        gstType: String(t.gstType || ''),
      }));

      // Run AI + Rule-memory classification
      const classified = await classifyTransactionsWithAI(
        normalizedInput,
        userRules.map((r) => ({
          id: r.id,
          keyword: r.keyword,
          category: r.category,
          counterparty: r.counterparty || '',
          isGstRelated: r.isGstRelated,
        }))
      );

      const sorted = [...classified].sort((a, b) =>
        a.txDate.localeCompare(b.txDate)
      );
      const totalCredits = Number(
        sorted.reduce((s, t) => s + t.credit, 0).toFixed(2)
      );
      const totalDebits = Number(
        sorted.reduce((s, t) => s + t.debit, 0).toFixed(2)
      );
      const openBal = Number(openingBalance) || 0;
      const closeBal = sorted[sorted.length - 1]?.balance ?? openBal + totalCredits - totalDebits;

      const [stmt] = await db
        .insert(statements)
        .values({
          userId: user.id,
          bankAccountId: resolvedAccountId,
          fileName: String(fileName || 'statement.csv'),
          fileType: String(fileType || 'csv'),
          bankFormat: String(bankFormat || 'Auto-Detected'),
          periodStart: sorted[0]?.txDate || '',
          periodEnd: sorted[sorted.length - 1]?.txDate || '',
          openingBalance: openBal,
          closingBalance: closeBal,
          totalCredits,
          totalDebits,
          transactionCount: sorted.length,
          isDemo: false,
          status: 'analyzed',
        })
        .returning();

      const insertedTxs = await db
        .insert(transactions)
        .values(
          sorted.map((t) => ({
            userId: user.id,
            statementId: stmt.id,
            bankAccountId: resolvedAccountId,
            txDate: t.txDate,
            description: t.description,
            referenceNo: t.referenceNo,
            debit: t.debit,
            credit: t.credit,
            balance: t.balance,
            category: t.category,
            counterparty: t.counterparty,
            isGstRelated: t.isGstRelated,
            gstType: t.gstType || '',
            confidence: t.confidence ?? 0.85,
            isReviewed: Boolean(t.isReviewed),
          }))
        )
        .returning();

      // Run Forensic Detective Engine
      const alerts = runDetectiveEngine(
        insertedTxs.map((t) => ({ ...t, gstType: t.gstType || '' }))
      );
      if (alerts.length > 0) {
        await db.insert(detectiveAlerts).values(
          alerts.map((a) => ({
            userId: user.id,
            statementId: stmt.id,
            alertType: a.alertType,
            severity: a.severity,
            title: a.title,
            reason: a.reason,
            evidenceDetails: a.evidenceDetails,
            transactionIds: JSON.stringify(a.transactionIds),
            totalAmount: a.totalAmount,
            status: 'open',
          }))
        );
      }

      // Increment user's monthly upload counter
      await db
        .update(users)
        .set({ monthlyUploadsUsed: user.monthlyUploadsUsed + 1 })
        .where(eq(users.id, user.id));

      await recordAuditLog(
        user.id,
        'ANALYZE_STATEMENT',
        'statement',
        String(stmt.id),
        `Analyzed ${stmt.fileName} (${sorted.length} transactions, ${alerts.length} detective alerts).`
      );

      res.json({ ok: true, statement: stmt, alertCount: alerts.length });
    } catch (error: any) {
      console.error('Statement confirm error:', error);
      res.status(500).json({ error: error.message || 'Failed to save and analyze statement.' });
    }
  });

  // Delete statement securely
  app.delete('/api/statements/:id', requireAuth, async (req: AuthRequest, res) => {
    try {
      const user = await getOrCreateUser(req.user!.uid, req.user!.email || '');
      const stmtId = Number(req.params.id);
      const deleted = await db
        .delete(statements)
        .where(and(eq(statements.id, stmtId), eq(statements.userId, user.id)))
        .returning();

      if (deleted.length === 0) {
        return res.status(404).json({ error: 'Statement not found.' });
      }

      await recordAuditLog(
        user.id,
        'SECURE_DELETE_STATEMENT',
        'statement',
        String(stmtId),
        `Securely wiped statement ${deleted[0].fileName} and all linked transactions/alerts.`
      );

      res.json({ ok: true });
    } catch (error: any) {
      console.error('Delete statement error:', error);
      res.status(500).json({ error: error.message || 'Failed to delete statement.' });
    }
  });

  // Update single transaction category/counterparty + optionally remember rule
  app.patch('/api/transactions/:id', requireAuth, async (req: AuthRequest, res) => {
    try {
      const user = await getOrCreateUser(req.user!.uid, req.user!.email || '');
      const txId = Number(req.params.id);
      const { category, counterparty, isGstRelated, rememberRule, ruleKeyword } =
        req.body || {};

      const [updated] = await db
        .update(transactions)
        .set({
          ...(category ? { category } : {}),
          ...(counterparty !== undefined ? { counterparty } : {}),
          ...(isGstRelated !== undefined ? { isGstRelated } : {}),
          isReviewed: true,
        })
        .where(and(eq(transactions.id, txId), eq(transactions.userId, user.id)))
        .returning();

      if (!updated) {
        return res.status(404).json({ error: 'Transaction not found.' });
      }

      // If rememberRule is true, save rule and retro-apply to user's matching transactions
      if (rememberRule && ruleKeyword && String(ruleKeyword).trim().length >= 3) {
        const kw = String(ruleKeyword).trim();
        await db.insert(categorizationRules).values({
          userId: user.id,
          keyword: kw,
          category: updated.category,
          counterparty: updated.counterparty,
          isGstRelated: updated.isGstRelated,
        });

        const allUserTxs = await db
          .select()
          .from(transactions)
          .where(eq(transactions.userId, user.id));

        const ruleObj = [
          {
            id: 0,
            keyword: kw,
            category: updated.category,
            counterparty: updated.counterparty,
            isGstRelated: updated.isGstRelated,
          },
        ];

        for (const t of allUserTxs) {
          if (t.id === updated.id) continue;
          const match = deterministicClassifyTransaction(
            {
              txDate: t.txDate,
              description: t.description,
              referenceNo: t.referenceNo,
              debit: t.debit,
              credit: t.credit,
              balance: t.balance,
              category: t.category,
              counterparty: t.counterparty,
              isGstRelated: t.isGstRelated,
            },
            ruleObj
          );
          if (match) {
            await db
              .update(transactions)
              .set({
                category: match.category,
                counterparty: match.counterparty,
                isGstRelated: match.isGstRelated,
                isReviewed: true,
              })
              .where(and(eq(transactions.id, t.id), eq(transactions.userId, user.id)));
          }
        }

        await recordAuditLog(
          user.id,
          'CREATE_CATEGORIZATION_RULE',
          'rule',
          kw,
          `Saved rule "${kw}" -> ${updated.category} (${updated.counterparty}).`
        );
      }

      res.json({ transaction: updated });
    } catch (error: any) {
      console.error('Update transaction error:', error);
      res.status(500).json({ error: error.message || 'Failed to update transaction.' });
    }
  });

  // Delete saved categorization rule
  app.delete('/api/rules/:id', requireAuth, async (req: AuthRequest, res) => {
    try {
      const user = await getOrCreateUser(req.user!.uid, req.user!.email || '');
      const ruleId = Number(req.params.id);
      await db
        .delete(categorizationRules)
        .where(
          and(
            eq(categorizationRules.id, ruleId),
            eq(categorizationRules.userId, user.id)
          )
        );
      res.json({ ok: true });
    } catch (error: any) {
      res.status(500).json({ error: error.message || 'Failed to delete rule.' });
    }
  });

  // Update alert status (verified / dismissed / open)
  app.patch('/api/alerts/:id', requireAuth, async (req: AuthRequest, res) => {
    try {
      const user = await getOrCreateUser(req.user!.uid, req.user!.email || '');
      const alertId = Number(req.params.id);
      const { status } = req.body || {};
      if (!['open', 'dismissed', 'verified'].includes(status)) {
        return res.status(400).json({ error: 'Invalid alert status.' });
      }
      const [updated] = await db
        .update(detectiveAlerts)
        .set({ status })
        .where(
          and(
            eq(detectiveAlerts.id, alertId),
            eq(detectiveAlerts.userId, user.id)
          )
        )
        .returning();

      if (!updated) {
        return res.status(404).json({ error: 'Alert not found.' });
      }

      await recordAuditLog(
        user.id,
        'UPDATE_ALERT_STATUS',
        'detective_alert',
        String(alertId),
        `Marked alert "${updated.title}" as ${status}.`
      );

      res.json({ alert: updated });
    } catch (error: any) {
      res.status(500).json({ error: error.message || 'Failed to update alert.' });
    }
  });

  // Bank Reconciliation (authenticated)
  app.post(
    '/api/reconcile',
    requireAuth,
    upload.single('file'),
    async (req: AuthRequest, res) => {
      try {
        const user = await getOrCreateUser(req.user!.uid, req.user!.email || '');
        const statementId = Number(req.body?.statementId);
        if (!statementId) {
          return res.status(400).json({ error: 'Please select a bank statement to reconcile.' });
        }

        const [stmt] = await db
          .select()
          .from(statements)
          .where(
            and(eq(statements.id, statementId), eq(statements.userId, user.id))
          )
          .limit(1);

        if (!stmt) {
          return res.status(404).json({ error: 'Statement not found.' });
        }

        const bankTxs = await db
          .select()
          .from(transactions)
          .where(
            and(
              eq(transactions.statementId, stmt.id),
              eq(transactions.userId, user.id)
            )
          )
          .orderBy(transactions.txDate, transactions.id);

        let ledgerEntries;
        let ledgerFileName = 'SAMPLE_Tally_Bank_Ledger.csv';
        if (req.file) {
          ledgerEntries = parseAccountingLedgerFile(
            req.file.buffer,
            req.file.originalname
          );
          ledgerFileName = req.file.originalname;
        } else if (stmt.isDemo) {
          ledgerEntries = getDemoAccountingLedger();
        } else {
          return res.status(400).json({
            error: 'Please upload an Excel (.xlsx) or CSV accounting ledger file.',
          });
        }

        const summary = reconcileBankAndLedger(
          stmt.id,
          ledgerFileName,
          bankTxs.map((t) => ({ ...t, gstType: t.gstType || '' })),
          ledgerEntries,
          stmt.closingBalance
        );

        const [saved] = await db
          .insert(reconciliations)
          .values({
            userId: user.id,
            statementId: stmt.id,
            ledgerFileName,
            matchedCount: summary.matched.length,
            unmatchedBankCount: summary.unmatchedBank.length,
            unmatchedLedgerCount: summary.unmatchedLedger.length,
            duplicateCandidateCount: summary.duplicateCandidates.length,
            discrepancyCount: summary.discrepancies.length,
            summaryJson: JSON.stringify(summary),
          })
          .returning();

        await recordAuditLog(
          user.id,
          'RUN_BANK_RECONCILIATION',
          'reconciliation',
          String(saved.id),
          `Reconciled ${stmt.fileName} vs ${ledgerFileName}: ${summary.matched.length} matched, ${summary.unmatchedBank.length} bank-only, ${summary.unmatchedLedger.length} books-only.`
        );

        res.json({ reconciliation: summary, record: saved });
      } catch (error: any) {
        console.error('Reconcile error:', error);
        res.status(500).json({ error: error.message || 'Bank reconciliation failed.' });
      }
    }
  );

  // Bilingual AI Financial Assistant (authenticated)
  app.post('/api/assistant/chat', requireAuth, async (req: AuthRequest, res) => {
    try {
      const user = await getOrCreateUser(req.user!.uid, req.user!.email || '');
      const plan = getPlanConfig(user.plan);
      if (
        plan.maxMonthlyAiQueries !== null &&
        user.monthlyAiQueriesUsed >= plan.maxMonthlyAiQueries
      ) {
        return res.status(403).json({
          error: `Monthly AI query limit (${plan.maxMonthlyAiQueries}) reached on ${plan.name} plan. Please upgrade to continue.`,
        });
      }

      const { question, history = [], statementId } = req.body || {};
      if (!question || typeof question !== 'string') {
        return res.status(400).json({ error: 'Question is required.' });
      }

      const stmtFilter = statementId
        ? and(
            eq(statements.userId, user.id),
            eq(statements.id, Number(statementId))
          )
        : eq(statements.userId, user.id);

      const userStatements = await db.select().from(statements).where(stmtFilter);
      const txFilter = statementId
        ? and(
            eq(transactions.userId, user.id),
            eq(transactions.statementId, Number(statementId))
          )
        : eq(transactions.userId, user.id);

      const userTxs = await db
        .select()
        .from(transactions)
        .where(txFilter)
        .orderBy(transactions.txDate, transactions.id);

      const alertFilter = statementId
        ? and(
            eq(detectiveAlerts.userId, user.id),
            eq(detectiveAlerts.statementId, Number(statementId))
          )
        : eq(detectiveAlerts.userId, user.id);

      const userAlerts = await db
        .select()
        .from(detectiveAlerts)
        .where(alertFilter);

      if (userTxs.length === 0) {
        return res.json({
          answer:
            'No uploaded bank statements found in your workspace yet. Please upload a PDF, Excel, or CSV bank statement (or load the sample dataset) so I can analyze your transactions.',
        });
      }

      const mappedTxs = userTxs.map((t) => ({ ...t, gstType: t.gstType || '' }));
      const summary = buildFinancialSummary(userStatements, mappedTxs);

      const answer = await answerFinancialQuestion({
        question,
        history,
        financialSummary: summary,
        transactions: mappedTxs,
        alerts: userAlerts,
      });

      await db
        .update(users)
        .set({ monthlyAiQueriesUsed: user.monthlyAiQueriesUsed + 1 })
        .where(eq(users.id, user.id));

      res.json({ answer });
    } catch (error: any) {
      console.error('Assistant error:', error);
      res.status(500).json({
        error:
          error.message ||
          'Failed to answer question. Please check GEMINI_API_KEY configuration.',
      });
    }
  });

  // Update subscription plan (configurable billing flow)
  app.post('/api/subscription', requireAuth, async (req: AuthRequest, res) => {
    try {
      const user = await getOrCreateUser(req.user!.uid, req.user!.email || '');
      const { plan } = req.body || {};
      if (!['starter', 'business', 'professional'].includes(plan)) {
        return res.status(400).json({ error: 'Invalid subscription plan.' });
      }

      const [updated] = await db
        .update(users)
        .set({ plan: plan as SubscriptionPlanId })
        .where(eq(users.id, user.id))
        .returning();

      await recordAuditLog(
        user.id,
        'CHANGE_SUBSCRIPTION_PLAN',
        'subscription',
        plan,
        `Updated subscription tier from ${user.plan} to ${plan}.`
      );

      res.json({ user: updated });
    } catch (error: any) {
      res.status(500).json({ error: error.message || 'Failed to update subscription.' });
    }
  });

  // Configure data retention policy & optionally purge expired statements
  app.post('/api/retention', requireAuth, async (req: AuthRequest, res) => {
    try {
      const user = await getOrCreateUser(req.user!.uid, req.user!.email || '');
      const days = Number(req.body?.retentionDays);
      if (![30, 90, 180, 365].includes(days)) {
        return res.status(400).json({ error: 'Retention must be 30, 90, 180, or 365 days.' });
      }

      const [updated] = await db
        .update(users)
        .set({ retentionDays: days })
        .where(eq(users.id, user.id))
        .returning();

      await recordAuditLog(
        user.id,
        'UPDATE_RETENTION_POLICY',
        'security',
        String(days),
        `Set configurable statement retention period to ${days} days.`
      );

      res.json({ user: updated });
    } catch (error: any) {
      res.status(500).json({ error: error.message || 'Failed to update retention policy.' });
    }
  });

  // API error handler (ensures Multer / upload limit errors return JSON rather than HTML)
  app.use((err: any, req: express.Request, res: express.Response, next: express.NextFunction) => {
    if (req.path.startsWith('/api/')) {
      console.error('API Error:', err);
      if (err?.code === 'LIMIT_FILE_SIZE') {
        return res.status(413).json({
          error: 'File is too large (max 20 MB per file). Please compress or split the statement.',
        });
      }
      if (err?.code === 'LIMIT_FILE_COUNT') {
        return res.status(400).json({
          error: 'Too many files selected (max 10 pages at once).',
        });
      }
      return res.status(err?.status || 500).json({
        error: err?.message || 'Internal server error.',
      });
    }
    next(err);
  });

  // Vite / static asset serving
  if (process.env.NODE_ENV !== 'production') {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distPath = path.resolve(__dirname, 'dist');
    app.use(express.static(distPath));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distPath, 'index.html'));
    });
  }

  const port = Number(process.env.PORT) || 3000;
  app.listen(port, '0.0.0.0', () => {
    console.log(`Bank Detective AI server running on http://0.0.0.0:${port}`);
  });
}

startServer();
