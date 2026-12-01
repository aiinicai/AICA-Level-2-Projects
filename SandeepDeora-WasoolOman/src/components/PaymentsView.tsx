import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Landmark,
  Plus,
  RotateCcw,
  X,
  XCircle,
} from 'lucide-react';
import { apiFetch } from '../api';
import { formatOMR, t } from '../i18n';
import { AuthSession, Customer, Invoice, Lang, Payment } from '../types';
import { downloadPaymentReceiptPdf } from '../utils/pdf';
import { EmptyState, ErrorBanner, StatusText } from './StatusText';

interface Props {
  session: AuthSession;
  lang: Lang;
  openCreateTrigger?: number;
}

export function PaymentsView({ session, lang, openCreateTrigger = 0 }: Props) {
  const dict = t(lang);
  const isAr = lang === 'ar';
  const canAccount = ['owner', 'admin', 'accountant'].includes(session.user.role);

  const [payments, setPayments] = useState<Payment[]>([]);
  const [adapter, setAdapter] = useState<any>(null);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [showRecord, setShowRecord] = useState(false);
  const [showBankMatch, setShowBankMatch] = useState(false);
  const [bankCsv, setBankCsv] = useState(
    '2026-11-18,BM-TRF-88120,Badr Contracting INV-2026-101,1000.000\n2026-11-19,BM-TRF-88121,Oman Fresh Logistics,1050.000'
  );
  const [bankMatches, setBankMatches] = useState<any[] | null>(null);
  const [error, setError] = useState('');

  const [form, setForm] = useState({
    customer_id: '',
    amount_omr: '',
    method: 'bank_transfer',
    payment_date: new Date().toISOString().slice(0, 10),
    bank_reference: '',
    notes: '',
    invoice_id: '',
  });

  async function loadAll() {
    try {
      const [payRes, custList, invList] = await Promise.all([
        apiFetch('/payments'),
        apiFetch<Customer[]>('/customers'),
        apiFetch<Invoice[]>('/invoices'),
      ]);
      setPayments(payRes.payments);
      setAdapter(payRes.payment_adapter);
      setCustomers(custList);
      setInvoices(invList.filter((i) => i.outstanding_baisa > 0));
      if (!form.customer_id && custList[0]) {
        setForm((p) => ({ ...p, customer_id: custList[0].id }));
      }
    } catch (err: any) {
      setError(err.message);
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  useEffect(() => {
    if (openCreateTrigger > 0 && canAccount) setShowRecord(true);
  }, [openCreateTrigger]);

  async function handleRecordPayment(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    try {
      const allocations = form.invoice_id
        ? [{ invoice_id: form.invoice_id, amount_omr: form.amount_omr }]
        : [];
      await apiFetch('/payments', {
        method: 'POST',
        body: JSON.stringify({
          customer_id: form.customer_id,
          amount_omr: form.amount_omr,
          method: form.method,
          payment_date: form.payment_date,
          bank_reference: form.bank_reference,
          notes: form.notes,
          allocations,
        }),
      });
      setShowRecord(false);
      setForm((p) => ({ ...p, amount_omr: '', bank_reference: '', notes: '', invoice_id: '' }));
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleVerify(id: string, decision: 'confirmed' | 'rejected') {
    try {
      await apiFetch(`/payments/${id}/verify`, {
        method: 'POST',
        body: JSON.stringify({ decision }),
      });
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleReverse(id: string, action: 'reversed' | 'refunded') {
    const reason = action === 'refunded' ? 'Customer refund issued' : 'Bank transfer reversed';
    try {
      await apiFetch(`/payments/${id}/reverse`, {
        method: 'POST',
        body: JSON.stringify({ action, reason }),
      });
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleBankMatchAnalyze() {
    const lines = bankCsv
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean)
      .map((l) => {
        const [date, reference, description, amount_omr] = l.split(',').map((s) => s.trim());
        return { date, reference, description, amount_omr };
      });
    try {
      const res = await apiFetch('/payments/bank-match', {
        method: 'POST',
        body: JSON.stringify({ lines }),
      });
      setBankMatches(res.matches);
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleConfirmBankMatch(m: any) {
    if (!m.suggested_invoice) return;
    try {
      await apiFetch('/payments', {
        method: 'POST',
        body: JSON.stringify({
          customer_id: m.suggested_invoice.customer_id,
          amount_omr: (m.amount_baisa / 1000).toFixed(3),
          method: 'bank_transfer',
          payment_date: m.date,
          bank_reference: m.reference,
          notes: `Matched from bank statement: ${m.description}`,
          allocations: [
            {
              invoice_id: m.suggested_invoice.id,
              amount_omr: (
                Math.min(m.amount_baisa, m.suggested_invoice.outstanding_baisa) / 1000
              ).toFixed(3),
            },
          ],
        }),
      });
      await loadAll();
      await handleBankMatchAnalyze();
    } catch (err: any) {
      setError(err.message);
    }
  }

  const pendingVerification = payments.filter((p) => p.status === 'verification_pending');
  const custOpenInvoices = invoices.filter((i) => i.customer_id === form.customer_id);

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">{dict.nav.payments}</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            {isAr
              ? 'تسجيل وتوزيع المدفوعات، التحقق من إيصالات العملاء، ومطابقة كشف البنك'
              : 'Manual payment allocation, portal receipt verification & bank statement matching'}
          </p>
        </div>
        {canAccount && (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setShowBankMatch(true)}
              className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-200 hover:bg-slate-50 rounded-md"
            >
              <FileSpreadsheet className="w-3.5 h-3.5 text-teal-700" />
              <span>{isAr ? 'مطابقة كشف البنك' : 'Bank Statement Match'}</span>
            </button>
            <button
              type="button"
              onClick={() => setShowRecord(true)}
              className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-teal-600 hover:bg-teal-700 rounded-md"
            >
              <Plus className="w-4 h-4" />
              <span>{dict.common.quickPayment}</span>
            </button>
          </div>
        )}
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError('')} />}

      {/* Bank Instructions & Payment Provider Status */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white border border-slate-200 rounded-lg p-4 text-xs space-y-1.5">
          <div className="flex items-center gap-2 font-semibold text-slate-900">
            <Landmark className="w-4 h-4 text-teal-700" />
            <span>Direct Business Bank Transfer Instructions (No Card Details Stored)</span>
          </div>
          <p className="text-slate-600">
            {session.business.bank_name || 'Bank not configured'} · {session.business.bank_account_name}
          </p>
          <p className="font-mono-tabular text-slate-800">
            IBAN: {session.business.bank_iban || '-'} · SWIFT: {session.business.bank_swift || '-'}
          </p>
        </div>

        {adapter && (
          <div className="bg-white border border-slate-200 rounded-lg p-4 text-xs space-y-1.5">
            <p className="font-semibold text-slate-900">{adapter.provider}</p>
            <p className="text-slate-600">{adapter.note}</p>
            <p className="text-[11px] text-slate-500">
              Customer payments settle directly to the business&apos;s bank account or configured payment provider.
            </p>
          </div>
        )}
      </div>

      {/* Pending Verification Queue */}
      {pendingVerification.length > 0 && (
        <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 space-y-3">
          <h2 className="text-xs font-semibold text-amber-900">
            Payment Reported — Verification Pending ({pendingVerification.length})
          </h2>
          <div className="space-y-2">
            {pendingVerification.map((p) => (
              <div
                key={p.id}
                className="bg-white border border-amber-200 rounded-md p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
              >
                <div>
                  <p className="font-semibold text-slate-900">
                    {p.customer_name} · <span className="font-mono-tabular">{formatOMR(p.amount_baisa, lang)}</span>
                  </p>
                  <p className="text-[11px] text-slate-600 font-mono-tabular">
                    Ref: {p.payment_ref} · Bank Ref: {p.bank_reference || '-'} · Date: {p.payment_date}
                  </p>
                  <p className="text-[11px] text-slate-500 mt-0.5">{p.notes}</p>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  {p.receipt_attachment_id && (
                    <a
                      href={`/api/attachments/${p.receipt_attachment_id}/download?token=${localStorage.getItem('wasool_oman_token')}`}
                      className="px-2.5 py-1.5 border border-slate-200 rounded hover:bg-slate-50 text-slate-700"
                    >
                      View Receipt
                    </a>
                  )}
                  {canAccount && (
                    <>
                      <button
                        type="button"
                        onClick={() => handleVerify(p.id, 'confirmed')}
                        className="inline-flex items-center gap-1 px-3 py-1.5 bg-emerald-600 text-white font-semibold rounded hover:bg-emerald-700"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        <span>Verify & Confirm</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => handleVerify(p.id, 'rejected')}
                        className="inline-flex items-center gap-1 px-3 py-1.5 border border-red-300 text-red-700 rounded hover:bg-red-50"
                      >
                        <XCircle className="w-3.5 h-3.5" />
                        <span>Reject</span>
                      </button>
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Payments Table */}
      {payments.length === 0 ? (
        <EmptyState title={dict.common.noData} description="Recorded and portal-reported payments appear here." />
      ) : (
        <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="text-start font-medium px-4 py-2.5">Ref</th>
                  <th className="text-start font-medium px-4 py-2.5">{dict.common.customer}</th>
                  <th className="text-start font-medium px-4 py-2.5">Date / Method</th>
                  <th className="text-start font-medium px-4 py-2.5">Allocations</th>
                  <th className="text-end font-medium px-4 py-2.5">{dict.common.amount}</th>
                  <th className="text-start font-medium px-4 py-2.5">{dict.common.status}</th>
                  <th className="text-end font-medium px-4 py-2.5">{dict.common.actions}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {payments.map((p) => (
                  <tr key={p.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-mono-tabular font-medium text-slate-900">
                      {p.payment_ref}
                      {p.bank_reference && (
                        <span className="block text-[11px] text-slate-400">{p.bank_reference}</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-slate-900">{p.customer_name}</td>
                    <td className="px-4 py-3 font-mono-tabular text-slate-600">
                      {p.payment_date}
                      <span className="block text-[11px] capitalize">{p.method.replace('_', ' ')}</span>
                    </td>
                    <td className="px-4 py-3 text-[11px] text-slate-600 font-mono-tabular">
                      {p.allocations && p.allocations.length > 0
                        ? p.allocations.map((a) => `${a.invoice_number} (${formatOMR(a.amount_baisa, 'en')})`).join(', ')
                        : p.unallocated_baisa > 0
                        ? `Unallocated: ${formatOMR(p.unallocated_baisa, 'en')}`
                        : '-'}
                    </td>
                    <td className="px-4 py-3 text-end font-mono-tabular font-semibold text-slate-900">
                      {formatOMR(p.amount_baisa, lang)}
                    </td>
                    <td className="px-4 py-3">
                      <StatusText status={p.status} lang={lang} />
                    </td>
                    <td className="px-4 py-3 text-end">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => downloadPaymentReceiptPdf({ business: session.business, payment: p })}
                          title="Download Receipt PDF"
                          className="p-1.5 text-slate-600 hover:text-teal-700 border border-slate-200 rounded"
                        >
                          <Download className="w-3.5 h-3.5" />
                        </button>
                        {canAccount && p.status === 'confirmed' && (
                          <button
                            type="button"
                            onClick={() => handleReverse(p.id, 'reversed')}
                            title="Reverse Payment"
                            className="p-1.5 text-slate-600 hover:text-red-700 border border-slate-200 rounded"
                          >
                            <RotateCcw className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Record Manual Payment Modal */}
      {showRecord && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form onSubmit={handleRecordPayment} className="bg-white border border-slate-200 rounded-lg max-w-md w-full p-6 space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200">
              <h2 className="text-base font-semibold text-slate-900">{dict.common.quickPayment}</h2>
              <button type="button" onClick={() => setShowRecord(false)} className="text-slate-400">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="space-y-3 text-xs">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Customer*</label>
                <select
                  required
                  value={form.customer_id}
                  onChange={(e) => setForm({ ...form, customer_id: e.target.value, invoice_id: '' })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                >
                  {customers.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Allocate to Open Invoice (Optional)</label>
                <select
                  value={form.invoice_id}
                  onChange={(e) => {
                    const inv = custOpenInvoices.find((i) => i.id === e.target.value);
                    setForm({
                      ...form,
                      invoice_id: e.target.value,
                      amount_omr: inv ? (inv.outstanding_baisa / 1000).toFixed(3) : form.amount_omr,
                    });
                  }}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                >
                  <option value="">Unallocated Credit / On Account</option>
                  {custOpenInvoices.map((i) => (
                    <option key={i.id} value={i.id}>
                      {i.invoice_number} — Due {formatOMR(i.outstanding_baisa, 'en')}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Amount (OMR)*</label>
                  <input
                    type="number"
                    step="0.001"
                    min="0.001"
                    required
                    value={form.amount_omr}
                    onChange={(e) => setForm({ ...form, amount_omr: e.target.value })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
                  />
                </div>
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Date*</label>
                  <input
                    type="date"
                    required
                    value={form.payment_date}
                    onChange={(e) => setForm({ ...form, payment_date: e.target.value })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Method</label>
                  <select
                    value={form.method}
                    onChange={(e) => setForm({ ...form, method: e.target.value })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-md"
                  >
                    <option value="bank_transfer">Bank Transfer</option>
                    <option value="cash">Cash</option>
                    <option value="cheque">Cheque</option>
                    <option value="payment_link">Verified Payment Link</option>
                  </select>
                </div>
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Bank Reference</label>
                  <input
                    value={form.bank_reference}
                    onChange={(e) => setForm({ ...form, bank_reference: e.target.value })}
                    placeholder="BM-TRF-..."
                    className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
                  />
                </div>
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
              <button
                type="button"
                onClick={() => setShowRecord(false)}
                className="px-4 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 rounded-md"
              >
                {dict.common.cancel}
              </button>
              <button
                type="submit"
                className="px-4 py-2 text-xs font-semibold text-white bg-teal-600 hover:bg-teal-700 rounded-md"
              >
                Confirm Payment
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Bank Statement CSV Matcher Modal */}
      {showBankMatch && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="bg-white border border-slate-200 rounded-lg max-w-2xl w-full p-6 space-y-4 max-h-[90vh] overflow-y-auto text-xs">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200">
              <h2 className="text-base font-semibold text-slate-900">Bank Statement CSV Reconciliation</h2>
              <button type="button" onClick={() => setShowBankMatch(false)} className="text-slate-400">
                <X className="w-5 h-5" />
              </button>
            </div>
            <p className="text-slate-600">
              Paste CSV lines (date, bank_reference, description, amount_omr) to find suggested open invoice matches and detect duplicate bank references.
            </p>
            <textarea
              rows={4}
              value={bankCsv}
              onChange={(e) => setBankCsv(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
            />
            <button
              type="button"
              onClick={handleBankMatchAnalyze}
              className="px-4 py-2 bg-[#0F2744] text-white font-semibold rounded-md hover:bg-slate-800"
            >
              Find Suggested Matches
            </button>

            {bankMatches && (
              <div className="border border-slate-200 rounded divide-y divide-slate-100">
                {bankMatches.map((m) => (
                  <div key={m.line_index} className="p-3 flex items-center justify-between gap-3">
                    <div>
                      <p className="font-medium text-slate-900">
                        {m.reference} · {formatOMR(m.amount_baisa, 'en')} ({m.date})
                      </p>
                      <p className="text-[11px] text-slate-500">{m.description}</p>
                      {m.is_duplicate && (
                        <p className="text-[11px] text-red-700 font-semibold">Duplicate bank reference already recorded</p>
                      )}
                      {m.suggested_invoice && (
                        <p className="text-[11px] text-teal-700">
                          Suggested Match: {m.suggested_invoice.invoice_number} ({m.suggested_invoice.customer_name})
                        </p>
                      )}
                    </div>
                    {m.suggested_invoice && !m.is_duplicate && (
                      <button
                        type="button"
                        onClick={() => handleConfirmBankMatch(m)}
                        className="px-3 py-1.5 bg-teal-600 text-white font-semibold rounded hover:bg-teal-700 shrink-0"
                      >
                        Reconcile Match
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
