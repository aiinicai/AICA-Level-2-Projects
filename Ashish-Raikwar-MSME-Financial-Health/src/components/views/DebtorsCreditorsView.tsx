import React, { useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AgeingAnalysis,
  DisplayUnit,
  InvoiceRecord,
} from '../../types/financial';
import {
  buildInvoiceCsvTemplate,
  parseInvoiceCsvRows,
  parseSpreadsheetFile,
} from '../../engines/validationEngine';
import { triggerTextDownload } from '../../services/storageService';
import {
  formatCompactAxisINR,
  formatDateIN,
  formatINR,
  formatPercent,
  parseStrictNumber,
  sanitizeText,
} from '../../utils/formatters';
import { SectionHeader } from '../shared/RiskBadge';

export function DebtorsCreditorsView({
  debtorsAnalysis,
  creditorsAnalysis,
  receivables,
  payables,
  asOfDate,
  unit,
  onSaveReceivables,
  onSavePayables,
}: {
  debtorsAnalysis: AgeingAnalysis;
  creditorsAnalysis: AgeingAnalysis;
  receivables: InvoiceRecord[];
  payables: InvoiceRecord[];
  asOfDate: string;
  unit: DisplayUnit;
  onSaveReceivables: (next: InvoiceRecord[]) => void;
  onSavePayables: (next: InvoiceRecord[]) => void;
}) {
  const [activeTab, setActiveTab] = useState<'debtor' | 'creditor'>('debtor');
  const [search, setSearch] = useState('');
  const [newName, setNewName] = useState('');
  const [newInvNo, setNewInvNo] = useState('');
  const [newInvDate, setNewInvDate] = useState(asOfDate);
  const [newDueDate, setNewDueDate] = useState(asOfDate);
  const [newAmount, setNewAmount] = useState('');
  const [formError, setFormError] = useState<string | null>(null);
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);
  const [uploadErrors, setUploadErrors] = useState<string[]>([]);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState<Partial<InvoiceRecord>>({});

  const isDebtor = activeTab === 'debtor';
  const analysis = isDebtor ? debtorsAnalysis : creditorsAnalysis;
  const records = isDebtor ? receivables : payables;
  const saveFn = isDebtor ? onSaveReceivables : onSavePayables;
  const partyLabel = isDebtor ? 'Customer' : 'Supplier';

  const handleAddInvoice = (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    const amt = parseStrictNumber(newAmount);
    if (!newName.trim() || !newInvNo.trim() || amt === null || amt < 0) {
      setFormError('Enter a valid party name, invoice number, and non-negative amount.');
      return;
    }
    if (newDueDate < newInvDate) {
      setFormError('Due date cannot precede the invoice date.');
      return;
    }
    const item: InvoiceRecord = {
      id: `${activeTab}-${Date.now()}`,
      type: activeTab,
      counterpartyName: sanitizeText(newName, 120),
      invoiceNumber: sanitizeText(newInvNo, 60),
      invoiceDate: newInvDate,
      dueDate: newDueDate,
      outstandingAmount: amt,
    };
    saveFn([...records, item]);
    setNewName('');
    setNewInvNo('');
    setNewAmount('');
  };

  const startEdit = (inv: InvoiceRecord) => {
    setFormError(null);
    setEditingId(inv.id);
    setEditDraft({
      counterpartyName: inv.counterpartyName,
      invoiceNumber: inv.invoiceNumber,
      invoiceDate: inv.invoiceDate,
      dueDate: inv.dueDate,
      outstandingAmount: inv.outstandingAmount,
    });
  };

  const commitEdit = () => {
    if (!editingId) return;
    const name = sanitizeText(editDraft.counterpartyName ?? '', 120);
    const invNo = sanitizeText(editDraft.invoiceNumber ?? '', 60);
    const invDate = editDraft.invoiceDate ?? '';
    const dueDate = editDraft.dueDate ?? '';
    const amt = Number(editDraft.outstandingAmount);
    if (!name || !invNo || !invDate || !dueDate || !Number.isFinite(amt) || amt < 0) {
      setFormError('Correction rejected: enter valid name, invoice number, dates, and amount.');
      return;
    }
    if (dueDate < invDate) {
      setFormError('Correction rejected: due date cannot precede invoice date.');
      return;
    }
    saveFn(
      records.map((r) =>
        r.id === editingId
          ? { ...r, counterpartyName: name, invoiceNumber: invNo, invoiceDate: invDate, dueDate, outstandingAmount: amt }
          : r
      )
    );
    setEditingId(null);
    setEditDraft({});
    setFormError(null);
  };

  const handleCsvUpload = async (file: File | undefined) => {
    if (!file) return;
    setUploadMsg(null);
    setUploadErrors([]);
    try {
      const parsed = await parseSpreadsheetFile(file);
      const { invoices, errors } = parseInvoiceCsvRows(parsed.rows, activeTab);
      if (invoices.length > 0) {
        saveFn([...records, ...invoices]);
      }
      setUploadErrors(errors);
      setUploadMsg(
        `Imported ${invoices.length} invoice(s).${errors.length > 0 ? ` ${errors.length} row(s) skipped due to validation errors.` : ''}`
      );
    } catch (err) {
      setUploadMsg(err instanceof Error ? err.message : 'Unable to parse CSV file.');
    }
  };

  const filteredInvoices = analysis.invoices.filter((inv) => {
    if (!search.trim()) return true;
    const q = search.toLowerCase();
    return (
      inv.counterpartyName.toLowerCase().includes(q) ||
      inv.invoiceNumber.toLowerCase().includes(q)
    );
  });

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Debtors & Creditors Analysis"
        subtitle={`Invoice-level ageing as of ${formatDateIN(asOfDate)} with overdue detection, concentration analysis, and Balance Sheet reconciliation.`}
        action={
          <>
            <button
              type="button"
              onClick={() =>
                triggerTextDownload(
                  buildInvoiceCsvTemplate(activeTab),
                  `${isDebtor ? 'Debtors' : 'Creditors'}_Template.csv`,
                  'text/csv;charset=utf-8'
                )
              }
              className="px-3 py-2 text-xs font-medium text-slate-800 bg-white border border-slate-300 rounded-md hover:bg-slate-50 cursor-pointer whitespace-nowrap"
            >
              Download {isDebtor ? 'Debtors' : 'Creditors'} CSV Template
            </button>
            <label className="px-3.5 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer whitespace-nowrap">
              Upload CSV
              <input
                type="file"
                accept=".csv,.xlsx"
                className="hidden"
                onChange={(e) => handleCsvUpload(e.target.files?.[0])}
              />
            </label>
          </>
        }
      />

      {uploadMsg && (
        <div className="bg-slate-50 border border-slate-200 rounded-md px-4 py-2.5 text-xs text-slate-700 space-y-1.5">
          <div>{uploadMsg}</div>
          {uploadErrors.length > 0 && (
            <ul className="list-disc pl-5 text-[#B91C1C] space-y-0.5 max-h-28 overflow-y-auto">
              {uploadErrors.map((err, i) => (
                <li key={i}>{err}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {formError && (
        <div className="bg-[#FEF2F2] border border-[#FECACA] text-[#B91C1C] rounded-md px-4 py-2 text-xs">
          {formError}
        </div>
      )}

      {/* Debtors / Creditors Switch */}
      <div className="flex items-center gap-1 p-1 bg-slate-200/70 rounded-lg w-fit">
        <button
          type="button"
          onClick={() => {
            setActiveTab('debtor');
            setEditingId(null);
            setFormError(null);
          }}
          className={`px-4 py-2 text-sm font-medium rounded-md transition-colors cursor-pointer whitespace-nowrap ${
            isDebtor ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
          }`}
        >
          A. Debtors (Receivables)
        </button>
        <button
          type="button"
          onClick={() => {
            setActiveTab('creditor');
            setEditingId(null);
            setFormError(null);
          }}
          className={`px-4 py-2 text-sm font-medium rounded-md transition-colors cursor-pointer whitespace-nowrap ${
            !isDebtor ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
          }`}
        >
          B. Creditors (Payables)
        </button>
      </div>

      {/* Summary KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <span className="text-xs font-medium text-slate-500">Total Outstanding</span>
          <div className="mt-1 font-num text-xl font-semibold text-slate-900">
            {formatINR(analysis.totalOutstanding, unit)}
          </div>
          <span className="text-[11px] text-slate-500">{analysis.invoices.length} invoice(s)</span>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <span className="text-xs font-medium text-slate-500">Overdue Amount</span>
          <div className={`mt-1 font-num text-xl font-semibold ${analysis.totalOverdue > 0 ? 'text-[#B91C1C]' : 'text-[#15803D]'}`}>
            {formatINR(analysis.totalOverdue, unit)}
          </div>
          <span className="text-[11px] text-slate-500">
            {formatPercent(analysis.overduePct, 1)} past due date
          </span>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <span className="text-xs font-medium text-slate-500">Top 5 Concentration</span>
          <div className="mt-1 font-num text-xl font-semibold text-slate-900">
            {formatPercent(analysis.top5ConcentrationPct, 1)}
          </div>
          <span className="text-[11px] text-slate-500">Share of top 5 {partyLabel.toLowerCase()}s</span>
        </div>
        <div className="bg-white border border-slate-200 rounded-lg p-4">
          <span className="text-xs font-medium text-slate-500">BS Reconciliation Variance</span>
          <div className={`mt-1 font-num text-xl font-semibold ${analysis.isReconciled === false ? 'text-[#B45309]' : 'text-[#15803D]'}`}>
            {formatINR(analysis.reconciliationVariance, unit)}
          </div>
          <span className="text-[11px] text-slate-500">
            {analysis.isReconciled === true
              ? 'Reconciled with Balance Sheet'
              : analysis.isReconciled === false
              ? `BS: ${formatINR(analysis.balanceSheetAmount, unit)}`
              : 'BS balance unavailable'}
          </span>
        </div>
      </div>

      {/* Ageing Chart + Top Counterparties */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white border border-slate-200 rounded-lg p-5">
          <h2 className="text-sm font-semibold text-slate-900">Ageing Bucket Distribution</h2>
          <p className="text-xs text-slate-500 mb-4">Calculated strictly from invoice date to analysis date</p>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analysis.buckets} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#475569' }} />
                <YAxis tickFormatter={(v) => formatCompactAxisINR(v, unit)} tick={{ fontSize: 11, fill: '#64748B' }} width={56} />
                <Tooltip formatter={(val: unknown) => formatINR(Number(val), unit)} />
                <Bar dataKey="amount" name="Outstanding" fill={isDebtor ? '#0F766E' : '#1E293B'} radius={[3, 3, 0, 0]} maxBarSize={56} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-lg p-5 overflow-hidden">
          <h2 className="text-sm font-semibold text-slate-900">
            {isDebtor ? 'Top Customers & Collection Priorities' : 'Top Suppliers & Payment Pressure'}
          </h2>
          <p className="text-xs text-slate-500 mb-3">Ranked by total outstanding exposure</p>
          <div className="overflow-x-auto max-h-56 overflow-y-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 border-b border-slate-200">
                <tr>
                  <th className="py-2 px-2 text-left">{partyLabel}</th>
                  <th className="py-2 px-2 text-right">Total</th>
                  <th className="py-2 px-2 text-right">Overdue</th>
                  <th className="py-2 px-2 text-right">Share</th>
                  <th className="py-2 px-2 text-left">Priority</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {analysis.topCounterparties.map((cp) => (
                  <tr key={cp.name}>
                    <td className="py-2 px-2 font-medium text-slate-800">{cp.name}</td>
                    <td className="py-2 px-2 text-right font-num">{formatINR(cp.totalOutstanding, unit)}</td>
                    <td className={`py-2 px-2 text-right font-num ${cp.overdueAmount > 0 ? 'text-[#B91C1C]' : 'text-slate-500'}`}>
                      {formatINR(cp.overdueAmount, unit)}
                    </td>
                    <td className="py-2 px-2 text-right font-num">{formatPercent(cp.sharePct, 1)}</td>
                    <td className={`py-2 px-2 font-semibold ${cp.priority === 'Immediate' ? 'text-[#B91C1C]' : cp.priority === 'Monitor' ? 'text-[#B45309]' : 'text-[#15803D]'}`}>
                      {cp.priority}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Add Invoice Form */}
      <form
        onSubmit={handleAddInvoice}
        className="bg-white border border-slate-200 rounded-lg p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 items-end"
      >
        <div>
          <label className="block text-[11px] font-medium text-slate-600 mb-1">{partyLabel} Name</label>
          <input
            type="text"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder={`${partyLabel} name`}
            className="w-full text-xs px-2.5 py-2 border border-slate-300 rounded-md"
            required
          />
        </div>
        <div>
          <label className="block text-[11px] font-medium text-slate-600 mb-1">Invoice Number</label>
          <input
            type="text"
            value={newInvNo}
            onChange={(e) => setNewInvNo(e.target.value)}
            placeholder="INV-2026-01"
            className="w-full text-xs px-2.5 py-2 border border-slate-300 rounded-md"
            required
          />
        </div>
        <div>
          <label className="block text-[11px] font-medium text-slate-600 mb-1">Invoice Date</label>
          <input
            type="date"
            value={newInvDate}
            onChange={(e) => setNewInvDate(e.target.value)}
            className="w-full text-xs px-2.5 py-2 border border-slate-300 rounded-md"
            required
          />
        </div>
        <div>
          <label className="block text-[11px] font-medium text-slate-600 mb-1">Due Date</label>
          <input
            type="date"
            value={newDueDate}
            onChange={(e) => setNewDueDate(e.target.value)}
            className="w-full text-xs px-2.5 py-2 border border-slate-300 rounded-md"
            required
          />
        </div>
        <div>
          <label className="block text-[11px] font-medium text-slate-600 mb-1">Outstanding (₹ INR)</label>
          <input
            type="number"
            min="0"
            value={newAmount}
            onChange={(e) => setNewAmount(e.target.value)}
            placeholder="250000"
            className="w-full font-num text-xs px-2.5 py-2 border border-slate-300 rounded-md"
            required
          />
        </div>
        <button
          type="submit"
          className="px-4 py-2 text-xs font-medium text-white bg-[#0F766E] rounded-md hover:bg-[#115E59] cursor-pointer whitespace-nowrap"
        >
          Add Invoice
        </button>
      </form>

      {/* Invoice Ledger Table with inline correction */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between gap-3 flex-wrap">
          <h3 className="text-sm font-semibold text-slate-900">Invoice Ageing Register</h3>
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={`Search ${partyLabel.toLowerCase()} or invoice...`}
            className="text-xs px-3 py-1.5 border border-slate-300 rounded-md w-56"
          />
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs sm:text-sm">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs text-slate-600">
              <tr>
                <th className="py-2.5 px-4 text-left">{partyLabel}</th>
                <th className="py-2.5 px-4 text-left">Invoice #</th>
                <th className="py-2.5 px-4 text-left">Invoice Date</th>
                <th className="py-2.5 px-4 text-left">Due Date</th>
                <th className="py-2.5 px-4 text-right">Age (d)</th>
                <th className="py-2.5 px-4 text-left">Bucket</th>
                <th className="py-2.5 px-4 text-right">Amount</th>
                <th className="py-2.5 px-4 text-left">Status</th>
                <th className="py-2.5 px-4 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredInvoices.map((inv) => {
                const isEditing = editingId === inv.id;
                if (isEditing) {
                  return (
                    <tr key={inv.id} className="bg-slate-50">
                      <td className="py-2 px-2">
                        <input
                          type="text"
                          value={editDraft.counterpartyName ?? ''}
                          onChange={(e) => setEditDraft((d) => ({ ...d, counterpartyName: e.target.value }))}
                          className="w-full text-xs px-2 py-1 border border-slate-300 rounded bg-white"
                        />
                      </td>
                      <td className="py-2 px-2">
                        <input
                          type="text"
                          value={editDraft.invoiceNumber ?? ''}
                          onChange={(e) => setEditDraft((d) => ({ ...d, invoiceNumber: e.target.value }))}
                          className="w-full text-xs font-mono px-2 py-1 border border-slate-300 rounded bg-white"
                        />
                      </td>
                      <td className="py-2 px-2">
                        <input
                          type="date"
                          value={editDraft.invoiceDate ?? ''}
                          onChange={(e) => setEditDraft((d) => ({ ...d, invoiceDate: e.target.value }))}
                          className="text-xs px-1.5 py-1 border border-slate-300 rounded bg-white"
                        />
                      </td>
                      <td className="py-2 px-2">
                        <input
                          type="date"
                          value={editDraft.dueDate ?? ''}
                          onChange={(e) => setEditDraft((d) => ({ ...d, dueDate: e.target.value }))}
                          className="text-xs px-1.5 py-1 border border-slate-300 rounded bg-white"
                        />
                      </td>
                      <td className="py-2 px-2 text-right font-num text-slate-400">—</td>
                      <td className="py-2 px-2 text-slate-400">—</td>
                      <td className="py-2 px-2">
                        <input
                          type="number"
                          min="0"
                          value={editDraft.outstandingAmount ?? 0}
                          onChange={(e) => setEditDraft((d) => ({ ...d, outstandingAmount: Number(e.target.value) }))}
                          className="w-28 text-right font-num text-xs px-2 py-1 border border-slate-300 rounded bg-white"
                        />
                      </td>
                      <td className="py-2 px-2 text-xs text-slate-500">Editing</td>
                      <td className="py-2 px-4 text-right whitespace-nowrap space-x-2">
                        <button
                          type="button"
                          onClick={commitEdit}
                          className="text-xs font-semibold text-[#0F766E] hover:underline cursor-pointer"
                        >
                          Save
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setEditingId(null);
                            setFormError(null);
                          }}
                          className="text-xs text-slate-600 hover:underline cursor-pointer"
                        >
                          Cancel
                        </button>
                      </td>
                    </tr>
                  );
                }
                return (
                  <tr key={inv.id} className="hover:bg-slate-50">
                    <td className="py-2.5 px-4 font-medium text-slate-900">{inv.counterpartyName}</td>
                    <td className="py-2.5 px-4 font-mono text-xs text-slate-600">{inv.invoiceNumber}</td>
                    <td className="py-2.5 px-4 text-slate-600 whitespace-nowrap">{formatDateIN(inv.invoiceDate)}</td>
                    <td className="py-2.5 px-4 text-slate-600 whitespace-nowrap">{formatDateIN(inv.dueDate)}</td>
                    <td className="py-2.5 px-4 text-right font-num">{inv.ageDays}</td>
                    <td className="py-2.5 px-4 whitespace-nowrap text-slate-700">{inv.bucket} d</td>
                    <td className="py-2.5 px-4 text-right font-num font-medium text-slate-900 whitespace-nowrap">
                      {formatINR(inv.outstandingAmount, unit)}
                    </td>
                    <td className={`py-2.5 px-4 whitespace-nowrap font-semibold text-xs ${inv.isOverdue ? 'text-[#B91C1C]' : 'text-[#15803D]'}`}>
                      {inv.isOverdue ? `Overdue ${inv.daysOverdue}d` : 'Current'}
                    </td>
                    <td className="py-2.5 px-4 text-right whitespace-nowrap space-x-2">
                      <button
                        type="button"
                        onClick={() => startEdit(inv)}
                        className="text-xs text-[#0F766E] hover:underline cursor-pointer"
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        onClick={() => saveFn(records.filter((r) => r.id !== inv.id))}
                        className="text-xs text-[#B91C1C] hover:underline cursor-pointer"
                      >
                        Remove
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
  );
}
