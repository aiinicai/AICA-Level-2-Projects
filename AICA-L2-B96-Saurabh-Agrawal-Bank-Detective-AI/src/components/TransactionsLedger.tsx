import React, { useMemo, useState } from 'react';
import { BookmarkCheck, Edit3, Search, Trash2, X } from 'lucide-react';
import {
  TRANSACTION_CATEGORIES,
  type CategorizationRule,
  type ExtractedTransaction,
} from '../types/finance.ts';
import { formatDateIN, formatINR } from '../utils/formatters.ts';

interface TransactionsLedgerProps {
  transactions: ExtractedTransaction[];
  rules: CategorizationRule[];
  isDemo: boolean;
  onUpdateTransaction: (
    txId: number,
    updates: {
      category: string;
      counterparty: string;
      isGstRelated: boolean;
      rememberRule: boolean;
      ruleKeyword: string;
    }
  ) => Promise<void>;
  onDeleteRule: (ruleId: number) => Promise<void>;
}

export function TransactionsLedger({
  transactions,
  rules,
  isDemo,
  onUpdateTransaction,
  onDeleteRule,
}: TransactionsLedgerProps) {
  const [search, setSearch] = useState('');
  const [catFilter, setCatFilter] = useState('All');
  const [flowFilter, setFlowFilter] = useState<'all' | 'credit' | 'debit' | 'gst'>('all');
  const [editingTx, setEditingTx] = useState<ExtractedTransaction | null>(null);
  const [editCategory, setEditCategory] = useState('');
  const [editCounterparty, setEditCounterparty] = useState('');
  const [editGst, setEditGst] = useState(false);
  const [rememberRule, setRememberRule] = useState(true);
  const [ruleKeyword, setRuleKeyword] = useState('');
  const [saving, setSaving] = useState(false);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return transactions.filter((t) => {
      if (catFilter !== 'All' && t.category !== catFilter) return false;
      if (flowFilter === 'credit' && t.credit <= 0) return false;
      if (flowFilter === 'debit' && t.debit <= 0) return false;
      if (flowFilter === 'gst' && !t.isGstRelated) return false;
      if (q) {
        const hay = `${t.description} ${t.counterparty} ${t.referenceNo} ${t.category}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [transactions, search, catFilter, flowFilter]);

  const openEditor = (tx: ExtractedTransaction) => {
    setEditingTx(tx);
    setEditCategory(tx.category);
    setEditCounterparty(tx.counterparty || '');
    setEditGst(tx.isGstRelated);
    // Suggest cleanest keyword from narration
    const tokens = tx.description
      .split(/[-/|:\s]+/)
      .filter((w) => w.length >= 4 && !/^(NEFT|RTGS|IMPS|UPI|ACH|CHQ|\d+)$/i.test(w));
    setRuleKeyword(tokens.slice(0, 2).join(' ') || tx.counterparty || '');
    setRememberRule(true);
  };

  const handleSaveEdit = async () => {
    if (!editingTx?.id) return;
    setSaving(true);
    try {
      await onUpdateTransaction(editingTx.id, {
        category: editCategory,
        counterparty: editCounterparty,
        isGstRelated: editGst,
        rememberRule,
        ruleKeyword,
      });
      setEditingTx(null);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-4 dark:border-slate-800">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">
            AI Categorised Transactions
          </h1>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            Showing {filtered.length} of {transactions.length} transactions · Click Edit to override category and remember rule
          </p>
        </div>

        {/* Interactive Segmented Flow Filter */}
        <div className="flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-slate-950">
          {(['all', 'credit', 'debit', 'gst'] as const).map((mode) => (
            <button
              key={mode}
              onClick={() => setFlowFilter(mode)}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors whitespace-nowrap ${
                flowFilter === mode
                  ? 'bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-slate-100'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100'
              }`}
            >
              {mode === 'all'
                ? 'All Entries'
                : mode === 'credit'
                  ? 'Credits Only'
                  : mode === 'debit'
                    ? 'Debits Only'
                    : 'GST Tagged'}
            </button>
          ))}
        </div>
      </div>

      {/* Search & Category Select */}
      <div className="flex flex-col gap-3 sm:flex-row">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search narration, counterparty, UTR/cheque reference..."
            className="w-full rounded-lg border border-slate-200 bg-white py-2 pr-3 pl-9 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100"
          />
        </div>
        <select
          value={catFilter}
          onChange={(e) => setCatFilter(e.target.value)}
          className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-100"
        >
          <option value="All">All Categories</option>
          {TRANSACTION_CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      </div>

      {/* Transaction Table */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400">
              <tr>
                <th className="px-4 py-3 font-medium whitespace-nowrap">Date</th>
                <th className="px-4 py-3 font-medium">Narration & Reference</th>
                <th className="px-4 py-3 font-medium">Counterparty & Category</th>
                <th className="px-4 py-3 text-right font-medium">Debit (₹)</th>
                <th className="px-4 py-3 text-right font-medium">Credit (₹)</th>
                <th className="px-4 py-3 text-right font-medium">Balance (₹)</th>
                <th className="px-3 py-3 text-center font-medium">Rule</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {filtered.map((t, idx) => (
                <tr
                  key={t.id ?? idx}
                  className="hover:bg-slate-50/80 dark:hover:bg-slate-800/40"
                >
                  <td className="px-4 py-2.5 font-mono text-slate-700 tabular-nums whitespace-nowrap dark:text-slate-300">
                    {formatDateIN(t.txDate)}
                  </td>
                  <td className="max-w-xs px-4 py-2.5">
                    <p className="truncate font-medium text-slate-900 dark:text-slate-100" title={t.description}>
                      {t.description}
                    </p>
                    <p className="mt-0.5 font-mono text-[11px] text-slate-500 dark:text-slate-400">
                      {t.referenceNo || 'No Ref'}
                      {t.isGstRelated && (
                        <>
                          <span className="mx-1.5">·</span>
                          <span className="font-sans font-medium text-blue-700 dark:text-blue-400">
                            {t.gstType || 'GST Tagged'}
                          </span>
                        </>
                      )}
                    </p>
                  </td>
                  <td className="px-4 py-2.5">
                    <p className="font-medium text-slate-900 dark:text-slate-100">
                      {t.counterparty}
                    </p>
                    <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                      {t.category}
                    </p>
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono font-medium text-red-700 tabular-nums whitespace-nowrap dark:text-red-400">
                    {t.debit > 0 ? formatINR(t.debit) : '—'}
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono font-medium text-emerald-700 tabular-nums whitespace-nowrap dark:text-emerald-400">
                    {t.credit > 0 ? formatINR(t.credit) : '—'}
                  </td>
                  <td className="px-4 py-2.5 text-right font-mono text-slate-800 tabular-nums whitespace-nowrap dark:text-slate-200">
                    {formatINR(t.balance)}
                  </td>
                  <td className="px-3 py-2.5 text-center">
                    <button
                      onClick={() => openEditor(t)}
                      className="inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-100 hover:text-blue-700 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-blue-400"
                    >
                      <Edit3 className="h-3.5 w-3.5" />
                      Edit
                    </button>
                  </td>
                </tr>
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td
                    colSpan={7}
                    className="px-4 py-8 text-center text-sm text-slate-500 dark:text-slate-400"
                  >
                    No transactions match the current search or category filters.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Remembered Categorisation Rules */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
              <BookmarkCheck className="h-4 w-4 text-blue-600 dark:text-blue-400" />
              Approved Categorisation Rules ({rules.length})
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Automatically applied to matching narrations on current and future statement uploads
            </p>
          </div>
        </div>
        {rules.length === 0 ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">
            No custom rules saved yet. Click Edit on any transaction row and enable rule memory.
          </p>
        ) : (
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {rules.map((r) => (
              <div
                key={r.id}
                className="flex items-center justify-between py-2.5 text-xs"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">
                    "{r.keyword}"
                  </span>
                  <span className="text-slate-400">→</span>
                  <span className="font-medium text-blue-700 dark:text-blue-400">
                    {r.category}
                  </span>
                  {r.counterparty && (
                    <>
                      <span className="text-slate-400">·</span>
                      <span className="text-slate-600 dark:text-slate-300">
                        {r.counterparty}
                      </span>
                    </>
                  )}
                </div>
                {!isDemo && (
                  <button
                    onClick={() => onDeleteRule(r.id)}
                    aria-label="Delete rule"
                    className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-950/40"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Edit Modal */}
      {editingTx && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                Override Transaction Category
              </h3>
              <button
                onClick={() => setEditingTx(null)}
                className="rounded p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="mb-4 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs dark:border-slate-800 dark:bg-slate-950">
              <p className="font-medium text-slate-900 dark:text-slate-100">
                {editingTx.description}
              </p>
              <p className="mt-1 font-mono text-slate-500 dark:text-slate-400">
                {editingTx.txDate} · {formatINR(editingTx.debit || editingTx.credit)}
              </p>
            </div>

            <div className="space-y-3 text-xs">
              <div>
                <label className="mb-1 block font-medium text-slate-700 dark:text-slate-300">
                  Category
                </label>
                <select
                  value={editCategory}
                  onChange={(e) => setEditCategory(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                >
                  {TRANSACTION_CATEGORIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 block font-medium text-slate-700 dark:text-slate-300">
                  Counterparty Name
                </label>
                <input
                  type="text"
                  value={editCounterparty}
                  onChange={(e) => setEditCounterparty(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                />
              </div>

              <label className="flex items-center gap-2 pt-1 text-slate-700 dark:text-slate-300">
                <input
                  type="checkbox"
                  checked={editGst}
                  onChange={(e) => setEditGst(e.target.checked)}
                />
                Flag as GST / Tax Compliance Related
              </label>

              <div className="border-t border-slate-200 pt-3 dark:border-slate-800">
                <label className="flex items-center gap-2 font-medium text-slate-800 dark:text-slate-200">
                  <input
                    type="checkbox"
                    checked={rememberRule}
                    onChange={(e) => setRememberRule(e.target.checked)}
                  />
                  Remember rule for similar narrations
                </label>
                {rememberRule && (
                  <input
                    type="text"
                    value={ruleKeyword}
                    onChange={(e) => setRuleKeyword(e.target.value)}
                    placeholder="Keyword to match (e.g. SHREE GANESH)"
                    className="mt-2 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
                  />
                )}
              </div>
            </div>

            {isDemo && (
              <p className="mt-3 text-[11px] text-amber-700 dark:text-amber-400">
                Changes in Demo Mode apply locally for this session. Sign in to save permanent rules.
              </p>
            )}

            <div className="mt-5 flex justify-end gap-2">
              <button
                onClick={() => setEditingTx(null)}
                className="rounded-lg px-4 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
              >
                Cancel
              </button>
              <button
                onClick={handleSaveEdit}
                disabled={saving}
                className="rounded-lg bg-blue-700 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-800 disabled:opacity-50"
              >
                {saving ? 'Saving...' : 'Save Categorisation'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
