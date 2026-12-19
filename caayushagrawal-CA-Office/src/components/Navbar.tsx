import React, { useState } from 'react';
import { User } from '../types';
import { Shield, Clock, CheckSquare, MessageSquare, Briefcase, Key, Settings, LogOut, Download, Smartphone } from 'lucide-react';

interface NavbarProps {
  currentUser: User;
  activeTab: string;
  setActiveTab: (tab: string) => void;
  onLogout: () => void;
  onOpenSetup: () => void;
}

export const Navbar: React.FC<NavbarProps> = ({ currentUser, activeTab, setActiveTab, onLogout, onOpenSetup }) => {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const tabs = [
    { id: 'attendance', label: 'Attendance', icon: Clock },
    { id: 'tasks', label: 'Tasks', icon: CheckSquare },
    { id: 'chat', label: 'Chat', icon: MessageSquare },
    { id: 'office', label: 'Office & Compliance', icon: Briefcase },
    { id: 'vault', label: 'Password Vault', icon: Key },
  ];

  return (
    <header className="bg-slate-900 text-white shadow-lg sticky top-0 z-40">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          
          {/* Logo & Brand */}
          <div className="flex items-center space-x-3">
            <div className="bg-blue-600 p-2 rounded-xl text-white font-bold flex items-center justify-center shadow-md">
              <Shield className="w-6 h-6" />
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight text-white flex items-center gap-2">
                CA Office <span className="text-xs bg-blue-500/20 text-blue-400 px-2 py-0.5 rounded-full border border-blue-500/30">PWA</span>
              </h1>
              <p className="text-xs text-slate-400 hidden sm:block">Chartered Accountant Practice Management System</p>
            </div>
          </div>

          {/* Desktop Navigation Tabs */}
          <nav className="hidden md:flex items-center space-x-1">
            {tabs.map((tab) => {
              const Icon = tab.icon;
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium transition-all ${
                    isActive
                      ? 'bg-blue-600 text-white shadow-md'
                      : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  {tab.label}
                </button>
              );
            })}
          </nav>

          {/* User Profile & Actions */}
          <div className="flex items-center space-x-3">
            <button
              onClick={onOpenSetup}
              title="Google Apps Script Setup"
              className="p-2 text-slate-300 hover:text-white hover:bg-slate-800 rounded-lg transition"
            >
              <Settings className="w-5 h-5" />
            </button>

            <div className="hidden lg:flex flex-col text-right">
              <span className="text-sm font-medium text-slate-200">{currentUser.name}</span>
              <span className="text-xs text-blue-400 uppercase tracking-wider font-semibold">{currentUser.role}</span>
            </div>

            <button
              onClick={onLogout}
              title="Logout"
              className="flex items-center gap-1.5 bg-slate-800 hover:bg-red-600/20 hover:text-red-400 text-slate-300 px-3 py-2 rounded-lg text-sm font-medium transition border border-slate-700"
            >
              <LogOut className="w-4 h-4" />
              <span className="hidden sm:inline">Logout</span>
            </button>

            {/* Mobile Menu Button */}
            <button
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              className="md:hidden p-2 text-slate-300 hover:text-white hover:bg-slate-800 rounded-lg"
            >
              <span className="sr-only">Open menu</span>
              <div className="space-y-1 w-6">
                <span className="block h-0.5 bg-white"></span>
                <span className="block h-0.5 bg-white"></span>
                <span className="block h-0.5 bg-white"></span>
              </div>
            </button>
          </div>
        </div>
      </div>

      {/* Mobile Menu Dropdown */}
      {mobileMenuOpen && (
        <div className="md:hidden bg-slate-800 border-t border-slate-700 px-4 pt-2 pb-4 space-y-1">
          <div className="py-2 border-b border-slate-700 mb-2">
            <p className="text-sm font-medium text-white">{currentUser.name}</p>
            <p className="text-xs text-blue-400 uppercase">{currentUser.role} • {currentUser.email}</p>
          </div>
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => {
                  setActiveTab(tab.id);
                  setMobileMenuOpen(false);
                }}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium ${
                  isActive ? 'bg-blue-600 text-white' : 'text-slate-300 hover:bg-slate-700'
                }`}
              >
                <Icon className="w-5 h-5" />
                {tab.label}
              </button>
            );
          })}
        </div>
      )}
    </header>
  );
};
