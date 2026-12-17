import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  GitCompareArrows,
  Loader2,
  Upload,
} from 'lucide-react';
import type {
  ExtractedTransaction,
  ReconciliationSummary,
  StatementRecord,
} from '../types/finance.ts';
import { formatDateIN, formatINR } from '../utils/formatters.ts';
import {
  downloadBankReconciliationReport,
  downloadSampleCsvTemplate,
} from '../utils/reports.ts';

interface ReconciliationViewProps {
  statements: StatementRecord[];
  transactions: ExtractedTransaction[];
  isDemo: boolean;
  authenticatedFetch: (url: string, init?: RequestInit) => Promise<Response>;
}

export function ReconciliationView({
  statements,
  transactions,
  isDemo,
  authenticatedFetch,
}: ReconciliationViewProps) {
  const [selectedStmtId, setSelectedStmtId] = useState<string>(
    statements[0]?.id ? String(statements[0].id) : ''
  );
  const [ledgerFile, setLedgerFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ReconciliationSummary | null>(null);
  const [activeTab, setActiveTab] = useState<
    'brs' | 'discrepancies' | 'unmatchedBank' | 'unmatchedLedger' | 'matched' | 'duplicates'
  >('brs');

  useEffect(() => {
    if (
      statements.length > 0 &&
      (!selectedStmtId || !statements.some((s) => String(s.id) === selectedStmtId))
    ) {
      setSelectedStmtId(String(statements[0].id));
    }
  }, [statements, selectedStmtId]);

  const runReconciliation = async (useSampleLedger = false) => {
    if (!selectedStmtId && !isDemo) {
      setError('Please upload and select a bank statement first.');
      return;
    }
    if (!useSampleLedger && !ledgerFile) {
      setError('Please choose an accounting ledger file (.xlsx or .csv).');
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const formData = new FormData();
      if (selectedStmtId) formData.append('statementId', selectedStmtId);
      if (ledgerFile && !useSampleLedger) {
        formData.append('file', ledgerFile);
      }

      if (isDemo && statements.length > 0 && transactions.length > 0) {
        const activeStmt =
          statements.find((s) => String(s.id) === selectedStmtId) || statements[0];
        const activeTxs = transactions.filter(
          (t) => !t.statementId || t.statementId === activeStmt.id
        );
        formData.append('statementJson', JSON.stringify(activeStmt));
        formData.append('transactionsJson', JSON.stringify(activeTxs));
      }

      const endpoint = isDemo ? '/api/demo/reconcile' : '/api/reconcile';
      const res = isDemo
        ? await fetch(endpoint, { method: 'POST', body: formData })
        : await authenticatedFetch(endpoint, { method: 'POST', body: formData });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || 'Reconciliation failed.');
      }
      setResult(data.reconciliation);
    } catch (err: any) {
      setError(err.message || 'Failed to run bank reconciliation.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-4 dark:border-slate-800">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">
            Automated Bank Reconciliation
          </h1>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            Match bank statements against Tally / Zoho Books / Excel ledgers and generate a formal BRS
          </p>
        </div>

        <button
          onClick={() => downloadSampleCsvTemplate('ledger')}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
        >
          <FileSpreadsheet className="h-3.5 w-3.5" />
          Download Sample Tally Ledger CSV
        </button>
      </div>

      {/* Upload & Statement Selector Box */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        {error && (
          <div className="mb-4 flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-xs text-red-700 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-300">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Bank Statement
            </label>
            <select
              value={selectedStmtId}
              onChange={(e) => setSelectedStmtId(e.target.value)}
              className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            >
              {statements.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.fileName} ({s.periodStart} to {s.periodEnd})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Accounting Ledger File (.xlsx / .csv)
            </label>
            <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700 hover:border-blue-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300">
              <Upload className="h-4 w-4 text-slate-500" />
              <span className="truncate">
                {ledgerFile ? ledgerFile.name : 'Choose Excel or CSV ledger...'}
              </span>
              <input
                type="file"
                accept=".xlsx,.xls,.csv"
                onChange={(e) => {
                  setLedgerFile(e.target.files?.[0] || null);
                  setError(null);
                }}
                className="hidden"
              />
            </label>
          </div>

          <div className="flex items-end gap-2">
            <button
              onClick={() => runReconciliation(false)}
              disabled={loading}
              className="inline-flex flex-1 items-center justify-center gap-2 rounded-lg bg-blue-700 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-800 disabled:opacity-50 whitespace-nowrap"
            >
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Reconciling...
                </>
              ) : (
                <>
                  <GitCompareArrows className="h-4 w-4" />
                  Run Reconciliation
                </>
              )}
            </button>
            {(isDemo || statements.find((s) => String(s.id) === selectedStmtId)?.isDemo) && (
              <button
                onClick={() => runReconciliation(true)}
                disabled={loading}
                className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800 whitespace-nowrap"
              >
                Use Sample Ledger
              </button>
            )}
          </div>
        </div>
      </div>

      {result && (
        <div className="space-y-6">
          {/* Summary KPI Strip */}
          <div className="grid grid-cols-2 divide-y divide-slate-200 rounded-xl border border-slate-200 bg-white sm:grid-cols-5 sm:divide-x sm:divide-y-0 dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-900">
            <div className="p-4">
              <p className="text-xs text-slate-500 dark:text-slate-400">Matched</p>
              <p className="mt-1 font-mono text-xl font-semibold text-emerald-700 tabular-nums dark:text-emerald-400">
                {result.matched.length}
              </p>
            </div>
            <div className="p-4">
              <p className="text-xs text-slate-500 dark:text-slate-400">Discrepancies</p>
              <p className="mt-1 font-mono text-xl font-semibold text-amber-700 tabular-nums dark:text-amber-400">
                {result.discrepancies.length}
              </p>
            </div>
            <div className="p-4">
              <p className="text-xs text-slate-500 dark:text-slate-400">Bank Only</p>
              <p className="mt-1 font-mono text-xl font-semibold text-slate-900 tabular-nums dark:text-slate-100">
                {result.unmatchedBank.length}
              </p>
            </div>
            <div className="p-4">
              <p className="text-xs text-slate-500 dark:text-slate-400">Books Only</p>
              <p className="mt-1 font-mono text-xl font-semibold text-slate-900 tabular-nums dark:text-slate-100">
                {result.unmatchedLedger.length}
              </p>
            </div>
            <div className="p-4">
              <p className="text-xs text-slate-500 dark:text-slate-400">Duplicate Candidates</p>
              <p className="mt-1 font-mono text-xl font-semibold text-red-700 tabular-nums dark:text-red-400">
                {result.duplicateCandidates.length}
              </p>
            </div>
          </div>

          {/* Tabs + Download Actions */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-1 rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-slate-950">
              {[
                { id: 'brs', label: 'BRS Statement' },
                { id: 'discrepancies', label: `Discrepancies (${result.discrepancies.length})` },
                { id: 'unmatchedBank', label: `Unmatched Bank (${result.unmatchedBank.length})` },
                { id: 'unmatchedLedger', label: `Unmatched Books (${result.unmatchedLedger.length})` },
                { id: 'matched', label: `Matched (${result.matched.length})` },
                { id: 'duplicates', label: `Duplicates (${result.duplicateCandidates.length})` },
              ].map((t) => (
                <button
                  key={t.id}
                  onClick={() => setActiveTab(t.id as any)}
                  className={`rounded-md px-3 py-1.5 text-xs font-medium whitespace-nowrap ${
                    activeTab === t.id
                      ? 'bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-slate-100'
                      : 'text-slate-600 hover:text-slate-900 dark:text-slate-400'
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-2">
              <button
                onClick={() => downloadBankReconciliationReport(result, 'pdf')}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
              >
                <Download className="h-3.5 w-3.5" />
                BRS PDF
              </button>
              <button
                onClick={() => downloadBankReconciliationReport(result, 'xlsx')}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
              >
                <Download className="h-3.5 w-3.5" />
                BRS Excel
              </button>
            </div>
          </div>

          {/* Tab Body */}
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
            {activeTab === 'brs' && (
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
                  <tr>
                    <th className="px-6 py-3 font-medium">Bank Reconciliation Statement (BRS) Particulars</th>
                    <th className="px-6 py-3 text-right font-medium">Amount (₹)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs dark:divide-slate-800">
                  <tr>
                    <td className="px-6 py-3 font-semibold text-slate-900 dark:text-slate-100">
                      Closing Balance as per Bank Statement
                    </td>
                    <td className="px-6 py-3 text-right font-mono font-semibold tabular-nums">
                      {formatINR(result.brsStatement.balanceAsPerBank)}
                    </td>
                  </tr>
                  <tr>
                    <td className="px-6 py-3 text-slate-700 dark:text-slate-300">
                      Add: Cheques / Receipts recorded in Books but not yet credited by Bank
                    </td>
                    <td className="px-6 py-3 text-right font-mono text-emerald-700 tabular-nums dark:text-emerald-400">
                      + {formatINR(result.brsStatement.addUncreditedDeposits)}
                    </td>
                  </tr>
                  <tr>
                    <td className="px-6 py-3 text-slate-700 dark:text-slate-300">
                      Less: Cheques issued in Books but not yet presented for payment
                    </td>
                    <td className="px-6 py-3 text-right font-mono text-red-700 tabular-nums dark:text-red-400">
                      - {formatINR(result.brsStatement.lessUnpresentedPayments)}
                    </td>
                  </tr>
                  <tr>
                    <td className="px-6 py-3 text-slate-700 dark:text-slate-300">
                      Add: Bank Debits (charges / interest / unrecorded payments) missing in Books
                    </td>
                    <td className="px-6 py-3 text-right font-mono text-slate-900 tabular-nums dark:text-slate-100">
                      + {formatINR(result.brsStatement.addBankDebitsNotInBooks)}
                    </td>
                  </tr>
                  <tr>
                    <td className="px-6 py-3 text-slate-700 dark:text-slate-300">
                      Less: Direct Bank Credits missing in Books
                    </td>
                    <td className="px-6 py-3 text-right font-mono text-slate-900 tabular-nums dark:text-slate-100">
                      - {formatINR(result.brsStatement.lessBankCreditsNotInBooks)}
                    </td>
                  </tr>
                  <tr className="bg-slate-50 font-semibold dark:bg-slate-950">
                    <td className="px-6 py-3.5 text-slate-900 dark:text-slate-100">
                      Reconciled Adjusted Balance
                    </td>
                    <td className="px-6 py-3.5 text-right font-mono text-base text-blue-700 tabular-nums dark:text-blue-400">
                      {formatINR(result.brsStatement.adjustedBalance)}
                    </td>
                  </tr>
                </tbody>
              </table>
            )}

            {activeTab === 'discrepancies' && (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
                    <tr>
                      <th className="px-4 py-3 font-medium">Bank Entry</th>
                      <th className="px-4 py-3 font-medium">Ledger Entry</th>
                      <th className="px-4 py-3 font-medium">Difference Reason</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {result.discrepancies.map((d, i) => (
                      <tr key={i}>
                        <td className="px-4 py-3">
                          <p className="font-medium text-slate-900 dark:text-slate-100">
                            {d.bankTx.description}
                          </p>
                          <p className="font-mono text-slate-500">
                            {formatDateIN(d.bankTx.txDate)} · {formatINR(d.bankTx.credit || d.bankTx.debit)}
                          </p>
                        </td>
                        <td className="px-4 py-3">
                          <p className="font-medium text-slate-900 dark:text-slate-100">
                            {d.ledgerTx.particulars}
                          </p>
                          <p className="font-mono text-slate-500">
                            {formatDateIN(d.ledgerTx.txDate)} · {formatINR(d.ledgerTx.debit || d.ledgerTx.credit)}
                          </p>
                        </td>
                        <td className="px-4 py-3 font-medium text-amber-700 dark:text-amber-400">
                          {d.reason}
                        </td>
                      </tr>
                    ))}
                    {result.discrepancies.length === 0 && (
                      <tr>
                        <td colSpan={3} className="px-4 py-8 text-center text-slate-500">
                          No amount or date discrepancies detected.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            )}

            {activeTab === 'unmatchedBank' && (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
                    <tr>
                      <th className="px-4 py-3 font-medium">Date</th>
                      <th className="px-4 py-3 font-medium">Bank Narration (Missing in Books)</th>
                      <th className="px-4 py-3 text-right font-medium">Debit</th>
                      <th className="px-4 py-3 text-right font-medium">Credit</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {result.unmatchedBank.map((t, i) => (
                      <tr key={i}>
                        <td className="px-4 py-2.5 font-mono">{formatDateIN(t.txDate)}</td>
                        <td className="px-4 py-2.5 font-medium">{t.description}</td>
                        <td className="px-4 py-2.5 text-right font-mono text-red-700 dark:text-red-400">
                          {t.debit > 0 ? formatINR(t.debit) : '—'}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono text-emerald-700 dark:text-emerald-400">
                          {t.credit > 0 ? formatINR(t.credit) : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {activeTab === 'unmatchedLedger' && (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
                    <tr>
                      <th className="px-4 py-3 font-medium">Date</th>
                      <th className="px-4 py-3 font-medium">Ledger Particulars (Not Cleared in Bank)</th>
                      <th className="px-4 py-3 font-medium">Voucher No</th>
                      <th className="px-4 py-3 text-right font-medium">Debit (Deposit)</th>
                      <th className="px-4 py-3 text-right font-medium">Credit (Issued)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {result.unmatchedLedger.map((l, i) => (
                      <tr key={i}>
                        <td className="px-4 py-2.5 font-mono">{formatDateIN(l.txDate)}</td>
                        <td className="px-4 py-2.5 font-medium">{l.particulars}</td>
                        <td className="px-4 py-2.5 font-mono text-slate-500">{l.voucherNo || '—'}</td>
                        <td className="px-4 py-2.5 text-right font-mono text-emerald-700 dark:text-emerald-400">
                          {l.debit > 0 ? formatINR(l.debit) : '—'}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono text-red-700 dark:text-red-400">
                          {l.credit > 0 ? formatINR(l.credit) : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {activeTab === 'matched' && (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
                    <tr>
                      <th className="px-4 py-3 font-medium">Date</th>
                      <th className="px-4 py-3 font-medium">Bank Narration</th>
                      <th className="px-4 py-3 font-medium">Ledger Particulars</th>
                      <th className="px-4 py-3 text-right font-medium">Matched Amount</th>
                      <th className="px-4 py-3 font-medium">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {result.matched.map((m, i) => (
                      <tr key={i}>
                        <td className="px-4 py-2.5 font-mono">{formatDateIN(m.bankTx.txDate)}</td>
                        <td className="px-4 py-2.5">{m.bankTx.description}</td>
                        <td className="px-4 py-2.5 text-slate-600 dark:text-slate-300">
                          {m.ledgerTx.particulars}
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono font-medium">
                          {formatINR(m.bankTx.credit || m.bankTx.debit)}
                        </td>
                        <td className="px-4 py-2.5">
                          <span className="inline-flex items-center gap-1 text-emerald-700 dark:text-emerald-400">
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            {m.matchType === 'exact' ? 'Exact Match' : `${m.dayDiff}d Cleared`}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {activeTab === 'duplicates' && (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
                    <tr>
                      <th className="px-4 py-3 font-medium">Source</th>
                      <th className="px-4 py-3 font-medium">Date</th>
                      <th className="px-4 py-3 font-medium">Description</th>
                      <th className="px-4 py-3 text-right font-medium">Amount</th>
                      <th className="px-4 py-3 text-right font-medium">Occurrences</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {result.duplicateCandidates.map((d, i) => (
                      <tr key={i}>
                        <td className="px-4 py-2.5 uppercase font-semibold">{d.source}</td>
                        <td className="px-4 py-2.5 font-mono">{formatDateIN(d.date)}</td>
                        <td className="px-4 py-2.5">{d.description}</td>
                        <td className="px-4 py-2.5 text-right font-mono">{formatINR(d.amount)}</td>
                        <td className="px-4 py-2.5 text-right font-mono text-red-700 dark:text-red-400">
                          {d.count}x
                        </td>
                      </tr>
                    ))}
                    {result.duplicateCandidates.length === 0 && (
                      <tr>
                        <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                          No duplicate entries found in bank or ledger.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
