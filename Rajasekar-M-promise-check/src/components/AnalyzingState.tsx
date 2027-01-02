import { useEffect, useState } from 'react';
import { FileSearch, ShieldCheck } from 'lucide-react';

const FRIENDLY_MESSAGES = [
  {
    title: 'Reading your policy',
    detail: 'Going through each page carefully to understand the fine print.',
  },
  {
    title: 'Testing each promise',
    detail: 'Checking every promise you ticked against the exact policy wording.',
  },
  {
    title: 'Matching exact quotes',
    detail: 'Finding the clause number and page number behind every answer.',
  },
  {
    title: 'Checking waiting periods and limits',
    detail: 'Looking for room rent caps, co-payments, and hidden exclusions.',
  },
  {
    title: 'Verifying every quote in code',
    detail: 'Making sure each quoted sentence truly appears in your policy text.',
  },
];

interface AnalyzingStateProps {
  promiseCount: number;
  isSample?: boolean;
}

export function AnalyzingState({ promiseCount, isSample }: AnalyzingStateProps) {
  const [messageIndex, setMessageIndex] = useState(0);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setMessageIndex((prev) => (prev + 1) % FRIENDLY_MESSAGES.length);
    }, 2600);
    return () => window.clearInterval(timer);
  }, []);

  const current = FRIENDLY_MESSAGES[messageIndex];
  const barPercent = ((messageIndex + 1) / FRIENDLY_MESSAGES.length) * 100;

  return (
    <div
      role="status"
      aria-live="polite"
      className="step-enter mx-auto max-w-2xl rounded-[2rem] border border-[#E9DFD3] bg-gradient-to-br from-white via-[#FFFDF9] to-[#FDF2EC] p-8 sm:p-12 text-center shadow-[0_18px_50px_-30px_rgba(13,79,92,0.22)]"
    >
      {isSample && (
        <p className="mb-4 text-xs font-bold tracking-wider text-[#B8472F]">
          SAMPLE POLICY CHECK
        </p>
      )}

      {/* Warm breathing teal/coral emblem */}
      <div className="relative mx-auto flex h-24 w-24 items-center justify-center">
        <span
          aria-hidden="true"
          className="absolute inset-0 rounded-full bg-gradient-to-tr from-[#0D4F5C]/15 to-[#E06D53]/20 animate-ping motion-reduce:animate-none"
          style={{ animationDuration: '2.4s' }}
        />
        <span
          aria-hidden="true"
          className="absolute inset-2 rounded-full border-2 border-[#0D4F5C]/20 border-t-[#E06D53] border-r-[#0D4F5C] animate-spin motion-reduce:animate-none"
          style={{ animationDuration: '1.8s' }}
        />
        <div className="relative flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-[#0D4F5C] to-[#136574] text-white shadow-md">
          <FileSearch className="h-7 w-7" aria-hidden="true" />
        </div>
      </div>

      <h2
        key={current.title}
        className="mt-7 font-display text-2xl sm:text-3xl font-semibold text-[#1A2426] animate-[stepFadeIn_300ms_ease-out]"
      >
        {current.title}...
      </h2>
      <p className="mt-2.5 text-base text-[#556163] leading-relaxed max-w-md mx-auto">
        {current.detail}
      </p>

      <div className="mt-7 mx-auto max-w-sm">
        <div className="h-2 w-full overflow-hidden rounded-full bg-[#ECE3D8]">
          <div
            className="h-full rounded-full bg-gradient-to-r from-[#0D4F5C] via-[#1B7382] to-[#E06D53] transition-all duration-700 ease-out"
            style={{ width: `${barPercent}%` }}
          />
        </div>
        <p className="mt-3 text-xs sm:text-sm font-medium text-[#5A6567] tabular-nums">
          Checking {promiseCount} {promiseCount === 1 ? 'promise' : 'promises'} · Usually takes 10–25 seconds
        </p>
      </div>

      <p className="mt-8 inline-flex items-center justify-center gap-2 text-xs sm:text-sm text-[#5A6567]">
        <ShieldCheck className="h-4 w-4 text-[#0D4F5C] shrink-0" aria-hidden="true" />
        <span>Nothing is saved or logged while checking.</span>
      </p>
    </div>
  );
}
