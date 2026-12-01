import React, { useEffect, useState } from 'react';
import { Download, Info } from 'lucide-react';
import { apiFetch, downloadCsvFile } from '../api';
import { formatOMR, formatOMRPlain, t } from '../i18n';
import { Lang } from '../types';
import { ErrorBanner } from './StatusText';

export function ReportsView({ lang }: { lang: Lang }) {
  const dict = t(lang);
  const isAr = lang === 'ar';
  const [data, setData] = useState<any>(null);
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');
  const [error, setError] = useState('');

  async function loadReports() {
    try {
      const qs = new URLSearchParams();
      if (fromDate) qs.set('fromDate', fromDate);
      if (toDate) qs.set('toDate', toDate);
      const res = await apiFetch(`/reports?${qs.toString()}`);
      setData(res);
    } catch (err: any) {
      setError(err.message);
    }
  }

  useEffect(() => {
    loadReports();
  }, [fromDate, toDate]);

  if (error) return <ErrorBanner message={error} onDismiss={() => setError('')} />;
  if (!data) return <div className="h-48 bg-white border border-slate-200 rounded-lg animate-pulse" />;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">{dict.nav.reports}</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            {isAr
              ? 'تقارير أعمار الديون، التزام الوعود، تكلفة الرسائل التقديرية، وتوقعات التحصيل'
              : 'Receivables ageing, promise reliability, separated SaaS vs messaging costs & cash scenarios'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <input
            type="date"
            value={fromDate}
            onChange={(e) => setFromDate(e.target.value)}
            className="px-2.5 py-1.5 bg-white border border-slate-200 rounded-md font-mono-tabular"
          />
          <input
            type="date"
            value={toDate}
            onChange={(e) => setToDate(e.target.value)}
            className="px-2.5 py-1.5 bg-white border border-slate-200 rounded-md font-mono-tabular"
          />
          <button
            type="button"
            onClick={() =>
              downloadCsvFile(
                'wasool_ageing_report.csv',
                ['Customer', 'Current OMR', '1-30 Days', '31-60 Days', '61-90 Days', '90+ Days', 'Total OMR'],
                data.ageing_by_customer.map((r: any) => [
                  r.customer_name,
                  formatOMRPlain(r.current),
                  formatOMRPlain(r.b_1_30),
                  formatOMRPlain(r.b_31_60),
                  formatOMRPlain(r.b_61_90),
                  formatOMRPlain(r.b_90_plus),
                  formatOMRPlain(r.total),
                ])
              )
            }
            className="inline-flex items-center gap-1.5 px-3 py-1.5 font-medium bg-white border border-slate-200 rounded-md hover:bg-slate-50"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Export Ageing CSV</span>
          </button>
        </div>
      </div>

      {/* Ageing by Customer */}
      <div className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200">
          <h2 className="text-sm font-semibold text-slate-900">Receivables Ageing by Customer</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
              <tr>
                <th className="text-start px-4 py-2.5">{dict.common.customer}</th>
                <th className="text-end px-4 py-2.5">Current</th>
                <th className="text-end px-4 py-2.5">1–30d</th>
                <th className="text-end px-4 py-2.5">31–60d</th>
                <th className="text-end px-4 py-2.5">61–90d</th>
                <th className="text-end px-4 py-2.5">90+d</th>
                <th className="text-end px-4 py-2.5">Total</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.ageing_by_customer.map((r: any) => (
                <tr key={r.customer_id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5 font-medium text-slate-900">{r.customer_name}</td>
                  <td className="px-4 py-2.5 text-end font-mono-tabular">{formatOMR(r.current, lang)}</td>
                  <td className="px-4 py-2.5 text-end font-mono-tabular">{formatOMR(r.b_1_30, lang)}</td>
                  <td className="px-4 py-2.5 text-end font-mono-tabular">{formatOMR(r.b_31_60, lang)}</td>
                  <td className="px-4 py-2.5 text-end font-mono-tabular">{formatOMR(r.b_61_90, lang)}</td>
                  <td className="px-4 py-2.5 text-end font-mono-tabular text-red-700">{formatOMR(r.b_90_plus, lang)}</td>
                  <td className="px-4 py-2.5 text-end font-mono-tabular font-semibold text-slate-900">
                    {formatOMR(r.total, lang)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Metrics Cards Grid */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-2 text-xs">
          <h3 className="text-sm font-semibold text-slate-900">Promises & Disputes Summary</h3>
          <div className="flex justify-between pt-2">
            <span className="text-slate-600">Active Promises</span>
            <span className="font-mono-tabular font-semibold">{data.promise_stats.active}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-600">Promises Kept</span>
            <span className="font-mono-tabular text-emerald-700 font-semibold">{data.promise_stats.kept}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-600">Promises Broken</span>
            <span className="font-mono-tabular text-red-700 font-semibold">{data.promise_stats.broken}</span>
          </div>
          <div className="flex justify-between pt-2 border-t border-slate-100">
            <span className="text-slate-600">Open Disputes / Total</span>
            <span className="font-mono-tabular font-semibold">
              {data.dispute_stats.open} / {data.dispute_stats.total}
            </span>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-2 text-xs">
          <h3 className="text-sm font-semibold text-slate-900">WhatsApp & Separated Usage Costs</h3>
          <div className="flex justify-between pt-2">
            <span className="text-slate-600">Outbound Messages (Simulated / Live)</span>
            <span className="font-mono-tabular font-semibold">
              {data.whatsapp_stats.simulated_count} / {data.whatsapp_stats.delivered_or_sent}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-600">Inbound Customer Replies</span>
            <span className="font-mono-tabular font-semibold">{data.whatsapp_stats.inbound_replies}</span>
          </div>
          <div className="flex justify-between pt-2 border-t border-slate-100">
            <span className="text-slate-600">SaaS Subscription ({data.subscription_usage.plan_name})</span>
            <span className="font-mono-tabular font-semibold">
              {formatOMR(data.subscription_usage.subscription_charge_baisa, lang)}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-600">Est. Utility Messaging Charges</span>
            <span className="font-mono-tabular font-semibold text-amber-800">
              {formatOMR(data.subscription_usage.estimated_messaging_charge_baisa, lang)}
            </span>
          </div>
          <p className="text-[11px] text-slate-400 pt-1">
            Note: Messaging statistics reflect outreach volume and are not presented as causal proof of payment.
          </p>
        </div>

        <div className="bg-white border border-slate-200 rounded-lg p-5 space-y-2 text-xs">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900">14-Day Collection Forecast (Estimate)</h3>
            <Info className="w-4 h-4 text-slate-400" />
          </div>
          <div className="flex justify-between pt-2">
            <span className="text-slate-600">Active Confirmed Promises</span>
            <span className="font-mono-tabular font-semibold">
              {formatOMR(data.forecast_scenarios.confirmed_promises_14d_baisa, lang)}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-600">Upcoming Due Invoices (14d)</span>
            <span className="font-mono-tabular font-semibold">
              {formatOMR(data.forecast_scenarios.upcoming_due_invoices_14d_baisa, lang)}
            </span>
          </div>
          <div className="flex justify-between pt-2 border-t border-slate-100">
            <span className="text-slate-600">Conservative Scenario (Est.)</span>
            <span className="font-mono-tabular font-semibold text-teal-800">
              {formatOMR(data.forecast_scenarios.conservative_scenario_baisa, lang)}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-600">Optimistic Scenario (Est.)</span>
            <span className="font-mono-tabular font-semibold">
              {formatOMR(data.forecast_scenarios.optimistic_scenario_baisa, lang)}
            </span>
          </div>
          <p className="text-[11px] text-slate-500 pt-1">{data.forecast_scenarios.disclaimer}</p>
        </div>
      </div>
    </div>
  );
}
