import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  ArrowUpRight,
  CalendarClock,
  CheckCircle2,
  Filter,
  HelpCircle,
} from 'lucide-react';
import { apiFetch } from '../api';
import { formatOMR, t } from '../i18n';
import { AuthSession, Branch, Customer, Lang, NavSection } from '../types';
import { ErrorBanner, StatusText } from './StatusText';

interface Props {
  session: AuthSession;
  lang: Lang;
  onDrillDown: (
    tab: NavSection,
    opts?: { statusFilter?: string; ageingFilter?: string; customerId?: string }
  ) => void;
}

export function DashboardView({ session, lang, onDrillDown }: Props) {
  const dict = t(lang);
  const isAr = lang === 'ar';
  const [data, setData] = useState<any>(null);
  const [branches] = useState<Branch[]>(session.branches || []);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [members, setMembers] = useState<any[]>([]);
  const [branchId, setBranchId] = useState('');
  const [collectorId, setCollectorId] = useState('');
  const [customerId, setCustomerId] = useState('');
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');
  const [showDefs, setShowDefs] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  async function loadDashboard() {
    setLoading(true);
    setError('');
    try {
      const qs = new URLSearchParams();
      if (branchId) qs.set('branchId', branchId);
      if (collectorId) qs.set('collectorId', collectorId);
      if (customerId) qs.set('customerId', customerId);
      if (fromDate) qs.set('fromDate', fromDate);
      if (toDate) qs.set('toDate', toDate);
      const [dash, custList, settings] = await Promise.all([
        apiFetch(`/dashboard?${qs.toString()}`),
        apiFetch<Customer[]>('/customers'),
        apiFetch('/settings'),
      ]);
      setData(dash);
      setCustomers(custList);
      setMembers(settings.members || []);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadDashboard();
  }, [branchId, collectorId, customerId, fromDate, toDate]);

  if (error) {
    return <ErrorBanner message={error} onDismiss={() => setError('')} />;
  }

  if (loading && !data) {
    return (
      <div className="space-y-4">
        <div className="h-24 bg-white border border-slate-200 rounded-lg animate-pulse" />
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-28 bg-white border border-slate-200 rounded-lg animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  const m = data.metrics;
  const ageing = data.ageing;
  const ageingTotal =
    ageing.current + ageing['1_30'] + ageing['31_60'] + ageing['61_90'] + ageing['90_plus'];

  const ageingBuckets = [
    { key: 'current', label: dict.dashboard.current, baisa: ageing.current, bar: 'bg-teal-600' },
    { key: '1_30', label: dict.dashboard.b1_30, baisa: ageing['1_30'], bar: 'bg-amber-500' },
    { key: '31_60', label: dict.dashboard.b31_60, baisa: ageing['31_60'], bar: 'bg-orange-600' },
    { key: '61_90', label: dict.dashboard.b61_90, baisa: ageing['61_90'], bar: 'bg-red-600' },
    { key: '90_plus', label: dict.dashboard.b90_plus, baisa: ageing['90_plus'], bar: 'bg-rose-800' },
  ];

  const maxWeekly = Math.max(
    1,
    ...(data.weekly_trend || []).map((w: any) => w.collected_baisa)
  );

  return (
    <div className="space-y-6">
      {/* Header + Filters */}
      <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">{dict.dashboard.title}</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            {dict.dashboard.subtitle} · {data.today}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex items-center gap-1.5 text-xs text-slate-500 me-1">
            <Filter className="w-3.5 h-3.5" />
          </div>
          <select
            value={branchId}
            onChange={(e) => setBranchId(e.target.value)}
            className="px-2.5 py-1.5 text-xs bg-white border border-slate-200 rounded-md"
          >
            <option value="">{dict.common.allBranches}</option>
            {branches.map((b) => (
              <option key={b.id} value={b.id}>
                {isAr && b.name_ar ? b.name_ar : b.name}
              </option>
            ))}
          </select>
          <select
            value={collectorId}
            onChange={(e) => setCollectorId(e.target.value)}
            className="px-2.5 py-1.5 text-xs bg-white border border-slate-200 rounded-md"
          >
            <option value="">{dict.common.allCollectors}</option>
            {members
              .filter((mb) => ['collector', 'admin', 'owner'].includes(mb.role))
              .map((mb) => (
                <option key={mb.user_id} value={mb.user_id}>
                  {mb.name}
                </option>
              ))}
          </select>
          <select
            value={customerId}
            onChange={(e) => setCustomerId(e.target.value)}
            className="px-2.5 py-1.5 text-xs bg-white border border-slate-200 rounded-md max-w-[180px]"
          >
            <option value="">{dict.common.allCustomers}</option>
            {customers.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <input
            type="date"
            value={fromDate}
            onChange={(e) => setFromDate(e.target.value)}
            title="From Issue Date"
            className="px-2 py-1.5 text-xs bg-white border border-slate-200 rounded-md font-mono-tabular"
          />
          <input
            type="date"
            value={toDate}
            onChange={(e) => setToDate(e.target.value)}
            title="To Issue Date"
            className="px-2 py-1.5 text-xs bg-white border border-slate-200 rounded-md font-mono-tabular"
          />
          {(branchId || collectorId || customerId || fromDate || toDate) && (
            <button
              type="button"
              onClick={() => {
                setBranchId('');
                setCollectorId('');
                setCustomerId('');
                setFromDate('');
                setToDate('');
              }}
              className="px-2.5 py-1.5 text-xs font-medium text-teal-700 hover:bg-teal-50 rounded-md"
            >
              {dict.common.resetFilters}
            </button>
          )}
        </div>
      </div>

      {/* Primary KPI Grid (Clickable) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <button
          type="button"
          onClick={() => onDrillDown('invoices')}
          className="text-start bg-white border border-slate-200 hover:border-teal-600 rounded-lg p-5 transition-colors group"
        >
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>{dict.dashboard.totalOutstanding}</span>
            <ArrowUpRight className="w-4 h-4 text-slate-400 group-hover:text-teal-600" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-slate-900 font-mono-tabular">
            {formatOMR(m.total_outstanding_baisa, lang)}
          </p>
          <p className="mt-1.5 text-xs text-slate-500">
            {m.disputed_count} {isAr ? 'فواتير متنازع عليها' : 'disputed'} ·{' '}
            {m.pending_verifications_count} {isAr ? 'دفعات قيد التحقق' : 'pending verification'}
          </p>
        </button>

        <button
          type="button"
          onClick={() => onDrillDown('invoices', { statusFilter: 'overdue' })}
          className="text-start bg-white border border-slate-200 hover:border-red-500 rounded-lg p-5 transition-colors group"
        >
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>{dict.dashboard.overdueAmount}</span>
            <ArrowUpRight className="w-4 h-4 text-slate-400 group-hover:text-red-600" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-red-700 font-mono-tabular">
            {formatOMR(m.overdue_baisa, lang)}
          </p>
          <p className="mt-1.5 text-xs text-slate-500 font-mono-tabular">
            {m.total_outstanding_baisa > 0
              ? `${Math.round((m.overdue_baisa / m.total_outstanding_baisa) * 100)}%`
              : '0%'}{' '}
            {isAr ? 'من إجمالي المستحقات' : 'of open receivables'}
          </p>
        </button>

        <button
          type="button"
          onClick={() => onDrillDown('payments')}
          className="text-start bg-white border border-slate-200 hover:border-emerald-600 rounded-lg p-5 transition-colors group"
        >
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>{dict.dashboard.collectedMonth}</span>
            <ArrowUpRight className="w-4 h-4 text-slate-400 group-hover:text-emerald-600" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-emerald-700 font-mono-tabular">
            {formatOMR(m.collected_month_baisa, lang)}
          </p>
          <p className="mt-1.5 text-xs text-slate-500">
            {isAr ? 'مدفوعات مؤكدة فقط' : 'Confirmed receipts only'}
          </p>
        </button>

        <button
          type="button"
          onClick={() => onDrillDown('invoices', { ageingFilter: 'current' })}
          className="text-start bg-white border border-slate-200 hover:border-teal-600 rounded-lg p-5 transition-colors group"
        >
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>{dict.dashboard.dueSoon}</span>
            <ArrowUpRight className="w-4 h-4 text-slate-400 group-hover:text-teal-600" />
          </div>
          <p className="mt-2 text-2xl font-semibold text-slate-900 font-mono-tabular">
            {formatOMR(m.due_today_baisa + m.due_next_7_days_baisa, lang)}
          </p>
          <p className="mt-1.5 text-xs text-slate-500 font-mono-tabular">
            {isAr ? 'اليوم:' : 'Today:'} {formatOMR(m.due_today_baisa, lang)}
          </p>
        </button>
      </div>

      {/* Overdue Ageing + Collection Trend */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 bg-white border border-slate-200 rounded-lg p-5">
          <div className="flex items-center justify-between gap-2 mb-4">
            <h2 className="text-sm font-semibold text-slate-900">{dict.dashboard.ageingTitle}</h2>
            <button
              type="button"
              onClick={() => setShowDefs((v) => !v)}
              className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-800"
            >
              <HelpCircle className="w-3.5 h-3.5" />
              <span>{isAr ? 'تعريف المقاييس' : 'Metric Formulas'}</span>
            </button>
          </div>

          <div className="space-y-3">
            {ageingBuckets.map((b) => {
              const pct = ageingTotal > 0 ? Math.round((b.baisa / ageingTotal) * 100) : 0;
              return (
                <button
                  key={b.key}
                  type="button"
                  onClick={() => onDrillDown('invoices', { ageingFilter: b.key })}
                  className="w-full text-start group"
                >
                  <div className="flex items-center justify-between text-xs mb-1">
                    <span className="font-medium text-slate-700 group-hover:text-teal-700">
                      {b.label}
                    </span>
                    <span className="font-mono-tabular text-slate-900">
                      {formatOMR(b.baisa, lang)} <span className="text-slate-400">({pct}%)</span>
                    </span>
                  </div>
                  <div className="w-full h-2.5 bg-slate-100 rounded overflow-hidden">
                    <div className={`h-full ${b.bar}`} style={{ width: `${Math.max(pct, b.baisa > 0 ? 3 : 0)}%` }} />
                  </div>
                </button>
              );
            })}
          </div>

          {showDefs && (
            <div className="mt-4 pt-4 border-t border-slate-200 grid grid-cols-1 sm:grid-cols-2 gap-3 text-[11px] text-slate-600">
              <div>
                <span className="font-semibold text-slate-800">{dict.dashboard.totalOutstanding}: </span>
                {data.metric_definitions.total_outstanding}
              </div>
              <div>
                <span className="font-semibold text-slate-800">{dict.dashboard.collectedMonth}: </span>
                {data.metric_definitions.collected_month}
              </div>
            </div>
          )}
        </div>

        {/* Weekly Trend */}
        <div className="lg:col-span-5 bg-white border border-slate-200 rounded-lg p-5 flex flex-col justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900 mb-4">{dict.dashboard.weeklyTrend}</h2>
            <div className="grid grid-cols-4 gap-3 items-end h-40 pt-4">
              {(data.weekly_trend || []).map((w: any) => {
                const h = Math.max(8, Math.round((w.collected_baisa / maxWeekly) * 100));
                return (
                  <div key={w.label} className="flex flex-col items-center justify-end h-full gap-1.5">
                    <span className="text-[10px] font-mono-tabular text-slate-600">
                      {(w.collected_baisa / 1000).toFixed(0)}
                    </span>
                    <div className="w-full max-w-[44px] bg-slate-100 rounded-t h-24 flex items-end overflow-hidden">
                      <div
                        className="w-full bg-teal-600 rounded-t"
                        style={{ height: `${w.collected_baisa > 0 ? h : 4}%` }}
                      />
                    </div>
                    <span className="text-[10px] font-mono-tabular text-slate-500 text-center">
                      {w.label}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
          <div className="mt-4 pt-3 border-t border-slate-200 flex items-center justify-between text-xs text-slate-500">
            <span>{isAr ? 'الفواتير المتنازع عليها:' : 'Disputed Exposure:'}</span>
            <button
              type="button"
              onClick={() => onDrillDown('disputes')}
              className="font-mono-tabular font-semibold text-red-700 hover:underline"
            >
              {formatOMR(m.disputed_baisa, lang)} ({m.disputed_count})
            </button>
          </div>
        </div>
      </div>

      {/* Operational Lists: Attention Customers, Promises, Follow-ups */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Customers Requiring Attention */}
        <div className="bg-white border border-slate-200 rounded-lg p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-slate-900">{dict.dashboard.attentionTitle}</h2>
            <button
              type="button"
              onClick={() => onDrillDown('customers')}
              className="text-xs text-teal-700 hover:underline"
            >
              {isAr ? 'الكل' : 'View all'}
            </button>
          </div>
          <div className="divide-y divide-slate-100">
            {(data.attention_customers || []).map((c: any) => (
              <button
                key={c.customer_id}
                type="button"
                onClick={() => onDrillDown('customers', { customerId: c.customer_id })}
                className="w-full py-2.5 text-start flex items-center justify-between gap-2 hover:bg-slate-50 -mx-2 px-2 rounded"
              >
                <div className="min-w-0">
                  <p className="text-xs font-medium text-slate-900 truncate">
                    {isAr && c.customer_name_ar ? c.customer_name_ar : c.customer_name}
                  </p>
                  <p className="text-[11px] text-slate-500 truncate">
                    {c.max_days_overdue}d {isAr ? 'تأخير' : 'overdue'} · {c.reasons.join(', ')}
                  </p>
                </div>
                <span className="text-xs font-semibold font-mono-tabular text-red-700 shrink-0">
                  {formatOMR(c.outstanding_baisa, lang)}
                </span>
              </button>
            ))}
          </div>
        </div>

        {/* Promises Due Today & Broken */}
        <div className="bg-white border border-slate-200 rounded-lg p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-slate-900">{dict.dashboard.promisesTitle}</h2>
            <button
              type="button"
              onClick={() => onDrillDown('followups')}
              className="text-xs text-teal-700 hover:underline"
            >
              {isAr ? 'المتابعات' : 'Open queue'}
            </button>
          </div>
          <div className="space-y-2.5">
            {(data.broken_promises || []).map((p: any) => (
              <div key={p.id} className="p-2.5 bg-red-50 border border-red-200 rounded-md">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-slate-900">{p.customer_name}</span>
                  <StatusText status="broken" lang={lang} />
                </div>
                <p className="mt-1 text-[11px] text-slate-600 font-mono-tabular">
                  {p.invoice_number || '-'} · {formatOMR(p.promised_amount_baisa, lang)} · {p.promised_date}
                </p>
              </div>
            ))}
            {(data.promises_due_today || []).map((p: any) => (
              <div key={p.id} className="p-2.5 bg-amber-50 border border-amber-200 rounded-md">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-slate-900">{p.customer_name}</span>
                  <span className="inline-flex items-center gap-1 text-[11px] font-medium text-amber-800">
                    <CalendarClock className="w-3 h-3" />
                    {isAr ? 'مستحق اليوم' : 'Due Today'}
                  </span>
                </div>
                <p className="mt-1 text-[11px] text-slate-600 font-mono-tabular">
                  {p.invoice_number || '-'} · {formatOMR(p.promised_amount_baisa, lang)}
                </p>
              </div>
            ))}
            {data.broken_promises.length === 0 && data.promises_due_today.length === 0 && (
              <p className="text-xs text-slate-500 py-4">{dict.common.noData}</p>
            )}
          </div>
        </div>

        {/* Follow-ups & Pending Verifications */}
        <div className="bg-white border border-slate-200 rounded-lg p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-slate-900">{dict.dashboard.followUpsTitle}</h2>
            <button
              type="button"
              onClick={() => onDrillDown('payments')}
              className="text-xs text-teal-700 hover:underline"
            >
              {m.pending_verifications_count > 0
                ? `${m.pending_verifications_count} ${isAr ? 'بانتظار التحقق' : 'to verify'}`
                : isAr
                ? 'المدفوعات'
                : 'Payments'}
            </button>
          </div>
          <div className="divide-y divide-slate-100">
            {(data.follow_ups_due || []).slice(0, 5).map((f: any) => (
              <div key={f.id} className="py-2.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-slate-900">{f.customer_name}</span>
                  <span className="font-mono-tabular text-[11px] text-slate-500">
                    {f.next_follow_up_date}
                  </span>
                </div>
                <p className="mt-0.5 text-[11px] text-slate-600 truncate">
                  {f.next_action || f.summary}
                </p>
              </div>
            ))}
            {(data.pending_verifications || []).map((pv: any) => (
              <button
                key={pv.id}
                type="button"
                onClick={() => onDrillDown('payments')}
                className="w-full text-start py-2.5 flex items-center justify-between text-xs hover:bg-slate-50"
              >
                <span className="flex items-center gap-1.5 text-amber-800 font-medium">
                  <AlertCircle className="w-3.5 h-3.5" />
                  {pv.customer_name}
                </span>
                <span className="font-mono-tabular font-semibold text-slate-800">
                  {formatOMR(pv.amount_baisa, lang)}
                </span>
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Collector Performance Table */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">{dict.dashboard.collectorPerf}</h2>
          <span className="text-xs text-slate-500 inline-flex items-center gap-1">
            <CheckCircle2 className="w-3.5 h-3.5 text-teal-600" />
            {isAr ? 'بيانات معزولة للشركة الحالية فقط' : 'Tenant-isolated live ledger'}
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
              <tr>
                <th className="text-start font-medium px-5 py-2.5">{isAr ? 'الموظف' : 'Team Member'}</th>
                <th className="text-start font-medium px-4 py-2.5">{isAr ? 'الدور' : 'Role'}</th>
                <th className="text-end font-medium px-4 py-2.5">{isAr ? 'العملاء المسندون' : 'Assigned Customers'}</th>
                <th className="text-end font-medium px-4 py-2.5">{isAr ? 'الرصيد القائم' : 'Assigned Outstanding'}</th>
                <th className="text-end font-medium px-4 py-2.5">{isAr ? 'محصل هذا الشهر' : 'Collected (Month)'}</th>
                <th className="text-end font-medium px-5 py-2.5">{isAr ? 'المتابعات المسجلة' : 'Follow-ups Logged'}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(data.collector_performance || []).map((cp: any) => (
                <tr key={cp.user_id} className="hover:bg-slate-50">
                  <td className="px-5 py-2.5 font-medium text-slate-900">{cp.name}</td>
                  <td className="px-4 py-2.5 capitalize text-slate-600">{cp.role}</td>
                  <td className="px-4 py-2.5 text-end font-mono-tabular">{cp.assigned_customers}</td>
                  <td className="px-4 py-2.5 text-end font-mono-tabular">{formatOMR(cp.outstanding_baisa, lang)}</td>
                  <td className="px-4 py-2.5 text-end font-mono-tabular text-emerald-700 font-medium">
                    {formatOMR(cp.collected_month_baisa, lang)}
                  </td>
                  <td className="px-5 py-2.5 text-end font-mono-tabular">{cp.follow_ups_logged}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
