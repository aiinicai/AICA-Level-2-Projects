import React, { useState } from 'react';
import { Download, Share, X } from 'lucide-react';
import { usePWAInstall } from '../hooks/usePWAInstall';

interface PWAInstallButtonProps {
  variant?: 'sidebar' | 'topbar';
}

export const PWAInstallButton: React.FC<PWAInstallButtonProps> = ({
  variant = 'sidebar',
}) => {
  const { isInstallable, isInstalled, isIOS, install } = usePWAInstall();
  const [showIOSGuide, setShowIOSGuide] = useState(false);

  if (isInstalled) {
    return null;
  }

  const handleClick = async () => {
    if (isInstallable) {
      await install();
    } else if (isIOS) {
      setShowIOSGuide(true);
    }
  };

  if (!isInstallable && !isIOS) {
    return null;
  }

  const buttonClass =
    variant === 'sidebar'
      ? 'w-full flex items-center justify-center gap-2 rounded-lg bg-[#14A39A] hover:bg-[#118C84] text-white px-3.5 py-2.5 text-xs font-semibold transition-colors whitespace-nowrap shrink-0 cursor-pointer'
      : 'flex items-center gap-1.5 rounded-lg bg-[#0E1A3A] hover:bg-[#1A2B5C] text-white px-3 py-1.5 text-xs font-semibold transition-colors whitespace-nowrap shrink-0 cursor-pointer';

  return (
    <>
      <button onClick={handleClick} className={buttonClass} type="button">
        <Download className="w-3.5 h-3.5 shrink-0" />
        <span>{isIOS && !isInstallable ? 'Install on iOS' : 'Install App'}</span>
      </button>

      {showIOSGuide && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-[#0E1A3A]/60 backdrop-blur-[2px] p-4"
          role="dialog"
          aria-modal="true"
          aria-label="Install Paridhi on iOS"
        >
          <div className="w-full max-w-sm rounded-2xl bg-white p-6 shadow-xl border border-slate-200 text-[#0E1A3A]">
            <div className="flex items-start justify-between gap-4">
              <div>
                <h3 className="font-display text-lg font-bold leading-tight">
                  Install Paridhi
                </h3>
                <p className="text-xs text-slate-500 mt-1">
                  Add to your iPhone or iPad home screen
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowIOSGuide(false)}
                className="p-1 rounded-md text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer"
                aria-label="Close"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <ol className="mt-4 space-y-3 text-sm text-slate-700">
              <li className="flex items-start gap-2.5">
                <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#E3F7F5] text-[11px] font-bold text-[#0B6E68]">
                  1
                </span>
                <span>
                  Tap the <Share className="inline w-3.5 h-3.5 mx-0.5 text-[#0E1A3A]" />{' '}
                  <strong>Share</strong> button in your Safari toolbar.
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#E3F7F5] text-[11px] font-bold text-[#0B6E68]">
                  2
                </span>
                <span>
                  Scroll down and tap <strong>Add to Home Screen</strong>.
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#E3F7F5] text-[11px] font-bold text-[#0B6E68]">
                  3
                </span>
                <span>Tap <strong>Add</strong> to launch Paridhi offline-ready.</span>
              </li>
            </ol>
            <button
              type="button"
              onClick={() => setShowIOSGuide(false)}
              className="mt-5 w-full rounded-lg bg-[#0E1A3A] py-2.5 text-xs font-semibold text-white hover:bg-[#162650] transition-colors cursor-pointer"
            >
              Done
            </button>
          </div>
        </div>
      )}
    </>
  );
};
