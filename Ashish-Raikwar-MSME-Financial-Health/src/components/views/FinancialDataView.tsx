import React, { useState } from 'react';
import {
  CompanyWorkspace,
  DisplayUnit,
  FinancialStatement,
  NullableNumber,
} from '../../types/financial';
import { deriveBalanceSheet, derivePnL } from '../../engines/financialEngine';
import {
  applyAutoOpeningBalances,
  autoMapStatementColumns,
  buildAndValidateStatements,
  buildStatementCsvTemplate,
  downloadStatementExcelTemplate,
  MappedStatementValidationResult,
  ParsedSheetData,
  parseSpreadsheetFile,
  revalidateStatements,
  STATEMENT_FIELD_DEFS,
} from '../../engines/validationEngine';
import {
  buildStatementsFromScreener,
  mergeScreenerStatements,
  parseScreenerExcelFile,
  ScreenerParsedWorkbook,
  ScreenerSourceCheck,
} from '../../engines/screenerImportEngine';
import {
  ExtractedDocumentResult,
  ExtractedDocumentRow,
  requestDocumentExtraction,
  ServerHealthStatus,
} from '../../services/aiService';
import { triggerTextDownload } from '../../services/storageService';
import { formatINR, parseStrictNumber, UNIT_LABEL } from '../../utils/formatters';
import { SectionHeader } from '../shared/RiskBadge';

type DataTab = 'manual' | 'upload' | 'document';

export function FinancialDataView({
  company,
  unit,
  serverHealth,
  onSaveStatements,
}: {
  company: CompanyWorkspace;
  unit: DisplayUnit;
  serverHealth: ServerHealthStatus;
  onSaveStatements: (statements: FinancialStatement[]) => void;
}) {
  const [tab, setTab] = useState<DataTab>('manual');
  const [newYearLabel, setNewYearLabel] = useState('');
  const [saveMessage, setSaveMessage] = useState<string | null>(null);

  // Excel/CSV Upload state
  const [uploadMode, setUploadMode] = useState<'standard' | 'screener'>('standard');
  const [parsedSheet, setParsedSheet] = useState<ParsedSheetData | null>(null);
  const [columnMapping, setColumnMapping] = useState<Record<string, string>>({});
  const [validationResult, setValidationResult] =
    useState<MappedStatementValidationResult | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [previewRev, setPreviewRev] = useState(0);
  const [showOptionalManual, setShowOptionalManual] = useState(false);
  const [showOptionalPreview, setShowOptionalPreview] = useState(false);

  // Screener.in Export-to-Excel (.xlsx) state
  const [screenerParsed, setScreenerParsed] = useState<ScreenerParsedWorkbook | null>(null);
  const [screenerUnit, setScreenerUnit] = useState<DisplayUnit>('crores');
  const [screenerPeriods, setScreenerPeriods] = useState<string[]>([]);
  const [screenerDebtPlacement, setScreenerDebtPlacement] = useState<'longTerm' | 'shortTerm'>('longTerm');
  const [screenerNotes, setScreenerNotes] = useState<string[]>([]);
  const [screenerWarnings, setScreenerWarnings] = useState<string[]>([]);
  const [screenerSourceChecks, setScreenerSourceChecks] = useState<ScreenerSourceCheck[]>([]);
  const [replacePreviousScreener, setReplacePreviousScreener] = useState(true);
  const [screenerError, setScreenerError] = useState<string | null>(null);

  // Document Extraction state
  const [docFile, setDocFile] = useState<File | null>(null);
  const [docConsent, setDocConsent] = useState(false);
  const [docLoading, setDocLoading] = useState(false);
  const [docError, setDocError] = useState<string | null>(null);
  const [docResult, setDocResult] = useState<ExtractedDocumentResult | null>(null);
  const [docYear, setDocYear] = useState('FY 2025-26');
  const [docEditableRows, setDocEditableRows] = useState<ExtractedDocumentRow[]>([]);

  const sortedStatements = [...company.statements].sort((a, b) =>
    a.financialYear.localeCompare(b.financialYear)
  );

  const flashMsg = (msg: string) => {
    setSaveMessage(msg);
    setTimeout(() => setSaveMessage(null), 4000);
  };

  const updateCell = (
    stmtId: string,
    section: 'pnl' | 'balanceSheet' | 'additional',
    fieldKey: string,
    rawValue: string
  ) => {
    const parsed = parseStrictNumber(rawValue);
    const updated = company.statements.map((s) => {
      if (s.id !== stmtId) return s;
      return {
        ...s,
        [section]: {
          ...s[section],
          [fieldKey]: rawValue.trim() === '' ? null : parsed,
        },
      };
    });
    onSaveStatements(updated);
  };

  const addFinancialYear = () => {
    const label = newYearLabel.trim();
    if (!label) return;
    if (company.statements.some((s) => s.financialYear.toLowerCase() === label.toLowerCase())) {
      flashMsg(`Financial year "${label}" already exists.`);
      return;
    }
    const emptyStmt: FinancialStatement = {
      id: `fy-${Date.now()}`,
      financialYear: label,
      pnl: {
        revenueFromOperations: null,
        otherIncome: null,
        costOfGoodsSold: null,
        employeeExpenses: null,
        otherOperatingExpenses: null,
        depreciation: null,
        interest: null,
        tax: null,
      },
      balanceSheet: {
        capitalEquity: null,
        reserves: null,
        longTermBorrowings: null,
        shortTermBorrowings: null,
        tradePayables: null,
        otherCurrentLiabilities: null,
        otherNonCurrentLiabilities: null,
        netFixedAssets: null,
        inventory: null,
        tradeReceivables: null,
        cashAndBank: null,
        otherCurrentAssets: null,
        otherNonCurrentAssets: null,
        intangibleAssets: null,
      },
      additional: {
        scheduledPrincipalRepayment: null,
        operatingCashFlow: null,
        capitalExpenditure: null,
        openingReceivables: null,
        openingInventory: null,
        openingPayables: null,
      },
    };
    onSaveStatements([...company.statements, emptyStmt]);
    setNewYearLabel('');
    flashMsg(`Added comparative period ${label}.`);
  };

  const handleSpreadsheetUpload = async (file: File | undefined) => {
    if (!file) return;
    setUploadError(null);
    setValidationResult(null);
    try {
      const parsed = await parseSpreadsheetFile(file);
      const autoMap = autoMapStatementColumns(parsed.headers);
      setParsedSheet(parsed);
      setColumnMapping(autoMap);
      const result = buildAndValidateStatements(
        parsed.rows,
        autoMap,
        company.statements.map((s) => s.financialYear)
      );
      setValidationResult(result);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Unable to parse spreadsheet.');
      setParsedSheet(null);
    }
  };

  const rerunValidation = (nextMapping: Record<string, string>) => {
    setColumnMapping(nextMapping);
    if (!parsedSheet) return;
    const result = buildAndValidateStatements(
      parsedSheet.rows,
      nextMapping,
      company.statements.map((s) => s.financialYear)
    );
    setValidationResult(result);
  };

  const updatePreviewValue = (
    stmtIdx: number,
    section: 'pnl' | 'balanceSheet' | 'additional',
    fieldKey: string,
    raw: string
  ) => {
    if (!validationResult) return;
    const nextStmts = validationResult.statements.map((s, idx) => {
      if (idx !== stmtIdx) return s;
      return {
        ...s,
        [section]: {
          ...s[section],
          [fieldKey]: raw.trim() === '' ? null : parseStrictNumber(raw),
        },
      };
    });
    setValidationResult(
      revalidateStatements(
        nextStmts,
        company.statements.map((s) => s.financialYear)
      )
    );
  };

  const updatePreviewYear = (stmtIdx: number, nextYear: string) => {
    if (!validationResult) return;
    const nextStmts = validationResult.statements.map((s, idx) =>
      idx === stmtIdx ? { ...s, financialYear: nextYear.trim() } : s
    );
    setValidationResult(
      revalidateStatements(
        nextStmts,
        company.statements.map((s) => s.financialYear)
      )
    );
  };

  const discardUploadState = () => {
    setParsedSheet(null);
    setColumnMapping({});
    setValidationResult(null);
    setUploadError(null);
    setScreenerParsed(null);
    setScreenerPeriods([]);
    setScreenerNotes([]);
    setScreenerWarnings([]);
    setScreenerSourceChecks([]);
    setScreenerError(null);
    setPreviewRev((r) => r + 1);
  };

  const switchUploadMode = (nextMode: 'standard' | 'screener') => {
    if (nextMode === uploadMode) return;
    discardUploadState();
    setUploadMode(nextMode);
  };

  const rebuildScreenerPreview = (
    parsed: ScreenerParsedWorkbook,
    periods: string[],
    sourceUnit: DisplayUnit,
    debtPlacement: 'longTerm' | 'shortTerm'
  ) => {
    if (periods.length === 0) {
      setValidationResult(null);
      setScreenerNotes([]);
      setScreenerSourceChecks([]);
      setScreenerWarnings(['Select at least one financial year to preview and import.']);
      setPreviewRev((r) => r + 1);
      return;
    }
    const mapped = buildStatementsFromScreener(parsed, {
      selectedPeriods: periods,
      sourceUnit,
      debtPlacement,
    });
    setScreenerNotes(mapped.mappingNotes);
    setScreenerWarnings(mapped.condensedWarnings);
    setScreenerSourceChecks(mapped.sourceChecks);
    setValidationResult(
      revalidateStatements(
        mapped.statements,
        company.statements.map((s) => s.financialYear)
      )
    );
    setPreviewRev((r) => r + 1);
  };

  const handleScreenerUpload = async (file: File | undefined) => {
    if (!file) return;
    setScreenerError(null);
    setValidationResult(null);
    setScreenerNotes([]);
    setScreenerWarnings([]);
    setScreenerSourceChecks([]);
    try {
      const parsed = await parseScreenerExcelFile(file);
      const defaultSelected = parsed.detectedPeriods.slice(-3);
      setScreenerParsed(parsed);
      setScreenerUnit(parsed.defaultUnit);
      setScreenerPeriods(defaultSelected);
      rebuildScreenerPreview(parsed, defaultSelected, parsed.defaultUnit, screenerDebtPlacement);
    } catch (err) {
      setScreenerError(
        err instanceof Error ? err.message : 'Unable to parse Screener.in Excel export.'
      );
      setScreenerParsed(null);
      setScreenerPeriods([]);
    }
  };

  const toggleScreenerPeriod = (period: string) => {
    if (!screenerParsed) return;
    const exists = screenerPeriods.includes(period);
    const next = exists
      ? screenerPeriods.filter((p) => p !== period)
      : screenerParsed.detectedPeriods.filter(
          (p) => p === period || screenerPeriods.includes(p)
        );
    setScreenerPeriods(next);
    rebuildScreenerPreview(screenerParsed, next, screenerUnit, screenerDebtPlacement);
  };

  const handleScreenerUnitChange = (nextUnit: DisplayUnit) => {
    setScreenerUnit(nextUnit);
    if (!screenerParsed) return;
    rebuildScreenerPreview(screenerParsed, screenerPeriods, nextUnit, screenerDebtPlacement);
  };

  const handleScreenerDebtPlacementChange = (nextPlacement: 'longTerm' | 'shortTerm') => {
    setScreenerDebtPlacement(nextPlacement);
    if (!screenerParsed) return;
    rebuildScreenerPreview(screenerParsed, screenerPeriods, screenerUnit, nextPlacement);
  };

  const commitImportedStatements = () => {
    if (!validationResult || validationResult.statements.length === 0) return;
    if (uploadMode === 'screener') {
      const priorScreenerCount = company.statements.filter((s) => s.id.startsWith('scr-')).length;
      const merged = mergeScreenerStatements(
        company.statements,
        validationResult.statements,
        replacePreviousScreener
      );
      onSaveStatements(applyAutoOpeningBalances(merged));
      flashMsg(
        replacePreviousScreener && priorScreenerCount > 0
          ? `Replaced ${priorScreenerCount} prior Screener statement(s) with ${validationResult.statements.length} verified period(s).`
          : `Imported ${validationResult.statements.length} verified Screener statement period(s).`
      );
    } else {
      const merged = [...company.statements];
      for (const incoming of validationResult.statements) {
        const existingIdx = merged.findIndex(
          (m) => m.financialYear.toLowerCase() === incoming.financialYear.toLowerCase()
        );
        if (existingIdx >= 0) {
          merged[existingIdx] = { ...incoming, id: merged[existingIdx].id };
        } else {
          merged.push(incoming);
        }
      }
      onSaveStatements(applyAutoOpeningBalances(merged));
      flashMsg(`Imported ${validationResult.statements.length} financial statement period(s).`);
    }
    discardUploadState();
    setTab('manual');
  };

  const handleExtractDocument = async () => {
    if (!docFile || !docConsent) return;
    setDocLoading(true);
    setDocError(null);
    setDocResult(null);
    try {
      const result = await requestDocumentExtraction({
        file: docFile,
        userConsentConfirmed: docConsent,
      });
      setDocResult(result);
      setDocYear(result.detectedFinancialYear || docYear);
      setDocEditableRows(result.rows);
    } catch (err) {
      setDocError(
        err instanceof Error ? err.message : 'Unable to extract figures from document.'
      );
    } finally {
      setDocLoading(false);
    }
  };

  const commitExtractedDocument = () => {
    const newStmt: FinancialStatement = {
      id: `doc-${Date.now()}`,
      financialYear: docYear.trim() || 'FY 2025-26',
      pnl: {
        revenueFromOperations: null,
        otherIncome: null,
        costOfGoodsSold: null,
        employeeExpenses: null,
        otherOperatingExpenses: null,
        depreciation: null,
        interest: null,
        tax: null,
      },
      balanceSheet: {
        capitalEquity: null,
        reserves: null,
        longTermBorrowings: null,
        shortTermBorrowings: null,
        tradePayables: null,
        otherCurrentLiabilities: null,
        otherNonCurrentLiabilities: null,
        netFixedAssets: null,
        inventory: null,
        tradeReceivables: null,
        cashAndBank: null,
        otherCurrentAssets: null,
        otherNonCurrentAssets: null,
        intangibleAssets: null,
      },
      additional: {
        scheduledPrincipalRepayment: null,
        operatingCashFlow: null,
        capitalExpenditure: null,
        openingReceivables: null,
        openingInventory: null,
        openingPayables: null,
      },
      notes: 'Extracted from uploaded document and reviewed by user.',
    };

    for (const row of docEditableRows) {
      const def = STATEMENT_FIELD_DEFS.find((d) => d.key === row.fieldKey);
      if (!def) continue;
      (newStmt[def.section] as unknown as Record<string, NullableNumber | undefined>)[def.key] = row.extractedValue;
    }

    const merged = [...company.statements];
    const idx = merged.findIndex(
      (s) => s.financialYear.toLowerCase() === newStmt.financialYear.toLowerCase()
    );
    if (idx >= 0) merged[idx] = { ...newStmt, id: merged[idx].id };
    else merged.push(newStmt);

    onSaveStatements(merged);
    flashMsg(`Saved extracted figures for ${newStmt.financialYear}. Verify reconciliation below.`);
    setDocResult(null);
    setDocEditableRows([]);
    setDocFile(null);
    setDocConsent(false);
    setTab('manual');
  };

  const renderManualSection = (
    title: string,
    section: 'pnl' | 'balanceSheet' | 'additional',
    fields: Array<{ key: string; label: string }>,
    derivedRows?: Array<{
      label: string;
      getValue: (s: FinancialStatement) => NullableNumber;
      highlight?: boolean;
    }>
  ) => (
    <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
      <div className="px-5 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between gap-2 flex-wrap">
        <h2 className="text-sm font-semibold text-slate-900">{title}</h2>
        <span className="text-[11px] text-slate-500">
          Inputs stored in exact ₹ INR (blank cells stay Missing, never coerced to 0)
        </span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-xs font-medium text-slate-600 bg-white">
              <th className="py-2.5 px-4 text-left min-w-[240px]">Line Item</th>
              {sortedStatements.map((s) => (
                <th key={s.id} className="py-2.5 px-4 text-right min-w-[175px]">
                  {s.financialYear} (₹)
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {fields.map((f) => (
              <tr key={f.key} className="hover:bg-slate-50/70">
                <td className="py-2 px-4 text-slate-700 font-medium">{f.label}</td>
                {sortedStatements.map((s) => {
                  const val = (s[section] as unknown as Record<string, NullableNumber | undefined>)[f.key];
                  return (
                    <td key={s.id} className="py-1.5 px-4 text-right">
                      <input
                        type="text"
                        inputMode="decimal"
                        defaultValue={val === null || val === undefined ? '' : String(val)}
                        key={`${s.id}-${f.key}-${val ?? 'null'}`}
                        onBlur={(e) => updateCell(s.id, section, f.key, e.target.value)}
                        placeholder={section === 'additional' ? 'Optional' : 'Missing'}
                        className={`w-full text-right font-num text-xs sm:text-sm px-2.5 py-1.5 border rounded focus:outline-none focus:ring-2 focus:ring-[#0F766E] ${
                          val === null && section !== 'additional'
                            ? 'border-[#FDE68A] bg-[#FFFBEB] text-slate-700'
                            : 'border-slate-200 bg-white text-slate-900'
                        }`}
                      />
                    </td>
                  );
                })}
              </tr>
            ))}
            {derivedRows?.map((dr) => (
              <tr key={dr.label} className={dr.highlight ? 'bg-slate-50 font-semibold' : 'bg-slate-50/50'}>
                <td className="py-2.5 px-4 text-slate-900">{dr.label}</td>
                {sortedStatements.map((s) => {
                  const v = dr.getValue(s);
                  const isDiffMismatch =
                    dr.label === 'Balance Sheet Difference (E&L − Assets)' &&
                    v !== null &&
                    Math.abs(v) > 1;
                  return (
                    <td
                      key={s.id}
                      className={`py-2.5 px-4 text-right font-num text-xs sm:text-sm ${
                        v === null
                          ? 'text-slate-400 italic'
                          : isDiffMismatch
                          ? 'text-[#B91C1C]'
                          : 'text-slate-900'
                      }`}
                    >
                      {formatINR(v, unit)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Financial Data Input"
        subtitle={`Enter or import multi-year statements for ${company.profile.name}. Displayed derived totals use ${UNIT_LABEL[unit]}.`}
        action={
          <>
            <button
              type="button"
              onClick={() =>
                triggerTextDownload(
                  buildStatementCsvTemplate(company.statements),
                  `${company.profile.name.replace(/[^a-z0-9]+/gi, '_')}_Statements_Template.csv`,
                  'text/csv;charset=utf-8'
                )
              }
              className="px-3 py-2 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer whitespace-nowrap"
            >
              Download CSV Template
            </button>
            <button
              type="button"
              onClick={() =>
                downloadStatementExcelTemplate(
                  `${company.profile.name.replace(/[^a-z0-9]+/gi, '_')}_Statements_Template.xlsx`,
                  company.statements
                )
              }
              className="px-3 py-2 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer whitespace-nowrap"
            >
              Download Excel Template
            </button>
          </>
        }
      />

      {saveMessage && (
        <div className="bg-[#F0FDF4] border border-[#BBF7D0] text-[#15803D] rounded-md px-4 py-2.5 text-sm">
          {saveMessage}
        </div>
      )}

      {/* Segmented input method switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1 p-1 bg-slate-200/70 rounded-lg" role="tablist">
          {[
            { id: 'manual' as DataTab, label: 'Manual Entry' },
            { id: 'upload' as DataTab, label: 'Excel / CSV Upload' },
            { id: 'document' as DataTab, label: 'Document Extraction (PDF / Image)' },
          ].map((item) => (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={tab === item.id}
              onClick={() => setTab(item.id)}
              className={`px-3.5 py-2 text-xs sm:text-sm font-medium rounded-md transition-colors cursor-pointer whitespace-nowrap ${
                tab === item.id
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        {tab === 'manual' && (
          <div className="flex items-center gap-2">
            <input
              type="text"
              value={newYearLabel}
              onChange={(e) => setNewYearLabel(e.target.value)}
              placeholder="e.g. FY 2026-27"
              className="text-xs sm:text-sm px-3 py-1.5 border border-slate-300 rounded-md bg-white w-36 focus:outline-none focus:ring-2 focus:ring-[#0F766E]"
            />
            <button
              type="button"
              onClick={addFinancialYear}
              className="px-3.5 py-1.5 text-xs sm:text-sm font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer whitespace-nowrap"
            >
              Add Year
            </button>
          </div>
        )}
      </div>

      {/* TAB 1: Manual Comparative Entry */}
      {tab === 'manual' && (
        <div className="space-y-5">
          {renderManualSection(
            'A. Profit and Loss Account',
            'pnl',
            STATEMENT_FIELD_DEFS.filter((d) => d.section === 'pnl'),
            [
              { label: 'Total Income', getValue: (s) => derivePnL(s.pnl).totalIncome },
              { label: 'EBITDA (Derived)', getValue: (s) => derivePnL(s.pnl).ebitda, highlight: true },
              { label: 'EBIT (EBITDA − Depreciation)', getValue: (s) => derivePnL(s.pnl).ebit },
              { label: 'Profit Before Tax (PBT)', getValue: (s) => derivePnL(s.pnl).pbt, highlight: true },
              { label: 'Profit After Tax (PAT)', getValue: (s) => derivePnL(s.pnl).pat, highlight: true },
            ]
          )}

          {renderManualSection(
            'B. Balance Sheet — Equity, Liabilities & Assets',
            'balanceSheet',
            STATEMENT_FIELD_DEFS.filter((d) => d.section === 'balanceSheet'),
            [
              { label: 'Net Worth (Capital + Reserves)', getValue: (s) => deriveBalanceSheet(s.balanceSheet).netWorth },
              { label: 'Total Debt (LT + ST Borrowings)', getValue: (s) => deriveBalanceSheet(s.balanceSheet).totalDebt },
              { label: 'Total Current Liabilities', getValue: (s) => deriveBalanceSheet(s.balanceSheet).totalCurrentLiabilities },
              { label: 'Total Equity & Liabilities', getValue: (s) => deriveBalanceSheet(s.balanceSheet).totalEquityAndLiabilities, highlight: true },
              { label: 'Total Current Assets', getValue: (s) => deriveBalanceSheet(s.balanceSheet).totalCurrentAssets },
              { label: 'Total Assets', getValue: (s) => deriveBalanceSheet(s.balanceSheet).totalAssets, highlight: true },
              { label: 'Balance Sheet Difference (E&L − Assets)', getValue: (s) => deriveBalanceSheet(s.balanceSheet).difference, highlight: true },
            ]
          )}

          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            <button
              type="button"
              onClick={() => setShowOptionalManual((v) => !v)}
              className="w-full px-5 py-3 bg-slate-50 flex items-center justify-between gap-2 text-left cursor-pointer hover:bg-slate-100/70 transition-colors"
            >
              <div>
                <span className="text-sm font-semibold text-slate-900">
                  C. Optional Additional Information
                </span>
                <span className="ml-2 text-xs text-slate-500">
                  (Principal Repayment, OCF, Capex, Opening Balances — leave blank if unavailable)
                </span>
              </div>
              <span className="text-xs font-medium text-[#0F766E] whitespace-nowrap">
                {showOptionalManual ? 'Hide Optional' : 'Show Optional'}
              </span>
            </button>
            {showOptionalManual &&
              renderManualSection(
                'Optional Fields (Used Only When Provided)',
                'additional',
                STATEMENT_FIELD_DEFS.filter((d) => d.section === 'additional')
              )}
          </div>
        </div>
      )}

      {/* TAB 2: Excel / CSV Import with Validation (Standard Template or Screener.in Export) */}
      {tab === 'upload' && (
        <div className="space-y-5">
          {/* Compact segmented import-source toggle */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="inline-flex items-center gap-1 p-1 bg-slate-200/70 rounded-lg" role="tablist" aria-label="Import source format">
              <button
                type="button"
                role="tab"
                aria-selected={uploadMode === 'standard'}
                onClick={() => switchUploadMode('standard')}
                className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors cursor-pointer whitespace-nowrap ${
                  uploadMode === 'standard'
                    ? 'bg-white text-slate-900 shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Standard Template (CSV / Excel)
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={uploadMode === 'screener'}
                onClick={() => switchUploadMode('screener')}
                className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors cursor-pointer whitespace-nowrap ${
                  uploadMode === 'screener'
                    ? 'bg-white text-slate-900 shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Screener.in Export (.xlsx)
              </button>
            </div>
            {uploadMode === 'screener' && (
              <span className="text-[11px] text-slate-500">
                Listed NSE/BSE companies only · Official Excel export · Zero scraping
              </span>
            )}
          </div>

          {/* Standard CSV / Excel upload box */}
          {uploadMode === 'standard' && (
            <div className="bg-white border border-slate-200 rounded-lg p-5">
              <h2 className="text-sm font-semibold text-slate-900">Upload Financial Statements (.csv, .xlsx, .xls)</h2>
              <p className="mt-1 text-xs text-slate-600">
                Maximum file size: 10 MB. Blank cells are flagged as missing and never silently assumed as zero.
              </p>
              <div className="mt-4 flex flex-wrap items-center gap-3">
                <input
                  type="file"
                  accept=".csv,.xlsx,.xls"
                  onChange={(e) => handleSpreadsheetUpload(e.target.files?.[0])}
                  className="text-sm text-slate-700 file:mr-3 file:py-2 file:px-4 file:rounded-md file:border file:border-slate-300 file:text-xs file:font-medium file:bg-white file:text-slate-800 hover:file:bg-slate-50 file:cursor-pointer"
                />
              </div>
              {uploadError && (
                <div className="mt-3 bg-[#FEF2F2] border border-[#FECACA] text-[#B91C1C] rounded-md px-3 py-2 text-sm">
                  {uploadError}
                </div>
              )}
            </div>
          )}

          {/* Screener.in Export-to-Excel upload box */}
          {uploadMode === 'screener' && (
            <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Import Screener.in Export-to-Excel Workbook (.xlsx, .xls)
                </h2>
                <p className="mt-1 text-xs text-slate-600">
                  Download the official workbook from a company page on Screener.in using <span className="font-medium text-slate-800">Export to Excel</span>, then upload it here. Screener values are parsed locally from the <code className="font-mono">Data Sheet</code> tab and converted to exact ₹ INR for review before saving. Maximum file size: 10 MB.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <input
                  type="file"
                  accept=".xlsx,.xls"
                  onChange={(e) => handleScreenerUpload(e.target.files?.[0])}
                  className="text-sm text-slate-700 file:mr-3 file:py-2 file:px-4 file:rounded-md file:border file:border-slate-300 file:text-xs file:font-medium file:bg-white file:text-slate-800 hover:file:bg-slate-50 file:cursor-pointer"
                />
              </div>
              {screenerError && (
                <div className="bg-[#FEF2F2] border border-[#FECACA] text-[#B91C1C] rounded-md px-3 py-2 text-sm">
                  {screenerError}
                </div>
              )}
            </div>
          )}

          {/* Standard Mode: Column Mapping */}
          {uploadMode === 'standard' && parsedSheet && (
            <div className="bg-white border border-slate-200 rounded-lg p-5">
              <h3 className="text-sm font-semibold text-slate-900">
                1. Column Mapping ({parsedSheet.sheetName} · {parsedSheet.rows.length} row(s))
              </h3>
              <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1">
                    Financial Year *
                  </label>
                  <select
                    value={columnMapping.financialYear ?? ''}
                    onChange={(e) =>
                      rerunValidation({ ...columnMapping, financialYear: e.target.value })
                    }
                    className="w-full text-xs px-2.5 py-1.5 border border-slate-300 rounded bg-white"
                  >
                    <option value="">— Unmapped —</option>
                    {parsedSheet.headers.map((h) => (
                      <option key={h} value={h}>{h}</option>
                    ))}
                  </select>
                </div>
                {STATEMENT_FIELD_DEFS.map((f) => (
                  <div key={f.key}>
                    <label className="block text-xs font-medium text-slate-700 mb-1">
                      {f.label} {f.required ? '*' : ''}
                    </label>
                    <select
                      value={columnMapping[f.key] ?? ''}
                      onChange={(e) =>
                        rerunValidation({ ...columnMapping, [f.key]: e.target.value })
                      }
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

          {/* Screener Mode: Conversion, Debt Placement & Period Selection */}
          {uploadMode === 'screener' && screenerParsed && (
            <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
              <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-slate-100 pb-3">
                <h3 className="text-sm font-semibold text-slate-900">
                  1. Conversion &amp; Period Selection
                </h3>
                <p className="text-xs text-slate-600">
                  {screenerParsed.companyName ? `Detected: ${screenerParsed.companyName}` : 'Company name not detected'}
                  {' · '}Sheet: {screenerParsed.sheetName}
                  {' · '}Unit: {UNIT_LABEL[screenerUnit]} → ₹ INR
                  {' · '}Selected: {screenerPeriods.length} FY
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1" htmlFor="screener-source-unit">
                    Source Unit in Export
                  </label>
                  <select
                    id="screener-source-unit"
                    value={screenerUnit}
                    onChange={(e) => handleScreenerUnitChange(e.target.value as DisplayUnit)}
                    className="w-full text-xs px-2.5 py-1.5 border border-slate-300 rounded bg-white"
                  >
                    <option value="crores">₹ Crores (default for Screener.in) × 1,00,00,000</option>
                    <option value="lakhs">₹ Lakhs × 1,00,000</option>
                    <option value="rupees">₹ Rupees (exact) × 1</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-700 mb-1" htmlFor="screener-debt-placement">
                    Combined &ldquo;Borrowings&rdquo; Placement
                  </label>
                  <select
                    id="screener-debt-placement"
                    value={screenerDebtPlacement}
                    onChange={(e) =>
                      handleScreenerDebtPlacementChange(e.target.value as 'longTerm' | 'shortTerm')
                    }
                    className="w-full text-xs px-2.5 py-1.5 border border-slate-300 rounded bg-white"
                  >
                    <option value="longTerm">Map to Long-Term Borrowings (split manually below)</option>
                    <option value="shortTerm">Map to Short-Term Borrowings (split manually below)</option>
                  </select>
                </div>
              </div>

              <div>
                <div className="text-xs font-medium text-slate-700 mb-2">
                  Select Financial Years to Import ({screenerParsed.detectedPeriods.length} detected)
                </div>
                <div className="flex flex-wrap gap-2">
                  {screenerParsed.detectedPeriods.map((period) => {
                    const checked = screenerPeriods.includes(period);
                    return (
                      <label
                        key={period}
                        className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs border rounded cursor-pointer select-none ${
                          checked
                            ? 'border-[#0F766E] bg-[#F0FDFA] text-[#0F766E] font-medium'
                            : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleScreenerPeriod(period)}
                          className="accent-[#0F766E]"
                        />
                        {period}
                      </label>
                    );
                  })}
                </div>
              </div>

              {screenerParsed.unitHintNote && (
                <p className="text-xs text-slate-600 bg-slate-50 border border-slate-200 rounded px-3 py-2">
                  <span className="font-semibold text-slate-800 mr-1.5">Unit Check:</span>
                  {screenerParsed.unitHintNote}
                </p>
              )}

              {company.statements.some((s) => s.id.startsWith('scr-')) && (
                <label className="flex items-center gap-2 text-xs text-slate-700 bg-slate-50 border border-slate-200 rounded px-3 py-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={replacePreviousScreener}
                    onChange={(e) => setReplacePreviousScreener(e.target.checked)}
                    className="accent-[#0F766E]"
                  />
                  <span>
                    Replace{' '}
                    <span className="font-semibold font-num">
                      {company.statements.filter((s) => s.id.startsWith('scr-')).length}
                    </span>{' '}
                    previously imported Screener statement(s) cleanly (keeps manual &amp; standard CSV/Excel periods untouched).
                  </span>
                </label>
              )}

              {screenerSourceChecks.length > 0 && (
                <div className="space-y-2">
                  <div className="text-xs font-semibold text-slate-800">
                    Screener Source Check (Raw Reported vs Mapped Totals)
                  </div>
                  <div className="overflow-x-auto border border-slate-200 rounded-md">
                    <table className="w-full text-xs">
                      <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 text-left">
                        <tr>
                          <th className="py-2 px-3">FY</th>
                          <th className="py-2 px-3 text-right">Sales</th>
                          <th className="py-2 px-3 text-right">PBT Diff</th>
                          <th className="py-2 px-3 text-right">PAT Diff</th>
                          <th className="py-2 px-3 text-right">BS Diff</th>
                          <th className="py-2 px-3">Inv Sign</th>
                          <th className="py-2 px-3">Check</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {screenerSourceChecks.map((chk) => (
                          <tr key={chk.financialYear}>
                            <td className="py-1.5 px-3 font-semibold text-slate-900 whitespace-nowrap">
                              {chk.financialYear}
                            </td>
                            <td className="py-1.5 px-3 text-right font-num whitespace-nowrap">
                              {formatINR(chk.mappedSalesInr, unit)}
                            </td>
                            <td
                              className={`py-1.5 px-3 text-right font-num whitespace-nowrap ${
                                chk.pbtDiffInr !== null && Math.abs(chk.pbtDiffInr) > 100
                                  ? 'text-[#B91C1C] font-semibold'
                                  : 'text-[#15803D]'
                              }`}
                            >
                              {chk.pbtDiffInr === null ? 'N/A' : formatINR(chk.pbtDiffInr, unit)}
                            </td>
                            <td
                              className={`py-1.5 px-3 text-right font-num whitespace-nowrap ${
                                chk.patDiffInr !== null && Math.abs(chk.patDiffInr) > 100
                                  ? 'text-[#B91C1C] font-semibold'
                                  : 'text-[#15803D]'
                              }`}
                            >
                              {chk.patDiffInr === null ? 'N/A' : formatINR(chk.patDiffInr, unit)}
                            </td>
                            <td
                              className={`py-1.5 px-3 text-right font-num whitespace-nowrap ${
                                chk.bsDiffInr !== null && Math.abs(chk.bsDiffInr) > 100
                                  ? 'text-[#B91C1C] font-semibold'
                                  : 'text-[#15803D]'
                              }`}
                            >
                              {chk.bsDiffInr === null ? 'N/A' : formatINR(chk.bsDiffInr, unit)}
                            </td>
                            <td className="py-1.5 px-3 text-slate-600 whitespace-nowrap">
                              {chk.inventorySignConvention === 'add'
                                ? '+ Inv Δ'
                                : chk.inventorySignConvention === 'subtract'
                                ? '− Inv Δ'
                                : '—'}
                            </td>
                            <td className="py-1.5 px-3 whitespace-nowrap">
                              <span
                                className={`inline-flex items-center px-1.5 py-0.5 text-[10px] font-semibold border rounded ${
                                  chk.status === 'match'
                                    ? 'bg-[#F0FDF4] text-[#15803D] border-[#BBF7D0]'
                                    : chk.status === 'variance'
                                    ? 'bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]'
                                    : 'bg-[#FFFBEB] text-[#B45309] border-[#FDE68A]'
                                }`}
                              >
                                {chk.status === 'match'
                                  ? 'Exact Match'
                                  : chk.status === 'variance'
                                  ? 'Variance'
                                  : 'Partial'}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {screenerWarnings.length > 0 && (
                <div className="border border-[#FDE68A] bg-[#FFFBEB] rounded-md divide-y divide-[#FDE68A]/70">
                  {screenerWarnings.map((note, idx) => (
                    <div key={idx} className="px-3 py-2 text-xs text-[#92400E]">
                      <span className="font-semibold uppercase mr-1.5">Condensed Line:</span>
                      {note}
                    </div>
                  ))}
                </div>
              )}

              {screenerNotes.length > 0 && (
                <div className="border border-slate-200 bg-slate-50 rounded-md divide-y divide-slate-200/70">
                  {screenerNotes.map((note, idx) => (
                    <div key={idx} className="px-3 py-2 text-xs text-slate-600">
                      <span className="font-semibold text-slate-700 mr-1.5">Mapping Note:</span>
                      {note}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Shared Validation Summary & Editable Pre-Save Preview */}
          {(uploadMode === 'standard' ? Boolean(parsedSheet) : Boolean(screenerParsed)) &&
            validationResult && (
              <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h3 className="text-sm font-semibold text-slate-900">
                    2. Validation &amp; Pre-Save Correction
                  </h3>
                  <span
                    className={`text-xs font-semibold ${
                      validationResult.hasBlockingErrors ? 'text-[#B91C1C]' : 'text-[#15803D]'
                    }`}
                  >
                    {validationResult.hasBlockingErrors
                      ? `${validationResult.issues.filter((i) => i.severity === 'error').length} Blocking Error(s)`
                      : 'Ready to Import'}
                  </span>
                </div>

                {validationResult.issues.length > 0 && (
                  <div className="max-h-44 overflow-y-auto border border-slate-200 rounded-md divide-y divide-slate-100">
                    {validationResult.issues.map((iss, idx) => (
                      <div
                        key={idx}
                        className={`px-3 py-2 text-xs ${
                          iss.severity === 'error'
                            ? 'bg-[#FEF2F2] text-[#B91C1C]'
                            : 'bg-[#FFFBEB] text-[#B45309]'
                        }`}
                      >
                        <span className="font-semibold uppercase mr-1.5">{iss.severity}:</span>
                        {iss.message}
                      </div>
                    ))}
                  </div>
                )}

                {/* Editable preview for correction before save */}
                {validationResult.statements.length > 0 && (
                  <div className="overflow-x-auto border border-slate-200 rounded-md">
                    <table className="w-full text-xs">
                      <thead className="bg-slate-50 border-b border-slate-200">
                        <tr>
                          <th className="py-2 px-3 text-left">Field (stored in exact ₹ INR)</th>
                          {validationResult.statements.map((s, sIdx) => (
                            <th key={s.id} className="py-2 px-2 text-right min-w-[155px]">
                              <input
                                type="text"
                                aria-label={`Financial Year column ${sIdx + 1}`}
                                key={`${s.id}-fy-${previewRev}-${s.financialYear}`}
                                defaultValue={s.financialYear}
                                onBlur={(e) => updatePreviewYear(sIdx, e.target.value)}
                                className="w-full text-right font-semibold px-2 py-1 border border-slate-300 rounded bg-white text-slate-900"
                              />
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {STATEMENT_FIELD_DEFS.filter((f) => f.section !== 'additional').map((f) => (
                          <tr key={f.key}>
                            <td className="py-1.5 px-3 text-slate-700">{f.label}</td>
                            {validationResult.statements.map((s, sIdx) => {
                              const val = (
                                s[f.section] as unknown as Record<string, NullableNumber | undefined>
                              )[f.key];
                              return (
                                <td key={s.id} className="py-1 px-2">
                                  <input
                                    type="text"
                                    inputMode="decimal"
                                    key={`${s.id}-${f.key}-${previewRev}-${screenerUnit}-${screenerDebtPlacement}-${val ?? 'null'}`}
                                    defaultValue={val === null || val === undefined ? '' : String(val)}
                                    onBlur={(e) =>
                                      updatePreviewValue(sIdx, f.section, f.key, e.target.value)
                                    }
                                    placeholder={f.required ? 'Missing' : 'Optional'}
                                    className={`w-full text-right font-num px-2 py-1 border rounded ${
                                      val === null && f.required
                                        ? 'border-[#FECACA] bg-[#FEF2F2]'
                                        : 'border-slate-200'
                                    }`}
                                  />
                                </td>
                              );
                            })}
                          </tr>
                        ))}
                        <tr className="bg-slate-50/70 border-t border-slate-200">
                          <td
                            colSpan={validationResult.statements.length + 1}
                            className="py-2 px-3"
                          >
                            <button
                              type="button"
                              onClick={() => setShowOptionalPreview((v) => !v)}
                              className="text-xs font-medium text-[#0F766E] hover:text-[#115E59] cursor-pointer"
                            >
                              {showOptionalPreview
                                ? 'Hide Optional Additional Fields'
                                : 'Show Optional Additional Fields (Principal Repayment, Capex, OCF, Opening Balances)'}
                            </button>
                          </td>
                        </tr>
                        {showOptionalPreview &&
                          STATEMENT_FIELD_DEFS.filter((f) => f.section === 'additional').map((f) => (
                            <tr key={f.key}>
                              <td className="py-1.5 px-3 text-slate-600">{f.label}</td>
                              {validationResult.statements.map((s, sIdx) => {
                                const val = (
                                  s[f.section] as unknown as Record<string, NullableNumber | undefined>
                                )[f.key];
                                return (
                                  <td key={s.id} className="py-1 px-2">
                                    <input
                                      type="text"
                                      inputMode="decimal"
                                      key={`${s.id}-${f.key}-${previewRev}-${screenerUnit}-${screenerDebtPlacement}-${val ?? 'null'}`}
                                      defaultValue={val === null || val === undefined ? '' : String(val)}
                                      onBlur={(e) =>
                                        updatePreviewValue(sIdx, f.section, f.key, e.target.value)
                                      }
                                      placeholder="Optional"
                                      className="w-full text-right font-num px-2 py-1 border border-slate-200 rounded bg-white"
                                    />
                                  </td>
                                );
                              })}
                            </tr>
                          ))}
                        <tr className="bg-slate-50 font-semibold border-t border-slate-200">
                          <td className="py-2 px-3 text-slate-900">
                            Balance Sheet Difference (E&amp;L − Assets)
                          </td>
                          {validationResult.statements.map((s) => {
                            const diff = deriveBalanceSheet(s.balanceSheet).difference;
                            const isMismatch = diff !== null && Math.abs(diff) > 1;
                            return (
                              <td
                                key={s.id}
                                className={`py-2 px-3 text-right font-num ${
                                  diff === null
                                    ? 'text-slate-400 italic'
                                    : isMismatch
                                    ? 'text-[#B91C1C]'
                                    : 'text-[#15803D]'
                                }`}
                              >
                                {diff === null ? 'Incomplete' : formatINR(diff, unit)}
                              </td>
                            );
                          })}
                        </tr>
                      </tbody>
                    </table>
                  </div>
                )}

                <div className="flex items-center justify-end gap-3">
                  <button
                    type="button"
                    onClick={discardUploadState}
                    className="px-4 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
                  >
                    Discard Upload
                  </button>
                  <button
                    type="button"
                    disabled={validationResult.hasBlockingErrors}
                    onClick={commitImportedStatements}
                    className="px-4 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] disabled:opacity-45 disabled:cursor-not-allowed cursor-pointer"
                  >
                    Save Validated Statements
                  </button>
                </div>
              </div>
            )}
        </div>
      )}

      {/* TAB 3: Consented PDF / Image Document Extraction */}
      {tab === 'document' && (
        <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-4">
          <div className="flex items-start justify-between gap-4 flex-wrap">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Optional PDF &amp; Image Statement Extraction
              </h2>
              <p className="mt-1 text-xs text-slate-600">
                Accepts digital PDFs, scanned PDFs, JPG, and PNG files (up to 10 MB). Processed through the secure server-side Gemini endpoint only after your explicit consent.
              </p>
            </div>
            <span className="text-xs font-medium text-slate-600">
              Server AI: {serverHealth.geminiConfigured ? 'Configured' : 'Not configured — use Manual / CSV'}
            </span>
          </div>

          <div className="space-y-3 pt-2">
            <input
              type="file"
              accept="application/pdf,image/jpeg,image/png"
              onChange={(e) => {
                setDocFile(e.target.files?.[0] ?? null);
                setDocError(null);
              }}
              className="text-sm text-slate-700 file:mr-3 file:py-2 file:px-4 file:rounded-md file:border file:border-slate-300 file:text-xs file:font-medium file:bg-white file:text-slate-800 hover:file:bg-slate-50 file:cursor-pointer"
            />

            <label className="flex items-start gap-2.5 text-xs text-slate-700 bg-slate-50 border border-slate-200 rounded-md p-3 cursor-pointer">
              <input
                type="checkbox"
                checked={docConsent}
                onChange={(e) => setDocConsent(e.target.checked)}
                className="mt-0.5 accent-[#0F766E]"
              />
              <span>
                I give explicit consent to transmit this selected document to the server-side Gemini AI service for financial figure extraction. Requests are sent statelessly (<code className="font-mono">store: false</code>). I will review and confirm every figure before saving.
              </span>
            </label>

            <div className="flex items-center gap-3">
              <button
                type="button"
                disabled={!docFile || !docConsent || docLoading}
                onClick={handleExtractDocument}
                className="px-4 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] disabled:opacity-45 disabled:cursor-not-allowed cursor-pointer"
              >
                {docLoading ? 'Extracting Figures...' : 'Extract Statement Figures'}
              </button>
              {!serverHealth.geminiConfigured && (
                <button
                  type="button"
                  onClick={() => setTab('manual')}
                  className="text-xs font-medium text-[#0F766E] hover:underline cursor-pointer"
                >
                  Use Manual Entry or CSV Template Instead
                </button>
              )}
            </div>

            {docError && (
              <div className="bg-[#FEF2F2] border border-[#FECACA] text-[#B91C1C] rounded-md px-3 py-2 text-sm">
                {docError}
              </div>
            )}
          </div>

          {docResult && (
            <div className="pt-4 border-t border-slate-200 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">
                    Review Extracted Figures Before Saving
                  </h3>
                  <p className="text-xs text-slate-500">
                    Unit note: {docResult.currencyUnitNote || 'Verify unit conversion to INR Rupees.'}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <label className="text-xs font-medium text-slate-700">Financial Year:</label>
                  <input
                    type="text"
                    value={docYear}
                    onChange={(e) => setDocYear(e.target.value)}
                    className="text-xs px-2.5 py-1.5 border border-slate-300 rounded-md w-32"
                  />
                </div>
              </div>

              <div className="overflow-x-auto border border-slate-200 rounded-md">
                <table className="w-full text-xs">
                  <thead className="bg-slate-50 border-b border-slate-200">
                    <tr>
                      <th className="py-2 px-3 text-left">Line Item</th>
                      <th className="py-2 px-3 text-right">Extracted Value (₹ INR)</th>
                      <th className="py-2 px-3 text-left">Confidence</th>
                      <th className="py-2 px-3 text-left">Note</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {docEditableRows.map((row, idx) => (
                      <tr
                        key={`${row.fieldKey}-${idx}`}
                        className={row.confidence === 'low' ? 'bg-[#FFFBEB]' : ''}
                      >
                        <td className="py-2 px-3 text-slate-800 font-medium">{row.label}</td>
                        <td className="py-1.5 px-3 text-right">
                          <input
                            type="text"
                            defaultValue={row.extractedValue === null ? '' : String(row.extractedValue)}
                            onBlur={(e) => {
                              const nextVal =
                                e.target.value.trim() === ''
                                  ? null
                                  : parseStrictNumber(e.target.value);
                              setDocEditableRows((prev) =>
                                prev.map((r, rIdx) =>
                                  rIdx === idx ? { ...r, extractedValue: nextVal } : r
                                )
                              );
                            }}
                            placeholder="Missing"
                            className="w-36 text-right font-num px-2 py-1 border border-slate-300 rounded bg-white"
                          />
                        </td>
                        <td
                          className={`py-2 px-3 font-semibold ${
                            row.confidence === 'low'
                              ? 'text-[#B45309]'
                              : row.confidence === 'medium'
                              ? 'text-slate-700'
                              : 'text-[#15803D]'
                          }`}
                        >
                          {row.confidence === 'low' ? 'Low — Verify' : row.confidence}
                        </td>
                        <td className="py-2 px-3 text-slate-500">{row.note}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="flex items-center justify-end gap-3">
                <button
                  type="button"
                  onClick={() => {
                    setDocResult(null);
                    setDocEditableRows([]);
                  }}
                  className="px-4 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer"
                >
                  Discard
                </button>
                <button
                  type="button"
                  onClick={commitExtractedDocument}
                  className="px-4 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer"
                >
                  Confirm &amp; Save to {docYear}
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
