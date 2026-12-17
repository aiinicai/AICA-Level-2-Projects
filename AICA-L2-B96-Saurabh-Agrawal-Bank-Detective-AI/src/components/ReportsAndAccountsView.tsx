import React, { useState } from 'react';
import {
  Building2,
  Download,
  FileSpreadsheet,
  FileText,
  Loader2,
  Plus,
  Trash2,
} from 'lucide-react';
import type {
  BankAccount,
  DetectiveAlert,
  ExtractedTransaction,
  StatementRecord,
} from '../types/finance.ts';
import { formatINR } from '../utils/formatters.ts';
import {
  downloadBankStatementAnalysisPdf,
  downloadCategorisationExcel,
  downloadCustomerSupplierReport,
  downloadExceptionReport,
  downloadMonthlyCashFlowReport,
  downloadSampleCsvTemplate,
  downloadTallyCompatibleExcel,
} from '../utils/reports.ts';

interface ReportsAndAccountsViewProps {
  accounts: BankAccount[];
  statements: StatementRecord[];
  transactions: ExtractedTransaction[];
  alerts: DetectiveAlert[];
  isDemo: boolean;
  onRequireAuth: () => void;
  onAddAccount: (data: {
    accountName: string;
    bankName: string;
    accountNumberMasked: string;
    accountType: string;
    ifscCode: string;
  }) => Promise<void>;
  onDeleteStatement: (id: number) => Promise<void>;
  onNavigateReconcile: () => void;
}

export function ReportsAndAccountsView({
  accounts,
  statements,
  transactions,
  alerts,
  isDemo,
  onRequireAuth,
  onAddAccount,
  onDeleteStatement,
  onNavigateReconcile,
}: ReportsAndAccountsViewProps) {
  const [showAcctForm, setShowAcctForm] = useState(false);
  const [accountName, setAccountName] = useState('');
  const [bankName, setBankName] = useState('HDFC Bank');
  const [acctLast4, setAcctLast4] = useState('');
  const [accountType, setAccountType] = useState('Current');
  const [ifscCode, setIfscCode] = useState('');
  const [saving, setSaving] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);

  const handleDelete = async (id: number) => {
    setDeletingId(id);
    try {
      await onDeleteStatement(id);
    } finally {
      setDeletingId(null);
      setConfirmDeleteId(null);
    }
  };

  const handleCreateAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isDemo) {
      onRequireAuth();
      return;
    }
    if (!accountName.trim()) return;
    setSaving(true);
    try {
      await onAddAccount({
        accountName,
        bankName,
        accountNumberMasked: acctLast4,
        accountType,
        ifscCode,
      });
      setAccountName('');
      setAcctLast4('');
      setIfscCode('');
      setShowAcctForm(false);
    } finally {
      setSaving(false);
    }
  };

  const primaryAccountName = accounts[0]?.accountName || 'Business Bank Account';

  return (
    <div className="space-y-8">
      {/* Reports Center */}
      <section className="space-y-4">
        <div className="border-b border-slate-200 pb-4 dark:border-slate-800">
          <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">
            Professional Reports & Tally Exports
          </h1>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            All reports are dynamically generated from your active statement transactions ({transactions.length} rows)
          </p>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          <div className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <div>
              <FileText className="mb-2.5 h-5 w-5 text-blue-600 dark:text-blue-400" />
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Bank Statement Analysis Report
              </h3>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                Executive PDF summary with opening/closing balances, inflows, outflows, and category totals.
              </p>
            </div>
            <button
              onClick={() =>
                downloadBankStatementAnalysisPdf({
                  accountName: primaryAccountName,
                  statements,
                  transactions,
                  alerts,
                  isDemo,
                })
              }
              disabled={transactions.length === 0}
              className="mt-4 inline-flex items-center justify-center gap-1.5 rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-slate-200"
            >
              <Download className="h-3.5 w-3.5" />
              Download PDF Report
            </button>
          </div>

          <div className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <div>
              <FileSpreadsheet className="mb-2.5 h-5 w-5 text-emerald-600 dark:text-emerald-400" />
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Tally-Compatible Excel Export
              </h3>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                Formatted with Voucher Date, Receipt/Payment/Contra types, Debit/Credit ledgers, UTR & GST tags.
              </p>
            </div>
            <button
              onClick={() =>
                downloadTallyCompatibleExcel(transactions, primaryAccountName)
              }
              disabled={transactions.length === 0}
              className="mt-4 inline-flex items-center justify-center gap-1.5 rounded-lg bg-blue-700 px-3 py-2 text-xs font-semibold text-white hover:bg-blue-800 disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" />
              Export Tally Excel (.xlsx)
            </button>
          </div>

          <div className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <div>
              <FileSpreadsheet className="mb-2.5 h-5 w-5 text-blue-600 dark:text-blue-400" />
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Excel Transaction Categorisation
              </h3>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                Multi-sheet workbook containing every categorised row plus a dedicated GST-tagged schedule.
              </p>
            </div>
            <button
              onClick={() => downloadCategorisationExcel(transactions, accounts)}
              disabled={transactions.length === 0}
              className="mt-4 inline-flex items-center justify-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:text-slate-100 dark:hover:bg-slate-800"
            >
              <Download className="h-3.5 w-3.5" />
              Download Categorisation (.xlsx)
            </button>
          </div>

          <div className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <div>
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Monthly Cash Flow Report
              </h3>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                Month-by-month inflows, outflows, net surplus/deficit, and month-end closing balance.
              </p>
            </div>
            <div className="mt-4 flex gap-2">
              <button
                onClick={() => downloadMonthlyCashFlowReport(transactions, 'pdf')}
                disabled={transactions.length === 0}
                className="flex-1 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                PDF
              </button>
              <button
                onClick={() => downloadMonthlyCashFlowReport(transactions, 'xlsx')}
                disabled={transactions.length === 0}
                className="flex-1 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                Excel
              </button>
            </div>
          </div>

          <div className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <div>
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Transaction Exception Report
              </h3>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                All forensic detective flags, Section 40A(3) cash alerts, duplicates, and supporting evidence.
              </p>
            </div>
            <div className="mt-4 flex gap-2">
              <button
                onClick={() => downloadExceptionReport(alerts, 'pdf')}
                disabled={alerts.length === 0}
                className="flex-1 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                PDF
              </button>
              <button
                onClick={() => downloadExceptionReport(alerts, 'xlsx')}
                disabled={alerts.length === 0}
                className="flex-1 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                Excel
              </button>
            </div>
          </div>

          <div className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <div>
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Customer & Supplier Payment Report
              </h3>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                Party-wise inflows, vendor outflows, transaction counts, and GST applicability.
              </p>
            </div>
            <div className="mt-4 flex gap-2">
              <button
                onClick={() => downloadCustomerSupplierReport(transactions, 'pdf')}
                disabled={transactions.length === 0}
                className="flex-1 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                PDF
              </button>
              <button
                onClick={() => downloadCustomerSupplierReport(transactions, 'xlsx')}
                disabled={transactions.length === 0}
                className="flex-1 rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                Excel
              </button>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-5 py-3.5 text-xs dark:border-slate-800 dark:bg-slate-900">
          <span className="text-slate-600 dark:text-slate-400">
            Need a Bank Reconciliation Statement (BRS)? Upload your accounting ledger inside the Reconciliation tab.
          </span>
          <div className="flex items-center gap-3">
            <button
              onClick={() => downloadSampleCsvTemplate('statement')}
              className="font-medium text-slate-700 hover:underline dark:text-slate-300"
            >
              Sample Bank CSV
            </button>
            <button
              onClick={onNavigateReconcile}
              className="font-semibold text-blue-700 hover:underline dark:text-blue-400"
            >
              Go to Reconciliation
            </button>
          </div>
        </div>
      </section>

      {/* Multiple Bank Account Management */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3 dark:border-slate-800">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Bank Accounts & Uploaded Statements
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Manage multiple client or business bank accounts · Only masked last-4 digits are stored
            </p>
          </div>
          <button
            onClick={() => setShowAcctForm((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Bank Account
          </button>
        </div>

        {showAcctForm && (
          <form
            onSubmit={handleCreateAccount}
            className="grid grid-cols-1 gap-3 rounded-xl border border-slate-200 bg-white p-4 sm:grid-cols-5 dark:border-slate-800 dark:bg-slate-900"
          >
            <input
              type="text"
              required
              placeholder="Account / Client Name"
              value={accountName}
              onChange={(e) => setAccountName(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
            <input
              type="text"
              required
              placeholder="Bank Name (e.g. ICICI)"
              value={bankName}
              onChange={(e) => setBankName(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
            <input
              type="text"
              maxLength={4}
              placeholder="Last 4 Digits (e.g. 4821)"
              value={acctLast4}
              onChange={(e) => setAcctLast4(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
            />
            <select
              value={accountType}
              onChange={(e) => setAccountType(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
            >
              <option value="Current">Current Account</option>
              <option value="OD/CC">OD / Cash Credit</option>
              <option value="Savings">Savings Account</option>
            </select>
            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-blue-700 px-3 py-2 text-xs font-semibold text-white hover:bg-blue-800"
            >
              {saving ? 'Saving...' : 'Save Account'}
            </button>
          </form>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {accounts.map((a) => (
            <div
              key={a.id}
              className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex items-start justify-between">
                <div className="flex items-center gap-2.5">
                  <Building2 className="h-5 w-5 text-blue-600 dark:text-blue-400" />
                  <div>
                    <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                      {a.accountName}
                    </p>
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      {a.bankName} · {a.accountType} · {a.accountNumberMasked}
                    </p>
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>

        {/* Statement Vault with Secure Delete */}
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
              <tr>
                <th className="px-4 py-3 font-medium">Statement File</th>
                <th className="px-4 py-3 font-medium">Period</th>
                <th className="px-4 py-3 text-right font-medium">Credits</th>
                <th className="px-4 py-3 text-right font-medium">Debits</th>
                <th className="px-4 py-3 text-right font-medium">Closing Bal</th>
                <th className="px-4 py-3 text-center font-medium">Secure Wipe</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {statements.map((s) => (
                <tr key={s.id}>
                  <td className="px-4 py-3 font-medium text-slate-900 dark:text-slate-100">
                    {s.fileName}
                    {s.isDemo && (
                      <span className="ml-2 text-[11px] font-medium text-amber-700 dark:text-amber-400">
                        (Sample Demo)
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-600 dark:text-slate-400">
                    {s.periodStart} → {s.periodEnd}
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-emerald-700 dark:text-emerald-400">
                    {formatINR(s.totalCredits, false)}
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-red-700 dark:text-red-400">
                    {formatINR(s.totalDebits, false)}
                  </td>
                  <td className="px-4 py-3 text-right font-mono font-semibold">
                    {formatINR(s.closingBalance, false)}
                  </td>
                  <td className="px-4 py-3 text-center">
                    {confirmDeleteId === s.id ? (
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => handleDelete(s.id)}
                          disabled={deletingId === s.id}
                          className="inline-flex items-center gap-1 rounded bg-red-600 px-2 py-1 text-xs font-semibold text-white hover:bg-red-700 disabled:opacity-50"
                        >
                          {deletingId === s.id ? (
                            <Loader2 className="h-3 w-3 animate-spin" />
                          ) : (
                            <Trash2 className="h-3 w-3" />
                          )}
                          Confirm
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(null)}
                          disabled={deletingId === s.id}
                          className="rounded border border-slate-200 px-2 py-1 text-xs text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300"
                        >
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(s.id)}
                        className="inline-flex items-center gap-1 rounded px-2 py-1 text-xs font-medium text-red-600 hover:bg-red-50 dark:text-red-400 dark:hover:bg-red-950/40"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        Delete
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {statements.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    No bank statements present. Upload a statement to view analytics and exports.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
