import React, { useEffect, useState } from 'react';
import { AlertOctagon, Plus, X } from 'lucide-react';
import { apiFetch } from '../api';
import { formatOMR, t } from '../i18n';
import { AuthSession, Dispute, Invoice, Lang } from '../types';
import { EmptyState, ErrorBanner, StatusText } from './StatusText';

interface Props {
  session: AuthSession;
  lang: Lang;
}

export function DisputesView({ session, lang }: Props) {
  const dict = t(lang);
  const isAr = lang === 'ar';
  const canWrite = session.user.role !== 'viewer';
  const canResolve = ['owner', 'admin', 'accountant'].includes(session.user.role);

  const [disputes, setDisputes] = useState<Dispute[]>([]);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [showAdd, setShowAdd] = useState(false);
  const [resolveItem, setResolveItem] = useState<Dispute | null>(null);
  const [resolutionNotes, setResolutionNotes] = useState('');
  const [resolveStatus, setResolveStatus] = useState<'resolved_upheld' | 'resolved_rejected'>('resolved_upheld');
  const [resumeReminders, setResumeReminders] = useState(true);
  const [form, setForm] = useState({ invoice_id: '', reason: '', description: '' });
  const [error, setError] = useState('');

  async function loadAll() {
    try {
      const [dsp, invs] = await Promise.all([
        apiFetch<Dispute[]>('/disputes'),
        apiFetch<Invoice[]>('/invoices'),
      ]);
      setDisputes(dsp);
      const openInvs = invs.filter((i) => i.outstanding_baisa > 0 && i.has_open_dispute === 0);
      setInvoices(openInvs);
      if (!form.invoice_id && openInvs[0]) setForm((p) => ({ ...p, invoice_id: openInvs[0].id }));
    } catch (err: any) {
      setError(err.message);
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiFetch('/disputes', {
        method: 'POST',
        body: JSON.stringify(form),
      });
      setShowAdd(false);
      setForm({ invoice_id: '', reason: '', description: '' });
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleResolve(e: React.FormEvent) {
    e.preventDefault();
    if (!resolveItem) return;
    try {
      await apiFetch(`/disputes/${resolveItem.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          status: resolveStatus,
          resolution_notes: resolutionNotes,
          resume_reminders: resumeReminders,
        }),
      });
      setResolveItem(null);
      setResolutionNotes('');
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">{dict.nav.disputes}</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            {isAr
              ? 'إدارة نزاعات الفواتير مع إيقاف تلقائي لتذكيرات واتساب أثناء المراجعة'
              : 'Track disputed invoices — automated reminders pause automatically during review'}
          </p>
        </div>
        {canWrite && invoices.length > 0 && (
          <button
            type="button"
            onClick={() => setShowAdd(true)}
            className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-teal-600 hover:bg-teal-700 rounded-md"
          >
            <Plus className="w-4 h-4" />
            <span>{isAr ? 'تسجيل نزاع' : 'Log Dispute'}</span>
          </button>
        )}
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError('')} />}

      {disputes.length === 0 ? (
        <EmptyState title={dict.common.noData} description="Disputed invoices raised by staff or via the Customer Portal appear here." />
      ) : (
        <div className="bg-white border border-slate-200 rounded-lg divide-y divide-slate-100">
          {disputes.map((d) => (
            <div key={d.id} className="p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 text-xs">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <AlertOctagon className="w-4 h-4 text-red-600" />
                  <span className="font-mono-tabular font-semibold text-teal-800">{d.invoice_number}</span>
                  <span className="text-slate-400">·</span>
                  <span className="font-semibold text-slate-900">{d.customer_name}</span>
                  {d.original_baisa !== undefined && (
                    <span className="font-mono-tabular text-slate-600">
                      ({formatOMR(d.original_baisa, lang)})
                    </span>
                  )}
                </div>
                <p className="font-medium text-slate-900">{d.reason}</p>
                {d.description && <p className="text-slate-600">{d.description}</p>}
                {d.resolution_notes && (
                  <p className="text-emerald-800 bg-emerald-50 border border-emerald-200 rounded px-2.5 py-1 inline-block mt-1">
                    Resolution: {d.resolution_notes}
                  </p>
                )}
                <p className="text-[11px] text-slate-400">
                  Owner: {d.owner_name || 'Unassigned'} · Opened: {d.created_at.slice(0, 10)}
                </p>
              </div>

              <div className="flex items-center gap-3 shrink-0">
                <StatusText status={d.status} lang={lang} />
                {canResolve && ['open', 'under_review'].includes(d.status) && (
                  <button
                    type="button"
                    onClick={() => setResolveItem(d)}
                    className="px-3 py-1.5 font-medium text-white bg-[#0F2744] hover:bg-slate-800 rounded"
                  >
                    Resolve
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Create Dispute Modal */}
      {showAdd && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form onSubmit={handleCreate} className="bg-white border border-slate-200 rounded-lg max-w-md w-full p-6 space-y-4 text-xs">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200">
              <h2 className="text-base font-semibold text-slate-900">Open Invoice Dispute</h2>
              <button type="button" onClick={() => setShowAdd(false)} className="text-slate-400">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="space-y-3">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Invoice*</label>
                <select
                  required
                  value={form.invoice_id}
                  onChange={(e) => setForm({ ...form, invoice_id: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                >
                  {invoices.map((i) => (
                    <option key={i.id} value={i.id}>
                      {i.invoice_number} — {i.customer_name} ({formatOMR(i.outstanding_baisa, 'en')})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Reason*</label>
                <input
                  required
                  value={form.reason}
                  onChange={(e) => setForm({ ...form, reason: e.target.value })}
                  placeholder="e.g. Damaged shipment / pricing discrepancy"
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Description</label>
                <textarea
                  rows={3}
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
              <button type="button" onClick={() => setShowAdd(false)} className="px-4 py-2 text-slate-600">
                Cancel
              </button>
              <button type="submit" className="px-4 py-2 bg-teal-600 text-white font-semibold rounded-md">
                Open Dispute & Pause Reminders
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Resolve Dispute Modal */}
      {resolveItem && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form onSubmit={handleResolve} className="bg-white border border-slate-200 rounded-lg max-w-md w-full p-6 space-y-4 text-xs">
            <div className="flex items-center justify-between pb-3 border-b border-slate-200">
              <h2 className="text-base font-semibold text-slate-900">
                Resolve Dispute · {resolveItem.invoice_number}
              </h2>
              <button type="button" onClick={() => setResolveItem(null)} className="text-slate-400">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="space-y-3">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Outcome</label>
                <select
                  value={resolveStatus}
                  onChange={(e) => setResolveStatus(e.target.value as any)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                >
                  <option value="resolved_upheld">Resolved — Customer Claim Upheld (Issue Credit Note if needed)</option>
                  <option value="resolved_rejected">Resolved — Invoice Valid / Claim Rejected</option>
                </select>
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Resolution Notes*</label>
                <textarea
                  required
                  rows={3}
                  value={resolutionNotes}
                  onChange={(e) => setResolutionNotes(e.target.value)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                />
              </div>
              <label className="flex items-center gap-2 text-slate-700">
                <input
                  type="checkbox"
                  checked={resumeReminders}
                  onChange={(e) => setResumeReminders(e.target.checked)}
                />
                <span>Resume automated WhatsApp reminders for remaining balance</span>
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
              <button type="button" onClick={() => setResolveItem(null)} className="px-4 py-2 text-slate-600">
                Cancel
              </button>
              <button type="submit" className="px-4 py-2 bg-teal-600 text-white font-semibold rounded-md">
                Confirm Resolution
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
