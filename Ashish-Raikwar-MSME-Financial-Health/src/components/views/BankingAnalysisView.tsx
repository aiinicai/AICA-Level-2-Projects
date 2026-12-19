import React, { useMemo, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertTriangle,
  Download,
  FileSpreadsheet,
  Landmark,
  Plus,
  Search,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-react';
import {
  BankAccount,
  BankAccountType,
  BankingAppraisalSummary,
  BankingDateFilter,
  BankingFilterMode,
  BankingThresholdConfig,
  BankingWorkspaceData,
  BankTransaction,
  BankTransactionCategory,
  BANK_TRANSACTION_CATEGORIES,
} from '../../types/banking';
import { CompanyProfile, DisplayUnit, FinancialStatement } from '../../types/financial';
import {
  analyzeCcOdAccounts,
  analyzeEmiConduct,
  buildFinancialBankReconciliation,
  computeBankingOverview,
  DEFAULT_BANKING_THRESHOLDS,
  evaluateBankingWarnings,
  filterTransactionsByScope,
  formatMonthLabel,
  generateRuleBasedBankingAppraisal,
  getAvailableMonths,
  getAvailableQuarters,
} from '../../engines/bankingAnalysisEngine';
import {
  autoMapBankColumns,
  BANK_CSV_FIELD_DEFS,
  BankImportValidationResult,
  buildAndValidateBankTransactions,
  buildBankStatementCsvTemplate,
  classifyNarration,
  downloadBankStatementExcelTemplate,
  maskAccountNumber,
  parseBankSpreadsheetFile,
  ParsedBankSheet,
  revalidateBankTransactions,
} from '../../engines/bankingClassificationEngine';
import {
  ExtractedBankStatementResult,
  requestAiBankClassification,
  requestBankingAppraisalNarrative,
  requestBankStatementExtraction,
} from '../../services/bankingAiService';
import {
  buildClassifiedTransactionsCsv,
  downloadBankingReportPdf,
} from '../../services/bankingReportService';
import { ServerHealthStatus } from '../../services/aiService';
import { triggerTextDownload } from '../../services/storageService';
import {
  formatCompactAxisINR,
  formatDateIN,
  formatINR,
  formatPercent,
  parseStrictNumber,
  sanitizeText,
  UNIT_LABEL,
} from '../../utils/formatters';
import { ConfirmModal, RiskBadge, SectionHeader } from '../shared/RiskBadge';

type BankingTab =
  | 'overview'
  | 'accounts'
  | 'transactions'
  | 'conduct'
  | 'warnings'
  | 'appraisal';

const TAB_ITEMS: Array<{ id: BankingTab; label: string }> = [
  { id: 'overview', label: 'Overview & Trends' },
  { id: 'accounts', label: 'Accounts & Upload' },
  { id: 'transactions', label: 'Transactions & Categories' },
  { id: 'conduct', label: 'EMI & CC/OD Conduct' },
  { id: 'warnings', label: 'Warnings & Reconciliation' },
  { id: 'appraisal', label: 'Appraisal & Exports' },
];

export function BankingAnalysisView({
  profile,
  banking,
  currentStmt,
  previousStmt,
  unit,
  serverHealth,
  onSaveBanking,
}: {
  profile: CompanyProfile;
  banking: BankingWorkspaceData;
  currentStmt: FinancialStatement | null;
  previousStmt: FinancialStatement | null;
  unit: DisplayUnit;
  serverHealth: ServerHealthStatus;
  onSaveBanking: (next: BankingWorkspaceData) => void;
}) {
  const [tab, setTab] = useState<BankingTab>('overview');
  const [selectedAccountId, setSelectedAccountId] = useState<string>('all');
  const [dateFilter, setDateFilter] = useState<BankingDateFilter>({ mode: 'all' });
  const [statusMessage, setStatusMessage] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  // Account form & delete modal
  const [showAccountForm, setShowAccountForm] = useState(false);
  const [editingAccountId, setEditingAccountId] = useState<string | null>(null);
  const [accBankName, setAccBankName] = useState('');
  const [accBranchName, setAccBranchName] = useState('');
  const [accType, setAccType] = useState<BankAccountType>('Current');
  const [accRawNumber, setAccRawNumber] = useState('');
  const [accSanctioned, setAccSanctioned] = useState('');
  const [accDrawingPower, setAccDrawingPower] = useState('');
  const [accOpeningBal, setAccOpeningBal] = useState('');
  const [accNotes, setAccNotes] = useState('');
  const [deleteTargetAccount, setDeleteTargetAccount] = useState<BankAccount | null>(null);

  // Upload CSV/Excel state
  const [uploadAccountId, setUploadAccountId] = useState<string>(banking.accounts[0]?.id ?? '');
  const [parsedSheet, setParsedSheet] = useState<ParsedBankSheet | null>(null);
  const [columnMapping, setColumnMapping] = useState<Record<string, string>>({});
  const [importValidation, setImportValidation] = useState<BankImportValidationResult | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  // Optional PDF/Image OCR state
  const [ocrFile, setOcrFile] = useState<File | null>(null);
  const [ocrConsent, setOcrConsent] = useState(false);
  const [ocrLoading, setOcrLoading] = useState(false);
  const [ocrError, setOcrError] = useState<string | null>(null);
  const [ocrResult, setOcrResult] = useState<ExtractedBankStatementResult | null>(null);

  // Transactions tab filters & manual add
  const [txnSearch, setTxnSearch] = useState('');
  const [txnCategoryFilter, setTxnCategoryFilter] = useState<string>('all');
  const [txnFlagFilter, setTxnFlagFilter] = useState<'all' | 'review' | 'returns' | 'own' | 'penal'>('all');
  const [showAddTxn, setShowAddTxn] = useState(false);
  const [newTxnDate, setNewTxnDate] = useState(profile.analysisDate || '2026-03-31');
  const [newTxnAccountId, setNewTxnAccountId] = useState(banking.accounts[0]?.id ?? '');
  const [newTxnNarration, setNewTxnNarration] = useState('');
  const [newTxnDebit, setNewTxnDebit] = useState('');
  const [newTxnCredit, setNewTxnCredit] = useState('');
  const [newTxnBalance, setNewTxnBalance] = useState('');
  const [newTxnRef, setNewTxnRef] = useState('');

  // Optional AI classification state
  const [aiClassifyConsent, setAiClassifyConsent] = useState(false);
  const [aiClassifyLoading, setAiClassifyLoading] = useState(false);
  const [aiClassifyError, setAiClassifyError] = useState<string | null>(null);

  // Optional AI Appraisal state
  const [appraisalConsent, setAppraisalConsent] = useState(false);
  const [appraisalLoading, setAppraisalLoading] = useState(false);
  const [appraisalError, setAppraisalError] = useState<string | null>(null);

  const flash = (text: string, type: 'ok' | 'err' = 'ok') => {
    setStatusMessage({ text, type });
    setTimeout(() => setStatusMessage(null), 4500);
  };

  const effectiveAccountId =
    selectedAccountId === 'all' || banking.accounts.some((a) => a.id === selectedAccountId)
      ? selectedAccountId
      : 'all';

  const effectiveUploadAccountId =
    uploadAccountId && banking.accounts.some((a) => a.id === uploadAccountId)
      ? uploadAccountId
      : banking.accounts[0]?.id ?? '';

  const availableMonths = useMemo(
    () => getAvailableMonths(banking.transactions),
    [banking.transactions]
  );
  const availableQuarters = useMemo(
    () => getAvailableQuarters(banking.transactions),
    [banking.transactions]
  );

  const filteredTxns = useMemo(
    () => filterTransactionsByScope(banking.transactions, effectiveAccountId, dateFilter),
    [banking.transactions, effectiveAccountId, dateFilter]
  );

  const overview = useMemo(
    () => computeBankingOverview(banking.accounts, banking.transactions, effectiveAccountId, dateFilter),
    [banking.accounts, banking.transactions, effectiveAccountId, dateFilter]
  );

  const emiSummary = useMemo(() => analyzeEmiConduct(filteredTxns), [filteredTxns]);

  const ccOdAccounts = useMemo(
    () =>
      analyzeCcOdAccounts(
        effectiveAccountId === 'all'
          ? banking.accounts
          : banking.accounts.filter((a) => a.id === effectiveAccountId),
        banking.transactions,
        dateFilter,
        banking.thresholds
      ),
    [banking.accounts, banking.transactions, effectiveAccountId, dateFilter, banking.thresholds]
  );

  const bankWarnings = useMemo(
    () =>
      evaluateBankingWarnings(
        overview,
        emiSummary,
        ccOdAccounts,
        filteredTxns,
        banking.thresholds,
        unit
      ),
    [overview, emiSummary, ccOdAccounts, filteredTxns, banking.thresholds, unit]
  );

  const reconciliation = useMemo(
    () =>
      buildFinancialBankReconciliation(
        currentStmt,
        previousStmt,
        overview,
        filteredTxns,
        banking.accounts.length
      ),
    [currentStmt, previousStmt, overview, filteredTxns, banking.accounts.length]
  );

  const ruleBasedSummary = useMemo(
    () =>
      generateRuleBasedBankingAppraisal({
        profile,
        accounts: banking.accounts,
        overview,
        emi: emiSummary,
        ccOdList: ccOdAccounts,
        warnings: bankWarnings,
        reconciliation,
        unit,
      }),
    [profile, banking.accounts, overview, emiSummary, ccOdAccounts, bankWarnings, reconciliation, unit]
  );

  const activeSummary: BankingAppraisalSummary =
    banking.lastAppraisalSummary &&
    banking.lastAppraisalSummary.periodLabel === ruleBasedSummary.periodLabel
      ? banking.lastAppraisalSummary
      : ruleBasedSummary;

  const accountMap = useMemo(
    () => new Map(banking.accounts.map((a) => [a.id, a])),
    [banking.accounts]
  );

  const visibleTxns = useMemo(() => {
    const q = txnSearch.trim().toLowerCase();
    return filteredTxns.filter((t) => {
      if (txnCategoryFilter !== 'all' && t.category !== txnCategoryFilter) return false;
      if (txnFlagFilter === 'review' && !t.needsReview) return false;
      if (txnFlagFilter === 'returns' && !t.isReturnOrBounce && !t.isSuspectedEmiReturn) return false;
      if (txnFlagFilter === 'own' && !t.isOwnAccountTransfer && t.category !== 'Own Account Transfer') return false;
      if (txnFlagFilter === 'penal' && !t.isPenalCharge) return false;
      if (q) {
        const hay = `${t.narration} ${t.referenceNumber} ${t.category} ${t.transactionDate}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [filteredTxns, txnSearch, txnCategoryFilter, txnFlagFilter]);

  const warningCounts = useMemo(
    () => ({
      red: bankWarnings.filter((w) => w.level === 'RED').length,
      amber: bankWarnings.filter((w) => w.level === 'AMBER').length,
      green: bankWarnings.filter((w) => w.level === 'GREEN').length,
    }),
    [bankWarnings]
  );

  // Account CRUD handlers
  const resetAccountForm = () => {
    setShowAccountForm(false);
    setEditingAccountId(null);
    setAccBankName('');
    setAccBranchName('');
    setAccType('Current');
    setAccRawNumber('');
    setAccSanctioned('');
    setAccDrawingPower('');
    setAccOpeningBal('');
    setAccNotes('');
  };

  const openEditAccount = (acc: BankAccount) => {
    setEditingAccountId(acc.id);
    setAccBankName(acc.bankName);
    setAccBranchName(acc.branchName ?? '');
    setAccType(acc.accountType);
    setAccRawNumber(acc.accountLast4);
    setAccSanctioned(acc.sanctionedLimit !== null ? String(acc.sanctionedLimit) : '');
    setAccDrawingPower(acc.drawingPower !== null ? String(acc.drawingPower) : '');
    setAccOpeningBal(acc.openingBalanceDeclared !== null ? String(acc.openingBalanceDeclared) : '');
    setAccNotes(acc.notes ?? '');
    setShowAccountForm(true);
  };

  const handleSaveAccount = (e: React.FormEvent) => {
    e.preventDefault();
    const bankName = sanitizeText(accBankName, 100);
    if (!bankName) {
      flash('Bank name is required.', 'err');
      return;
    }
    const { masked, last4 } = maskAccountNumber(accRawNumber);
    const now = new Date().toISOString();
    const sanctionedLimit =
      accType === 'CC' || accType === 'OD' ? parseStrictNumber(accSanctioned) : null;
    const drawingPower =
      accType === 'CC' || accType === 'OD' ? parseStrictNumber(accDrawingPower) : null;
    const openingBalanceDeclared = parseStrictNumber(accOpeningBal);

    if (editingAccountId) {
      const nextAccounts = banking.accounts.map((a) =>
        a.id === editingAccountId
          ? {
              ...a,
              bankName,
              branchName: sanitizeText(accBranchName, 120) || undefined,
              accountType: accType,
              accountNumberMasked: accRawNumber.trim() ? masked : a.accountNumberMasked,
              accountLast4: accRawNumber.trim() ? last4 : a.accountLast4,
              sanctionedLimit,
              drawingPower,
              openingBalanceDeclared,
              notes: sanitizeText(accNotes, 240) || undefined,
              updatedAt: now,
            }
          : a
      );
      onSaveBanking({ ...banking, accounts: nextAccounts });
      flash(`Updated bank account ${bankName}.`);
    } else {
      const newAcc: BankAccount = {
        id: `bank-${Date.now()}`,
        bankName,
        branchName: sanitizeText(accBranchName, 120) || undefined,
        accountType: accType,
        accountNumberMasked: masked,
        accountLast4: last4,
        statementFrom: profile.analysisDate || now.slice(0, 10),
        statementTo: profile.analysisDate || now.slice(0, 10),
        sanctionedLimit,
        drawingPower,
        openingBalanceDeclared,
        closingBalanceDeclared: null,
        notes: sanitizeText(accNotes, 240) || undefined,
        createdAt: now,
        updatedAt: now,
      };
      onSaveBanking({ ...banking, accounts: [...banking.accounts, newAcc] });
      setUploadAccountId(newAcc.id);
      setNewTxnAccountId(newAcc.id);
      flash(`Added ${bankName} (${accType}, ${masked}).`);
    }
    resetAccountForm();
  };

  const confirmDeleteAccount = () => {
    if (!deleteTargetAccount) return;
    const nextAccounts = banking.accounts.filter((a) => a.id !== deleteTargetAccount.id);
    const nextTxns = banking.transactions.filter((t) => t.accountId !== deleteTargetAccount.id);
    onSaveBanking({ ...banking, accounts: nextAccounts, transactions: nextTxns });
    if (selectedAccountId === deleteTargetAccount.id) setSelectedAccountId('all');
    flash(`Removed ${deleteTargetAccount.bankName} and its linked transactions.`);
    setDeleteTargetAccount(null);
  };

  // CSV / Excel upload handlers
  const handleBankFileUpload = async (file: File | undefined) => {
    if (!file) return;
    const targetAcc = banking.accounts.find((a) => a.id === effectiveUploadAccountId);
    if (!targetAcc) {
      setUploadError('Please create or select a bank account first before uploading a statement.');
      return;
    }
    setUploadError(null);
    setImportValidation(null);
    try {
      const parsed = await parseBankSpreadsheetFile(file);
      const autoMap = autoMapBankColumns(parsed.headers);
      setParsedSheet(parsed);
      setColumnMapping(autoMap);
      const src = file.name.toLowerCase().endsWith('.csv') ? 'csv' : 'excel';
      const existing = banking.transactions.filter((t) => t.accountId === targetAcc.id);
      const res = buildAndValidateBankTransactions(parsed.rows, autoMap, targetAcc, existing, src, {
        companyName: profile.name,
        knownAccountLast4s: banking.accounts.map((a) => a.accountLast4),
      });
      setImportValidation(res);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Unable to parse bank statement file.');
      setParsedSheet(null);
    }
  };

  const rerunBankMapping = (nextMapping: Record<string, string>) => {
    setColumnMapping(nextMapping);
    const targetAcc = banking.accounts.find((a) => a.id === effectiveUploadAccountId);
    if (!parsedSheet || !targetAcc) return;
    const existing = banking.transactions.filter((t) => t.accountId === targetAcc.id);
    setImportValidation(
      buildAndValidateBankTransactions(parsedSheet.rows, nextMapping, targetAcc, existing, 'csv', {
        companyName: profile.name,
        knownAccountLast4s: banking.accounts.map((a) => a.accountLast4),
      })
    );
  };

  const commitImportedBankTxns = () => {
    if (!importValidation || importValidation.transactions.length === 0) return;
    const targetAcc = banking.accounts.find((a) => a.id === effectiveUploadAccountId);
    if (!targetAcc) return;

    const mergedTxns = [...banking.transactions, ...importValidation.transactions];
    const accDates = mergedTxns
      .filter((t) => t.accountId === targetAcc.id)
      .map((t) => t.transactionDate)
      .sort();
    const nextAccounts = banking.accounts.map((a) =>
      a.id === targetAcc.id
        ? {
            ...a,
            statementFrom: accDates[0] ?? a.statementFrom,
            statementTo: accDates[accDates.length - 1] ?? a.statementTo,
            closingBalanceDeclared:
              importValidation.reconciliation.statedLastBalance ?? a.closingBalanceDeclared,
            updatedAt: new Date().toISOString(),
          }
        : a
    );
    onSaveBanking({ ...banking, accounts: nextAccounts, transactions: mergedTxns });
    flash(
      `Imported ${importValidation.transactions.length} transaction(s) into ${targetAcc.bankName}.`
    );
    setParsedSheet(null);
    setImportValidation(null);
    setTab('transactions');
  };

  // Optional OCR extraction
  const handleRunOcr = async () => {
    if (!ocrFile || !ocrConsent) return;
    setOcrLoading(true);
    setOcrError(null);
    setOcrResult(null);
    try {
      const res = await requestBankStatementExtraction({
        file: ocrFile,
        userConsentConfirmed: ocrConsent,
      });
      setOcrResult(res);
    } catch (err) {
      setOcrError(err instanceof Error ? err.message : 'Statement extraction failed.');
    } finally {
      setOcrLoading(false);
    }
  };

  const commitOcrTransactions = () => {
    if (!ocrResult || ocrResult.transactions.length === 0) return;
    const targetAcc = banking.accounts.find((a) => a.id === effectiveUploadAccountId);
    if (!targetAcc) {
      setOcrError('Please select a target bank account first.');
      return;
    }
    const ts = Date.now();
    const context = {
      companyName: profile.name,
      knownAccountLast4s: banking.accounts.map((a) => a.accountLast4),
    };
    const newTxns: BankTransaction[] = ocrResult.transactions.map((row, idx) => {
      const cls = classifyNarration(row.narration, row.debit, row.credit, context);
      return {
        id: `ocr-${targetAcc.id}-${ts}-${idx}`,
        accountId: targetAcc.id,
        transactionDate: row.transactionDate,
        valueDate: row.valueDate ?? null,
        narration: sanitizeText(row.narration, 300),
        debit: row.debit,
        credit: row.credit,
        closingBalance: row.closingBalance,
        referenceNumber: sanitizeText(row.referenceNumber ?? '', 80),
        category: cls.category,
        confidence: row.confidence === 'low' ? 'low' : cls.confidence,
        classificationSource: 'rule',
        classificationReason: `OCR extracted (${row.confidence} confidence). ${cls.reason}`,
        isOwnAccountTransfer: cls.isOwnAccountTransfer,
        isSuspectedEmiReturn: cls.isSuspectedEmiReturn,
        isReturnOrBounce: cls.isReturnOrBounce,
        isPenalCharge: cls.isPenalCharge,
        needsReview: row.confidence === 'low' || cls.needsReview,
        importSource: 'pdf-ocr',
      };
    });
    const existing = banking.transactions.filter((t) => t.accountId === targetAcc.id);
    const validation = revalidateBankTransactions(
      newTxns,
      existing,
      targetAcc.openingBalanceDeclared,
      ocrResult.detectedClosingBalance ?? targetAcc.closingBalanceDeclared
    );
    setImportValidation(validation);
    setParsedSheet({
      headers: ['OCR Extracted'],
      rows: [],
      sheetName: ocrFile?.name ?? 'PDF/Image OCR',
    });
    setOcrResult(null);
    setOcrFile(null);
    setOcrConsent(false);
    flash('Loaded extracted OCR rows into the validation preview. Review before saving.');
  };

  // Manual category override
  const updateTransactionCategory = (txnId: string, nextCategory: BankTransactionCategory) => {
    const nextTxns = banking.transactions.map((t) =>
      t.id === txnId
        ? {
            ...t,
            category: nextCategory,
            isOwnAccountTransfer: nextCategory === 'Own Account Transfer',
            confidence: 'high' as const,
            classificationSource: 'manual' as const,
            classificationReason: 'Manually classified by analyst.',
            needsReview: false,
          }
        : t
    );
    onSaveBanking({ ...banking, transactions: nextTxns });
  };

  const deleteTransaction = (txnId: string) => {
    onSaveBanking({
      ...banking,
      transactions: banking.transactions.filter((t) => t.id !== txnId),
    });
  };

  const handleAddManualTxn = (e: React.FormEvent) => {
    e.preventDefault();
    const targetAccId = newTxnAccountId || banking.accounts[0]?.id;
    if (!targetAccId) {
      flash('Create a bank account first.', 'err');
      return;
    }
    const debit = parseStrictNumber(newTxnDebit);
    const credit = parseStrictNumber(newTxnCredit);
    if ((debit ?? 0) <= 0 && (credit ?? 0) <= 0) {
      flash('Enter a positive Debit or Credit amount.', 'err');
      return;
    }
    const narration = sanitizeText(newTxnNarration, 300);
    if (!narration) {
      flash('Narration is required.', 'err');
      return;
    }
    const cls = classifyNarration(narration, debit, credit, {
      companyName: profile.name,
      knownAccountLast4s: banking.accounts.map((a) => a.accountLast4),
    });
    const nextTxn: BankTransaction = {
      id: `bman-${Date.now()}`,
      accountId: targetAccId,
      transactionDate: newTxnDate,
      valueDate: newTxnDate,
      narration,
      debit: debit && debit > 0 ? debit : null,
      credit: credit && credit > 0 ? credit : null,
      closingBalance: parseStrictNumber(newTxnBalance),
      referenceNumber: sanitizeText(newTxnRef, 80),
      category: cls.category,
      confidence: cls.confidence,
      classificationSource: 'rule',
      classificationReason: cls.reason,
      isOwnAccountTransfer: cls.isOwnAccountTransfer,
      isSuspectedEmiReturn: cls.isSuspectedEmiReturn,
      isReturnOrBounce: cls.isReturnOrBounce,
      isPenalCharge: cls.isPenalCharge,
      needsReview: cls.needsReview,
      importSource: 'manual',
    };
    onSaveBanking({ ...banking, transactions: [...banking.transactions, nextTxn] });
    setNewTxnNarration('');
    setNewTxnDebit('');
    setNewTxnCredit('');
    setNewTxnBalance('');
    setNewTxnRef('');
    setShowAddTxn(false);
    flash('Added manual transaction.');
  };

  // Optional AI Classification
  const handleRunAiClassify = async () => {
    const candidates = visibleTxns
      .filter((t) => t.category === 'Unclassified' || t.needsReview)
      .slice(0, 60);
    if (candidates.length === 0) {
      flash('No unclassified or review-flagged transactions in the current filter.', 'err');
      return;
    }
    setAiClassifyLoading(true);
    setAiClassifyError(null);
    try {
      const suggestions = await requestAiBankClassification({
        transactions: candidates.map((c) => ({
          id: c.id,
          narration: c.narration,
          debit: c.debit,
          credit: c.credit,
        })),
        userConsentConfirmed: aiClassifyConsent,
      });
      const sugMap = new Map(suggestions.map((s) => [s.id, s]));
      const nextTxns = banking.transactions.map((t) => {
        const s = sugMap.get(t.id);
        if (!s) return t;
        return {
          ...t,
          category: s.category,
          confidence: s.confidence,
          classificationSource: 'ai' as const,
          classificationReason: s.reason,
          isOwnAccountTransfer: s.category === 'Own Account Transfer',
          needsReview: s.confidence === 'low' || s.category === 'Unclassified',
        };
      });
      onSaveBanking({ ...banking, transactions: nextTxns });
      flash(`Updated ${suggestions.length} transaction(s) with AI category suggestions.`);
    } catch (err) {
      setAiClassifyError(err instanceof Error ? err.message : 'AI classification failed.');
    } finally {
      setAiClassifyLoading(false);
    }
  };

  // Optional AI Banking Appraisal
  const handleGenerateAiAppraisal = async () => {
    setAppraisalLoading(true);
    setAppraisalError(null);
    try {
      const facts = {
        overview: {
          accountCount: overview.accountCount,
          transactionCount: overview.transactionCount,
          externalCredits: formatINR(overview.externalCredits, unit),
          externalDebits: formatINR(overview.externalDebits, unit),
          ownAccountTransfersExcluded: formatINR(overview.ownAccountTransfersExcluded, unit),
          netCashMovement: formatINR(overview.netCashMovement, unit),
          openingBalance: formatINR(overview.openingBalance, unit),
          closingBalance: formatINR(overview.closingBalance, unit),
          averageMonthlyBalance: formatINR(overview.averageMonthlyBalance, unit),
          lowestBalance: formatINR(overview.lowestBalance, unit),
          identifiedCustomerReceipts: formatINR(overview.identifiedBusinessReceipts, unit),
          unclassifiedCount: overview.unclassifiedCount,
        },
        emi: {
          identifiedEmiCount: emiSummary.identifiedEmiCount,
          identifiedEmiAmount: formatINR(emiSummary.identifiedEmiAmount, unit),
          suspectedReturnCount: emiSummary.suspectedReturnCount,
          penalChargeCount: emiSummary.penalChargeCount,
          penalChargeAmount: formatINR(emiSummary.penalChargeAmount, unit),
        },
        ccOd: ccOdAccounts.map((c) => ({
          bankName: c.bankName,
          effectiveLimit: formatINR(c.effectiveLimit, unit),
          avgUtilPct: formatPercent(c.averageUtilisationPct, 1),
          peakUtilPct: formatPercent(c.peakUtilisationPct, 1),
          daysAboveLimit: c.daysAboveEffectiveLimit,
          interestDebits: formatINR(c.interestDebits, unit),
        })),
        warnings: bankWarnings.map((w) => ({
          rule: w.ruleName,
          level: w.level,
          observation: w.observation,
        })),
        reconciliation: {
          fy: reconciliation.financialYear,
          reportedRevenue: formatINR(reconciliation.reportedRevenue, unit),
          customerReceipts: formatINR(reconciliation.identifiedCustomerReceipts, unit),
          expectedCashExGst: formatINR(reconciliation.expectedCashFromSalesExGst, unit),
          gstPaidInBank: formatINR(reconciliation.gstPaidInBank, unit),
        },
      };
      const aiSummary = await requestBankingAppraisalNarrative({
        companyName: profile.name,
        periodLabel: ruleBasedSummary.periodLabel,
        unitLabel: UNIT_LABEL[unit],
        facts,
        userConsentConfirmed: appraisalConsent,
      });
      onSaveBanking({ ...banking, lastAppraisalSummary: aiSummary });
      flash('Generated AI banking conduct appraisal summary.');
    } catch (err) {
      setAppraisalError(err instanceof Error ? err.message : 'AI appraisal failed.');
    } finally {
      setAppraisalLoading(false);
    }
  };

  const handleExportCsv = () => {
    const csv = buildClassifiedTransactionsCsv(banking.accounts, filteredTxns);
    const slug = profile.name.replace(/[^a-z0-9]+/gi, '_').slice(0, 36);
    triggerTextDownload(csv, `${slug}_Classified_Bank_Transactions.csv`, 'text/csv;charset=utf-8');
    flash('Exported classified bank transactions CSV.');
  };

  const handleExportPdf = () => {
    downloadBankingReportPdf({
      profile,
      accounts: banking.accounts,
      transactions: filteredTxns,
      overview,
      emi: emiSummary,
      ccOdList: ccOdAccounts,
      warnings: bankWarnings,
      reconciliation,
      summary: activeSummary,
      unit,
    });
    flash('Downloaded Banking Analysis PDF report.');
  };

  const updateThreshold = (key: keyof BankingThresholdConfig, raw: string) => {
    const val = parseStrictNumber(raw);
    if (val === null) return;
    onSaveBanking({
      ...banking,
      thresholds: { ...banking.thresholds, [key]: val },
    });
  };

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Banking Analysis & Account Conduct"
        subtitle={`${profile.name} · ${banking.accounts.length} account(s) · ${overview.transactionCount} transaction(s) in scope · Units in ${UNIT_LABEL[unit]}`}
        action={
          <>
            <button
              type="button"
              onClick={handleExportCsv}
              disabled={filteredTxns.length === 0}
              className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 disabled:opacity-40 cursor-pointer whitespace-nowrap"
            >
              <Download className="w-3.5 h-3.5" />
              Export CSV
            </button>
            <button
              type="button"
              onClick={handleExportPdf}
              disabled={banking.accounts.length === 0}
              className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] disabled:opacity-40 cursor-pointer whitespace-nowrap"
            >
              <FileSpreadsheet className="w-3.5 h-3.5" />
              Download PDF Report
            </button>
          </>
        }
      />

      {statusMessage && (
        <div
          className={`px-4 py-2.5 text-sm border rounded-md ${
            statusMessage.type === 'ok'
              ? 'bg-[#F0FDF4] border-[#BBF7D0] text-[#15803D]'
              : 'bg-[#FEF2F2] border-[#FECACA] text-[#B91C1C]'
          }`}
        >
          {statusMessage.text}
        </div>
      )}

      {/* Global Banking Scope Bar */}
      <div className="bg-white border border-slate-200 rounded-lg p-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex items-center gap-1.5">
            <label htmlFor="bank-acc-filter" className="text-xs font-medium text-slate-600">
              Account
            </label>
            <select
              id="bank-acc-filter"
              value={effectiveAccountId}
              onChange={(e) => setSelectedAccountId(e.target.value)}
              className="text-xs font-medium text-slate-900 bg-white border border-slate-300 rounded-md px-2.5 py-1.5"
            >
              <option value="all">All Accounts ({banking.accounts.length})</option>
              {banking.accounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.bankName} · {a.accountType} ({a.accountNumberMasked})
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-1.5">
            <label htmlFor="bank-period-mode" className="text-xs font-medium text-slate-600">
              Period
            </label>
            <select
              id="bank-period-mode"
              value={dateFilter.mode}
              onChange={(e) => {
                const mode = e.target.value as BankingFilterMode;
                setDateFilter({
                  mode,
                  selectedMonth: mode === 'monthly' ? availableMonths.at(-1) : undefined,
                  selectedQuarter: mode === 'quarterly' ? availableQuarters.at(-1) : undefined,
                  customFrom: mode === 'custom' ? overview.dateFrom ?? '' : undefined,
                  customTo: mode === 'custom' ? overview.dateTo ?? '' : undefined,
                });
              }}
              className="text-xs font-medium text-slate-900 bg-white border border-slate-300 rounded-md px-2.5 py-1.5"
            >
              <option value="all">Full Statement Period</option>
              <option value="monthly">Monthly</option>
              <option value="quarterly">Quarterly</option>
              <option value="custom">Custom Range</option>
            </select>
          </div>

          {dateFilter.mode === 'monthly' && (
            <select
              aria-label="Select month"
              value={dateFilter.selectedMonth ?? ''}
              onChange={(e) => setDateFilter({ ...dateFilter, selectedMonth: e.target.value })}
              className="text-xs text-slate-800 bg-white border border-slate-300 rounded-md px-2.5 py-1.5"
            >
              {availableMonths.map((m) => (
                <option key={m} value={m}>{formatMonthLabel(m)}</option>
              ))}
            </select>
          )}

          {dateFilter.mode === 'quarterly' && (
            <select
              aria-label="Select quarter"
              value={dateFilter.selectedQuarter ?? ''}
              onChange={(e) => setDateFilter({ ...dateFilter, selectedQuarter: e.target.value })}
              className="text-xs text-slate-800 bg-white border border-slate-300 rounded-md px-2.5 py-1.5"
            >
              {availableQuarters.map((q) => (
                <option key={q} value={q}>{q}</option>
              ))}
            </select>
          )}

          {dateFilter.mode === 'custom' && (
            <div className="flex items-center gap-1.5">
              <input
                type="date"
                aria-label="From date"
                value={dateFilter.customFrom ?? ''}
                onChange={(e) => setDateFilter({ ...dateFilter, customFrom: e.target.value })}
                className="text-xs border border-slate-300 rounded-md px-2 py-1"
              />
              <span className="text-xs text-slate-400">to</span>
              <input
                type="date"
                aria-label="To date"
                value={dateFilter.customTo ?? ''}
                onChange={(e) => setDateFilter({ ...dateFilter, customTo: e.target.value })}
                className="text-xs border border-slate-300 rounded-md px-2 py-1"
              />
            </div>
          )}
        </div>

        <div className="text-xs text-slate-600 font-num">
          {overview.dateFrom && overview.dateTo
            ? `${formatDateIN(overview.dateFrom)} – ${formatDateIN(overview.dateTo)}`
            : 'No statements loaded'}
          {' · '}
          <span className="text-[#B91C1C] font-semibold">{warningCounts.red} High</span>
          {' · '}
          <span className="text-[#B45309] font-semibold">{warningCounts.amber} Review</span>
          {' · '}
          <span className="text-[#15803D] font-semibold">{warningCounts.green} Healthy</span>
        </div>
      </div>

      {/* Sub-navigation Tabs */}
      <div className="flex flex-wrap items-center gap-1 p-1 bg-slate-200/70 rounded-lg" role="tablist">
        {TAB_ITEMS.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={tab === item.id}
            onClick={() => setTab(item.id)}
            className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors cursor-pointer whitespace-nowrap ${
              tab === item.id
                ? 'bg-white text-slate-900 shadow-xs'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>

      {/* TAB 1: Overview & Trends */}
      {tab === 'overview' && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {[
              {
                label: 'External Credits (Excl. Own)',
                value: formatINR(overview.externalCredits, unit),
                sub: `Own transfers excl.: ${formatINR(overview.ownAccountTransfersExcluded, unit)}`,
              },
              {
                label: 'External Debits (Excl. Own)',
                value: formatINR(overview.externalDebits, unit),
                sub: `Net movement: ${formatINR(overview.netCashMovement, unit)}`,
                tone: overview.netCashMovement < 0 ? 'text-[#B91C1C]' : 'text-[#15803D]',
              },
              {
                label: 'Identified Customer Receipts',
                value: formatINR(overview.identifiedBusinessReceipts, unit),
                sub: `FY ${reconciliation.financialYear} Rev: ${formatINR(reconciliation.reportedRevenue, unit)}`,
              },
              {
                label: 'Closing / Avg Monthly Balance',
                value: formatINR(overview.closingBalance, unit),
                sub: `Avg monthly: ${formatINR(overview.averageMonthlyBalance, unit)}`,
                tone: (overview.closingBalance ?? 0) < 0 ? 'text-[#B91C1C]' : 'text-slate-900',
              },
              {
                label: 'Opening Balance',
                value: formatINR(overview.openingBalance, unit),
                sub: `Range: ${formatINR(overview.lowestBalance, unit)} to ${formatINR(overview.highestBalance, unit)}`,
              },
              {
                label: 'Avg Daily Closing Balance',
                value: overview.dailyBalanceAvailable
                  ? formatINR(overview.averageDailyClosingBalance, unit)
                  : 'Insufficient Data',
                sub: overview.dailyBalanceAvailable ? 'Daily carry-forward series' : 'Need ≥ 5 dated points',
              },
              {
                label: 'EMI & Interest Paid',
                value: formatINR(overview.identifiedEmiPayments, unit),
                sub: `Interest debited: ${formatINR(overview.identifiedInterestDebits, unit)}`,
              },
              {
                label: 'Unclassified / Review Queue',
                value: `${overview.unclassifiedCount} / ${overview.reviewRequiredCount}`,
                sub: `Unclassified value: ${formatINR(overview.unclassifiedAmount, unit)}`,
                tone: overview.unclassifiedCount > 0 ? 'text-[#B45309]' : 'text-[#15803D]',
              },
            ].map((kpi) => (
              <div key={kpi.label} className="bg-white border border-slate-200 rounded-lg p-4">
                <div className="text-xs font-medium text-slate-500">{kpi.label}</div>
                <div className={`mt-1.5 text-lg font-semibold font-num ${kpi.tone ?? 'text-slate-900'}`}>
                  {kpi.value}
                </div>
                <div className="mt-1 text-[11px] text-slate-500 truncate">{kpi.sub}</div>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="bg-white border border-slate-200 rounded-lg p-5">
              <h2 className="text-sm font-semibold text-slate-900">
                Monthly External Credits, Debits &amp; Customer Receipts
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                Excludes identified own-account transfers ({UNIT_LABEL[unit]})
              </p>
              <div className="mt-4 h-72">
                {overview.monthlySummaries.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart data={overview.monthlySummaries}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#475569' }} />
                      <YAxis
                        tickFormatter={(v) => formatCompactAxisINR(v, unit)}
                        tick={{ fontSize: 11, fill: '#475569' }}
                        width={62}
                      />
                      <Tooltip
                        formatter={(value, name) => [formatINR(typeof value === 'number' ? value : Number(value ?? 0), unit), String(name ?? '')]}
                      />
                      <Bar dataKey="externalCredits" name="External Credits" fill="#0F766E" radius={[3, 3, 0, 0]} />
                      <Bar dataKey="externalDebits" name="External Debits" fill="#94A3B8" radius={[3, 3, 0, 0]} />
                      <Line
                        type="monotone"
                        dataKey="customerReceipts"
                        name="Customer Receipts"
                        stroke="#0F172A"
                        strokeWidth={2}
                        dot={{ r: 3 }}
                      />
                    </ComposedChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="h-full flex items-center justify-center text-sm text-slate-400">
                    No monthly data available for the selected filter.
                  </div>
                )}
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-lg p-5">
              <h2 className="text-sm font-semibold text-slate-900">
                Closing Balance Trend
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                {overview.dailyBalanceNote}
              </p>
              <div className="mt-4 h-72">
                {overview.balanceTrend.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={overview.balanceTrend}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#475569' }} />
                      <YAxis
                        tickFormatter={(v) => formatCompactAxisINR(v, unit)}
                        tick={{ fontSize: 11, fill: '#475569' }}
                        width={62}
                      />
                      <ReferenceLine y={0} stroke="#CBD5E1" strokeDasharray="4 4" />
                      <Tooltip
                        formatter={(value) => [formatINR(typeof value === 'number' ? value : Number(value ?? 0), unit), 'Closing Balance']}
                        labelFormatter={(label) => `Date: ${label}`}
                      />
                      <Line
                        type="monotone"
                        dataKey="balance"
                        name="Closing Balance"
                        stroke="#0F172A"
                        strokeWidth={2}
                        dot={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="h-full flex items-center justify-center text-sm text-slate-400">
                    No running closing balance series available.
                  </div>
                )}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
              <div className="px-5 py-3 bg-slate-50 border-b border-slate-200">
                <h2 className="text-sm font-semibold text-slate-900">Category Breakdown</h2>
              </div>
              <div className="overflow-x-auto max-h-80 overflow-y-auto">
                <table className="w-full text-xs">
                  <thead className="bg-white border-b border-slate-200 text-slate-600 sticky top-0">
                    <tr>
                      <th className="py-2 px-4 text-left">Category</th>
                      <th className="py-2 px-3 text-right">Txns</th>
                      <th className="py-2 px-3 text-right">Credits</th>
                      <th className="py-2 px-4 text-right">Debits</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {overview.categoryBreakdown.map((c) => (
                      <tr key={c.category} className="hover:bg-slate-50">
                        <td className="py-2 px-4 font-medium text-slate-800">{c.category}</td>
                        <td className="py-2 px-3 text-right font-num text-slate-600">{c.count}</td>
                        <td className="py-2 px-3 text-right font-num text-[#15803D]">
                          {c.credits > 0 ? formatINR(c.credits, unit) : '—'}
                        </td>
                        <td className="py-2 px-4 text-right font-num text-slate-800">
                          {c.debits > 0 ? formatINR(c.debits, unit) : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
              <div className="px-5 py-3 bg-slate-50 border-b border-slate-200">
                <h2 className="text-sm font-semibold text-slate-900">Monthly Summary</h2>
              </div>
              <div className="overflow-x-auto max-h-80 overflow-y-auto">
                <table className="w-full text-xs">
                  <thead className="bg-white border-b border-slate-200 text-slate-600 sticky top-0">
                    <tr>
                      <th className="py-2 px-4 text-left">Month</th>
                      <th className="py-2 px-3 text-right">Ext. Cr</th>
                      <th className="py-2 px-3 text-right">Ext. Dr</th>
                      <th className="py-2 px-3 text-right">Returns</th>
                      <th className="py-2 px-4 text-right">Closing</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {overview.monthlySummaries.map((m) => (
                      <tr key={m.monthKey} className="hover:bg-slate-50">
                        <td className="py-2 px-4 font-medium text-slate-800">{m.label}</td>
                        <td className="py-2 px-3 text-right font-num">{formatINR(m.externalCredits, unit)}</td>
                        <td className="py-2 px-3 text-right font-num">{formatINR(m.externalDebits, unit)}</td>
                        <td className={`py-2 px-3 text-right font-num font-semibold ${m.returnCount > 0 ? 'text-[#B91C1C]' : 'text-slate-500'}`}>
                          {m.returnCount}
                        </td>
                        <td className={`py-2 px-4 text-right font-num ${(m.closingBalance ?? 0) < 0 ? 'text-[#B91C1C]' : 'text-slate-900'}`}>
                          {formatINR(m.closingBalance, unit)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: Accounts & Statement Upload */}
      {tab === 'accounts' && (
        <div className="space-y-5">
          {/* Accounts list */}
          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            <div className="px-5 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between gap-2 flex-wrap">
              <div className="flex items-center gap-2">
                <Landmark className="w-4 h-4 text-slate-600" />
                <h2 className="text-sm font-semibold text-slate-900">Recorded Bank Accounts</h2>
              </div>
              <button
                type="button"
                onClick={() => {
                  resetAccountForm();
                  setShowAccountForm(true);
                }}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" />
                Add Bank Account
              </button>
            </div>

            {banking.accounts.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead className="border-b border-slate-200 text-slate-600 bg-white">
                    <tr>
                      <th className="py-2.5 px-4 text-left">Bank &amp; Branch</th>
                      <th className="py-2.5 px-3 text-left">Type</th>
                      <th className="py-2.5 px-3 text-left">Account (Masked)</th>
                      <th className="py-2.5 px-3 text-left">Coverage</th>
                      <th className="py-2.5 px-3 text-right">Sanctioned Limit</th>
                      <th className="py-2.5 px-3 text-right">Drawing Power</th>
                      <th className="py-2.5 px-4 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {banking.accounts.map((acc) => (
                      <tr key={acc.id} className="hover:bg-slate-50">
                        <td className="py-2.5 px-4">
                          <div className="font-semibold text-slate-900">{acc.bankName}</div>
                          {acc.branchName && (
                            <div className="text-[11px] text-slate-500">{acc.branchName}</div>
                          )}
                        </td>
                        <td className="py-2.5 px-3 text-slate-700 font-medium">{acc.accountType}</td>
                        <td className="py-2.5 px-3 font-num text-slate-700">{acc.accountNumberMasked}</td>
                        <td className="py-2.5 px-3 text-slate-600">
                          {acc.statementFrom} – {acc.statementTo}
                        </td>
                        <td className="py-2.5 px-3 text-right font-num">
                          {acc.sanctionedLimit !== null ? formatINR(acc.sanctionedLimit, unit) : '—'}
                        </td>
                        <td className="py-2.5 px-3 text-right font-num">
                          {acc.drawingPower !== null ? formatINR(acc.drawingPower, unit) : '—'}
                        </td>
                        <td className="py-2.5 px-4 text-right whitespace-nowrap">
                          <button
                            type="button"
                            onClick={() => openEditAccount(acc)}
                            className="text-xs font-medium text-[#0F766E] hover:underline mr-3 cursor-pointer"
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            onClick={() => setDeleteTargetAccount(acc)}
                            className="text-xs font-medium text-[#B91C1C] hover:underline cursor-pointer"
                          >
                            Delete
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="p-8 text-center text-sm text-slate-500">
                No bank accounts recorded yet. Add a Current, CC, OD, or Savings account to begin uploading statements.
              </div>
            )}
          </div>

          {showAccountForm && (
            <form onSubmit={handleSaveAccount} className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
              <h3 className="text-sm font-semibold text-slate-900">
                {editingAccountId ? 'Edit Bank Account' : 'Add New Bank Account'}
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Bank Name *</label>
                  <input
                    type="text"
                    value={accBankName}
                    onChange={(e) => setAccBankName(e.target.value)}
                    placeholder="e.g. HDFC Bank"
                    className="w-full text-xs px-3 py-2 border border-slate-300 rounded-md"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Branch Name</label>
                  <input
                    type="text"
                    value={accBranchName}
                    onChange={(e) => setAccBranchName(e.target.value)}
                    placeholder="Optional"
                    className="w-full text-xs px-3 py-2 border border-slate-300 rounded-md"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">Account Type</label>
                  <select
                    value={accType}
                    onChange={(e) => setAccType(e.target.value as BankAccountType)}
                    className="w-full text-xs px-3 py-2 border border-slate-300 rounded-md bg-white"
                  >
                    <option value="Current">Current</option>
                    <option value="CC">CC (Cash Credit)</option>
                    <option value="OD">OD (Overdraft)</option>
                    <option value="Savings">Savings</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Account No. (stored masked — last 4 digits shown)
                  </label>
                  <input
                    type="text"
                    value={accRawNumber}
                    onChange={(e) => setAccRawNumber(e.target.value)}
                    placeholder="Last 4 digits recommended"
                    className="w-full text-xs px-3 py-2 border border-slate-300 rounded-md"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Declared Opening Balance (₹)
                  </label>
                  <input
                    type="text"
                    inputMode="decimal"
                    value={accOpeningBal}
                    onChange={(e) => setAccOpeningBal(e.target.value)}
                    placeholder="Negative for CC/OD utilisation"
                    className="w-full text-xs px-3 py-2 border border-slate-300 rounded-md font-num"
                  />
                </div>
                {(accType === 'CC' || accType === 'OD') && (
                  <>
                    <div>
                      <label className="block text-xs font-medium text-slate-700 mb-1">
                        Sanctioned Limit (₹)
                      </label>
                      <input
                        type="text"
                        inputMode="decimal"
                        value={accSanctioned}
                        onChange={(e) => setAccSanctioned(e.target.value)}
                        placeholder="e.g. 15000000"
                        className="w-full text-xs px-3 py-2 border border-slate-300 rounded-md font-num"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-slate-700 mb-1">
                        Drawing Power (₹)
                      </label>
                      <input
                        type="text"
                        inputMode="decimal"
                        value={accDrawingPower}
                        onChange={(e) => setAccDrawingPower(e.target.value)}
                        placeholder="e.g. 14000000"
                        className="w-full text-xs px-3 py-2 border border-slate-300 rounded-md font-num"
                      />
                    </div>
                  </>
                )}
                <div className="sm:col-span-2">
                  <label className="block text-xs font-medium text-slate-700 mb-1">Notes</label>
                  <input
                    type="text"
                    value={accNotes}
                    onChange={(e) => setAccNotes(e.target.value)}
                    placeholder="Optional facility note"
                    className="w-full text-xs px-3 py-2 border border-slate-300 rounded-md"
                  />
                </div>
              </div>
              <div className="flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={resetAccountForm}
                  className="px-4 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer"
                >
                  {editingAccountId ? 'Save Changes' : 'Create Account'}
                </button>
              </div>
            </form>
          )}

          {/* Statement Upload (CSV / Excel) */}
          <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                  <Upload className="w-4 h-4 text-slate-600" />
                  Upload Bank Statement (.csv, .xlsx, .xls)
                </h2>
                <p className="mt-1 text-xs text-slate-600">
                  Max 10 MB. Blank debits/credits stay missing (never coerced to zero). Running balance and duplicate entries are checked before saving.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() =>
                    triggerTextDownload(
                      buildBankStatementCsvTemplate(),
                      'Bank_Statement_Template.csv',
                      'text/csv;charset=utf-8'
                    )
                  }
                  className="px-3 py-1.5 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
                >
                  CSV Template
                </button>
                <button
                  type="button"
                  onClick={() => downloadBankStatementExcelTemplate('Bank_Statement_Template.xlsx')}
                  className="px-3 py-1.5 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
                >
                  Excel Template
                </button>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <select
                value={effectiveUploadAccountId}
                onChange={(e) => setUploadAccountId(e.target.value)}
                aria-label="Target bank account"
                className="text-xs px-3 py-2 border border-slate-300 rounded-md bg-white"
              >
                {banking.accounts.length === 0 ? (
                  <option value="">Add a bank account first</option>
                ) : (
                  banking.accounts.map((a) => (
                    <option key={a.id} value={a.id}>
                      Target: {a.bankName} ({a.accountType}, {a.accountNumberMasked})
                    </option>
                  ))
                )}
              </select>
              <input
                type="file"
                accept=".csv,.xlsx,.xls"
                disabled={banking.accounts.length === 0}
                onChange={(e) => handleBankFileUpload(e.target.files?.[0])}
                className="text-xs text-slate-700 file:mr-3 file:py-2 file:px-4 file:rounded-md file:border file:border-slate-300 file:text-xs file:font-medium file:bg-white file:text-slate-800 hover:file:bg-slate-50 file:cursor-pointer"
              />
            </div>

            {uploadError && (
              <div className="bg-[#FEF2F2] border border-[#FECACA] text-[#B91C1C] rounded-md px-3 py-2 text-xs">
                {uploadError}
              </div>
            )}

            {parsedSheet && parsedSheet.rows.length > 0 && (
              <div className="border-t border-slate-200 pt-4 space-y-3">
                <h3 className="text-xs font-semibold text-slate-900 uppercase tracking-wide">
                  Column Mapping ({parsedSheet.sheetName} · {parsedSheet.rows.length} rows)
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                  {BANK_CSV_FIELD_DEFS.map((f) => (
                    <div key={f.key}>
                      <label className="block text-[11px] font-medium text-slate-700 mb-1">
                        {f.label} {f.required ? '*' : ''}
                      </label>
                      <select
                        value={columnMapping[f.key] ?? ''}
                        onChange={(e) => rerunBankMapping({ ...columnMapping, [f.key]: e.target.value })}
                        className="w-full text-xs px-2.5 py-1.5 border border-slate-300 rounded bg-white"
                      >
                        <option value="">— Unmapped —</option>
                        {parsedSheet.headers.map((h) => (
                          <option key={h} value={h}>{h}</option>
                        ))}
                      </select>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {importValidation && (
              <div className="border-t border-slate-200 pt-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold text-slate-900 uppercase tracking-wide">
                    Validation Preview ({importValidation.transactions.length} rows)
                  </h3>
                  <span
                    className={`text-xs font-semibold ${
                      importValidation.hasBlockingErrors ? 'text-[#B91C1C]' : 'text-[#15803D]'
                    }`}
                  >
                    {importValidation.hasBlockingErrors
                      ? `${importValidation.issues.filter((i) => i.severity === 'error').length} Blocking Error(s)`
                      : importValidation.reconciliation.isReconciled === true
                      ? 'Reconciled — Ready to Save'
                      : 'Ready to Save (Check Warnings)'}
                  </span>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                  <div className="p-2.5 bg-slate-50 border border-slate-200 rounded">
                    <div className="text-slate-500">Opening Used</div>
                    <div className="font-num font-semibold text-slate-900">
                      {formatINR(importValidation.reconciliation.openingBalanceUsed, unit)}
                    </div>
                  </div>
                  <div className="p-2.5 bg-slate-50 border border-slate-200 rounded">
                    <div className="text-slate-500">Computed Closing</div>
                    <div className="font-num font-semibold text-slate-900">
                      {formatINR(importValidation.reconciliation.computedClosingBalance, unit)}
                    </div>
                  </div>
                  <div className="p-2.5 bg-slate-50 border border-slate-200 rounded">
                    <div className="text-slate-500">Statement Closing</div>
                    <div className="font-num font-semibold text-slate-900">
                      {formatINR(importValidation.reconciliation.statedLastBalance, unit)}
                    </div>
                  </div>
                  <div className="p-2.5 bg-slate-50 border border-slate-200 rounded">
                    <div className="text-slate-500">Balance Diff</div>
                    <div
                      className={`font-num font-semibold ${
                        importValidation.reconciliation.balanceDifference !== null &&
                        Math.abs(importValidation.reconciliation.balanceDifference) > 1
                          ? 'text-[#B45309]'
                          : 'text-[#15803D]'
                      }`}
                    >
                      {formatINR(importValidation.reconciliation.balanceDifference, unit)}
                    </div>
                  </div>
                </div>

                {importValidation.issues.length > 0 && (
                  <div className="max-h-36 overflow-y-auto border border-slate-200 rounded divide-y divide-slate-100">
                    {importValidation.issues.slice(0, 30).map((iss, idx) => (
                      <div
                        key={idx}
                        className={`px-3 py-1.5 text-xs ${
                          iss.severity === 'error'
                            ? 'bg-[#FEF2F2] text-[#B91C1C]'
                            : 'bg-[#FFFBEB] text-[#92400E]'
                        }`}
                      >
                        <span className="font-semibold uppercase mr-1.5">{iss.severity}:</span>
                        {iss.message}
                      </div>
                    ))}
                  </div>
                )}

                <div className="flex items-center justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setParsedSheet(null);
                      setImportValidation(null);
                    }}
                    className="px-3.5 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
                  >
                    Discard
                  </button>
                  <button
                    type="button"
                    disabled={importValidation.hasBlockingErrors || importValidation.transactions.length === 0}
                    onClick={commitImportedBankTxns}
                    className="px-4 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] disabled:opacity-40 cursor-pointer"
                  >
                    Save Validated Transactions
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* Optional Consented PDF/Image Statement Extraction */}
          <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-900">
                Optional PDF / Scanned Bank Statement OCR
              </h2>
              <span className="text-xs text-slate-500">
                Server AI: {serverHealth.geminiConfigured ? 'Configured' : 'Not configured — use CSV/Excel'}
              </span>
            </div>
            <input
              type="file"
              accept="application/pdf,image/jpeg,image/png"
              onChange={(e) => {
                setOcrFile(e.target.files?.[0] ?? null);
                setOcrError(null);
              }}
              className="text-xs text-slate-700 file:mr-3 file:py-2 file:px-4 file:rounded-md file:border file:border-slate-300 file:text-xs file:font-medium file:bg-white file:text-slate-800 hover:file:bg-slate-50 file:cursor-pointer"
            />
            <label className="flex items-start gap-2 text-xs text-slate-700 bg-slate-50 border border-slate-200 rounded p-3 cursor-pointer">
              <input
                type="checkbox"
                checked={ocrConsent}
                onChange={(e) => setOcrConsent(e.target.checked)}
                className="mt-0.5 accent-[#0F766E]"
              />
              <span>
                I explicitly consent to sending this bank statement file to the server-side Gemini endpoint (<code className="font-mono">store: false</code>) for transaction extraction. I will review every row before saving.
              </span>
            </label>
            <div className="flex items-center gap-3">
              <button
                type="button"
                disabled={!ocrFile || !ocrConsent || ocrLoading || banking.accounts.length === 0}
                onClick={handleRunOcr}
                className="px-4 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] disabled:opacity-40 cursor-pointer"
              >
                {ocrLoading ? 'Extracting Transactions...' : 'Extract from Statement'}
              </button>
              {ocrResult && (
                <button
                  type="button"
                  onClick={commitOcrTransactions}
                  className="px-4 py-2 text-xs font-medium text-slate-900 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
                >
                  Load {ocrResult.transactions.length} Extracted Rows into Preview
                </button>
              )}
            </div>
            {ocrError && (
              <div className="bg-[#FEF2F2] border border-[#FECACA] text-[#B91C1C] rounded-md px-3 py-2 text-xs">
                {ocrError}
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 3: Transactions & Classification */}
      {tab === 'transactions' && (
        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-lg p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2 flex-1 min-w-[260px]">
                <div className="relative flex-1 min-w-[200px] max-w-sm">
                  <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={txnSearch}
                    onChange={(e) => setTxnSearch(e.target.value)}
                    placeholder="Search narration, ref, or date..."
                    className="w-full text-xs pl-8 pr-3 py-1.5 border border-slate-300 rounded-md"
                  />
                </div>
                <select
                  aria-label="Filter by category"
                  value={txnCategoryFilter}
                  onChange={(e) => setTxnCategoryFilter(e.target.value)}
                  className="text-xs px-2.5 py-1.5 border border-slate-300 rounded-md bg-white"
                >
                  <option value="all">All Categories</option>
                  {BANK_TRANSACTION_CATEGORIES.map((cat) => (
                    <option key={cat} value={cat}>{cat}</option>
                  ))}
                </select>
                <select
                  aria-label="Filter by flag"
                  value={txnFlagFilter}
                  onChange={(e) => setTxnFlagFilter(e.target.value as typeof txnFlagFilter)}
                  className="text-xs px-2.5 py-1.5 border border-slate-300 rounded-md bg-white"
                >
                  <option value="all">All Flags</option>
                  <option value="review">Needs Review</option>
                  <option value="returns">Returns / Bounces</option>
                  <option value="penal">Penal Charges</option>
                  <option value="own">Own-Account Transfers</option>
                </select>
              </div>
              <button
                type="button"
                onClick={() => setShowAddTxn((v) => !v)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer"
              >
                <Plus className="w-3.5 h-3.5" />
                Add Entry
              </button>
            </div>

            {showAddTxn && (
              <form onSubmit={handleAddManualTxn} className="pt-3 border-t border-slate-200 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                <input
                  type="date"
                  value={newTxnDate}
                  onChange={(e) => setNewTxnDate(e.target.value)}
                  className="text-xs px-2.5 py-1.5 border border-slate-300 rounded"
                  required
                />
                <select
                  value={newTxnAccountId || banking.accounts[0]?.id || ''}
                  onChange={(e) => setNewTxnAccountId(e.target.value)}
                  className="text-xs px-2.5 py-1.5 border border-slate-300 rounded bg-white"
                >
                  {banking.accounts.map((a) => (
                    <option key={a.id} value={a.id}>{a.bankName} ({a.accountLast4})</option>
                  ))}
                </select>
                <input
                  type="text"
                  value={newTxnNarration}
                  onChange={(e) => setNewTxnNarration(e.target.value)}
                  placeholder="Narration *"
                  className="text-xs px-2.5 py-1.5 border border-slate-300 rounded sm:col-span-2"
                  required
                />
                <input
                  type="text"
                  inputMode="decimal"
                  value={newTxnDebit}
                  onChange={(e) => setNewTxnDebit(e.target.value)}
                  placeholder="Debit (₹)"
                  className="text-xs px-2.5 py-1.5 border border-slate-300 rounded font-num"
                />
                <input
                  type="text"
                  inputMode="decimal"
                  value={newTxnCredit}
                  onChange={(e) => setNewTxnCredit(e.target.value)}
                  placeholder="Credit (₹)"
                  className="text-xs px-2.5 py-1.5 border border-slate-300 rounded font-num"
                />
                <input
                  type="text"
                  inputMode="decimal"
                  value={newTxnBalance}
                  onChange={(e) => setNewTxnBalance(e.target.value)}
                  placeholder="Closing Balance (₹)"
                  className="text-xs px-2.5 py-1.5 border border-slate-300 rounded font-num"
                />
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    value={newTxnRef}
                    onChange={(e) => setNewTxnRef(e.target.value)}
                    placeholder="Ref No."
                    className="flex-1 text-xs px-2.5 py-1.5 border border-slate-300 rounded min-w-0"
                  />
                  <button
                    type="submit"
                    className="px-3 py-1.5 text-xs font-medium text-white bg-[#0F766E] rounded hover:bg-[#115E59] cursor-pointer"
                  >
                    Save
                  </button>
                </div>
              </form>
            )}

            {/* Optional AI Batch Classification */}
            <div className="pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3 text-xs">
              <label className="flex items-center gap-2 text-slate-600 cursor-pointer">
                <input
                  type="checkbox"
                  checked={aiClassifyConsent}
                  onChange={(e) => setAiClassifyConsent(e.target.checked)}
                  className="accent-[#0F766E]"
                />
                Consent to send up to 60 unclassified/review narrations to Gemini AI for category suggestions.
              </label>
              <button
                type="button"
                disabled={!aiClassifyConsent || aiClassifyLoading || !serverHealth.geminiConfigured}
                onClick={handleRunAiClassify}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 disabled:opacity-40 cursor-pointer"
              >
                <Sparkles className="w-3.5 h-3.5 text-[#0F766E]" />
                {aiClassifyLoading ? 'Classifying...' : 'AI Suggest Categories'}
              </button>
            </div>
            {aiClassifyError && (
              <div className="text-xs text-[#B91C1C] bg-[#FEF2F2] border border-[#FECACA] rounded px-3 py-1.5">
                {aiClassifyError}
              </div>
            )}
          </div>

          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            <div className="px-5 py-2.5 bg-slate-50 border-b border-slate-200 text-xs text-slate-600 flex items-center justify-between">
              <span>Showing {Math.min(visibleTxns.length, 250)} of {visibleTxns.length} matching transaction(s)</span>
              <span>Inline category changes override rules immediately</span>
            </div>
            <div className="overflow-x-auto max-h-[540px] overflow-y-auto">
              <table className="w-full text-xs">
                <thead className="bg-white border-b border-slate-200 text-slate-600 sticky top-0 z-10">
                  <tr>
                    <th className="py-2.5 px-3 text-left">Date</th>
                    <th className="py-2.5 px-3 text-left">Account</th>
                    <th className="py-2.5 px-3 text-left min-w-[240px]">Narration &amp; Flags</th>
                    <th className="py-2.5 px-3 text-right">Debit</th>
                    <th className="py-2.5 px-3 text-right">Credit</th>
                    <th className="py-2.5 px-3 text-right">Balance</th>
                    <th className="py-2.5 px-3 text-left min-w-[170px]">Category</th>
                    <th className="py-2.5 px-2 text-center">Del</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {visibleTxns.slice(0, 250).map((t) => {
                    const acc = accountMap.get(t.accountId);
                    return (
                      <tr key={t.id} className={t.needsReview ? 'bg-[#FFFBEB]/60' : 'hover:bg-slate-50'}>
                        <td className="py-2 px-3 font-num whitespace-nowrap text-slate-700">{t.transactionDate}</td>
                        <td className="py-2 px-3 whitespace-nowrap text-slate-600">
                          {acc ? `${acc.bankName} · ${acc.accountLast4}` : t.accountId}
                        </td>
                        <td className="py-2 px-3 text-slate-800">
                          <div className="font-medium leading-snug">{t.narration}</div>
                          <div className="text-[11px] text-slate-500 mt-0.5">
                            {t.classificationSource} · {t.confidence}
                            {t.isOwnAccountTransfer && <span className="text-[#0F766E] font-medium"> · Own-Account Transfer</span>}
                            {t.isSuspectedEmiReturn && <span className="text-[#B91C1C] font-semibold"> · Suspected EMI Return</span>}
                            {!t.isSuspectedEmiReturn && t.isReturnOrBounce && <span className="text-[#B91C1C] font-semibold"> · Return/Bounce</span>}
                            {t.isPenalCharge && <span className="text-[#B45309] font-semibold"> · Penal Charge</span>}
                          </div>
                        </td>
                        <td className="py-2 px-3 text-right font-num text-slate-900 whitespace-nowrap">
                          {t.debit ? formatINR(t.debit, 'rupees') : '—'}
                        </td>
                        <td className="py-2 px-3 text-right font-num text-[#15803D] whitespace-nowrap">
                          {t.credit ? formatINR(t.credit, 'rupees') : '—'}
                        </td>
                        <td className={`py-2 px-3 text-right font-num whitespace-nowrap ${(t.closingBalance ?? 0) < 0 ? 'text-[#B91C1C]' : 'text-slate-700'}`}>
                          {t.closingBalance !== null ? formatINR(t.closingBalance, 'rupees') : '—'}
                        </td>
                        <td className="py-1.5 px-3">
                          <select
                            aria-label={`Category for ${t.narration}`}
                            value={t.category}
                            onChange={(e) =>
                              updateTransactionCategory(t.id, e.target.value as BankTransactionCategory)
                            }
                            className="w-full text-xs px-2 py-1 border border-slate-300 rounded bg-white"
                          >
                            {BANK_TRANSACTION_CATEGORIES.map((cat) => (
                              <option key={cat} value={cat}>{cat}</option>
                            ))}
                          </select>
                        </td>
                        <td className="py-2 px-2 text-center">
                          <button
                            type="button"
                            onClick={() => deleteTransaction(t.id)}
                            className="p-1 text-slate-400 hover:text-[#B91C1C] cursor-pointer"
                            aria-label="Delete transaction"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 4: EMI & CC/OD Conduct */}
      {tab === 'conduct' && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            {[
              { label: 'Identified EMI Debits', value: String(emiSummary.identifiedEmiCount), sub: formatINR(emiSummary.identifiedEmiAmount, unit) },
              { label: 'NACH / ECS Debits', value: String(emiSummary.nachDebitCount), sub: 'Successful auto-debit entries' },
              {
                label: 'Suspected Returns / Bounces',
                value: String(emiSummary.suspectedReturnCount),
                sub: `EMI: ${emiSummary.emiReturnCount} · Chq: ${emiSummary.chequeReturnCount}`,
                tone: emiSummary.suspectedReturnCount > 0 ? 'text-[#B91C1C]' : 'text-[#15803D]',
              },
              {
                label: 'Penal / Bounce Charges',
                value: String(emiSummary.penalChargeCount),
                sub: formatINR(emiSummary.penalChargeAmount, unit),
                tone: emiSummary.penalChargeCount > 0 ? 'text-[#B45309]' : 'text-[#15803D]',
              },
            ].map((k) => (
              <div key={k.label} className="bg-white border border-slate-200 rounded-lg p-4">
                <div className="text-xs font-medium text-slate-500">{k.label}</div>
                <div className={`mt-1.5 text-xl font-semibold font-num ${k.tone ?? 'text-slate-900'}`}>{k.value}</div>
                <div className="mt-1 text-[11px] text-slate-500">{k.sub}</div>
              </div>
            ))}
          </div>

          <div className="bg-white border border-slate-200 rounded-lg p-5">
            <h2 className="text-sm font-semibold text-slate-900">Monthly EMI Repayment Trend</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Note: Absent EMI entries are not treated as missed payments without full loan account statements.
            </p>
            <div className="mt-4 h-64">
              {emiSummary.monthlyRepaymentTrend.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={emiSummary.monthlyRepaymentTrend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#475569' }} />
                    <YAxis tickFormatter={(v) => formatCompactAxisINR(v, unit)} tick={{ fontSize: 11, fill: '#475569' }} width={62} />
                    <Tooltip formatter={(value) => [formatINR(typeof value === 'number' ? value : Number(value ?? 0), unit), 'EMI Paid']} />
                    <Bar dataKey="emiPaid" name="EMI Paid" fill="#0F172A" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div className="h-full flex items-center justify-center text-sm text-slate-400">No monthly repayment data.</div>
              )}
            </div>
          </div>

          {emiSummary.returnEntries.length > 0 && (
            <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
              <div className="px-5 py-3 bg-[#FEF2F2] border-b border-[#FECACA] flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 text-[#B91C1C]" />
                <h2 className="text-sm font-semibold text-[#B91C1C]">
                  Flagged Return / Bounce Entries (Verify with Official Bank Return Memo)
                </h2>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead className="border-b border-slate-200 text-slate-600 bg-white">
                    <tr>
                      <th className="py-2 px-4 text-left">Date</th>
                      <th className="py-2 px-3 text-left">Narration</th>
                      <th className="py-2 px-3 text-right">Amount</th>
                      <th className="py-2 px-4 text-left">Flag</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {emiSummary.returnEntries.map((r) => (
                      <tr key={r.id}>
                        <td className="py-2 px-4 font-num whitespace-nowrap">{r.transactionDate}</td>
                        <td className="py-2 px-3">{r.narration}</td>
                        <td className="py-2 px-3 text-right font-num">{formatINR(r.debit ?? r.credit ?? 0, unit)}</td>
                        <td className="py-2 px-4 font-semibold text-[#B91C1C]">
                          {r.isSuspectedEmiReturn ? 'EMI/NACH Return' : 'Return/Bounce'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* CC / OD Utilisation */}
          <div className="space-y-4">
            <h2 className="text-base font-semibold text-slate-900">CC / OD Facility Utilisation Analysis</h2>
            {ccOdAccounts.length === 0 ? (
              <div className="bg-white border border-slate-200 rounded-lg p-6 text-sm text-slate-500">
                No CC or OD accounts are present in the selected scope.
              </div>
            ) : (
              ccOdAccounts.map((cc) => (
                <div key={cc.accountId} className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
                  <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-slate-100 pb-3">
                    <div>
                      <h3 className="text-sm font-semibold text-slate-900">
                        {cc.bankName} · {cc.accountType} ({cc.accountNumberMasked})
                      </h3>
                      <p className="text-xs text-slate-500">
                        Sanctioned: {formatINR(cc.sanctionedLimit, unit)} · Drawing Power: {formatINR(cc.drawingPower, unit)} · Effective Limit: {formatINR(cc.effectiveLimit, unit)}
                      </p>
                    </div>
                    {cc.available && (
                      <span className="text-xs font-num font-semibold text-slate-700">
                        Observed {cc.observedDays} days · Interest Debited: {formatINR(cc.interestDebits, unit)}
                      </span>
                    )}
                  </div>

                  {!cc.available ? (
                    <div className="text-xs text-[#B45309] bg-[#FFFBEB] border border-[#FDE68A] rounded p-3">
                      {cc.unavailableReason}
                    </div>
                  ) : (
                    <>
                      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
                        <div className="p-3 bg-slate-50 border border-slate-200 rounded">
                          <div className="text-slate-500">Avg Utilisation</div>
                          <div className="mt-1 font-num text-base font-semibold text-slate-900">
                            {formatPercent(cc.averageUtilisationPct, 1)}
                          </div>
                          <div className="text-[11px] text-slate-500">{formatINR(cc.averageUtilisedBalance, unit)}</div>
                        </div>
                        <div className="p-3 bg-slate-50 border border-slate-200 rounded">
                          <div className="text-slate-500">Peak Utilisation</div>
                          <div className={`mt-1 font-num text-base font-semibold ${(cc.peakUtilisationPct ?? 0) > 100 ? 'text-[#B91C1C]' : 'text-slate-900'}`}>
                            {formatPercent(cc.peakUtilisationPct, 1)}
                          </div>
                          <div className="text-[11px] text-slate-500">{formatINR(cc.peakUtilisedBalance, unit)}</div>
                        </div>
                        <div className="p-3 bg-slate-50 border border-slate-200 rounded">
                          <div className="text-slate-500">Days Above Effective Limit</div>
                          <div className={`mt-1 font-num text-base font-semibold ${cc.daysAboveEffectiveLimit > 0 ? 'text-[#B91C1C]' : 'text-[#15803D]'}`}>
                            {cc.daysAboveEffectiveLimit} days
                          </div>
                        </div>
                        <div className="p-3 bg-slate-50 border border-slate-200 rounded">
                          <div className="text-slate-500">Days Near Limit (≥{banking.thresholds.ccNearLimitPct}%)</div>
                          <div className="mt-1 font-num text-base font-semibold text-[#B45309]">
                            {cc.daysCloseToLimit} days
                          </div>
                        </div>
                      </div>

                      <div className="h-64">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart data={cc.dailySeries.filter((_, i) => i % Math.max(1, Math.floor(cc.dailySeries.length / 60)) === 0)}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                            <XAxis dataKey="date" tickFormatter={(d) => String(d).slice(5)} tick={{ fontSize: 11, fill: '#475569' }} />
                            <YAxis tickFormatter={(v) => formatCompactAxisINR(v, unit)} tick={{ fontSize: 11, fill: '#475569' }} width={62} />
                            <Tooltip formatter={(value, name) => [formatINR(typeof value === 'number' ? value : Number(value ?? 0), unit), String(name ?? '')]} />
                            <ReferenceLine y={cc.effectiveLimit ?? 0} stroke="#B91C1C" strokeDasharray="4 4" label={{ value: 'Effective Limit', fontSize: 10, fill: '#B91C1C' }} />
                            <Line type="monotone" dataKey="utilised" name="Utilised Balance" stroke="#0F766E" strokeWidth={2} dot={false} />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    </>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* TAB 5: Early Warnings & Reconciliation */}
      {tab === 'warnings' && (
        <div className="space-y-6">
          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            <div className="px-5 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between gap-2 flex-wrap">
              <h2 className="text-sm font-semibold text-slate-900">Banking Early Warning Signals (11 Rules)</h2>
              <button
                type="button"
                onClick={() => onSaveBanking({ ...banking, thresholds: { ...DEFAULT_BANKING_THRESHOLDS } })}
                className="text-xs font-medium text-[#0F766E] hover:underline cursor-pointer"
              >
                Reset Illustrative Thresholds
              </button>
            </div>
            <div className="divide-y divide-slate-100">
              {bankWarnings.map((w) => (
                <div key={w.id} className="p-4 flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                  <div className="space-y-1 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-sm font-semibold text-slate-900">{w.ruleName}</span>
                      <span className="text-[11px] text-slate-500">· {w.category}</span>
                    </div>
                    <p className="text-xs text-slate-800">{w.observation}</p>
                    <p className="text-[11px] text-slate-500">
                      <span className="font-medium text-slate-700">Evidence:</span> {w.supportingEvidence}
                      {' · '}
                      <span className="font-medium text-slate-700">Threshold:</span> {w.thresholdUsed}
                    </p>
                    <p className="text-[11px] text-slate-600">
                      <span className="font-medium text-slate-700">Verify:</span> {w.suggestedVerification}
                    </p>
                  </div>
                  <RiskBadge level={w.level} />
                </div>
              ))}
            </div>
          </div>

          {/* Threshold quick editor */}
          <div className="bg-white border border-slate-200 rounded-lg p-5">
            <h3 className="text-sm font-semibold text-slate-900 mb-3">Illustrative Banking Warning Thresholds</h3>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 text-xs">
              {[
                { key: 'receiptDeclineAmberPct', label: 'Receipt Drop AMBER (%)' },
                { key: 'receiptDeclineRedPct', label: 'Receipt Drop RED (%)' },
                { key: 'emiReturnRedCount', label: 'EMI Returns RED (cnt)' },
                { key: 'ccUtilisationAmberPct', label: 'CC Util AMBER (%)' },
                { key: 'ccUtilisationRedPct', label: 'CC Util RED (%)' },
              ].map((cfg) => (
                <div key={cfg.key}>
                  <label className="block text-[11px] font-medium text-slate-600 mb-1">{cfg.label}</label>
                  <input
                    type="number"
                    step="any"
                    defaultValue={banking.thresholds[cfg.key as keyof BankingThresholdConfig]}
                    key={`${cfg.key}-${banking.thresholds[cfg.key as keyof BankingThresholdConfig]}`}
                    onBlur={(e) => updateThreshold(cfg.key as keyof BankingThresholdConfig, e.target.value)}
                    className="w-full px-2.5 py-1.5 border border-slate-300 rounded font-num"
                  />
                </div>
              ))}
            </div>
          </div>

          {/* Financials vs Banking Reconciliation Bridge */}
          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            <div className="px-5 py-3 bg-slate-50 border-b border-slate-200">
              <h2 className="text-sm font-semibold text-slate-900">
                Financials vs Banking Reconciliation ({reconciliation.financialYear})
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">{reconciliation.accountCoverageNote}</p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <tbody className="divide-y divide-slate-100">
                  {[
                    { label: 'Reported Revenue from Operations (net of GST)', val: reconciliation.reportedRevenue },
                    { label: 'Opening Trade Receivables', val: reconciliation.openingReceivables },
                    { label: 'Closing Trade Receivables', val: reconciliation.closingReceivables },
                    { label: 'Trade Receivables Movement (Closing − Opening)', val: reconciliation.receivablesMovement },
                    { label: 'Indicative Cash from Sales (Ex-GST)', val: reconciliation.expectedCashFromSalesExGst, bold: true },
                    { label: 'Identified Customer Receipts (Bank, GST-inclusive)', val: reconciliation.identifiedCustomerReceipts, bold: true },
                    { label: 'Gap (Customer Receipts − Ex-GST Expected Cash)', val: reconciliation.receiptsVsExpectedGap },
                    { label: 'Own-Account Transfers Excluded', val: reconciliation.ownAccountTransfersExcluded },
                    { label: 'Reported Total Borrowings (BS)', val: reconciliation.reportedBorrowings },
                    { label: 'Net Borrowings Change YoY', val: reconciliation.netBorrowingsChange },
                    { label: 'Identified Loan Disbursements (Bank)', val: reconciliation.identifiedLoanDisbursements },
                    { label: 'Reported P&L Interest Expense', val: reconciliation.reportedInterest },
                    { label: 'Identified Bank Interest Debits', val: reconciliation.identifiedInterestDebits },
                    { label: 'Interest Difference (Bank − P&L)', val: reconciliation.interestDifference },
                    { label: 'GST Payments Observed in Bank', val: reconciliation.gstPaidInBank },
                    { label: 'Cash Deposits (Review Note)', val: reconciliation.cashSalesDepositsNote },
                    { label: 'Unclassified Credits (Require Classification)', val: reconciliation.unclassifiedCredits },
                  ].map((row) => (
                    <tr key={row.label} className={row.bold ? 'bg-slate-50 font-semibold' : ''}>
                      <td className="py-2 px-5 text-slate-800">{row.label}</td>
                      <td className="py-2 px-5 text-right font-num text-slate-900">
                        {formatINR(row.val, unit)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="px-5 py-3 bg-slate-50 border-t border-slate-200 space-y-1">
              <div className="text-[11px] font-semibold uppercase text-slate-600">Analyst Notes</div>
              {reconciliation.explanationsRequired.map((note, idx) => (
                <p key={idx} className="text-xs text-slate-600">• {note}</p>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* TAB 6: Appraisal Summary & PDF Export */}
      {tab === 'appraisal' && (
        <div className="space-y-5">
          <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-3">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Banking Conduct &amp; Credit Appraisal Summary
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  Source: {activeSummary.modelLabel} · Period: {activeSummary.periodLabel}
                </p>
              </div>
              <div className="flex items-center gap-2">
                {banking.lastAppraisalSummary && (
                  <button
                    type="button"
                    onClick={() => onSaveBanking({ ...banking, lastAppraisalSummary: undefined })}
                    className="px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
                  >
                    Use Deterministic Summary
                  </button>
                )}
                <button
                  type="button"
                  onClick={handleExportPdf}
                  className="px-3.5 py-1.5 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer"
                >
                  Download PDF Report
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs leading-relaxed text-slate-700">
              <div>
                <h3 className="font-semibold text-slate-900 mb-1">Banking Relationship</h3>
                <p>{activeSummary.bankingRelationship}</p>
              </div>
              <div>
                <h3 className="font-semibold text-slate-900 mb-1">Statement Coverage</h3>
                <p>{activeSummary.statementCoverage}</p>
              </div>
              <div>
                <h3 className="font-semibold text-slate-900 mb-1">Receipt Trends</h3>
                <p>{activeSummary.receiptTrends}</p>
              </div>
              <div>
                <h3 className="font-semibold text-slate-900 mb-1">Repayment Conduct</h3>
                <p>{activeSummary.repaymentConduct}</p>
              </div>
              <div>
                <h3 className="font-semibold text-slate-900 mb-1">Liquidity Position</h3>
                <p>{activeSummary.liquidityPosition}</p>
              </div>
              <div>
                <h3 className="font-semibold text-slate-900 mb-1">CC / OD Conduct</h3>
                <p>{activeSummary.ccOdConduct}</p>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 border-t border-slate-100 text-xs">
              <div>
                <h3 className="font-semibold text-[#15803D] mb-1.5">Key Strengths</h3>
                <ul className="space-y-1 text-slate-700 list-disc pl-4">
                  {activeSummary.keyStrengths.map((s, i) => <li key={i}>{s}</li>)}
                </ul>
              </div>
              <div>
                <h3 className="font-semibold text-[#B91C1C] mb-1.5">Key Concerns</h3>
                <ul className="space-y-1 text-slate-700 list-disc pl-4">
                  {activeSummary.keyConcerns.map((s, i) => <li key={i}>{s}</li>)}
                </ul>
              </div>
              <div>
                <h3 className="font-semibold text-slate-900 mb-1.5">Information Required</h3>
                <ul className="space-y-1 text-slate-700 list-disc pl-4">
                  {activeSummary.informationRequired.map((s, i) => <li key={i}>{s}</li>)}
                </ul>
              </div>
              <div>
                <h3 className="font-semibold text-slate-900 mb-1.5">Recommended Verification</h3>
                <ul className="space-y-1 text-slate-700 list-disc pl-4">
                  {activeSummary.recommendedVerification.map((s, i) => <li key={i}>{s}</li>)}
                </ul>
              </div>
            </div>

            <div className="pt-4 border-t border-slate-200 space-y-3">
              <label className="flex items-start gap-2 text-xs text-slate-700 bg-slate-50 border border-slate-200 rounded p-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={appraisalConsent}
                  onChange={(e) => setAppraisalConsent(e.target.checked)}
                  className="mt-0.5 accent-[#0F766E]"
                />
                <span>
                  I explicitly consent to sending verified summary banking metrics (never full account numbers or raw statements) to the server-side Gemini AI service (<code className="font-mono">store: false</code>) to draft an enhanced credit appraisal narrative.
                </span>
              </label>
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  disabled={!appraisalConsent || appraisalLoading || !serverHealth.geminiConfigured}
                  onClick={handleGenerateAiAppraisal}
                  className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-medium text-white bg-[#0F172A] rounded-md hover:bg-slate-800 disabled:opacity-40 cursor-pointer"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  {appraisalLoading ? 'Generating Narrative...' : 'Draft AI Banking Narrative'}
                </button>
                {!serverHealth.geminiConfigured && (
                  <span className="text-xs text-slate-500">
                    Server Gemini API key not configured — deterministic summary is active above.
                  </span>
                )}
              </div>
              {appraisalError && (
                <div className="bg-[#FEF2F2] border border-[#FECACA] text-[#B91C1C] rounded-md px-3 py-2 text-xs">
                  {appraisalError}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      <ConfirmModal
        open={Boolean(deleteTargetAccount)}
        title="Delete Bank Account"
        message={`Remove ${deleteTargetAccount?.bankName ?? ''} (${deleteTargetAccount?.accountNumberMasked ?? ''}) and all transactions linked to this account?`}
        confirmLabel="Delete Account"
        destructive
        onConfirm={confirmDeleteAccount}
        onCancel={() => setDeleteTargetAccount(null)}
      />
    </div>
  );
}
