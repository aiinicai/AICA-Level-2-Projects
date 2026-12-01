import React, { useEffect, useState } from 'react';
import {
  Download,
  ExternalLink,
  FileUp,
  Link2,
  Plus,
  Search,
  ShieldCheck,
  X,
} from 'lucide-react';
import { apiFetch, fileToBase64 } from '../api';
import { formatOMR, t } from '../i18n';
import { AuthSession, Customer, Lang } from '../types';
import { downloadCustomerStatementPdf } from '../utils/pdf';
import { EmptyState, ErrorBanner, StatusText } from './StatusText';

interface Props {
  session: AuthSession;
  lang: Lang;
  initialCustomerId?: string;
  onOpenPortalPreview: (token: string) => void;
}

export function CustomersView({ session, lang, initialCustomerId, onOpenPortalPreview }: Props) {
  const dict = t(lang);
  const isAr = lang === 'ar';
  const canWrite = session.user.role !== 'viewer';

  const [customers, setCustomers] = useState<Customer[]>([]);
  const [members, setMembers] = useState<any[]>([]);
  const [search, setSearch] = useState('');
  const [savedView, setSavedView] = useState<'all' | 'overdue' | 'opted_out' | 'mine'>('all');
  const [selectedId, setSelectedId] = useState<string | null>(initialCustomerId || null);
  const [detail, setDetail] = useState<any>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [portalLink, setPortalLink] = useState<string | null>(null);

  // New customer form state
  const [form, setForm] = useState({
    name: '',
    name_ar: '',
    contact_person: '',
    phone: '+968 ',
    whatsapp_number: '+968 ',
    email: '',
    preferred_lang: 'en',
    payment_terms_days: '30',
    credit_limit_omr: '',
    branch_id: session.branches[0]?.id || '',
    assigned_collector_id: session.user.id,
    whatsapp_consent_status: 'granted',
    whatsapp_consent_source: 'Signed Credit Application',
    notes: '',
  });

  async function loadCustomers() {
    setLoading(true);
    try {
      const [list, settings] = await Promise.all([
        apiFetch<Customer[]>('/customers'),
        apiFetch('/settings'),
      ]);
      setCustomers(list);
      setMembers(settings.members || []);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function loadDetail(id: string) {
    setPortalLink(null);
    try {
      const d = await apiFetch(`/customers/${id}`);
      setDetail(d);
    } catch (err: any) {
      setError(err.message);
    }
  }

  useEffect(() => {
    loadCustomers();
  }, []);

  useEffect(() => {
    if (initialCustomerId) setSelectedId(initialCustomerId);
  }, [initialCustomerId]);

  useEffect(() => {
    if (selectedId) loadDetail(selectedId);
    else setDetail(null);
  }, [selectedId]);

  async function handleCreateCustomer(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    try {
      const res = await apiFetch<{ id: string }>('/customers', {
        method: 'POST',
        body: JSON.stringify({
          ...form,
          payment_terms_days: Number(form.payment_terms_days) || 30,
        }),
      });
      setShowAdd(false);
      await loadCustomers();
      setSelectedId(res.id);
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleConsentUpdate(custId: string, status: 'granted' | 'withdrawn') {
    try {
      await apiFetch(`/customers/${custId}/consent`, {
        method: 'PATCH',
        body: JSON.stringify({
          status,
          source: 'Staff Console',
          reason: status === 'withdrawn' ? 'Opt-out recorded by staff' : 'Consent confirmed by staff',
        }),
      });
      await loadCustomers();
      await loadDetail(custId);
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleGeneratePortalLink(custId: string) {
    try {
      const res = await apiFetch<{ token: string; path: string }>(`/customers/${custId}/portal-link`, {
        method: 'POST',
      });
      setPortalLink(res.token);
      await loadDetail(custId);
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleUploadAttachment(e: React.ChangeEvent<HTMLInputElement>, custId: string) {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const base64 = await fileToBase64(file);
      await apiFetch('/attachments', {
        method: 'POST',
        body: JSON.stringify({
          entity_type: 'customer',
          entity_id: custId,
          file_name: file.name,
          mime_type: file.type || 'application/pdf',
          data_base64: base64,
        }),
      });
      await loadDetail(custId);
    } catch (err: any) {
      setError(err.message);
    }
  }

  const filtered = customers.filter((c) => {
    const q = search.toLowerCase();
    const matchesSearch =
      !q ||
      c.name.toLowerCase().includes(q) ||
      c.name_ar.includes(search) ||
      c.phone.includes(search) ||
      c.email.toLowerCase().includes(q);
    if (!matchesSearch) return false;
    if (savedView === 'overdue') return (c.overdue_baisa || 0) > 0;
    if (savedView === 'opted_out') return c.whatsapp_consent_status === 'withdrawn';
    if (savedView === 'mine') return c.assigned_collector_id === session.user.id;
    return true;
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">{dict.nav.customers}</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            {isAr
              ? 'إدارة بيانات العملاء، حدود الائتمان، موافقات واتساب، وكشوف الحساب'
              : 'Manage credit terms, WhatsApp consent governance, statements & portal access'}
          </p>
        </div>
        {canWrite && (
          <button
            type="button"
            onClick={() => setShowAdd(true)}
            className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-teal-600 hover:bg-teal-700 rounded-md whitespace-nowrap"
          >
            <Plus className="w-4 h-4" />
            <span>{isAr ? 'إضافة عميل' : 'Add Customer'}</span>
          </button>
        )}
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError('')} />}

      {/* Saved Views + Search */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div className="flex items-center gap-1 p-1 bg-slate-100 rounded-lg overflow-x-auto">
          {(
            [
              ['all', isAr ? 'الكل' : 'All Customers'],
              ['overdue', isAr ? 'متأخرون' : 'Overdue Accounts'],
              ['opted_out', isAr ? 'ملغى واتساب' : 'Opted-Out'],
              ['mine', isAr ? 'عملائي' : 'Assigned to Me'],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setSavedView(key)}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap ${
                savedView === key
                  ? 'bg-white text-slate-900 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="relative w-full md:w-72">
          <Search className="w-4 h-4 text-slate-400 absolute top-1/2 -translate-y-1/2 start-3" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={isAr ? 'بحث بالاسم أو +968...' : 'Filter by name or +968 phone...'}
            className="w-full ps-9 pe-3 py-1.5 text-xs bg-white border border-slate-200 rounded-md"
          />
        </div>
      </div>

      {/* Table */}
      {loading ? (
        <div className="h-48 bg-white border border-slate-200 rounded-lg animate-pulse" />
      ) : filtered.length === 0 ? (
        <EmptyState
          title={dict.common.noData}
          description={
            isAr ? 'أضف عملاء أو عدّل خيارات التصفية.' : 'Adjust your filter or add a new customer.'
          }
        />
      ) : (
        <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="text-start font-medium px-4 py-2.5">{dict.common.customer}</th>
                  <th className="text-start font-medium px-4 py-2.5">{isAr ? 'الهاتف / واتساب' : 'Phone / WhatsApp'}</th>
                  <th className="text-start font-medium px-4 py-2.5">{isAr ? 'المحصل' : 'Collector'}</th>
                  <th className="text-start font-medium px-4 py-2.5">{isAr ? 'موافقة واتساب' : 'WhatsApp Consent'}</th>
                  <th className="text-end font-medium px-4 py-2.5">{dict.common.outstanding}</th>
                  <th className="text-end font-medium px-4 py-2.5">{isAr ? 'المتأخر' : 'Overdue'}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((c) => (
                  <tr
                    key={c.id}
                    onClick={() => setSelectedId(c.id)}
                    className={`cursor-pointer hover:bg-slate-50 ${
                      selectedId === c.id ? 'bg-teal-50/40' : ''
                    }`}
                  >
                    <td className="px-4 py-3">
                      <p className="font-medium text-slate-900">
                        {isAr && c.name_ar ? c.name_ar : c.name}
                      </p>
                      <p className="text-[11px] text-slate-500">
                        {c.contact_person || '-'} · Net {c.payment_terms_days}d · {c.preferred_lang.toUpperCase()}
                      </p>
                    </td>
                    <td className="px-4 py-3 font-mono-tabular text-slate-700">{c.phone}</td>
                    <td className="px-4 py-3 text-slate-600">{c.collector_name || '-'}</td>
                    <td className="px-4 py-3">
                      <StatusText status={c.whatsapp_consent_status} lang={lang} />
                    </td>
                    <td className="px-4 py-3 text-end font-mono-tabular font-medium text-slate-900">
                      {formatOMR(c.outstanding_baisa || 0, lang)}
                    </td>
                    <td className="px-4 py-3 text-end font-mono-tabular font-medium text-red-700">
                      {formatOMR(c.overdue_baisa || 0, lang)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Customer Detail Drawer */}
      {detail && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40">
          <div className="w-full max-w-2xl bg-white h-full overflow-y-auto shadow-xl border-s border-slate-200 p-6 space-y-6">
            <div className="flex items-start justify-between gap-4 pb-4 border-b border-slate-200">
              <div>
                <h2 className="text-lg font-semibold text-slate-900">
                  {isAr && detail.customer.name_ar ? detail.customer.name_ar : detail.customer.name}
                </h2>
                <p className="text-xs text-slate-500 mt-0.5 font-mono-tabular">
                  {detail.customer.phone} · {detail.customer.email || '-'} · Net {detail.customer.payment_terms_days}d
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedId(null)}
                className="p-1.5 text-slate-400 hover:text-slate-700"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Action strip */}
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() =>
                  downloadCustomerStatementPdf({
                    business: session.business,
                    customer: detail.customer,
                    invoices: detail.invoices,
                    payments: detail.payments,
                  })
                }
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-white bg-teal-600 hover:bg-teal-700 rounded-md"
              >
                <Download className="w-3.5 h-3.5" />
                <span>{isAr ? 'كشف حساب PDF' : 'Download Statement PDF'}</span>
              </button>

              {canWrite && (
                <button
                  type="button"
                  onClick={() => handleGeneratePortalLink(detail.customer.id)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 border border-slate-200 hover:bg-slate-50 rounded-md"
                >
                  <Link2 className="w-3.5 h-3.5" />
                  <span>{isAr ? 'رابط بوابة العميل' : 'Customer Portal Link'}</span>
                </button>
              )}

              {canWrite && (
                <label className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 border border-slate-200 hover:bg-slate-50 rounded-md cursor-pointer">
                  <FileUp className="w-3.5 h-3.5" />
                  <span>{isAr ? 'إرفاق مستند' : 'Attach File'}</span>
                  <input
                    type="file"
                    className="hidden"
                    onChange={(e) => handleUploadAttachment(e, detail.customer.id)}
                  />
                </label>
              )}
            </div>

            {portalLink && (
              <div className="p-3 bg-teal-50 border border-teal-200 rounded-md flex items-center justify-between gap-2 text-xs">
                <div className="min-w-0">
                  <p className="font-medium text-teal-900">
                    {isAr ? 'رابط بوابة العميل النشط (صالح 30 يوماً):' : 'Active Expiring Portal Link:'}
                  </p>
                  <p className="font-mono-tabular text-[11px] text-teal-800 truncate">
                    {window.location.origin}/portal/{portalLink}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => onOpenPortalPreview(portalLink)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 bg-white border border-teal-300 text-teal-800 font-medium rounded hover:bg-teal-100 shrink-0"
                >
                  <ExternalLink className="w-3.5 h-3.5" />
                  <span>{isAr ? 'فتح المعاينة' : 'Open Preview'}</span>
                </button>
              </div>
            )}

            {/* WhatsApp Consent Governance */}
            <div className="p-4 border border-slate-200 rounded-lg space-y-2">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4 text-teal-700" />
                  <h3 className="text-xs font-semibold text-slate-900">
                    {isAr ? 'حوكمة موافقة واتساب' : 'WhatsApp Consent Governance'}
                  </h3>
                </div>
                <StatusText status={detail.customer.whatsapp_consent_status} lang={lang} />
              </div>
              <p className="text-[11px] text-slate-500">
                Source: {detail.customer.whatsapp_consent_source || '-'} · Updated:{' '}
                {detail.customer.whatsapp_consent_at?.slice(0, 10) || '-'}
              </p>
              {canWrite && (
                <div className="flex items-center gap-2 pt-1">
                  {detail.customer.whatsapp_consent_status !== 'granted' ? (
                    <button
                      type="button"
                      onClick={() => handleConsentUpdate(detail.customer.id, 'granted')}
                      className="px-2.5 py-1 text-xs font-medium text-emerald-700 border border-emerald-300 rounded hover:bg-emerald-50"
                    >
                      {isAr ? 'تسجيل الموافقة' : 'Grant Consent'}
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => handleConsentUpdate(detail.customer.id, 'withdrawn')}
                      className="px-2.5 py-1 text-xs font-medium text-red-700 border border-red-300 rounded hover:bg-red-50"
                    >
                      {isAr ? 'سحب الموافقة (إلغاء الاشتراك)' : 'Withdraw Consent (Opt-Out)'}
                    </button>
                  )}
                </div>
              )}
            </div>

            {/* Invoices */}
            <div>
              <h3 className="text-xs font-semibold text-slate-900 mb-2">
                {isAr ? 'الفواتير' : 'Invoices'} ({detail.invoices.length})
              </h3>
              <div className="border border-slate-200 rounded-lg overflow-hidden">
                <table className="w-full text-xs">
                  <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                    <tr>
                      <th className="text-start px-3 py-2">#</th>
                      <th className="text-start px-3 py-2">{dict.common.dueDate}</th>
                      <th className="text-end px-3 py-2">{dict.common.outstanding}</th>
                      <th className="text-start px-3 py-2">{dict.common.status}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {detail.invoices.map((inv: any) => (
                      <tr key={inv.id}>
                        <td className="px-3 py-2 font-mono-tabular font-medium">{inv.invoice_number}</td>
                        <td className="px-3 py-2 font-mono-tabular">{inv.due_date}</td>
                        <td className="px-3 py-2 text-end font-mono-tabular">
                          {formatOMR(inv.outstanding_baisa, lang)}
                        </td>
                        <td className="px-3 py-2">
                          <StatusText status={inv.derived_status} lang={lang} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Shared Timeline */}
            <div>
              <h3 className="text-xs font-semibold text-slate-900 mb-2">
                {isAr ? 'سجل المتابعة والتواصل المشترك' : 'Shared Collection Timeline'}
              </h3>
              <div className="space-y-2">
                {detail.follow_ups.map((f: any) => (
                  <div key={f.id} className="p-3 border border-slate-200 rounded-md text-xs">
                    <div className="flex items-center justify-between text-[11px] text-slate-500">
                      <span className="font-medium text-slate-700 capitalize">
                        {f.channel} · {f.outcome.replace(/_/g, ' ')}
                      </span>
                      <span className="font-mono-tabular">{f.created_at.slice(0, 10)}</span>
                    </div>
                    <p className="mt-1 text-slate-800">{f.summary}</p>
                    {f.next_action && (
                      <p className="mt-1 text-[11px] text-teal-700">
                        Next: {f.next_action} ({f.next_follow_up_date || '-'})
                      </p>
                    )}
                  </div>
                ))}
              </div>
            </div>

            {/* Attachments */}
            {detail.attachments.length > 0 && (
              <div>
                <h3 className="text-xs font-semibold text-slate-900 mb-2">
                  {isAr ? 'المرفقات' : 'Attachments'}
                </h3>
                <div className="space-y-1.5">
                  {detail.attachments.map((att: any) => (
                    <a
                      key={att.id}
                      href={`/api/attachments/${att.id}/download?token=${localStorage.getItem('wasool_oman_token')}`}
                      className="flex items-center justify-between p-2 border border-slate-200 rounded text-xs hover:bg-slate-50"
                    >
                      <span>{att.file_name}</span>
                      <span className="text-[11px] text-teal-700">Download</span>
                    </a>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Add Customer Modal */}
      {showAdd && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form
            onSubmit={handleCreateCustomer}
            className="bg-white border border-slate-200 rounded-lg max-w-lg w-full p-6 space-y-4 max-h-[90vh] overflow-y-auto"
          >
            <div className="flex items-center justify-between pb-3 border-b border-slate-200">
              <h2 className="text-base font-semibold text-slate-900">
                {isAr ? 'إضافة عميل جديد' : 'New Customer Account'}
              </h2>
              <button type="button" onClick={() => setShowAdd(false)} className="text-slate-400">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Business Name (EN)*</label>
                <input
                  required
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Business Name (AR)</label>
                <input
                  value={form.name_ar}
                  onChange={(e) => setForm({ ...form, name_ar: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Contact Person</label>
                <input
                  value={form.contact_person}
                  onChange={(e) => setForm({ ...form, contact_person: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Phone (+968)*</label>
                <input
                  required
                  value={form.phone}
                  onChange={(e) => setForm({ ...form, phone: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">WhatsApp Number</label>
                <input
                  value={form.whatsapp_number}
                  onChange={(e) => setForm({ ...form, whatsapp_number: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Email</label>
                <input
                  type="email"
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Preferred Language</label>
                <select
                  value={form.preferred_lang}
                  onChange={(e) => setForm({ ...form, preferred_lang: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                >
                  <option value="en">English</option>
                  <option value="ar">Arabic (عربي)</option>
                </select>
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Payment Terms (Days)</label>
                <input
                  type="number"
                  value={form.payment_terms_days}
                  onChange={(e) => setForm({ ...form, payment_terms_days: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Credit Limit (OMR, optional)</label>
                <input
                  type="number"
                  step="0.001"
                  value={form.credit_limit_omr}
                  onChange={(e) => setForm({ ...form, credit_limit_omr: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Assigned Collector</label>
                <select
                  value={form.assigned_collector_id}
                  onChange={(e) => setForm({ ...form, assigned_collector_id: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                >
                  <option value="">Unassigned</option>
                  {members.map((m) => (
                    <option key={m.user_id} value={m.user_id}>
                      {m.name} ({m.role})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">WhatsApp Consent</label>
                <select
                  value={form.whatsapp_consent_status}
                  onChange={(e) => setForm({ ...form, whatsapp_consent_status: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                >
                  <option value="granted">Granted</option>
                  <option value="pending">Pending</option>
                  <option value="withdrawn">Withdrawn / Opted Out</option>
                </select>
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Consent Source</label>
                <input
                  value={form.whatsapp_consent_source}
                  onChange={(e) => setForm({ ...form, whatsapp_consent_source: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
              <button
                type="button"
                onClick={() => setShowAdd(false)}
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
