import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  FileSpreadsheet,
  FileText,
  Image as ImageIcon,
  Loader2,
  Plus,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import type {
  BankAccount,
  DetectiveAlert,
  ExtractedTransaction,
  StatementRecord,
} from '../types/finance.ts';
import { formatINR } from '../utils/formatters.ts';
import { downloadSampleCsvTemplate } from '../utils/reports.ts';

export interface DemoConfirmedPayload {
  account: BankAccount;
  statement: StatementRecord;
  transactions: ExtractedTransaction[];
  alerts: DetectiveAlert[];
}

interface UploadReviewModalProps {
  isOpen: boolean;
  onClose: () => void;
  accounts: BankAccount[];
  isDemoMode: boolean;
  onRequireAuth: () => void;
  authenticatedFetch: (url: string, init?: RequestInit) => Promise<Response>;
  onSuccess: () => void;
  onDemoConfirmed?: (payload: DemoConfirmedPayload) => void;
}

const INDIAN_BANKS = [
  'Auto-Detect Format',
  'HDFC Bank',
  'ICICI Bank',
  'State Bank of India (SBI)',
  'Axis Bank',
  'Kotak Mahindra Bank',
  'IndusInd Bank',
  'Yes Bank',
  'Bank of Baroda',
  'Canara Bank',
  'Punjab National Bank (PNB)',
];

export function UploadReviewModal({
  isOpen,
  onClose,
  accounts,
  isDemoMode,
  onRequireAuth,
  authenticatedFetch,
  onSuccess,
  onDemoConfirmed,
}: UploadReviewModalProps) {
  const [step, setStep] = useState<'upload' | 'review'>('upload');
  const [selectedAccountId, setSelectedAccountId] = useState<string>(
    accounts[0]?.id ? String(accounts[0].id) : ''
  );
  const [bankHint, setBankHint] = useState('Auto-Detect Format');
  const [files, setFiles] = useState<File[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Parsed review state
  const [fileName, setFileName] = useState('');
  const [fileType, setFileType] = useState<'pdf' | 'xlsx' | 'csv'>('csv');
  const [bankFormat, setBankFormat] = useState('');
  const [openingBalance, setOpeningBalance] = useState(0);
  const [rows, setRows] = useState<ExtractedTransaction[]>([]);

  useEffect(() => {
    if (!selectedAccountId && accounts.length > 0 && accounts[0]?.id) {
      setSelectedAccountId(String(accounts[0].id));
    }
  }, [accounts, selectedAccountId]);

  if (!isOpen) return null;

  const handleParse = async () => {
    if (files.length === 0) {
      setError('Please select a PDF, scanned image (JPG/PNG), Excel (.xlsx), or CSV statement.');
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const formData = new FormData();
      for (const f of files) {
        formData.append('files', f);
      }
      if (bankHint !== 'Auto-Detect Format') {
        formData.append('bankHint', bankHint);
      }

      const res = isDemoMode
        ? await fetch('/api/demo/parse', { method: 'POST', body: formData })
        : await authenticatedFetch('/api/statements/parse', {
            method: 'POST',
            body: formData,
          });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || 'Failed to parse document.');
      }

      setFileName(data.fileName);
      setFileType(data.fileType);
      setBankFormat(data.bankName || bankHint);
      setOpeningBalance(Number(data.openingBalance) || 0);
      setRows(data.transactions || []);
      setStep('review');
    } catch (err: any) {
      setError(err.message || 'Document extraction failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleConfirm = async () => {
    if (rows.length === 0) {
      setError('At least one transaction row is required.');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const payload = {
        bankAccountId: selectedAccountId ? Number(selectedAccountId) : null,
        fileName,
        fileType,
        bankFormat,
        openingBalance,
        transactions: rows,
      };

      if (isDemoMode) {
        const res = await fetch('/api/demo/confirm', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (!res.ok) {
          throw new Error(data.error || 'Failed to analyze statement.');
        }
        onDemoConfirmed?.(data);
        setStep('upload');
        setFiles([]);
        setRows([]);
        onClose();
        return;
      }

      const res = await authenticatedFetch('/api/statements/confirm', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || 'Failed to analyze statement.');
      }
      onSuccess();
      setStep('upload');
      setFiles([]);
      setRows([]);
      onClose();
    } catch (err: any) {
      setError(err.message || 'Analysis failed.');
    } finally {
      setLoading(false);
    }
  };

  const updateRow = (
    idx: number,
    field: keyof ExtractedTransaction,
    value: string | number
  ) => {
    setRows((prev) =>
      prev.map((r, i) => (i === idx ? { ...r, [field]: value } : r))
    );
  };

  const addBlankRow = () => {
    const last = rows[rows.length - 1];
    setRows((prev) => [
      ...prev,
      {
        txDate: last?.txDate || new Date().toISOString().slice(0, 10),
        description: '',
        referenceNo: '',
        debit: 0,
        credit: 0,
        balance: last?.balance || 0,
        category: 'Other Income & Expenses',
        counterparty: 'Unassigned',
        isGstRelated: false,
      },
    ]);
  };

  const removeRow = (idx: number) => {
    setRows((prev) => prev.filter((_, i) => i !== idx));
  };

  const sumCredits = rows.reduce((s, r) => s + (Number(r.credit) || 0), 0);
  const sumDebits = rows.reduce((s, r) => s + (Number(r.debit) || 0), 0);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-xs">
      <div className="w-full max-w-5xl rounded-xl border border-slate-200 bg-white shadow-xl dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4 dark:border-slate-800">
          <div>
            <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
              {step === 'upload'
                ? 'Scan or Upload Bank Statement'
                : 'Review & Correct Extracted Transactions'}
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {step === 'upload'
                ? 'Supports PDFs, Scanned Images (JPG, PNG, WEBP — multiple pages allowed), Excel (.xlsx), and CSV'
                : `${fileName} · ${rows.length} rows extracted · Edit any cell before AI analysis`}
            </p>
          </div>
          <button
            onClick={onClose}
            aria-label="Close modal"
            className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="max-h-[75vh] overflow-y-auto p-6">
          {error && (
            <div className="mb-4 flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-300">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {isDemoMode && (
            <div className="mb-5 flex flex-col gap-3 rounded-lg border border-blue-200 bg-blue-50 p-4 sm:flex-row sm:items-center sm:justify-between dark:border-blue-900/60 dark:bg-blue-950/30">
              <div className="text-xs text-blue-900 dark:text-blue-200">
                <strong>Session Mode:</strong> You can scan & analyze documents right now in your browser session. Sign in with Google anytime to save statements permanently to your isolated Cloud SQL vault.
              </div>
              <button
                onClick={onRequireAuth}
                className="shrink-0 rounded-lg bg-blue-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-800 whitespace-nowrap"
              >
                Sign in with Google
              </button>
            </div>
          )}

          {step === 'upload' ? (
            <div className="space-y-5">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Target Bank Account
                  </label>
                  <select
                    value={selectedAccountId}
                    onChange={(e) => setSelectedAccountId(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                  >
                    <option value="">Auto-create from statement</option>
                    {accounts.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.accountName} ({a.bankName} {a.accountNumberMasked})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Bank Statement Format
                  </label>
                  <select
                    value={bankHint}
                    onChange={(e) => setBankHint(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                  >
                    {INDIAN_BANKS.map((b) => (
                      <option key={b} value={b}>
                        {b}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 bg-slate-50 px-6 py-10 text-center transition-colors hover:border-blue-500 hover:bg-blue-50/40 dark:border-slate-700 dark:bg-slate-950 dark:hover:border-blue-500">
                <Upload className="mb-3 h-8 w-8 text-blue-600 dark:text-blue-400" />
                <span className="text-sm font-medium text-slate-900 dark:text-slate-100">
                  {files.length > 0
                    ? files.length === 1
                      ? files[0].name
                      : `${files.length} files selected (${files.map((f) => f.name).join(', ')})`
                    : 'Click to select PDF, Scanned Page Images (JPG/PNG), Excel, or CSV'}
                </span>
                <span className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  Up to 10 pages / 20 MB total · Never upload internet banking passwords or PINs
                </span>
                <input
                  type="file"
                  multiple
                  accept=".pdf,.jpg,.jpeg,.png,.webp,.bmp,.tif,.tiff,.xlsx,.xls,.csv"
                  onChange={(e) => {
                    const selected = Array.from(e.target.files || []);
                    setFiles(selected);
                    setError(null);
                  }}
                  className="hidden"
                />
              </label>

              <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
                <div className="flex flex-wrap items-center gap-4">
                  <span className="inline-flex items-center gap-1.5">
                    <FileText className="h-4 w-4 text-slate-500" />
                    PDF Statements
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <ImageIcon className="h-4 w-4 text-slate-500" />
                    Scanned Images (JPG, PNG, WEBP)
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <FileSpreadsheet className="h-4 w-4 text-slate-500" />
                    Excel & CSV
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => downloadSampleCsvTemplate('statement')}
                  className="font-medium text-blue-700 hover:underline dark:text-blue-400"
                >
                  Download Sample CSV Template
                </button>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs sm:grid-cols-4 dark:border-slate-800 dark:bg-slate-950">
                <div>
                  <span className="text-slate-500 dark:text-slate-400">Bank Format</span>
                  <p className="mt-0.5 font-semibold text-slate-900 dark:text-slate-100">
                    {bankFormat}
                  </p>
                </div>
                <div>
                  <span className="text-slate-500 dark:text-slate-400">Opening Balance</span>
                  <input
                    type="number"
                    value={openingBalance}
                    onChange={(e) => setOpeningBalance(Number(e.target.value) || 0)}
                    className="mt-0.5 w-full rounded border border-slate-200 bg-white px-2 py-1 font-mono text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
                  />
                </div>
                <div>
                  <span className="text-slate-500 dark:text-slate-400">Total Credits</span>
                  <p className="mt-0.5 font-mono font-semibold text-emerald-700 dark:text-emerald-400">
                    {formatINR(sumCredits)}
                  </p>
                </div>
                <div>
                  <span className="text-slate-500 dark:text-slate-400">Total Debits</span>
                  <p className="mt-0.5 font-mono font-semibold text-red-700 dark:text-red-400">
                    {formatINR(sumDebits)}
                  </p>
                </div>
              </div>

              <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
                    <tr>
                      <th className="px-3 py-2.5 font-medium">Date</th>
                      <th className="px-3 py-2.5 font-medium">Description / Narration</th>
                      <th className="px-3 py-2.5 font-medium">Ref / Chq No</th>
                      <th className="px-3 py-2.5 text-right font-medium">Debit (₹)</th>
                      <th className="px-3 py-2.5 text-right font-medium">Credit (₹)</th>
                      <th className="px-3 py-2.5 text-right font-medium">Balance (₹)</th>
                      <th className="px-2 py-2.5 text-center font-medium">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {rows.map((r, i) => (
                      <tr key={i} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                        <td className="px-2 py-1.5">
                          <input
                            type="text"
                            value={r.txDate}
                            onChange={(e) => updateRow(i, 'txDate', e.target.value)}
                            className="w-26 rounded border border-slate-200 bg-white px-2 py-1 font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
                          />
                        </td>
                        <td className="px-2 py-1.5">
                          <input
                            type="text"
                            value={r.description}
                            onChange={(e) => updateRow(i, 'description', e.target.value)}
                            className="w-full min-w-52 rounded border border-slate-200 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
                          />
                        </td>
                        <td className="px-2 py-1.5">
                          <input
                            type="text"
                            value={r.referenceNo}
                            onChange={(e) => updateRow(i, 'referenceNo', e.target.value)}
                            className="w-28 rounded border border-slate-200 bg-white px-2 py-1 font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
                          />
                        </td>
                        <td className="px-2 py-1.5 text-right">
                          <input
                            type="number"
                            value={r.debit}
                            onChange={(e) => updateRow(i, 'debit', Number(e.target.value) || 0)}
                            className="w-24 rounded border border-slate-200 bg-white px-2 py-1 text-right font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
                          />
                        </td>
                        <td className="px-2 py-1.5 text-right">
                          <input
                            type="number"
                            value={r.credit}
                            onChange={(e) => updateRow(i, 'credit', Number(e.target.value) || 0)}
                            className="w-24 rounded border border-slate-200 bg-white px-2 py-1 text-right font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
                          />
                        </td>
                        <td className="px-2 py-1.5 text-right">
                          <input
                            type="number"
                            value={r.balance}
                            onChange={(e) => updateRow(i, 'balance', Number(e.target.value) || 0)}
                            className="w-26 rounded border border-slate-200 bg-white px-2 py-1 text-right font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
                          />
                        </td>
                        <td className="px-2 py-1.5 text-center">
                          <button
                            type="button"
                            onClick={() => removeRow(i)}
                            aria-label="Remove row"
                            className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950/40"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <button
                type="button"
                onClick={addBlankRow}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
              >
                <Plus className="h-3.5 w-3.5" />
                Add Missing Row
              </button>
            </div>
          )}
        </div>

        <div className="flex items-center justify-between border-t border-slate-200 px-6 py-4 dark:border-slate-800">
          {step === 'review' ? (
            <button
              type="button"
              onClick={() => setStep('upload')}
              className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              Back to File Upload
            </button>
          ) : (
            <span className="text-xs text-slate-500 dark:text-slate-400">
              AI OCR & PDF extraction · Customer-isolated storage
            </span>
          )}

          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg px-4 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
            >
              Cancel
            </button>
            {step === 'upload' ? (
              <button
                type="button"
                onClick={handleParse}
                disabled={loading}
                className="inline-flex items-center gap-2 rounded-lg bg-blue-700 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-800 disabled:opacity-50"
              >
                {loading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Scanning & Extracting...
                  </>
                ) : (
                  <>Extract & Review Data</>
                )}
              </button>
            ) : (
              <button
                type="button"
                onClick={handleConfirm}
                disabled={loading}
                className="inline-flex items-center gap-2 rounded-lg bg-blue-700 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-800 disabled:opacity-50"
              >
                {loading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Running AI Categorisation & Detective Engine...
                  </>
                ) : (
                  <>
                    <CheckCircle2 className="h-4 w-4" />
                    Confirm & Run AI Analysis
                  </>
                )}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
