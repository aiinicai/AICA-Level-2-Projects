import React, { useState } from 'react';
import { Download, Monitor, Moon, Smartphone, Sun, WifiOff, X } from 'lucide-react';
import { usePWAInstall } from '../hooks/usePWAInstall';
import { useOnlineStatus } from '../hooks/useOnlineStatus';
import { ThemePreference } from '../types/study';
import { getThemeChartColors, ResolvedTheme } from '../utils/theme';

export const BrandWordmark: React.FC<{ compact?: boolean }> = ({ compact = false }) => {
  return (
    <div className="flex items-center gap-2.5 min-w-0">
      <div className="h-9 w-9 shrink-0 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] flex items-center justify-center relative theme-surface shadow-xs">
        <span className="font-display text-[#FAF9F6] dark:text-[#202638] font-extrabold text-lg tracking-tight leading-none">
          S
        </span>
        <span
          className="absolute top-1.5 right-1.5 h-1.5 w-1.5 rounded-full bg-[#FFF2C9] dark:bg-[#F6B99E]"
          aria-hidden="true"
        />
      </div>
      <div className="min-w-0">
        <div className="font-display font-bold text-[#343746] dark:text-[#F1F3FA] tracking-tight text-sm leading-tight whitespace-nowrap truncate">
          SHORYA – GET SET GO!
        </div>
        {!compact && (
          <div className="text-[11px] text-[#62667A] dark:text-[#B7C0D3] leading-tight whitespace-nowrap truncate">
            Plan Smart. Study Consistently. Score Better.
          </div>
        )}
      </div>
    </div>
  );
};

export const ThemeQuickToggle: React.FC<{
  preference: ThemePreference;
  resolvedTheme: ResolvedTheme;
  onToggle: () => void;
  compact?: boolean;
}> = ({ preference, resolvedTheme, onToggle, compact = false }) => {
  const isDark = resolvedTheme === 'dark';
  const label = isDark ? 'Switch to Light Mode' : 'Switch to Dark Mode';

  return (
    <button
      type="button"
      onClick={onToggle}
      title={`${label}${preference === 'system' ? ' (Currently following System)' : ''}`}
      aria-label={label}
      className="min-h-[38px] px-2.5 sm:px-3 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] hover:bg-[#E8EDFF] dark:hover:bg-[#36435E] text-[#343746] dark:text-[#F1F3FA] text-xs font-semibold flex items-center gap-1.5 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
    >
      {isDark ? (
        <Sun className="w-4 h-4 text-[#F5D58B] shrink-0" />
      ) : (
        <Moon className="w-4 h-4 text-[#6278D8] shrink-0" />
      )}
      {!compact && (
        <span className="hidden sm:inline">
          {isDark ? 'Light' : 'Night'}
        </span>
      )}
      {preference === 'system' && !compact && (
        <Monitor className="w-3 h-3 text-[#62667A] dark:text-[#B7C0D3] hidden md:inline" aria-hidden="true" />
      )}
    </button>
  );
};

export const CircularProgressRing: React.FC<{
  percentage: number;
  size?: number;
  strokeWidth?: number;
  label?: string;
  sublabel?: string;
  resolvedTheme?: ResolvedTheme;
}> = ({
  percentage,
  size = 148,
  strokeWidth = 12,
  label = 'Overall Ready',
  sublabel,
  resolvedTheme = 'light',
}) => {
  const clamped = Math.max(0, Math.min(100, percentage));
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - (clamped / 100) * circumference;
  const chartColors = getThemeChartColors(resolvedTheme);

  const strokeColor =
    clamped >= 80
      ? chartColors.ringSuccess
      : clamped >= 45
      ? chartColors.ringAccent
      : chartColors.ringWarning;

  return (
    <div className="relative inline-flex items-center justify-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90" role="img" aria-label={`${clamped}% overall preparation`}>
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={chartColors.ringTrack}
          strokeWidth={strokeWidth}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={strokeColor}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={strokeDashoffset}
          className="transition-all duration-500 ease-out"
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center px-2">
        <span className="font-display text-3xl font-extrabold text-[#343746] dark:text-[#F1F3FA] tabular-nums leading-none">
          {clamped}%
        </span>
        <span className="text-[11px] font-medium text-[#62667A] dark:text-[#B7C0D3] mt-1 leading-tight">
          {label}
        </span>
        {sublabel && (
          <span className="text-[10px] text-[#7B8094] dark:text-[#94A0B8] tabular-nums mt-0.5">{sublabel}</span>
        )}
      </div>
    </div>
  );
};

export const PWAInstallButton: React.FC<{ variant?: 'sidebar' | 'compact' }> = ({
  variant = 'sidebar',
}) => {
  const { isInstallable, isInstalled, isIOS, install } = usePWAInstall();
  const [showGuide, setShowGuide] = useState(false);

  if (isInstalled) return null;

  if (isInstallable) {
    return (
      <button
        type="button"
        onClick={install}
        className={
          variant === 'sidebar'
            ? 'w-full min-h-[42px] flex items-center justify-center gap-2 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] px-3 py-2 text-xs font-semibold text-[#FAF9F6] dark:text-[#202638] hover:opacity-90 transition-colors cursor-pointer'
            : 'min-h-[38px] flex items-center gap-1.5 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] px-3 py-1.5 text-xs font-semibold text-[#FAF9F6] dark:text-[#202638] hover:opacity-90 transition-colors whitespace-nowrap shrink-0 cursor-pointer'
        }
      >
        <Download className="w-3.5 h-3.5 shrink-0" />
        <span>Install App</span>
      </button>
    );
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setShowGuide(true)}
        className={
          variant === 'sidebar'
            ? 'w-full min-h-[40px] flex items-center justify-center gap-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-3 py-2 text-xs font-medium text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF] dark:hover:bg-[#303B52] transition-colors cursor-pointer'
            : 'min-h-[38px] flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-2.5 py-1.5 text-xs font-medium text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF] dark:hover:bg-[#303B52] transition-colors whitespace-nowrap shrink-0 cursor-pointer'
        }
      >
        <Smartphone className="w-3.5 h-3.5 shrink-0" />
        <span>{isIOS ? 'Install on iOS' : 'Install App'}</span>
      </button>

      {showGuide && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="pwa-guide-title"
        >
          <div className="w-full max-w-sm rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-card)] p-6 shadow-xl theme-surface">
            <div className="flex items-start justify-between gap-3">
              <h3 id="pwa-guide-title" className="font-display text-base font-bold text-[#343746] dark:text-[#F1F3FA]">
                Install SHORYA – GET SET GO!
              </h3>
              <button
                type="button"
                onClick={() => setShowGuide(false)}
                className="min-h-[36px] min-w-[36px] flex items-center justify-center rounded-lg text-[#62667A] dark:text-[#B7C0D3] hover:bg-[var(--bg-secondary)] cursor-pointer"
                aria-label="Close install instructions"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            {isIOS ? (
              <ol className="mt-3 space-y-2 text-sm text-[#62667A] dark:text-[#B7C0D3] list-decimal pl-5">
                <li>Tap the <strong>Share</strong> icon in your Safari toolbar.</li>
                <li>Scroll down and tap <strong>Add to Home Screen</strong>.</li>
                <li>Tap <strong>Add</strong> to launch SHORYA – GET SET GO! like a native app.</li>
              </ol>
            ) : (
              <p className="mt-3 text-sm text-[#62667A] dark:text-[#B7C0D3] leading-relaxed">
                Open your browser menu (Chrome, Edge, or Android) and select{' '}
                <strong>Install app</strong> or <strong>Add to Home screen</strong> to use this
                planner offline across mobile, tablet, and desktop.
              </p>
            )}
            <button
              type="button"
              onClick={() => setShowGuide(false)}
              className="mt-5 w-full min-h-[42px] rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] py-2 text-sm font-semibold text-[#FAF9F6] dark:text-[#202638] hover:opacity-90 transition-colors cursor-pointer"
            >
              Got it
            </button>
          </div>
        </div>
      )}
    </>
  );
};

export const OfflineIndicator: React.FC = () => {
  const isOnline = useOnlineStatus();
  if (isOnline) return null;

  return (
    <div
      role="status"
      className="fixed bottom-20 md:bottom-4 left-4 z-50 flex items-center gap-2 rounded-lg border border-[#F3DC96] dark:border-[#F5D58B]/40 bg-[#FFF2C9] dark:bg-[#303B52] px-3 py-2 text-xs font-medium text-[#8A5A12] dark:text-[#F5D58B] shadow-sm"
    >
      <WifiOff className="w-3.5 h-3.5 shrink-0" />
      <span>Offline Mode — Local cached progress active</span>
    </div>
  );
};
