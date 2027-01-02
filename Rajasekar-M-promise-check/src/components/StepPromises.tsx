import { useState } from 'react';
import {
  Activity,
  ArrowRight,
  Baby,
  BedDouble,
  Building2,
  CalendarCheck2,
  Check,
  HeartPulse,
  Plus,
  ReceiptIndianRupee,
  X,
} from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { MAX_PROMISE_CHARS, MAX_PROMISES, PRESET_PROMISES } from '../types';

const PROMISE_ICONS: Record<string, LucideIcon> = {
  'No waiting period; covered from day one': CalendarCheck2,
  'My existing illness is covered immediately': HeartPulse,
  'I can take any hospital room': BedDouble,
  'The full bill will be paid': ReceiptIndianRupee,
  'Cataract, knee or hernia surgery is covered from the first year': Activity,
  'Maternity is covered': Baby,
  'Cashless at any hospital': Building2,
};

interface StepPromisesProps {
  selectedPresets: string[];
  customPromises: string[];
  onTogglePreset: (promise: string) => void;
  onAddCustom: (promise: string) => void;
  onRemoveCustom: (index: number) => void;
  onNext: () => void;
}

export function StepPromises({
  selectedPresets,
  customPromises,
  onTogglePreset,
  onAddCustom,
  onRemoveCustom,
  onNext,
}: StepPromisesProps) {
  const [draft, setDraft] = useState('');
  const [error, setError] = useState('');

  const totalSelected = selectedPresets.length + customPromises.length;

  function handleAddCustom(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = draft.trim();
    if (!trimmed) {
      setError('Type a promise first before adding it.');
      return;
    }
    if (trimmed.length > MAX_PROMISE_CHARS) {
      setError(`Please keep each promise under ${MAX_PROMISE_CHARS} characters.`);
      return;
    }
    if (totalSelected >= MAX_PROMISES) {
      setError(`You can check up to ${MAX_PROMISES} promises at a time.`);
      return;
    }
    const alreadyExists =
      customPromises.some((p) => p.toLowerCase() === trimmed.toLowerCase()) ||
      selectedPresets.some((p) => p.toLowerCase() === trimmed.toLowerCase());
    if (alreadyExists) {
      setError('You already added this promise.');
      return;
    }
    setError('');
    onAddCustom(trimmed);
    setDraft('');
  }

  return (
    <section className="step-enter mx-auto max-w-4xl pb-24">
      <div className="mb-7 text-center sm:text-left">
        <p className="text-sm font-semibold text-[#B8472F] mb-1.5">
          Step 1 of 5
        </p>
        <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight text-[#1A2426] leading-tight">
          What were you told?
        </h1>
        <p className="mt-2.5 text-base sm:text-lg text-[#556163] leading-relaxed max-w-2xl">
          Tap every promise the agent, broker, or website made when you bought this policy.
        </p>
      </div>

      {/* Two columns on desktop, one column on mobile */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 sm:gap-4" role="group" aria-label="Common promises">
        {PRESET_PROMISES.map((promise) => {
          const checked = selectedPresets.includes(promise);
          const atLimit = !checked && totalSelected >= MAX_PROMISES;
          const Icon = PROMISE_ICONS[promise] ?? Check;

          return (
            <button
              key={promise}
              type="button"
              role="checkbox"
              aria-checked={checked}
              disabled={atLimit}
              onClick={() => onTogglePreset(promise)}
              className={`group relative w-full min-h-[96px] p-5 rounded-3xl border-2 text-left flex items-center gap-4 transition-all duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0D4F5C] ${
                checked
                  ? 'border-[#0D4F5C] bg-gradient-to-br from-[#EDF6F7] to-[#FFFFFF] shadow-[0_12px_28px_-16px_rgba(13,79,92,0.4)]'
                  : atLimit
                    ? 'opacity-50 cursor-not-allowed border-[#E9DFD3] bg-white'
                    : 'border-[#E9DFD3] bg-white hover:border-[#0D4F5C]/40 hover:shadow-[0_10px_24px_-18px_rgba(13,79,92,0.3)] active:scale-[0.99]'
              }`}
            >
              <div
                aria-hidden="true"
                className={`flex h-13 w-13 shrink-0 items-center justify-center rounded-2xl transition-colors duration-200 ${
                  checked
                    ? 'bg-gradient-to-br from-[#0D4F5C] to-[#136574] text-white'
                    : 'bg-gradient-to-br from-[#F5EEE6] to-[#FBF1EC] text-[#0D4F5C] group-hover:from-[#E6F1F3] group-hover:to-[#FDECE5]'
                }`}
              >
                <Icon className="h-6 w-6" />
              </div>

              <span className="flex-1 text-[15px] sm:text-base font-semibold text-[#1A2426] leading-snug pr-7">
                {promise}
              </span>

              <span
                aria-hidden="true"
                className={`absolute top-4 right-4 flex h-6 w-6 items-center justify-center rounded-full border-2 transition-all duration-200 ${
                  checked
                    ? 'border-[#0D4F5C] bg-[#0D4F5C] text-white scale-105'
                    : 'border-[#CFC5B8] bg-white'
                }`}
              >
                {checked && <Check className="h-3.5 w-3.5 stroke-[3]" />}
              </span>
            </button>
          );
        })}
      </div>

      {/* Custom free-text promise card */}
      <div className="mt-6 rounded-3xl border border-[#E9DFD3] bg-white p-5 sm:p-6 shadow-[0_10px_30px_-24px_rgba(26,36,38,0.18)]">
        <label
          htmlFor="custom-promise-input"
          className="block text-base sm:text-lg font-semibold text-[#1A2426]"
        >
          Add another promise in your own words
        </label>
        <p className="mt-1 text-sm text-[#556163]">
          For example: &ldquo;Home treatment is covered&rdquo; or &ldquo;Free annual health check-up from year one&rdquo;.
        </p>

        <form onSubmit={handleAddCustom} className="mt-4 flex flex-col sm:flex-row gap-3">
          <input
            id="custom-promise-input"
            type="text"
            value={draft}
            maxLength={MAX_PROMISE_CHARS}
            onChange={(e) => {
              setDraft(e.target.value);
              if (error) setError('');
            }}
            placeholder="Type what you were promised..."
            className="flex-1 min-h-[50px] rounded-2xl border border-[#D8CEC2] bg-[#FBF7F2] px-4 text-base text-[#1A2426] placeholder:text-[#8A8279] focus:border-[#0D4F5C] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0D4F5C]/20"
          />
          <button
            type="submit"
            disabled={totalSelected >= MAX_PROMISES}
            className="min-h-[50px] px-5 rounded-2xl border-2 border-[#0D4F5C] text-[#0D4F5C] font-semibold text-sm sm:text-base flex items-center justify-center gap-2 hover:bg-[#0D4F5C]/8 disabled:opacity-50 disabled:cursor-not-allowed transition-colors whitespace-nowrap shrink-0"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            Add promise
          </button>
        </form>

        {error && (
          <p role="alert" className="mt-2.5 text-sm font-medium text-[#991B1B]">
            {error}
          </p>
        )}

        {customPromises.length > 0 && (
          <ul className="mt-4 divide-y divide-[#EFE7DC] border-t border-[#EFE7DC]" role="list">
            {customPromises.map((promise, idx) => (
              <li
                key={`${promise}-${idx}`}
                className="flex items-center justify-between gap-3 py-3"
              >
                <span className="text-sm sm:text-base font-medium text-[#1A2426] leading-snug">
                  {promise}
                </span>
                <button
                  type="button"
                  onClick={() => onRemoveCustom(idx)}
                  aria-label={`Remove promise: ${promise}`}
                  className="min-h-[40px] min-w-[40px] flex items-center justify-center rounded-xl text-[#556163] hover:bg-[#FEF2F2] hover:text-[#991B1B] transition-colors shrink-0"
                >
                  <X className="h-4 w-4" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* Always-visible sticky bottom action bar with live count */}
      <div className="fixed bottom-0 left-0 right-0 z-20 border-t border-[#E9DFD3] bg-[#FBF7F2]/95 backdrop-blur-md no-print">
        <div className="mx-auto max-w-4xl px-4 sm:px-6 py-3 flex items-center justify-between gap-4">
          <div className="min-w-0">
            <p className="text-sm sm:text-base font-semibold text-[#1A2426] tabular-nums truncate">
              {totalSelected === 0
                ? '0 promises selected'
                : `${totalSelected} ${totalSelected === 1 ? 'promise' : 'promises'} selected`}
            </p>
            <p className="hidden sm:block text-xs text-[#556163]">
              {totalSelected === 0
                ? 'Tap at least one card above to continue.'
                : `You can add up to ${MAX_PROMISES} promises.`}
            </p>
          </div>

          <button
            type="button"
            disabled={totalSelected === 0}
            onClick={onNext}
            className="min-h-[48px] px-6 sm:px-8 rounded-2xl bg-gradient-to-r from-[#0D4F5C] to-[#136574] text-white font-semibold text-sm sm:text-base flex items-center justify-center gap-2 shadow-[0_8px_20px_-8px_rgba(13,79,92,0.5)] hover:from-[#0A3D47] hover:to-[#0D4F5C] disabled:from-[#C7BEB2] disabled:to-[#C7BEB2] disabled:shadow-none disabled:cursor-not-allowed transition-all whitespace-nowrap shrink-0"
          >
            <span>Continue</span>
            <ArrowRight className="h-4 w-4 sm:h-5 sm:w-5" aria-hidden="true" />
          </button>
        </div>
      </div>
    </section>
  );
}
