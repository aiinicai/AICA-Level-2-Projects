import React, { useEffect, useState } from 'react';
import { Check, Lock, LogOut, ShieldCheck, UserCheck, X } from 'lucide-react';
import { CBSE_CLASS_11_SUBJECT_CATALOG } from '../data/sampleData';
import { StudentProfile, StudentSubject, SubjectStream } from '../types/study';
import { getSupabaseClient, isSupabaseConfigured } from '../services/supabaseClient';
import {
  handleAuthCallbackFromUrl,
  resendConfirmationEmail,
  signInWithSupabaseEmail,
  signOutSupabase,
  signUpWithSupabaseEmail,
  verifyEmailOtp,
} from '../services/studyRepository';
import { BrandWordmark } from './BrandMark';

interface AuthAndSetupModalProps {
  mode: 'login' | 'subject-setup';
  profile: StudentProfile;
  subjects: StudentSubject[];
  onClose?: () => void;
  onCompleteLogin: (updatedProfile: Partial<StudentProfile>) => void;
  onSaveSubjectSelection: (selectedCodes: string[], session: string, examDate: string) => void;
  onCloudSyncAfterAuth?: () => Promise<void>;
}

export const AuthAndSetupModal: React.FC<AuthAndSetupModalProps> = ({
  mode,
  profile,
  subjects,
  onClose,
  onCompleteLogin,
  onSaveSubjectSelection,
  onCloudSyncAfterAuth,
}) => {
  const [activeMode, setActiveMode] = useState<'login' | 'subject-setup'>(mode);
  const [authAction, setAuthAction] = useState<'signin' | 'signup'>('signin');
  const [name, setName] = useState(profile.name);
  const [email, setEmail] = useState(profile.email);
  const [password, setPassword] = useState('');
  const [schoolName, setSchoolName] = useState(profile.schoolName);
  const [authStatus, setAuthStatus] = useState<{ type: 'error' | 'success'; text: string } | null>(
    null
  );
  const [submitting, setSubmitting] = useState(false);
  const [supabaseUserEmail, setSupabaseUserEmail] = useState<string | null>(null);

  const [selectedCodes, setSelectedCodes] = useState<string[]>(
    subjects.filter((s) => s.isActive).map((s) => s.code)
  );
  const [academicSession, setAcademicSession] = useState(profile.academicSession);
  const [examDate, setExamDate] = useState(profile.primaryExamDate);
  const [resending, setResending] = useState(false);
  const [otpCode, setOtpCode] = useState('');
  const [verifyingOtp, setVerifyingOtp] = useState(false);
  const [callbackUrlInput, setCallbackUrlInput] = useState('');
  const [processingCallback, setProcessingCallback] = useState(false);

  const supabaseReady = isSupabaseConfigured();

  useEffect(() => {
    const client = getSupabaseClient();
    if (!client) return;
    client.auth.getUser().then(({ data }) => {
      setSupabaseUserEmail(data.user?.email ?? null);
    });
  }, []);

  const handleResendConfirmation = async () => {
    if (!email.trim()) return;
    setResending(true);
    const res = await resendConfirmationEmail(email.trim());
    setResending(false);
    setAuthStatus({
      type: res.ok ? 'success' : 'error',
      text: res.message,
    });
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!otpCode.trim() || !email.trim()) return;
    setVerifyingOtp(true);
    const res = await verifyEmailOtp(email.trim(), otpCode.trim());
    setVerifyingOtp(false);
    if (!res.ok) {
      setAuthStatus({ type: 'error', text: res.message });
      return;
    }
    setAuthStatus({ type: 'success', text: res.message });
    if (password.trim()) {
      await signInWithSupabaseEmail(email.trim(), password.trim());
      const client = getSupabaseClient();
      const { data } = (await client?.auth.getUser()) ?? {};
      setSupabaseUserEmail(data?.user?.email ?? null);
    }
  };

  const handleApplyCallbackUrl = async () => {
    if (!callbackUrlInput.trim()) return;
    setProcessingCallback(true);
    const res = await handleAuthCallbackFromUrl(callbackUrlInput.trim());
    setProcessingCallback(false);
    if (!res.ok) {
      setAuthStatus({ type: 'error', text: res.message });
      return;
    }
    setAuthStatus({ type: 'success', text: res.message });
    const client = getSupabaseClient();
    const { data } = (await client?.auth.getUser()) ?? {};
    const confirmedEmail = data?.user?.email ?? res.email ?? null;
    setSupabaseUserEmail(confirmedEmail);
    if (confirmedEmail) {
      setEmail(confirmedEmail);
      onCompleteLogin({ email: confirmedEmail });
    }
  };

  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthStatus(null);

    if (supabaseReady && password.trim().length > 0) {
      setSubmitting(true);
      const res =
        authAction === 'signup'
          ? await signUpWithSupabaseEmail(email.trim(), password, name.trim() || 'Shorya')
          : await signInWithSupabaseEmail(email.trim(), password);
      setSubmitting(false);

      if (!res.ok) {
        setAuthStatus({ type: 'error', text: res.message });
        return;
      }

      onCompleteLogin({
        name: name.trim() || 'Shorya',
        email: email.trim() || profile.email,
        schoolName: schoolName.trim(),
      });

      if (onCloudSyncAfterAuth) {
        await onCloudSyncAfterAuth();
      }
      setAuthStatus({ type: 'success', text: res.message });
      if (authAction === 'signin' && onClose) onClose();
      return;
    }

    onCompleteLogin({
      name: name.trim() || 'Shorya',
      email: email.trim() || profile.email,
      schoolName: schoolName.trim(),
    });
    if (onClose) onClose();
  };

  const handleSignOut = async () => {
    await signOutSupabase();
    setSupabaseUserEmail(null);
    setAuthStatus({ type: 'success', text: 'Signed out from Supabase cloud session.' });
  };

  const toggleCode = (code: string) => {
    setSelectedCodes((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]
    );
  };

  const applyPreset = (preset: 'pcm' | 'pcb' | 'commerce') => {
    if (preset === 'pcm') setSelectedCodes(['PHY', 'CHE', 'MAT', 'CS', 'ENG']);
    if (preset === 'pcb') setSelectedCodes(['PHY', 'CHE', 'BIO', 'ENG', 'PED']);
    if (preset === 'commerce') setSelectedCodes(['ACC', 'BST', 'ECO', 'MAT', 'ENG']);
  };

  const streams: SubjectStream[] = [
    SubjectStream.SCIENCE,
    SubjectStream.LANGUAGES,
    SubjectStream.COMMERCE,
    SubjectStream.OTHER,
  ];

  const inputCls =
    'w-full min-h-[42px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] px-3 py-2 text-sm text-[#343746] dark:text-[#F1F3FA] focus:outline-none focus:ring-2 focus:ring-[#6278D8] dark:focus:ring-[#9BB2FF]';

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#202638]/60 dark:bg-[#131824]/75 backdrop-blur-xs p-3 sm:p-6 overflow-y-auto"
      role="dialog"
      aria-modal="true"
    >
      <div className="w-full max-w-2xl rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-card)] shadow-2xl overflow-hidden my-auto theme-surface">
        <div className="flex items-center justify-between gap-4 border-b border-[var(--border-subtle)] px-5 py-4 bg-[var(--bg-secondary)]">
          <BrandWordmark />
          {onClose && (
            <button
              type="button"
              onClick={onClose}
              className="min-h-[40px] min-w-[40px] flex items-center justify-center rounded-lg text-[#62667A] dark:text-[#B7C0D3] hover:bg-[var(--bg-card)] cursor-pointer"
              aria-label="Close dialog"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>

        {/* Mode Switcher Tabs */}
        <div className="flex items-center gap-1 border-b border-[var(--border-subtle)] px-5 py-2.5 bg-[var(--bg-card)]">
          <button
            type="button"
            onClick={() => setActiveMode('login')}
            className={`px-3.5 py-2 rounded-lg text-xs font-semibold transition-colors cursor-pointer ${
              activeMode === 'login'
                ? 'bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638]'
                : 'text-[#62667A] dark:text-[#B7C0D3] hover:bg-[var(--bg-secondary)]'
            }`}
          >
            Student Account & Profile
          </button>
          <button
            type="button"
            onClick={() => setActiveMode('subject-setup')}
            className={`px-3.5 py-2 rounded-lg text-xs font-semibold transition-colors cursor-pointer ${
              activeMode === 'subject-setup'
                ? 'bg-[#6278D8] dark:bg-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638]'
                : 'text-[#62667A] dark:text-[#B7C0D3] hover:bg-[var(--bg-secondary)]'
            }`}
          >
            Initial Subject Selection
          </button>
        </div>

        {activeMode === 'login' ? (
          <form onSubmit={handleLoginSubmit} className="p-5 sm:p-6 space-y-5">
            <div className="flex flex-col sm:flex-row items-center justify-between gap-4 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-4 theme-surface">
              <div className="flex flex-col sm:flex-row items-center gap-4">
                <div className="w-20 h-20 shrink-0 rounded-xl overflow-hidden border border-[var(--border-subtle)] bg-white dark:bg-[#303B52]">
                  <img
                    src={profile.avatarUrl}
                    alt={profile.name}
                    referrerPolicy="no-referrer"
                    className="w-full h-full object-contain"
                  />
                </div>
                <div className="text-center sm:text-left">
                  <h2 className="font-display text-lg font-bold text-[#343746] dark:text-[#F1F3FA]">
                    Student Workspace Sign-In
                  </h2>
                  <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-1">
                    {profile.className} · {profile.board} · Session {profile.academicSession}
                  </p>
                  <div className="mt-2 inline-flex items-center gap-1.5 text-xs text-[#62667A] dark:text-[#B7C0D3]">
                    {supabaseReady ? (
                      <>
                        <ShieldCheck className="w-3.5 h-3.5 text-[#166534] dark:text-[#A9E5C8]" />
                        <span>
                          {supabaseUserEmail
                            ? `Signed in as ${supabaseUserEmail}`
                            : 'Supabase Auth connected'}
                        </span>
                      </>
                    ) : (
                      <>
                        <Lock className="w-3.5 h-3.5 text-[#8A5A12] dark:text-[#F5D58B]" />
                        <span>Local Session Mode (Supabase Auth ready via .env)</span>
                      </>
                    )}
                  </div>
                </div>
              </div>

              {supabaseUserEmail && (
                <button
                  type="button"
                  onClick={handleSignOut}
                  className="min-h-[36px] px-3 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-card)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#FFE7D9]/70 dark:hover:bg-[#36435E] flex items-center gap-1.5 cursor-pointer"
                >
                  <LogOut className="w-3.5 h-3.5" />
                  <span>Sign Out</span>
                </button>
              )}
            </div>

            {supabaseReady && (
              <div className="flex items-center gap-1 p-1 rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-subtle)] w-fit">
                <button
                  type="button"
                  onClick={() => setAuthAction('signin')}
                  className={`px-3 py-1.5 rounded-md text-xs font-semibold cursor-pointer ${
                    authAction === 'signin'
                      ? 'bg-[var(--bg-card)] text-[#343746] dark:text-[#F1F3FA] shadow-xs'
                      : 'text-[#62667A] dark:text-[#B7C0D3]'
                  }`}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={() => setAuthAction('signup')}
                  className={`px-3 py-1.5 rounded-md text-xs font-semibold cursor-pointer ${
                    authAction === 'signup'
                      ? 'bg-[var(--bg-card)] text-[#343746] dark:text-[#F1F3FA] shadow-xs'
                      : 'text-[#62667A] dark:text-[#B7C0D3]'
                  }`}
                >
                  Create Account
                </button>
              </div>
            )}

            {authStatus && (
              <div
                className={`rounded-lg border px-3.5 py-3 text-xs space-y-2.5 ${
                  authStatus.type === 'error'
                    ? 'border-[#F7C6AB] dark:border-[#F6B99E]/40 bg-[#FFE7D9] dark:bg-[#F6B99E]/15 text-[#9A4223] dark:text-[#F6B99E]'
                    : 'border-[#A7DFC3] dark:border-[#A9E5C8]/40 bg-[#DDF4E9] dark:bg-[#A9E5C8]/15 text-[#166534] dark:text-[#A9E5C8]'
                }`}
              >
                <div>{authStatus.text}</div>

                {(authStatus.text.toLowerCase().includes('confirm') ||
                  authStatus.text.toLowerCase().includes('token') ||
                  authStatus.text.toLowerCase().includes('link') ||
                  authStatus.type === 'error') && (
                  <div className="pt-2 border-t border-current/20 space-y-2.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={handleResendConfirmation}
                        disabled={resending}
                        className="px-2.5 py-1 rounded bg-[#6278D8] text-white dark:bg-[#9BB2FF] dark:text-[#202638] font-semibold text-[11px] hover:opacity-90 disabled:opacity-50 cursor-pointer"
                      >
                        {resending ? 'Sending Email...' : 'Resend Confirmation Email'}
                      </button>
                    </div>

                    <div className="flex items-center gap-2 pt-1">
                      <input
                        type="text"
                        value={otpCode}
                        onChange={(e) => setOtpCode(e.target.value)}
                        placeholder="Or enter 6-digit code from email"
                        className="min-h-[32px] px-2.5 py-1 text-xs rounded border border-current/30 bg-white/70 dark:bg-black/30 text-[#343746] dark:text-[#F1F3FA] focus:outline-none w-56 font-mono"
                      />
                      <button
                        type="button"
                        onClick={handleVerifyOtp}
                        disabled={verifyingOtp || !otpCode.trim()}
                        className="px-2.5 py-1 rounded bg-[#6278D8] text-white dark:bg-[#9BB2FF] dark:text-[#202638] font-semibold text-[11px] hover:opacity-90 disabled:opacity-50 cursor-pointer"
                      >
                        {verifyingOtp ? 'Verifying...' : 'Verify Code'}
                      </button>
                    </div>

                    <div className="flex items-center gap-2 pt-1">
                      <input
                        type="text"
                        value={callbackUrlInput}
                        onChange={(e) => setCallbackUrlInput(e.target.value)}
                        placeholder="Or paste full confirmation link from address bar (with #access_token=...)"
                        className="min-h-[32px] px-2.5 py-1 text-xs rounded border border-current/30 bg-white/70 dark:bg-black/30 text-[#343746] dark:text-[#F1F3FA] focus:outline-none flex-1 font-mono text-[11px]"
                      />
                      <button
                        type="button"
                        onClick={handleApplyCallbackUrl}
                        disabled={processingCallback || !callbackUrlInput.trim()}
                        className="px-2.5 py-1 rounded bg-[#6278D8] text-white dark:bg-[#9BB2FF] dark:text-[#202638] font-semibold text-[11px] hover:opacity-90 disabled:opacity-50 cursor-pointer whitespace-nowrap"
                      >
                        {processingCallback ? 'Activating...' : 'Activate Link'}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1.5">
                  Student Name
                </label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className={inputCls}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1.5">
                  Student Email
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className={inputCls}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1.5">
                  School Name (Optional)
                </label>
                <input
                  type="text"
                  value={schoolName}
                  onChange={(e) => setSchoolName(e.target.value)}
                  className={inputCls}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1.5">
                  Password {supabaseReady ? '(Required for Cloud Sync)' : '(Optional in Local Mode)'}
                </label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className={inputCls}
                />
              </div>
            </div>

            <div className="flex flex-col-reverse sm:flex-row items-center justify-between gap-3 pt-2 border-t border-[var(--border-subtle)]">
              <button
                type="button"
                onClick={() => setActiveMode('subject-setup')}
                className="w-full sm:w-auto min-h-[42px] px-4 py-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-xs font-semibold text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] cursor-pointer"
              >
                Next: Select Subjects
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="w-full sm:w-auto min-h-[42px] flex items-center justify-center gap-2 px-5 py-2 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-xs font-semibold text-[#FAF9F6] dark:text-[#202638] hover:opacity-90 disabled:opacity-50 cursor-pointer"
              >
                <UserCheck className="w-4 h-4" />
                <span>
                  {submitting
                    ? 'Authenticating...'
                    : supabaseReady && password.trim().length > 0
                    ? authAction === 'signup'
                      ? 'Create Account & Sync'
                      : 'Sign In & Sync'
                    : 'Continue to Workspace'}
                </span>
              </button>
            </div>
          </form>
        ) : (
          <div className="p-5 sm:p-6 space-y-5 max-h-[75vh] overflow-y-auto">
            <div>
              <h2 className="font-display text-lg font-bold text-[#343746] dark:text-[#F1F3FA]">
                Select Your CBSE Class 11 Subjects
              </h2>
              <p className="text-xs text-[#62667A] dark:text-[#B7C0D3] mt-1">
                Choose only the subjects applicable to your school combination. Additional subjects
                remain available later in My Subjects.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-medium text-[#62667A] dark:text-[#B7C0D3] mr-1">
                Quick Combination:
              </span>
              <button
                type="button"
                onClick={() => applyPreset('pcm')}
                className="px-3 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-xs font-medium text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] cursor-pointer"
              >
                Science (PCM + CS)
              </button>
              <button
                type="button"
                onClick={() => applyPreset('pcb')}
                className="px-3 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-xs font-medium text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] cursor-pointer"
              >
                Science (PCB)
              </button>
              <button
                type="button"
                onClick={() => applyPreset('commerce')}
                className="px-3 py-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] text-xs font-medium text-[#343746] dark:text-[#F1F3FA] hover:bg-[#E8EDFF]/70 dark:hover:bg-[#36435E] cursor-pointer"
              >
                Commerce + Maths
              </button>
            </div>

            <div className="space-y-4">
              {streams.map((stream) => {
                const items = CBSE_CLASS_11_SUBJECT_CATALOG.filter((s) => s.stream === stream);
                return (
                  <div key={stream}>
                    <div className="text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-2">
                      {stream}
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {items.map((item) => {
                        const checked = selectedCodes.includes(item.code);
                        return (
                          <button
                            key={item.code}
                            type="button"
                            onClick={() => toggleCode(item.code)}
                            className={`min-h-[46px] flex items-center justify-between gap-2 rounded-xl border px-3.5 py-2.5 text-left transition-colors cursor-pointer ${
                              checked
                                ? 'border-[#6278D8] dark:border-[#9BB2FF] bg-[#E8EDFF] dark:bg-[#303B52] text-[#343746] dark:text-[#F1F3FA]'
                                : 'border-[var(--border-subtle)] bg-[var(--bg-card)] text-[#62667A] dark:text-[#B7C0D3] hover:bg-[var(--bg-secondary)]'
                            }`}
                          >
                            <div className="min-w-0">
                              <div className="text-sm font-semibold truncate">{item.name}</div>
                              <div className="text-[11px] text-[#62667A] dark:text-[#B7C0D3] font-mono">
                                {item.code}
                              </div>
                            </div>
                            <span
                              className={`h-5 w-5 shrink-0 rounded-md flex items-center justify-center border ${
                                checked
                                  ? 'bg-[#6278D8] dark:bg-[#9BB2FF] border-[#6278D8] dark:border-[#9BB2FF] text-[#FAF9F6] dark:text-[#202638]'
                                  : 'border-[var(--border-strong)] bg-[var(--bg-card)]'
                              }`}
                            >
                              {checked && <Check className="w-3.5 h-3.5" />}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2 border-t border-[var(--border-subtle)]">
              <div>
                <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1.5">
                  Academic Session
                </label>
                <input
                  type="text"
                  value={academicSession}
                  onChange={(e) => setAcademicSession(e.target.value)}
                  className={`${inputCls} font-mono`}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#62667A] dark:text-[#B7C0D3] mb-1.5">
                  Target Annual Exam Date
                </label>
                <input
                  type="date"
                  value={examDate}
                  onChange={(e) => setExamDate(e.target.value)}
                  className={`${inputCls} font-mono`}
                />
              </div>
            </div>

            <div className="flex flex-col-reverse sm:flex-row items-center justify-between gap-3 pt-2 border-t border-[var(--border-subtle)]">
              <div className="text-xs text-[#62667A] dark:text-[#B7C0D3] tabular-nums">
                {selectedCodes.length} subjects selected
              </div>
              <button
                type="button"
                disabled={selectedCodes.length === 0}
                onClick={() => {
                  onSaveSubjectSelection(selectedCodes, academicSession, examDate);
                  if (onClose) onClose();
                }}
                className="w-full sm:w-auto min-h-[42px] px-5 py-2 rounded-lg bg-[#6278D8] dark:bg-[#9BB2FF] text-xs font-semibold text-[#FAF9F6] dark:text-[#202638] hover:opacity-90 disabled:opacity-40 cursor-pointer"
              >
                Save Combination & Open Dashboard
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
