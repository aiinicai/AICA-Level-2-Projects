import React from 'react';
import { UserProfile, UserRole, CompanySettings } from '../types';
import { Shield, User, Building2, Settings, Menu } from 'lucide-react';

interface NavbarProps {
  currentUser: UserProfile;
  onRoleChange: (role: UserRole) => void;
  settings: CompanySettings;
  onOpenSettings: () => void;
  onToggleSidebar: () => void;
}

const roles: UserRole[] = ['Executive', 'Manager', 'Finance Reviewer', 'Payment Operator', 'Admin'];

export const Navbar: React.FC<NavbarProps> = ({ currentUser, onRoleChange, settings, onOpenSettings, onToggleSidebar }) => {
  return (
    <header className="bg-slate-900 text-white shadow-md sticky top-0 z-30">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
        <div className="flex items-center space-x-3">
          <button
            onClick={onToggleSidebar}
            className="md:hidden p-2 text-slate-300 hover:text-white hover:bg-slate-800 rounded-lg transition"
            title="Toggle Menu"
          >
            <Menu className="w-5 h-5" />
          </button>
          <div className="w-10 h-10 bg-white rounded-lg p-1 flex items-center justify-center shadow overflow-hidden border border-slate-700">
            <Building2 className="h-7 w-7 text-slate-800" aria-label="Demo travel agency" />
          </div>
          <div>
            <h1 className="text-sm sm:text-base font-bold tracking-tight truncate max-w-[200px] sm:max-w-none">{settings.companyName}</h1>
            <p className="text-[10px] sm:text-xs text-slate-400">{settings.tagline}</p>
          </div>
        </div>

        <div className="flex items-center space-x-2 sm:space-x-4">
          <div className="flex items-center space-x-2 bg-slate-800 px-2 sm:px-3 py-1.5 rounded-lg border border-slate-700">
            <Shield className="w-4 h-4 text-indigo-400 hidden sm:block" />
            <select
              value={currentUser.role}
              onChange={(e) => onRoleChange(e.target.value as UserRole)}
              className="bg-slate-900 text-indigo-300 text-[11px] sm:text-xs font-semibold rounded px-2 py-1 border border-slate-700 focus:outline-none"
            >
              {roles.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
          </div>

          <button
            onClick={onOpenSettings}
            className="p-2 text-slate-300 hover:text-white hover:bg-slate-800 rounded-lg transition"
            title="Company Settings"
          >
            <Settings className="w-5 h-5" />
          </button>

          <div className="hidden lg:flex items-center space-x-2 pl-2 border-l border-slate-700">
            <div className="bg-indigo-500/20 text-indigo-300 p-2 rounded-full">
              <User className="w-4 h-4" />
            </div>
            <div className="text-left">
              <p className="text-xs font-medium">{currentUser.name}</p>
              <p className="text-[10px] text-slate-400">{currentUser.email}</p>
            </div>
          </div>
        </div>
      </div>
    </header>
  );
};
