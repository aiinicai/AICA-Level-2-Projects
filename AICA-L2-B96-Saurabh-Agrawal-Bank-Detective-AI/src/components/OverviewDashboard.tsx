import React, { useMemo, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  Area,
  AreaChart,
} from 'recharts';
import {
  ArrowUpRight,
  ArrowDownRight,
  AlertTriangle,
  FileText,
  Landmark,
  Loader2,
  Trash2,
  Upload,
} from 'lucide-react';
import type {
  BankAccount,
  DetectiveAlert,
  ExtractedTransaction,
  StatementRecord,
} from '../types/finance.ts';
import {
  formatCompactINR,
  formatDateIN,
  formatINR,
  formatMonthLabel,
} from '../utils/formatters.ts';

interface OverviewDashboardProps {
  accounts: BankAccount[];
  statements: StatementRecord[];
  transactions: ExtractedTransaction[];
  alerts: DetectiveAlert[];
  isDemo: boolean;
  onOpenUpload: () => void;
  onNavigate: (tab: string) => void;
  onDeleteStatement: (id: number) => Promise<void>;
  onLoadSample?: () => void;
}

const CHART_COLORS = [
  '#1D4ED8',
  '#0F766E',
  '#D97706',
  '#475569',
  '#7C3AED',
  '#DC2626',
];

export function OverviewDashboard({
  accounts,
  statements,
  transactions,
  alerts,
  isDemo,
  onOpenUpload,
  onNavigate,
  onDeleteStatement,
  onLoadSample,
}: OverviewDashboardProps) {
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);

  const handleRemoveStatement = async (id: number) => {
    setDeletingId(id);
    try {
      await onDeleteStatement(id);
    } finally {
      setDeletingId(null);
      setConfirmDeleteId(null);
    }
  };

  const metrics = useMemo(() => {
    const totalCredits = transactions.reduce((s, t) => s + t.credit, 0);
    const totalDebits = transactions.reduce((s, t) => s + t.debit, 0);
    const netCashFlow = totalCredits - totalDebits;
    const openingBalance = statements[0]?.openingBalance ?? 0;
    const closingBalance =
      transactions.length > 0
        ? transactions[transactions.length - 1].balance
        : statements[statements.length - 1]?.closingBalance ?? 0;

    const monthlyMap = new Map<
      string,
      {
        month: string;
        label: string;
        credits: number;
        debits: number;
        net: number;
        balSum: number;
        count: number;
      }
    >();

    for (const t of transactions) {
      const m = (t.txDate || '').slice(0, 7) || 'Unknown';
      const cur = monthlyMap.get(m) || {
        month: m,
        label: formatMonthLabel(m),
        credits: 0,
        debits: 0,
        net: 0,
        balSum: 0,
        count: 0,
      };
      cur.credits += t.credit;
      cur.debits += t.debit;
      cur.net = cur.credits - cur.debits;
      cur.balSum += t.balance;
      cur.count += 1;
      monthlyMap.set(m, cur);
    }

    const monthlySeries = Array.from(monthlyMap.values()).sort((a, b) =>
      a.month.localeCompare(b.month)
    );

    const avgMonthlyBalance =
      monthlySeries.length > 0
        ? monthlySeries.reduce(
            (s, m) => s + m.balSum / Math.max(1, m.count),
            0
          ) / monthlySeries.length
        : closingBalance;

    const catDebitMap = new Map<string, number>();
    const customerMap = new Map<string, { amount: number; count: number }>();
    const supplierMap = new Map<string, { amount: number; count: number }>();
    let gstTotal = 0;
    let emiTotal = 0;

    for (const t of transactions) {
      if (t.debit > 0) {
        catDebitMap.set(
          t.category,
          (catDebitMap.get(t.category) || 0) + t.debit
        );
        if (
          t.counterparty &&
          t.counterparty !== 'Unassigned' &&
          t.category !== 'Fund Transfers'
        ) {
          const cur = supplierMap.get(t.counterparty) || { amount: 0, count: 0 };
          cur.amount += t.debit;
          cur.count += 1;
          supplierMap.set(t.counterparty, cur);
        }
      }
      if (
        t.credit > 0 &&
        t.counterparty &&
        t.category !== 'Fund Transfers'
      ) {
        const cur = customerMap.get(t.counterparty) || { amount: 0, count: 0 };
        cur.amount += t.credit;
        cur.count += 1;
        customerMap.set(t.counterparty, cur);
      }
      if (t.isGstRelated) {
        gstTotal += t.debit || t.credit;
      }
      if (t.category === 'EMI & Loan Repayments' || t.category === 'Interest Payments') {
        emiTotal += t.debit;
      }
    }

    const topCategories = Array.from(catDebitMap.entries())
      .map(([name, value]) => ({ name, value: Number(value.toFixed(2)) }))
      .sort((a, b) => b.value - a.value)
      .slice(0, 6);

    const topCustomers = Array.from(customerMap.entries())
      .map(([name, data]) => ({ name, ...data }))
      .sort((a, b) => b.amount - a.amount)
      .slice(0, 5);

    const topSuppliers = Array.from(supplierMap.entries())
      .map(([name, data]) => ({ name, ...data }))
      .sort((a, b) => b.amount - a.amount)
      .slice(0, 5);

    const balanceSeries = transactions.map((t) => ({
      date: formatDateIN(t.txDate),
      balance: t.balance,
    }));

    return {
      totalCredits,
      totalDebits,
      netCashFlow,
      openingBalance,
      closingBalance,
      avgMonthlyBalance,
      monthlySeries,
      topCategories,
      topCustomers,
      topSuppliers,
      balanceSeries,
      gstTotal,
      emiTotal,
    };
  }, [statements, transactions]);

  if (transactions.length === 0) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-10 text-center dark:border-slate-800 dark:bg-slate-900">
        <Landmark className="mx-auto mb-3 h-10 w-10 text-slate-400" />
        <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">
          No Bank Statements Uploaded Yet
        </h2>
        <p className="mx-auto mt-1.5 max-w-md text-sm text-slate-600 dark:text-slate-400">
          Upload a PDF, scanned image (JPG/PNG), Excel (.xlsx), or CSV bank statement from any Indian bank to generate cash flow intelligence, anomaly alerts, and reconciliation reports.
        </p>
        <div className="mt-5 flex flex-wrap justify-center gap-3">
          <button
            onClick={onOpenUpload}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800"
          >
            <Upload className="h-4 w-4" />
            Upload Statement
          </button>
          {onLoadSample && (
            <button
              onClick={onLoadSample}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              Load Sample Statement
            </button>
          )}
        </div>
      </div>
    );
  }

  const openAlerts = alerts.filter((a) => a.status === 'open');

  return (
    <div className="space-y-6">
      {/* Context Strip */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4 dark:border-slate-800">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">
            Financial Intelligence Overview
          </h1>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            {accounts[0]?.accountName || 'Business Account'}
            <span className="mx-2">/</span>
            {statements.length} statement(s)
            <span className="mx-2">·</span>
            {transactions.length} transactions
            {isDemo && (
              <>
                <span className="mx-2">·</span>
                <span className="font-medium text-amber-700 dark:text-amber-400">
                  Sample Demo Data
                </span>
              </>
            )}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => onNavigate('alerts')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800 whitespace-nowrap"
          >
            <AlertTriangle className="h-3.5 w-3.5 text-amber-600 dark:text-amber-400" />
            {openAlerts.length} Detective Flags
          </button>
          <button
            onClick={onOpenUpload}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-800 whitespace-nowrap"
          >
            <Upload className="h-3.5 w-3.5" />
            Upload Statement
          </button>
        </div>
      </div>

      {/* Active Statements Strip with Quick Remove */}
      {statements.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2.5 dark:border-slate-800">
            <span className="text-xs font-semibold text-slate-700 dark:text-slate-300">
              Active Statements ({statements.length})
            </span>
            <span className="text-[11px] text-slate-500 dark:text-slate-400">
              Remove any statement to start fresh or replace data
            </span>
          </div>
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {statements.map((s) => (
              <div
                key={s.id}
                className="flex flex-wrap items-center justify-between gap-3 px-4 py-2.5 text-xs"
              >
                <div className="flex min-w-0 items-center gap-2.5">
                  <FileText className="h-4 w-4 shrink-0 text-blue-600 dark:text-blue-400" />
                  <span className="truncate font-medium text-slate-900 dark:text-slate-100">
                    {s.fileName}
                  </span>
                  <span className="hidden text-slate-400 sm:inline">·</span>
                  <span className="hidden font-mono text-slate-500 sm:inline dark:text-slate-400">
                    {s.periodStart} → {s.periodEnd}
                  </span>
                  <span className="text-slate-400">·</span>
                  <span className="font-mono text-slate-600 dark:text-slate-400">
                    {s.transactionCount} txns
                  </span>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  {confirmDeleteId === s.id ? (
                    <>
                      <button
                        type="button"
                        onClick={() => handleRemoveStatement(s.id)}
                        disabled={deletingId === s.id}
                        className="inline-flex items-center gap-1 rounded-md bg-red-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-red-700 disabled:opacity-50"
                      >
                        {deletingId === s.id ? (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        ) : (
                          <Trash2 className="h-3 w-3" />
                        )}
                        Confirm Remove
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(null)}
                        disabled={deletingId === s.id}
                        className="rounded-md border border-slate-200 px-2 py-1 text-xs text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
                      >
                        Cancel
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setConfirmDeleteId(s.id)}
                      className="inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium text-red-600 hover:bg-red-50 dark:text-red-400 dark:hover:bg-red-950/40"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Remove Statement
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Primary KPI Grid (Single Elevation, Hairline Dividers, Tabular Numerals) */}
      <div className="grid grid-cols-1 divide-y divide-slate-200 rounded-xl border border-slate-200 bg-white sm:grid-cols-2 sm:divide-x sm:divide-y-0 lg:grid-cols-5 dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-900">
        <div className="p-4">
          <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Total Bank Credits
          </p>
          <p className="mt-1.5 font-mono text-xl font-semibold text-emerald-700 tabular-nums dark:text-emerald-400">
            {formatINR(metrics.totalCredits, false)}
          </p>
          <p className="mt-1 flex items-center gap-1 text-xs text-slate-500 dark:text-slate-400">
            <ArrowUpRight className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
            {transactions.filter((t) => t.credit > 0).length} credit entries
          </p>
        </div>

        <div className="p-4">
          <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Total Bank Debits
          </p>
          <p className="mt-1.5 font-mono text-xl font-semibold text-red-700 tabular-nums dark:text-red-400">
            {formatINR(metrics.totalDebits, false)}
          </p>
          <p className="mt-1 flex items-center gap-1 text-xs text-slate-500 dark:text-slate-400">
            <ArrowDownRight className="h-3.5 w-3.5 text-red-600 dark:text-red-400" />
            {transactions.filter((t) => t.debit > 0).length} debit entries
          </p>
        </div>

        <div className="p-4">
          <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Net Cash Flow
          </p>
          <p
            className={`mt-1.5 font-mono text-xl font-semibold tabular-nums ${
              metrics.netCashFlow >= 0
                ? 'text-slate-900 dark:text-slate-100'
                : 'text-red-700 dark:text-red-400'
            }`}
          >
            {formatINR(metrics.netCashFlow, false)}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {metrics.netCashFlow >= 0 ? 'Net Surplus' : 'Net Deficit'}
          </p>
        </div>

        <div className="p-4">
          <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Opening / Closing Balance
          </p>
          <p className="mt-1.5 font-mono text-xl font-semibold text-slate-900 tabular-nums dark:text-slate-100">
            {formatINR(metrics.closingBalance, false)}
          </p>
          <p className="mt-1 font-mono text-xs text-slate-500 tabular-nums dark:text-slate-400">
            Open: {formatINR(metrics.openingBalance, false)}
          </p>
        </div>

        <div className="p-4">
          <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
            Average Monthly Balance
          </p>
          <p className="mt-1.5 font-mono text-xl font-semibold text-blue-700 tabular-nums dark:text-blue-400">
            {formatINR(metrics.avgMonthlyBalance, false)}
          </p>
          <p className="mt-1 font-mono text-xs text-slate-500 tabular-nums dark:text-slate-400">
            EMI + Int: {formatCompactINR(metrics.emiTotal)}
          </p>
        </div>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-2 dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                Monthly Income vs Expenditure
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Credits, debits, and net cash flow across statement months
              </p>
            </div>
          </div>
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={metrics.monthlySeries}>
                <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" opacity={0.2} />
                <XAxis dataKey="label" tick={{ fontSize: 12 }} stroke="#64748b" />
                <YAxis
                  tickFormatter={(v) => formatCompactINR(v)}
                  tick={{ fontSize: 11 }}
                  stroke="#64748b"
                  width={72}
                />
                <Tooltip
                  formatter={(value: any) => formatINR(Number(value))}
                  contentStyle={{
                    borderRadius: '8px',
                    border: '1px solid #cbd5e1',
                    fontSize: '12px',
                  }}
                />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Bar dataKey="credits" name="Credits (Income)" fill="#16A34A" radius={[4, 4, 0, 0]} />
                <Bar dataKey="debits" name="Debits (Expenditure)" fill="#DC2626" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Highest Expenditure Categories
          </h2>
          <p className="mb-3 text-xs text-slate-500 dark:text-slate-400">
            Distribution of total debits by AI category
          </p>
          <div className="h-48 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={metrics.topCategories}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={45}
                  outerRadius={75}
                  paddingAngle={2}
                >
                  {metrics.topCategories.map((_, idx) => (
                    <Cell
                      key={idx}
                      fill={CHART_COLORS[idx % CHART_COLORS.length]}
                    />
                  ))}
                </Pie>
                <Tooltip formatter={(val: any) => formatINR(Number(val))} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-2 space-y-1.5">
            {metrics.topCategories.slice(0, 4).map((cat, idx) => (
              <div
                key={cat.name}
                className="flex items-center justify-between text-xs"
              >
                <span className="flex items-center gap-2 truncate text-slate-700 dark:text-slate-300">
                  <span
                    className="h-2.5 w-2.5 shrink-0 rounded-xs"
                    style={{ backgroundColor: CHART_COLORS[idx % CHART_COLORS.length] }}
                  />
                  <span className="truncate">{cat.name}</span>
                </span>
                <span className="font-mono font-medium text-slate-900 tabular-nums dark:text-slate-100">
                  {formatCompactINR(cat.value)}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Balance Trajectory & GST / Loan Summary */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-2 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Running Liquidity & Balance Trajectory
          </h2>
          <p className="mb-3 text-xs text-slate-500 dark:text-slate-400">
            Transaction-by-transaction closing balance movement
          </p>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={metrics.balanceSeries}>
                <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" opacity={0.2} />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} stroke="#64748b" />
                <YAxis
                  tickFormatter={(v) => formatCompactINR(v)}
                  tick={{ fontSize: 11 }}
                  stroke="#64748b"
                  width={72}
                />
                <Tooltip formatter={(val: any) => formatINR(Number(val))} />
                <Area
                  type="monotone"
                  dataKey="balance"
                  name="Running Balance"
                  stroke="#1D4ED8"
                  fill="#1D4ED8"
                  fillOpacity={0.12}
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div>
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Automated Monthly & Compliance Snapshot
            </h2>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              GST activity, debt service load, and review priorities
            </p>

            <div className="mt-4 divide-y divide-slate-100 text-xs dark:divide-slate-800">
              <div className="flex items-center justify-between py-2.5">
                <span className="text-slate-600 dark:text-slate-400">
                  GST-Tagged Turnover & Challans
                </span>
                <span className="font-mono font-semibold text-slate-900 tabular-nums dark:text-slate-100">
                  {formatINR(metrics.gstTotal, false)}
                </span>
              </div>
              <div className="flex items-center justify-between py-2.5">
                <span className="text-slate-600 dark:text-slate-400">
                  Loan EMIs & Interest Paid
                </span>
                <span className="font-mono font-semibold text-slate-900 tabular-nums dark:text-slate-100">
                  {formatINR(metrics.emiTotal, false)}
                </span>
              </div>
              <div className="flex items-center justify-between py-2.5">
                <span className="text-slate-600 dark:text-slate-400">
                  Transactions Tagged GST
                </span>
                <span className="font-mono font-semibold text-slate-900 tabular-nums dark:text-slate-100">
                  {transactions.filter((t) => t.isGstRelated).length} entries
                </span>
              </div>
              <div className="flex items-center justify-between py-2.5">
                <span className="text-slate-600 dark:text-slate-400">
                  Open Forensic Flags
                </span>
                <span className="font-mono font-semibold text-amber-700 tabular-nums dark:text-amber-400">
                  {openAlerts.length} items
                </span>
              </div>
            </div>
          </div>

          <button
            onClick={() => onNavigate('assistant')}
            className="mt-4 w-full rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-xs font-semibold text-blue-800 hover:bg-blue-100 dark:border-blue-900 dark:bg-blue-950/40 dark:text-blue-300 dark:hover:bg-blue-950/70"
          >
            Ask AI Assistant in Hindi or English
          </button>
        </div>
      </div>

      {/* Top Customers & Suppliers */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <div className="border-b border-slate-200 px-5 py-3.5 dark:border-slate-800">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Top Customers (Inflows)
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-100 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                <tr>
                  <th className="px-5 py-2.5 font-medium">Customer / Source</th>
                  <th className="px-4 py-2.5 text-right font-medium">Receipts</th>
                  <th className="px-5 py-2.5 text-right font-medium">Total Credit</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {metrics.topCustomers.map((c) => (
                  <tr key={c.name} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                    <td className="px-5 py-2.5 font-medium text-slate-900 dark:text-slate-100">
                      {c.name}
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono text-slate-600 tabular-nums dark:text-slate-400">
                      {c.count}
                    </td>
                    <td className="px-5 py-2.5 text-right font-mono font-semibold text-emerald-700 tabular-nums dark:text-emerald-400">
                      {formatINR(c.amount)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <div className="border-b border-slate-200 px-5 py-3.5 dark:border-slate-800">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Top Suppliers & Payees (Outflows)
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-100 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                <tr>
                  <th className="px-5 py-2.5 font-medium">Vendor / Payee</th>
                  <th className="px-4 py-2.5 text-right font-medium">Payments</th>
                  <th className="px-5 py-2.5 text-right font-medium">Total Debit</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {metrics.topSuppliers.map((s) => (
                  <tr key={s.name} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                    <td className="px-5 py-2.5 font-medium text-slate-900 dark:text-slate-100">
                      {s.name}
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono text-slate-600 tabular-nums dark:text-slate-400">
                      {s.count}
                    </td>
                    <td className="px-5 py-2.5 text-right font-mono font-semibold text-red-700 tabular-nums dark:text-red-400">
                      {formatINR(s.amount)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
