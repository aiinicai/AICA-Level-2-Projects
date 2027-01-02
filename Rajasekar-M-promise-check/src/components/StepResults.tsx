import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  HelpCircle,
  XCircle,
} from 'lucide-react';
import { calculateFreeLookStatus } from '../lib/freeLook';
import type { HiddenTerm, PromiseResult, Verdict } from '../types';

interface StepResultsProps {
  receivedDate: string;
  results: PromiseResult[];
  hiddenTerms: HiddenTerm[];
  isSample: boolean;
  onBackToReview: () => void;
  onNext: () => void;
}

const VERDICT_STYLES: Record<
  Verdict,
  {
    border: string;
    stampBorder: string;
    stampBg: string;
    text: string;
    tintBg: string;
    label: string;
    Icon: typeof CheckCircle2;
  }
> = {
  TRUE: {
    border: 'border-[#BBF7D0]',
    stampBorder: 'border-[#166534]/50',
    stampBg: 'bg-[#ECFDF3]',
    text: 'text-[#166534]',
    tintBg: 'bg-[#F3FCF6]',
    label: 'TRUE',
    Icon: CheckCircle2,
  },
  FALSE: {
    border: 'border-[#FECACA]',
    stampBorder: 'border-[#991B1B]/50',
    stampBg: 'bg-[#FEF2F2]',
    text: 'text-[#991B1B]',
    tintBg: 'bg-[#FFF5F5]',
    label: 'FALSE',
    Icon: XCircle,
  },
  CONDITIONAL: {
    border: 'border-[#FDE68A]',
    stampBorder: 'border-[#92400E]/50',
    stampBg: 'bg-[#FFFBEB]',
    text: 'text-[#92400E]',
    tintBg: 'bg-[#FFFBF0]',
    label: 'CONDITIONAL',
    Icon: AlertTriangle,
  },
  'NOT FOUND': {
    border: 'border-[#CBD5E1]',
    stampBorder: 'border-[#475569]/45',
    stampBg: 'bg-[#F1F5F9]',
    text: 'text-[#475569]',
    tintBg: 'bg-[#F7F9FC]',
    label: 'NOT FOUND',
    Icon: HelpCircle,
  },
};

function PromiseScoreRing({
  confirmed,
  total,
}: {
  confirmed: number;
  total: number;
}) {
  const [animatedRatio, setAnimatedRatio] = useState(0);
  const targetRatio = total > 0 ? confirmed / total : 0;

  useEffect(() => {
    const id = window.requestAnimationFrame(() => {
      setAnimatedRatio(targetRatio);
    });
    return () => window.cancelAnimationFrame(id);
  }, [targetRatio]);

  const radius = 46;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference * (1 - animatedRatio);

  return (
    <div className="relative h-28 w-28 sm:h-32 sm:w-32 shrink-0">
      <svg
        viewBox="0 0 112 112"
        className="h-full w-full -rotate-90"
        role="img"
        aria-label={`${confirmed} of ${total} promises confirmed`}
      >
        <defs>
          <linearGradient id="promiseScoreGradient" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#0D4F5C" />
            <stop offset="100%" stopColor="#E06D53" />
          </linearGradient>
        </defs>
        <circle
          cx="56"
          cy="56"
          r={radius}
          fill="none"
          stroke="#ECE3D8"
          strokeWidth="10"
        />
        <circle
          cx="56"
          cy="56"
          r={radius}
          fill="none"
          stroke={confirmed > 0 ? 'url(#promiseScoreGradient)' : '#CBD5E1'}
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={strokeDashoffset}
          style={{
            transition: 'stroke-dashoffset 900ms cubic-bezier(0.16, 1, 0.3, 1)',
          }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-display text-3xl sm:text-4xl font-semibold text-[#1A2426] tabular-nums leading-none">
          {confirmed}
        </span>
        <span className="mt-1 text-xs font-semibold text-[#556163] tabular-nums">
          of {total}
        </span>
      </div>
    </div>
  );
}

export function StepResults({
  receivedDate,
  results,
  hiddenTerms,
  isSample,
  onBackToReview,
  onNext,
}: StepResultsProps) {
  const freeLook = calculateFreeLookStatus(receivedDate);

  const counts = results.reduce<Record<Verdict, number>>(
    (acc, item) => {
      acc[item.verdict] = (acc[item.verdict] ?? 0) + 1;
      return acc;
    },
    { TRUE: 0, FALSE: 0, CONDITIONAL: 0, 'NOT FOUND': 0 }
  );

  const totalCount = results.length;
  const confirmedCount = counts.TRUE;

  return (
    <section className="step-enter mx-auto max-w-4xl">
      <div className="mb-6">
        <p className="text-sm font-semibold text-[#B8472F] mb-1.5">
          Step 4 of 5{isSample ? ' · SAMPLE RESULTS' : ''}
        </p>
        <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight text-[#1A2426] leading-tight">
          What your policy actually says
        </h1>
      </div>

      {/* Top Hero Row: Promise Score animated ring + Free-look countdown badge */}
      <div className="mb-8 grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
        <div className="lg:col-span-7 rounded-3xl border border-[#E9DFD3] bg-gradient-to-br from-white via-[#FFFDF9] to-[#F3F8F8] p-6 shadow-[0_14px_38px_-26px_rgba(13,79,92,0.28)] flex flex-col sm:flex-row items-center gap-6">
          <PromiseScoreRing confirmed={confirmedCount} total={totalCount} />

          <div className="text-center sm:text-left min-w-0">
            <p className="text-xs font-bold tracking-wider text-[#0D4F5C]">
              PROMISE SCORE
            </p>
            <h2 className="mt-1 font-display text-2xl sm:text-3xl font-semibold text-[#1A2426] leading-tight tabular-nums">
              {confirmedCount} of {totalCount} {totalCount === 1 ? 'promise' : 'promises'} confirmed
            </h2>
            <div className="mt-3 flex flex-wrap justify-center sm:justify-start gap-x-3 gap-y-1 text-xs sm:text-sm font-medium tabular-nums">
              <span className="text-[#166534]">{counts.TRUE} True</span>
              <span aria-hidden="true" className="text-[#CFC5B8]">·</span>
              <span className="text-[#991B1B]">{counts.FALSE} False</span>
              <span aria-hidden="true" className="text-[#CFC5B8]">·</span>
              <span className="text-[#92400E]">{counts.CONDITIONAL} Conditional</span>
              <span aria-hidden="true" className="text-[#CFC5B8]">·</span>
              <span className="text-[#475569]">{counts['NOT FOUND']} Not found</span>
            </div>
          </div>
        </div>

        {freeLook && (
          <div
            className={`lg:col-span-5 rounded-3xl border p-6 shadow-[0_14px_38px_-26px_rgba(13,79,92,0.25)] flex flex-col justify-between ${
              freeLook.hasPassed
                ? 'border-[#CBD5E1] bg-gradient-to-br from-[#F1F5F9] to-white text-[#334155]'
                : freeLook.isLastDay || freeLook.daysRemaining <= 7
                  ? 'border-[#E06D53]/45 bg-gradient-to-br from-[#FFF1EC] to-[#FFFBF6] text-[#8F3421]'
                  : 'border-[#0D4F5C]/25 bg-gradient-to-br from-[#0D4F5C] to-[#146674] text-white'
            }`}
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <p
                  className={`text-xs font-bold tracking-wider ${
                    freeLook.hasPassed
                      ? 'text-[#475569]'
                      : freeLook.isLastDay || freeLook.daysRemaining <= 7
                        ? 'text-[#B8472F]'
                        : 'text-white/80'
                  }`}
                >
                  FREE-LOOK COUNTDOWN
                </p>
                <p className="mt-1.5 text-base font-semibold leading-snug tabular-nums">
                  {freeLook.headline}
                </p>
              </div>
              <CalendarClock className="h-6 w-6 shrink-0 opacity-85" aria-hidden="true" />
            </div>

            {!freeLook.hasPassed && (
              <div className="mt-4 flex items-baseline gap-2">
                <span className="font-display text-4xl font-semibold tabular-nums leading-none">
                  {freeLook.daysRemaining}
                </span>
                <span className="text-sm font-medium opacity-90">
                  {freeLook.daysRemaining === 1 ? 'day left' : 'days left'}
                </span>
              </div>
            )}

            <p className="mt-3 text-xs leading-relaxed opacity-85">
              {freeLook.detail} Check your policy for the exact period.
            </p>
          </div>
        )}
      </div>

      {/* Two-sided Promise vs Policy Cards */}
      <div className="space-y-5">
        {results.map((item, idx) => {
          const style = VERDICT_STYLES[item.verdict];
          const Icon = style.Icon;
          const refParts: string[] = [];
          if (item.clauseNumber && item.clauseNumber !== 'Not stated') {
            refParts.push(`Clause ${item.clauseNumber}`);
          }
          if (item.pageNumber !== null) {
            refParts.push(`Page ${item.pageNumber}`);
          }

          return (
            <article
              key={`${item.promise}-${idx}`}
              className={`rounded-3xl border ${style.border} bg-white overflow-hidden shadow-[0_12px_30px_-24px_rgba(26,36,38,0.22)]`}
            >
              {/* Two-sided comparison */}
              <div className="grid grid-cols-1 md:grid-cols-2 divide-y md:divide-y-0 md:divide-x divide-[#EFE7DC]">
                {/* Left side: You were told */}
                <div className="p-5 sm:p-6 bg-[#FBF7F2]/70 flex flex-col justify-center">
                  <p className="text-xs font-bold tracking-wider text-[#556163]">
                    YOU WERE TOLD
                  </p>
                  <h2 className="mt-2.5 font-sans text-lg font-semibold text-[#1A2426] leading-snug">
                    &ldquo;{item.promise}&rdquo;
                  </h2>
                </div>

                {/* Right side: Your policy says + large coloured verdict stamp */}
                <div className={`p-5 sm:p-6 ${style.tintBg} flex flex-col justify-center`}>
                  <div className="flex flex-wrap items-center justify-between gap-2.5">
                    <p className="text-xs font-bold tracking-wider text-[#556163]">
                      YOUR POLICY SAYS
                    </p>
                    <span
                      className={`verdict-stamp inline-flex items-center gap-1.5 rounded-xl border-2 ${style.stampBorder} ${style.stampBg} px-3.5 py-1.5 text-sm sm:text-base font-bold tracking-wider ${style.text}`}
                    >
                      <Icon className="h-4 w-4 sm:h-5 sm:w-5 shrink-0" aria-hidden="true" />
                      <span>{style.label}</span>
                    </span>
                  </div>

                  <p className="mt-3 text-[15px] sm:text-base leading-relaxed text-[#293234]">
                    {item.explanation}
                  </p>
                </div>
              </div>

              {/* Quoted clause below across full width */}
              <div className="border-t border-[#EFE7DC] bg-white px-5 py-4 sm:px-6">
                {item.quote ? (
                  <div>
                    <p className="text-xs font-semibold text-[#556163] mb-1.5 tabular-nums">
                      Verified quote from your policy
                      {refParts.length > 0 ? ` · ${refParts.join(' · ')}` : ''}
                    </p>
                    <blockquote className="text-sm leading-relaxed text-[#1A2426] italic">
                      &ldquo;{item.quote}&rdquo;
                    </blockquote>
                  </div>
                ) : (
                  <p className="text-xs sm:text-sm text-[#556163]">
                    No verified matching quote was found in the uploaded policy text.
                  </p>
                )}
              </div>
            </article>
          );
        })}
      </div>

      {/* Things nobody may have told you */}
      <div className="mt-12 pt-10 border-t border-[#E9DFD3]">
        <h2 className="text-2xl sm:text-3xl font-semibold tracking-tight text-[#1A2426]">
          Things nobody may have told you
        </h2>
        <p className="mt-2 text-sm sm:text-base text-[#556163] leading-relaxed">
          Other waiting periods, limits, co-payments, and exclusions found in your policy. Every item below has a quote verified directly against the text you uploaded.
        </p>

        {hiddenTerms.length > 0 ? (
          <div className="mt-6 grid grid-cols-1 md:grid-cols-2 gap-4">
            {hiddenTerms.map((term, idx) => {
              const refParts: string[] = [];
              if (term.clauseNumber && term.clauseNumber !== 'Not stated') {
                refParts.push(`Clause ${term.clauseNumber}`);
              }
              if (term.pageNumber !== null) {
                refParts.push(`Page ${term.pageNumber}`);
              }

              return (
                <article
                  key={`${term.title}-${idx}`}
                  className="rounded-3xl border border-[#E9DFD3] bg-white p-5 sm:p-6 shadow-[0_10px_28px_-24px_rgba(26,36,38,0.18)] flex flex-col"
                >
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs font-semibold text-[#556163]">
                    <span className="text-[#B8472F]">{term.category}</span>
                    {refParts.length > 0 && (
                      <>
                        <span aria-hidden="true">·</span>
                        <span className="tabular-nums">{refParts.join(' · ')}</span>
                      </>
                    )}
                  </div>

                  <h3 className="mt-2 text-base sm:text-lg font-semibold text-[#1A2426] leading-snug">
                    {term.title}
                  </h3>

                  {term.explanation && (
                    <p className="mt-2 text-sm leading-relaxed text-[#334042]">
                      {term.explanation}
                    </p>
                  )}

                  <div className="mt-4 pt-3 border-t border-[#EFE7DC] mt-auto">
                    <blockquote className="text-xs sm:text-sm leading-relaxed text-[#4A5557] italic">
                      &ldquo;{term.quote}&rdquo;
                    </blockquote>
                  </div>
                </article>
              );
            })}
          </div>
        ) : (
          <div className="mt-6 rounded-3xl border border-[#E9DFD3] bg-white p-5 text-sm text-[#556163]">
            No additional clauses with exact verified quotes were extracted from the text uploaded. You can still ask about specific terms in Step 5.
          </div>
        )}
      </div>

      <div className="mt-10 flex flex-col-reverse sm:flex-row sm:items-center sm:justify-between gap-3">
        <button
          type="button"
          onClick={onBackToReview}
          className="w-full sm:w-auto min-h-[52px] px-6 rounded-2xl border border-[#D8CEC2] bg-white text-[#1A2426] font-semibold text-base flex items-center justify-center gap-2 hover:bg-[#FBF7F2] transition-colors whitespace-nowrap shrink-0"
        >
          <ArrowLeft className="h-5 w-5" aria-hidden="true" />
          <span>Back to review</span>
        </button>

        <button
          type="button"
          onClick={onNext}
          className="w-full sm:w-auto min-h-[54px] px-8 rounded-2xl bg-gradient-to-r from-[#0D4F5C] to-[#136574] text-white font-semibold text-base flex items-center justify-center gap-2 shadow-[0_10px_24px_-10px_rgba(13,79,92,0.55)] hover:from-[#0A3D47] hover:to-[#0D4F5C] transition-all whitespace-nowrap shrink-0"
        >
          <span>Next: Ask questions &amp; act</span>
          <ArrowRight className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>
    </section>
  );
}
