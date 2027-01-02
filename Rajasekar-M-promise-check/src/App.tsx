import { useState } from 'react';
import { RotateCcw, ShieldCheck } from 'lucide-react';
import { Footer } from './components/Footer';
import { WelcomeScreen } from './components/WelcomeScreen';
import { SamplePolicyNotice, StepProgressBar } from './components/StepIndicator';
import { StepPromises } from './components/StepPromises';
import { StepUpload } from './components/StepUpload';
import { StepReview } from './components/StepReview';
import { StepResults } from './components/StepResults';
import { StepAct } from './components/StepAct';
import { maskSensitiveDetails } from './lib/masking';
import {
  getSampleReceivedDateIso,
  SAMPLE_FILE_NAME,
  SAMPLE_PAGE_COUNT,
  SAMPLE_POLICY_TEXT,
} from './lib/samplePolicy';
import type { PdfExtractionResult } from './lib/pdfReader';
import type {
  AnalysisResponse,
  HiddenTerm,
  MaskingSummary,
  PromiseResult,
  QaEntry,
  StepNumber,
} from './types';
import { MAX_POLICY_CHARS, PRESET_PROMISES } from './types';

type Screen = 0 | StepNumber;

const EMPTY_SUMMARY: MaskingSummary = {
  names: 0,
  policyNumbers: 0,
  phones: 0,
  emails: 0,
  pan: 0,
  aadhaar: 0,
  datesOfBirth: 0,
  addresses: 0,
};

export default function App() {
  // All policy state lives strictly in browser memory (never persisted or logged).
  const [screen, setScreen] = useState<Screen>(0);
  const [maxReachedStep, setMaxReachedStep] = useState<StepNumber>(1);
  const [isSample, setIsSample] = useState(false);

  // Step 1
  const [selectedPresets, setSelectedPresets] = useState<string[]>([]);
  const [customPromises, setCustomPromises] = useState<string[]>([]);

  // Step 2
  const [fileName, setFileName] = useState('');
  const [pageCount, setPageCount] = useState(0);
  const [extractedChars, setExtractedChars] = useState(0);
  const [receivedDate, setReceivedDate] = useState('');

  // Step 3
  const [maskedText, setMaskedText] = useState('');
  const [maskingSummary, setMaskingSummary] = useState<MaskingSummary>(EMPTY_SUMMARY);
  const [wasTruncated, setWasTruncated] = useState(false);
  const [consent, setConsent] = useState(false);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [analyzeError, setAnalyzeError] = useState('');

  // Step 4
  const [results, setResults] = useState<PromiseResult[]>([]);
  const [hiddenTerms, setHiddenTerms] = useState<HiddenTerm[]>([]);

  // Step 5
  const [qaEntries, setQaEntries] = useState<QaEntry[]>([]);

  const allPromises = [...selectedPresets, ...customPromises];

  function goToStep(step: StepNumber) {
    setScreen(step);
    setMaxReachedStep((prev) => (step > prev ? step : prev));
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function handleReset() {
    setScreen(0);
    setMaxReachedStep(1);
    setIsSample(false);
    setSelectedPresets([]);
    setCustomPromises([]);
    setFileName('');
    setPageCount(0);
    setExtractedChars(0);
    setReceivedDate('');
    setMaskedText('');
    setMaskingSummary(EMPTY_SUMMARY);
    setWasTruncated(false);
    setConsent(false);
    setIsAnalyzing(false);
    setAnalyzeError('');
    setResults([]);
    setHiddenTerms([]);
    setQaEntries([]);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function handleTogglePreset(promise: string) {
    setSelectedPresets((prev) =>
      prev.includes(promise)
        ? prev.filter((item) => item !== promise)
        : [...prev, promise]
    );
  }

  function handleAddCustom(promise: string) {
    setCustomPromises((prev) => [...prev, promise]);
  }

  function handleRemoveCustom(index: number) {
    setCustomPromises((prev) => prev.filter((_, i) => i !== index));
  }

  function handlePdfExtracted(result: PdfExtractionResult) {
    setIsSample(false);
    setFileName(result.fileName);
    setPageCount(result.pageCount);
    setExtractedChars(result.extractedChars);

    // Mask strictly inside the browser before displaying in Step 3.
    const truncated = result.text.length > MAX_POLICY_CHARS;
    const textToMask = truncated ? result.text.slice(0, MAX_POLICY_CHARS) : result.text;
    const masked = maskSensitiveDetails(textToMask);

    setMaskedText(masked.maskedText);
    setMaskingSummary(masked.summary);
    setWasTruncated(truncated);
    setConsent(false);
    setAnalyzeError('');
    setResults([]);
    setHiddenTerms([]);
    setQaEntries([]);
  }

  function handleTrySample() {
    // Runs the fictitious SAMPLE policy through the exact same masking pipeline.
    const masked = maskSensitiveDetails(SAMPLE_POLICY_TEXT);
    const promisesToUse =
      selectedPresets.length > 0 || customPromises.length > 0
        ? selectedPresets
        : [...PRESET_PROMISES];

    setIsSample(true);
    setSelectedPresets(promisesToUse);
    setFileName(SAMPLE_FILE_NAME);
    setPageCount(SAMPLE_PAGE_COUNT);
    setExtractedChars(SAMPLE_POLICY_TEXT.length);
    setReceivedDate(getSampleReceivedDateIso());
    setMaskedText(masked.maskedText);
    setMaskingSummary(masked.summary);
    setWasTruncated(false);
    setConsent(false);
    setAnalyzeError('');
    setResults([]);
    setHiddenTerms([]);
    setQaEntries([]);
    setMaxReachedStep(3);
    setScreen(3);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function handleExitSample() {
    setIsSample(false);
    setFileName('');
    setPageCount(0);
    setExtractedChars(0);
    setReceivedDate('');
    setMaskedText('');
    setMaskingSummary(EMPTY_SUMMARY);
    setWasTruncated(false);
    setConsent(false);
    setAnalyzeError('');
    setResults([]);
    setHiddenTerms([]);
    setQaEntries([]);
    setMaxReachedStep(2);
    setScreen(2);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  async function handleAnalyze() {
    if (!consent || allPromises.length === 0) return;

    setAnalyzeError('');
    setIsAnalyzing(true);
    window.scrollTo({ top: 0, behavior: 'smooth' });

    try {
      const response = await fetch('/api/analyze', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          promises: allPromises,
          policyText: maskedText,
          consent: true,
        }),
      });

      const data = (await response.json().catch(() => ({}))) as Partial<AnalysisResponse> & {
        error?: string;
      };

      if (!response.ok) {
        throw new Error(
          data.error || 'We could not finish checking your policy. Please try again.'
        );
      }

      if (!Array.isArray(data.results)) {
        throw new Error('Received an unexpected reply. Please try again.');
      }

      setResults(data.results);
      setHiddenTerms(Array.isArray(data.hiddenTerms) ? data.hiddenTerms : []);
      setQaEntries([]);
      goToStep(4);
    } catch (err) {
      setAnalyzeError(
        err instanceof Error
          ? err.message
          : 'Could not reach the server. Please check your connection and try again.'
      );
    } finally {
      setIsAnalyzing(false);
    }
  }

  return (
    <div className="min-h-screen flex flex-col text-[#1A2426]">
      <header className="sticky top-0 z-30 h-[52px] border-b border-[#E9DFD3] bg-[#FBF7F2]/90 backdrop-blur-md no-print">
        <div className="mx-auto flex h-full max-w-5xl items-center justify-between gap-4 px-4 sm:px-6">
          <button
            type="button"
            onClick={() => setScreen(0)}
            className="inline-flex items-center gap-2 font-display text-lg sm:text-xl font-semibold tracking-tight text-[#0D4F5C] whitespace-nowrap shrink-0"
          >
            <ShieldCheck className="h-5 w-5 text-[#E06D53]" aria-hidden="true" />
            <span>Promise Check</span>
          </button>

          <div className="shrink-0">
            {screen > 0 && (
              <button
                type="button"
                onClick={handleReset}
                className="min-h-[36px] px-3 rounded-xl text-sm font-medium text-[#556163] inline-flex items-center gap-1.5 hover:bg-[#F1E7DB] hover:text-[#1A2426] transition-colors whitespace-nowrap shrink-0"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Start over</span>
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="flex-1 w-full px-4 sm:px-6 py-6 sm:py-10">
        <div className="mx-auto max-w-5xl">
          {screen === 0 && (
            <WelcomeScreen
              onStart={() => goToStep(1)}
              onTrySample={handleTrySample}
            />
          )}

          {screen > 0 && (
            <>
              <StepProgressBar
                currentStep={screen as StepNumber}
                maxReachedStep={maxReachedStep}
                onSelectStep={goToStep}
              />

              {isSample && screen >= 2 && (
                <SamplePolicyNotice onExitSample={handleExitSample} />
              )}
            </>
          )}

          {screen === 1 && (
            <StepPromises
              selectedPresets={selectedPresets}
              customPromises={customPromises}
              onTogglePreset={handleTogglePreset}
              onAddCustom={handleAddCustom}
              onRemoveCustom={handleRemoveCustom}
              onNext={() => goToStep(2)}
            />
          )}

          {screen === 2 && (
            <StepUpload
              fileName={fileName}
              pageCount={pageCount}
              extractedChars={extractedChars}
              receivedDate={receivedDate}
              isSample={isSample}
              onReceivedDateChange={setReceivedDate}
              onPdfExtracted={handlePdfExtracted}
              onTrySample={handleTrySample}
              onBack={() => goToStep(1)}
              onNext={() => goToStep(3)}
            />
          )}

          {screen === 3 && (
            <StepReview
              maskedText={maskedText}
              maskingSummary={maskingSummary}
              wasTruncated={wasTruncated}
              consent={consent}
              isAnalyzing={isAnalyzing}
              analyzeError={analyzeError}
              promiseCount={allPromises.length}
              isSample={isSample}
              onMaskedTextChange={setMaskedText}
              onConsentChange={setConsent}
              onBack={() => goToStep(2)}
              onAnalyze={() => void handleAnalyze()}
            />
          )}

          {screen === 4 && (
            <StepResults
              receivedDate={receivedDate}
              results={results}
              hiddenTerms={hiddenTerms}
              isSample={isSample}
              onBackToReview={() => goToStep(3)}
              onNext={() => goToStep(5)}
            />
          )}

          {screen === 5 && (
            <StepAct
              maskedText={maskedText}
              consent={consent}
              receivedDate={receivedDate}
              results={results}
              hiddenTerms={hiddenTerms}
              qaEntries={qaEntries}
              isSample={isSample}
              onAddQaEntry={(entry) => setQaEntries((prev) => [entry, ...prev])}
              onBackToResults={() => goToStep(4)}
              onFinish={handleReset}
            />
          )}
        </div>
      </main>

      <Footer />
    </div>
  );
}
