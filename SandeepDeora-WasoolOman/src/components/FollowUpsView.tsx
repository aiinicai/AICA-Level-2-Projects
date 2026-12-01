import React, { useEffect, useState } from 'react';
import { AlertTriangle, Calendar, Check, Plus, ShieldCheck, X } from 'lucide-react';
import { apiFetch } from '../api';
import { formatOMR, t } from '../i18n';
import { AuthSession, Customer, FollowUp, Invoice, Lang, PromiseItem } from '../types';
import { EmptyState, ErrorBanner, StatusText } from './StatusText';

interface Props {
  session: AuthSession;
  lang: Lang;
  openLogTrigger?: number;
}

const OUTCOMES = [
  'no_answer',
  'reminder_sent',
  'customer_requested_invoice',
  'promised_payment',
  'partial_payment_received',
  'disputed',
  'escalated',
  'closed',
];

export function FollowUpsView({ session, lang, openLogTrigger = 0 }: Props) {
  const dict = t(lang);
  const isAr = lang === 'ar';
  const canWrite = session.user.role !== 'viewer';
  const isSupervisor = ['owner', 'admin'].includes(session.user.role);

  const [tab, setTab] = useState<'tasks' | 'promises' | 'approvals'>('tasks');
  const [followUps, setFollowUps] = useState<FollowUp[]>([]);
  const [promises, setPromises] = useState<PromiseItem[]>([]);
  const [approvals, setApprovals] = useState<any[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [members, setMembers] = useState<any[]>([]);
  const [today, setToday] = useState('');
  const [showLog, setShowLog] = useState(false);
  const [error, setError] = useState('');

  const [form, setForm] = useState({
    customer_id: '',
    invoice_id: '',
    channel: 'call',
    outcome: 'promised_payment',
    summary: '',
    next_action: '',
    next_follow_up_date: '',
    assigned_to_user_id: session.user.id,
    promised_amount_omr: '',
    promised_date: '',
  });

  async function loadAll() {
    try {
      const [fuData, custList, invList, appList, settings] = await Promise.all([
        apiFetch('/follow-ups'),
        apiFetch<Customer[]>('/customers'),
        apiFetch<Invoice[]>('/invoices'),
        apiFetch('/approvals'),
        apiFetch('/settings'),
      ]);
      setToday(fuData.today);
      setFollowUps(fuData.follow_ups);
      setPromises(fuData.promises);
      setCustomers(custList);
      setInvoices(invList);
      setApprovals(appList);
      setMembers(settings.members || []);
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
    if (openLogTrigger > 0 && canWrite) setShowLog(true);
  }, [openLogTrigger]);

  async function handleLogSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    try {
      await apiFetch('/follow-ups', {
        method: 'POST',
        body: JSON.stringify(form),
      });
      setShowLog(false);
      setForm((p) => ({ ...p, summary: '', next_action: '', promised_amount_omr: '' }));
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleCompleteTask(id: string, complete: boolean) {
    await apiFetch(`/follow-ups/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ complete }),
    });
    await loadAll();
  }

  async function handleReassign(id: string, userId: string) {
    await apiFetch(`/follow-ups/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ assigned_to_user_id: userId }),
    });
    await loadAll();
  }

  async function handlePromiseDecision(id: string, status: 'kept' | 'broken') {
    await apiFetch(`/promises/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    });
    await loadAll();
  }

  async function handleApprovalDecision(id: string, decision: 'approved' | 'rejected') {
    await apiFetch(`/approvals/${id}/review`, {
      method: 'POST',
      body: JSON.stringify({ decision }),
    });
    await loadAll();
  }

  const brokenPromises = promises.filter((p) => p.status === 'broken');
  const pendingTasks = followUps.filter((f) => !f.completed_at);
  const custInvoices = invoices.filter((i) => i.customer_id === form.customer_id && i.outstanding_baisa > 0);

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">{dict.nav.followups}</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            {isAr
              ? 'مهام اليوم، المتابعات المتأخرة، تقويم وعود السداد، وموافقات المشرف'
              : 'My tasks today, overdue follow-ups, promise-to-pay schedule & supervisor approvals'}
          </p>
        </div>
        {canWrite && (
          <button
            type="button"
            onClick={() => setShowLog(true)}
            className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-teal-600 hover:bg-teal-700 rounded-md"
          >
            <Plus className="w-4 h-4" />
            <span>{dict.common.quickFollowup}</span>
          </button>
        )}
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError('')} />}

      {brokenPromises.length > 0 && (
        <div className="p-3.5 bg-red-50 border border-red-200 rounded-lg flex items-center justify-between gap-3 text-xs text-red-900">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-red-600 shrink-0" />
            <span>
              <strong>{brokenPromises.length}</strong> broken promise(s) require immediate follow-up or manager escalation.
            </span>
          </div>
          <button
            type="button"
            onClick={() => setTab('promises')}
            className="font-semibold underline whitespace-nowrap"
          >
            Review Promises
          </button>
        </div>
      )}

      {/* Tabs */}
      <div className="flex items-center gap-1 p-1 bg-slate-100 rounded-lg w-fit">
        {(
          [
            ['tasks', isAr ? `مهام اليوم (${pendingTasks.length})` : `My Tasks & Queue (${pendingTasks.length})`],
            ['promises', isAr ? `وعود السداد (${promises.length})` : `Promise Calendar (${promises.length})`],
            ['approvals', isAr ? `موافقات المشرف (${approvals.filter((a) => a.status === 'pending').length})` : `Approvals (${approvals.filter((a) => a.status === 'pending').length})`],
          ] as const
        ).map(([k, label]) => (
          <button
            key={k}
            type="button"
            onClick={() => setTab(k)}
            className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap ${
              tab === k ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === 'tasks' && (
        <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          {followUps.length === 0 ? (
            <EmptyState title={dict.common.noData} description="Log your first call, WhatsApp, or visit follow-up." />
          ) : (
            <div className="divide-y divide-slate-100">
              {followUps.map((f) => {
                const isOverdueTask = !f.completed_at && f.next_follow_up_date && f.next_follow_up_date < today;
                return (
                  <div key={f.id} className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <span className="font-semibold text-slate-900">{f.customer_name}</span>
                        {f.invoice_number && (
                          <span className="font-mono-tabular text-teal-700">· {f.invoice_number}</span>
                        )}
                        <span className="text-slate-400">·</span>
                        <span className="capitalize text-slate-600">
                          {f.channel} ({f.outcome.replace(/_/g, ' ')})
                        </span>
                        {isOverdueTask && (
                          <span className="text-red-700 font-semibold">· Overdue ({f.next_follow_up_date})</span>
                        )}
                      </div>
                      <p className="text-xs text-slate-700">{f.summary}</p>
                      {f.next_action && (
                        <p className="text-[11px] text-slate-500">
                          Next: {f.next_action} {f.next_follow_up_date ? `(${f.next_follow_up_date})` : ''} · Owner: {f.assigned_name || '-'}
                        </p>
                      )}
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      {isSupervisor && !f.completed_at && (
                        <select
                          value={f.assigned_to_user_id || ''}
                          onChange={(e) => handleReassign(f.id, e.target.value)}
                          className="px-2 py-1 text-xs border border-slate-200 rounded"
                        >
                          {members.map((m) => (
                            <option key={m.user_id} value={m.user_id}>
                              {m.name}
                            </option>
                          ))}
                        </select>
                      )}
                      {canWrite && (
                        <button
                          type="button"
                          onClick={() => handleCompleteTask(f.id, !f.completed_at)}
                          className={`inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium rounded border ${
                            f.completed_at
                              ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
                              : 'border-slate-200 text-slate-700 hover:bg-slate-50'
                          }`}
                        >
                          <Check className="w-3.5 h-3.5" />
                          <span>{f.completed_at ? 'Completed' : 'Mark Done'}</span>
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {tab === 'promises' && (
        <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
              <tr>
                <th className="text-start px-4 py-2.5">{dict.common.customer}</th>
                <th className="text-start px-4 py-2.5">Invoice #</th>
                <th className="text-start font-medium px-4 py-2.5">Promised Date</th>
                <th className="text-end font-medium px-4 py-2.5">Promised Amount</th>
                <th className="text-start px-4 py-2.5">{dict.common.status}</th>
                <th className="text-end px-4 py-2.5">{dict.common.actions}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {promises.map((p) => (
                <tr key={p.id}>
                  <td className="px-4 py-3 font-medium text-slate-900">{p.customer_name}</td>
                  <td className="px-4 py-3 font-mono-tabular text-teal-700">{p.invoice_number || '-'}</td>
                  <td className="px-4 py-3 font-mono-tabular">
                    <span className="inline-flex items-center gap-1">
                      <Calendar className="w-3.5 h-3.5 text-slate-400" />
                      {p.promised_date}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-end font-mono-tabular font-semibold">
                    {formatOMR(p.promised_amount_baisa, lang)}
                  </td>
                  <td className="px-4 py-3">
                    <StatusText status={p.status} lang={lang} />
                  </td>
                  <td className="px-4 py-3 text-end">
                    {canWrite && p.status === 'active' && (
                      <div className="inline-flex gap-1.5">
                        <button
                          type="button"
                          onClick={() => handlePromiseDecision(p.id, 'kept')}
                          className="px-2 py-1 text-[11px] font-medium text-emerald-700 border border-emerald-300 rounded hover:bg-emerald-50"
                        >
                          Kept
                        </button>
                        <button
                          type="button"
                          onClick={() => handlePromiseDecision(p.id, 'broken')}
                          className="px-2 py-1 text-[11px] font-medium text-red-700 border border-red-300 rounded hover:bg-red-50"
                        >
                          Broken
                        </button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'approvals' && (
        <div className="bg-white border border-slate-200 rounded-lg divide-y divide-slate-100">
          {approvals.length === 0 ? (
            <EmptyState title="No approval requests" description="Discount, write-off, and payment plan requests appear here." />
          ) : (
            approvals.map((a) => (
              <div key={a.id} className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <ShieldCheck className="w-4 h-4 text-teal-700" />
                    <span className="font-semibold text-slate-900">
                      {a.customer_name} · {a.invoice_number}
                    </span>
                    <span className="capitalize text-slate-500">({a.request_type.replace('_', ' ')})</span>
                  </div>
                  <p className="text-slate-700">{a.reason}</p>
                  <p className="text-[11px] text-slate-500 font-mono-tabular">
                    Requested: {formatOMR(a.amount_baisa, lang)} by {a.requested_by_name}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusText status={a.status} lang={lang} />
                  {isSupervisor && a.status === 'pending' && (
                    <>
                      <button
                        type="button"
                        onClick={() => handleApprovalDecision(a.id, 'approved')}
                        className="px-3 py-1.5 font-semibold text-white bg-emerald-600 hover:bg-emerald-700 rounded"
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        onClick={() => handleApprovalDecision(a.id, 'rejected')}
                        className="px-3 py-1.5 font-medium text-red-700 border border-red-300 rounded hover:bg-red-50"
                      >
                        Reject
                      </button>
                    </>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* Log Follow-Up Modal */}
      {showLog && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form
            onSubmit={handleLogSubmit}
            className="bg-white border border-slate-200 rounded-lg max-w-lg w-full p-6 space-y-4 max-h-[90vh] overflow-y-auto"
          >
            <div className="flex items-center justify-between pb-3 border-b border-slate-200">
              <h2 className="text-base font-semibold text-slate-900">{dict.common.quickFollowup}</h2>
              <button type="button" onClick={() => setShowLog(false)} className="text-slate-400">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-3">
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
                  <label className="block font-medium text-slate-700 mb-1">Invoice (Optional)</label>
                  <select
                    value={form.invoice_id}
                    onChange={(e) => setForm({ ...form, invoice_id: e.target.value })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-md"
                  >
                    <option value="">Account-level follow-up</option>
                    {custInvoices.map((i) => (
                      <option key={i.id} value={i.id}>
                        {i.invoice_number} ({formatOMR(i.outstanding_baisa, 'en')})
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Channel</label>
                  <select
                    value={form.channel}
                    onChange={(e) => setForm({ ...form, channel: e.target.value })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-md"
                  >
                    <option value="call">Phone Call</option>
                    <option value="whatsapp">WhatsApp</option>
                    <option value="email">Email</option>
                    <option value="meeting">In-Person Meeting</option>
                    <option value="note">Internal Note</option>
                  </select>
                </div>
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Outcome</label>
                  <select
                    value={form.outcome}
                    onChange={(e) => setForm({ ...form, outcome: e.target.value })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-md"
                  >
                    {OUTCOMES.map((o) => (
                      <option key={o} value={o}>
                        {o.replace(/_/g, ' ')}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {form.outcome === 'promised_payment' && (
                <div className="grid grid-cols-2 gap-3 p-3 bg-teal-50 border border-teal-200 rounded-md">
                  <div>
                    <label className="block font-medium text-teal-900 mb-1">Promised Amount (OMR)</label>
                    <input
                      type="number"
                      step="0.001"
                      required
                      value={form.promised_amount_omr}
                      onChange={(e) => setForm({ ...form, promised_amount_omr: e.target.value })}
                      className="w-full px-2.5 py-1.5 border border-teal-300 rounded bg-white font-mono-tabular"
                    />
                  </div>
                  <div>
                    <label className="block font-medium text-teal-900 mb-1">Promised Date</label>
                    <input
                      type="date"
                      required
                      value={form.promised_date}
                      onChange={(e) => setForm({ ...form, promised_date: e.target.value })}
                      className="w-full px-2.5 py-1.5 border border-teal-300 rounded bg-white font-mono-tabular"
                    />
                  </div>
                </div>
              )}

              <div>
                <label className="block font-medium text-slate-700 mb-1">Summary*</label>
                <textarea
                  required
                  rows={3}
                  value={form.summary}
                  onChange={(e) => setForm({ ...form, summary: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Next Action</label>
                  <input
                    value={form.next_action}
                    onChange={(e) => setForm({ ...form, next_action: e.target.value })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-md"
                  />
                </div>
                <div>
                  <label className="block font-medium text-slate-700 mb-1">Next Follow-Up Date</label>
                  <input
                    type="date"
                    value={form.next_follow_up_date}
                    onChange={(e) => setForm({ ...form, next_follow_up_date: e.target.value })}
                    className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
                  />
                </div>
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
              <button
                type="button"
                onClick={() => setShowLog(false)}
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
    </div>
  );
}
