import React from 'react';
import { WarningLevel } from '../../types/financial';

const STYLE_MAP: Record<WarningLevel, { label: string; short: string; cls: string }> = {
  GREEN: {
    label: 'GREEN – Healthy',
    short: 'GREEN',
    cls: 'bg-[#F0FDF4] text-[#15803D] border-[#BBF7D0]',
  },
  AMBER: {
    label: 'AMBER – Attention Required',
    short: 'AMBER',
    cls: 'bg-[#FFFBEB] text-[#B45309] border-[#FDE68A]',
  },
  RED: {
    label: 'RED – High Concern',
    short: 'RED',
    cls: 'bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]',
  },
  NA: {
    label: 'Not Available',
    short: 'N/A',
    cls: 'bg-[#F1F5F9] text-[#475569] border-[#CBD5E1]',
  },
};

export function RiskBadge({
  level,
  compact = false,
}: {
  level: WarningLevel;
  compact?: boolean;
}) {
  const cfg = STYLE_MAP[level];
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 text-[11px] font-semibold border rounded whitespace-nowrap shrink-0 ${cfg.cls}`}
    >
      {compact ? cfg.short : cfg.label}
    </span>
  );
}

export function ConfirmModal({
  open,
  title,
  message,
  confirmLabel = 'Confirm',
  destructive = false,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  message: string;
  confirmLabel?: string;
  destructive?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-modal-title"
    >
      <div className="w-full max-w-md bg-white border border-slate-200 rounded-lg p-6">
        <h3 id="confirm-modal-title" className="text-base font-semibold text-slate-900">
          {title}
        </h3>
        <p className="mt-2 text-sm text-slate-600 leading-relaxed whitespace-pre-line">{message}</p>
        <div className="mt-6 flex items-center justify-end gap-3">
          <button
            type="button"
            onClick={onCancel}
            className="px-4 py-2 text-sm font-medium text-slate-700 bg-white border border-slate-300 rounded-md hover:bg-slate-50 transition-colors cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className={`px-4 py-2 text-sm font-medium text-white rounded-md transition-colors cursor-pointer ${
              destructive
                ? 'bg-[#B91C1C] hover:bg-[#991B1B]'
                : 'bg-[#0F766E] hover:bg-[#115E59]'
            }`}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}

export function SectionHeader({
  title,
  subtitle,
  action,
}: {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3 pb-4 border-b border-slate-200">
      <div>
        <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-slate-900">
          {title}
        </h1>
        {subtitle && <p className="mt-1 text-sm text-slate-600">{subtitle}</p>}
      </div>
      {action && <div className="flex items-center gap-2 shrink-0 flex-wrap">{action}</div>}
    </div>
  );
}
