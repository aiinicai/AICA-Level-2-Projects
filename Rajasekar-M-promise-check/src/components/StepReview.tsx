import { useRef, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  Check,
  EyeOff,
  SearchCheck,
} from 'lucide-react';
import { formatMaskingSummary } from '../lib/masking';
import { AnalyzingState } from './AnalyzingState';
import type { MaskingSummary } from '../types';
import { MAX_POLICY_CHARS, MIN_POLICY_CHARS } from '../types';

interface StepReviewProps {
  maskedText: string;
  maskingSummary: MaskingSummary;
  wasTruncated: boolean;
  consent: boolean;
  isAnalyzing: boolean;
  analyzeError: string;
  promiseCount: number;
  isSample: boolean;
  onMaskedTextChange: (text: string) => void;
  onConsentChange: (checked: boolean) => void;
  onBack: () => void;
  onAnalyze: () => void;
}

export function StepReview({
  maskedText,
  maskingSummary,
  wasTruncated,
  consent,
  isAnalyzing,
  analyzeError,
  promiseCount,
  isSample,
  onMaskedTextChange,
  onConsentChange,
  onBack,
  onAnalyze,
}: StepReviewProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const [selectionMessage, setSelectionMessage] = useState('');

  if (isAnalyzing) {
    return <AnalyzingState promiseCount={promiseCount} isSample={isSample} />;
  }

  const summaryItems = formatMaskingSummary(maskingSummary);
  const charCount = maskedText.length;
  const isTooLong = charCount > MAX_POLICY_CHARS;
  const isTooShort = maskedText.trim().length < MIN_POLICY_CHARS;
  const canSubmit = consent && !isTooLong && !isTooShort && !isAnalyzing;

  function handleMaskSelection() {
    const el = textareaRef.current;
    if (!el) return;
    const start = el.selectionStart;
    const end = el.selectionEnd;
    if (start === end) {
      setSelectionMessage('First highlight the words you want to hide inside the box below.');
      return;
    }
    const next = `${maskedText.slice(0, start)}[HIDDEN]${maskedText.slice(end)}`;
    onMaskedTextChange(next);
    setSelectionMessage('Selected text replaced with [HIDDEN].');
    requestAnimationFrame(() => {
      el.focus();
      el.setSelectionRange(start, start + '[HIDDEN]'.length);
    });
  }

  return (
    <section className="step-enter mx-auto max-w-3xl">
      <div className="mb-6">
        <p className="text-sm font-semibold text-[#B8472F] mb-1.5">
          Step 3 of 5
        </p>
        <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight text-[#1A2426] leading-tight">
          Check before sending
        </h1>
        <p className="mt-2.5 text-base sm:text-lg text-[#556163] leading-relaxed">
          We tried to hide personal details inside your browser. Read through the box below and edit or hide anything we missed.
        </p>
      </div>

      <div className="mb-5 rounded-2xl border border-[#F2C9A8] bg-[#FFF6EC] p-4 flex items-start gap-3">
        <AlertTriangle className="h-5 w-5 text-[#B45309] shrink-0 mt-0.5" aria-hidden="true" />
        <div className="text-sm sm:text-[15px] text-[#78350F] leading-relaxed">
          <p className="font-semibold">
            This masked text will be sent to Google&apos;s Gemini AI. Masking may not catch everything.
          </p>
          <p className="mt-1">
            We do not save or log your policy text on our server.
          </p>
        </div>
      </div>

      <div className="rounded-3xl border border-[#E9DFD3] bg-white overflow-hidden shadow-[0_12px_32px_-24px_rgba(26,36,38,0.2)]">
        <div className="border-b border-[#EFE7DC] px-4 sm:px-5 py-3.5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 bg-[#FBF7F2]">
          <div className="text-sm text-[#556163]">
            {summaryItems.length > 0 ? (
              <span>
                <strong className="font-semibold text-[#1A2426]">Automatically hidden:</strong>{' '}
                {summaryItems.join(' · ')}
              </span>
            ) : (
              <span>No obvious personal details were automatically matched. Please scan manually.</span>
            )}
          </div>
          <button
            type="button"
            onClick={handleMaskSelection}
            className="min-h-[40px] px-3.5 rounded-xl border border-[#D8CEC2] bg-white text-xs sm:text-sm font-semibold text-[#1A2426] inline-flex items-center justify-center gap-1.5 hover:bg-[#F5EEE6] transition-colors whitespace-nowrap shrink-0"
          >
            <EyeOff className="h-4 w-4 text-[#0D4F5C]" aria-hidden="true" />
            Hide selected text
          </button>
        </div>

        <div className="p-4 sm:p-5">
          {selectionMessage && (
            <p className="mb-3 text-xs sm:text-sm font-medium text-[#0D4F5C]">
              {selectionMessage}
            </p>
          )}

          <label htmlFor="masked-policy-textarea" className="sr-only">
            Editable masked policy text
          </label>
          <textarea
            ref={textareaRef}
            id="masked-policy-textarea"
            value={maskedText}
            onChange={(e) => {
              onMaskedTextChange(e.target.value);
              if (selectionMessage) setSelectionMessage('');
            }}
            spellCheck={false}
            rows={14}
            className="w-full rounded-2xl border border-[#D8CEC2] bg-[#FCF9F4] p-4 font-mono text-xs sm:text-sm leading-relaxed text-[#1A2426] focus:border-[#0D4F5C] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0D4F5C]/20 resize-y"
          />

          <div className="mt-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 text-xs sm:text-sm text-[#556163]">
            <span>
              Keep the <span className="font-mono text-[#1A2426]">[[PAGE N]]</span> lines so we can show accurate page numbers.
            </span>
            <span
              className={`tabular-nums font-medium whitespace-nowrap ${
                isTooLong ? 'text-[#991B1B]' : 'text-[#556163]'
              }`}
            >
              {charCount.toLocaleString()} / {MAX_POLICY_CHARS.toLocaleString()} characters
            </span>
          </div>

          {wasTruncated && (
            <p className="mt-2.5 text-xs sm:text-sm text-[#92400E]">
              Note: Only the first {MAX_POLICY_CHARS.toLocaleString()} characters of your PDF were kept so it fits within our reading limit.
            </p>
          )}
          {isTooLong && (
            <p role="alert" className="mt-2.5 text-sm font-medium text-[#991B1B]">
              This text is over the {MAX_POLICY_CHARS.toLocaleString()} character limit. Please delete extra pages (like hospital lists) before continuing.
            </p>
          )}
          {isTooShort && (
            <p role="alert" className="mt-2.5 text-sm font-medium text-[#991B1B]">
              There is too little text left to check. Please go back and upload your policy PDF again.
            </p>
          )}
        </div>
      </div>

      <div className="mt-6 rounded-3xl border border-[#E9DFD3] bg-white p-4 sm:p-5">
        <button
          type="button"
          role="checkbox"
          aria-checked={consent}
          onClick={() => onConsentChange(!consent)}
          className="w-full flex items-start gap-3.5 text-left min-h-[44px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0D4F5C] rounded-xl"
        >
          <span
            aria-hidden="true"
            className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md border-2 transition-colors ${
              consent
                ? 'border-[#0D4F5C] bg-[#0D4F5C] text-white'
                : 'border-[#BFB5A8] bg-white'
            }`}
          >
            {consent && <Check className="h-4 w-4 stroke-[3]" />}
          </span>
          <span className="text-sm sm:text-base text-[#1A2426] leading-snug">
            I have checked the text above, understand that masking may not catch everything, and agree to send this masked text to Google&apos;s Gemini AI to check my policy.
          </span>
        </button>
      </div>

      {analyzeError && (
        <div
          role="alert"
          className="mt-4 flex items-start gap-3 rounded-2xl border border-[#FECACA] bg-[#FEF2F2] p-4 text-sm text-[#991B1B]"
        >
          <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" aria-hidden="true" />
          <p className="leading-relaxed font-medium">{analyzeError}</p>
        </div>
      )}

      <div className="mt-8 flex flex-col-reverse sm:flex-row sm:items-center sm:justify-between gap-3">
        <button
          type="button"
          onClick={onBack}
          className="w-full sm:w-auto min-h-[52px] px-6 rounded-2xl border border-[#D8CEC2] bg-white text-[#1A2426] font-semibold text-base flex items-center justify-center gap-2 hover:bg-[#FBF7F2] transition-colors whitespace-nowrap shrink-0"
        >
          <ArrowLeft className="h-5 w-5" aria-hidden="true" />
          <span>Back</span>
        </button>

        <button
          type="button"
          disabled={!canSubmit}
          onClick={onAnalyze}
          className="w-full sm:w-auto min-h-[54px] px-8 rounded-2xl bg-gradient-to-r from-[#0D4F5C] to-[#136574] text-white font-semibold text-base flex items-center justify-center gap-2 shadow-[0_10px_24px_-10px_rgba(13,79,92,0.55)] hover:from-[#0A3D47] hover:to-[#0D4F5C] disabled:from-[#C7BEB2] disabled:to-[#C7BEB2] disabled:shadow-none disabled:cursor-not-allowed transition-all whitespace-nowrap shrink-0"
        >
          <SearchCheck className="h-5 w-5" aria-hidden="true" />
          <span>Check my policy</span>
        </button>
      </div>
    </section>
  );
}
