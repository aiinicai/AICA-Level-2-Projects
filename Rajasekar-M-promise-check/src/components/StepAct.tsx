import { useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  Check,
  Copy,
  Download,
  FileSignature,
  Home,
  Loader2,
  MessageSquareText,
  Printer,
  Send,
} from 'lucide-react';
import {
  buildFreeLookLetterDraft,
  buildQuestionsForInsurer,
  calculateFreeLookStatus,
} from '../lib/freeLook';
import type { HiddenTerm, PromiseResult, QaEntry } from '../types';
import { MAX_QUESTION_CHARS } from '../types';

interface StepActProps {
  maskedText: string;
  consent: boolean;
  receivedDate: string;
  results: PromiseResult[];
  hiddenTerms: HiddenTerm[];
  qaEntries: QaEntry[];
  isSample: boolean;
  onAddQaEntry: (entry: QaEntry) => void;
  onBackToResults: () => void;
  onFinish: () => void;
}

type ActiveTool = 'none' | 'questions' | 'letter';

const EXAMPLE_QUESTIONS = [
  'What is the room rent limit?',
  'Is day-care treatment covered?',
  'Is there any co-payment for senior citizens?',
];

export function StepAct({
  maskedText,
  consent,
  receivedDate,
  results,
  hiddenTerms,
  qaEntries,
  isSample,
  onAddQaEntry,
  onBackToResults,
  onFinish,
}: StepActProps) {
  const [question, setQuestion] = useState('');
  const [isAsking, setIsAsking] = useState(false);
  const [askError, setAskError] = useState('');
  const [activeTool, setActiveTool] = useState<ActiveTool>('none');
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const freeLook = calculateFreeLookStatus(receivedDate);
  const questionsList = buildQuestionsForInsurer(results, hiddenTerms);
  const letterDraft = buildFreeLookLetterDraft({
    receivedDateFormatted: freeLook?.receivedDateFormatted,
    itemsToReference: results,
  });

  async function submitQuestion(textToAsk: string) {
    const trimmed = textToAsk.trim();
    if (!trimmed) {
      setAskError('Please type a question first.');
      return;
    }
    if (trimmed.length > MAX_QUESTION_CHARS) {
      setAskError(`Please keep your question under ${MAX_QUESTION_CHARS} characters.`);
      return;
    }
    setAskError('');
    setIsAsking(true);

    try {
      const response = await fetch('/api/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question: trimmed,
          policyText: maskedText,
          consent,
        }),
      });

      const data = (await response.json().catch(() => ({}))) as {
        error?: string;
        found?: boolean;
        answer?: string;
        quote?: string;
        clauseNumber?: string;
        pageNumber?: number | null;
        quoteVerified?: boolean;
      };

      if (!response.ok) {
        throw new Error(data.error || 'Could not answer your question right now. Please try again.');
      }

      onAddQaEntry({
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        question: trimmed,
        found: Boolean(data.found),
        answer:
          typeof data.answer === 'string' && data.answer.trim()
            ? data.answer.trim()
            : 'Your policy document does not clearly say this.',
        quote: typeof data.quote === 'string' ? data.quote : '',
        clauseNumber:
          typeof data.clauseNumber === 'string' && data.clauseNumber.trim()
            ? data.clauseNumber.trim()
            : 'Not stated',
        pageNumber:
          typeof data.pageNumber === 'number' && Number.isFinite(data.pageNumber)
            ? data.pageNumber
            : null,
        quoteVerified: Boolean(data.quoteVerified),
      });
      setQuestion('');
    } catch (err) {
      setAskError(
        err instanceof Error
          ? err.message
          : 'Could not reach the server. Please check your connection and try again.'
      );
    } finally {
      setIsAsking(false);
    }
  }

  function handleFormSubmit(e: React.FormEvent) {
    e.preventDefault();
    void submitQuestion(question);
  }

  async function copyText(text: string, id: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      setTimeout(() => setCopiedId((prev) => (prev === id ? null : prev)), 2200);
    } catch {
      setAskError('Could not copy automatically. Please select the text and copy it manually.');
    }
  }

  function downloadTextFile(filename: string, content: string) {
    const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  }

  return (
    <section className="step-enter mx-auto max-w-4xl">
      <div className="mb-7 no-print">
        <p className="text-sm font-semibold text-[#B8472F] mb-1.5">
          Step 5 of 5{isSample ? ' · SAMPLE POLICY' : ''}
        </p>
        <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight text-[#1A2426] leading-tight">
          Ask questions and take action
        </h1>
        <p className="mt-2.5 text-base sm:text-lg text-[#556163] leading-relaxed">
          Every answer below is checked strictly against your uploaded policy text with a verified quote.
        </p>
      </div>

      {/* Follow-up Question Box */}
      <div className="rounded-3xl border border-[#E9DFD3] bg-white p-5 sm:p-6 shadow-[0_12px_32px_-24px_rgba(26,36,38,0.2)] no-print">
        <h2 className="font-sans text-lg font-semibold text-[#1A2426]">
          Ask a follow-up question
        </h2>
        <p className="mt-1 text-sm text-[#556163]">
          Write in everyday English. If the policy does not say, we will tell you clearly.
        </p>

        <form onSubmit={handleFormSubmit} className="mt-4 flex flex-col sm:flex-row gap-3">
          <label htmlFor="follow-up-question" className="sr-only">
            Ask a follow-up question about your policy
          </label>
          <input
            id="follow-up-question"
            type="text"
            value={question}
            maxLength={MAX_QUESTION_CHARS}
            disabled={isAsking}
            onChange={(e) => {
              setQuestion(e.target.value);
              if (askError) setAskError('');
            }}
            placeholder="e.g. Are ambulance charges covered?"
            className="flex-1 min-h-[52px] rounded-2xl border border-[#D8CEC2] bg-[#FBF7F2] px-4 text-base text-[#1A2426] placeholder:text-[#8A8279] focus:border-[#0D4F5C] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#0D4F5C]/20 disabled:opacity-60"
          />
          <button
            type="submit"
            disabled={isAsking || !question.trim()}
            className="min-h-[52px] px-6 rounded-2xl bg-gradient-to-r from-[#0D4F5C] to-[#136574] text-white font-semibold text-base flex items-center justify-center gap-2 hover:from-[#0A3D47] hover:to-[#0D4F5C] disabled:from-[#C7BEB2] disabled:to-[#C7BEB2] disabled:cursor-not-allowed transition-all whitespace-nowrap shrink-0"
          >
            {isAsking ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                <span>Checking...</span>
              </>
            ) : (
              <>
                <Send className="h-4 w-4" aria-hidden="true" />
                <span>Ask policy</span>
              </>
            )}
          </button>
        </form>

        <div className="mt-3 flex flex-wrap gap-2">
          {EXAMPLE_QUESTIONS.map((example) => (
            <button
              key={example}
              type="button"
              disabled={isAsking}
              onClick={() => void submitQuestion(example)}
              className="min-h-[38px] px-3.5 rounded-xl border border-[#E9DFD3] bg-[#FBF7F2] text-xs sm:text-sm font-medium text-[#2F3B3D] hover:border-[#0D4F5C]/40 hover:bg-[#EDF6F7] transition-colors"
            >
              {example}
            </button>
          ))}
        </div>

        {askError && (
          <div
            role="alert"
            className="mt-4 flex items-start gap-2.5 rounded-2xl border border-[#FECACA] bg-[#FEF2F2] p-3.5 text-sm text-[#991B1B]"
          >
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
            <p className="font-medium">{askError}</p>
          </div>
        )}

        {qaEntries.length > 0 && (
          <div className="mt-6 space-y-4 border-t border-[#EFE7DC] pt-5">
            {qaEntries.map((entry) => {
              const refParts: string[] = [];
              if (entry.clauseNumber && entry.clauseNumber !== 'Not stated') {
                refParts.push(`Clause ${entry.clauseNumber}`);
              }
              if (entry.pageNumber !== null) {
                refParts.push(`Page ${entry.pageNumber}`);
              }

              return (
                <article
                  key={entry.id}
                  className="rounded-2xl border border-[#E9DFD3] bg-[#FBF7F2] p-4 sm:p-5"
                >
                  <p className="text-sm font-semibold text-[#1A2426]">
                    Q: {entry.question}
                  </p>
                  <p className="mt-2 text-[15px] leading-relaxed text-[#2F3B3D]">
                    {entry.answer}
                  </p>

                  {entry.found && entry.quote ? (
                    <div className="mt-3 rounded-xl border border-[#EFE7DC] bg-white p-3.5">
                      <p className="text-xs font-medium text-[#556163] mb-1 tabular-nums">
                        Verified quote
                        {refParts.length > 0 ? ` · ${refParts.join(' · ')}` : ''}
                      </p>
                      <blockquote className="text-xs sm:text-sm leading-relaxed text-[#1A2426] italic">
                        &ldquo;{entry.quote}&rdquo;
                      </blockquote>
                    </div>
                  ) : (
                    <p className="mt-2 text-xs font-medium text-[#475569]">
                      Not confirmed in your uploaded policy text.
                    </p>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </div>

      {/* Action Buttons */}
      <div className="mt-6 grid grid-cols-1 sm:grid-cols-2 gap-4 no-print">
        <button
          type="button"
          onClick={() =>
            setActiveTool((prev) => (prev === 'questions' ? 'none' : 'questions'))
          }
          className={`min-h-[76px] px-5 py-4 rounded-3xl border-2 text-left flex items-center gap-4 transition-all ${
            activeTool === 'questions'
              ? 'border-[#0D4F5C] bg-gradient-to-r from-[#0D4F5C] to-[#136574] text-white shadow-[0_12px_28px_-14px_rgba(13,79,92,0.55)]'
              : 'border-[#E9DFD3] bg-white text-[#1A2426] hover:border-[#0D4F5C]/50'
          }`}
        >
          <div
            className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ${
              activeTool === 'questions'
                ? 'bg-white/15 text-white'
                : 'bg-[#EDF6F7] text-[#0D4F5C]'
            }`}
          >
            <MessageSquareText className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <p className="text-base font-semibold leading-snug">
              Questions to ask the insurer
            </p>
            <p
              className={`mt-0.5 text-xs sm:text-sm ${
                activeTool === 'questions' ? 'text-white/85' : 'text-[#556163]'
              }`}
            >
              Ready-to-send email or phone checklist
            </p>
          </div>
        </button>

        <button
          type="button"
          onClick={() =>
            setActiveTool((prev) => (prev === 'letter' ? 'none' : 'letter'))
          }
          className={`min-h-[76px] px-5 py-4 rounded-3xl border-2 text-left flex items-center gap-4 transition-all ${
            activeTool === 'letter'
              ? 'border-[#E06D53] bg-gradient-to-r from-[#C9553B] to-[#E06D53] text-white shadow-[0_12px_28px_-14px_rgba(201,85,59,0.55)]'
              : 'border-[#E9DFD3] bg-white text-[#1A2426] hover:border-[#E06D53]/60'
          }`}
        >
          <div
            className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl ${
              activeTool === 'letter'
                ? 'bg-white/15 text-white'
                : 'bg-[#FFF4F0] text-[#B8472F]'
            }`}
          >
            <FileSignature className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <p className="text-base font-semibold leading-snug">
              Draft free-look cancellation letter
            </p>
            <p
              className={`mt-0.5 text-xs sm:text-sm ${
                activeTool === 'letter' ? 'text-white/90' : 'text-[#556163]'
              }`}
            >
              Blank template you fill in after download
            </p>
          </div>
        </button>
      </div>

      {/* Tool Panel: Questions to ask the insurer */}
      {activeTool === 'questions' && (
        <div className="mt-6 rounded-3xl border border-[#E9DFD3] bg-white p-5 sm:p-6 shadow-[0_12px_32px_-24px_rgba(26,36,38,0.2)] print-area">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pb-4 border-b border-[#EFE7DC]">
            <div>
              <h2 className="font-sans text-lg font-semibold text-[#1A2426]">
                Questions to ask the insurer
              </h2>
              <p className="text-sm text-[#556163]">
                Ask for answers in writing so you have a clear record.
              </p>
            </div>
            <div className="flex flex-wrap gap-2 no-print">
              <button
                type="button"
                onClick={() =>
                  void copyText(
                    questionsList.map((q, i) => `${i + 1}. ${q}`).join('\n\n'),
                    'questions'
                  )
                }
                className="min-h-[40px] px-3.5 rounded-xl border border-[#D8CEC2] bg-white text-sm font-medium text-[#1A2426] inline-flex items-center gap-1.5 hover:bg-[#FBF7F2]"
              >
                {copiedId === 'questions' ? (
                  <>
                    <Check className="h-4 w-4 text-[#166534]" aria-hidden="true" />
                    <span>Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="h-4 w-4" aria-hidden="true" />
                    <span>Copy all</span>
                  </>
                )}
              </button>
              <button
                type="button"
                onClick={() =>
                  downloadTextFile(
                    'questions-to-ask-insurer.txt',
                    questionsList.map((q, i) => `${i + 1}. ${q}`).join('\n\n')
                  )
                }
                className="min-h-[40px] px-3.5 rounded-xl border border-[#D8CEC2] bg-white text-sm font-medium text-[#1A2426] inline-flex items-center gap-1.5 hover:bg-[#FBF7F2]"
              >
                <Download className="h-4 w-4" aria-hidden="true" />
                <span>Download</span>
              </button>
            </div>
          </div>

          <ol className="mt-4 space-y-3 list-decimal list-inside text-[15px] leading-relaxed text-[#1A2426]">
            {questionsList.map((q, idx) => (
              <li key={idx} className="pl-1">
                {q}
              </li>
            ))}
          </ol>
        </div>
      )}

      {/* Tool Panel: Neutral free-look cancellation letter */}
      {activeTool === 'letter' && (
        <div className="mt-6 rounded-3xl border border-[#E9DFD3] bg-white p-5 sm:p-6 shadow-[0_12px_32px_-24px_rgba(26,36,38,0.2)] print-area">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pb-4 border-b border-[#EFE7DC]">
            <div>
              <h2 className="font-sans text-lg font-semibold text-[#1A2426]">
                Draft free-look cancellation letter
              </h2>
              <p className="text-sm text-[#556163]">
                A neutral template with blanks for your name, policy number, and bank details. Fill them in yourself after downloading.
              </p>
            </div>
            <div className="flex flex-wrap gap-2 no-print">
              <button
                type="button"
                onClick={() => void copyText(letterDraft, 'letter')}
                className="min-h-[40px] px-3.5 rounded-xl border border-[#D8CEC2] bg-white text-sm font-medium text-[#1A2426] inline-flex items-center gap-1.5 hover:bg-[#FBF7F2]"
              >
                {copiedId === 'letter' ? (
                  <>
                    <Check className="h-4 w-4 text-[#166534]" aria-hidden="true" />
                    <span>Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="h-4 w-4" aria-hidden="true" />
                    <span>Copy letter</span>
                  </>
                )}
              </button>
              <button
                type="button"
                onClick={() =>
                  downloadTextFile('free-look-cancellation-letter.txt', letterDraft)
                }
                className="min-h-[40px] px-3.5 rounded-xl bg-gradient-to-r from-[#0D4F5C] to-[#136574] text-white text-sm font-medium inline-flex items-center gap-1.5 hover:from-[#0A3D47] hover:to-[#0D4F5C]"
              >
                <Download className="h-4 w-4" aria-hidden="true" />
                <span>Download .txt</span>
              </button>
              <button
                type="button"
                onClick={() => window.print()}
                className="min-h-[40px] px-3.5 rounded-xl border border-[#D8CEC2] bg-white text-sm font-medium text-[#1A2426] inline-flex items-center gap-1.5 hover:bg-[#FBF7F2]"
              >
                <Printer className="h-4 w-4" aria-hidden="true" />
                <span>Print</span>
              </button>
            </div>
          </div>

          <pre className="mt-4 whitespace-pre-wrap font-sans text-sm leading-relaxed text-[#1A2426] rounded-2xl border border-[#EFE7DC] bg-[#FBF7F2] p-4 sm:p-5">
            {letterDraft}
          </pre>
        </div>
      )}

      <div className="mt-10 pt-6 border-t border-[#E9DFD3] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 no-print">
        <button
          type="button"
          onClick={onBackToResults}
          className="w-full sm:w-auto min-h-[52px] px-6 rounded-2xl border border-[#D8CEC2] bg-white text-[#1A2426] font-semibold text-base flex items-center justify-center gap-2 hover:bg-[#FBF7F2] transition-colors whitespace-nowrap shrink-0"
        >
          <ArrowLeft className="h-5 w-5" aria-hidden="true" />
          <span>Back to results</span>
        </button>

        <button
          type="button"
          onClick={onFinish}
          className="w-full sm:w-auto min-h-[52px] px-7 rounded-2xl bg-gradient-to-r from-[#0D4F5C] to-[#136574] text-white font-semibold text-base flex items-center justify-center gap-2 shadow-[0_10px_24px_-10px_rgba(13,79,92,0.5)] hover:from-[#0A3D47] hover:to-[#0D4F5C] transition-all whitespace-nowrap shrink-0"
        >
          <Home className="h-5 w-5" aria-hidden="true" />
          <span>Finish &amp; return home</span>
        </button>
      </div>
    </section>
  );
}
