import React, { useMemo, useState } from 'react';
import {
  AlertOctagon,
  AlertTriangle,
  CheckCircle2,
  Info,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import type { DetectiveAlert } from '../types/finance.ts';
import { formatINR } from '../utils/formatters.ts';

interface DetectiveAlertsViewProps {
  alerts: DetectiveAlert[];
  onUpdateAlertStatus: (
    alertId: number,
    status: 'open' | 'verified' | 'dismissed'
  ) => Promise<void>;
}

export function DetectiveAlertsView({
  alerts,
  onUpdateAlertStatus,
}: DetectiveAlertsViewProps) {
  const [severityFilter, setSeverityFilter] = useState<'all' | 'high' | 'medium' | 'low'>('all');
  const [statusFilter, setStatusFilter] = useState<'all' | 'open' | 'verified' | 'dismissed'>('all');

  const filtered = useMemo(() => {
    return alerts.filter((a) => {
      if (severityFilter !== 'all' && a.severity !== severityFilter) return false;
      if (statusFilter !== 'all' && a.status !== statusFilter) return false;
      return true;
    });
  }, [alerts, severityFilter, statusFilter]);

  const counts = {
    open: alerts.filter((a) => a.status === 'open').length,
    high: alerts.filter((a) => a.severity === 'high').length,
    verified: alerts.filter((a) => a.status === 'verified').length,
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-4 dark:border-slate-800">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">
            Forensic Detective Findings
          </h1>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
            {counts.open} open review items · {counts.high} high priority · {counts.verified} verified by auditor
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-slate-950">
            {(['all', 'high', 'medium', 'low'] as const).map((sev) => (
              <button
                key={sev}
                onClick={() => setSeverityFilter(sev)}
                className={`rounded-md px-2.5 py-1 text-xs font-medium capitalize transition-colors ${
                  severityFilter === sev
                    ? 'bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-slate-100'
                    : 'text-slate-600 hover:text-slate-900 dark:text-slate-400'
                }`}
              >
                {sev === 'all' ? 'All Severities' : sev}
              </button>
            ))}
          </div>

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as any)}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200"
          >
            <option value="all">All Statuses</option>
            <option value="open">Open Only</option>
            <option value="verified">Verified</option>
            <option value="dismissed">Dismissed</option>
          </select>
        </div>
      </div>

      {/* Audit Principle Callout (clean all-around hairline border, no left thick accent bar) */}
      <div className="flex items-start gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300">
        <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-blue-600 dark:text-blue-400" />
        <span>
          <strong>Evidence-First Policy:</strong> Bank Detective AI surfaces statistical outliers, Section 40A(3) cash thresholds, duplicate candidates, and liquidity dips with supporting transaction evidence. No entry is labeled fraudulent without audit verification.
        </span>
      </div>

      {filtered.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400">
          No detective alerts match your current filter.
        </div>
      ) : (
        <div className="space-y-4">
          {filtered.map((alert) => {
            const SeverityIcon =
              alert.severity === 'high'
                ? AlertOctagon
                : alert.severity === 'medium'
                  ? AlertTriangle
                  : Info;
            const sevColor =
              alert.severity === 'high'
                ? 'text-red-700 dark:text-red-400'
                : alert.severity === 'medium'
                  ? 'text-amber-700 dark:text-amber-400'
                  : 'text-blue-700 dark:text-blue-400';

            return (
              <div
                key={alert.id}
                className="rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
              >
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <span className={`inline-flex items-center gap-1 font-semibold uppercase ${sevColor}`}>
                        <SeverityIcon className="h-3.5 w-3.5" />
                        {alert.severity} Priority
                      </span>
                      <span className="text-slate-400">·</span>
                      <span className="font-medium text-slate-600 dark:text-slate-300">
                        {alert.alertType}
                      </span>
                      <span className="text-slate-400">·</span>
                      <span className="font-medium text-slate-500 capitalize dark:text-slate-400">
                        Status: {alert.status}
                      </span>
                    </div>
                    <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                      {alert.title}
                    </h3>
                  </div>

                  <div className="text-right">
                    <p className="text-[11px] text-slate-500 dark:text-slate-400">
                      Impacted Value
                    </p>
                    <p className="font-mono text-base font-semibold text-slate-900 tabular-nums dark:text-slate-100">
                      {formatINR(alert.totalAmount)}
                    </p>
                  </div>
                </div>

                <p className="mt-3 text-sm text-slate-700 dark:text-slate-300">
                  {alert.reason}
                </p>

                <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3 font-mono text-xs text-slate-700 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-300">
                  <span className="font-sans font-semibold text-slate-900 dark:text-slate-100">
                    Supporting Evidence:{' '}
                  </span>
                  {alert.evidenceDetails}
                </div>

                <div className="mt-4 flex flex-wrap items-center justify-end gap-2">
                  {alert.status !== 'verified' && (
                    <button
                      onClick={() => onUpdateAlertStatus(alert.id, 'verified')}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                      Mark Verified
                    </button>
                  )}
                  {alert.status !== 'dismissed' && (
                    <button
                      onClick={() => onUpdateAlertStatus(alert.id, 'dismissed')}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800"
                    >
                      <XCircle className="h-3.5 w-3.5" />
                      Dismiss Flag
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
