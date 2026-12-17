import React, { useState } from 'react';
import { Check, Lock, ShieldAlert, ShieldCheck } from 'lucide-react';
import {
  SUBSCRIPTION_PLANS,
  type AuditLogRecord,
  type SubscriptionPlanId,
  type UserProfile,
} from '../types/finance.ts';

interface BillingSecurityViewProps {
  user: UserProfile;
  accountCount: number;
  auditLogs: AuditLogRecord[];
  isDemo: boolean;
  onRequireAuth: () => void;
  onChangePlan: (plan: SubscriptionPlanId) => Promise<void>;
  onChangeRetention: (days: number) => Promise<void>;
}

export function BillingSecurityView({
  user,
  accountCount,
  auditLogs,
  isDemo,
  onRequireAuth,
  onChangePlan,
  onChangeRetention,
}: BillingSecurityViewProps) {
  const [updatingPlan, setUpdatingPlan] = useState<string | null>(null);
  const [retentionSaving, setRetentionSaving] = useState(false);

  const currentPlan =
    SUBSCRIPTION_PLANS.find((p) => p.id === user.plan) || SUBSCRIPTION_PLANS[0];

  const handlePlanSelect = async (planId: SubscriptionPlanId) => {
    if (isDemo) {
      onRequireAuth();
      return;
    }
    setUpdatingPlan(planId);
    try {
      await onChangePlan(planId);
    } finally {
      setUpdatingPlan(null);
    }
  };

  const handleRetentionChange = async (days: number) => {
    if (isDemo) {
      onRequireAuth();
      return;
    }
    setRetentionSaving(true);
    try {
      await onChangeRetention(days);
    } finally {
      setRetentionSaving(false);
    }
  };

  return (
    <div className="space-y-8">
      {/* Subscription Plans */}
      <section className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-4 dark:border-slate-800">
          <div>
            <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">
              Subscription Plans & Usage
            </h1>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              Active Tier: {currentPlan.name} (₹{currentPlan.priceMonthlyInr.toLocaleString('en-IN')}/month) · Configurable Razorpay / Stripe billing integration ready
            </p>
          </div>
        </div>

        {/* Usage Meters */}
        <div className="grid grid-cols-1 gap-4 rounded-xl border border-slate-200 bg-white p-5 sm:grid-cols-3 dark:border-slate-800 dark:bg-slate-900">
          <div>
            <p className="text-xs text-slate-500 dark:text-slate-400">Bank Accounts Linked</p>
            <p className="mt-1 font-mono text-lg font-semibold text-slate-900 tabular-nums dark:text-slate-100">
              {accountCount} / {currentPlan.maxBankAccounts ?? 'Unlimited'}
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-500 dark:text-slate-400">Monthly Statements Processed</p>
            <p className="mt-1 font-mono text-lg font-semibold text-slate-900 tabular-nums dark:text-slate-100">
              {user.monthlyUploadsUsed} / {currentPlan.maxMonthlyStatements ?? 'Unlimited'}
            </p>
          </div>
          <div>
            <p className="text-xs text-slate-500 dark:text-slate-400">Monthly AI Assistant Queries</p>
            <p className="mt-1 font-mono text-lg font-semibold text-slate-900 tabular-nums dark:text-slate-100">
              {user.monthlyAiQueriesUsed} / {currentPlan.maxMonthlyAiQueries ?? 'Unlimited'}
            </p>
          </div>
        </div>

        {/* 3 Tier Cards */}
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
          {SUBSCRIPTION_PLANS.map((plan) => {
            const isCurrent = user.plan === plan.id;
            return (
              <div
                key={plan.id}
                className={`flex flex-col justify-between rounded-xl border p-6 ${
                  isCurrent
                    ? 'border-blue-600 bg-white dark:border-blue-500 dark:bg-slate-900'
                    : 'border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900'
                }`}
              >
                <div>
                  <div className="flex items-baseline justify-between">
                    <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                      {plan.name}
                    </h3>
                    {isCurrent && (
                      <span className="text-xs font-semibold text-blue-700 dark:text-blue-400">
                        Current Plan
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                    {plan.audience}
                  </p>
                  <p className="mt-4 font-mono text-2xl font-bold text-slate-900 tabular-nums dark:text-slate-100">
                    ₹{plan.priceMonthlyInr.toLocaleString('en-IN')}
                    <span className="font-sans text-xs font-normal text-slate-500 dark:text-slate-400">
                      {' '}/ month
                    </span>
                  </p>

                  <ul className="mt-5 space-y-2.5 text-xs text-slate-700 dark:text-slate-300">
                    {plan.features.map((feat) => (
                      <li key={feat} className="flex items-start gap-2">
                        <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600 dark:text-emerald-400" />
                        <span>{feat}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <button
                  onClick={() => handlePlanSelect(plan.id)}
                  disabled={isCurrent || updatingPlan === plan.id}
                  className={`mt-6 w-full rounded-lg px-4 py-2.5 text-xs font-semibold transition-colors ${
                    isCurrent
                      ? 'border border-slate-200 bg-slate-50 text-slate-500 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-400'
                      : 'bg-blue-700 text-white hover:bg-blue-800'
                  }`}
                >
                  {isCurrent
                    ? 'Active Subscription'
                    : updatingPlan === plan.id
                      ? 'Updating Plan...'
                      : `Switch to ${plan.name}`}
                </button>
              </div>
            );
          })}
        </div>
      </section>

      {/* Security, Data Retention & Audit Logs */}
      <section className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Security & Privacy Controls
            </h2>
          </div>

          <div className="space-y-2.5 text-xs text-slate-600 dark:text-slate-300">
            <p className="flex items-start gap-2">
              <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
              Customer-wise data isolation enforced via verified Firebase ID tokens and scoped PostgreSQL queries.
            </p>
            <p className="flex items-start gap-2">
              <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-500" />
              Zero storage of netbanking passwords, OTPs, ATM PINs, or banking credentials.
            </p>
          </div>

          <div className="border-t border-slate-200 pt-4 dark:border-slate-800">
            <label className="mb-1.5 block text-xs font-medium text-slate-700 dark:text-slate-300">
              Configurable Statement Retention Policy
            </label>
            <select
              value={user.retentionDays}
              disabled={retentionSaving}
              onChange={(e) => handleRetentionChange(Number(e.target.value))}
              className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            >
              <option value={30}>30 Days (Auto-purge policy)</option>
              <option value={90}>90 Days (Standard Quarterly)</option>
              <option value={180}>180 Days (Half-Yearly Audit)</option>
              <option value={365}>365 Days (Full Financial Year)</option>
            </select>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 lg:col-span-2 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 text-sm font-semibold text-slate-900 dark:text-slate-100">
            Security & Activity Audit Log
          </h2>
          <div className="max-h-72 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                <tr>
                  <th className="py-2 pr-3 font-medium">Action</th>
                  <th className="py-2 pr-3 font-medium">Details</th>
                  <th className="py-2 text-right font-medium">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {auditLogs.map((log) => (
                  <tr key={log.id}>
                    <td className="py-2.5 pr-3 font-mono text-[11px] font-semibold text-slate-800 whitespace-nowrap dark:text-slate-200">
                      {log.action}
                    </td>
                    <td className="py-2.5 pr-3 text-slate-600 dark:text-slate-300">
                      {log.details}
                    </td>
                    <td className="py-2.5 text-right font-mono text-[11px] text-slate-500 whitespace-nowrap">
                      {new Date(log.createdAt).toLocaleString('en-IN')}
                    </td>
                  </tr>
                ))}
                {auditLogs.length === 0 && (
                  <tr>
                    <td colSpan={3} className="py-6 text-center text-slate-500">
                      No audit events logged yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </section>
    </div>
  );
}
