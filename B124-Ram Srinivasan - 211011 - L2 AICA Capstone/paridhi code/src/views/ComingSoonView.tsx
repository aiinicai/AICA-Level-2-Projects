import React, { useState } from 'react';
import {
  ArrowRight,
  Bell,
  Check,
  FileScan,
  RefreshCw,
} from 'lucide-react';
import type { NavScreen } from '../types';

interface ComingSoonViewProps {
  onNavigate: (screen: NavScreen) => void;
  onNotify: (message: string, tone?: 'success' | 'info') => void;
}

interface RoadmapFeature {
  id: string;
  number: string;
  title: string;
  stage: 'Coming soon' | 'In design' | 'Planned';
  stageClasses: string;
  accentBg: string;
  accentText: string;
  icon: React.FC<{ className?: string }>;
  summary: string;
  highlights: string[];
  impact: string;
}

const FEATURES: RoadmapFeature[] = [
  {
    id: 'pdf-scanner',
    number: '01',
    title: 'AI Engagement Letter & PDF Scanner',
    stage: 'Coming soon',
    stageClasses: 'bg-[#E3F7F5] text-[#0B6E68] border-[#14A39A]/35',
    accentBg: '#0E1A3A',
    accentText: '#14A39A',
    icon: FileScan,
    summary:
      'Upload scanned PDF or DOCX signed engagement letters—even wet-ink scans—and let Paridhi automatically extract every numbered clause, fee cap, plant location, PBC readiness assumption, and Section 144 exclusion.',
    highlights: [
      'Reads multi-page signed PDFs and Word documents directly into structured clauses',
      'Catches subtle, paraphrased scope drift beyond exact keyword matching',
      'Flags missing standard independence clauses before audit fieldwork begins',
    ],
    impact: 'Cuts engagement onboarding from 30 minutes per client to under 60 seconds.',
  },
  {
    id: 'live-sync',
    number: '02',
    title: 'Live Practice Software & Biometric Sync',
    stage: 'Planned',
    stageClasses: 'bg-[#E8F0FE] text-[#1D4ED8] border-[#2563EB]/30',
    accentBg: '#F4A51C',
    accentText: '#0E1A3A',
    icon: RefreshCw,
    summary:
      'Replace manual CSV uploads with scheduled daily sync from Zoho Books, TallyPrime, Keka, and office biometric punch systems—plus instant real-time Section 144 independence alerts pushed straight to the Engagement Partner.',
    highlights: [
      'Automated nightly ingestion of timesheets, client masters, and Mon–Sat punches',
      'Role-based dashboards for Articles, Managers, and Engagement Partners',
      'Instant escalation alert the moment prohibited non-audit work is logged',
    ],
    impact: 'Catches margin leakage and independence risks on day one instead of week twelve.',
  },
];

export const ComingSoonView: React.FC<ComingSoonViewProps> = ({
  onNavigate,
  onNotify,
}) => {
  const [notifiedIds, setNotifiedIds] = useState<Set<string>>(() => new Set());

  const toggleNotify = (feature: RoadmapFeature) => {
    setNotifiedIds((prev) => {
      const next = new Set(prev);
      if (next.has(feature.id)) {
        next.delete(feature.id);
        onNotify(`Removed early-access reminder for "${feature.title}".`, 'info');
      } else {
        next.add(feature.id);
        onNotify(`Added to early access list for "${feature.title}".`, 'success');
      }
      return next;
    });
  };

  return (
    <div className="space-y-8">
      {/* Color-blocked Roadmap Hero */}
      <section className="rounded-2xl bg-[#0E1A3A] text-white p-6 sm:p-8 flex flex-col lg:flex-row lg:items-center justify-between gap-6">
        <div className="max-w-2xl">
          <div className="inline-flex items-center rounded-full bg-[#14A39A]/20 border border-[#14A39A]/40 px-2.5 py-1 text-[11px] font-semibold text-[#6EE7DE]">
            Product roadmap · Next releases
          </div>
          <h2 className="font-display text-2xl sm:text-3xl font-bold tracking-tight mt-3 leading-tight text-balance">
            Two new guardrails coming to Paridhi
          </h2>
          <p className="text-sm text-slate-300 mt-2.5 leading-relaxed">
            Built from feedback with Indian CA statutory audit teams—expanding into automated PDF engagement letter scanning and daily practice-software sync. The One-Click Scope Addendum &amp; Fee Recovery Drafter is now live inside the Review queue.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 shrink-0">
          <button
            type="button"
            onClick={() => onNavigate('review')}
            className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-lg bg-[#14A39A] hover:bg-[#118C84] text-white text-xs font-bold shadow-sm transition-colors cursor-pointer whitespace-nowrap"
          >
            Open Review queue drafter
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </section>

      {/* 2 Upcoming Feature Cards */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {FEATURES.map((feature) => {
          const Icon = feature.icon;
          const isSaved = notifiedIds.has(feature.id);

          return (
            <article
              key={feature.id}
              className="rounded-2xl bg-white border border-slate-200 overflow-hidden flex flex-col justify-between"
            >
              {/* Color-blocked top band */}
              <div
                className="px-6 py-5 flex items-center justify-between gap-3"
                style={{
                  backgroundColor: feature.accentBg,
                  color: feature.accentText,
                }}
              >
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-xl bg-white/15 flex items-center justify-center shrink-0">
                    <Icon className="w-5 h-5" />
                  </div>
                  <span className="font-display text-2xl font-bold tabular-nums opacity-90">
                    {feature.number}
                  </span>
                </div>
                <span
                  className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold whitespace-nowrap ${feature.stageClasses}`}
                >
                  {feature.stage}
                </span>
              </div>

              {/* Card body */}
              <div className="p-6 flex-1 flex flex-col justify-between">
                <div>
                  <h3 className="font-display text-xl font-bold text-[#0E1A3A] leading-snug">
                    {feature.title}
                  </h3>
                  <p className="text-xs text-slate-600 mt-2.5 leading-relaxed">
                    {feature.summary}
                  </p>

                  <ul className="mt-4 space-y-2 text-xs text-slate-700">
                    {feature.highlights.map((item) => (
                      <li key={item} className="flex items-start gap-2">
                        <Check className="w-3.5 h-3.5 text-[#14A39A] mt-0.5 shrink-0" />
                        <span className="leading-snug">{item}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="mt-6 pt-4 border-t border-slate-100 space-y-3">
                  <div className="rounded-xl bg-[#F4F7FB] px-3.5 py-2.5 text-[11px] text-[#0E1A3A] leading-relaxed">
                    <strong className="font-semibold">Expected impact:</strong>{' '}
                    {feature.impact}
                  </div>
                  <button
                    type="button"
                    onClick={() => toggleNotify(feature)}
                    className={`w-full inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2.5 text-xs font-semibold transition-colors cursor-pointer ${
                      isSaved
                        ? 'bg-[#E3F7F5] text-[#0B6E68] border border-[#14A39A]/35'
                        : 'bg-[#0E1A3A] hover:bg-[#162650] text-white'
                    }`}
                  >
                    {isSaved ? (
                      <>
                        <Check className="w-3.5 h-3.5" />
                        <span>Early access requested</span>
                      </>
                    ) : (
                      <>
                        <Bell className="w-3.5 h-3.5" />
                        <span>Notify me at launch</span>
                      </>
                    )}
                  </button>
                </div>
              </div>
            </article>
          );
        })}
      </section>
    </div>
  );
};
