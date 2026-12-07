import React, { useEffect, useState } from 'react';
import { Check, CreditCard, Download, Plus, ShieldCheck } from 'lucide-react';
import { apiFetch } from '../api';
import { formatOMR, t } from '../i18n';
import { AuthSession, Lang } from '../types';
import { ErrorBanner } from './StatusText';

interface Props {
  session: AuthSession;
  lang: Lang;
  onSessionUpdated: () => void;
}

export function SettingsView({ session, lang, onSessionUpdated }: Props) {
  const dict = t(lang);
  const isAr = lang === 'ar';
  const isAdmin = ['owner', 'admin'].includes(session.user.role);
  const isOwner = session.user.role === 'owner';

  const [tab, setTab] = useState<'profile' | 'localisation' | 'team' | 'subscription' | 'security'>('profile');
  const [settings, setSettings] = useState<any>(null);
  const [bizForm, setBizForm] = useState<any>(null);
  const [inviteForm, setInviteForm] = useState({ email: '', name: '', role: 'collector', branch_id: '' });
  const [issuedInviteToken, setIssuedInviteToken] = useState('');
  const [branchForm, setBranchForm] = useState({ name: '', name_ar: '', city: '' });
  const [billingCycle, setBillingCycle] = useState<'monthly' | 'annual'>('monthly');
  const [savedMsg, setSavedMsg] = useState('');
  const [error, setError] = useState('');

  async function loadSettings() {
    try {
      const s = await apiFetch('/settings');
      setSettings(s);
      setBizForm(s.business);
      setBillingCycle(s.subscription.billing_cycle || 'monthly');
    } catch (err: any) {
      setError(err.message);
    }
  }

  useEffect(() => {
    loadSettings();
  }, []);

  async function handleSaveBusiness(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    setSavedMsg('');
    try {
      await apiFetch('/settings/business', {
        method: 'PUT',
        body: JSON.stringify(bizForm),
      });
      setSavedMsg('Business settings saved.');
      await loadSettings();
      onSessionUpdated();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleAddBranch(e: React.FormEvent) {
    e.preventDefault();
    try {
      await apiFetch('/settings/branches', {
        method: 'POST',
        body: JSON.stringify(branchForm),
      });
      setBranchForm({ name: '', name_ar: '', city: '' });
      await loadSettings();
      onSessionUpdated();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleInvite(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    try {
      const res = await apiFetch<{ token: string }>('/settings/invitations', {
        method: 'POST',
        body: JSON.stringify(inviteForm),
      });
      setIssuedInviteToken(res.token);
      setInviteForm({ email: '', name: '', role: 'collector', branch_id: '' });
      await loadSettings();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleUpdateRole(memberId: string, role: string) {
    try {
      await apiFetch(`/settings/members/${memberId}`, {
        method: 'PATCH',
        body: JSON.stringify({ role }),
      });
      await loadSettings();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleSubscriptionAction(planId: string, action = 'change_plan') {
    setError('');
    try {
      await apiFetch('/settings/subscription', {
        method: 'POST',
        body: JSON.stringify({ plan_id: planId, billing_cycle: billingCycle, action }),
      });
      await loadSettings();
      onSessionUpdated();
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleExportTenantJson() {
    const data = await apiFetch('/settings/export-tenant');
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `tenant_export_${session.business.id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  if (!settings || !bizForm) {
    return <div className="h-48 bg-white border border-slate-200 rounded-lg animate-pulse" />;
  }

  const sub = settings.subscription;
  const usageMeters = [
    { label: 'Team Members', used: sub.usage.users, limit: sub.plan.max_users },
    { label: 'Active Customers', used: sub.usage.customers, limit: sub.plan.max_customers },
    { label: 'Invoices This Month', used: sub.usage.invoices_month, limit: sub.plan.max_invoices_month },
    { label: 'AI Requests This Month', used: sub.usage.ai_calls_month, limit: sub.plan.max_ai_calls_month },
    { label: 'WhatsApp Messages This Month', used: sub.usage.whatsapp_month, limit: sub.plan.max_whatsapp_month },
  ];

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">{dict.nav.settings}</h1>
        <p className="text-xs text-slate-500 mt-0.5">
          {isAr
            ? 'إعدادات العلامة التجارية، التوقيت العُماني، الفريق، الاشتراك، وسجل التدقيق'
            : 'Branding, Oman calendar, RBAC team management, subscription usage & pre-launch governance'}
        </p>
      </div>

      {error && <ErrorBanner message={error} onDismiss={() => setError('')} />}
      {savedMsg && (
        <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-md text-xs text-emerald-800 flex items-center gap-2">
          <Check className="w-4 h-4" />
          <span>{savedMsg}</span>
        </div>
      )}

      <div className="flex items-center gap-1 p-1 bg-slate-100 rounded-lg w-fit overflow-x-auto">
        {(
          [
            ['profile', isAr ? 'هوية الشركة والبنك' : 'Business & Branding'],
            ['localisation', isAr ? 'التقويم وساعات الهدوء' : 'Oman Localisation'],
            ['team', isAr ? 'الفريق والفروع' : 'Team & Branches'],
            ['subscription', isAr ? 'الاشتراك والاستخدام' : 'Subscription & Usage'],
            ['security', isAr ? 'الأمان والتدقيق' : 'Security, Audit & Launch'],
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

      {tab === 'profile' && (
        <form onSubmit={handleSaveBusiness} className="bg-white border border-slate-200 rounded-lg p-6 max-w-3xl space-y-4 text-xs">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block font-medium text-slate-700 mb-1">Editable App Brand Name (EN)</label>
              <input
                disabled={!isAdmin}
                value={bizForm.app_name}
                onChange={(e) => setBizForm({ ...bizForm, app_name: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-md"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Editable App Brand Name (AR)</label>
              <input
                disabled={!isAdmin}
                value={bizForm.app_name_ar}
                onChange={(e) => setBizForm({ ...bizForm, app_name_ar: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-md"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Legal Business Name (EN)</label>
              <input
                disabled={!isAdmin}
                value={bizForm.legal_name}
                onChange={(e) => setBizForm({ ...bizForm, legal_name: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-md"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Legal Business Name (AR)</label>
              <input
                disabled={!isAdmin}
                value={bizForm.legal_name_ar}
                onChange={(e) => setBizForm({ ...bizForm, legal_name_ar: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-md"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Logo Initials & Accent Color</label>
              <div className="flex gap-2">
                <input
                  disabled={!isAdmin}
                  maxLength={3}
                  value={bizForm.logo_text}
                  onChange={(e) => setBizForm({ ...bizForm, logo_text: e.target.value })}
                  className="w-20 px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
                />
                <input
                  disabled={!isAdmin}
                  type="color"
                  value={bizForm.logo_color}
                  onChange={(e) => setBizForm({ ...bizForm, logo_color: e.target.value })}
                  className="h-9 w-16 border border-slate-300 rounded-md p-1"
                />
              </div>
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Address (Oman)</label>
              <input
                disabled={!isAdmin}
                value={bizForm.address}
                onChange={(e) => setBizForm({ ...bizForm, address: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-md"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Commercial Registration (CR) Number</label>
              <input
                disabled={!isAdmin}
                value={bizForm.cr_number}
                onChange={(e) => setBizForm({ ...bizForm, cr_number: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">VAT Number (Configurable)</label>
              <input
                disabled={!isAdmin}
                value={bizForm.vat_number}
                onChange={(e) => setBizForm({ ...bizForm, vat_number: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Bank Name</label>
              <input
                disabled={!isAdmin}
                value={bizForm.bank_name}
                onChange={(e) => setBizForm({ ...bizForm, bank_name: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-md"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">IBAN</label>
              <input
                disabled={!isAdmin}
                value={bizForm.bank_iban}
                onChange={(e) => setBizForm({ ...bizForm, bank_iban: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
              />
            </div>
          </div>
          {isAdmin && (
            <button type="submit" className="px-4 py-2 bg-teal-600 text-white font-semibold rounded-md hover:bg-teal-700">
              Save Business Profile
            </button>
          )}
        </form>
      )}

      {tab === 'localisation' && (
        <form onSubmit={handleSaveBusiness} className="bg-white border border-slate-200 rounded-lg p-6 max-w-2xl space-y-4 text-xs">
          <p className="text-slate-600">
            Default Currency: <strong>OMR (3 decimal places)</strong> · Timezone: <strong>Asia/Muscat (UTC+4)</strong>. Tax rates and legal terms are never hardcoded.
          </p>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block font-medium text-slate-700 mb-1">Business Hours Start</label>
              <input
                type="time"
                disabled={!isAdmin}
                value={bizForm.business_hours_start}
                onChange={(e) => setBizForm({ ...bizForm, business_hours_start: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Business Hours End</label>
              <input
                type="time"
                disabled={!isAdmin}
                value={bizForm.business_hours_end}
                onChange={(e) => setBizForm({ ...bizForm, business_hours_end: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Quiet Hours Start (No Automated Reminders)</label>
              <input
                type="time"
                disabled={!isAdmin}
                value={bizForm.quiet_hours_start}
                onChange={(e) => setBizForm({ ...bizForm, quiet_hours_start: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
              />
            </div>
            <div>
              <label className="block font-medium text-slate-700 mb-1">Quiet Hours End</label>
              <input
                type="time"
                disabled={!isAdmin}
                value={bizForm.quiet_hours_end}
                onChange={(e) => setBizForm({ ...bizForm, quiet_hours_end: e.target.value })}
                className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
              />
            </div>
          </div>

          <div>
            <label className="block font-medium text-slate-700 mb-1">Weekend Days (Default Oman: Friday & Saturday)</label>
            <div className="flex flex-wrap gap-3">
              {[
                [0, 'Sun'],
                [1, 'Mon'],
                [2, 'Tue'],
                [3, 'Wed'],
                [4, 'Thu'],
                [5, 'Fri'],
                [6, 'Sat'],
              ].map(([dow, label]) => {
                const days: number[] = bizForm.weekend_days || [];
                const checked = days.includes(dow as number);
                return (
                  <label key={dow} className="inline-flex items-center gap-1.5">
                    <input
                      type="checkbox"
                      disabled={!isAdmin}
                      checked={checked}
                      onChange={(e) => {
                        const next = e.target.checked
                          ? [...days, dow as number]
                          : days.filter((d) => d !== dow);
                        setBizForm({ ...bizForm, weekend_days: next });
                      }}
                    />
                    <span>{label}</span>
                  </label>
                );
              })}
            </div>
          </div>

          <div>
            <label className="block font-medium text-slate-700 mb-1">Holiday Exclusions (YYYY-MM-DD, comma separated)</label>
            <input
              disabled={!isAdmin}
              value={(bizForm.holidays || []).join(', ')}
              onChange={(e) =>
                setBizForm({
                  ...bizForm,
                  holidays: e.target.value
                    .split(',')
                    .map((s) => s.trim())
                    .filter(Boolean),
                })
              }
              className="w-full px-3 py-2 border border-slate-300 rounded-md font-mono-tabular"
            />
          </div>

          {isAdmin && (
            <button type="submit" className="px-4 py-2 bg-teal-600 text-white font-semibold rounded-md">
              Save Calendar Settings
            </button>
          )}
        </form>
      )}

      {tab === 'team' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 text-xs">
          <div className="lg:col-span-7 bg-white border border-slate-200 rounded-lg overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 font-semibold text-slate-900">
              Team Members & Server-Enforced Roles
            </div>
            <div className="divide-y divide-slate-100">
              {settings.members.map((m: any) => (
                <div key={m.id} className="p-4 flex items-center justify-between gap-3">
                  <div>
                    <p className="font-semibold text-slate-900">{m.name}</p>
                    <p className="text-[11px] text-slate-500">
                      {m.email} · {m.branch_name || 'All Branches'}
                    </p>
                  </div>
                  <select
                    disabled={!isAdmin || m.role === 'owner'}
                    value={m.role}
                    onChange={(e) => handleUpdateRole(m.id, e.target.value)}
                    className="px-2.5 py-1.5 border border-slate-200 rounded"
                  >
                    <option value="owner">Owner</option>
                    <option value="admin">Administrator</option>
                    <option value="accountant">Accountant</option>
                    <option value="collector">Collector</option>
                    <option value="viewer">Read-only Viewer</option>
                  </select>
                </div>
              ))}
            </div>
          </div>

          <div className="lg:col-span-5 space-y-4">
            {isAdmin && (
              <form onSubmit={handleInvite} className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
                <h3 className="font-semibold text-slate-900">Invite Team Member</h3>
                <input
                  required
                  placeholder="Full Name"
                  value={inviteForm.name}
                  onChange={(e) => setInviteForm({ ...inviteForm, name: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                />
                <input
                  required
                  type="email"
                  placeholder="Work Email"
                  value={inviteForm.email}
                  onChange={(e) => setInviteForm({ ...inviteForm, email: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                />
                <select
                  value={inviteForm.role}
                  onChange={(e) => setInviteForm({ ...inviteForm, role: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md"
                >
                  <option value="admin">Administrator</option>
                  <option value="accountant">Accountant</option>
                  <option value="collector">Collector</option>
                  <option value="viewer">Read-only Viewer</option>
                </select>
                <button type="submit" className="w-full py-2 bg-teal-600 text-white font-semibold rounded-md">
                  Generate Invitation Token
                </button>
                {issuedInviteToken && (
                  <p className="p-2 bg-teal-50 border border-teal-200 rounded font-mono-tabular text-[11px] text-teal-900">
                    Invite Token: {issuedInviteToken}
                  </p>
                )}
              </form>
            )}

            <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
              <h3 className="font-semibold text-slate-900">Branches ({settings.branches.length})</h3>
              <ul className="space-y-1 text-slate-700">
                {settings.branches.map((b: any) => (
                  <li key={b.id}>
                    {b.name} ({b.city})
                  </li>
                ))}
              </ul>
              {isAdmin && (
                <form onSubmit={handleAddBranch} className="flex gap-2 pt-2">
                  <input
                    required
                    placeholder="Branch Name"
                    value={branchForm.name}
                    onChange={(e) => setBranchForm({ ...branchForm, name: e.target.value })}
                    className="flex-1 px-2.5 py-1.5 border border-slate-300 rounded"
                  />
                  <input
                    placeholder="City"
                    value={branchForm.city}
                    onChange={(e) => setBranchForm({ ...branchForm, city: e.target.value })}
                    className="w-24 px-2.5 py-1.5 border border-slate-300 rounded"
                  />
                  <button type="submit" className="px-3 py-1.5 bg-[#0F2744] text-white rounded">
                    <Plus className="w-4 h-4" />
                  </button>
                </form>
              )}
            </div>
          </div>
        </div>
      )}

      {tab === 'subscription' && (
        <div className="space-y-6 text-xs">
          <div className="p-4 bg-amber-50 border border-amber-200 rounded-lg flex items-center justify-between gap-3 text-amber-900">
            <div className="flex items-center gap-2">
              <CreditCard className="w-4 h-4 shrink-0" />
              <span>
                <strong>Demo Billing Mode:</strong> {sub.payment_adapter.note} Messaging charges are tracked separately from SaaS plans.
              </span>
            </div>
            <span className="font-mono-tabular uppercase font-semibold">{sub.status}</span>
          </div>

          {/* Usage Meters */}
          <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
            <h3 className="text-sm font-semibold text-slate-900">Server-Enforced Plan Usage Meters ({sub.plan.name})</h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
              {usageMeters.map((m) => {
                const pct = Math.min(100, Math.round((m.used / m.limit) * 100));
                return (
                  <div key={m.label} className="space-y-1">
                    <div className="flex justify-between">
                      <span className="text-slate-600">{m.label}</span>
                      <span className="font-mono-tabular font-semibold">
                        {m.used}/{m.limit}
                      </span>
                    </div>
                    <div className="h-2 bg-slate-100 rounded overflow-hidden">
                      <div
                        className={`h-full ${pct >= 90 ? 'bg-red-600' : pct >= 70 ? 'bg-amber-500' : 'bg-teal-600'}`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Plan Cards */}
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900">Plans (Monthly / Annual)</h3>
            <div className="flex gap-1 p-1 bg-slate-100 rounded-md">
              {(['monthly', 'annual'] as const).map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setBillingCycle(c)}
                  className={`px-3 py-1 rounded capitalize ${billingCycle === c ? 'bg-white font-semibold' : 'text-slate-600'}`}
                >
                  {c}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {sub.plans.map((p: any) => {
              const isCurrent = sub.plan_id === p.id && sub.billing_cycle === billingCycle;
              const price = billingCycle === 'annual' ? p.annual_baisa : p.monthly_baisa;
              return (
                <div
                  key={p.id}
                  className={`bg-white border rounded-lg p-5 flex flex-col justify-between space-y-4 ${
                    sub.plan_id === p.id ? 'border-teal-600' : 'border-slate-200'
                  }`}
                >
                  <div>
                    <h4 className="text-sm font-semibold text-slate-900">{p.name}</h4>
                    <p className="mt-1 text-xl font-semibold font-mono-tabular text-teal-800">
                      {formatOMR(price, lang)} <span className="text-xs font-normal text-slate-500">/{billingCycle}</span>
                    </p>
                    <ul className="mt-3 space-y-1.5 text-slate-600 font-mono-tabular">
                      <li>Users: {p.max_users}</li>
                      <li>Active Customers: {p.max_customers}</li>
                      <li>Invoices/mo: {p.max_invoices_month}</li>
                      <li>AI calls/mo: {p.max_ai_calls_month}</li>
                      <li>WhatsApp msgs/mo: {p.max_whatsapp_month}</li>
                    </ul>
                  </div>
                  {isOwner && (
                    <button
                      type="button"
                      disabled={isCurrent}
                      onClick={() => handleSubscriptionAction(p.id)}
                      className={`w-full py-2 rounded-md font-semibold ${
                        isCurrent
                          ? 'bg-slate-100 text-slate-500'
                          : 'bg-[#0F2744] text-white hover:bg-slate-800'
                      }`}
                    >
                      {isCurrent ? 'Current Plan' : `Switch to ${p.name}`}
                    </button>
                  )}
                </div>
              );
            })}
          </div>

          {/* Billing History */}
          <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 font-semibold text-slate-900">
              Subscription Billing History (Demo)
            </div>
            <table className="w-full text-xs">
              <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="text-start px-4 py-2">Ref</th>
                  <th className="text-start px-4 py-2">Description</th>
                  <th className="text-start px-4 py-2">Issued</th>
                  <th className="text-end px-4 py-2">Amount</th>
                  <th className="text-start px-4 py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {settings.billing_invoices.map((bi: any) => (
                  <tr key={bi.id}>
                    <td className="px-4 py-2 font-mono-tabular">{bi.invoice_ref}</td>
                    <td className="px-4 py-2">{bi.description}</td>
                    <td className="px-4 py-2 font-mono-tabular">{bi.issued_at}</td>
                    <td className="px-4 py-2 text-end font-mono-tabular">{formatOMR(bi.amount_baisa, lang)}</td>
                    <td className="px-4 py-2">{bi.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'security' && (
        <div className="space-y-6 text-xs">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-3">
              <div className="flex items-center gap-2 font-semibold text-slate-900 text-sm">
                <ShieldCheck className="w-4 h-4 text-teal-700" />
                <span>Oman Pre-Launch Legal & Commercial Review Checklist</span>
              </div>
              <ul className="space-y-2 text-slate-700 list-disc ps-5">
                <li>
                  <strong>Oman Personal Data Protection Law (PDPL):</strong> Verify customer consent notices, retention periods ({bizForm.retention_days} days), and data processing disclosures before launch.
                </li>
                <li>
                  <strong>Cross-Border Processing Disclosure:</strong> AI drafting uses Gemini API and WhatsApp uses Meta Cloud API outside Oman; obtain qualified legal sign-off.
                </li>
                <li>
                  <strong>Oman Tax / VAT Rules:</strong> Verify invoice numbering, tax invoice layout, and Oman Tax Authority VAT rules with a local accountant.
                </li>
                <li>
                  <strong>Payment Provider & Settlement:</strong> Connect live OMR gateway (e.g., Thawani, OmanNet, or bank API) and verify webhook signatures.
                </li>
                <li>
                  <strong>WhatsApp Template Approval:</strong> Submit Arabic/English utility templates for Meta WABA approval prior to live automated messaging.
                </li>
              </ul>
              {isAdmin && (
                <button
                  type="button"
                  onClick={handleExportTenantJson}
                  className="inline-flex items-center gap-1.5 px-3 py-2 bg-[#0F2744] text-white font-semibold rounded-md"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>Export Full Tenant Data (JSON)</span>
                </button>
              )}
            </div>

            <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
              <div className="px-4 py-3 border-b border-slate-200 font-semibold text-slate-900 text-sm">
                Tenant Audit Trail (Latest 60 Events)
              </div>
              <div className="max-h-80 overflow-y-auto divide-y divide-slate-100">
                {settings.audit_logs.map((log: any) => (
                  <div key={log.id} className="px-4 py-2.5 flex items-center justify-between gap-2">
                    <div>
                      <p className="font-medium text-slate-900">
                        {log.action.replace(/_/g, ' ')} · <span className="text-slate-500">{log.entity_type}</span>
                      </p>
                      <p className="text-[11px] text-slate-500">By {log.actor_name}</p>
                    </div>
                    <span className="font-mono-tabular text-[11px] text-slate-400">
                      {log.created_at.slice(0, 16).replace('T', ' ')}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
