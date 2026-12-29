import React from 'react';
import type { Outcome, ReviewStatus } from '../types';
import { OUTCOME_STYLES, REVIEW_STATUS_STYLES } from '../utils/format';

interface OutcomePillProps {
  outcome: Outcome;
  size?: 'sm' | 'md';
}

export const OutcomePill: React.FC<OutcomePillProps> = ({
  outcome,
  size = 'sm',
}) => {
  const s = OUTCOME_STYLES[outcome];
  const sizeClass =
    size === 'md' ? 'px-2.5 py-1 text-xs' : 'px-2 py-0.5 text-[11px]';
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap shrink-0 rounded-full border font-semibold leading-tight tracking-tight ${s.bg} ${s.text} ${s.border} ${sizeClass}`}
    >
      {s.label}
    </span>
  );
};

interface ReviewStatusPillProps {
  status: ReviewStatus;
  size?: 'sm' | 'md';
}

export const ReviewStatusPill: React.FC<ReviewStatusPillProps> = ({
  status,
  size = 'sm',
}) => {
  const s = REVIEW_STATUS_STYLES[status];
  const sizeClass =
    size === 'md' ? 'px-2.5 py-1 text-xs' : 'px-2 py-0.5 text-[11px]';
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap shrink-0 rounded-full border font-semibold leading-tight ${s.bg} ${s.text} ${s.border} ${sizeClass}`}
    >
      {status}
    </span>
  );
};
