import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  MessageSquare,
  Play,
  RefreshCw,
  Send,
  ShieldAlert,
} from 'lucide-react';
import { apiFetch } from '../api';
import { formatOMR, t } from '../i18n';
import { AuthSession, Customer, Invoice, Lang } from '../types';
import { ErrorBanner, StatusText } from './StatusText';

interface Props {
  session: AuthSession;
  lang: Lang;
  preselectedInvoiceId?: string;
}

export function WhatsAppView({ session, lang, preselectedInvoiceId }: Props) {
  const dict = t(lang);
  const isAr = lang === 'ar';
  const canWrite = session.user.role !== 'viewer';
  const isAdmin = ['owner', 'admin'].includes(session.user.role);

  const [subTab, setSubTab] = useState<'send' | 'log' | 'templates' | 'policy'>('send');
  const [overview, setOverview] = useState<any>(null);
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>(preselectedInvoiceId ? [preselectedInvoiceId] : []);
  const [templateCode, setTemplateCode] = useState('');
  const [overrideLang, setOverrideLang] = useState<'' | 'en' | 'ar'>('');
  const [previewRows, setPreviewRows] = useState<any[] | null>(null);
  const [sendResult, setSendResult] = useState<any>(null);
  const [schedSummary, setSchedSummary] = useState<any>(null);

  // Incoming reply simulation
  const [simCustomerId, setSimCustomerId] = useState('');
  const [simInvoiceId, setSimInvoiceId] = useState('');
  const [simReplyText, setSimReplyText] = useState('');
  const [simAiResult, setSimAiResult] = useState<any>(null);
  const [confirmingPromise, setConfirmingPromise] = useState(false);

  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function loadAll() {
    try {
      const [ov, invs, custs] = await Promise.all([
        apiFetch('/whatsapp/overview'),
        apiFetch<Invoice[]>('/invoices'),
        apiFetch<Customer[]>('/customers'),
      ]);
      setOverview(ov);
      setInvoices(invs.filter((i) => i.outstanding_baisa > 0));
      setCustomers(custs);
      if (!simCustomerId && custs[0]) setSimCustomerId(custs[0].id);
    } catch (err: any) {
      setError(err.message);
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  useEffect(() => {
    if (preselectedInvoiceId) {
      setSelectedIds([preselectedInvoiceId]);
      setSubTab('send');
    }
  }, [preselectedInvoiceId]);

  async function handlePreview() {
    if (selectedIds.length === 0) return;
    setBusy(true);
    setError('');
    setSendResult(null);
    try {
      const res = await apiFetch('/whatsapp/preview', {
        method: 'POST',
        body: JSON.stringify({
          invoice_ids: selectedIds,
          template_code: templateCode || undefined,
          language: overrideLang || undefined,
          override_quiet_hours: true,
        }),
      });
      setPreviewRows(res.results);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleConfirmSend() {
    if (!previewRows) return;
    const eligibleIds = previewRows.filter((r) => r.eligible).map((r) => r.invoice_id);
    if (eligibleIds.length === 0) return;
    setBusy(true);
    setError('');
    try {
      const res = await apiFetch('/whatsapp/send', {
        method: 'POST',
        body: JSON.stringify({
          invoice_ids: eligibleIds,
          template_code: templateCode || undefined,
          language: overrideLang || undefined,
          override_quiet_hours: true,
        }),
      });
      setSendResult(res.results);
      setPreviewRows(null);
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleSimulateReply(e: React.FormEvent) {
    e.preventDefault();
    if (!simCustomerId || !simReplyText) return;
    setBusy(true);
    setError('');
    try {
      const res = await apiFetch('/whatsapp/simulate-reply', {
        method: 'POST',
        body: JSON.stringify({
          customer_id: simCustomerId,
          invoice_id: simInvoiceId || null,
          message_text: simReplyText,
          run_ai: true,
        }),
      });
      setSimAiResult(res.classification);
      setSimReplyText('');
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleConfirmAiPromise() {
    if (!simAiResult || !simCustomerId) return;
    setConfirmingPromise(true);
    try {
      await apiFetch('/follow-ups', {
        method: 'POST',
        body: JSON.stringify({
          customer_id: simCustomerId,
          invoice_id: simInvoiceId || null,
          channel: 'whatsapp',
          outcome: 'promised_payment',
          summary: `Staff confirmed AI-extracted commitment: ${simAiResult.suggested_next_action}`,
          promised_amount_omr: simAiResult.proposed_amount_omr || '100.000',
          promised_date: simAiResult.proposed_date || new Date(Date.now() + 7 * 86400000).toISOString().slice(0, 10),
        }),
      });
      setSimAiResult(null);
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setConfirmingPromise(false);
    }
  }

  async function handleRunScheduler() {
    setBusy(true);
    setError('');
    try {
      const res = await apiFetch('/whatsapp/run-scheduler', { method: 'POST' });
      setSchedSummary(res);
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleSavePolicy(e: React.FormEvent) {
    e.preventDefault();
    if (!overview) return;
    try {
      await apiFetch('/whatsapp/policy', {
        method: 'PUT',
        body: JSON.stringify(overview.policy),
      });
      await apiFetch('/whatsapp/config', {
        method: 'PUT',
        body: JSON.stringify(overview.config),
      });
      await loadAll();
    } catch (err: any) {
      setError(err.message);
    }
  }

  if (!overview) {
    return <div className="h-48 bg-white border border-slate-200 rounded-lg animate-pulse" />;
  }

  const isLive = overview.config.provider_mode !== 'simulation' && overview.config.has_server_token;

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">{dict.nav.whatsapp}</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            {isAr
              ? 'إدارة تذكيرات واتساب المعتمدة مع فحص الموافقة والنزاعات وساعات الهدوء'
              : 'Official WhatsApp Business Platform adapter · Consent, dispute & quiet-hour guarded'}
          </p>
        </div>

        <div className="flex items-center gap-2">
          {isAdmin && (
            <button
              type="button"
              disabled={busy}
              onClick={handleRunScheduler}
              className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-200 hover:bg-slate-50 rounded-md"
            >
              <Play className="w-3.5 h-3.5 text-teal-700" />
              <span>{isAr ? 'تشغيل الجدولة الآن' : 'Run Scheduled Check Now'}</span>
            </button>
          )}
        </div>
      </div>

      {/* Honest Simulation vs Live Status Banner */}
      <div
        className={`p-4 rounded-lg border text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
          isLive
            ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
            : 'bg-amber-50 border-amber-200 text-amber-900'
        }`}
      >
        <div className="flex items-start gap-2.5">
          {isLive ? (
            <CheckCircle2 className="w-4 h-4 text-emerald-700 shrink-0 mt-0.5" />
          ) : (
            <AlertTriangle className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
          )}
          <div>
            <p className="font-semibold">
              {isLive
                ? 'WhatsApp Business Cloud API Connected'
                : 'Sandbox Simulation Mode (Official WhatsApp Credentials Not Configured)'}
            </p>
            <p className="mt-0.5 opacity-90">
              {isLive
                ? `Active display number: ${overview.config.display_number}`
                : 'Simulated sends are logged as "Simulated Send" and never falsely marked as delivered to a customer handset. Configure WHATSAPP_ACCESS_TOKEN on the server and Phone Number ID in Policy & Setup to enable live delivery.'}
            </p>
          </div>
        </div>
        <span className="font-mono-tabular text-[11px] shrink-0">
          {overview.config.display_number}
        </span>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError('')} />}

      {schedSummary && (
        <div className="p-3 bg-slate-100 border border-slate-200 rounded-md text-xs text-slate-800 flex items-center justify-between">
          <span>
            Scheduler ran ({schedSummary.muscat_date}): <strong>{schedSummary.reminders_sent}</strong> sent,{' '}
            <strong>{schedSummary.reminders_skipped}</strong> skipped,{' '}
            <strong>{schedSummary.promises_marked_broken}</strong> promises marked broken.
          </span>
          <button type="button" onClick={() => setSchedSummary(null)} className="underline">
            Hide
          </button>
        </div>
      )}

      {/* Sub-navigation */}
      <div className="flex items-center gap-1 p-1 bg-slate-100 rounded-lg w-fit overflow-x-auto">
        {(
          [
            ['send', isAr ? 'إرسال ومعاينة' : 'Send & Preview'],
            ['log', isAr ? `السجل والردود (${overview.messages.length})` : `Delivery Log & Replies (${overview.messages.length})`],
            ['templates', isAr ? 'القوالب المعتمدة' : 'Approved Templates'],
            ['policy', isAr ? 'الإعدادات والجدول' : 'Policy & Setup'],
          ] as const
        ).map(([k, label]) => (
          <button
            key={k}
            type="button"
            onClick={() => setSubTab(k)}
            className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap ${
              subTab === k ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {subTab === 'send' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-7 bg-white border border-slate-200 rounded-lg overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-xs font-semibold text-slate-900">
                Select Open Invoices for Individual or Bulk Reminder
              </h2>
              <span className="text-[11px] text-slate-500">{selectedIds.length} selected</span>
            </div>
            <div className="divide-y divide-slate-100 max-h-[420px] overflow-y-auto">
              {invoices.map((inv) => {
                const checked = selectedIds.includes(inv.id);
                return (
                  <label
                    key={inv.id}
                    className="flex items-center justify-between gap-3 px-4 py-3 text-xs hover:bg-slate-50 cursor-pointer"
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={(e) => {
                          setPreviewRows(null);
                          setSelectedIds((prev) =>
                            e.target.checked ? [...prev, inv.id] : prev.filter((id) => id !== inv.id)
                          );
                        }}
                      />
                      <div className="min-w-0">
                        <p className="font-medium text-slate-900 truncate">
                          <span className="font-mono-tabular text-teal-800">{inv.invoice_number}</span> ·{' '}
                          {inv.customer_name}
                        </p>
                        <p className="text-[11px] text-slate-500">
                          Due {inv.due_date} · Consent: {inv.whatsapp_consent_status}
                          {inv.reminders_paused ? ' · PAUSED' : ''}
                          {inv.has_open_dispute ? ' · DISPUTED' : ''}
                        </p>
                      </div>
                    </div>
                    <span className="font-mono-tabular font-semibold shrink-0">
                      {formatOMR(inv.outstanding_baisa, lang)}
                    </span>
                  </label>
                );
              })}
            </div>
          </div>

          {/* Preview & Confirm Panel */}
          <div className="lg:col-span-5 bg-white border border-slate-200 rounded-lg p-5 space-y-4">
            <h2 className="text-sm font-semibold text-slate-900">Pre-Send Eligibility Check & Preview</h2>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Template</label>
                <select
                  value={templateCode}
                  onChange={(e) => setTemplateCode(e.target.value)}
                  className="w-full px-2.5 py-1.5 border border-slate-300 rounded-md"
                >
                  <option value="">Auto-select by days overdue</option>
                  <option value="pre_due_3d">Friendly Pre-Due (-3d)</option>
                  <option value="due_today">Due Date Notice</option>
                  <option value="overdue_7d">Overdue Polite Follow-up</option>
                  <option value="overdue_firm">Firm Overdue Notice</option>
                </select>
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Language</label>
                <select
                  value={overrideLang}
                  onChange={(e) => setOverrideLang(e.target.value as any)}
                  className="w-full px-2.5 py-1.5 border border-slate-300 rounded-md"
                >
                  <option value="">Customer Preferred</option>
                  <option value="en">English</option>
                  <option value="ar">Arabic (عربي)</option>
                </select>
              </div>
            </div>

            {canWrite && (
              <button
                type="button"
                disabled={selectedIds.length === 0 || busy}
                onClick={handlePreview}
                className="w-full py-2 px-4 text-xs font-semibold text-white bg-[#0F2744] hover:bg-slate-800 disabled:opacity-50 rounded-md"
              >
                Check Eligibility & Preview ({selectedIds.length})
              </button>
            )}

            {previewRows && (
              <div className="space-y-3 pt-2 border-t border-slate-200">
                {previewRows.map((row) => (
                  <div
                    key={row.invoice_id}
                    className={`p-3 rounded-md border text-xs space-y-1.5 ${
                      row.eligible ? 'border-emerald-200 bg-emerald-50/40' : 'border-red-200 bg-red-50/50'
                    }`}
                  >
                    <div className="flex items-center justify-between font-medium">
                      <span>
                        {row.invoice_number} · {row.customer_name}
                      </span>
                      <span className={row.eligible ? 'text-emerald-700' : 'text-red-700'}>
                        {row.eligible ? 'Eligible' : 'Blocked'}
                      </span>
                    </div>
                    {!row.eligible && (
                      <p className="text-[11px] text-red-700 flex items-center gap-1">
                        <ShieldAlert className="w-3.5 h-3.5 shrink-0" />
                        <span>{row.reasons.join(' · ')}</span>
                      </p>
                    )}
                    {row.eligible && (
                      <p className="text-[11px] text-slate-700 bg-white p-2 rounded border border-slate-200">
                        {row.preview_body}
                      </p>
                    )}
                  </div>
                ))}

                {previewRows.some((r) => r.eligible) && canWrite && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={handleConfirmSend}
                    className="w-full inline-flex items-center justify-center gap-1.5 py-2.5 px-4 text-xs font-semibold text-white bg-teal-600 hover:bg-teal-700 rounded-md"
                  >
                    <Send className="w-3.5 h-3.5" />
                    <span>
                      Confirm & Send {previewRows.filter((r) => r.eligible).length} Eligible Message(s)
                    </span>
                  </button>
                )}
              </div>
            )}

            {sendResult && (
              <div className="p-3 bg-teal-50 border border-teal-200 rounded-md text-xs text-teal-900">
                Processed {sendResult.length} reminder(s). Check Delivery Log for exact status.
              </div>
            )}
          </div>
        </div>
      )}

      {subTab === 'log' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-8 bg-white border border-slate-200 rounded-lg overflow-hidden">
            <div className="divide-y divide-slate-100">
              {overview.messages.map((m: any) => (
                <div key={m.id} className="p-4 text-xs space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <MessageSquare className="w-3.5 h-3.5 text-teal-700" />
                      <span className="font-semibold text-slate-900">{m.customer_name}</span>
                      {m.invoice_number && (
                        <span className="font-mono-tabular text-slate-500">· {m.invoice_number}</span>
                      )}
                      <span className="text-[11px] text-slate-400 capitalize">({m.direction})</span>
                    </div>
                    <StatusText status={m.status} lang={lang} />
                  </div>
                  <p className="text-slate-700 leading-relaxed">{m.body_text}</p>
                  {m.failure_reason && <p className="text-red-700 text-[11px]">Failure: {m.failure_reason}</p>}
                  <p className="text-[11px] text-slate-400 font-mono-tabular">
                    {m.sent_at.slice(0, 16).replace('T', ' ')} · Mode: {m.provider_mode} · Trigger: {m.triggered_by}
                  </p>
                </div>
              ))}
            </div>
          </div>

          {/* Simulate Inbound Reply + AI Classification */}
          <div className="lg:col-span-4 bg-white border border-slate-200 rounded-lg p-5 space-y-4 h-fit">
            <h2 className="text-sm font-semibold text-slate-900">Simulate Customer Reply (Webhook Test)</h2>
            <form onSubmit={handleSimulateReply} className="space-y-3 text-xs">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Customer</label>
                <select
                  value={simCustomerId}
                  onChange={(e) => setSimCustomerId(e.target.value)}
                  className="w-full px-2.5 py-1.5 border border-slate-300 rounded-md"
                >
                  {customers.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Related Invoice (Optional)</label>
                <select
                  value={simInvoiceId}
                  onChange={(e) => setSimInvoiceId(e.target.value)}
                  className="w-full px-2.5 py-1.5 border border-slate-300 rounded-md"
                >
                  <option value="">General</option>
                  {invoices
                    .filter((i) => i.customer_id === simCustomerId)
                    .map((i) => (
                      <option key={i.id} value={i.id}>
                        {i.invoice_number}
                      </option>
                    ))}
                </select>
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Inbound Reply Text</label>
                <textarea
                  rows={3}
                  required
                  value={simReplyText}
                  onChange={(e) => setSimReplyText(e.target.value)}
                  placeholder="e.g. We will transfer OMR 500.000 next Sunday, or please resend PDF."
                  className="w-full px-2.5 py-1.5 border border-slate-300 rounded-md"
                />
              </div>
              <button
                type="submit"
                disabled={busy || !canWrite}
                className="w-full inline-flex items-center justify-center gap-1.5 py-2 px-4 bg-[#0F2744] text-white font-semibold rounded-md hover:bg-slate-800 disabled:opacity-50"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span>Ingest Reply & Classify with Gemini AI</span>
              </button>
            </form>

            {simAiResult && (
              <div className="p-3 bg-teal-50 border border-teal-200 rounded-md text-xs space-y-2">
                <div className="flex items-center gap-1.5 font-semibold text-teal-900">
                  <Bot className="w-4 h-4" />
                  <span>AI Classification (Confirmation Required)</span>
                </div>
                <p>
                  Category: <strong className="font-mono-tabular">{simAiResult.classification}</strong>
                </p>
                {simAiResult.proposed_date && (
                  <p className="font-mono-tabular">Extracted Date: {simAiResult.proposed_date}</p>
                )}
                {simAiResult.proposed_amount_omr && (
                  <p className="font-mono-tabular">Extracted Amount: OMR {simAiResult.proposed_amount_omr}</p>
                )}
                <p className="text-slate-700">{simAiResult.suggested_next_action}</p>
                <button
                  type="button"
                  disabled={confirmingPromise}
                  onClick={handleConfirmAiPromise}
                  className="w-full py-1.5 px-3 bg-teal-600 text-white font-semibold rounded hover:bg-teal-700"
                >
                  Staff Confirm & Record Commitment
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      {subTab === 'templates' && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {overview.templates.map((tpl: any) => (
            <div key={tpl.id} className="bg-white border border-slate-200 rounded-lg p-4 space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-900">
                  {tpl.name} ({tpl.language.toUpperCase()})
                </span>
                <StatusText status={tpl.approval_status} lang={lang} />
              </div>
              <p className="text-[11px] font-mono-tabular text-slate-500">Code: {tpl.code} · {tpl.category}</p>
              <p
                dir={tpl.language === 'ar' ? 'rtl' : 'ltr'}
                className="p-3 bg-slate-50 border border-slate-200 rounded text-slate-700 leading-relaxed"
              >
                {tpl.body_text}
              </p>
            </div>
          ))}
        </div>
      )}

      {subTab === 'policy' && (
        <form onSubmit={handleSavePolicy} className="bg-white border border-slate-200 rounded-lg p-6 max-w-2xl space-y-5 text-xs">
          <h2 className="text-sm font-semibold text-slate-900">WhatsApp Adapter & Automated Reminder Policy</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block font-medium text-slate-700 mb-1">Provider Mode</label>
              <select
                value={overview.config.provider_mode}
                onChange={(e) =>
                  setOverview({ ...overview, config: { ...overview.config, provider_mode: e.target.value } })
                }
                disabled={!isAdmin}
                className="w-full px-3 py-2 border border-slate-300 rounded-md"
              >
                <option value="simulation">Simulation Sandbox (No Live API)</option>
                <option value="meta_cloud">Official Meta WhatsApp Cloud API</option>
                <option value="bsp_api">Authorised BSP Provider</option>
              </select>
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Business Display Number (+968)</label>
              <input
                value={overview.config.display_number}
                onChange={(e) =>
                  setOverview({ ...overview, config: { ...overview.config, display_number: e.target.value } })
                }
                disabled={!isAdmin}
                className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Phone Number ID (Meta Cloud)</label>
              <input
                value={overview.config.phone_number_id}
                onChange={(e) =>
                  setOverview({ ...overview, config: { ...overview.config, phone_number_id: e.target.value } })
                }
                disabled={!isAdmin}
                placeholder="Configure on Meta Business Manager"
                className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Max Messages / Customer / 24h</label>
              <input
                type="number"
                min={1}
                value={overview.config.daily_customer_cap}
                onChange={(e) =>
                  setOverview({
                    ...overview,
                    config: { ...overview.config, daily_customer_cap: Number(e.target.value) },
                  })
                }
                disabled={!isAdmin}
                className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
              />
            </div>
          </div>

          <div className="pt-4 border-t border-slate-200 space-y-3">
            <label className="flex items-center gap-2 font-medium text-slate-800">
              <input
                type="checkbox"
                checked={Boolean(overview.policy.enabled)}
                onChange={(e) =>
                  setOverview({ ...overview, policy: { ...overview.policy, enabled: e.target.checked ? 1 : 0 } })
                }
                disabled={!isAdmin}
              />
              <span>Enable background scheduled reminders (runs even when browser is closed)</span>
            </label>
            <label className="flex items-center gap-2 font-medium text-slate-800">
              <input
                type="checkbox"
                checked={Boolean(overview.policy.auto_resume_on_broken_promise)}
                onChange={(e) =>
                  setOverview({
                    ...overview,
                    policy: { ...overview.policy, auto_resume_on_broken_promise: e.target.checked ? 1 : 0 },
                  })
                }
                disabled={!isAdmin}
              />
              <span>Automatically resume reminders when a promise to pay is broken</span>
            </label>
            <div>
              <label className="block font-medium text-slate-700 mb-1">
                Schedule Offsets (days relative to due date, e.g. -3, 0, 3, 7, 14, 30)
              </label>
              <input
                value={(overview.policy.schedule_offsets || []).join(', ')}
                onChange={(e) =>
                  setOverview({
                    ...overview,
                    policy: {
                      ...overview.policy,
                      schedule_offsets: e.target.value
                        .split(',')
                        .map((x) => Number(x.trim()))
                        .filter((n) => Number.isFinite(n)),
                    },
                  })
                }
                disabled={!isAdmin}
                className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
              />
            </div>
          </div>

          {isAdmin && (
            <button
              type="submit"
              className="px-4 py-2 bg-teal-600 text-white font-semibold rounded-md hover:bg-teal-700"
            >
              Save WhatsApp Policy
            </button>
          )}
        </form>
      )}
    </div>
  );
}
