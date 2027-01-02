import { useRef, useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Calendar,
  FileText,
  FlaskConical,
  Loader2,
  ShieldCheck,
  Upload,
} from 'lucide-react';
import { extractTextFromPdf } from '../lib/pdfReader';
import type { PdfExtractionResult } from '../lib/pdfReader';
import { MAX_POLICY_CHARS } from '../types';

interface StepUploadProps {
  fileName: string;
  pageCount: number;
  extractedChars: number;
  receivedDate: string;
  isSample: boolean;
  onReceivedDateChange: (date: string) => void;
  onPdfExtracted: (result: PdfExtractionResult) => void;
  onTrySample: () => void;
  onBack: () => void;
  onNext: () => void;
}

function getTodayIso(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function StepUpload({
  fileName,
  pageCount,
  extractedChars,
  receivedDate,
  isSample,
  onReceivedDateChange,
  onPdfExtracted,
  onTrySample,
  onBack,
  onNext,
}: StepUploadProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [isReading, setIsReading] = useState(false);
  const [error, setError] = useState('');

  const todayIso = getTodayIso();
  const canContinue = Boolean(fileName && receivedDate && !isReading);
  const isOverLimit = extractedChars > MAX_POLICY_CHARS;

  async function processFile(file: File | undefined) {
    if (!file) return;
    setError('');
    setIsReading(true);
    try {
      const result = await extractTextFromPdf(file);
      onPdfExtracted(result);
    } catch (err) {
      const message =
        err instanceof Error
          ? err.message
          : 'Could not read this PDF. Please try another file.';
      setError(message);
    } finally {
      setIsReading(false);
      if (inputRef.current) {
        inputRef.current.value = '';
      }
    }
  }

  function handleDrop(e: React.DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    void processFile(file);
  }

  return (
    <section className="step-enter mx-auto max-w-2xl">
      <div className="mb-7">
        <p className="text-sm font-semibold text-[#B8472F] mb-1.5">
          Step 2 of 5
        </p>
        <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight text-[#1A2426] leading-tight">
          Upload your policy PDF
        </h1>
        <p className="mt-2.5 text-base sm:text-lg text-[#556163] leading-relaxed">
          Your PDF is read inside your own phone or computer. It is not uploaded anywhere yet.
        </p>
      </div>

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        className={`rounded-3xl border-2 border-dashed p-7 sm:p-10 text-center transition-all ${
          isDragging
            ? 'border-[#0D4F5C] bg-[#EDF6F7]'
            : fileName
              ? 'border-[#166534]/40 bg-gradient-to-br from-[#F0FDF4] to-white'
              : 'border-[#D5C9BC] bg-gradient-to-br from-white to-[#FFFBF6] hover:border-[#0D4F5C]/55'
        }`}
      >
        <input
          ref={inputRef}
          id="policy-pdf-input"
          type="file"
          accept=".pdf,application/pdf"
          className="sr-only"
          onChange={(e) => void processFile(e.target.files?.[0])}
        />

        {isReading ? (
          <div className="py-4 flex flex-col items-center gap-3">
            <Loader2 className="h-9 w-9 text-[#0D4F5C] animate-spin" aria-hidden="true" />
            <p className="text-base font-semibold text-[#1A2426]">
              Reading pages in your browser...
            </p>
            <p className="text-sm text-[#556163]">
              This stays on your device. Please wait a few seconds.
            </p>
          </div>
        ) : fileName ? (
          <div className="flex flex-col items-center gap-3">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-[#166534]/12 text-[#166534]">
              <FileText className="h-7 w-7" aria-hidden="true" />
            </div>
            <div>
              <p className="text-base font-semibold text-[#1A2426] break-all">
                {fileName}
              </p>
              <p className="mt-1 text-sm text-[#556163] tabular-nums">
                {isSample ? 'SAMPLE · ' : ''}
                {pageCount} {pageCount === 1 ? 'page' : 'pages'} read · {extractedChars.toLocaleString()} characters
              </p>
            </div>
            <label
              htmlFor="policy-pdf-input"
              className="mt-2 inline-flex min-h-[44px] items-center justify-center px-5 rounded-2xl border border-[#D8CEC2] bg-white text-sm font-semibold text-[#1A2426] hover:bg-[#FBF7F2] transition-colors"
            >
              Choose a different PDF
            </label>
          </div>
        ) : (
          <div className="flex flex-col items-center gap-3">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-[#0D4F5C]/12 to-[#E06D53]/12 text-[#0D4F5C]">
              <Upload className="h-7 w-7" aria-hidden="true" />
            </div>
            <div>
              <p className="text-base sm:text-lg font-semibold text-[#1A2426]">
                Select your health policy PDF
              </p>
              <p className="mt-1 text-sm text-[#556163]">
                Text-based PDF only (max 15 MB). Scanned photo PDFs are not supported yet.
              </p>
            </div>
            <div className="mt-3 flex flex-col sm:flex-row items-center gap-3">
              <label
                htmlFor="policy-pdf-input"
                className="w-full sm:w-auto inline-flex min-h-[50px] items-center justify-center px-7 rounded-2xl bg-gradient-to-r from-[#0D4F5C] to-[#136574] text-white text-base font-semibold shadow-[0_8px_20px_-8px_rgba(13,79,92,0.5)] hover:from-[#0A3D47] hover:to-[#0D4F5C] transition-all"
              >
                Choose PDF file
              </label>

              <button
                type="button"
                onClick={onTrySample}
                className="w-full sm:w-auto inline-flex min-h-[50px] items-center justify-center gap-2 px-5 rounded-2xl border border-[#E06D53]/45 bg-[#FFF6F3] text-[#B8472F] text-sm sm:text-base font-semibold hover:bg-[#FDEAE3] transition-colors whitespace-nowrap"
              >
                <FlaskConical className="h-4 w-4" aria-hidden="true" />
                <span>Try with a sample policy</span>
              </button>
            </div>
          </div>
        )}
      </div>

      {isOverLimit && (
        <div
          role="status"
          className="mt-4 flex items-start gap-3 rounded-2xl border border-[#FDE68A] bg-[#FFFBEB] p-4 text-sm text-[#92400E]"
        >
          <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" aria-hidden="true" />
          <p className="leading-relaxed">
            This policy has {extractedChars.toLocaleString()} characters, which is longer than our{' '}
            {MAX_POLICY_CHARS.toLocaleString()}-character limit. In the next step, we will keep the first{' '}
            {MAX_POLICY_CHARS.toLocaleString()} characters (usually all main policy wording) and you can edit it before sending.
          </p>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="mt-4 flex items-start gap-3 rounded-2xl border border-[#FECACA] bg-[#FEF2F2] p-4 text-sm text-[#991B1B]"
        >
          <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" aria-hidden="true" />
          <p className="leading-relaxed font-medium">{error}</p>
        </div>
      )}

      <div className="mt-6 rounded-3xl border border-[#E9DFD3] bg-white p-5 sm:p-6 shadow-[0_10px_30px_-24px_rgba(26,36,38,0.18)]">
        <label
          htmlFor="received-date-input"
          className="flex items-center gap-2 text-base font-semibold text-[#1A2426]"
        >
          <Calendar className="h-4 w-4 text-[#E06D53]" aria-hidden="true" />
          <span>When did you receive this policy document?</span>
        </label>
        <p className="mt-1.5 text-sm text-[#556163] leading-relaxed">
          Check the email or courier date. We use this to count your 30-day free-look period.
        </p>
        <input
          id="received-date-input"
          type="date"
          max={todayIso}
          value={receivedDate}
          onChange={(e) => onReceivedDateChange(e.target.value)}
          className="mt-4 block w-full sm:w-auto min-w-[220px] min-h-[50px] rounded-2xl border border-[#D8CEC2] bg-[#FBF7F2] px-4 text-base text-[#1A2426] tabular-nums focus:border-[#0D4F5C] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0D4F5C]/20"
        />
      </div>

      <div className="mt-5 flex items-start gap-2.5 text-sm text-[#556163]">
        <ShieldCheck className="h-5 w-5 text-[#0D4F5C] shrink-0 mt-0.5" aria-hidden="true" />
        <p className="leading-relaxed">
          Next, we will automatically hide personal details like your name, phone number, email, PAN, Aadhaar-like numbers, date of birth, and address inside your browser so you can check them first.
        </p>
      </div>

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
          disabled={!canContinue}
          onClick={onNext}
          className="w-full sm:w-auto min-h-[52px] px-8 rounded-2xl bg-gradient-to-r from-[#0D4F5C] to-[#136574] text-white font-semibold text-base flex items-center justify-center gap-2 shadow-[0_8px_20px_-8px_rgba(13,79,92,0.5)] hover:from-[#0A3D47] hover:to-[#0D4F5C] disabled:from-[#C7BEB2] disabled:to-[#C7BEB2] disabled:shadow-none disabled:cursor-not-allowed transition-all whitespace-nowrap shrink-0"
        >
          <span>Next: Check before sending</span>
          <ArrowRight className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>
    </section>
  );
}
