import React, { useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  ArrowRight,
  Check,
  CheckCircle2,
  FileText,
  Loader2,
  RefreshCw,
  ShieldCheck,
  Upload,
  X,
} from 'lucide-react';
import {
  CompanyWorkspace,
  DisplayUnit,
  FinancialStatement,
  NavSection,
} from '../../types/financial';
import {
  ExtractedPdfRow,
  PdfAmountUnit,
  PdfBatchState,
  PdfImportPlan,
  PdfImportSummary,
  PdfPageScanResult,
  PdfReviewStatus,
  PreferredBasis,
} from '../../types/pdfExtractor';
import {
  chunkPagesIntoBatches,
  computePdfImportPlan,
  convertToRupees,
  dedupeExtractedRows,
  filterRowsByBasis,
  formatPageRanges,
  getAvailableBases,
  mergeApprovedPdfExtractions,
  normalizeExtractedBatchRows,
  normalizePdfFinancialYear,
  parsePageRangeInput,
  PDF_MAX_PAGES_PER_BATCH,
  PDF_UNIT_LABEL,
  PDF_UNIT_OPTIONS,
  slicePdfPages,
} from '../../engines/pdfExtractorEngine';
import { scanPdfFileLocally } from '../../services/pdfScannerService';
import { extractFinancialPdfBatch } from '../../services/pdfExtractorService';
import { ServerHealthStatus } from '../../services/aiService';
import { formatINR, parseStrictNumber } from '../../utils/formatters';
import { ConfirmModal, SectionHeader } from '../shared/RiskBadge';

const MAX_UPLOAD_PDF_BYTES = 50 * 1024 * 1024; // 50 MB raw PDF allowed locally since only selected pages are sent

const REVIEW_BADGE_CLASS: Record<PdfReviewStatus, string> = {
  approved: 'bg-[#F0FDF4] text-[#15803D] border-[#BBF7D0]',
  pending: 'bg-[#FFFBEB] text-[#B45309] border-[#FDE68A]',
  rejected: 'bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]',
  not_found: 'bg-[#F1F5F9] text-[#475569] border-[#CBD5E1]',
};

const REVIEW_LABEL: Record<PdfReviewStatus, string> = {
  approved: 'Approved',
  pending: 'Pending',
  rejected: 'Rejected',
  not_found: 'Not Found',
};

const TAG_LABEL: Record<'pnl' | 'balance_sheet' | 'cash_flow', string> = {
  pnl: 'P&L',
  balance_sheet: 'Balance Sheet',
  cash_flow: 'Cash Flow',
};

export function FinancialPdfExtractorView({
  company,
  unit,
  serverHealth,
  onSaveStatements,
  onNavigate,
}: {
  company: CompanyWorkspace;
  unit: DisplayUnit;
  serverHealth: ServerHealthStatus;
  onSaveStatements: (statements: FinancialStatement[], targetFy?: string) => void;
  onNavigate: (section: NavSection) => void;
}) {
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [fileName, setFileName] = useState<string>('');
  const [fileSize, setFileSize] = useState<number>(0);
  const [pdfBytes, setPdfBytes] = useState<Uint8Array | null>(null);

  const [scanning, setScanning] = useState(false);
  const [scanProgress, setScanProgress] = useState<{ current: number; total: number } | null>(null);
  const [scanResult, setScanResult] = useState<PdfPageScanResult | null>(null);
  const [scanError, setScanError] = useState<string | null>(null);

  const [pageRangeInput, setPageRangeInput] = useState<string>('');
  const [preferredBasis, setPreferredBasis] = useState<PreferredBasis>('standalone');
  const [consentChecked, setConsentChecked] = useState(false);

  const [extracting, setExtracting] = useState(false);
  const [batches, setBatches] = useState<PdfBatchState[]>([]);
  const [extractError, setExtractError] = useState<string | null>(null);
  const [extractionNotes, setExtractionNotes] = useState<string[]>([]);

  const [rows, setRows] = useState<ExtractedPdfRow[]>([]);
  const [editingAmounts, setEditingAmounts] = useState<Record<string, string>>({});
  const [amountErrors, setAmountErrors] = useState<Record<string, string>>({});

  const [pendingImportPlan, setPendingImportPlan] = useState<PdfImportPlan | null>(null);
  const [importSummary, setImportSummary] = useState<PdfImportSummary | null>(null);
  const [showZeroApprovedNotice, setShowZeroApprovedNotice] = useState(false);

  const parsedPages = useMemo(() => {
    if (!scanResult) return { pages: [] as number[], error: null as string | null };
    return parsePageRangeInput(pageRangeInput, scanResult.totalPages);
  }, [pageRangeInput, scanResult]);

  const availableBases = useMemo(() => getAvailableBases(rows), [rows]);
  const visibleRows = useMemo(
    () => filterRowsByBasis(rows, preferredBasis),
    [rows, preferredBasis]
  );

  const visibleBasisLabel = useMemo(() => {
    if (visibleRows.length === 0) return preferredBasis === 'standalone' ? 'Standalone' : 'Consolidated';
    const first = visibleRows[0].basis;
    if (first === 'standalone') return 'Standalone';
    if (first === 'consolidated') return 'Consolidated';
    return 'Unspecified Basis';
  }, [visibleRows, preferredBasis]);

  const visibleYears = useMemo(
    () => [...new Set(visibleRows.map((r) => r.financialYear))].sort((a, b) => a.localeCompare(b)),
    [visibleRows]
  );

  const approvedVisibleCount = useMemo(
    () => visibleRows.filter((r) => r.reviewStatus === 'approved' && r.amount !== null).length,
    [visibleRows]
  );

  const foundVisibleCount = useMemo(
    () => visibleRows.filter((r) => r.amount !== null).length,
    [visibleRows]
  );

  const failedBatchesCount = useMemo(
    () => batches.filter((b) => b.status === 'failed').length,
    [batches]
  );

  const completedBatchesCount = useMemo(
    () => batches.filter((b) => b.status === 'succeeded').length,
    [batches]
  );

  const resetExtractionState = () => {
    setBatches([]);
    setExtractError(null);
    setExtractionNotes([]);
    setRows([]);
    setEditingAmounts({});
    setAmountErrors({});
    setPendingImportPlan(null);
    setImportSummary(null);
    setShowZeroApprovedNotice(false);
  };

  const handleFileSelected = async (file: File | null | undefined) => {
    if (!file) return;
    setScanError(null);
    setImportSummary(null);
    resetExtractionState();

    if (file.type !== 'application/pdf' && !/\.pdf$/i.test(file.name)) {
      setScanError('Only PDF files (.pdf) are supported for Financial PDF Extraction.');
      return;
    }
    if (file.size === 0) {
      setScanError('The selected PDF file is empty.');
      return;
    }
    if (file.size > MAX_UPLOAD_PDF_BYTES) {
      setScanError('PDF exceeds the 50 MB local file limit.');
      return;
    }

    setFileName(file.name);
    setFileSize(file.size);
    setScanning(true);
    setScanProgress({ current: 0, total: 0 });

    try {
      const buffer = await file.arrayBuffer();
      const bytes = new Uint8Array(buffer);
      setPdfBytes(bytes);

      const summary = await scanPdfFileLocally(bytes, (current, total) => {
        setScanProgress({ current, total });
      });

      setScanResult(summary);
      // Prefer Standalone suggested pages by default
      const initialPages =
        summary.detectedStandalonePages.length > 0
          ? summary.detectedStandalonePages.slice(0, 12)
          : summary.suggestedPages;
      setPreferredBasis('standalone');
      setPageRangeInput(formatPageRanges(initialPages));
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Unable to read this PDF.';
      setScanError(
        `Could not scan PDF text locally: ${message}. Ensure the file is a valid, uncorrupted PDF.`
      );
      setScanResult(null);
      setPdfBytes(null);
    } finally {
      setScanning(false);
      setScanProgress(null);
    }
  };

  const handleToggleCandidatePage = (pageNumber: number) => {
    if (!scanResult) return;
    const current = new Set(parsedPages.pages);
    if (current.has(pageNumber)) current.delete(pageNumber);
    else current.add(pageNumber);
    setPageRangeInput(formatPageRanges([...current]));
  };

  const handleSwitchBasis = (nextBasis: PreferredBasis) => {
    setPreferredBasis(nextBasis);
    setImportSummary(null);
    // If extraction has not run yet and scan detected pages for the target basis, offer them cleanly
    if (rows.length === 0 && scanResult) {
      const targetPages =
        nextBasis === 'standalone'
          ? scanResult.detectedStandalonePages
          : scanResult.detectedConsolidatedPages;
      if (targetPages.length > 0) {
        setPageRangeInput(formatPageRanges(targetPages.slice(0, 12)));
      }
    }
  };

  const runBatches = async (batchList: PdfBatchState[], indicesToRun: number[]) => {
    if (!pdfBytes || !consentChecked) return;
    setExtracting(true);
    setExtractError(null);
    setImportSummary(null);

    let workingRows = [...rows];
    const nextNotes = [...extractionNotes];
    let encounteredError = false;

    for (const idx of indicesToRun) {
      const target = batchList[idx];
      if (!target) continue;

      setBatches((prev) =>
        prev.map((b, i) => (i === idx ? { ...b, status: 'processing', errorMessage: undefined } : b))
      );

      try {
        const sliced = await slicePdfPages(pdfBytes, target.pages);
        const response = await extractFinancialPdfBatch({
          fileName,
          base64Data: sliced.base64Data,
          preferredBasis,
          originalPages: sliced.pageMap,
          userConsentConfirmed: true,
        });

        const normalized = normalizeExtractedBatchRows(
          response.rows ?? [],
          sliced.pageMap,
          response.detectedUnit,
          response.detectedCurrency,
          response.detectedBasis
        );

        workingRows = dedupeExtractedRows([...workingRows, ...normalized]);
        setRows(workingRows);

        if (response.notes && response.notes.trim()) {
          nextNotes.push(`Pages ${formatPageRanges(target.pages)}: ${response.notes.trim()}`);
          setExtractionNotes([...nextNotes]);
        }

        const nonNullCount = normalized.filter((r) => r.amount !== null).length;
        setBatches((prev) =>
          prev.map((b, i) =>
            i === idx ? { ...b, status: 'succeeded', extractedCount: nonNullCount } : b
          )
        );
      } catch (err: unknown) {
        encounteredError = true;
        const message = err instanceof Error ? err.message : 'Batch extraction failed.';
        setBatches((prev) =>
          prev.map((b, i) => (i === idx ? { ...b, status: 'failed', errorMessage: message } : b))
        );
      }
    }

    if (encounteredError) {
      setExtractError(
        'One or more PDF page batches failed to extract. Already extracted batches were kept—click Retry Failed Batches to try again.'
      );
    }

    setExtracting(false);
  };

  const handleStartExtraction = async () => {
    if (!pdfBytes || !scanResult || parsedPages.error || parsedPages.pages.length === 0) return;
    if (!consentChecked) {
      setExtractError('Please confirm consent before sending selected PDF pages to Gemini.');
      return;
    }

    resetExtractionState();
    const pageGroups = chunkPagesIntoBatches(parsedPages.pages, PDF_MAX_PAGES_PER_BATCH);
    const initialBatches: PdfBatchState[] = pageGroups.map((pages, batchIndex) => ({
      batchIndex,
      pages,
      status: 'idle',
    }));
    setBatches(initialBatches);
    await runBatches(
      initialBatches,
      initialBatches.map((_, idx) => idx)
    );
  };

  const handleRetryFailedBatches = async () => {
    const failedIndices = batches
      .map((b, i) => (b.status === 'failed' ? i : -1))
      .filter((i) => i >= 0);
    if (failedIndices.length === 0) return;
    await runBatches(batches, failedIndices);
  };

  const handleAmountChange = (row: ExtractedPdfRow, rawText: string) => {
    setEditingAmounts((prev) => ({ ...prev, [row.id]: rawText }));
    const trimmed = rawText.trim();

    if (trimmed === '' || trimmed.toLowerCase() === 'not found') {
      setAmountErrors((prev) => {
        const copy = { ...prev };
        delete copy[row.id];
        return copy;
      });
      setRows((prev) =>
        prev.map((r) =>
          r.id === row.id ? { ...r, amount: null, reviewStatus: 'not_found' } : r
        )
      );
      return;
    }

    const parsed = parseStrictNumber(trimmed);
    if (parsed === null) {
      setAmountErrors((prev) => ({ ...prev, [row.id]: 'Enter a valid number' }));
      return;
    }

    setAmountErrors((prev) => {
      const copy = { ...prev };
      delete copy[row.id];
      return copy;
    });
    setRows((prev) =>
      prev.map((r) =>
        r.id === row.id
          ? {
              ...r,
              amount: parsed,
              reviewStatus: r.reviewStatus === 'not_found' ? 'pending' : r.reviewStatus,
            }
          : r
      )
    );
  };

  const handleUnitChange = (rowId: string, nextUnit: PdfAmountUnit) => {
    setRows((prev) =>
      prev.map((r) => (r.id === rowId ? { ...r, originalUnit: nextUnit } : r))
    );
  };

  const handleCurrencyChange = (rowId: string, currency: string) => {
    setRows((prev) =>
      prev.map((r) =>
        r.id === rowId ? { ...r, originalCurrency: currency.toUpperCase().slice(0, 8) } : r
      )
    );
  };

  const handleFyChange = (rowId: string, fyText: string) => {
    setRows((prev) =>
      prev.map((r) => (r.id === rowId ? { ...r, financialYear: fyText } : r))
    );
  };

  const handleFyBlur = (rowId: string, fyText: string) => {
    setRows((prev) =>
      prev.map((r) =>
        r.id === rowId ? { ...r, financialYear: normalizePdfFinancialYear(fyText) } : r
      )
    );
  };

  const handleReviewStatusChange = (rowId: string, status: PdfReviewStatus) => {
    setRows((prev) =>
      prev.map((r) => {
        if (r.id !== rowId) return r;
        if (status === 'approved' && r.amount === null) return r;
        return { ...r, reviewStatus: status };
      })
    );
  };

  const handleBulkApproveVisible = () => {
    const visibleIds = new Set(visibleRows.map((r) => r.id));
    setRows((prev) =>
      prev.map((r) =>
        visibleIds.has(r.id) && r.amount !== null ? { ...r, reviewStatus: 'approved' } : r
      )
    );
  };

  const handleBulkRejectVisible = () => {
    const visibleIds = new Set(visibleRows.map((r) => r.id));
    setRows((prev) =>
      prev.map((r) =>
        visibleIds.has(r.id) && r.amount !== null ? { ...r, reviewStatus: 'rejected' } : r
      )
    );
  };

  const executeImport = (plan: PdfImportPlan, allowOverwrite: boolean) => {
    const result = mergeApprovedPdfExtractions(company.statements, plan, allowOverwrite);
    const latestFy = result.touchedYears[result.touchedYears.length - 1];
    onSaveStatements(result.statements, latestFy);
    setImportSummary({
      appliedCount: result.appliedCount,
      skippedConflictCount: result.skippedConflictCount,
      touchedYears: result.touchedYears,
      overwroteExisting: allowOverwrite && plan.conflicts.length > 0,
    });
    setPendingImportPlan(null);
  };

  const handleReviewAndImportClick = () => {
    setShowZeroApprovedNotice(false);
    const plan = computePdfImportPlan(rows, company.statements, preferredBasis);
    if (plan.items.length === 0) {
      setShowZeroApprovedNotice(true);
      return;
    }
    if (plan.conflicts.length > 0) {
      setPendingImportPlan(plan);
      return;
    }
    executeImport(plan, false);
  };

  const candidatePagesToShow = useMemo(() => {
    if (!scanResult) return [];
    return scanResult.pages.filter((p) => p.score >= 4 || p.tags.length > 0).slice(0, 24);
  }, [scanResult]);

  const conflictModalMessage = useMemo(() => {
    if (!pendingImportPlan) return '';
    const sample = pendingImportPlan.conflicts.slice(0, 6);
    const lines = sample.map(
      (c) =>
        `${c.financialYear} — ${c.fieldLabel}: existing ${formatINR(c.existingValue, unit)} → new ${formatINR(c.newValue, unit)}`
    );
    const extra =
      pendingImportPlan.conflicts.length > sample.length
        ? ` (+${pendingImportPlan.conflicts.length - sample.length} more conflict(s))`
        : '';
    return `${pendingImportPlan.conflicts.length} approved figure(s) differ from existing values in ${company.profile.name}. Overwrite existing records?\n\n${lines.join('\n')}${extra}`;
  }, [pendingImportPlan, company.profile.name, unit]);

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Financial PDF Extractor"
        subtitle={`Upload annual reports or audited financial statements for ${company.profile.name}, review 13 core figures, and import only approved values into Financial Analysis.`}
      />

      {/* Server health notice if Gemini is not configured */}
      {serverHealth.status !== 'checking' && !serverHealth.geminiConfigured && (
        <div className="bg-[#FFFBEB] border border-[#FDE68A] rounded-lg p-4 flex items-start gap-3">
          <AlertCircle className="w-5 h-5 text-[#B45309] shrink-0 mt-0.5" />
          <div className="text-sm text-[#92400E]">
            <p className="font-semibold">Gemini extraction service is not configured on the server.</p>
            <p className="mt-0.5">
              Set <span className="font-mono text-xs">GEMINI_API_KEY</span> on the server environment to enable PDF extraction. All API keys stay strictly server-side.
            </p>
          </div>
        </div>
      )}

      {/* Step 1: Upload PDF */}
      <div className="bg-white border border-slate-200 rounded-lg p-6 space-y-5">
        <div className="flex items-center justify-between gap-4 flex-wrap">
          <div>
            <h2 className="text-base font-semibold text-slate-900">1. Upload Financial PDF</h2>
            <p className="text-sm text-slate-600 mt-0.5">
              Supports annual reports, audited financial statements, and statement PDFs. Embedded text is scanned locally in your browser first to locate relevant pages.
            </p>
          </div>
          {fileName && (
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={scanning || extracting}
              className="px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer disabled:opacity-50"
            >
              Change PDF
            </button>
          )}
        </div>

        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,application/pdf"
          className="hidden"
          onChange={(e) => {
            void handleFileSelected(e.target.files?.[0]);
            e.target.value = '';
          }}
        />

        {!fileName ? (
          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              void handleFileSelected(e.dataTransfer.files?.[0]);
            }}
            onClick={() => fileInputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                fileInputRef.current?.click();
              }
            }}
            className="border-2 border-dashed border-slate-300 rounded-lg p-10 text-center hover:border-[#0F766E] hover:bg-[#F8FAFC] transition-colors cursor-pointer"
          >
            <Upload className="w-8 h-8 text-slate-400 mx-auto" />
            <p className="mt-3 text-sm font-medium text-slate-900">
              Drop a financial statement PDF here, or click to browse
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Extracts only the 13 core figures. Missing lines are always shown as &ldquo;Not Found&rdquo;.
            </p>
          </div>
        ) : (
          <div className="flex items-center justify-between gap-4 bg-[#F8FAFC] border border-slate-200 rounded-md px-4 py-3">
            <div className="flex items-center gap-3 min-w-0">
              <FileText className="w-5 h-5 text-[#0F766E] shrink-0" />
              <div className="min-w-0">
                <p className="text-sm font-medium text-slate-900 truncate">{fileName}</p>
                <p className="text-xs text-slate-500">
                  {(fileSize / (1024 * 1024)).toFixed(2)} MB
                  {scanResult ? ` • ${scanResult.totalPages} page${scanResult.totalPages === 1 ? '' : 's'}` : ''}
                </p>
              </div>
            </div>
            {scanning && (
              <div className="flex items-center gap-2 text-xs font-medium text-[#0F766E] shrink-0">
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>
                  Scanning pages
                  {scanProgress && scanProgress.total > 0
                    ? ` (${scanProgress.current}/${scanProgress.total})`
                    : '…'}
                </span>
              </div>
            )}
          </div>
        )}

        {scanError && (
          <div className="bg-[#FEF2F2] border border-[#FECACA] rounded-md p-3 flex items-start gap-2.5 text-sm text-[#B91C1C]">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{scanError}</span>
          </div>
        )}
      </div>

      {/* Step 2: Page Selection, Basis Toggle & Consent */}
      {scanResult && (
        <div className="bg-white border border-slate-200 rounded-lg p-6 space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                2. Confirm Statement Basis &amp; Pages
              </h2>
              <p className="text-sm text-slate-600 mt-0.5">
                {scanResult.isLikelyScanned
                  ? 'This PDF appears to be scanned/image-only with minimal embedded text. Enter the financial statement page numbers manually below.'
                  : `Auto-detected ${candidatePagesToShow.length} candidate financial statement page(s) across ${scanResult.totalPages} total pages.`}
              </p>
            </div>

            {/* Preferred Basis Toggle */}
            <div
              className="flex items-center bg-slate-100 p-0.5 rounded-md border border-slate-200 shrink-0 self-start"
              role="group"
              aria-label="Statement basis"
            >
              {(['standalone', 'consolidated'] as PreferredBasis[]).map((basis) => (
                <button
                  key={basis}
                  type="button"
                  onClick={() => handleSwitchBasis(basis)}
                  className={`px-3 py-1.5 text-xs font-medium rounded transition-colors cursor-pointer whitespace-nowrap ${
                    preferredBasis === basis
                      ? 'bg-white text-slate-900 shadow-xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {basis === 'standalone' ? 'Standalone (Default)' : 'Consolidated'}
                </button>
              ))}
            </div>
          </div>

          {scanResult.isLikelyScanned && (
            <div className="bg-[#FFFBEB] border border-[#FDE68A] rounded-md p-3 text-xs text-[#92400E]">
              Image-only PDF detected. Enter specific Balance Sheet, P&amp;L, and Cash Flow page numbers below (e.g., <span className="font-mono">1-5</span>). Large page sets are automatically split into batches of {PDF_MAX_PAGES_PER_BATCH} pages.
            </div>
          )}

          {/* Auto-detected page chips */}
          {candidatePagesToShow.length > 0 && (
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2 text-xs text-slate-600">
                <span>Detected Financial Statement Pages (click to toggle selection):</span>
                <span className="font-medium text-slate-700">
                  {scanResult.hasStandalone ? `Standalone: ${scanResult.detectedStandalonePages.length}p` : 'Standalone: not tagged'}
                  {' • '}
                  {scanResult.hasConsolidated ? `Consolidated: ${scanResult.detectedConsolidatedPages.length}p` : 'Consolidated: not tagged'}
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                {candidatePagesToShow.map((p) => {
                  const isSelected = parsedPages.pages.includes(p.pageNumber);
                  return (
                    <button
                      key={p.pageNumber}
                      type="button"
                      onClick={() => handleToggleCandidatePage(p.pageNumber)}
                      title={p.preview}
                      className={`px-2.5 py-1.5 text-xs font-medium rounded-md border transition-colors cursor-pointer flex items-center gap-1.5 ${
                        isSelected
                          ? 'bg-[#0F766E] text-white border-[#0F766E]'
                          : 'bg-white text-slate-700 border-slate-300 hover:bg-slate-50'
                      }`}
                    >
                      <span className="font-num">p. {p.pageNumber}</span>
                      {p.tags.length > 0 && (
                        <span
                          className={`text-[10px] ${isSelected ? 'text-teal-100' : 'text-slate-500'}`}
                        >
                          {p.tags.map((t) => TAG_LABEL[t]).join(' / ')}
                        </span>
                      )}
                      {p.basisHint !== 'unknown' && (
                        <span
                          className={`text-[10px] uppercase ${
                            isSelected ? 'text-teal-100' : 'text-slate-400'
                          }`}
                        >
                          {p.basisHint === 'standalone' ? 'S' : 'C'}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Manual page range override */}
          <div className="grid grid-cols-1 sm:grid-cols-[1fr_auto] gap-3 items-start">
            <div>
              <label htmlFor="pdf-page-range" className="block text-xs font-medium text-slate-700 mb-1">
                Selected Pages (manual override allowed)
              </label>
              <input
                id="pdf-page-range"
                type="text"
                value={pageRangeInput}
                onChange={(e) => setPageRangeInput(e.target.value)}
                placeholder="e.g., 12-15, 48-51"
                disabled={extracting}
                className="w-full px-3 py-2 text-sm font-num border border-slate-300 rounded-md focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
              />
              {parsedPages.error ? (
                <p className="mt-1 text-xs text-[#B91C1C]">{parsedPages.error}</p>
              ) : (
                <p className="mt-1 text-xs text-slate-500">
                  {parsedPages.pages.length} page(s) selected — processed in{' '}
                  {Math.max(1, Math.ceil(parsedPages.pages.length / PDF_MAX_PAGES_PER_BATCH))} batch(es) of up to {PDF_MAX_PAGES_PER_BATCH} pages.
                </p>
              )}
            </div>
          </div>

          {/* Explicit user consent */}
          <div className="bg-[#F8FAFC] border border-slate-200 rounded-md p-4 space-y-3">
            <label className="flex items-start gap-2.5 text-sm text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={consentChecked}
                onChange={(e) => setConsentChecked(e.target.checked)}
                disabled={extracting}
                className="mt-1 h-4 w-4 rounded border-slate-300 text-[#0F766E] focus:ring-[#0F766E]"
              />
              <span>
                <span className="font-medium text-slate-900">I consent to sending only the selected PDF pages</span>{' '}
                to the server-side Gemini extraction service. API keys stay server-side and documents are processed without storage retention.
              </span>
            </label>

            <div className="flex items-center justify-between gap-3 flex-wrap">
              <div className="flex items-center gap-1.5 text-xs text-slate-500">
                <ShieldCheck className="w-4 h-4 text-[#0F766E]" />
                <span>Strictly 13 figures • Zero invented values • No overwrite without confirmation</span>
              </div>
              <div className="flex items-center gap-2">
                {failedBatchesCount > 0 && !extracting && (
                  <button
                    type="button"
                    onClick={() => void handleRetryFailedBatches()}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 text-sm font-medium text-[#B45309] bg-[#FFFBEB] border border-[#FDE68A] rounded-md hover:bg-[#FEF3C7] cursor-pointer"
                  >
                    <RefreshCw className="w-4 h-4" />
                    Retry Failed ({failedBatchesCount})
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => void handleStartExtraction()}
                  disabled={
                    extracting ||
                    !consentChecked ||
                    Boolean(parsedPages.error) ||
                    parsedPages.pages.length === 0 ||
                    (serverHealth.status !== 'checking' && !serverHealth.geminiConfigured)
                  }
                  className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {extracting ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      Extracting…
                    </>
                  ) : (
                    <>Extract Financial Figures</>
                  )}
                </button>
              </div>
            </div>
          </div>

          {/* Batch Progress Indicator */}
          {batches.length > 0 && (
            <div className="space-y-2.5 pt-1">
              <div className="flex items-center justify-between text-xs text-slate-600">
                <span>
                  Batch Progress: {completedBatchesCount} of {batches.length} succeeded
                  {failedBatchesCount > 0 ? ` (${failedBatchesCount} failed)` : ''}
                </span>
                <span className="font-num">
                  {Math.round(((completedBatchesCount + failedBatchesCount) / batches.length) * 100)}%
                </span>
              </div>
              <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                <div
                  className={`h-full transition-all duration-300 ${
                    failedBatchesCount > 0 ? 'bg-[#D97706]' : 'bg-[#0F766E]'
                  }`}
                  style={{
                    width: `${Math.round(((completedBatchesCount + failedBatchesCount) / batches.length) * 100)}%`,
                  }}
                />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
                {batches.map((b) => (
                  <div
                    key={b.batchIndex}
                    className={`px-3 py-2 text-xs rounded-md border flex items-center justify-between gap-2 ${
                      b.status === 'succeeded'
                        ? 'bg-[#F0FDF4] border-[#BBF7D0] text-[#15803D]'
                        : b.status === 'failed'
                        ? 'bg-[#FEF2F2] border-[#FECACA] text-[#B91C1C]'
                        : b.status === 'processing'
                        ? 'bg-[#F0FDFA] border-[#99F6E4] text-[#0F766E]'
                        : 'bg-slate-50 border-slate-200 text-slate-600'
                    }`}
                  >
                    <span className="font-medium truncate">
                      Batch {b.batchIndex + 1} (p. {formatPageRanges(b.pages)})
                    </span>
                    <span className="shrink-0 flex items-center gap-1">
                      {b.status === 'processing' && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                      {b.status === 'succeeded' && `${b.extractedCount ?? 0} found`}
                      {b.status === 'failed' && 'Failed'}
                      {b.status === 'idle' && 'Queued'}
                    </span>
                  </div>
                ))}
              </div>
              {batches
                .filter((b) => b.status === 'failed' && b.errorMessage)
                .map((b) => (
                  <p key={`err-${b.batchIndex}`} className="text-xs text-[#B91C1C]">
                    Batch {b.batchIndex + 1}: {b.errorMessage}
                  </p>
                ))}
            </div>
          )}

          {extractError && (
            <div className="bg-[#FEF2F2] border border-[#FECACA] rounded-md p-3 flex items-start gap-2.5 text-sm text-[#B91C1C]">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{extractError}</span>
            </div>
          )}
        </div>
      )}

      {/* Import Success Banner */}
      {importSummary && (
        <div className="bg-[#F0FDF4] border border-[#BBF7D0] rounded-lg p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="flex items-start gap-2.5 text-sm text-[#15803D]">
            <CheckCircle2 className="w-5 h-5 shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold">
                Imported {importSummary.appliedCount} approved figure(s) for{' '}
                {importSummary.touchedYears.join(', ')}.
              </p>
              <p className="text-xs mt-0.5 text-[#166534]">
                Existing ratios, early warnings, and cash flows have been recalculated automatically.
                {importSummary.skippedConflictCount > 0
                  ? ` ${importSummary.skippedConflictCount} conflicting field(s) were preserved unchanged.`
                  : ''}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => onNavigate('ratios')}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-[#15803D] rounded-md hover:bg-[#166534] cursor-pointer"
            >
              View Ratio Analysis
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={() => onNavigate('financial-data')}
              className="px-3 py-1.5 text-xs font-medium text-[#15803D] bg-white border border-[#BBF7D0] rounded-md hover:bg-[#F0FDF4] cursor-pointer"
            >
              Open Financial Data
            </button>
          </div>
        </div>
      )}

      {/* Step 3: Editable Review Table */}
      {rows.length > 0 && (
        <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <div className="p-5 border-b border-slate-200 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                3. Review &amp; Approve Extracted Figures
              </h2>
              <p className="text-sm text-slate-600 mt-0.5">
                Showing <span className="font-semibold text-slate-900">{visibleBasisLabel}</span> figures
                {visibleYears.length > 0 ? ` (${visibleYears.join(', ')})` : ''} • {foundVisibleCount} found • {approvedVisibleCount} approved for import.
              </p>
            </div>

            <div className="flex items-center gap-2 flex-wrap">
              {/* Basis switcher inside review table */}
              {(availableBases.standalone || availableBases.consolidated) && (
                <div className="flex items-center bg-slate-100 p-0.5 rounded-md border border-slate-200">
                  {(['standalone', 'consolidated'] as PreferredBasis[]).map((basis) => {
                    const hasData = basis === 'standalone' ? availableBases.standalone : availableBases.consolidated;
                    return (
                      <button
                        key={basis}
                        type="button"
                        onClick={() => handleSwitchBasis(basis)}
                        disabled={!hasData && preferredBasis !== basis}
                        className={`px-2.5 py-1 text-xs font-medium rounded transition-colors cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed ${
                          preferredBasis === basis
                            ? 'bg-white text-slate-900 shadow-xs'
                            : 'text-slate-600 hover:text-slate-900'
                        }`}
                      >
                        {basis === 'standalone' ? 'Standalone' : 'Consolidated'}
                      </button>
                    );
                  })}
                </div>
              )}

              <button
                type="button"
                onClick={handleBulkApproveVisible}
                disabled={foundVisibleCount === 0}
                className="px-3 py-1.5 text-xs font-medium text-[#15803D] bg-[#F0FDF4] border border-[#BBF7D0] rounded-md hover:bg-[#DCFCE7] cursor-pointer disabled:opacity-40"
              >
                Approve All Found
              </button>
              <button
                type="button"
                onClick={handleBulkRejectVisible}
                disabled={foundVisibleCount === 0}
                className="px-3 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer disabled:opacity-40"
              >
                Reject All
              </button>
              <button
                type="button"
                onClick={handleReviewAndImportClick}
                className="inline-flex items-center gap-1.5 px-4 py-1.5 text-xs font-semibold text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer"
              >
                <Check className="w-3.5 h-3.5" />
                Review &amp; Import ({approvedVisibleCount})
              </button>
            </div>
          </div>

          {showZeroApprovedNotice && (
            <div className="px-5 py-3 bg-[#FFFBEB] border-b border-[#FDE68A] text-xs text-[#92400E] flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>
                No figures are approved yet. Click the check button next to values you want to import (or use &ldquo;Approve All Found&rdquo;), then click Review &amp; Import.
              </span>
            </div>
          )}

          {extractionNotes.length > 0 && (
            <div className="px-5 py-3 bg-[#F8FAFC] border-b border-slate-200 text-xs text-slate-600 space-y-1">
              {extractionNotes.map((note, idx) => (
                <p key={idx}>{note}</p>
              ))}
            </div>
          )}

          <div className="overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr className="bg-[#F8FAFC] border-b border-slate-200 text-left text-xs font-semibold text-slate-600 uppercase tracking-wider">
                  <th className="py-3 px-4">Financial Field</th>
                  <th className="py-3 px-3 w-32">Financial Year</th>
                  <th className="py-3 px-3 w-48 text-right">Extracted Amount</th>
                  <th className="py-3 px-3 w-48">Original Currency &amp; Unit</th>
                  <th className="py-3 px-3 w-24 text-center">PDF Page</th>
                  <th className="py-3 px-4 w-44 text-right">Review Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {visibleRows.map((row) => {
                  const displayRaw =
                    editingAmounts[row.id] !== undefined
                      ? editingAmounts[row.id]
                      : row.amount === null
                      ? ''
                      : String(row.amount);
                  const inrValue = convertToRupees(row.amount, row.originalUnit);
                  const hasErr = Boolean(amountErrors[row.id]);

                  return (
                    <tr
                      key={row.id}
                      className={`${
                        row.reviewStatus === 'rejected'
                          ? 'bg-slate-50/70 opacity-70'
                          : row.amount === null
                          ? 'bg-[#F8FAFC]/50'
                          : 'bg-white'
                      } hover:bg-[#F8FAFC] transition-colors`}
                    >
                      <td className="py-3 px-4 align-top">
                        <div className="font-medium text-slate-900">{row.fieldLabel}</div>
                        <div className="text-[11px] text-slate-500 mt-0.5 leading-snug">
                          {row.sourceLabel ? `Source: "${row.sourceLabel}" • ` : ''}
                          {row.targetMappingNote}
                        </div>
                      </td>

                      <td className="py-3 px-3 align-top">
                        <input
                          type="text"
                          value={row.financialYear}
                          aria-label={`Financial year for ${row.fieldLabel}`}
                          onChange={(e) => handleFyChange(row.id, e.target.value)}
                          onBlur={(e) => handleFyBlur(row.id, e.target.value)}
                          className="w-full px-2 py-1.5 text-xs font-medium text-slate-800 border border-slate-300 rounded focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
                        />
                      </td>

                      <td className="py-3 px-3 align-top text-right">
                        <input
                          type="text"
                          value={displayRaw}
                          placeholder="Not Found"
                          aria-label={`Amount for ${row.fieldLabel} ${row.financialYear}`}
                          onChange={(e) => handleAmountChange(row, e.target.value)}
                          className={`w-full px-2 py-1.5 text-xs text-right font-num border rounded focus:outline-none focus:ring-2 focus:ring-[#0F766E] ${
                            hasErr
                              ? 'border-[#B91C1C] bg-[#FEF2F2]'
                              : row.amount === null
                              ? 'border-slate-200 text-slate-500 italic'
                              : 'border-slate-300 text-slate-900'
                          }`}
                        />
                        {hasErr ? (
                          <p className="text-[11px] text-[#B91C1C] mt-0.5">{amountErrors[row.id]}</p>
                        ) : inrValue !== null ? (
                          <p className="text-[11px] text-slate-500 font-num mt-0.5">
                            = {formatINR(inrValue, unit)}
                          </p>
                        ) : (
                          <p className="text-[11px] text-slate-400 mt-0.5">Not Found</p>
                        )}
                      </td>

                      <td className="py-3 px-3 align-top">
                        <div className="flex items-center gap-1.5">
                          <input
                            type="text"
                            value={row.originalCurrency}
                            aria-label={`Currency for ${row.fieldLabel}`}
                            onChange={(e) => handleCurrencyChange(row.id, e.target.value)}
                            className="w-14 px-1.5 py-1.5 text-xs font-medium text-slate-800 border border-slate-300 rounded focus:outline-none focus:ring-2 focus:ring-[#0F766E] uppercase"
                          />
                          <select
                            value={row.originalUnit}
                            aria-label={`Unit for ${row.fieldLabel}`}
                            onChange={(e) =>
                              handleUnitChange(row.id, e.target.value as PdfAmountUnit)
                            }
                            className="flex-1 min-w-0 px-1.5 py-1.5 text-xs text-slate-800 bg-white border border-slate-300 rounded focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
                          >
                            {PDF_UNIT_OPTIONS.map((u) => (
                              <option key={u} value={u}>
                                {PDF_UNIT_LABEL[u]}
                              </option>
                            ))}
                          </select>
                        </div>
                      </td>

                      <td className="py-3 px-3 align-top text-center font-num text-xs text-slate-700">
                        {row.pageNumber !== null ? `p. ${row.pageNumber}` : '—'}
                      </td>

                      <td className="py-3 px-4 align-top">
                        <div className="flex items-center justify-end gap-1.5">
                          <span
                            className={`inline-flex items-center px-2 py-0.5 text-[11px] font-semibold border rounded whitespace-nowrap ${REVIEW_BADGE_CLASS[row.reviewStatus]}`}
                          >
                            {REVIEW_LABEL[row.reviewStatus]}
                          </span>
                          {row.amount !== null && (
                            <>
                              <button
                                type="button"
                                onClick={() => handleReviewStatusChange(row.id, 'approved')}
                                title="Approve for import"
                                aria-label={`Approve ${row.fieldLabel} ${row.financialYear}`}
                                className={`p-1 rounded border cursor-pointer transition-colors ${
                                  row.reviewStatus === 'approved'
                                    ? 'bg-[#15803D] text-white border-[#15803D]'
                                    : 'bg-white text-slate-600 border-slate-300 hover:bg-[#F0FDF4] hover:text-[#15803D]'
                                }`}
                              >
                                <Check className="w-3.5 h-3.5" />
                              </button>
                              <button
                                type="button"
                                onClick={() => handleReviewStatusChange(row.id, 'rejected')}
                                title="Exclude from import"
                                aria-label={`Reject ${row.fieldLabel} ${row.financialYear}`}
                                className={`p-1 rounded border cursor-pointer transition-colors ${
                                  row.reviewStatus === 'rejected'
                                    ? 'bg-[#B91C1C] text-white border-[#B91C1C]'
                                    : 'bg-white text-slate-600 border-slate-300 hover:bg-[#FEF2F2] hover:text-[#B91C1C]'
                                }`}
                              >
                                <X className="w-3.5 h-3.5" />
                              </button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="px-5 py-3 bg-[#F8FAFC] border-t border-slate-200 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 text-xs text-slate-600">
            <span>
              Composite totals (Equity/Net Worth, Total Borrowings) never erase existing Reserves or Short-Term Borrowing splits unless overwritten. Reported EBITDA, PBT, and PAT are stored as reference checks without inventing COGS or Tax.
            </span>
          </div>
        </div>
      )}

      {/* Overwrite Confirmation Modal */}
      <ConfirmModal
        open={pendingImportPlan !== null}
        title="Confirm Overwrite of Existing Financial Records"
        message={conflictModalMessage}
        confirmLabel="Overwrite & Import Approved"
        destructive
        onConfirm={() => {
          if (pendingImportPlan) {
            executeImport(pendingImportPlan, true);
          }
        }}
        onCancel={() => setPendingImportPlan(null)}
      />
    </div>
  );
}
