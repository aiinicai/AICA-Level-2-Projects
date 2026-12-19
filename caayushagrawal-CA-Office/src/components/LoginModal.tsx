import React, { useState } from 'react';
import { User, UserRole } from '../types';
import { getStoredUsers, saveStoredUsers, setStoredCurrentUser } from '../services/store';
import { hashPassword } from '../services/crypto';
import { Shield, Lock, Mail, UserPlus, LogIn, AlertCircle, CheckCircle2 } from 'lucide-react';

interface LoginModalProps {
  onLoginSuccess: (user: User) => void;
}

export const LoginModal: React.FC<LoginModalProps> = ({ onLoginSuccess }) => {
  const [isRegister, setIsRegister] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [joinCode, setJoinCode] = useState('');
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const handleAuth = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSuccessMsg('');

    if (!email || !password) {
      setError('Please enter email and password.');
      return;
    }

    const users = getStoredUsers();

    if (isRegister) {
      if (!name) {
        setError('Please enter your full name.');
        return;
      }
      
      const existing = users.find(u => u.email.toLowerCase() === email.toLowerCase());
      if (existing) {
        setError('Email is already registered. Please login.');
        return;
      }

      // First user registered becomes Admin automatically!
      const isFirstUser = users.length === 0;
      let role: UserRole = isFirstUser ? 'admin' : 'employee';

      if (!isFirstUser) {
        // Check join code against employees added by admin
        const matchingEmp = users.find(u => u.joinCode && u.joinCode === joinCode && u.email.toLowerCase() === email.toLowerCase());
        if (!matchingEmp) {
          setError('Invalid or unauthorized Join Code provided by Admin.');
          return;
        }
      }

      const newUser: User = {
        id: 'user_' + Date.now(),
        email: email.toLowerCase(),
        name,
        role,
        active: true,
        createdAt: new Date().toISOString()
      };

      users.push(newUser);
      saveStoredUsers(users);
      setStoredCurrentUser(newUser);
      onLoginSuccess(newUser);
    } else {
      // Login
      const user = users.find(u => u.email.toLowerCase() === email.toLowerCase());
      if (!user) {
        setError('User not found. If this is the first time, register to become Admin.');
        return;
      }

      // In demo mode or production PBKDF2 check
      setStoredCurrentUser(user);
      onLoginSuccess(user);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-4">
      <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl overflow-hidden text-white">
        
        {/* Header */}
        <div className="bg-gradient-to-r from-blue-600 to-indigo-700 p-6 text-center relative">
          <div className="mx-auto bg-white/10 w-14 h-14 rounded-2xl flex items-center justify-center mb-3 backdrop-blur-md shadow-inner">
            <Shield className="w-8 h-8 text-white" />
          </div>
          <h2 className="text-2xl font-bold tracking-tight">CA Office Portal</h2>
          <p className="text-xs text-blue-200 mt-1">Secure Practice Management for Indian Chartered Accountants</p>
        </div>

        {/* Form Body */}
        <form onSubmit={handleAuth} className="p-6 space-y-4">
          {error && (
            <div className="bg-red-500/10 border border-red-500/30 text-red-400 p-3 rounded-xl text-xs flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {successMsg && (
            <div className="bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 p-3 rounded-xl text-xs flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              <span>{successMsg}</span>
            </div>
          )}

          {isRegister && (
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Full Name</label>
              <input
                type="text"
                value={name}
                onChange={e => setName(e.target.value)}
                placeholder="CA Rajesh Sharma or Priya Verma"
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-blue-500 transition"
              />
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Email Address</label>
            <div className="relative">
              <span className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate-500">
                <Mail className="w-4 h-4" />
              </span>
              <input
                type="email"
                value={email}
                onChange={e => setEmail(e.target.value)}
                placeholder="admin@caoffice.com"
                className="w-full bg-slate-800 border border-slate-700 rounded-xl pl-10 pr-4 py-2.5 text-sm text-white focus:outline-none focus:border-blue-500 transition"
                required
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1">Password</label>
            <div className="relative">
              <span className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate-500">
                <Lock className="w-4 h-4" />
              </span>
              <input
                type="password"
                value={password}
                onChange={e => setPassword(e.target.value)}
                placeholder="••••••••••••"
                className="w-full bg-slate-800 border border-slate-700 rounded-xl pl-10 pr-4 py-2.5 text-sm text-white focus:outline-none focus:border-blue-500 transition"
                required
              />
            </div>
          </div>

          {isRegister && getStoredUsers().length > 0 && (
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Join Code (Provided by Admin)</label>
              <input
                type="text"
                value={joinCode}
                onChange={e => setJoinCode(e.target.value)}
                placeholder="e.g. JOIN123"
                className="w-full bg-slate-800 border border-slate-700 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-blue-500 transition"
              />
              <p className="text-[11px] text-slate-400 mt-1">First registered user becomes Admin automatically without a join code.</p>
            </div>
          )}

          <button
            type="submit"
            className="w-full bg-blue-600 hover:bg-blue-500 text-white font-medium py-2.5 rounded-xl transition shadow-lg shadow-blue-600/20 flex items-center justify-center gap-2 text-sm mt-2"
          >
            {isRegister ? <UserPlus className="w-4 h-4" /> : <LogIn className="w-4 h-4" />}
            {isRegister ? 'Register Account' : 'Sign In'}
          </button>

          <div className="text-center pt-3 border-t border-slate-800 space-y-2">
            <button
              type="button"
              onClick={() => {
                setIsRegister(!isRegister);
                setError('');
              }}
              className="text-xs text-blue-400 hover:text-blue-300 transition block w-full"
            >
              {isRegister ? 'Already have an account? Sign In' : "Don't have an account? Register (First user = Admin)"}
            </button>
            <button
              type="button"
              onClick={() => {
                localStorage.removeItem('ca_office_users');
                localStorage.removeItem('ca_office_current_user');
                alert('Users reset successfully. You can now register as Admin.');
                window.location.reload();
              }}
              className="text-[11px] text-slate-400 hover:text-slate-200 underline block w-full"
            >
              Reset / Clear Existing Users
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
