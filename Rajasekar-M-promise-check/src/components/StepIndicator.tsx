import { Check } from 'lucide-react';
import type { StepNumber } from '../types';

export const STEP_LABELS: Array<{ step: StepNumber; shortLabel: string; title: string }> = [
  { step: 1, shortLabel: 'Promises', title: 'What were you told?' },
  { step: 2, shortLabel: 'Upload', title: 'Upload policy' },
  { step: 3, shortLabel: 'Review', title: 'Check before sending' },
  { step: 4, shortLabel: 'Results', title: 'Results' },
  { step: 5, shortLabel: 'Act', title: 'Questions & act' },
];

interface StepIndicatorProps {
  currentStep: StepNumber;
  maxReachedStep: StepNumber;
  onSelectStep: (step: StepNumber) => void;
}

export function StepProgressBar({
  currentStep,
  maxReachedStep,
  onSelectStep,
}: StepIndicatorProps) {
  const fillPercent = ((currentStep - 1) / (STEP_LABELS.length - 1)) * 100;

  return (
    <div className="mb-8 sm:mb-10 mx-auto max-w-3xl no-print" aria-label="Progress">
      <div className="relative">
        {/* Background track */}
        <div
          aria-hidden="true"
          className="absolute top-[18px] left-5 right-5 h-1 rounded-full bg-[#EAE0D5]"
        />
        {/* Animated gradient progress fill */}
        <div
          aria-hidden="true"
          className="absolute top-[18px] left-5 right-5 h-1 rounded-full overflow-hidden"
        >
          <div
            className="h-full rounded-full bg-gradient-to-r from-[#0D4F5C] via-[#1B7382] to-[#E06D53] transition-all duration-500 ease-out"
            style={{ width: `${fillPercent}%` }}
          />
        </div>

        <ol className="relative grid grid-cols-5 gap-1">
          {STEP_LABELS.map((item) => {
            const isCurrent = item.step === currentStep;
            const isDone = item.step < currentStep;
            const isReachable = item.step <= maxReachedStep;

            return (
              <li key={item.step} className="flex flex-col items-center">
                <button
                  type="button"
                  disabled={!isReachable}
                  onClick={() => onSelectStep(item.step)}
                  aria-current={isCurrent ? 'step' : undefined}
                  className="group flex flex-col items-center focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0D4F5C] rounded-xl px-1 py-0.5 disabled:cursor-not-allowed"
                >
                  <span
                    className={`flex h-9 w-9 items-center justify-center rounded-full text-sm font-semibold tabular-nums transition-all duration-300 ${
                      isCurrent
                        ? 'bg-gradient-to-br from-[#0D4F5C] to-[#136574] text-white shadow-[0_6px_16px_-4px_rgba(13,79,92,0.45)] ring-4 ring-[#0D4F5C]/15 scale-105'
                        : isDone
                          ? 'bg-[#0D4F5C] text-white group-hover:bg-[#0A3D47]'
                          : isReachable
                            ? 'bg-white border-2 border-[#0D4F5C]/40 text-[#0D4F5C] group-hover:border-[#0D4F5C]'
                            : 'bg-[#F5EEE6] border border-[#DFD4C8] text-[#8D857C]'
                    }`}
                  >
                    {isDone ? (
                      <Check className="h-4 w-4 stroke-[2.5]" aria-hidden="true" />
                    ) : (
                      item.step
                    )}
                  </span>
                  <span
                    className={`mt-2 text-[11px] sm:text-xs font-semibold tracking-tight whitespace-nowrap transition-colors ${
                      isCurrent
                        ? 'text-[#0D4F5C]'
                        : isDone
                          ? 'text-[#1A2426]'
                          : isReachable
                            ? 'text-[#556163]'
                            : 'text-[#8D857C]'
                    }`}
                  >
                    {item.shortLabel}
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
      </div>
    </div>
  );
}

export function SamplePolicyNotice({ onExitSample }: { onExitSample: () => void }) {
  return (
    <div className="mb-6 mx-auto max-w-4xl rounded-2xl border border-[#E06D53]/40 bg-[#FFF4F0] px-4 py-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 no-print">
      <p className="text-sm text-[#8F3421] leading-snug">
        <strong className="font-bold tracking-wide">SAMPLE POLICY:</strong>{' '}
        You are viewing a built-in fictitious health policy so you can try Promise Check without uploading a file.
      </p>
      <button
        type="button"
        onClick={onExitSample}
        className="text-xs sm:text-sm font-semibold text-[#B8472F] underline underline-offset-2 hover:text-[#8F3421] self-start sm:self-auto whitespace-nowrap shrink-0"
      >
        Upload my own PDF instead
      </button>
    </div>
  );
}
