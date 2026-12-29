import React from 'react';
import { CheckCircle2, Info, X } from 'lucide-react';

export interface ToastMessage {
  id: number;
  message: string;
  tone?: 'success' | 'info';
}

interface ToastProps {
  toast: ToastMessage | null;
  onDismiss: () => void;
}

export const Toast: React.FC<ToastProps> = ({ toast, onDismiss }) => {
  if (!toast) return null;

  const isSuccess = toast.tone !== 'info';

  return (
    <div className="fixed bottom-5 right-5 z-50 max-w-sm">
      <div
        className={`flex items-center gap-3 rounded-xl px-4 py-3 text-sm font-medium shadow-lg border transition-all ${
          isSuccess
            ? 'bg-[#0E1A3A] text-white border-[#14A39A]/60'
            : 'bg-white text-[#0E1A3A] border-slate-200'
        }`}
        role="status"
        aria-live="polite"
      >
        {isSuccess ? (
          <CheckCircle2 className="w-4 h-4 text-[#14A39A] shrink-0" />
        ) : (
          <Info className="w-4 h-4 text-[#2563EB] shrink-0" />
        )}
        <span className="leading-snug">{toast.message}</span>
        <button
          type="button"
          onClick={onDismiss}
          className="ml-1 p-0.5 rounded opacity-70 hover:opacity-100 cursor-pointer shrink-0"
          aria-label="Dismiss notification"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>
    </div>
  );
};
