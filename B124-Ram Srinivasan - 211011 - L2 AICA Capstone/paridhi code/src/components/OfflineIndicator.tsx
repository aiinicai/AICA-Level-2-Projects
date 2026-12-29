import React from 'react';
import { WifiOff } from 'lucide-react';
import { useOnlineStatus } from '../hooks/useOnlineStatus';

export const OfflineIndicator: React.FC = () => {
  const isOnline = useOnlineStatus();

  if (isOnline) return null;

  return (
    <div
      className="fixed bottom-4 left-4 z-50 flex items-center gap-2 rounded-lg bg-[#0E1A3A] px-3.5 py-2 text-xs font-semibold text-white shadow-lg border border-[#F4A51C]/50"
      role="status"
    >
      <WifiOff className="w-3.5 h-3.5 text-[#F4A51C] shrink-0" />
      <span>Offline mode — working from cached app shell</span>
    </div>
  );
};
