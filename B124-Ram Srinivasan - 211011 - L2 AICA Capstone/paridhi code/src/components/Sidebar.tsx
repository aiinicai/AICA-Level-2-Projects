import React from 'react';
import {
  Briefcase,
  ClipboardCheck,
  FileBarChart2,
  LayoutGrid,
  Rocket,
  RotateCcw,
  Upload,
  X,
} from 'lucide-react';
import type { NavScreen } from '../types';
import { BrandMark } from './BrandMark';
import { PWAInstallButton } from './PWAInstallButton';

interface SidebarProps {
  activeScreen: NavScreen;
  onSelect: (screen: NavScreen) => void;
  pendingCount: number;
  importedBatchCount: number;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  onResetDemo?: () => void;
}

const NAV_ITEMS: Array<{
  id: NavScreen;
  label: string;
  icon: React.FC<{ className?: string }>;
}> = [
  { id: 'overview', label: 'Week overview', icon: LayoutGrid },
  { id: 'import', label: 'Import', icon: Upload },
  { id: 'review', label: 'Review queue', icon: ClipboardCheck },
  { id: 'engagements', label: 'Engagements', icon: Briefcase },
  { id: 'report', label: 'Partner report', icon: FileBarChart2 },
  { id: 'coming-soon', label: 'Coming soon', icon: Rocket },
];

export const Sidebar: React.FC<SidebarProps> = ({
  activeScreen,
  onSelect,
  pendingCount,
  importedBatchCount,
  mobileOpen,
  onCloseMobile,
  onResetDemo,
}) => {
  const handleSelect = (screen: NavScreen) => {
    onSelect(screen);
    onCloseMobile();
  };

  const content = (
    <div className="flex h-full flex-col bg-[#0E1A3A] text-white w-[248px] shrink-0">
      {/* Brand Lockup */}
      <div className="flex items-center justify-between px-5 pt-6 pb-5 border-b border-white/10">
        <button
          type="button"
          onClick={() => handleSelect('overview')}
          className="flex items-center gap-3 text-left cursor-pointer group"
        >
          <BrandMark className="w-9 h-9 shrink-0 transition-transform group-hover:scale-[1.03]" />
          <div className="min-w-0">
            <div className="font-display text-lg font-bold tracking-tight text-white leading-none">
              Paridhi
            </div>
            <div className="text-[11px] text-slate-300/90 mt-1 leading-tight truncate">
              Scope &amp; Fee Guard
            </div>
          </div>
        </button>
        <button
          type="button"
          onClick={onCloseMobile}
          className="lg:hidden p-1.5 rounded-lg text-slate-300 hover:bg-white/10 hover:text-white cursor-pointer"
          aria-label="Close navigation"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* Period Context */}
      <div className="px-5 py-4 border-b border-white/10">
        <div className="text-[11px] font-medium text-slate-300/80">
          Audit Week
        </div>
        <div className="font-display text-sm font-semibold text-white mt-0.5 tabular-nums">
          16 – 21 Mar 2026
        </div>
        <div className="text-[11px] text-slate-300/75 mt-1">
          Statutory Audit Portfolio · INR
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto" aria-label="Main navigation">
        {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
          const active = activeScreen === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => handleSelect(id)}
              aria-current={active ? 'page' : undefined}
              className={`w-full flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium transition-colors cursor-pointer whitespace-nowrap ${
                active
                  ? 'bg-[#1D3066] text-white'
                  : 'text-slate-300 hover:bg-white/8 hover:text-white'
              }`}
            >
              <span className="flex items-center gap-3 min-w-0">
                <Icon
                  className={`w-4 h-4 shrink-0 ${
                    active ? 'text-[#F4A51C]' : 'text-slate-400'
                  }`}
                />
                <span className="truncate">{label}</span>
              </span>
              {id === 'review' && (
                <span
                  className={`inline-flex items-center justify-center min-w-[24px] h-5 px-1.5 rounded-full text-[11px] font-bold tabular-nums shrink-0 ${
                    pendingCount > 0
                      ? 'bg-[#F4A51C] text-[#0E1A3A]'
                      : 'bg-white/10 text-slate-300'
                  }`}
                >
                  {pendingCount}
                </span>
              )}
              {id === 'import' && importedBatchCount > 0 && (
                <span className="text-[11px] font-semibold text-[#14A39A] tabular-nums shrink-0">
                  {importedBatchCount}/3
                </span>
              )}
            </button>
          );
        })}
      </nav>

      {/* Bottom Install & Firm Info */}
      <div className="px-4 py-4 border-t border-white/10 space-y-3">
        <PWAInstallButton variant="sidebar" />
        {onResetDemo && (
          <button
            type="button"
            onClick={() => {
              onResetDemo();
              onCloseMobile();
            }}
            className="w-full flex items-center justify-center gap-1.5 rounded-lg border border-white/15 hover:bg-white/10 text-slate-200 px-3 py-2 text-[11px] font-semibold transition-colors cursor-pointer"
          >
            <RotateCcw className="w-3.5 h-3.5 shrink-0" />
            <span>Reset demo data</span>
          </button>
        )}
        <div className="px-1 text-[11px] text-slate-300/75 leading-relaxed">
          <div className="font-medium text-slate-200">Kulkarni, Nair &amp; Co.</div>
          <div>Chartered Accountants</div>
          <div className="mt-0.5 text-slate-400">Sample dataset · Browser only</div>
        </div>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop persistent left sidebar */}
      <aside className="hidden lg:flex lg:fixed lg:inset-y-0 lg:left-0 lg:z-30 shadow-sm">
        {content}
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-[#0E1A3A]/50 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-50 flex h-full shadow-2xl">
            {content}
          </aside>
        </div>
      )}
    </>
  );
};
