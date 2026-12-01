import React, { useEffect, useState } from 'react';
import {
  AlertOctagon,
  Download,
  FileSpreadsheet,
  MessageSquare,
  Pause,
  Play,
  Plus,
  Search,
  Upload,
  X,
} from 'lucide-react';
import { apiFetch, downloadCsvFile, fileToBase64 } from '../api';
import { formatOMR, formatOMRPlain, t } from '../i18n';
import { AuthSession, Customer, Invoice, Lang } from '../types';
import { EmptyState, ErrorBanner, StatusText } from './StatusText';

interface Props {
  session: AuthSession;
  lang: Lang;
  initialStatusFilter?: string;
  initialAgeingFilter?: string;
  initialInvoiceId?: string;
  openCreateTrigger?: number;
  onJumpToWhatsApp: (invoiceId: string) => void;
}

export function InvoicesView({
  session,
  lang,
  initialStatusFilter = '',
  initialAgeingFilter = '',
  initialInvoiceId,
  openCreateTrigger = 0,
  onJumpToWhatsApp,
}: Props) {
  const dict = t(lang);
  const isAr = lang === 'ar';
  const canWrite = session.user.role !== 'viewer';
  const canAccount = ['owner', 'admin', 'accountant'].includes(session.user.role);

  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [statusFilter, setStatusFilter] = useState(initialStatusFilter);
  const [ageingFilter, setAgeingFilter] = useState(initialAgeingFilter);
  const [search, setSearch] = useState('');
  const [selectedInv, setSelectedInv] = useState<Invoice | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [showImport, setShowImport] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Create form
  const [createForm, setCreateForm] = useState({
    customer_id: '',
    invoice_number: '',
    customer_po_ref: '',
    supplier_ref: '',
    issue_date: new Date().toISOString().slice(0, 10),
    due_date: new Date(Date.now() + 30 * 86400000).toISOString().slice(0, 10),
    original_omr: '',
    notes: '',
  });

  // Credit / Write-off / Dispute inline actions
  const [creditOmr, setCreditOmr] = useState('');
  const [creditReason, setCreditReason] = useState('');
  const [woOmr, setWoOmr] = useState('');
  const [woType, setWoType] = useState<'write_off' | 'discount' | 'payment_plan'>('discount');
  const [woReason, setWoReason] = useState('');
  const [disputeReason, setDisputeReason] = useState('');

  // CSV Import Wizard state
  const [csvHeaders, setCsvHeaders] = useState<string[]>([]);
  const [csvRawRows, setCsvRawRows] = useState<string[][]>([]);
  const [colMap, setColMap] = useState({
    invoice_number: 0,
    customer_name: 1,
    customer_phone: 2,
    issue_date: 3,
    due_date: 4,
    amount_omr: 5,
    customer_po_ref: 6,
  });
  const [importPreview, setImportPreview] = useState<any>(null);
  const [importBusy, setImportBusy] = useState(false);

  async function loadData() {
    setLoading(true);
    try {
      const [invList, custList] = await Promise.all([
        apiFetch<Invoice[]>('/invoices'),
        apiFetch<Customer[]>('/customers'),
      ]);
      setInvoices(invList);
      setCustomers(custList);
      if (!createForm.customer_id && custList[0]) {
        setCreateForm((prev) => ({ ...prev, customer_id: custList[0].id }));
      }
      if (selectedInv) {
        const refreshed = invList.find((i) => i.id === selectedInv.id);
        setSelectedInv(refreshed || null);
      } else if (initialInvoiceId) {
        const target = invList.find((i) => i.id === initialInvoiceId);
        if (target) setSelectedInv(target);
      }
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadData();
  }, []);

  useEffect(() => {
    setStatusFilter(initialStatusFilter);
    setAgeingFilter(initialAgeingFilter);
  }, [initialStatusFilter, initialAgeingFilter]);

  useEffect(() => {
    if (openCreateTrigger > 0 && canWrite) setShowCreate(true);
  }, [openCreateTrigger]);

  async function handleCreateInvoice(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    try {
      await apiFetch('/invoices', {
        method: 'POST',
        body: JSON.stringify(createForm),
      });
      setShowCreate(false);
      setCreateForm((p) => ({ ...p, invoice_number: '', original_omr: '', customer_po_ref: '', notes: '' }));
      await loadData();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleTogglePause(inv: Invoice) {
    try {
      await apiFetch(`/invoices/${inv.id}/pause`, {
        method: 'POST',
        body: JSON.stringify({
          paused: !inv.reminders_paused,
          reason: !inv.reminders_paused ? 'Paused manually by staff' : '',
        }),
      });
      await loadData();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleIssueCredit(invId: string) {
    if (!creditOmr || !creditReason) return;
    setError('');
    try {
      await apiFetch(`/invoices/${invId}/credit-note`, {
        method: 'POST',
        body: JSON.stringify({ amount_omr: creditOmr, reason: creditReason }),
      });
      setCreditOmr('');
      setCreditReason('');
      await loadData();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleRequestWriteOff(invId: string) {
    if (!woOmr || !woReason) return;
    setError('');
    try {
      await apiFetch(`/invoices/${invId}/write-off-request`, {
        method: 'POST',
        body: JSON.stringify({ amount_omr: woOmr, request_type: woType, reason: woReason }),
      });
      setWoOmr('');
      setWoReason('');
      setError('Submitted to Supervisor Approval Queue (Owner/Admin approval required).');
      await loadData();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleOpenDispute(invId: string) {
    if (!disputeReason) return;
    setError('');
    try {
      await apiFetch('/disputes', {
        method: 'POST',
        body: JSON.stringify({ invoice_id: invId, reason: disputeReason }),
      });
      setDisputeReason('');
      await loadData();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleAttachment(e: React.ChangeEvent<HTMLInputElement>, invId: string) {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const base64 = await fileToBase64(file);
      await apiFetch('/attachments', {
        method: 'POST',
        body: JSON.stringify({
          entity_type: 'invoice',
          entity_id: invId,
          file_name: file.name,
          mime_type: file.type || 'application/pdf',
          data_base64: base64,
        }),
      });
      await loadData();
    } catch (err: any) {
      setError(err.message);
    }
  }

  function parseCsvText(text: string) {
    const lines = text
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean);
    if (lines.length < 2) {
      setError('CSV must include header row and at least 1 data row.');
      return;
    }
    const splitLine = (line: string) =>
      line.split(',').map((c) => c.trim().replace(/^"|"$/g, ''));
    const headers = splitLine(lines[0]);
    const rows = lines.slice(1).map(splitLine);
    setCsvHeaders(headers);
    setCsvRawRows(rows);
    setImportPreview(null);
  }

  async function handlePreviewCsv() {
    setImportBusy(true);
    setError('');
    try {
      const mapped = csvRawRows.map((r) => ({
        invoice_number: r[colMap.invoice_number] || '',
        customer_name: r[colMap.customer_name] || '',
        customer_phone: r[colMap.customer_phone] || '',
        issue_date: r[colMap.issue_date] || '',
        due_date: r[colMap.due_date] || '',
        amount_omr: r[colMap.amount_omr] || '',
        customer_po_ref: r[colMap.customer_po_ref] || '',
      }));
      const preview = await apiFetch('/invoices/import-preview', {
        method: 'POST',
        body: JSON.stringify({ rows: mapped }),
      });
      setImportPreview(preview);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setImportBusy(false);
    }
  }

  async function handleCommitCsv() {
    if (!importPreview) return;
    const validRows = importPreview.rows.filter((r: any) => r.valid).map((r: any) => r.normalized);
    if (validRows.length === 0) return;
    setImportBusy(true);
    try {
      await apiFetch('/invoices/import-commit', {
        method: 'POST',
        body: JSON.stringify({ rows: validRows }),
      });
      setShowImport(false);
      setImportPreview(null);
      setCsvRawRows([]);
      await loadData();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setImportBusy(false);
    }
  }

  const filtered = invoices.filter((inv) => {
    if (statusFilter && inv.derived_status !== statusFilter) return false;
    if (ageingFilter && inv.ageing_bucket !== ageingFilter) return false;
    const q = search.toLowerCase();
    if (
      q &&
      !inv.invoice_number.toLowerCase().includes(q) &&
      !(inv.customer_name || '').toLowerCase().includes(q) &&
      !(inv.customer_po_ref || '').toLowerCase().includes(q)
    ) {
      return false;
    }
    return true;
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">{dict.nav.invoices}</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            {isAr
              ? 'الأرصدة المحسوبة بدقة عشرية (3 خانات) بالريال العُماني'
              : 'Decimal-safe OMR (3 decimal places) invoice ledger & CSV import'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() =>
              downloadCsvFile(
                'wasool_invoices_export.csv',
                ['Invoice #', 'Customer', 'PO Ref', 'Issue Date', 'Due Date', 'Original OMR', 'Paid OMR', 'Credits OMR', 'Outstanding OMR', 'Status'],
                filtered.map((i) => [
                  i.invoice_number,
                  i.customer_name || '',
                  i.customer_po_ref,
                  i.issue_date,
                  i.due_date,
                  formatOMRPlain(i.original_baisa),
                  formatOMRPlain(i.paid_baisa),
                  formatOMRPlain(i.credited_baisa + i.written_off_baisa),
                  formatOMRPlain(i.outstanding_baisa),
                  i.derived_status,
                ])
              )
            }
            className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-200 hover:bg-slate-50 rounded-md"
          >
            <Download className="w-3.5 h-3.5" />
            <span>{dict.common.exportCsv}</span>
          </button>

          {canAccount && (
            <button
              type="button"
              onClick={() => setShowImport(true)}
              className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-200 hover:bg-slate-50 rounded-md"
            >
              <FileSpreadsheet className="w-3.5 h-3.5 text-teal-700" />
              <span>{isAr ? 'استيراد CSV' : 'Import CSV'}</span>
            </button>
          )}

          {canWrite && (
            <button
              type="button"
              onClick={() => setShowCreate(true)}
              className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-teal-600 hover:bg-teal-700 rounded-md"
            >
              <Plus className="w-4 h-4" />
              <span>{dict.common.quickInvoice}</span>
            </button>
          )}
        </div>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError('')} />}

      {/* Filter Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-2.5 py-1.5 text-xs bg-white border border-slate-200 rounded-md"
          >
            <option value="">{isAr ? 'جميع الحالات' : 'All Statuses'}</option>
            <option value="overdue">{dict.statuses.overdue}</option>
            <option value="unpaid">{dict.statuses.unpaid}</option>
            <option value="partially_paid">{dict.statuses.partially_paid}</option>
            <option value="disputed">{dict.statuses.disputed}</option>
            <option value="verification_pending">{dict.statuses.verification_pending}</option>
            <option value="paid">{dict.statuses.paid}</option>
          </select>

          <select
            value={ageingFilter}
            onChange={(e) => setAgeingFilter(e.target.value)}
            className="px-2.5 py-1.5 text-xs bg-white border border-slate-200 rounded-md"
          >
            <option value="">{isAr ? 'كل فترات العمر' : 'All Ageing Buckets'}</option>
            <option value="current">{dict.dashboard.current}</option>
            <option value="1_30">{dict.dashboard.b1_30}</option>
            <option value="31_60">{dict.dashboard.b31_60}</option>
            <option value="61_90">{dict.dashboard.b61_90}</option>
            <option value="90_plus">{dict.dashboard.b90_plus}</option>
          </select>
        </div>

        <div className="relative w-full sm:w-64">
          <Search className="w-4 h-4 text-slate-400 absolute top-1/2 -translate-y-1/2 start-3" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={isAr ? 'رقم الفاتورة أو العميل...' : 'Invoice # or customer...'}
            className="w-full ps-9 pe-3 py-1.5 text-xs bg-white border border-slate-200 rounded-md"
          />
        </div>
      </div>

      {/* Invoices Table */}
      {loading ? (
        <div className="h-48 bg-white border border-slate-200 rounded-lg animate-pulse" />
      ) : filtered.length === 0 ? (
        <EmptyState
          title={dict.common.noData}
          description={isAr ? 'جرب تغيير الفلاتر أو إنشاء فاتورة جديدة.' : 'Try adjusting filters or create an invoice.'}
        />
      ) : (
        <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="text-start font-medium px-4 py-2.5">Invoice #</th>
                  <th className="text-start font-medium px-4 py-2.5">{dict.common.customer}</th>
                  <th className="text-start font-medium px-4 py-2.5">{dict.common.dueDate}</th>
                  <th className="text-end font-medium px-4 py-2.5">{isAr ? 'الأصلي' : 'Original'}</th>
                  <th className="text-end font-medium px-4 py-2.5">{dict.common.outstanding}</th>
                  <th className="text-start font-medium px-4 py-2.5">{dict.common.status}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((inv) => (
                  <tr
                    key={inv.id}
                    onClick={() => setSelectedInv(inv)}
                    className="cursor-pointer hover:bg-slate-50"
                  >
                    <td className="px-4 py-3">
                      <p className="font-mono-tabular font-semibold text-teal-800">{inv.invoice_number}</p>
                      {inv.customer_po_ref && (
                        <p className="text-[11px] text-slate-400 font-mono-tabular">PO: {inv.customer_po_ref}</p>
                      )}
                    </td>
                    <td className="px-4 py-3 text-slate-900 font-medium">
                      {isAr && inv.customer_name_ar ? inv.customer_name_ar : inv.customer_name}
                    </td>
                    <td className="px-4 py-3 font-mono-tabular text-slate-700">
                      {inv.due_date}
                      {inv.days_overdue > 0 && (
                        <span className="block text-[11px] text-red-600">{inv.days_overdue}d overdue</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-end font-mono-tabular text-slate-600">
                      {formatOMR(inv.original_baisa, lang)}
                    </td>
                    <td className="px-4 py-3 text-end font-mono-tabular font-semibold text-slate-900">
                      {formatOMR(inv.outstanding_baisa, lang)}
                    </td>
                    <td className="px-4 py-3">
                      <StatusText status={inv.derived_status} lang={lang} />
                      {inv.reminders_paused === 1 && (
                        <span className="block text-[11px] text-slate-400">Reminders paused</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Invoice Detail Drawer */}
      {selectedInv && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40">
          <div className="w-full max-w-xl bg-white h-full overflow-y-auto shadow-xl border-s border-slate-200 p-6 space-y-5">
            <div className="flex items-start justify-between gap-4 pb-4 border-b border-slate-200">
              <div>
                <h2 className="text-lg font-semibold text-slate-900 font-mono-tabular">
                  {selectedInv.invoice_number}
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  {selectedInv.customer_name} · Due {selectedInv.due_date}
                </p>
              </div>
              <button type="button" onClick={() => setSelectedInv(null)} className="text-slate-400 hover:text-slate-700">
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Balance Math Breakdown */}
            <div className="p-4 bg-slate-50 border border-slate-200 rounded-lg space-y-2 text-xs">
              <div className="flex justify-between">
                <span className="text-slate-600">Original Invoice Amount</span>
                <span className="font-mono-tabular font-medium">{formatOMR(selectedInv.original_baisa, lang)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600">Approved Credit Notes</span>
                <span className="font-mono-tabular text-slate-700">- {formatOMR(selectedInv.credited_baisa, lang)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600">Confirmed Payments</span>
                <span className="font-mono-tabular text-emerald-700">- {formatOMR(selectedInv.paid_baisa, lang)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600">Approved Write-offs / Discounts</span>
                <span className="font-mono-tabular text-slate-700">- {formatOMR(selectedInv.written_off_baisa, lang)}</span>
              </div>
              <div className="pt-2 border-t border-slate-200 flex justify-between text-sm font-semibold">
                <span className="text-slate-900">Outstanding Balance</span>
                <span className="font-mono-tabular text-teal-800">{formatOMR(selectedInv.outstanding_baisa, lang)}</span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <StatusText status={selectedInv.derived_status} lang={lang} />
              {selectedInv.supplier_ref && (
                <span className="text-xs text-slate-500 font-mono-tabular">· Supplier Ref: {selectedInv.supplier_ref}</span>
              )}
            </div>

            {canWrite && selectedInv.outstanding_baisa > 0 && (
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => handleTogglePause(selectedInv)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium border border-slate-200 rounded-md hover:bg-slate-50"
                >
                  {selectedInv.reminders_paused ? <Play className="w-3.5 h-3.5" /> : <Pause className="w-3.5 h-3.5" />}
                  <span>{selectedInv.reminders_paused ? 'Resume Reminders' : 'Pause Reminders'}</span>
                </button>
                <button
                  type="button"
                  onClick={() => onJumpToWhatsApp(selectedInv.id)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-white bg-teal-600 hover:bg-teal-700 rounded-md"
                >
                  <MessageSquare className="w-3.5 h-3.5" />
                  <span>Send WhatsApp Reminder</span>
                </button>
                <label className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium border border-slate-200 rounded-md hover:bg-slate-50 cursor-pointer">
                  <Upload className="w-3.5 h-3.5" />
                  <span>Attach PDF/Image</span>
                  <input type="file" className="hidden" onChange={(e) => handleAttachment(e, selectedInv.id)} />
                </label>
              </div>
            )}

            {/* Credit Note */}
            {canAccount && selectedInv.outstanding_baisa > 0 && (
              <div className="p-4 border border-slate-200 rounded-lg space-y-2.5 text-xs">
                <h3 className="font-semibold text-slate-900">Apply Credit Note</h3>
                <div className="grid grid-cols-3 gap-2">
                  <input
                    type="number"
                    step="0.001"
                    placeholder="Amount OMR"
                    value={creditOmr}
                    onChange={(e) => setCreditOmr(e.target.value)}
                    className="px-2.5 py-1.5 border border-slate-300 rounded font-mono-tabular"
                  />
                  <input
                    placeholder="Reason (e.g. returned goods)"
                    value={creditReason}
                    onChange={(e) => setCreditReason(e.target.value)}
                    className="col-span-2 px-2.5 py-1.5 border border-slate-300 rounded"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => handleIssueCredit(selectedInv.id)}
                  className="px-3 py-1.5 font-medium bg-slate-900 text-white rounded hover:bg-slate-800"
                >
                  Issue Credit Note
                </button>
              </div>
            )}

            {/* Write-off / Settlement Discount Request */}
            {canWrite && selectedInv.outstanding_baisa > 0 && (
              <div className="p-4 border border-slate-200 rounded-lg space-y-2.5 text-xs">
                <h3 className="font-semibold text-slate-900">Request Write-Off / Discount (Requires Owner/Admin Approval)</h3>
                <div className="grid grid-cols-2 gap-2">
                  <select
                    value={woType}
                    onChange={(e) => setWoType(e.target.value as any)}
                    className="px-2.5 py-1.5 border border-slate-300 rounded"
                  >
                    <option value="discount">Settlement Discount</option>
                    <option value="write_off">Bad Debt Write-Off</option>
                    <option value="payment_plan">Payment Plan</option>
                  </select>
                  <input
                    type="number"
                    step="0.001"
                    placeholder="Amount OMR"
                    value={woOmr}
                    onChange={(e) => setWoOmr(e.target.value)}
                    className="px-2.5 py-1.5 border border-slate-300 rounded font-mono-tabular"
                  />
                </div>
                <input
                  placeholder="Justification for supervisor"
                  value={woReason}
                  onChange={(e) => setWoReason(e.target.value)}
                  className="w-full px-2.5 py-1.5 border border-slate-300 rounded"
                />
                <button
                  type="button"
                  onClick={() => handleRequestWriteOff(selectedInv.id)}
                  className="px-3 py-1.5 font-medium border border-slate-300 rounded hover:bg-slate-50"
                >
                  Submit for Approval
                </button>
              </div>
            )}

            {/* Open Dispute */}
            {canWrite && selectedInv.has_open_dispute === 0 && selectedInv.outstanding_baisa > 0 && (
              <div className="p-4 border border-slate-200 rounded-lg space-y-2.5 text-xs">
                <h3 className="font-semibold text-slate-900 flex items-center gap-1.5">
                  <AlertOctagon className="w-3.5 h-3.5 text-red-600" />
                  <span>Raise Invoice Dispute (Auto-Pauses Reminders)</span>
                </h3>
                <div className="flex gap-2">
                  <input
                    placeholder="Dispute reason (e.g. quantity shortage)"
                    value={disputeReason}
                    onChange={(e) => setDisputeReason(e.target.value)}
                    className="flex-1 px-2.5 py-1.5 border border-slate-300 rounded"
                  />
                  <button
                    type="button"
                    onClick={() => handleOpenDispute(selectedInv.id)}
                    className="px-3 py-1.5 font-medium text-red-700 border border-red-300 rounded hover:bg-red-50"
                  >
                    Open Dispute
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Manual Create Invoice Modal */}
      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form
            onSubmit={handleCreateInvoice}
            className="bg-white border border-slate-200 rounded-lg max-w-md w-full p-6 space-y-4"
          >
            <div className="flex items-center justify-between pb-3 border-b border-slate-200">
              <h2 className="text-base font-semibold text-slate-900">{dict.common.quickInvoice}</h2>
              <button type="button" onClick={() => setShowCreate(false)} className="text-slate-400">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="space-y-3 text-xs">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Customer*</label>
                <select
                  required
                  value={createForm.customer_id}
                  onChange={(e) => setCreateForm({ ...createForm, customer_id: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                >
                  {customers.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Invoice Number*</label>
                  <input
                    required
                    value={createForm.invoice_number}
                    onChange={(e) => setCreateForm({ ...createForm, invoice_number: e.target.value })}
                    placeholder="INV-2026-112"
                    className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
                  />
                </div>
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Amount (OMR)*</label>
                  <input
                    type="number"
                    step="0.001"
                    min="0.001"
                    required
                    value={createForm.original_omr}
                    onChange={(e) => setCreateForm({ ...createForm, original_omr: e.target.value })}
                    placeholder="450.250"
                    className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Issue Date*</label>
                  <input
                    type="date"
                    required
                    value={createForm.issue_date}
                    onChange={(e) => setCreateForm({ ...createForm, issue_date: e.target.value })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
                  />
                </div>
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Due Date*</label>
                  <input
                    type="date"
                    required
                    value={createForm.due_date}
                    onChange={(e) => setCreateForm({ ...createForm, due_date: e.target.value })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Customer PO Ref</label>
                  <input
                    value={createForm.customer_po_ref}
                    onChange={(e) => setCreateForm({ ...createForm, customer_po_ref: e.target.value })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
                  />
                </div>
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Supplier Sales Ref</label>
                  <input
                    value={createForm.supplier_ref}
                    onChange={(e) => setCreateForm({ ...createForm, supplier_ref: e.target.value })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
                  />
                </div>
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
              <button
                type="button"
                onClick={() => setShowCreate(false)}
                className="px-4 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 rounded-md"
              >
                {dict.common.cancel}
              </button>
              <button
                type="submit"
                className="px-4 py-2 text-xs font-semibold text-white bg-teal-600 hover:bg-teal-700 rounded-md"
              >
                {dict.common.save}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* CSV Import Wizard Modal */}
      {showImport && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="bg-white border border-slate-200 rounded-lg max-w-3xl w-full p-6 space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200">
              <div>
                <h2 className="text-base font-semibold text-slate-900">Import Invoices from CSV</h2>
                <p className="text-xs text-slate-500">Map columns, validate dates/OMR decimals, and detect duplicates.</p>
              </div>
              <button type="button" onClick={() => setShowImport(false)} className="text-slate-400">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <button
                type="button"
                onClick={() =>
                  downloadCsvFile(
                    'wasool_invoices_template.csv',
                    ['invoice_number', 'customer_name', 'customer_phone', 'issue_date', 'due_date', 'amount_omr', 'customer_po_ref'],
                    [
                      ['INV-2026-201', 'Badr Contracting & Civil Works', '+968 9234 7810', '2026-11-01', '2026-12-01', '525.750', 'PO-901'],
                      ['INV-2026-202', 'Qurum Desert Supplies LLC', '+968 9555 2109', '2026-11-10', '2026-12-10', '1140.000', 'PO-332'],
                    ]
                  )
                }
                className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-slate-200 rounded hover:bg-slate-50 font-medium"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Download CSV Template</span>
              </button>

              <label className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-teal-600 text-white rounded hover:bg-teal-700 cursor-pointer font-semibold">
                <Upload className="w-3.5 h-3.5" />
                <span>Select CSV File</span>
                <input
                  type="file"
                  accept=".csv,text/csv"
                  className="hidden"
                  onChange={async (e) => {
                    const f = e.target.files?.[0];
                    if (f) parseCsvText(await f.text());
                  }}
                />
              </label>
            </div>

            {csvHeaders.length > 0 && (
              <div className="space-y-3">
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                  {Object.keys(colMap).map((field) => (
                    <div key={field}>
                      <label className="block font-medium text-slate-600 mb-1">{field}</label>
                      <select
                        value={(colMap as any)[field]}
                        onChange={(e) => setColMap({ ...colMap, [field]: Number(e.target.value) })}
                        className="w-full px-2 py-1.5 border border-slate-300 rounded"
                      >
                        {csvHeaders.map((h, i) => (
                          <option key={h + i} value={i}>
                            {h}
                          </option>
                        ))}
                      </select>
                    </div>
                  ))}
                </div>
                <button
                  type="button"
                  disabled={importBusy}
                  onClick={handlePreviewCsv}
                  className="px-4 py-2 text-xs font-semibold text-white bg-[#0F2744] hover:bg-slate-800 rounded-md"
                >
                  {importBusy ? 'Validating...' : `Validate ${csvRawRows.length} Rows`}
                </button>
              </div>
            )}

            {importPreview && (
              <div className="space-y-3">
                <div className="flex items-center justify-between text-xs bg-slate-50 p-3 rounded border border-slate-200">
                  <span>
                    Valid: <strong className="text-emerald-700">{importPreview.valid_count}</strong> · Errors/Duplicates:{' '}
                    <strong className="text-red-700">{importPreview.invalid_count}</strong>
                  </span>
                  {importPreview.valid_count > 0 && (
                    <button
                      type="button"
                      disabled={importBusy}
                      onClick={handleCommitCsv}
                      className="px-4 py-1.5 bg-teal-600 text-white font-semibold rounded hover:bg-teal-700"
                    >
                      Import {importPreview.valid_count} Valid Invoices
                    </button>
                  )}
                </div>
                <div className="max-h-56 overflow-y-auto border border-slate-200 rounded">
                  <table className="w-full text-xs">
                    <thead className="bg-slate-50 border-b border-slate-200">
                      <tr>
                        <th className="text-start px-3 py-2">Row</th>
                        <th className="text-start px-3 py-2">Invoice #</th>
                        <th className="text-start px-3 py-2">Customer</th>
                        <th className="text-end px-3 py-2">OMR</th>
                        <th className="text-start px-3 py-2">Validation</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {importPreview.rows.map((r: any) => (
                        <tr key={r.row_index}>
                          <td className="px-3 py-2 font-mono-tabular">{r.row_index}</td>
                          <td className="px-3 py-2 font-mono-tabular">{r.normalized.invoice_number}</td>
                          <td className="px-3 py-2">{r.normalized.customer_name}</td>
                          <td className="px-3 py-2 text-end font-mono-tabular">{r.normalized.amount_omr}</td>
                          <td className="px-3 py-2">
                            {r.valid ? (
                              <span className="text-emerald-700 font-medium">
                                Ready {r.will_create_customer ? '(+ new customer)' : ''}
                              </span>
                            ) : (
                              <span className="text-red-700">{r.errors.join(', ')}</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
