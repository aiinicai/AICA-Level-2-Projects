import React, { useState, useEffect } from 'react';
import { User } from './types';
import { getStoredCurrentUser, setStoredCurrentUser } from './services/store';
import { Navbar } from './components/Navbar';
import { LoginModal } from './components/LoginModal';
import { AttendanceView } from './components/AttendanceView';
import { TasksView } from './components/TasksView';
import { ChatView } from './components/ChatView';
import { OfficeView } from './components/OfficeView';
import { VaultView } from './components/VaultView';
import { SetupGuideModal } from './components/SetupGuideModal';
import { Shield, Wifi, WifiOff } from 'lucide-react';

export default function App() {
  const [currentUser, setCurrentUser] = useState<User | null>(getStoredCurrentUser());
  const [activeTab, setActiveTab] = useState<string>('attendance');
  const [showSetupModal, setShowSetupModal] = useState(false);
  const [isOnline, setIsOnline] = useState(navigator.onLine);

  useEffect(() => {
    const handleOnline = () => setIsOnline(true);
    const handleOffline = () => setIsOnline(false);

    window.addEventListener('online', handleOnline);
    window.addEventListener('offline', handleOffline);

    return () => {
      window.removeEventListener('online', handleOnline);
      window.removeEventListener('offline', handleOffline);
    };
  }, []);

  const handleLogout = () => {
    setStoredCurrentUser(null);
    setCurrentUser(null);
  };

  if (!currentUser) {
    return <LoginModal onLoginSuccess={(user) => setCurrentUser(user)} />;
  }

  return (
    <div className="min-h-screen bg-slate-950 text-white flex flex-col font-sans">
      <Navbar
        currentUser={currentUser}
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        onLogout={handleLogout}
        onOpenSetup={() => setShowSetupModal(true)}
      />

      <main className="flex-1 pb-12">
        {activeTab === 'attendance' && <AttendanceView currentUser={currentUser} />}
        {activeTab === 'tasks' && <TasksView currentUser={currentUser} />}
        {activeTab === 'chat' && <ChatView currentUser={currentUser} />}
        {activeTab === 'office' && <OfficeView currentUser={currentUser} />}
        {activeTab === 'vault' && <VaultView currentUser={currentUser} />}
      </main>

      {/* Offline Indicator Banner */}
      {!isOnline && (
        <div className="fixed bottom-4 left-4 z-50 bg-amber-500 text-slate-950 px-4 py-2 rounded-xl text-xs font-bold shadow-lg flex items-center gap-2">
          <WifiOff className="w-4 h-4" /> Offline Mode — Check-ins & Data cached locally
        </div>
      )}

      {showSetupModal && <SetupGuideModal onClose={() => setShowSetupModal(false)} />}
    </div>
  );
}
