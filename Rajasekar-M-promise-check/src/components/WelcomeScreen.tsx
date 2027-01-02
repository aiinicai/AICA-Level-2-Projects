import {
  ArrowRight,
  CheckSquare,
  FileSearch,
  FileUp,
  FlaskConical,
  ShieldCheck,
} from 'lucide-react';

interface WelcomeScreenProps {
  onStart: () => void;
  onTrySample: () => void;
}

const THREE_STEPS = [
  {
    number: '1',
    title: 'Tell us what you heard',
    description: 'Tick the promises made to you when you bought the policy.',
    Icon: CheckSquare,
  },
  {
    number: '2',
    title: 'Upload your policy',
    description: 'We read it inside your device and hide your personal details first.',
    Icon: FileUp,
  },
  {
    number: '3',
    title: 'See the truth',
    description: 'Get simple verdicts with exact quotes and page numbers from your PDF.',
    Icon: FileSearch,
  },
];

export function WelcomeScreen({ onStart, onTrySample }: WelcomeScreenProps) {
  return (
    <section className="step-enter mx-auto max-w-4xl py-4 sm:py-10">
      {/* Main warm hero card */}
      <div className="relative overflow-hidden rounded-[2rem] border border-[#E9DFD3] bg-gradient-to-br from-[#FFFFFF] via-[#FFFDF9] to-[#FDF2EC] px-6 py-10 sm:px-12 sm:py-14 shadow-[0_18px_50px_-30px_rgba(13,79,92,0.22)]">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-gradient-to-br from-[#0D4F5C]/10 to-[#E06D53]/12 blur-2xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 -left-20 h-64 w-64 rounded-full bg-gradient-to-tr from-[#E06D53]/12 to-[#0D4F5C]/8 blur-2xl"
        />

        <div className="relative mx-auto max-w-2xl text-center">
          <p className="font-sans text-sm font-semibold tracking-wide text-[#0D4F5C]">
            Promise Check
          </p>

          <h1 className="mt-4 text-3xl sm:text-5xl font-semibold tracking-tight text-[#1A2426] leading-[1.12]">
            Were you promised more than your policy gives?
          </h1>

          <p className="mt-5 text-base sm:text-lg text-[#4E5A5C] leading-relaxed">
            Most Indian health policies give you a 30-day free-look period to read the fine print and cancel if it is not what you expected.
          </p>

          <div className="mt-8 flex flex-col sm:flex-row items-stretch sm:items-center justify-center gap-3.5">
            <button
              type="button"
              onClick={onStart}
              className="min-h-[56px] px-8 rounded-2xl bg-gradient-to-r from-[#0D4F5C] to-[#136574] text-white font-semibold text-base sm:text-lg inline-flex items-center justify-center gap-2.5 shadow-[0_10px_24px_-10px_rgba(13,79,92,0.55)] hover:from-[#0A3D47] hover:to-[#0D4F5C] active:scale-[0.99] transition-all whitespace-nowrap shrink-0"
            >
              <span>Check my policy</span>
              <ArrowRight className="h-5 w-5" aria-hidden="true" />
            </button>

            <button
              type="button"
              onClick={onTrySample}
              className="min-h-[56px] px-6 rounded-2xl border border-[#E06D53]/45 bg-[#FFF6F3] text-[#B8472F] font-semibold text-base inline-flex items-center justify-center gap-2 hover:bg-[#FDEAE3] hover:border-[#E06D53]/70 active:scale-[0.99] transition-all whitespace-nowrap shrink-0"
            >
              <FlaskConical className="h-4 w-4" aria-hidden="true" />
              <span>Try with a sample policy</span>
            </button>
          </div>

          <p className="mt-5 inline-flex items-center justify-center gap-2 text-xs sm:text-sm text-[#5A6567]">
            <ShieldCheck className="h-4 w-4 text-[#0D4F5C] shrink-0" aria-hidden="true" />
            <span>No login, no account, and we never save or store your policy.</span>
          </p>
        </div>
      </div>

      {/* Three small friendly cards */}
      <div className="mt-6 sm:mt-8 grid grid-cols-1 md:grid-cols-3 gap-4">
        {THREE_STEPS.map((item) => {
          const Icon = item.Icon;
          return (
            <div
              key={item.number}
              className="rounded-3xl border border-[#EAE0D5] bg-white/95 p-6 shadow-[0_10px_30px_-24px_rgba(26,36,38,0.2)] flex flex-col"
            >
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-[#0D4F5C]/12 to-[#E06D53]/12 text-[#0D4F5C]">
                <Icon className="h-6 w-6" aria-hidden="true" />
              </div>
              <h2 className="mt-4 font-sans text-lg font-semibold text-[#1A2426] leading-snug">
                {item.title}
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-[#556163]">
                {item.description}
              </p>
            </div>
          );
        })}
      </div>
    </section>
  );
}
